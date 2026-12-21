//! Sequential self-delegation. Lua selects work, never an executable or authority.
use crate::{
    config::{Args, Config},
    error::{Context, Result},
    provider::Provider,
    storage::Storage,
    workspace::Workspace,
};
use serde_json::{Value, json};
use std::{
    cell::RefCell,
    collections::BTreeMap,
    fs::File,
    io::{Read, Write},
    os::{
        fd::{AsRawFd, FromRawFd},
        unix::process::CommandExt,
    },
    path::PathBuf,
    process::{Child, Command, Stdio},
    rc::Rc,
    sync::atomic::AtomicBool,
    time::{Duration, Instant},
};

const FRAME_LIMIT: usize = 1024 * 1024;

fn child_extension_selection(extensions: &[String]) -> String {
    let names: Vec<_> = extensions.iter().map(String::as_str)
        .filter(|name| !matches!(*name, "memory" | "skills" | "desktop_use"))
        .collect();
    if names.is_empty() { "none".into() } else { names.join(",") }
}

// Project parent-generated broker metadata rather than copying response JSON.
// A child may quote arbitrary tool output; only this parent-side receipt enters
// durable pipeline recovery, and it is an observation, never replay authority.
fn action_observation(value: &Value) -> Option<Value> {
    let hex = |key: &str, length: usize| value[key].as_str().filter(|s| s.len()==length
        && s.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)));
    let journal=hex("journal_id",32)?;
    let policy=hex("policy_fingerprint",64)?;
    let first=value["first_sequence"].as_u64().filter(|n|*n>0)?;
    let last=value["last_sequence"].as_u64().filter(|n|*n>=first)?;
    let outcome=value["last_outcome"].as_str().filter(|s|
        matches!(*s,"unknown"|"not_sent"|"http_response_received"))?;
    let first_id=format!("{journal}:{first}");
    let last_id=format!("{journal}:{last}");
    if value["kind"]!="native_action_observation_v1" || value["automatic_replay"]!=false
        || value["first_operation"]!=first_id || value["last_operation"]!=last_id {
        return None;
    }
    let status=if value["http_status"].is_null() {None}
        else {Some(value["http_status"].as_u64().filter(|n|(100..600).contains(n))?)};
    if outcome=="http_response_received" && status.is_none() {return None;}
    Some(json!({"kind":"native_action_observation_v1","journal_id":journal,
        "policy_fingerprint":policy,"first_sequence":first,"last_sequence":last,
        "first_operation":first_id,"last_operation":last_id,"last_outcome":outcome,
        "http_status":status,"automatic_replay":false}))
}

fn executor_receipt(surface: &str, value: &Value, ordinal: usize) -> Value {
    let browser_op=|op:&str| matches!(op,"navigate"|"wait"|"fill"|"click"|"snapshot"|"download");
    let failure_kind = value["browser_failure_kind"].as_str().filter(|kind| matches!(*kind,
        "none" | "unknown_action" | "origin_denied" | "unknown_action_secret" |
        "navigation_failed" | "selector_not_found" | "http_non_success" |
        "transport_outcome_unknown" | "other"));
    let broker_outcome=value["browser_broker_outcome"].as_str().filter(|outcome|
        matches!(*outcome,"unknown"|"http_response_received"));
    let completed_ops=if surface=="browser" {value["browser_completed_ops"].as_array()
        .filter(|ops|ops.len()<=32 && ops.iter().all(|op|op.as_str().is_some_and(browser_op)))
        .map(|ops|ops.iter().filter_map(Value::as_str).collect::<Vec<_>>())} else {None};
    let failed_op=if surface=="browser" {value["browser_failed_op"].as_str().filter(|op|browser_op(op))}
        else {None};
    json!({"ordinal":ordinal,"surface":surface,
        "action_receipt":if matches!(surface,"broker"|"browser") {action_observation(&value["action_receipt"])} else {None},
        "exit_code":value["exit_code"].as_i64(),
        "timed_out":value["timed_out"].as_bool(),
        "cleanup_confirmed":value["cleanup_confirmed"].as_bool(),
        "network":if surface=="command" {value["network"].as_str()} else {None},
        "preflight_no_effect":value["preflight_no_effect"].as_bool(),
        "outcome_unknown":value["outcome_unknown"].as_bool(),
        "truncated":value["truncated"].as_bool(),
        "browser_failure_kind":if surface=="browser" {failure_kind} else {None},
        "browser_broker_outcome":if surface=="browser" {broker_outcome} else {None},
        "browser_completed_ops":completed_ops,
        "browser_failed_op":failed_op,
        "browser_selector_preflight_no_effect":if surface=="browser"
            && failure_kind==Some("selector_not_found")
            && failed_op.is_some_and(|op|matches!(op,"wait"|"fill"|"click"|"download")) {
            value["browser_selector_preflight_no_effect"].as_bool().filter(|value|*value)
        } else {None},
        "browser_stopped_at":if surface=="browser" {value["browser_stopped_at"].as_u64().filter(|n|*n<=32)} else {None},
        "browser_http_status":if surface=="browser" &&
            (failure_kind==Some("http_non_success") || broker_outcome==Some("http_response_received")) {
            value["browser_http_status"].as_u64().filter(|status|(100..600).contains(status))
        } else {None},
        "browser_publication":if surface=="browser" && failure_kind==Some("http_non_success")
            && value["browser_publication"]=="none" {Some("none")}
            else if surface=="browser" && broker_outcome.is_some()
                && value["browser_publication"]=="unverified" {Some("unverified")}
            else {None}})
}

