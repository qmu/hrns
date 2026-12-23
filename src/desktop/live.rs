//! One publisher per desktop-use lock. Only the viewer-presence bit travels
//! back to the publisher. Never pass image bytes to the runner or journal.
use crate::error::{Context, Result};
use std::{
    ffi::c_void,
    io::{Read, Write},
    net::Shutdown,
    os::{
        fd::AsRawFd,
        unix::{
            fs::{FileTypeExt, MetadataExt},
            net::UnixStream,
        },
    },
    path::{Path, PathBuf},
    sync::{
        Arc, Mutex,
        atomic::{AtomicBool, Ordering},
    },
    thread,
    time::{Duration, Instant},
};

pub(crate) const CAP: usize = 256 * 1024;
pub(crate) const DEADLINE: Duration = Duration::from_millis(500);
// One failed window or AX read must not end the feed for the whole run. No
// pixels leave while a read is failing.
const UNREADABLE: Duration = Duration::from_secs(2);
// A feed that ended early is published again with a new capture and new masks.
const RETRY: Duration = Duration::from_millis(500);

pub(crate) fn socket_path(root: &Path) -> Result<PathBuf> {
    let dir = root.join(".hrns");
    let m = dir.symlink_metadata()?;
    if !m.is_dir() || m.uid() != unsafe { libc::geteuid() } || m.mode() & 0o7777 != 0o700 {
        bail!("invalid live directory")
    }
    Ok(dir.join("desktop-live.sock"))
}

pub(crate) fn socket_identity(path: &Path) -> Result<(u64, u64)> {
    let m = path.symlink_metadata()?;
    if !m.file_type().is_socket()
        || m.nlink() != 1
        || m.uid() != unsafe { libc::geteuid() }
        || m.mode() & 0o7777 != 0o600
    {
        bail!("invalid live socket")
    }
    Ok((m.dev(), m.ino()))
}

pub(crate) fn check_peer(io: &UnixStream) -> Result<u32> {
    let fd = io.as_raw_fd();
    let (mut uid, mut gid, mut pid) = (0, 0, 0i32);
    let mut len = size_of::<i32>() as libc::socklen_t;
    unsafe {
        if libc::getpeereid(fd, &mut uid, &mut gid) != 0
            || uid != libc::geteuid()
            || libc::getsockopt(
                fd,
                libc::SOL_LOCAL,
                libc::LOCAL_PEERPID,
                (&mut pid as *mut i32).cast(),
                &mut len,
            ) != 0
            || pid <= 1
        {
            bail!("unknown live peer")
        }
    }
    if !crate::spawn::same_binary(pid) {
        bail!("different live executable")
    }
    Ok(pid as u32)
}

// Short writes must not restart a frame's deadline. Both transports use
// nonblocking writes so a revoked viewer never holds the hub mutex.
pub(crate) fn send(mut io: impl Write, parts: &[&[u8]], valid: impl Fn() -> bool) -> Result<()> {
    let end = Instant::now() + DEADLINE;
    for mut bytes in parts.iter().copied() {
        while !bytes.is_empty() {
            if Instant::now() >= end || !valid() {
                bail!("live write cancelled")
            }
            match io.write(bytes) {
                Ok(0) => bail!("live disconnected"),
                Ok(n) => bytes = &bytes[n..],
                Err(e) if e.kind() == std::io::ErrorKind::WouldBlock => {
                    thread::sleep(Duration::from_millis(5))
                }
                Err(e) => return Err(e.into()),
            }
        }
    }
    Ok(())
}

#[derive(Default, Clone)]
pub(super) struct Markers(Arc<Mutex<Scene>>);
#[derive(Clone, Default)]
struct Scene {
    target: u8,
    generation: u32,
    ring: Option<(Instant, [f64; 4])>,
    cursor: Option<(Instant, [f64; 3])>,
}
impl Markers {
    pub fn select(&self, target: usize) {
        let mut s = self.0.lock().unwrap();
        *s = Scene {
            target: target as u8,
            generation: s.generation + 1,
            ..Default::default()
        };
    }
    pub fn preview(&self, rect: [f64; 4]) {
        self.0.lock().unwrap().ring = Some((Instant::now(), rect));
    }
    pub fn cursor(&self, [x, y]: [f64; 2], ripple: f64) {
        self.0.lock().unwrap().cursor = Some((Instant::now(), [x, y, ripple]));
    }
}
impl Scene {
    fn glyphs(&self) -> [f64; 7] {
        let mut out = [0.; 7];
        if let Some((t, rect)) = self.ring
            && t.elapsed() < Duration::from_millis(1200)
        {
            out[..4].copy_from_slice(&rect);
        }
        out[6] = -1.;
        if let Some((t, mut point)) = self.cursor
            && t.elapsed() < Duration::from_secs(2)
        {
            if t.elapsed() > Duration::from_millis(160) {
                point[2] = 0.;
            }
            out[4..].copy_from_slice(&point);
        }
        out
    }
}

