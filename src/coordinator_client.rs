//! Trusted-parent SSH client. Counters are spent before transport and no request
//! is retried. Grant responses are private, never a model-tool result.
use super::{fields,identifier,hex32,request_shape};
use crate::{error::{Context,Result},confined::Confined};
use serde_json::{Value,json};
use sha2::{Digest,Sha256};
use std::{io::Read,path::{Path,PathBuf},process::Command};
use std::os::unix::fs::MetadataExt;
#[path="coordinator_material.rs"]
mod material;

#[path="deployment_enrollment.rs"]
mod enrollment;
pub(crate) use enrollment::Grant as EnrollmentGrant;

#[path="runtime_lease.rs"]
mod lease;
pub(crate) use lease::validate_policy as validate_lease_policy;

const STATE:&str="coordinator-client.json";
const READY:&str="coordinator-client-ready.json";
struct Client {
    config:Value,
    key:Vec<u8>,
    fingerprint:String,
    program:PathBuf,
    workspace:Option<Confined>,
    materials:Option<material::Materials>,
}
fn digest(bytes:&[u8])->String {format!("{:x}",Sha256::digest(bytes))}
fn private(path:&Value,root:&Path,limit:usize)->Result<Vec<u8>> {
    crate::secret_broker::private_bytes(Path::new(path.as_str().context("private client path missing")?),root,limit)
}
fn literal_path(value:&Value)->Result<&str> {
    value.as_str().filter(|s|s.starts_with('/') && s.len()<=4096
        && s.bytes().all(|b|b.is_ascii_alphanumeric() || b"/._-".contains(&b)))
        .context("client SSH paths must be absolute literal paths")
}
fn executable_digest(executable:&Path)->Result<String> {
    use std::os::unix::fs::OpenOptionsExt;
    let mut file=std::fs::OpenOptions::new().read(true)
        .custom_flags(libc::O_NOFOLLOW|libc::O_CLOEXEC|libc::O_NONBLOCK).open(executable)?;
    let before=file.metadata()?;
    if !before.is_file() || before.nlink()!=1 || before.len()>64*1024*1024
        || before.mode()&0o022!=0 || before.mode()&0o111==0
        || (before.uid()!=0 && before.uid()!=unsafe{libc::geteuid()}) {bail!("untrusted installed coordinator client executable");}
    let mut hash=Sha256::new();let mut buffer=[0u8;16384];let mut total=0u64;
    loop {
        let count=file.read(&mut buffer)?;if count==0 {break;}
        total=total.checked_add(count as u64).context("executable byte count overflow")?;
        if total>64*1024*1024 {bail!("installed executable exceeds bound");}
        hash.update(&buffer[..count]);
    }
    let after=file.metadata()?;
    if total!=before.len() || before.len()!=after.len() || before.mtime()!=after.mtime()
        || before.mtime_nsec()!=after.mtime_nsec() || before.ctime()!=after.ctime()
        || before.ctime_nsec()!=after.ctime_nsec() {bail!("installed executable changed while hashing");}
    let named=std::fs::symlink_metadata(executable)?;
    if named.dev()!=before.dev() || named.ino()!=before.ino() {bail!("installed executable replaced while hashing");}
    Ok(format!("{:x}",hash.finalize()))
}

// Parent preflight only: installed-file identity, not remote/hardware attestation.
fn local_binding(config:&Value,state_root:&Path,config_path:&Path,executable:&Path)->Result<Confined> {
    let binding=&config["local_binding"];
    fields(binding,if config["version"]==3 {&["workspace_id","profile","materials"]} else {&["workspace_id","profile"]})?;
    identifier(&binding["workspace_id"])?;
    let profile=&binding["profile"];super::binding::profile(profile)?;
    let declared=Path::new(profile["root"].as_str().unwrap());
    let workspace=declared.canonicalize()?;
    if workspace!=declared || !workspace.is_dir() || state_root.starts_with(&workspace)
        || workspace.starts_with(state_root) {bail!("client state and canonical job workspace must be disjoint");}
    let pinned=Confined::open(&workspace)?;
    pinned.check_root_identity(declared)?;
    let executable=executable.canonicalize()?;
    for path in [config_path,Path::new(config["program"].as_str().context("SSH program missing")?),
        Path::new(config["identity_file"].as_str().context("SSH identity missing")?),
        Path::new(config["known_hosts_file"].as_str().context("host pins missing")?),
        Path::new(config["key_file"].as_str().context("node key missing")?),&executable] {
        if path.canonicalize()?.starts_with(&workspace) {bail!("private coordinator material or executable is inside job workspace");}
    }
    if profile["binary_sha256"]!=executable_digest(&executable)? {bail!("installed executable differs from local profile");}
    pinned.check_root_identity(declared)?;
    Ok(pinned)
}

