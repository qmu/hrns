//! The on-disk queue, its command-line interface and the Web/TUI handle.
use super::*;

pub(super) struct Queue {
    pub(super) dir: Confined,
    pub(super) root: PathBuf,
}
#[derive(Clone, Copy)]
pub(super) enum PromptOrigin {
    User,
    Agent,
    Policy,
}

impl PromptOrigin {
    fn name(self) -> &'static str {
        match self {
            Self::User => "user",
            Self::Agent => "agent",
            Self::Policy => "policy",
        }
    }
}

impl Queue {
    pub(super) fn open(path: &Path) -> Result<Self> {
        if !path.exists() {
            fs::DirBuilder::new().mode(0o700).create(path)?;
        }
        let root=path.canonicalize()?;
        Ok(Self {dir:Confined::private_state(&root)?,root})
    }
    pub(super) fn lock(&self, name: &str) -> Result<File> {
        Ok(self.dir.private_file(name, libc::O_RDWR | libc::O_CREAT)?)
    }
    pub(super) fn write_lock(&self) -> Result<File> {
        let lock = self.lock("queue.lock")?;
        let deadline = Instant::now() + QUEUE_WRITE_WAIT;
        loop {
            match lock.try_lock() {
                Ok(()) => return Ok(lock),
                Err(std::fs::TryLockError::WouldBlock) if Instant::now() < deadline =>
                    std::thread::sleep(Duration::from_millis(10)),
                Err(std::fs::TryLockError::WouldBlock) => bail!("queue is busy; retry"),
                Err(std::fs::TryLockError::Error(error)) => return Err(error.into()),
            }
        }
    }
    pub(super) fn owner_active(&self) -> Result<bool> {
        let lock = self.lock("daemon.lock")?;
        Ok(match lock.try_lock() {
            Ok(()) => false,
            Err(std::fs::TryLockError::WouldBlock) => self.lease_active(&self.load()?)?,
            Err(std::fs::TryLockError::Error(error)) => return Err(error.into()),
        })
    }
    pub(super) fn lease_active(&self, state:&Value) -> Result<bool> {
        match (state["workspace_id"].as_str(),state["owner_generation"].as_u64()) {
            (Some(workspace),Some(generation)) =>
                Coordinator::open_existing(&self.root)?.active_generation(workspace,generation),
            _ => Ok(false),
        }
    }
    pub(super) fn load(&self) -> Result<Value> {
        let file = match self.dir.private_file(RECORD, libc::O_RDONLY) {
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => {
                return Ok(json!({"version":1,"root":null,"jobs":[]}));
            }
            other => other?,
        };
        let mut bytes = Vec::new();
        file.take(LIMIT as u64 + 1).read_to_end(&mut bytes)?;
        if bytes.len() > LIMIT {
            bail!("queue record exceeds limit");
        }
        let state = crate::controller::json::parse_bounded(&bytes,LIMIT)?;
        validate_queue_record(&state)?;
        Ok(state)
    }
    pub(super) fn archived(&self, key: &str) -> Result<Option<Value>> {
        let name = format!("archive-{:x}.record", Sha256::digest(key.as_bytes()));
        let file = match self.dir.private_file(&name, libc::O_RDONLY) {
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(None),
            other => other?,
        };
        let mut bytes = Vec::new();
        file.take(65537).read_to_end(&mut bytes)?;
        if bytes.len() > 65536 {
            bail!("archived job exceeds limit");
        }
        let job = parse(&bytes)?;
        if job["id"] != key {
            bail!("archive identity mismatch");
        }
        Ok(Some(job))
    }
    pub(super) fn repair_followup_claim(&self, source: &str) -> Result<Option<String>> {
        let name = format!("repair-followup-{:x}.record", Sha256::digest(source.as_bytes()));
        let file = match self.dir.private_file(&name, libc::O_RDONLY) {
            Err(error) if error.kind() == std::io::ErrorKind::NotFound => return Ok(None),
            other => other?,
        };
        let mut bytes = Vec::new();
        file.take(2049).read_to_end(&mut bytes)?;
        if bytes.len() > 2048 { bail!("repair followup claim exceeds limit"); }
        let claim = parse(&bytes)?;
        if claim["source_job"] != source || !claim["followup_job"].as_str().is_some_and(id) {
            bail!("invalid repair followup claim");
        }
        Ok(claim["followup_job"].as_str().map(str::to_owned))
    }
    pub(super) fn save_repair_followup_claim(&self, source: &str, followup: &str) -> Result<()> {
        let name = format!("repair-followup-{:x}.record", Sha256::digest(source.as_bytes()));
        self.dir.write_private(&name, &serde_json::to_vec(&json!({
            "source_job": source, "followup_job": followup
        }))?)
    }
    pub(super) fn archive(&self, job: &Value) -> Result<()> {
        self.check_archive_batch(std::slice::from_ref(job))?;
        let key = job["id"].as_str().unwrap();
        if self.archived(key)?.is_some() { return Ok(()); }
        let bytes = serde_json::to_vec(job)?;
        let name = format!("archive-{:x}.record", Sha256::digest(key.as_bytes()));
        self.dir.write_private(&name, &bytes)
    }
    pub(super) fn check_archive(&self, job: &Value) -> Result<()> {
        let key = job["id"].as_str().unwrap();
        if let Some(previous) = self.archived(key)? {
            if previous != *job {
                bail!("archive differs from terminal job");
            }
            return Ok(());
        }
        let bytes = serde_json::to_vec(job)?;
        if bytes.len() > 65536 {
            bail!("archived job exceeds limit");
        }
        Ok(())
    }
    pub(super) fn check_archive_batch(&self, jobs: &[Value]) -> Result<()> {
        if jobs.is_empty() { return Ok(()); }
        let (mut count, mut bytes) = self.dir.private_named_usage(
            "archive-", ".record", usize::MAX, u64::MAX)?;
        for job in jobs {
            self.check_archive(job)?;
            let key = job["id"].as_str().context("archive job id missing")?;
            if self.archived(key)?.is_some() { continue; }
            count = count.checked_add(1).context("archive count overflow")?;
            bytes = bytes.checked_add(serde_json::to_vec(job)?.len() as u64)
                .context("archive size overflow")?;
            if count > ARCHIVE_MAX_RECORDS || bytes > ARCHIVE_MAX_BYTES {
                bail!("archive aggregate quota exceeded");
            }
        }
        Ok(())
    }
    pub(super) fn enqueue(&self, state: &mut Value, input: &Value) -> Result<()> {
        self.enqueue_at(state, input, now(), PromptOrigin::User)
    }
    pub(super) fn enqueue_at(&self, state: &mut Value, input: &Value, enqueued_at: u64, origin: PromptOrigin) -> Result<()> {
        validate_job(input)?;
        let key = input["id"].as_str().unwrap();
        let jobs = state["jobs"].as_array_mut().unwrap();
        if jobs.len() >= 128 || jobs.iter().any(|j| j["id"] == key) || self.archived(key)?.is_some()
        {
            bail!("queue full or job id already used");
        }
        let mut job = input.clone();
        if job.get("goal").is_some() {goal::initialize(&mut job);}
        job["prompt_origin"] = json!(origin.name());
        job["status"] = json!("queued");
        job["enqueued_at"] = json!(enqueued_at);
        job["automatic_replay"] = json!(false);
        jobs.push(job);
        Ok(())
    }
    pub(super) fn cancel(&self, state: &mut Value, key: &str) -> Result<Value> {
        if !id(key) { bail!("invalid job id"); }
        let job = state["jobs"].as_array_mut().unwrap().iter_mut()
            .find(|job|job["id"]==key).context("job not found")?;
        if job["status"] == "cancelled" { return Ok(json!({"id":key,"status":"cancelled"})); }
        if job["status"] == "running" {
            let owner=self.lock("daemon.lock")?;
            match owner.try_lock() {
                Ok(()) => bail!("queue owner is absent; running outcome is unknown"),
                Err(std::fs::TryLockError::WouldBlock) => {},
                Err(std::fs::TryLockError::Error(error)) => return Err(error.into()),
            }
            if job.get("cancel_requested_at").is_none() {job["cancel_requested_at"]=json!(now());}
            return Ok(json!({"id":key,"status":"stopping","effects_may_have_occurred":true}));
        }
        if job["status"] != "queued" { bail!("completed or unknown job cannot be cancelled"); }
        job["status"] = json!("cancelled");
        job["ended_at"] = json!(now());
        job["reason"] = json!("cancelled before claim by operator");
        if job.get("goal").is_some() {job["goal_progress"]["status"]=json!("stopped");job["goal_progress"]["reason"]=json!("cancelled before claim by operator");}
        Ok(json!({"id":key,"status":"cancelled"}))
    }
    pub(super) fn save(&self, value: &Value) -> Result<()> {
        let bytes = serde_json::to_vec(value)?;
        if bytes.len() > LIMIT {
            bail!("queue record exceeds limit");
        }
        crate::controller::json::parse_bounded(&bytes,LIMIT)?;
        self.dir.write_private(RECORD, &bytes)
    }
    pub(super) fn update<T>(&self, action: impl FnOnce(&mut Value) -> Result<T>) -> Result<T> {
        self.update_with_guard(None,action)
    }
    pub(super) fn update_with_guard<T>(&self, fence:Option<&LeaseFence>,
        action: impl FnOnce(&mut Value) -> Result<T>) -> Result<T> {
        let _lock = self.write_lock()?;
        // Lock order is queue write lock, then coordinator grant lock. Keep the
        // latter until the atomic queue replacement has finished.
        let update=|check:&dyn Fn() -> Result<()>| {
            let mut state = self.load()?;
            let fault=state.get("accounting_fault").cloned();
            let result = action(&mut state)?;
            if let Some(fault)=fault && state.get("accounting_fault")!=Some(&fault) {
                bail!("persisted accounting fault cannot be cleared or replaced");
            }
            check()?;
            self.save(&state)?;
            Ok(result)
        };
        match fence {
            Some(fence)=>fence.with_current(update),
            None=>update(&||Ok(())),
        }
    }
}
pub fn queue_command(args: Vec<String>) -> Result<()> {
    if args.len() < 2 {
        bail!("usage: hrns queue DIR status | enqueue FILE | result ID | cancel ID | note ID FILE");
    }
    let queue = Queue::open(Path::new(&args[0]))?;
    match args[1].as_str() {
        "status" if args.len() == 2 => {
            // Atomic replacement makes unlocked status reads consistent.
            let mut state = queue.load()?;
            let owner_active = queue.owner_active()?;
            state["owner_lease_active"] = json!(queue.lease_active(&state)?);
            state["usage_visibility"] = usage_visibility(&state,owner_active);
            if state.get("usage_totals").is_none() {state["usage_totals"]=Value::Null;}
            for job in state["jobs"].as_array_mut().unwrap() {
                job.as_object_mut().unwrap().remove("prompt");
                goal_notes::redact(job);
                observe_orphaned_running(job,owner_active);
            }
            state["owner_active"] = json!(owner_active);
            println!("{}", serde_json::to_string(&state)?);
        }
        "enqueue" if args.len() == 3 => {
            let input = parse(storage::read_bounded(Path::new(&args[2]), 32768)?.as_bytes())?;
            validate_job(&input)?;
            let key = input["id"].as_str().unwrap();
            queue.update(|state| queue.enqueue(state, &input))?;
            println!("{}", json!({"id":key,"status":"queued"}));
        }
        "note" if args.len()==4 && id(&args[2]) => {
            let note=parse(storage::read_bounded(Path::new(&args[3]),8192)?.as_bytes())?;
            let result=queue.update(|state| {
                let job=state["jobs"].as_array_mut().unwrap().iter_mut().find(|job|job["id"]==args[2]).context("goal job missing")?;
                goal_notes::post(job,&note,now())
            })?;
            println!("{result}");
        }
        "cancel" if args.len() == 3 => {
            let result = queue.update(|state|queue.cancel(state,&args[2]))?;
            println!("{result}");
        }
        "result" if args.len() == 3 && id(&args[2]) => {
            let state = queue.load()?;
            let job = observed_result(&queue, &state, &args[2], queue.owner_active()?)?;
            println!("{}", serde_json::to_string(&job)?);
        }
        _ => bail!("usage: hrns queue DIR status | enqueue FILE | result ID | cancel ID | note ID FILE"),
    }
    Ok(())
}

