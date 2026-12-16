use super::*;
use crate::{
    config::Args,
    desktop::macos::{self, escape::Tap},
    error::Context,
};
use std::{
    io::{Read, Write},
    os::{fd::OwnedFd, unix::net::UnixStream},
    process::{Child, Stdio},
    sync::mpsc,
};

unsafe extern "C" {
    fn desktop_voice(parent: i32);
}

pub(crate) fn helper_main() {
    use std::os::unix::fs::MetadataExt;
    unsafe extern "C" {
        fn proc_pidpath(pid: i32, buffer: *mut libc::c_void, size: u32) -> i32;
    }
    let pid = unsafe { libc::getppid() };
    let mut path = [0u8; 4096];
    let n = unsafe { proc_pidpath(pid, path.as_mut_ptr().cast(), 4096) };
    if pid > 1
        && n > 0
        && std::env::var_os(crate::spawn::LAUNCHED).is_some()
        && std::env::args().nth(2) == Some(pid.to_string())
        && let Ok(path) = std::str::from_utf8(&path[..n as usize])
        && let Ok(parent) = std::fs::metadata(path.trim_end_matches('\0'))
        && let Ok(own) = std::env::current_exe().and_then(std::fs::metadata)
        && (parent.dev(), parent.ino()) == (own.dev(), own.ino())
    {
        unsafe { desktop_voice(pid) }
    }
}

pub(crate) struct Session {
    pub session: String,
    child: Child,
    io: UnixStream,
    buffer: Vec<u8>,
    state: State,
    tap: Option<Tap>,
    file: bool,
    pub times: Option<[u64; 2]>,
    pub warm_requested: bool,
    warm: Option<mpsc::Receiver<Vec<u8>>>,
    last_esc: Option<Instant>,
}

impl Drop for Session {
    fn drop(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

impl Session {
    pub fn new(args: &Args, config: &Config) -> Result<Self> {
        if args.preset != "full"
            || args.launched_by_hrns
            || args.parent_pid_marker
            || args.task.is_some()
            || args.web
            || args.web_worker
            || args.tui_ask_worker
            || args.daemon.is_some()
            || config.parent_stdio
            || std::env::var_os("HRNS_IN_COMMAND").is_some()
        {
            bail!("Voice requires a local macOS Full parent TUI")
        }
        let (io, peer) = UnixStream::pair()?;
        io.set_nonblocking(true)?;
        let mut hello =
            json!({"locale":config.voice_locale.as_deref().unwrap_or(""),"open":config.voice_open});
        // Only an explicit CLI option can enable replay outside a fixture.
        let file = args.voice_file.is_some()
            || args.fixture.is_some() && std::env::var_os("HRNS_TEST_VOICE_WAV").is_some();
        if let Some(path) = &args.voice_file {
            let path = path.canonicalize()?;
            if !path.is_file() || path.metadata()?.len() > 8 * 1024 * 1024 {
                bail!("expected a local voice file of at most 8 MiB")
            }
            hello["file"] = json!(path.to_str().context("invalid voice path")?);
        } else if file {
            hello["file"] = json!(std::env::var("HRNS_TEST_VOICE_WAV")?);
        }
        let child = crate::spawn::control()?
            .arg("--desktop-voice")
            .arg(std::process::id().to_string())
            .env_clear()
            .env(crate::spawn::LAUNCHED, "1")
            .current_dir("/")
            .stdin(OwnedFd::from(peer))
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn()?;
        let mut s = Self {
            session: args.session.clone(),
            child,
            io,
            buffer: vec![],
            state: State {
                open: config.voice_open && !file,
                ..Default::default()
            },
            tap: if file { None } else { Tap::start(None) },
            file,
            times: None,
            warm_requested: false,
            warm: None,
            last_esc: None,
        };
        s.send(hello)?;
        Ok(s)
    }
    fn send(&mut self, msg: Value) -> Result<()> {
        let mut data = serde_json::to_vec(&msg)?;
        data.push(b'\n');
        self.io.write_all(&data)?;
        Ok(())
    }
    pub fn say(&mut self, text: &str) {
        if !text.is_empty() && text.chars().count() <= 180 && !text.contains("{{") {
            let _ = self.send(json!({"say":text}));
        }
    }
    pub fn escape(&mut self) -> bool {
        self.last_esc
            .replace(Instant::now())
            .is_some_and(|last| last.elapsed() <= Duration::from_secs(1))
    }
    pub fn press(&mut self) -> Result<()> {
        match self.state.press() {
            Some(Action::Start) => {
                self.warm_requested = true;
                self.send(json!({"start":true}))
            }
            Some(Action::Finish) => self.send(json!({"finish":true})),
            _ => Ok(()),
        }
    }
    pub fn observe(&mut self, text: String, config: &Config) {
        if self.warm.is_some() {
            return;
        }
        let (tx, rx) = mpsc::sync_channel(1);
        let config = config.clone();
        if std::thread::Builder::new()
            .name("voice-observe".into())
            .spawn(move || {
                if let Some(bytes) = macos::prefetch(&text, &config) {
                    let _ = tx.send(bytes);
                }
            })
            .is_ok()
        {
            self.warm = Some(rx);
        }
    }
    pub fn take_frame(&mut self) -> Option<Vec<u8>> {
        self.warm.take()?.try_recv().ok()
    }
    pub fn poll(&mut self, desktop: bool) -> Result<Option<Action>> {
        if self.tap.as_ref().is_some_and(Tap::cancelled) {
            return Ok(Some(Action::Stop));
        }
        let mut data = [0u8; 8192];
        for _ in 0..16 {
            if let Some(i) = self.buffer.iter().position(|b| *b == b'\n') {
                let msg = crate::json_bounds::parse(&self.buffer[..i])?;
                self.buffer.drain(..=i);
                let text = msg["text"].as_str().context("invalid voice event")?;
                match msg["kind"].as_str() {
                    Some("error") => bail!("{text}"),
                    Some("ready") => {
                        if self.state.ready(self.file).is_some() {
                            self.warm_requested = true;
                            self.send(json!({"start":true}))?;
                        }
                    }
                    Some("partial" | "final") => {
                        let done = msg["kind"] == "final";
                        if done && self.file {
                            self.times = msg["submitted"]
                                .as_u64()
                                .zip(msg["at"].as_u64())
                                .map(|(start, end)| [start, end]);
                        }
                        let action = self.state.transcript(text, done, desktop, Instant::now());
                        if done && self.state.open && action != Some(Action::Stop) {
                            self.press()?;
                        }
                        if done && action.is_none() {
                            self.warm = None;
                        }
                        if action.is_some() {
                            return Ok(action);
                        }
                    }
                    _ => bail!("invalid voice event"),
                }
                continue;
            }
            if self.buffer.len() > 16384 {
                bail!("voice event too large")
            }
            match self.io.read(&mut data) {
                Ok(0) => bail!(
                    "Voice helper stopped. Check Microphone and Speech Recognition permissions."
                ),
                Ok(n) => self.buffer.extend_from_slice(&data[..n]),
                Err(e) if e.kind() == std::io::ErrorKind::WouldBlock => break,
                Err(e) => return Err(e.into()),
            }
        }
        Ok(self.state.tick(Instant::now()))
    }
}