struct Shut(UnixStream);
impl Drop for Shut {
    fn drop(&mut self) {
        let _ = self.0.shutdown(Shutdown::Both);
    }
}

#[derive(Default)]
struct Link {
    ended: AtomicBool,
    io: Mutex<Option<Shut>>,
}
pub(super) struct Run(Arc<Link>);
impl Drop for Run {
    fn drop(&mut self) {
        self.0.ended.store(true, Ordering::Release);
        self.0.io.lock().unwrap().take();
    }
}
struct Connection {
    io: UnixStream,
    done: Arc<AtomicBool>,
}

type Rect = [f64; 4];
pub(super) struct Privacy {
    pub bounds: Rect,
    pub masks: Vec<Rect>,
}
pub(super) trait FrameSource {
    fn valid(&self) -> bool;
    fn start(&mut self) -> Option<()>;
    fn stop(&mut self);
    fn privacy(&self) -> Option<Privacy>;
    fn encode(&self, privacy: &Privacy, glyphs: &[f64; 7], dst: &mut [u8]) -> Option<usize>;
}

unsafe extern "C" {
    fn hrns_live_watch(fd: i32) -> *mut c_void;
    fn hrns_live_unwatch(watch: *mut c_void);
}

pub(super) fn publish(
    root: &Path,
    id: &str,
    pins: Vec<super::macos::LivePin>,
    escape: Arc<AtomicBool>,
    markers: Markers,
) -> Result<Run> {
    let path = socket_path(root)?;
    let link = Arc::new(Link::default());
    let first = connect(&path, &link, &escape)?;
    let run = Run(link.clone());
    let id = id.to_owned();
    thread::Builder::new()
        .name("live-window".into())
        .spawn(move || {
            let mut sources: Vec<_> = pins.into_iter().map(|pin| pin.source()).collect();
            serve(
                first,
                &id,
                &mut sources,
                &markers,
                || {
                    link.ended.load(Ordering::Acquire)
                        || escape.load(Ordering::Acquire)
                        || crate::CANCELLED.load(Ordering::Relaxed)
                        || super::macos::locked()
                },
                || connect(&path, &link, &escape).ok(),
            );
        })?;
    Ok(run)
}

fn lock_due(last: Option<Instant>, now: Instant) -> bool {
    last.is_none_or(|at| now.duration_since(at) >= Duration::from_millis(250))
}

#[test]
fn edges_lock_poll_interval() {
    let start = Instant::now();
    assert!(lock_due(None, start));
    for ms in [25, 100, 249, 250, 275] {
        assert_eq!(lock_due(Some(start), start + Duration::from_millis(ms)), ms >= 250);
    }
}

