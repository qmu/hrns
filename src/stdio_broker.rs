//! Bounded, sequential parent RPC for inference and isolated execution.
use crate::error::{Context, Result};
use serde_json::{Value, json};
use std::{
    io::Write,
    sync::atomic::{AtomicBool, AtomicU64, Ordering},
    time::{Duration, Instant},
};

const LIMIT: usize = 1024 * 1024;
/// Correlates each reply with its request, so a reply delivered after this
/// process stopped waiting for it can never answer a later request.
static SEQUENCE: AtomicU64 = AtomicU64::new(1);

struct Nonblocking {
    fd: i32,
    flags: i32,
}
impl Nonblocking {
    fn new(fd: i32) -> Result<Self> {
        let flags = unsafe { libc::fcntl(fd, libc::F_GETFL) };
        if flags < 0 || unsafe { libc::fcntl(fd, libc::F_SETFL, flags | libc::O_NONBLOCK) } < 0 {
            return Err(std::io::Error::last_os_error().into());
        }
        Ok(Self { fd, flags })
    }
    fn ready(&self, events: i16, deadline: Instant, cancelled: Option<&AtomicBool>) -> Result<()> {
        loop {
            check_cancelled(cancelled)?;
            if Instant::now() >= deadline {
                bail!("stdio transport deadline exceeded; not retried");
            }
            let mut poll = libc::pollfd {
                fd: self.fd,
                events,
                revents: 0,
            };
            let wait = deadline.saturating_duration_since(Instant::now()).as_millis().clamp(1, 50);
            let result = unsafe { libc::poll(&mut poll, 1, wait as i32) };
            if result < 0 {
                let error = std::io::Error::last_os_error();
                if error.kind() != std::io::ErrorKind::Interrupted {
                    return Err(error.into());
                }
            } else if result > 0 {
                return Ok(());
            }
        }
    }
}
impl Drop for Nonblocking {
    fn drop(&mut self) {
        unsafe {
            libc::fcntl(self.fd, libc::F_SETFL, self.flags);
        }
    }
}

pub fn complete(body: &Value, timeout: u64, deadline: Option<Instant>) -> Result<Value> {
    exchange_with_cancel(body, timeout, "broker_request", "broker_response", None, deadline)
}

pub fn parent_complete(body: &Value, timeout: u64) -> Result<Value> {
    exchange(body, timeout, "model_request", "model_response")
}

pub fn execute(body: &Value, timeout: u64, cancelled: &AtomicBool) -> Result<Value> {
    exchange_with_cancel(body, timeout, "executor_request", "executor_response", Some(cancelled), None)
}

fn check_cancelled(cancelled: Option<&AtomicBool>) -> Result<()> {
    #[cfg(feature = "full")]
    if crate::controller::idle_transport::interrupted() { bail!("cancelled") }
    if crate::CANCELLED.load(Ordering::Relaxed)
        || cancelled.is_some_and(|flag|flag.load(Ordering::Relaxed)) {
        bail!("cancelled");
    }
    Ok(())
}

/// Parent owns authorization and immutable backing. This validates only the
/// bounded page contract; it does not certify content hashes or storage truth.
pub fn read_artifact(id: &str, offset: u64, limit: usize, timeout: u64) -> Result<Value> {
    if id.len() != 64
        || !id
            .bytes()
            .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
        || offset > 8 * 1024 * 1024
        || !(4..=4096).contains(&limit)
    {
        bail!("invalid artifact page request");
    }
    let response = exchange(
        &json!({"id":id,"offset":offset,"limit":limit}),
        timeout,
        "artifact_request",
        "artifact_response",
    )?;
    validate_artifact_page(&response, id, offset, limit)?;
    Ok(response)
}

fn validate_artifact_page(page: &Value, id: &str, offset: u64, limit: usize) -> Result<()> {
    if page == &json!({"error":"artifact_unavailable"}) {
        bail!("parent artifact unavailable");
    }
    let valid = || -> Option<()> {
        let fields = page.as_object()?;
        if fields.len() != 6 || page["id"].as_str()? != id || page["offset"].as_u64()? != offset {
            return None;
        }
        let content = page["content"].as_str()?;
        let next = page["next_offset"].as_u64()?;
        let total = page["total_bytes"].as_u64()?;
        if content.len() > limit
            || total > 8 * 1024 * 1024
            || next != offset.checked_add(content.len() as u64)?
            || next > total
            || page["eof"].as_bool()? != (next == total)
            || (next == offset && next != total)
        {
            return None;
        }
        Some(())
    };
    if valid().is_none() {
        bail!("invalid parent artifact page");
    }
    Ok(())
}

fn exchange(body: &Value, timeout: u64, request_type: &str, response_type: &str) -> Result<Value> {
    exchange_with_cancel(body,timeout,request_type,response_type,None,None)
}

