//! Pinned app, window and AX identity for both background AX and foreground drive.
use super::{
    pointer::{self, PointerSpeed},
    policy::*,
    run::{
        Backend, Dispatch, FrameState, Input, ObservationLoss, ReadChoice, SaveRoute, Surface,
        TargetChanged, View,
    },
    spoken,
};
use crate::error::{Context, Result};
use std::{
    ffi::{CStr, CString, c_char, c_void},
    ptr,
    time::{Duration, Instant},
};
mod background;
#[cfg(test)]
pub(super) use background::inactive_save_candidate;
mod drive;
mod item_drag;
mod rename;
pub(super) mod escape;
mod permissions;
mod screen;
mod warm;
pub(crate) use warm::{prefetch, receive_frame};
#[cfg(test)]
mod native;
#[cfg(test)]
pub(super) use native::mac_with_scripted_overlay;
mod overlay;
mod live;
pub(super) use live::LivePin;
pub(crate) use overlay::overlay_main;
use serde_json::json;
use std::sync::atomic::Ordering;

type Ref = *const c_void;
#[repr(C)]
#[derive(PartialEq, Clone)]
struct Target {
    pid: i32,
    window: u32,
    bounds: [f64; 4],
    name: [c_char; 512],
    bundle: [c_char; 512],
    executable: [c_char; 512],
}

#[link(name = "CoreFoundation", kind = "framework")]
unsafe extern "C" {
    fn CFRelease(v: Ref);
    fn CFRetain(v: Ref) -> Ref;
    fn CFEqual(a: Ref, b: Ref) -> u8;
    fn CFGetTypeID(v: Ref) -> usize;
    fn CFArrayGetTypeID() -> usize;
    fn CFArrayGetCount(v: Ref) -> isize;
    fn CFArrayGetValueAtIndex(v: Ref, i: isize) -> Ref;
    fn CFStringGetTypeID() -> usize;
    fn CFURLGetTypeID() -> usize;
    fn CFURLGetString(url: Ref) -> Ref;
    fn CFURLCreateWithString(alloc: Ref, string: Ref, base: Ref) -> Ref;
    fn CFURLCopyFileSystemPath(url: Ref, style: isize) -> Ref;
    fn CFStringCreateWithBytes(
        alloc: Ref,
        s: *const u8,
        n: isize,
        encoding: u32,
        external: u8,
    ) -> Ref;
    fn CFStringGetCString(v: Ref, p: *mut c_char, n: isize, encoding: u32) -> u8;
    static kCFBooleanTrue: Ref;
    static kCFBooleanFalse: Ref;
}

#[link(name = "ApplicationServices", kind = "framework")]
unsafe extern "C" {
    fn AXIsProcessTrusted() -> u8;
    fn AXUIElementCreateSystemWide() -> Ref;
    fn AXUIElementCopyElementAtPosition(e: Ref, x: f32, y: f32, out: *mut Ref) -> i32;
    fn AXUIElementCreateApplication(pid: i32) -> Ref;
    fn AXUIElementSetMessagingTimeout(e: Ref, timeout: f32) -> i32;
    fn AXUIElementGetTypeID() -> usize;
    fn AXUIElementGetPid(e: Ref, pid: *mut i32) -> i32;
    fn AXUIElementCopyAttributeNames(e: Ref, names: *mut Ref) -> i32;
    fn AXUIElementCopyAttributeValue(e: Ref, key: Ref, out: *mut Ref) -> i32;
    fn AXUIElementGetAttributeValueCount(e: Ref, key: Ref, count: *mut isize) -> i32;
    fn AXUIElementCopyAttributeValues(
        e: Ref,
        key: Ref,
        index: isize,
        max: isize,
        out: *mut Ref,
    ) -> i32;
    fn AXUIElementIsAttributeSettable(e: Ref, key: Ref, out: *mut u8) -> i32;
    fn AXUIElementCopyActionNames(e: Ref, out: *mut Ref) -> i32;
    fn AXUIElementPerformAction(e: Ref, name: Ref) -> i32;
    fn AXUIElementSetAttributeValue(e: Ref, key: Ref, value: Ref) -> i32;
    fn AXValueGetTypeID() -> usize;
    fn AXValueGetValue(value: Ref, kind: u32, data: *mut c_void) -> u8;
}

#[link(name = "CoreGraphics", kind = "framework")]
unsafe extern "C" {
    fn hrns_query_session_state() -> bool;
    fn CGPreflightScreenCaptureAccess() -> bool;
    fn desktop_frontmost_pid() -> i32;
    fn desktop_window(name: *const c_char, out: *mut Target, pinned: u32) -> bool;
    fn desktop_capture(pid: i32, id: u32, bytes: *mut u8, size: usize, canvas: *const f64)
    -> usize;
}

fn document_path(document: &str) -> Option<String> {
    if !super::gate::local_document(document)
        || document.contains("%00")
        || document.to_ascii_lowercase().contains("%2f")
    {
        return None;
    }
    let string = Owned::string(document);
    let url = Owned::new(unsafe { CFURLCreateWithString(ptr::null(), string.0, ptr::null()) })?;
    let path = Owned::new(unsafe { CFURLCopyFileSystemPath(url.0, 0) })?; // POSIX
    let text = path.as_text()?;
    // Reject truncated strings and ambiguous paths after URL decoding.
    (path.same(&Owned::string(&text))
        && text.starts_with('/')
        && !text.chars().any(char::is_control)
        && text[1..]
            .split('/')
            .all(|part| !matches!(part, "" | "." | "..")))
    .then_some(text)
}

#[test]
fn l3fix14_stat_path_is_the_decoded_local_document() {
    assert_eq!(
        document_path("file:///tmp/%E3%83%A1%E3%83%A2%20%231.txt").as_deref(),
        Some("/tmp/メモ #1.txt")
    );
    for invalid in [
        "file://remote/tmp/memo.txt",
        "file:///tmp/memo.txt%00other",
        "file:///tmp/memo%2Fother",
        "file:///tmp/../other",
        "https://example.org/memo.txt",
    ] {
        assert!(document_path(invalid).is_none());
    }
}

pub(super) fn locked() -> bool {
    unsafe { hrns_query_session_state() }
}

fn process(pid: i32) -> Result<libc::proc_bsdinfo> {
    let mut info = std::mem::MaybeUninit::<libc::proc_bsdinfo>::uninit();
    let len = size_of::<libc::proc_bsdinfo>() as i32;
    if unsafe {
        libc::proc_pidinfo(
            pid,
            libc::PROC_PIDTBSDINFO,
            0,
            info.as_mut_ptr().cast(),
            len,
        )
    } != len
    {
        bail!("cannot verify process ancestry")
    }
    Ok(unsafe { info.assume_init() })
}

fn ancestry(mut pid: i32) -> Result<Vec<i32>> {
    let mut tree = vec![];
    while pid > 1 {
        if tree.len() >= 64 {
            bail!("cannot verify process ancestry")
        }
        tree.push(pid);
        pid = process(pid)?.pbi_ppid as i32;
    }
    Ok(tree)
}

impl Target {
    fn capture(&self) -> Result<Vec<u8>> {
        self.capture_region(None)
    }

    fn capture_region(&self, canvas: Option<[f64; 4]>) -> Result<Vec<u8>> {
        let mut jpeg = vec![0; 256 * 1024];
        let rect = canvas.as_ref().map_or(ptr::null(), |r| r.as_ptr());
        let size =
            unsafe { desktop_capture(self.pid, self.window, jpeg.as_mut_ptr(), jpeg.len(), rect) };
        if size == 0 || size > jpeg.len() {
            bail!("window capture failed")
        }
        jpeg.truncate(size);
        Ok(jpeg)
    }

    fn find(name: &CString, settings_read: bool) -> Result<Self> {
        Self::find_window(name, settings_read, 0)
    }

    fn find_window(name: &CString, settings_read: bool, pinned: u32) -> Result<Self> {
        // The bridge initializes all fields, including terminated UTF-8 names.
        let mut t: Self = unsafe { std::mem::zeroed() };
        if !unsafe { desktop_window(name.as_ptr(), &mut t, pinned) } {
            if locked() {
                bail!("screen_locked")
            }
            bail!("no unique visible target app")
        }
        let bundle = unsafe { CStr::from_ptr(t.bundle.as_ptr()) }.to_str()?;
        if (settings_read || settings_name(name.to_str()?)) && bundle != SETTINGS {
            bail!("target_denied")
        }
        for field in [&t.name, &t.bundle, &t.executable] {
            let value = unsafe { CStr::from_ptr(field.as_ptr()) }.to_str()?;
            if super::gate::authorization(value) {
                bail!("confirmation_required")
            }
            if !value.is_empty() && denied(value) && !(settings_read && settings_name(value)) {
                bail!("target_denied")
            }
        }
        Ok(t)
    }
}

// Wrap only Create/Copy/Retain results. Borrowed children are retained before
// leaving their array; an AX server may return an unexpected attribute type.
struct Owned(Ref);

fn enabled(
    flag: std::result::Result<bool, i32>,
    role: &str,
    selectable: bool,
    background: bool,
    set: bool,
) -> bool {
    match flag {
        Ok(value) => value,
        // AppKit NSTextView omits AXEnabled even for editable text. Accept
        // only kAXErrorAttributeUnsupported, never a failed read or no value.
        Err(-25205) if role == "AXTextArea" => background && set,
        Err(_) => role == "AXScrollArea" || selectable,
    }
}

#[test]
fn background_writable_text_area_without_enabled_attribute() {
    let missing = Err(-25205); // kAXErrorAttributeUnsupported
    assert!(enabled(missing, "AXTextArea", false, true, true));
    for flag in [Ok(false), Err(-25204), Err(-25212)] {
        assert!(!enabled(flag, "AXTextArea", false, true, true));
    }
    assert!(!enabled(missing, "AXTextArea", false, true, false));
    assert!(!enabled(missing, "AXTextArea", false, false, true));
    assert!(!enabled(missing, "AXTextField", false, true, true));
    assert!(!enabled(missing, "AXButton", false, true, false));
    assert!(enabled(Ok(true), "AXButton", false, true, false));
    assert!(enabled(missing, "AXScrollArea", false, true, false));
    assert!(enabled(missing, "AXRow", true, true, false));
}

impl ObservationLoss {
    fn failed_attribute(&mut self, required: bool) {
        if required {
            self.cause.get_or_insert("attribute");
        } else {
            self.labels_clipped = true;
        }
    }

    // Reading an empty AXChildren array from index 0 returns kAXErrorIllegalArgument
    // (-25201). Every leaf does this, so only a confirmed zero count is complete.
    fn children(&mut self, code: i32, count: Option<isize>) {
        if !matches!(code, -25205 | -25212) && !(code == -25201 && count == Some(0)) {
            self.cause.get_or_insert("tree");
        }
    }

    // The attribute reader has already recorded a failed read. No value means no text.
    fn static_line(&mut self, lines: &mut Vec<String>, line: Option<String>) {
        let Some(line) = line else {
            return;
        };
        if line.trim().is_empty() {
            return;
        }
        if lines.len() >= 32 || line.contains("{{") || line.chars().any(char::is_control) {
            self.cause.get_or_insert("text");
        } else {
            lines.push(line);
        }
    }

    fn keep_control(&mut self, count: usize) -> bool {
        if count >= 96 {
            self.cause.get_or_insert("controls");
            return false;
        }
        true
    }

    fn label(&mut self, label: String) -> String {
        self.labels_clipped |= label.chars().count() > 48 || label.chars().any(char::is_control);
        bounded_label(&label)
    }
}

