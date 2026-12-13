//! Parent-only immutable artifact pages. The grant is operator configuration,
//! never task memory or a child-selected path.
use crate::error::{Context, Result};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{
    collections::BTreeMap,
    fs::{File, OpenOptions},
    io::Read,
    os::unix::{
        fs::{MetadataExt, OpenOptionsExt},
        io::AsRawFd,
    },
    path::Path,
};

const MAX_SIZE: u64 = 8 * 1024 * 1024;

pub struct Reader {
    files: BTreeMap<String, (File, Signature, u64)>,
    pages: usize,
    bytes: usize,
}

#[derive(Clone, Copy, PartialEq, Eq)]
struct Signature {
    dev: u64,
    ino: u64,
    uid: u32,
    mode: u32,
    links: u64,
    size: u64,
    mtime: i64,
    mtime_ns: i64,
    ctime: i64,
    ctime_ns: i64,
}

impl Signature {
    fn of(file: &File) -> Result<Self> {
        let m = file.metadata()?;
        Ok(Self {
            dev: m.dev(),
            ino: m.ino(),
            uid: m.uid(),
            mode: m.mode(),
            links: m.nlink(),
            size: m.size(),
            mtime: m.mtime(),
            mtime_ns: m.mtime_nsec(),
            ctime: m.ctime(),
            ctime_ns: m.ctime_nsec(),
        })
    }
}

