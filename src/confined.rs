//! Descriptor-relative file access. This is not an OS process sandbox.
use crate::error::{Context, Result};
use std::{
    ffi::{CStr, CString, OsStr, OsString},
    fs::{File, OpenOptions},
    io::{Read, Seek, SeekFrom, Write},
    os::{
        fd::{AsRawFd, FromRawFd},
        unix::{
            ffi::OsStrExt,
            fs::{MetadataExt, OpenOptionsExt, PermissionsExt},
        },
    },
    path::{Component, Path, PathBuf},
    sync::atomic::{AtomicBool, AtomicU64, Ordering},
};

/// Bounded-state literal byte matching shared by workspace and retained-history reads.
pub(crate) struct LiteralMatcher<'a> {
    needle: &'a [u8],
    failure: Vec<usize>,
    matched: usize,
}
impl<'a> LiteralMatcher<'a> {
    pub(crate) fn new(needle: &'a [u8]) -> Result<Self> {
        if needle.is_empty() { bail!("literal query must not be empty"); }
        let mut failure = vec![0; needle.len()];
        let mut matched = 0;
        for i in 1..needle.len() {
            while matched > 0 && needle[i] != needle[matched] { matched = failure[matched - 1]; }
            if needle[i] == needle[matched] { matched += 1; }
            failure[i] = matched;
        }
        Ok(Self { needle, failure, matched: 0 })
    }
    pub(crate) fn reset(&mut self) { self.matched = 0; }
    pub(crate) fn push(&mut self, byte: u8) -> bool {
        while self.matched > 0 && byte != self.needle[self.matched] { self.matched = self.failure[self.matched - 1]; }
        if byte == self.needle[self.matched] { self.matched += 1; }
        if self.matched != self.needle.len() { return false; }
        self.matched = self.failure[self.matched - 1];
        true
    }
}

/// A confined directory. With an execution environment attached, workspace file operations
/// go to that environment instead; the local directory then only anchors locks and state.
pub struct Confined(File, Option<std::sync::Arc<crate::environment::Client>>, Vec<PathBuf>,
    Option<PathBuf>, Option<Vec<PathBuf>>);

pub struct TextPage {
    pub content: String,
    pub byte_offset: u64,
    pub file_bytes: u64,
    pub bytes_read: usize,
}

pub struct TextLines {
    pub content: String,
    pub page_offset: Option<u64>,
    pub next_line: Option<u64>,
    pub bytes_read: usize,
}

/// A directory opened from a trusted canonical base by an openat chain with O_NOFOLLOW at every
/// component. It exposes no write method.
#[cfg(feature = "standard")]
pub(crate) struct ReadOnlyTree {
    confined: Confined,
}

#[cfg(feature = "standard")]
#[allow(dead_code)] // Activation and resource reads are wired up by the skills host.
impl ReadOnlyTree {
    const FILE_LIMIT: usize = 1024 * 1024;

    pub(crate) fn open(
        trusted_base: &Path,
        rel: &Path,
        protected: &[PathBuf],
    ) -> Result<Option<Self>> {
        if !trusted_base.is_absolute() {
            bail!("expected an absolute skills base");
        }
        let parts = Self::parts(rel)?;
        let path = trusted_base.join(rel);
        if Self::overlaps_protected(&path, protected) {
            bail!("skill root overlaps managed parent state");
        }
        let base = OpenOptions::new()
            .read(true)
            .custom_flags(libc::O_DIRECTORY | libc::O_NOFOLLOW | libc::O_CLOEXEC)
            .open(trusted_base)?;
        let mut tree = Self::from_dir(base, trusted_base, protected);
        for part in parts {
            match tree.open_child(part) {
                Ok(child) => tree = child,
                Err(error)
                    if error
                        .downcast_ref::<std::io::Error>()
                        .is_some_and(|error| error.kind() == std::io::ErrorKind::NotFound) =>
                {
                    return Ok(None);
                }
                Err(error) => return Err(error),
            }
        }
        let actual = descriptor_path(&tree.confined.0)?;
        if Self::overlaps_protected(&actual, protected) {
            bail!("skill root overlaps managed parent state");
        }
        Ok(Some(tree))
    }

    fn overlaps_protected(path: &Path, protected: &[PathBuf]) -> bool {
        // Managed directories block overlapping roots. Protected files inside an
        // otherwise usable root are filtered from listings and rejected on open.
        protected
            .iter()
            .any(|item| path.starts_with(item) || (item.starts_with(path) && !item.is_file()))
    }

    fn from_dir(dir: File, path: &Path, protected: &[PathBuf]) -> Self {
        let relative = protected
            .iter()
            .filter_map(|item| item.strip_prefix(path).ok().map(Path::to_owned))
            .collect();
        Self {
            confined: Confined(
                dir,
                None,
                relative,
                Some(path.to_owned()),
                Some(protected.to_vec()),
            ),
        }
    }

    fn parts(path: &Path) -> Result<Vec<&OsStr>> {
        let parts = path
            .strip_prefix(".")
            .unwrap_or(path)
            .components()
            .map(|part| match part {
                Component::Normal(part) if part != ".hrns" && !part.as_bytes().contains(&0) => {
                    Ok(part)
                }
                _ => Err(err!("expected a relative skill path without traversal")),
            })
            .collect::<Result<Vec<_>>>()?;
        if parts.is_empty() {
            bail!("expected a relative skill path");
        }
        Ok(parts)
    }

    fn open_child(&self, part: &OsStr) -> Result<Self> {
        let confined = &self.confined;
        let relative = Path::new(part);
        if confined.2.iter().any(|path| relative.starts_with(path)) {
            bail!("path is managed parent state");
        }
        let leaf = name(part)?;
        let dir = match open_at(&confined.0, &leaf, libc::O_RDONLY | libc::O_DIRECTORY) {
            Ok(dir) => dir,
            // Some platforms report ENOTDIR for a symlink opened as a directory.
            Err(_)
                if self
                    .stat(&leaf)
                    .is_ok_and(|stat| stat.st_mode & libc::S_IFMT == libc::S_IFLNK) =>
            {
                return Err(std::io::Error::from_raw_os_error(libc::ELOOP).into());
            }
            Err(error) => return Err(error.into()),
        };
        confined.check_actual(&dir)?;
        let absolute = confined
            .3
            .as_ref()
            .context("missing skills directory path")?
            .join(part);
        let protected = confined.4.as_deref().context("missing skills protection")?;
        Ok(Self::from_dir(dir, &absolute, protected))
    }

    pub(crate) fn subtree(&self, rel: &Path) -> Result<Self> {
        let mut parts = Self::parts(rel)?.into_iter();
        let mut tree = self.open_child(parts.next().context("expected a skill directory")?)?;
        for part in parts {
            tree = tree.open_child(part)?;
        }
        Ok(tree)
    }

    pub(crate) fn path(&self) -> Option<&Path> {
        self.confined.3.as_deref()
    }

    pub(crate) fn identity(&self) -> Result<(u64, u64)> {
        self.confined.root_identity()
    }

    fn stat(&self, leaf: &CStr) -> std::io::Result<libc::stat> {
        let mut stat = std::mem::MaybeUninit::<libc::stat>::uninit();
        if unsafe {
            libc::fstatat(
                self.confined.0.as_raw_fd(),
                leaf.as_ptr(),
                stat.as_mut_ptr(),
                libc::AT_SYMLINK_NOFOLLOW,
            )
        } < 0
        {
            return Err(std::io::Error::last_os_error());
        }
        Ok(unsafe { stat.assume_init() })
    }

    pub(crate) fn entries(&self, limit: usize) -> Result<(Vec<(OsString, EntryKind)>, bool)> {
        self.confined.check_actual(&self.confined.0)?;
        let mut stream = Entries::open(&self.confined.0)?;
        let mut entries = Vec::new();
        let mut count = 0;
        let mut truncated = false;
        while let Some(entry) = stream.next()? {
            if entry == "." || entry == ".." {
                continue;
            }
            if count == limit {
                truncated = true;
                break;
            }
            count += 1;
            if self
                .confined
                .2
                .iter()
                .any(|path| Path::new(&entry).starts_with(path))
            {
                continue;
            }
            let stat = match self.stat(&name(&entry)?) {
                Ok(stat) => stat,
                Err(error) if error.kind() == std::io::ErrorKind::NotFound => continue,
                Err(error) => return Err(error.into()),
            };
            let kind = match stat.st_mode & libc::S_IFMT {
                libc::S_IFREG if stat.st_nlink == 1 => EntryKind::File,
                libc::S_IFDIR => EntryKind::Dir,
                _ => EntryKind::Other,
            };
            entries.push((entry, kind));
        }
        entries.sort_unstable_by(|(left, _), (right, _)| left.cmp(right));
        Ok((entries, truncated))
    }

    // Discovery reads just the frontmatter prefix. Charge the bytes even if the read fails.
    pub(crate) fn read_prefix(
        &self,
        rel: &str,
        prefix_limit: usize,
        file_limit: usize,
        remaining: &mut usize,
    ) -> Result<(Vec<u8>, bool)> {
        Self::parts(Path::new(rel))?;
        let (parent, leaf) = self.confined.parent(rel, false)?;
        let file = self.confined.checked_open(&parent, &leaf, libc::O_RDONLY)?;
        let meta = file.metadata()?;
        if !meta.is_file() || meta.nlink() != 1 {
            bail!("expected a regular file with one link");
        }
        if meta.len() > file_limit as u64 {
            return Err(std::io::Error::from_raw_os_error(libc::EFBIG).into());
        }
        let limit = prefix_limit.min(*remaining);
        let mut bytes = Vec::new();
        let read = (&file).take(limit as u64).read_to_end(&mut bytes);
        *remaining -= bytes.len();
        read?;
        let size = file.metadata()?.len();
        if size > file_limit as u64 {
            return Err(std::io::Error::from_raw_os_error(libc::EFBIG).into());
        }
        Ok((bytes, size > limit as u64))
    }

    pub(crate) fn read_bytes(&self, rel: &str, limit: usize) -> Result<Vec<u8>> {
        Self::parts(Path::new(rel))?;
        self.confined.read_bytes(rel, limit)
    }

    pub(crate) fn text_lines(
        &self,
        rel: &str,
        first: u64,
        last: Option<u64>,
        allocation: usize,
    ) -> Result<TextLines> {
        Self::parts(Path::new(rel))?;
        self.confined.text_lines(
            rel,
            first,
            last.unwrap_or(u64::MAX),
            allocation,
            Self::FILE_LIMIT,
            &AtomicBool::new(false),
        )
    }

    pub(crate) fn text_page(&self, rel: &str, offset: u64, limit: usize) -> Result<TextPage> {
        Self::parts(Path::new(rel))?;
        self.confined.text_page(
            rel,
            offset,
            limit,
            Self::FILE_LIMIT,
            &AtomicBool::new(false),
        )
    }
}

#[cfg(feature = "standard")]
pub(crate) enum EntryKind {
    File,
    Dir,
    Other,
}

pub struct TextMatches {
    pub matches: Vec<(u64, String)>,
    pub truncated: bool,
    pub bytes_read: usize,
}

#[cfg(feature = "full")]
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct WorkspaceEntry {
    pub path: String,
    pub directory: bool,
    pub bytes: u64,
    pub mode: u32,
    pub mtime: (i64, u32),
}

#[cfg(feature = "full")]
struct Inventory<'a> {
    entries: Vec<WorkspaceEntry>,
    bytes: u64,
    max_bytes: u64,
    max_entries: usize,
    skip_private: bool,
    cancelled: &'a AtomicBool,
    protected: &'a [PathBuf],
}

#[cfg(feature = "full")]
impl Inventory<'_> {
    fn walk(&mut self, dir: &File, prefix: &str, depth: usize) -> Result<()> {
        if depth >= 32 { bail!("Docker workspace directory depth exceeds limit"); }
        let mut names = Entries::open(dir)?;
        while let Some(entry) = names.next()? {
            if entry == "." || entry == ".." { continue; }
            if self.cancelled.load(Ordering::Relaxed) { bail!("cancelled"); }
            if entry == ".hrns" {
                if self.skip_private { continue; }
                bail!("Docker staging contains a private-state path");
            }
            if self.entries.len() >= self.max_entries { bail!("Docker workspace entry limit exceeded"); }
            let component = entry.to_str().context("Docker workspace path must be UTF-8")?;
            let path = if prefix.is_empty() { component.to_owned() } else { format!("{prefix}/{component}") };
            if self.protected.iter().any(|protected| Path::new(&path).starts_with(protected)) {
                continue;
            }
            if path.len() > 1024 { bail!("Docker workspace path exceeds limit"); }
            let leaf = name(&entry)?;
            let file = open_at(dir, &leaf, libc::O_RDONLY)?;
            let meta = file.metadata()?;
            if meta.is_dir() {
                self.entries.push(WorkspaceEntry {path:path.clone(),directory:true,bytes:0,mode:meta.mode()&0o777,mtime:(meta.mtime(),meta.mtime_nsec() as u32)});
                self.walk(&file,&path,depth+1)?;
            } else if meta.is_file() && meta.nlink() == 1 {
                self.bytes = self.bytes.checked_add(meta.len()).context("Docker workspace size overflow")?;
                if self.bytes > self.max_bytes {
                    bail!("Docker workspace exceeds staging byte limit");
                }
                self.entries.push(WorkspaceEntry {path,directory:false,bytes:meta.len(),mode:meta.mode()&0o777,mtime:(meta.mtime(),meta.mtime_nsec() as u32)});
            } else {
                bail!("Docker staging requires regular files and directories without links");
            }
        }
        Ok(())
    }
}

