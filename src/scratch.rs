//! One sequential scoped workspace, recorded before copying task data.
//! The caller holds the original workspace lock. Recovery never publishes outputs.
use crate::{
    confined::Confined,
    error::{Context, Result},
};
use serde_json::{Value, json};
use std::{fs, io::Read, os::unix::fs::MetadataExt, path::Path};

const FILE: &str = "native-scratch.record";
pub struct Journal {
    dir: Confined,
}
impl Journal {
    pub fn open_if_needed(root: &Path, parent: bool) -> Result<Option<Self>> {
        if !parent {
            match fs::symlink_metadata(root.join(".hrns").join(FILE)) {
                Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(None),
                Err(e) => return Err(e.into()),
                Ok(_) => {}
            }
        }
        Self::open(root).map(Some)
    }
    pub fn open(root: &Path) -> Result<Self> {
        Ok(Self {
            dir: Confined::private_state(root)?,
        })
    }
    fn load(&self) -> Result<Option<Value>> {
        let file = match self.dir.private_file(FILE, libc::O_RDONLY) {
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(None),
            other => other?,
        };
        let mut bytes = Vec::new();
        file.take(8193).read_to_end(&mut bytes)?;
        if bytes.len() > 8192 {
            bail!("scratch record exceeds bound");
        }
        let r = crate::controller::json::parse(&bytes)?;
        let o = r.as_object().context("invalid scratch record")?;
        if o.len() != 7
            || o.keys().any(|k| {
                !matches!(
                    k.as_str(),
                    "version"
                        | "status"
                        | "path"
                        | "device"
                        | "inode"
                        | "automatic_replay"
                        | "recovered"
                )
            })
            || r["version"] != 1
            || !matches!(r["status"].as_str(), Some("pending" | "removed"))
            || r["device"].as_u64().is_none()
            || r["inode"].as_u64().is_none()
            || r["automatic_replay"] != false
            || !r["recovered"].is_boolean()
        {
            bail!("invalid scratch ownership record");
        }
        let path = Path::new(r["path"].as_str().context("invalid scratch path")?);
        if !path.is_absolute()
            || !path.file_name().and_then(|s| s.to_str()).is_some_and(|s| {
                s.starts_with("hrns-step-")
                    && s.len() == 16
                    && s[10..].bytes().all(|b| b.is_ascii_alphanumeric())
            })
            || path.components().any(|c| {
                matches!(
                    c,
                    std::path::Component::ParentDir | std::path::Component::CurDir
                )
            })
        {
            bail!("invalid scratch path");
        }
        Ok(Some(r))
    }
    fn save(&self, r: &Value) -> Result<()> {
        let bytes = serde_json::to_vec(r)?;
        if bytes.len() > 8192 {
            bail!("scratch record exceeds bound");
        }
        self.dir.write_private(FILE, &bytes)
    }
    pub fn begin(&self, path: &Path) -> Result<()> {
        if self.load()?.is_some_and(|r| r["status"] == "pending") {
            bail!("unresolved scoped scratch; no new child started");
        }
        let path = path.canonicalize()?;
        let meta = fs::symlink_metadata(&path)?;
        if !meta.is_dir() || meta.uid() != unsafe { libc::geteuid() } || meta.mode() & 0o077 != 0 {
            bail!("unsafe scoped scratch directory");
        }
        self.save(&json!({"version":1,"status":"pending","path":path,
            "device":meta.dev(),"inode":meta.ino(),"automatic_replay":false,"recovered":false}))
    }
    pub fn recover(&self) -> Result<Option<Value>> {
        self.clean(None, true)
    }
    pub fn finish(&self, path: &Path) -> Result<()> {
        self.clean(Some(path), false).map(|_| ())
    }
    fn clean(&self, expected: Option<&Path>, recovered: bool) -> Result<Option<Value>> {
        let Some(mut r) = self.load()?.filter(|r| r["status"] == "pending") else {
            return Ok(None);
        };
        let path = Path::new(r["path"].as_str().unwrap());
        if let Some(expected) = expected {
            // Normal cleanup happens while the directory still exists.
            if expected.canonicalize()? != path {
                bail!("scratch cleanup ownership mismatch");
            }
        }
        match fs::symlink_metadata(path) {
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => {}
            Err(e) => return Err(e.into()),
            Ok(meta) => {
                let matches = |m: &fs::Metadata| {
                    m.is_dir()
                        && m.uid() == unsafe { libc::geteuid() }
                        && m.mode() & 0o077 == 0
                        && m.dev() == r["device"].as_u64().unwrap()
                        && m.ino() == r["inode"].as_u64().unwrap()
                };
                if !matches(&meta) {
                    bail!("scratch directory identity changed");
                }
                let confined = Confined::open(path)?;
                let lock = confined
                    .try_workspace_lock()?
                    .context("scoped scratch still in use")?;
                if !matches(&lock.metadata()?) || !matches(&fs::symlink_metadata(path)?) {
                    bail!("scratch directory changed during cleanup");
                }
                fs::remove_dir_all(path)?;
            }
        }
        r["status"] = json!("removed");
        r["recovered"] = json!(recovered);
        self.save(&r)?;
        Ok(Some(
            json!({"status":"removed","effects":"unknown","automatic_replay":false}),
        ))
    }
}
