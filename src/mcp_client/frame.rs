//! Charge wire bytes while reading, queued, and being consumed.
use std::io::{self, Read};
use std::sync::{Arc, Condvar, Mutex, OnceLock};
use std::time::Instant;

pub(super) const MAX_FRAME_BYTES: usize = 4 * 1024 * 1024;
pub(super) const MAX_QUEUED_FRAMES: usize = 32;
const CHUNK_BYTES: usize = 8192;
// Keep boundary probes available even when payload capacity is exhausted.
const MAX_PROBES: usize = 32;

pub(super) struct Budget {
    state: Mutex<Usage>,
    global: Arc<Pool>,
    max: usize,
}

struct Pool {
    state: Mutex<Usage>,
    changed: Condvar,
    max: usize,
}

impl Budget {
    #[cfg(test)]
    pub(super) fn bytes_used(&self) -> usize {
        self.state.lock().unwrap().bytes
    }

    pub(super) fn connection() -> Arc<Self> {
        Self::in_pool(global().clone())
    }

    fn in_pool(global: Arc<Pool>) -> Arc<Self> {
        Arc::new(Self {
            state: Mutex::default(),
            global,
            max: MAX_FRAME_BYTES,
        })
    }
}

#[derive(Default)]
struct Usage {
    bytes: usize,
    probes: usize,
    // Global committed bytes and the local count of readers sharing admission.
    committed: usize,
    readers: usize,
}

fn global() -> &'static Arc<Pool> {
    static BUDGET: OnceLock<Arc<Pool>> = OnceLock::new();
    BUDGET.get_or_init(|| {
        Arc::new(Pool {
            state: Mutex::default(),
            changed: Condvar::new(),
            max: if crate::config::machine_memory_bytes()
                .is_some_and(|bytes| bytes <= 1024 * 1024 * 1024)
            {
                2 * MAX_FRAME_BYTES
            } else {
                8 * MAX_FRAME_BYTES
            } - MAX_PROBES,
        })
    })
}

/// Reserve the remaining room for one complete frame on this connection. Queued
/// and consumed frames use actual bytes. Nested HTTP callbacks share admission.
struct Admission(Arc<Budget>);

impl Admission {
    fn acquire(connection: &Arc<Budget>, deadline: Instant) -> io::Result<Self> {
        let pool = &connection.global;
        let mut all = pool.state.lock().unwrap();
        loop {
            {
                let mut local = connection.state.lock().unwrap();
                let headroom = connection.max - local.bytes;
                if local.readers != 0 || headroom <= pool.max - all.committed {
                    if local.readers == 0 {
                        all.committed += headroom;
                    }
                    local.readers += 1;
                    return Ok(Self(connection.clone()));
                }
            }
            all = wait(pool, all, deadline)?;
        }
    }
}

impl Drop for Admission {
    fn drop(&mut self) {
        let connection = &self.0;
        let mut all = connection.global.state.lock().unwrap();
        let mut local = connection.state.lock().unwrap();
        local.readers -= 1;
        if local.readers == 0 {
            all.committed -= connection.max - local.bytes;
            connection.global.changed.notify_all();
        }
    }
}

fn wait<'a>(
    pool: &'a Pool,
    state: std::sync::MutexGuard<'a, Usage>,
    deadline: Instant,
) -> io::Result<std::sync::MutexGuard<'a, Usage>> {
    let left = deadline.saturating_duration_since(Instant::now());
    if left.is_zero() {
        return Err(io::Error::new(
            io::ErrorKind::TimedOut,
            "MCP frame byte budget timed out",
        ));
    }
    Ok(pool.changed.wait_timeout(state, left).unwrap().0)
}

pub(super) struct Lease {
    connection: Arc<Budget>,
    bytes: usize,
    probe: bool,
}

impl Lease {
    fn empty(connection: &Arc<Budget>) -> Self {
        Self {
            connection: connection.clone(),
            bytes: 0,
            probe: false,
        }
    }

