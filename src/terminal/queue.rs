//! Starting and attaching the queue parent, and submitting from the TUI.
use super::*;

pub(crate) fn queue_parent_ready(status: &Value, expected: &str) -> Result<bool> {
    crate::daemon::parent_submission_ready(status, expected, false)
}

pub(super) fn stop_queue_start(child: Child) {
    let mut process=Process{child,stopping:None,escalated:false,
        failure_reason:Arc::new(Mutex::new(None)),temporary_directory:None,turn_handoff:None,ask_input:None};
    process.stop();
}

pub(crate) fn ensure_queue_parent(args: &Args, config: &Config, queue: &crate::daemon::WebQueue) -> Result<bool> {
    ensure_queue_parent_with_workspace(args, config, queue, false)
}

pub(crate) struct QueueParentRecovery {
    pub(super) handle: Option<JoinHandle<Result<()>>>,
    pub(super) retry_after: Instant,
    pub(super) failures: u32,
    pub(super) last_started: Option<Instant>,
}

impl QueueParentRecovery {
    pub(crate) fn new() -> Self {
        Self { handle: None, retry_after: Instant::now(), failures: 0, last_started: None }
    }

    pub(crate) fn starting(&self) -> bool { self.handle.is_some() }

    pub(super) fn delay_after_failure(&mut self) {
        self.failures = self.failures.saturating_add(1);
        let delay = 2u64.saturating_pow(self.failures.min(5)).min(60);
        self.retry_after = Instant::now() + Duration::from_secs(delay);
    }

    pub(crate) fn poll(&mut self, args: &Args, config: &Config,
        queue: Option<&crate::daemon::WebQueue>) -> Option<Result<()>> {
        if self.handle.as_ref().is_some_and(JoinHandle::is_finished) {
            let result = self.handle.take().unwrap().join()
                .unwrap_or_else(|_| Err(crate::err!("queue recovery thread panicked")));
            match &result {
                Ok(()) => self.last_started = Some(Instant::now()),
                Err(_) => self.delay_after_failure(),
            }
            return Some(result);
        }
        if self.handle.is_some() || Instant::now() < self.retry_after
            || !args.queue_autostart || args.read_only || !args.allow_exec {
            return None;
        }
        self.retry_after = Instant::now() + Duration::from_secs(2);
        let queue = queue?;
        let ready = (|| -> Result<bool> {
            if queue.status()?["owner_active"] == true {
                if self.last_started.is_some_and(|started| started.elapsed() >= Duration::from_secs(30)) {
                    self.last_started = None;
                    self.failures = 0;
                }
                return Ok(false);
            }
            let identity = crate::daemon::policy_identity(args, config)?;
            queue.has_queued_for_policy(&identity)
        })();
        match ready {
            Ok(true) => {
                if let Some(started) = self.last_started.take() {
                    if started.elapsed() < Duration::from_secs(30) {
                        self.delay_after_failure();
                        return None;
                    }
                    self.failures = 0;
                }
            },
            Ok(false) => return None,
            Err(error) => {
                self.delay_after_failure();
                return Some(Err(error));
            },
        }
        let args = args.clone();
        let config = config.clone();
        self.handle = Some(std::thread::spawn(move || {
            let path = args.web_queue.as_ref().context("queue path missing")?;
            let queue = crate::daemon::WebQueue::open(path, &args.root,
                args.queue_workspace_id.as_deref())?;
            ensure_queue_parent(&args, &config, &queue)?;
            Ok(())
        }));
        None
    }
}

