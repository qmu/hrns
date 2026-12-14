use crate::error::{Context, Result};
use serde_json::Value;
use std::{
    cell::RefCell,
    collections::BTreeMap,
    fs::{File, OpenOptions},
    io::{Read, Write},
    os::unix::fs::FileExt,
    path::Path,
};

#[cfg(feature = "standard")]
mod history;
pub(crate) mod child_usage;
pub(crate) mod event_owner;
#[cfg(feature = "full")]
mod checkpoint;

pub const STATE_LIMIT: usize = 2 * 1024 * 1024;
const LOG_LIMIT: u64 = 16 * 1024 * 1024;
/// `metrics.jsonl` keeps roughly the newest half when it passes this size.
pub(crate) const METRICS_LIMIT: u64 = 4 * 1024 * 1024;

pub struct Storage {
    dir: Option<crate::confined::Confined>,
    _lock: Option<File>,
    _workspace_lock: Option<File>,
    shared_workspace_lock: std::cell::Cell<bool>,
    memory: RefCell<BTreeMap<String, Vec<u8>>>,
    transient_session: Option<String>,
    // One pinned inode, not an unbounded per-session cache.
    last_event_file: RefCell<Option<(String, File)>>,
    #[cfg(feature = "full")]
    checkpoint_session: Option<String>,
    #[cfg(feature = "full")]
    last_checkpoint: RefCell<Option<(String, u64, u64)>>,
}

#[cfg(feature = "full")]
pub(crate) fn session_has_conversation(file: &File) -> bool {
    session_first_prompt(file).is_some()
}

/// The first line of the first request in a conversation, at most 80 characters.
pub(crate) fn session_first_prompt(file: &File) -> Option<String> {
    use std::io::{BufRead, BufReader};

    let mut reader = BufReader::new(file);
    let mut line = Vec::new();
    let mut scanned = 0;
    loop {
        line.clear();
        let mut record = Read::by_ref(&mut reader).take(STATE_LIMIT as u64);
        if record.read_until(b'\n', &mut line).is_err() || !line.ends_with(b"\n") {
            return None;
        }
        let first = scanned == 0;
        scanned += line.len();
        let parsed = crate::json_bounds::parse(&line).ok();
        let event = parsed.as_ref().map(|value| value.get("event").unwrap_or(value));
        if let Some(text) = event.filter(|event| event["type"] == "user").and_then(|event| event["text"].as_str()) {
            let line = text.lines().map(str::trim).find(|line| !line.is_empty()).unwrap_or("");
            let mut title: String = line.chars().take(80).collect();
            if line.chars().nth(80).is_some() {
                title.push('…');
            }
            return Some(title);
        }
        // Finish a whole event that starts inside the usual search window.
        // The journal writer places the first user event immediately after run_start.
        let first_definition = first && event.is_some_and(|event| event["type"] == "run_start");
        if scanned >= 64 * 1024 && !first_definition {
            return None;
        }
    }
}

pub fn valid_name(name: &str) -> bool {
    !name.is_empty()
        && name.len() <= 80
        && name
            .bytes()
            .all(|c| c.is_ascii_alphanumeric() || c == b'-' || c == b'_')
}

pub(crate) fn valid_session(name: &str) -> bool {
    valid_name(name) && name.len() <= 48
        && !matches!(name, "memory" | "metrics" | "witness" | "mcp-tools"
            | "mcp-cache" | "mcp-sessions" | "mcp-origins" | "mcp-turn-input")
}

pub fn read_bounded(path: &Path, limit: usize) -> Result<String> {
    use std::os::unix::fs::OpenOptionsExt;
    // Opening a FIFO must not block before the regular-file check.
    let file = OpenOptions::new()
        .read(true)
        .custom_flags(libc::O_NONBLOCK)
        .open(path)?;
    if !file.metadata()?.is_file() {
        bail!("expected a regular file");
    }
    let mut data = Vec::new();
    file.take(limit as u64 + 1).read_to_end(&mut data)?;
    if data.len() > limit {
        bail!("file exceeds {} byte limit: {}", limit, path.display());
    }
    String::from_utf8(data).context("file is not UTF-8 text")
}

impl Storage {
    #[cfg(feature = "full")]
    pub fn load_snapshot(root: &Path, key: &str) -> Result<Option<Value>> {
        crate::task_roots::check(root)?;
        if !valid_name(key) {
            bail!("invalid state key");
        }
        let dir = crate::confined::Confined::private_state_existing(root)?;
        event_owner::check(&dir)?;
        let name = format!("{key}.json");
        Self::load_file(&dir, &name)
    }

    fn load_file(dir: &crate::confined::Confined, name: &str) -> Result<Option<Value>> {
        let file = match dir.private_file(name, libc::O_RDONLY) {
            Ok(file) => file,
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(None),
            Err(e) => return Err(e.into()),
        };
        #[cfg(feature = "full")]
        if checkpoint::recognized(&file)? {
            return checkpoint::load(&file);
        }
        let mut data = Vec::new();
        file.take(STATE_LIMIT as u64 + 1).read_to_end(&mut data)?;
        if data.len() > STATE_LIMIT {
            bail!("state exceeds byte limit");
        }
        Ok(Some(crate::json_bounds::parse(&data)?))
    }

