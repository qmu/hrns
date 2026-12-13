use crate::error::{Context, Result};
mod full_command;
use serde_json::{Value, json};
use std::{
    cell::Cell,
    io::Read,
    path::{Path,PathBuf,Component},
    process::{Command, Stdio},
    sync::atomic::{AtomicBool, Ordering},
    thread,
    time::{Duration, Instant},
};

pub struct PendingExec { argv: Vec<String>, pending: full_command::Pending }

pub struct Workspace {
    pub access: crate::config::Access,
    pub full_groups: full_command::FullGroups,
    pub commands: Cell<usize>,
    pub max_commands: usize,
    pub mutations: Cell<usize>,
    pub executor_socket: Option<PathBuf>,
    pub executor_stdio: bool,
    pub confined: crate::confined::Confined,
    pub root: PathBuf,
    pub file_limit: usize,
    pub output_limit: usize,
    pub timeout_secs: u64,
    pub allow_exec: bool,
    pub read_only: bool,
    pub cancelled: &'static AtomicBool,
    /// Append-only record of the effects this host actually performed (`.hrns/witness.jsonl`).
    /// It is written here, below the Lua policy, so a model or plugin cannot shape it.
    pub witness: Option<std::cell::RefCell<std::fs::File>>,
}

impl Workspace {
    /// A policy's workspace scope is enforced below Lua, including for Full's
    /// otherwise permitted absolute paths.
    pub fn check_workspace_scope(&self,path:&str)->Result<()> {
        let requested=Path::new(path);
        if requested.components().any(|part|matches!(part,Component::ParentDir)) {
            bail!("workspace scope rejects parent traversal");
        }
        if requested.is_absolute() {
            let parent=requested.parent().context("workspace path has no parent")?;
            let leaf=requested.file_name().context("workspace path has no file")?;
            let resolved=crate::task_roots::resolve_managed(parent)?.join(leaf);
            if !resolved.starts_with(&self.root) {bail!("workspace scope rejects outside write");}
        }
        Ok(())
    }

