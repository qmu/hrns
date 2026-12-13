//! One credential-free worker over inherited SSH stdio; no shell or Python launcher.
use crate::{
    confined::Confined,
    error::{Context, Result},
};
use serde_json::{Value, json};
use std::{
    fs::{self, File},
    io::{Read, Write},
    os::{
        fd::AsRawFd,
        unix::{fs::MetadataExt, process::CommandExt},
    },
    path::{Path, PathBuf},
    process::{Child, Stdio},
    sync::atomic::Ordering,
    time::{Duration, Instant},
};

const RECORD: &str = "remote-launch.record";
const STDERR_LIMIT: usize = 65536;

fn private_directory(path: &Path) -> Result<PathBuf> {
    let metadata = fs::symlink_metadata(path)?;
    if !metadata.is_dir()
        || metadata.uid() != unsafe { libc::geteuid() }
        || metadata.mode() & 0o077 != 0
    {
        bail!("remote bundle directories must be private and owned by this user");
    }
    Ok(path.canonicalize()?)
}

fn input(path: &Path, limit: usize) -> Result<Vec<u8>> {
    let metadata = fs::symlink_metadata(path)?;
    if !metadata.is_file()
        || metadata.nlink() != 1
        || metadata.uid() != unsafe { libc::geteuid() }
        || metadata.mode() & 0o022 != 0
        || metadata.len() > limit as u64
    {
        bail!("invalid remote bundle input");
    }
    let mut bytes = Vec::new();
    File::open(path)?
        .take(limit as u64 + 1)
        .read_to_end(&mut bytes)?;
    if bytes.len() > limit {
        bail!("remote bundle input exceeds limit");
    }
    Ok(bytes)
}

struct Worker(Child, bool);
impl Drop for Worker {
    fn drop(&mut self) {
        if !self.1 {
            unsafe {
                libc::kill(-(self.0.id() as i32), libc::SIGKILL);
            }
            let _ = self.0.wait();
        }
    }
}

fn sample(pid: u32, peaks: &mut Value) {
    let Ok(text) = fs::read_to_string(format!("/proc/{pid}/status")) else {
        return;
    };
    for line in text.lines() {
        let parts: Vec<_> = line.split_whitespace().collect();
        if parts.len() == 3
            && matches!(parts[0], "VmRSS:" | "VmHWM:" | "VmSwap:")
            && parts[2] == "kB"
            && let Ok(kib) = parts[1].parse::<u64>()
        {
            let key = parts[0].trim_end_matches(':');
            peaks[key] = json!(
                peaks[key]
                    .as_u64()
                    .unwrap_or(0)
                    .max(kib.saturating_mul(1024))
            );
        }
    }
}

