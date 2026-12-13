//! Parent-owned, per-command Docker execution for declared-file children.
//! Docker is a task tool; no Python service or credentials enter the container.
use crate::{
    error::{Context, Result},
    workspace::Workspace,
};
use serde_json::{Value, json};
use std::{
    cell::Cell,
    fs,
    os::unix::process::CommandExt,
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    sync::atomic::{AtomicBool, Ordering},
    thread,
    time::{Duration, Instant},
};

// Opt-in parent diagnostics contain fixed phase names and durations only.
// No argv, paths, command output or credentials enter the timing record.
struct ExecutionTiming(Option<(Instant, &'static str, Vec<(&'static str, u64)>, bool)>);
impl ExecutionTiming {
    fn new(enabled: bool) -> Self {
        Self(enabled.then(|| (Instant::now(), "prepare", Vec::new(), false)))
    }
    fn phase(&mut self, next: &'static str) {
        if let Some((mark, name, phases, _)) = &mut self.0 {
            let now = Instant::now();
            phases.push((*name, now.duration_since(*mark).as_micros().min(u64::MAX as u128) as u64));
            *mark = now;
            *name = next;
        }
    }
    fn finish(&mut self) -> Option<Value> {
        self.phase("end");
        self.0.take().map(|(_, _, phases, returned)| json!({
            "type":"native_executor_timing","version":1,
            "transaction_completed":returned,
            "phases_us":phases.iter().map(|(phase, us)| json!({"phase":phase,"elapsed_us":us})).collect::<Vec<_>>()
        }))
    }
}
impl Drop for ExecutionTiming {
    fn drop(&mut self) {
        if let Some(record) = self.finish() { eprintln!("{record}"); }
    }
}

static CLEANUP: AtomicBool = AtomicBool::new(false);
const PROFILE: &[u8] = include_bytes!("../control/vendor/moby-profiles/seccomp.json");
fn preflight_failure(reason: &str) -> Value {
    json!({"exit_code":125,"stdout":"","stderr":reason,
        "truncated":false,"timed_out":false,"preflight_no_effect":true})
}
// Check the parent-provisioned tmpfs before a user command starts.
const WORKSPACE_QUOTA_GUARD: &str = r#"limit=$1; inodes=$2; shift 2
check_workspace() {
  /bin/busybox awk '$5 ~ /^\/workspace\// && $5 != "/workspace/.hrns" { bad=1 } END { exit bad }' /proc/self/mountinfo || return 1
  stats=$(/bin/busybox stat -f -c '%T %S %b %c' /workspace) || return 1
  set -- $stats
  [ "$#" -eq 4 ] && [ "$1" = tmpfs ] || return 1
  for number in "$2" "$3" "$4"; do
    case "$number" in ''|*[!0-9]*) return 1;; esac
  done
  [ "$2" -ge 1 ] && [ "$2" -le "$limit" ] &&
    [ "$3" -ge 1 ] && [ "$3" -le "$((limit / $2))" ] &&
    [ "$4" -ge 1 ] && [ "$4" -le "$inodes" ]
}
check_workspace || { printf 'workspace quota unavailable\n' >&2; exit 125; }
exec "$@"
"#;

// Only trusted Rust control paths construct this client. Task argv is passed
// after Docker's container command, never as the host executable.
struct Client {
    root: PathBuf,
    commands: Cell<usize>,
    timeout_secs: u64,
    program: String,
    endpoint: String,
}
impl Client {
    fn new(program: &Path, root: &Path, timeout: u64, endpoint: Option<&str>) -> Result<Self> {
        Self::new_checked(program, root, timeout, endpoint, &|| Ok(()))
    }
    fn new_checked(program: &Path, root: &Path, timeout: u64, endpoint: Option<&str>,
        check: &dyn Fn() -> Result<()>) -> Result<Self> {
        let mut client = Self {
            program: program.to_string_lossy().into_owned(),
            endpoint: String::new(),
            root: root.to_owned(),
            commands: Cell::new(0),
            timeout_secs: timeout.max(15),
        };
        let endpoint = if let Some(endpoint) = endpoint {
            endpoint.to_owned()
        } else {
            let result = client.command_checked(
                &[
                    "context",
                    "inspect",
                    "--format",
                    "{{.Endpoints.docker.Host}}",
                ],
                10, check,
            )?;
            if result["exit_code"] != 0
                || result["truncated"] != false
                || result["timed_out"] != false
            {
                bail!("Docker endpoint unavailable");
            }
            result["stdout"].as_str().unwrap_or("").trim().to_owned()
        };
        if !crate::execution_journal::valid_endpoint(&endpoint) {
            bail!("native Docker requires a local Unix socket endpoint");
        }
        client.endpoint = endpoint;
        Ok(client)
    }
    fn arguments(&self, args: &[&str]) -> Vec<String> {
        let mut argv = vec![self.program.clone()];
        if !self.endpoint.is_empty() {
            argv.extend(["--host".into(), self.endpoint.clone()]);
        }
        argv.extend(args.iter().map(|s| s.to_string()));
        argv
    }
    fn host_command(&self, args: &[&str]) -> Command {
        let argv = self.arguments(args);
        let mut command = Command::new(&self.program);
        command.args(&argv[1..]).env_clear().current_dir(&self.root)
            .stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::piped())
            .process_group(0);
        command.env("PATH", std::env::var_os("PATH").filter(|value| !value.is_empty())
            .unwrap_or_else(|| "/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin".into()));
        for key in ["HOME", "LANG", "LC_ALL", "TMPDIR", "TERM"] {
            if let Some(value) = std::env::var_os(key) { command.env(key, value); }
        }
        command
    }
    fn command_with_output(&self, args: &[&str], seconds: u64, output_limit: usize,
        cancelled: &AtomicBool, on_output: &mut dyn FnMut(&str, &[u8]) -> Result<()>) -> Result<Value> {
        if self.commands.get() >= crate::task::MAX_EFFECTS { bail!("shared command budget exhausted"); }
        self.commands.set(self.commands.get() + 1);
        crate::workspace::run_command(self.host_command(args), seconds.clamp(1, self.timeout_secs),
            output_limit, cancelled, on_output)
    }
    fn command(&self, args: &[&str], seconds: u64) -> Result<Value> {
        self.command_with_output(args, seconds, 65536, &CLEANUP, &mut |_, _| Ok(()))
    }
    fn command_checked(&self, args: &[&str], seconds: u64, check: &dyn Fn() -> Result<()>) -> Result<Value> {
        if self.commands.get() >= crate::task::MAX_EFFECTS { bail!("shared command budget exhausted"); }
        self.commands.set(self.commands.get() + 1);
        crate::workspace::run_command_checked(self.host_command(args), seconds.clamp(1, self.timeout_secs),
            65536, &CLEANUP, &mut |_, _| Ok(()), check)
    }
    fn transfer(
        &self,
        args: &[&str],
        input: Option<&Path>,
        output: &Path,
        max_output: u64,
        seconds: u64,
        cancelled: &AtomicBool,
    ) -> Result<()> {
        let output_file = fs::File::create(output)?;
        let error_path = output.with_extension("stderr");
        let error_file = fs::File::create(&error_path)?;
        let mut command = self.host_command(args);
        command.stdin(match input {Some(path) => Stdio::from(fs::File::open(path)?),None => Stdio::null()})
            .stdout(Stdio::from(output_file)).stderr(Stdio::from(error_file));
        let mut child = crate::supervisor::Guard(command.spawn().context("starting Docker transfer")?,false);
        let start = Instant::now();
        let status = loop {
            let too_large = fs::metadata(output)?.len() > max_output
                || fs::metadata(&error_path)?.len() > 65536;
            if too_large || cancelled.load(Ordering::Relaxed) || start.elapsed() >= Duration::from_secs(seconds) {
                bail!("Docker transfer exceeded its time, output, or cancellation bound");
            }
            if let Some(status) = child.0.try_wait()? {break status;}
            thread::sleep(Duration::from_millis(10));
        };
        child.1 = true;
        if !status.success() || fs::metadata(output)?.len() > max_output
            || fs::metadata(&error_path)?.len() > 65536 {
            bail!("Docker transfer did not complete within bounds");
        }
        fs::File::open(output)?.sync_all()?;
        Ok(())
    }
    fn daemon(&self) -> Result<String> {
        self.daemon_checked(&|| Ok(()))
    }
    fn daemon_checked(&self, check: &dyn Fn() -> Result<()>) -> Result<String> {
        let result = self.command_checked(&["info", "--format", "{{.ID}}"], 10, check)?;
        let id = result["stdout"].as_str().unwrap_or("").trim();
        if result["exit_code"] != 0
            || result["timed_out"] != false
            || result["truncated"] != false
            || id.is_empty()
            || id.len() > 128
            || id.chars().any(char::is_whitespace)
        {
            bail!("Docker daemon identity unavailable");
        }
        Ok(id.to_owned())
    }
    fn remove_owned(&self, record: &Value) -> Result<&'static str> {
        if self.daemon()? != record["daemon"].as_str().unwrap_or("") {
            bail!("Docker daemon changed; executor recovery unresolved");
        }
        let target = record
            .get("id")
            .unwrap_or(&record["container"])
            .as_str()
            .unwrap();
        let inspected = self.command(
            &[
                "container",
                "inspect",
                "--format",
                "{{.Id}} {{index .Config.Labels \"io.hrns.native.owner\"}}",
                target,
            ],
            10,
        )?;
        if inspected["timed_out"] != false || inspected["truncated"] != false {
            bail!("Docker ownership inspection incomplete");
        }
        if inspected["exit_code"] != 0 {
            // Only an acknowledged creation rules out a late create. An absent
            // named container during an in-flight create is not recovery proof.
            if let Some(id) = record.get("id").and_then(Value::as_str) {
                let absent = self.command(
                    &[
                        "ps",
                        "-a",
                        "--no-trunc",
                        "--filter",
                        &format!("id={id}"),
                        "--format",
                        "{{.ID}}",
                    ],
                    10,
                )?;
                if absent["exit_code"] == 0
                    && absent["timed_out"] == false
                    && absent["truncated"] == false
                    && absent["stdout"]
                        .as_str()
                        .unwrap_or("not empty")
                        .trim()
                        .is_empty()
                {
                    return Ok("already_absent_after_acknowledged_create");
                }
            }
            bail!("Docker executor ownership or creation unresolved");
        }
        let identity: Vec<_> = inspected["stdout"]
            .as_str()
            .unwrap_or("")
            .split_whitespace()
            .collect();
        if identity.len() != 2
            || identity[1] != record["owner"].as_str().unwrap()
            || identity[0].len() != 64
            || !identity[0].bytes().all(|c| c.is_ascii_hexdigit())
            || record
                .get("id")
                .is_some_and(|id| id.as_str() != Some(identity[0]))
        {
            bail!("Docker executor ownership mismatch; container not removed");
        }
        let removed = self.command(&["rm", "--force", identity[0]], 10)?;
        if removed["exit_code"] != 0 || removed["timed_out"] != false {
            bail!("Docker cleanup unconfirmed");
        }
        Ok("removed_owned_container")
    }
}
struct Container<'a> {
    client: Client,
    journal: &'a crate::execution_journal::Journal,
    record: Value,
    removed: bool,
}
impl Container<'_> {
    fn cleanup_only(&mut self) -> Result<()> {
        self.client.remove_owned(&self.record)?;
        self.removed = true;
        Ok(())
    }
    fn mark_complete(&mut self) -> Result<()> {
        self.record["status"] = json!("removed");
        self.journal.save(&self.record)
    }
    fn remove(&mut self) -> Result<()> {
        self.cleanup_only()?;
        self.mark_complete()
    }
}
impl Drop for Container<'_> {
    fn drop(&mut self) {
        if !self.removed {
            if self.record.get("stage").is_some() {
                let _ = self.cleanup_only();
            } else {
                let _ = self.remove();
            }
        }
    }
}

