//! Listen only. No event text, no logging and no synthetic input.
use super::{Owned, Ref, drive::position};
use crate::desktop::takeover::Takeover;
use std::{
    ffi::c_void,
    ptr,
    sync::{
        Arc,
        atomic::{AtomicBool, AtomicU32, AtomicU64, Ordering},
        mpsc,
    },
    thread,
    time::{Duration, Instant},
};

#[link(name = "CoreGraphics", kind = "framework")]
unsafe extern "C" {
    fn CGPreflightListenEventAccess() -> bool;
    fn CGEventTapCreate(
        location: u32,
        placement: u32,
        options: u32,
        mask: u64,
        callback: extern "C" fn(Ref, u32, Ref, *mut c_void) -> Ref,
        info: *mut c_void,
    ) -> Ref;
    fn CGEventTapEnable(tap: Ref, enable: bool);
    fn CGEventTapIsEnabled(tap: Ref) -> bool;
    fn CGEventGetIntegerValueField(event: Ref, field: u32) -> i64;
    fn CGEventGetFlags(event: Ref) -> u64;
    fn CGEventGetTimestamp(event: Ref) -> u64;
}
unsafe extern "C" {
    fn clock_gettime_nsec_np(clock: u32) -> u64;
}
#[link(name = "CoreFoundation", kind = "framework")]
unsafe extern "C" {
    fn CFMachPortCreateRunLoopSource(allocator: Ref, port: Ref, order: isize) -> Ref;
    fn CFMachPortInvalidate(port: Ref);
    fn CFRunLoopGetCurrent() -> Ref;
    fn CFRunLoopAddSource(runloop: Ref, source: Ref, mode: Ref);
    fn CFRunLoopRunInMode(mode: Ref, seconds: f64, return_after_source: u8) -> i32;
    static kCFRunLoopDefaultMode: Ref;
}

#[derive(Default)]
struct Escapes {
    resume: bool,
    nonce: Option<i64>,
    takeover: Takeover,
    interrupted: Arc<AtomicBool>,
    kind: Arc<AtomicU32>,
    delay_ns: Arc<AtomicU64>,
    prompting: Arc<AtomicBool>,
    last: Option<Instant>,
    stop: Arc<AtomicBool>,
}
impl Escapes {
    fn key(&mut self, kind: u32, code: i64, repeat: i64, flags: u64, now: Instant) {
        // Keep drive's takeover/prompt semantics. Ignore modified Esc in listen-only runs.
        let plain = flags & ((0x1f << 16) | (1 << 23)) == 0; // Caps, Shift, Ctrl, Option, Cmd, Fn
        if kind == 10 && code == 53 && repeat == 0 && (self.nonce.is_some() || plain) {
            self.press(now);
        }
    }
    fn press(&mut self, now: Instant) {
        if self
            .last
            .replace(now)
            .is_some_and(|last| now.duration_since(last) <= Duration::from_secs(1))
        {
            self.stop.store(true, Ordering::Release);
        }
    }
}

extern "C" fn event(_: Ref, kind: u32, event: Ref, info: *mut c_void) -> Ref {
    // The listener thread owns the context until it invalidates the tap.
    let esc = unsafe { &mut *info.cast::<Escapes>() };
    if kind == u32::MAX - 1 && esc.nonce.is_none() {
        esc.last = None;
        esc.resume = true;
        return event;
    }
    if kind >= u32::MAX - 1 || event.is_null() {
        esc.stop.store(true, Ordering::Release);
        return event;
    }
    let field = |n| unsafe { CGEventGetIntegerValueField(event, n) };
    if let Some(nonce) = esc.nonce {
        // No drive dispatch is possible while the human owns the confirmation UI.
        if !esc.prompting.load(Ordering::Acquire) {
            let motion =
                matches!(kind, 5 | 6 | 7 | 27).then(|| (position(event), [field(4), field(5)]));
            if esc.takeover.event(nonce, field(42), motion)
                && esc
                    .kind
                    .compare_exchange(0, kind, Ordering::AcqRel, Ordering::Acquire)
                    .is_ok()
            {
                // Event time to abort flag, measured on the same uptime clock (CLOCK_UPTIME_RAW = 8).
                let now = unsafe { clock_gettime_nsec_np(8) };
                esc.delay_ns.store(
                    now.saturating_sub(unsafe { CGEventGetTimestamp(event) }),
                    Ordering::Release,
                );
                esc.interrupted.store(true, Ordering::Release);
                esc.stop.store(true, Ordering::Release);
            }
        } else {
            esc.takeover = Takeover::default();
        }
        if field(42) == nonce {
            return event;
        }
    }
    if kind == 10 {
        esc.key(
            kind,
            field(9),
            field(8),
            unsafe { CGEventGetFlags(event) },
            Instant::now(),
        );
    }
    event
}

pub(in crate::desktop) struct Tap {
    pub interrupted: Arc<AtomicBool>,
    kind: Arc<AtomicU32>,
    pub delay_ns: Arc<AtomicU64>,
    pub prompting: Arc<AtomicBool>,
    pub(super) stop: Arc<AtomicBool>,
    thread: Option<thread::JoinHandle<()>>,
}

