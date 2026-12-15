//! Parent-owned, descriptor-relative approval state.
use super::{ApprovalReader, PersistentApproval, Proposal, Record, Scope, now};
use crate::error::{Context, Result};
use serde_json::json;
use std::{
    ffi::{CStr, CString},
    fs::File,
    io::{self, Read, Write},
    os::{
        fd::{AsRawFd, FromRawFd},
        unix::{ffi::OsStrExt, fs::MetadataExt},
    },
    path::{Path, PathBuf},
    time::{Duration, Instant},
};

const LIMIT: usize = 512 * 1024;
const MAX_RECORDS: usize = 512;
const AUDIT_LIMIT: u64 = 4 * 1024 * 1024;
const REVOKED_REASON: &str = "user_revoked";

pub(super) struct Store(File);
struct Lock(File);

pub(super) struct Lease {
    directory: File,
    leaf: CString,
    nonce: String,
    _lock: Lock,
}

impl Lease {
    pub(super) fn nonce(&self) -> &str { &self.nonce }
}

impl Drop for Lease {
    fn drop(&mut self) {
        unsafe { libc::unlinkat(self.directory.as_raw_fd(), self.leaf.as_ptr(), 0); }
    }
}

impl Drop for Lock {
    fn drop(&mut self) {
        unsafe {
            libc::flock(self.0.as_raw_fd(), libc::LOCK_UN);
        }
    }
}

fn open_at(dir: &File, leaf: &CStr, flags: i32) -> io::Result<File> {
    let fd = unsafe {
        libc::openat(
            dir.as_raw_fd(),
            leaf.as_ptr(),
            flags | libc::O_NOFOLLOW | libc::O_CLOEXEC | libc::O_NONBLOCK,
            0o600,
        )
    };
    if fd < 0 {
        return Err(io::Error::last_os_error());
    }
    Ok(unsafe { File::from_raw_fd(fd) })
}

fn directory(dir: &File, name: &CStr, create: Option<libc::mode_t>) -> io::Result<File> {
    if let Some(mode) = create
        && unsafe { libc::mkdirat(dir.as_raw_fd(), name.as_ptr(), mode) } != 0
    {
        let error = io::Error::last_os_error();
        if error.kind() != io::ErrorKind::AlreadyExists {
            return Err(error);
        }
    }
    open_at(dir, name, libc::O_RDONLY | libc::O_DIRECTORY)
}

fn owner() -> u32 {
    unsafe { libc::geteuid() }
}

fn check_dir(dir: &File, mask: u32) -> Result<()> {
    let meta = dir.metadata()?;
    if !meta.is_dir() || meta.uid() != owner() || meta.mode() & mask != 0 {
        bail!("unsafe approval directory ownership or permissions");
    }
    Ok(())
}

fn private_file(file: &File, max: u64) -> Result<()> {
    let meta = file.metadata()?;
    if !meta.is_file()
        || meta.uid() != owner()
        || meta.nlink() != 1
        || meta.mode() & 0o077 != 0
        || meta.len() > max
    {
        bail!("unsafe approval store file or byte limit exceeded");
    }
    Ok(())
}

fn optional_file(dir: &File, leaf: &CStr, flags: i32, max: u64) -> Result<Option<File>> {
    match open_at(dir, leaf, flags) {
        Ok(file) => {
            private_file(&file, max)?;
            Ok(Some(file))
        }
        Err(error) if error.kind() == io::ErrorKind::NotFound => Ok(None),
        Err(error) => Err(error.into()),
    }
}

fn sync_write(dir: &File, leaf: &CStr, bytes: &[u8], mode: libc::mode_t) -> Result<()> {
    let tmp = CString::new(format!(".tmp.{}.{}", std::process::id(), nonce()?))?;
    let mut file = open_at(dir, &tmp, libc::O_WRONLY | libc::O_CREAT | libc::O_EXCL)?;
    let write = (|| -> Result<()> {
        if unsafe { libc::fchmod(file.as_raw_fd(), mode) } != 0 {
            return Err(io::Error::last_os_error().into());
        }
        file.write_all(bytes)?;
        file.sync_all()?;
        rename(dir, &tmp, leaf)?;
        dir.sync_all()?;
        Ok(())
    })();
    if write.is_err() {
        unsafe {
            libc::unlinkat(dir.as_raw_fd(), tmp.as_ptr(), 0);
        }
    }
    write
}

