//! Credential-directory access, compatible with the Python controller's flock.
use crate::error::{Context, Result};
use serde_json::Value;
use std::{
    ffi::CString,
    fs::{DirBuilder, File, OpenOptions},
    io::{Read, Seek, SeekFrom, Write},
    os::{
        fd::{AsRawFd, FromRawFd},
        unix::fs::{DirBuilderExt, MetadataExt, OpenOptionsExt, PermissionsExt},
    },
    path::{Component, Path},
    sync::atomic::{AtomicU64, Ordering},
};

const LIMIT: usize = 1024 * 1024;
const RECEIPT_JOURNAL: &str = "receipts.jsonl";
const RECEIPT_JOURNAL_LIMIT: u64 = 64 * 1024 * 1024;

fn receipt_name(leaf:&str)->bool {
    ["request-","wire-request-","input-layout-","settlement-","completion-","provider-error-"]
        .iter().any(|prefix|leaf.strip_prefix(prefix).and_then(|s|s.strip_suffix(".json"))
            .is_some_and(|number|!number.is_empty() && number.bytes().all(|b|b.is_ascii_digit())))
}

pub struct Store {
    directory: File,
    _lock: File,
}

/// Pins the exact pause inode observed under the credential lock; no secrets.
#[cfg(feature="native-oauth")]
pub(crate) struct PauseStamp { file:File, metadata:std::fs::Metadata }

impl Drop for Store {
    fn drop(&mut self) {
        // A concurrent fork may briefly retain the same open file description
        // until exec. Closing our FD alone would leave its flock held there.
        unsafe { libc::flock(self._lock.as_raw_fd(), libc::LOCK_UN); }
    }
}

fn name(leaf: &str) -> Result<CString> {
    let mut parts = Path::new(leaf).components();
    if leaf.len() > 80
        || !matches!(parts.next(), Some(Component::Normal(_)))
        || parts.next().is_some()
    {
        bail!("expected a single state filename");
    }
    Ok(CString::new(leaf)?)
}

fn open_at(directory: &File, leaf: &CString, flags: i32) -> std::io::Result<File> {
    let descriptor = unsafe {
        libc::openat(
            directory.as_raw_fd(),
            leaf.as_ptr(),
            flags | libc::O_CLOEXEC | libc::O_NOFOLLOW | libc::O_NONBLOCK,
            0o600,
        )
    };
    if descriptor < 0 {
        return Err(std::io::Error::last_os_error());
    }
    Ok(unsafe { File::from_raw_fd(descriptor) })
}

fn private_file(file: &File) -> Result<()> {
    let metadata = file.metadata()?;
    if !metadata.is_file()
        || metadata.nlink() != 1
        || metadata.uid() != unsafe { libc::geteuid() }
        || metadata.mode() & 0o077 != 0
    {
        bail!("unsafe credential file");
    }
    Ok(())
}

impl Store {
    pub fn open(path: &Path) -> Result<Self> {
        if unsafe { libc::getuid() != libc::geteuid() || libc::getgid() != libc::getegid() } {
            bail!("set-id execution is unsupported");
        }
        DirBuilder::new().recursive(true).mode(0o700).create(path)?;
        let directory = OpenOptions::new()
            .read(true)
            .custom_flags(libc::O_DIRECTORY | libc::O_NOFOLLOW | libc::O_CLOEXEC)
            .open(path)?;
        let metadata = directory.metadata()?;
        if metadata.uid() != unsafe { libc::geteuid() } || metadata.mode() & 0o077 != 0 {
            bail!("credential directory must be private and owned by this user");
        }
        let lock = open_at(&directory, &name("lock")?, libc::O_RDWR | libc::O_CREAT)?;
        private_file(&lock)?;
        // Concurrent agents share one sign-in: the lock is held only while loading
        // or refreshing credentials, so wait briefly instead of failing the request.
        let wait = if cfg!(test) { std::time::Duration::from_millis(1000) } else { std::time::Duration::from_secs(30) };
        let deadline = std::time::Instant::now() + wait;
        while unsafe { libc::flock(lock.as_raw_fd(), libc::LOCK_EX | libc::LOCK_NB) } != 0 {
            if std::io::Error::last_os_error().raw_os_error() != Some(libc::EWOULDBLOCK)
                || std::time::Instant::now() >= deadline
            {
                bail!("credential directory is busy");
            }
            std::thread::sleep(std::time::Duration::from_millis(20));
        }
        Ok(Self {
            directory,
            _lock: lock,
        })
    }