impl Tap {
    pub(super) fn has_access() -> bool {
        unsafe { CGPreflightListenEventAccess() }
    }

    pub fn start(nonce: Option<i64>) -> Option<Self> {
        if !Self::has_access() {
            return None;
        }
        let stop = Arc::new(AtomicBool::new(false));
        let signal = stop.clone();
        let kind = Arc::new(AtomicU32::new(0));
        let interrupted = Arc::new(AtomicBool::new(false));
        let delay_ns = Arc::new(AtomicU64::new(0));
        let prompting = Arc::new(AtomicBool::new(false));
        let mut context = Escapes {
            nonce,
            stop: signal.clone(),
            kind: kind.clone(),
            interrupted: interrupted.clone(),
            delay_ns: delay_ns.clone(),
            prompting: prompting.clone(),
            ..Default::default()
        };
        let (tx, rx) = mpsc::sync_channel(1);
        let thread = thread::Builder::new()
            .name("desktop-escape".into())
            .spawn(move || {
                unsafe {
                    // Listen only. All buttons, motion, drags, wheel, flags and keys for drive.
                    let mask = if nonce.is_some() {
                        [1, 2, 3, 4, 5, 6, 7, 10, 11, 12, 22, 25, 26, 27]
                            .iter()
                            .fold(0u64, |m, k| m | (1u64 << k))
                    } else {
                        1 << 10
                    };
                    let Some(tap) = Owned::new(CGEventTapCreate(
                        1,
                        0,
                        1,
                        mask,
                        event,
                        ptr::addr_of_mut!(context).cast(),
                    )) else {
                        return;
                    };
                    if let Some(source) =
                        Owned::new(CFMachPortCreateRunLoopSource(ptr::null(), tap.0, 0))
                    {
                        CFRunLoopAddSource(CFRunLoopGetCurrent(), source.0, kCFRunLoopDefaultMode);
                        if CGEventTapIsEnabled(tap.0) && tx.send(()).is_ok() {
                            while !signal.load(Ordering::Acquire) && CGEventTapIsEnabled(tap.0) {
                                if matches!(
                                    CFRunLoopRunInMode(kCFRunLoopDefaultMode, 0.025, 0),
                                    1 | 2
                                ) {
                                    break;
                                }
                                if std::mem::take(&mut context.resume) {
                                    CGEventTapEnable(tap.0, true);
                                }
                            }
                        }
                    }
                    signal.store(true, Ordering::Release);
                    CFMachPortInvalidate(tap.0);
                }
            })
            .ok()?;
        let tap = Self {
            interrupted,
            kind,
            delay_ns,
            prompting,
            stop,
            thread: Some(thread),
        };
        rx.recv_timeout(Duration::from_secs(2)).ok()?;
        Some(tap)
    }
    pub fn takeover_kind(&self) -> Option<&'static str> {
        Some(match self.kind.load(Ordering::Acquire) {
            0 => return None,
            1 | 3 | 25 => "mouse_down",
            2 | 4 | 26 => "mouse_up",
            5 => "mouse_moved",
            6 | 7 | 27 => "mouse_dragged",
            10 => "key_down",
            11 => "key_up",
            12 => "flags_changed",
            22 => "scroll_wheel",
            _ => "other",
        })
    }
    pub fn cancelled(&self) -> bool {
        self.stop.load(Ordering::Acquire)
            || self
                .thread
                .as_ref()
                .is_none_or(thread::JoinHandle::is_finished)
    }
}
impl Drop for Tap {
    fn drop(&mut self) {
        self.stop.store(true, Ordering::Release);
        if let Some(t) = self.thread.take() {
            let _ = t.join();
        }
    }
}

#[cfg(test)]
#[test]
fn double_escape_time_window() {
    let now = Instant::now();
    let mut esc = Escapes::default();
    esc.press(now);
    esc.press(now + Duration::from_millis(1001));
    assert!(!esc.stop.load(Ordering::Acquire));
    esc.press(now + Duration::from_millis(2001));
    assert!(esc.stop.load(Ordering::Acquire));
}

#[cfg(test)]
#[test]
fn background_ignores_motion_click_wheel_typing_modified_and_repeated_escape() {
    let now = Instant::now();
    let mut esc = Escapes::default();
    for (kind, code, repeat, flags) in [
        (5, 200, 0, 0),
        (1, 0, 0, 0),
        (22, 0, 0, 0),
        (10, 3, 0, 0),
        (10, 53, 1, 0),
        (10, 53, 0, 1 << 17),
        (10, 53, 0, 1 << 18),
        (10, 53, 0, 1 << 19),
        (10, 53, 0, 1 << 20),
        (10, 53, 0, 1 << 23),
    ] {
        esc.key(kind, code, repeat, flags, now);
        assert!(esc.last.is_none() && !esc.interrupted.load(Ordering::Acquire));
    }
    esc.key(10, 53, 0, 0, now);
    assert!(!esc.stop.load(Ordering::Acquire));
    esc.key(10, 53, 0, 0, now + Duration::from_secs(1));
    assert!(esc.stop.load(Ordering::Acquire));
}
