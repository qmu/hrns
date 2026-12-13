//! Bounded tail capture for commands and Full agents run by the fan parent.
use crate::error::Result;
use std::collections::VecDeque;
use std::io::{self, Read};
use std::os::fd::AsRawFd;
use std::process::Child;
use std::time::{Duration, Instant};
use std::sync::atomic::{AtomicBool,Ordering};

#[derive(Default)]
struct Tail {
    bytes: VecDeque<u8>,
    omitted: usize,
}

impl Tail {
    fn push(&mut self, bytes: &[u8], limit: usize) {
        let drop = (self.bytes.len() + bytes.len()).saturating_sub(limit);
        let from_queue = drop.min(self.bytes.len());
        self.bytes.drain(..from_queue);
        self.bytes.extend(&bytes[drop - from_queue..]);
        self.omitted = self.omitted.saturating_add(drop);
    }

    fn text(mut self, limit: usize) -> String {
        let bytes = self.bytes.make_contiguous();
        let utf8_start = if self.omitted == 0 { 0 } else {
            bytes.iter().take_while(|byte| *byte & 0xc0 == 0x80).count()
        };
        let text = String::from_utf8_lossy(&bytes[utf8_start..]);
        let mut start = text.len().saturating_sub(limit);
        while !text.is_char_boundary(start) { start += 1; }
        let omitted = self.omitted.saturating_add(utf8_start).saturating_add(start);
        if omitted == 0 { text.into_owned() }
        else { format!("[... {omitted} bytes omitted ...]\n{}", &text[start..]) }
    }
}

fn drain(pipe: &mut Option<impl Read>, tail: &mut Tail, limit: usize) -> io::Result<()> {
    let Some(reader) = pipe.as_mut() else { return Ok(()) };
    let mut buffer = [0; 8192];
    // Return to the deadline check even if a child continually writes.
    for _ in 0..128 {
        match reader.read(&mut buffer) {
            Ok(0) => { *pipe = None; break; }
            Ok(size) => tail.push(&buffer[..size], limit),
            Err(error) if error.kind() == io::ErrorKind::Interrupted => continue,
            Err(error) if error.kind() == io::ErrorKind::WouldBlock => break,
            Err(error) => return Err(error),
        }
    }
    Ok(())
}

pub(super) struct Output {
    pub code: Option<i32>,
    pub stdout: String,
    pub stderr: String,
    pub timed_out: bool,
    pub cancelled: bool,
}

/// Caller starts this child as leader of its own process group.
pub(super) fn wait_command(child: Child, timeout: u64, limit: usize,cancelled:&AtomicBool) -> Result<Output> {
    wait_with_grace(child,timeout,limit,None,cancelled)
}

/// Native agent signal handlers clean up their foreground command groups.
/// Timeout remains timeout even if the handler exits within this bounded grace.
pub(super) fn wait_agent(child: Child, timeout: u64, limit: usize,cancelled:&AtomicBool) -> Result<Output> {
    wait_with_grace(child,timeout,limit,Some(Duration::from_secs(2)),cancelled)
}

fn wait_with_grace(mut child:Child,timeout:u64,limit:usize,grace:Option<Duration>,cancelled:&AtomicBool)->Result<Output> {
    let mut reaped=false;
    let result = capture(&mut child, Duration::from_secs(timeout), limit,grace,&mut reaped,cancelled);
    if result.is_err() {
        if grace.is_none() && !reaped {kill_group(child.id());}
        let _ = child.kill();
        let _ = child.wait();
    }
    result
}

fn kill_group(pid:u32) {
    // The leader remains owned and unreaped until after this signal.
    unsafe {libc::kill(-(pid as i32),libc::SIGKILL);}
}

fn command_status(child:&mut Child)->Result<Option<std::process::ExitStatus>> {
    // Observe exit without reaping: a reused leader PID must never name a
    // different process group when we kill remaining members on normal exit.
    let mut info:libc::siginfo_t=unsafe {std::mem::zeroed()};
    if unsafe {libc::waitid(libc::P_PID,child.id() as libc::id_t,&mut info,libc::WEXITED|libc::WNOHANG|libc::WNOWAIT)}<0 {
        let error=io::Error::last_os_error();
        if error.kind()==io::ErrorKind::Interrupted {return Ok(None);}
        return Err(error.into());
    }
    if unsafe {info.si_pid()}==0 {return Ok(None);}
    kill_group(child.id());
    Ok(Some(child.wait()?))
}