pub(super) fn usage_visibility(state:&Value,owner_active:bool)->Value {
    let running_jobs=state["jobs"].as_array().map_or(0,|jobs|jobs.iter()
        .filter(|job|job["status"]=="running").count());
    json!({"running_jobs":running_jobs,
        "owner_absent_running_jobs":if owner_active {0} else {running_jobs}})
}

/// Operator-selected queue for the Web UI. Browser requests cannot select paths.
pub struct WebQueue {
    pub(super) queue: Queue,
    pub(super) root: std::path::PathBuf,
    pub(super) workspace_id: String,
}

pub(crate) struct QueuePublicationGuard<'a> {
    pub check: &'a dyn Fn() -> Result<()>,
    pub fence: Option<&'a crate::coordinator::LeaseFence>,
}

pub(crate) fn policy_identity(args: &Args, config: &Config) -> Result<String> {
    let source = args.daemon_policy.as_ref().map(|path| storage::read_bounded(path, 16384)).transpose()?;
    policy_identity_for_source(args, config, source.as_deref())
}

/// The model a parent with this configuration runs. A parent started without a
/// model (Web, a manual daemon) uses the selected connection's saved model, else
/// the default; the TUI names that model explicitly. Hash what runs, so the same
/// effective model is one policy whether or not it was spelled out.
fn identity_model(args: &Args, config: &Config) -> String {
    if !config.model.is_empty() { return config.model.clone(); }
    let native_route = config.broker_socket.is_none() && !config.base_url_explicit && args.fixture.is_none();
    let saved = native_route.then(|| std::env::var_os("HOME")).flatten()
        .and_then(|home| crate::controller::connections::selection(Path::new(&home)).ok())
        .and_then(|(_, _, model)| model)
        .filter(|model| !model.is_empty());
    saved.unwrap_or_else(|| crate::config::DEFAULT_MODEL.to_owned())
}