struct Entries(*mut libc::DIR);
impl Drop for Entries {
    fn drop(&mut self) {
        unsafe {
            libc::closedir(self.0);
        }
    }
}

// readdir uses a per-thread errno and storage owned by this directory stream.
#[cfg(target_os = "macos")]
unsafe fn errno_pointer() -> *mut libc::c_int {
    unsafe { libc::__error() }
}
#[cfg(target_os = "linux")]
unsafe fn errno_pointer() -> *mut libc::c_int {
    unsafe { libc::__errno_location() }
}

impl Entries {
    fn open(dir: &File) -> Result<Self> {
        use std::os::fd::IntoRawFd;
        // Open a fresh description so enumeration cannot move the pinned root's offset.
        let file = open_at(dir, &CString::new(".")?, libc::O_RDONLY | libc::O_DIRECTORY)?;
        let fd = file.into_raw_fd();
        let stream = unsafe { libc::fdopendir(fd) };
        if stream.is_null() {
            let error = std::io::Error::last_os_error();
            unsafe {
                libc::close(fd);
            }
            return Err(error.into());
        }
        Ok(Self(stream))
    }

    fn next(&mut self) -> Result<Option<OsString>> {
        unsafe {
            *errno_pointer() = 0;
            let entry = libc::readdir(self.0);
            if entry.is_null() {
                let code = *errno_pointer();
                if code != 0 {
                    return Err(std::io::Error::from_raw_os_error(code).into());
                }
                return Ok(None);
            }
            Ok(Some(
                OsStr::from_bytes(CStr::from_ptr((*entry).d_name.as_ptr()).to_bytes()).to_owned(),
            ))
        }
    }
}

struct Listing<'a> {
    paths: Vec<String>,
    visited: usize,
    truncated: bool,
    cancelled: &'a AtomicBool,
    protected: &'a [PathBuf],
}

impl Listing<'_> {
    fn walk(&mut self, dir: &File, relative: &Path, depth: usize) -> Result<()> {
        if depth >= 32 {
            self.truncated = true;
            return Ok(());
        }
        let mut entries = Entries::open(dir)?;
        let mut directories = Vec::new();
        while let Some(entry) = entries.next()? {
            if self.cancelled.load(Ordering::Relaxed) {
                bail!("cancelled");
            }
            if [
                ".",
                "..",
                ".git",
                ".hrns",
                "target",
                "node_modules",
                ".venv",
            ]
            .iter()
            .any(|n| entry == *n)
            {
                continue;
            }
            self.visited += 1;
            if self.visited > 20_000 || self.paths.len() >= 2000 {
                self.truncated = true;
                break;
            }
            let leaf = name(&entry)?;
            if self.protected.iter().any(|path| relative.join(&entry).starts_with(path)) {continue;}
            let mut meta = std::mem::MaybeUninit::<libc::stat>::uninit();
            if unsafe {
                libc::fstatat(
                    dir.as_raw_fd(),
                    leaf.as_ptr(),
                    meta.as_mut_ptr(),
                    libc::AT_SYMLINK_NOFOLLOW,
                )
            } < 0
            {
                return Err(std::io::Error::last_os_error().into());
            }
            let meta = unsafe { meta.assume_init() };
            match meta.st_mode & libc::S_IFMT {
                libc::S_IFREG if meta.st_nlink == 1 => {
                    self.paths.push(relative.join(&entry).to_string_lossy().into_owned())
                }
                libc::S_IFDIR => {
                    if directories.len() >= 2000 { self.truncated = true; }
                    else { directories.push(entry); }
                }
                _ => (),
            }
        }
        // Visit files in this directory before a large nested tree consumes
        // the bounded listing. This keeps shallow tests visible to search.
        for entry in directories {
            if self.paths.len() >= 2000 || self.visited > 20_000 {
                self.truncated = true;
                break;
            }
            let opened = open_at(dir, &name(&entry)?, libc::O_RDONLY | libc::O_DIRECTORY)?;
            let child = relative.join(entry);
            self.walk(&opened, &child, depth + 1)?;
        }
        Ok(())
    }
}

fn name(value: &OsStr) -> Result<CString> {
    CString::new(value.as_bytes()).context("path contains NUL")
}

fn open_at(parent: &File, path: &CStr, flags: i32) -> std::io::Result<File> {
    // parent and path remain valid for the call; ownership of the new fd is transferred once.
    let fd = unsafe {
        libc::openat(
            parent.as_raw_fd(),
            path.as_ptr(),
            flags | libc::O_CLOEXEC | libc::O_NOFOLLOW | libc::O_NONBLOCK,
            0o600,
        )
    };
    if fd < 0 {
        return Err(std::io::Error::last_os_error());
    }
    Ok(unsafe { File::from_raw_fd(fd) })
}

#[cfg(target_os="macos")]
pub(crate) fn descriptor_path(file:&File)->Result<PathBuf> {
    let mut buffer=[0i8; libc::PATH_MAX as usize];
    if unsafe{libc::fcntl(file.as_raw_fd(),libc::F_GETPATH,buffer.as_mut_ptr())}<0 {
        return Err(std::io::Error::last_os_error().into());
    }
    Ok(PathBuf::from(OsStr::from_bytes(unsafe{CStr::from_ptr(buffer.as_ptr())}.to_bytes())))
}

#[cfg(target_os="linux")]
pub(crate) fn descriptor_path(file:&File)->Result<PathBuf> {
    Ok(std::fs::read_link(format!("/proc/self/fd/{}",file.as_raw_fd()))?)
}

impl Confined {
    #[cfg(feature = "full")]
    pub fn private_named_usage(&self, prefix: &str, suffix: &str,
        max_entries: usize, max_bytes: u64) -> Result<(usize, u64)> {
        let mut entries = Entries::open(&self.0)?;
        let mut count = 0usize;
        let mut bytes = 0u64;
        while let Some(entry) = entries.next()? {
            let Some(name) = entry.to_str() else { continue };
            if !name.starts_with(prefix) || !name.ends_with(suffix) { continue; }
            let file = open_at(&self.0, &CString::new(name)?, libc::O_RDONLY)?;
            let meta = file.metadata()?;
            if !meta.is_file() || meta.nlink() != 1 {
                bail!("private record is not a regular single-link file");
            }
            count = count.checked_add(1).context("private record count overflow")?;
            bytes = bytes.checked_add(meta.len()).context("private record size overflow")?;
            if count > max_entries || bytes > max_bytes {
                bail!("private record aggregate quota exceeded");
            }
        }
        Ok((count, bytes))
    }

    #[cfg(feature = "full")]
    pub fn workspace_inventory(&self, skip_private: bool, cancelled: &AtomicBool, max_bytes: u64,
        max_entries: usize) -> Result<Vec<WorkspaceEntry>> {
        self.remote_only("workspace inventory")?;
        if max_bytes == 0 || max_bytes > crate::config::MAX_DOCKER_WORKSPACE_MIB*1024*1024 {bail!("invalid Docker staging byte limit");}
        if !(16..=1_048_576).contains(&max_entries) {bail!("invalid Docker staging entry limit");}
        let mut inventory = Inventory {entries:Vec::new(),bytes:0,max_bytes,max_entries,skip_private,cancelled,protected:&self.2};
        inventory.walk(&self.0,"",0)?;
        inventory.entries.sort_by(|a,b|a.path.cmp(&b.path));
        Ok(inventory.entries)
    }
    /// Cooperating hrns processes lock the pinned directory inode without a lock file.
    /// This does not prevent writes by unrelated programs which ignore advisory locks.
    pub fn workspace_lock(&self) -> Result<File> {
        self.try_workspace_lock()?
            .context("another hrns process is using this workspace")
    }

    pub fn try_workspace_lock(&self) -> Result<Option<File>> {
        let lock = open_at(
            &self.0,
            &CString::new(".")?,
            libc::O_RDONLY | libc::O_DIRECTORY,
        )?;
        match lock.try_lock() {
            Ok(()) => Ok(Some(lock)),
            Err(std::fs::TryLockError::WouldBlock) => Ok(None),
            Err(std::fs::TryLockError::Error(error)) => Err(error.into()),
        }
    }

    /// Own a trusted parent's inherited directory description without unlocking
    /// it on drop. The parent must remain idle while its child uses the workspace.
    pub fn inherited_workspace_lock(&self, fd: i32) -> Result<File> {
        if fd < 3 || unsafe { libc::fcntl(fd, libc::F_GETFD) } < 0 {
            bail!("invalid inherited workspace lock descriptor");
        }
        let lock = unsafe { File::from_raw_fd(fd) };
        if unsafe { libc::fcntl(fd, libc::F_SETFD, libc::FD_CLOEXEC) } < 0 {
            return Err(std::io::Error::last_os_error().into());
        }
        let expected = self.0.metadata()?;
        let actual = lock.metadata()?;
        if !actual.is_dir() || actual.dev() != expected.dev() || actual.ino() != expected.ino() {
            bail!("inherited workspace lock does not identify the pinned workspace");
        }
        // flock is attached to the shared open description. A separately opened
        // descriptor cannot bypass an existing owner: this still fails closed.
        lock.try_lock()
            .context("inherited workspace lock conflicts with another owner")?;
        Ok(lock)
    }

    pub fn private_state(root: &Path) -> Result<Self> {
        let root = Self::open(root)?;
        let leaf = CString::new(".hrns")?;
        if unsafe { libc::mkdirat(root.0.as_raw_fd(), leaf.as_ptr(), 0o700) } < 0 {
            let error = std::io::Error::last_os_error();
            if error.kind() != std::io::ErrorKind::AlreadyExists {
                return Err(error.into());
            }
        }
        let dir = open_at(&root.0, &leaf, libc::O_RDONLY | libc::O_DIRECTORY)?;
        let meta = dir.metadata()?;
        if meta.uid() != unsafe { libc::geteuid() } || meta.mode() & 0o077 != 0 {
            bail!("state directory must be owned by this user with private permissions");
        }
        // Publish .hrns itself even after a previous owner's interrupted mkdir.
        // Sync on open as well as creation; existence alone proves no past fence.
        root.sync_directory()?;
        let state = Self(dir, None, Vec::new(), None, None);
        state.ensure_state_gitignore()?;
        Ok(state)
    }

    fn ensure_state_gitignore(&self) -> Result<()> {
        // Keep an operator's existing rules, including entries created concurrently.
        let mut stat = std::mem::MaybeUninit::<libc::stat>::uninit();
        if unsafe { libc::fstatat(self.0.as_raw_fd(), c".gitignore".as_ptr(),
            stat.as_mut_ptr(), libc::AT_SYMLINK_NOFOLLOW) } == 0 {
            return Ok(());
        }
        let error = std::io::Error::last_os_error();
        if error.kind() != std::io::ErrorKind::NotFound { return Err(error.into()); }
        match self.write_with_mode(".gitignore", true, true, |file| {
            file.write_all(b"*\n")?;
            Ok(())
        }) {
            Err(error) if error.downcast_ref::<std::io::Error>()
                .is_some_and(|e| e.kind() == std::io::ErrorKind::AlreadyExists) => Ok(()),
            result => result,
        }
    }

    #[cfg(any(feature = "full", target_os = "linux"))]
    pub fn private_state_existing(root: &Path) -> Result<Self> {
        Self::open(root)?.open_private_state_existing()
    }

    pub(crate) fn open_private_state_existing(&self) -> Result<Self> {
        let leaf = CString::new(".hrns")?;
        let dir = open_at(&self.0, &leaf, libc::O_RDONLY | libc::O_DIRECTORY)?;
        let meta = dir.metadata()?;
        if meta.uid() != unsafe { libc::geteuid() } || meta.mode() & 0o077 != 0 {
            bail!("state directory must be owned by this user with private permissions");
        }
        Ok(Self(dir, None, Vec::new(), None, None))
    }