#[test]
fn review_distinguishes_short_labels_from_missing_text_and_attributes() {
    let mut loss = ObservationLoss::default();
    assert_eq!(loss.label("界".repeat(49)), "界".repeat(48));
    assert!(loss.labels_clipped);
    assert_eq!(loss.cause, None);
    let mut loss = ObservationLoss::default();
    loss.failed_attribute(false);
    assert!(loss.labels_clipped);
    assert_eq!(loss.cause, None);
    let mut lines = vec!["line".to_owned(); 31];
    loss.static_line(&mut lines, Some("last".into()));
    assert_eq!(loss.cause, None);
    loss.static_line(&mut lines, Some("extra".into()));
    assert_eq!(lines.len(), 32);
    assert_eq!(loss.cause, Some("text"));
    loss.failed_attribute(true);
    assert_eq!(loss.cause, Some("text"));
    let mut loss = ObservationLoss::default();
    loss.static_line(&mut lines, None);
    assert_eq!(loss.cause, None);
    for (code, count, cause) in [
        (-25201, Some(0), None),
        (-25205, None, None),
        (-25212, None, None),
        (-25201, Some(3), Some("tree")),
        (-25201, None, Some("tree")),
        (-25200, Some(0), Some("tree")),
        (-25204, None, Some("tree")),
    ] {
        let mut loss = ObservationLoss::default();
        loss.children(code, count);
        assert_eq!(loss.cause, cause, "{code} {count:?}");
    }
    let mut loss = ObservationLoss::default();
    assert!(loss.keep_control(95));
    assert_eq!(loss.cause, None);
    assert!(!loss.keep_control(96));
    assert_eq!(loss.cause, Some("controls"));
}

impl Drop for Owned {
    fn drop(&mut self) {
        unsafe { CFRelease(self.0) }
    }
}
const UTF8: u32 = 0x08000100;
impl Owned {
    fn new(r: Ref) -> Option<Self> {
        if r.is_null() { None } else { Some(Self(r)) }
    }
    fn string(s: &str) -> Self {
        Self::new(unsafe {
            CFStringCreateWithBytes(ptr::null(), s.as_ptr(), s.len() as isize, UTF8, 0)
        })
        .expect("valid UTF-8")
    }
    fn attr(&self, key: &str) -> Option<Self> {
        self.attr_status(key).ok()
    }
    fn attr_status(&self, key: &str) -> std::result::Result<Self, i32> {
        let mut v = ptr::null();
        let code = unsafe { AXUIElementCopyAttributeValue(self.0, Self::string(key).0, &mut v) };
        if code != 0 {
            return Err(code);
        }
        Self::new(v).ok_or(-25212)
    }
    fn text(&self, key: &str) -> Option<String> {
        self.attr(key)?.as_text()
    }
    fn as_text(&self) -> Option<String> {
        let mut out = [0; 513];
        unsafe {
            if CFGetTypeID(self.0) != CFStringGetTypeID()
                || CFStringGetCString(self.0, out.as_mut_ptr(), out.len() as isize, UTF8) == 0
            {
                return None;
            }
            Some(CStr::from_ptr(out.as_ptr()).to_str().ok()?.to_owned())
        }
    }
    fn local_document(&self) -> Option<String> {
        let value = self.attr("AXDocument")?;
        let text = if unsafe { CFGetTypeID(value.0) == CFURLGetTypeID() } {
            let string = unsafe { CFURLGetString(value.0) };
            if string.is_null() {
                return None;
            }
            Self::new(unsafe { CFRetain(string) })?
        } else {
            value
        };
        let url = text.as_text()?;
        (text.same(&Self::string(&url)) && super::gate::local_document(&url)).then_some(url)
    }

    fn flag(&self, key: &str) -> bool {
        self.attr(key)
            .is_some_and(|v| unsafe { CFEqual(v.0, kCFBooleanTrue) != 0 })
    }
    fn writable(&self, key: &str) -> bool {
        let mut yes = 0;
        unsafe {
            AXUIElementIsAttributeSettable(self.0, Self::string(key).0, &mut yes) == 0 && yes != 0
        }
    }
    fn belongs(&self, pid: i32) -> bool {
        let mut owner = 0;
        unsafe {
            CFGetTypeID(self.0) == AXUIElementGetTypeID()
                && AXUIElementSetMessagingTimeout(self.0, 0.3) == 0
                && AXUIElementGetPid(self.0, &mut owner) == 0
                && owner == pid
        }
    }
    fn rect(&self) -> Option<[f64; 4]> {
        let mut bounds = [0.0_f64; 4];
        for (key, kind, i) in [("AXPosition", 1, 0), ("AXSize", 2, 2)] {
            let v = self.attr(key)?;
            if unsafe {
                CFGetTypeID(v.0) != AXValueGetTypeID()
                    || AXValueGetValue(v.0, kind, ptr::addr_of_mut!(bounds[i]).cast()) == 0
            } {
                return None;
            }
        }
        (bounds.iter().all(|v| v.is_finite()) && bounds[2] > 0.0 && bounds[3] > 0.0)
            .then_some(bounds)
    }
    fn pressable(&self) -> bool {
        self.supports("AXPress")
    }
    fn supports(&self, action: &str) -> bool {
        self.action_available(action) == Some(true)
    }

    fn action_available(&self, action: &str) -> Option<bool> {
        let mut list = ptr::null();
        unsafe {
            if AXUIElementCopyActionNames(self.0, &mut list) != 0 {
                return None;
            }
            let list = Self::new(list)?;
            if CFGetTypeID(list.0) != CFArrayGetTypeID() {
                return None;
            }
            let press = Self::string(action);
            let count = CFArrayGetCount(list.0);
            if (0..count.min(64)).any(|i| CFEqual(CFArrayGetValueAtIndex(list.0, i), press.0) != 0)
            {
                Some(true)
            } else {
                (count <= 64).then_some(false)
            }
        }
    }
    fn children(&self, limit: usize) -> Vec<Self> {
        self.observed_children(limit, &mut ObservationLoss::default())
    }

    fn observed_children(&self, limit: usize, loss: &mut ObservationLoss) -> Vec<Self> {
        let mut list = ptr::null();
        unsafe {
            if limit == 0 {
                loss.cause.get_or_insert("tree");
                return vec![];
            }
            let code = AXUIElementCopyAttributeValues(
                self.0,
                Self::string("AXChildren").0,
                0,
                limit as isize,
                &mut list,
            );
            if code != 0 {
                let mut count = -1;
                let counted = AXUIElementGetAttributeValueCount(
                    self.0,
                    Self::string("AXChildren").0,
                    &mut count,
                );
                loss.children(code, (counted == 0).then_some(count));
                return vec![];
            }
            let Some(list) = Self::new(list) else {
                loss.cause.get_or_insert("tree");
                return vec![];
            };
            if CFGetTypeID(list.0) != CFArrayGetTypeID() {
                loss.cause.get_or_insert("tree");
                return vec![];
            }
            // A full batch can hide more children.
            if CFArrayGetCount(list.0) >= limit as isize {
                loss.cause.get_or_insert("tree");
            }
            (0..CFArrayGetCount(list.0).min(limit as isize))
                .filter_map(|i| Self::new(CFRetain(CFArrayGetValueAtIndex(list.0, i))))
                .collect()
        }
    }

    // Cell-based and view-based tables expose row names at different depths.
    // Only collect static text, never editable values.
    fn row_label(&self) -> Option<String> {
        let mut pid = 0;
        if unsafe { AXUIElementGetPid(self.0, &mut pid) } != 0 {
            return None;
        }
        let mut parts = Vec::new();
        for cell in self.children(4) {
            if !cell.belongs(pid) {
                continue;
            }
            for node in std::iter::once(&cell).chain(cell.children(3).iter()) {
                if node.belongs(pid)
                    && node.text("AXRole").as_deref() == Some("AXStaticText")
                    && let Some(text) = node.text("AXValue")
                {
                    parts.push(text);
                }
            }
        }
        (!parts.is_empty()).then(|| parts.join(" "))
    }

    // Fetch the next parent only after the caller has checked this one.
    fn ancestors(&self, limit: usize) -> impl Iterator<Item = Owned> + '_ {
        let mut current = None;
        (0..limit).map_while(move |_| {
            let parent = current.as_ref().unwrap_or(self).attr("AXParent")?;
            current = Owned::new(unsafe { CFRetain(parent.0) });
            Some(parent)
        })
    }

    fn describe(&self, id: String) -> Option<Element> {
        self.describe_for_read(id, None, None, false, false, &mut ObservationLoss::default(), None)
    }

    fn describe_control(&self, expected: &Element, mode: Mode, loss: &mut ObservationLoss) -> Option<Element> {
        self.describe_for_read(expected.id.clone(), None, None, false, mode == Mode::Background, loss, None)
            .or_else(|| (mode == Mode::Drive).then(|| self.describe_item(expected.id.clone(), loss)).flatten())
    }

    fn describe_for_read(
        &self,
        id: String,
        lines: Option<&mut Vec<String>>,
        choices: Option<&mut Vec<ReadChoice>>,
        multi: bool,
        background: bool,
        loss: &mut ObservationLoss,
        dialog: Option<&mut bool>,
    ) -> Option<Element> {
        let attr = |key: &str, loss: &mut ObservationLoss, required: bool| {
            self.attr_status(key).inspect_err(|&code| {
                if !matches!(code, -25205 | -25212) {
                    loss.failed_attribute(required);
                }
            })
        };
        let text = |key: &str, loss: &mut ObservationLoss, required: bool| {
            let value = attr(key, loss, required).ok()?;
            let s = value.as_text();
            if s.as_ref().is_none_or(|s| !value.same(&Self::string(s))) {
                loss.failed_attribute(required);
            }
            s
        };
        let Some(role) = text("AXRole", loss, true) else {
            loss.failed_attribute(true);
            return None;
        };
        if let Some(dialog) = dialog {
            *dialog |= matches!(role.as_str(), "AXAlert" | "AXDialog" | "AXSystemDialog");
        }
        // Never include editable AXValue in an observation. Secure fields have AXTextField role and
        // AXSecureTextField subrole. Fail closed on a failed subrole query.
        let mut sub = ptr::null();
        let code =
            unsafe { AXUIElementCopyAttributeValue(self.0, Self::string("AXSubrole").0, &mut sub) };
        if code == 0 {
            let Some(sub) = Self::new(sub) else {
                loss.failed_attribute(role == "AXStaticText");
                return None;
            };
            if unsafe { CFGetTypeID(sub.0) != CFStringGetTypeID() } {
                loss.failed_attribute(role == "AXStaticText");
                return None;
            }
            if unsafe { CFEqual(sub.0, Self::string("AXSecureTextField").0) != 0 } {
                return None;
            }
        } else if !matches!(code, -25205 | -25212) {
            loss.failed_attribute(role == "AXStaticText");
            return None;
        } // unsupported / no value
        if role.contains("Secure") {
            return None;
        }
        if role.len() > 48 {
            loss.failed_attribute(true);
            return None;
        }
        if role == "AXStaticText" {
            if let Some(lines) = lines {
                let mut line = text("AXValue", loss, true).or_else(|| text("AXTitle", loss, true));
                if multi && line.as_ref().is_none_or(|s| s.trim().is_empty()) {
                    line = text("AXDescription", loss, true).or(line);
                }
                loss.static_line(lines, line);
            }
            return None;
        }
        let selectable =
            background && matches!(role.as_str(), "AXRow" | "AXTab") && self.writable("AXSelected");
        let press = selectable
            || self.pressable()
            || (background && role == "AXPopUpButton" && self.supports("AXShowMenu"));
        let selected = control_selection(&role, |key| attr(key, loss, false).ok());
        // SwiftUI can expose a labelled choice with no AXPress, focus or
        // frame. Keep it out of the numbered action targets.
        if let Some(choices) = choices
            && matches!(role.as_str(), "AXRadioButton" | "AXCheckBox")
            && choices.len() < 32
        {
            let label = ["AXTitle", "AXLabel", "AXDescription"]
                .into_iter()
                .find_map(|key| self.text(key).filter(|v| !v.trim().is_empty()))
                .or_else(|| self.row_label())
                .unwrap_or_default();
            if label.len() <= 512 && !label.contains("{{") && !label.chars().any(char::is_control) {
                choices.push(ReadChoice {
                    role: role.clone(),
                    label,
                    selected,
                });
            }
        }
        let focus = self.writable("AXFocused");
        let set = matches!(role.as_str(), "AXTextField" | "AXTextArea")
            && (self.writable("AXValue")
                || (background
                    && self.writable("AXSelectedTextRange")
                    && self.writable("AXSelectedText")));
        if !press && !focus && !set && role != "AXScrollArea" {
            return None;
        }
        let mut text = |key: &str| text(key, loss, false);
        let label = text("AXTitle")
            .filter(|s| !s.is_empty())
            // NSTextView's description can mirror the document contents.
            // Keep WebKit's accessible name for labelled single-line fields.
            .or_else(|| {
                text(if role == "AXTextArea" && set {
                    "AXLabel"
                } else {
                    "AXDescription"
                })
                .filter(|s| !s.is_empty())
            })
            .or_else(|| text("AXPlaceholderValue"))
            .or_else(|| (role == "AXPopUpButton").then(|| text("AXValue")).flatten())
            .or_else(|| (role == "AXRow").then(|| self.row_label()).flatten())
            // Finder's list view names a file only by its name on disk. This
            // is not the editable AXValue.
            .or_else(|| (role == "AXTextField").then(|| text("AXFilename")).flatten())
            .unwrap_or_default();
        let label = loss.label(label);
        let mut flag = |key: &str| {
            attr(key, loss, false).map(|v| unsafe { CFEqual(v.0, kCFBooleanTrue) != 0 })
        };
        let enabled = enabled(flag("AXEnabled"), &role, selectable, background, set);
        Some(Element {
            id,
            role,
            label,
            enabled,
            focused: flag("AXFocused").unwrap_or(false),
            selected,
            rect: self.rect()?,
            press,
            focus,
            set,
        })
    }
}