pub fn recover(
    journal: &crate::execution_journal::Journal,
    config: &Value,
    root: &Path,
) -> Result<Option<Value>> {
    let Some(mut record) = journal.load()? else {
        return Ok(None);
    };
    if record["status"] == "removed" {
        // An idle daemon may have performed cleanup before a worker starts.
        // Preserve its unknown-outcome notice for subsequent model context.
        return Ok(record
            .get("last_recovery")
            .filter(|v| !v.is_null())
            .cloned());
    }
    let program = PathBuf::from(
        config["program"]
            .as_str()
            .unwrap_or(record["program"].as_str().unwrap()),
    )
    .canonicalize()?;
    if program.starts_with(root) || program.to_str() != record["program"].as_str() {
        bail!("Docker recovery program differs from the recorded trusted program");
    }
    let directory = crate::supervisor::scoped::Directory::new()?;
    let client = Client::new(&program, &directory.0, 15, record["endpoint"].as_str())?;
    let evidence = client.remove_owned(&record)?;
    if let Some(scratch) = record.get("scratch").and_then(Value::as_str)
        && let Err(error) = crate::docker_stage::Stage::discard_recorded(Path::new(scratch)) {
            match fs::symlink_metadata(scratch) {
                Err(missing) if missing.kind()==std::io::ErrorKind::NotFound => (),
                _ => return Err(error),
            }
    }
    let writeback_started = record["phase"] == "writeback";
    let notice = json!({"container":record["container"],"workspace":record["workspace"],
        "previous_phase":record["phase"],"cleanup_confirmed":true,"cleanup_evidence":evidence,
        "command_outcome":"unknown","automatic_replay":false,
        "stage":record.get("stage").cloned().unwrap_or(Value::Null),
        "workspace_writeback":if writeback_started {"unknown"} else {"not_started"}});
    if record.get("stage").is_some() {
        if !writeback_started {
            let path = Path::new(record["stage"].as_str().unwrap());
            crate::docker_stage::Stage::discard_recorded(path)?;
            record.as_object_mut().unwrap().remove("stage");
            record["status"] = json!("removed");
        }
        record["last_recovery"] = notice.clone();
        journal.save(&record)?;
        return Ok(Some(notice));
    }
    record["status"] = json!("removed");
    record["last_recovery"] = notice.clone();
    journal.save(&record)?;
    Ok(Some(notice))
}

