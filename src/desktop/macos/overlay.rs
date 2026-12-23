//! A connected socket pair has no pathname or other clients. Only the helper
//! inherits the second endpoint. Drawing commands never send frames.
use super::*;
use serde_json::{Value, json};
use std::{
    io::{Read, Write},
    os::{fd::OwnedFd, unix::net::UnixStream},
    process::{Child, Stdio},
};

unsafe extern "C" {
    fn desktop_overlay(parent: i32);
}

fn overlay_parent(parent: i32, actual: i32) -> bool {
    parent == actual && crate::spawn::same_binary(parent)
}

#[test]
fn edges_overlay_requires_same_executable() {
    let pid = std::process::id() as i32;
    assert!(overlay_parent(pid, pid));
    assert!(!overlay_parent(pid, 1));
    for other in [-1, 0, 1, unsafe { libc::getppid() }] {
        assert!(!overlay_parent(other, other));
    }
}

pub(crate) fn overlay_main() {
    if std::env::var_os(crate::spawn::LAUNCHED).is_some()
        && let Some(parent) = std::env::args().nth(2).and_then(|v| v.parse::<i32>().ok())
        && overlay_parent(parent, unsafe { libc::getppid() })
    {
        unsafe { desktop_overlay(parent) }
    }
}

pub(super) fn decision_label(config: &crate::config::Config, provider: &str) -> String {
    if provider == "fixture" {
        return "fixture".into();
    }
    let name = config.desktop_decider();
    if name == "chat" {
        let model = config
            .desktop_decider_model
            .as_ref()
            .unwrap_or(&config.model);
        return format!(
            "chat ({})",
            model
                .chars()
                .filter(|c| !c.is_control())
                .take(96)
                .collect::<String>()
        );
    }
    let endpoint = config.elastic["decision"]["models"][name]
        .as_str()
        .unwrap_or_default();
    if config.broker_stdio || config.broker_socket.is_some() || endpoint == "cloudflare" {
        return format!("Cloudflare ({name})");
    }
    let label = crate::provider::provider_from_url(endpoint);
    if label.len() <= 96
        && label
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '-' | '_'))
    {
        label
    } else {
        "direct".into()
    }
}

#[cfg(test)]
#[test]
fn label_tracks_the_actual_decision_transport() {
    let mut config = crate::config::Config::default();
    config.elastic =
        json!({"decision":{"max_calls":1,"models":{"clef-2":"https://example.org/private"}}});
    assert_eq!(decision_label(&config, "fixture"), "fixture");
    assert_eq!(decision_label(&config, "direct"), "example.org");
    config.broker_stdio = true;
    assert_eq!(decision_label(&config, "broker"), "Cloudflare (clef-2)");
}

pub(super) struct Overlay {
    io: UnixStream,
    child: Child,
    ready_deadline: Option<Instant>,
    pub cursor: Option<[f64; 2]>,
    pub(super) markers: Option<crate::desktop::live::Markers>,
}

#[cfg(test)]
pub(super) fn scripted_overlay() -> (Overlay, UnixStream) {
    let (io, peer) = UnixStream::pair().unwrap();
    peer.set_read_timeout(Some(Duration::from_secs(2))).unwrap();
    let child = std::process::Command::new("/usr/bin/true").spawn().unwrap();
    (
        Overlay {
            io,
            child,
            ready_deadline: None,
            cursor: None,
            markers: None,
        },
        peer,
    )
}

#[test]
fn cold_cursor_waits_for_the_first_draw_but_still_requires_arrival() {
    let (mut overlay, mut peer) = scripted_overlay();
    std::thread::scope(|scope| {
        scope.spawn(move || {
            use std::io::{BufRead, BufReader};
            let mut reader = BufReader::new(&mut peer);
            let mut line = String::new();
            reader.read_line(&mut line).unwrap();
            reader.get_mut().write_all(b"+").unwrap();
            reader.read_line(&mut line).unwrap();
            std::thread::sleep(Duration::from_millis(275));
            reader.get_mut().write_all(b"P").unwrap();
            // Arrival can be prompt while the first ripple frame stalls.
            reader.read_line(&mut line).unwrap();
            std::thread::sleep(Duration::from_millis(220));
            reader.get_mut().write_all(b"P").unwrap();
            reader.read_line(&mut line).unwrap();
            reader.get_mut().write_all(b"+").unwrap();
        });
        overlay.move_to([0., 0.], 0., false).unwrap();
        overlay.move_to([1., 1.], 0., true).unwrap();
        overlay.move_to([1., 1.], 1., true).unwrap();
        assert!(overlay.ready_deadline.is_none());
        assert!(overlay.move_to([2., 2.], 0., true).is_err());
        assert_eq!(overlay.cursor, Some([1., 1.]));
    });
}

