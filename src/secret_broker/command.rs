use crate::error::{Context, Result};
use serde_json::Value;
use std::{
    ffi::CString,
    io::{ErrorKind, Read},
    os::{
        fd::AsRawFd,
        unix::{ffi::OsStrExt, fs::MetadataExt, process::CommandExt},
    },
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    time::{Duration, Instant},
};

const BASE_ENV: &[&str] = &["HOME", "USER", "LOGNAME", "TMPDIR"];

pub(super) struct Source {
    argv: Vec<String>,
    timeout: Duration,
    env: Vec<String>,
    pub(super) certificate: bool,
}

impl Source {
    pub(super) fn parse(entry: &Value, root: &Path) -> Result<Self> {
        let argv = entry["command"]
            .as_array()
            .filter(|args| (1..=16).contains(&args.len()))
            .context("command must have 1 to 16 arguments")?;
        let argv = argv
            .iter()
            .map(|arg| {
                arg.as_str()
                    .filter(|s| s.len() <= 1024 && !s.contains('\0'))
                    .map(str::to_owned)
                    .context("invalid command argument")
            })
            .collect::<Result<Vec<_>>>()?;
        let timeout = entry
            .get("timeout_secs")
            .map(|value| {
                value
                    .as_u64()
                    .filter(|n| (1..=300).contains(n))
                    .context("command timeout must be 1 to 300 seconds")
            })
            .transpose()?
            .unwrap_or(60);
        let mut env = Vec::new();
        if let Some(names) = entry.get("env") {
            let names = names
                .as_array()
                .filter(|names| names.len() <= 8)
                .context("command env must list at most 8 names")?;
            for name in names {
                let name = name
                    .as_str()
                    .filter(|s| valid_env_name(s))
                    .context("invalid command environment name")?;
                env.push(name.to_owned());
            }
        }
        let certificate = match entry.get("kind") {
            None => false,
            Some(kind) if kind == "value" => false,
            Some(kind) if kind == "client_cert" => true,
            Some(_) => bail!("unknown secret kind"),
        };
        program(Path::new(&argv[0]), root)?;
        Ok(Self {
            argv,
            timeout: Duration::from_secs(timeout),
            env,
            certificate,
        })
    }

    pub(super) fn fetch(
        &self,
        root: &Path,
        deadline: Instant,
        check: &dyn Fn() -> Result<()>,
    ) -> Result<Vec<u8>> {
        let deadline = deadline.min(Instant::now() + self.timeout);
        let program = program(Path::new(&self.argv[0]), root)?;
        check().map_err(|_| crate::err!("cancelled"))?;
        if Instant::now() >= deadline {
            return Err(std::io::Error::new(ErrorKind::TimedOut, "timed out").into());
        }
        let program = CString::new(program.as_os_str().as_bytes())
            .map_err(|_| crate::err!("invalid command program"))?;
        let argv = self
            .argv
            .iter()
            .map(|arg| CString::new(arg.as_bytes()))
            .collect::<std::result::Result<Vec<_>, _>>()
            .map_err(|_| crate::err!("invalid command argument"))?;
        let mut env = vec![CString::from(c"PATH=/usr/bin:/bin")];
        for name in BASE_ENV
            .iter()
            .copied()
            .chain(self.env.iter().map(String::as_str))
        {
            if name != "PATH"
                && let Some(value) = std::env::var_os(name)
            {
                let mut pair = format!("{name}=").into_bytes();
                pair.extend_from_slice(value.as_bytes());
                env.push(
                    CString::new(pair).map_err(|_| crate::err!("invalid command environment"))?,
                );
            }
        }
        let mut command = Command::new(&self.argv[0]);
        command
            .current_dir("/")
            .env_clear()
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::null())
            .process_group(0);
        // Use execve directly: execvp can run a shell on ENOEXEC. Build all
        // strings before fork and use only stack storage in the child.
        unsafe {
            command.pre_exec(move || {
                let mut args = [std::ptr::null(); 17];
                for (slot, arg) in args.iter_mut().zip(&argv) {
                    *slot = arg.as_ptr();
                }
                let mut environment = [std::ptr::null(); 14];
                for (slot, entry) in environment.iter_mut().zip(&env) {
                    *slot = entry.as_ptr();
                }
                libc::execve(program.as_ptr(), args.as_ptr(), environment.as_ptr());
                Err(std::io::Error::last_os_error())
            });
        }
        let mut child = spawn(&mut command).map_err(|_| crate::err!("could not start"))?;
        let result = read_output(&mut child, deadline, check);
        // Keep the leader unreaped until the group is killed, so its ID cannot be reused.
        unsafe {
            libc::kill(-(child.id() as i32), libc::SIGKILL);
        }
        let status = child
            .wait()
            .map_err(|_| crate::err!("could not wait for exit"));
        let mut bytes = result?;
        if !status?.success() {
            bail!("exited unsuccessfully");
        }
        while matches!(bytes.last(), Some(b'\r' | b'\n')) {
            bytes.pop();
        }
        if bytes.is_empty() {
            bail!("empty output");
        }
        Ok(bytes)
    }
}