/// Assemble enrollment pins from checked local bytes; no credentials or authority mutation.
pub(super) fn prepare_binding(spec_path:&Path)->Result<Value> {
    if !spec_path.is_absolute() || spec_path.as_os_str().len()>4096 || spec_path.canonicalize()?!=spec_path {
        bail!("binding specification requires a canonical absolute path");
    }
    let parent=Confined::open(spec_path.parent().context("binding specification parent missing")?)?;
    let name=spec_path.file_name().and_then(|v|v.to_str()).context("invalid binding specification name")?;
    let mut bytes=Vec::new();parent.private_file(name,libc::O_RDONLY)?.take(16385).read_to_end(&mut bytes)?;
    if bytes.len()>16384 {bail!("binding specification exceeds bound");}
    let spec=crate::controller::json::parse(&bytes)?;
    fields(&spec,&["version","workspace_id","workspace","state_root","request_limit","token_limit","materials"])?;
    if spec["version"]!=1 {bail!("unsupported binding specification");}
    identifier(&spec["workspace_id"])?;
    let workspace=Path::new(spec["workspace"].as_str().context("binding workspace missing")?);
    let state=Path::new(spec["state_root"].as_str().context("binding state root missing")?);
    if !workspace.is_absolute() || !state.is_absolute() || workspace.canonicalize()?!=workspace || state.canonicalize()?!=state
        || workspace.starts_with(state) || state.starts_with(workspace)
        || spec_path.starts_with(workspace) || spec_path.starts_with(state) {bail!("binding requires canonical disjoint workspace, state and private specification");}
    let pinned=Confined::open(workspace)?;
    let state_dir=Confined::open(state)?;let state_identity=state_dir.root_identity()?;
    let executable=std::env::current_exe()?.canonicalize()?;
    if executable.starts_with(workspace) || executable.starts_with(state) {bail!("installed binding executable overlaps workspace or state");}
    let binary=executable_digest(&executable)?;
    let mut profile=json!({"root":workspace,"binary_sha256":binary,
        "request_limit":spec["request_limit"],"token_limit":spec["token_limit"]});
    // Validate the finite policy before reading the selected package contents.
    for kind in ["runtime_source_sha256","plugins_sha256","capabilities_sha256","actions_sha256"] {profile[kind]=json!("0".repeat(64));}
    super::binding::profile(&profile)?;
    let materials=material::Materials::prepare(&spec["materials"],&mut profile,workspace,state)?;
    super::binding::profile(&profile)?;materials.check()?;
    pinned.check_root_identity(workspace)?;state_dir.check_root_identity(state)?;
    if state_dir.root_identity()?!=state_identity || executable_digest(&executable)?!=binary {bail!("binding identity changed during preparation");}
    let result=json!({"kind":"native_deployment_binding_v1","version":1,
        "local_binding":{"workspace_id":spec["workspace_id"],"profile":profile,"materials":spec["materials"]}});
    crate::controller::json::parse_bounded(&serde_json::to_vec(&result)?,16384)?;
    Ok(result)
}