    pub fn workspace_lock_copy(&self) -> Result<File> {
        let copy = self._workspace_lock.as_ref().context("workspace lock unavailable to tool-only runtime")?.try_clone()?;
        self.shared_workspace_lock.set(true);
        Ok(copy)
    }
    pub fn open(root: &Path) -> Result<Self> {
        let workspace_lock = crate::confined::Confined::open(root)?.workspace_lock()?;
        Self::open_durable(root, workspace_lock, false)
    }

    pub fn open_with_workspace_lock(root: &Path, workspace_lock: File) -> Result<Self> {
        Self::open_durable(root, workspace_lock, true)
    }

    fn open_durable(root: &Path, workspace_lock: File, shared: bool) -> Result<Self> {
        crate::task_roots::check(root)?;
        let dir = crate::confined::Confined::private_state(root)?;
        let lock = dir.private_file("lock", libc::O_RDWR | libc::O_CREAT)?;
        lock.try_lock()
            .context("another hrns process is using this workspace")?;
        event_owner::check(&dir)?;
        Ok(Self {
            dir: Some(dir),
            _lock: Some(lock),
            _workspace_lock: Some(workspace_lock),
            shared_workspace_lock: std::cell::Cell::new(shared),
            memory: RefCell::default(),
            transient_session: None,
            last_event_file: RefCell::default(),
            #[cfg(feature = "full")]
            checkpoint_session: None,
            #[cfg(feature = "full")]
            last_checkpoint: RefCell::default(),
        })
    }

    pub fn ephemeral(root: &Path, session: &str, inherited_lock: Option<i32>) -> Result<Self> {
        crate::task_roots::check(root)?;
        let confined = crate::confined::Confined::open(root)?;
        let workspace_lock = match inherited_lock {
            Some(fd) => confined.inherited_workspace_lock(fd)?,
            None => confined.workspace_lock()?,
        };
        event_owner::check_root(root)?;
        Ok(Self {
            dir: None,
            _lock: None,
            _workspace_lock: Some(workspace_lock),
            shared_workspace_lock: std::cell::Cell::new(inherited_lock.is_some()),
            memory: RefCell::default(),
            transient_session: Some(session.to_owned()),
            last_event_file: RefCell::default(),
            #[cfg(feature = "full")]
            checkpoint_session: None,
            #[cfg(feature = "full")]
            last_checkpoint: RefCell::default(),
        })
    }

    #[cfg(feature = "full")]
    pub(crate) fn workspace_mcp(session: &str) -> Self {
        Self {
            dir: None,
            _lock: None,
            _workspace_lock: None,
            shared_workspace_lock: std::cell::Cell::new(false),
            memory: RefCell::default(),
            transient_session: Some(session.to_owned()),
            last_event_file: RefCell::default(),
            checkpoint_session: None,
            last_checkpoint: RefCell::default(),
        }
    }

    fn name(&self, key: &str, suffix: &str) -> Result<String> {
        if !valid_name(key) {
            bail!("invalid state key");
        }
        Ok(format!("{key}.{suffix}"))
    }

    /// Strict parent lifecycle reads preserve duplicate-key and concurrent-write rejection in either format.
    #[cfg(feature = "full")]
    pub(crate) fn load_goal(&self, key: &str) -> Result<Value> {
        use std::os::unix::fs::MetadataExt;
        let dir=self.dir.as_ref().context("goal needs durable native session storage")?;
        let mut file=dir.private_file(&self.name(key,"json")?,libc::O_RDONLY)?;
        let before=file.metadata()?;
        let result=if checkpoint::recognized(&file)? {
            if before.len()>checkpoint::FILE_LIMIT {bail!("native goal checkpoint exceeds its bound");}
            checkpoint::load_with(&file, |data| crate::controller::json::parse_bounded(data,STATE_LIMIT))?
                .context("native goal checkpoint has no committed state")?
        } else {
            let mut data=Vec::new();
            (&mut file).take(STATE_LIMIT as u64+1).read_to_end(&mut data)?;
            if data.len()>STATE_LIMIT || before.len()!=data.len() as u64 {bail!("native goal session exceeds its bound");}
            crate::controller::json::parse_bounded(&data,STATE_LIMIT)?
        };
        let after=file.metadata()?;
        if before.len()!=after.len()
            || before.mtime()!=after.mtime() || before.mtime_nsec()!=after.mtime_nsec()
            || before.ctime()!=after.ctime() || before.ctime_nsec()!=after.ctime_nsec()
            || before.nlink()!=1 || after.nlink()!=1 {
            bail!("native goal session changed or exceeded its bound");
        }
        Ok(result)
    }

    pub fn load(&self, key: &str) -> Result<Option<Value>> {
        let name = self.name(key, "json")?;
        let Some(dir) = &self.dir else {
            return self
                .memory
                .borrow()
                .get(key)
                .map(|data| crate::json_bounds::parse(data))
                .transpose();
        };
        Self::load_file(dir, &name)
    }

    #[cfg(feature = "full")]
    pub(crate) fn use_checkpoint_slots(&mut self, session: &str) {
        self.checkpoint_session = Some(session.to_owned());
    }