#[derive(PartialEq)]
struct FieldId {
    label: String,
    subrole: String,
    dom_id: String,
}

impl FieldId {
    fn difference(&self, now: &Self) -> Option<&'static str> {
        if self.subrole != now.subrole {
            Some("subrole")
        } else if self.dom_id != now.dom_id {
            Some("dom_id")
        } else if self.label != now.label {
            Some("label")
        } else {
            None
        }
    }

    fn read(
        text: impl Fn(&str) -> Option<String>,
        advertised: impl Fn(&str) -> Option<bool>,
    ) -> std::result::Result<Self, &'static str> {
        // A missing optional name is not a failed read of an advertised
        // attribute. Never substitute for subrole (secure-field boundary).
        let optional = |key: &str| text(key).or_else(|| (!advertised(key)?).then(String::new));
        Ok(Self {
            // AXDescription can change or become unreadable after a write.
            // Only stable names belong in the retained field metadata.
            label: match optional("AXTitle").ok_or("AXTitle")? {
                title if !title.is_empty() => title,
                _ => optional("AXPlaceholderValue").ok_or("AXPlaceholderValue")?,
            },
            subrole: text("AXSubrole").ok_or("AXSubrole")?,
            dom_id: optional("AXDOMIdentifier").ok_or("AXDOMIdentifier")?,
        })
    }
}

impl Owned {
    fn attribute_names(&self) -> Option<Owned> {
        let mut names = ptr::null();
        unsafe {
            if AXUIElementCopyAttributeNames(self.0, &mut names) != 0 {
                return None;
            }
            let names = Owned::new(names)?;
            if CFGetTypeID(names.0) != CFArrayGetTypeID()
                || !(1..=256).contains(&CFArrayGetCount(names.0))
                || !(0..CFArrayGetCount(names.0))
                    .all(|i| CFGetTypeID(CFArrayGetValueAtIndex(names.0, i)) == CFStringGetTypeID())
            {
                return None;
            }
            Some(names)
        }
    }

    fn lists_name(&self, key: &str) -> bool {
        let name = Self::string(key);
        unsafe {
            (0..CFArrayGetCount(self.0))
                .any(|i| CFEqual(CFArrayGetValueAtIndex(self.0, i), name.0) != 0)
        }
    }

    fn field_id(&self, role: &str) -> std::result::Result<FieldId, &'static str> {
        let names = std::cell::OnceCell::new();
        FieldId::read(
            |key| self.optional_text(key),
            |key| {
                if role != "AXTextArea" {
                    return None;
                }
                let names = names
                    .get_or_init(|| {
                        if !matches!(self.attr_status("AXEnabled"), Err(-25205))
                            || !self.writable("AXValue")
                        {
                            return None;
                        }
                        self.attribute_names()
                    })
                    .as_ref()?;
                Some(names.lists_name(key))
            },
        )
    }
}

fn sheet_press_allowed(
    mode: Mode,
    cmd: &Command,
    target: &Element,
    screen: &super::gate::Screen,
) -> bool {
    if mode != Mode::Background
        || !matches!(cmd, Command::Press(_))
        || screen.modal_role.as_deref() != Some("AXSheet")
        || screen.destructive
        || !target.enabled
        || !target.press
    {
        return false;
    }
    match target.role.as_str() {
        "AXRadioButton" | "AXCheckBox" | "AXPopUpButton" => !screen.default_button,
        "AXButton" if !screen.incomplete && !target.label.trim().is_empty() => {
            if !screen.modal_commit(target) {
                return !screen.risky_label(target);
            }
            if screen.protected_panel(target) {
                return false;
            }
            // A titled sheet can identify a generic confirmation. An untitled
            // export panel can instead name the operation on the button itself.
            let name = spoken::normalized(&target.label);
            let name = name.trim_end_matches(['.', '…', '!']).trim();
            let mut context = std::iter::once(&screen.modal_title)
                .chain(&screen.modal_static_text)
                .map(|s| spoken::normalized(s));
            let export = context.clone().any(|s| {
                s.contains("export") || s.contains("書き出") || s.contains("エクスポート")
            });
            let settings = context
                .any(|s| s.contains("settings") || s.contains("preferences") || s.contains("設定"));
            match name {
                "export" | "confirm export" | "書き出す" | "書き出しを確定" | "エクスポート" => {
                    export || screen.modal_title.trim().is_empty()
                }
                "ok" | "confirm" | "save" | "確認" | "確定" | "保存" => export || settings,
                "yes" | "はい" | "done" | "完了" => export,
                "apply" | "適用" => settings,
                "save settings" | "設定を保存" => {
                    settings || screen.modal_title.trim().is_empty()
                }
                _ => false,
            }
        }
        _ => false,
    }
}

#[test]
fn gate_policy_sheet_choices_and_local_commits() {
    let mut screen = super::gate::Screen {
        modal_role: Some("AXSheet".into()),
        ..Default::default()
    };
    let mut target = Element {
        id: "#2".into(),
        role: "AXRadioButton".into(),
        label: "JSON".into(),
        enabled: true,
        press: true,
        focused: false,
        selected: Some(false),
        rect: [0., 0., 20., 20.],
        focus: false,
        set: false,
    };
    let press = Command::Press(2);
    for role in ["AXRadioButton", "AXCheckBox", "AXPopUpButton"] {
        target.role = role.into();
        assert!(sheet_press_allowed(
            Mode::Background,
            &press,
            &target,
            &screen
        ));
        assert_eq!(screen.guard("Fixture", &target, &press), None);
        assert!(!sheet_press_allowed(Mode::Drive, &press, &target, &screen));
    }
    assert!(!sheet_press_allowed(
        Mode::Background,
        &Command::Key("return".into()),
        &target,
        &screen
    ));
    target.role = "AXButton".into();
    for name in [
        "Confirm",
        "OK",
        "Save",
        "保存",
        "Confirm Delete",
        "Replace",
        "Pay",
    ] {
        target.label = name.into();
        assert!(
            !sheet_press_allowed(Mode::Background, &press, &target, &screen),
            "{name}"
        );
    }
    target.label = "Next".into();
    screen.default_button = true;
    assert!(!sheet_press_allowed(
        Mode::Background,
        &press,
        &target,
        &screen
    ));
    for (title, button) in [
        ("", "Confirm Export"),
        ("", "Export"),
        ("", "書き出す"),
        ("Export Report", "Confirm"),
        ("書き出し", "保存"),
        ("Export", "OK"),
        ("Settings", "OK"),
        ("", "Save Settings"),
        ("Preferences", "Apply"),
        ("設定", "適用"),
    ] {
        target.label = button.into();
        screen.modal_title = title.into();
        for default in [false, true] {
            screen.default_button = default;
            assert!(
                sheet_press_allowed(Mode::Background, &press, &target, &screen),
                "{title} {button}"
            );
            assert_eq!(screen.guard("Fixture", &target, &press), None);
        }
    }
}

#[test]
fn gate_policy_export_cannot_override_protected_sheet_evidence() {
    let target = Element {
        id: "#1".into(),
        role: "AXButton".into(),
        label: "Confirm Export".into(),
        enabled: true,
        press: true,
        focused: false,
        selected: None,
        rect: [0.; 4],
        focus: false,
        set: false,
    };
    for warning in [
        "Replace file?",
        "File already exists",
        "Overwrite",
        "Delete",
        "上書き",
        "置き換え",
        "Print",
        "Share",
        "Send",
        "Pay",
        "Save As",
        "New File",
    ] {
        for source in ["title", "text", "sibling", "description"] {
            let mut screen = super::gate::Screen {
                modal_role: Some("AXSheet".into()),
                modal_title: "Export".into(),
                default_button: true,
                ..Default::default()
            };
            match source {
                "title" => screen.modal_title = warning.into(),
                "text" => screen.modal_static_text.push(warning.into()),
                "sibling" => screen.sibling_buttons.push(warning.into()),
                _ => screen.description = warning.into(),
            }
            assert!(
                !sheet_press_allowed(Mode::Background, &Command::Press(1), &target, &screen),
                "{source} {warning}"
            );
        }
    }
    let mut screen = super::gate::Screen {
        modal_role: Some("AXSheet".into()),
        modal_title: "Export".into(),
        incomplete: true,
        ..Default::default()
    };
    assert!(!sheet_press_allowed(
        Mode::Background,
        &Command::Press(1),
        &target,
        &screen
    ));
    screen.incomplete = false;
    screen.destructive = true;
    assert_eq!(
        screen.guard("Fixture", &target, &Command::Press(1)),
        Some(("structure", "destructive_action"))
    );
    assert!(!sheet_press_allowed(
        Mode::Background,
        &Command::Press(1),
        &target,
        &screen
    ));
}

pub(super) struct PinnedApp {
    name: CString,
    target: Target,
    birth: (u64, u64),
    app: Owned,
    window: Option<Owned>,
    observed_sheet: Option<Owned>,
    elements: Vec<Owned>,
    // Keep field metadata local, indexed alongside the observed AX handles.
    field_ids: Vec<std::result::Result<FieldId, &'static str>>,
    // Current numbers of the original editable handles in a pending web form.
    // A lost identity cannot rejoin by reusing its number or accessible name.
    web_fields: Vec<(usize, String)>,
    generation: u64,
    lines: Vec<String>,
    read_choices: Option<Vec<ReadChoice>>,
    complete: bool,
    loss: ObservationLoss,
    settings_read: bool,
    observed_document: Option<String>,
}

