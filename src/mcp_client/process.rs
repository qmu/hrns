//! A separate owner for each stdio process group. Its control socket is closed
//! by the kernel even when the runtime (including a TUI/Web worker) is killed.
use crate::error::{Context, Result};
use std::ffi::OsString;
use std::io::{self, BufRead, Write};
use std::os::fd::{AsRawFd, OwnedFd};
use std::os::unix::{
    ffi::{OsStrExt, OsStringExt},
    net::UnixStream,
    process::CommandExt,
};
use std::process::{Child, Command, Stdio};
use std::time::{Duration, Instant};

#[cfg(not(test))]
const COMMAND: &str = "--mcp-stdio-supervisor";
#[cfg(not(test))]
pub(crate) fn is_invocation() -> bool {
    std::env::var_os(crate::spawn::LAUNCHED).is_some()
        && std::env::args_os()
            .skip(1)
            .eq(["--access", "full", COMMAND])
}

const INPUT_FD: &str = "HRNS_MCP_SUPERVISOR_INPUT";

#[derive(serde::Serialize, serde::Deserialize)]
struct Launch {
    command: Vec<u8>,
    arg0: Vec<u8>,
    args: Vec<Vec<u8>>,
    env: Vec<(Vec<u8>, Vec<u8>)>,
}

pub(super) struct Process {
    owner: Child,
    lease: UnixStream,
}

impl Process {
    pub(super) fn start(
        command: &str,
        arg0: &str,
        args: &[&str],
        cwd: &str,
        env: &std::collections::BTreeMap<OsString, OsString>,
        directory: Option<&std::fs::File>,
    ) -> Result<(
        Self,
        UnixStream,
        std::process::ChildStdout,
        std::process::ChildStderr,
    )> {
        let mut env = env.clone();
        if let Some(directory) = directory {
            use std::os::unix::fs::MetadataExt;
            let meta = directory.metadata()?;
            env.insert("HRNS_WORKSPACE_MCP_ROOT".into(), format!("{}:{}", meta.dev(), meta.ino()).into());
        }
        let (mut lease, control) = UnixStream::pair()?;
        let (input, server_input) = UnixStream::pair()?;
        let fd = server_input.as_raw_fd();
        #[cfg(not(test))]
        let mut owner = {
            use crate::config::Access::Full;
            let mut command = if directory.is_some() {
                crate::spawn::agent_executable(command, Full, Full)?
            } else { crate::spawn::agent(Full, Full)? };
            command.arg(COMMAND);
            command
        };
        #[cfg(test)]
        let mut owner = crate::spawn::control()?;
        #[cfg(test)]
        owner.args([
            "--exact",
            "mcp_client::process::tests::stdio_supervisor_entry",
            "--ignored",
            "--nocapture",
        ]);
        owner
            .env_clear()
            .env(crate::spawn::LAUNCHED, "1")
            .env(INPUT_FD, fd.to_string())
            .stdin(OwnedFd::from(control))
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .process_group(0);
        if directory.is_none() { owner.current_dir(cwd); }
        let cwd_fd = directory.map(AsRawFd::as_raw_fd);
        // Only the supervisor receives the server's stdin endpoint. All other
        // control and data sockets retain CLOEXEC.
        unsafe {
            owner.pre_exec(move || {
                if let Some(cwd_fd) = cwd_fd && libc::fchdir(cwd_fd) != 0 {
                    return Err(io::Error::last_os_error());
                }
                if libc::fcntl(fd, libc::F_SETFD, 0) < 0 {
                    return Err(io::Error::last_os_error());
                }
                Ok(())
            });
        }
        let mut owner = owner.spawn().context("starting MCP stdio supervisor")?;
        drop(server_input);
        let stdout = owner.stdout.take().unwrap();
        let stderr = owner.stderr.take().unwrap();
        let launch = Launch {
            command: command.as_bytes().to_vec(),
            arg0: arg0.as_bytes().to_vec(),
            args: args.iter().map(|arg| arg.as_bytes().to_vec()).collect(),
            env: env
                .iter()
                .map(|(key, value)| (key.as_bytes().to_vec(), value.as_bytes().to_vec()))
                .collect(),
        };
        let sent = serde_json::to_writer(&mut lease, &launch)
            .map_err(io::Error::other)
            .and_then(|()| lease.write_all(b"\n"));
        let process = Self { owner, lease };
        sent.context("sending MCP stdio launch settings")?;
        Ok((process, input, stdout, stderr))
    }

