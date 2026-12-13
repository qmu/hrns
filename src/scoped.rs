//! Declared file handoff for native local children. Not an OS process sandbox.
use super::*;
use crate::confined::Confined;
use sha2::{Digest, Sha256};
use std::{
    cell::Cell,
    ffi::CString,
    os::unix::ffi::OsStrExt,
    path::{Component, Path},
    sync::atomic::{AtomicBool, Ordering},
};

const TOTAL_BYTES: usize = 16 * 1024 * 1024;

fn publish_outputs(
    workspace: &Workspace,
    cancelled: &AtomicBool,
    check_owner: &dyn Fn() -> Result<()>,
    gathered: Vec<(String, Vec<u8>)>,
    result: &mut Value,
) {
    for (to, data) in gathered {
        if cancelled.load(Ordering::Relaxed) || check_owner().is_err() {
            result["artifact_error"] = json!("owner lost before artifact publication; earlier published files are listed");
            return;
        }
        if workspace.confined.write(&to, &data).is_err() {
            result["artifact_error"] =
                json!("artifact publication failed; earlier published files are listed");
            return;
        }
        workspace.mutations.set(workspace.mutations.get().saturating_add(1));
        result["artifacts"].as_array_mut().unwrap().push(json!({
            "path":to,"bytes":data.len(),"sha256":format!("{:x}", Sha256::digest(&data))
        }));
    }
    if cancelled.load(Ordering::Relaxed) || check_owner().is_err() {
        result["artifact_error"] = json!("owner lost after artifact publication; published files are listed");
        return;
    }
    result["artifacts_complete"] = json!(true);
}

struct Tracking {
    scratch: Rc<crate::scratch::Journal>,
    executor: Option<Rc<crate::execution_journal::Journal>>,
}
pub(crate) struct Directory(pub(crate) PathBuf, Option<Tracking>);
impl Directory {
    pub(crate) fn new() -> Result<Self> {
        let template = std::env::temp_dir().join("hrns-step-XXXXXX");
        let mut bytes = CString::new(template.as_os_str().as_bytes())?.into_bytes_with_nul();
        if unsafe { libc::mkdtemp(bytes.as_mut_ptr().cast()) }.is_null() {
            return Err(std::io::Error::last_os_error().into());
        }
        bytes.pop();
        use std::os::unix::ffi::OsStringExt;
        Ok(Self(PathBuf::from(std::ffi::OsString::from_vec(bytes)), None))
    }
    fn tracked(journal: Rc<crate::scratch::Journal>, executor: Option<Rc<crate::execution_journal::Journal>>) -> Result<Self> {
        let mut directory = Self::new()?;
        journal.begin(&directory.0)?;
        directory.1 = Some(Tracking { scratch: journal, executor });
        Ok(directory)
    }
}
impl Drop for Directory {
    fn drop(&mut self) {
        if let Some(tracking) = &self.1 {
            // A container can outlive its worker after transport failure. Keep
            // mounted files until startup recovery confirms executor removal.
            if tracking.executor.as_ref().is_some_and(|journal|
                journal.load().map_or(true, |r| r.is_some_and(|r| r["status"]=="pending"))) {
                return;
            }
            // Failed cleanup retains the pending record and blocks later work.
            let _ = tracking.scratch.finish(&self.0);
        } else {
            let _ = std::fs::remove_dir_all(&self.0);
        }
    }
}

fn path(value: &Value) -> Result<String> {
    let text = value.as_str().context("artifact path must be a string")?;
    if text.is_empty()
        || text.len() > 1024
        || text.contains('\0')
        || text
            .split('/')
            .any(|p| p.is_empty() || p == "." || p == ".." || p == ".hrns")
        || Path::new(text)
            .components()
            .any(|p| !matches!(p, Component::Normal(_)))
    {
        bail!("artifact path must be relative and outside private state");
    }
    Ok(text.to_owned())
}

struct Mapping {
    from: String,
    to: String,
    sha256: Option<String>,
}