    #[cfg(feature = "full")]
    fn save_checkpoint(&self, dir: &crate::confined::Confined, name: &str, file: &File, data: &[u8], initialized: bool) -> Result<()> {
        use std::os::unix::fs::MetadataExt;
        let metadata = file.metadata()?;
        let mut previous = self.last_checkpoint.borrow_mut();
        let known = previous.take().is_some_and(|(saved, dev, ino)|
            saved == name && dev == metadata.dev() && ino == metadata.ino());
        if !initialized && !known {
            // A previous writer may have stopped between writing its seal and
            // syncing it. Stabilize the current checkpoint before reusing
            // the older slot, and fail closed on a corrupt committed payload.
            checkpoint::load(file)?;
            file.sync_all()?;
        }
        let capacity = checkpoint::capacity(file)?;
        if data.len() > capacity {
            let replacement = dir.write_private_file(name, &checkpoint::grow(file, data, capacity)?)?;
            let committed = replacement.metadata()?;
            *previous = Some((name.to_owned(), committed.dev(), committed.ino()));
            return Ok(());
        }
        checkpoint::save(file, data, capacity)?;
        *previous = Some((name.to_owned(), metadata.dev(), metadata.ino()));
        Ok(())
    }

    pub fn save(&self, key: &str, value: &Value) -> Result<()> {
        let name = self.name(key, "json")?;
        // The active Lua state is already in memory. Do not duplicate every turn.
        if self.transient_session.as_deref() == Some(key) {
            return Ok(());
        }
        let data = serde_json::to_vec(value)?;
        let limit = if key == "memory" {
            32 * 1024
        } else {
            STATE_LIMIT
        };
        if data.len() > limit {
            bail!("state exceeds {limit} bytes");
        }
        crate::json_bounds::preflight(&data,limit)?;
        let Some(dir) = &self.dir else {
            let mut memory = self.memory.borrow_mut();
            let retained: usize = memory
                .iter()
                .filter(|(k, _)| k.as_str() != key)
                .map(|(k, v)| k.len() + v.len())
                .sum();
            if retained + key.len() + data.len() > STATE_LIMIT
                || (!memory.contains_key(key) && memory.len() >= 256)
            {
                bail!("ephemeral artifacts reached 2 MiB / 256 key quota");
            }
            memory.insert(key.to_owned(), data);
            return Ok(());
        };
        if key.starts_with("artifact-") {
            let mut bytes = data.len() as u64;
            let mut count = 1;
            for entry in dir.names(4096)? {
                let name = entry.to_string_lossy();
                if name.starts_with("artifact-")
                    && name.ends_with(".json")
                    && name != format!("{key}.json")
                {
                    count += 1;
                    bytes += dir.private_file(&name, libc::O_RDONLY)?.metadata()?.len();
                }
            }
            if count > 256 || bytes > 32 * 1024 * 1024 {
                bail!("result artifacts reached workspace quota (256 files / 32 MiB)");
            }
        }
        #[cfg(feature = "full")]
        if !key.starts_with("artifact-") && key != "memory" {
            match dir.private_file(&name, libc::O_RDWR) {
                Ok(file) if checkpoint::recognized(&file)? => return self.save_checkpoint(dir, &name, &file, &data, false),
                Ok(_) => {} // Existing JSON snapshots keep their original format.
                Err(error) if error.kind() == std::io::ErrorKind::NotFound => {
                    if self.checkpoint_session.as_deref() == Some(key) {
                        let file = dir.private_file(&name, libc::O_RDWR | libc::O_CREAT | libc::O_EXCL)?;
                        checkpoint::initialize(&file, dir, data.len())?;
                        return self.save_checkpoint(dir, &name, &file, &data, true);
                    }
                }
                Err(error) if error.kind() == std::io::ErrorKind::PermissionDenied => {
                    // Replacement needs directory write access, while slots
                    // require write access to the existing file itself.
                    let file = dir.private_file(&name, libc::O_RDONLY)?;
                    if checkpoint::recognized(&file)? {
                        return Err(error.into());
                    }
                }
                Err(error) => return Err(error.into()),
            }
        }
        dir.write_private(&name, &data)
    }

    /// One model-call measurement appended to the private `metrics.jsonl`, which
    /// outlives sessions so providers and models can be compared later. When the
    /// file passes `METRICS_LIMIT` its older half is dropped at a record boundary.
    pub fn append_metric(&self, value: &Value) -> Result<()> {
        let Some(dir) = &self.dir else { return Ok(()) };
        let mut data = serde_json::to_vec(value)?;
        data.push(b'\n');
        if data.len() > 64 * 1024 { bail!("metric record too large"); }
        let mut f = dir.private_file("metrics.jsonl", libc::O_RDWR | libc::O_CREAT | libc::O_APPEND)?;
        let len = f.metadata()?.len();
        if len + data.len() as u64 > METRICS_LIMIT {
            use std::io::{Seek, SeekFrom};
            let keep = METRICS_LIMIT / 2;
            f.seek(SeekFrom::Start(len.saturating_sub(keep)))?;
            let mut tail = Vec::new();
            (&mut f).take(keep).read_to_end(&mut tail)?;
            let start = tail.iter().position(|b| *b == b'\n').map_or(tail.len(), |i| i + 1);
            tail.drain(..start);
            tail.extend_from_slice(&data);
            return dir.write_private("metrics.jsonl", &tail);
        }
        f.write_all(&data)?;
        Ok(())
    }

    pub fn append(&self, session: &str, value: &impl serde::Serialize) -> Result<()> {
        self.append_with_directory_sync(session, value, |dir| dir.sync_directory())
    }