pub(super) struct Mac {
    apps: Vec<PinnedApp>,
    active: usize,
    tap: Option<escape::Tap>,
    input: drive::InputMode,
    overlay: Option<overlay::Overlay>,
    overlay_lost: Option<&'static str>,
    live_markers: Option<super::live::Markers>,
    restricted: bool,
    chat_planner: bool,
    joint_handles: [Vec<(Owned,u64)>;4],
    joint_serial: u64,
    unattended_background: bool,
    prepared: Option<Owned>,
    item_drag: Option<item_drag::ItemDrag>,
    rename: Option<rename::Rename>,
    prepared_screen: Option<super::gate::Screen>,
    // Original and current AX numbers of a multi-app web field.
    web_set: Option<(usize, usize)>,
    interactive: bool,
}

// All existing AX operations address just the active slot. The input tap,
// overlay, and pending action belong to the run and cannot be stashed in a slot.
impl std::ops::Deref for Mac {
    type Target = PinnedApp;
    fn deref(&self) -> &PinnedApp {
        &self.apps[self.active]
    }
}
impl std::ops::DerefMut for Mac {
    fn deref_mut(&mut self) -> &mut PinnedApp {
        &mut self.apps[self.active]
    }
}

impl PinnedApp {
    fn open(requested: &str, job: &Job, config: &crate::config::Config) -> Result<Self> {
        let name = CString::new(requested)?;
        let settings_read =
            settings_name(requested) && job.can_observe_app(config, &job.goal, requested);
        let target = Target::find(&name, settings_read)?;
        if ![&target.bundle, &target.name]
            .iter()
            .any(|field| (unsafe { CStr::from_ptr(field.as_ptr()) }) == name.as_c_str())
        {
            bail!("app_not_bound")
        }
        let pid = target.pid;
        let own = ancestry(std::process::id() as i32)?;
        let other = ancestry(pid)?;
        // Also block siblings launched by the TUI that owns our turn worker.
        let tui = own.get(1).copied().filter(|&parent| {
            process(parent).is_ok_and(|p| p.pbi_name.map(|c| c as u8).starts_with(b"hrns"))
        });
        if own.contains(&pid) || other.contains(&own[0]) || tui.is_some_and(|p| other.contains(&p))
        {
            bail!("target_denied")
        }
        let p = process(pid)?;
        if p.pbi_uid != unsafe { libc::geteuid() } {
            bail!("target_denied")
        }
        let app = Owned::new(unsafe { AXUIElementCreateApplication(pid) })
            .context("AX application unavailable")?;
        if unsafe { AXUIElementSetMessagingTimeout(app.0, 0.3) } != 0 {
            bail!("AX timeout unavailable")
        }
        Ok(Self {
            name,
            target,
            birth: (p.pbi_start_tvsec, p.pbi_start_tvusec),
            app,
            window: None,
            observed_sheet: None,
            elements: vec![],
            field_ids: vec![],
            web_fields: vec![],
            generation: 0,
            lines: vec![],
            read_choices: job.answer_only(config, &job.goal).then(Vec::new),
            complete: false,
            loss: ObservationLoss::default(),
            settings_read,
            observed_document: None,
        })
    }