    pub fn private_file(&self, leaf: &str, flags: i32) -> std::io::Result<File> {
        if Path::new(leaf).components().count() != 1
            || !matches!(
                Path::new(leaf).components().next(),
                Some(Component::Normal(_))
            )
        {
            return Err(std::io::Error::new(
                std::io::ErrorKind::InvalidInput,
                "expected one file name",
            ));
        }
        let leaf = CString::new(leaf).map_err(|_| {
            std::io::Error::new(std::io::ErrorKind::InvalidInput, "file name contains NUL")
        })?;
        for _ in 0..32 {
            let file = open_at(&self.0, &leaf, flags)?;
            let meta = file.metadata()?;
            if meta.nlink() == 0 {
                // An atomic rename may have removed the old inode after openat.
                // Reopen the current leaf; an unlinked lock file is unsafe to use.
                std::thread::yield_now();
                continue;
            }
            if !meta.is_file()
                || meta.nlink() != 1
                || meta.uid() != unsafe { libc::geteuid() }
                || meta.mode() & 0o077 != 0
            {
                return Err(std::io::Error::new(
                    std::io::ErrorKind::PermissionDenied,
                    "state file type, links or permissions are unsafe",
                ));
            }
            return Ok(file);
        }
        Err(std::io::Error::new(
            std::io::ErrorKind::WouldBlock,
            "state file changed during open",
        ))
    }

    #[cfg(feature="full")]
    pub(crate) fn private_subdirectory(&self, leaf:&str, exclusive:bool)->Result<Self>{
        let (parent,leaf)=self.parent(leaf,false)?;
        if unsafe {libc::mkdirat(parent.as_raw_fd(),leaf.as_ptr(),0o700)}<0 {
            let e=std::io::Error::last_os_error();
            if exclusive || e.kind()!=std::io::ErrorKind::AlreadyExists {return Err(e.into());}
        }
        let dir=open_at(&parent,&leaf,libc::O_RDONLY|libc::O_DIRECTORY)?;
        let meta=dir.metadata()?;
        if meta.uid()!=unsafe {libc::geteuid()} || meta.mode() & 0o077 != 0 {bail!("unsafe private directory");}
        parent.sync_all()?;
        Ok(Self(dir,None,Vec::new(),None,None))
    }

    #[cfg(feature = "full")]
    pub(crate) fn open_private_subdirectory(&self, leaf: &str) -> std::io::Result<Self> {
        if leaf == "." || leaf == ".." || leaf.contains('/') {
            return Err(std::io::Error::new(
                std::io::ErrorKind::InvalidInput,
                "expected one directory name",
            ));
        }
        let leaf = CString::new(leaf).map_err(std::io::Error::other)?;
        let dir = open_at(&self.0, &leaf, libc::O_RDONLY | libc::O_DIRECTORY)?;
        let meta = dir.metadata()?;
        if meta.uid() != unsafe { libc::geteuid() } || meta.mode() & 0o077 != 0 {
            return Err(std::io::Error::new(
                std::io::ErrorKind::PermissionDenied,
                "unsafe private directory",
            ));
        }
        Ok(Self(dir, None, Vec::new(), None, None))
    }

    #[cfg(feature = "full")]
    pub(crate) fn private_leaf_exists(&self, leaf: &str) -> Result<bool> {
        let (parent, leaf) = self.parent(leaf, false)?;
        let mut stat = std::mem::MaybeUninit::<libc::stat>::uninit();
        if unsafe { libc::fstatat(parent.as_raw_fd(), leaf.as_ptr(), stat.as_mut_ptr(), libc::AT_SYMLINK_NOFOLLOW) } == 0 {
            return Ok(true);
        }
        let error = std::io::Error::last_os_error();
        if error.kind() == std::io::ErrorKind::NotFound { return Ok(false); }
        Err(error.into())
    }

    #[cfg(feature = "full")]
    pub(crate) fn rename_private_leaf(&self, from: &str, to: &str) -> Result<()> {
        let (parent, from) = self.parent(from, false)?;
        let (destination, to) = self.parent(to, false)?;
        if unsafe { libc::renameat(parent.as_raw_fd(), from.as_ptr(), destination.as_raw_fd(), to.as_ptr()) } < 0 {
            return Err(std::io::Error::last_os_error().into());
        }
        destination.sync_all()?;
        Ok(())
    }

    #[cfg(feature = "full")]
    pub(crate) fn write_private_with(
        &self, name: &str, fill: impl FnOnce(&mut File) -> Result<()>,
    ) -> Result<()> {
        self.write_with(name, true, fill)
    }

    #[cfg(feature = "full")]
    pub(crate) fn remove_private_leaf(&self, name: &str) -> Result<()> {
        let (parent, leaf) = self.parent(name, false)?;
        if unsafe { libc::unlinkat(parent.as_raw_fd(), leaf.as_ptr(), 0) } < 0 {
            let error = std::io::Error::last_os_error();
            if error.kind() != std::io::ErrorKind::NotFound { return Err(error.into()); }
        }
        Ok(())
    }

    /// Anonymous private scratch inode. A failed verification leaves no path.
    #[cfg(feature = "full")]
    pub(crate) fn private_scratch(&self) -> Result<File> {
        use std::os::fd::FromRawFd;
        let mut random = [0; 16];
        getrandom::getrandom(&mut random).map_err(|_| err!("cannot allocate private scratch name"))?;
        let name = CString::new(format!(".tmp.{}.{:032x}", std::process::id(), u128::from_ne_bytes(random)))?;
        let fd = unsafe { libc::openat(self.0.as_raw_fd(), name.as_ptr(),
            libc::O_RDWR | libc::O_CREAT | libc::O_EXCL | libc::O_NOFOLLOW | libc::O_CLOEXEC, 0o600) };
        if fd < 0 { return Err(std::io::Error::last_os_error().into()); }
        let file = unsafe { File::from_raw_fd(fd) };
        if unsafe { libc::unlinkat(self.0.as_raw_fd(), name.as_ptr(), 0) } < 0 {
            return Err(std::io::Error::last_os_error().into());
        }
        Ok(file)
    }

    pub fn names(&self, limit: usize) -> Result<Vec<OsString>> {
        let mut entries = Entries::open(&self.0)?;
        let mut names = Vec::new();
        while let Some(entry) = entries.next()? {
            if entry == "." || entry == ".." {
                continue;
            }
            if names.len() >= limit {
                bail!("state directory entry limit exceeded");
            }
            names.push(entry);
        }
        Ok(names)
    }

    pub fn files(&self, path: &str, cancelled: &AtomicBool) -> Result<(Vec<String>, bool)> {
        if let Some(env) = &self.1 { let v = env.call(serde_json::json!({"op":"files","path":path}))?; return Ok((serde_json::from_value(v[0].clone())?, v[1].as_bool().unwrap_or(false))); }
        if cancelled.load(Ordering::Relaxed) {
            bail!("cancelled");
        }
        let relative = Path::new(path);
        let root = relative
            .components()
            .all(|c| matches!(c, Component::CurDir));
        let file = if root {
            self.0.try_clone()?
        } else {
            let (parent, leaf) = self.parent(path, false)?;
            self.checked_open(&parent, &leaf, libc::O_RDONLY)?
        };
        let meta = file.metadata()?;
        let mut protected=self.2.clone();
        if let Some(absolute)=&self.4 { protected.extend(absolute.iter().cloned()); }
        let mut listing = Listing {
            paths: Vec::new(),
            visited: 0,
            truncated: false,
            cancelled,
            protected: &protected,
        };
        let relative = if root {
            PathBuf::new()
        } else {
            if relative.is_absolute() && self.4.is_some() { descriptor_path(&file)? }
            else { relative.to_path_buf() }
        };
        if meta.is_dir() {
            listing.walk(&file, &relative, 0)?;
        } else if meta.is_file() && meta.nlink() == 1 {
            listing.paths.push(relative.to_string_lossy().into_owned());
        } else {
            bail!("expected a directory or regular file with one link");
        }
        listing.paths.sort();
        Ok((listing.paths, listing.truncated))
    }

    #[cfg(feature = "full")]
    pub fn find_paths(&self, path: &str, query: &str, byte_limit: usize,
        cancelled: &AtomicBool) -> Result<(Vec<String>, bool, bool)> {
        if let Some(env) = &self.1 { let v = env.call(serde_json::json!({"op":"find_paths","path":path,"query":query,"byte_limit":byte_limit}))?; return Ok((serde_json::from_value(v[0].clone())?, v[1].as_bool().unwrap_or(false), v[2].as_bool().unwrap_or(false))); }
        if query.is_empty() || query.len() > 128 || byte_limit == 0 || byte_limit > 65_536 {
            bail!("invalid path search bounds");
        }
        if cancelled.load(Ordering::Relaxed) { bail!("cancelled"); }
        let relative = Path::new(path);
        let root = relative.components().all(|component| matches!(component, Component::CurDir));
        let start = if root {
            self.0.try_clone()?
        } else {
            let (parent, leaf) = self.parent(path, false)?;
            self.checked_open(&parent, &leaf, libc::O_RDONLY)?
        };
        let start_path = if root { PathBuf::new() }
            else if relative.is_absolute() && self.4.is_some() { descriptor_path(&start)? }
            else { relative.to_path_buf() };
        let meta = start.metadata()?;
        let needle = query.to_ascii_lowercase();
        let mut found = Vec::new();
        let mut bytes = 0usize;
        let mut result_truncated = false;
        let mut listing_truncated = false;
        if meta.is_file() && meta.nlink() == 1 {
            let name = start_path.to_string_lossy().into_owned();
            if name.to_ascii_lowercase().contains(&needle) && name.len() <= byte_limit {
                found.push(name);
            }
            return Ok((found, false, false));
        }
        if !meta.is_dir() { bail!("expected a directory or regular file with one link"); }
        let mut pending = std::collections::VecDeque::new();
        pending.push_back((start, start_path, 0usize));
        let mut visited = 0usize;
        'search: while let Some((dir, prefix, depth)) = pending.pop_front() {
            let mut entries = Entries::open(&dir)?;
            while let Some(entry) = entries.next()? {
                if cancelled.load(Ordering::Relaxed) { bail!("cancelled"); }
                if [".", "..", ".git", ".hrns", "target", "node_modules", ".venv"]
                    .iter().any(|skip| entry == *skip) { continue; }
                visited += 1;
                if visited > 20_000 { listing_truncated = true; break 'search; }
                let leaf = name(&entry)?;
                let mut stat = std::mem::MaybeUninit::<libc::stat>::uninit();
                if unsafe { libc::fstatat(dir.as_raw_fd(), leaf.as_ptr(), stat.as_mut_ptr(),
                    libc::AT_SYMLINK_NOFOLLOW) } < 0 {
                    return Err(std::io::Error::last_os_error().into());
                }
                let stat = unsafe { stat.assume_init() };
                let child = prefix.join(&entry);
                if self.2.iter().any(|path|child.starts_with(path))
                    || self.4.as_ref().is_some_and(|paths|paths.iter().any(|path|child.starts_with(path))) {
                    continue;
                }
                match stat.st_mode & libc::S_IFMT {
                    libc::S_IFREG if stat.st_nlink == 1 => {
                        let name = child.to_string_lossy().into_owned();
                        if name.to_ascii_lowercase().contains(&needle) {
                            let size = serde_json::to_string(&name)?.len() + 1;
                            if found.len() >= 64 || bytes + size > byte_limit {
                                result_truncated = true;
                                break 'search;
                            }
                            bytes += size;
                            found.push(name);
                        }
                    }
                    libc::S_IFDIR => {
                        let preferred = depth == 0 && ["src", "tests", "test", "app", "lib"]
                            .iter().any(|name| entry == *name);
                        if depth >= 31 {
                            listing_truncated = true;
                        } else {
                            if pending.len() >= 128 {
                                listing_truncated = true;
                                if preferred { pending.pop_back(); } else { continue; }
                            }
                            let opened = open_at(&dir, &leaf, libc::O_RDONLY | libc::O_DIRECTORY)?;
                            self.check_actual(&opened)?;
                            if preferred {
                                pending.push_front((opened, child, depth + 1));
                            } else {
                                pending.push_back((opened, child, depth + 1));
                            }
                        }
                    }
                    _ => (),
                }
            }
        }
        Ok((found, result_truncated, listing_truncated))
    }
    pub fn open(root: &Path) -> Result<Self> {
        let canonical=root.canonicalize()?;
        let mut protected=Vec::new();
        #[cfg(any(target_os="macos",target_os="linux"))]
        for path in crate::task_roots::managed_paths()? {
            if let Ok(relative)=path.strip_prefix(&canonical)
                && !relative.as_os_str().is_empty() {protected.push(relative.to_path_buf());}
        }
        if let Some(key)=std::env::var_os("HRNS_API_KEY_FILE") {
            let key=PathBuf::from(key);
            let key=key.canonicalize().unwrap_or(key);
            if let Ok(relative)=key.strip_prefix(&canonical)
                && !relative.as_os_str().is_empty() {
                    protected.push(relative.to_path_buf());
                    if let Some(parent)=relative.parent().filter(|p|!p.as_os_str().is_empty()) {
                        protected.push(parent.to_path_buf());
                    }
                }
        }
        Ok(Self(
            OpenOptions::new()
                .read(true)
                .custom_flags(libc::O_DIRECTORY | libc::O_NOFOLLOW | libc::O_CLOEXEC)
                .open(root)?,
            None,
            protected,
            Some(canonical),
            None,
        ))
    }