#[cfg(feature = "full")]
#[path = "scoped.rs"]
pub(crate) mod scoped;
#[cfg(feature = "full")]
#[path = "deployment.rs"]
mod deployment;
#[cfg(feature = "full")]
#[path = "ssh_deployment.rs"]
pub(crate) mod ssh_deployment;

#[cfg(feature = "full")]
#[derive(Clone)]
pub struct ParentServices {
    pub scratch: Option<Rc<crate::scratch::Journal>>,
    pub execution_journal: Option<Rc<crate::execution_journal::Journal>>,
    pub ssh_journal: Option<Rc<crate::ssh_journal::Journal>>,
    pub secret_broker: Option<Rc<RefCell<crate::secret_broker::Broker>>>,
}

pub struct Supervisor {
    executable: File,
    executable_path: PathBuf,
    root: PathBuf,
    preset: String,
    plugins: Vec<PathBuf>,
    lua_dir: Option<PathBuf>,
    extensions: Option<Vec<String>>,
    config: Config,
    storage: Rc<Storage>,
    provider: Rc<RefCell<Provider>>,
    workspace: Rc<Workspace>,
    cancelled: &'static AtomicBool,
    #[cfg(feature = "full")]
    owner_check: Option<Rc<dyn Fn() -> Result<()>>>,
    calls: usize,
    #[cfg(feature = "full")]
    deployed_model: Option<String>,
    #[cfg(feature = "full")]
    deployed_image: Option<String>,
    #[cfg(feature = "full")]
    services: ParentServices,
    #[cfg(feature = "full")]
    artifacts: Option<Rc<RefCell<crate::parent_artifact_reader::Reader>>>,
    #[cfg(feature = "full")]
    deployed_remote: Option<Value>,
    #[cfg(feature = "full")]
    remote_files: Option<(Vec<String>, Vec<String>)>,
}

impl Supervisor {
    #[cfg(feature = "full")]
    pub(crate) fn set_owner_check(&mut self, check: Rc<dyn Fn() -> Result<()>>) {
        self.owner_check = Some(check);
    }

    #[cfg(feature = "full")]
    fn check_owner(&self, deadline: Instant) -> Result<()> {
        crate::unix_transport::check(self.cancelled, deadline)?;
        self.check_grant()
    }

    fn check_grant(&self) -> Result<()> {
        #[cfg(feature = "full")]
        if let Some(check) = &self.owner_check { check()?; }
        Ok(())
    }

    pub fn new(
        args: &Args,
        config: Config,
        storage: Rc<Storage>,
        provider: Rc<RefCell<Provider>>,
        workspace: Rc<Workspace>,
        cancelled: &'static AtomicBool,
        #[cfg(feature = "full")]
        services: ParentServices,
    ) -> Result<Self> {
        let executable_path = std::env::current_exe()?.canonicalize()?;
        let executable = File::open(&executable_path)?;
        #[cfg(feature = "full")]
        let artifacts = if config.parent_artifacts.is_null() { None } else {
            let directory = config.parent_artifacts["directory"].as_str().context("artifact directory missing")?;
            if PathBuf::from(directory).canonicalize()?.starts_with(&workspace.root) {
                bail!("parent artifacts must be outside the workspace");
            }
            Some(Rc::new(RefCell::new(crate::parent_artifact_reader::Reader::new(&config.parent_artifacts)?)))
        };
        Ok(Self {
            executable,
            executable_path,
            root: workspace.root.clone(),
            preset: args.preset.clone(),
            plugins: args
                .plugin
                .iter()
                .map(|p| p.canonicalize())
                .collect::<std::io::Result<_>>()?,
            lua_dir: args
                .lua_dir
                .as_ref()
                .map(|p| p.canonicalize())
                .transpose()?,
            extensions: args.extensions.clone(),
            config,
            storage,
            provider,
            workspace,
            cancelled,
            #[cfg(feature = "full")]
            owner_check: None,
            calls: 0,
            #[cfg(feature = "full")]
            deployed_model: None,
            #[cfg(feature = "full")]
            deployed_image: None,
            #[cfg(feature = "full")]
            services,
            #[cfg(feature = "full")]
            artifacts,
            #[cfg(feature = "full")]
            deployed_remote: None,
            #[cfg(feature = "full")]
            remote_files: None,
        })
    }