    fn check_background_pin(&self) -> Result<()> {
        if self.app.attr("AXFrontmost").and_then(|v| v.binary_flag()) != Some(false) {
            bail!("unsupported_in_background")
        }
        Ok(())
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub(super) enum Launch {
    Web,
    Probe,
    Headless,
    Tui,
}

impl Mac {
    pub fn open(
        job: &Job,
        config: &crate::config::Config,
        provider: &str,
        launch: Launch,
    ) -> Result<Self> {
        if job.mode == Mode::Drive && !config.desktop_allow_drive {
            bail!("drive_disabled")
        }
        if (launch == Launch::Web || matches!(job.mode, Mode::Drive | Mode::Guide)) && locked() {
            bail!("screen_locked")
        }
        config.narrow_desktop_apps(&job.apps)?;
        permissions::check(launch)?;
        if launch == Launch::Web && !escape::Tap::has_access() {
            bail!("{}", permissions::input_message())
        }
        let interactive = launch == Launch::Tui;
        let mut apps = Vec::<PinnedApp>::new();
        for requested in &job.apps {
            let mut slot = PinnedApp::open(requested, job, config)?;
            if apps.iter().any(|other| other.target.pid == slot.target.pid) {
                bail!("duplicate_target_app")
            }
            if job.multi() {
                slot.window = Some(slot.pinned_window(job.mode).map_err(|_| err!("target_changed"))?);
                slot.check_background_pin()?;
            }
            apps.push(slot);
        }
        let input = drive::InputMode::open(job.mode)?;
        let tap = escape::Tap::start(input.drive().map(|d| d.keys.nonce));
        if (launch == Launch::Web || matches!(job.mode, Mode::Background | Mode::Drive)) && tap.is_none() {
            if !escape::Tap::has_access() {
                bail!("Input Monitoring permission required")
            }
            bail!("Esc-Esc listener unavailable")
        }
        let overlay = if job.mode != Mode::DryRun {
            Some(
                overlay::Overlay::start(
                    job.mode,
                    &job.apps[0],
                    &overlay::decision_label(config, provider),
                    &config.model,
                    &apps[0].target,
                )
                .map_err(|err| match err.to_string().as_str() {
                    "overlay_ready_timeout"
                    | "overlay_disconnected"
                    | "overlay_draw_unconfirmed" => err,
                    _ => err!("overlay_unavailable"),
                })?,
            )
        } else {
            None
        };
        Ok(Self {
            apps,
            active: 0,
            input,
            tap,
            overlay,
            overlay_lost: None,
            live_markers: None,
            restricted: config.desktop_ax_targets.is_some(),
            chat_planner: config.desktop_decider() == "chat" || config.joint_planner() && job.mode == Mode::Background,
            joint_handles: Default::default(),
            joint_serial: 0,
            unattended_background: config.desktop_unattended && job.mode == Mode::Background,
            prepared: None,
            item_drag: None,
            rename: None,
            prepared_screen: None,
            web_set: None,
            interactive,
        })
    }

    fn validate_approval(
        &self,
        element: &Owned,
        cmd: &Command,
        expected: &Element,
        binding: [u8; 32],
    ) -> Result<()> {
        if locked() {
            bail!("screen_locked")
        }
        let jpeg = self.target.capture().ok().context("target_changed")?;
        if binding != cmd.approval(expected, &jpeg) {
            bail!("target_changed")
        }
        self.recheck_dispatch(element, cmd, expected)
    }

    fn recheck_dispatch(&self, element: &Owned, cmd: &Command, expected: &Element) -> Result<()> {
        self.recheck(element, cmd, expected).map_err(|e| {
            if e.is::<TargetChanged>()
                || matches!(
                    e.to_string().as_str(),
                    "unsupported_covered_window" | "unsupported_pointer_target"
                )
            {
                e
            } else {
                err!("target_changed")
            }
        })
    }

    fn drive_target(&self, cmd: &Command, expected: Option<&Element>) -> Result<Owned> {
        let window = self.window()?;
        let drive = self.input.drive().context("drive_disabled")?;
        let hit = |point| drive.check_point(self, point, None);
        if !self.app.flag("AXFrontmost") {
            if let Command::Drag(p, _) | Command::Click(p) | Command::Scroll(p, ..) = cmd {
                hit(p.map(f64::from))?;
            }
            bail!("target_changed")
        }
        let target = match cmd {
            Command::Press(_)
            | Command::Focus(_)
            | Command::Set(..)
            | Command::Click(_)
            | Command::Drag(..)
            | Command::Scroll(..) => {
                let p = match cmd {
                    Command::Click(p) | Command::Drag(p, _) | Command::Scroll(p, ..) => *p,
                    _ => cmd.point(expected.context("invalid_target")?),
                };
                if !contains(window.rect().context("target_changed")?, p) {
                    bail!("invalid_target")
                }
                let target = hit(p.map(f64::from))?;
                if let Command::Drag(start, end) = cmd {
                    if !contains(window.rect().context("target_changed")?, *end) {
                        bail!("invalid_target")
                    }
                    // Reject an intervening control even when both ends hit the canvas.
                    let samples = drive::drag_samples(*start, *end);
                    for &(_, point) in &samples[1..samples.len() - 1] {
                        if !hit(point)?.same(&target) {
                            bail!("target_changed")
                        }
                    }
                    if !self.app.flag("AXFrontmost") || !self.window()?.same(&window) {
                        bail!("target_changed")
                    }
                }
                return Ok(target);
            }
            Command::Type(_) | Command::Key(_) => self
                .app
                .attr("AXFocusedUIElement")
                .context("invalid_target")?,
            _ => bail!("invalid_target"),
        };
        if !target.belongs(self.target.pid)
            || !target
                .attr("AXWindow")
                .is_some_and(|w| unsafe { CFEqual(w.0, window.0) != 0 })
        {
            bail!("target_changed")
        }
        Ok(target)
    }

    fn sheet(&self, w: &Owned) -> bool {
        !matches!(self.attached_sheet(w), Ok(None))
    }

    fn attached_sheet(&self, w: &Owned) -> Result<Option<Owned>> {
        let is_sheet = |e: &Owned| {
            e.belongs(self.target.pid) && e.text("AXRole").as_deref() == Some("AXSheet")
        };
        if let Some(sheets) = w.attr("AXSheets") {
            unsafe {
                if CFGetTypeID(sheets.0) != CFArrayGetTypeID() {
                    return Err(Box::new(TargetChanged("sheet")));
                }
                match CFArrayGetCount(sheets.0) {
                    0 => {}
                    1 => {
                        let child = Owned::new(CFRetain(CFArrayGetValueAtIndex(sheets.0, 0)));
                        return child
                            .filter(is_sheet)
                            .map(Some)
                            .ok_or_else(|| err!("target_changed"));
                    }
                    _ => return Err(Box::new(TargetChanged("sheet"))),
                }
            }
        }
        Ok(w.children(16).into_iter().find(is_sheet))
    }

    fn check_control(
        &self,
        cmd: &Command,
        expected: &Element,
        handle: &Owned,
        owned: bool,
    ) -> Result<()> {
        if !owned {
            return Err(Box::new(TargetChanged("pid_or_window")));
        }
        let mut loss = ObservationLoss::default();
        let current = handle.describe_control(expected, self.input.mode(), &mut loss);
        let Command::Set(n, _) = cmd else {
            return unchanged(expected, current.as_ref(), owned)
                .then_some(())
                .context("target_changed");
        };
        let i = n.checked_sub(1).ok_or(TargetChanged("index"))?;
        if !self.elements.get(i).is_some_and(|e| e.same(handle)) {
            return Err(Box::new(TargetChanged("handle")));
        }
        if let Some(field) = background::target_difference(expected, current.as_ref(), owned) {
            return Err(Box::new(TargetChanged(field)));
        }
        let original = self
            .field_ids
            .get(i)
            .ok_or(TargetChanged("index"))?
            .as_ref()
            .map_err(|&field| TargetChanged(field))?;
        let now = handle.field_id(&expected.role).map_err(TargetChanged)?;
        if let Some(field) = original.difference(&now) {
            return Err(Box::new(TargetChanged(field)));
        }
        // An unlabelled document grant cannot bind a web or range-only edit.
        if self.restricted && expected.role == "AXTextArea" && expected.label.is_empty() {
            if !handle.writable("AXValue") {
                return Err(Box::new(TargetChanged("value_writable")));
            }
            let w = self.window.as_ref().ok_or(TargetChanged("window"))?;
            match handle.native_path(w, self.target.pid) {
                Ok(true) => {}
                Ok(false) => return Err(Box::new(TargetChanged("document_ancestor"))),
                Err(_) => return Err(Box::new(TargetChanged("ancestor_unavailable"))),
            }
        }
        Ok(())
    }

    fn recheck(&self, element: &Owned, cmd: &Command, expected: &Element) -> Result<()> {
        if let Some(sheet) = &self.observed_sheet {
            let (parent, current) = self.observation_window()?;
            if self.input.mode() != Mode::Background
                || !matches!(cmd, Command::Press(_))
                || !current.is_some_and(|s| s.same(sheet))
                || self.sheet(sheet)
                || !element.native_path(sheet, self.target.pid).unwrap_or(false)
            {
                return Err(Box::new(TargetChanged("sheet")));
            }
            // AppKit may report the parent or the sheet as AXWindow.
            // Neither alone proves the control belongs to this sheet.
            let window = if self.in_window(element, sheet) {
                sheet
            } else {
                &parent
            };
            return self.check_background(window, element, cmd, expected);
        }
        if let (Some(drag), Command::Drag(start, end)) = (&self.item_drag, cmd) {
            drag.recheck(self, element, expected, *start)?;
            return drag.recheck_destination(self, *end);
        }
        if matches!(cmd, Command::Rename(..)) {
            return self.rename.as_ref().context("target_changed")?.recheck(self, element, expected);
        }
        let w = self.window()?;
        // A sheet may obscure a retained button without changing its handle
        // or the single-window capture (child windows are excluded).
        if self.sheet(&w) {
            return Err(Box::new(TargetChanged("sheet")));
        }
        if self.input.mode() == Mode::Background {
            return self.check_background(&w, element, cmd, expected);
        }
        let same = if self.input.drive().is_some() {
            // drive_target checks the pinned AX window for the hit or focused key target.
            self.drive_target(cmd, Some(expected))?.same(element)
        } else {
            self.in_window(element, &w)
        };
        self.check_control(cmd, expected, element, same)
    }
}
impl PinnedApp {
    fn pinned_target(&self, window: u32) -> Result<Target> {
        let t = Target::find_window(&self.name, self.settings_read, window)?;
        let p = process(t.pid)?;
        if t.pid != self.target.pid
            || t.window != self.target.window
            || self.birth != (p.pbi_start_tvsec, p.pbi_start_tvusec)
            || t.bundle != self.target.bundle
            || t.executable != self.target.executable
        {
            return Err(Box::new(TargetChanged("process_or_window")));
        }
        Ok(t)
    }

    fn pinned_window(&self, mode: Mode) -> Result<Owned> {
        let t = self.pinned_target(0)?;
        let w = self
            .app
            .attr("AXFocusedWindow")
            .or_else(|| self.app.attr("AXMainWindow"))
            .or_else(|| {
                // A window that has never been key can have neither attribute.
                // Accept only one matching window of the already pinned process.
                if mode == Mode::Drive {
                    return None;
                }
                let windows = self.app.attr("AXWindows")?;
                unsafe {
                    if CFGetTypeID(windows.0) != CFArrayGetTypeID()
                        || CFArrayGetCount(windows.0) != 1
                    {
                        return None;
                    }
                    Owned::new(CFRetain(CFArrayGetValueAtIndex(windows.0, 0)))
                }
            })
            .ok_or(TargetChanged("window_unavailable"))?;
        if !w.belongs(t.pid)
            || !w
                .rect()
                .is_some_and(|rect| rect.iter().zip(t.bounds).all(|(a, b)| (a - b).abs() <= 1.0))
            || self
                .window
                .as_ref()
                .is_some_and(|prior| unsafe { CFEqual(prior.0, w.0) == 0 })
        {
            return Err(Box::new(TargetChanged("window_identity")));
        }
        Ok(w)
    }
}
impl Mac {
    fn window(&self) -> Result<Owned> {
        self.pinned_window(self.input.mode())
    }

    // AppKit can make a sheet the first CG window and AXFocusedWindow.
    // Follow only a direct attachment of the retained parent, never a
    // replacement window. Sheet presses must revalidate this attachment.
    fn observation_window(&self) -> Result<(Owned, Option<Owned>)> {
        let Some(parent) = &self.window else {
            let w = self.window()?;
            let sheet = self.attached_sheet(&w)?;
            return Ok((w, sheet));
        };
        if !parent.belongs(self.target.pid) {
            return Err(Box::new(TargetChanged("window_identity")));
        }
        let sheet = self.attached_sheet(parent)?;
        if sheet.is_none() && !self.rename.as_ref().is_some_and(|rename| {
            rename.unexpected_window(self) == Some(true)
        }) {
            return Ok((self.window()?, None));
        }
        // Keep observing the pinned parent if a rename brings up a separate
        // dialog. The after-check will stop without interacting with it.
        let t = self.pinned_target(self.target.window)?;
        if !parent
            .rect()
            .is_some_and(|rect| rect.iter().zip(t.bounds).all(|(a, b)| (a - b).abs() <= 1.0))
        {
            return Err(Box::new(TargetChanged("window_identity")));
        }
        let w = Owned::new(unsafe { CFRetain(parent.0) }).unwrap();
        Ok((w, sheet))
    }
}

impl Mac {
    fn decorative(
        &mut self,
        active: &dyn Fn() -> bool,
        draw: impl FnOnce(&mut Self) -> Result<()>,
    ) -> Result<()> {
        if self.input.mode() != Mode::Background {
            return draw(self);
        }
        if !active() || self.cancelled() {
            bail!("cancelled")
        }
        let Some(overlay) = &self.overlay else {
            return Ok(());
        };
        let result = if overlay.alive() {
            draw(self)
        } else {
            Err(err!("overlay_disconnected"))
        };
        if let Err(error) = result {
            let word = match error.to_string().as_str() {
                "overlay_draw_timeout" => "overlay_draw_timeout",
                "overlay_ready_timeout" => "overlay_ready_timeout",
                "overlay_unavailable" => "overlay_unavailable",
                "overlay_disconnected" => "overlay_disconnected",
                "overlay_draw_unconfirmed" => "overlay_draw_unconfirmed",
                _ => return Err(error),
            };
            // A late acknowledgement could be mistaken for the next command's reply.
            self.overlay = None;
            self.overlay_lost = Some(word);
        }
        if !active() || self.cancelled() {
            bail!("cancelled")
        }
        Ok(())
    }

    fn draw_feedback(&mut self, msg: serde_json::Value) -> Result<()> {
        self.decorative(&|| true, |mac| {
            let tap = &mac.tap;
            let overlay = mac.overlay.as_mut().context("overlay_unavailable")?;
            if mac.input.mode() == Mode::Background {
                overlay.draw_live(msg, &|| !tap.as_ref().is_some_and(escape::Tap::cancelled))
            } else {
                overlay.draw(msg)
            }
        })
    }

    fn draw_glide(
        &mut self,
        cmd: &Command,
        target: &Element,
        approval: Option<[u8; 32]>,
        speed: PointerSpeed,
        active: &dyn Fn() -> bool,
    ) -> Result<()> {
        let handle = self.prepared.as_ref().context("target_changed")?;
        if self.input.drive().is_some() {
            self.recheck(handle, cmd, target)?;
            if let Some(binding) = approval {
                self.validate_approval(handle, cmd, target, binding)?;
            }
        }
        let tap = self.tap.as_ref().context("cancelled")?;
        let live = || !tap.cancelled() && active() && (self.input.drive().is_none() || !locked());
        let overlay = self.overlay.as_mut().context("overlay_unavailable")?;
        let to = cmd.point(target).map(f64::from);
        let motion = self.input.drive().filter(|_| drive::moves_pointer(cmd));
        let from = match (motion, overlay.cursor) {
            (None, Some(last)) => last,
            (None, None) if self.input.drive().is_some() => to,
            (None, None) if locked() => {
                let [x, y, w, h] = self.apps[self.active].target.bounds;
                [x + w / 2., y + h / 2.]
            }
            _ => drive::Drive::current()?,
        };
        animate(speed.duration(from, to), &live, |t| {
            let point = pointer::interpolate(from, to, t);
            if let Some(drive) = motion {
                let moved = drive.move_to(&self.apps[self.active], point, &|| {
                    live() && overlay.alive()
                });
                if !drive::glide_step(moved, t >= 1.)? {
                    // Report the refusal of the target, not of the way there.
                    drive.take_pointer_hit();
                }
            }
            if !live() {
                bail!("cancelled")
            }
            if self.input.mode() == Mode::Background {
                overlay.move_to_live(point, 0., t >= 1., &live)
            } else {
                overlay.move_to(point, 0., t >= 1.)
            }
        })
    }

    // Cancellation dismisses the overlay without waiting for a fade receipt.
    pub(super) fn dismiss(&mut self) {
        self.overlay.take();
    }
}

impl Drop for Mac {
    fn drop(&mut self) {
        if !self.cancelled()
            && let Some(overlay) = &mut self.overlay
        {
            overlay.fade();
        }
    }
}

// AppKit acknowledges every frame. Sample by elapsed time rather than
// accumulating IPC and WindowServer latency into the configured duration.
fn animate(
    duration: Duration,
    live: &dyn Fn() -> bool,
    mut frame: impl FnMut(f64) -> Result<()>,
) -> Result<()> {
    let start = Instant::now();
    loop {
        if !live() {
            bail!("cancelled")
        }
        let elapsed = start.elapsed();
        let t = if elapsed >= duration {
            1.
        } else {
            elapsed.as_secs_f64() / duration.as_secs_f64()
        };
        frame(t)?;
        if t >= 1. {
            return Ok(());
        }
        let next = (elapsed + Duration::from_millis(16)).min(duration);
        std::thread::sleep(next.saturating_sub(start.elapsed()));
    }
}

impl Backend for Mac {
    fn start_live(
        &mut self,
        root: &std::path::Path,
        id: &str,
        screen: bool,
    ) -> Option<super::live::Run> {
        if locked() {
            return None;
        }
        let stop = self.tap.as_ref()?.stop.clone();
        let markers = super::live::Markers::default();
        let pins = self.apps.iter().map(|app| LivePin::new(app, screen)).collect();
        let run = super::live::publish(root, id, pins, stop, markers.clone()).ok()?;
        if let Some(overlay) = &mut self.overlay {
            overlay.markers = Some(markers.clone());
        }
        self.live_markers = Some(markers);
        Some(run)
    }

    fn take_pointer_hit(&self) -> Option<serde_json::Value> {
        self.input.drive()?.take_pointer_hit()
    }

    fn verify_all_pins(&self) -> Result<()> {
        for slot in &self.apps {
            slot.pinned_window(self.input.mode()).map_err(|_| err!("target_changed"))?;
            slot.check_background_pin()?;
        }
        Ok(())
    }

    fn verify_image_window(&self, expected: [f64; 4]) -> Result<()> {
        if self.window()?.rect() != Some(expected) {
            return Err(Box::new(TargetChanged("image_window")));
        }
        Ok(())
    }

    fn switch_app(&mut self, index: usize) -> Result<()> {
        let slot = self.apps.get(index).context("app_not_bound")?;
        self.verify_all_pins()?;
        self.prepared = None;
        self.item_drag = None;
        self.rename = None;
        self.prepared_screen = None;
        self.web_set = None;
        if self.overlay.is_some() {
            self.draw_feedback(json!({"window":slot.target.bounds, "number":slot.target.window,
                "pid":slot.target.pid, "app":slot.name.to_str()?}))?;
        }
        if let Some(markers) = &self.live_markers {
            markers.select(index);
        }
        self.active = index;
        Ok(())
    }

    fn window_name(&self) -> String {
        self.window.as_ref().and_then(|w| w.text("AXTitle")).unwrap_or_default()
    }
    fn joint_ids(&mut self) -> Vec<u64> {
        let old = &mut self.joint_handles[self.active];
        let mut next = Vec::new();
        for e in &self.apps[self.active].elements {
            let id = old.iter().find(|(h,_)| h.same(e)).map(|(_,id)| *id).unwrap_or_else(|| {
                self.joint_serial += 1;
                self.joint_serial
            });
            next.push((Owned::new(unsafe { CFRetain(e.0) }).unwrap(),id));
        }
        *old = next;
        old.iter().map(|(_,id)| *id).collect()
    }
    fn candidate_screen(&self, i: usize, e: &Element) -> Result<super::gate::Screen> {
        self.screen_for(self.elements.get(i).context("invalid_target")?, e, self.browser())
    }

    fn read_value(&self, n: usize, view: &View) -> Result<String> {
        let i = n.checked_sub(1).context("invalid_target")?;
        let target = view.ax.get(i).context("invalid_target")?;
        let handle = self.elements.get(i).context("invalid_target")?;
        let check = || -> Result<()> {
            let window = self.window()?;
            if self.sheet(&window)
                || !self.in_window(handle, &window)
                || handle
                    .optional_text("AXRole")
                    .is_none_or(|v| v != target.role || v.contains("Secure"))
                || handle
                    .optional_text("AXSubrole")
                    .is_none_or(|v| v.contains("Secure"))
            {
                bail!("target_denied")
            }
            self.check_control(&Command::Read(n), target, handle, true)
        };
        check()?;
        let value = handle.attr("AXValue").context("invalid_target")?;
        let mut out = [0; 2049];
        unsafe {
            if CFGetTypeID(value.0) != CFStringGetTypeID() {
                bail!("invalid_target")
            }
            if CFStringGetCString(value.0, out.as_mut_ptr(), out.len() as isize, UTF8) == 0 {
                bail!("value_too_large")
            }
        }
        let text = unsafe { CStr::from_ptr(out.as_ptr()) }
            .to_str()
            .ok()
            .context("invalid_target")?;
        if !value.same(&Owned::string(text)) {
            bail!("protected_data")
        }
        check()?;
        Ok(text.to_owned())
    }

    fn takeover_kind(&self) -> Option<&'static str> {
        self.tap.as_ref()?.takeover_kind()
    }
    fn browser(&self) -> bool {
        let bundle = unsafe { CStr::from_ptr(self.target.bundle.as_ptr()) };
        bundle.to_str().is_ok_and(spoken::browser)
    }
    fn background_safari(&self) -> bool {
        self.input.mode() == Mode::Background
            && unsafe { CStr::from_ptr(self.target.bundle.as_ptr()) } == c"com.apple.Safari"
    }
    fn calculator(&self) -> bool {
        let bundle = unsafe { CStr::from_ptr(self.target.bundle.as_ptr()) };
        bundle == c"com.apple.calculator"
    }
    fn other_standard_window(&self) -> bool {
        // Only inspect role metadata when a second window appeared. Dialogs,
        // system dialogs and unknown subroles all need verification.
        let (Some(pinned), Some(windows)) = (&self.window, self.app.attr("AXWindows")) else {
            return false;
        };
        let other = unsafe {
            if CFGetTypeID(windows.0) != CFArrayGetTypeID() || CFArrayGetCount(windows.0) != 2 {
                return false;
            }
            let a = CFArrayGetValueAtIndex(windows.0, 0);
            let b = CFArrayGetValueAtIndex(windows.0, 1);
            match (CFEqual(a, pinned.0) != 0, CFEqual(b, pinned.0) != 0) {
                (true, false) => Owned::new(CFRetain(b)),
                (false, true) => Owned::new(CFRetain(a)),
                _ => None,
            }
        };
        other.is_some_and(|w| {
            w.belongs(self.target.pid)
                && w.text("AXRole").as_deref() == Some("AXWindow")
                && w.text("AXSubrole").as_deref() == Some("AXStandardWindow")
                && w.attr("AXModal")
                    .is_some_and(|v| unsafe { CFEqual(v.0, kCFBooleanFalse) != 0 })
        })
    }
    fn retained_set_number(&self, original: usize) -> Option<usize> {
        let (sent, current) = self.web_set?;
        (sent == original && self.check_background_pin().is_ok()).then_some(current)
    }
    fn value_matches(&self, cmd: &Command, target: &Element) -> bool {
        let Command::Set(n, text) = cmd else {
            return false;
        };
        let Some(handle) = self.elements.get(n - 1) else {
            return false;
        };
        if !self.web_fields.is_empty()
            && !self
                .web_fields
                .iter()
                .any(|(i, label)| i == n && label == &target.label)
        {
            return false;
        }
        // Compare only a nonsecure field written by this plan locally. No AXValue
        // string is exported to the model, observations, or evidence.
        self.window.as_ref().is_some_and(|w| {
            self.check_control(cmd, target, handle, self.in_window(handle, w))
                .is_ok()
        }) && handle.attr("AXValue").is_some_and(|v| unsafe {
            CFGetTypeID(v.0) == CFStringGetTypeID() && CFEqual(v.0, Owned::string(text).0) != 0
        })
    }
    fn static_text(&self) -> &[String] {
        &self.lines
    }
    fn read_choices(&self) -> &[ReadChoice] {
        self.read_choices.as_deref().unwrap_or_default()
    }
    fn complete_tree(&self) -> bool {
        self.complete
    }
    fn batch_controls(&self, view: &View) -> Vec<super::plan::ControlState> {
        use sha2::{Digest, Sha256};

        let mut parents: Vec<Owned> = Vec::new();
        view.ax.iter().zip(&self.elements).zip(&self.field_ids)
            .map(|((element, handle), field)| {
                let group = if matches!(element.role.as_str(), "AXRadioButton" | "AXTab") {
                    handle.attr("AXParent").filter(|node| node.belongs(self.target.pid)).map(|parent| {
                        if let Some(index) = parents.iter().position(|seen| seen.same(&parent)) {
                            index
                        } else {
                            parents.push(parent);
                            parents.len() - 1
                        }
                    })
                } else {
                    None
                };
                let value = if element.set && field.is_ok() {
                    match handle.attr_status("AXValue") {
                        Ok(value) => value.as_text()
                            .filter(|text| value.same(&Owned::string(text)))
                            .map(|text| Sha256::digest(text.as_bytes()).into()),
                        Err(-25212) => Some([0; 32]), // kAXErrorNoValue
                        _ => None,
                    }
                } else {
                    None
                };
                super::plan::ControlState { group, value }
            })
            .collect()
    }
    fn observation_loss(&self) -> ObservationLoss {
        self.loss
    }

    fn review_foreground(&self, frontmost: bool) -> Option<i32> {
        let pid = unsafe { desktop_frontmost_pid() };
        if pid <= 0
            || frontmost != (pid == self.target.pid)
            || self.app.attr("AXFrontmost")?.binary_flag()? != frontmost
            || (self.input.mode() == Mode::Drive && !frontmost)
        {
            return None;
        }
        if self.apps.len() > 1 {
            self.verify_all_pins().ok()?;
        } else {
            self.window().ok()?;
        }
        Some(pid)
    }

    fn preview(&mut self, cmd: &Command, target: Option<&Element>) -> Result<()> {
        if let Command::Say(text) = cmd {
            return self.draw_feedback(json!({"text":text}));
        }
        let target = target.context("invalid_target")?;
        let rect = match cmd {
            Command::Click([x, y]) | Command::Drag([x, y], _) | Command::Scroll([x, y], ..) => {
                [*x as f64 - 8., *y as f64 - 8., 16., 16.]
            }
            _ => target.rect,
        };
        let label = if target.label.is_empty() {
            &target.role
        } else {
            &target.label
        };
        let mut msg = json!({"rect":rect, "text":label, "typing":matches!(cmd,Command::Type(_) | Command::Set(..))});
        if let Command::Key(key) = cmd {
            msg["key"] = json!(key);
        } else if matches!(cmd, Command::Rename(..)) {
            msg["rename"] = json!(true);
        }
        self.draw_feedback(msg)?;
        if let Some(markers) = &self.live_markers {
            markers.preview(rect);
        }
        Ok(())
    }

    fn glide(
        &mut self,
        cmd: &Command,
        target: &Element,
        approval: Option<[u8; 32]>,
        speed: PointerSpeed,
        active: &dyn Fn() -> bool,
    ) -> Result<()> {
        self.decorative(active, |mac| mac.draw_glide(cmd, target, approval, speed, active))?;
        if self.overlay.is_none()
            && let Some(markers) = &self.live_markers
        {
            markers.cursor(cmd.point(target).map(f64::from), 0.);
        }
        Ok(())
    }

    fn ripple(&mut self, active: &dyn Fn() -> bool) -> Result<()> {
        self.decorative(active, |mac| {
            let tap = mac.tap.as_ref().context("cancelled")?;
            let overlay = mac.overlay.as_mut().context("overlay_unavailable")?;
            overlay.ripple(mac.interactive && mac.input.mode() == Mode::Background, &|| {
                !tap.cancelled() && active()
            })
        })
    }

    fn overlay_available(&self) -> bool {
        self.overlay.is_some()
    }

    fn take_overlay_loss(&mut self) -> Option<&'static str> {
        self.overlay_lost.take()
    }