    fn reserve(
        connection: &Arc<Budget>,
        want: usize,
        deadline: Instant,
        wait_local: bool,
    ) -> io::Result<Self> {
        let mut all = connection.global.state.lock().unwrap();
        loop {
            {
                let mut local = connection.state.lock().unwrap();
                // HTTP callbacks run synchronously while the outer response
                // still holds its lease. A full connection can check EOF, but
                // must never wait for that outer lease to become available.
                if want == 0 || (!wait_local && local.bytes == connection.max) {
                    if all.probes < MAX_PROBES && local.probes == 0 {
                        all.probes += 1;
                        local.probes += 1;
                        return Ok(Self {
                            connection: connection.clone(),
                            bytes: 0,
                            probe: true,
                        });
                    }
                } else {
                    debug_assert!(local.readers != 0);
                    let bytes = want.min(connection.max - local.bytes);
                    if bytes != 0 {
                        all.bytes += bytes;
                        local.bytes += bytes;
                        return Ok(Self {
                            connection: connection.clone(),
                            bytes,
                            probe: false,
                        });
                    }
                }
            }
            all = wait(&connection.global, all, deadline)?;
        }
    }

    fn refund(&mut self, bytes: usize) {
        if bytes == 0 && !self.probe {
            return;
        }
        let mut all = self.connection.global.state.lock().unwrap();
        let mut local = self.connection.state.lock().unwrap();
        all.bytes -= bytes;
        if local.readers == 0 {
            all.committed -= bytes;
        }
        local.bytes -= bytes;
        self.bytes -= bytes;
        if self.probe {
            all.probes -= 1;
            local.probes -= 1;
            self.probe = false;
        }
        self.connection.global.changed.notify_all();
    }
}

impl Drop for Lease {
    fn drop(&mut self) {
        self.refund(self.bytes);
    }
}

pub(super) struct Frame {
    pub(super) bytes: Vec<u8>,
    lease: Lease,
    admission: Option<Admission>,
    deadline: Option<Instant>,
}

impl Frame {
    pub(super) fn wire_bytes(&self) -> usize {
        self.lease.bytes
    }
}

pub(super) struct Reader<R> {
    input: R,
    ready: Option<fn(&R, Option<Instant>) -> io::Result<()>>,
    http: Option<HttpInput>,
    pending: Lease,
    chunk: [u8; CHUNK_BYTES],
    at: usize,
    end: usize,
}

impl<R: Read> Reader<R> {
    pub(super) fn new(input: R, ready: fn(&R, Option<Instant>) -> io::Result<()>) -> Self {
        Self::with_budget(input, Some(ready), &Budget::connection())
    }

    pub(super) fn http(input: R, connection: &Arc<Budget>, http: Option<HttpInput>) -> Self {
        let mut reader = Self::with_budget(input, None, connection);
        reader.http = http;
        reader
    }

    pub(super) fn buffered_only(&self) {
        if let Some(http) = &self.http {
            http.0.lock().unwrap().buffered_only = true;
        }
    }

    fn with_budget(
        input: R,
        ready: Option<fn(&R, Option<Instant>) -> io::Result<()>>,
        connection: &Arc<Budget>,
    ) -> Self {
        Self {
            input,
            ready,
            http: None,
            pending: Lease::empty(connection),
            chunk: [0; CHUNK_BYTES],
            at: 0,
            end: 0,
        }
    }

    pub(super) fn wait_ready(&self) -> io::Result<()> {
        if self.at == self.end && let Some(ready) = self.ready {
            ready(&self.input, None)?;
        }
        Ok(())
    }

    pub(super) fn charge(&self, bytes: usize, deadline: Instant) -> io::Result<Lease> {
        let connection = &self.pending.connection;
        let _admission = Admission::acquire(connection, deadline)?;
        let lease = Lease::reserve(connection, bytes, deadline, true)?;
        if lease.bytes < bytes { return Err(oversize()); }
        Ok(lease)
    }