    pub fn run(&mut self, envelope: Value) -> Result<Value> {
        self.check_grant()?;
        if self.config.parent_stdio {
            bail!("nested process delegation is disabled");
        }
        if self.calls >= self.config.max_subagents {
            bail!("process delegation budget exhausted");
        }
        if self.executable_path.starts_with(&self.root) {
            bail!("delegation requires the trusted executable outside the writable workspace");
        }
        let before = self.provider.borrow().usage();
        let budget = self.provider.borrow().budget_status();
        let remaining_requests = budget["requests_remaining"].as_u64().unwrap() as usize;
        let remaining_tokens = budget["token_threshold_remaining"].as_u64().unwrap() as usize;
        if remaining_requests == 0 || remaining_tokens == 0 {
            bail!("shared model budget exhausted");
        }
        let task_bytes = serde_json::to_vec(&envelope)?;
        if task_bytes.len() > 32768 {
            bail!("delegated task exceeds 32768 bytes");
        }
        let mut child_config = self.config.clone();
        #[cfg(feature = "full")]
        child_config.clear_desktop_authority();
        child_config.max_requests = child_config.max_requests.min(remaining_requests);
        child_config.max_total_tokens = child_config.max_total_tokens.min(remaining_tokens);
        child_config.max_turns = child_config.max_turns.min(child_config.subagent_turns);
        child_config.max_subagents = 0;
        let task = crate::task::Task::parse(envelope, &mut child_config)?;
        if task.exec && !task.write {
            bail!(
                "delegated execution requires write capability because commands can modify files"
            );
        }
        if task.write && self.workspace.read_only {
            bail!("delegated write exceeds parent authority");
        }
        if task.exec && (self.workspace.read_only || !self.workspace.allow_exec) {
            bail!("delegated execution exceeds parent authority");
        }
        #[cfg(feature = "full")]
        let native_executor = self.deployed_image.is_some();
        #[cfg(not(feature = "full"))]
        let native_executor = false;
        if task.exec && !native_executor && !self.workspace.executor_stdio && self.workspace.executor_socket.is_none() {
            bail!("delegated execution requires an isolated executor with cleanup confirmation");
        }
        let mut config_json = child_config.to_json();
        // Routing, credentials and provider options stay in the parent. Only
        // numeric resource settings and the executor transport reach the child.
        config_json["executor_stdio"] = json!(task.exec);
        #[cfg(feature = "full")]
        if self.artifacts.is_some() {
            config_json["artifact_stdio"] = json!(true);
        }
        // Elastic ceilings are routing authority; they stay with the parent.
        config_json.as_object_mut().context("child config must be an object")?.remove("elastic");
        config_json.as_object_mut().unwrap().remove("docker");
        let config_bytes = serde_json::to_vec(&config_json)?;
        if config_bytes.len() > 32768 {
            bail!("delegated config exceeds pipe envelope");
        }
        #[cfg(feature = "full")]
        if let Some(remote) = self.deployed_remote.clone() {
            return self.run_ssh(remote, &task, &child_config, task_bytes, config_bytes, before);
        }
        let (task_read, task_write) = pipe()?;
        let (config_read, config_write) = pipe()?;
        let lock = self.storage.workspace_lock_copy()?;
        let descriptors = [
            task_read.as_raw_fd(),
            config_read.as_raw_fd(),
            lock.as_raw_fd(),
        ];
        // Linux resolves the open executable; CLOEXEC closes the fd after load.
        // Other Unix hosts use the operator-owned path outside the workspace
        // after an inode check; unrelated operator replacement is not excluded.
        #[cfg(target_os = "linux")]
        let executable = format!("/proc/self/fd/{}", self.executable.as_raw_fd());
        #[cfg(not(target_os = "linux"))]
        let executable = {
            use std::os::unix::fs::MetadataExt;
            let pinned = self.executable.metadata()?;
            let current = self.executable_path.metadata()?;
            if pinned.dev() != current.dev() || pinned.ino() != current.ino() {
                bail!("trusted executable changed since startup");
            }
            self.executable_path.to_string_lossy().into_owned()
        };
        let mut command = crate::spawn::agent_executable(executable,self.workspace.access,
            crate::config::Access::Hermetic)?;
        command
            .arg("-p")
            .arg("--root")
            .arg(&self.root)
            .arg("--preset")
            .arg(&self.preset)
            .args([
                "--parent-stdio",
                "--task-fd",
                &descriptors[0].to_string(),
                "--config-fd",
                &descriptors[1].to_string(),
                "--workspace-lock-fd",
                &descriptors[2].to_string(),
            ])
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::null())
            .env_clear()
            .env(crate::spawn::LAUNCHED,"1")
            .process_group(0);
        if !task.write {
            command.arg("--read-only");
        }
        if task.exec {
            command.arg("--allow-exec");
        }
        if let Some(dir) = &self.lua_dir {
            command.arg("--lua-dir").arg(dir);
        }
        for plugin in &self.plugins {
            command.arg("--plugin").arg(plugin);
        }
        if let Some(extensions) = &self.extensions {
            command.arg("--extensions").arg(child_extension_selection(extensions));
        }
        unsafe {
            command.pre_exec(move || {
                for fd in descriptors {
                    if libc::fcntl(fd, libc::F_SETFD, 0) < 0 {
                        return Err(std::io::Error::last_os_error());
                    }
                }
                Ok(())
            });
        }
        self.calls += 1;
        let child = Guard(command.spawn().context("starting delegated hrns")?, false);
        drop((task_read, config_read, lock));
        let deadline = Instant::now()
            + Duration::from_secs(
                self.config
                    .http_timeout_secs
                    .saturating_mul(child_config.max_requests as u64 + 1)
                    .saturating_add(self.config.command_timeout_secs.saturating_mul(128))
                    .min(3600),
            );
        self.communicate(
            child, vec![(task_write, task_bytes, 0), (config_write, config_bytes, 0)],
            &task, &child_config, before, deadline,
        )
    }

    // Local and SSH children must share request budgets, terminal validation and
    // parent-selected routing. Transport setup supplies only the process/pipes.
    fn communicate(
        &mut self,
        mut child: Guard,
        mut startup: Vec<(File, Vec<u8>, usize)>,
        task: &crate::task::Task,
        child_config: &Config,
        before: Value,
        deadline: Instant,
    ) -> Result<Value> {
        let mut input = child.0.stdin.take().context("child input pipe missing")?;
        let mut output = child.0.stdout.take().context("child output pipe missing")?;
        nonblocking(input.as_raw_fd())?;
        nonblocking(output.as_raw_fd())?;
        let mut incoming = Vec::new();
        let mut outgoing = Vec::new();
        let mut sent = 0;
        let mut terminal = None;
        let mut requests = 0;
        let mut executions = 0;
        let mut executor_receipts = Vec::new();
        let mut tokens = 0_u64;
        let mut estimated = false;
        let mut accounted = 0;
        let mut proposed_tool_calls = BTreeMap::<String, u64>::new();
        let mut tool_call_observation_complete = true;
        let mut eof = false;
        let mut last_grant_check = Instant::now() - Duration::from_millis(100);
        loop {
            crate::unix_transport::check(self.cancelled, deadline)?;
            if last_grant_check.elapsed() >= Duration::from_millis(100) {
                self.check_grant()?;
                last_grant_check = Instant::now();
            }
            for (writer, bytes, offset) in &mut startup {
                write_some(writer, bytes, offset)?;
            }
            startup.retain(|(_, bytes, offset)| *offset < bytes.len()); // close completed writers: EOF
            if sent < outgoing.len() {
                self.check_grant()?;
                write_some(&mut input, &outgoing, &mut sent)?;
            }
            if sent == outgoing.len() {
                outgoing.clear();
                sent = 0;
            }
            let mut chunk = [0_u8; 4096];
            match output.read(&mut chunk) {
                Ok(0) => eof = true,
                Ok(n) => incoming.extend_from_slice(&chunk[..n]),
                Err(e)
                    if matches!(
                        e.kind(),
                        std::io::ErrorKind::WouldBlock | std::io::ErrorKind::Interrupted
                    ) => {}
                Err(e) => return Err(e.into()),
            }
            if incoming.len() > FRAME_LIMIT {
                bail!("delegated output exceeds frame bound; effects may be unknown");
            }
            while let Some(end) = incoming.iter().position(|b| *b == b'\n') {
                self.check_grant()?;
                if terminal.is_some() || !outgoing.is_empty() {
                    bail!("unexpected delegated protocol sequence");
                }
                let frame: Value = crate::json_bounds::parse(&incoming[..end])?;
                let seq = frame["seq"].clone();
                incoming.drain(..=end);
                let response = match frame["type"].as_str() {
                    Some("task_result") => {
                        terminal = Some(frame);
                        None
                    }
                    Some("model_request") => {
                        strict_request(&frame)?;
                        if requests >= child_config.max_requests {
                            bail!("child exceeded model request allowance");
                        }
                        requests += 1;
                        let previous = self.provider.borrow().usage()["tokens"].as_u64().unwrap();
                        #[allow(unused_mut)]
                        let mut request = frame["request"].clone();
                        #[cfg(feature = "full")]
                        if let Some(model) = &self.deployed_model {
                            // Parent-selected routing overrides child request options;
                            // the same Provider retains all shared budget accounting.
                            request["options"] = json!({"model":model});
                        }
                        let result = self
                            .provider
                            .borrow_mut()
                            .complete(request);
                        let response = match result {
                            Ok(value) if value.get("message").is_some() => {
                                accounted += 1;
                                // Parent-observed model proposals, not child-reported
                                // executions or proof of side effects. Retain no arguments.
                                if let Some(calls) = value["message"].get("tool_calls") {
                                    if let Some(calls) = calls.as_array() {
                                        for call in calls {
                                            if let Some(name) = call["function"]["name"].as_str()
                                                && !name.is_empty() && name.len() <= 128
                                                && (proposed_tool_calls.contains_key(name) || proposed_tool_calls.len() < 64)
                                            {
                                                *proposed_tool_calls.entry(name.to_owned()).or_default() += 1;
                                            } else {
                                                tool_call_observation_complete = false;
                                            }
                                        }
                                    } else if !calls.is_null() {
                                        tool_call_observation_complete = false;
                                    }
                                }
                                let used = self.provider.borrow().usage()["tokens"]
                                    .as_u64()
                                    .unwrap()
                                    .saturating_sub(previous);
                                tokens = tokens.saturating_add(used);
                                estimated |= value["estimated_usage"] == true;
                                json!({"choices":[{"message":value["message"],"finish_reason":value["finish_reason"]}],
                                    "usage":{"total_tokens":used},"_hrns_estimated_usage":value["estimated_usage"]})
                            }
                            _ => {
                                json!({"error":"parent_inference_failed_or_budget_exhausted; not retried"})
                            }
                        };
                        Some(json!({"type":"model_response","response":response}))
                    }
                    Some("executor_request") => {
                        strict_request(&frame)?;
                        if !task.exec || executions >= crate::task::MAX_EFFECTS {
                            bail!("child exceeded execution authority or allowance");
                        }
                        executions += 1;
                        let request = &frame["request"];
                        if request.as_object().is_none_or(|o| o.len() != 3) {
                            bail!("invalid delegated executor frame");
                        }
                        let argv: Vec<String> = serde_json::from_value(request["argv"].clone())?;
                        let surface = match argv.first().map(String::as_str) {
                            Some("hrns-browser") => "browser",
                            Some("hrns-broker") => "broker",
                            _ => "command",
                        };
                        let timeout = request["timeout_secs"]
                            .as_u64()
                            .context("invalid child timeout")?;
                        let limit = request["output_limit"]
                            .as_u64()
                            .context("invalid child output limit")?;
                        if timeout == 0
                            || timeout > child_config.command_timeout_secs
                            || limit
                                != (child_config.file_bytes.min(1024 * 1024) / 2).min(65536) as u64
                        {
                            bail!("delegated executor limits exceed inherited configuration");
                        }
                        #[cfg(feature = "full")]
                        let check_owner = || self.check_owner(deadline);
                        #[cfg(feature = "full")]
                        let value = if let Some(broker) = &self.services.secret_broker
                            && argv.first().is_some_and(|s| s == "hrns-browser") {
                            broker.borrow_mut().with_delegation(task, |broker| crate::browser::execute(&self.config.docker,&self.workspace,broker,
                                self.services.execution_journal.as_deref().context("browser executor journal missing")?,&argv,
                                crate::browser::RunControl{timeout,output_limit:limit as usize,check_owner:&check_owner}))?
                        } else if let Some(broker) = &self.services.secret_broker
                            && argv.first().is_some_and(|s| s == "hrns-broker") {
                            broker.borrow_mut().execute_delegated(&self.workspace, &argv, timeout, limit as usize,&check_owner,task)?
                        } else if let Some(image) = &self.deployed_image {
                            crate::docker_executor::execute_with_owner(&self.config.docker, image, &self.workspace,
                                argv, timeout, limit as usize, self.services.execution_journal.as_deref().context("native executor journal missing")?,
                                &mut |_,_| Ok(()), &check_owner)?
                        } else { self.workspace.exec(argv, Some(timeout))? };
                        #[cfg(not(feature = "full"))]
                        let value = self.workspace.exec(argv, Some(timeout))?;
                        executor_receipts.push(executor_receipt(surface, &value, executions));
                        Some(json!({"type":"executor_response","response":value}))
                    }
                    Some("artifact_request") => {
                        strict_request(&frame)?;
                        #[cfg(feature = "full")]
                        let page = self.artifacts.as_ref()
                            .map(|reader| reader.borrow_mut().reply(&frame["request"]))
                            .unwrap_or_else(|| json!({"error":"artifact_unavailable"}));
                        #[cfg(not(feature = "full"))]
                        let page = json!({"error":"artifact_unavailable"});
                        Some(json!({"type":"artifact_response","response":page}))
                    }
                    _ => {
                        bail!("unsupported delegated frame; effects may be unknown");
                    }
                };
                if let Some(mut response) = response {
                    if seq.is_u64() {
                        response["seq"] = seq;
                    }
                    outgoing = serde_json::to_vec(&response)?;
                    if outgoing.len() > FRAME_LIMIT {
                        bail!("delegated reply exceeds bound");
                    }
                    outgoing.push(b'\n');
                }
            }
            if eof {
                if !incoming.is_empty() {
                    bail!("truncated delegated frame");
                }
                if let Some(status) = child.0.try_wait()? {
                    child.1 = true;
                    let result = terminal.context(
                        "delegated hrns returned no task result; effects may be unknown",
                    )?;
                    validate_result(
                        &result,
                        task,
                        &Receipt {
                            requests,
                            accounted,
                            tokens,
                            estimated,
                            token_threshold: child_config.max_total_tokens as u64,
                        },
                        status.code(),
                    )?;
                    let after = self.provider.borrow().usage();
                    let first = before["requests"].as_u64().unwrap_or(0) as usize;
                    let last = after["requests"].as_u64().unwrap_or(0) as usize;
                    let (requested_models, requested_models_complete) =
                        self.provider.borrow().requested_model_routes(first, last);
                    return Ok(
                        json!({"result":result,"cleanup_confirmed":true,"exit_code":status.code(),
                        "executor_receipts":executor_receipts,
                        "model_receipt":{"requests":after["requests"].as_u64().unwrap().saturating_sub(before["requests"].as_u64().unwrap()),
                            "tokens":after["tokens"].as_u64().unwrap().saturating_sub(before["tokens"].as_u64().unwrap()),
                            "unaccounted_requests":after["unaccounted_requests"].as_u64().unwrap().saturating_sub(before["unaccounted_requests"].as_u64().unwrap()),
                            "estimated":estimated,
                            "requested_models":requested_models,
                            "requested_models_complete":requested_models_complete,
                            "proposed_tool_calls":{"counts":proposed_tool_calls,"complete":tool_call_observation_complete},
                            "scope":"shared_parent_provider"}}),
                    );
                }
            }
            std::thread::sleep(Duration::from_millis(5));
        }
    }
}