pub(super) fn policy_identity_for_source(args: &Args, config: &Config, source: Option<&str>) -> Result<String> {
    // Web resolves the flow's parent before passing it to the worker. Resolve the
    // same directory for a manually started daemon so filesystem aliases do not
    // turn one workflow into two different parent policies.
    let flow = args.flow.as_ref().map(|path| -> Result<PathBuf> {
        let parent = path.parent().filter(|part| !part.as_os_str().is_empty())
            .unwrap_or(Path::new(".")).canonicalize()?;
        let leaf = path.file_name().context("invalid flow filename")?;
        Ok(parent.join(leaf))
    }).transpose()?;
    let daemon_policy_sha256 = source.map(|source| format!("{:x}", Sha256::digest(source.as_bytes())));
    // The model also appears inside the serialised ceilings; name it once for both.
    let mut named = config.clone();
    named.model = identity_model(args, config);
    let config = &named;
    let mut value = json!({
        "version": 1,
        "config": config.to_json(),
        "model": config.model,
        "base_url": config.base_url,
        "base_url_explicit": config.base_url_explicit,
        "model_options": config.model_options,
        "max_tokens_parameter": config.max_tokens_parameter,
        "elastic": config.elastic,
        "daemon_max_requests": config.daemon_max_requests,
        "daemon_max_tokens": config.daemon_max_tokens,
        "executor_socket": config.executor_socket,
        "broker_socket": config.broker_socket,
        "secret_broker": config.secret_broker,
        "ssh": config.ssh,
        "read_only": args.read_only,
        "allow_exec": args.allow_exec,
        "candidate_validator": args.candidate_validator,
        "live_plugin": args.live_plugin,
        "plugin": args.plugin,
        "flow": flow,
        "lua_dir": args.lua_dir,
        "extensions": args.extensions,
        "fixture": args.fixture,
        "daemon_policy": args.daemon_policy,
        "daemon_policy_sha256": daemon_policy_sha256,
    });
    if !config.plugin_bindings.is_null() {value["plugin_bindings"]=config.plugin_bindings.clone();}
    if !config.deployment_client.is_null() {value["deployment_client"]=config.deployment_client.clone();}
    if !config.deployment_lease.is_null() {value["deployment_lease"]=config.deployment_lease.clone();}
    if !config.parent_deployments.is_null() {value["parent_deployments"]=config.parent_deployments.clone();}
    Ok(format!("{:x}", Sha256::digest(serde_json::to_vec(&value)?)))
}