fn capture(child: &mut Child, timeout: Duration, limit: usize, grace:Option<Duration>,reaped:&mut bool,cancelled:&AtomicBool) -> Result<Output> {
    let mut stdout = child.stdout.take();
    let mut stderr = child.stderr.take();
    for fd in [stdout.as_ref().map(AsRawFd::as_raw_fd), stderr.as_ref().map(AsRawFd::as_raw_fd)].into_iter().flatten() {
        super::node::nonblocking(fd)?;
    }
    let mut out = Tail::default();
    let mut err = Tail::default();
    let started = Instant::now();
    let mut interrupted=None;
    let mut was_cancelled=false;let mut timed_out=false;
    let status = loop {
        was_cancelled|=cancelled.load(Ordering::Acquire);
        drain(&mut stdout, &mut out, limit)?;
        drain(&mut stderr, &mut err, limit)?;
        let status=if grace.is_none() {command_status(child)?} else {child.try_wait()?};
        if let Some(status) = status {
            *reaped=true;
            break status;
        }
        let mut left = timeout.saturating_sub(started.elapsed());
        if left.is_zero() {timed_out=true;}
        if timed_out || was_cancelled {
            left=Duration::ZERO;
            if let Some(grace)=grace {
                let stop=interrupted.get_or_insert_with(|| {
                    // This owned, unreaped child PID cannot have been reused.
                    unsafe {libc::kill(child.id() as i32,libc::SIGINT);}
                    Instant::now()
                });
                left=grace.saturating_sub(stop.elapsed());
            }
            if left.is_zero() {
                if grace.is_none() {kill_group(child.id());}
                let _ = child.kill();
                let status=child.wait()?;*reaped=true;
                break status;
            }
        }
        let mut poll = [
            libc::pollfd { fd: stdout.as_ref().map_or(-1, AsRawFd::as_raw_fd), events: libc::POLLIN, revents: 0 },
            libc::pollfd { fd: stderr.as_ref().map_or(-1, AsRawFd::as_raw_fd), events: libc::POLLIN, revents: 0 },
        ];
        let ready = unsafe { libc::poll(poll.as_mut_ptr(), poll.len() as _, left.as_millis().clamp(1, 20) as i32) };
        if ready < 0 {
            let error = io::Error::last_os_error();
            if error.kind() != io::ErrorKind::Interrupted { return Err(error.into()); }
        }
    };
    // A descendant can still hold a pipe open. Capture bytes already available
    // and close the descriptors without waiting for that descendant's EOF.
    drain(&mut stdout, &mut out, limit)?;
    drain(&mut stderr, &mut err, limit)?;
    Ok(Output { code: status.code(), stdout: out.text(limit), stderr: err.text(limit), timed_out,cancelled:was_cancelled })
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn parent_stop_is_distinct_from_the_child_timeout() {
        let child=std::process::Command::new("sh").args(["-c","exec sleep 30"])
            .stdout(std::process::Stdio::piped()).spawn().unwrap();
        let started=Instant::now();let result=wait_agent(child,30,100,&AtomicBool::new(true)).unwrap();
        assert!(result.cancelled);assert!(!result.timed_out);assert_ne!(result.code,Some(0));
        assert!(started.elapsed()<Duration::from_secs(4));
    }
    #[test]
    fn agent_ignoring_interrupt_is_force_reaped_after_bounded_grace() {
        let child=std::process::Command::new("sh").args(["-c","trap '' INT; printf ready; exec sleep 30"])
            .stdout(std::process::Stdio::piped()).spawn().unwrap();
        let pid=child.id() as i32;let started=Instant::now();
        let result=wait_agent(child,1,100,&AtomicBool::new(false)).unwrap();
        assert!(result.timed_out);assert_eq!(result.code,None);assert_eq!(result.stdout,"ready");
        assert!(started.elapsed()>=Duration::from_secs(3));assert!(started.elapsed()<Duration::from_secs(5));
        assert_eq!(unsafe {libc::waitpid(pid,std::ptr::null_mut(),libc::WNOHANG)},-1);
        assert_eq!(io::Error::last_os_error().raw_os_error(),Some(libc::ECHILD));
    }
}