    fn witness(&self, mut record: Value) {
        let Some(file) = &self.witness else { return };
        record["at_ms"] = json!(std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |d| d.as_millis() as u64));
        let mut line = record.to_string();
        line.push('\n');
        // The witness never blocks or fails the effect it records; a lost line is reported once.
        if std::io::Write::write_all(&mut *file.borrow_mut(), line.as_bytes()).is_err() {
            eprintln!("hrns: cannot append to .hrns/witness.jsonl");
        }
    }

    fn witness_write(&self, op: &str, path: &str, content: &[u8]) {
        #[cfg(feature = "standard")]
        let digest: String = { use sha2::Digest; sha2::Sha256::digest(content).iter().map(|b| format!("{b:02x}")).collect() };
        #[cfg(not(feature = "standard"))]
        let digest = Value::Null;
        self.witness(json!({"op":op,"path":path,"bytes":content.len(),"sha256":digest}));
    }

    pub fn read(&self, path: &str) -> Result<String> {
        self.confined.read(path, self.file_limit)
    }

    /// Check complete bounded bytes rather than a UTF-8 conversion or page.
    /// The subsequent write is atomic, but not a CAS against unrelated writers
    /// that ignore the workspace lock.
    #[cfg(feature = "full")]
    pub fn check_write_guard(&self, path: &str, expected: &str) -> Result<()> {
        if expected.len() != 64
            || !expected.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
        {
            bail!("expected_sha256 must be 64 lower-case hexadecimal characters");
        }
        let (_, actual) = self.confined.sha256_receipt(path, self.file_limit, self.cancelled)?;
        if actual != expected {
            bail!("expected_sha256 mismatch");
        }
        Ok(())
    }

    pub fn write(&self, path: &str, content: &str) -> Result<()> {
        if self.cancelled.load(Ordering::Relaxed) {
            bail!("cancelled");
        }
        if self.read_only {
            bail!("read-only mode");
        }
        if content.len() > self.file_limit {
            bail!("write exceeds file size limit");
        }
        self.confined.write(path, content.as_bytes())?;
        self.mutations.set(self.mutations.get().saturating_add(1));
        self.witness_write("write", path, content.as_bytes());
        Ok(())
    }

    #[cfg(feature = "full")]
    pub fn create_new(&self, path: &str, content: &str) -> Result<()> {
        if self.cancelled.load(Ordering::Relaxed) { bail!("cancelled"); }
        if self.read_only { bail!("read-only mode"); }
        if content.len() > self.file_limit { bail!("write exceeds file size limit"); }
        self.confined.create_new(path, content.as_bytes())?;
        self.mutations.set(self.mutations.get().saturating_add(1));
        self.witness_write("create", path, content.as_bytes());
        Ok(())
    }

    pub fn files(&self, path: &str) -> Result<Value> {
        let (paths, truncated) = self.confined.files(path, self.cancelled)?;
        Ok(json!({"paths": paths, "truncated": truncated}))
    }

    #[cfg(feature = "full")]
    pub fn find_paths(&self, path: &str, query: &str, byte_limit: usize) -> Result<Value> {
        let (paths, truncated, listing_truncated) =
            self.confined.find_paths(path, query, byte_limit, self.cancelled)?;
        Ok(json!({"paths":paths,"truncated":truncated,"listing_truncated":listing_truncated}))
    }

    pub fn exec(&self, argv: Vec<String>, timeout: Option<u64>) -> Result<Value> {
        self.exec_with_output(argv, timeout, &mut |_, _| Ok(()))
    }

    pub fn exec_with_output(&self, argv: Vec<String>, timeout: Option<u64>,
        on_output: &mut dyn FnMut(&str, &[u8]) -> Result<()>) -> Result<Value> {
        self.exec_inner(argv,timeout,self.access,false,on_output)
    }

    pub fn exec_with_access(&self, argv: Vec<String>, timeout: Option<u64>,
        access: crate::config::Access,
        on_output: &mut dyn FnMut(&str, &[u8]) -> Result<()>) -> Result<Value> {
        if access > self.access {
            bail!("requested command access is unavailable; choose the current level or hermetic");
        }
        if access < self.access && (self.confined.environment().is_some()
            || self.executor_socket.is_some() || self.executor_stdio) {
            bail!("narrower command access is unavailable for this executor");
        }
        self.exec_inner(argv,timeout,access,false,on_output)
    }

    pub fn exec_with_external_output(&self, argv: Vec<String>, timeout: Option<u64>,
        on_output: &mut dyn FnMut(&str, &[u8]) -> Result<()>) -> Result<Value> {
        self.exec_inner(argv,timeout,self.access,true,on_output)
    }

    /// Start a command that can run alongside others in the same model response, or None when this
    /// workspace's route (confined environment, executor, narrower access) only runs one at a time.
    /// The checks and the shared command budget are the same as `exec_with_access`.
    pub fn exec_start(&self, argv: Vec<String>, timeout: Option<u64>, access: crate::config::Access)
        -> Result<Option<PendingExec>> {
        if access != crate::config::Access::Full || self.access != crate::config::Access::Full
            || self.confined.environment().is_some() || self.executor_socket.is_some() || self.executor_stdio {
            return Ok(None);
        }
        if self.read_only || !self.allow_exec {
            bail!("command execution disabled; start with --allow-exec");
        }
        if argv.is_empty() || argv.len() > 128 || argv.iter().map(String::len).sum::<usize>() > 32768 {
            bail!("invalid command argument list");
        }
        if self.commands.get() >= self.max_commands {
            bail!("shared command budget exhausted");
        }
        self.commands.set(self.commands.get() + 1);
        let started = full_command::start(self, &argv, timeout.unwrap_or(self.timeout_secs).clamp(1, self.timeout_secs));
        if started.is_err() && self.witness.is_some() && !self.read_only
            && let Err(error) = &started {
                let mut text = error.to_string();
                let mut end = text.len().min(512);
                while !text.is_char_boundary(end) { end -= 1; }
                text.truncate(end);
                self.witness(json!({"op":"exec","argv":argv,"error":text}));
            }
        Ok(Some(PendingExec { argv, pending: started? }))
    }

    pub fn exec_finish(&self, started: PendingExec, on_output: &mut dyn FnMut(&str, &[u8]) -> Result<()>)
        -> Result<Value> {
        let PendingExec { argv, pending } = started;
        let result = full_command::finish(self, pending, on_output);
        if self.witness.is_some() && !self.read_only {
            match &result {
                Ok(value) => self.witness(json!({"op":"exec","argv":argv,"exit_code":value["exit_code"],"timed_out":value["timed_out"]})),
                Err(error) => {
                    let mut text = error.to_string();
                    let mut end = text.len().min(512);
                    while !text.is_char_boundary(end) { end -= 1; }
                    text.truncate(end);
                    self.witness(json!({"op":"exec","argv":argv,"error":text}));
                }
            }
        }
        result
    }

    fn exec_inner(&self, argv: Vec<String>, timeout: Option<u64>, access: crate::config::Access,
        external_stream: bool,
        on_output: &mut dyn FnMut(&str, &[u8]) -> Result<()>) -> Result<Value> {
        let recorded = (self.witness.is_some() && self.allow_exec && !self.read_only).then(|| argv.clone());
        let result = self.exec_unrecorded(argv, timeout, access, external_stream, on_output);
        if let Some(argv) = recorded {
            match &result {
                Ok(value) => self.witness(json!({"op":"exec","argv":argv,"exit_code":value["exit_code"],"timed_out":value["timed_out"]})),
                Err(error) => {
                    let mut text = error.to_string();
                    let mut end = text.len().min(512);
                    while !text.is_char_boundary(end) { end -= 1; }
                    text.truncate(end);
                    self.witness(json!({"op":"exec","argv":argv,"error":text}));
                }
            }
        }
        result
    }

    fn exec_unrecorded(&self, argv: Vec<String>, timeout: Option<u64>, access: crate::config::Access,
        external_stream: bool,
        on_output: &mut dyn FnMut(&str, &[u8]) -> Result<()>) -> Result<Value> {
        if self.read_only || !self.allow_exec {
            bail!("command execution disabled; start with --allow-exec");
        }
        if argv.is_empty()
            || argv.len() > 128
            || argv.iter().map(String::len).sum::<usize>() > 32768
        {
            bail!("invalid command argument list");
        }
        if self.commands.get() >= self.max_commands {
            bail!("shared command budget exhausted");
        }
        self.commands.set(self.commands.get() + 1);
        if let Some(environment) = self.confined.environment() {
            let seconds = timeout.unwrap_or(self.timeout_secs).clamp(1, self.timeout_secs);
            return environment.call(json!({"op":"exec","argv":argv,"timeout":seconds}));
        }
        if let Some(socket) = &self.executor_socket {
            let seconds = timeout
                .unwrap_or(self.timeout_secs)
                .clamp(1, self.timeout_secs);
            return if external_stream {
                crate::executor::complete_with_output(socket,argv,seconds,self.output_limit.min(65536),
                    self.cancelled,on_output)
            } else {
                crate::executor::complete(socket,argv,seconds,self.output_limit.min(65536),self.cancelled)
            };
        }
        if self.executor_stdio {
            return crate::executor::stdio_complete(
                argv,
                timeout
                    .unwrap_or(self.timeout_secs)
                    .clamp(1, self.timeout_secs),
                self.output_limit.min(65536),
                self.cancelled,
            );
        }
        if access == crate::config::Access::Full {
            return full_command::run(self, &argv,
                timeout.unwrap_or(self.timeout_secs).clamp(1,self.timeout_secs),on_output);
        }
        // An empty startup PATH is valid for the native broker, but must not
        // make the explicitly enabled Full command tool unusable.
        let path = std::env::var_os("PATH").filter(|value| !value.is_empty())
            .unwrap_or_else(|| "/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin".into());
        let program = if argv[0].contains('/') {
            PathBuf::from(&argv[0])
        } else {
            std::env::split_paths(&path)
                .map(|directory| directory.join(&argv[0]))
                .find(|candidate| {
                    use std::os::unix::fs::PermissionsExt;
                    candidate.metadata().is_ok_and(|metadata| metadata.is_file()
                        && metadata.permissions().mode() & 0o111 != 0)
                })
                .unwrap_or_else(|| PathBuf::from(&argv[0]))
        };
        let mut prepared = crate::task_sandbox::prepare(&program, &argv[1..], &self.root, access)?;
        prepared.command.env("PATH", path);
        // Keep the private temporary home alive until process I/O and cleanup
        // finish. It contains no parent config or authentication material.
        run_command(prepared.command,
            timeout.unwrap_or(self.timeout_secs).clamp(1, self.timeout_secs),
            self.output_limit, self.cancelled, on_output)
    }
}

