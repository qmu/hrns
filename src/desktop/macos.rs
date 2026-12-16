//! The only dispatch primitives are AXPress, AXFocused and AXValue on a retained AX handle.
use super::{
    policy::*,
    run::{Backend, View},
};
use crate::error::{Context, Result};
use std::{
    ffi::{CStr, CString, c_char, c_void},
    ptr,
    time::{Duration, Instant},
};
mod escape;

type Ref = *const c_void;
#[repr(C)]
#[derive(PartialEq)]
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
    fn CFStringCreateWithBytes(
        alloc: Ref,
        s: *const u8,
        n: isize,
        encoding: u32,
        external: u8,
    ) -> Ref;
    fn CFStringGetCString(v: Ref, p: *mut c_char, n: isize, encoding: u32) -> u8;
    static kCFBooleanTrue: Ref;
}

#[link(name = "ApplicationServices", kind = "framework")]
unsafe extern "C" {
    fn AXIsProcessTrusted() -> u8;
    fn AXUIElementCreateApplication(pid: i32) -> Ref;
    fn AXUIElementSetMessagingTimeout(e: Ref, timeout: f32) -> i32;
    fn AXUIElementGetTypeID() -> usize;
    fn AXUIElementGetPid(e: Ref, pid: *mut i32) -> i32;
    fn AXUIElementCopyAttributeValue(e: Ref, key: Ref, out: *mut Ref) -> i32;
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
    fn AXValueGetValue(value: Ref, kind: u32, data: *mut f64) -> u8;
}

#[link(name = "CoreGraphics", kind = "framework")]
unsafe extern "C" {
    fn CGPreflightScreenCaptureAccess() -> bool;
    fn desktop_window(name: *const c_char, out: *mut Target) -> bool;
    fn desktop_capture(pid: i32, id: u32, bytes: *mut u8, size: usize) -> usize;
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
    fn find(name: &CString) -> Result<Self> {
        // The bridge initializes all fields, including terminated UTF-8 names.
        let mut t: Self = unsafe { std::mem::zeroed() };
        if !unsafe { desktop_window(name.as_ptr(), &mut t) } {
            bail!("no unique visible target app")
        }
        for field in [&t.name, &t.bundle, &t.executable] {
            let value = unsafe { CStr::from_ptr(field.as_ptr()) }.to_str()?;
            if !value.is_empty() && denied(value) {
                bail!("target_denied")
            }
        }
        Ok(t)
    }
}

// Wrap only Create/Copy/Retain results. Borrowed children are retained before
// leaving their array; an AX server may return an unexpected attribute type.
struct Owned(Ref);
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
        let mut v = ptr::null();
        if unsafe { AXUIElementCopyAttributeValue(self.0, Self::string(key).0, &mut v) } != 0 {
            return None;
        }
        Self::new(v)
    }
    fn text(&self, key: &str) -> Option<String> {
        let v = self.attr(key)?;
        let mut out = [0; 513];
        unsafe {
            if CFGetTypeID(v.0) != CFStringGetTypeID()
                || CFStringGetCString(v.0, out.as_mut_ptr(), out.len() as isize, UTF8) == 0
            {
                return None;
            }
            Some(CStr::from_ptr(out.as_ptr()).to_str().ok()?.to_owned())
        }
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
        let mut bounds = [0.0; 4];
        for (key, kind, i) in [("AXPosition", 1, 0), ("AXSize", 2, 2)] {
            let v = self.attr(key)?;
            if unsafe {
                CFGetTypeID(v.0) != AXValueGetTypeID()
                    || AXValueGetValue(v.0, kind, &mut bounds[i]) == 0
            } {
                return None;
            }
        }
        (bounds.iter().all(|v| v.is_finite()) && bounds[2] > 0.0 && bounds[3] > 0.0)
            .then_some(bounds)
    }
    fn pressable(&self) -> bool {
        let mut list = ptr::null();
        unsafe {
            if AXUIElementCopyActionNames(self.0, &mut list) != 0 {
                return false;
            }
            let Some(list) = Self::new(list) else {
                return false;
            };
            let press = Self::string("AXPress");
            CFGetTypeID(list.0) == CFArrayGetTypeID()
                && (0..CFArrayGetCount(list.0).min(64))
                    .any(|i| CFEqual(CFArrayGetValueAtIndex(list.0, i), press.0) != 0)
        }
    }
    fn children(&self, limit: usize) -> Vec<Self> {
        let mut list = ptr::null();
        unsafe {
            if limit == 0
                || AXUIElementCopyAttributeValues(
                    self.0,
                    Self::string("AXChildren").0,
                    0,
                    limit as isize,
                    &mut list,
                ) != 0
            {
                return vec![];
            }
            let Some(list) = Self::new(list) else {
                return vec![];
            };
            if CFGetTypeID(list.0) != CFArrayGetTypeID() {
                return vec![];
            }
            (0..CFArrayGetCount(list.0).min(limit as isize))
                .filter_map(|i| Self::new(CFRetain(CFArrayGetValueAtIndex(list.0, i))))
                .collect()
        }
    }

    fn describe(&self, id: String) -> Option<Element> {
        let role = self.text("AXRole")?;
        // Never copy AXValue. Secure fields have AXTextField role and
        // AXSecureTextField subrole. Fail closed on a failed subrole query.
        let mut sub = ptr::null();
        let code =
            unsafe { AXUIElementCopyAttributeValue(self.0, Self::string("AXSubrole").0, &mut sub) };
        if code == 0 {
            let sub = Self::new(sub)?;
            if unsafe {
                CFGetTypeID(sub.0) != CFStringGetTypeID()
                    || CFEqual(sub.0, Self::string("AXSecureTextField").0) != 0
            } {
                return None;
            }
        } else if !matches!(code, -25205 | -25212) {
            return None;
        } // unsupported / no value
        if role.contains("Secure") || role.len() > 48 {
            return None;
        }
        let press = self.pressable();
        let focus = self.writable("AXFocused");
        let set = matches!(role.as_str(), "AXTextField" | "AXTextArea") && self.writable("AXValue");
        if !press && !focus && !set {
            return None;
        }
        let label = self
            .text("AXTitle")
            .filter(|s| !s.is_empty())
            .or_else(|| self.text("AXDescription"))
            .or_else(|| self.text("AXPlaceholderValue"))
            .unwrap_or_default();
        let label = label.chars().filter(|c| !c.is_control()).take(48).collect();
        Some(Element {
            id,
            role,
            label,
            enabled: self.flag("AXEnabled"),
            focused: self.flag("AXFocused"),
            rect: self.rect()?,
            press,
            focus,
            set,
        })
    }
}