    fn append_with_directory_sync(&self, session: &str, value: &impl serde::Serialize,
                                  sync_directory: impl FnOnce(&crate::confined::Confined) -> Result<()>) -> Result<()> {
        use std::os::unix::fs::MetadataExt;
        let name = self.name(session, "jsonl")?;
        let Some(dir) = &self.dir else {
            return Ok(());
        };
        let mut data = serde_json::to_vec(value)?;
        data.push(b'\n');
        if data.len() > STATE_LIMIT {
            bail!("event too large");
        }
        crate::json_bounds::preflight(&data,STATE_LIMIT)?;
        let mut f = dir.private_file(&name, libc::O_RDWR | libc::O_CREAT | libc::O_APPEND)?;
        let len = f.metadata()?.len();
        let mut keep = len;
        // Complete logs need only a one-byte check. After interruption, scan the
        // bounded suffix to discard a partial final record before appending.
        if len > 0 {
            let mut last = [0];
            f.read_exact_at(&mut last, len - 1)?;
            if last[0] != b'\n' {
                use std::io::{Seek, SeekFrom};
                let size = len.min(STATE_LIMIT as u64 + 1);
                f.seek(SeekFrom::End(-(size as i64)))?;
                let mut tail = Vec::new();
                (&mut f).take(size).read_to_end(&mut tail)?;
                keep = match tail.iter().rposition(|b| *b == b'\n') {
                    Some(i) => len - size + i as u64 + 1,
                    None if len <= STATE_LIMIT as u64 => 0,
                    // A bounded suffix cannot prove that no earlier complete
                    // records exist. Never erase them to repair an unknown tail.
                    None => bail!("event log torn tail exceeds recovery bound; original bytes retained"),
                };
            }
        }
        // Reject before mutation, using the retained prefix rather than bytes
        // that will be discarded from a proven incomplete final record.
        if keep + data.len() as u64 > LOG_LIMIT {
            bail!("session event log reached 16 MiB; use a new session");
        }
        if keep != len { f.set_len(keep)?; }
        // Retain the previous descriptor until comparison: a deleted inode
        // cannot be recycled into an apparently already-published file.
        let metadata = f.metadata()?;
        let mut last = self.last_event_file.borrow_mut();
        let known = last.take().is_some_and(|(saved, file)| {
            saved == name && file.metadata().is_ok_and(|m|
                m.dev() == metadata.dev() && m.ino() == metadata.ino())
        });
        f.write_all(&data)?;
        f.sync_data()?;
        // File sync alone does not publish a newly created directory entry.
        // Reopening storage or changing inode/session requires a fresh fence.
        // On failure no cache entry or successful append is returned.
        if !known { sync_directory(dir)?; }
        *last = Some((name, f));
        Ok(())
    }
}

impl Drop for Storage {
    fn drop(&mut self) {
        // CLOEXEC alone leaves our locks held by an unrelated child between fork and exec.
        // A lock explicitly shared with a worker stays attached to the shared description.
        if let Some(lock) = &self._lock { let _ = lock.unlock(); }
        if !self.shared_workspace_lock.get() && let Some(lock) = &self._workspace_lock { let _ = lock.unlock(); }
    }
}

#[cfg(test)]
pub(crate) mod tests {
    use super::*;
    use serde_json::json;
    use std::{
        fs,
        os::unix::fs::{PermissionsExt, symlink},
        path::PathBuf,
        sync::atomic::{AtomicU64, Ordering},
    };

    /// A fork in another test may temporarily retain CLOEXEC lock descriptions.
    /// Only positive reopen-after-drop cases use this bounded resource wait.
    /// Held-owner rejection and all non-lock errors keep their original checks.
    pub(crate) fn reopen(root:&std::path::Path)->Storage {
        after_owner_drop(||Storage::open(root))
    }
    fn after_owner_drop<T>(mut open:impl FnMut()->crate::error::Result<T>)->T {
        let deadline=std::time::Instant::now()+std::time::Duration::from_secs(5);
        loop {
            match open() {
                Ok(value)=>return value,
                Err(error) if error.to_string().starts_with("another hrns process is using this workspace")
                    && std::time::Instant::now()<deadline=>std::thread::sleep(std::time::Duration::from_millis(2)),
                Err(error)=>panic!("reopen after owner drop: {error}"),
            }
        }
    }

