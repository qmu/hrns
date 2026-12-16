//! Listen only. No event text, no logging and no synthetic input.
use super::{Owned, Ref};
use std::{
    ffi::c_void,
    ptr,
    sync::{
        Arc,
        atomic::{AtomicBool, Ordering},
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
    fn CGEventTapIsEnabled(tap: Ref) -> bool;
    fn CGEventGetIntegerValueField(event: Ref, field: u32) -> i64;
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
    last: Option<Instant>,
    stop: Arc<AtomicBool>,
}
impl Escapes {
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
    if kind != 10 {
        // disabled by timeout or user input
        esc.stop.store(true, Ordering::Release);
    } else if unsafe {
        CGEventGetIntegerValueField(event, 9) == 53 && CGEventGetIntegerValueField(event, 8) == 0
    } {
        esc.press(Instant::now());
    }
    event
}

pub(super) struct Tap {
    stop: Arc<AtomicBool>,
    thread: Option<thread::JoinHandle<()>>,
}

impl Tap {
    pub fn start() -> Option<Self> {
        if !unsafe { CGPreflightListenEventAccess() } {
            return None;
        }
        let stop = Arc::new(AtomicBool::new(false));
        let signal = stop.clone();
        let (tx, rx) = mpsc::sync_channel(1);
        let thread = thread::Builder::new()
            .name("desktop-escape".into())
            .spawn(move || {
                let mut context = Escapes {
                    last: None,
                    stop: signal.clone(),
                };
                unsafe {
                    // Session tap, head insertion, listen-only, keyDown only.
                    let Some(tap) = Owned::new(CGEventTapCreate(
                        1,
                        0,
                        1,
                        1 << 10,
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
                            }
                        }
                    }
                    signal.store(true, Ordering::Release);
                    CFMachPortInvalidate(tap.0);
                }
            })
            .ok()?;
        let tap = Self {
            stop,
            thread: Some(thread),
        };
        rx.recv_timeout(Duration::from_secs(2)).ok()?;
        Some(tap)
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
