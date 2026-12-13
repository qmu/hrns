//! Durable native executor intent. The caller holds the original workspace lock.
//! `.record` is outside Lua Storage's session/artifact JSON namespace.
use crate::{
    confined::Confined,
    error::{Context, Result},
};
use serde_json::{Value, json};
use std::{io::Read, path::Path};
const FILE: &str = "native-executor.record";
const LIMIT: usize = 8192;

pub struct Journal {
    dir: Confined,
}
impl Journal {
    pub fn open_if_needed(root: &Path, configured: bool) -> Result<Option<Self>> {
        if !configured {
            match std::fs::symlink_metadata(root.join(".hrns").join(FILE)) {
                Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(None),
                Err(e) => return Err(e.into()),
                Ok(_) => (),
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
        let mut data = Vec::new();
        file.take(LIMIT as u64 + 1).read_to_end(&mut data)?;
        if data.len() > LIMIT {
            bail!("native executor journal exceeds limit");
        }
        let record = crate::controller::json::parse(&data)?;
        validate(&record)?;
        Ok(Some(record))
    }
    pub fn save(&self, record: &Value) -> Result<()> {
        validate(record)?;
        let data = serde_json::to_vec(record)?;
        if data.len() > LIMIT {
            bail!("native executor journal exceeds limit");
        }
        self.dir.write_private(FILE, &data)
    }
    /// Latest failed create observation, separate from recovery authority/limits.
    pub fn save_create_failure(&self, record: &Value, result: Option<&Value>) -> Result<()> {
        validate(record)?;
        fn prefix(value: Option<&str>) -> Value {
            let Some(text) = value else { return Value::Null; };
            let mut end = text.len().min(256);
            while !text.is_char_boundary(end) { end -= 1; }
            json!(&text[..end])
        }
        let stdout = result.and_then(|r| r["stdout"].as_str());
        let stderr = result.and_then(|r| r["stderr"].as_str());
        let observation = json!({
            "kind":"native_docker_create_failure_v1", "container":record["container"],
            "status":if result.is_some() {"result_observed"} else {"runner_error_no_result"},
            "exit_code":result.map(|r|r["exit_code"].clone()),
            "timed_out":result.map(|r|r["timed_out"].clone()),
            "truncated":result.map(|r|r["truncated"].clone()),
            "stdout_prefix":prefix(stdout), "stderr_prefix":prefix(stderr),
            "prefix_truncated":stdout.is_some_and(|s|s.len()>256)||stderr.is_some_and(|s|s.len()>256)
        });
        let bytes = serde_json::to_vec(&observation)?;
        if bytes.len()>4096 { bail!("Docker create observation exceeds limit"); }
        self.dir.write_private("native-executor.create.record", &bytes)
    }

    pub fn begin(
        &self,
        program: &str,
        endpoint: &str,
        daemon: &str,
        name: &str,
        owner: &str,
        workspace: &Path,
    ) -> Result<Value> {
        let previous = self.load()?;
        if previous.as_ref().is_some_and(|r| r["status"] == "pending") {
            bail!("native executor has an unresolved operation; no new command started");
        }
        let record = json!({"version":1,"status":"pending","phase":"creating","program":program,
            "endpoint":endpoint,"daemon":daemon,"container":name,"owner":owner,"workspace":workspace,
            "last_recovery":previous.as_ref().and_then(|r|r.get("last_recovery")).cloned().unwrap_or(Value::Null)});
        self.save(&record)?;
        Ok(record)
    }
}
fn hex(value: &Value) -> bool {
    value.as_str().is_some_and(|s| {
        s.len() == 64
            && s.bytes()
                .all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c))
    })
}
fn validate(r: &Value) -> Result<()> {
    let object = r.as_object().context("invalid native executor journal")?;
    if object.keys().any(|k| {
        !matches!(
            k.as_str(),
            "version"
                | "status"
                | "phase"
                | "program"
                | "endpoint"
                | "daemon"
                | "container"
                | "owner"
                | "workspace"
                | "id"
                | "stage"
                | "scratch"
                | "last_recovery"
        )
    }) || r["version"] != 1
        || !matches!(r["status"].as_str(), Some("pending" | "removed"))
        || !matches!(
            r["phase"].as_str(),
            Some("creating" | "created" | "running" | "writeback")
        )
        || !hex(&r["owner"])
        || !r["container"].as_str().is_some_and(|s| {
            s.starts_with("hrns-native-")
                && s.len() <= 128
                && s.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-')
        })
        || !r["endpoint"].as_str().is_some_and(valid_endpoint)
        || !r["daemon"]
            .as_str()
            .is_some_and(|s| !s.is_empty() && s.len() <= 128 && !s.chars().any(char::is_control))
        || ["program", "workspace"].iter().any(|k| {
            !r[*k]
                .as_str()
                .is_some_and(|s| s.len() <= 2048 && !s.contains('\0') && Path::new(s).is_absolute())
        })
        || (r.get("id").is_some() && !hex(&r["id"]))
        || ["stage","scratch"].iter().any(|key|r.get(*key).is_some()
            && !r[*key].as_str().is_some_and(|s| {
                s.len() <= 2048 && !s.contains('\0') && Path::new(s).is_absolute()
            }))
        || (r["phase"] != "creating" && !hex(&r["id"]))
    {
        bail!("invalid native executor journal");
    }
    Ok(())
}