fn rename(dir: &File, from: &CStr, to: &CStr) -> io::Result<()> {
    let fd = dir.as_raw_fd();
    if unsafe { libc::renameat(fd, from.as_ptr(), fd, to.as_ptr()) } != 0 {
        return Err(io::Error::last_os_error());
    }
    Ok(())
}

fn nonce() -> Result<String> {
    let mut bytes = [0; 16];
    getrandom::getrandom(&mut bytes).map_err(|_| err!("cannot generate approval nonce"))?;
    Ok(format!("{:032x}", u128::from_be_bytes(bytes)))
}

#[derive(Clone, serde::Deserialize, serde::Serialize)]
pub(super) struct Records {
    version: u32,
    next_generation: u64,
    pub(super) records: Vec<Record>,
}

impl ApprovalReader for Store {
    fn persistent(&self, proposal: &Proposal, now: u64) -> Result<PersistentApproval> {
        let mut expired = false;
        let mut active: Option<Record> = None;
        for row in self.records()?.records {
            if !matches!(row.scope, Scope::Persistent { .. })
                || row.revoked_unix.is_some()
                || !row.same_binding(proposal)
            {
                continue;
            }
            expired |= row.expires_unix <= now;
            if row.active(now)
                && active
                    .as_ref()
                    .is_none_or(|record| record.expires_unix < row.expires_unix)
            {
                active = Some(row);
            }
        }
        Ok(match active {
            Some(record) => PersistentApproval::Active(record),
            None if expired => PersistentApproval::Expired,
            None => PersistentApproval::Missing,
        })
    }
}

impl Store {
    pub(super) fn open(write: bool) -> Result<Option<Self>> {
        let home = std::env::var_os("HOME")
            .map(PathBuf::from)
            .or(crate::task_roots::effective_user_home()?)
            .context("approval home is unavailable")?;
        Self::at(&home, write)
    }

    pub(super) fn at(home: &Path, write: bool) -> Result<Option<Self>> {
        if !home.is_absolute()
            || home
                .as_os_str()
                .as_bytes()
                .split(|b| *b == b'/')
                .any(|part| part == b"." || part == b"..")
        {
            bail!("approval HOME must be absolute without dot components");
        }
        if unsafe { libc::getuid() != owner() || libc::getgid() != libc::getegid() } {
            bail!("set-id approval store access is unsupported");
        }
        // macOS spells the normal temporary directory through /var, a system
        // symlink to /private/var. Canonicalize only that platform-provided prefix.
        #[cfg(target_os = "macos")]
        let home = ["/var/folders", "/tmp"]
            .into_iter()
            .find_map(|prefix| {
                home.strip_prefix(prefix)
                    .ok()
                    .map(|suffix| Path::new("/private").join(&prefix[1..]).join(suffix))
            })
            .unwrap_or_else(|| home.to_owned());
        let mut dir = File::open("/")?;
        for part in home.iter().skip(1) {
            dir = directory(&dir, &CString::new(part.as_bytes())?, None)?;
        }
        check_dir(&dir, 0o022)?;
        for (part, mode, mask) in [
            (c".local", 0o755, 0o022),
            (c"share", 0o755, 0o022),
            // Shared hrns state may be 0755; only the approvals directory itself must be private.
            (c"hrns", 0o700, 0o022),
            (c"approvals", 0o700, 0o077),
        ] {
            match directory(&dir, part, write.then_some(mode)) {
                Ok(next) => {
                    check_dir(&next, mask)?;
                    dir = next;
                }
                Err(error) if error.kind() == io::ErrorKind::NotFound && !write => return Ok(None),
                Err(error) => return Err(error.into()),
            }
        }
        optional_file(&dir, c"lock", libc::O_RDONLY, 0)?;
        for name in [c"sessions", c"blobs"] {
            match directory(&dir, name, None) {
                Ok(child) => check_dir(&child, 0o077)?,
                Err(error) if error.kind() == io::ErrorKind::NotFound => {}
                Err(error) => return Err(error.into()),
            }
        }
        Ok(Some(Self(dir)))
    }

