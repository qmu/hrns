//! Immutable private material generations. Publication is not enrollment authority.
use crate::error::{Context,Result};
use serde_json::{Value,json};
use sha2::{Digest,Sha256};
use std::{ffi::{CStr,CString},fs::{File,OpenOptions},io::{Read,Write,Seek,SeekFrom},
    os::{fd::{AsRawFd,FromRawFd},unix::fs::{MetadataExt,OpenOptionsExt,PermissionsExt}},
    path::{Path,PathBuf},sync::atomic::{AtomicBool,Ordering}};

const FILES:[&str;4]=["capabilities.json","actions.json","plugins-manifest.json","publication.json"];
fn open_dir(parent:&File,name:&CStr)->Result<File> {
    let fd=unsafe {libc::openat(parent.as_raw_fd(),name.as_ptr(),libc::O_RDONLY|libc::O_DIRECTORY|libc::O_NOFOLLOW|libc::O_CLOEXEC)};
    if fd<0 {return Err(std::io::Error::last_os_error().into());}
    Ok(unsafe {File::from_raw_fd(fd)})
}
fn absent(parent:&File,name:&CStr)->Result<()> {
    let mut info=std::mem::MaybeUninit::<libc::stat>::uninit();
    if unsafe {libc::fstatat(parent.as_raw_fd(),name.as_ptr(),info.as_mut_ptr(),libc::AT_SYMLINK_NOFOLLOW)}==0 {
        bail!("deployment destination already exists");
    }
    let error=std::io::Error::last_os_error();
    if error.kind()!=std::io::ErrorKind::NotFound {return Err(error.into());}
    Ok(())
}
fn exclusive_rename(parent:&File,from:&CStr,to:&CStr)->Result<()> {
    #[cfg(target_os="linux")]
    let status=unsafe {libc::syscall(libc::SYS_renameat2,parent.as_raw_fd(),from.as_ptr(),parent.as_raw_fd(),to.as_ptr(),libc::RENAME_NOREPLACE)};
    #[cfg(target_os="macos")]
    let status=unsafe {libc::renameatx_np(parent.as_raw_fd(),from.as_ptr(),parent.as_raw_fd(),to.as_ptr(),libc::RENAME_EXCL)};
    #[cfg(not(any(target_os="linux",target_os="macos")))]
    {let _=(parent,from,to);bail!("exclusive directory publication unsupported on this platform");}
    #[cfg(any(target_os="linux",target_os="macos"))]
    if status<0 {return Err(crate::err!("exclusive deployment publication refused: {}",std::io::Error::last_os_error()));}
    Ok(())
}
struct Stage<'a> {parent:&'a File,name:CString,dir:File,committed:bool}
impl<'a> Stage<'a> {
    fn new(parent:&'a File)->Result<Self> {
        let mut random=[0u8;16];File::open("/dev/urandom")?.read_exact(&mut random)?;
        let name=CString::new(format!(".hrns-enroll-{}",random.iter().map(|v|format!("{v:02x}")).collect::<String>()))?;
        if unsafe {libc::mkdirat(parent.as_raw_fd(),name.as_ptr(),0o700)}<0 {return Err(std::io::Error::last_os_error().into());}
        let dir=match open_dir(parent,&name) {
            Ok(dir)=>dir,
            Err(error)=>{unsafe {libc::unlinkat(parent.as_raw_fd(),name.as_ptr(),libc::AT_REMOVEDIR)};return Err(error);},
        };
        let stage=Self{parent,name,dir,committed:false};
        stage.dir.set_permissions(std::fs::Permissions::from_mode(0o700))?;
        Ok(stage)
    }
    fn write(&self,name:&str,bytes:&[u8])->Result<()> {
        let name=CString::new(name)?;
        let fd=unsafe {libc::openat(self.dir.as_raw_fd(),name.as_ptr(),
            libc::O_WRONLY|libc::O_CREAT|libc::O_EXCL|libc::O_NOFOLLOW|libc::O_CLOEXEC,0o600)};
        if fd<0 {return Err(std::io::Error::last_os_error().into());}
        let mut file=unsafe {File::from_raw_fd(fd)};
        file.set_permissions(std::fs::Permissions::from_mode(0o600))?;
        file.write_all(bytes)?;file.sync_all()?;Ok(())
    }
}
impl Drop for Stage<'_> {
    fn drop(&mut self) {
        if self.committed {return;}
        for name in FILES {
            if let Ok(name)=CString::new(name) {unsafe {libc::unlinkat(self.dir.as_raw_fd(),name.as_ptr(),0)};}
        }
        // Do not remove a directory substituted for our private staging name.
        if let (Ok(current),Ok(expected))=(open_dir(self.parent,&self.name).and_then(|f|Ok(f.metadata()?)),self.dir.metadata())
            && current.dev()==expected.dev() && current.ino()==expected.ino() {
            unsafe {libc::unlinkat(self.parent.as_raw_fd(),self.name.as_ptr(),libc::AT_REMOVEDIR)};
        }
    }
}

