//! The operator's shell command, with a bounded noninteractive Web transport.
use crate::error::{Context, Result};
use serde_json::{Value, json};
use std::{
    io::{self, Read},
    os::{fd::AsRawFd, unix::process::CommandExt},
    path::Path,
    process::{Child, Command, ExitStatus, Stdio},
    time::{Duration, Instant},
};

pub(crate) fn command(root: &Path, text: &str) -> Command {
    let mut command = Command::new("/bin/sh");
    command.args(["-c", text]).current_dir(root);
    command
}

pub(crate) struct Shell {
    child: Child,
    output: io::PipeReader,
    deadline: Instant,
    remaining: usize,
    truncated: bool,
    stopped: Option<&'static str>,
    status: Option<ExitStatus>,
}

impl Shell {
    pub fn start(root: &Path, text: &str) -> Result<Self> {
        Self::spawn(command(root, text), Duration::from_secs(60))
    }

    pub(crate) fn spawn(mut command: Command, timeout: Duration) -> Result<Self> {
        let (output, writer) = io::pipe()?;
        let fd = output.as_raw_fd();
        if unsafe { libc::fcntl(fd, libc::F_SETFL, libc::O_NONBLOCK) } < 0 {
            return Err(io::Error::last_os_error().into());
        }
        let child = command
            .stdin(Stdio::null())
            .stdout(writer.try_clone()?)
            .stderr(writer)
            .process_group(0)
            .spawn()?;
        Ok(Self {
            child,
            output,
            deadline: Instant::now() + timeout,
            remaining: 256 * 1024,
            truncated: false,
            stopped: None,
            status: None,
        })
    }

    fn kill_group(&self) {
        if let Ok(pid) = i32::try_from(self.child.id()) {
            unsafe {
                libc::kill(-pid, libc::SIGKILL);
            }
        }
    }

    pub fn stop(&mut self, reason: &'static str) {
        if self.stopped.is_none() && self.status.is_none() {
            self.stopped = Some(reason);
            self.kill_group();
        }
    }

    pub fn poll(&mut self) -> Result<(Option<String>, Option<Value>)> {
        if self.status.is_none() {
            if Instant::now() >= self.deadline {
                self.stop("timeout");
            }
            self.status = self.child.try_wait()?;
            if self.status.is_some() {
                self.kill_group();
            }
        }
        let mut buffer = [0; 8192];
        match self.output.read(&mut buffer) {
            Ok(0) if self.status.is_some() => self.finish(),
            Ok(n) => {
                let emitted = self.remaining.min(n);
                self.remaining -= emitted;
                self.truncated |= emitted < n;
                Ok((
                    (emitted > 0).then(|| String::from_utf8_lossy(&buffer[..emitted]).into_owned()),
                    None,
                ))
            }
            Err(error) if error.kind() == io::ErrorKind::WouldBlock && self.status.is_some() => {
                self.finish()
            }
            Err(error)
                if matches!(
                    error.kind(),
                    io::ErrorKind::WouldBlock | io::ErrorKind::Interrupted
                ) =>
            {
                Ok((None, None))
            }
            Err(error) => Err(error.into()),
        }
    }
    fn finish(&self) -> Result<(Option<String>, Option<Value>)> {
        let status = self.status.context("shell status missing")?;
        use std::os::unix::process::ExitStatusExt;
        Ok((
            None,
            Some(json!({"exit_status":status.code(),"signal":status.signal(),
                    "truncated":self.truncated,"stopped":self.stopped})),
        ))
    }
}

impl Drop for Shell {
    fn drop(&mut self) {
        if self.status.is_none() {
            self.kill_group();
            let _ = self.child.wait();
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn collect(shell: &mut Shell) -> (String, Value) {
        let mut output = String::new();
        let deadline = Instant::now() + Duration::from_secs(3);
        loop {
            let (chunk, done) = shell.poll().unwrap();
            if let Some(chunk) = chunk {
                output.push_str(&chunk);
            }
            if let Some(done) = done {
                return (output, done);
            }
            assert!(Instant::now() < deadline);
            std::thread::sleep(Duration::from_millis(2));
        }
    }

    #[test]
    fn shell_preserves_exit_status_and_stops_its_group() {
        let root = crate::supervisor::scoped::Directory::new().unwrap();
        let mut shell = Shell::start(&root.0, "printf hello; exit 7").unwrap();
        let (output, done) = collect(&mut shell);
        assert_eq!(output, "hello");
        assert_eq!(done["exit_status"], 7);
        let mut shell = Shell::start(&root.0, "/bin/sleep 30 & wait").unwrap();
        shell.stop("cancelled");
        let (_, done) = collect(&mut shell);
        assert_eq!(done["stopped"], "cancelled");
        assert_eq!(done["signal"], libc::SIGKILL);
    }
}
