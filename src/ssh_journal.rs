//! Durable ownership of SSH preparation and initialized bundles, under the parent lock.
use crate::{
    confined::Confined,
    error::{Context, Result},
};
use serde_json::{Value, json};
use std::{io::Read, path::Path};
const FILE: &str = "native-ssh.record";
const LIMIT: usize = 16384;
pub struct Journal {
    dir: Confined,
}
impl Journal {
    pub fn open_if_needed(root: &Path, configured: bool) -> Result<Option<Self>> {
        if !configured {
            match std::fs::symlink_metadata(root.join(".hrns").join(FILE)) {
                Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(None),
                Err(e) => return Err(e.into()),
                Ok(_) => {}
            }
        }
        Ok(Some(Self {
            dir: Confined::private_state(root)?,
        }))
    }
    pub fn load(&self) -> Result<Option<Value>> {
        let file = match self.dir.private_file(FILE, libc::O_RDONLY) {
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(None),
            other => other?,
        };
        let mut bytes = Vec::new();
        file.take(LIMIT as u64 + 1).read_to_end(&mut bytes)?;
        if bytes.len() > LIMIT {
            bail!("SSH journal exceeds bound");
        }
        let value = crate::controller::json::parse(&bytes)?;
        validate(&value)?;
        Ok(Some(value))
    }
    fn save(&self, value: &Value) -> Result<()> {
        validate(value)?;
        let bytes = serde_json::to_vec(value)?;
        if bytes.len() > LIMIT {
            bail!("SSH journal exceeds bound");
        }
        self.dir.write_private(FILE, &bytes)
    }
    pub fn begin_bootstrap(
        &self,
        target: Value,
        base: &str,
        owner: &str,
        program_sha256: &str,
        host_identity: Value,
    ) -> Result<Value> {
        self.start(
            json!({"version":2,"phase":"bootstrap","status":"pending","target":target,
            "base":base,"owner":owner,"program_sha256":program_sha256,"host_identity":host_identity,
            "automatic_replay":false,"recovered":false}),
        )
    }
    fn start(&self, value: Value) -> Result<Value> {
        if self.load()?.is_some_and(|r| r["status"] == "pending") {
            bail!("unresolved SSH deployment; no new child started");
        }
        self.save(&value)?;
        Ok(value)
    }
    pub fn initialized(&self, previous: &Value, host_identity: Value) -> Result<Value> {
        if previous["version"] != 2
            || previous["status"] != "pending"
            || self.load()?.as_ref() != Some(previous)
            || host_identity["uid"] != previous["host_identity"]["uid"]
        {
            bail!("SSH bootstrap ownership changed");
        }
        let mut value = previous.clone();
        value["version"] = json!(1);
        value["host_identity"] = host_identity;
        value.as_object_mut().unwrap().remove("phase");
        self.save(&value)?;
        Ok(value)
    }
    pub fn removed(&self, record: &Value, recovered: bool) -> Result<Value> {
        let mut value = record.clone();
        value["status"] = json!("removed");
        value["recovered"] = json!(recovered);
        self.save(&value)?;
        Ok(value)
    }
}
fn hex(value: &Value) -> bool {
    value.as_str().is_some_and(|s| {
        s.len() == 64
            && s.bytes()
                .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
    })
}
fn validate(r: &Value) -> Result<()> {
    let o = r.as_object().context("invalid SSH journal")?;
    let bootstrap = r["version"] == 2;
    if o.len() != if bootstrap { 10 } else { 9 }
        || o.keys().any(|k| {
            !matches!(
                k.as_str(),
                "version"
                    | "status"
                    | "target"
                    | "base"
                    | "owner"
                    | "program_sha256"
                    | "host_identity"
                    | "automatic_replay"
                    | "recovered"
                    | "phase"
            )
        })
        || (!bootstrap && (r["version"] != 1 || r.get("phase").is_some()))
        || (bootstrap && r["phase"] != "bootstrap")
        || !matches!(r["status"].as_str(), Some("pending" | "removed"))
        || !r["target"].is_object()
        || !hex(&r["owner"])
        || !hex(&r["program_sha256"])
        || !(if bootstrap {
            bootstrap_identity(&r["host_identity"])
        } else {
            hex(&r["host_identity"]["id"])
                && r["host_identity"].as_object().is_some_and(|o| o.len() == 2)
        })
        || r["host_identity"]["uid"]
            .as_u64()
            .is_none_or(|uid| uid > u32::MAX as u64)
        || r["automatic_replay"] != false
        || !r["recovered"].is_boolean()
        || !r["base"].as_str().is_some_and(|s| {
            s.starts_with("/tmp/hrns-remote-")
                && s.len() == 29
                && s[17..].bytes().all(|b| b.is_ascii_alphanumeric())
        })
    {
        bail!("invalid SSH journal ownership or schema");
    }
    Ok(())
}

pub(crate) fn bootstrap_identity(value: &Value) -> bool {
    let Some(id) = value["id"].as_str() else {
        return false;
    };
    value.as_object().is_some_and(|o| o.len() == 3)
        && value["uid"]
            .as_u64()
            .is_some_and(|uid| uid <= u32::MAX as u64)
        && match value["kind"].as_str() {
            Some("Linux") => id.len() == 32 && id.bytes().all(|b| b.is_ascii_hexdigit()),
            Some("Darwin") => {
                id.len() == 36
                    && id.bytes().enumerate().all(|(i, b)| {
                        if matches!(i, 8 | 13 | 18 | 23) {
                            b == b'-'
                        } else {
                            b.is_ascii_hexdigit()
                        }
                    })
            }
            _ => false,
        }
}