pub fn run(args: Vec<String>) -> Result<()> {
    let native_parent = args.get(2).is_some_and(|s| s == "--parent-stdio");
    let preset = if args.len() == 5 && args[3] == "--preset" {
        args[4].as_str()
    } else {
        "standard"
    };
    if !matches!(preset, "minimum" | "standard" | "full")
        || !(args.len() == 2
            || (native_parent && (args.len() == 3 || (args.len() == 5 && args[3] == "--preset"))))
    {
        bail!("usage: hrns remote-run PRIVATE_BUNDLE DEADLINE_SECONDS [--parent-stdio]");
    }
    let seconds: u64 = args[1].parse().context("invalid remote deadline")?;
    if !(1..=3600).contains(&seconds) {
        bail!("remote deadline must be 1–3600 seconds");
    }
    let base = private_directory(Path::new(&args[0]))?;
    let state = Confined::private_state(&base)?;
    let _lease = lease(&state)?;
    let root = private_directory(&base.join("workspace"))?;
    let plugins_dir = private_directory(&base.join("plugins"))?;
    if root != base.join("workspace") || plugins_dir != base.join("plugins") {
        bail!("remote bundle directories must not redirect");
    }
    let config: Value = serde_json::from_slice(&input(&base.join("config.json"), 32768)?)?;
    let task: Value = serde_json::from_slice(&input(&base.join("task.json"), 32768)?)?;
    if (native_parent && config["broker_stdio"] == true)
        || (!native_parent && config["broker_stdio"] != true)
        || config["max_subagents"] != 0
        || task["capabilities"]["exec"].as_bool().unwrap_or(false)
        || ["executor_stdio", "parent_stdio", "artifact_stdio"]
            .iter()
            .any(|k| config[*k] == true)
        || [
            "api_key",
            "secret_broker",
            "ssh",
            "docker",
            "base_url",
            "broker_socket",
            "executor_socket",
        ]
        .iter()
        .any(|k| config.get(*k).is_some_and(|v| !v.is_null()))
    {
        bail!(
            "remote worker requires parent inference, no local routes/credentials, and no execution or delegation"
        );
    }
    let mut plugins = Vec::new();
    let mut total = 0;
    for entry in fs::read_dir(&plugins_dir)? {
        let path = entry?.path();
        if path.extension().is_none_or(|e| e != "lua") {
            bail!("remote plugin directory permits only Lua files");
        }
        total += input(&path, 16384)?.len();
        plugins.push(path);
        if plugins.len() > 4 || total > 16384 {
            bail!("remote plugins exceed four / 16 KiB");
        }
    }
    plugins.sort();
    let executable = std::env::current_exe()?.canonicalize()?;
    if executable.starts_with(&root) {
        bail!("remote executable must be outside the workspace");
    }
    let mut intent = state
        .private_file(RECORD, libc::O_WRONLY | libc::O_CREAT | libc::O_EXCL)
        .context(
            "remote bundle already launched or receipt unavailable; never replay automatically",
        )?;
    intent.write_all(br#"{"status":"unknown","automatic_replay":false}"#)?;
    intent.sync_all()?;
    drop(intent);
    state.write_private(RECORD, br#"{"status":"unknown","automatic_replay":false}"#)?;
    let mut stderr_file = state.private_file(
        "remote-worker.stderr",
        libc::O_WRONLY | libc::O_CREAT | libc::O_EXCL,
    )?;
    unsafe {
        let mut action: libc::sigaction = std::mem::zeroed();
        action.sa_sigaction = crate::on_signal as *const () as usize;
        libc::sigemptyset(&mut action.sa_mask);
        for signal in [libc::SIGTERM, libc::SIGINT, libc::SIGHUP] {
            if libc::sigaction(signal, &action, std::ptr::null_mut()) != 0 {
                return Err(std::io::Error::last_os_error().into());
            }
        }
    }
    let mut command = crate::spawn::agent_executable(executable,crate::config::Access::Hermetic,
        crate::config::Access::Hermetic)?;
    command
        .args(["--root"])
        .arg(&root)
        .arg("--task")
        .arg(base.join("task.json"))
        .arg("--config")
        .arg(base.join("config.json"))
        .args(["--no-exec", "-p"])
        .env_clear()
        .env(crate::spawn::LAUNCHED,"1")
        .env("LANG", "C.UTF-8")
        .stdin(Stdio::inherit())
        .stdout(Stdio::inherit())
        .stderr(Stdio::piped())
        .process_group(0);
    if native_parent {
        command.args(["--parent-stdio", "--preset", preset]);
    }
    for plugin in plugins {
        command.arg("--plugin").arg(plugin);
    }
    #[cfg(target_os = "linux")]
    unsafe {
        let parent = std::process::id() as libc::pid_t;
        command.pre_exec(move || {
            if libc::prctl(libc::PR_SET_PDEATHSIG, libc::SIGKILL) != 0 {
                return Err(std::io::Error::last_os_error());
            }
            if libc::getppid() != parent {
                libc::_exit(125);
            }
            Ok(())
        });
    }
    let began = Instant::now();
    let mut worker = Worker(command.spawn().context("starting remote worker")?, false);
    let pid = worker.0.id();
    let mut errors = worker.0.stderr.take().unwrap();
    let fd = errors.as_raw_fd();
    let flags = unsafe { libc::fcntl(fd, libc::F_GETFL) };
    if flags < 0 || unsafe { libc::fcntl(fd, libc::F_SETFL, flags | libc::O_NONBLOCK) } < 0 {
        return Err(std::io::Error::last_os_error().into());
    }
    let mut receipt =
        json!({"status":"running","worker_pid":pid,"automatic_replay":false,"peaks_bytes":{}});
    state.write_private(RECORD, &serde_json::to_vec(&receipt)?)?;
    let mut written = 0;
    let mut truncated = false;
    let mut timed_out = false;
    let mut cancelled = false;
    let status = loop {
        sample(pid, &mut receipt["peaks_bytes"]);
        let mut buffer = [0; 4096];
        // Bound each drain so an output flood cannot postpone the deadline.
        for _ in 0..16 {
            match errors.read(&mut buffer) {
                Ok(0) => break,
                Ok(n) => {
                    let take = n.min(STDERR_LIMIT - written);
                    stderr_file.write_all(&buffer[..take])?;
                    written += take;
                    truncated |= take < n;
                }
                Err(e)
                    if matches!(
                        e.kind(),
                        std::io::ErrorKind::WouldBlock | std::io::ErrorKind::Interrupted
                    ) =>
                {
                    break;
                }
                Err(e) => return Err(e.into()),
            }
        }
        if let Some(status) = worker.0.try_wait()? {
            worker.1 = true;
            break status;
        }
        timed_out |= began.elapsed() >= Duration::from_secs(seconds);
        cancelled |= crate::CANCELLED.load(Ordering::Relaxed);
        if timed_out || cancelled {
            unsafe {
                libc::kill(-(pid as i32), libc::SIGKILL);
            }
            let status = worker.0.wait()?;
            worker.1 = true;
            break status;
        }
        std::thread::sleep(Duration::from_millis(10));
    };
    stderr_file.sync_all()?;
    receipt["status"] = json!(if timed_out || cancelled {
        "unknown"
    } else if status.success() {
        "returned"
    } else {
        "failed"
    });
    receipt["exit_code"] = json!(status.code());
    receipt["timed_out"] = json!(timed_out);
    receipt["cancelled"] = json!(cancelled);
    receipt["worker_reaped"] = json!(true);
    receipt["stderr_truncated"] = json!(truncated);
    receipt["wall_seconds"] = json!(began.elapsed().as_secs_f64());
    receipt["memory_available"] = json!(!receipt["peaks_bytes"].as_object().unwrap().is_empty());
    state.write_private(RECORD, &serde_json::to_vec(&receipt)?)?;
    if !status.success() || timed_out || cancelled {
        bail!("remote worker did not return successfully; inspect its private receipt");
    }
    Ok(())
}

fn lease(state: &Confined) -> Result<File> {
    let file = state.private_file("remote-owner.lock", libc::O_RDWR | libc::O_CREAT)?;
    if unsafe { libc::flock(file.as_raw_fd(), libc::LOCK_EX | libc::LOCK_NB) } != 0 {
        bail!("remote worker or transfer still active; cleanup not confirmed");
    }
    Ok(file)
}

/// Binary transfer through hrns confinement, never through shell-selected cat/tar.
pub fn file_command(args: Vec<String>) -> Result<()> {
    if args.len() != 4 || !matches!(args[1].as_str(), "put" | "get" | "receipt") {
        bail!("usage: hrns remote-file BUNDLE put|get RELATIVE_PATH LIMIT");
    }
    let limit: usize = args[3].parse().context("invalid transfer limit")?;
    if limit > 16 * 1024 * 1024 {
        bail!("remote transfer exceeds bound");
    }
    let base = private_directory(Path::new(&args[0]))?;
    let state = Confined::private_state(&base)?;
    let _lease = lease(&state)?;
    let confined = Confined::open(&base)?;
    if args[1] == "put" {
        if base.join(".hrns").join(RECORD).exists() {
            bail!("cannot modify a launched bundle");
        }
        let mut bytes = Vec::new();
        std::io::stdin()
            .take(limit as u64 + 1)
            .read_to_end(&mut bytes)?;
        if bytes.len() > limit {
            bail!("remote transfer exceeds bound");
        }
        if !(args[2] == "task.json"
            || args[2] == "config.json"
            || (args[2] == "deployment-owner"
                && bytes.len() == 64
                && bytes
                    .iter()
                    .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(b)))
            || args[2].starts_with("workspace/")
            || args[2].starts_with("plugins/"))
        {
            bail!("unsupported bundle destination");
        }
        confined.write(&args[2], &bytes)?;
    } else if args[1] == "receipt" {
        if args[2] != RECORD || limit > 32768 {
            bail!("invalid receipt request");
        }
        let bytes = input(&base.join(".hrns").join(RECORD), limit)?;
        std::io::stdout().write_all(&bytes)?;
    } else {
        if !args[2].starts_with("workspace/") {
            bail!("only workspace artifacts may be exported");
        }
        let bytes = confined.read_bytes(&args[2], limit)?;
        std::io::stdout().write_all(&bytes)?;
    }
    Ok(())
}

pub fn clean(args: Vec<String>) -> Result<()> {
    if !(1..=2).contains(&args.len()) {
        bail!("usage: hrns remote-clean BUNDLE [OWNER]");
    }
    let base = private_directory(Path::new(&args[0]))?;
    let name = base.file_name().and_then(|s| s.to_str()).unwrap_or("");
    if !name.starts_with("hrns-remote-")
        || name.len() != "hrns-remote-".len() + 12
        || !name["hrns-remote-".len()..]
            .bytes()
            .all(|b| b.is_ascii_alphanumeric())
    {
        bail!("unexpected remote bundle name");
    }
    let state = Confined::private_state(&base)?;
    let _lease = lease(&state)?;
    let owner_path = base.join("deployment-owner");
    let owner_exists = match fs::symlink_metadata(&owner_path) {
        Ok(_) => true,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => false,
        Err(e) => return Err(e.into()),
    };
    if owner_exists || args.len() == 2 {
        let owner = input(&owner_path, 64)?;
        if owner.len() != 64
            || args
                .get(1)
                .is_none_or(|expected| expected.as_bytes() != owner)
        {
            bail!("remote ownership mismatch; not removed");
        }
    }
    std::fs::remove_dir_all(&base)?;
    Ok(())
}

/// Persistent per-user identity on the remote machine, independent of SSH aliases.
pub fn identity() -> Result<()> {
    use std::os::unix::fs::DirBuilderExt;
    let uid = unsafe { libc::geteuid() };
    let root = PathBuf::from(format!("/var/tmp/hrns-host-{uid}"));
    match fs::DirBuilder::new().mode(0o700).create(&root) {
        Ok(()) => {}
        Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => {}
        Err(e) => return Err(e.into()),
    }
    let root = private_directory(&root)?;
    let state = Confined::private_state(&root)?;
    let lock = state.private_file("identity.lock", libc::O_RDWR | libc::O_CREAT)?;
    if unsafe { libc::flock(lock.as_raw_fd(), libc::LOCK_EX | libc::LOCK_NB) } != 0 {
        bail!("host identity is being initialized");
    }
    let bytes = match state.private_file("host.identity", libc::O_RDONLY) {
        Ok(file) => {
            let mut bytes = Vec::new();
            file.take(65).read_to_end(&mut bytes)?;
            bytes
        }
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => {
            let mut entropy = [0u8; 32];
            File::open("/dev/urandom")?.read_exact(&mut entropy)?;
            let id: String = entropy.iter().map(|b| format!("{b:02x}")).collect();
            state.write_private("host.identity", id.as_bytes())?;
            id.into_bytes()
        }
        Err(e) => return Err(e.into()),
    };
    if bytes.len() != 64
        || !bytes
            .iter()
            .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(b))
    {
        bail!("invalid host identity");
    }
    println!("{}", json!({"uid":uid,"id":std::str::from_utf8(&bytes)?}));
    Ok(())
}
