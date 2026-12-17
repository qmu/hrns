//! A connected socket pair has no pathname or other clients. Only the helper
//! inherits the second endpoint. Messages contain drawing data, never frames.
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

pub(crate) fn overlay_main() {
    if std::env::var_os(crate::spawn::LAUNCHED).is_some()
        && let Some(parent) = std::env::args().nth(2).and_then(|v| v.parse::<i32>().ok())
        && parent > 1
        && parent == unsafe { libc::getppid() }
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
    if name == "jev" {
        return "OpenRouter (jev)".into();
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
    pub cursor: Option<[f64; 2]>,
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
            cursor: None,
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

    pub fn move_to(&mut self, point: [f64; 2], ripple: f64, arrived: bool) -> Result<()> {
        self.draw_timeout(
            json!({"cursor":point, "ripple":ripple, "arrived":arrived}),
            Duration::from_millis(150),
        )?;
        self.cursor = Some(point);
        Ok(())
    }

    pub fn fade(&mut self) {
        if self.cursor.is_some() {
            let _ = self.draw_timeout(json!({"fade":true}), Duration::from_millis(350));
        }
    }

    pub fn draw(&mut self, msg: Value) -> Result<()> {
        self.draw_timeout(msg, Duration::from_secs(3))
    }

    fn draw_timeout(&mut self, msg: Value, timeout: Duration) -> Result<()> {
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
        self.io.set_read_timeout(Some(timeout))?;
        let mut reply = [0];
        if self.io.read_exact(&mut reply).is_err() || reply[0] != ack {
            bail!("overlay_unavailable")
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
