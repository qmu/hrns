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
    pid: u32,
    // Keep the gate across publisher disconnects, including a late connection after stop.
    worker: Option<(u32, Option<auth::Lease>)>,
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
impl Feed {
    fn allowed(&self) -> bool {
        self.worker.as_ref().is_none_or(|(pid, lease)| {
            self.pid != *pid || lease.as_ref().is_some_and(|l| l.valid(Instant::now()))
        })
    }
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
        if id.is_empty() || feed.id != id || !feed.allowed() {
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
            worker: feed.worker.take(),
            ..Default::default()
        };
    }
    fn receive(&self, mut io: UnixStream, pid: u32) -> Result<()> {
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
                    f.pid = pid;
                }
                if !f.allowed() {
                    bail!("desktop worker revoked")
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

pub(super) struct Turn {
    pub lease: auth::Lease,
    pid: u32,
    session: String,
    number: u64,
    id: Option<String>,
    ended: Option<(Instant, Value)>,
}

impl Turn {
    pub(super) fn new(lease: auth::Lease, pid: u32, session: &str, number: u64) -> Self {
        Self { lease, pid, session: session.into(), number, id: None, ended: None }
    }

    // Any signed-in session may stop the turn. Only its owner may steer it.
    pub(super) fn conflict(&self, path: &str, body: &Value, caller: Option<&auth::Lease>, stopping: bool) -> bool {
        path == "/api/run" || (path == "/api/input" && body["session"] != self.session)
            || matches!(path, "/api/input" | "/api/ask" | "/api/cancel-input")
                && (stopping || !caller.is_some_and(|l| l.same(&self.lease) && l.valid(Instant::now())))
    }

    pub(super) fn message(&mut self, msg: &Value) -> Option<String> {
        let id = msg["id"].as_str().filter(|id| id.len() == 32 && id.bytes().all(|c| c.is_ascii_hexdigit()));
        if msg["active"] == true {
            let id = id?;
            if self.id.is_none() || self.ended.is_some() && self.id.as_deref() != Some(id) {
                self.id = Some(id.into());
                self.ended = None;
            }
        } else if msg["active"] == false {
            if msg["id"].is_null() && self.ended.is_some() {
                self.id = None;
            }
            if self.id.as_deref() != id || (id.is_none() && !msg["id"].is_null()) || (id.is_some() && self.ended.is_some()) {
                return None;
            }
            let status = msg["status"].as_str()?;
            let reason = msg["stop_reason"].as_str()?;
            if reason.len() > 512 || reason.chars().any(char::is_control) || status.len() > 32 { return None }
            self.finish(status, reason);
            return match reason {
                "confirmation_required" => Some("確認が必要なため停止しました。この操作は Mac 側で確認してください。".into()),
                "desktop_busy" => Some(super::DESKTOP_BUSY.into()),
                "Esc-Esc listener unavailable" => Some("Mac の停止キーを監視できないため、操作できません。".into()),
                "screen_locked" => Some("Mac がロックされたため停止しました。".into()),
                "target_changed" => Some("対象のウインドウを確認できません。".into()),
                _ if reason.starts_with("システム設定で") || reason.starts_with("Mac のシステム設定で") => Some(reason.into()),
                _ => None,
            };
        }
        None
    }

    fn finish(&mut self, status: &str, reason: &str) {
        self.ended = Some((Instant::now(), json!({"state":"ended","status":status,"stop_reason":reason})));
    }

    fn status(&self, f: &Feed, viewer: &auth::Lease) -> Option<Value> {
        let id = self.id.as_deref()?;
        let mut out = if let Some((at, result)) = &self.ended {
            if at.elapsed() > Duration::from_secs(30) || !f.id.is_empty() && (f.id != id || f.pid != self.pid) {
                return None;
            }
            json!({"id":id,"state":"idle","operation":result})
        } else if f.id.is_empty() {
            json!({"id":id,"state":"unavailable","operation":{"state":"running"}})
        } else if f.pid == self.pid && f.id == id && f.allowed() {
            let mut out = f.status();
            out["operation"] = json!({"state":"running"});
            out
        } else {
            return None;
        };
        out["origin"] = if self.lease.same(viewer) {
            json!({"kind":"web","mine":true,"session":self.session,"turn":self.number})
        } else {
            json!({"kind":"web","mine":false})
        };
        Some(out)
    }
}

impl Feed {
    fn status(&self) -> Value {
        if self.id.is_empty() || !self.allowed() { return json!({"state":"idle"}); }
        json!({"id":self.id,"state":if self.frame.is_some() {"streaming"} else {"waiting"},
            "target":self.target,"count":self.count,"fps":self.fps,"generation":self.generation,
            "origin":{"kind":"local","mine":false}})
    }
}

pub(super) struct Server {
    pub turn: Option<Turn>,
    last: Option<Turn>,
    hub: Arc<Hub>,
    path: PathBuf,
    node: (u64, u64),
    _lock: fs::File,
    _wake: UnixStream,
}
// Closing the server's end of the pair wakes poll even with no publishers.
fn idle_wait(listener: i32, wake: i32) -> bool {
    let mut fds = [listener, wake].map(|fd| libc::pollfd {
        fd, events: libc::POLLIN, revents: 0,
    });
    loop {
        if unsafe { libc::poll(fds.as_mut_ptr(), 2, -1) } >= 0 {
            return fds[1].revents == 0 && fds[0].revents & libc::POLLIN != 0;
        }
        if io::Error::last_os_error().kind() != io::ErrorKind::Interrupted {
            return false;
        }
    }
}

#[test]
fn edges_idle_wait_does_not_wake_on_timer() {
    let (listener, _peer) = UnixStream::pair().unwrap();
    let (wake, stop) = UnixStream::pair().unwrap();
    let (tx, rx) = std::sync::mpsc::channel();
    thread::spawn(move || {
        let _ = tx.send(idle_wait(listener.as_raw_fd(), wake.as_raw_fd()));
    });
    assert!(rx.recv_timeout(Duration::from_millis(100)).is_err());
    drop(stop);
    assert!(!rx.recv_timeout(Duration::from_secs(1)).unwrap());
    let (listener, mut peer) = UnixStream::pair().unwrap();
    let (wake, _stop) = UnixStream::pair().unwrap();
    peer.write_all(&[1]).unwrap();
    assert!(idle_wait(listener.as_raw_fd(), wake.as_raw_fd()));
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
        let (wake, stop) = UnixStream::pair()?;
        let server = Self {
            _wake: stop,
            hub: hub.clone(),
            turn: None,
            last: None,
            path,
            node,
            _lock: lock,
        };
        thread::Builder::new()
            .name("live-receiver".into())
            .spawn(move || {
                while idle_wait(listener.as_raw_fd(), wake.as_raw_fd()) && !hub.closed.load(Ordering::Acquire) {
                    match listener.accept() {
                        Ok((io, _)) => {
                            if io.set_nonblocking(false).is_ok() && let Ok(pid) = check_peer(&io) {
                                let _ = hub.receive(io, pid);
                                hub.end();
                            }
                        }
                        Err(e) if matches!(e.kind(), io::ErrorKind::WouldBlock | io::ErrorKind::Interrupted
                            | io::ErrorKind::ConnectionAborted) => continue,
                        Err(_) => break,
                    }
                }
            })?;
        Ok(server)
    }
    pub(super) fn begin(&mut self, turn: Turn) {
        self.hub.feed.lock().unwrap().worker = Some((turn.pid, Some(turn.lease.clone())));
        self.last = None;
        self.turn = Some(turn);
    }

    pub(super) fn stop(&mut self, cancelled: bool) {
        if let Some(t) = &mut self.turn {
            let mut f = self.hub.feed.lock().unwrap();
            f.worker = Some((t.pid, None));
            if f.pid == t.pid { f.frame = None; }
            if t.id.is_some() && t.ended.is_none() {
                if cancelled { t.finish("cancelled", "cancelled"); }
                else { t.finish("failed", "worker_exit"); }
            }
        }
    }

    pub(super) fn exit(&mut self) {
        self.stop(false);
        self.last = self.turn.take();
    }

    pub(super) fn status(&self, viewer: &auth::Lease) -> Value {
        let f = self.hub.feed.lock().unwrap();
        self.turn.as_ref().or(self.last.as_ref()).and_then(|t| t.status(&f, viewer))
            .unwrap_or_else(|| f.status())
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
                &serde_json::to_vec(&self.status(&lease))?,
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
                if feed.id != self.1 || !feed.allowed() {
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
                    feed.id == self.1 && feed.generation == generation && feed.allowed()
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
    fn edges_idle_receiver_wakes_on_drop() {
        let directory = crate::supervisor::scoped::Directory::new().unwrap();
        let state = Confined::private_state(&directory.0).unwrap();
        let server = Server::open(&directory.0, &state).unwrap();
        let hub = Arc::downgrade(&server.hub);
        let path = server.path.clone();
        drop(server);
        assert!(!path.exists());
        let start = Instant::now();
        while hub.upgrade().is_some() {
            assert!(start.elapsed() < Duration::from_secs(1));
            thread::yield_now();
        }
    }

    #[test]
    fn web_desktop_stop_and_exit_revoke_the_feed_before_the_next_turn() {
        let directory = crate::supervisor::scoped::Directory::new().unwrap();
        let mut server = Server {
            turn: None,
            last: None,
            hub: Arc::new(Hub::default()),
            path: directory.0.join("unused"),
            node: (0, 0),
            _lock: fs::File::open(&directory.0).unwrap(),
            _wake: UnixStream::pair().unwrap().0,
        };
        let mut auth = WebAuth::default();
        let owner = super::super::tests::desktop_session(&mut auth);
        let id = "a".repeat(32);
        let mut turn = Turn::new(owner.clone(), 42, "main", 7);
        turn.message(&json!({"active":true,"id":id}));
        server.begin(turn);
        {
            let mut feed = server.hub.feed.lock().unwrap();
            feed.pid = 42;
            feed.id.clone_from(&id);
            feed.frame = Some(Arc::from(&b"image"[..]));
        }
        let viewer = server.hub.join(&id).unwrap();
        server.stop(true);
        assert!(server.hub.feed.lock().unwrap().frame.is_none());
        assert!(matches!(server.hub.join(&id), Err(404)));
        drop(viewer);
        server.exit();
        assert!(server.turn.is_none());
        assert_eq!(server.status(&owner)["operation"]["status"], "cancelled");
        server.hub.end();
        server.begin(Turn::new(owner.clone(), 43, "main", 8));
        assert_eq!(server.status(&owner), json!({"state":"idle"}));
    }

    #[test]
    fn web_desktop_requires_both_identifiers_in_either_order() {
        let mut auth = WebAuth::default();
        let owner = super::super::tests::desktop_session(&mut auth);
        let viewer = super::super::tests::desktop_session(&mut auth);
        let id = "a".repeat(32);
        let next = "b".repeat(32);
        let mut feed = Feed { pid: 42, id: id.clone(), worker: Some((42, Some(owner.clone()))), ..Default::default() };
        let mut turn = Turn::new(owner.clone(), 42, "main", 7);
        assert!(turn.status(&feed, &owner).is_none());
        turn.message(&json!({"active":true,"id":id}));
        let status = turn.status(&feed, &owner).unwrap();
        assert_eq!(status["state"], "waiting");
        assert_eq!(status["origin"], json!({"kind":"web","session":"main","turn":7,"mine":true}));
        assert_eq!(turn.status(&feed, &viewer).unwrap()["origin"], json!({"kind":"web","mine":false}));
        feed.pid = 43;
        assert!(turn.status(&feed, &owner).is_none());
        feed.pid = 42;
        feed.id.clone_from(&next);
        assert!(turn.status(&feed, &owner).is_none());
        turn.message(&json!({"active":false,"id":next,"status":"answered","stop_reason":"answered"}));
        assert!(turn.ended.is_none());
        feed.id.clear();
        assert_eq!(turn.status(&feed, &owner).unwrap()["state"], "unavailable");
        let notice = turn.message(&json!({"active":false,"id":id,"status":"blocked","stop_reason":"confirmation_required"})).unwrap();
        assert!(notice.contains("確認が必要") && notice.lines().count() == 1);
        assert_eq!(turn.status(&feed, &owner).unwrap()["operation"]["state"], "ended");
        turn.message(&json!({"active":true,"id":next}));
        feed.id = next;
        assert_eq!(turn.status(&feed, &owner).unwrap()["operation"]["state"], "running");
        drop(auth);
        assert!(!feed.allowed());
        assert!(turn.status(&feed, &owner).is_none());
    }

    #[test]
    fn latest_only_viewer_limit_switch_and_disconnect() {
        let (mut publisher, socket) = UnixStream::pair().unwrap();
        let hub = Arc::new(Hub::default());
        let id = "a".repeat(32);
        thread::scope(|scope| {
            let receiver = scope.spawn(|| {
                let _ = hub.receive(socket, 42);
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