fn spawn(command: &mut Command) -> std::io::Result<Child> {
    // Rust marks its pipe descriptors close-on-exec. On macOS that takes a
    // separate fcntl, so serialize secret command starts as in external_agents.
    #[cfg(target_os = "macos")]
    let _turn = {
        static SPAWN: std::sync::Mutex<()> = std::sync::Mutex::new(());
        SPAWN.lock().unwrap_or_else(|e| e.into_inner())
    };
    command.spawn()
}

fn valid_env_name(name: &str) -> bool {
    let mut bytes = name.bytes();
    bytes
        .next()
        .is_some_and(|b| b.is_ascii_alphabetic() || b == b'_')
        && bytes.all(|b| b.is_ascii_alphanumeric() || b == b'_')
        && !name.starts_with("HRNS_")
        && !(name.starts_with("OTEL_EXPORTER_OTLP") && name.ends_with("_HEADERS"))
}

fn program(path: &Path, root: &Path) -> Result<PathBuf> {
    if !path.is_absolute() {
        bail!("command program must be an absolute path");
    }
    let canonical_root = root
        .canonicalize()
        .map_err(|_| crate::err!("workspace unavailable"))?;
    if path.starts_with(root) || path.starts_with(&canonical_root) {
        bail!("command program must be outside workspace");
    }
    let path = path
        .canonicalize()
        .map_err(|_| crate::err!("command program unavailable"))?;
    if path.starts_with(&canonical_root) {
        bail!("command program must be outside workspace");
    }
    let metadata = path
        .metadata()
        .map_err(|_| crate::err!("command program unavailable"))?;
    if !metadata.is_file()
        || (metadata.uid() != 0 && metadata.uid() != unsafe { libc::geteuid() })
        || metadata.mode() & 0o022 != 0
    {
        bail!("unsafe command program");
    }
    Ok(path)
}

fn read_output(
    child: &mut Child,
    deadline: Instant,
    check: &dyn Fn() -> Result<()>,
) -> Result<Vec<u8>> {
    let pid = child.id();
    let stdout = child.stdout.as_mut().context("stdout unavailable")?;
    crate::supervisor::nonblocking(stdout.as_raw_fd())
        .map_err(|_| crate::err!("stdout unavailable"))?;
    let mut bytes = Vec::new();
    let mut buffer = [0; 4096];
    let mut eof = false;
    loop {
        check().map_err(|_| crate::err!("cancelled"))?;
        if Instant::now() >= deadline {
            return Err(std::io::Error::new(ErrorKind::TimedOut, "timed out").into());
        }
        if !eof {
            let room = (super::SECRET_LIMIT + 1 - bytes.len()).min(buffer.len());
            match stdout.read(&mut buffer[..room]) {
                Ok(0) => eof = true,
                Ok(n) => {
                    bytes.extend_from_slice(&buffer[..n]);
                    if bytes.len() > super::SECRET_LIMIT {
                        bail!("output exceeds bound");
                    }
                    continue;
                }
                Err(e) if e.kind() == ErrorKind::Interrupted => continue,
                Err(e) if e.kind() == ErrorKind::WouldBlock => {}
                Err(_) => bail!("could not read stdout"),
            }
        }
        let mut info: libc::siginfo_t = unsafe { std::mem::zeroed() };
        let waited = unsafe {
            libc::waitid(
                libc::P_PID,
                pid as libc::id_t,
                &mut info,
                libc::WEXITED | libc::WNOHANG | libc::WNOWAIT,
            )
        };
        if waited < 0 && std::io::Error::last_os_error().kind() != ErrorKind::Interrupted {
            bail!("could not observe exit");
        }
        if waited == 0 && unsafe { info.si_pid() } != 0 {
            // A descendant might retain stdout. Everything the leader wrote has
            // already been drained or becomes readable before exit is observed.
            if !eof {
                let room = super::SECRET_LIMIT + 1 - bytes.len();
                stdout
                    .take(room as u64)
                    .read_to_end(&mut bytes)
                    .or_else(|error| {
                        if error.kind() == ErrorKind::WouldBlock {
                            Ok(0)
                        } else {
                            Err(error)
                        }
                    })
                    .map_err(|_| crate::err!("could not read stdout"))?;
                if bytes.len() > super::SECRET_LIMIT {
                    bail!("output exceeds bound");
                }
            }
            return Ok(bytes);
        }
        std::thread::sleep(Duration::from_millis(10));
    }
}