    pub fn load(&self, leaf: &str) -> Result<Option<Value>> {
        let file = match open_at(&self.directory, &name(leaf)?, libc::O_RDONLY) {
            Ok(file) => file,
            Err(error) if error.kind() == std::io::ErrorKind::NotFound => {
                return if receipt_name(leaf) {self.load_receipt(leaf)} else {Ok(None)};
            },
            Err(error) => return Err(error.into()),
        };
        private_file(&file)?;
        let mut data = Vec::new();
        file.take((LIMIT + 1) as u64).read_to_end(&mut data)?;
        if data.len() > LIMIT {
            bail!("credential file exceeds limit");
        }
        #[cfg(feature = "native-oauth")]
        let value = crate::controller::json::parse(&data)?;
        #[cfg(not(feature = "native-oauth"))]
        let value = crate::json_bounds::parse(&data)?;
        Ok(Some(value))
    }

    fn load_receipt(&self,leaf:&str)->Result<Option<Value>> {
        Ok(self.read_receipt_journal()?.into_iter().filter(|(name,_)|name==leaf)
            .map(|(_,value)|value).next_back())
    }

    pub fn validate_receipts(&self)->Result<()> {
        self.read_receipt_journal().map(|_|())
    }

    fn read_receipt_journal(&self)->Result<Vec<(String,Value)>> {
        let file=match open_at(&self.directory,&name(RECEIPT_JOURNAL)?,libc::O_RDONLY) {
            Ok(file)=>file,
            Err(error) if error.kind()==std::io::ErrorKind::NotFound=>return Ok(Vec::new()),
            Err(error)=>return Err(error.into()),
        };
        private_file(&file)?;
        let mut data=Vec::new();file.take(RECEIPT_JOURNAL_LIMIT+1).read_to_end(&mut data)?;
        if data.len() as u64>RECEIPT_JOURNAL_LIMIT || data.last().is_some_and(|b|*b!=b'\n') {
            bail!("receipt journal exceeds limit or ends with an incomplete record");
        }
        let mut records=Vec::new();
        for line in data.split(|b|*b==b'\n').filter(|line|!line.is_empty()) {
            if records.len()>=65536 {bail!("receipt journal record limit reached");}
            #[cfg(feature = "native-oauth")]
            let record=crate::controller::json::parse(line)?;
            #[cfg(not(feature = "native-oauth"))]
            let record=crate::json_bounds::parse(line)?;
            let name=record["name"].as_str().context("invalid receipt journal name")?;
            if record.as_object().is_none_or(|fields|fields.len()!=2)
                || !receipt_name(name) || !record.get("value").is_some_and(Value::is_object) {
                bail!("invalid receipt journal record");
            }
            records.push((name.to_owned(),record["value"].clone()));
        }
        Ok(records)
    }