fn strict_request(frame: &Value) -> Result<()> {
    let keys = frame.as_object().map_or(0, |o| o.len());
    let sequenced = keys == 3 && frame["seq"].is_u64();
    if !(keys == 2 || sequenced) || !frame["request"].is_object() {
        bail!("invalid delegated request envelope");
    }
    Ok(())
}

struct Receipt {
    requests: usize,
    accounted: usize,
    tokens: u64,
    estimated: bool,
    token_threshold: u64,
}

fn validate_result(
    result: &Value,
    task: &crate::task::Task,
    receipt: &Receipt,
    exit: Option<i32>,
) -> Result<()> {
    if result["type"] != "task_result"
        || result["version"] != 1
        || result["id"] != task.id
        || result["invocation_id"] != task.invocation_id
        || result["acceptance"] != "not_independently_evaluated"
        || result.as_object().is_none_or(|o| o.len() != 12)
    {
        bail!("invalid delegated result identity or schema");
    }
    let effects = result["effects"]
        .as_array()
        .context("missing delegated effects")?;
    if effects.len() > crate::task::MAX_EFFECTS || serde_json::to_vec(effects)?.len() > 32768 {
        bail!("delegated effects exceed bounds");
    }
    crate::task::validate_outcome(
        &json!({"status":result["status"],"reason_code":result["reason_code"],
        "summary":result["summary"],"handoff":result["handoff"],"changed_paths":result["claimed_changed_paths"]}),
        effects,
    )?;
    let failure = result["status"] == "failed" || result["status"] == "cancelled";
    let usage = &result["usage"];
    if serde_json::to_vec(result)?.len() > 128 * 1024
        || exit != Some(if failure { 1 } else { 0 })
        || usage.as_object().is_none_or(|o| o.len() != 9 + usize::from(usage["telemetry"].is_object()))
        // Overflow saturates and always marks the total estimated.
        || !usage["cumulative_token_overflow"].is_boolean()
        || (usage["cumulative_token_overflow"] == true && usage["estimated"] != true)
        || usage["requests"] != receipt.requests
        || usage["tokens"] != receipt.tokens
        || usage["estimated"] != receipt.estimated
        || usage["unaccounted_requests"] != receipt.requests.saturating_sub(receipt.accounted)
        || usage["usage_complete"] != (receipt.requests == receipt.accounted)
        || usage["scope"] != "worker_process"
        || usage["token_limit_semantics"] != "pre_request_threshold"
        || usage["terminal_token_overshoot"]
            != receipt.tokens.saturating_sub(receipt.token_threshold)
    {
        bail!("delegated result contradicts exit or parent model receipt");
    }
    Ok(())
}