pub(super) fn ensure_queue_parent_with_workspace(args: &Args, config: &Config, queue: &crate::daemon::WebQueue,
    worker_holds_workspace: bool) -> Result<bool> {
    let expected = crate::daemon::policy_identity(args, config)?;
    let status = queue.status()?;
    if crate::daemon::parent_submission_ready(&status, &expected, worker_holds_workspace)? { return Ok(false); }
    let start_lock = queue.start_lock()?;
    let acquired = if status["owner_active"] == true { false } else { match start_lock.try_lock() {
        Ok(()) => true,
        Err(std::fs::TryLockError::WouldBlock) => false,
        Err(std::fs::TryLockError::Error(error)) => return Err(error.into()),
    }};
    let prior_owner = if acquired { Some(queue.status()?) } else { None };
    if let Some(prior) = prior_owner.filter(|row| row["owner_active"] != true) {
        let previous_generation = prior["owner_generation"].as_u64().unwrap_or(0);
        let directory = args.web_queue.as_ref().context("queue path missing")?.canonicalize()?;
        let mut command = crate::spawn::agent(args.access,crate::config::Access::Hermetic)?;
        command.arg("--daemon").arg(directory).arg("--root").arg(&args.root)
            .stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null());
        if let Some(id)=&args.queue_workspace_id {command.arg("--queue-workspace-id").arg(id);}
        if let Some(id)=&args.queue_node_id {command.arg("--queue-node-id").arg(id);}
        // The queue parent must outlive the TUI's controlling terminal.
        unsafe {
            command.pre_exec(|| {
                if libc::setsid() < 0 { return Err(io::Error::last_os_error()); }
                Ok(())
            });
        }
        if let Some(config) = &args.config { command.arg("--config").arg(config); }
        if let Some(fixture) = &args.fixture { command.arg("--fixture").arg(fixture); }
        if let Some(model) = &args.model { command.arg("--model").arg(model); }
        if let Some(base) = &args.base_url { command.arg("--base-url").arg(base); }
        if args.read_only { command.arg("--read-only"); }
        if !args.allow_exec { command.arg("--no-exec"); }
        if let Some(flow) = &args.flow { command.arg("--flow").arg(flow); }
        if let Some(policy) = &args.daemon_policy { command.arg("--daemon-policy").arg(policy); }
        if let Some(directory) = &args.lua_dir { command.arg("--lua-dir").arg(directory); }
        if let Some(validator) = &args.candidate_validator {
            command.arg("--candidate-validator").arg(validator);
        }
        if let Some(plugin) = &args.live_plugin { command.arg("--live-plugin").arg(plugin); }
        if let Some(extensions) = &args.extensions {
            command.arg("--extensions").arg(extensions.join(","));
        }
        for plugin in &args.plugin { command.arg("--plugin").arg(plugin); }
        let mut child = command.spawn()?;
        let deadline=Instant::now()+Duration::from_secs(10);
        while Instant::now()<deadline {
            let status = match queue.status() {
                Ok(status)=>status,
                Err(error)=>{stop_queue_start(child);return Err(error);},
            };
            // A new process can hold the lock while the dead owner's lease and
            // ready record are still visible. Validate the successor's policy.
            let successor = status["owner_generation"].as_u64().is_some_and(|g| g > previous_generation);
            let ready = successor && match crate::daemon::parent_submission_ready(&status, &expected, worker_holds_workspace) {
                Ok(ready) => ready,
                Err(error) => {
                    stop_queue_start(child);
                    return Err(error);
                }
            };
            if ready {
                std::thread::spawn(move || { let _ = child.wait(); });
                return Ok(true);
            }
            match child.try_wait() {
                Ok(Some(status))=>bail!("queue parent exited before it became ready: {status}"),
                Ok(None)=>{},
                Err(error)=>{stop_queue_start(child);return Err(error.into());},
            }
            std::thread::sleep(Duration::from_millis(50));
        }
        stop_queue_start(child);
    } else {
        let deadline=Instant::now()+Duration::from_secs(10);
        while Instant::now()<deadline {
            let status = queue.status()?;
            if crate::daemon::parent_submission_ready(&status, &expected, worker_holds_workspace)? { return Ok(false); }
            std::thread::sleep(Duration::from_millis(50));
        }
    }
    bail!("queue parent did not become ready; inspect /jobs")
}

#[cfg(test)]
pub(super) use crate::interactive::queue::queue_command_parts;

pub(super) fn start_submitted_queue_job(args:&Args,config:&Config,queue:&crate::daemon::WebQueue,
    log:&mut VecDeque<LogLine>,id:&str) {
    if args.queue_autostart
        && let Err(error)=ensure_queue_parent(args,config,queue) {
        push(log,format!("ジョブ {id} は保存済みですが、親を起動できませんでした: {error}。/jobs で状態を確認してください。"));
    }
}

pub(super) fn submit_queue_command(command:&str,args:&Args,config:&Config,
    queue:Option<&crate::daemon::WebQueue>,log:&mut VecDeque<LogLine>,
    watched_jobs:&mut BTreeSet<String>,start_parent:bool) -> bool {
    if !command.starts_with("/queue ") {return false;}
    match crate::interactive::queue::enqueue(command, args, config, queue) {
        Ok((id, message)) => {
            push(log, message);
            if start_parent && let Some(queue) = queue { start_submitted_queue_job(args, config, queue, log, &id); }
            watched_jobs.insert(id);
            true
        }
        Err(error) => { push(log, error.to_string()); false }
    }
}

pub(super) fn private_queue_dir(path: &Path) -> Result<()> {
    match fs::DirBuilder::new().mode(0o700).create(path) {
        Ok(()) => {},
        Err(error) if error.kind() == io::ErrorKind::AlreadyExists => {},
        Err(error) => return Err(error.into()),
    }
    let metadata = fs::symlink_metadata(path)?;
    if !metadata.is_dir() || metadata.file_type().is_symlink()
        || metadata.uid() != unsafe { libc::geteuid() } || metadata.mode() & 0o077 != 0 {
        crate::bail!("default queue directory must be private and owned by this user");
    }
    Ok(())
}

pub(crate) fn default_queue_path(root: &Path) -> Result<PathBuf> {
    let home = PathBuf::from(std::env::var_os("HOME").context("HOME is required for the default queue")?).canonicalize()?;
    let base = home.join(".hrns");
    let queues = base.join("queues");
    let digest = Sha256::digest(root.as_os_str().as_bytes());
    let path = queues.join(format!("{digest:x}"));
    if path.starts_with(root) {
        crate::bail!("default queue would be inside the workspace; use --queue DIR outside it");
    }
    private_queue_dir(&base)?;
    private_queue_dir(&queues)?;
    private_queue_dir(&path)?;
    Ok(path)
}

/// Supply bounded parent information without replacing the original goal.
pub(super) fn submit_goal_note(command:&str, queue:Option<&crate::daemon::WebQueue>,
    log:&mut VecDeque<LogLine>)->bool {
    let result = crate::interactive::queue::note(command, queue);
    match result {Ok(message)=>{push(log,message);true},Err(error)=>{push(log,format!("追加情報を保存できませんでした: {error}"));false}}
}