#[test]
fn l6_warm_ripple_handles_a_slow_frame_but_requires_arrival() {
    let (mut overlay, mut peer) = scripted_overlay();
    overlay.cursor = Some([0., 0.]);
    std::thread::scope(|scope| {
        scope.spawn(move || {
            use std::io::{BufRead, BufReader};
            let mut reader = BufReader::new(&mut peer);
            for ack in [b'P', b'+'] {
                reader.read_line(&mut String::new()).unwrap();
                std::thread::sleep(Duration::from_millis(215));
                reader.get_mut().write_all(&[ack]).unwrap();
            }
        });
        overlay.move_to([1., 1.], 0.5, true).unwrap();
        assert_eq!(
            overlay.move_to([1., 1.], 1., true).unwrap_err().to_string(),
            "overlay_draw_unconfirmed"
        );
    });
}

#[test]
fn l6_redirected_background_ripple_waits_for_its_own_draw() {
    let (mut overlay, mut peer) = scripted_overlay();
    overlay.cursor = Some([0., 0.]); // First action and its ripple already finished.
    std::thread::scope(|scope| {
        scope.spawn(move || {
            use std::io::{BufRead, BufReader};
            let mut reader = BufReader::new(&mut peer);
            for delay in [0, 450, 0] {
                let mut line = String::new();
                reader.read_line(&mut line).unwrap();
                let msg: Value = serde_json::from_str(&line).unwrap();
                assert_eq!(msg["arrived"], true);
                std::thread::sleep(Duration::from_millis(delay));
                reader.get_mut().write_all(b"P").unwrap();
            }
        });
        overlay.move_to([1., 1.], 0., true).unwrap();
        overlay.ripple(true, &|| true).unwrap();
        assert!(overlay.ready_deadline.is_none());
    });
}

#[test]
fn l6_ripple_requires_a_glyph_receipt_and_stays_interruptible() {
    let (mut overlay, mut peer) = scripted_overlay();
    overlay.cursor = Some([1., 1.]);
    peer.write_all(b"+").unwrap();
    assert_eq!(
        overlay.ripple(true, &|| true).unwrap_err().to_string(),
        "overlay_draw_unconfirmed"
    );

    let (mut overlay, _silent) = scripted_overlay();
    overlay.cursor = Some([1., 1.]);
    let start = Instant::now();
    let err = overlay
        .ripple(true, &|| start.elapsed() < Duration::from_millis(60))
        .unwrap_err();
    assert_eq!(err.to_string(), "cancelled");
    assert!(start.elapsed() < Duration::from_millis(500));
}

#[test]
fn cold_cursor_reports_a_bounded_timeout() {
    let (mut overlay, _silent) = scripted_overlay();
    let start = Instant::now();
    let err = overlay.move_to([1., 1.], 0., true).unwrap_err();
    assert_eq!(err.to_string(), "overlay_ready_timeout");
    assert!(start.elapsed() < Duration::from_secs(5));
    assert!(overlay.cursor.is_none());
}
impl Drop for Overlay {
    fn drop(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}
impl Overlay {
    pub fn start(
        mode: Mode,
        app: &str,
        decision: &str,
        actor: &str,
        target: &Target,
    ) -> Result<Self> {
        let (io, peer) = UnixStream::pair()?;
        io.set_write_timeout(Some(Duration::from_secs(1)))?;
        #[cfg(not(test))]
        let mut launch = crate::spawn::control()?;
        #[cfg(test)]
        let mut launch = crate::spawn::control_executable(
            std::env::var_os("HRNS_DESKTOP_BIN").context("missing fixture binary")?,
        );
        let child = launch
            .arg("--desktop-overlay")
            .arg(std::process::id().to_string())
            .env_clear()
            .env(crate::spawn::LAUNCHED, "1")
            .current_dir("/")
            .stdin(OwnedFd::from(peer))
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn()?;
        let mut overlay = Self {
            io,
            child,
            ready_deadline: None,
            cursor: None,
            markers: None,
        };
        let actor = actor
            .chars()
            .filter(|c| !c.is_control())
            .take(96)
            .collect::<String>();
        overlay.draw(
            json!({"window":target.bounds,"number":target.window,"pid":target.pid,"mode":mode,"app":app,"actor":actor,"decision":decision}),
        )?;
        Ok(overlay)
    }

    pub fn alive(&self) -> bool {
        use std::os::fd::AsRawFd;
        let mut fd = libc::pollfd {
            fd: self.io.as_raw_fd(),
            events: 0,
            revents: 0,
        };
        unsafe { libc::poll(&mut fd, 1, 0) == 0 }
    }

    pub(super) fn move_to(&mut self, point: [f64; 2], ripple: f64, arrived: bool) -> Result<()> {
        self.move_to_live(point, ripple, arrived, &|| true)
    }

    pub(super) fn move_to_live(
        &mut self,
        point: [f64; 2],
        ripple: f64,
        arrived: bool,
        live: &dyn Fn() -> bool,
    ) -> Result<()> {
        // The highlight can be ready before the first glide. Share one
        // cold-start allowance across the glide and its first ripple. An
        // instant glide can arrive before AppKit has drawn any animation.
        if self.cursor.is_none() {
            self.ready_deadline = Some(Instant::now() + Duration::from_secs(1));
        }
        // AppKit may coalesce a warm ripple even after glyph arrival.
        // Keep the same required glyph receipt and a finite per-frame cap.
        let frame_ms = if arrived && self.ready_deadline.is_none() {
            350
        } else {
            150
        };
        let timeout = Duration::from_millis(frame_ms).max(
            self.ready_deadline
                .map(|end| end.saturating_duration_since(Instant::now()))
                .unwrap_or_default(),
        );
        self.cursor_frame(point, ripple, arrived, timeout, live)
    }