fn exchange_with_cancel(body: &Value, timeout: u64, request_type: &str, response_type: &str,
    cancelled: Option<&AtomicBool>, call_deadline: Option<Instant>) -> Result<Value> {
    check_cancelled(cancelled)?;
    let seq = SEQUENCE.fetch_add(1, Ordering::Relaxed);
    let mut request = serde_json::to_vec(&json!({"type":request_type, "request":body, "seq":seq}))?;
    if request.len() > 4 * LIMIT {
        bail!("stdio transport request exceeds limit");
    }
    request.push(b'\n');
    let deadline = Instant::now() + Duration::from_secs(timeout);
    let deadline = call_deadline.map_or(deadline, |cap| cap.min(deadline));
    let mut stdout = std::io::stdout().lock();
    stdout.flush()?;
    let input = Nonblocking::new(0)?;
    let output = Nonblocking::new(1)?;
    let mut pending = request.as_slice();
    while !pending.is_empty() {
        output.ready(libc::POLLOUT, deadline, cancelled)?;
        check_cancelled(cancelled)?;
        let written = unsafe { libc::write(1, pending.as_ptr().cast(), pending.len()) };
        if written > 0 {
            pending = &pending[written as usize..];
        } else if written == 0 {
            bail!("stdio transport disconnected; not retried");
        } else {
            let error = std::io::Error::last_os_error();
            if !matches!(
                error.kind(),
                std::io::ErrorKind::WouldBlock | std::io::ErrorKind::Interrupted
            ) {
                return Err(error.into());
            }
        }
    }
    let mut response = Vec::new();
    let mut stale = 0;
    loop {
        input.ready(libc::POLLIN, deadline, cancelled)?;
        check_cancelled(cancelled)?;
        let mut buffer = [0; 4096];
        let size = unsafe { libc::read(0, buffer.as_mut_ptr().cast(), buffer.len()) };
        if size == 0 {
            bail!("stdio transport disconnected; not retried");
        }
        if size < 0 {
            let error = std::io::Error::last_os_error();
            if matches!(
                error.kind(),
                std::io::ErrorKind::WouldBlock | std::io::ErrorKind::Interrupted
            ) {
                continue;
            }
            return Err(error.into());
        }
        response.extend_from_slice(&buffer[..size as usize]);
        while let Some(end) = response.iter().position(|byte| *byte == b'\n') {
            if end > LIMIT {
                bail!("stdio transport response exceeds limit");
            }
            let envelope: Value = crate::json_bounds::parse(&response[..end])?;
            response.drain(..=end);
            if envelope["type"] != response_type
                || envelope.as_object().is_none_or(|v| v.len() != 3)
                || !envelope["seq"].is_u64()
            {
                bail!("invalid stdio transport response envelope");
            }
            if envelope["seq"] != seq {
                // A late reply to an abandoned earlier request; never reuse it.
                stale += 1;
                if stale > 8 || envelope["seq"].as_u64() >= Some(seq) {
                    bail!("unexpected stdio transport response sequence");
                }
                continue;
            }
            if !response.is_empty() {
                bail!("extra stdio transport response data");
            }
            check_cancelled(cancelled)?;
            return envelope
                .get("response")
                .cloned()
                .context("missing stdio transport response");
        }
        if response.len() > LIMIT + 1 {
            bail!("stdio transport response exceeds limit");
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn cancelled_executor_stdio_request_stops_before_transport() {
        let cancelled=AtomicBool::new(true);
        let error=execute(&json!({"argv":["true"]}),1,&cancelled).unwrap_err();
        assert_eq!(error.to_string(),"cancelled");
    }

    #[test]
    fn waiting_executor_stdio_observes_job_cancellation() {
        use std::{os::fd::{AsRawFd, FromRawFd},sync::Arc};
        let mut fds=[0;2];
        assert_eq!(unsafe {libc::pipe(fds.as_mut_ptr())},0);
        let input=unsafe {std::fs::File::from_raw_fd(fds[0])};
        let output=unsafe {std::fs::File::from_raw_fd(fds[1])};
        let nonblocking=Nonblocking::new(input.as_raw_fd()).unwrap();
        let cancelled=Arc::new(AtomicBool::new(false));
        let signal=cancelled.clone();
        let thread=std::thread::spawn(move || {
            std::thread::sleep(Duration::from_millis(20));
            signal.store(true,Ordering::Relaxed);
        });
        let error=nonblocking.ready(libc::POLLIN,Instant::now()+Duration::from_secs(1),
            Some(&cancelled)).unwrap_err();
        thread.join().unwrap();
        assert_eq!(error.to_string(),"cancelled");
        drop(output);
    }

    #[test]
    fn artifact_pages_require_consistent_bounded_utf8_metadata() {
        let id = "a".repeat(64);
        let page =
            json!({"id":id,"offset":0,"next_offset":3,"total_bytes":3,"content":"日","eof":true});
        assert!(validate_artifact_page(&page, &id, 0, 4).is_ok());
        for (key, bad) in [
            ("id", json!("b".repeat(64))),
            ("offset", json!(true)),
            ("next_offset", json!(1)),
            ("total_bytes", json!(9_000_000)),
            ("eof", json!(false)),
            ("content", json!("oversized")),
        ] {
            let mut changed = page.clone();
            changed[key] = bad;
            assert!(
                validate_artifact_page(&changed, &id, 0, 4).is_err(),
                "{key}"
            );
        }
        let mut extra = page.clone();
        extra["extra"] = json!(true);
        assert!(validate_artifact_page(&extra, &id, 0, 4).is_err());
        let no_progress =
            json!({"id":id,"offset":0,"next_offset":0,"total_bytes":3,"content":"","eof":false});
        assert!(validate_artifact_page(&no_progress, &id, 0, 4).is_err());
        assert!(
            validate_artifact_page(&json!({"error":"artifact_unavailable"}), &id, 0, 4).is_err()
        );
    }
}