    /// One durable append for a content-free inference receipt. A torn tail
    /// blocks later appends instead of making an incomplete request look settled.
    pub fn append_receipt(&self,leaf:&str,value:&Value)->Result<()> {
        if !receipt_name(leaf) || !value.is_object() {bail!("invalid receipt");}
        let record=serde_json::to_vec(&serde_json::json!({"name":leaf,"value":value}))?;
        if record.len()>LIMIT {bail!("receipt exceeds limit");}
        crate::json_bounds::preflight(&record,LIMIT)?;
        let journal=name(RECEIPT_JOURNAL)?;
        let existed=match open_at(&self.directory,&journal,libc::O_RDONLY) {
            Ok(file)=>{private_file(&file)?;true},
            Err(error) if error.kind()==std::io::ErrorKind::NotFound=>false,
            Err(error)=>return Err(error.into()),
        };
        let mut file=open_at(&self.directory,&journal,libc::O_RDWR|libc::O_CREAT|libc::O_APPEND)?;
        private_file(&file)?;
        let size=file.metadata()?.len();
        if size.checked_add(record.len() as u64+1).is_none_or(|n|n>RECEIPT_JOURNAL_LIMIT) {
            bail!("receipt journal limit reached");
        }
        if size>0 {
            file.seek(SeekFrom::End(-1))?;
            let mut tail=[0];file.read_exact(&mut tail)?;
            if tail!=[b'\n'] {bail!("receipt journal has an incomplete record");}
        }
        file.write_all(&record)?;file.write_all(b"\n")?;file.sync_all()?;
        if !existed {self.directory.sync_all()?;}
        Ok(())
    }

    #[cfg(feature="native-oauth")]
    pub(crate) fn pause_stamp(&self)->Result<Option<PauseStamp>> {
        let file=match open_at(&self.directory,&name("inference-pause.json")?,libc::O_RDONLY) {
            Ok(file)=>file,Err(e) if e.kind()==std::io::ErrorKind::NotFound=>return Ok(None),Err(e)=>return Err(e.into()),
        };
        private_file(&file)?;let metadata=file.metadata()?;
        if metadata.len()>4096 {bail!("usage pause exceeds bound");}
        let mut data=Vec::new();(&file).take(4097).read_to_end(&mut data)?;
        match crate::controller::json::parse(&data)?["paused"].as_bool() {
            Some(false)=>Ok(None),Some(true)=>Ok(Some(PauseStamp{file,metadata})),None=>Err(crate::err!("invalid usage pause")),
        }
    }
    #[cfg(feature="native-oauth")]
    pub(crate) fn clear_unchanged_pause(&self,stamp:&PauseStamp)->Result<bool> {
        let current=match open_at(&self.directory,&name("inference-pause.json")?,libc::O_RDONLY) {
            Ok(file)=>file,Err(e) if e.kind()==std::io::ErrorKind::NotFound=>return Ok(false),Err(e)=>return Err(e.into()),
        };
        private_file(&current)?;let now=current.metadata()?;let old=&stamp.metadata;
        // Retaining stamp.file prevents inode reuse; timestamps also reject in-place edits.
        let _pin=&stamp.file;
        if now.dev()!=old.dev() || now.ino()!=old.ino() || now.len()!=old.len()
            || now.ctime()!=old.ctime() || now.ctime_nsec()!=old.ctime_nsec()
            || now.mtime()!=old.mtime() || now.mtime_nsec()!=old.mtime_nsec() {return Ok(false);}
        self.save("inference-pause.json",&serde_json::json!({"paused":false}))?;Ok(true)
    }

    #[cfg(feature = "native-oauth")]
    pub fn remove(&self, leaf: &str) -> Result<()> {
        if leaf == "lock" { bail!("cannot remove the credential lock"); }
        let leaf = name(leaf)?;
        let file = match open_at(&self.directory, &leaf, libc::O_RDONLY) {
            Ok(file) => file,
            Err(error) if error.kind() == std::io::ErrorKind::NotFound => return Ok(()),
            Err(error) => return Err(error.into()),
        };
        private_file(&file)?;
        if unsafe { libc::unlinkat(self.directory.as_raw_fd(), leaf.as_ptr(), 0) } != 0 {
            return Err(std::io::Error::last_os_error().into());
        }
        self.directory.sync_all()?;
        Ok(())
    }