pub(crate) fn nonblocking(fd: i32) -> Result<()> {
    let flags = unsafe { libc::fcntl(fd, libc::F_GETFL) };
    if flags < 0 || unsafe { libc::fcntl(fd, libc::F_SETFL, flags | libc::O_NONBLOCK) } < 0 {
        return Err(std::io::Error::last_os_error().into());
    }
    Ok(())
}

fn pipe() -> Result<(File, File)> {
    let mut fds = [-1; 2];
    if unsafe { libc::pipe(fds.as_mut_ptr()) } < 0 {
        return Err(std::io::Error::last_os_error().into());
    }
    let files = unsafe { (File::from_raw_fd(fds[0]), File::from_raw_fd(fds[1])) };
    for fd in fds {
        if unsafe { libc::fcntl(fd, libc::F_SETFD, libc::FD_CLOEXEC) } < 0 {
            return Err(std::io::Error::last_os_error().into());
        }
    }
    nonblocking(files.1.as_raw_fd())?;
    Ok(files)
}

fn write_some(writer: &mut impl Write, bytes: &[u8], offset: &mut usize) -> Result<()> {
    if *offset == bytes.len() {
        return Ok(());
    }
    match writer.write(&bytes[*offset..]) {
        Ok(0) => bail!("delegated pipe disconnected; effects may be unknown"),
        Ok(n) => *offset += n,
        Err(e)
            if matches!(
                e.kind(),
                std::io::ErrorKind::WouldBlock | std::io::ErrorKind::Interrupted
            ) => {}
        Err(e) => return Err(e.into()),
    }
    Ok(())
}