pub(super) struct Mac {
    name: CString,
    target: Target,
    birth: (u64, u64),
    app: Owned,
    window: Option<Owned>,
    elements: Vec<Owned>,
    tap: Option<escape::Tap>,
}

impl Mac {
    pub fn open(job: &Job) -> Result<Self> {
        let tap = escape::Tap::start();
        if job.mode == Mode::Background && tap.is_none() {
            bail!("Input Monitoring permission and an active Esc-Esc listener are required")
        }
        if unsafe { AXIsProcessTrusted() } == 0 {
            bail!("Accessibility permission required")
        }
        if !unsafe { CGPreflightScreenCaptureAccess() } {
            bail!("Screen Recording permission required")
        }
        let name = CString::new(job.target_app.as_str())?;
        let target = Target::find(&name)?;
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
            elements: vec![],
            tap,
        })
    }

    fn window(&self) -> Result<Owned> {
        let t = Target::find(&self.name)?;
        let p = process(t.pid)?;
        if t.pid != self.target.pid
            || t.window != self.target.window
            || self.birth != (p.pbi_start_tvsec, p.pbi_start_tvusec)
            || t.bundle != self.target.bundle
            || t.executable != self.target.executable
        {
            bail!("target_changed")
        }
        let w = self
            .app
            .attr("AXFocusedWindow")
            .or_else(|| self.app.attr("AXMainWindow"))
            .context("target_changed")?;
        if !w.belongs(t.pid)
            || !w
                .rect()
                .is_some_and(|rect| rect.iter().zip(t.bounds).all(|(a, b)| (a - b).abs() <= 1.0))
            || self
                .window
                .as_ref()
                .is_some_and(|prior| unsafe { CFEqual(prior.0, w.0) == 0 })
        {
            bail!("target_changed")
        }
        Ok(w)
    }
}

impl Backend for Mac {
    fn cancelled(&self) -> bool {
        self.tap.as_ref().is_some_and(|tap| tap.cancelled())
    }

    fn observe(&mut self) -> Result<View> {
        let w = self.window()?;
        let mut queue = std::collections::VecDeque::from(w.children(512));
        self.window = Some(w);
        self.elements.clear();
        let mut ax = Vec::new();
        let start = Instant::now();
        for visited in 1..=512 {
            let Some(e) = queue.pop_front() else { break };
            if self.cancelled() || start.elapsed() > Duration::from_secs(4) {
                bail!("AX traversal interrupted")
            }
            if !e.belongs(self.target.pid) {
                continue;
            }
            if let Some(element) = e.describe(format!("#{}", ax.len() + 1)) {
                self.elements
                    .push(Owned::new(unsafe { CFRetain(e.0) }).unwrap());
                ax.push(element);
                if ax.len() == 96 {
                    break;
                }
            }
            queue.extend(e.children(512 - visited - queue.len()));
        }
        let mut jpeg = vec![0; 256 * 1024];
        let size = unsafe {
            desktop_capture(
                self.target.pid,
                self.target.window,
                jpeg.as_mut_ptr(),
                jpeg.len(),
            )
        };
        if size == 0 || size > jpeg.len() {
            bail!("window capture failed")
        }
        jpeg.truncate(size);
        self.window()?;
        Ok(View { ax, jpeg })
    }

    fn dispatch(
        &mut self,
        cmd: &Command,
        before: &[Element],
        active: &dyn Fn() -> bool,
    ) -> Result<()> {
        let (i, expected) = cmd.target(before).context("target_changed")?;
        let element = self.elements.get(i).context("target_changed")?;
        let w = self.window().ok().context("target_changed")?;
        if !element.belongs(self.target.pid) {
            bail!("target_changed")
        }
        let same = element
            .attr("AXWindow")
            .is_some_and(|owner| unsafe { CFEqual(owner.0, w.0) != 0 });
        if !unchanged(
            expected,
            element.describe(expected.id.clone()).as_ref(),
            same,
        ) {
            bail!("target_changed")
        }
        if self.tap.is_none() || !active() || self.cancelled() {
            bail!("cancelled")
        }
        let result = unsafe {
            match cmd {
                Command::Press(_) => {
                    AXUIElementPerformAction(element.0, Owned::string("AXPress").0)
                }
                Command::Focus(_) => AXUIElementSetAttributeValue(
                    element.0,
                    Owned::string("AXFocused").0,
                    kCFBooleanTrue,
                ),
                Command::Set(_, text) => AXUIElementSetAttributeValue(
                    element.0,
                    Owned::string("AXValue").0,
                    Owned::string(text).0,
                ),
                _ => bail!("invalid_target"),
            }
        };
        if result != 0 {
            bail!("action_failed")
        }
        Ok(())
    }
}