    pub fn save(&self, leaf: &str, value: &Value) -> Result<()> {
        if leaf == "lock" {
            bail!("cannot replace the credential lock");
        }
        let leaf = name(leaf)?;
        // Reject an unsafe existing leaf before replacement; never follow it.
        match open_at(&self.directory, &leaf, libc::O_RDONLY) {
            Ok(file) => private_file(&file)?,
            Err(error) if error.kind() == std::io::ErrorKind::NotFound => (),
            Err(error) => return Err(error.into()),
        }
        let data = serde_json::to_vec(value)?;
        if data.len() > LIMIT {
            bail!("credential file exceeds limit");
        }
        crate::json_bounds::preflight(&data,LIMIT)?;
        static SEQUENCE: AtomicU64 = AtomicU64::new(0);
        let mut temporary = None;
        for _ in 0..128 {
            let leaf = name(&format!(
                ".native-{}-{}.tmp",
                std::process::id(),
                SEQUENCE.fetch_add(1, Ordering::Relaxed)
            ))?;
            match open_at(
                &self.directory,
                &leaf,
                libc::O_WRONLY | libc::O_CREAT | libc::O_EXCL,
            ) {
                Ok(file) => {
                    temporary = Some((leaf, file));
                    break;
                }
                Err(error) if error.kind() == std::io::ErrorKind::AlreadyExists => (),
                Err(error) => return Err(error.into()),
            }
        }
        let (temporary, mut file) = temporary.context("credential temporary file collisions")?;
        let result = (|| -> Result<()> {
            file.set_permissions(std::fs::Permissions::from_mode(0o600))?;
            file.write_all(&data)?;
            file.sync_all()?;
            if unsafe {
                libc::renameat(
                    self.directory.as_raw_fd(),
                    temporary.as_ptr(),
                    self.directory.as_raw_fd(),
                    leaf.as_ptr(),
                )
            } != 0
            {
                return Err(std::io::Error::last_os_error().into());
            }
            self.directory.sync_all()?;
            Ok(())
        })();
        unsafe {
            libc::unlinkat(self.directory.as_raw_fd(), temporary.as_ptr(), 0);
        }
        result
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;
    use std::{fs, os::unix::fs::symlink, path::PathBuf};

    struct Tree(PathBuf);
    impl Tree {
        fn new() -> Self {
            static NEXT: AtomicU64 = AtomicU64::new(0);
            let root = std::env::temp_dir().join(format!(
                "hrns-native-store-{}-{}",
                std::process::id(),
                NEXT.fetch_add(1, Ordering::Relaxed)
            ));
            DirBuilder::new().mode(0o700).create(&root).unwrap();
            Self(root)
        }
    }
    impl Drop for Tree {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }

    #[test]
    fn receipt_journal_is_durable_and_torn_tail_blocks_false_recovery() {
        let tree=Tree::new();let run=tree.0.join("run");
        let store=Store::open(&run).unwrap();
        store.append_receipt("request-1.json",&json!({"request_number":1})).unwrap();
        store.append_receipt("settlement-1.json",&json!({"tokens":7})).unwrap();
        assert!(!run.join("request-1.json").exists());
        assert_eq!(store.load("request-1.json").unwrap().unwrap()["request_number"],1);
        drop(store);
        let reopened=Store::open(&run).unwrap();
        assert_eq!(reopened.load("settlement-1.json").unwrap().unwrap()["tokens"],7);
        fs::OpenOptions::new().append(true).open(run.join(RECEIPT_JOURNAL)).unwrap()
            .write_all(b"{\"name\":\"completion-1.json\"").unwrap();
        assert!(reopened.validate_receipts().is_err());
        assert!(reopened.load("request-1.json").is_err());
        assert!(reopened.append_receipt("completion-1.json",&json!({"done":true})).is_err());
    }

    #[test]
    fn concurrent_opener_waits_for_a_brief_holder() {
        let tree = Tree::new();
        let auth = tree.0.join("auth");
        let held = Store::open(&auth).unwrap();
        let release = std::thread::spawn(move || {
            std::thread::sleep(std::time::Duration::from_millis(150));
            drop(held);
        });
        assert!(Store::open(&auth).is_ok());
        release.join().unwrap();
    }

    #[test]
    fn lock_and_atomic_private_writes_survive_directory_replacement() {
        let tree = Tree::new();
        let auth = tree.0.join("auth");
        let store = Store::open(&auth).unwrap();
        assert!(Store::open(&auth).is_err());
        store
            .save("account.json", &json!({"synthetic":"initial"}))
            .unwrap();
        assert_eq!(
            fs::metadata(auth.join("account.json")).unwrap().mode() & 0o777,
            0o600
        );
        assert!(store.save("lock", &json!({})).is_err());
        assert!(Store::open(&auth).is_err());
        let parked = tree.0.join("parked");
        fs::rename(&auth, &parked).unwrap();
        let outside = tree.0.join("outside");
        DirBuilder::new().mode(0o700).create(&outside).unwrap();
        fs::write(outside.join("account.json"), "outside-canary").unwrap();
        symlink(&outside, &auth).unwrap();
        store
            .save("account.json", &json!({"synthetic":"updated"}))
            .unwrap();
        assert_eq!(
            store.load("account.json").unwrap(),
            Some(json!({"synthetic":"updated"}))
        );
        assert_eq!(
            fs::read_to_string(outside.join("account.json")).unwrap(),
            "outside-canary"
        );
        assert!(Store::open(&auth).is_err());
    }

    #[test]
    fn unsafe_leaf_types_and_permissions_never_modify_the_target() {
        let tree = Tree::new();
        let auth = tree.0.join("auth");
        let store = Store::open(&auth).unwrap();
        let outside = tree.0.join("canary");
        fs::write(&outside, "synthetic-canary").unwrap();
        fs::set_permissions(&outside, fs::Permissions::from_mode(0o600)).unwrap();
        let leaf = auth.join("account.json");
        for hard in [false, true] {
            if hard {
                fs::hard_link(&outside, &leaf).unwrap();
            } else {
                symlink(&outside, &leaf).unwrap();
            }
            assert!(store.load("account.json").is_err());
            assert!(store.save("account.json", &json!({"bad":true})).is_err());
            assert_eq!(fs::read_to_string(&outside).unwrap(), "synthetic-canary");
            fs::remove_file(&leaf).unwrap();
        }
        let c_leaf = CString::new(leaf.to_str().unwrap()).unwrap();
        assert_eq!(unsafe { libc::mkfifo(c_leaf.as_ptr(), 0o600) }, 0);
        assert!(store.load("account.json").is_err());
        assert!(store.save("account.json", &json!({})).is_err());
        fs::remove_file(&leaf).unwrap();
        fs::write(&leaf, "{}").unwrap();
        fs::set_permissions(&leaf, fs::Permissions::from_mode(0o644)).unwrap();
        assert!(store.load("account.json").is_err());
        assert!(store.save("account.json", &json!({})).is_err());
        assert!(store.save("../canary", &json!({})).is_err());
    }

    #[test]
    fn dropping_owner_unlocks_even_if_a_fork_inherited_its_descriptor() {
        let tree=Tree::new();let directory=tree.0.join("budget");
        let owner=Store::open(&directory).unwrap();
        let inherited=owner._lock.try_clone().unwrap();
        assert!(Store::open(&directory).is_err());
        drop(owner);
        let successor=Store::open(&directory).unwrap();
        assert!(Store::open(&directory).is_err());
        drop(inherited);
        assert!(Store::open(&directory).is_err());
        drop(successor);
        assert!(Store::open(&directory).is_ok());
    }

    #[test]
    fn bounded_records_and_private_directory_are_required() {
        let tree = Tree::new();
        let auth = tree.0.join("auth");
        let store = Store::open(&auth).unwrap();
        assert!(store.load("account.json").unwrap().is_none());
        assert!(
            store
                .save("account.json", &json!({"large":"x".repeat(LIMIT)}))
                .is_err()
        );
        assert!(!auth.join("account.json").exists());
        fs::write(auth.join("account.json"), " ".repeat(LIMIT + 1)).unwrap();
        fs::set_permissions(auth.join("account.json"), fs::Permissions::from_mode(0o600)).unwrap();
        assert!(store.load("account.json").is_err());
        drop(store);
        fs::set_permissions(&auth, fs::Permissions::from_mode(0o755)).unwrap();
        assert!(Store::open(&auth).is_err());
    }
}