    fn first(&mut self) -> Option<View> {
        if self.interactive {
            warm::first(self)
        } else {
            None
        }
    }

    fn cancelled(&self) -> bool {
        crate::controller::idle_transport::interrupted()
            || self.tap.as_ref().is_some_and(|tap| tap.cancelled())
            || (self.input.mode() != Mode::Background && self.overlay.as_ref().is_some_and(|o| !o.alive()))
    }

    fn locked(&self) -> bool {
        locked()
    }
    fn canvas_frame(&mut self, rect: [f64; 4]) -> Option<Vec<u8>> {
        self.target.capture_region(Some(rect)).ok()
    }
    fn capture(&mut self) -> Vec<u8> {
        self.target.capture().unwrap_or_default()
    }

    fn observe(&mut self) -> Result<View> {
        let (w, sheet) = self.observation_window()?;
        self.observed_document = if self.unattended_background && !self.settings_read {
            w.local_document()
        } else {
            None
        };
        self.loss = ObservationLoss::default();
        let mut queue = std::collections::VecDeque::from(
            sheet
                .as_ref()
                .unwrap_or(&w)
                .observed_children(512, &mut self.loss),
        );
        self.window = Some(w);
        let previous = std::mem::take(&mut self.elements);
        self.lines.clear();
        if let Some(choices) = &mut self.read_choices {
            choices.clear();
        }
        let mut traversed = false;
        let mut ax = Vec::new();
        let mut scroll = Vec::new();
        let chat_planner = self.chat_planner;
        let driving = self.input.mode() == Mode::Drive;
        let background = self.input.mode() == Mode::Background;
        let watch_dialogs = chat_planner || self.rename.is_some();
        let mut dialog = watch_dialogs
            && (self.window.as_ref().is_some_and(|window| window.modal_role().is_some())
                || self.rename.as_ref().is_some_and(|rename| rename.unexpected_window(self) == Some(true)));
        let start = Instant::now();
        for visited in 1..=512 {
            let Some(e) = queue.pop_front() else {
                traversed = true;
                break;
            };
            if self.cancelled() || start.elapsed() > Duration::from_secs(4) {
                bail!("AX traversal interrupted")
            }
            if !e.belongs(self.target.pid) {
                self.loss.cause.get_or_insert("tree");
                continue;
            }
            let multi = self.apps.len() > 1;
            let slot = &mut self.apps[self.active];
            let id = format!("#{}", ax.len() + 1);
            let element = e.describe_for_read(
                id.clone(),
                Some(&mut slot.lines),
                slot.read_choices.as_mut(),
                multi,
                background,
                &mut slot.loss,
                watch_dialogs.then_some(&mut dialog),
            );
            let element = element.or_else(|| {
                if driving
                    && e.list_item()
                    && slot.window.as_ref().is_some_and(|window| {
                        e.item_list(window, slot.target.pid).is_some()
                    })
                {
                    e.describe_item(id, &mut slot.loss)
                } else {
                    None
                }
            });
            if let Some(element) = element {
                if !slot.loss.keep_control(ax.len()) {
                    if slot.read_choices.is_none() {
                        break;
                    }
                } else {
                    if element.role == "AXMenuItem"
                        && self.input.mode() == Mode::Background
                        && self
                            .popup_owner(&e, self.window.as_ref().unwrap())
                            .is_none()
                    {
                        continue;
                    }
                    self.elements
                        .push(Owned::new(unsafe { CFRetain(e.0) }).unwrap());
                    if self.input.mode() != Mode::Drive && element.role == "AXScrollArea" {
                        scroll.push(self.scroll_positions(&e));
                    }
                    ax.push(element);
                }
            }
            queue.extend(e.observed_children(512 - visited - queue.len(), &mut self.loss));
        }
        if !traversed {
            self.loss.cause.get_or_insert("tree");
        }
        // Preserve the stricter complete_tree guard for local decisions.
        self.complete = traversed && self.lines.len() < 32 && ax.len() < 96;
        // Put the open pop-up's choices inside the bounded candidate list
        // even when many unrelated controls precede the menu in AX order.
        if self.input.mode() == Mode::Background && ax.iter().any(|e| e.role == "AXMenuItem") {
            let mut pairs: Vec<_> = ax
                .into_iter()
                .zip(std::mem::take(&mut self.elements))
                .collect();
            pairs.sort_by_key(|(e, _)| e.role != "AXMenuItem");
            (ax, self.elements) = pairs
                .into_iter()
                .enumerate()
                .map(|(i, (mut e, handle))| {
                    e.id = format!("#{}", i + 1);
                    (e, handle)
                })
                .unzip();
        }
        let popup_values = if chat_planner {
            ax.iter()
                .enumerate()
                .zip(&self.elements)
                .filter(|((_, element), _)| element.role == "AXPopUpButton")
                .filter_map(|((index, _), handle)| {
                    let raw = handle.attr("AXValue")?;
                    let value = raw.as_text()?;
                    raw.same(&Owned::string(&value))
                        .then(|| (index, bounded_label(&value)))
                        .filter(|(_, value)| !value.is_empty())
                })
                .collect()
        } else {
            Vec::new()
        };
        let field_ids = ax
            .iter()
            .zip(&self.elements)
            .map(|(e, handle)| {
                if e.set {
                    handle.field_id(&e.role)
                } else {
                    Err("not_settable")
                }
            })
            .collect::<Vec<_>>();
        let previous_ids = std::mem::replace(&mut self.field_ids, field_ids);
        let capture_window = chat_planner.then(|| self.window.as_ref().and_then(Owned::rect));
        let (mut frame, mut jpeg) = self.frame();
        let (_, current_sheet) = self.observation_window()?;
        let has_sheet = sheet.is_some() || current_sheet.is_some();
        self.observed_sheet =
            sheet.filter(|s| current_sheet.as_ref().is_some_and(|now| s.same(now)));
        if !self.web_fields.is_empty() {
            let slot = &mut self.apps[self.active];
            slot.web_fields.retain_mut(|(number, label)| {
                let Some(current) = follow_field(
                    *number,
                    &previous,
                    &previous_ids,
                    &slot.elements,
                    &slot.field_ids,
                ) else {
                    return false;
                };
                *number = current;
                &ax[current - 1].label == label
            });
            if has_sheet || self.web_fields.is_empty() {
                bail!("effect_not_observed")
            }
        }
        if let Some((sent, number)) = self.web_set {
            self.web_set = if has_sheet {
                None
            } else {
                follow_field(
                    number,
                    &previous,
                    &previous_ids,
                    &self.elements,
                    &self.field_ids,
                )
                .map(|current| (sent, current))
            };
        }
        let window = self
            .window
            .as_ref()
            .and_then(Owned::rect)
            .context("target_changed")?;
        if !jpeg.is_empty() && capture_window.is_some_and(|rect| rect != Some(window)) {
            // The pixels and the AX window no longer have the same bounds.
            frame = FrameState::Unavailable;
            jpeg.clear();
        }
        if !previous.is_empty()
            && (previous_ids != self.field_ids
                || previous.len() != self.elements.len()
                || previous
                    .iter()
                    .zip(&self.elements)
                    .any(|(a, b)| unsafe { CFEqual(a.0, b.0) == 0 }))
        {
            self.generation += 1;
        }
        use sha2::{Digest, Sha256};
        let surface = Surface {
            generation: self.generation,
            sheet: has_sheet,
            frontmost: self.app.flag("AXFrontmost"),
            windows: self.app.attr("AXWindows").and_then(|v| unsafe {
                (CFGetTypeID(v.0) == CFArrayGetTypeID()).then(|| CFArrayGetCount(v.0) as usize)
            }),
            dialog,
            scroll: if chat_planner {
                Sha256::digest(serde_json::to_vec(&scroll)?).into()
            } else {
                [0; 32]
            },
            content: Sha256::digest(serde_json::to_vec(&(&self.lines, scroll))?).into(),
        };
        Ok(View {
            batch_controls: Vec::new(),
            popup_values,
            ax,
            frame,
            jpeg,
            window,
            surface,
        })
    }

