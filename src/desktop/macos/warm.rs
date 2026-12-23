//! A single speculative observation, sent only through the authenticated TUI
//! launch pipe. Never carry an AX handle, input permission or approval across it.
use super::*;
use base64::{Engine, engine::general_purpose::STANDARD};
use std::{
    sync::{Mutex, atomic::AtomicBool},
    time::{SystemTime, UNIX_EPOCH},
};

unsafe extern "C" {
    fn desktop_mentioned(text: *const c_char, name: *mut c_char, size: usize) -> bool;
}
#[derive(serde::Serialize, serde::Deserialize)]
struct Frame {
    at: u64,
    pid: i32,
    birth: (u64, u64),
    window: u32,
    bounds: [f64; 4],
    surface: Surface,
    ax: Vec<Element>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    popup_values: Vec<(usize, String)>,
    jpeg: String,
}
static FIRST: Mutex<Option<Frame>> = Mutex::new(None);
fn now() -> Option<u64> {
    Some(
        SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .ok()?
            .as_millis() as u64,
    )
}

pub(crate) fn prefetch(text: &str, config: &crate::config::Config) -> Option<Vec<u8>> {
    static BUSY: AtomicBool = AtomicBool::new(false);
    if BUSY.swap(true, Ordering::AcqRel) {
        return None;
    }
    struct Busy;
    impl Drop for Busy {
        fn drop(&mut self) {
            BUSY.store(false, Ordering::Release);
        }
    }
    let _busy = Busy;
    if config.voice_target_apps.is_some() {
        return None;
    }
    let mut buf = [0; 257];
    let text = CString::new(text).ok()?;
    let name = if let Some(app) = config.voice_target_app.as_deref() {
        app
    } else {
        if !unsafe { desktop_mentioned(text.as_ptr(), buf.as_mut_ptr(), buf.len()) } {
            return None;
        }
        unsafe { CStr::from_ptr(buf.as_ptr()) }.to_str().ok()?
    };
    if denied(name) {
        return None;
    }
    let job = Job {
        apps: config.narrow_desktop_apps(&[name.into()]).ok()?,
        goal: String::new(),
        mode: Mode::DryRun,
        max_steps: Some(1),
    };
    let mut mac = Mac::open(&job, config, "", Launch::Probe).ok()?;
    let view = mac.observe().ok()?;
    if view.jpeg.is_empty() {
        return None;
    }
    let frame = Frame {
        at: now()?,
        pid: mac.target.pid,
        birth: mac.birth,
        window: mac.target.window,
        bounds: view.window,
        surface: view.surface,
        ax: view.ax,
        popup_values: view.popup_values,
        jpeg: STANDARD.encode(view.jpeg),
    };
    serde_json::to_vec(&frame)
        .ok()
        .filter(|data| data.len() <= 512 * 1024)
}

pub(crate) fn receive_frame(bytes: &[u8]) -> Result<()> {
    *FIRST.lock().unwrap() = Some(serde_json::from_slice(bytes)?);
    Ok(())
}

pub(super) fn first(mac: &mut Mac) -> Option<View> {
    let frame = FIRST.lock().ok()?.take()?;
    if now()?.checked_sub(frame.at)? > 5000
        || (frame.pid, frame.birth, frame.window) != (mac.target.pid, mac.birth, mac.target.window)
        || frame.ax.len() > 96
    {
        return None;
    }
    let w = mac.window().ok()?;
    if w.rect()? != frame.bounds {
        return None;
    }
    let jpeg = STANDARD.decode(frame.jpeg).ok()?;
    if jpeg.len() > 256 * 1024 || crate::decision::image_extension(&jpeg) != Some("jpg") {
        return None;
    }
    mac.window = Some(w);
    Some(View {
        batch_controls: Vec::new(),
        popup_values: frame.popup_values,
        window: frame.bounds,
        surface: frame.surface,
        ax: frame.ax,
        frame: crate::desktop::run::FrameState::Available,
        jpeg,
    })
}
