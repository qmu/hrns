//! Optional parent-private bounded evidence. Never a command-success judge.
use crate::{confined::Confined,error::{Context,Result}};
use serde_json::{Value,json};
use std::{fs,path::Path,time::{Instant,SystemTime,UNIX_EPOCH},os::unix::fs::{DirBuilderExt,MetadataExt}};

const LIMIT:usize=2*1024*1024;
pub(super) struct Recorder { directory:Confined,limit:u64,count:u64,failed:bool }
pub(super) struct Attempt { name:String,value:Value,started:Instant }
impl Recorder {
    pub(super) fn create(path:&Path,limit:u64,workspace:&Path) -> Result<Self> {
        if !(1..=1000).contains(&limit) || !path.is_absolute() {bail!("invalid command recording bounds");}
        let workspace=workspace.canonicalize()?;
        let parent=path.parent().context("record directory parent missing")?.canonicalize()?;
        let metadata=fs::symlink_metadata(&parent)?;
        if !metadata.is_dir() || metadata.uid()!=unsafe{libc::geteuid()} || metadata.mode()&0o077!=0
            || parent.starts_with(&workspace) {bail!("command records require a private parent outside workspace");}
        let leaf=path.file_name().context("record directory name missing")?;
        let path=parent.join(leaf);
        fs::DirBuilder::new().mode(0o700).create(&path)?; // Never reuse or overwrite old records.
        Ok(Self{directory:Confined::open(&path)?,limit,count:0,failed:false})
    }
    fn persist(&mut self,name:&str,value:&Value) -> Result<()> {
        let result=(|| {
            let bytes=serde_json::to_vec(value)?;
            if bytes.len()>LIMIT {bail!("command receipt exceeds byte limit");}
            self.directory.write_private(name,&bytes)
        })();
        if result.is_err() {self.failed=true;}
        result
    }
    pub(super) fn begin(&mut self,request:&Value,policy:&Value) -> Result<Option<Attempt>> {
        // The special parent checkpoint capability contains a secret nonce.
        // It is not an application command and must never enter evidence.
        if request["argv"][0]=="__hrns_eval_checkpoint__" {return Ok(None);}
        if self.failed || self.count>=self.limit {bail!("command recording unavailable or exhausted; command not started");}
        let sequence=self.count+1;let name=format!("command-{sequence:06}.json");
        let value=json!({"kind":"native_executor_command_v1","sequence":sequence,
            "stage":"attempt_recorded","started_unix_ms":SystemTime::now().duration_since(UNIX_EPOCH)?.as_millis() as u64,
            "request":request,"policy":policy});
        self.persist(&name,&value)?;self.count=sequence;
        Ok(Some(Attempt{name,value,started:Instant::now()}))
    }
    pub(super) fn finish(&mut self,mut attempt:Attempt,result:&Value) -> Result<()> {
        attempt.value["stage"]=json!("native_result_observed");
        attempt.value["elapsed_ms"]=json!(attempt.started.elapsed().as_millis() as u64);
        attempt.value["result"]=result.clone();
        // Observing a native result does not assert delivery, task success, or log truth.
        self.persist(&attempt.name,&attempt.value)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::os::unix::fs::PermissionsExt;
    struct Tree(std::path::PathBuf);
    impl Tree {fn new()->Self {
        let name=format!("hrns-command-record-{}-{}",std::process::id(),SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_nanos());
        let root=std::env::temp_dir().join(name);fs::DirBuilder::new().mode(0o700).create(&root).unwrap();Self(root)
    }}
    impl Drop for Tree {fn drop(&mut self){let _=fs::remove_dir_all(&self.0);}}
    fn request()->Value {json!({"argv":["false"],"timeout_secs":2,"output_limit":64})}
    #[test]
    fn records_exact_attempt_and_native_failure_without_claiming_success() {
        let root=Tree::new();let workspace=root.0.join("workspace");fs::create_dir(&workspace).unwrap();
        let path=root.0.join("records");let mut recorder=Recorder::create(&path,1,&workspace).unwrap();
        let attempt=recorder.begin(&request(),&json!({"timeout_secs":1})).unwrap().unwrap();let file=path.join("command-000001.json");
        let pending:Value=serde_json::from_slice(&fs::read(&file).unwrap()).unwrap();
        assert_eq!(pending["stage"],"attempt_recorded");assert!(pending.get("result").is_none());
        let result=json!({"exit_code":7,"timed_out":false,"stdout":"quoted \"result\":0 日本語","stderr":"failed","truncated":false,"cleanup_confirmed":true});
        recorder.finish(attempt,&result).unwrap();
        let bytes=fs::read(&file).unwrap();let receipt:Value=serde_json::from_slice(&bytes).unwrap();
        assert_eq!(receipt["request"],request());assert_eq!(receipt["result"],result);
        assert_eq!(receipt["policy"]["timeout_secs"],1);
        assert_eq!(receipt["stage"],"native_result_observed");
        assert_eq!(fs::metadata(&file).unwrap().permissions().mode()&0o077,0);
        assert!(recorder.begin(&request(),&json!({"timeout_secs":1})).is_err());assert_eq!(fs::read(&file).unwrap(),bytes);
        assert!(Recorder::create(&path,1,&workspace).is_err());
    }
    #[test]
    fn checkpoint_capability_and_unsafe_or_unbounded_record_locations_are_refused() {
        let root=Tree::new();let workspace=root.0.join("workspace");fs::DirBuilder::new().mode(0o700).create(&workspace).unwrap();
        assert!(Recorder::create(&workspace.join("records"),1,&workspace).is_err());
        assert!(Recorder::create(&root.0.join("too-many"),1001,&workspace).is_err());
        let public=root.0.join("public");fs::create_dir(&public).unwrap();fs::set_permissions(&public,fs::Permissions::from_mode(0o755)).unwrap();
        assert!(Recorder::create(&public.join("records"),1,&workspace).is_err());
        let path=root.0.join("records");let mut recorder=Recorder::create(&path,1,&workspace).unwrap();
        assert!(recorder.begin(&json!({"argv":["__hrns_eval_checkpoint__","SYNTHETIC_PRIVATE_NONCE"]}),&json!({})).unwrap().is_none());
        assert_eq!(fs::read_dir(&path).unwrap().count(),0);
        let attempt=recorder.begin(&request(),&json!({"timeout_secs":1})).unwrap().unwrap();
        let file=path.join("command-000001.json");let before=fs::read(&file).unwrap();
        assert!(recorder.finish(attempt,&json!({"stdout":"x".repeat(LIMIT)})).is_err());
        assert_eq!(fs::read(&file).unwrap(),before);assert!(recorder.begin(&request(),&json!({"timeout_secs":1})).is_err());
    }
}