    fn interrupted(&self) -> bool {
        self.tap
            .as_ref()
            .is_some_and(|tap| tap.interrupted.load(Ordering::Acquire))
    }

    fn guide(&mut self, cmd: &Command, view: &View) -> Result<()> {
        self.window()?;
        let msg = match cmd {
            Command::Circle(_, text) => {
                json!({"rect":cmd.target(&view.ax).context("invalid_target")?.1.rect,"text":text})
            }
            Command::Arrow(p, q) => json!({"point":p,"end":q}),
            Command::Label(p, text) => json!({"point":p,"text":text}),
            Command::Say(text) => {
                if self.interactive {
                    println!("{}", json!({"type":"tui_desktop","say":text}));
                }
                json!({"text":text})
            }
            _ => bail!("invalid_actor_command"),
        };
        self.overlay
            .as_mut()
            .context("overlay_unavailable")?
            .draw(msg)
    }

    fn save_clear(&self) -> bool {
        self.no_modals() == Some(true)
    }

    fn save_mtime(&self, document: &str) -> Option<std::time::SystemTime> {
        if self.observed_document.as_deref() != Some(document)
            || self.window.as_ref()?.local_document().as_deref() != Some(document)
        {
            return None;
        }
        let meta = std::fs::metadata(document_path(document)?).ok()?;
        if !meta.is_file() {
            return None;
        }
        meta.modified().ok()
    }

    fn save_main(
        &mut self,
        target: &Element,
        before: std::time::SystemTime,
        active: &dyn Fn() -> bool,
    ) -> Result<()> {
        if self.validate_inactive_save(target, active, before)? {
            bail!("target_changed")
        }
        self.make_document_main()
    }

    fn save_enabled(&mut self) -> Option<bool> {
        self.prepared.as_ref()?.attr("AXEnabled")?.binary_flag()
    }

    fn send_save(
        &mut self,
        target: &Element,
        route: SaveRoute,
        before: std::time::SystemTime,
        active: &dyn Fn() -> bool,
    ) -> Result<Input> {
        let cmd = Command::Key("cmd+s".into());
        let validate = || self.validate_inactive_save(target, active, before);
        if route == SaveRoute::Press {
            if !validate()? {
                bail!("target_changed")
            }
            let item = self.prepared.as_ref().context("target_changed")?;
            self.send_ax(item, &cmd, target, active, &mut None)?;
            return Ok(Input::Ax(super::run::clock_ns()));
        }
        let mut sent = None;
        drive::PidKeys::new()?.send_keys(
            &self.target,
            &cmd,
            &|| validate().map(|_| ()),
            &mut sent,
        )?;
        match sent {
            Some(Input::Events(t)) => Ok(Input::PidKey(t)),
            _ => bail!("action_failed"),
        }
    }

    fn gate_screen(&self, _: &Element) -> Result<super::gate::Screen> {
        self.prepared_screen.clone().context("target_changed")
    }

    fn rename_source(&self) -> Option<&str> {
        self.rename.as_ref().map(rename::Rename::source)
    }

    fn rename_observed(&self, new_name: &str, _: &View) -> bool {
        self.rename.as_ref().is_some_and(|rename| rename.observed(self, new_name))
    }

    fn item_drag_destination(&self, cmd: &Command, _: &View) -> Option<Element> {
        if matches!(cmd, Command::Drag(..)) {
            self.item_drag.as_ref().map(|drag| drag.target.clone())
        } else {
            None
        }
    }

    fn prepare(&mut self, cmd: &Command, view: &View) -> Result<Element> {
        self.web_set = None;
        self.item_drag = None;
        self.rename = None;
        if self.settings_read {
            bail!("target_denied")
        }
        if (view.surface.sheet
            && (self.input.mode() != Mode::Background || !matches!(cmd, Command::Press(_))))
            || (matches!(cmd, Command::Key(_) | Command::Type(_))
                && self
                    .app
                    .attr("AXFocusedUIElement")
                    .is_some_and(|e| e.belongs(self.target.pid) && e.secure()))
        {
            bail!("confirmation_required")
        }
        if view.surface.sheet != self.observed_sheet.is_some() {
            return Err(Box::new(TargetChanged("sheet")));
        }
        let item = if let (Some(drive), Command::Drag(..)) = (self.input.drive(), cmd) {
            drive.begin_drag()?;
            self.prepare_item_drag(cmd, view)?
        } else {
            None
        };
        let (handle, target) = if let Command::Rename(_, name) = cmd {
            let (index, target) = cmd.target(&view.ax).context("invalid_target")?;
            let item = self.elements.get(index).context("invalid_target")?;
            let prepared = rename::Rename::prepare(self, item, target, view, name)?;
            let item = Owned::new(unsafe { CFRetain(item.0) }).context("invalid_target")?;
            self.rename = Some(prepared);
            (item, target.clone())
        } else if let Some((handle, target, drag)) = item {
            self.item_drag = Some(drag);
            (handle, target)
        } else if self.input.mode() == Mode::Background && !view.surface.sheet {
            self.background_target(cmd, view)?
        } else if self.input.drive().is_some()
            && !matches!(
                cmd,
                Command::Press(_) | Command::Focus(_) | Command::Set(..)
            )
        {
            let handle = self.drive_target(cmd, None)?;
            if handle.secure() {
                bail!("confirmation_required")
            }
            let index = self
                .elements
                .iter()
                .position(|e| unsafe { CFEqual(e.0, handle.0) != 0 })
                .context("invalid_target")?;
            let target = view.ax.get(index).context("invalid_target")?.clone();
            let current = handle.describe_control(&target, self.input.mode(), &mut ObservationLoss::default());
            if !unchanged(&target, current.as_ref(), true) {
                bail!("target_changed")
            }
            if !target.enabled
                || (matches!(cmd, Command::Type(_))
                    && !matches!(target.role.as_str(), "AXTextField" | "AXTextArea"))
            {
                bail!("invalid_target")
            }
            (handle, target)
        } else {
            let (i, target) = cmd.target(&view.ax).context("invalid_target")?;
            let handle = self.elements.get(i).context("invalid_target")?;
            (
                Owned::new(unsafe { CFRetain(handle.0) }).unwrap(),
                target.clone(),
            )
        };
        // An AX id binds to the observed handle. Never retarget a click to
        // whatever happens to cover that handle's center.
        if self.input.drive().is_some() {
            // Keyboard input follows the retained AX focus, not a screen point.
            if drive::moves_pointer(cmd) && !contains(view.window, cmd.point(&target)) {
                bail!("invalid_target")
            }
            self.recheck(&handle, cmd, &target)?;
        }
        if self.input.mode() == Mode::Background && !cmd.locked_menu() {
            self.recheck(&handle, cmd, &target)?;
        }
        let screen = self.action_screen(&handle, &target, cmd)?;
        if view.surface.sheet && !sheet_press_allowed(self.input.mode(), cmd, &target, &screen) {
            bail!("confirmation_required")
        }
        if self.apps.len() > 1
            && screen.in_web_area
            && self.browser()
            && let Command::Set(n, _) = cmd
        {
            if self.web_fields.is_empty() {
                // Bind the whole form before the first edit, including the next
                // field. A later replan may refer only to surviving identities.
                self.web_fields = view
                    .ax
                    .iter()
                    .zip(&self.field_ids)
                    .enumerate()
                    .filter(|(_, (e, id))| {
                        id.is_ok() && web_field_role(&e.role) && !e.label.is_empty()
                    })
                    .map(|(i, (e, _))| (i + 1, e.label.clone()))
                    .collect();
            }
            if !self
                .web_fields
                .iter()
                .any(|(i, label)| i == n && label == &target.label)
                || view
                    .ax
                    .iter()
                    .filter(|e| e.set && e.role == target.role && e.label == target.label)
                    .count()
                    != 1
            {
                bail!("target_changed")
            }
        }
        self.prepared_screen = Some(screen);
        self.prepared = Some(handle);
        Ok(target)
    }