fn create_args(
    image: &str,
    root: &Path,
    name: &str,
    profile: &Path,
    (uid, gid): (u32, u32),
    (timeout, browser, quota, memory_mib): (u64, bool, Option<(u64, u64)>, u64),
    argv: &[String],
) -> Result<Vec<String>> {
    let root = root
        .to_str()
        .context("Docker workspace path must be UTF-8")?;
    if root.chars().any(|c| c == ',' || c.is_control()) || uid == 0 || gid == 0 {
        bail!("Docker workspace requires a non-root owner and a valid mount path");
    }
    if !(16..=crate::config::MAX_DOCKER_MEMORY_MIB).contains(&memory_mib) { bail!("invalid native Docker memory limit"); }
    let mut args: Vec<String> = [
        "create",
        "--name",
        name,
        "--pull",
        "never",
        "--network",
        "none",
        "--init",
        "--read-only",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges:true",
        "--pids-limit",
        if browser { "256" } else { "64" },
        "--cpus",
        "1",
        "--ulimit",
        "nofile=256:256",
        "--ulimit",
        "core=0:0",
        "--log-driver",
        "none",
        "--no-healthcheck",
        "--env",
        "HOME=/tmp",
        "--env",
        "TMPDIR=/tmp",
        "--tmpfs",
        if browser {
            "/tmp:rw,nosuid,nodev,noexec,size=128m,mode=1777"
        } else {
            "/tmp:rw,nosuid,nodev,noexec,size=16m,mode=1777"
        },
    ]
    .into_iter()
    .map(str::to_owned)
    .collect();
    // Browser communicates through its pinned DevTools pipe and does not use
    // workspace files. Avoid a bind entirely: Docker Desktop can stall when a
    // bind is combined even with the separate /tmp tmpfs.
    args.extend(["--workdir".into(),if browser {"/tmp"} else {"/workspace"}.into()]);
    if !browser {
        let (mib,inodes) = quota.unwrap_or((crate::docker_stage::DEFAULT_STAGE_BYTES / (1024*1024),4096));
        if !(1..=crate::config::MAX_DOCKER_WORKSPACE_MIB).contains(&mib) || !(16..=1_048_576).contains(&inodes) {
            bail!("invalid native Docker workspace quota");
        }
        args.extend(["--tmpfs".into(),format!("/workspace:rw,exec,nosuid,nodev,size={mib}m,nr_inodes={inodes},mode=1777")]);
    }
    args.extend(["--memory".into(),format!("{memory_mib}m"),"--memory-swap".into(),format!("{memory_mib}m")]);
    if browser {
        args.push("--interactive".into());
    }
    args.extend(["--security-opt".into(),format!("seccomp={}", profile.display()),
        "--user".into(),format!("{uid}:{gid}")]);
    let _ = root;
    // Docker config may inject proxy credentials even with no forwarded host env.
    for key in [
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "FTP_PROXY",
        "NO_PROXY",
        "ALL_PROXY",
    ] {
        args.extend([
            "--env".into(),
            format!("{key}="),
            "--env".into(),
            format!("{}=", key.to_lowercase()),
        ]);
    }
    args.extend(["--entrypoint".into(),"/bin/busybox".into(),image.into(),
        "timeout".into(),"-s".into(),"KILL".into(),
        if browser {timeout} else {timeout.saturating_add(60)}.to_string()]);
    if browser {args.extend_from_slice(argv);} else {
        args.extend(["/bin/busybox".into(),"sleep".into(),timeout.saturating_add(60).to_string()]);
    }
    Ok(args)
}

fn configured_quota(config: &Value) -> Result<(u64,u64)> {
    let (mib,inodes) = config.get("workspace_quota").map(|value| -> Result<(u64,u64)> {
        Ok((value["mib"].as_u64().context("invalid workspace quota mib")?,
            value["inodes"].as_u64().context("invalid workspace quota inodes")?))
    }).transpose()?.unwrap_or((crate::docker_stage::DEFAULT_STAGE_BYTES / (1024*1024),4096));
    if !(1..=crate::config::MAX_DOCKER_WORKSPACE_MIB).contains(&mib) || !(16..=1_048_576).contains(&inodes) {
        bail!("invalid native Docker workspace quota");
    }
    Ok((mib,inodes))
}

pub fn execute(
    config: &Value,
    image: &str,
    workspace: &Workspace,
    argv: Vec<String>,
    timeout: u64,
    output_limit: usize,
    journal: &crate::execution_journal::Journal,
) -> Result<Value> {
    execute_with_output(config,image,workspace,argv,timeout,output_limit,journal,&mut |_,_|Ok(()))
}

#[allow(clippy::too_many_arguments)]
pub fn execute_with_output(
    config: &Value,
    image: &str,
    workspace: &Workspace,
    argv: Vec<String>,
    timeout: u64,
    output_limit: usize,
    journal: &crate::execution_journal::Journal,
    on_output: &mut dyn FnMut(&str, &[u8]) -> Result<()>,
) -> Result<Value> {
    execute_with_owner(config,image,workspace,argv,timeout,output_limit,journal,on_output,&||Ok(()))
}

#[allow(clippy::too_many_arguments)]
pub fn execute_with_owner(
    config: &Value,
    image: &str,
    workspace: &Workspace,
    argv: Vec<String>,
    timeout: u64,
    output_limit: usize,
    journal: &crate::execution_journal::Journal,
    on_output: &mut dyn FnMut(&str, &[u8]) -> Result<()>,
    check_owner: &dyn Fn() -> Result<()>,
) -> Result<Value> {
    execute_inner(
        config,
        image,
        workspace,
        argv,
        (timeout, output_limit, false),
        journal,
        None,
        on_output,
        check_owner,
    )
}

type BrowserHandler<'a> = dyn FnMut(&mut Child) -> Result<Value> + 'a;

pub fn browser_with_owner(
    config: &Value,
    workspace: &Workspace,
    argv: Vec<String>,
    (timeout, computer): (u64, bool),
    journal: &crate::execution_journal::Journal,
    handler: &mut BrowserHandler<'_>,
    check_owner: &dyn Fn() -> Result<()>,
) -> Result<Value> {
    let image = config["browser"]["image"]
        .as_str()
        .context("browser image not configured")?;
    execute_inner(
        config,
        image,
        workspace,
        argv,
        (timeout, 65536, computer),
        journal,
        Some(handler),
        &mut |_,_|Ok(()),
        check_owner,
    )
}