    fn lock(&self) -> Result<Lock> {
        let deadline = Instant::now() + Duration::from_secs(5);
        let file = loop {
            let opened = open_at(&self.0, c"lock", libc::O_RDWR).or_else(|error| {
                if error.kind() != io::ErrorKind::NotFound {
                    return Err(error);
                }
                open_at(
                    &self.0,
                    c"lock",
                    libc::O_RDWR | libc::O_CREAT | libc::O_EXCL,
                )
            });
            match opened {
                Ok(file) => break file,
                Err(error)
                    if matches!(
                        error.kind(),
                        io::ErrorKind::AlreadyExists | io::ErrorKind::NotFound
                    ) && Instant::now() < deadline =>
                {
                    std::thread::sleep(Duration::from_millis(20))
                }
                Err(error) => return Err(error).context("opening approval store lock"),
            }
        };
        private_file(&file, 0).context("checking approval store lock")?;
        loop {
            if unsafe { libc::flock(file.as_raw_fd(), libc::LOCK_EX | libc::LOCK_NB) } == 0 {
                private_file(&file, 0)?;
                return Ok(Lock(file));
            }
            if !matches!(
                io::Error::last_os_error().kind(),
                io::ErrorKind::WouldBlock | io::ErrorKind::Interrupted
            ) || Instant::now() >= deadline
            {
                bail!("approval store is busy");
            }
            std::thread::sleep(Duration::from_millis(20));
        }
    }

    pub(super) fn records(&self) -> Result<Records> {
        let Some(file) = optional_file(&self.0, c"records.json", libc::O_RDONLY, LIMIT as u64)?
        else {
            return Ok(Records {
                version: 1,
                next_generation: 1,
                records: vec![],
            });
        };
        let mut data = Vec::new();
        file.take(LIMIT as u64 + 1).read_to_end(&mut data)?;
        crate::json_bounds::preflight(&data, LIMIT)?;
        let records: Records = serde_json::from_slice(&data)?;
        if records.version != 1
            || records.records.len() > MAX_RECORDS
            || records.next_generation == 0
            || records
                .records
                .iter()
                .any(|record| !record.valid(records.next_generation))
        {
            bail!("invalid approval store records");
        }
        Ok(records)
    }

    pub(super) fn start_session(&self, workspace: &str, session: &str) -> Result<Lease> {
        if !crate::forms::valid_approval_digest(workspace) || !crate::storage::valid_session(session) {
            bail!("invalid approval session");
        }
        let directory = directory(&self.0, c"sessions", Some(0o700))?;
        check_dir(&directory, 0o077)?;
        let nonce = nonce()?;
        let leaf = CString::new(format!("{nonce}.json"))?;
        let mut file = open_at(&directory, &leaf, libc::O_WRONLY | libc::O_CREAT | libc::O_EXCL)?;
        let lease = Lease { directory, leaf, nonce, _lock: Lock(file.try_clone()?) };
        if unsafe { libc::flock(file.as_raw_fd(), libc::LOCK_EX | libc::LOCK_NB) } != 0 {
            return Err(io::Error::last_os_error().into());
        }
        private_file(&file, 0)?;
        serde_json::to_writer(&mut file, &json!({"workspace_sha256":workspace, "session_name":session,
            "session_nonce":lease.nonce, "expires_unix": now() + 43_200}))?;
        Ok(lease)
    }

    /// The parent keeps an exclusive lock on this verified lease while alive.
    /// Opening an inactive lease for inspection never creates a directory or file.
    pub(super) fn live_session(
        &self,
        workspace: &str,
        session: &str,
        nonce: &str,
        now: u64,
    ) -> Result<bool> {
        if !super::valid_nonce(nonce) || !crate::storage::valid_session(session) {
            return Ok(false);
        }
        let dir = match directory(&self.0, c"sessions", None) {
            Ok(dir) => dir,
            Err(error) if error.kind() == io::ErrorKind::NotFound => return Ok(false),
            Err(error) => return Err(error.into()),
        };
        check_dir(&dir, 0o077)?;
        let leaf = CString::new(format!("{nonce}.json"))?;
        let Some(lease) = optional_file(&dir, &leaf, libc::O_RDONLY, 4096)? else {
            return Ok(false);
        };
        // Inspectors share the lock so only a live parent's exclusive lock blocks us.
        if unsafe { libc::flock(lease.as_raw_fd(), libc::LOCK_SH | libc::LOCK_NB) } == 0 {
            return Ok(false);
        }
        let error = io::Error::last_os_error();
        if error.kind() != io::ErrorKind::WouldBlock {
            return Err(error.into());
        }
        let mut bytes = Vec::new();
        lease.take(4097).read_to_end(&mut bytes)?;
        crate::json_bounds::preflight(&bytes, 4096)?;
        let value: serde_json::Value = serde_json::from_slice(&bytes)?;
        Ok(value["workspace_sha256"] == workspace
            && value["session_name"] == session
            && value["session_nonce"] == nonce
            && value["revoked_unix"].is_null()
            && value["expires_unix"]
                .as_u64()
                .is_some_and(|expiry| now < expiry))
    }