fn connect(path: &Path, link: &Arc<Link>, escape: &Arc<AtomicBool>) -> Result<Connection> {
    let node = socket_identity(path)?;
    let io = crate::unix_transport::connect(path)?;
    if socket_identity(path)? != node {
        bail!("live socket changed")
    }
    check_peer(&io)?;
    io.set_read_timeout(Some(DEADLINE))?;
    let monitor = Shut(io.try_clone()?);
    let mut slot = link.io.lock().unwrap();
    if link.ended.load(Ordering::Acquire) {
        bail!("desktop run ended")
    }
    *slot = Some(Shut(io.try_clone()?));
    drop(slot);
    // The observer owns a duplicated descriptor. Even a blocked AX read
    // cannot keep a viewer connected after lock, Esc-Esc or run teardown.
    let done = Arc::new(AtomicBool::new(false));
    let finished = done.clone();
    let escape = escape.clone();
    thread::Builder::new()
        .name("live-lock".into())
        .spawn(move || {
            let watch = unsafe { hrns_live_watch(monitor.0.as_raw_fd()) };
            if watch.is_null() {
                finished.store(true, Ordering::Release);
                return;
            }
            let mut last = None;
            while !finished.load(Ordering::Acquire)
                && !escape.load(Ordering::Acquire)
                && !crate::CANCELLED.load(Ordering::Relaxed)
            {
                let now = Instant::now();
                if lock_due(last, now) {
                    last = Some(now);
                    if super::macos::locked() { break; }
                }
                let mut poll = libc::pollfd {
                    fd: monitor.0.as_raw_fd(),
                    events: 0,
                    revents: 0,
                };
                if unsafe { libc::poll(&mut poll, 1, 25) } != 0 {
                    break;
                }
            }
            finished.store(true, Ordering::Release);
            drop(monitor);
            unsafe { hrns_live_unwatch(watch) };
        })?;
    Ok(Connection { io, done })
}

/// Publish until the run ends. One stalled read or stopped capture costs a
/// moment of picture, not the rest of the run.
fn serve(
    first: Connection,
    id: &str,
    sources: &mut [impl FrameSource],
    markers: &Markers,
    ended: impl Fn() -> bool,
    mut connect: impl FnMut() -> Option<Connection>,
) {
    let mut next = Some(first);
    loop {
        if let Some(Connection { io, done }) = next.take() {
            let _ = pump(io, id, sources, markers, || {
                done.load(Ordering::Acquire) || ended()
            });
            done.store(true, Ordering::Release);
            sources.iter_mut().for_each(FrameSource::stop);
        }
        if ended() {
            return;
        }
        thread::sleep(RETRY);
        if ended() {
            return;
        }
        next = connect();
    }
}