pub(crate) struct Guard(pub(crate) Child, pub(crate) bool);
impl Drop for Guard {
    fn drop(&mut self) {
        if self.1 {
            return;
        }
        // Every delegated worker is a group leader; also run on protocol errors.
        unsafe {
            libc::kill(-(self.0.id() as i32), libc::SIGKILL);
        }
        let _ = self.0.wait();
    }
}

#[cfg(test)]
mod receipt_tests {
    use super::*;

    #[test]
    fn delegated_tasks_omit_parent_extensions() {
        assert_eq!(child_extension_selection(&["desktop_use".to_owned()]), "none");
        assert_eq!(
            child_extension_selection(&["memory", "workflow", "skills", "compaction"].map(str::to_owned)),
            "workflow,compaction",
        );
        assert_eq!(child_extension_selection(&["skills", "memory"].map(str::to_owned)), "none");
    }

    #[cfg(feature = "full")]
    #[test]
    fn lost_owner_grant_prevents_delegated_worker_start() {
        use std::cell::Cell;
        static CANCELLED: AtomicBool = AtomicBool::new(false);
        let directory = scoped::Directory::new().unwrap();
        let args = Args::parse_from(["--preset", "full", "-p", "test"].map(str::to_owned).into_iter())
            .unwrap().unwrap();
        let config = Config::default();
        let storage = Rc::new(Storage::ephemeral(&directory.0, "test", None).unwrap());
        let provider = Rc::new(RefCell::new(Provider::new(config.clone(), None, &directory.0).unwrap()));
        let workspace = Rc::new(Workspace { access: crate::config::Access::Hermetic, full_groups: Default::default(), max_commands: crate::task::MAX_EFFECTS,
            commands: Cell::new(0), mutations: Cell::new(0), executor_socket: None,
            executor_stdio: false, confined: crate::confined::Confined::open(&directory.0).unwrap(),
            root: directory.0.clone(), file_limit: 65536, output_limit: 1024,
            timeout_secs: 10, allow_exec: false, read_only: false, cancelled: &CANCELLED,
            witness: None,
        });
        let mut supervisor = Supervisor::new(&args, config, storage, provider.clone(), workspace,
            &CANCELLED, ParentServices { scratch: None, execution_journal: None,
                ssh_journal: None, secret_broker: None }).unwrap();
        supervisor.set_owner_check(Rc::new(|| bail!("owner grant revoked")));
        let error = supervisor.run(json!({})).unwrap_err();
        assert!(error.to_string().contains("owner grant revoked"));
        assert_eq!(supervisor.calls, 0);
        assert_eq!(provider.borrow().usage()["requests"], 0);
    }