pub fn valid_endpoint(endpoint: &str) -> bool {
    endpoint.starts_with("unix:///")
        && endpoint.len() > 8
        && endpoint.len() <= 2048
        && !endpoint.chars().any(|c| c.is_control())
}
pub fn owner() -> Result<String> {
    let mut bytes = [0u8; 32];
    std::fs::File::open("/dev/urandom")?.read_exact(&mut bytes)?;
    Ok(bytes.iter().map(|b| format!("{b:02x}")).collect())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::{
        fs,
        os::unix::fs::{PermissionsExt, symlink},
    };
    #[test]
    fn failed_create_observation_is_private_bounded_and_not_recovery_authority() {
        let root = crate::supervisor::scoped::Directory::new().unwrap();
        let journal = Journal::open_if_needed(&root.0,true).unwrap().unwrap();
        let record=journal.begin("/usr/bin/true","unix:///test/docker.sock","test-daemon",
            "hrns-native-diagnostic",&owner().unwrap(),&root.0).unwrap();
        let result=json!({"exit_code":42,"timed_out":false,"truncated":false,
            "stdout":"北".repeat(200),"stderr":"\u{0001}".repeat(600),"unrelated":"never copied"});
        journal.save_create_failure(&record,Some(&result)).unwrap();
        let path=root.0.join(".hrns/native-executor.create.record");
        let bytes=fs::read(&path).unwrap();assert!(bytes.len()<=4096);
        let saved:Value=serde_json::from_slice(&bytes).unwrap();
        assert_eq!(saved["exit_code"],42);assert_eq!(saved["prefix_truncated"],true);
        assert!(saved["stdout_prefix"].as_str().unwrap().len()<=256);
        assert!(saved["stderr_prefix"].as_str().unwrap().len()<=256);
        assert!(saved.get("unrelated").is_none());
        assert_eq!(fs::metadata(path).unwrap().permissions().mode()&0o077,0);
        assert_eq!(journal.load().unwrap(),Some(record.clone()));
        journal.save_create_failure(&record,None).unwrap();
        let saved:Value=serde_json::from_slice(&fs::read(root.0.join(".hrns/native-executor.create.record")).unwrap()).unwrap();
        assert_eq!(saved["status"],"runner_error_no_result");
        assert!(saved["exit_code"].is_null());assert!(saved["stdout_prefix"].is_null());
        assert_eq!(journal.load().unwrap(),Some(record));
    }

    #[test]
    fn pending_intent_is_durable_exclusive_and_outside_lua_state_namespace() {
        let root = crate::supervisor::scoped::Directory::new().unwrap();
        assert!(Journal::open_if_needed(&root.0, false).unwrap().is_none());
        assert!(!root.0.join(".hrns").exists());
        let journal = Journal::open_if_needed(&root.0, true).unwrap().unwrap();
        let owner = owner().unwrap();
        let record = journal
            .begin(
                "/usr/bin/true",
                "unix:///test/docker.sock",
                "test-daemon",
                "hrns-native-test",
                &owner,
                &root.0,
            )
            .unwrap();
        assert_eq!(
            Journal::open_if_needed(&root.0, false)
                .unwrap()
                .unwrap()
                .load()
                .unwrap(),
            Some(record.clone())
        );
        assert!(
            journal
                .begin(
                    "/usr/bin/true",
                    "unix:///test/docker.sock",
                    "test-daemon",
                    "hrns-native-second",
                    &owner,
                    &root.0
                )
                .is_err()
        );
        let storage = crate::storage::Storage::open(&root.0).unwrap();
        assert!(storage.save("native-executor.record", &json!({})).is_err());
        storage
            .save("native-executor", &json!({"status":"removed"}))
            .unwrap();
        assert_eq!(journal.load().unwrap(), Some(record.clone()));
        let mut invalid = record.clone();
        invalid["phase"] = json!("running");
        assert!(journal.save(&invalid).is_err());
        invalid["id"] = json!("f".repeat(64));
        journal.save(&invalid).unwrap();
        invalid["status"] = json!("removed");
        journal.save(&invalid).unwrap();
        journal
            .begin(
                "/usr/bin/true",
                "unix:///test/docker.sock",
                "test-daemon",
                "hrns-native-next",
                &owner,
                &root.0,
            )
            .unwrap();
    }
    #[test]
    fn malformed_or_unsafe_records_never_authorize_recovery() {
        let root = crate::supervisor::scoped::Directory::new().unwrap();
        let journal = Journal::open_if_needed(&root.0, true).unwrap().unwrap();
        let record = journal
            .begin(
                "/usr/bin/true",
                "unix:///test/docker.sock",
                "test-daemon",
                "hrns-native-test",
                &owner().unwrap(),
                &root.0,
            )
            .unwrap();
        let path = root.0.join(".hrns").join(FILE);
        fs::write(
            &path,
            format!("{{\"status\":\"pending\",{}", &record.to_string()[1..]),
        )
        .unwrap();
        assert!(journal.load().is_err());
        fs::write(&path, vec![b' '; LIMIT + 1]).unwrap();
        assert!(journal.load().is_err());
        fs::write(&path, record.to_string()).unwrap();
        fs::set_permissions(&path, fs::Permissions::from_mode(0o644)).unwrap();
        assert!(journal.load().is_err());
        fs::remove_file(&path).unwrap();
        let other = root.0.join("outside");
        fs::write(&other, record.to_string()).unwrap();
        symlink(&other, &path).unwrap();
        assert!(journal.load().is_err());
    }
}