#[allow(clippy::too_many_arguments)]
fn execute_inner(
    config: &Value,
    image: &str,
    workspace: &Workspace,
    argv: Vec<String>,
    (timeout, output_limit, computer): (u64, usize, bool),
    journal: &crate::execution_journal::Journal,
    mut handler: Option<&mut BrowserHandler<'_>>,
    on_output: &mut dyn FnMut(&str, &[u8]) -> Result<()>,
    check_owner: &dyn Fn() -> Result<()>,
) -> Result<Value> {
    if workspace.read_only || !workspace.allow_exec || workspace.cancelled.load(Ordering::Relaxed) {
        bail!("native Docker execution disabled or cancelled");
    }
    if argv.is_empty()
        || argv.len() > 128
        || argv.iter().any(|s| s.contains('\0'))
        || argv.iter().map(String::len).sum::<usize>() > 32768
        || timeout == 0
        || timeout > if computer { 1800 } else { workspace.timeout_secs }
        || output_limit == 0
        || output_limit > 65536
    {
        bail!("invalid native Docker command bounds");
    }
    if !config["images"]
        .as_array()
        .is_some_and(|images| images.contains(&json!(image)))
    {
        bail!("Docker image not configured by parent");
    }
    if workspace.commands.get() >= crate::task::MAX_EFFECTS {
        bail!("shared command budget exhausted");
    }
    let program = PathBuf::from(
        config["program"]
            .as_str()
            .context("Docker program missing")?,
    )
    .canonicalize()?;
    if program.starts_with(&workspace.root) {
        bail!("Docker program must be outside writable workspace");
    }
    let mut timing=ExecutionTiming::new(std::env::var("HRNS_EXECUTOR_TIMING").as_deref()==Ok("1"));
    let directory = crate::supervisor::scoped::Directory::new()?;
    let profile = directory.0.join("seccomp.json");
    fs::write(&profile, PROFILE)?;
    let quota = if handler.is_none() {Some(configured_quota(config)?)} else {None};
    let mut stage = if handler.is_none() {
        Some(crate::docker_stage::Stage::new(&workspace.root,workspace.cancelled,
            quota.unwrap().0*1024*1024, quota.unwrap().1 as usize)?)
    } else {None};
    let name = format!(
        "hrns-native-{}-{}",
        std::process::id(),
        directory.0.file_name().unwrap().to_string_lossy()
    );
    let mut args = create_args(
        image,
        if handler.is_some() {
            &directory.0
        } else {
            &workspace.root
        },
        &name,
        &profile,
        (unsafe { libc::geteuid() }, unsafe { libc::getegid() }),
        (timeout, handler.is_some(), quota,
            config.get("memory_mib").map(|value| value.as_u64().context("invalid Docker memory limit")).transpose()?.unwrap_or(512)),
        &argv,
    )?;
    workspace.commands.set(workspace.commands.get() + 1);
    timing.phase("preflight");
    let check_setup: &dyn Fn() -> Result<()> = if computer { check_owner } else { &|| Ok(()) };
    let client = Client::new_checked(&program, &directory.0, timeout.saturating_add(5), None, check_setup)?;
    let daemon = match client.daemon_checked(check_setup) {
        Ok(daemon) => daemon,
        Err(_) => {
            check_setup()?;
            // No container has been created, so the requested command has no
            // uncertain effects. Let the child report a failed tool result.
            return Ok(preflight_failure("Docker daemon identity unavailable; command not started"));
        }
    };
    let installed = client.command_checked(&["image", "inspect", "--format", "{{.Id}}", image], 10, check_setup)?;
    if installed["exit_code"] != 0
        || installed["timed_out"] != false
        || installed["truncated"] != false
        || installed["stdout"].as_str().unwrap_or("").trim() != image
    {
        return Ok(preflight_failure("configured Docker image unavailable; command not started"));
    }
    let owner = crate::execution_journal::owner()?;
    let mut record = journal.begin(
        &client.program,
        &client.endpoint,
        &daemon,
        &name,
        &owner,
        if handler.is_some() {
            &directory.0
        } else {
            &workspace.root
        },
    )?;
    record["scratch"] = json!(directory.0);
    if let Some(stage) = stage.as_ref() {record["stage"] = json!(stage.recorded_path());}
    journal.save(&record)?;
    args.splice(
        1..1,
        ["--label".into(), format!("io.hrns.native.owner={owner}")],
    );
    let mut container = Container {
        client,
        journal,
        record,
        removed: false,
    };
    let result = (|| -> Result<Value> {
        check_owner()?;
        timing.phase("create");
        let created = match container.client.command_checked(&args.iter().map(String::as_str).collect::<Vec<_>>(), 15, check_setup) {
            Ok(result) => result,
            Err(error) => {
                container.journal.save_create_failure(&container.record, None)?;
                return Err(error);
            }
        };
        if created["exit_code"] != 0 || created["timed_out"] != false {
            container.journal.save_create_failure(&container.record, Some(&created))?;
            bail!("Docker container creation failed; tool not executed");
        }
        let id = created["stdout"].as_str().unwrap_or("").trim();
        if id.len() != 64
            || !id
                .bytes()
                .all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c))
        {
            container.journal.save_create_failure(&container.record, Some(&created))?;
            bail!("Docker creation acknowledgement invalid");
        }
        container.record["id"] = json!(id);
        container.record["phase"] = json!("created");
        journal.save(&container.record)?;
        // Attach uses task cancellation; cleanup uses its own uncancelled runner.
        if workspace.cancelled.load(Ordering::Relaxed) {
            bail!("cancelled before Docker start");
        }
        check_owner()?;
        container.record["phase"] = json!("running");
        journal.save(&container.record)?;
        timing.phase("start");
        if let Some(handler) = handler.as_mut() {
            timing.phase("browser_session");
            check_owner()?;
            let mut command = container.client.host_command(&[
                "start", "--attach", "--interactive", container.record["id"].as_str().unwrap(),
            ]);
            command.stdin(Stdio::piped());
            let mut child = crate::supervisor::Guard(command.spawn()?, false);
            let mut result = handler(&mut child.0)?;
            result["container"] = container.record["container"].clone();
            result["image"] = json!(image);
            result["network"] = json!("none");
            return Ok(result);
        }
        let id = container.record["id"].as_str().unwrap().to_owned();
        check_owner()?;
        let started = container.client.command(&["start",&id],15)?;
        if started["exit_code"] != 0 || started["timed_out"] != false || started["truncated"] != false {
            bail!("Docker container did not start");
        }
        let stage = stage.as_mut().context("Docker stage missing")?;
        let input = directory.0.join("workspace-in.tar");
        timing.phase("export_input");
        stage.export_archive(fs::File::create(&input)?,workspace.cancelled)?;
        timing.phase("upload_input");
        check_owner()?;
        // BusyBox tar drops PAX nanoseconds; require a PAX-capable tar in the pinned image.
        container.client.transfer(&["exec","-i",&id,"tar","--format=pax","-xf","-","-C","/workspace"],
            Some(&input),&directory.0.join("import.out"),65536,timeout.saturating_add(15),workspace.cancelled)
            .context("Docker PAX workspace upload failed (image requires GNU tar)")?;
        let (mib,inodes) = quota.context("Docker workspace quota missing")?;
        let guard_limit = (mib * 1024 * 1024).to_string();
        let guard_inodes = inodes.to_string();
        let mut command = vec!["exec".to_owned(),"--workdir".into(),"/workspace".into(),id.clone(),
            "/bin/busybox".into(),"sh".into(),"-c".into(),WORKSPACE_QUOTA_GUARD.into(),
            "hrns-workspace-quota".into(),guard_limit,guard_inodes];
        command.extend_from_slice(&argv);
        check_owner()?;
        timing.phase("command");
        let mut result = container.client.command_with_output(
            &command.iter().map(String::as_str).collect::<Vec<_>>(), timeout.saturating_add(5),
            output_limit, workspace.cancelled, on_output)?;
        if result["timed_out"] == true && result["truncated"] == false && !workspace.cancelled.load(std::sync::atomic::Ordering::Relaxed) {
            // A timed-out exec may still run until the container is removed. Report
            // the timeout only after owned removal; partial effects are discarded.
            container.cleanup_only()?;
            container.record.as_object_mut().unwrap().remove("stage");
            container.mark_complete()?;
            result["internal_timeout_or_kill"] = json!(true);
            result["workspace_writeback"] = json!("discarded");
            result["container"] = container.record["container"].clone();
            result["image"] = json!(image);
            result["network"] = json!("none");
            return Ok(result);
        }
        if result["timed_out"] != false || result["truncated"] != false || !result["exit_code"].is_i64() {
            bail!("Docker command outcome unknown");
        }
        result["internal_timeout_or_kill"] = json!(result["exit_code"] == 137);
        timing.phase("download_output");
        let output = directory.0.join("workspace-out.tar");
        check_owner()?;
        container.client.transfer(&["exec",&id,"tar","--format=pax","-cf","-","-C","/workspace","."],
            None,&output,stage.archive_limit(),timeout.saturating_add(15),workspace.cancelled)
            .context("Docker PAX workspace download failed (image requires GNU tar)")?;
        timing.phase("validate_output");
        stage.import_archive(fs::File::open(&output)?,workspace.cancelled)?;
        timing.phase("remove_container");
        check_owner()?;
        container.cleanup_only()?;
        container.record["phase"] = json!("writeback");
        journal.save(&container.record)?;
        check_owner()?;
        timing.phase("commit_workspace");
        let changes = stage.commit(workspace.cancelled)?;
        timing.phase("finalize");
        result["workspace_changes"] = json!(changes);
        container.mark_complete()?;
        result["container"] = container.record["container"].clone();
        result["image"] = json!(image);
        result["network"] = json!("none");
        Ok(result)
    })();
    timing.phase("cleanup");
    if result.is_err() && let Some(stage) = stage.take() {
            if container.record["phase"] == "writeback" {
                stage.preserve();
            } else {
                match container.cleanup_only() {
                    Ok(()) => {
                        container.record.as_object_mut().unwrap().remove("stage");
                        container.record["last_recovery"] = json!({
                            "container":container.record["container"],
                            "workspace":container.record["workspace"],
                            "previous_phase":container.record["phase"],
                            "command_outcome":"unknown","workspace_writeback":"not_started",
                            "cleanup_confirmed":true,"automatic_replay":false});
                        if let Err(error) = container.mark_complete() {
                            stage.preserve();
                            return Err(error);
                        }
                        drop(stage);
                    }
                    Err(error) => {
                        stage.preserve();
                        return Err(error);
                    }
                }
            }
    }
    if !container.removed && let Err(error) = container.remove() {
        if computer && let Ok(mut report) = result {
            report["cleanup_confirmed"] = json!(false);
            report["cleanup_error"] = json!(error.to_string());
            return Ok(report);
        }
        return Err(error);
    }
    let mut result = result?;
    result["cleanup_confirmed"] = json!(true);
    if let Some((_,_,_,returned))=&mut timing.0 { *returned=true; }
    Ok(result)
}