    fn save(&self, rows: &Records) -> Result<()> {
        let bytes = serde_json::to_vec(rows)?;
        crate::json_bounds::preflight(&bytes, LIMIT)?;
        sync_write(&self.0, c"records.json", &bytes, 0o600)
    }

    pub(super) fn grant(&self, proposal: Proposal, scope: Scope, ttl: u64) -> Result<Record> {
        self.grant_as(proposal, scope, ttl, "cli")
    }

    pub(super) fn grant_as(&self, proposal: Proposal, scope: Scope, ttl: u64, caller: &str) -> Result<Record> {
        let _lock = self.lock()?;
        let mut rows = self.records().context("loading prior approval records")?;
        let now = now();
        if !(60..=scope.max_ttl()).contains(&ttl) {
            bail!("approval TTL must be 60–{} seconds", scope.max_ttl());
        }
        if scope.workspace() != proposal.workspace_sha256.as_deref() {
            bail!("approval scope and proposal workspace differ");
        }
        if let Scope::Session {
            workspace_sha256,
            session_name,
            session_nonce,
        } = &scope
            && !self.live_session(workspace_sha256, session_name, session_nonce, now)?
        {
            bail!("session approval requires a live parent lease");
        }
        let generation = rows.next_generation;
        rows.next_generation = generation
            .checked_add(1)
            .context("approval generation exhausted")?;
        let mut summary = proposal.summary;
        if proposal.subject_kind == crate::forms::ApprovalSubjectKind::McpSkill {
            // The digest binds the full manifest. Keep the approval record small
            // even when the review dialog contains hundreds of file rows.
            summary.fields.truncate(3);
        }
        let record = Record {
            record_id: format!("apr_{generation:016x}_{}", nonce()?),
            approval_generation: generation,
            subject_kind: proposal.subject_kind,
            canonical_id: proposal.canonical_id,
            binding_sha256: proposal.binding_sha256,
            scope,
            created_unix: now,
            expires_unix: now.checked_add(ttl).context("approval expiry overflow")?,
            revoked_unix: None,
            revoked_reason: None,
            summary,
        };
        if !record.valid(rows.next_generation) {
            bail!("invalid approval binding");
        }
        if rows.records.len() == MAX_RECORDS {
            let mut disposable = None;
            for (index, record) in rows.records.iter().enumerate() {
                let inactive_session = match &record.scope {
                    Scope::Session { workspace_sha256, session_name, session_nonce } =>
                        !self.live_session(workspace_sha256, session_name, session_nonce, now)?,
                    Scope::Persistent { .. } => false,
                };
                if !record.active(now) || inactive_session {
                    disposable = Some(index);
                    break;
                }
            }
            rows.records.remove(disposable.context("approval store is full")?);
        }
        rows.records.push(record.clone());
        // Reserve the space needed to revoke every record, even with a maximal
        // timestamp. Revocation changes only scalar values in the JSON tree.
        let mut revoked = rows.clone();
        for row in &mut revoked.records {
            if row.revoked_unix.is_none() {
                mark_revoked(row, u64::MAX);
            }
        }
        crate::json_bounds::preflight(&serde_json::to_vec(&revoked)?, LIMIT)
            .context("approval store is full with revocation space reserved")?;
        self.audit(&record, "proposed", caller, None)
            .context("writing approval proposal audit")?;
        self.save(&rows).context("publishing approval records")?;
        self.audit(&record, "granted", caller, None)
            .context("approval saved, but writing grant audit failed")?;
        Ok(record)
    }

    pub(super) fn revoke(&self, select: impl Fn(&Record) -> bool) -> Result<Vec<Record>> {
        let _lock = self.lock()?;
        let mut rows = self.records()?;
        let mut revoked = Vec::new();
        let now = now();
        for record in &mut rows.records {
            if record.revoked_unix.is_none() && select(record) {
                mark_revoked(record, now);
                revoked.push(record.clone());
            }
        }
        if !revoked.is_empty() {
            self.save(&rows)?;
        }
        for record in &revoked {
            self.audit(record, "revoked", "cli", Some(REVOKED_REASON))?;
        }
        Ok(revoked)
    }