    #[test]
    fn unshared_storage_locks_release_while_an_unrelated_fork_is_paused() {
        use std::{io::{Read,Write},os::{fd::AsRawFd,unix::{net::UnixStream,process::CommandExt}},process::{Child,Command,Stdio}};
        struct ChildGuard(Child);
        impl Drop for ChildGuard {fn drop(&mut self) {let _=self.0.kill();let _=self.0.wait();}}
        // Isolate the intentional pre-exec pause from unrelated test owners.
        if std::env::var("HRNS_TEST_LOCK_EXEC_ISOLATED").as_deref()!=Ok("1") {
            let home=Tree::new();
            let mut isolated=ChildGuard(Command::new(std::env::current_exe().unwrap())
                .args(["--exact","storage::tests::unshared_storage_locks_release_while_an_unrelated_fork_is_paused","--nocapture"])
                .env_clear().env("HRNS_TEST_LOCK_EXEC_ISOLATED","1")
                .env("HOME",&home.0).env("TMPDIR",std::env::temp_dir())
                .stdout(Stdio::piped()).stderr(Stdio::piped()).spawn().unwrap());
            let deadline=std::time::Instant::now()+std::time::Duration::from_secs(20);
            let status=loop {
                if let Some(status)=isolated.0.try_wait().unwrap() {break status;}
                assert!(std::time::Instant::now()<deadline,"isolated exec-window control timed out");
                std::thread::sleep(std::time::Duration::from_millis(2));
            };
            let mut stdout=String::new();let mut stderr=String::new();
            isolated.0.stdout.take().unwrap().take(8192).read_to_string(&mut stdout).unwrap();
            isolated.0.stderr.take().unwrap().take(8192).read_to_string(&mut stderr).unwrap();
            assert!(status.success(),"{stderr} {stdout}");
            assert!(stdout.contains("paused_fork_after_parent_drop=reopened") && stdout.contains("after_exec_while_child_alive=reopened"));
            print!("{stdout}");return;
        }
        let tree=Tree::new();let store=Storage::open(&tree.0).unwrap();
        for fd in [store._workspace_lock.as_ref().unwrap().as_raw_fd(),store._lock.as_ref().unwrap().as_raw_fd()] {
            let flags=unsafe {libc::fcntl(fd,libc::F_GETFD)};
            assert!(flags>=0);assert_ne!(flags & libc::FD_CLOEXEC,0);
        }
        let shared_tree = Tree::new();
        let shared = Storage::open(&shared_tree.0).unwrap();
        let copy = shared.workspace_lock_copy().unwrap();
        drop(shared);
        assert!(Storage::open(&shared_tree.0).is_err());
        drop(copy);
        drop(reopen(&shared_tree.0));
        let (mut parent,child_sync)=UnixStream::pair().unwrap();
        parent.set_read_timeout(Some(std::time::Duration::from_secs(5))).unwrap();
        let launcher=std::thread::spawn(move || {
            let fd=child_sync.as_raw_fd();
            let mut command=Command::new("/bin/cat");
            command.env_clear().stdin(Stdio::piped()).stdout(Stdio::null()).stderr(Stdio::null());
            // Child callback uses only async-signal-safe syscalls, with a deadline.
            unsafe {command.pre_exec(move || {
                if libc::write(fd,b"r".as_ptr().cast(),1)!=1 {return Err(std::io::Error::last_os_error());}
                let mut poll=libc::pollfd{fd,events:libc::POLLIN,revents:0};let mut signal=0u8;
                if libc::poll(&mut poll,1,5000)<=0 || libc::read(fd,(&mut signal as *mut u8).cast(),1)!=1 || signal!=b'e' {
                    return Err(std::io::Error::from_raw_os_error(libc::ECANCELED));
                }
                Ok(())
            });}
            let result=command.spawn();drop(child_sync);result
        });
        let mut ready=[0];parent.read_exact(&mut ready).unwrap();assert_eq!(ready,[b'r']);
        drop(store);
        drop(Storage::open(&tree.0).expect("an unrelated pre-exec child must not retain an unexported workspace lock"));
        println!("paused_fork_after_parent_drop=reopened");
        parent.write_all(b"e").unwrap();
        let mut child=ChildGuard(launcher.join().unwrap().unwrap());
        println!("controlled_child_pid={}",child.0.id());
        assert!(child.0.try_wait().unwrap().is_none());
        let reopened=reopen(&tree.0);
        assert!(child.0.try_wait().unwrap().is_none());
        reopened.save("exec-window",&serde_json::json!({"reopened":true})).unwrap();
        assert_eq!(reopened.load("exec-window").unwrap(),Some(serde_json::json!({"reopened":true})));
        println!("after_exec_while_child_alive=reopened");
    }

    pub(super) struct Tree(pub(super) PathBuf);
    impl Tree {
        pub(super) fn new() -> Self {
            static ID: AtomicU64 = AtomicU64::new(0);
            let path = std::env::temp_dir().join(format!(
                "hrns-state-{}-{}",
                std::process::id(),
                ID.fetch_add(1, Ordering::Relaxed)
            ));
            fs::create_dir(&path).unwrap();
            Self(path)
        }
    }
    impl Drop for Tree {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }

    #[test]
    fn durable_state_ignores_itself_in_git_and_preserves_custom_rules() {
        let tree = Tree::new();
        let git = |args: &[&str]| {
            let output = std::process::Command::new("git").current_dir(&tree.0)
                .args(args).output().unwrap();
            assert!(output.status.success());
            String::from_utf8(output.stdout).unwrap()
        };
        git(&["init", "-q"]);
        fs::write(tree.0.join("visible.txt"), "user file").unwrap();
        drop(Storage::open(&tree.0).unwrap());
        assert_eq!(git(&["status", "--porcelain"]), "?? visible.txt\n");
        let ignore = tree.0.join(".hrns/.gitignore");
        fs::write(&ignore, "*.json\n").unwrap();
        drop(Storage::open(&tree.0).unwrap());
        assert_eq!(fs::read_to_string(ignore).unwrap(), "*.json\n");
    }

    #[test]
    fn rejected_decode_shape_cannot_replace_a_readable_snapshot() {
        let tree=Tree::new();let store=Storage::open(&tree.0).unwrap();
        let original=json!({"content":"retained"});store.save("main",&original).unwrap();
        let oversized=Value::Array(vec![Value::Bool(false);40000]);
        assert!(store.save("main",&oversized).unwrap_err().to_string().contains("node bound"));
        assert_eq!(store.load("main").unwrap(),Some(original));
    }