pub(crate) fn parent_submission_ready(status: &Value, expected: &str,
    worker_holds_workspace: bool) -> Result<bool> {
    if status["owner_active"] != true { return Ok(false); }
    if status["recovery"]["status"] == "blocked" {
        bail!("queue parent recovery is blocked; inspect /jobs");
    }
    // The owner lock can be visible before the new parent publishes its
    // recovery identity. Keep waiting during that startup window.
    if status["recovery"]["policy_identity"].is_null() { return Ok(false); }
    if status["recovery"]["policy_identity"] != expected {
        bail!("既存の親は設定が異なります。親を合わせるか別のキューを選んでください");
    }
    Ok(status["recovery"]["status"] == "ready" || worker_holds_workspace
        && status["recovery"]["status"] == "waiting"
        && status["recovery"]["reason"] == "workspace in use")
}
impl WebQueue {
    pub fn open(path: &Path, root: &Path, selected_id:Option<&str>) -> Result<Self> {
        let root = root.canonicalize()?;
        let workspace_id=workspace_identity(&root,selected_id);
        let queue = Queue::open(path)?;
        if path.canonicalize()?.starts_with(&root) {
            bail!("Web queue must be outside the workspace");
        }
        // Existing bindings are read atomically and rechecked on every operation.
        // Reconnecting a monitor must not contend with a daemon's short claim lock.
        let existing = queue.load()?;
        if !existing["root"].is_null() && existing["root"] != json!(root) {
            bail!("queue belongs to a different workspace");
        }
        check_workspace_identity(&existing,&workspace_id)?;
        if existing["root"] == json!(root) && existing.get("workspace_id").is_some() {
            return Ok(Self { queue, root, workspace_id });
        }
        let _lock = queue.write_lock()?;
        let mut state = queue.load()?;
        check_workspace_identity(&state,&workspace_id)?;
        if !state["root"].is_null() && state["root"] != json!(root) {
            bail!("queue belongs to a different workspace");
        }
        state["root"] = json!(root);
        state["workspace_id"] = json!(workspace_id);
        queue.save(&state)?;
        Ok(Self { queue, root, workspace_id })
    }
    pub(super) fn load(&self) -> Result<Value> {
        let state = self.queue.load()?;
        if state["root"] != json!(self.root) {
            bail!("queue workspace binding changed");
        }
        check_workspace_identity(&state,&self.workspace_id)?;
        Ok(state)
    }
    pub(super) fn owner_active(&self) -> Result<bool> {
        self.queue.owner_active()
    }
    pub fn start_lock(&self) -> Result<File> {
        self.load()?;
        self.queue.lock("start.lock")
    }
    pub fn status(&self) -> Result<Value> {
        let state = self.load()?;
        let owner_active = self.owner_active()?;
        let owner_lease_active = self.queue.lease_active(&state)?;
        let usage_visibility=usage_visibility(&state,owner_active);
        let rows: Vec<_> = state["jobs"].as_array().unwrap().iter().map(|job| {
            json!({"id":job["id"],"status":if job["status"] == "running" && !owner_active {json!("unknown")} else {job["status"].clone()},
                "waiting_for_parent_policy":waiting_for_parent_policy(job,&state["recovery"],owner_active),
                "recorded_status":job["status"],"owner_node_id":job["owner_node_id"],"owner_generation":job["owner_generation"],"not_before":job["not_before"],
                "session":job["session"],"enqueued_at":job["enqueued_at"],"goal":job["goal"],"goal_progress":job["goal_progress"],
                "ended_at":job["ended_at"],"cancel_requested_at":job["cancel_requested_at"],"automatic_replay":false,
                "harness_start":job["harness_start"],"harness_resume":job["harness_resume"],"harness_reports":job["harness_reports"],"harness_outcome":job["harness_outcome"],"harness_accepted":job["harness_accepted"],"harness_deployment_outcome":job["harness_deployment_outcome"],"harness_deployment_report":job["harness_deployment_report"],"pipeline_start":job["pipeline_start"],"pipeline_resume":job["pipeline_resume"],"pipeline_reports":job["pipeline_reports"],"pipeline_outcome":job["pipeline_outcome"],"repair_start":job["repair_start"],"repair_chain_outcome":job["repair_chain_outcome"],"repair_effects_reason":job["repair_effects_reason"],"repair_suffix_report":job["repair_suffix_report"],"repair_suffix_outcome":job["repair_suffix_outcome"],"repair_confined_effects_verified":job["repair_confined_effects_verified"],"repair_plans":job["repair_plans"],"repair_origin":job["repair_origin"],"agent_outcome":job["agent_outcome"],"agent_reason":job["agent_reason"],"request_settlement":job["request_settlement"],"token_settlement":job["token_settlement"],"usage":job["usage"]})
        }).collect();
        Ok(json!({"configured":true,"owner_active":owner_active,"owner_lease_active":owner_lease_active,
            "workspace_id":state["workspace_id"],"owner_generation":state["owner_generation"],"jobs":rows,
            "archived_jobs":state["archived_jobs"].as_u64().unwrap_or(0),
            "recent_archives":state["recent_archives"].as_array().cloned().unwrap_or_default(),
            "recovery":state["recovery"],"request_budget":state["request_budget"],"token_budget":state["token_budget"],
            "usage_totals":state["usage_totals"],"accounting_fault":state["accounting_fault"],
            "usage_visibility":usage_visibility}))
    }
    pub fn has_queued_for_policy(&self, identity: &str) -> Result<bool> {
        let state = self.load()?;
        Ok(state["jobs"].as_array().is_some_and(|jobs| jobs.iter().any(|job|
            job["status"] == "queued" && job_policy_matches(job, identity))))
    }
    #[cfg(test)]
    pub fn enqueue(&self, input: &Value) -> Result<Value> {
        self.enqueue_bound(input, None, false, None, None, PromptOrigin::User)
    }
    pub fn enqueue_for_policy(&self, input: &Value, identity: &str) -> Result<Value> {
        if !valid_parent_policy(&json!(identity)) { bail!("invalid submitting parent policy"); }
        self.enqueue_bound(input, Some(identity), false, None, None, PromptOrigin::User)
    }
    pub(crate) fn enqueue_for_active_policy(&self, input: &Value, identity: &str) -> Result<Value> {
        if !valid_parent_policy(&json!(identity)) { bail!("invalid submitting parent policy"); }
        self.enqueue_bound(input, Some(identity), true, None, None, PromptOrigin::User)
    }
    pub(crate) fn enqueue_for_active_policy_checked(&self, input: &Value, identity: &str,
        guard: &QueuePublicationGuard<'_>) -> Result<Value> {
        self.enqueue_after_for_active_policy(input, identity, guard, None)
    }
    pub(crate) fn enqueue_after_for_active_policy(&self, input: &Value, identity: &str,
        guard: &QueuePublicationGuard<'_>, delay_seconds: Option<u64>) -> Result<Value> {
        if !valid_parent_policy(&json!(identity)) { bail!("invalid submitting parent policy"); }
        self.enqueue_bound(input, Some(identity), true, Some(guard), delay_seconds, PromptOrigin::Agent)
    }
    fn enqueue_bound(&self, input: &Value, identity: Option<&str>, require_active: bool,
        guard: Option<&QueuePublicationGuard<'_>>, delay_seconds: Option<u64>, origin: PromptOrigin) -> Result<Value> {
        let _lock = self.queue.write_lock()?;
        if let Some(guard)=guard {(guard.check)()?;}
        let mut state = self.load()?;
        if require_active && (!self.owner_active()?
            || state["recovery"]["policy_identity"].as_str()!=identity
            || !matches!(state["recovery"]["status"].as_str(),Some("ready" | "waiting"))) {
            bail!("active queue parent policy changed before submission");
        }
        if let Some(origin)=input.get("repair_origin") {
            verify_repair_origin(&self.root,&self.queue,&state,input)?;
            let source_id=origin["job"].as_str().unwrap();
            if input["id"]==source_id {bail!("repair cannot originate from itself");}
            if self.queue.repair_followup_claim(source_id)?.is_some()
                || state["jobs"].as_array().unwrap().iter().any(|job|job["repair_origin"]["job"]==source_id)
                || state["recent_archives"].as_array().is_some_and(|rows|
                    rows.iter().any(|job|job["repair_origin"]["job"]==source_id)) {
                return Err(Box::new(RepairFollowupConflict));
            }
        }
        let mut publish=|check:&dyn Fn() -> Result<()>| {
            check()?;
            let enqueued_at = now();
            let mut scheduled;
            let job = if let Some(delay) = delay_seconds {
                scheduled = input.clone();
                scheduled["not_before"] = json!(enqueued_at.checked_add(delay).context("queue due time overflow")?);
                &scheduled
            } else { input };
            self.queue.enqueue_at(&mut state, job, enqueued_at, origin)?;
            // Publish payload and binding in the same locked durable write.
            if let Some(identity) = identity {
                state["jobs"].as_array_mut().unwrap().last_mut().unwrap()["parent_policy"] = json!(identity);
            }
            if let Some(source)=input["repair_origin"]["job"].as_str() {
                // A crash between claim and queue publication conservatively blocks replay.
                self.queue.save_repair_followup_claim(source,input["id"].as_str().unwrap())?;
            }
            check()?;
            self.queue.save(&state)?;
            Ok(json!({"id":input["id"],"status":"queued"}))
        };
        if let Some(guard)=guard {
            if let Some(fence)=guard.fence {
                fence.with_current(|check_fence| publish(&|| {check_fence()?;(guard.check)()}))
            } else {publish(guard.check)}
        } else {publish(&||Ok(()))}
    }
    pub fn note(&self, key:&str, note:&Value)->Result<Value> {
        if !id(key) {bail!("invalid job id");}
        let _lock=self.queue.write_lock()?;
        let mut state=self.load()?;
        let job=state["jobs"].as_array_mut().unwrap().iter_mut()
            .find(|job|job["id"]==key).context("job not found")?;
        let result=goal_notes::post(job,note,now())?;
        self.queue.save(&state)?;Ok(result)
    }
    pub fn cancel(&self, key: &str) -> Result<Value> {
        let _lock = self.queue.write_lock()?;
        let mut state = self.load()?;
        let result = self.queue.cancel(&mut state,key)?;
        self.queue.save(&state)?;
        Ok(result)
    }
    pub fn result(&self, key: &str) -> Result<Value> {
        if !id(key) { bail!("invalid job id"); }
        let state = self.load()?;
        observed_result(&self.queue, &state, key, self.owner_active()?)
    }
}