    pub fn with_full_files(mut self) -> Result<Self> {
        let mut protected=crate::task_roots::managed_paths()?;
        if let Some(key)=std::env::var_os("HRNS_API_KEY_FILE") {
            let path=PathBuf::from(key);
            let path=path.canonicalize().unwrap_or(path);
            protected.push(path);
        }
        self.4=Some(protected);
        Ok(self)
    }

    pub fn with_environment(mut self, client: std::sync::Arc<crate::environment::Client>) -> Self {
        self.1 = Some(client);
        self
    }

    pub fn environment(&self) -> Option<&std::sync::Arc<crate::environment::Client>> { self.1.as_ref() }

    #[allow(dead_code)] // used by Standard and Full streaming operations
    fn remote_only(&self, what: &str) -> Result<()> {
        if self.1.is_some() { bail!("{what} is not available in a remote execution environment"); }
        Ok(())
    }

    pub(crate) fn sync_directory(&self)->Result<()> {self.0.sync_all()?;Ok(())}

    #[cfg_attr(not(feature = "full"), allow(dead_code))] // Full coordinator binding only.
    pub(crate) fn root_identity(&self) -> Result<(u64,u64)> {
        let metadata=self.0.metadata()?;
        Ok((metadata.dev(),metadata.ino()))
    }

    #[cfg(feature = "full")]
    pub(crate) fn check_root_identity(&self,root:&Path)->Result<()> {
        if root.canonicalize()?!=root || Self::open(root)?.root_identity()?!=self.root_identity()? {
            bail!("workspace directory identity changed");
        }
        Ok(())
    }

    fn checked_open(&self,parent:&File,leaf:&CString,flags:i32)->Result<File> {
        let file=open_at(parent,leaf,flags)?;
        self.check_actual(&file)?;
        Ok(file)
    }

    fn check_actual(&self,file:&File)->Result<()> {
        if let Some(protected)=&self.4 {
            let actual=descriptor_path(file)?;
            if protected.iter().any(|path|actual.starts_with(path)) {
                bail!("path is managed parent state; choose a file outside it");
            }
        }
        Ok(())
    }

    fn parent(&self, path: &str, create: bool) -> Result<(File, CString)> {
        let original=Path::new(path);
        if original.components().any(|component|matches!(component,Component::ParentDir)) {
            bail!("path must stay in workspace and outside .hrns");
        }
        let normalized=if original.is_absolute() {
            let leaf=original.file_name().context("expected a file path")?;
            crate::task_roots::resolve_managed(original.parent().context("expected a file path")?)?
                .join(leaf)
        } else {original.to_path_buf()};
        let requested=normalized.as_path();
        let (requested, mut dir, outside)=if requested.is_absolute() {
            let root=self.3.as_ref().context("absolute paths require a workspace root")?;
            if let Ok(relative)=requested.strip_prefix(root) {
                (relative,self.0.try_clone()?,false)
            } else {
                let protected=self.4.as_ref().context("path must stay in workspace")?;
                if protected.iter().any(|item|requested.starts_with(item)) {
                    bail!("path is managed parent state; choose a file outside it");
                }
                (requested,OpenOptions::new().read(true)
                    .custom_flags(libc::O_DIRECTORY|libc::O_NOFOLLOW|libc::O_CLOEXEC)
                    .open("/")?,true)
            }
        } else {(requested,self.0.try_clone()?,false)};
        let mut parts = Vec::new();
        for part in requested.components() {
            match part {
                Component::Normal(p) if p != ".hrns" => parts.push(name(p)?),
                Component::CurDir | Component::RootDir if outside => (),
                Component::CurDir => (),
                _ => bail!("path must stay in workspace and outside .hrns"),
            }
        }
        if !outside && self.2.iter().any(|protected|requested.starts_with(protected)) {
            bail!("path is managed parent state; choose a workspace file outside it");
        }
        let leaf = parts.pop().context("expected a file path")?;
        for part in parts {
            let opened = open_at(&dir, &part, libc::O_RDONLY | libc::O_DIRECTORY);
            dir = match opened {
                Ok(next) => next,
                Err(e) if create && e.kind() == std::io::ErrorKind::NotFound => {
                    // A concurrent creator is acceptable only if the subsequent no-follow open succeeds.
                    if unsafe { libc::mkdirat(dir.as_raw_fd(), part.as_ptr(), 0o700) } < 0 {
                        let error = std::io::Error::last_os_error();
                        if error.kind() != std::io::ErrorKind::AlreadyExists {
                            return Err(error.into());
                        }
                    }
                    open_at(&dir, &part, libc::O_RDONLY | libc::O_DIRECTORY)?
                }
                Err(e) => return Err(e.into()),
            };
            self.check_actual(&dir)?;
        }
        Ok((dir, leaf))
    }

    pub fn read(&self, path: &str, limit: usize) -> Result<String> {
        if let Some(env) = &self.1 { return env.text("read", serde_json::json!({"path":path,"limit":limit})); }
        String::from_utf8(self.read_bytes(path, limit)?).context("file is not UTF-8 text")
    }

    #[cfg(feature = "full")]
    pub(crate) fn read_optional_mcp_config(&self) -> Result<Option<Vec<u8>>> {
        const LIMIT: usize = 256 * 1024;
        let file = match open_at(&self.0, c".mcp.json", libc::O_RDONLY) {
            Ok(file) => file,
            Err(error) if error.kind() == std::io::ErrorKind::NotFound => return Ok(None),
            Err(error) => return Err(error.into()),
        };
        let meta = file.metadata()?;
        if !meta.is_file() || meta.nlink() != 1 || meta.len() > LIMIT as u64 {
            bail!("workspace .mcp.json must be a bounded single-link regular file");
        }
        let mut bytes = Vec::new();
        file.take(LIMIT as u64 + 1).read_to_end(&mut bytes)?;
        if bytes.len() > LIMIT { bail!("workspace .mcp.json exceeds the byte limit"); }
        Ok(Some(bytes))
    }

    pub fn read_bytes(&self, path: &str, limit: usize) -> Result<Vec<u8>> {
        if let Some(env) = &self.1 { return crate::environment::unhex(&env.text("read_bytes", serde_json::json!({"path":path,"limit":limit}))?); }
        let (parent, leaf) = self.parent(path, false)?;
        let file = self.checked_open(&parent, &leaf, libc::O_RDONLY)?;
        let meta = file.metadata()?;
        if !meta.is_file() || meta.nlink() != 1 {
            bail!("expected a regular file with one link");
        }
        let mut bytes = Vec::new();
        file.take(limit as u64 + 1).read_to_end(&mut bytes)?;
        if bytes.len() > limit {
            bail!("file exceeds byte limit");
        }
        Ok(bytes)
    }

    #[cfg(feature = "standard")]
    pub fn sha256_receipt(&self, path: &str, limit: usize, cancelled: &AtomicBool) -> Result<(usize, String)> {
        if let Some(env) = &self.1 { let v = env.call(serde_json::json!({"op":"sha256_receipt","path":path,"limit":limit}))?; return Ok((v[0].as_u64().unwrap_or(0) as usize, v[1].as_str().unwrap_or("").to_owned())); }
        let (size, hash, _) = self.local_file_receipt(path, limit, cancelled)?;
        Ok((size, hash))
    }

    #[cfg(feature = "standard")]
    /// A receipt for a file too large to hash: its size, modification and change times and inode.
    /// Any write through the file system moves the change time, so an edit still shows.
    pub fn local_file_stamp(&self, path: &str) -> Result<(String, bool)> {
        let (parent, leaf) = self.parent(path, false)?;
        let file = self.checked_open(&parent, &leaf, libc::O_RDONLY)?;
        let m = file.metadata()?;
        if !m.is_file() || m.nlink() != 1 {
            bail!("expected a regular file with one link");
        }
        Ok((format!("stamp:{}:{}.{}:{}.{}:{}", m.len(), m.mtime(), m.mtime_nsec(), m.ctime(), m.ctime_nsec(), m.ino()),
            m.mode() & 0o100 != 0))
    }

    #[cfg(feature = "standard")]
    pub fn local_file_receipt(&self, path: &str, limit: usize, cancelled: &AtomicBool) -> Result<(usize, String, bool)> {
        use sha2::{Digest, Sha256};
        let (parent, leaf) = self.parent(path, false)?;
        let mut file = self.checked_open(&parent, &leaf, libc::O_RDONLY)?;
        let before = file.metadata()?;
        if !before.is_file() || before.nlink() != 1 {
            bail!("expected a regular file with one link");
        }
        if before.len() > limit as u64 {
            bail!("file exceeds byte limit");
        }
        let mut digest = Sha256::new();
        let mut buffer = [0u8; 65536];
        let mut total = 0usize;
        loop {
            if cancelled.load(Ordering::Relaxed) { bail!("cancelled"); }
            let count = file.read(&mut buffer)?;
            if count == 0 { break; }
            total = total.checked_add(count).context("file size overflow")?;
            if total > limit { bail!("file exceeds byte limit"); }
            digest.update(&buffer[..count]);
        }
        if cancelled.load(Ordering::Relaxed) { bail!("cancelled"); }
        let after = file.metadata()?;
        if !after.is_file() || after.nlink() != 1 || after.len() != total as u64
            || before.len() != after.len()
            || before.mtime() != after.mtime() || before.mtime_nsec() != after.mtime_nsec()
            || before.ctime() != after.ctime() || before.ctime_nsec() != after.ctime_nsec()
        {
            bail!("file changed during SHA-256 receipt");
        }
        Ok((total, format!("{:x}", digest.finalize()), after.mode() & 0o100 != 0))
    }

    #[cfg(feature = "full")]
    pub fn copy_verified<W: Write>(&self, path: &str, mut output: W, limit: usize,
        expected_bytes: u64, expected_sha256: &[u8; 32], cancelled: &AtomicBool) -> Result<()> {
        self.remote_only("verified copy")?;
        use sha2::{Digest, Sha256};
        let (parent, leaf) = self.parent(path, false)?;
        let mut file = self.checked_open(&parent, &leaf, libc::O_RDONLY)?;
        let before = file.metadata()?;
        if !before.is_file() || before.nlink() != 1 || before.len() != expected_bytes
            || before.len() > limit as u64 {
            bail!("source file changed or exceeds copy limit");
        }
        let mut digest = Sha256::new();
        let mut buffer = [0u8; 65536];
        let mut total = 0u64;
        loop {
            if cancelled.load(Ordering::Relaxed) { bail!("cancelled"); }
            let count = file.read(&mut buffer)?;
            if count == 0 { break; }
            total = total.checked_add(count as u64).context("copy size overflow")?;
            if total > expected_bytes || total > limit as u64 { bail!("source changed during copy"); }
            output.write_all(&buffer[..count])?;
            digest.update(&buffer[..count]);
        }
        if cancelled.load(Ordering::Relaxed) { bail!("cancelled"); }
        let after = file.metadata()?;
        let actual_sha256: [u8; 32] = digest.finalize().into();
        if !after.is_file() || after.nlink() != 1 || total != expected_bytes
            || after.len() != before.len()
            || before.mtime() != after.mtime() || before.mtime_nsec() != after.mtime_nsec()
            || before.ctime() != after.ctime() || before.ctime_nsec() != after.ctime_nsec()
            || actual_sha256 != *expected_sha256 {
            bail!("source changed during copy");
        }
        Ok(())
    }