#[cfg(test)]
mod tests {
    use super::*;
    use sha2::{Digest, Sha256};
    #[test]
    fn optional_phase_timing_is_bounded_and_separate_from_command_results() {
        let mut disabled=ExecutionTiming::new(false);
        disabled.phase("command");assert!(disabled.finish().is_none());
        let mut timing=ExecutionTiming::new(true);
        timing.phase("command");timing.phase("commit_workspace");
        let record=timing.finish().unwrap();
        assert_eq!(record["transaction_completed"],false);
        assert_eq!(record["phases_us"].as_array().unwrap().len(),3);
        assert!(record["phases_us"].as_array().unwrap().iter().all(|phase|
            phase["elapsed_us"].as_u64().is_some()));
        assert_eq!(record.as_object().unwrap().len(),4);
        assert!(timing.finish().is_none(),"one record only");
    }

    #[test]
    fn control_command_keeps_fixed_program_literal_arguments_and_cancellation() {
        use std::os::unix::fs::PermissionsExt;
        let tools = crate::supervisor::scoped::Directory::new().unwrap();
        let root = crate::supervisor::scoped::Directory::new().unwrap();
        let program = tools.0.join("control-fixture");
        fs::write(&program, "#!/bin/sh\nprintf started > control-started\nprintf '%s\\n' \"$@\"\n").unwrap();
        fs::set_permissions(&program, fs::Permissions::from_mode(0o700)).unwrap();
        let client = Client::new(&program, &root.0, 15, Some("unix:///var/run/docker.sock")).unwrap();
        let marker = root.0.join("must-not-run");
        let payload = format!("$(touch {})", marker.display());
        let args = ["/bin/sh", "-c", payload.as_str()];
        let command = client.host_command(&args);
        assert_eq!(command.get_program(), program.as_os_str());
        assert_eq!(command.get_current_dir(), Some(root.0.as_path()));
        assert!(command.get_envs().all(|(key, _)|
            ["PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "TERM"].iter().any(|allowed| key == *allowed)));
        let result = client.command(&args, 2).unwrap();
        assert_eq!(result["exit_code"], 0);
        assert!(result["stdout"].as_str().unwrap().contains(&payload));
        assert!(!marker.exists());
        assert!(root.0.join("control-started").exists());
        fs::remove_file(root.0.join("control-started")).unwrap();
        let cancelled = AtomicBool::new(true);
        assert!(client.command_with_output(&args, 2, 1024, &cancelled,
            &mut |_, _| panic!("cancelled command emitted output")).is_err());
        assert!(!marker.exists());
        assert!(!root.0.join("control-started").exists());
    }

    #[test]
    fn failed_docker_preflight_returns_no_effect_tool_result() {
        use std::os::unix::fs::PermissionsExt;
        static CANCEL: AtomicBool = AtomicBool::new(false);
        for mode in ["daemon", "image"] {
        let tools = crate::supervisor::scoped::Directory::new().unwrap();
        let program = tools.0.join("docker-fixture");
        let info = if mode == "daemon" {"exit 1"} else {"printf 'fixture-id\\n'; exit 0"};
        fs::write(&program,format!("#!/bin/sh\nif [ \"$1\" = context ]; then printf 'unix:///var/run/docker.sock\\n'; exit 0; fi\nif [ \"$1\" = --host ]; then shift 2; fi\nif [ \"$1\" = info ]; then {info}; fi\nif [ \"$1\" = image ]; then exit 1; fi\nexit 99\n")).unwrap();
        fs::set_permissions(&program,fs::Permissions::from_mode(0o700)).unwrap();
        let root = crate::supervisor::scoped::Directory::new().unwrap();
        let journal = crate::execution_journal::Journal::open_if_needed(&root.0,true)
            .unwrap().unwrap();
        let workspace = Workspace { access: crate::config::Access::Hermetic, full_groups: Default::default(), max_commands: crate::task::MAX_EFFECTS,
            commands:Cell::new(0),mutations:Cell::new(0),executor_socket:None,
            executor_stdio:false,confined:crate::confined::Confined::open(&root.0).unwrap(),
            root:root.0.clone(),file_limit:65536,output_limit:1024,timeout_secs:10,
            allow_exec:true,read_only:false,cancelled:&CANCEL,
            witness: None,
        };
        let image="sha256:fixed";
        let config=json!({"program":program,"images":[image]});
        let result=execute(&config,image,&workspace,vec!["/bin/true".into()],5,1024,&journal).unwrap();
        assert_eq!(result["exit_code"],125);
        assert_eq!(result["preflight_no_effect"],true);
        assert_eq!(result["timed_out"],false);
        assert!(result["stderr"].as_str().unwrap().contains("command not started"));
        assert!(journal.load().unwrap().is_none());
        assert_eq!(workspace.commands.get(),1);
        }
    }
    #[test]
    fn failed_create_keeps_diagnostics_when_cleanup_is_unresolved() {
        use std::os::unix::fs::PermissionsExt;
        static CANCEL:AtomicBool=AtomicBool::new(false);
        for invalid_ack in [false,true] {
            let tools=crate::supervisor::scoped::Directory::new().unwrap();
            let program=tools.0.join("docker-fixture");
            let create=if invalid_ack {"printf invalid-ack; exit 0"} else {"printf CREATE_DENIED_NATIVE_FIXTURE >&2; exit 42"};
            fs::write(&program,format!("#!/bin/sh\nif [ \"$1\" = context ]; then printf 'unix:///var/run/docker.sock\\n'; exit 0; fi\nif [ \"$1\" = --host ]; then shift 2; fi\ncase \"$1\" in\ninfo) printf 'fixture-daemon\\n'; exit 0;;\nimage) printf 'sha256:fixed\\n'; exit 0;;\ncreate) {create};;\ncontainer) exit 1;;\n*) exit 99;;\nesac\n")).unwrap();
            fs::set_permissions(&program,fs::Permissions::from_mode(0o700)).unwrap();
            let root=crate::supervisor::scoped::Directory::new().unwrap();
            let journal=crate::execution_journal::Journal::open_if_needed(&root.0,true).unwrap().unwrap();
            let workspace=Workspace { access: crate::config::Access::Hermetic, full_groups: Default::default(), max_commands: crate::task::MAX_EFFECTS,commands:Cell::new(0),mutations:Cell::new(0),executor_socket:None,
                executor_stdio:false,confined:crate::confined::Confined::open(&root.0).unwrap(),root:root.0.clone(),
                file_limit:65536,output_limit:1024,timeout_secs:10,allow_exec:true,read_only:false,cancelled:&CANCEL,witness:None};
            let config=json!({"program":program,"images":["sha256:fixed"]});
            assert!(execute(&config,"sha256:fixed",&workspace,vec!["/bin/true".into()],5,1024,&journal).is_err());
            let record=journal.load().unwrap().unwrap();
            assert_eq!(record["status"],"pending");assert_eq!(record["phase"],"creating");assert!(record.get("id").is_none());
            let saved:Value=serde_json::from_slice(&fs::read(root.0.join(".hrns/native-executor.create.record")).unwrap()).unwrap();
            assert_eq!(saved["container"],record["container"]);
            assert_eq!(saved["exit_code"],if invalid_ack {0} else {42});
            assert_eq!(saved[if invalid_ack {"stdout_prefix"} else {"stderr_prefix"}],if invalid_ack {"invalid-ack"} else {"CREATE_DENIED_NATIVE_FIXTURE"});
            assert!(recover(&journal,&config,&root.0).is_err());
            assert_eq!(journal.load().unwrap().unwrap()["status"],"pending");
            // This test used only a local shell fixture, never a Docker daemon.
            if let Some(path)=record["stage"].as_str() {crate::docker_stage::Stage::discard_recorded(Path::new(path)).unwrap();}
        }
    }

    #[test]
    fn command_pins_isolation_and_overrides_proxy_injection() {
        assert_eq!(
            format!("{:x}", Sha256::digest(PROFILE)),
            "6416b47770785a41ac59073cdc77d9fe98517df2799dc83ef207e622de3053f6"
        );
        let argv = vec!["/bin/sh".into(), "-c".into(), "echo result".into()];
        let args = create_args(
            "sha256:fixed",
            Path::new("/private/step"),
            "test",
            Path::new("/private/profile"),
            (501, 20),
            (3, false, None, 128),
            &argv,
        )
        .unwrap();
        for pair in [
            ["--network", "none"],
            ["--pull", "never"],
            ["--cap-drop", "ALL"],
            ["--env", "HTTP_PROXY="],
            ["--env", "https_proxy="],
            ["--entrypoint", "/bin/busybox"],
            ["--memory", "128m"],
            ["--memory-swap", "128m"],
        ] {
            assert!(args.windows(2).any(|window| window == pair));
        }
        assert!(args.ends_with(&["/bin/busybox".into(),"sleep".into(),"63".into()]));
        assert!(args.windows(2).any(|pair| pair == ["--tmpfs", "/workspace:rw,exec,nosuid,nodev,size=64m,nr_inodes=4096,mode=1777"]));
        assert!(!args.iter().any(|arg|arg=="--mount"));
        let browser = create_args("sha256:fixed",Path::new("/private/scratch"),"browser",
            Path::new("/private/profile"),(501,20),(3,true,None,128),&argv).unwrap();
        assert!(!browser.iter().any(|arg|arg.starts_with("/workspace/.hrns:")));
        assert!(!browser.iter().any(|arg|arg=="--mount"));
        assert!(browser.windows(2).any(|pair|pair==["--workdir","/tmp"]));
        assert!(
            create_args(
                "image",
                Path::new("/bad,path"),
                "test",
                Path::new("/profile"),
                (501, 20),
                (1, false, None, 512),
                &argv
            )
            .is_err()
        );
        assert!(
            create_args(
                "image",
                Path::new("/step"),
                "test",
                Path::new("/profile"),
                (0, 0),
                (1, false, None, 512),
                &argv
            )
            .is_err()
        );
        let quota = create_args(
            "image", Path::new("/step"), "test", Path::new("/profile"),
            (501, 20), (1, false, Some((16, 128)), 512), &argv,
        ).unwrap();
        assert!(quota.windows(2).any(|pair| pair == ["--tmpfs", "/workspace:rw,exec,nosuid,nodev,size=16m,nr_inodes=128,mode=1777"]));
        assert!(quota.ends_with(&["/bin/busybox".into(),"sleep".into(),"61".into()]));
        assert!(create_args(
            "image", Path::new("/step"), "test", Path::new("/profile"),
            (501, 20), (1, false, Some((0, 128)), 512), &argv,
        ).is_err());
        assert!(create_args("image", Path::new("/step"), "test", Path::new("/profile"),
            (501, 20), (1, false, None, crate::config::MAX_DOCKER_MEMORY_MIB+1), &argv).is_err());
        let large=create_args("image",Path::new("/step"),"test",Path::new("/profile"),
            (501,20),(1,false,None,crate::config::MAX_DOCKER_MEMORY_MIB),&argv).unwrap();
        assert!(large.windows(2).any(|pair|pair==["--memory","2048m"]));
        assert!(large.windows(2).any(|pair|pair==["--memory-swap","2048m"]));
        let max_quota=create_args("image",Path::new("/step"),"test",Path::new("/profile"),
            (501,20),(1,false,Some((crate::config::MAX_DOCKER_WORKSPACE_MIB,32768)),2048),&argv).unwrap();
        assert!(max_quota.windows(2).any(|pair|pair==["--tmpfs","/workspace:rw,exec,nosuid,nodev,size=1024m,nr_inodes=32768,mode=1777"]));
        assert!(create_args("image",Path::new("/step"),"test",Path::new("/profile"),
            (501,20),(1,false,Some((crate::config::MAX_DOCKER_WORKSPACE_MIB+1,32768)),2048),&argv).is_err());
    }

    #[test]
    #[ignore = "requires Docker and HRNS_NATIVE_DOCKER_IMAGE"]
    fn bounded_tmpfs_allows_command_and_commits_workspace_change() {
        static CANCEL: AtomicBool = AtomicBool::new(false);
        let image = std::env::var("HRNS_NATIVE_DOCKER_IMAGE").unwrap();
        let program = std::env::var("HRNS_NATIVE_DOCKER_PROGRAM")
            .unwrap_or_else(|_| "/usr/local/bin/docker".into());
        let config = json!({"program":program,"images":[image],
            "workspace_quota":{"mib":16,"inodes":128}});
        let directory = crate::supervisor::scoped::Directory::new().unwrap();
        let journal = crate::execution_journal::Journal::open_if_needed(&directory.0, true)
            .unwrap().unwrap();
        let workspace = Workspace { access: crate::config::Access::Hermetic, full_groups: Default::default(), max_commands: crate::task::MAX_EFFECTS,
            commands: Cell::new(0), mutations: Cell::new(0),
            executor_socket: None, executor_stdio: false,
            confined: crate::confined::Confined::open(&directory.0).unwrap(),
            root: directory.0.clone(), file_limit: 65536, output_limit: 1024,
            timeout_secs: 10, allow_exec: true, read_only: false, cancelled: &CANCEL,
            witness: None,
        };
        let result = execute(&config, &image, &workspace,
            vec!["/bin/busybox".into(), "touch".into(), "effect".into()],
            5, 1024, &journal).unwrap();
        assert_eq!(result["exit_code"], 0, "{result}");
        assert_eq!(result["cleanup_confirmed"], true);
        assert!(directory.0.join("effect").exists());
    }

    #[test]
    #[ignore = "requires Docker and HRNS_NATIVE_DOCKER_IMAGE"]
    fn bounded_tmpfs_refuses_write_past_limit_and_keeps_partial_effect_bounded() {
        static CANCEL: AtomicBool = AtomicBool::new(false);
        let image = std::env::var("HRNS_NATIVE_DOCKER_IMAGE").unwrap();
        let program = std::env::var("HRNS_NATIVE_DOCKER_PROGRAM")
            .unwrap_or_else(|_| "/usr/local/bin/docker".into());
        let config = json!({"program":program,"images":[image],
            "workspace_quota":{"mib":1,"inodes":128}});
        let directory = crate::supervisor::scoped::Directory::new().unwrap();
        let journal = crate::execution_journal::Journal::open_if_needed(&directory.0, true)
            .unwrap().unwrap();
        let workspace = Workspace { access: crate::config::Access::Hermetic, full_groups: Default::default(), max_commands: crate::task::MAX_EFFECTS,
            commands: Cell::new(0), mutations: Cell::new(0),
            executor_socket: None, executor_stdio: false,
            confined: crate::confined::Confined::open(&directory.0).unwrap(),
            root: directory.0.clone(), file_limit: 65536, output_limit: 1024,
            timeout_secs: 10, allow_exec: true, read_only: false, cancelled: &CANCEL,
            witness: None,
        };
        let result = execute(&config, &image, &workspace,
            vec!["/bin/busybox".into(), "sh".into(), "-c".into(),
                "dd if=/dev/zero of=oversized bs=1048576 count=2 2>/dev/null".into()],
            5, 1024, &journal).unwrap();
        assert_ne!(result["exit_code"], 0, "{result}");
        assert_eq!(result["cleanup_confirmed"], true);
        let bytes = fs::metadata(directory.0.join("oversized")).unwrap().len();
        assert!(bytes <= 1024 * 1024, "partial effect exceeded tmpfs bound: {bytes}");
        assert_eq!(journal.load().unwrap().unwrap()["status"], "removed");
    }

    #[test]
    #[ignore = "requires Docker and HRNS_NATIVE_DOCKER_IMAGE"]
    fn bounded_tmpfs_refuses_inode_exhaustion_and_cleans_container() {
        static CANCEL: AtomicBool = AtomicBool::new(false);
        let image = std::env::var("HRNS_NATIVE_DOCKER_IMAGE").unwrap();
        let program = std::env::var("HRNS_NATIVE_DOCKER_PROGRAM")
            .unwrap_or_else(|_| "/usr/local/bin/docker".into());
        let config = json!({"program":program,"images":[image],
            "workspace_quota":{"mib":16,"inodes":128}});
        let directory = crate::supervisor::scoped::Directory::new().unwrap();
        let journal = crate::execution_journal::Journal::open_if_needed(&directory.0, true)
            .unwrap().unwrap();
        let workspace = Workspace { access: crate::config::Access::Hermetic, full_groups: Default::default(), max_commands: crate::task::MAX_EFFECTS,
            commands: Cell::new(0), mutations: Cell::new(0),
            executor_socket: None, executor_stdio: false,
            confined: crate::confined::Confined::open(&directory.0).unwrap(),
            root: directory.0.clone(), file_limit: 65536, output_limit: 1024,
            timeout_secs: 10, allow_exec: true, read_only: false, cancelled: &CANCEL,
            witness: None,
        };
        let result = execute(&config, &image, &workspace,
            vec!["/bin/busybox".into(), "sh".into(), "-c".into(),
                "i=0; while [ $i -lt 256 ]; do : > file-$i || exit 23; i=$((i+1)); done".into()],
            5, 1024, &journal).unwrap();
        assert_eq!(result["exit_code"], 1, "{result}");
        assert!(result["stderr"].as_str().unwrap_or("").contains("No space left on device"), "{result}");
        assert_eq!(result["cleanup_confirmed"], true);
        let files = fs::read_dir(&directory.0).unwrap().filter_map(|entry|entry.ok())
            .filter(|entry|entry.file_name().to_string_lossy().starts_with("file-")).count();
        assert!((64..=128).contains(&files), "inode limit produced {files} files");
        assert_eq!(journal.load().unwrap().unwrap()["status"], "removed");
    }

    #[test]
    #[ignore = "requires Docker and HRNS_NATIVE_DOCKER_IMAGE"]
    fn owner_loss_after_browser_container_create_prevents_start() {
        static CANCEL: AtomicBool = AtomicBool::new(false);
        let image = std::env::var("HRNS_NATIVE_DOCKER_IMAGE").unwrap();
        let program = std::env::var("HRNS_NATIVE_DOCKER_PROGRAM")
            .unwrap_or_else(|_| "/usr/local/bin/docker".into());
        let config = json!({"program":program,"images":[image],"browser":{"image":image}});
        let directory = crate::supervisor::scoped::Directory::new().unwrap();
        let journal = crate::execution_journal::Journal::open_if_needed(&directory.0, true)
            .unwrap().unwrap();
        let workspace = Workspace { access: crate::config::Access::Hermetic, full_groups: Default::default(), max_commands: crate::task::MAX_EFFECTS,
            commands: Cell::new(0), mutations: Cell::new(0),
            executor_socket: None, executor_stdio: false,
            confined: crate::confined::Confined::open(&directory.0).unwrap(),
            root: directory.0.clone(), file_limit: 65536, output_limit: 1024,
            timeout_secs: 10, allow_exec: true, read_only: false, cancelled: &CANCEL,
            witness: None,
        };
        let checks = Cell::new(0);
        let result = browser_with_owner(&config, &workspace,
            vec!["/bin/sh".into(), "-c".into(), "exit 0".into()], (5, false), &journal,
            &mut |_| panic!("browser handler must not run"), &|| {
                checks.set(checks.get()+1);
                if checks.get() >= 3 { bail!("owner grant expired") }
                Ok(())
            });
        assert!(result.unwrap_err().to_string().contains("owner grant expired"));
        assert_eq!(checks.get(), 3);
        assert_eq!(journal.load().unwrap().unwrap()["status"], "removed");
    }

    #[test]
    #[ignore = "requires Docker and HRNS_NATIVE_DOCKER_IMAGE"]
    fn owner_loss_after_container_create_prevents_native_command() {
        static CANCEL: AtomicBool = AtomicBool::new(false);
        let image = std::env::var("HRNS_NATIVE_DOCKER_IMAGE").unwrap();
        let program = std::env::var("HRNS_NATIVE_DOCKER_PROGRAM")
            .unwrap_or_else(|_| "/usr/local/bin/docker".into());
        let config = json!({"program":program,"images":[image]});
        let directory = crate::supervisor::scoped::Directory::new().unwrap();
        let journal = crate::execution_journal::Journal::open_if_needed(&directory.0, true)
            .unwrap().unwrap();
        let workspace = Workspace { access: crate::config::Access::Hermetic, full_groups: Default::default(), max_commands: crate::task::MAX_EFFECTS,
            commands: Cell::new(0), mutations: Cell::new(0),
            executor_socket: None, executor_stdio: false,
            confined: crate::confined::Confined::open(&directory.0).unwrap(),
            root: directory.0.clone(), file_limit: 65536, output_limit: 1024,
            timeout_secs: 10, allow_exec: true, read_only: false, cancelled: &CANCEL,
            witness: None,
        };
        let checks = Cell::new(0);
        let result = execute_with_owner(&config, &image, &workspace,
            vec!["/bin/busybox".into(), "sh".into(), "-c".into(),
                "printf sent > escaped".into()], 5, 1024, &journal,
            &mut |_,_|Ok(()), &|| {
                checks.set(checks.get()+1);
                if checks.get() >= 3 { bail!("owner grant expired") }
                Ok(())
            });
        assert!(result.unwrap_err().to_string().contains("owner grant expired"));
        assert_eq!(checks.get(), 3);
        assert!(!directory.0.join("escaped").exists());
        assert_eq!(journal.load().unwrap().unwrap()["status"], "removed");
    }

    #[test]
    #[ignore = "requires Docker and HRNS_NATIVE_DOCKER_IMAGE"]
    fn isolated_workspace_reads_writes_deletes_without_private_state() {
        static CANCEL: AtomicBool = AtomicBool::new(false);
        let image = std::env::var("HRNS_NATIVE_DOCKER_IMAGE").unwrap();
        let program = std::env::var("HRNS_NATIVE_DOCKER_PROGRAM")
            .unwrap_or_else(|_| "/usr/local/bin/docker".into());
        let config = json!({"program":program,"images":[image]});
        let directory = crate::supervisor::scoped::Directory::new().unwrap();
        fs::write(directory.0.join("input"),b"source\n").unwrap();
        let script = directory.0.join("edit.sh");
        fs::write(&script,b"#!/bin/busybox sh\ntest ! -e .hrns/secret && cat input > output && rm input && mkdir nested && echo created > nested/file\n").unwrap();
        use std::os::unix::fs::PermissionsExt;
        fs::set_permissions(&script,fs::Permissions::from_mode(0o755)).unwrap();
        let journal = crate::execution_journal::Journal::open_if_needed(&directory.0,true).unwrap().unwrap();
        fs::write(directory.0.join(".hrns/secret"),b"parent-only").unwrap();
        let workspace = Workspace { access: crate::config::Access::Hermetic, full_groups: Default::default(), max_commands: crate::task::MAX_EFFECTS,
            commands: Cell::new(0), mutations: Cell::new(0),
            executor_socket: None, executor_stdio: false,
            confined: crate::confined::Confined::open(&directory.0).unwrap(),
            root: directory.0.clone(), file_limit: 65536, output_limit: 1024,
            timeout_secs: 10, allow_exec: true, read_only: false, cancelled: &CANCEL,
            witness: None,
        };
        let result = execute(&config,&image,&workspace,vec!["/workspace/edit.sh".into()],5,1024,&journal).unwrap();
        assert_eq!(result["exit_code"],0,"{result}");
        assert_eq!(result["cleanup_confirmed"],true);
        assert!(!directory.0.join("input").exists());
        assert_eq!(fs::read(directory.0.join("output")).unwrap(),b"source\n");
        assert_eq!(fs::read(directory.0.join("nested/file")).unwrap(),b"created\n");
        assert_eq!(fs::read(directory.0.join(".hrns/secret")).unwrap(),b"parent-only");
        assert_eq!(journal.load().unwrap().unwrap()["status"],"removed");
    }

    #[test]
    #[ignore = "requires Docker and HRNS_NATIVE_DOCKER_IMAGE"]
    fn configured_workspace_quota_allows_more_than_default_staging_bytes() {
        static CANCEL: AtomicBool = AtomicBool::new(false);
        let image=std::env::var("HRNS_NATIVE_DOCKER_IMAGE").unwrap();
        let program=std::env::var("HRNS_NATIVE_DOCKER_PROGRAM")
            .unwrap_or_else(|_|"/usr/local/bin/docker".into());
        let root=crate::supervisor::scoped::Directory::new().unwrap();
        for index in 0..5 {
            fs::write(root.0.join(format!("part-{index}")),vec![b'x';13*1024*1024]).unwrap();
        }
        let journal=crate::execution_journal::Journal::open_if_needed(&root.0,true).unwrap().unwrap();
        let workspace=Workspace { access: crate::config::Access::Hermetic, full_groups: Default::default(), max_commands: crate::task::MAX_EFFECTS,
            commands:Cell::new(0),mutations:Cell::new(0),executor_socket:None,executor_stdio:false,
            confined:crate::confined::Confined::open(&root.0).unwrap(),root:root.0.clone(),
            file_limit:65536,output_limit:1024,timeout_secs:30,allow_exec:true,read_only:false,
            cancelled:&CANCEL,
            witness: None,
        };
        let config=json!({"program":program,"images":[image],
            "workspace_quota":{"mib":128,"inodes":4096},"memory_mib":512});
        let result=execute(&config,&image,&workspace,vec!["/bin/busybox".into(),"sh".into(),"-c".into(),
            "test -s part-4 && printf OK > checked".into()],20,1024,&journal).unwrap();
        assert_eq!(result["exit_code"],0,"{result}");
        assert_eq!(result["cleanup_confirmed"],true);
        assert_eq!(fs::read(root.0.join("checked")).unwrap(),b"OK");
    }

    #[test]
    #[ignore = "requires Docker and HRNS_NATIVE_DOCKER_IMAGE"]
    fn native_docker_timeout_and_cancellation_remove_containers_and_consume_budget() {
        use std::{
            thread,
            time::{Duration, Instant},
        };
        static CANCEL: AtomicBool = AtomicBool::new(false);
        let image = std::env::var("HRNS_NATIVE_DOCKER_IMAGE").unwrap();
        let program = std::env::var("HRNS_NATIVE_DOCKER_PROGRAM")
            .unwrap_or_else(|_| "/usr/local/bin/docker".into());
        let config = json!({"program":program,"images":[image]});
        let directory = crate::supervisor::scoped::Directory::new().unwrap();
        let journal = crate::execution_journal::Journal::open_if_needed(&directory.0, true)
            .unwrap()
            .unwrap();
        let workspace = Workspace { access: crate::config::Access::Hermetic, full_groups: Default::default(), max_commands: crate::task::MAX_EFFECTS,
            commands: Cell::new(crate::task::MAX_EFFECTS - 2),
            mutations: Cell::new(0),
            executor_socket: None,
            executor_stdio: false,
            confined: crate::confined::Confined::open(&directory.0).unwrap(),
            root: directory.0.clone(),
            file_limit: 65536,
            output_limit: 1024,
            timeout_secs: 30,
            allow_exec: true,
            read_only: false,
            cancelled: &CANCEL,
            witness: None,
        };
        let start = Instant::now();
        let timeout = execute(
            &config,
            &image,
            &workspace,
            vec!["/bin/busybox".into(), "sleep".into(), "30".into()],
            1,
            1024,
            &journal,
        )
        .unwrap();
        assert!(
            timeout["timed_out"] == true || timeout["exit_code"] == 137,
            "{timeout}"
        );
        assert_eq!(timeout["cleanup_confirmed"], true);
        assert!(start.elapsed() < Duration::from_secs(15));
        // Mountless workspaces copy back only on success, so a host marker cannot
        // appear mid-command. Cancel after start latency; partial effects must vanish.
        let marker = directory.0.join("started");
        let cancelled_at = Instant::now();
        let observer = thread::spawn(move || {
            thread::sleep(Duration::from_secs(6));
            CANCEL.store(true, Ordering::Relaxed);
        });
        let result = execute(
            &config,
            &image,
            &workspace,
            vec![
                "/bin/sh".into(),
                "-c".into(),
                "printf started > started; /bin/busybox sleep 30".into(),
            ],
            30,
            1024,
            &journal,
        );
        observer.join().unwrap();
        CANCEL.store(false, Ordering::Relaxed);
        assert!(result.is_err());
        assert!(cancelled_at.elapsed() < Duration::from_secs(20), "cancel did not stop the running command");
        assert!(!marker.exists(), "cancelled partial effect was written back");
        assert_eq!(workspace.commands.get(), crate::task::MAX_EFFECTS);
        assert!(
            execute(
                &config,
                &image,
                &workspace,
                vec!["/bin/true".into()],
                1,
                1024,
                &journal
            )
            .unwrap_err()
            .to_string()
            .contains("shared command budget")
        );
        let check = std::process::Command::new(&program)
            .args([
                "ps",
                "-a",
                "--filter",
                &format!("name=hrns-native-{}-", std::process::id()),
                "--format",
                "{{.Names}}",
            ])
            .output()
            .unwrap();
        assert!(
            check.status.success() && check.stdout.is_empty(),
            "{}",
            String::from_utf8_lossy(&check.stdout)
        );
    }
}
