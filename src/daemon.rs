//! Durable local queue and ownership; scheduling policy stays in embedded Lua.
use crate::{
    config::{Args, Config},
    confined::Confined,
    coordinator::{Coordinator, LeaseFence, LeaseLost},
    controller::json::parse,
    error::{Context, Result},
    runtime::Runtime,
    storage, terminal,
};
use mlua::{HookTriggers, Lua, LuaSerdeExt, StdLib, VmState};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{
    collections::HashSet,
    fs::{self, File},
    io::Read,
    os::unix::fs::DirBuilderExt,
    path::{Path, PathBuf},
    sync::{Arc, atomic::{AtomicBool, Ordering}},
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};

mod budget;
mod decision;
mod queue_store;
mod records;
mod validation;
mod goal;
mod goal_notes;
mod goal_receipt;
pub(crate) use goal::policy_source as goal_policy_source;
use budget::*;
use decision::*;
pub(crate) use queue_store::*;
pub(crate) use records::*;
pub(crate) use validation::*;

const LIMIT: usize = 2 * 1024 * 1024;
const RECORD: &str = "queue.record";
const RECENT_ARCHIVES: usize = 64;
const ARCHIVE_MAX_RECORDS: usize = 4096;
const ARCHIVE_MAX_BYTES: u64 = 64 * 1024 * 1024;
const QUEUE_WRITE_WAIT: Duration = Duration::from_millis(300);
static JOB_CANCELLED: AtomicBool = AtomicBool::new(false);
const OWNER_LEASE_MS: u64 = 5_000;
#[derive(Debug)]
pub(crate) struct RepairFollowupConflict;
impl std::fmt::Display for RepairFollowupConflict {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        formatter.write_str("repair followup already submitted for source job; inspect its effects")
    }
}
impl std::error::Error for RepairFollowupConflict {}
struct OwnerLease {
    root: PathBuf,
    workspace: String,
    node: String,
    generation: u64,
    token: String,
    lost: Arc<AtomicBool>,
    stop: Arc<AtomicBool>,
    renewer: Option<std::thread::JoinHandle<()>>,
}
impl OwnerLease {
    fn try_acquire(root: &Path, workspace: &str, node: &str, floor: u64) -> Result<Option<Self>> {
        let coordinator = Coordinator::open(root)?;
        let Some(grant) = coordinator.try_acquire_with_floor(workspace, node, OWNER_LEASE_MS, floor)?
            else { return Ok(None); };
        let generation = grant["generation"].as_u64().context("coordinator generation missing")?;
        let token = grant["token"].as_str().context("coordinator token missing")?.to_owned();
        let lost = Arc::new(AtomicBool::new(false));
        let stop = Arc::new(AtomicBool::new(false));
        let watch_root = root.to_path_buf();
        let watch_workspace = workspace.to_owned();
        let watch_node = node.to_owned();
        let watch_token = token.clone();
        let watch_lost = lost.clone();
        let watch_stop = stop.clone();
        let renewer = std::thread::spawn(move || {
            while !watch_stop.load(Ordering::Relaxed) && !watch_lost.load(Ordering::Relaxed) {
                std::thread::sleep(Duration::from_millis(500));
                if watch_stop.load(Ordering::Relaxed) { break; }
                let renewed = Coordinator::open_existing(&watch_root).and_then(|coordinator|
                    coordinator.renew(&watch_workspace, &watch_node, generation, &watch_token, OWNER_LEASE_MS));
                if let Err(error) = renewed {
                    watch_lost.store(true, Ordering::Relaxed);
                    eprintln!("hrns: daemon lease renewal failed for generation {generation}: {}", bounded(&error.to_string()));
                }
            }
        });
        Ok(Some(Self { root:root.to_path_buf(), workspace:workspace.to_owned(), node:node.to_owned(),
            generation, token, lost, stop, renewer:Some(renewer) }))
    }
    fn check(&self) -> Result<()> {
        self.fence().check()
    }
    fn fence(&self) -> LeaseFence {
        LeaseFence::new(&self.root, &self.workspace, &self.node, self.generation, &self.token,
            Some(self.lost.clone()))
    }
}
impl Drop for OwnerLease {
    fn drop(&mut self) {
        self.stop.store(true, Ordering::Relaxed);
        if let Some(renewer) = self.renewer.take() { let _ = renewer.join(); }
        if !self.lost.load(Ordering::Relaxed) {
            let _ = Coordinator::open_existing(&self.root).and_then(|coordinator|
                coordinator.release(&self.workspace, &self.node, self.generation, &self.token));
        }
    }
}
fn now() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs()
}
fn id(value: &str) -> bool {
    storage::valid_name(value) && value.len() <= 40
}
fn owner_epoch() -> Result<String> {
    let mut bytes = [0u8; 32];
    aws_lc_rs::rand::fill(&mut bytes).map_err(|_| crate::err!("owner epoch randomness unavailable"))?;
    Ok(bytes.iter().map(|byte| format!("{byte:02x}")).collect())
}
fn valid_owner_epoch(value: &str) -> bool {
    value.len() == 64 && value.bytes().all(|byte| byte.is_ascii_digit() || (b'a'..=b'f').contains(&byte))
}
fn owned(job: &Value, epoch: &str, generation:u64) -> bool {
    job["status"] == "running"
        && job["owner_pid"] == json!(std::process::id())
        && job["owner_epoch"] == epoch
        && (generation==0 && job.get("owner_generation").is_none()
            || job["owner_generation"].as_u64()==Some(generation))
}
pub(crate) fn ensure_claim_live(queue_path: &Path, claim: &Value) -> Result<()> {
    let state = Queue::open(queue_path)?.load()?;
    let generation = state["owner_generation"].as_u64().unwrap_or(0);
    let current = state["jobs"].as_array()
        .and_then(|jobs| jobs.iter().find(|job| job["id"] == claim["id"]))
        .context("claimed job missing before dispatch")?;
    let epoch = claim["owner_epoch"].as_str().context("claim epoch missing")?;
    if !owned(current, epoch, generation) || !current["cancel_requested_at"].is_null()
        || JOB_CANCELLED.load(Ordering::Relaxed) {
        bail!("job owner lost claim before dispatch");
    }
    Ok(())
}
// Missing bindings are legacy CLI jobs; present bindings must match exactly.
fn job_policy_matches(job: &Value, identity: &str) -> bool {
    job.get("parent_policy").is_none_or(|value| value.as_str() == Some(identity))
}
fn waiting_for_parent_policy(job: &Value, recovery: &Value, owner_active: bool) -> bool {
    job["status"] == "queued" && owner_active
        && recovery["policy_identity"].as_str().is_some_and(|identity|
            !job_policy_matches(job, identity))
}
fn observe_orphaned_running(job: &mut Value, owner_active: bool) {
    if job["status"] == "running" && !owner_active {
        job["recorded_status"] = json!("running");
        job["status"] = json!("unknown");
        job["reason"] = json!("queue owner is absent; effects may have occurred; not replayed");
    }
}
fn observed_result(queue: &Queue, state: &Value, key: &str, owner_active: bool) -> Result<Value> {
    let mut job = state["jobs"].as_array().context("invalid queue jobs")?.iter()
        .find(|row| row["id"] == key).cloned()
        .or(queue.archived(key)?).context("job not found")?;
    job.as_object_mut().context("invalid job result")?.remove("prompt");
    observe_orphaned_running(&mut job, owner_active);
    if job["repair_plans"].as_array().is_some_and(|plans|!plans.is_empty()) {
        let root=state["root"].as_str().map(Path::new);
        job["repair_suffix_may_have_started"] = json!(root.is_none_or(|root|
            repair_suffix_may_have_started_with_reports(&job,root)));
    }
    job["waiting_for_parent_policy"] = json!(waiting_for_parent_policy(
        &job, &state["recovery"], owner_active));
    let mut followups = state["jobs"].as_array().unwrap().iter()
        .filter(|row| row["repair_origin"]["job"] == key)
        .map(|row| {
            let mut observed = json!({"id":row["id"],"status":row["status"],"pipeline_outcome":row["pipeline_outcome"]});
            observe_orphaned_running(&mut observed, owner_active);
            observed
        })
        .collect::<Vec<_>>();
    for row in state["recent_archives"].as_array().into_iter().flatten() {
        if row["repair_origin"]["job"] == key {
            followups.push(json!({"id":row["id"],"status":row["status"],"pipeline_outcome":row["pipeline_outcome"]}));
        }
    }
    if let Some(claimed)=queue.repair_followup_claim(key)?
        && !followups.iter().any(|row|row["id"]==claimed) {
        let archived=queue.archived(&claimed)?;
        followups.push(archived.map_or_else(|| json!({"id":claimed,"status":"unknown",
            "reason":"submission recorded; job result unavailable"}), |row|
            json!({"id":row["id"],"status":row["status"],"pipeline_outcome":row["pipeline_outcome"]})));
    }
    job["repair_followups"] = json!(followups);
    Ok(job)
}
fn due(job: &Value, timestamp: u64) -> bool {
    job.get("not_before").and_then(Value::as_u64).unwrap_or(0) <= timestamp
}
fn bounded(text: &str) -> String {
    text.chars().take(4096).collect()
}
fn workspace_identity(root:&Path, selected:Option<&str>) -> String {
    selected.map(str::to_owned).unwrap_or_else(|| {
        let digest=Sha256::digest(root.as_os_str().as_encoded_bytes());
        format!("local-{}", &format!("{digest:x}")[..32])
    })
}
fn check_workspace_identity(state:&Value, identity:&str) -> Result<()> {
    if let Some(saved)=state.get("workspace_id")
        && saved.as_str()!=Some(identity) { bail!("queue belongs to a different logical workspace"); }
    Ok(())
}
fn check_node_binding(state:&Value, node:&str, root:&Path) -> Result<()> {
    if let Some(saved)=state["node_bindings"].get(node)
        && saved != &json!(root) { bail!("queue node workspace binding differs"); }
    Ok(())
}
fn record_node_binding(state:&mut Value, node:&str, root:&Path) -> Result<()> {
    check_node_binding(state,node,root)?;
    if state.get("node_bindings").is_none() { state["node_bindings"]=json!({}); }
    let bindings=state["node_bindings"].as_object_mut().context("invalid queue node bindings")?;
    if !bindings.contains_key(node) && bindings.len()>=16 { bail!("queue node binding limit reached"); }
    bindings.insert(node.to_owned(),json!(root));
    Ok(())
}
fn emit(value: Value) {
    println!("{value}");
}
fn wait(seconds: u64) {
    let until = Instant::now() + Duration::from_secs(seconds);
    while Instant::now() < until && !crate::CANCELLED.load(Ordering::Relaxed) {
        std::thread::sleep(Duration::from_millis(100));
    }
}
struct ExecutionOutcome {
    result: Result<(String,(usize,usize))>,
    usage: Option<Value>,
    broker_budget_stopped: Option<&'static str>,
    token_budget_stopped: bool,
    goal_claim: Option<crate::goal::Claim>,
}
struct DispatchGuard {
    workspace_lock: File,
    fence: Option<LeaseFence>,
    command_cache: crate::secret_broker::SharedCommandCache,
}
fn execute(args: &mut Args, config: &Config, job: &Value, queue_path: &Path, guard: DispatchGuard) -> ExecutionOutcome {
    let mut observed=Observed::default();
    let result=execute_inner(args,config,job,queue_path,guard,&mut observed);
    ExecutionOutcome {result,usage:observed.usage,broker_budget_stopped:observed.budget_stop,
        token_budget_stopped:observed.token_stop,goal_claim:observed.goal}
}
/// What a runtime reported before `execute_inner` returned, kept even when it fails.
#[derive(Default)]
struct Observed {
    usage: Option<Value>,
    budget_stop: Option<&'static str>,
    token_stop: bool,
    goal: Option<crate::goal::Claim>,
}