    #[cfg(feature = "full")]
    #[test]
    fn checkpoint_slots_keep_format_across_reopen_and_leave_legacy_json_readable() {
        let tree = Tree::new();
        let mut store = Storage::open(&tree.0).unwrap();
        store.save("legacy", &json!({"step": 1})).unwrap();
        store.use_checkpoint_slots("legacy");
        fs::set_permissions(tree.0.join(".hrns/legacy.json"), fs::Permissions::from_mode(0o400)).unwrap();
        store.save("legacy", &json!({"step": 2})).unwrap();
        assert_eq!(fs::read(tree.0.join(".hrns/legacy.json")).unwrap(), b"{\"step\":2}");
        store.use_checkpoint_slots("main");
        store.save("main", &json!({"step": 1})).unwrap();
        store.save("main", &json!({"step": 2})).unwrap();
        drop(store);
        let reopened = reopen(&tree.0);
        assert_eq!(reopened.load("main").unwrap(), Some(json!({"step": 2})));
        reopened.save("main", &json!({"step": 3})).unwrap();
        assert_eq!(Storage::load_snapshot(&tree.0, "main").unwrap(), Some(json!({"step": 3})));
        let larger = json!({"text": "x".repeat(24 * 1024)});
        reopened.save("main", &larger).unwrap();
        assert_eq!(reopened.load("main").unwrap(), Some(larger));
        reopened.save("main", &json!({"step": 4})).unwrap();
        assert_eq!(reopened.load("main").unwrap(), Some(json!({"step": 4})));
        let file = fs::read(tree.0.join(".hrns/main.json")).unwrap();
        assert!(file.starts_with(checkpoint::MAGIC));
        assert!(file.len() < 64 * 1024);
    }