fn intent_name(name:&CStr)->Result<CString> {Ok(CString::new(format!(".hrns-publication-{}.json",name.to_str()?))?)}
fn private_file(parent:&File,name:&CStr)->Result<File> {
    let fd=unsafe {libc::openat(parent.as_raw_fd(),name.as_ptr(),libc::O_RDONLY|libc::O_NOFOLLOW|libc::O_NONBLOCK|libc::O_CLOEXEC)};
    if fd<0 {return Err(std::io::Error::last_os_error().into());}
    let file=unsafe {File::from_raw_fd(fd)};let meta=file.metadata()?;
    if !meta.is_file() || meta.nlink()!=1 || meta.uid()!=unsafe {libc::geteuid()} || meta.mode()&0o077!=0 {
        bail!("deployment record must be a private owned single-link regular file");
    }
    Ok(file)
}
fn read_record(parent:&File,name:&CStr,limit:usize)->Result<Value> {
    let mut file=private_file(parent,name)?;let before=file.metadata()?;
    if before.len()>limit as u64 {bail!("deployment record exceeds limit");}
    let mut bytes=Vec::new();Read::by_ref(&mut file).take(limit as u64+1).read_to_end(&mut bytes)?;
    let value=crate::controller::json::parse_bounded(&bytes,limit)?;
    if serde_json::to_vec(&value)?!=bytes {bail!("deployment record is not canonical");}
    let after=file.metadata()?;let named=private_file(parent,name)?.metadata()?;
    if before.dev()!=named.dev() || before.ino()!=named.ino() || before.len()!=after.len()
        || before.mtime()!=after.mtime() || before.mtime_nsec()!=after.mtime_nsec()
        || before.ctime()!=after.ctime() || before.ctime_nsec()!=after.ctime_nsec() {
        bail!("deployment record changed during observation");
    }
    Ok(value)
}
pub(crate) struct Destination {parent:File,parent_path:PathBuf,path:PathBuf,name:CString,intent:File}
impl Destination {
    pub(crate) fn prepare(path:&Path,workspace:&Path,plugins:&Path)->Result<Self> {
        if !path.is_absolute() || path.as_os_str().len().checked_add(1+"plugins-manifest.json".len()).is_none_or(|n|n>=4096) {
            bail!("deployment output must leave bounded paths for every material file");
        }
        let leaf=path.file_name().and_then(|v|v.to_str()).filter(|v|crate::storage::valid_name(v))
            .context("deployment generation name must be 1-80 ASCII letters, digits, hyphen or underscore")?;
        let parent_path=path.parent().context("deployment output parent missing")?;
        if parent_path.canonicalize()?!=parent_path {bail!("deployment output parent must be canonical");}
        if path.starts_with(workspace) || workspace.starts_with(path) || path.starts_with(plugins) || plugins.starts_with(path) {
            bail!("deployment output must not overlap workspace or plugin package");
        }
        let parent=OpenOptions::new().read(true).custom_flags(libc::O_DIRECTORY|libc::O_NOFOLLOW|libc::O_CLOEXEC).open(parent_path)?;
        let meta=parent.metadata()?;
        if meta.uid()!=unsafe {libc::geteuid()} || meta.mode()&0o077!=0 {bail!("deployment output parent must be private and owned by this user");}
        let name=CString::new(leaf)?;absent(&parent,&name)?;
        let record=intent_name(&name)?;
        let fd=unsafe {libc::openat(parent.as_raw_fd(),record.as_ptr(),
            libc::O_RDWR|libc::O_CREAT|libc::O_EXCL|libc::O_NOFOLLOW|libc::O_CLOEXEC,0o600)};
        if fd<0 {return Err(crate::err!("deployment attempt already reserved or unavailable: {}",std::io::Error::last_os_error()));}
        let intent=unsafe {File::from_raw_fd(fd)};
        if unsafe {libc::flock(intent.as_raw_fd(),libc::LOCK_EX|libc::LOCK_NB)}!=0 {bail!("deployment attempt lock unavailable");}
        intent.set_permissions(std::fs::Permissions::from_mode(0o600))?;
        let destination=Self{parent,parent_path:parent_path.to_owned(),path:path.to_owned(),name,intent};
        destination.record(&Value::Null)?;destination.parent.sync_all()?;destination.check()?;
        Ok(destination)
    }
    fn record(&self,publication:&Value)->Result<()> {
        let record=json!({"kind":"native_deployment_attempt_v1","version":1,"directory":self.path,"publication":publication});
        let mut file=&self.intent;file.set_len(0)?;file.seek(SeekFrom::Start(0))?;
        file.write_all(&serde_json::to_vec(&record)?)?;file.sync_all()?;Ok(())
    }
    fn check(&self)->Result<()> {
        let current=OpenOptions::new().read(true).custom_flags(libc::O_DIRECTORY|libc::O_NOFOLLOW|libc::O_CLOEXEC).open(&self.parent_path)?.metadata()?;
        let expected=self.parent.metadata()?;
        if self.parent_path.canonicalize()?!=self.parent_path || current.dev()!=expected.dev() || current.ino()!=expected.ino()
            || current.uid()!=unsafe {libc::geteuid()} || current.mode()&0o077!=0 {bail!("deployment output parent identity or privacy changed");}
        let current=private_file(&self.parent,&intent_name(&self.name)?)?.metadata()?;
        let expected=self.intent.metadata()?;
        if current.dev()!=expected.dev() || current.ino()!=expected.ino() {bail!("deployment attempt identity changed");}
        Ok(())
    }
    pub(crate) fn publish(&self,document:&Value,plugins:&Path,cancelled:&AtomicBool,check:impl FnOnce()->Result<()>)->Result<Value> {
        self.publish_steps(document,plugins,cancelled,check,||Ok(()))
    }
    fn publish_steps(&self,document:&Value,plugins:&Path,cancelled:&AtomicBool,check:impl FnOnce()->Result<()>,after_commit:impl FnOnce()->Result<()>)->Result<Value> {
        self.check()?;
        let root=plugins.to_str().context("plugin root is not UTF-8")?;
        let mut stage=Stage::new(&self.parent)?;let mut digests=json!({});
        for (field,file,kind) in [("capabilities","capabilities.json","capabilities_sha256"),
            ("actions","actions.json","actions_sha256"),("plugins_manifest","plugins-manifest.json","plugins_sha256")] {
            if cancelled.load(Ordering::Relaxed) {bail!("cancelled before deployment publication");}
            let bytes=serde_json::to_vec(document.get(field).context("deployment artifact missing")?)?;
            digests[kind]=json!(format!("{:x}",Sha256::digest(&bytes)));stage.write(file,&bytes)?;
        }
        let receipt=json!({"kind":"native_deployment_publication_v1","version":1,"directory":self.path,
            "materials":{"capabilities_sha256":{"path":self.path.join("capabilities.json")},
                "actions_sha256":{"path":self.path.join("actions.json")},
                "plugins_sha256":{"root":root,"manifest":self.path.join("plugins-manifest.json")}},"digests":digests});
        self.record(&receipt)?;self.parent.sync_all()?;
        stage.write("publication.json",&serde_json::to_vec(&receipt)?)?;stage.dir.sync_all()?;
        check()?;self.check()?;
        if cancelled.load(Ordering::Relaxed) {bail!("cancelled before deployment publication");}
        exclusive_rename(&self.parent,&stage.name,&self.name)?;stage.committed=true;
        // Any error after rename has an unknown publication outcome; preserve
        // the generation, never replace or automatically retry it.
        after_commit().map_err(|e|crate::err!("deployment publication outcome unknown after rename: {e}"))?;
        self.parent.sync_all().map_err(|e|crate::err!("deployment publication outcome unknown after rename: {e}"))?;
        self.check().map_err(|e|crate::err!("deployment publication outcome unknown after rename: {e}"))?;
        Ok(receipt)
    }
}