fn automatic_inference_broker(args: &Args, config: &Config) -> bool {
    config.broker_socket.is_none()
        && !config.base_url_explicit
        && args.fixture.is_none()
        && args.base_url.is_none()
}

pub(crate) fn queue_run_conditions(args: &Args, config: &Config, access: crate::config::Access) -> Value {
    let model = if !config.model.is_empty() {
        Some(config.model.as_str())
    } else {
        automatic_inference_broker(args, config).then_some(crate::config::DEFAULT_MODEL)
    };
    json!({
        "model": model,
        "command_access": access.as_str(),
        "command_loopback": cfg!(target_os = "macos")
            && access == crate::config::Access::Hermetic && config.exec_network_loopback,
        "effort": config.model_options["reasoning_effort"],
        "requests": config.max_requests,
        "tokens": config.max_total_tokens,
    })
}

fn execute_inner(args: &mut Args, config: &Config, job: &Value,queue_path:&Path, guard: DispatchGuard,
    observed:&mut Observed) -> Result<(String,(usize,usize))> {
    ensure_claim_live(queue_path, job)?;
    if job.get("repair_origin").is_some() {
        // The workspace lock is held here. Recheck reports and plan bytes after
        // queue wait, before a child or any effectful pipeline step can start.
        let queue=Queue::open(queue_path)?;
        verify_repair_origin(&args.root,&queue,&queue.load()?,job)?;
    }
    args.session = job["session"]
        .as_str()
        .context("job session missing")?
        .to_owned();
    if let Some(bindings)=job.get("input_bindings")
        && (job.get("goal").is_none() || job["goal_progress"]["iterations"]==1) {
        let root=Confined::open(&args.root)?;
        let cancelled=AtomicBool::new(false);
        verify_bound_files(&root,bindings,64,config.file_bytes,&cancelled)?;
    }
    let original = args.config.clone();
    let broker = if automatic_inference_broker(args, config) {
        let model = if config.model.is_empty() {
            crate::config::DEFAULT_MODEL
        } else {
            &config.model
        };
        Some(terminal::broker(config, model)?)
    } else {
        None
    };
    if let Some((_, path)) = &broker {
        args.config = Some(path.clone());
    }
    let result = (|| {
        let mut effective = Config::load(args)?;
        if effective.parent_deployments!=config.parent_deployments {
            bail!("parent deployment grant changed before dispatch; restart parent");
        }
        if effective.deployment_client!=config.deployment_client || effective.deployment_lease!=config.deployment_lease {
            bail!("deployment client reference changed before dispatch; restart parent");
        }
        let main=job["request_grant"]["main"].as_u64().context("reserved main grant missing")?;
        let decision=job["request_grant"]["decision"].as_u64().context("reserved decision grant missing")?;
        let token_grant=job["token_grant"].as_u64().context("reserved token grant missing")?;
        if job.get("goal").is_some() {
            effective.max_requests=usize::try_from(main)?;
            effective.max_total_tokens=usize::try_from(token_grant)?;
            if let Some(value)=effective.elastic.pointer_mut("/decision/max_calls") {*value=json!(decision);}
        }
        if effective.max_requests as u64>main || effective.elastic.pointer("/decision/max_calls").and_then(Value::as_u64).unwrap_or(0)>decision
            || effective.max_total_tokens as u64>token_grant {
            bail!("effective invocation allowance exceeds reserved grant");
        }
        let file_limit=effective.file_bytes;
        ensure_claim_live(queue_path, job)?;
        let runtime = Runtime::new_queued(args,effective,&JOB_CANCELLED,guard.workspace_lock,(queue_path,job,guard.fence),guard.command_cache)?;
        ensure_claim_live(queue_path, job)?;
        if job.get("goal").is_some() {
            let timestamp=now();let instant=Instant::now();
            let seconds=job["goal_iteration_deadline"].as_u64().context("goal iteration deadline missing")?.saturating_sub(timestamp);
            let total=job["goal"]["deadline"].as_u64().context("goal deadline missing")?.saturating_sub(timestamp);
            runtime.enable_goal_policy(instant+Duration::from_secs(seconds),instant+Duration::from_secs(total),
                job["goal_progress"]["iterations"].as_u64().context("goal iteration missing")?,
                job["goal"]["max_iterations"].as_u64().context("goal iteration bound missing")?)?;
        }
        let response=if let Some(note)=goal_notes::prompt(job)? {runtime.run_external(&note)}
            else if job.get("goal").is_some() && job["goal_progress"]["iterations"].as_u64().unwrap_or(0)>1 {runtime.resume()}
            else if let Some(start)=job.get("pipeline_start") {runtime.start_pipeline_job(&args.root,start["path"].as_str().unwrap(),start["sha256"].as_str().unwrap(),start.get("bindings"),file_limit)}
            else if let Some(start)=job.get("harness_start") {runtime.start_harness_job(&args.root,start["path"].as_str().unwrap(),start["sha256"].as_str().unwrap(),start.get("bindings"),file_limit)}
            else if let Some(start)=job.get("repair_start") {runtime.start_repair_chain_job(&args.root,start["path"].as_str().unwrap(),start["sha256"].as_str().unwrap(),&start["bindings"],file_limit)}
            else if let Some(report)=job["pipeline_resume"].as_str() {runtime.resume_pipeline_job(report)}
            else if let Some(report)=job["harness_resume"].as_str() {runtime.resume_harness_job(report)}
        else {run_queued_prompt(&runtime, job)};
        observed.usage=Some(runtime.request_usage());
        observed.budget_stop=runtime.broker_budget_stop_reason();
        observed.token_stop=runtime.token_budget_stopped();
        let response=response?;
        if job.get("goal").is_some() {
            observed.goal=Some(runtime.goal_claim(job["prompt"].as_str().unwrap(),job["goal_progress"]["revision"].as_u64().unwrap())?);
        }
        Ok((response,runtime.request_counts()))
    })();
    args.config = original;
    drop(broker);
    result
}