    pub(super) fn stream(&mut self, line: bool, deadline: Instant) -> Stream<'_, R> {
        let frame = self.frame();
        Stream { reader: self, frame, deadline, line, done: false }
    }

    pub(super) fn frame(&self) -> Frame {
        Frame {
            bytes: Vec::new(),
            lease: Lease::empty(&self.pending.connection),
            admission: None,
            deadline: None,
        }
    }

    /// Append through a newline, or through EOF for a JSON response body.
    /// Returns false at EOF, possibly with a final unterminated line.
    pub(super) fn append(
        &mut self,
        frame: &mut Frame,
        line: bool,
        limit: usize,
        deadline: impl Fn() -> Instant,
    ) -> io::Result<bool> {
        loop {
            let remaining = limit - frame.wire_bytes();
            if self.at == self.end {
                if let Some(ready) = self.ready {
                    ready(&self.input, frame.deadline)?;
                }
                let deadline = *frame.deadline.get_or_insert_with(&deadline);
                let n = self.read_chunk(frame, remaining.min(CHUNK_BYTES), deadline)?;
                if n == 0 {
                    if self.ready.is_some() {
                        frame.admission.take();
                    }
                    return Ok(false);
                }
                self.at = 0;
                self.end = n;
            } else if frame.admission.is_none() {
                let deadline = *frame.deadline.get_or_insert_with(&deadline);
                frame.admission = Some(Admission::acquire(&self.pending.connection, deadline)?);
            }
            let pending = &self.chunk[self.at..self.end];
            let newline = line
                .then(|| pending.iter().position(|byte| *byte == b'\n'))
                .flatten();
            let n = newline.map_or(pending.len(), |at| at + 1);
            if n > remaining {
                return Err(oversize());
            }
            let needed = frame.bytes.len() + n;
            if needed > frame.bytes.capacity() {
                let capacity = needed.max(frame.bytes.capacity() * 2).min(limit);
                frame.bytes.reserve_exact(capacity - frame.bytes.len());
            }
            frame.bytes.extend_from_slice(&pending[..n]);
            self.pending.bytes -= n;
            frame.lease.bytes += n;
            self.at += n;
            if newline.is_some() {
                if self.ready.is_some() {
                    frame.admission.take();
                }
                return Ok(true);
            }
        }
    }

    fn read_chunk(
        &mut self,
        frame: &mut Frame,
        want: usize,
        deadline: Instant,
    ) -> io::Result<usize> {
        if Instant::now() >= deadline {
            return Err(io::Error::new(
                io::ErrorKind::TimedOut,
                "MCP frame read timed out",
            ));
        }
        let connection = &self.pending.connection;
        let window = ReadWindow {
            connection: connection.clone(),
            admission: frame.admission.take(),
            lease: None,
            deadline,
            want,
            wait_local: self.ready.is_some(),
        };
        let (window, n) = if let Some(http) = &self.http {
            let count = want
                .min(connection.max - connection.state.lock().unwrap().bytes)
                .max(1);
            http.read(window, &mut self.input, &mut self.chunk[..count])?
        } else {
            let mut window = window;
            window.reserve()?;
            let count = window.lease.as_ref().unwrap().count();
            let n = read(&mut self.input, &mut self.chunk[..count])?;
            (window, n)
        };
        frame.admission = window.admission;
        if n != 0 {
            let mut lease = window
                .lease
                .ok_or_else(|| io::Error::other("MCP HTTP input was not budgeted"))?;
            if lease.probe || n > lease.bytes {
                return Err(oversize());
            }
            lease.refund(lease.bytes - n);
            self.pending = lease;
        }
        Ok(n)
    }
}

/// Charge each input chunk to the ordinary connection and global frame pools.
/// Consumed bytes can be released because no wire copy survives a streaming read.
pub(super) struct Stream<'a, R> {
    reader: &'a mut Reader<R>,
    frame: Frame,
    deadline: Instant,
    line: bool,
    done: bool,
}