fn pump(
    mut io: UnixStream,
    id: &str,
    sources: &mut [impl FrameSource],
    markers: &Markers,
    locked: impl Fn() -> bool,
) -> Result<()> {
    io.set_nonblocking(true)?;
    send(&io, &[id.as_bytes()], || !locked())?;
    let mut jpeg = Vec::new();
    let mut watching = false;
    let mut current = None;
    let mut last_masks = None;
    let mut fps = 12u8;
    let mut slow = 0;
    let mut unreadable: Option<(Instant, &str)> = None;
    loop {
        let begin = Instant::now();
        let scene = markers.0.lock().unwrap().clone();
        let count = sources.len() as u8;
        if locked() {
            bail!("locked")
        }
        if let Some((index, generation)) = current
            && scene.generation != generation
        {
            sources[index as usize].stop();
            current = None;
            last_masks = None;
            jpeg.fill(0);
        }
        let source = &mut sources[scene.target as usize];
        let mut size = 0;
        let mut miss = (!source.valid()).then_some("live pin lost");
        if watching && miss.is_none() {
            if current.is_none() {
                jpeg.resize(CAP, 0);
                source.start().context("stream unavailable")?;
                current = Some((scene.target, scene.generation));
            }
            if let Some(privacy) = source.privacy() {
                if locked() {
                    bail!("locked")
                }
                // Never remove a mask from a retained static sample. A changing
                // secure layout cannot be aligned reliably across AX and SCStream.
                if last_masks.as_ref().is_some_and(|old| old != &privacy.masks) {
                    bail!("secure layout changed")
                }
                last_masks = Some(privacy.masks.clone());
                size = source
                    .encode(&privacy, &scene.glyphs(), &mut jpeg)
                    .context("capture stopped")?;
                if size > CAP {
                    size = 0
                }
                if locked() {
                    bail!("locked")
                }
                if !source.valid() {
                    size = 0;
                    miss = Some("live pin lost");
                }
            } else {
                miss = Some("uncertain secure fields");
            }
            if begin.elapsed() > Duration::from_secs_f64(1. / fps as f64) {
                slow += 1;
                if slow >= 3 {
                    fps = (fps / 2).max(3);
                    slow = 0;
                }
            } else {
                slow = 0;
            }
        }
        unreadable = miss.map(|why| (unreadable.map_or(begin, |(since, _)| since), why));
        if let Some((since, why)) = unreadable {
            if since.elapsed() > UNREADABLE {
                bail!("{why}")
            }
        }
        if markers.0.lock().unwrap().generation != scene.generation {
            continue;
        }
        let metadata = [scene.target + 1, count, fps];
        send(
            &io,
            &[
                &metadata,
                &scene.generation.to_be_bytes(),
                &(size as u32).to_be_bytes(),
                &jpeg[..size],
            ],
            || !locked(),
        )?;
        io.set_nonblocking(false)?;
        let mut ack = [0];
        io.read_exact(&mut ack)?;
        io.set_nonblocking(true)?;
        watching = match ack[0] {
            0 => false,
            1 => true,
            _ => bail!("invalid live response"),
        };
        if !watching && let Some((index, _)) = current.take() {
            sources[index as usize].stop();
            last_masks = None;
            jpeg = Vec::new();
        }
        thread::sleep(Duration::from_secs_f64(1. / fps as f64).saturating_sub(begin.elapsed()));
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::atomic::AtomicUsize;

    struct Fake {
        // Reads of `privacy` that fail before it succeeds.
        misses: Arc<AtomicUsize>,
        pixel: u8,
        running: Arc<AtomicUsize>,
        safe: bool,
    }
    impl FrameSource for Fake {
        fn valid(&self) -> bool {
            true
        }
        fn start(&mut self) -> Option<()> {
            assert_eq!(self.running.swap(self.pixel as usize, Ordering::SeqCst), 0);
            Some(())
        }
        fn stop(&mut self) {
            self.running.store(0, Ordering::SeqCst);
        }
        fn privacy(&self) -> Option<Privacy> {
            let missed = self
                .misses
                .fetch_update(Ordering::SeqCst, Ordering::SeqCst, |n| n.checked_sub(1))
                .is_ok();
            (self.safe && !missed).then_some(Privacy {
                bounds: [0., 0., 2., 1.],
                masks: vec![[1., 0., 1., 1.]],
            })
        }
        fn encode(&self, privacy: &Privacy, glyphs: &[f64; 7], dst: &mut [u8]) -> Option<usize> {
            assert!(self.safe);
            dst[..2].fill(self.pixel);
            for rect in &privacy.masks {
                dst[rect[0] as usize] = 0;
            }
            dst[2] = glyphs[2] as u8;
            Some(if self.pixel == 255 { CAP + 1 } else { 3 })
        }
    }
    const ID: &str = "0123456789abcdef0123456789abcdef";
    fn packet(io: &mut UnixStream) -> (u8, Vec<u8>) {
        let mut header = [0; 11];
        io.read_exact(&mut header).unwrap();
        let mut data = vec![0; u32::from_be_bytes(header[7..].try_into().unwrap()) as usize];
        io.read_exact(&mut data).unwrap();
        (header[0], data)
    }
    #[test]
    fn slow_writer_cannot_extend_frame_deadline() {
        let (io, _peer) = UnixStream::pair().unwrap();
        io.set_nonblocking(true).unwrap();
        let begin = Instant::now();
        let block = [0; 16384];
        let chunks = vec![&block[..]; 512];
        assert!(send(&io, &chunks, || true).is_err());
        assert!(begin.elapsed() >= DEADLINE);
        assert!(begin.elapsed() < Duration::from_secs(2));
    }

    #[test]
    fn presence_masks_static_markers_switch_and_lock() {
        let (io, mut peer) = UnixStream::pair().unwrap();
        peer.set_read_timeout(Some(Duration::from_secs(2))).unwrap();
        let running = Arc::new(AtomicUsize::new(0));
        let markers = Markers::default();
        let locked = AtomicBool::new(false);
        let mut sources = [1, 2, 255].map(|pixel| Fake {
            pixel,
            running: running.clone(),
            misses: Default::default(),
            safe: true,
        });
        thread::scope(|s| {
            let task = s.spawn(|| {
                pump(io, ID, &mut sources, &markers, || {
                    locked.load(Ordering::Acquire)
                })
            });
            peer.read_exact(&mut [0; 32]).unwrap();
            assert_eq!(packet(&mut peer), (1, vec![]));
            assert_eq!(running.load(Ordering::SeqCst), 0);
            markers.preview([0., 0., 8., 8.]);
            peer.write_all(&[1]).unwrap();
            assert_eq!(packet(&mut peer), (1, vec![1, 0, 8]));
            markers.select(1);
            peer.write_all(&[1]).unwrap();
            assert_eq!(packet(&mut peer), (2, vec![2, 0, 0]));
            peer.write_all(&[0]).unwrap();
            assert_eq!(packet(&mut peer), (2, vec![]));
            assert_eq!(running.load(Ordering::SeqCst), 0);
            markers.select(2);
            peer.write_all(&[1]).unwrap();
            assert_eq!(packet(&mut peer), (3, vec![]));
            locked.store(true, Ordering::Release);
            peer.write_all(&[1]).unwrap();
            assert_eq!(peer.read(&mut [0]).unwrap(), 0);
            assert_eq!(task.join().unwrap().unwrap_err().to_string(), "locked");
        });
    }

    #[test]
    fn uncertain_mask_or_peer_disconnect_stops_publisher() {
        for disconnect in [false, true] {
            let (io, mut peer) = UnixStream::pair().unwrap();
            let source = Fake {
                pixel: 1,
                running: Default::default(),
                misses: Default::default(),
                safe: false,
            };
            let task =
                thread::spawn(move || pump(io, ID, &mut [source], &Markers::default(), || false));
            peer.read_exact(&mut [0; 32]).unwrap();
            assert_eq!(packet(&mut peer), (1, vec![]));
            if !disconnect {
                // No pixels while uncertain, and the feed ends if it stays so.
                let begin = Instant::now();
                while peer.write_all(&[1]).is_ok() {
                    let mut header = [0; 11];
                    if peer.read_exact(&mut header).is_err() {
                        break;
                    }
                    assert_eq!(header[7..], [0; 4]);
                    assert!(begin.elapsed() < Duration::from_secs(5));
                }
            }
            drop(peer);
            assert!(task.join().unwrap().is_err());
        }
    }

    #[test]
    fn a_dropped_feed_is_published_again_until_the_run_ends() {
        let connection = || {
            let (io, peer) = UnixStream::pair().unwrap();
            io.set_read_timeout(Some(DEADLINE)).unwrap();
            peer.set_read_timeout(Some(Duration::from_secs(2))).unwrap();
            (Connection { io, done: Default::default() }, peer)
        };
        let (first, mut peer) = connection();
        let (second, mut later) = connection();
        let running = Arc::new(AtomicUsize::new(0));
        let ended = AtomicBool::new(false);
        let mut sources = [Fake {
            pixel: 1,
            running: running.clone(),
            misses: Default::default(),
            safe: true,
        }];
        let mut second = Some(second);
        thread::scope(|s| {
            let task = s.spawn(|| {
                serve(first, ID, &mut sources, &Markers::default(),
                    || ended.load(Ordering::Acquire), || second.take())
            });
            for io in [&mut peer, &mut later] {
                let mut name = [0; 32];
                io.read_exact(&mut name).unwrap();
                assert_eq!(name, ID.as_bytes());
                assert_eq!(packet(io), (1, vec![]));
                io.write_all(&[1]).unwrap();
                assert_eq!(packet(io), (1, vec![1, 0, 0]));
                io.shutdown(Shutdown::Both).unwrap();
            }
            ended.store(true, Ordering::Release);
            task.join().unwrap();
        });
        assert_eq!(running.load(Ordering::SeqCst), 0);
    }

    #[test]
    fn a_brief_unreadable_window_skips_frames_but_keeps_the_feed() {
        let (io, mut peer) = UnixStream::pair().unwrap();
        peer.set_read_timeout(Some(Duration::from_secs(2))).unwrap();
        let source = Fake {
            pixel: 1,
            running: Default::default(),
            misses: Arc::new(AtomicUsize::new(2)),
            safe: true,
        };
        let task = thread::spawn(move || pump(io, ID, &mut [source], &Markers::default(), || false));
        peer.read_exact(&mut [0; 32]).unwrap();
        assert_eq!(packet(&mut peer), (1, vec![]));
        for expected in [vec![], vec![], vec![1, 0, 0]] {
            peer.write_all(&[1]).unwrap();
            assert_eq!(packet(&mut peer), (1, expected));
        }
        drop(peer);
        assert!(task.join().unwrap().is_err());
    }
}