fn valid_receipt(receipt:&Value,path:&Path)->bool {
    let Some(root)=receipt["materials"]["plugins_sha256"]["root"].as_str() else {return false;};
    if root.len()>=4096 || !Path::new(root).is_absolute() {return false;}
    let Some(digests)=receipt["digests"].as_object() else {return false;};
    if digests.len()!=3 || ["capabilities_sha256","actions_sha256","plugins_sha256"].iter().any(|kind|
        digests.get(*kind).and_then(Value::as_str).is_none_or(|v|v.len()!=64 || !v.bytes().all(|b|b.is_ascii_digit() || (b'a'..=b'f').contains(&b)))) {return false;}
    receipt==&json!({"kind":"native_deployment_publication_v1","version":1,"directory":path,
        "materials":{"capabilities_sha256":{"path":path.join("capabilities.json")},
            "actions_sha256":{"path":path.join("actions.json")},
            "plugins_sha256":{"root":root,"manifest":path.join("plugins-manifest.json")}},"digests":digests})
}

/// Observe only this producer's material publication. No enrollment authority or replay.
pub(crate) fn status(path:&Path)->Result<Value> {Ok(inspect(path)?.0)}
pub(crate) fn verified_receipt(path:&Path)->Result<Value> {
    let (status,receipt)=inspect(path)?;
    if status["outcome"]!="applied" {bail!("deployment publication is not verified applied");}
    receipt.context("verified publication receipt missing")
}
fn inspect(path:&Path)->Result<(Value,Option<Value>)> {
    if !path.is_absolute() || path.as_os_str().len().checked_add(1+"plugins-manifest.json".len()).is_none_or(|n|n>=4096) {bail!("deployment status requires a bounded absolute path");}
    let leaf=path.file_name().and_then(|v|v.to_str()).filter(|v|crate::storage::valid_name(v)).context("invalid deployment generation name")?;
    let parent_path=path.parent().context("deployment parent missing")?;
    if parent_path.canonicalize()?!=parent_path {bail!("deployment parent must be canonical");}
    let parent=OpenOptions::new().read(true).custom_flags(libc::O_DIRECTORY|libc::O_NOFOLLOW|libc::O_CLOEXEC).open(parent_path)?;
    let expected=parent.metadata()?;
    if expected.uid()!=unsafe {libc::geteuid()} || expected.mode()&0o077!=0 {bail!("deployment parent must be private and owned");}
    let name=CString::new(leaf)?;let record=intent_name(&name)?;
    let mut verified=None;
    let mut observe=||->Result<&str> {
        let intent=private_file(&parent,&record)?;
        if unsafe {libc::flock(intent.as_raw_fd(),libc::LOCK_SH|libc::LOCK_NB)}!=0 {
            let error=std::io::Error::last_os_error();
            if error.kind()==std::io::ErrorKind::WouldBlock {return Ok("in_progress");}
            return Err(error.into());
        }
        let attempt=read_record(&parent,&record,32*1024)?;
        let current=private_file(&parent,&record)?.metadata()?;let locked=intent.metadata()?;
        if current.dev()!=locked.dev() || current.ino()!=locked.ino() {bail!("deployment attempt replaced");}
        if attempt.as_object().is_none_or(|v|v.len()!=4) || attempt["kind"]!="native_deployment_attempt_v1"
            || attempt["version"]!=1 || attempt["directory"]!=json!(path) || attempt.get("publication").is_none() {
            bail!("invalid deployment attempt");
        }
        let receipt=&attempt["publication"];
        if !receipt.is_null() && !valid_receipt(receipt,path) {bail!("invalid intended publication receipt");}
        // A reserved operation cannot be reissued through prepare, even after failure.
        if absent(&parent,&name).is_ok() {return Ok("not_applied");}
        if receipt.is_null() {return Ok("conflict");}
        let dir=match open_dir(&parent,&name) {Ok(dir)=>dir,Err(_)=>return Ok("conflict")};
        let meta=dir.metadata()?;
        if meta.uid()!=unsafe {libc::geteuid()} || meta.mode()&0o077!=0 {return Ok("conflict");}
        let actual=read_record(&dir,&CString::new("publication.json")?,32*1024)?;
        if &actual!=receipt {return Ok("conflict");}
        for (kind,file,limit) in [("capabilities_sha256","capabilities.json",1024*1024),
            ("actions_sha256","actions.json",1024*1024),("plugins_sha256","plugins-manifest.json",256*1024)] {
            let value=read_record(&dir,&CString::new(file)?,limit)?;
            let digest=format!("{:x}",Sha256::digest(serde_json::to_vec(&value)?));
            if receipt["digests"][kind]!=digest {return Ok("conflict");}
        }
        let named=open_dir(&parent,&name)?.metadata()?;
        if named.dev()!=meta.dev() || named.ino()!=meta.ino() {bail!("deployment generation replaced");}
        verified=Some(receipt.clone());Ok("applied")
    };
    let outcome=observe().unwrap_or("unknown");
    let current=OpenOptions::new().read(true).custom_flags(libc::O_DIRECTORY|libc::O_NOFOLLOW|libc::O_CLOEXEC).open(parent_path)?.metadata()?;
    let stable=parent_path.canonicalize()?==parent_path && current.dev()==expected.dev() && current.ino()==expected.ino()
        && current.uid()==expected.uid() && current.mode()&0o077==0;
    if !stable {verified=None;}
    Ok((json!({"kind":"native_deployment_publication_status_v1","version":1,"directory":path,
        "scope":"material_publication","outcome":if stable {outcome} else {"unknown"}}),verified))
}

