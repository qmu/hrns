//! One private publisher, one latest JPEG, at most two authenticated writers.
//! No image bytes pass through the ordinary API or its event history.
use super::*;
use crate::desktop::live::{CAP, DEADLINE, check_peer, send, socket_identity, socket_path};
use std::{
    os::{
        fd::AsRawFd,
        unix::{
            ffi::OsStrExt,
            net::{UnixListener, UnixStream},
        },
    },
    sync::{Arc, Mutex, atomic::AtomicBool},
    thread,
};

#[derive(Default)]
struct Feed {
    id: String,
    target: u8,
    count: u8,
    fps: u8,
    generation: u32,
    frame: Option<Arc<[u8]>>,
    viewers: usize,
    active: usize,
    serial: u64,
}
#[derive(Default)]
struct Hub {
    feed: Mutex<Feed>,
    closed: AtomicBool,
}
struct Viewer(Arc<Hub>, String);
impl Drop for Viewer {
    fn drop(&mut self) {
        let mut feed = self.0.feed.lock().unwrap();
        feed.viewers -= 1;
        if feed.id == self.1 {
            feed.active -= 1;
            if feed.active == 0 {
                feed.frame = None;
            }
        }
    }
}
impl Hub {
    fn join(self: &Arc<Self>, id: &str) -> std::result::Result<Viewer, u16> {
        let mut feed = self.feed.lock().unwrap();
        if id.is_empty() || feed.id != id {
            return Err(404);
        }
        if feed.viewers >= 2 {
            return Err(429);
        }
        feed.viewers += 1;
        feed.active += 1;
        Ok(Viewer(self.clone(), id.to_owned()))
    }
    fn end(&self) {
        let mut feed = self.feed.lock().unwrap();
        *feed = Feed {
            viewers: feed.viewers,
            ..Default::default()
        };
    }
    fn receive(&self, mut io: UnixStream) -> Result<()> {
        io.set_write_timeout(Some(DEADLINE))?;
        let mut name = [0; 32];
        read(&mut io, &mut name)?;
        if !name.iter().all(u8::is_ascii_hexdigit) {
            bail!("invalid live id")
        }
        let id = std::str::from_utf8(&name)?;
        while !self.closed.load(Ordering::Acquire) {
            let mut header = [0; 11];
            read(&mut io, &mut header)?;
            let [target, count, fps] = [header[0], header[1], header[2]];
            let generation = u32::from_be_bytes(header[3..7].try_into()?);
            let size = u32::from_be_bytes(header[7..].try_into()?) as usize;
            if !(1..=4).contains(&count)
                || !(1..=count).contains(&target)
                || !matches!(fps, 3 | 6 | 12)
                || size > CAP
            {
                bail!("invalid live frame")
            }
            let mut jpeg = vec![0; size];
            read(&mut io, &mut jpeg)?;
            let subscribed = {
                let mut f = self.feed.lock().unwrap();
                if f.id.is_empty() {
                    f.id = id.into();
                }
                if f.generation != generation || f.target != target {
                    f.frame = None;
                }
                f.target = target;
                f.count = count;
                f.fps = fps;
                f.generation = generation;
                if f.active > 0 && !jpeg.is_empty() {
                    f.serial += 1;
                    f.frame = Some(jpeg.into());
                }
                f.active > 0
            };
            io.write_all(&[subscribed as u8])?;
        }
        Ok(())
    }
}

fn read(io: &mut UnixStream, mut buf: &mut [u8]) -> Result<()> {
    let deadline = Instant::now() + Duration::from_secs(1);
    while !buf.is_empty() {
        io.set_read_timeout(Some(
            deadline
                .checked_duration_since(Instant::now())
                .context("live timeout")?,
        ))?;
        let n = io.read(buf)?;
        if n == 0 {
            bail!("live disconnected")
        }
        buf = &mut buf[n..];
    }
    Ok(())
}