/// Bounded process I/O only. The caller must select the program, authority,
/// environment and filesystem boundary before entering this runner.
/// Keeping it separate prevents parent control commands from acquiring the
/// task Workspace's execution policy or delegated executor transport.
pub(crate) fn run_command(command: Command, timeout_secs: u64, output_limit: usize,
    cancelled: &AtomicBool, on_output: &mut dyn FnMut(&str, &[u8]) -> Result<()>) -> Result<Value> {
    run_command_checked(command, timeout_secs, output_limit, cancelled, on_output, &|| Ok(()))
}

pub(crate) fn run_command_checked(mut command: Command, timeout_secs: u64, output_limit: usize,
    cancelled: &AtomicBool, on_output: &mut dyn FnMut(&str, &[u8]) -> Result<()>,
    check: &dyn Fn() -> Result<()>) -> Result<Value> {
    check()?;
    if cancelled.load(Ordering::Relaxed) { bail!("cancelled before command start"); }
    command.stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::piped());
    #[cfg(unix)]
    {
        use std::os::unix::process::CommandExt;
        command.process_group(0);
    }
    let mut child = ChildGuard(command.spawn().context("starting command")?);
    let mut stdout = child.0.stdout.take().unwrap();
    let mut stderr = child.0.stderr.take().unwrap();
    nonblocking(&stdout)?;
    nonblocking(&stderr)?;
    let mut out = Vec::new();
    let mut err = Vec::new();
    let mut truncated = false;
    let start = Instant::now();
    let timeout = Duration::from_secs(timeout_secs.max(1));
    let mut timed_out = false;
    let status = loop {
        check()?;
        drain(&mut stdout, &mut out, output_limit, &mut truncated, "stdout", on_output)?;
        drain(&mut stderr, &mut err, output_limit, &mut truncated, "stderr", on_output)?;
        if let Some(status) = child.0.try_wait()? {
            break status;
        }
        if cancelled.load(Ordering::Relaxed) || start.elapsed() >= timeout {
            timed_out = start.elapsed() >= timeout;
            kill_group(child.0.id());
            let _ = child.0.kill();
            break child.0.wait()?;
        }
        thread::sleep(Duration::from_millis(10));
    };
    kill_group(child.0.id());
    // Nonblocking reads also prevent escaped descendants from keeping us waiting on EOF.
    drain(&mut stdout, &mut out, output_limit, &mut truncated, "stdout", on_output)?;
    drain(&mut stderr, &mut err, output_limit, &mut truncated, "stderr", on_output)?;
    if cancelled.load(Ordering::Relaxed) {
        bail!("cancelled");
    }
    Ok(
        json!({"exit_code":status.code(), "stdout":String::from_utf8_lossy(&out),
        "stderr":String::from_utf8_lossy(&err), "truncated":truncated, "timed_out":timed_out}),
    )
}