fn valid_id(id: &str) -> bool {
    id.len() == 64
        && id
            .bytes()
            .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

impl Reader {
    pub fn new(grant: &Value) -> Result<Self> {
        let obj = grant
            .as_object()
            .context("parent_artifacts must be an object")?;
        if obj.len() != 4
            || !["directory", "ids", "max_pages", "max_bytes"]
                .iter()
                .all(|k| obj.contains_key(*k))
        {
            bail!("invalid parent artifact grant fields");
        }
        let path = Path::new(
            obj["directory"]
                .as_str()
                .context("artifact directory must be a path")?,
        );
        let ids = obj["ids"]
            .as_array()
            .context("artifact IDs must be an array")?;
        let pages = obj["max_pages"]
            .as_u64()
            .filter(|n| (1..=32).contains(n))
            .context("invalid artifact page allowance")? as usize;
        let bytes = obj["max_bytes"]
            .as_u64()
            .filter(|n| (1..=65536).contains(n))
            .context("invalid artifact byte allowance")? as usize;
        if !path.is_absolute() || ids.len() > 16 {
            bail!("invalid artifact directory or ID count");
        }
        let dir = OpenOptions::new()
            .read(true)
            .custom_flags(libc::O_DIRECTORY | libc::O_NOFOLLOW | libc::O_CLOEXEC)
            .open(path)?;
        let meta = dir.metadata()?;
        if meta.uid() != unsafe { libc::getuid() } || meta.mode() & 0o7777 != 0o700 {
            bail!("private owned artifact directory required");
        }
        let mut files = BTreeMap::new();
        for item in ids {
            let id = item
                .as_str()
                .filter(|s| valid_id(s))
                .context("invalid artifact ID")?;
            if files.contains_key(id) {
                bail!("duplicate artifact ID");
            }
            let name = std::ffi::CString::new(id)?;
            let fd = unsafe {
                libc::openat(
                    dir.as_raw_fd(),
                    name.as_ptr(),
                    libc::O_RDONLY | libc::O_NOFOLLOW | libc::O_NONBLOCK | libc::O_CLOEXEC,
                )
            };
            if fd < 0 {
                return Err(std::io::Error::last_os_error().into());
            }
            let mut file = unsafe { <File as std::os::fd::FromRawFd>::from_raw_fd(fd) };
            let before = Signature::of(&file)?;
            if before.uid != unsafe { libc::getuid() }
                || before.mode & u32::from(libc::S_IFMT) != u32::from(libc::S_IFREG)
                || before.mode & 0o7777 != 0o400
                || before.links != 1
                || before.size > MAX_SIZE
            {
                bail!("invalid immutable artifact");
            }
            let mut contents = Vec::new();
            (&mut file).take(MAX_SIZE + 1).read_to_end(&mut contents)?;
            if contents.len() as u64 != before.size
                || std::str::from_utf8(&contents).is_err()
                || format!("{:x}", Sha256::digest(&contents)) != id
                || Signature::of(&file)? != before
            {
                bail!("artifact integrity mismatch");
            }
            files.insert(id.to_owned(), (file, before, before.size));
        }
        Ok(Self {
            files,
            pages,
            bytes,
        })
    }

    pub fn reply(&mut self, request: &Value) -> Value {
        self.read(request)
            .unwrap_or_else(|_| json!({"error":"artifact_unavailable"}))
    }

    fn read(&mut self, request: &Value) -> Result<Value> {
        let obj = request.as_object().context("invalid artifact request")?;
        if obj.len() != 3 {
            bail!("invalid artifact request");
        }
        let id = obj["id"]
            .as_str()
            .filter(|s| valid_id(s))
            .context("invalid artifact ID")?;
        let offset = obj["offset"].as_u64().context("invalid artifact offset")?;
        let limit = obj["limit"]
            .as_u64()
            .filter(|n| (4..=4096).contains(n))
            .context("invalid artifact limit")?;
        let (file, signature, size) = self.files.get(id).context("artifact not granted")?;
        if offset > *size || self.pages == 0 || (*size - offset).min(limit) as usize > self.bytes {
            bail!("artifact read allowance exhausted or offset invalid");
        }
        self.pages -= 1;
        if Signature::of(file)? != *signature {
            bail!("artifact changed");
        }
        let length = (*size - offset).min(limit) as usize;
        let mut data = vec![0; length];
        use std::os::unix::fs::FileExt;
        file.read_exact_at(&mut data, offset)?;
        if Signature::of(file)? != *signature {
            bail!("artifact changed");
        }
        let content = match std::str::from_utf8(&data) {
            Ok(_) => data,
            Err(e) if e.error_len().is_none() => {
                data.truncate(e.valid_up_to());
                data
            }
            Err(_) => bail!("invalid UTF-8 artifact offset"),
        };
        let text = std::str::from_utf8(&content)?;
        self.bytes -= content.len();
        let next = offset + content.len() as u64;
        Ok(
            json!({"id":id,"offset":offset,"next_offset":next,"total_bytes":size,"content":text,"eof":next == *size}),
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::os::unix::fs::{PermissionsExt, symlink};
    use std::sync::atomic::{AtomicU64, Ordering};
    static NEXT: AtomicU64 = AtomicU64::new(0);

    struct TestDir(std::path::PathBuf);
    impl TestDir {
        fn new() -> Self {
            let path = std::env::temp_dir().join(format!(
                "hrns-parent-artifacts-{}-{}",
                std::process::id(),
                NEXT.fetch_add(1, Ordering::Relaxed)
            ));
            std::fs::create_dir(&path).unwrap();
            Self(path)
        }
        fn path(&self) -> &Path {
            &self.0
        }
    }
    impl Drop for TestDir {
        fn drop(&mut self) {
            let _ = std::fs::remove_dir_all(&self.0);
        }
    }

    #[test]
    fn granted_pages_preserve_utf8_and_share_allowance() {
        let dir = TestDir::new();
        std::fs::set_permissions(dir.path(), std::fs::Permissions::from_mode(0o700)).unwrap();
        let body = "a😊bc".as_bytes();
        let id = format!("{:x}", Sha256::digest(body));
        let path = dir.path().join(&id);
        std::fs::write(&path, body).unwrap();
        std::fs::set_permissions(&path, std::fs::Permissions::from_mode(0o400)).unwrap();
        let grant = json!({"directory":dir.path(),"ids":[id],"max_pages":2,"max_bytes":8});
        let mut reader = Reader::new(&grant).unwrap();
        let first = reader.reply(&json!({"id":id,"offset":0,"limit":4}));
        assert_eq!(first["content"], "a");
        assert_eq!(first["next_offset"], 1);
        let second = reader.reply(&json!({"id":id,"offset":1,"limit":5}));
        assert_eq!(second["content"], "😊b");
        assert_eq!(second["eof"], false);
        assert_eq!(
            reader.reply(&json!({"id":id,"offset":6,"limit":4})),
            json!({"error":"artifact_unavailable"})
        );
    }

    #[test]
    fn rejects_unsafe_files_and_changed_content() {
        let dir = TestDir::new();
        std::fs::set_permissions(dir.path(), std::fs::Permissions::from_mode(0o700)).unwrap();
        let id = format!("{:x}", Sha256::digest(b"hello"));
        let path = dir.path().join(&id);
        symlink("missing", &path).unwrap();
        let grant = json!({"directory":dir.path(),"ids":[id],"max_pages":1,"max_bytes":16});
        assert!(Reader::new(&grant).is_err());
        std::fs::remove_file(&path).unwrap();
        std::fs::write(&path, b"hello").unwrap();
        assert!(Reader::new(&grant).is_err());
        std::fs::set_permissions(&path, std::fs::Permissions::from_mode(0o400)).unwrap();
        let mut reader = Reader::new(&grant).unwrap();
        std::fs::set_permissions(&path, std::fs::Permissions::from_mode(0o600)).unwrap();
        assert_eq!(
            reader.reply(&json!({"id":id,"offset":0,"limit":5})),
            json!({"error":"artifact_unavailable"})
        );
    }
}