fn mappings(scope: &Value, key: &str) -> Result<Vec<Mapping>> {
    let Some(value) = scope.get(key) else {
        return Ok(Vec::new());
    };
    let entries = value
        .as_array()
        .context("artifact mappings must be an array")?;
    if entries.len() > 16 {
        bail!("at most 16 artifacts per direction");
    }
    let mut result: Vec<Mapping> = Vec::new();
    for entry in entries {
        let object = entry
            .as_object()
            .context("artifact mapping must be an object")?;
        if !object.contains_key("from")
            || !object.contains_key("to")
            || object
                .keys()
                .any(|k| k != "from" && k != "to" && !(key == "inputs" && k == "sha256"))
        {
            bail!("artifact mapping requires from/to and permits sha256 only on inputs");
        }
        let sha256 = object
            .get("sha256")
            .map(|v| {
                v.as_str()
                    .filter(|s| {
                        s.len() == 64
                            && s.bytes()
                                .all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c))
                    })
                    .map(str::to_owned)
                    .context("input sha256 must be 64 lowercase hex digits")
            })
            .transpose()?;
        let from = path(&entry["from"])?;
        let to = path(&entry["to"])?;
        if result.iter().any(|item| {
            item.to == to
                || item.to.starts_with(&(to.clone() + "/"))
                || to.starts_with(&(item.to.clone() + "/"))
        }) {
            bail!("artifact destinations overlap");
        }
        result.push(Mapping { from, to, sha256 });
    }
    Ok(result)
}

/// Inspect copied artifacts without inference or publishing the inspector's files.
#[allow(clippy::too_many_arguments)]
pub(crate) fn inspect_artifacts(
    config: &Config,
    parent: &Workspace,
    journal: Rc<crate::execution_journal::Journal>,
    image: &str,
    inputs: Value,
    argv: Vec<String>,
    seconds: u64,
    check_owner: &dyn Fn() -> Result<()>,
) -> Result<Value> {
    check_owner()?;
    if parent.read_only || !parent.allow_exec || parent.executor_stdio || parent.executor_socket.is_some() {
        bail!("artifact inspection requires native parent exec capability");
    }
    if !config.docker["images"].as_array().is_some_and(|images| images.contains(&json!(image))) {
        bail!("inspection image not configured by parent");
    }
    let program = Path::new(config.docker["program"].as_str().context("Docker program missing")?);
    if program.starts_with(&parent.root) || program.canonicalize()?.starts_with(&parent.root) {
        bail!("Docker program must be outside the parent writable workspace");
    }
    let inputs = mappings(&json!({"inputs":inputs}), "inputs")?;
    if inputs.is_empty() || inputs.iter().any(|input| input.sha256.is_none()) {
        bail!("inspection requires artifact inputs with SHA-256 receipts");
    }
    let scratch = Rc::new(crate::scratch::Journal::open(&parent.root)?);
    scratch.recover()?;
    let directory = Directory::tracked(scratch, Some(journal.clone()))?;
    let confined = Confined::open(&directory.0)?;
    let mut total = 0;
    let mut receipts = Vec::new();
    for input in inputs {
        check_owner()?;
        let bytes = parent.confined.read_bytes(&input.from, config.file_bytes.min(TOTAL_BYTES - total))?;
        let digest = format!("{:x}", Sha256::digest(&bytes));
        if input.sha256.as_deref() != Some(&digest) {
            bail!("inspection input digest does not match its receipt");
        }
        total += bytes.len();
        check_owner()?;
        confined.write(&input.to, &bytes)?;
        receipts.push(json!({"path":input.to,"bytes":bytes.len(),"sha256":digest}));
    }
    let workspace = Workspace { access: crate::config::Access::Hermetic, full_groups: Default::default(), max_commands: crate::task::MAX_EFFECTS,
        commands: Cell::new(parent.commands.get()), mutations: Cell::new(0),
        executor_socket: None, executor_stdio: false, confined, root: directory.0.clone(),
        file_limit: parent.file_limit, output_limit: parent.output_limit.min(65536),
        timeout_secs: parent.timeout_secs, allow_exec: true, read_only: false,
        cancelled: parent.cancelled,
        witness: None,
    };
    // Inspection inputs are named relative to the isolated workspace. Keep the
    // documented /artifact path working after Docker staging replaced binds.
    let argv = argv.into_iter().map(|part| part.replace("/artifact", "/workspace/artifact")).collect();
    let result = crate::docker_executor::execute_with_owner(&config.docker,image,&workspace,argv,
        seconds,workspace.output_limit,&journal,&mut |_,_| Ok(()),check_owner);
    parent.commands.set(workspace.commands.get());
    let mut result = result?;
    result["inspected_inputs"] = json!(receipts);
    result["published_outputs"] = json!([]);
    Ok(result)
}