fn run_queued_prompt(runtime: &Runtime, job: &Value) -> Result<String> {
    let prompt = job["prompt"].as_str().context("queued prompt missing")?;
    if job["prompt_origin"] == "user" {
        runtime.run(prompt)
    } else {
        runtime.run_external(prompt)
    }
}

fn recover_idle(root: &Path, config: &Config) -> Result<Value> {
    let confined = Confined::open(root)?;
    let Some(_lock) = confined.try_workspace_lock()? else {
        return Ok(json!({"status":"waiting","reason":"workspace in use"}));
    };
    let mut unresolved_executor = false;
    let notice =
        match crate::execution_journal::Journal::open_if_needed(root, !config.docker.is_null())? {
            Some(journal) => {
                let notice = crate::docker_executor::recover(&journal, &config.docker, root)?;
                unresolved_executor = journal.load()?.is_some_and(|entry|entry["status"]=="pending");
                notice
            },
            None => None,
        };
    let ssh = match crate::ssh_journal::Journal::open_if_needed(root, !config.ssh.is_null())? {
        Some(journal) => crate::supervisor::ssh_deployment::recover(&journal, &config.ssh, root)?,
        None => None,
    };
    let scratch = crate::scratch::Journal::open(root)?.recover()?;
    Ok(json!({"status":if unresolved_executor {"blocked"} else {"ready"},
        "executor":notice,"ssh":ssh,"scratch":scratch}))
}
pub fn run(mut args: Args, config: Config) -> Result<()> {
    if args.web
        || args.task.is_some()
        || args.prompt.is_some()
        || args.resume
        || args.compact
        || args.list_tools
        || args.config_fd.is_some()
        || config.broker_stdio
        || config.executor_stdio
        || config.artifact_stdio
        || config.parent_stdio
    {
        bail!("daemon accepts queued prompts and ordinary file-based configuration only");
    }
    args.root = args.root.canonicalize()?;
    crate::web::prepare_daemon_flow(&mut args)?;
    let workspace_id=workspace_identity(&args.root,args.queue_workspace_id.as_deref());
    let queue_path = args.daemon.as_ref().unwrap();
    let queue = Queue::open(queue_path)?;
    let queue_path = queue_path.canonicalize()?;
    if queue_path.starts_with(&args.root) {
        bail!("daemon queue must be outside the workspace");
    }
    let source = match &args.daemon_policy {
        Some(path) => {
            let path = path.canonicalize()?;
            if path.starts_with(&args.root) {
                bail!("daemon policy must be outside the workspace");
            }
            storage::read_bounded(&path, 16384)?
        }
        None => include_str!("../lua/daemon.lua").to_owned(),
    };
    let identity = policy_identity_for_source(&args, &config, args.daemon_policy.as_ref().map(|_|source.as_str()))?;
    unsafe {
        let mut action: libc::sigaction = std::mem::zeroed();
        action.sa_sigaction = crate::on_signal as *const () as usize;
        libc::sigemptyset(&mut action.sa_mask);
        for signal in [libc::SIGINT, libc::SIGTERM, libc::SIGHUP] {
            if libc::sigaction(signal, &action, std::ptr::null_mut()) != 0 {
                return Err(std::io::Error::last_os_error().into());
            }
        }
    }
    let mut owner: Option<(OwnerLease, File)> = None;
    let command_cache = crate::secret_broker::SharedCommandCache::default();
    let mut recovered = false;
    let mut wakes = 0usize;
    emit(
        json!({"type":"daemon_ready","queue":queue_path,"root":args.root,"pid":std::process::id()}),
    );
    while !crate::CANCELLED.load(Ordering::Relaxed) {
        wakes += 1;
        let cycle = (|| -> Result<u64> {
            if let Some((lease, _)) = &owner { lease.check()?; }
            if owner.is_none() {
                let lock = queue.lock("daemon.lock")?;
                match lock.try_lock() {
                    Ok(()) => {
                        let workspace=Confined::open(&args.root)?;
                        let existing = queue.load()?;
                        if !existing["root"].is_null() && existing["root"] != json!(args.root) {
                            bail!("queue belongs to a different workspace");
                        }
                        check_workspace_identity(&existing, &workspace_id)?;
                        let node = args.queue_node_id.clone()
                            .unwrap_or_else(|| format!("local-{}", std::process::id()));
                        if args.queue_node_id.is_some() { check_node_binding(&existing,&node,&args.root)?; }
                        if let Some(lease) = OwnerLease::try_acquire(&queue_path, &workspace_id, &node,
                            existing["owner_generation"].as_u64().unwrap_or(0))? {
                            let fence=lease.fence();
                            queue.update_with_guard(Some(&fence),|state| {
                            if !state["root"].is_null() && state["root"] != json!(args.root) {
                                bail!("queue belongs to a different workspace");
                            }
                            check_workspace_identity(state,&workspace_id)?;
                            state["root"] = json!(args.root);
                            state["workspace_id"] = json!(workspace_id);
                            if args.queue_node_id.is_some() { record_node_binding(state,&node,&args.root)?; }
                            let generation=lease.generation;
                            if state["owner_generation"].as_u64().unwrap_or(0) >= generation {
                                bail!("queue generation advanced after coordinator grant");
                            }
                            state["owner_generation"] = json!(generation);
                            state["recovery"] =
                                json!({"status":"pending","owner_pid":std::process::id(),"owner_node_id":node,"owner_generation":generation,"policy_identity":identity});
                            let interrupted:Vec<String>=state["jobs"].as_array().unwrap().iter()
                                .filter(|j|j["status"]=="running").map(|j|j["id"].as_str().unwrap().to_owned()).collect();
                            for key in interrupted {
                                if goal_receipt::observe(state,&key,&config,&identity,now(),true)? {continue;}
                                let job=state["jobs"].as_array_mut().unwrap().iter_mut().find(|j|j["id"]==key).unwrap();
                                {
                                    reconcile_intents(job,&workspace,"pipeline_intents","pipeline_reports","native_pipeline_v1")?;
                                    reconcile_intents(job,&workspace,"harness_intents","harness_reports","native_harness_training_v1")?;
                                    job["status"] = json!("unknown");
                                    job["effects_may_have_occurred"] = json!(true);
                                    job["ended_at"] = json!(now());
                                    if job.get("goal").is_some() {job["goal_progress"]["status"]=json!("unknown");job["goal_progress"]["reason"]=json!("Owner lost with an incomplete iteration; not replayed.");}
                                    job["reason"] = json!(
                                        "owner stopped before recording an outcome; not replayed"
                                    );
                                }
                            }
                            Ok(())
                            })?;
                            owner = Some((lease, lock));
                            emit(json!({"type":"daemon_owner","pid":std::process::id()}));
                        }
                    }
                    Err(std::fs::TryLockError::WouldBlock) => {}
                    Err(std::fs::TryLockError::Error(e)) => return Err(e.into()),
                }
            }
            if let Some((lease, _)) = &owner && !recovered {
                lease.check()?;
                let mut recovery = recover_idle(&args.root, &config).unwrap_or_else(
                    |error| json!({"status":"blocked","error":bounded(&error.to_string())}),
                );
                recovered = recovery["status"] == "ready";
                recovery["observed_at"] = json!(now());
                recovery["run_conditions"] = queue_run_conditions(&args, &config, args.access);
                recovery["policy_identity"] = json!(identity);
                recovery["owner_node_id"] = json!(lease.node);
                recovery["owner_generation"] = queue.load()?["owner_generation"].clone();
                let fence=lease.fence();
                queue.update_with_guard(Some(&fence),|state| {
                    state["recovery"] = recovery.clone();
                    Ok(())
                })?;
                emit(json!({"type":"daemon_recovery","recovery":recovery}));
            }
            let delay = if let Some((lease, _)) = &owner && recovered {
                lease.check()?;
                if args.daemon_policy.is_some() && policy_identity(&args, &config)? != identity {
                    bail!("daemon policy changed after startup; restart parent before another job");
                }
                let mut snapshot = queue.load()?;
                snapshot["now"] = json!(now());
                snapshot["jobs"].as_array_mut().unwrap().retain(|job| job_policy_matches(job, &identity));
                let decision = policy(&source, &snapshot)?;
                let delay = decision.delay;
                // Keep a selected job queued until the foreground worker releases
                // the workspace. Carry the same lock into Runtime so claim and
                // execution cannot race another cooperating hrns process.
                let workspace_lock = if decision.job.is_some() {
                    Confined::open(&args.root)?.try_workspace_lock()?
                } else {
                    None
                };
                let waiting_for_workspace = decision.job.is_some() && workspace_lock.is_none();
                let job = if waiting_for_workspace {
                    None
                } else {
                    lease.check()?;
                    let fence=lease.fence();
                    apply_decision_for_policy(&queue, &queue_path, &decision, &config, &identity,
                        Some(&lease.node),Some(&fence))?
                };
                if job.is_none() && snapshot["request_budget"]["status"] != "exhausted"
                    && snapshot["token_budget"]["status"] != "exhausted" {
                    let current=queue.load()?;
                    if current["request_budget"]["status"]=="exhausted"
                        || current["token_budget"]["status"]=="exhausted" {
                        emit(json!({"type":"daemon_budget","request_budget":current["request_budget"],
                            "token_budget":current["token_budget"]}));
                    }
                }
                if job.is_none() && snapshot.get("accounting_fault").is_none() {
                    let current=queue.load()?;
                    if let Some(fault)=current.get("accounting_fault") {
                        emit(json!({"type":"daemon_accounting_fault","accounting_fault":fault}));
                    }
                }
                if let Some(job) = job {
                    let selected = job["id"].as_str().unwrap();
                    emit(json!({"type":"daemon_job","id":selected,"status":"running"}));
                    JOB_CANCELLED.store(false, Ordering::Relaxed);
                    let watch_stop=Arc::new(AtomicBool::new(false));
                    let watch_done=watch_stop.clone();
                    let watch_path=queue_path.clone();
                    let watch_key=selected.to_owned();
                    let selected_epoch=job["owner_epoch"].as_str().context("claim epoch missing")?.to_owned();
                    let watch_epoch=selected_epoch.clone();
                    let lease_lost=lease.lost.clone();
                    let goal_deadline=job["goal_iteration_deadline"].as_u64().map(|end|Instant::now()+Duration::from_secs(end.saturating_sub(now())));
                    let watcher=std::thread::spawn(move || {
                        let monitor=Queue::open(&watch_path);
                        while !watch_done.load(Ordering::Relaxed) {
                            if crate::CANCELLED.load(Ordering::Relaxed) || lease_lost.load(Ordering::Relaxed)
                                || goal_deadline.is_some_and(|deadline|Instant::now()>=deadline) {
                                JOB_CANCELLED.store(true,Ordering::Relaxed);
                                break;
                            }
                            let observed=monitor.as_ref().map_err(|error|crate::err!("{error}")).and_then(Queue::load);
                            match observed {
                                Ok(state) => {
                                    let active=state["jobs"].as_array().and_then(|jobs|jobs.iter().find(|job|job["id"]==watch_key));
                                    let generation=state["owner_generation"].as_u64().unwrap_or(0);
                                    if active.is_none_or(|job|!owned(job,&watch_epoch,generation) || !job["cancel_requested_at"].is_null()) {
                                        JOB_CANCELLED.store(true,Ordering::Relaxed);
                                        break;
                                    }
                                }
                                Err(_) => {JOB_CANCELLED.store(true,Ordering::Relaxed);break;}
                            }
                            std::thread::sleep(Duration::from_millis(100));
                        }
                    });
                    let ExecutionOutcome {result,usage,broker_budget_stopped,token_budget_stopped,goal_claim} = execute(&mut args, &config, &job,&queue_path,
                        DispatchGuard {
                            workspace_lock: workspace_lock.context("claimed job has no workspace lock")?,
                            fence: Some(lease.fence()),
                            command_cache: command_cache.clone(),
                        });
                    watch_stop.store(true,Ordering::Relaxed);
                    watcher.join().map_err(|_|crate::err!("job cancellation monitor failed"))?;
                    lease.check()?;
                    let job_cancelled=JOB_CANCELLED.load(Ordering::Relaxed);
                    let status = if crate::CANCELLED.load(Ordering::Relaxed) {
                        "cancelled"
                    } else if result.is_ok() {
                        "returned"
                    } else if job_cancelled {
                        "cancelled"
                    } else {
                        "failed"
                    };
                    let fence=lease.fence();
                    if status=="returned" && job.get("goal").is_some()
                        && let (Ok((text,calls)),Some(claim),Some(usage))=(&result,&goal_claim,&usage)
                        && goal_receipt::usage_is_known(usage) {
                        queue.update_with_guard(Some(&fence),|state| {
                            let generation=state["owner_generation"].as_u64().unwrap_or(0);
                            let current=state["jobs"].as_array_mut().unwrap().iter_mut().find(|j|j["id"]==selected).context("completion job missing")?;
                            if !owned(current,&selected_epoch,generation) {bail!("completion queue owner differs");}
                            if goal_receipt::binding(current)?!=goal_receipt::binding(&job)? {bail!("goal changed before completion publication");}
                            goal_receipt::prepare(current,&identity,claim,goal_receipt::Finish{usage,calls:*calls,response:text,
                                broker:broker_budget_stopped,token:token_budget_stopped},now())
                        })?;
                        emit(json!({"type":"daemon_goal_completion","id":selected,"epoch":selected_epoch,"revision":claim.revision}));
                    }
                    let (pipeline_outcome,published_status)=queue.update_with_guard(Some(&fence),|state| {
                        if goal_receipt::observe(state,selected,&config,&identity,now(),false)? {
                            let current=state["jobs"].as_array().unwrap().iter().find(|j|j["id"]==selected).unwrap();
                            return Ok((current["pipeline_outcome"].clone(),current["status"].clone()));
                        }
                        let generation=state["owner_generation"].as_u64().unwrap_or(0);
                        let current=state["jobs"].as_array().unwrap().iter().find(|job|job["id"]==selected).context("completion job missing")?;
                        if current.get("goal_completion").is_some() {bail!("recorded goal completion cannot be observed");}
                        if !owned(current,&selected_epoch,generation) {bail!("completion queue owner differs");}
                        if status=="returned" && let Ok((_,calls))=&result {
                            accounting_step(state,"request_settlement",|state|
                                settle_requests(state,selected,&selected_epoch,*calls,config.daemon_max_requests))?;
                        }
                        accounting_step(state,"token_settlement",|state|
                            settle_tokens(state,selected,&selected_epoch,usage.as_ref(),config.daemon_max_tokens,
                                status=="returned"))?;
                        accounting_step(state,"usage_totals",|state|record_queue_usage(state,selected,usage.as_ref()))?;
                        let job = state["jobs"]
                            .as_array_mut()
                            .unwrap()
                            .iter_mut()
                            .find(|j| j["id"] == selected)
                            .unwrap();
                        job["status"] = json!(status);
                        if let Some(reason)=broker_budget_stopped {
                            job["agent_outcome"] = json!("partial");
                            job["agent_reason"] = json!(reason);
                        } else if token_budget_stopped && status=="returned" {
                            // The worker exits cleanly with a partial record; keep that visible.
                            job["agent_outcome"] = json!("partial");
                            job["agent_reason"] = json!("token_budget_exhausted");
                        }
                        if let Some(usage)=&usage {job["usage"]=usage.clone();}
                        job["ended_at"] = json!(now());
                        if status != "returned" {
                            job["effects_may_have_occurred"] = json!(true);
                        }
                        if !job["cancel_requested_at"].is_null() && status=="returned" {
                            job["cancel_outcome"]=json!("requested_too_late; returned result retained");
                        }
                        if (job["pipeline_start"].is_object() || job["pipeline_resume"].is_string()) && let Ok((text,_))=&result {
                            job["pipeline_outcome"]=parse(text.as_bytes()).ok().and_then(|v|v["status"].as_str().map(str::to_owned)).map_or(json!("unknown"),|status|json!(status));
                        }
                        if (job["harness_start"].is_object() || job["harness_resume"].is_string()) && let Ok((text,_))=&result {
                            let summary=parse(text.as_bytes()).unwrap_or(Value::Null);
                            job["harness_outcome"]=summary["status"].as_str().map_or(json!("unknown"),|status|json!(status));
                            if let Some(accepted)=summary["accepted"].as_bool() {job["harness_accepted"]=json!(accepted);}
                            if let Some(status)=summary["deployment"]["status"].as_str() {job["harness_deployment_outcome"]=json!(status);}
                            if let Some(path)=summary["deployment"]["pipeline_report"].as_str().filter(|path|pipeline_report_path(path)) {job["harness_deployment_report"]=json!(path);}
                        }
                        if job["repair_start"].is_object() && let Ok((text,_))=&result {
                            let summary=parse(text.as_bytes()).unwrap_or(Value::Null);
                            job["repair_chain_outcome"]=summary["status"].as_str()
                                .map_or(json!("unknown"),|status|json!(status));
                            if summary["status"]=="plan_ready"
                                && let Some(reason)=repair_effects_reason(&summary["confined_effects_reason"]) {
                                job["repair_effects_reason"]=json!(reason);
                            }
                            if let Some(path)=summary["suffix_report"].as_str().filter(|path|pipeline_report_path(path))
                                && let Some(outcome)=summary["suffix_status"].as_str().filter(|value|value.len()<=32)
                                && summary["confined_effects_verified"]==true
                                && job["pipeline_reports"].as_array().is_some_and(|reports|reports.iter().any(|report|report==path)) {
                                    job["repair_suffix_report"]=json!(path);
                                    job["repair_suffix_outcome"]=json!(outcome);
                                    job["repair_confined_effects_verified"]=json!(true);
                            }
                        }
                        match result {
                            Ok((ref text,_)) => job["response"] = json!(bounded(text)),
                            Err(ref e) => job["error"] = json!(bounded(&e.to_string())),
                        }
                        goal::settle(job,goal_claim.as_ref(),usage.as_ref(),now())?;
                        Ok((job["pipeline_outcome"].clone(),job["status"].clone()))
                    })?;
                    emit(json!({"type":"daemon_job","id":selected,"status":published_status,"pipeline_outcome":pipeline_outcome}));
                    // A returned worker may have left an unresolved executor intent.
                    // Reconcile it before claiming another job, even after failure.
                    recovered = false;
                }
                if waiting_for_workspace { 1 } else { delay }
            } else if owner.is_some() {
                5
            } else {
                1
            };
            Ok(delay)
        })();
        let delay = match cycle {
            Ok(delay) => delay,
            Err(error) if error.is::<LeaseLost>() => {
                // Let the normal acquisition path obtain a fresh generation and reconcile
                // any running record. Old fences remain invalid across this transition.
                drop(owner.take());
                recovered = false;
                emit(json!({"type":"daemon_lease_lost","error":error.to_string()}));
                1
            }
            Err(error) => return Err(error),
        };
        if args.daemon_wakes != 0 && wakes >= args.daemon_wakes {
            break;
        }
        wait(delay);
    }
    emit(json!({"type":"daemon_stopped"}));
    Ok(())
}

#[cfg(test)]
mod tests;