    fn confirm(&mut self, cmd: &Command, e: &Element, active: &dyn Fn() -> bool) -> Result<()> {
        if !self.interactive {
            bail!("confirmation_required")
        }
        let overlay = self.overlay.as_mut().context("overlay_unavailable")?;
        let tap = self.tap.as_ref().context("cancelled")?;
        println!("{}", json!({"type":"tui_desktop","confirm":true}));
        tap.prompting.store(true, Ordering::Release);
        let result = overlay.confirm(cmd, e, &|| !tap.cancelled() && active() && !locked());
        tap.prompting.store(false, Ordering::Release);
        if locked() {
            bail!("screen_locked")
        }
        result
    }

    fn dispatch(
        &mut self,
        cmd: &Command,
        expected: &Element,
        approval: Option<[u8; 32]>,
        active: &dyn Fn() -> bool,
        receipt: &mut Dispatch,
    ) -> Result<()> {
        let image_window = receipt.image_window;
        let first_input = &mut receipt.first_input;
        if self.settings_read {
            bail!("target_denied")
        }
        let element = self.prepared.take().context("target_changed")?;
        let prepared = self.prepared_screen.take().context("target_changed")?;
        let saving = self.unattended_background && cmd.save();
        let current = self.action_screen(&element, expected, cmd)?;
        if saving && (!expected.enabled || !current.local_save(expected)) {
            bail!("confirmation_required")
        }
        if prepared != current {
            return Err(Box::new(TargetChanged("screen")));
        }
        let pid_scroll = self.input.mode() == Mode::Background
            && expected.role == "AXWindow"
            && cmd.locked_scroll().is_some();
        let session_ok = || {
            if pid_scroll {
                locked() && cmd.locked_scroll().is_some()
            } else {
                !locked()
                    || (self.input.mode() == Mode::Background && cmd.locked_menu() && approval.is_none())
            }
        };
        let live = || {
            self.tap
                .as_ref()
                .is_some_and(|t| !t.prompting.load(Ordering::Acquire))
                && session_ok()
                && !self.cancelled()
                && active()
        };
        let validate = || -> Result<()> {
            if !live() {
                bail!("cancelled")
            }
            self.recheck_dispatch(&element, cmd, expected)?;
            if let Some(window) = image_window {
                self.verify_image_window(window)?;
            }
            if saving {
                let window = self.window()?;
                if !self.save_clear() {
                    bail!("confirmation_required")
                }
                if window.local_document() != prepared.save_document {
                    bail!("target_changed")
                }
            }
            if !live() {
                bail!("cancelled")
            }
            Ok(())
        };
        if !session_ok() {
            bail!("screen_locked")
        }
        if pid_scroll {
            let key = cmd.locked_scroll().context("target_changed")?;
            let mut sent = None;
            drive::PidKeys::new()?.send_keys(
                &self.target,
                &Command::Key(key.to_owned()),
                &validate,
                &mut sent,
            )?;
            if let Some(Input::Events(t)) = sent {
                *first_input = Some(Input::PidKey(t));
            }
            return Ok(());
        }
        validate()?;
        if let Some(binding) = approval {
            self.validate_approval(&element, cmd, expected, binding)?;
            if !live() {
                bail!("cancelled")
            }
        }
        if let Command::Rename(_, name) = cmd {
            return self.rename.as_ref().context("target_changed")?
                .send(self, &element, expected, name, &validate, &live, first_input);
        }
        if let Some(drive) = self.input.drive() {
            if !drive::moves_pointer(cmd) {
                return drive.keys.send_keys(&self.target, cmd, &validate, first_input);
            }
            let pointer = match cmd {
                Command::Press(_) | Command::Focus(_) | Command::Set(..) => {
                    &Command::Click(cmd.point(expected))
                }
                _ => cmd,
            };
            if let (Some(drag), Command::Drag(start, end)) = (&self.item_drag, pointer) {
                return drive.send_item_drag(
                    self,
                    *start,
                    *end,
                    &validate,
                    &live,
                    first_input,
                    &|point| drag.recheck(self, &element, expected, point),
                    &|point| drag.recheck_destination(self, point),
                );
            }
            drive.send_pointer(self, &element, pointer, &validate, &live, first_input)?;
            if matches!(cmd, Command::Set(..)) {
                // A drive click must focus the retained field before any edit.
                validate()?;
                if !element.flag("AXFocused")
                    || !self
                        .app
                        .attr("AXFocusedUIElement")
                        .is_some_and(|f| f.same(&element))
                {
                    bail!("focus_mismatch")
                }
                self.send_ax(&element, cmd, expected, &live, first_input)?;
            }
            return Ok(());
        }
        if !self.web_fields.is_empty()
            && let Command::Set(n, _) = cmd
        {
            if !self
                .web_fields
                .iter()
                .any(|(i, label)| i == n && label == &expected.label)
                || !prepared.in_web_area
            {
                bail!("target_changed")
            }
        }
        // validate() has just checked the original handle, FieldId, enabled
        // state and window. Never let a failed WebKit edit enter send_ax.
        let safari_set = self.background_safari()
            && prepared.in_web_area
            && matches!(cmd, Command::Set(..))
            && web_field_role(&expected.role);
        if safari_set {
            if !expected.enabled || element.secure() {
                bail!("target_changed")
            }
            let web = receipt.web_set.get_or_insert_default();
            if super::gate::submit(cmd)
                && (expected.role != "AXTextArea" || !prepared.writable_value)
            {
                web.failed_phase = Some("preflight");
                bail!("confirmation_required")
            }
            self.replace_field(&element, cmd, expected, &live, first_input, Some(web))?;
        } else {
            if matches!(cmd, Command::Set(..))
                && expected.role == "AXTextField"
                && self.web_fields.len() > 1
            {
                self.focus_web_field(&element, cmd, expected, &live, first_input)?;
            }
            self.send_ax(&element, cmd, expected, &live, first_input)?;
        }
        if (self.apps.len() > 1 || safari_set)
            && let Command::Set(n, _) = cmd
            && web_field_role(&expected.role)
            && prepared.in_web_area
            && self.browser()
        {
            self.web_set = Some((*n, *n));
        }
        first_input.get_or_insert_with(|| Input::Ax(super::run::clock_ns()));
        Ok(())
    }
}

fn web_field_role(role: &str) -> bool {
    matches!(role, "AXTextArea" | "AXTextField")
}

#[test]
fn l5_incident_and_mail_fields_can_follow_webkit_renumbering() {
    assert!(web_field_role("AXTextField"));
    assert!(web_field_role("AXTextArea"));
    assert!(!web_field_role("AXSecureTextField"));
    assert!(!web_field_role("AXComboBox"));
}

// Observation replaces the whole AX vector. Follow only the same handle
// with the same stable name, subrole and DOM ID, never a lookalike.
fn follow_field(
    number: usize,
    previous: &[Owned],
    previous_ids: &[std::result::Result<FieldId, &'static str>],
    elements: &[Owned],
    ids: &[std::result::Result<FieldId, &'static str>],
) -> Option<usize> {
    let i = number.checked_sub(1)?;
    let handle = previous.get(i)?;
    let identity = previous_ids.get(i)?.as_ref().ok()?;
    let mut matches = elements.iter().enumerate().filter(|(_, e)| handle.same(e));
    let (j, _) = matches.next()?;
    (matches.next().is_none() && ids.get(j)?.as_ref().ok()? == identity).then_some(j + 1)
}

#[test]
fn l5_webkit_readback_requires_one_continuous_handle_and_field_identity() {
    let body = || Owned::string("body-handle");
    let other = || Owned::string("other-handle");
    let id = |dom: &str| {
        Ok(FieldId {
            label: "Body".into(),
            subrole: String::new(),
            dom_id: dom.into(),
        })
    };
    let follow = |elements: &[Owned], ids: &[_]| {
        follow_field(
            2,
            &[other(), body()],
            &[Err("not_settable"), id("body")],
            elements,
            ids,
        )
    };
    assert_eq!(follow(&[body()], &[id("body")]), Some(1));
    assert_eq!(
        follow(&[other(), body()], &[id("new"), id("body")]),
        Some(2)
    );
    assert_eq!(follow(&[other()], &[id("body")]), None);
    assert_eq!(follow(&[body()], &[id("new")]), None);
    assert_eq!(follow(&[body()], &[Err("AXSubrole")]), None);
    assert_eq!(follow(&[body(), body()], &[id("body"), id("body")]), None);
}

fn control_selection(role: &str, mut attr: impl FnMut(&str) -> Option<Owned>) -> Option<bool> {
    match role {
        "AXRow" | "AXTab" => attr("AXSelected")?.as_bool(),
        "AXRadioButton" | "AXCheckBox" => match attr("AXValue") {
            Some(value) => value.binary_flag().or_else(|| {
                if value.same(&Owned::string("1")) {
                    Some(true)
                } else if value.same(&Owned::string("0")) {
                    Some(false)
                } else {
                    None
                }
            }),
            None => attr("AXSelected")?.binary_flag(),
        },
        _ => None,
    }
}

#[test]
fn l3fix10_read_selection_handles_swiftui_checkboxes_and_radio_buttons() {
    for role in ["AXCheckBox", "AXRadioButton"] {
        for (value, expected) in [("0", Some(false)), ("1", Some(true)), ("2", None)] {
            assert_eq!(
                control_selection(role, |key| (key == "AXValue").then(|| Owned::string(value))),
                expected,
                "{role}"
            );
        }
        assert_eq!(
            control_selection(role, |key| (key == "AXValue")
                .then(|| Owned::new(unsafe { CFRetain(kCFBooleanTrue) }).unwrap())),
            Some(true)
        );
        assert_eq!(control_selection(role, |_| None), None);
    }
    for role in [
        "AXStaticText",
        "AXSecureTextField",
        "AXTextField",
        "AXTextArea",
    ] {
        assert_eq!(control_selection(role, |_| panic!()), None);
    }
}