    #[test]
    fn broker_operation_references_survive_delegation_without_response_payloads() {
        let journal="a".repeat(32);
        let receipt=json!({"kind":"native_action_observation_v1","journal_id":journal,
            "policy_fingerprint":"b".repeat(64),"first_sequence":2,"last_sequence":4,
            "first_operation":format!("{journal}:2"),"last_operation":format!("{journal}:4"),
            "last_outcome":"unknown","http_status":null,"automatic_replay":false,
            "response_body":"secret-canary"});
        let value=json!({"action_receipt":receipt,"stdout":"secret-canary","exit_code":2});
        let projected=executor_receipt("broker",&value,1);
        assert_eq!(projected["action_receipt"]["last_operation"],format!("{journal}:4"));
        assert_eq!(projected["action_receipt"]["last_outcome"],"unknown");
        assert!(!projected.to_string().contains("canary"));
        assert!(executor_receipt("command",&value,1)["action_receipt"].is_null());
        assert_eq!(executor_receipt("browser",&value,1)["action_receipt"],projected["action_receipt"]);
        for (key,bad) in [("last_operation",json!("foreign:4")),("first_sequence",json!(0)),
            ("last_sequence",json!(1)),("automatic_replay",json!(true)),
            ("policy_fingerprint",json!("secret-canary")),("http_status",json!(999)),
            ("last_outcome",json!("observed_applied"))] {
            let mut changed=value.clone();changed["action_receipt"][key]=bad;
            assert!(executor_receipt("broker",&changed,1)["action_receipt"].is_null(),"{key}");
        }
        let mut response=value;
        response["action_receipt"]["last_outcome"]=json!("http_response_received");
        assert!(executor_receipt("broker",&response,1)["action_receipt"].is_null());
        response["action_receipt"]["http_status"]=json!(503);
        assert_eq!(executor_receipt("broker",&response,1)["action_receipt"]["http_status"],503);
    }