/// Publish immutable private metadata without replacing any existing directory entry.
pub(crate) fn publish_private_file(path:&Path,bytes:&[u8],check:&dyn Fn()->Result<()>)->Result<()> {
    if !path.is_absolute() || path.as_os_str().len()>=4096 || bytes.len()>256*1024 {bail!("invalid private publication bounds");}
    let parent_path=path.parent().context("private publication parent missing")?;
    let leaf=path.file_name().and_then(|v|v.to_str()).filter(|v|!v.is_empty() && *v!="." && *v!=".." && v.len()<=255 && !v.chars().any(char::is_control))
        .context("invalid private publication name")?;
    if parent_path.canonicalize()?!=parent_path {bail!("private publication parent must be canonical");}
    let parent=OpenOptions::new().read(true).custom_flags(libc::O_DIRECTORY|libc::O_NOFOLLOW|libc::O_CLOEXEC).open(parent_path)?;
    let expected=parent.metadata()?;
    if expected.uid()!=unsafe{libc::geteuid()} || expected.mode()&0o077!=0 {bail!("private publication parent must be private and owned");}
    let stable=||->Result<()> {
        let current=OpenOptions::new().read(true).custom_flags(libc::O_DIRECTORY|libc::O_NOFOLLOW|libc::O_CLOEXEC).open(parent_path)?.metadata()?;
        if parent_path.canonicalize()?!=parent_path || current.dev()!=expected.dev() || current.ino()!=expected.ino()
            || current.uid()!=expected.uid() || current.mode()&0o077!=0 {bail!("private publication parent changed");}
        check()
    };
    stable()?;let leaf=CString::new(leaf)?;absent(&parent,&leaf)?;
    let mut random=[0u8;16];File::open("/dev/urandom")?.read_exact(&mut random)?;
    let temp=CString::new(format!(".hrns-registry-{}.tmp",random.iter().map(|v|format!("{v:02x}")).collect::<String>()))?;
    let fd=unsafe {libc::openat(parent.as_raw_fd(),temp.as_ptr(),libc::O_WRONLY|libc::O_CREAT|libc::O_EXCL|libc::O_NOFOLLOW|libc::O_CLOEXEC,0o600)};
    if fd<0 {return Err(std::io::Error::last_os_error().into());}
    let mut file=unsafe {File::from_raw_fd(fd)};let mut committed=false;
    let result=(||->Result<()> {
        file.set_permissions(std::fs::Permissions::from_mode(0o600))?;
        file.write_all(bytes)?;file.sync_all()?;stable()?;
        let named=private_file(&parent,&temp)?.metadata()?;let owned=file.metadata()?;
        if named.dev()!=owned.dev() || named.ino()!=owned.ino() || owned.len()!=bytes.len() as u64 {bail!("private registry stage changed");}
        exclusive_rename(&parent,&temp,&leaf)?;committed=true;
        parent.sync_all().map_err(|e|crate::err!("private registry publication outcome unknown after rename: {e}"))?;
        stable().map_err(|e|crate::err!("private registry publication outcome unknown after rename: {e}"))?;
        Ok(())
    })();
    if !committed && let (Ok(named),Ok(owned))=(private_file(&parent,&temp).and_then(|f|Ok(f.metadata()?)),file.metadata())
        && named.dev()==owned.dev() && named.ino()==owned.ino() {unsafe{libc::unlinkat(parent.as_raw_fd(),temp.as_ptr(),0)};}

    result
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::cell::Cell;
    fn fixture()->Value {json!({"capabilities":{"version":3},"actions":{"version":1},"plugins_manifest":{"version":1,"files":{}}})}
    fn no_stage(root:&Path)->bool {std::fs::read_dir(root).unwrap().all(|entry|
        !entry.unwrap().file_name().to_string_lossy().starts_with(".hrns-enroll-"))}
    #[test]
    fn private_registry_file_is_exclusive_and_preserves_racing_directory() {
        let directory=crate::supervisor::scoped::Directory::new().unwrap();let root=directory.0.canonicalize().unwrap();
        let path=root.join("registry.json");publish_private_file(&path,b"{}",&||Ok(())).unwrap();
        assert_eq!(std::fs::metadata(&path).unwrap().mode()&0o777,0o600);assert_eq!(std::fs::metadata(&path).unwrap().nlink(),1);
        assert!(publish_private_file(&path,b"changed",&||Ok(())).is_err());assert_eq!(std::fs::read(&path).unwrap(),b"{}");
        let race=root.join("race.json");let calls=Cell::new(0);let inode=Cell::new(0);
        let check=|| {calls.set(calls.get()+1);if calls.get()==2 {std::fs::create_dir(&race)?;inode.set(std::fs::metadata(&race)?.ino());}Ok(())};
        assert!(publish_private_file(&race,b"{}",&check).is_err());
        assert_eq!(std::fs::metadata(&race).unwrap().ino(),inode.get());assert!(std::fs::read_dir(&race).unwrap().next().is_none());
        assert!(std::fs::read_dir(&root).unwrap().all(|e|!e.unwrap().file_name().to_string_lossy().starts_with(".hrns-registry-")));
    }
    #[test]
    fn private_registry_post_rename_failure_preserves_bytes_and_precommit_failure_cleans_temp() {
        let directory=crate::supervisor::scoped::Directory::new().unwrap();let root=directory.0.canonicalize().unwrap();
        for failure in [2,3] {
            let path=root.join(format!("failure-{failure}.json"));let calls=Cell::new(0);
            let check=|| {calls.set(calls.get()+1);if calls.get()==failure {bail!("injected source or owner failure");}Ok(())};
            let error=publish_private_file(&path,b"{}",&check).unwrap_err();
            assert_eq!(path.exists(),failure==3);
            if failure==3 {assert!(error.to_string().contains("outcome unknown after rename"));assert_eq!(std::fs::read(&path).unwrap(),b"{}");}
        }
        assert!(std::fs::read_dir(&root).unwrap().all(|e|!e.unwrap().file_name().to_string_lossy().starts_with(".hrns-registry-")));
    }
    #[test]
    fn uncertain_commit_reconciles_without_republication_and_tampering_never_passes() {
        let directory=crate::supervisor::scoped::Directory::new().unwrap();let root=directory.0.canonicalize().unwrap();
        let path=root.join("generation");let plugins=root.join("plugins");
        assert_eq!(status(&path).unwrap()["outcome"],"unknown");
        let destination=Destination::prepare(&path,&root.join("workspace"),&plugins).unwrap();
        assert_eq!(status(&path).unwrap()["outcome"],"in_progress");
        let error=destination.publish_steps(&fixture(),&plugins,&AtomicBool::new(false),||Ok(()),||bail!("injected post-rename failure")).unwrap_err();
        assert!(error.to_string().contains("outcome unknown after rename"));assert!(path.is_dir());
        assert_eq!(status(&path).unwrap()["outcome"],"in_progress");
        drop(destination);
        // A process forked by a concurrent test briefly shares the intent descriptor
        // (and its flock) until exec closes it; "in_progress" is then the truthful answer.
        let mut outcome=status(&path).unwrap()["outcome"].clone();
        for _ in 0..100 {if outcome!="in_progress" {break;}std::thread::sleep(std::time::Duration::from_millis(10));
            outcome=status(&path).unwrap()["outcome"].clone();}
        assert_eq!(outcome,"applied");
        let artifact=path.join("actions.json");let original=std::fs::read(&artifact).unwrap();
        std::fs::write(&artifact,b"{}").unwrap();assert_eq!(status(&path).unwrap()["outcome"],"conflict");
        std::fs::write(&artifact,&original).unwrap();assert_eq!(status(&path).unwrap()["outcome"],"applied");
        std::fs::set_permissions(&artifact,std::fs::Permissions::from_mode(0o644)).unwrap();
        assert_eq!(status(&path).unwrap()["outcome"],"unknown");
        std::fs::set_permissions(&artifact,std::fs::Permissions::from_mode(0o600)).unwrap();
        std::fs::remove_file(&artifact).unwrap();std::os::unix::fs::symlink("publication.json",&artifact).unwrap();
        assert_eq!(status(&path).unwrap()["outcome"],"unknown");
        std::fs::write(root.join(".hrns-publication-generation.json"),b"{").unwrap();
        assert_eq!(status(&path).unwrap()["outcome"],"unknown");
    }
    #[test]
    fn failed_prepared_operation_stays_reserved_and_absence_is_not_a_replay_permit() {
        let directory=crate::supervisor::scoped::Directory::new().unwrap();let root=directory.0.canonicalize().unwrap();
        let path=root.join("failed");let plugins=root.join("plugins");
        let destination=Destination::prepare(&path,&root.join("workspace"),&plugins).unwrap();
        assert_eq!(status(&path).unwrap()["outcome"],"in_progress");drop(destination);
        assert_eq!(status(&path).unwrap()["outcome"],"not_applied");
        assert!(Destination::prepare(&path,&root.join("workspace"),&plugins).is_err());
        assert!(!path.exists());
        let record=root.join(".hrns-publication-failed.json");let bytes=std::fs::read(&record).unwrap();
        let mut invalid:Value=serde_json::from_slice(&bytes).unwrap();invalid["publication"]=json!("invalid");
        std::fs::write(&record,serde_json::to_vec(&invalid).unwrap()).unwrap();
        assert_eq!(status(&path).unwrap()["outcome"],"unknown");
        std::fs::write(&record,bytes).unwrap();
        std::fs::create_dir(&path).unwrap();assert_eq!(status(&path).unwrap()["outcome"],"conflict");
    }
    #[test]
    fn generation_is_private_canonical_and_never_replaces_existing_output() {
        let directory=crate::supervisor::scoped::Directory::new().unwrap();let root=directory.0.canonicalize().unwrap();
        let path=root.join("generation");let plugins=root.join("plugins");
        let destination=Destination::prepare(&path,&root.join("workspace"),&plugins).unwrap();
        let document=fixture();let cancelled=AtomicBool::new(false);
        let receipt=destination.publish(&document,&plugins,&cancelled,||Ok(())).unwrap();
        assert_eq!(std::fs::metadata(&path).unwrap().mode()&0o777,0o700);
        for name in FILES {assert_eq!(std::fs::metadata(path.join(name)).unwrap().mode()&0o777,0o600);}
        let bytes=std::fs::read(path.join("capabilities.json")).unwrap();
        assert_eq!(bytes,serde_json::to_vec(&document["capabilities"]).unwrap());
        assert_eq!(receipt["digests"]["capabilities_sha256"],format!("{:x}",Sha256::digest(&bytes)));
        assert_eq!(std::fs::read(path.join("publication.json")).unwrap(),serde_json::to_vec(&receipt).unwrap());
        assert!(Destination::prepare(&path,&root.join("workspace"),&plugins).is_err());
        assert_eq!(std::fs::read(path.join("capabilities.json")).unwrap(),bytes);assert!(no_stage(&root));
    }
    #[test]
    fn exclusive_commit_preserves_an_empty_directory_created_after_preflight() {
        let directory=crate::supervisor::scoped::Directory::new().unwrap();let root=directory.0.canonicalize().unwrap();
        let path=root.join("race");let plugins=root.join("plugins");let inode=Cell::new(0);
        let destination=Destination::prepare(&path,&root.join("workspace"),&plugins).unwrap();
        let error=destination.publish(&fixture(),&plugins,&AtomicBool::new(false),|| {
            std::fs::create_dir(&path)?;inode.set(std::fs::metadata(&path)?.ino());Ok(())
        }).unwrap_err();
        assert!(error.to_string().contains("exclusive deployment publication refused"));
        assert_eq!(std::fs::metadata(&path).unwrap().ino(),inode.get());
        assert!(std::fs::read_dir(&path).unwrap().next().is_none());assert!(no_stage(&root));
    }
    #[test]
    fn late_source_or_cancel_failure_leaves_no_visible_generation_or_stage() {
        let directory=crate::supervisor::scoped::Directory::new().unwrap();let root=directory.0.canonicalize().unwrap();
        let plugins=root.join("plugins");
        for name in ["source","cancel"] {
            let path=root.join(name);let cancelled=AtomicBool::new(false);
            let destination=Destination::prepare(&path,&root.join("workspace"),&plugins).unwrap();
            let error=destination.publish(&fixture(),&plugins,&cancelled,|| {
                let stage=std::fs::read_dir(&root)?.find_map(|entry|entry.ok().filter(|e|e.file_name().to_string_lossy().starts_with(".hrns-enroll-"))).unwrap();
                assert_eq!(std::fs::read_dir(stage.path())?.count(),4);
                if name=="source" {bail!("late source check failed");}
                cancelled.store(true,Ordering::Relaxed);Ok(())
            }).unwrap_err();
            assert!(error.to_string().contains(if name=="source" {"late source check failed"} else {"cancelled before deployment publication"}));
            assert!(!path.exists());assert!(no_stage(&root));
        }
    }
    #[test]
    fn replaced_private_parent_is_rejected_before_any_stage_write() {
        let directory=crate::supervisor::scoped::Directory::new().unwrap();let root=directory.0.canonicalize().unwrap();
        let parent=root.join("parent");std::fs::create_dir(&parent).unwrap();std::fs::set_permissions(&parent,std::fs::Permissions::from_mode(0o700)).unwrap();
        let destination=Destination::prepare(&parent.join("generation"),&root.join("workspace"),&root.join("plugins")).unwrap();
        std::fs::rename(&parent,root.join("old")).unwrap();std::fs::create_dir(&parent).unwrap();
        assert!(destination.publish(&fixture(),&root.join("plugins"),&AtomicBool::new(false),||Ok(())).is_err());
        assert!(std::fs::read_dir(&parent).unwrap().next().is_none());
        assert_eq!(std::fs::read_dir(root.join("old")).unwrap().count(),1);
    }
}