impl<R: Read> Read for Stream<'_, R> {
    fn read(&mut self, out: &mut [u8]) -> io::Result<usize> {
        if self.done || out.is_empty() { return Ok(0); }
        if crate::CANCELLED.load(std::sync::atomic::Ordering::Relaxed) {
            return Err(io::Error::other("MCP stream cancelled"));
        }
        let reader = &mut self.reader;
        if reader.at == reader.end {
            if let Some(ready) = reader.ready {
                ready(&reader.input, Some(self.deadline))?;
            }
            let size = reader.read_chunk(&mut self.frame, CHUNK_BYTES, self.deadline)?;
            reader.at = 0;
            reader.end = size;
            if size == 0 { self.done = true; return Ok(0); }
        }
        let rest = &reader.chunk[reader.at..reader.end];
        let mut count = rest.len().min(out.len());
        if self.line && let Some(index) = rest[..count].iter().position(|&byte| byte == b'\n') {
            count = index + 1;
            self.done = true;
        }
        out[..count].copy_from_slice(&rest[..count]);
        reader.at += count;
        reader.pending.refund(count);
        Ok(count)
    }
}

fn oversize() -> io::Error {
    io::Error::other("MCP response exceeds its byte limit")
}

pub(super) fn poll_readable(
    input: &impl std::os::fd::AsRawFd,
    deadline: Option<Instant>,
) -> io::Result<()> {
    if !poll_io(input, libc::POLLIN, deadline)? {
        return Err(io::Error::new(
            io::ErrorKind::TimedOut,
            "MCP partial stdio frame timed out",
        ));
    }
    Ok(())
}

pub(super) fn poll_io(
    input: &impl std::os::fd::AsRawFd,
    events: libc::c_short,
    deadline: Option<Instant>,
) -> io::Result<bool> {
    let mut fd = libc::pollfd {
        fd: input.as_raw_fd(),
        events,
        revents: 0,
    };
    loop {
        let millis = deadline.map_or(-1, |end| {
            let left = end.saturating_duration_since(Instant::now());
            left.as_millis()
                .max(u128::from(!left.is_zero()))
                .min(i32::MAX as u128) as i32
        });
        match unsafe { libc::poll(&mut fd, 1, millis) } {
            0 if deadline.is_some_and(|end| Instant::now() < end) => continue,
            0 => return Ok(false),
            n if n > 0 => return Ok(true),
            _ => {
                let error = io::Error::last_os_error();
                if error.kind() != io::ErrorKind::Interrupted {
                    return Err(error);
                }
            }
        }
    }
}

fn read(input: &mut impl Read, out: &mut [u8]) -> io::Result<usize> {
    loop {
        match input.read(out) {
            Err(error) if error.kind() == io::ErrorKind::Interrupted => (),
            result => return result,
        }
    }
}

impl Lease {
    fn count(&self) -> usize {
        if self.probe { 1 } else { self.bytes }
    }
}

struct ReadWindow {
    connection: Arc<Budget>,
    admission: Option<Admission>,
    lease: Option<Lease>,
    deadline: Instant,
    want: usize,
    wait_local: bool,
}

impl ReadWindow {
    fn reserve(&mut self) -> io::Result<()> {
        if self.admission.is_none() {
            self.admission = Some(Admission::acquire(&self.connection, self.deadline)?);
        }
        self.lease = Some(Lease::reserve(
            &self.connection,
            self.want,
            self.deadline,
            self.wait_local,
        )?);
        Ok(())
    }
}

/// Allows ureq to obtain network input without a speculative payload lease.
/// Transport buffers are fixed-size staging for headers and encoded bytes. The
/// frame reservation is made before ureq can decode them into payload storage.
#[derive(Clone, Default)]
pub(super) struct HttpInput(Arc<Mutex<HttpState>>);

impl std::fmt::Debug for HttpInput {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str("HttpInput")
    }
}

#[derive(Default)]
struct HttpState {
    buffered: bool,
    buffered_only: bool,
    window: Option<ReadWindow>,
}