struct ChildGuard(std::process::Child);
impl Drop for ChildGuard {
    fn drop(&mut self) {
        // Kill the group only while the leader is live; don't target a reused PID.
        if matches!(self.0.try_wait(), Ok(None)) {
            kill_group(self.0.id());
            let _ = self.0.kill();
            let _ = self.0.wait();
        }
    }
}

fn nonblocking(pipe: &impl std::os::fd::AsRawFd) -> Result<()> {
    let fd = pipe.as_raw_fd();
    // These descriptors are owned by this invocation and remain alive until return.
    unsafe {
        let flags = libc::fcntl(fd, libc::F_GETFL);
        if flags < 0 || libc::fcntl(fd, libc::F_SETFL, flags | libc::O_NONBLOCK) < 0 {
            return Err(std::io::Error::last_os_error().into());
        }
    }
    Ok(())
}

fn drain(
    pipe: &mut impl Read,
    retained: &mut Vec<u8>,
    limit: usize,
    truncated: &mut bool,
    stream: &str,
    on_output: &mut dyn FnMut(&str, &[u8]) -> Result<()>,
) -> Result<()> {
    let mut buffer = [0; 4096];
    // Bound work per poll so a continuously writing child cannot starve cancellation.
    for _ in 0..64 {
        match pipe.read(&mut buffer) {
            Ok(0) => break,
            Ok(n) => {
                let take = n.min(limit.saturating_sub(retained.len()));
                retained.extend_from_slice(&buffer[..take]);
                if take > 0 { on_output(stream, &buffer[..take])?; }
                *truncated |= take < n;
            }
            Err(e) if e.kind() == std::io::ErrorKind::WouldBlock => break,
            Err(e) if e.kind() == std::io::ErrorKind::Interrupted => continue,
            Err(e) => return Err(e.into()),
        }
    }
    Ok(())
}

fn kill_group(pid: u32) {
    // Commands are started as leaders of their own process groups.
    unsafe {
        libc::kill(-(pid as i32), libc::SIGKILL);
    }
}
