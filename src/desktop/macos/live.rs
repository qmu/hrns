//! Recreate AX handles on the capture thread. Never share the runner's AX
//! objects or its model screenshots, even for the same window.
use super::*;
use crate::desktop::live::{FrameSource, Privacy};

pub(in crate::desktop) struct LivePin {
    target: Target,
    birth: (u64, u64),
    name: CString,
    settings: bool,
    /// Show the display the window is on instead of the window alone.
    screen: bool,
}

impl LivePin {
    pub(in crate::desktop) fn new(app: &PinnedApp, screen: bool) -> Self {
        Self {
            target: app.target.clone(),
            birth: app.birth,
            name: app.name.clone(),
            settings: app.settings_read,
            screen,
        }
    }
    pub(in crate::desktop) fn source(self) -> impl FrameSource {
        Capture {
            pin: self,
            stream: ptr::null_mut(),
        }
    }
}

unsafe extern "C" {
    fn hrns_live_open(pid: i32, window: u32, bounds: *const f64, screen: bool) -> *mut c_void;
    fn hrns_live_take(stream: *mut c_void) -> bool;
    fn hrns_live_close(stream: *mut c_void);
    fn hrns_live_jpeg(
        stream: *mut c_void,
        bounds: *const f64,
        masks: *const f64,
        count: usize,
        glyphs: *const f64,
        dst: *mut u8,
        cap: usize,
    ) -> isize;
}

struct Capture {
    pin: LivePin,
    stream: *mut c_void,
}
impl Drop for Capture {
    fn drop(&mut self) {
        self.stop();
    }
}

impl FrameSource for Capture {
    fn valid(&self) -> bool {
        let pin = &self.pin;
        // A move or resize invalidates the AX-to-pixel transform as well.
        Target::find_window(&pin.name, pin.settings, pin.target.window)
            .is_ok_and(|t| t == pin.target)
            && process(pin.target.pid).is_ok_and(|p| {
                p.pbi_uid == unsafe { libc::geteuid() }
                    && (p.pbi_start_tvsec, p.pbi_start_tvusec) == pin.birth
            })
    }
    fn start(&mut self) -> Option<()> {
        let t = &self.pin.target;
        self.stream = unsafe { hrns_live_open(t.pid, t.window, t.bounds.as_ptr(), self.pin.screen) };
        (!self.stream.is_null()).then_some(())
    }
    fn stop(&mut self) {
        if !self.stream.is_null() {
            unsafe { hrns_live_close(self.stream) };
            self.stream = ptr::null_mut();
        }
    }
    fn privacy(&self) -> Option<Privacy> {
        if !unsafe { hrns_live_take(self.stream) } {
            return None;
        }
        let Target { pid, bounds, .. } = self.pin.target;
        let app = Owned::new(unsafe { AXUIElementCreateApplication(pid) })?;
        if !app.belongs(pid) {
            return None;
        }
        let mut found = None;
        for window in app.bounded_list("AXWindows", 32)? {
            if !window.belongs(pid) {
                return None;
            }
            if window
                .rect()?
                .iter()
                .zip(bounds)
                .all(|(a, b)| (a - b).abs() <= 1.)
            {
                if found.is_some() {
                    return None;
                }
                found = Some(window);
            }
        }
        let window = found?;
        let mut masks = vec![];
        let mut stack = vec![window];
        let mut root = true;
        let mut budget = 512;
        let deadline = Instant::now() + Duration::from_millis(350);
        while let Some(node) = stack.pop() {
            if Instant::now() >= deadline || !node.belongs(pid) {
                return None;
            }
            let role = node.optional_text("AXRole")?;
            if role.is_empty() || role == "AXUnknown" {
                return None;
            }
            if secure(&role, node.structural_subrole(&role).ok().as_deref())? {
                let rect = node.rect()?;
                if !contains(bounds, rect) {
                    return None;
                }
                masks.push(rect);
            }
            let children = node.bounded_list("AXChildren", budget)?;
            if root && (role != "AXWindow" || children.is_empty()) {
                return None;
            }
            root = false;
            budget = budget.checked_sub(children.len())?;
            stack.extend(children);
        }
        Some(Privacy { bounds, masks })
    }
    fn encode(&self, privacy: &Privacy, glyphs: &[f64; 7], dst: &mut [u8]) -> Option<usize> {
        let n = unsafe {
            hrns_live_jpeg(
                self.stream,
                privacy.bounds.as_ptr(),
                privacy.masks.as_ptr().cast(),
                privacy.masks.len(),
                glyphs.as_ptr(),
                dst.as_mut_ptr(),
                dst.len(),
            )
        };
        n.try_into().ok()
    }
}
fn contains([x, y, w, h]: [f64; 4], [a, b, c, d]: [f64; 4]) -> bool {
    a >= x && b >= y && a + c <= x + w && b + d <= y + h
}

/// Whether to mask this node. `None` when that is unknown, which ends the stream.
/// Calculator's keypad buttons can fail the subrole read (-25200). A button never
/// holds typed text, so only that role is accepted without its subrole.
fn secure(role: &str, subrole: Option<&str>) -> Option<bool> {
    if role.contains("Secure") {
        return Some(true);
    }
    match subrole {
        Some(s) => Some(s.contains("Secure") || (role == "AXTextField" && s.is_empty())),
        None => (role == "AXButton").then_some(false),
    }
}

#[test]
fn unreadable_subrole_is_accepted_only_for_a_button() {
    assert_eq!(secure("AXButton", None), Some(false));
    for role in ["AXTextField", "AXTextArea", "AXComboBox", "AXGroup", "AXWebArea", "AXWindow"] {
        assert_eq!(secure(role, None), None, "{role}");
    }
    assert_eq!(secure("AXTextField", Some("AXSecureTextField")), Some(true));
    assert_eq!(secure("AXTextField", Some("")), Some(true));
    assert_eq!(secure("AXTextField", Some("AXSearchField")), Some(false));
    assert_eq!(secure("AXSecureTextField", None), Some(true));
    assert_eq!(secure("AXButton", Some("")), Some(false));
}

#[test]
fn sharing_badge_is_small_and_inside_the_title_bar() {
    unsafe extern "C" {
        fn desktop_sharing_badge(badge: *const f64, window: *const f64) -> bool;
    }
    let window = [270., 409., 230., 408.];
    let badge = |b: [f64; 4]| unsafe { desktop_sharing_badge(b.as_ptr(), window.as_ptr()) };
    assert!(badge([286., 425., 66., 20.])); // measured on Calculator, 2026-12-22
    assert!(!badge([286., 480., 66., 20.])); // below the title bar
    assert!(!badge([260., 425., 66., 20.])); // sticks out
    assert!(!badge([280., 415., 200., 120.])); // sheet or dialog
    assert!(!badge([286., 415., 100., 24.]));
    assert!(!badge([286., 425., 0., 0.]));
}