    pub(super) fn stop_handle(&self) -> io::Result<UnixStream> {
        self.lease.try_clone()
    }
}

impl Drop for Process {
    fn drop(&mut self) {
        let _ = self.lease.shutdown(std::net::Shutdown::Write);
        let _ = self.owner.wait();
    }
}

pub(crate) fn supervise() -> Result<()> {
    let fd: i32 = std::env::var(INPUT_FD)?.parse()?;
    if fd < 3 || unsafe { libc::fcntl(fd, libc::F_SETFD, libc::FD_CLOEXEC) } < 0 {
        bail!("invalid MCP stdio input descriptor");
    }
    #[cfg(target_os = "linux")]
    if unsafe { libc::prctl(libc::PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0) } != 0 {
        return Err(io::Error::last_os_error().into());
    }
    let launch = {
        let mut line = String::new();
        io::stdin().lock().read_line(&mut line)?;
        serde_json::from_str::<Launch>(&line)?
    };
    // The launch message is private to the runtime and its supervisor.
    let input = unsafe {
        use std::os::fd::FromRawFd;
        OwnedFd::from_raw_fd(fd)
    };
    // Keep the leader waitable even if the worker inherited SIGCHLD ignored.
    unsafe {
        let mut action: libc::sigaction = std::mem::zeroed();
        action.sa_sigaction = libc::SIG_DFL;
        libc::sigemptyset(&mut action.sa_mask);
        if libc::sigaction(libc::SIGCHLD, &action, std::ptr::null_mut()) != 0 {
            return Err(io::Error::last_os_error().into());
        }
    }
    let mut child = Command::new(OsString::from_vec(launch.command))
        .arg0(OsString::from_vec(launch.arg0))
        .args(launch.args.into_iter().map(OsString::from_vec))
        .env_clear()
        .envs(
            launch
                .env
                .into_iter()
                .map(|(key, value)| (OsString::from_vec(key), OsString::from_vec(value))),
        )
        .stdin(input)
        .process_group(0)
        .spawn()
        .context("starting MCP stdio server")?;
    let pid = child.id() as libc::pid_t;
    // Observe leader exit without reaping it until the last group signal. The
    // unreaped leader pins this process-group ID throughout shutdown.
    let exited = || -> io::Result<bool> {
        let mut status: libc::siginfo_t = unsafe { std::mem::zeroed() };
        let rc = unsafe {
            libc::waitid(
                libc::P_PID,
                pid as libc::id_t,
                &mut status,
                libc::WEXITED | libc::WNOHANG | libc::WNOWAIT,
            )
        };
        if rc == 0 {
            Ok(unsafe { status.si_pid() } == pid)
        } else {
            Err(io::Error::last_os_error())
        }
    };
    let owner_result = (|| -> io::Result<()> {
        let mut owner = libc::pollfd {
            fd: libc::STDIN_FILENO,
            events: libc::POLLIN,
            revents: 0,
        };
        loop {
            let n = unsafe { libc::poll(&mut owner, 1, 100) };
            if n > 0 {
                // After the launch line there is no more control data.
                break;
            }
            if n < 0 && io::Error::last_os_error().kind() != io::ErrorKind::Interrupted {
                return Err(io::Error::last_os_error());
            }
            match exited() {
                Ok(true) => break,
                Err(error) if error.kind() != io::ErrorKind::Interrupted => return Err(error),
                _ => {}
            }
        }
        Ok(())
    })();
    unsafe {
        libc::kill(-pid, libc::SIGTERM);
    }
    let until = Instant::now() + Duration::from_millis(100);
    while Instant::now() < until {
        std::thread::sleep(until.saturating_duration_since(Instant::now()));
    }
    unsafe {
        libc::kill(-pid, libc::SIGKILL);
    }
    child.wait()?;
    #[cfg(target_os = "linux")]
    loop {
        // Reap descendants adopted since the leader exited, within its group.
        let rc = unsafe { libc::waitpid(-pid, std::ptr::null_mut(), 0) };
        if rc < 0 && io::Error::last_os_error().kind() != io::ErrorKind::Interrupted {
            break;
        }
    }
    owner_result?;
    Ok(())
}

#[cfg(test)]
mod tests {
    #[test]
    #[ignore = "entry point for the stdio supervisor subprocess"]
    fn stdio_supervisor_entry() {
        if std::env::var_os(super::INPUT_FD).is_some() {
            println!();
            if let Err(error) = super::supervise() {
                eprintln!("{error}");
                std::process::exit(1);
            }
            std::process::exit(0);
        }
    }
}