    fn cursor_frame(
        &mut self,
        point: [f64; 2],
        ripple: f64,
        arrived: bool,
        timeout: Duration,
        live: &dyn Fn() -> bool,
    ) -> Result<()> {
        self.draw_while(
            json!({"cursor":point, "ripple":ripple, "arrived":arrived}),
            timeout,
            live,
        )?;
        self.cursor = Some(point);
        if let Some(markers) = &self.markers {
            markers.cursor(point, ripple);
        }
        if arrived && ripple >= 1. {
            self.ready_deadline = None;
        }
        Ok(())
    }

    pub fn ripple(&mut self, interactive_background: bool, live: &dyn Fn() -> bool) -> Result<()> {
        let point = self.cursor.context("overlay_unavailable")?;
        // A redirected background target can acknowledge arrival immediately
        // while its first pulse is still waiting for AppKit. Share one readiness
        // window across the entire pulse, never renew it for individual frames.
        let deadline = (interactive_background && self.ready_deadline.is_none())
            .then(|| Instant::now() + Duration::from_secs(1));
        animate(Duration::from_millis(110), live, |t| {
            let Some(end) = deadline else {
                return self.move_to(point, t, true);
            };
            let left = end
                .checked_duration_since(Instant::now())
                .context("overlay_draw_timeout")?;
            self.cursor_frame(point, t, true, left, live)
        })
    }

    pub fn fade(&mut self) {
        if self.cursor.is_some() {
            let _ = self.draw_timeout(json!({"fade":true}), Duration::from_millis(350));
        }
    }

    pub fn draw(&mut self, msg: Value) -> Result<()> {
        self.draw_live(msg, &|| true)
    }

    pub(super) fn draw_live(&mut self, msg: Value, live: &dyn Fn() -> bool) -> Result<()> {
        self.draw_while(msg, Duration::from_secs(3), live)
    }

    fn draw_timeout(&mut self, msg: Value, timeout: Duration) -> Result<()> {
        self.draw_while(msg, timeout, &|| true)
    }

    fn draw_while(&mut self, msg: Value, timeout: Duration, live: &dyn Fn() -> bool) -> Result<()> {
        // Arrival requires a draw of the glyph inside the panel. A generic
        // acknowledgement from an older helper cannot certify its pixels.
        let ack = if msg["arrived"] == true { b'P' } else { b'+' };
        let mut bytes = serde_json::to_vec(&msg)?;
        if bytes.len() > 16384 {
            bail!("overlay_unavailable")
        }
        bytes.push(b'\n');
        self.io
            .write_all(&bytes)
            .ok()
            .context("overlay_unavailable")?;
        let end = Instant::now() + timeout;
        let mut reply = [0];
        loop {
            if !live() || crate::controller::idle_transport::interrupted() {
                bail!("cancelled")
            }
            let left = end.saturating_duration_since(Instant::now());
            self.io.set_read_timeout(Some(
                left.clamp(Duration::from_millis(1), Duration::from_millis(25)),
            ))?;
            let Err(err) = self.io.read_exact(&mut reply) else {
                break;
            };

            if matches!(
                err.kind(),
                std::io::ErrorKind::TimedOut | std::io::ErrorKind::WouldBlock
            ) {
                if Instant::now() < end {
                    continue;
                }
                if self.cursor.is_none() || self.ready_deadline.is_some() {
                    bail!("overlay_ready_timeout")
                }
                bail!("overlay_draw_timeout")
            }
            bail!("overlay_disconnected")
        }
        if reply[0] != ack {
            bail!("overlay_draw_unconfirmed")
        }
        Ok(())
    }

    pub fn confirm(&mut self, cmd: &Command, e: &Element, active: &dyn Fn() -> bool) -> Result<()> {
        let start = Instant::now();
        self.draw(
            json!({"rect":e.rect,"confirm":format!("{}  {}\n{}",e.role,e.label,cmd.line())}),
        )?;
        self.io.set_read_timeout(Some(Duration::from_millis(25)))?;
        let mut reply = [0];
        while active() && start.elapsed() < Duration::from_secs(120) {
            match self.io.read_exact(&mut reply) {
                Ok(()) if reply[0] == b'Y' && start.elapsed() >= Duration::from_secs(3) => {
                    return Ok(());
                }
                Err(err)
                    if matches!(
                        err.kind(),
                        std::io::ErrorKind::TimedOut | std::io::ErrorKind::WouldBlock
                    ) =>
                {
                    continue;
                }
                _ => bail!("confirmation_denied"),
            }
        }
        bail!("confirmation_expired")
    }
}