pub(super) struct Server {
    hub: Arc<Hub>,
    path: PathBuf,
    node: (u64, u64),
    _lock: fs::File,
}
impl Drop for Server {
    fn drop(&mut self) {
        self.hub.closed.store(true, Ordering::Release);
        self.hub.end();
        if socket_identity(&self.path).ok() == Some(self.node) {
            let _ = fs::remove_file(&self.path);
        }
    }
}
impl Server {
    pub(super) fn open(root: &Path, state: &Confined) -> Result<Self> {
        let path = socket_path(root)?;
        let lock = state.private_file("desktop-live.lock", libc::O_RDWR | libc::O_CREAT)?;
        if unsafe { libc::flock(lock.as_raw_fd(), libc::LOCK_EX | libc::LOCK_NB) } != 0 {
            bail!("desktop live server already running")
        }
        if path.try_exists()? {
            socket_identity(&path)?;
            fs::remove_file(&path)?;
        }
        let listener = UnixListener::bind(&path)?;
        let cpath = std::ffi::CString::new(path.as_os_str().as_bytes())?;
        if unsafe {
            libc::fchmodat(
                libc::AT_FDCWD,
                cpath.as_ptr(),
                0o600,
                libc::AT_SYMLINK_NOFOLLOW,
            )
        } != 0
        {
            return Err(io::Error::last_os_error().into());
        }
        let node = socket_identity(&path)?;
        listener.set_nonblocking(true)?;
        let hub = Arc::new(Hub::default());
        let server = Self {
            hub: hub.clone(),
            path,
            node,
            _lock: lock,
        };
        thread::Builder::new()
            .name("live-receiver".into())
            .spawn(move || {
                while !hub.closed.load(Ordering::Acquire) {
                    match listener.accept() {
                        Ok((io, _))
                            if io.set_nonblocking(false).is_ok() && check_peer(&io).is_ok() =>
                        {
                            let _ = hub.receive(io);
                            hub.end();
                        }
                        Ok(_) => (),
                        Err(_) => thread::sleep(Duration::from_millis(25)),
                    }
                }
            })?;
        Ok(server)
    }
    pub(super) fn status(&self) -> Value {
        let f = self.hub.feed.lock().unwrap();
        if f.id.is_empty() {
            return json!({"state":"idle"});
        }
        json!({"id":f.id,"state":if f.frame.is_some() {"streaming"} else {"waiting"},
            "target":f.target,"count":f.count,"fps":f.fps,"generation":f.generation})
    }
    pub(super) fn get(
        &self,
        request: &Request,
        stream: &mut TcpStream,
        lease: auth::Lease,
    ) -> Result<()> {
        if request.method != "GET" {
            return forbidden(stream);
        }
        if request.path == "/api/desktop/live" {
            return respond(
                stream,
                200,
                "application/json",
                &serde_json::to_vec(&self.status())?,
            );
        }
        let id = request
            .query
            .get("id")
            .map(String::as_str)
            .unwrap_or_default();
        let viewer = match self.hub.join(id) {
            Err(code) => return respond(stream, code, "application/json", b"{}"),
            Ok(v) => v,
        };
        let socket = stream.try_clone()?;
        thread::Builder::new()
            .name("live-viewer".into())
            .spawn(move || {
                let _ = viewer.write(socket, lease);
            })?;
        Ok(())
    }
}
impl Viewer {
    fn write(&self, io: TcpStream, lease: auth::Lease) -> Result<()> {
        io.set_nonblocking(true)?;
        io.set_nodelay(true)?;
        let connected = || {
            lease.valid(Instant::now())
                && !self.0.closed.load(Ordering::Acquire)
                && io
                    .peek(&mut [0])
                    .is_err_and(|e| e.kind() == io::ErrorKind::WouldBlock)
        };
        let headers = concat!(
            "HTTP/1.1 200 OK\r\n",
            "Content-Type: multipart/x-mixed-replace; boundary=hrns\r\n",
            "Cache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\n",
            "Content-Security-Policy: default-src 'none'; frame-ancestors 'none'\r\n",
            "Connection: close\r\n\r\n"
        );
        send(&io, &[headers.as_bytes()], connected)?;
        let mut previous = 0;
        while connected() {
            let (generation, serial, frame) = {
                let feed = self.0.feed.lock().unwrap();
                if feed.id != self.1 {
                    break;
                }
                (feed.generation, feed.serial, feed.frame.clone())
            };
            if let Some(jpeg) = frame
                && previous != serial
            {
                let header = format!(
                    "--hrns\r\nContent-Type: image/jpeg\r\nContent-Length: {}\r\nX-Generation: {generation}\r\n\r\n",
                    jpeg.len()
                );
                send(&io, &[header.as_bytes(), &jpeg, b"\r\n"], || {
                    if !connected() {
                        return false;
                    }
                    let feed = self.0.feed.lock().unwrap();
                    feed.id == self.1 && feed.generation == generation
                })?;
                previous = serial;
            } else {
                thread::sleep(Duration::from_millis(15));
            }
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn latest_only_viewer_limit_switch_and_disconnect() {
        let (mut publisher, socket) = UnixStream::pair().unwrap();
        let hub = Arc::new(Hub::default());
        let id = "a".repeat(32);
        thread::scope(|scope| {
            let receiver = scope.spawn(|| {
                let _ = hub.receive(socket);
                hub.end();
            });
            publisher.write_all(id.as_bytes()).unwrap();
            let mut message = |generation: u8, jpeg: &[u8], ack: u8| {
                publisher
                    .write_all(&[
                        generation + 1,
                        2,
                        12,
                        0,
                        0,
                        0,
                        generation,
                        0,
                        0,
                        0,
                        jpeg.len() as u8,
                    ])
                    .unwrap();
                publisher.write_all(jpeg).unwrap();
                let mut reply = [0];
                publisher.read_exact(&mut reply).unwrap();
                assert_eq!(reply, [ack]);
            };
            message(0, &[], 0);
            let a = hub.join(&id).unwrap();
            let b = hub.join(&id).unwrap();
            assert!(matches!(hub.join(&id), Err(429)));
            message(0, b"old", 1);
            let old = Arc::downgrade(hub.feed.lock().unwrap().frame.as_ref().unwrap());
            message(0, b"new", 1);
            assert!(old.upgrade().is_none());
            assert_eq!(hub.feed.lock().unwrap().frame.as_deref(), Some(&b"new"[..]));
            message(1, &[], 1);
            assert!(hub.feed.lock().unwrap().frame.is_none());
            message(1, b"second", 1);
            drop((a, b));
            assert!(hub.feed.lock().unwrap().frame.is_none());
            message(1, b"late", 0);
            drop(publisher);
            receiver.join().unwrap();
            assert!(matches!(hub.join(&id), Err(404)));
        });
    }

    #[test]
    fn live_requires_scoped_bearer_and_revokes_local_and_tailnet_streams() {
        let now = Instant::now();
        let mut auth = WebAuth::default();
        let mut req = Request {
            method: "GET".into(),
            path: "/api/desktop/stream".into(),
            query: Default::default(),
            headers: Default::default(),
            body: vec![],
        };
        assert!(session(&req, &auth, Audience::Local, now).is_none());
        for audience in [Audience::External, Audience::Local] {
            let key = auth.issue_link(audience, now).unwrap();
            let Exchange::Issued(token) = auth.exchange(audience, &key, now).unwrap() else {
                panic!()
            };
            req.headers
                .insert("authorization".into(), format!("Bearer {token}"));
            let fp = session(&req, &auth, audience, now).unwrap();
            let local_only = auth.live_lease(audience, fp, false, true, now);
            if audience == Audience::External {
                assert!(local_only.is_none()); // Serve without opt-in
                assert!(auth.live_lease(audience, fp, true, false, now).is_none()); // proxy
                assert!(session(&req, &auth, Audience::Local, now).is_none());
                assert!(
                    auth.live_lease(Audience::Local, fp, true, true, now)
                        .is_none()
                );
            } else {
                assert!(local_only.is_some());
                assert!(
                    auth.live_lease(Audience::External, fp, true, true, now)
                        .is_none()
                );
            }
            let lease = auth.live_lease(audience, fp, true, true, now).unwrap();
            assert!(lease.valid(now));
            assert!(!lease.valid(now + auth::SESSION_LIFETIME));
            auth.revoke(audience, fp);
            assert!(!lease.valid(now));
            assert!(auth.live_lease(audience, fp, true, true, now).is_none());
        }
    }
}