    #[test]
    fn executor_receipt_keeps_only_parent_observed_metadata() {
        let value=json!({"exit_code":2,"timed_out":false,"cleanup_confirmed":true,
            "browser_failure_kind":"unknown_action","browser_stopped_at":0,
            "stdout":"private-page-canary","stderr":"credential-canary",
            "truncated":false,"outcome_unknown":true});
        let receipt=executor_receipt("browser",&value,1);
        assert_eq!(receipt["surface"],"browser");
        assert_eq!(receipt["browser_failure_kind"],"unknown_action");
        assert_eq!(receipt["browser_stopped_at"],0);
        assert_eq!(receipt["cleanup_confirmed"],true);
        assert!(!receipt.to_string().contains("canary"));
        let missing=executor_receipt("browser",&json!({"browser_failure_kind":"selector_not_found","browser_stopped_at":4}),2);
        assert_eq!(missing["browser_failure_kind"],"selector_not_found");
        assert_eq!(missing["browser_stopped_at"],4);
        let selector=executor_receipt("browser",&json!({"browser_failure_kind":"selector_not_found",
            "browser_completed_ops":["navigate","fill","click"],"browser_failed_op":"fill",
            "browser_selector_preflight_no_effect":true,"stdout":"private-page-canary"}),2);
        assert_eq!(selector["browser_completed_ops"],json!(["navigate","fill","click"]));
        assert_eq!(selector["browser_failed_op"],"fill");
        assert_eq!(selector["browser_selector_preflight_no_effect"],true);
        assert!(!selector.to_string().contains("canary"));
        let forged=executor_receipt("browser",&json!({"browser_failure_kind":"selector_not_found",
            "browser_completed_ops":["private-page-canary"],"browser_failed_op":"private-page-canary",
            "browser_selector_preflight_no_effect":true}),2);
        assert!(forged["browser_completed_ops"].is_null());
        assert!(forged["browser_failed_op"].is_null());
        assert!(forged["browser_selector_preflight_no_effect"].is_null());
        let invalid=executor_receipt("command",&json!({"browser_failure_kind":"private-page-canary"}),2);
        assert!(invalid["browser_failure_kind"].is_null());
        let redirect=executor_receipt("browser",&json!({"browser_failure_kind":"http_non_success",
            "browser_stopped_at":10,"browser_http_status":302,"browser_publication":"none",
            "stdout":"secret-canary"}),3);
        assert_eq!(redirect["browser_http_status"],302);
        assert_eq!(redirect["browser_publication"],"none");
        assert!(!redirect.to_string().contains("canary"));
        let unknown=executor_receipt("browser",&json!({"browser_failure_kind":"transport_outcome_unknown",
            "browser_broker_outcome":"unknown","browser_publication":"unverified",
            "browser_http_status":200,"stderr":"secret-canary"}),4);
        assert_eq!(unknown["browser_failure_kind"],"transport_outcome_unknown");
        assert_eq!(unknown["browser_broker_outcome"],"unknown");
        assert_eq!(unknown["browser_publication"],"unverified");
        assert!(unknown["browser_http_status"].is_null());
        assert!(!unknown.to_string().contains("canary"));
        let received=executor_receipt("browser",&json!({"browser_failure_kind":"other",
            "browser_broker_outcome":"http_response_received","browser_http_status":200,
            "browser_publication":"unverified"}),5);
        assert_eq!(received["browser_http_status"],200);
        assert_eq!(received["browser_publication"],"unverified");
    }
}