impl Supervisor {
    pub fn run_scoped(&mut self, envelope: Value, scope: Value) -> Result<Value> {
        self.check_grant()?;
        if self.executable_path.starts_with(&self.root) {
            bail!("delegation requires the trusted executable outside the writable workspace");
        }
        let object = scope.as_object().context("scope must be an object")?;
        if object.keys().any(|k| k != "inputs" && k != "outputs") {
            bail!("unknown scope field");
        }
        let inputs = mappings(&scope, "inputs")?;
        let outputs = mappings(&scope, "outputs")?;
        if envelope["capabilities"]["exec"] == true && self.deployed_image.is_none() {
            bail!(
                "scoped local delegation requires a workspace-bound executor before exec can be enabled"
            );
        }
        if !outputs.is_empty() && self.workspace.read_only {
            bail!("artifact export exceeds parent write authority");
        }
        if self.config.parent_stdio || self.calls >= self.config.max_subagents {
            bail!("process delegation unavailable");
        }
        // Validate before allocating a workspace or copying data.
        let mut checked = self.config.clone();
        let task = crate::task::Task::parse(envelope.clone(), &mut checked)?;
        if task.write && self.workspace.read_only {
            bail!("delegated write exceeds parent authority");
        }
        if task.exec && (!task.write || self.workspace.read_only || !self.workspace.allow_exec) {
            bail!("scoped execution exceeds parent authority or requires write capability");
        }
        // Explicit root task envelopes can use ephemeral Storage. Create durable
        // scratch ownership only when they actually request scoped delegation.
        if self.services.scratch.is_none() {
            let journal = Rc::new(crate::scratch::Journal::open(&self.root)?);
            journal.recover()?;
            self.services.scratch = Some(journal);
        }
        let directory = Directory::tracked(self.services.scratch.clone().unwrap(), self.services.execution_journal.clone())?;
        let confined = Confined::open(&directory.0)?;
        let mut total = 0;
        for input in &inputs {
            self.check_grant()?;
            if self.cancelled.load(Ordering::Relaxed) {
                bail!("cancelled before scoped input copy");
            }
            let bytes = self
                .workspace
                .confined
                .read_bytes(&input.from, self.config.file_bytes.min(TOTAL_BYTES - total))?;
            if input
                .sha256
                .as_ref()
                .is_some_and(|expected| *expected != format!("{:x}", Sha256::digest(&bytes)))
            {
                bail!("input artifact digest does not match its receipt");
            }
            total += bytes.len();
            if self.cancelled.load(Ordering::Relaxed) {
                bail!("cancelled before scoped input copy");
            }
            confined.write(&input.to, &bytes)?;
        }
        let storage = Rc::new(Storage::ephemeral(&directory.0, "scoped", None)?);
        let workspace = Rc::new(Workspace { access: crate::config::Access::Hermetic, full_groups: Default::default(), max_commands: crate::task::MAX_EFFECTS,
            commands: Cell::new(self.workspace.commands.get()),
            mutations: Cell::new(0),
            executor_socket: None,
            executor_stdio: false,
            confined,
            root: directory.0.clone(),
            file_limit: self.workspace.file_limit,
            output_limit: self.workspace.output_limit,
            timeout_secs: self.workspace.timeout_secs,
            allow_exec: task.exec,
            read_only: self.workspace.read_only,
            cancelled: self.cancelled,
            witness: None,
        });
        let mut child = Supervisor {
            deployed_model: self.deployed_model.clone(),
            deployed_image: self.deployed_image.clone(),
            services: self.services.clone(),
            artifacts: self.artifacts.clone(),
            deployed_remote: self.deployed_remote.clone(),
            remote_files: Some((inputs.iter().map(|m| m.to.clone()).collect(), outputs.iter().map(|m| m.from.clone()).collect())),
            executable: self.executable.try_clone()?,
            executable_path: self.executable_path.clone(),
            root: directory.0.clone(),
            preset: self.preset.clone(),
            plugins: self.plugins.clone(),
            lua_dir: self.lua_dir.clone(),
            extensions: self.extensions.clone(),
            config: self.config.clone(),
            storage,
            provider: self.provider.clone(),
            workspace,
            cancelled: self.cancelled,
            owner_check: self.owner_check.clone(),
            calls: self.calls,
        };
        let result = child.run(envelope);
        self.calls = child.calls;
        self.workspace.commands.set(child.workspace.commands.get());
        let mut result = result?;
        result["workspace_scope"] = json!(if self.deployed_remote.is_some() { "declared_files_ssh_no_exec" } else if task.exec { "declared_files_docker_exec" } else { "declared_files_no_exec" });
        result["artifacts"] = json!([]);
        result["artifacts_complete"] = json!(false);
        if result["result"]["status"] != "completed" {
            result["artifact_error"] = json!("child did not complete; outputs not published");
            return Ok(result);
        }
        // Read every declared output before publishing any. Binary data stays out
        // of the model protocol. Receipts describe publication, not task quality.
        let gathered = (|| -> Result<Vec<(String, Vec<u8>)>> {
            let mut total = 0;
            let mut gathered = Vec::new();
            for output in outputs {
                self.check_grant()?;
                if self.cancelled.load(Ordering::Relaxed) {
                    bail!("cancelled before scoped output read");
                }
                let data = child.workspace.confined.read_bytes(
                    &output.from,
                    self.config.file_bytes.min(TOTAL_BYTES - total),
                )?;
                total += data.len();
                gathered.push((output.to, data));
            }
            Ok(gathered)
        })();
        let gathered = match gathered {
            Ok(files) => files,
            Err(_) => {
                result["artifact_error"] = json!(if self.cancelled.load(Ordering::Relaxed) {
                    "cancelled before artifact publication"
                } else {
                    "declared outputs unavailable or outside bounds"
                });
                return Ok(result);
            }
        };
        publish_outputs(&self.workspace, self.cancelled, &|| self.check_grant(), gathered, &mut result);
        Ok(result)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn stale_owner_refuses_artifact_inspection_before_executor_setup() {
        static NEVER_CANCELLED: AtomicBool = AtomicBool::new(false);
        let root = Directory::new().unwrap();
        let journal = Rc::new(crate::execution_journal::Journal::open_if_needed(&root.0, true)
            .unwrap().unwrap());
        let workspace = Workspace { access: crate::config::Access::Hermetic, full_groups: Default::default(), max_commands: crate::task::MAX_EFFECTS,
            commands: Cell::new(0), mutations: Cell::new(0),
            executor_socket: None, executor_stdio: false,
            confined: Confined::open(&root.0).unwrap(), root: root.0.clone(),
            file_limit: 65536, output_limit: 1024, timeout_secs: 10,
            allow_exec: true, read_only: false, cancelled: &NEVER_CANCELLED,
            witness: None,
        };
        let error = inspect_artifacts(&Config::default(), &workspace, journal.clone(),
            "unused", json!([]), Vec::new(), 1, &|| bail!("owner grant expired"))
            .unwrap_err();
        assert!(error.to_string().contains("owner grant expired"));
        assert_eq!(workspace.commands.get(), 0);
        assert!(journal.load().unwrap().is_none());
    }

    #[test]
    fn cancelled_scoped_publication_keeps_parent_files_unchanged() {
        static NEVER_CANCELLED: AtomicBool = AtomicBool::new(false);
        let root = Directory::new().unwrap();
        let workspace = Workspace { access: crate::config::Access::Hermetic, full_groups: Default::default(), max_commands: crate::task::MAX_EFFECTS,
            commands: Cell::new(0), mutations: Cell::new(0),
            executor_socket: None, executor_stdio: false,
            confined: Confined::open(&root.0).unwrap(), root: root.0.clone(),
            file_limit: 65536, output_limit: 1024, timeout_secs: 10,
            allow_exec: false, read_only: false, cancelled: &NEVER_CANCELLED,
            witness: None,
        };
        workspace.confined.write("output.txt", b"previous").unwrap();
        let cancelled = AtomicBool::new(true);
        let mut result = json!({"artifacts":[],"artifacts_complete":false});
        publish_outputs(&workspace, &cancelled, &|| Ok(()),
            vec![("output.txt".into(), b"replacement".to_vec())], &mut result);
        assert_eq!(workspace.confined.read("output.txt", 100).unwrap(), "previous");
        assert_eq!(workspace.mutations.get(), 0);
        assert_eq!(result["artifacts"], json!([]));
        assert_eq!(result["artifacts_complete"], false);
        assert!(result["artifact_error"].as_str().unwrap().contains("owner lost"));
        let mut result = json!({"artifacts":[],"artifacts_complete":false});
        publish_outputs(&workspace, &NEVER_CANCELLED,
            &|| bail!("lease revoked"),
            vec![("output.txt".into(), b"replacement".to_vec())], &mut result);
        assert_eq!(workspace.confined.read("output.txt", 100).unwrap(), "previous");
        assert_eq!(result["artifacts_complete"], false);
        assert!(result["artifact_error"].as_str().unwrap().contains("owner lost"));
    }

    #[test]
    fn pending_executor_retains_scoped_mount_until_recovery() {
        let root = Directory::new().unwrap();
        let scratch = Rc::new(crate::scratch::Journal::open(&root.0).unwrap());
        let executor = Rc::new(crate::execution_journal::Journal::open_if_needed(&root.0, true).unwrap().unwrap());
        let directory = Directory::tracked(scratch.clone(), Some(executor.clone())).unwrap();
        let path = directory.0.clone();
        std::fs::write(path.join("effect"), "unpublished").unwrap();
        let mut record = executor.begin("/usr/bin/true", "unix:///test/docker.sock", "test-daemon",
            "hrns-native-test", &"a".repeat(64), &path).unwrap();
        drop(directory);
        assert_eq!(std::fs::read_to_string(path.join("effect")).unwrap(), "unpublished");
        assert!(Directory::tracked(scratch.clone(), Some(executor.clone())).is_err());
        record["status"] = json!("removed");
        executor.save(&record).unwrap();
        scratch.recover().unwrap();
        assert!(!path.exists());
    }

    #[test]
    fn mappings_reject_escape_private_state_and_overlapping_targets() {
        for bad in [
            "",
            "/absolute",
            "../escape",
            "a/../b",
            ".hrns/key",
            "a/.hrns/key",
            "a//b",
            "a/./b",
        ] {
            assert!(mappings(&json!({"inputs":[{"from":bad,"to":"safe"}]}), "inputs").is_err());
            assert!(mappings(&json!({"outputs":[{"from":"safe","to":bad}]}), "outputs").is_err());
        }
        for dest in ["a", "a/b"] {
            assert!(
                mappings(
                    &json!({"inputs":[{"from":"x","to":"a"},{"from":"y","to":dest}]}),
                    "inputs"
                )
                .is_err()
            );
        }
        assert!(
            mappings(
                &json!({"inputs":vec![json!({"from":"x","to":"a"});17]}),
                "inputs"
            )
            .is_err()
        );
        assert!(mappings(&json!({"inputs":null}), "inputs").is_err());
    }
}