impl Client {
    fn load(root:&Path,path:&Path)->Result<Self> {
        Self::load_with_executable(root,path,std::env::current_exe)
    }
    fn load_with_executable(root:&Path,path:&Path,current_exe:impl FnOnce()->std::io::Result<PathBuf>)->Result<Self> {
        let config=crate::controller::json::parse(&crate::secret_broker::private_bytes(path,root,16384)?)?;
        let mut names=vec!["version","node_id","service_id","program","host","port","user",
            "identity_file","known_hosts_file","key_file","seconds"];
        if matches!(config["version"].as_u64(),Some(2|3)) {names.push("local_binding");}
        fields(&config,&names)?;
        if !matches!(config["version"].as_u64(),Some(1..=3)) {bail!("unsupported coordinator client version");}
        let workspace=if config["version"]!=1 {Some(local_binding(&config,root,path,&current_exe()?)?)} else {None};
        let materials=if config["version"]==3 {
            Some(material::Materials::load(&config["local_binding"]["materials"],&config["local_binding"]["profile"],
                Path::new(config["local_binding"]["profile"]["root"].as_str().unwrap()),root)?)
        } else {None};
        identifier(&config["node_id"])?;identifier(&config["service_id"])?;identifier(&config["user"])?;
        if !config["host"].as_str().is_some_and(|s|!s.is_empty() && s.len()<=253 && !s.starts_with('-')
            && s.bytes().all(|b|b.is_ascii_alphanumeric() || b".-".contains(&b)))
            || !config["port"].as_u64().is_some_and(|p|(1..=65535).contains(&p))
            || !config["seconds"].as_u64().is_some_and(|n|(1..=30).contains(&n)) {bail!("invalid coordinator SSH destination or deadline");}
        let program=Path::new(literal_path(&config["program"])?).canonicalize()?;
        let meta=program.metadata()?;
        if program.starts_with(root) || !meta.is_file() || meta.mode()&0o111==0 || meta.mode()&0o022!=0
            || (meta.uid()!=0 && meta.uid()!=unsafe{libc::geteuid()}) {bail!("untrusted coordinator SSH program");}
        let mut binary=Vec::new();std::fs::File::open(&program)?.take(64*1024*1024+1).read_to_end(&mut binary)?;
        if binary.len()>64*1024*1024 {bail!("SSH executable exceeds fingerprint bound");}
        literal_path(&config["identity_file"])?;literal_path(&config["known_hosts_file"])?;
        let identity=private(&config["identity_file"],root,16384)?;
        let hosts=private(&config["known_hosts_file"],root,16384)?;
        let key=private(&config["key_file"],root,32)?;
        if key.len()!=32 || identity.is_empty() || hosts.is_empty() {bail!("coordinator credentials or pins unavailable");}
        let mut binding=json!({"config":config,"program":digest(&binary),
            "identity":digest(&identity),"known_hosts":digest(&hosts),"key":digest(&key)});
        if let Some(workspace)=&workspace {binding["workspace_identity"]=json!(workspace.root_identity()?);}
        if let Some(materials)=&materials {binding["materials"]=materials.identity()?;}
        let fingerprint=digest(&serde_json::to_vec(&binding)?);
        Ok(Self{config,key,fingerprint,program,workspace,materials})
    }
    fn check_workspace(&self)->Result<()> {
        if let Some(root)=&self.workspace {root.check_root_identity(Path::new(self.config["local_binding"]["profile"]["root"].as_str().unwrap()))?;}
        if let Some(materials)=&self.materials {materials.check()?;}
        Ok(())
    }
    fn node(&self)->&str {self.config["node_id"].as_str().unwrap()}
    fn initial(&self)->Value {json!({"version":1,"node_id":self.node(),"identity":self.fingerprint,
        "counter":0,"outcome":"idle","request_sha256":null})}
    fn read(&self,dir:&Confined)->Result<Value> {
        let file=dir.private_file(STATE,libc::O_RDONLY)?;
        let mut bytes=Vec::new();file.take(2049).read_to_end(&mut bytes)?;
        if bytes.len()>2048 {bail!("coordinator client state exceeds bound");}
        let saved=crate::controller::json::parse(&bytes)?;
        fields(&saved,&["version","node_id","identity","counter","outcome","request_sha256"])?;
        if saved["version"]!=1 || saved["node_id"]!=self.node() || saved["identity"]!=self.fingerprint
            || !saved["counter"].is_u64() {bail!("coordinator client binding mismatch");}
        if saved["counter"]==0 {
            if saved!=self.initial() {bail!("invalid initial coordinator client state");}
        } else {
            if !matches!(saved["outcome"].as_str(),Some("issued"|"returned"|"refused")) {bail!("invalid coordinator client outcome");}
            hex32(&saved["request_sha256"])?;
        }
        Ok(saved)
    }
    fn ready(&self,dir:&Confined)->Result<()> {
        let mut bytes=Vec::new();dir.private_file(READY,libc::O_RDONLY)?.take(2049).read_to_end(&mut bytes)?;
        if bytes.len()>2048 || crate::controller::json::parse(&bytes)?!=json!({"version":1,"identity":self.fingerprint}) {
            bail!("coordinator client readiness mismatch");
        }
        Ok(())
    }
    fn initialized_status(&self,root:&Path)->Result<Option<&'static str>> {
        let dir=match Confined::private_state_existing(root) {
            Ok(dir)=>dir,Err(error) if error.downcast_ref::<std::io::Error>().is_some_and(|e|e.kind()==std::io::ErrorKind::NotFound)=>return Ok(None),
            Err(error)=>return Err(error),
        };
        let lock=dir.private_file("coordinator-client.lock",libc::O_RDONLY)?;
        lock_briefly(&lock)?;
        match dir.private_file(READY,libc::O_RDONLY) {
            Ok(_)=>{},Err(error) if error.kind()==std::io::ErrorKind::NotFound=>return Ok(None),Err(error)=>return Err(error.into()),
        }
        self.ready(&dir)?;let saved=self.read(&dir)?;self.check_workspace()?;
        Ok(Some(if saved["outcome"]=="issued" {"transport_unknown"} else {"ready"}))
    }
    fn initialize(&self,root:&Path)->Result<Value> {self.initialize_checked(root,&||Ok(()))}
    fn initialize_checked(&self,root:&Path,check:&dyn Fn()->Result<()>)->Result<Value> {
        check()?;self.check_workspace()?;
        let dir=Confined::private_state(root)?;
        let lock=dir.private_file("coordinator-client.lock",libc::O_RDWR|libc::O_CREAT)?;
        lock_briefly(&lock)?;
        match dir.private_file(READY,libc::O_RDONLY) {
            Ok(_)=>bail!("coordinator client already initialized; never reset its counter"),
            Err(e) if e.kind()==std::io::ErrorKind::NotFound=>{},Err(e)=>return Err(e.into()),
        }
        check()?;
        match dir.private_file(STATE,libc::O_RDONLY) {
            Ok(_)=>{if self.read(&dir)?!=self.initial() {bail!("client readiness missing after use");}},
            Err(e) if e.kind()==std::io::ErrorKind::NotFound=>dir.write_private(STATE,&serde_json::to_vec(&self.initial())?)?,
            Err(e)=>return Err(e.into()),
        }
        check()?;self.check_workspace()?;
        dir.write_private(READY,&serde_json::to_vec(&json!({"version":1,"identity":self.fingerprint}))?)?;
        check()?;self.check_workspace()?;
        Ok(json!({"initialized":true,"node_id":self.node()}))
    }
    fn command(&self)->Command {
        let mut command=Command::new(&self.program);
        command.env_clear().args(["-F","/dev/null","-T","-o","BatchMode=yes","-o","ConnectionAttempts=1",
            "-o","ConnectTimeout=5","-o","StrictHostKeyChecking=yes","-o","GlobalKnownHostsFile=/dev/null",
            "-o","UpdateHostKeys=no","-o","IdentitiesOnly=yes","-o","IdentityAgent=none",
            "-o","PasswordAuthentication=no","-o","KbdInteractiveAuthentication=no",
            "-o","ClearAllForwardings=yes","-o","ForwardAgent=no","-o","ForwardX11=no",
            "-o","PermitLocalCommand=no","-o","ProxyCommand=none","-o","ProxyJump=none",
            "-o","ControlMaster=no","-o","ControlPath=none","-o","ControlPersist=no"]);
        command.args(["-o",&format!("UserKnownHostsFile={}",self.config["known_hosts_file"].as_str().unwrap()),
            "-o",&format!("HostKeyAlias={}",self.config["service_id"].as_str().unwrap()),
            "-i",self.config["identity_file"].as_str().unwrap(),"-p",&self.config["port"].to_string(),
            "-l",self.config["user"].as_str().unwrap(),self.config["host"].as_str().unwrap()]);
        command
    }
    fn response(&self,value:&Value,request:&Value,counter:u64)->Result<()> {
        fields(value,&["version","service_id","node_id","counter","result"])?;
        if value["version"]!=2 || value["service_id"]!=self.config["service_id"] || value["node_id"]!=self.node() || value["counter"]!=counter {bail!("coordinator response identity mismatch");}
        let (operation,workspace)=request_shape(request)?;let result=&value["result"];
        match operation {
            "acquire"|"renew"|"observe"=>{
                fields(result,if operation=="observe" {&["workspace_id","generation","node_id","deadline_ms"]}
                    else {&["workspace_id","generation","node_id","deadline_ms","token"]})?;
                if result["workspace_id"]!=workspace || !result["generation"].is_u64()
                    || !result["deadline_ms"].is_u64() {bail!("invalid coordinator observation");}
                if operation!="observe" {
                    if result["node_id"]!=self.node() || result["generation"].as_u64().unwrap()==0
                        || result["deadline_ms"].as_u64().unwrap()==0 {bail!("invalid coordinator grant");}
                    hex32(&result["token"])?;
                    if (operation=="renew" && result["generation"]!=request["generation"])
                        || (operation=="acquire" && result["generation"].as_u64().unwrap()<=request["minimum_generation"].as_u64().unwrap()) {bail!("invalid coordinator generation");}
                } else if result["generation"]==0 {
                    if result["deadline_ms"]!=0 || !result["node_id"].is_null() {bail!("invalid empty grant");}
                } else {identifier(&result["node_id"])?;if result["deadline_ms"]==0 {bail!("invalid observed deadline");}}
            },
            "queue_publish"=>{
                fields(result,&["workspace_id","publication_id","receipt"])?;
                if result["workspace_id"]!=workspace || result["publication_id"]!=request["publication_id"] {bail!("publication response binding differs");}
                super::queue::validate_receipt(&result["receipt"])?;
                let receipt=&result["receipt"];
                if receipt["node_id"]!=self.node() || receipt["generation"]!=request["generation"]
                    || receipt["expected_revision"]!=request["expected_revision"]
                    || receipt["payload_sha256"]!=request["payload_sha256"] {bail!("publication receipt differs");}
            },
            "queue_observe"|"queue_read"|"queue_publication"=>{
                fields(result,match operation {
                    "queue_read"=>&["workspace_id","revision","payload_sha256","payload_bytes"],
                    "queue_publication"=>&["workspace_id","revision","payload_sha256","publication_id","receipt"],
                    _=>&["workspace_id","revision","payload_sha256"],
                })?;
                if result["workspace_id"]!=workspace || !result["revision"].is_u64() {bail!("invalid queue observation");}
                if result["revision"]==0 {if !result["payload_sha256"].is_null() {bail!("invalid initial queue digest");}}
                else {hex32(&result["payload_sha256"])?;}
                if operation=="queue_publication" {
                    if result["publication_id"]!=request["publication_id"] {bail!("publication identity differs");}
                    if !result["receipt"].is_null() {
                        super::queue::validate_receipt(&result["receipt"])?;
                        if result["receipt"]["revision"].as_u64().unwrap()>result["revision"].as_u64().unwrap() {bail!("publication beyond queue revision");}
                    }
                }
            },
            "check"=>{fields(result,&["current"])?;if result["current"]!=true {bail!("coordinator grant not current");}},
            "release"=>{fields(result,&["released"])?;if result["released"]!=true {bail!("coordinator grant not released");}},
            _=>unreachable!(),
        }
        Ok(())
    }
    fn claim_inputs(&self,state_root:&Path,request:&Value,next:&Value)->Result<()> {
        crate::daemon::validate_queue_record(next)?;
        let candidates=next["jobs"].as_array().unwrap().iter().filter(|job|
            job["status"]=="running" && job["owner_node_id"]==self.node()
            && (job.get("input_bindings").is_some() || ["pipeline_start","harness_start","repair_start"]
                .iter().any(|field|job.get(*field).is_some()))).collect::<Vec<_>>();
        if candidates.is_empty() {return Ok(());}
        // A fresh authenticated observation distinguishes a new claim from a
        // running job whose legitimate writes may already have changed inputs.
        // This is one read, never a replay/retry of the intended publication.
        let (observed,bytes)=self.invoke(state_root,&json!({"operation":"queue_read","workspace_id":request["workspace_id"]}),&[])?;
        if observed["result"]["revision"]!=request["expected_revision"] {bail!("queue revision changed before input preflight");}
        let before=if bytes.is_empty() {Value::Null} else {crate::controller::json::parse_bounded(&bytes,super::queue::PAYLOAD_LIMIT)?};
        self.check_workspace()?;
        let root=self.workspace.as_ref().context("client has no pinned workspace")?;
        for job in candidates {
            let previous=before["jobs"].as_array().and_then(|jobs|jobs.iter().find(|old|old["id"]==job["id"]))
                .context("new claim requires a retained queued job")?;
            if previous["status"]=="running" && previous["invocation_id"]==job["invocation_id"]
                && previous["owner_generation"]==job["owner_generation"] && previous["owner_node_id"]==self.node() {continue;}
            if previous["status"]!="queued" {bail!("input preflight cannot replay a prior invocation");}
            if let Some(bindings)=job.get("input_bindings") {
                crate::daemon::verify_bound_files(root,bindings,64,4*1024*1024,&crate::CANCELLED)?;
            }
            for (field,max_paths) in [("pipeline_start",320),("harness_start",512),("repair_start",512)] {
                if let Some(start)=job.get(field) {
                    let path=start["path"].as_str().context("typed start path missing")?;
                    let (_,sha256)=root.sha256_receipt(path,4*1024*1024,&crate::CANCELLED)?;
                    if start["sha256"]!=sha256 {bail!("typed start snapshot changed before claim");}
                    if let Some(bindings)=start.get("bindings") {
                        crate::daemon::verify_bound_files(root,bindings,max_paths,4*1024*1024,&crate::CANCELLED)?;
                    }
                }
            }
        }
        Ok(())
    }

    fn invoke(&self,root:&Path,request:&Value,body:&[u8])->Result<(Value,Vec<u8>)> {
        self.invoke_with_policy(root,request,body,false,&||Ok(()))
    }
    fn invoke_with_policy(&self,root:&Path,request:&Value,body:&[u8],refuse_issued:bool,check:&dyn Fn()->Result<()>)->Result<(Value,Vec<u8>)> {
        self.check_workspace()?;
        let (operation,workspace)=request_shape(request)?;
        if self.config["version"]!=1 && self.config["local_binding"]["workspace_id"]!=workspace {bail!("request workspace differs from private local binding");}
        if operation=="queue_publish" {
            if request["payload_bytes"].as_u64()!=Some(body.len() as u64) || request["payload_sha256"]!=digest(body) {bail!("queue payload binding differs");}
            let value=crate::controller::json::parse_bounded(body,super::queue::PAYLOAD_LIMIT)?;
            if !value.is_object() || serde_json::to_vec(&value)?!=body {bail!("queue payload is not canonical JSON object");}
            if self.config["version"]!=1 && value["execution_bindings"].get(self.node())!=Some(&self.config["local_binding"]["profile"]) {bail!("publication differs from checked local profile");}
            if self.config["version"]!=1 {self.claim_inputs(root,request,&value)?;}
        } else if !body.is_empty() {bail!("unexpected coordinator body");}
        let dir=Confined::private_state_existing(root)?;
        let lock=dir.private_file("coordinator-client.lock",libc::O_RDWR|libc::O_CREAT)?;
        lock_briefly(&lock)?;
        self.ready(&dir)?;
        let mut saved=self.read(&dir)?;
        if refuse_issued && saved["outcome"]=="issued" {bail!("runtime lease transport outcome unresolved; no request replayed");}
        check()?;
        let counter=saved["counter"].as_u64().unwrap().checked_add(1).context("coordinator counter exhausted")?;
        let mut envelope=json!({"version":2,"service_id":self.config["service_id"],"node_id":self.node(),"counter":counter,"request":request});
        let tag=aws_lc_rs::hmac::sign(&aws_lc_rs::hmac::Key::new(aws_lc_rs::hmac::HMAC_SHA256,&self.key),&serde_json::to_vec(&envelope)?);
        envelope["mac"]=json!(tag.as_ref().iter().map(|b|format!("{b:02x}")).collect::<String>());
        let mut bytes=serde_json::to_vec(&envelope)?;bytes.push(b'\n');
        if bytes.len()>4096 {bail!("coordinator request exceeds frame bound");}
        bytes.extend_from_slice(body);
        self.check_workspace()?;
        saved["counter"]=json!(counter);saved["outcome"]=json!("issued");saved["request_sha256"]=json!(digest(&bytes));
        dir.write_private(STATE,&serde_json::to_vec(&saved)?)?;
        self.check_workspace()?;
        check()?;
        let limit=if operation=="queue_read" {super::queue::PAYLOAD_LIMIT+4096} else {4096};
        let response=crate::supervisor::ssh_deployment::bounded(self.command(),&bytes,limit,
            self.config["seconds"].as_u64().unwrap(),false,&crate::CANCELLED)?;
        self.check_workspace()?;
        let (value,reply_body)=if operation=="queue_read" {
            let end=response.iter().position(|b|*b==b'\n').context("queue response header missing")?;
            if end+1>4096 {bail!("queue response header exceeds bound");}
            (crate::controller::json::parse(&response[..end])?,response[end+1..].to_vec())
        } else {(crate::controller::json::parse(&response)?,Vec::new())};
        if value.get("refused").is_some() {
            fields(&value,&["version","service_id","node_id","counter","refused"])?;
            if value["version"]!=2 || value["service_id"]!=self.config["service_id"] || value["node_id"]!=self.node()
                || value["counter"]!=counter || value["refused"]!=true
                || !matches!(operation,"acquire"|"renew"|"release"|"check") {bail!("coordinator refusal identity mismatch");}
            self.check_workspace()?;
            // A matching refusal settles this counter: nothing was granted and nothing is replayed.
            saved["outcome"]=json!("refused");dir.write_private(STATE,&serde_json::to_vec(&saved)?)?;
            bail!("coordinator refused request");
        }
        self.response(&value,request,counter)?;
        if operation=="queue_read" {
            let result=&value["result"];
            if result["payload_bytes"].as_u64()!=Some(reply_body.len() as u64)
                || (result["revision"]==0 && !reply_body.is_empty())
                || (result["revision"]!=0 && result["payload_sha256"]!=digest(&reply_body)) {bail!("queue read body differs");}
            if !reply_body.is_empty() {
                let payload=crate::controller::json::parse_bounded(&reply_body,super::queue::PAYLOAD_LIMIT)?;
                if !payload.is_object() || serde_json::to_vec(&payload)?!=reply_body {bail!("invalid queue read payload");}
                if self.config["version"]!=1 && payload["execution_bindings"].get(self.node())!=Some(&self.config["local_binding"]["profile"]) {bail!("returned snapshot differs from checked local profile");}
            }
        }
        self.check_workspace()?;
        saved["outcome"]=json!("returned");dir.write_private(STATE,&serde_json::to_vec(&saved)?)?;
        Ok((value,reply_body))
    }
}