impl HttpInput {
    fn read(
        &self,
        mut window: ReadWindow,
        input: &mut impl Read,
        out: &mut [u8],
    ) -> io::Result<(ReadWindow, usize)> {
        // Temporarily hand the window to the transport. A body read can consume
        // buffered input or call await_input multiple times to decode framing.
        {
            let mut state = self.0.lock().unwrap();
            if state.buffered {
                window.reserve()?;
            }
            state.window = Some(window);
        }
        let result = read(input, out);
        let mut state = self.0.lock().unwrap();
        let window = state.window.take().unwrap();
        let n = match result {
            Err(err)
                if state.buffered_only
                    && err
                        .get_ref()
                        .is_some_and(|source| source.is::<BufferedEnd>()) =>
            {
                0
            }
            other => other?,
        };
        Ok((window, n))
    }

    pub(super) fn note_buffered(&self, buffered: bool) {
        self.0.lock().unwrap().buffered = buffered;
    }

    pub(super) fn before_input(&self) -> io::Result<()> {
        let mut state = self.0.lock().unwrap();
        if state.buffered_only {
            return Err(io::Error::other(BufferedEnd));
        }
        if let Some(window) = &mut state.window {
            window.lease.take();
            if window.connection.state.lock().unwrap().bytes == 0 {
                window.admission.take();
            }
        }
        Ok(())
    }

    pub(super) fn after_input(&self, buffered: bool) -> io::Result<()> {
        let mut state = self.0.lock().unwrap();
        state.buffered = buffered;
        if buffered && let Some(window) = &mut state.window {
            window.reserve()?;
        }
        Ok(())
    }
}

#[derive(Debug)]
struct BufferedEnd;

impl std::fmt::Display for BufferedEnd {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str("end of buffered MCP input")
    }
}