    #[cfg(feature = "full")]
    #[test]
    fn grown_checkpoint_keeps_recovery_and_revalidates_replaced_inode() {
        let tree=Tree::new();let mut store=Storage::open(&tree.0).unwrap();store.use_checkpoint_slots("main");
        store.save("main",&json!({"step":1})).unwrap();
        let larger=json!({"step":2,"text":"x".repeat(24*1024)});
        store.save("main",&larger).unwrap();
        assert_eq!(Storage::load_snapshot(&tree.0,"main").unwrap(),Some(larger));
        store.save("main",&json!({"step":3})).unwrap();
        assert_eq!(Storage::load_snapshot(&tree.0,"main").unwrap(),Some(json!({"step":3})));
        assert!(Storage::open(&tree.0).is_err());
        drop(store);
        let store=reopen(&tree.0);
        assert_eq!(store.load("main").unwrap(),Some(json!({"step":3})));
        store.save("main",&json!({"step":3})).unwrap();
        let path=tree.0.join(".hrns/main.json");
        let dir=store.dir.as_ref().unwrap();let file=dir.private_file("main.json",libc::O_RDONLY).unwrap();
        let capacity=checkpoint::capacity(&file).unwrap();
        let mut damaged=checkpoint::grow(&file,br#"{"step":4}"#,capacity).unwrap();
        damaged[64]^=1; // Published seal remains, but payload no longer matches its checksum.
        dir.write_private("main.json",&damaged).unwrap();
        assert!(store.save("main",&json!({"step":5})).unwrap_err().to_string().contains("checksum"));
        assert_eq!(fs::read(path).unwrap(),damaged);
    }

    #[cfg(feature = "full")]
    #[test]
    fn goal_slot_reader_keeps_strict_json_corruption_and_file_bounds() {
        let tree=Tree::new();let mut store=Storage::open(&tree.0).unwrap();
        store.use_checkpoint_slots("main");store.save("main",&json!({"revision":1})).unwrap();
        assert_eq!(store.load_goal("main").unwrap(),json!({"revision":1}));
        let dir=store.dir.as_ref().unwrap();
        let empty=dir.private_file("empty.json",libc::O_RDWR|libc::O_CREAT|libc::O_EXCL).unwrap();
        checkpoint::initialize(&empty,dir,1).unwrap();
        assert!(store.load_goal("empty").is_err());
        let file=dir.private_file("main.json",libc::O_RDWR).unwrap();
        let capacity=checkpoint::capacity(&file).unwrap();
        checkpoint::save(&file,br#"{"revision":1,"revision":2}"#,capacity).unwrap();
        assert!(store.load_goal("main").is_err());
        checkpoint::save(&file,br#"{"revision":3}"#,capacity).unwrap();
        assert_eq!(store.load_goal("main").unwrap(),json!({"revision":3}));
        file.write_all_at(b"broken",64).unwrap();
        assert!(store.load_goal("main").is_err());
        file.set_len(checkpoint::FILE_LIMIT+1).unwrap();
        assert!(store.load_goal("main").unwrap_err().to_string().contains("exceeds its bound"));
        dir.write_private("plain.json",br#"{"revision":1,"revision":2}"#).unwrap();
        assert!(store.load_goal("plain").is_err());
    }

    #[test]
    fn append_preserves_complete_records_and_repairs_only_the_torn_tail() {
        let tree = Tree::new();
        let store = Storage::open(&tree.0).unwrap();
        let log = tree.0.join(".hrns/main.jsonl");
        store.append("main", &json!({"id": 1})).unwrap();
        store.append("main", &json!({"id": 2})).unwrap();
        OpenOptions::new().append(true).open(&log).unwrap()
            .write_all(b"{\"id\":").unwrap();
        store.append("main", &json!({"id": 3})).unwrap();
        assert_eq!(fs::read_to_string(log).unwrap(), "{\"id\":1}\n{\"id\":2}\n{\"id\":3}\n");
    }

    #[test]
    fn oversized_torn_tail_never_erases_the_retained_prefix() {
        let tree=Tree::new();let store=Storage::open(&tree.0).unwrap();
        store.append("main",&json!({"retained":true})).unwrap();
        let path=tree.0.join(".hrns/main.jsonl");
        OpenOptions::new().append(true).open(&path).unwrap().write_all(&vec![b'x';STATE_LIMIT+1]).unwrap();
        let before=fs::read(&path).unwrap();
        assert!(store.append("main",&json!({"later":true})).is_err());
        assert_eq!(fs::read(path).unwrap(),before);
    }

    #[test]
    fn repaired_prefix_sets_the_quota_and_rejected_appends_preserve_all_bytes() {
        for fits in [true,false] {
            let tree=Tree::new();let store=Storage::open(&tree.0).unwrap();
            let spare=if fits {8192} else {256};
            let prefix=b"{}\n".repeat((LOG_LIMIT as usize-spare)/3);
            let mut original=prefix.clone();original.extend(vec![b'x';if fits {8000} else {20}]);
            store.dir.as_ref().unwrap().write_private("main.jsonl",&original).unwrap();
            let incoming=json!({"data":"y".repeat(if fits {4096} else {512})});
            let result=store.append("main",&incoming);
            let path=tree.0.join(".hrns/main.jsonl");
            if fits {
                result.unwrap();let mut expected=prefix;
                expected.extend(serde_json::to_vec(&incoming).unwrap());expected.push(b'\n');
                assert_eq!(fs::read(path).unwrap(),expected);
            } else {
                assert!(result.unwrap_err().to_string().contains("16 MiB"));
                assert_eq!(fs::read(path).unwrap(),original);
            }
        }
    }

    #[test]
    fn oversized_event_does_not_create_a_journal() {
        let tree=Tree::new();let store=Storage::open(&tree.0).unwrap();
        assert!(store.append("new",&json!({"data":"x".repeat(STATE_LIMIT)})).is_err());
        assert!(!tree.0.join(".hrns/new.jsonl").exists());
    }

    #[test]
    fn bounded_torn_tail_repairs_at_the_window_boundary_with_or_without_a_prefix() {
        for prefix in [b"".as_slice(),b"{}\n".as_slice()] {
            let tree=Tree::new();let store=Storage::open(&tree.0).unwrap();
            let mut bytes=prefix.to_vec();bytes.extend(vec![b'x';STATE_LIMIT]);
            store.dir.as_ref().unwrap().write_private("main.jsonl",&bytes).unwrap();
            store.append("main",&json!({"later":true})).unwrap();
            let mut expected=prefix.to_vec();expected.extend(b"{\"later\":true}\n");
            assert_eq!(fs::read(tree.0.join(".hrns/main.jsonl")).unwrap(),expected);
        }
    }

    #[test]
    fn event_publication_failure_is_not_success_and_is_fenced_again() {
        let tree = Tree::new();
        let store = Storage::open(&tree.0).unwrap();
        let log = tree.0.join(".hrns/main.jsonl");
        let error = store.append_with_directory_sync("main", &json!({"id":1}), |_| {
            // Complete bytes may survive a failed publication fence. They are
            // not evidence that the caller received a successful append.
            assert_eq!(fs::read(&log).unwrap(), b"{\"id\":1}\n");
            bail!("controlled directory sync failure");
        }).unwrap_err();
        assert!(error.to_string().contains("controlled directory sync failure"));
        assert!(store.last_event_file.borrow().is_none());
        let called = std::cell::Cell::new(false);
        store.append_with_directory_sync("main", &json!({"id":2}), |dir| {
            called.set(true); dir.sync_directory()
        }).unwrap();
        assert!(called.get());
        assert_eq!(fs::read(&log).unwrap(), b"{\"id\":1}\n{\"id\":2}\n");
    }

    #[test]
    fn event_namespace_fence_tracks_replacement_session_and_reopen() {
        let tree = Tree::new();
        let store = Storage::open(&tree.0).unwrap();
        let fences = std::cell::Cell::new(0);
        let fence = |dir: &crate::confined::Confined| {
            fences.set(fences.get()+1); dir.sync_directory()
        };
        store.append_with_directory_sync("main", &json!({"id":1}), fence).unwrap();
        store.append_with_directory_sync("main", &json!({"id":2}), fence).unwrap();
        assert_eq!(fences.get(), 1);
        // Keep the original inode pinned while atomically replacing its name.
        store.dir.as_ref().unwrap().write_private("main.jsonl", b"{\"old\":true}\n").unwrap();
        store.append_with_directory_sync("main", &json!({"id":3}), fence).unwrap();
        assert_eq!(fences.get(), 2);
        store.append_with_directory_sync("other", &json!({"id":4}), fence).unwrap();
        store.append_with_directory_sync("main", &json!({"id":5}), fence).unwrap();
        assert_eq!(fences.get(), 4);
        drop(store);
        let store = reopen(&tree.0);
        store.append_with_directory_sync("main", &json!({"id":6}), fence).unwrap();
        assert_eq!(fences.get(), 5);
        assert_eq!(fs::read(tree.0.join(".hrns/main.jsonl")).unwrap(),
            b"{\"old\":true}\n{\"id\":3}\n{\"id\":5}\n{\"id\":6}\n");
    }

    #[test]
    fn ephemeral_storage_has_no_files_and_conflicts_with_durable_workers() {
        let tree = Tree::new();
        let store = Storage::ephemeral(&tree.0, "main", None).unwrap();
        store
            .save("main", &json!({"messages":["do not duplicate"]}))
            .unwrap();
        store
            .append("main", &json!({"event":"do not persist"}))
            .unwrap();
        assert_eq!(store.load("main").unwrap(), None);
        store
            .save("artifact-one", &json!({"content":"paged"}))
            .unwrap();
        assert_eq!(
            store.load("artifact-one").unwrap().unwrap()["content"],
            "paged"
        );
        assert!(Storage::open(&tree.0).is_err());
        assert!(Storage::ephemeral(&tree.0, "other", None).is_err());
        assert_eq!(fs::read_dir(&tree.0).unwrap().count(), 0);
        drop(store);
        let durable = reopen(&tree.0);
        assert!(Storage::ephemeral(&tree.0, "main", None).is_err());
        drop(durable);
        let _reopened=after_owner_drop(||Storage::ephemeral(&tree.0,"main",None));
    }

    #[test]
    fn ephemeral_artifact_memory_is_bounded() {
        let tree = Tree::new();
        let store = Storage::ephemeral(&tree.0, "main", None).unwrap();
        store
            .save("artifact-one", &json!("a".repeat(STATE_LIMIT / 2)))
            .unwrap();
        assert!(
            store
                .save("artifact-two", &json!("b".repeat(STATE_LIMIT / 2)))
                .is_err()
        );
        assert!(store.load("artifact-two").unwrap().is_none());
        assert!(store.save("../bad", &json!(1)).is_err());
    }

    #[test]
    fn state_directory_is_pinned_and_lock_is_exclusive() {
        let tree = Tree::new();
        let store = Storage::open(&tree.0).unwrap();
        assert!(Storage::open(&tree.0).is_err());
        store.save("main", &json!({"saved": true})).unwrap();
        fs::rename(tree.0.join(".hrns"), tree.0.join("parked")).unwrap();
        symlink("parked", tree.0.join(".hrns")).unwrap();
        assert!(Storage::open(&tree.0).is_err());
        assert_eq!(store.load("main").unwrap(), Some(json!({"saved": true})));
        store.save("new", &json!(42)).unwrap();
        store.append("events", &json!({"ok": true})).unwrap();
        assert!(tree.0.join("parked/new.json").exists());
        assert!(tree.0.join("parked/events.jsonl").exists());
        assert_eq!(
            fs::metadata(tree.0.join("parked/new.json"))
                .unwrap()
                .permissions()
                .mode()
                & 0o777,
            0o600
        );
    }

    #[test]
    fn unsafe_state_and_log_files_never_modify_external_targets() {
        let tree = Tree::new();
        let outside = Tree::new();
        let secret = outside.0.join("secret");
        fs::write(&secret, "external secret").unwrap();
        let store = Storage::open(&tree.0).unwrap();
        for suffix in ["json", "jsonl"] {
            symlink(&secret, tree.0.join(format!(".hrns/link.{suffix}"))).unwrap();
            fs::hard_link(&secret, tree.0.join(format!(".hrns/hard.{suffix}"))).unwrap();
            let fifo = std::ffi::CString::new(
                tree.0
                    .join(format!(".hrns/fifo.{suffix}"))
                    .as_os_str()
                    .as_encoded_bytes(),
            )
            .unwrap();
            assert_eq!(unsafe { libc::mkfifo(fifo.as_ptr(), 0o600) }, 0);
        }
        for key in ["link", "hard", "fifo"] {
            assert!(store.load(key).is_err());
            assert!(store.save(key, &json!("changed")).is_err());
            assert!(store.append(key, &json!("changed")).is_err());
        }
        assert_eq!(fs::read_to_string(secret).unwrap(), "external secret");
        symlink(
            outside.0.join("secret"),
            tree.0.join(".hrns/artifact-evil.json"),
        )
        .unwrap();
        assert!(store.save("artifact-good", &json!("result")).is_err());
    }

    #[test]
    fn rejects_shared_state_permissions() {
        let tree = Tree::new();
        fs::create_dir(tree.0.join(".hrns")).unwrap();
        fs::set_permissions(tree.0.join(".hrns"), fs::Permissions::from_mode(0o755)).unwrap();
        assert!(Storage::open(&tree.0).is_err());
        fs::set_permissions(tree.0.join(".hrns"), fs::Permissions::from_mode(0o700)).unwrap();
        let store = reopen(&tree.0);
        store.save("main", &json!(1)).unwrap();
        fs::set_permissions(
            tree.0.join(".hrns/main.json"),
            fs::Permissions::from_mode(0o644),
        )
        .unwrap();
        assert!(store.load("main").is_err());
        assert!(store.save("main", &json!(2)).is_err());
    }
}