// Snapshot metadata is an invalidation cache, never the first validation of bytes.
// A stable before/after snapshot is required around every complete validation.
type FileStamp=(u64,u64,u32,u32,u64,u64,i64,i64,i64,i64);
fn stamp(path:&Path)->Result<FileStamp> {
    if path.canonicalize()?!=path {bail!("deployment watch path aliases another path");}
    let m=std::fs::symlink_metadata(path)?;
    Ok((m.dev(),m.ino(),m.uid(),m.mode(),m.nlink(),m.len(),m.mtime(),m.mtime_nsec(),m.ctime(),m.ctime_nsec()))
}
pub(super) fn watch_state_paths(root:&Path)->Result<Vec<PathBuf>> {
    let state=root.join(".hrns");let mut paths=vec![root.to_path_buf(),state.clone()];
    for entry in std::fs::read_dir(state)? {
        if paths.len()>512 {bail!("deployment state watch exceeds bound");}
        paths.push(entry?.path());
    }
    Ok(paths)
}
// File/code adoption only. This neither acquires a grant nor dispatches a remote job.
pub(crate) struct RuntimeDeployment {workspace:Confined,materials:material::Materials,root:PathBuf,enrollment:Option<enrollment::RuntimeGrant>,cache:std::cell::RefCell<Vec<(PathBuf,FileStamp)>>,lease:std::cell::RefCell<Option<lease::Owner>>}
impl RuntimeDeployment {
    pub(crate) fn load(root:&Path,reference:&Value,lease_required:bool)->Result<Self> {
        let enrollment=if reference.get("generation").is_some() {Some(enrollment::RuntimeGrant::load(root,reference,lease_required)?)} else {None};
        let selected=enrollment.as_ref().map(|grant|grant.reference());
        let reference=selected.as_ref().unwrap_or(reference);
        fields(reference,&["root","config"])?;
        let declared=Path::new(reference["root"].as_str().context("deployment client root missing")?);
        let config=Path::new(reference["config"].as_str().context("deployment client config missing")?);
        if !declared.is_absolute() || !config.is_absolute() || declared.as_os_str().len()>4096 || config.as_os_str().len()>4096
            || declared.canonicalize()?!=declared || config.canonicalize()?!=config {bail!("deployment client requires canonical absolute paths");}
        let state=declared.to_path_buf();
        let mut client=Client::load(&state,config)?;
        if client.config["version"]!=3 || client.config["local_binding"]["profile"]["root"]!=json!(root) {
            bail!("Runtime deployment requires a v3 client for this workspace");
        }
        let dir=Confined::private_state_existing(&state)?;
        client.ready(&dir)?;
        let saved=client.read(&dir)?;
        if saved["outcome"]=="issued" {bail!("deployment client has an unresolved transport outcome");}
        client.check_workspace()?;
        // Drop transport credentials before any Lua initializer is entered.
        Ok(Self{workspace:client.workspace.take().unwrap(),materials:client.materials.take().unwrap(),root:root.to_path_buf(),enrollment,cache:std::cell::RefCell::new(Vec::new()),lease:std::cell::RefCell::new(None)})
    }
    pub(crate) fn validate_native(&self,args:&crate::config::Args,config:&crate::config::Config,
        tool_only:bool,image:Option<&str>)->Result<()> {
        let declared=self.materials.document("capabilities_sha256")?;
        fields(&declared,match declared["version"].as_u64() {
            Some(3)=>&["version","native","plugins","tools","initial_tools","execution"],
            Some(2)=>&["version","native","plugins","tools","initial_tools"],
            _=>&["version","native","plugins","tools"],
        })?;
        if declared["version"]==3 {
            if declared["execution"]!=config.deployment_execution() {
                bail!("deployment execution policy differs from active Runtime");
            }
            // A production-bound deployment must not manufacture model results
            // from an unbound local fixture, including catalog callbacks.
            // Offline enrollment can list tools without any fixture.
            if args.fixture.is_some() {
                bail!("version3 deployment inference cannot use a local fixture");
            }
        }
        let native=config.deployment_native(args,tool_only,image);
        if !matches!(declared["version"].as_u64(),Some(1..=3)) || declared["native"]!=native
            || declared["plugins"]!=self.materials.selected_plugins(&args.plugin)? || !declared["tools"].is_array() {
            bail!("deployment native capabilities or plugin selection differ from active Runtime");
        }
        Ok(())
    }
    pub(crate) fn validate_actions(&self,actual:&Value)->Result<()> {
        if self.materials.document("actions_sha256")?!=*actual {bail!("deployment actions differ from active parent broker");}
        Ok(())
    }
    pub(crate) fn tools(&self)->Result<crate::deployment_tools::Tools> {
        crate::deployment_tools::Tools::load(&self.materials.document("capabilities_sha256")?)
    }
    pub(crate) fn validate_tools(&self,actual:&Value,registry:&Value)->Result<()> {
        let declared=self.materials.document("capabilities_sha256")?;
        let expected=if matches!(declared["version"].as_u64(),Some(2|3)) {&declared["initial_tools"]} else {&declared["tools"]};
        if expected!=actual || matches!(declared["version"].as_u64(),Some(2|3)) && declared["tools"]!=*registry {bail!("deployment tools differ from active Runtime catalog");}
        self.tools()?.subset(actual)?;Ok(())
    }
    pub(crate) fn plugin_sources(&self,paths:&[PathBuf],cancelled:&std::sync::atomic::AtomicBool)->Result<Vec<String>> {
        self.check()?;self.materials.plugin_sources(paths,cancelled)
    }
    fn input_paths(&self)->Result<std::collections::BTreeSet<PathBuf>> {
        let mut paths=self.materials.watch_paths();
        if let Some(grant)=&self.enrollment {paths.extend(grant.watch_paths()?);}
        paths.push(std::env::current_exe()?.canonicalize()?);
        let paths=paths.into_iter().collect::<std::collections::BTreeSet<_>>();
        if paths.len()>4096 {bail!("deployment input watch exceeds bound");}
        Ok(paths)
    }
    pub(crate) fn start_lease(&self,policy:&Value,check:&dyn Fn()->Result<()>)->Result<()> {
        if self.lease.borrow().is_some() {bail!("runtime lease already attempted");}
        let grant=self.enrollment.as_ref().context("runtime lease requires provisioned parent grant")?;
        self.check_integrity()?;
        let owner=lease::Owner::acquire(grant,policy,check)?;
        self.check_integrity()?;owner.live()?;
        *self.lease.borrow_mut()=Some(owner);Ok(())
    }
    fn check_peer_proof(&self)->Result<()> {
        if self.enrollment.as_ref().is_some_and(|grant|grant.requires_peer_proof()) && self.lease.borrow().is_none() {
            bail!("remote deployment has no authenticated profile-bound lease");
        }
        Ok(())
    }
    pub(crate) fn check(&self)->Result<()> {
        self.check_peer_proof()?;self.check_integrity()?;
        if let Some(owner)=self.lease.borrow().as_ref() {owner.live()?;}
        Ok(())
    }
    pub(crate) fn check_with_owner(&self,check:&dyn Fn()->Result<()>)->Result<()> {
        self.check_peer_proof()?;check()?;self.check_integrity()?;check()?;
        if let Some(owner)=self.lease.borrow_mut().as_mut() {
            owner.check(self.enrollment.as_ref().context("runtime lease grant unavailable")?,check)?;
            self.check_integrity()?;owner.live()?;
        }
        check()
    }
    fn check_integrity(&self)->Result<()> {
        self.workspace.check_root_identity(&self.root)?;
        let cached=self.cache.borrow();
        if !cached.is_empty() && cached.iter().all(|(path,expected)|stamp(path).is_ok_and(|actual|actual==*expected)) {return Ok(());}
        drop(cached);
        let paths=self.input_paths()?;
        let before=paths.iter().map(|path|Ok((path.clone(),stamp(path)?))).collect::<Result<Vec<_>>>()?;
        if let Some(grant)=&self.enrollment {grant.check()?;}
        self.materials.check()?;
        if self.input_paths()?!=paths {bail!("deployment input set changed during validation");}
        for (path,expected) in &before {if stamp(path)?!=*expected {bail!("deployment changed during validation");}}
        self.workspace.check_root_identity(&self.root)?;
        *self.cache.borrow_mut()=before;Ok(())
    }
}