    #[cfg(feature = "standard")]
    pub fn with_verified_reader<T>(&self, path: &str, limit: usize,
        expected: (u64, &[u8; 32]), cancelled: &AtomicBool,
        consume: impl FnOnce(&mut dyn Read) -> Result<T>) -> Result<T> {
        self.remote_only("verified reading")?;
        use sha2::{Digest, Sha256};
        struct Reader<'a> {
            file: &'a mut File,
            digest: Sha256,
            bytes: u64,
            limit: u64,
            cancelled: &'a AtomicBool,
        }
        impl Read for Reader<'_> {
            fn read(&mut self, buffer: &mut [u8]) -> std::io::Result<usize> {
                if self.cancelled.load(Ordering::Relaxed) {
                    return Err(std::io::Error::new(std::io::ErrorKind::Interrupted, "cancelled"));
                }
                let count = self.file.read(buffer)?;
                self.bytes = self.bytes.checked_add(count as u64)
                    .ok_or_else(|| std::io::Error::other("file size overflow"))?;
                if self.bytes > self.limit {
                    return Err(std::io::Error::other("file exceeds read limit"));
                }
                self.digest.update(&buffer[..count]);
                Ok(count)
            }
        }
        if expected.0 > limit as u64 { bail!("file exceeds read limit"); }
        let (parent, leaf) = self.parent(path, false)?;
        let mut file = self.checked_open(&parent, &leaf, libc::O_RDONLY)?;
        let before = file.metadata()?;
        if !before.is_file() || before.nlink() != 1 || before.len() != expected.0 {
            bail!("source file changed before read");
        }
        let mut reader = Reader {file:&mut file,digest:Sha256::new(),bytes:0,
            limit:limit as u64,cancelled};
        let result = consume(&mut reader)?;
        let mut extra = [0u8; 1];
        if reader.read(&mut extra)? != 0 { bail!("source file exceeds declared size"); }
        if cancelled.load(Ordering::Relaxed) { bail!("cancelled"); }
        if reader.bytes != expected.0 { bail!("incomplete source read"); }
        let actual_sha256: [u8; 32] = reader.digest.finalize().into();
        let after = file.metadata()?;
        if !after.is_file() || after.nlink() != 1 || after.len() != before.len()
            || before.mtime() != after.mtime() || before.mtime_nsec() != after.mtime_nsec()
            || before.ctime() != after.ctime() || before.ctime_nsec() != after.ctime_nsec()
            || actual_sha256 != *expected.1 {
            bail!("source changed during read");
        }
        Ok(result)
    }

    pub fn text_page(
        &self,
        path: &str,
        offset: u64,
        page_bytes: usize,
        file_limit: usize,
        cancelled: &AtomicBool,
    ) -> Result<TextPage> {
        if let Some(env) = &self.1 { let v = env.call(serde_json::json!({"op":"text_page","path":path,"offset":offset,"page_bytes":page_bytes,"file_limit":file_limit}))?; return Ok(TextPage { content: v[0].as_str().unwrap_or("").to_owned(), byte_offset: v[1].as_u64().unwrap_or(0), file_bytes: v[2].as_u64().unwrap_or(0), bytes_read: v[3].as_u64().unwrap_or(0) as usize }); }
        if !(4..=65536).contains(&page_bytes) {
            bail!("page size outside limit");
        }
        if cancelled.load(Ordering::Relaxed) {
            bail!("cancelled");
        }
        let (parent, leaf) = self.parent(path, false)?;
        let mut file = self.checked_open(&parent, &leaf, libc::O_RDONLY)?;
        let before = file.metadata()?;
        if !before.is_file() || before.nlink() != 1 {
            bail!("expected a regular file with one link");
        }
        if before.len() > file_limit as u64 {
            bail!("file exceeds byte limit");
        }
        if offset > before.len() {
            bail!("byte_offset beyond file");
        }
        // Up to three bytes on either side suffice for UTF-8 boundaries. Never
        // read or allocate the whole file to serve a small page.
        let base = offset.saturating_sub(3);
        file.seek(SeekFrom::Start(base))?;
        let mut bytes = Vec::with_capacity(page_bytes + 6);
        (&mut file)
            .take((page_bytes + 6) as u64)
            .read_to_end(&mut bytes)?;
        if cancelled.load(Ordering::Relaxed) {
            bail!("cancelled");
        }
        let after = file.metadata()?;
        if before.len() != after.len()
            || after.nlink() != 1
            || before.mtime() != after.mtime()
            || before.mtime_nsec() != after.mtime_nsec()
            || before.ctime() != after.ctime()
            || before.ctime_nsec() != after.ctime_nsec()
        {
            bail!("file changed during page read");
        }
        let mut leading = 0;
        if base > 0 {
            while leading < bytes.len() && leading < 3 && bytes[leading] & 0xc0 == 0x80 {
                leading += 1;
            }
        }
        let sample = &bytes[leading..];
        let text = match std::str::from_utf8(sample) {
            Ok(text) => text,
            Err(error)
                if error.error_len().is_none() && base + (bytes.len() as u64) < before.len() =>
            {
                std::str::from_utf8(&sample[..error.valid_up_to()])?
            }
            Err(_) => bail!("page is not UTF-8 text"),
        };
        let origin = base + leading as u64;
        let mut start = usize::try_from(offset.saturating_sub(origin))?;
        if start > text.len() {
            bail!("page is not UTF-8 text");
        }
        while !text.is_char_boundary(start) {
            start += 1;
        }
        let mut end = (start + page_bytes).min(text.len());
        while !text.is_char_boundary(end) {
            end -= 1;
        }
        Ok(TextPage {
            content: text[start..end].to_owned(),
            byte_offset: origin + start as u64,
            file_bytes: before.len(),
            bytes_read: bytes.len(),
        })
    }

    pub fn text_lines(
        &self,
        path: &str,
        first: u64,
        last: u64,
        output_bytes: usize,
        file_limit: usize,
        cancelled: &AtomicBool,
    ) -> Result<TextLines> {
        if let Some(env) = &self.1 { let v = env.call(serde_json::json!({"op":"text_lines","path":path,"first":first,"last":last,"output_bytes":output_bytes,"file_limit":file_limit}))?; return Ok(TextLines { content: v[0].as_str().unwrap_or("").to_owned(), page_offset: v[1].as_u64(), next_line: v[2].as_u64(), bytes_read: v[3].as_u64().unwrap_or(0) as usize }); }
        if first == 0 || last < first || !(128..=262144).contains(&output_bytes) {
            bail!("line range or output allocation outside limit");
        }
        if cancelled.load(Ordering::Relaxed) {
            bail!("cancelled");
        }
        let (parent, leaf) = self.parent(path, false)?;
        let mut file = self.checked_open(&parent, &leaf, libc::O_RDONLY)?;
        let before = file.metadata()?;
        if !before.is_file() || before.nlink() != 1 {
            bail!("expected a regular file with one link");
        }
        if before.len() > file_limit as u64 {
            bail!("file exceeds byte limit");
        }
        let mut buffer = [0_u8; 4096];
        let mut line = Vec::new();
        let mut content = String::new();
        let mut number = 1_u64;
        let mut position = 0_u64;
        let mut line_offset = 0_u64;
        let mut bytes_read = 0_usize;
        let mut page_offset = None;
        let mut next_line = None;
        let mut used = 0_usize;
        let mut prefix = "1: ".to_owned();
        'scan: loop {
            if cancelled.load(Ordering::Relaxed) {
                bail!("cancelled");
            }
            let wanted =
                (before.len().saturating_sub(bytes_read as u64)).min(buffer.len() as u64) as usize;
            let count = if wanted == 0 {
                0
            } else {
                file.read(&mut buffer[..wanted])?
            };
            bytes_read += count;
            let eof = count == 0;
            if eof && bytes_read as u64 != before.len() {
                bail!("file changed during line read");
            }
            // A synthetic final newline preserves empty-file and trailing-empty-line behavior.
            let chunk = if eof { &b"\n"[..] } else { &buffer[..count] };
            for &byte in chunk {
                if number > last {
                    break 'scan;
                }
                if number >= first {
                    if byte != b'\n' {
                        line.push(byte);
                    }
                    if used + prefix.len() + line.len() > output_bytes {
                        if content.is_empty() {
                            page_offset = Some(line_offset);
                        } else {
                            content.push_str("\n[truncated; request a later line range]");
                            next_line = Some(number);
                        }
                        break 'scan;
                    }
                    if byte == b'\n' {
                        let text = std::str::from_utf8(&line).context("line is not UTF-8 text")?;
                        if !content.is_empty() {
                            content.push('\n');
                        }
                        content.push_str(&prefix);
                        content.push_str(text);
                        used += prefix.len() + line.len() + 1;
                        line.clear();
                    }
                }
                if byte == b'\n' {
                    if number == last {
                        break 'scan;
                    }
                    number += 1;
                    prefix = format!("{number}: ");
                    line_offset = position + 1;
                }
                position += 1;
            }
            if eof {
                break;
            }
        }
        if cancelled.load(Ordering::Relaxed) {
            bail!("cancelled");
        }
        let after = file.metadata()?;
        if before.len() != after.len()
            || after.nlink() != 1
            || before.mtime() != after.mtime()
            || before.mtime_nsec() != after.mtime_nsec()
            || before.ctime() != after.ctime()
            || before.ctime_nsec() != after.ctime_nsec()
        {
            bail!("file changed during line read");
        }
        Ok(TextLines {
            content,
            page_offset,
            next_line,
            bytes_read,
        })
    }

    pub fn search_text(
        &self,
        path: &str,
        query: &str,
        case_sensitive: bool,
        result_bytes: usize,
        file_limit: usize,
        cancelled: &AtomicBool,
    ) -> Result<TextMatches> {
        if let Some(env) = &self.1 { let v = env.call(serde_json::json!({"op":"search_text","path":path,"query":query,"case_sensitive":case_sensitive,"result_bytes":result_bytes,"file_limit":file_limit}))?; return Ok(TextMatches { matches: serde_json::from_value(v[0].clone())?, truncated: v[1].as_bool().unwrap_or(false), bytes_read: v[2].as_u64().unwrap_or(0) as usize }); }
        if query.is_empty() || query.len() > 1024 || result_bytes > 262144 {
            bail!("search query or result allocation outside limit");
        }
        if cancelled.load(Ordering::Relaxed) {
            bail!("cancelled");
        }
        let (parent, leaf) = self.parent(path, false)?;
        let mut file = self.checked_open(&parent, &leaf, libc::O_RDONLY)?;
        let before = file.metadata()?;
        if !before.is_file() || before.nlink() != 1 {
            bail!("expected a regular file with one link");
        }
        if before.len() > file_limit as u64 {
            bail!("file exceeds byte limit");
        }
        // Fold ASCII only; UTF-8 validation and excerpts retain original bytes.
        let needle: Vec<u8> = query.bytes().map(|b| {
            if case_sensitive { b } else { b.to_ascii_lowercase() }
        }).collect();
        let mut matcher = LiteralMatcher::new(&needle)?;
        let mut buffer = [0_u8; 4096];
        let mut validation = Vec::with_capacity(4099);
        let mut prefix = Vec::with_capacity(244);
        let mut number = 1_u64;
        let mut hit = false;
        let mut matches = Vec::new();
        let mut retained = 0;
        let mut truncated = false;
        let mut bytes_read = 0;
        loop {
            if cancelled.load(Ordering::Relaxed) {
                bail!("cancelled");
            }
            let wanted = before
                .len()
                .saturating_sub(bytes_read as u64)
                .min(buffer.len() as u64) as usize;
            let count = if wanted == 0 {
                0
            } else {
                file.read(&mut buffer[..wanted])?
            };
            bytes_read += count;
            let eof = count == 0;
            if eof && bytes_read as u64 != before.len() {
                bail!("file changed during search");
            }
            if buffer[..count].contains(&0) {
                bail!("binary file");
            }
            validation.extend_from_slice(&buffer[..count]);
            let valid = match std::str::from_utf8(&validation) {
                Ok(_) => validation.len(),
                Err(error) if error.error_len().is_none() && !eof => error.valid_up_to(),
                Err(_) => bail!("file is not UTF-8 text"),
            };
            validation.drain(..valid);
            let chunk = if eof { &b"\n"[..] } else { &buffer[..count] };
            for &byte in chunk {
                if byte == b'\n' {
                    if hit && !truncated {
                        let text = match std::str::from_utf8(&prefix) {
                            Ok(text) => text,
                            Err(error) if error.error_len().is_none() => {
                                std::str::from_utf8(&prefix[..error.valid_up_to()])?
                            }
                            Err(_) => bail!("file is not UTF-8 text"),
                        };
                        let size =
                            serde_json::to_vec(&serde_json::json!({"line":number,"text":text}))?
                                .len()
                                + 1;
                        if retained + size > result_bytes {
                            truncated = true;
                        } else {
                            matches.push((number, text.to_owned()));
                            retained += size;
                        }
                    }
                    number += 1;
                    prefix.clear();
                    matcher.reset();
                    hit = false;
                } else if !truncated {
                    if prefix.len() < 244 {
                        prefix.push(byte);
                    }
                    if !hit {
                        let byte = if case_sensitive { byte } else { byte.to_ascii_lowercase() };
                        hit = matcher.push(byte);
                    }
                }
            }
            if eof {
                break;
            }
        }
        if cancelled.load(Ordering::Relaxed) {
            bail!("cancelled");
        }
        let after = file.metadata()?;
        if before.len() != after.len()
            || after.nlink() != 1
            || before.mtime() != after.mtime()
            || before.mtime_nsec() != after.mtime_nsec()
            || before.ctime() != after.ctime()
            || before.ctime_nsec() != after.ctime_nsec()
        {
            bail!("file changed during search");
        }
        Ok(TextMatches {
            matches,
            truncated,
            bytes_read,
        })
    }

    pub fn write(&self, path: &str, bytes: &[u8]) -> Result<()> {
        if let Some(env) = &self.1 { env.call(serde_json::json!({"op":"write","path":path,"bytes":crate::environment::hex(bytes)}))?; return Ok(()); }
        self.write_mode(path, bytes, false)
    }

    #[cfg(feature = "full")]
    pub fn create_new(&self, path: &str, bytes: &[u8]) -> Result<()> {
        if let Some(env) = &self.1 { env.call(serde_json::json!({"op":"create_new","path":path,"bytes":crate::environment::hex(bytes)}))?; return Ok(()); }
        self.write_with_mode(path, false, true, |file| {
            file.write_all(bytes)?;
            Ok(())
        })
    }

    #[cfg(feature = "full")]
    pub fn write_verified_copy(&self, destination: &str, source: &Confined, source_path: &str,
        limit: usize, expected: (u64, &[u8; 32]),
        cancelled: &AtomicBool) -> Result<()> {
        self.remote_only("verified copy")?;
        self.write_with(destination, false, |file| source.copy_verified(source_path, file,
            limit, expected.0, expected.1, cancelled))
    }

    #[cfg(feature = "full")]
    pub fn write_bounded_stream(&self, destination: &str, mut input: impl Read,
        expected_bytes: u64, limit: usize, cancelled: &AtomicBool) -> Result<()> {
        self.remote_only("streamed writing")?;
        if expected_bytes > limit as u64 { bail!("stream exceeds file limit"); }
        self.write_with(destination, false, |file| {
            let mut remaining = expected_bytes;
            let mut buffer = [0u8; 65536];
            while remaining > 0 {
                if cancelled.load(Ordering::Relaxed) { bail!("cancelled"); }
                let count = input.read(&mut buffer[..65536usize.min(remaining as usize)])?;
                if count == 0 { bail!("incomplete file stream"); }
                file.write_all(&buffer[..count])?;
                remaining -= count as u64;
            }
            if cancelled.load(Ordering::Relaxed) { bail!("cancelled"); }
            if input.read(&mut buffer[..1])? != 0 { bail!("file stream exceeds declared size"); }
            Ok(())
        })
    }

    #[cfg(feature = "full")]
    pub fn create_workspace_dir(&self, path: &str, mode: u32) -> Result<()> {
        if let Some(env) = &self.1 { env.call(serde_json::json!({"op":"create_workspace_dir","path":path,"mode":mode}))?; return Ok(()); }
        if mode & !0o777 != 0 {bail!("workspace mode exceeds permission bits");}
        let (parent, leaf) = self.parent(path, true)?;
        if unsafe {libc::mkdirat(parent.as_raw_fd(),leaf.as_ptr(),0o700)} < 0 {
            return Err(std::io::Error::last_os_error().into());
        }
        self.set_workspace_mode(path,mode,true)
    }

    #[cfg(feature = "full")]
    pub fn remove_workspace_entry(&self, path: &str, directory: bool) -> Result<()> {
        if let Some(env) = &self.1 { env.call(serde_json::json!({"op":"remove_workspace_entry","path":path,"directory":directory}))?; return Ok(()); }
        let (parent, leaf) = self.parent(path, false)?;
        let flags = if directory {libc::AT_REMOVEDIR} else {0};
        if unsafe {libc::unlinkat(parent.as_raw_fd(),leaf.as_ptr(),flags)} < 0 {
            return Err(std::io::Error::last_os_error().into());
        }
        Ok(())
    }

    #[cfg(feature = "full")]
    pub fn set_workspace_mode(&self, path: &str, mode: u32, directory: bool) -> Result<()> {
        if let Some(env) = &self.1 { env.call(serde_json::json!({"op":"set_workspace_mode","path":path,"mode":mode,"directory":directory}))?; return Ok(()); }
        if mode & !0o777 != 0 {bail!("workspace mode exceeds permission bits");}
        let (parent, leaf) = self.parent(path, false)?;
        let file = self.checked_open(&parent,&leaf,libc::O_RDONLY | if directory {libc::O_DIRECTORY} else {0})?;
        let meta=file.metadata()?;
        if meta.is_dir()!=directory || (!directory && (!meta.is_file() || meta.nlink()!=1)) {
            bail!("workspace mode target changed type");
        }
        if unsafe {libc::fchmod(file.as_raw_fd(),mode as libc::mode_t)} < 0 {
            return Err(std::io::Error::last_os_error().into());
        }
        Ok(())
    }

    /// Preserve build-cache freshness without resolving a mutable path through a symlink.
    #[cfg(feature = "full")]
    pub fn set_workspace_mtime(&self, path: &str, mtime: (i64, u32), directory: bool) -> Result<()> {
        self.remote_only("workspace mtime")?;
        if mtime.1 >= 1_000_000_000 { bail!("invalid workspace timestamp"); }
        let nanos = i128::from(mtime.0) * 1_000_000_000 + i128::from(mtime.1);
        let duration = std::time::Duration::new((nanos.unsigned_abs() / 1_000_000_000) as u64,
            (nanos.unsigned_abs() % 1_000_000_000) as u32);
        let time = if nanos < 0 { std::time::UNIX_EPOCH.checked_sub(duration) }
            else { std::time::UNIX_EPOCH.checked_add(duration) }.context("workspace timestamp out of range")?;
        let (parent, leaf) = self.parent(path, false)?;
        let file = self.checked_open(&parent, &leaf, libc::O_RDONLY | if directory {libc::O_DIRECTORY} else {0})?;
        let meta = file.metadata()?;
        if meta.is_dir() != directory || (!directory && (!meta.is_file() || meta.nlink() != 1)) {
            bail!("workspace timestamp target changed type");
        }
        file.set_times(std::fs::FileTimes::new().set_modified(time))?;
        Ok(())
    }

    pub fn write_private(&self, path: &str, bytes: &[u8]) -> Result<()> {
        self.write_mode(path, bytes, true)
    }

    /// Keep the exact published, file- and directory-synced inode; never reopen its path.
    #[cfg(feature = "full")]
    pub(crate) fn write_private_file(&self, path: &str, bytes: &[u8]) -> Result<File> {
        self.write_with_mode_file(path, true, false, |file| { file.write_all(bytes)?; Ok(()) })
    }

    fn write_mode(&self, path: &str, bytes: &[u8], private: bool) -> Result<()> {
        self.write_with(path, private, |file| { file.write_all(bytes)?; Ok(()) })
    }

    fn write_with(&self, path: &str, private: bool, fill: impl FnOnce(&mut File) -> Result<()>) -> Result<()> {
        self.write_with_mode(path, private, false, fill)
    }

    fn write_with_mode(&self, path: &str, private: bool, create_only: bool,
        fill: impl FnOnce(&mut File) -> Result<()>) -> Result<()> {
        self.write_with_mode_file(path, private, create_only, fill).map(drop)
    }

    fn write_with_mode_file(&self, path: &str, private: bool, create_only: bool,
        fill: impl FnOnce(&mut File) -> Result<()>) -> Result<File> {
        let (parent, leaf) = self.parent(path, true)?;
        let permissions = if create_only { None } else { match self.checked_open(&parent, &leaf, libc::O_RDONLY) {
            Ok(file) => {
                let meta = file.metadata()?;
                if !meta.is_file() || meta.nlink() != 1 {
                    bail!("expected a regular file with one link");
                }
                if private && (meta.uid() != unsafe { libc::geteuid() } || meta.mode() & 0o077 != 0)
                {
                    bail!("state file ownership or permissions are unsafe");
                }
                Some(std::fs::Permissions::from_mode(meta.mode() & 0o777))
            }
            Err(e) if e.downcast_ref::<std::io::Error>()
                .is_some_and(|error|error.kind()==std::io::ErrorKind::NotFound) => None,
            Err(e) => return Err(e),
        }};
        static SEQUENCE: AtomicU64 = AtomicU64::new(0);
        let mut temporary = None;
        for _ in 0..128 {
            let candidate = CString::new(format!(
                ".hrns-{}-{}.tmp",
                std::process::id(),
                SEQUENCE.fetch_add(1, Ordering::Relaxed)
            ))?;
            match open_at(
                &parent,
                &candidate,
                libc::O_WRONLY | libc::O_CREAT | libc::O_EXCL,
            ) {
                Ok(file) => {
                    temporary = Some((candidate, file));
                    break;
                }
                Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => (),
                Err(e) => return Err(e.into()),
            }
        }
        let (temporary, mut file) = temporary.context("temporary file name collisions")?;
        let result = (|| -> Result<()> {
            if private {
                file.set_permissions(std::fs::Permissions::from_mode(0o600))?;
            } else if let Some(mode) = permissions {
                file.set_permissions(mode)?;
            }
            fill(&mut file)?;
            file.sync_all()?;
            // linkat publishes a new name only when no entry of any type
            // already occupies it. The temporary link is removed afterward.
            // Ordinary writes retain atomic replacement through renameat.
            let published = unsafe { if create_only {
                libc::linkat(parent.as_raw_fd(),temporary.as_ptr(),
                    parent.as_raw_fd(),leaf.as_ptr(),0)
            } else {
                libc::renameat(parent.as_raw_fd(),temporary.as_ptr(),
                    parent.as_raw_fd(),leaf.as_ptr())
            }};
            if published < 0
            {
                return Err(std::io::Error::last_os_error().into());
            }
            parent.sync_all()?;
            Ok(())
        })();
        unsafe {
            libc::unlinkat(parent.as_raw_fd(), temporary.as_ptr(), 0);
        }
        result?;
        Ok(file)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    #[cfg(feature = "full")]
    fn retained_private_write_handle_identifies_published_inode_after_path_replacement() {
        let tree=Tree::new();let dir=Confined::open(&tree.0).unwrap();
        let published=dir.write_private_file("state",b"first").unwrap();
        let before=published.metadata().unwrap();let path=tree.0.join("state");
        assert_eq!(before.ino(),fs::metadata(&path).unwrap().ino());
        assert_eq!(before.mode() & 0o777,0o600);assert_eq!(before.nlink(),1);
        dir.write_private("state",b"replacement").unwrap();
        assert_eq!(published.metadata().unwrap().ino(),before.ino());
        assert_ne!(fs::metadata(&path).unwrap().ino(),before.ino());
        assert_eq!(fs::read(path).unwrap(),b"replacement");
        symlink("state",tree.0.join("link")).unwrap();
        assert!(dir.write_private_file("link",b"bad").is_err());
        fs::hard_link(tree.0.join("state"),tree.0.join("hard")).unwrap();
        assert!(dir.write_private_file("state",b"bad").is_err());
    }
    #[test]
    #[cfg(feature = "full")]
    fn create_new_publishes_once_without_replacing_existing_entries() {
        let tree = Tree::new();
        let confined = Confined::open(&tree.0).unwrap();
        confined.create_new("nested/created.lua", b"return 7\n").unwrap();
        assert_eq!(confined.read_bytes("nested/created.lua", 32).unwrap(), b"return 7\n");
        assert!(confined.create_new("nested/created.lua", b"return 9\n").is_err());
        assert_eq!(confined.read_bytes("nested/created.lua", 32).unwrap(), b"return 7\n");
        symlink("created.lua", tree.0.join("nested/link.lua")).unwrap();
        assert!(confined.create_new("nested/link.lua", b"bad").is_err());
        assert_eq!(confined.read_bytes("nested/created.lua", 32).unwrap(), b"return 7\n");
        let names:Vec<_>=fs::read_dir(tree.0.join("nested")).unwrap()
            .map(|entry|entry.unwrap().file_name()).collect();
        assert!(!names.iter().any(|name|name.to_string_lossy().starts_with(".hrns-")));
    }
    #[test]
    #[cfg(feature = "full")]
    fn pinned_directory_rejects_replaced_path_and_keeps_original_file_view() {
        let tree=Tree::new();
        let path=tree.0.join("workspace");fs::create_dir(&path).unwrap();
        fs::write(path.join("source"),b"original").unwrap();
        let pinned=Confined::open(&path).unwrap();
        pinned.check_root_identity(&path.canonicalize().unwrap()).unwrap();
        let original=tree.0.join("original");fs::rename(&path,&original).unwrap();
        fs::create_dir(&path).unwrap();fs::write(path.join("source"),b"replacement").unwrap();
        assert!(pinned.check_root_identity(&path.canonicalize().unwrap()).is_err());
        assert_eq!(pinned.read_bytes("source",32).unwrap(),b"original");
        fs::rename(&path,tree.0.join("replacement")).unwrap();fs::rename(&original,&path).unwrap();
        pinned.check_root_identity(&path.canonicalize().unwrap()).unwrap();
    }

    #[test]
    #[cfg(feature = "standard")]
    fn sha256_receipts_match_independent_known_vectors() {
        let tree=Tree::new();let confined=Confined::open(&tree.0).unwrap();
        let cancelled=AtomicBool::new(false);
        for (bytes, expected) in [
            (Vec::new(), "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"),
            (b"abc".to_vec(), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"),
            (vec![b'a';1_000_000], "cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0"),
        ] {
            fs::write(tree.0.join("vector"),&bytes).unwrap();
            assert_eq!(confined.sha256_receipt("vector",bytes.len(),&cancelled).unwrap(),
                (bytes.len(),expected.to_owned()));
        }
    }

    #[test]
    #[cfg(feature = "standard")]
    fn sha256_receipt_streams_complete_file_and_keeps_confined_limits() {
        use sha2::{Digest, Sha256};
        let tree = Tree::new();
        let confined = Confined::open(&tree.0).unwrap();
        let bytes = (0..200_000).map(|n| (n % 251) as u8).collect::<Vec<_>>();
        fs::write(tree.0.join("large.bin"), &bytes).unwrap();
        let cancelled = AtomicBool::new(false);
        assert_eq!(
            confined.sha256_receipt("large.bin", bytes.len(), &cancelled).unwrap(),
            (bytes.len(), format!("{:x}", Sha256::digest(&bytes)))
        );
        assert!(confined.sha256_receipt("large.bin", bytes.len() - 1, &cancelled).is_err());
        cancelled.store(true, Ordering::Relaxed);
        assert!(confined.sha256_receipt("large.bin", bytes.len(), &cancelled).is_err());
        cancelled.store(false, Ordering::Relaxed);
        symlink("large.bin", tree.0.join("link.bin")).unwrap();
        assert!(confined.sha256_receipt("link.bin", bytes.len(), &cancelled).is_err());
        fs::hard_link(tree.0.join("large.bin"), tree.0.join("hard.bin")).unwrap();
        assert!(confined.sha256_receipt("large.bin", bytes.len(), &cancelled).is_err());
    }
    #[test]
    #[cfg(feature = "full")]
    fn verified_copy_streams_large_file_and_rejects_wrong_identity() {
        use sha2::{Digest, Sha256};
        let tree = Tree::new();
        let confined = Confined::open(&tree.0).unwrap();
        let bytes = (0..200_000).map(|n| (n % 251) as u8).collect::<Vec<_>>();
        fs::write(tree.0.join("source.bin"), &bytes).unwrap();
        let expected: [u8; 32] = Sha256::digest(&bytes).into();
        let cancelled = AtomicBool::new(false);
        let mut copied = Vec::new();
        confined.copy_verified("source.bin", &mut copied, bytes.len(), bytes.len() as u64,
            &expected, &cancelled).unwrap();
        assert_eq!(copied, bytes);
        let mut wrong = expected;
        wrong[0] ^= 1;
        assert!(confined.copy_verified("source.bin", Vec::new(), bytes.len(), bytes.len() as u64,
            &wrong, &cancelled).is_err());
        confined.write("published.bin", b"old").unwrap();
        assert!(confined.write_verified_copy("published.bin", &confined, "source.bin", bytes.len(),
            (bytes.len() as u64, &wrong), &cancelled).is_err());
        assert_eq!(confined.read_bytes("published.bin", 16).unwrap(), b"old");
        confined.write_verified_copy("published.bin", &confined, "source.bin", bytes.len(),
            (bytes.len() as u64, &expected), &cancelled).unwrap();
        assert_eq!(confined.read_bytes("published.bin", bytes.len()).unwrap(), bytes);
        let mut exported = Vec::new();
        confined.with_verified_reader("source.bin", bytes.len(),
            (bytes.len() as u64, &expected), &cancelled, |reader| {
                reader.read_to_end(&mut exported)?;
                Ok(())
            }).unwrap();
        assert_eq!(exported, bytes);
        assert!(confined.with_verified_reader("source.bin", bytes.len(),
            (bytes.len() as u64, &wrong), &cancelled, |reader| {
                std::io::copy(reader, &mut std::io::sink())?;
                Ok(())
            }).is_err());
        assert!(confined.with_verified_reader("source.bin", bytes.len(),
            (bytes.len() as u64, &expected), &cancelled, |reader| {
                let mut first = [0u8; 1];
                reader.read_exact(&mut first)?;
                Ok(())
            }).is_err());
        assert!(confined.write_bounded_stream("published.bin", &b"short"[..], bytes.len() as u64,
            bytes.len(), &cancelled).is_err());
        assert_eq!(confined.read_bytes("published.bin", bytes.len()).unwrap(), bytes);
        assert!(confined.copy_verified("source.bin", Vec::new(), bytes.len() - 1, bytes.len() as u64,
            &expected, &cancelled).is_err());
        cancelled.store(true, Ordering::Relaxed);
        assert!(confined.copy_verified("source.bin", Vec::new(), bytes.len(), bytes.len() as u64,
            &expected, &cancelled).is_err());
    }
    #[test]
    #[cfg(feature = "full")]
    fn docker_inventory_includes_git_but_excludes_private_state_and_rejects_links() {
        let temp = Tree::new();
        std::fs::create_dir(temp.0.join(".git")).unwrap();
        std::fs::write(temp.0.join(".git/config"), b"git").unwrap();
        std::fs::create_dir(temp.0.join(".hrns")).unwrap();
        std::fs::write(temp.0.join(".hrns/secret"), b"private").unwrap();
        let confined = Confined::open(&temp.0).unwrap();
        let entries = confined.workspace_inventory(true, &AtomicBool::new(false),64*1024*1024,4096).unwrap();
        assert!(entries.iter().any(|item|item.path==".git/config"));
        assert!(!entries.iter().any(|item|item.path.contains(".hrns")));
        assert!(confined.workspace_inventory(false, &AtomicBool::new(false),64*1024*1024,4096).is_err());
        std::os::unix::fs::symlink(&temp.0, temp.0.join("link")).unwrap();
        assert!(confined.workspace_inventory(true, &AtomicBool::new(false),64*1024*1024,4096).is_err());
    }
    use std::{fs, os::unix::fs::symlink, path::PathBuf};

    struct Tree(PathBuf);
    impl Tree {
        fn new() -> Self {
            static ID: AtomicU64 = AtomicU64::new(0);
            let path = std::env::temp_dir().join(format!(
                "hrns-confined-{}-{}",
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
    fn search_ascii_case_streams_without_folding_unicode() {
        let tree = Tree::new();
        let dir = Confined::open(&tree.0).unwrap();
        let cancelled = AtomicBool::new(false);
        let text = format!("{}AbAbAC日Ä\naBaBaC日ä\nABABAC日Ä", "x".repeat(4094));
        fs::write(tree.0.join("case"), &text).unwrap();
        for sensitive in [true, false] {
            for query in ["ababac日Ä", "AbAbAC日Ä", "ABABAC日Ä", "ababac日ä", "日Ä", "c日", "C日", "AC日Ä\na"] {
                let expected = text.split('\n').enumerate()
                    .filter(|(_, line)| if sensitive { line.contains(query) }
                        else { line.to_ascii_lowercase().contains(&query.to_ascii_lowercase()) })
                    .map(|(i, _)| (i + 1) as u64).collect::<Vec<_>>();
                let found = dir.search_text("case", query, sensitive, 4096, text.len(), &cancelled).unwrap();
                assert_eq!(found.matches.iter().map(|(line, _)| *line).collect::<Vec<_>>(), expected);
                assert_eq!(found.bytes_read, text.len());
                if let Some((_, excerpt)) = found.matches.iter().find(|(line, _)| *line == 2) {
                    assert_eq!(excerpt, "aBaBaC日ä");
                }
            }
        }
        let clipped = dir.search_text("case", "ababac", false, 0, text.len(), &cancelled).unwrap();
        assert!(clipped.matches.is_empty() && clipped.truncated);
        assert!(dir.search_text("../case", "a", false, 4096, text.len(), &cancelled).is_err());
        fs::write(tree.0.join("invalid-case"), b"ALPHA\n\xff").unwrap();
        assert!(dir.search_text("invalid-case", "alpha", false, 4096, 100, &cancelled).is_err());
        cancelled.store(true, Ordering::Relaxed);
        assert!(dir.search_text("case", "a", false, 4096, text.len(), &cancelled).is_err());
    }

    #[test]
    fn private_file_survives_atomic_replacement() {
        use std::sync::Arc;
        let tree = Tree::new();
        let dir = Arc::new(Confined::private_state(&tree.0).unwrap());
        dir.write_private("record", b"initial").unwrap();
        let writer = Arc::clone(&dir);
        let handle = std::thread::spawn(move || {
            for _ in 0..500 {
                writer.write_private("record", b"replacement").unwrap();
            }
        });
        for _ in 0..20_000 {
            match dir.private_file("record", libc::O_RDONLY) {
                Ok(mut file) => {
                    assert!(file.metadata().unwrap().is_file());
                    let mut bytes = Vec::new();
                    file.read_to_end(&mut bytes).unwrap();
                    assert!(bytes == b"initial" || bytes == b"replacement");
                }
                // The bounded open may race with enough consecutive replacements.
                Err(error) if error.kind() == std::io::ErrorKind::WouldBlock => {}
                Err(error) => panic!("unexpected private file error: {error}"),
            }
        }
        handle.join().unwrap();
        let mut file = dir.private_file("record", libc::O_RDONLY).unwrap();
        let mut bytes = Vec::new();
        file.read_to_end(&mut bytes).unwrap();
        assert_eq!(bytes, b"replacement");
    }

    #[test]
    fn listing_is_repeatable_bounded_and_does_not_follow_links() {
        let tree = Tree::new();
        let outside = Tree::new();
        fs::create_dir_all(tree.0.join("src/nested")).unwrap();
        fs::create_dir_all(tree.0.join(".hrns")).unwrap();
        fs::write(tree.0.join("src/a"), "a").unwrap();
        fs::write(tree.0.join("src/nested/b"), "b").unwrap();
        fs::write(tree.0.join(".hrns/secret"), "state").unwrap();
        fs::write(outside.0.join("secret"), "outside").unwrap();
        symlink(&outside.0, tree.0.join("escape")).unwrap();
        symlink(".hrns", tree.0.join("alias")).unwrap();
        fs::hard_link(outside.0.join("secret"), tree.0.join("hard")).unwrap();
        let cancelled = AtomicBool::new(false);
        let dir = Confined::open(&tree.0).unwrap();
        for _ in 0..2 {
            assert_eq!(
                dir.files(".", &cancelled).unwrap(),
                (vec!["src/a".into(), "src/nested/b".into()], false)
            );
        }
        assert_eq!(dir.files("src/a", &cancelled).unwrap().0, vec!["src/a"]);
        for path in ["../", "/", ".hrns", "escape", "alias", "hard"] {
            assert!(dir.files(path, &cancelled).is_err(), "listed {path}");
        }
        cancelled.store(true, Ordering::Relaxed);
        assert!(dir.files(".", &cancelled).is_err());
        cancelled.store(false, Ordering::Relaxed);
        for i in 0..2001 {
            fs::write(tree.0.join(format!("entry-{i}")), "").unwrap();
        }
        let (paths, truncated) = dir.files(".", &cancelled).unwrap();
        assert!(truncated);
        assert_eq!(paths.len(), 2000);
    }

    #[test]
    #[cfg(feature = "full")]
    fn breadth_first_path_search_keeps_source_when_directory_queue_fills() {
        let tree = Tree::new();
        for number in 0..140 {
            fs::create_dir(tree.0.join(format!("other-{number:03}"))).unwrap();
        }
        fs::create_dir(tree.0.join("src")).unwrap();
        fs::write(tree.0.join("src/main.rs"), "fn main() {}\n").unwrap();
        let confined = Confined::open(&tree.0).unwrap();
        let cancelled = AtomicBool::new(false);
        let (paths, truncated, listing_truncated) =
            confined.find_paths(".", "main.rs", 4096, &cancelled).unwrap();
        assert_eq!(paths, vec!["src/main.rs"]);
        assert!(!truncated);
        assert!(listing_truncated);
    }

    #[test]
    fn streaming_search_handles_boundaries_and_validates_entire_file() {
        let tree = Tree::new();
        let dir = Confined::open(&tree.0).unwrap();
        let cancelled = AtomicBool::new(false);
        let text = format!("{}日needle😀\nnone\nneedle\r\n", "a".repeat(4094));
        fs::write(tree.0.join("text"), &text).unwrap();
        let result = dir
            .search_text("text", "日needle😀", true, 4096, text.len(), &cancelled)
            .unwrap();
        assert_eq!(result.matches, vec![(1, "a".repeat(244))]);
        assert_eq!(result.bytes_read, text.len());
        assert!(!result.truncated);
        let result = dir
            .search_text("text", "needle", true, 4096, text.len(), &cancelled)
            .unwrap();
        assert_eq!(
            result.matches,
            vec![(1, "a".repeat(244)), (3, "needle\r".to_owned())]
        );
        assert!(
            dir.search_text("text", "needle\nnone", true, 4096, text.len(), &cancelled)
                .unwrap()
                .matches
                .is_empty()
        );
        let mut invalid = text.as_bytes().to_vec();
        invalid.push(0xff);
        fs::write(tree.0.join("invalid"), &invalid).unwrap();
        assert!(
            dir.search_text("invalid", "needle", true, 1, invalid.len(), &cancelled)
                .is_err()
        );
        invalid[0] = 0;
        fs::write(tree.0.join("binary"), &invalid).unwrap();
        assert!(
            dir.search_text("binary", "needle", true, 4096, invalid.len(), &cancelled)
                .is_err()
        );
        fs::write(tree.0.join("incomplete"), [b'a', 0xf0, 0x9f]).unwrap();
        assert!(
            dir.search_text("incomplete", "a", true, 4096, 100, &cancelled)
                .is_err()
        );
        let long = format!("{}needle", "日".repeat(350000));
        fs::write(tree.0.join("long"), &long).unwrap();
        let result = dir
            .search_text("long", "needle", true, 4096, long.len(), &cancelled)
            .unwrap();
        assert_eq!(result.matches, vec![(1, "日".repeat(81))]);
        assert_eq!(result.bytes_read, long.len());
        let clipped = dir
            .search_text("text", "needle", true, 0, text.len(), &cancelled)
            .unwrap();
        assert!(clipped.matches.is_empty() && clipped.truncated);
        assert_eq!(clipped.bytes_read, text.len());
        assert!(
            dir.search_text("text", "needle", true, 4096, 10, &cancelled)
                .is_err()
        );
        for query in ["".to_owned(), "x".repeat(1025)] {
            assert!(
                dir.search_text("text", &query, true, 4096, text.len(), &cancelled)
                    .is_err()
            );
        }
        // Overlapping prefixes and exact/newline-local matching agree with a simple oracle.
        let short = "ababababac\naaaaab\n日😀日😀\nlast";
        fs::write(tree.0.join("short"), short).unwrap();
        for query in ["ababac", "aaaab", "a", "日😀", "last", "missing", "c\na"] {
            let expected = short
                .split('\n')
                .enumerate()
                .filter(|(_, line)| line.contains(query))
                .map(|(i, line)| ((i + 1) as u64, line.to_owned()))
                .collect::<Vec<_>>();
            assert_eq!(
                dir.search_text("short", query, true, 4096, 100, &cancelled)
                    .unwrap()
                    .matches,
                expected
            );
        }
        cancelled.store(true, Ordering::Relaxed);
        assert!(
            dir.search_text("text", "needle", true, 4096, text.len(), &cancelled)
                .is_err()
        );
    }

    #[test]
    fn line_scans_keep_buffers_bounded_and_preserve_line_semantics() {
        let tree = Tree::new();
        let dir = Confined::open(&tree.0).unwrap();
        let cancelled = AtomicBool::new(false);
        for text in ["", "a", "a\n", "\n\n", "日\r\n😀\nlast"] {
            fs::write(tree.0.join("text"), text).unwrap();
            for first in 1..=5 {
                for last in first..=5 {
                    let result = dir
                        .text_lines("text", first, last, 128, 1024, &cancelled)
                        .unwrap();
                    let expected = text
                        .split('\n')
                        .enumerate()
                        .filter(|(i, _)| (*i as u64) >= first - 1 && (*i as u64) < last)
                        .map(|(i, line)| format!("{}: {}", i + 1, line))
                        .collect::<Vec<_>>()
                        .join("\n");
                    assert_eq!(result.content, expected);
                    assert_eq!(result.page_offset, None);
                }
            }
        }
        let text = format!("first\n{}\n日\n", "x".repeat(1024 * 1024));
        fs::write(tree.0.join("large"), &text).unwrap();
        let first = dir
            .text_lines("large", 1, 1, 128, text.len(), &cancelled)
            .unwrap();
        assert_eq!(first.content, "1: first");
        assert_eq!(first.bytes_read, 4096);
        let long = dir
            .text_lines("large", 2, 2, 128, text.len(), &cancelled)
            .unwrap();
        assert_eq!(long.page_offset, Some(6));
        assert_eq!(long.next_line, None);
        assert_eq!(long.bytes_read, 4096);
        let tail = dir
            .text_lines("large", 3, 3, 128, text.len(), &cancelled)
            .unwrap();
        assert_eq!(tail.content, "3: 日");
        assert_eq!(tail.page_offset, None);
        let clipped = dir
            .text_lines("large", 1, 3, 128, text.len(), &cancelled)
            .unwrap();
        assert_eq!(
            clipped.content,
            "1: first\n[truncated; request a later line range]"
        );
        assert_eq!(clipped.next_line, Some(2));
        assert_eq!(clipped.bytes_read, 4096);
        assert!(dir.text_lines("large", 1, 1, 128, 100, &cancelled).is_err());
        fs::write(tree.0.join("invalid"), [0xff]).unwrap();
        assert!(
            dir.text_lines("invalid", 1, 1, 128, 100, &cancelled)
                .is_err()
        );
        for (first, last, allocation) in [(0, 1, 128), (2, 1, 128), (1, 1, 127), (1, 1, usize::MAX)]
        {
            assert!(
                dir.text_lines("large", first, last, allocation, text.len(), &cancelled)
                    .is_err()
            );
        }
        cancelled.store(true, Ordering::Relaxed);
        assert!(
            dir.text_lines("large", 1, 1, 128, text.len(), &cancelled)
                .is_err()
        );
    }

    #[test]
    fn text_pages_bound_io_and_preserve_utf8_offsets() {
        let tree = Tree::new();
        let dir = Confined::open(&tree.0).unwrap();
        let cancelled = AtomicBool::new(false);
        let text = "a日😀éz".repeat(12);
        fs::write(tree.0.join("text"), &text).unwrap();
        for offset in 0..=text.len() {
            for limit in [4, 5, 8, 17] {
                let page = dir
                    .text_page("text", offset as u64, limit, text.len(), &cancelled)
                    .unwrap();
                let mut start = offset;
                while !text.is_char_boundary(start) {
                    start += 1;
                }
                let mut end = (start + limit).min(text.len());
                while !text.is_char_boundary(end) {
                    end -= 1;
                }
                assert_eq!(page.byte_offset, start as u64);
                assert_eq!(page.content, text[start..end]);
                assert_eq!(page.file_bytes, text.len() as u64);
                assert!(page.bytes_read <= limit + 6);
            }
        }
        assert!(
            dir.text_page("text", text.len() as u64 + 1, 4, text.len(), &cancelled)
                .is_err()
        );
        assert!(
            dir.text_page("text", 0, 4, text.len() - 1, &cancelled)
                .is_err()
        );
        for size in [0, 3, 65537, usize::MAX] {
            assert!(
                dir.text_page("text", 0, size, text.len(), &cancelled)
                    .is_err()
            );
        }
        let mut large = vec![b'a'; 1024 * 1024];
        large[1024 * 1024 - 1] = 0xff;
        fs::write(tree.0.join("large"), &large).unwrap();
        let page = dir
            .text_page("large", 500000, 128, large.len(), &cancelled)
            .unwrap();
        assert_eq!(page.bytes_read, 134);
        assert_eq!(page.content.len(), 128);
        // A range does not certify unread UTF-8. Invalid sampled bytes are rejected.
        assert!(
            dir.text_page(
                "large",
                large.len() as u64 - 10,
                128,
                large.len(),
                &cancelled
            )
            .is_err()
        );
        fs::write(tree.0.join("invalid"), [b'a', 0xf0, 0x9f]).unwrap();
        assert!(dir.text_page("invalid", 0, 4, 100, &cancelled).is_err());
        cancelled.store(true, Ordering::Relaxed);
        assert!(dir.text_page("text", 0, 4, text.len(), &cancelled).is_err());
    }

    #[test]
    fn bounded_reads_atomic_writes_and_pinned_root() {
        let tree = Tree::new();
        let dir = Confined::open(&tree.0).unwrap();
        dir.write("a/b/text", b"hello").unwrap();
        assert_eq!(dir.read("a/b/text", 5).unwrap(), "hello");
        assert!(dir.read("a/b/text", 4).is_err());
        let moved = tree.0.with_extension("moved");
        fs::rename(&tree.0, &moved).unwrap();
        fs::create_dir(&tree.0).unwrap();
        fs::write(tree.0.join("replacement"), "wrong root").unwrap();
        assert!(dir.read("replacement", 100).is_err());
        assert_eq!(dir.read("a/b/text", 5).unwrap(), "hello");
        fs::remove_dir_all(moved).unwrap();
    }

    #[test]
    fn rejects_traversal_links_and_special_files() {
        let tree = Tree::new();
        let outside = Tree::new();
        let dir = Confined::open(&tree.0).unwrap();
        fs::write(outside.0.join("secret"), "secret").unwrap();
        symlink(&outside.0, tree.0.join("escape")).unwrap();
        symlink(".hrns", tree.0.join("state-alias")).unwrap();
        symlink(outside.0.join("secret"), tree.0.join("leaf")).unwrap();
        fs::hard_link(outside.0.join("secret"), tree.0.join("hard")).unwrap();
        let fifo = name(tree.0.join("fifo").as_os_str()).unwrap();
        assert_eq!(unsafe { libc::mkfifo(fifo.as_ptr(), 0o600) }, 0);
        for path in [
            "../secret",
            "/secret",
            ".hrns/key",
            "escape/secret",
            "state-alias/key",
            "leaf",
            "hard",
            "fifo",
            ".",
            "",
        ] {
            assert!(dir.read(path, 100).is_err(), "read accepted {path}");
            assert!(
                dir.search_text(path, "q", true, 128, 100, &AtomicBool::new(false))
                    .is_err(),
                "search accepted {path}"
            );
            assert!(
                dir.text_lines(path, 1, 1, 128, 100, &AtomicBool::new(false))
                    .is_err(),
                "line read accepted {path}"
            );
            assert!(
                dir.text_page(path, 0, 4, 100, &AtomicBool::new(false))
                    .is_err(),
                "page accepted {path}"
            );
            assert!(
                dir.write(path, b"changed").is_err(),
                "write accepted {path}"
            );
        }
        assert_eq!(
            fs::read_to_string(outside.0.join("secret")).unwrap(),
            "secret"
        );
    }

    #[test]
    fn parent_symlink_swap_never_reads_external_target() {
        let tree = Tree::new();
        let outside = Tree::new();
        fs::create_dir(tree.0.join("active")).unwrap();
        fs::write(tree.0.join("active/value"), "inside").unwrap();
        fs::write(outside.0.join("value"), "outside secret").unwrap();
        let dir = Confined::open(&tree.0).unwrap();
        let root = tree.0.clone();
        let target = outside.0.clone();
        let attack = std::thread::spawn(move || {
            for _ in 0..1000 {
                fs::rename(root.join("active"), root.join("parked")).unwrap();
                symlink(&target, root.join("active")).unwrap();
                std::thread::yield_now();
                fs::remove_file(root.join("active")).unwrap();
                fs::rename(root.join("parked"), root.join("active")).unwrap();
            }
        });
        for _ in 0..1000 {
            if let Ok(text) = dir.read("active/value", 100) {
                assert_ne!(text, "outside secret");
            }
        }
        attack.join().unwrap();
        assert_eq!(
            fs::read_to_string(outside.0.join("value")).unwrap(),
            "outside secret"
        );
    }

    #[test]
    fn leaf_swap_during_writes_does_not_modify_external_file() {
        let tree = Tree::new();
        let outside = Tree::new();
        fs::write(outside.0.join("value"), "outside secret").unwrap();
        fs::write(tree.0.join("value"), "inside").unwrap();
        let dir = Confined::open(&tree.0).unwrap();
        let root = tree.0.clone();
        let target = outside.0.join("value");
        let attack = std::thread::spawn(move || {
            for _ in 0..1000 {
                symlink(&target, root.join("swap-link")).unwrap();
                fs::rename(root.join("swap-link"), root.join("value")).unwrap();
                fs::write(root.join("swap-file"), "inside").unwrap();
                fs::rename(root.join("swap-file"), root.join("value")).unwrap();
            }
        });
        for _ in 0..1000 {
            let _ = dir.write("value", b"inside changed");
        }
        attack.join().unwrap();
        assert_eq!(
            fs::read_to_string(outside.0.join("value")).unwrap(),
            "outside secret"
        );
    }
}