impl std::error::Error for BufferedEnd {}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Write;
    use std::os::unix::net::UnixStream;
    use std::sync::mpsc;
    use std::time::Duration;

    #[test]
    fn mcp_connection_http_callback_shares_the_outer_response_budget() {
        let budget = Budget::connection();
        let mut outer = Reader::http(
            std::io::repeat(b' ').take((MAX_FRAME_BYTES - 4) as u64),
            &budget,
            None,
        );
        let mut body = outer.frame();
        let deadline = || Instant::now() + Duration::from_secs(1);
        outer
            .append(&mut body, false, MAX_FRAME_BYTES, deadline)
            .unwrap();
        for bytes in [b"1234".as_slice(), b"12345".as_slice()] {
            let mut inner = Reader::http(bytes, &budget, None);
            let mut frame = inner.frame();
            let read = inner.append(&mut frame, false, MAX_FRAME_BYTES, deadline);
            if bytes.len() == 4 {
                read.unwrap();
                assert_eq!(frame.bytes, bytes);
            } else {
                assert!(read.unwrap_err().to_string().contains("byte limit"));
            }
        }
    }

    #[test]
    fn mcp_connection_low_memory_allows_two_boundary_frames_to_finish() {
        use std::cell::Cell;
        struct Split {
            read: Cell<usize>,
            at_boundary: mpsc::Sender<()>,
            resume: mpsc::Receiver<()>,
        }
        const SPLIT: usize = MAX_FRAME_BYTES - 16;
        fn ready(input: &Split, _: Option<Instant>) -> io::Result<()> {
            if input.read.get() == SPLIT {
                input.at_boundary.send(()).unwrap();
                input.resume.recv_timeout(Duration::from_secs(3)).unwrap();
            }
            Ok(())
        }
        impl Read for Split {
            fn read(&mut self, out: &mut [u8]) -> io::Result<usize> {
                let offset = self.read.get();
                let end = if offset < SPLIT {
                    SPLIT
                } else {
                    MAX_FRAME_BYTES
                };
                let n = out.len().min(end - offset);
                out[..n].fill(b' ');
                if n != 0 && offset + n == MAX_FRAME_BYTES {
                    out[n - 1] = b'\n';
                }
                self.read.set(offset + n);
                Ok(n)
            }
        }
        let pool = Arc::new(Pool {
            state: Mutex::default(),
            changed: Condvar::new(),
            max: 2 * MAX_FRAME_BYTES - MAX_PROBES,
        });
        let (at_boundary, arrived) = mpsc::channel();
        std::thread::scope(|threads| {
            let mut workers = Vec::new();
            for _ in 0..2 {
                let (resume, wait) = mpsc::channel();
                let input = Split {
                    read: Cell::new(0),
                    at_boundary: at_boundary.clone(),
                    resume: wait,
                };
                let budget = Budget::in_pool(pool.clone());
                workers.push((
                    resume,
                    threads.spawn(move || {
                        let mut reader = Reader::with_budget(input, Some(ready), &budget);
                        let mut frame = reader.frame();
                        let deadline = Instant::now() + Duration::from_secs(2);
                        reader.append(&mut frame, true, MAX_FRAME_BYTES, || deadline)?;
                        Ok::<_, io::Error>(frame.wire_bytes())
                    }),
                ));
            }
            arrived.recv_timeout(Duration::from_secs(1)).unwrap();
            // Give concurrent readers a chance to reach the split. Finishing one
            // frame must never depend on the other reader releasing its bytes.
            let _ = arrived.recv_timeout(Duration::from_millis(150));
            for (resume, _) in &workers {
                resume.send(()).unwrap();
            }
            for (_, worker) in workers {
                assert_eq!(worker.join().unwrap().unwrap(), MAX_FRAME_BYTES);
            }
        });
        assert_eq!(pool.state.lock().unwrap().bytes, 0);
    }

    #[test]
    fn mcp_connection_partial_stdio_has_an_absolute_deadline() {
        for complete in [true, false] {
            let (input, mut writer) = UnixStream::pair().unwrap();
            writer.write_all(b"read").unwrap();
            let peer = std::thread::spawn(move || {
                if complete {
                    writer.write_all(b"y\n").unwrap();
                } else {
                    std::thread::sleep(Duration::from_millis(300));
                }
            });
            let mut reader = Reader::new(input, poll_readable);
            let budget = reader.pending.connection.clone();
            let mut frame = reader.frame();
            let deadline = Instant::now() + Duration::from_millis(80);
            let result = reader.append(&mut frame, true, MAX_FRAME_BYTES, || deadline);
            if complete {
                assert!(result.unwrap());
                assert_eq!(frame.bytes, b"ready\n");
            } else {
                assert_eq!(result.unwrap_err().kind(), io::ErrorKind::TimedOut);
            }
            drop(frame);
            drop(reader);
            assert_eq!(budget.bytes_used(), 0);
            peer.join().unwrap();
        }
    }

    #[test]
    fn mcp_connection_idle_input_has_no_lease_and_frame_keeps_its_bytes() {
        let (input, mut writer) = UnixStream::pair().unwrap();
        let (ready, reached_poll) = mpsc::channel();
        let (sender, receiver) = mpsc::channel();
        struct Observed(UnixStream, mpsc::Sender<()>);
        impl std::os::fd::AsRawFd for Observed {
            fn as_raw_fd(&self) -> std::os::fd::RawFd {
                self.0.as_raw_fd()
            }
        }
        impl Read for Observed {
            fn read(&mut self, out: &mut [u8]) -> io::Result<usize> {
                self.0.read(out)
            }
        }
        let reader = Reader::new(Observed(input, ready), |input, deadline| {
            input.1.send(()).unwrap();
            poll_readable(input, deadline)
        });
        let budget = reader.pending.connection.clone();
        let worker = std::thread::spawn(move || {
            let mut reader = reader;
            let mut frame = reader.frame();
            reader
                .append(&mut frame, true, MAX_FRAME_BYTES, || {
                    Instant::now() + Duration::from_secs(1)
                })
                .unwrap();
            sender.send(frame).unwrap();
        });
        reached_poll.recv().unwrap();
        assert_eq!(budget.state.lock().unwrap().bytes, 0);
        writer.write_all(b"ready\n").unwrap();
        let frame = receiver.recv_timeout(Duration::from_secs(1)).unwrap();
        assert_eq!(frame.bytes, b"ready\n");
        assert_eq!(budget.state.lock().unwrap().bytes, 6);
        drop(frame);
        assert_eq!(budget.state.lock().unwrap().bytes, 0);
        worker.join().unwrap();
    }
}