    pub(super) fn note(
        &self,
        proposal: &Proposal,
        event: &str,
        reason: Option<&str>,
    ) -> Result<()> {
        self.note_as(proposal, event, "mcp", "persistent", reason)
    }

    pub(super) fn note_as(&self, proposal: &Proposal, event: &str, caller: &str, scope: &str, reason: Option<&str>) -> Result<()> {
        let _lock = self.lock()?;
        self.append(
            json!({"ts":now(), "event":event, "subject_kind":proposal.subject_kind,
            "canonical_id":proposal.canonical_id, "binding_sha256":proposal.binding_sha256,
            "scope":scope, "caller":caller, "reason":reason}),
        )
    }

    fn audit(
        &self,
        record: &Record,
        event: &str,
        caller: &str,
        reason: Option<&str>,
    ) -> Result<()> {
        self.append(
            json!({"ts":now(), "event":event, "subject_kind":record.subject_kind,
            "canonical_id":record.canonical_id, "binding_sha256":record.binding_sha256,
            "scope":record.scope.kind(), "caller":caller, "reason":reason}),
        )
    }

    fn append(&self, value: serde_json::Value) -> Result<()> {
        let mut bytes = serde_json::to_vec(&value)?;
        bytes.push(b'\n');
        let open = || -> Result<File> {
            let file = open_at(
                &self.0,
                c"audit.jsonl",
                libc::O_WRONLY | libc::O_CREAT | libc::O_APPEND,
            )
            .context("opening approval audit")?;
            private_file(&file, AUDIT_LIMIT)?;
            Ok(file)
        };
        let mut file = open()?;
        if file.metadata()?.len() + bytes.len() as u64 > AUDIT_LIMIT {
            optional_file(&self.0, c"audit.jsonl.1", libc::O_RDONLY, AUDIT_LIMIT)?;
            rename(&self.0, c"audit.jsonl", c"audit.jsonl.1").context("rotating approval audit")?;
            file = open()?;
        }
        file.write_all(&bytes).context("appending approval audit")?;
        file.sync_data().context("syncing approval audit")?;
        self.0.sync_all().context("syncing approval directory")?;
        Ok(())
    }
}

fn mark_revoked(record: &mut Record, time: u64) {
    record.revoked_unix = Some(time);
    record.revoked_reason = Some(REVOKED_REASON.into());
}

// A short-lived executable copy in the protected store. The stdio supervisor
// consumes the path before the caller removes it after initialization.
pub(crate) struct Executable {
    dir: File,
    leaf: CString,
    _lease: Lock,
    pub(crate) path: PathBuf,
}

impl Drop for Executable {
    fn drop(&mut self) {
        unsafe {
            libc::unlinkat(self.dir.as_raw_fd(), self.leaf.as_ptr(), 0);
        }
    }
}

impl Store {
    pub(super) fn executable(&self, root: &Path, bytes: &[u8]) -> Result<Executable> {
        let _lock = self.lock()?;
        let dir = directory(&self.0, c"blobs", Some(0o700))?;
        check_dir(&dir, 0o077)?;
        let path = crate::confined::descriptor_path(&dir)?;
        if path.starts_with(root) {
            bail!("workspace MCP executable snapshot must be outside workspace");
        }
        // Four 64 MiB slots cap disk use. A dead runtime releases its slot
        // automatically; the next holder can replace an orphaned snapshot.
        for slot in 0..4 {
            let name = CString::new(format!("self-{slot}.lock"))?;
            let lease = open_at(&dir, &name, libc::O_RDWR | libc::O_CREAT)?;
            private_file(&lease, 0)?;
            if unsafe { libc::flock(lease.as_raw_fd(), libc::LOCK_EX | libc::LOCK_NB) } != 0 {
                let error = io::Error::last_os_error();
                if error.kind() == io::ErrorKind::WouldBlock {
                    continue;
                }
                return Err(error.into());
            }
            let lease = Lock(lease);
            let leaf = CString::new(format!("self-{slot}"))?;
            optional_file(&dir, &leaf, libc::O_RDONLY, 64 * 1024 * 1024)?;
            let executable = Executable {
                dir,
                path: path.join(leaf.to_str()?),
                leaf,
                _lease: lease,
            };
            sync_write(&executable.dir, &executable.leaf, bytes, 0o500)?;
            return Ok(executable);
        }
        bail!("workspace MCP executable snapshot slots are busy")
    }
}