pub(super) fn run(args:Vec<std::ffi::OsString>,initialize:bool)->Result<()> {
    if args.len()!=2 {bail!("usage: hrns coordinator-client[-init] PRIVATE_STATE_ROOT PRIVATE_CONFIG");}
    let result:Result<(Value,Vec<u8>)>=(|| {
        let root=Path::new(&args[0]).canonicalize()?;
        let client=Client::load(&root,Path::new(&args[1]))?;
        if initialize {Ok((client.initialize(&root)?,Vec::new()))} else {
            let (request,body)=super::frame()?;client.invoke(&root,&request,&body)
        }
    })();
    let result=result.map_err(|_|crate::err!("coordinator client refused or outcome unknown; no request retried"))?;
    super::output(&result.0,&result.1)
}

/// A forked child briefly shares a just-closed lock description between fork
/// and its close-on-exec exec, so an uncontended lock can appear held for a
/// moment. Retry for at most one second; a real concurrent owner still refuses.
fn lock_briefly(lock:&std::fs::File)->Result<()> {
    for _ in 0..50 {
        match lock.try_lock() {
            Ok(())=>return Ok(()),
            Err(std::fs::TryLockError::WouldBlock)=>std::thread::sleep(std::time::Duration::from_millis(20)),
            Err(error)=>return Err(error).context("coordinator client busy"),
        }
    }
    lock.try_lock().context("coordinator client busy")
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::os::unix::fs::PermissionsExt;
    #[test]
    fn installed_digest_refuses_executables_above_64_mib() {
        let directory=crate::supervisor::scoped::Directory::new().unwrap();
        let path=directory.0.join("installed");
        let file=std::fs::File::create(&path).unwrap();
        file.set_permissions(std::fs::Permissions::from_mode(0o500)).unwrap();
        file.set_len(64*1024*1024+1).unwrap();
        assert!(executable_digest(&path).is_err());
    }
    #[test]
    fn installed_digest_checks_bytes_and_refuses_shared_or_writable_executables() {
        let directory=crate::supervisor::scoped::Directory::new().unwrap();
        let path=directory.0.join("installed");std::fs::write(&path,b"synthetic installed bytes").unwrap();
        std::fs::set_permissions(&path,std::fs::Permissions::from_mode(0o500)).unwrap();
        assert_eq!(executable_digest(&path).unwrap(),digest(b"synthetic installed bytes"));
        std::fs::set_permissions(&path,std::fs::Permissions::from_mode(0o522)).unwrap();
        assert!(executable_digest(&path).is_err());
        std::fs::set_permissions(&path,std::fs::Permissions::from_mode(0o500)).unwrap();
        let linked=directory.0.join("linked");std::fs::hard_link(&path,&linked).unwrap();
        assert!(executable_digest(&path).is_err());assert!(executable_digest(&linked).is_err());
        assert_eq!(std::fs::read(&path).unwrap(),b"synthetic installed bytes");
    }
    #[test]
    fn installed_digest_refuses_symlinks_and_nonregular_files_without_blocking() {
        let directory=crate::supervisor::scoped::Directory::new().unwrap();
        let path=directory.0.join("installed");std::fs::write(&path,b"synthetic").unwrap();
        std::fs::set_permissions(&path,std::fs::Permissions::from_mode(0o500)).unwrap();
        let alias=directory.0.join("alias");std::os::unix::fs::symlink(&path,&alias).unwrap();
        assert!(executable_digest(&alias).is_err());assert!(executable_digest(&directory.0).is_err());
        let fifo=directory.0.join("fifo");let name=std::ffi::CString::new(fifo.as_os_str().as_encoded_bytes()).unwrap();
        assert_eq!(unsafe {libc::mkfifo(name.as_ptr(),0o500)},0);
        assert!(executable_digest(&fifo).is_err());
    }
}

