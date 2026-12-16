//! Only cursor motion goes to the session. Send the click, wheel and key
//! events directly to the pinned PID, even if focus changes during posting.
use super::*;
#[repr(C)]
#[derive(Clone, Copy)]
struct Location {
    x: f64,
    y: f64,
}
#[link(name = "CoreGraphics", kind = "framework")]
unsafe extern "C" {
    fn CGPreflightPostEventAccess() -> bool;
    fn CGEventSourceCreate(state: i32) -> Ref;
    fn CGEventSourceSetLocalEventsSuppressionInterval(source: Ref, seconds: f64);
    fn CGEventCreate(source: Ref) -> Ref;
    fn CGEventGetLocation(event: Ref) -> Location;
    fn CGEventSetLocation(event: Ref, point: Location);
    fn CGEventCreateMouseEvent(source: Ref, kind: u32, point: Location, button: u32) -> Ref;
    fn CGEventCreateKeyboardEvent(source: Ref, key: u16, down: bool) -> Ref;
    fn CGEventKeyboardSetUnicodeString(event: Ref, len: usize, chars: *const u16);
    fn CGEventSetFlags(event: Ref, flags: u64);
    fn CGEventCreateScrollWheelEvent2(
        source: Ref,
        units: u32,
        count: u32,
        y: i32,
        x: i32,
        z: i32,
    ) -> Ref;
    fn CGEventSetIntegerValueField(event: Ref, field: u32, value: i64);
    fn CGEventPost(tap: u32, event: Ref);
    fn CGEventPostToPid(pid: i32, event: Ref);
}

pub(super) fn position(event: Ref) -> [f64; 2] {
    let p = unsafe { CGEventGetLocation(event) };
    [p.x, p.y]
}

pub(super) struct Drive {
    source: Owned,
    pub nonce: i64,
}

impl Drive {
    pub fn new() -> Result<Self> {
        if !unsafe { CGPreflightPostEventAccess() } {
            bail!("Accessibility permission required")
        }
        let mut bytes = [0; 8];
        getrandom::getrandom(&mut bytes).context("event nonce unavailable")?;
        let source =
            Owned::new(unsafe { CGEventSourceCreate(-1) }).context("event source unavailable")?;
        unsafe { CGEventSourceSetLocalEventsSuppressionInterval(source.0, 0.) };
        Ok(Self {
            source,
            nonce: i64::from_ne_bytes(bytes) | 1,
        })
    }

    fn event(&self, raw: Ref, flags: u64) -> Result<Owned> {
        let e = Owned::new(raw).context("action_failed")?;
        unsafe {
            CGEventSetFlags(e.0, flags);
            CGEventSetIntegerValueField(e.0, 42, self.nonce);
        }
        Ok(e)
    }

    pub fn glide(&self, point: Point, active: &dyn Fn() -> bool) -> Result<()> {
        let current = Owned::new(unsafe { CGEventCreate(ptr::null()) }).context("action_failed")?;
        let [x, y] = position(current.0);
        for i in 1..=16 {
            let t = i as f64 / 16.;
            let u = t * t * (3. - 2. * t);
            let pos = Location {
                x: x + (point[0] as f64 - x) * u,
                y: y + (point[1] as f64 - y) * u,
            };
            let e = self.event(
                unsafe { CGEventCreateMouseEvent(self.source.0, 5, pos, 0) },
                0,
            )?;
            if !active() {
                bail!("cancelled")
            }
            unsafe { CGEventPost(0, e.0) }
            std::thread::sleep(Duration::from_millis(6));
        }
        Ok(())
    }

    pub fn send(&self, pid: i32, cmd: &Command, validate: &dyn Fn() -> Result<()>) -> Result<()> {
        // Preallocate both events. No waits, AX calls, allocations or fallible
        // work between down and up, even when takeover races the pair.
        let pair = |down: Owned, up: Owned| -> Result<()> {
            validate()?;
            unsafe {
                CGEventPostToPid(pid, down.0);
                CGEventPostToPid(pid, up.0);
            }
            Ok(())
        };
        let source = self.source.0;
        let key = |code, flags, text: &[u16]| {
            let make = |down| -> Result<Owned> {
                let e = self.event(
                    unsafe { CGEventCreateKeyboardEvent(source, code, down) },
                    flags,
                )?;
                if !text.is_empty() {
                    unsafe { CGEventKeyboardSetUnicodeString(e.0, text.len(), text.as_ptr()) }
                }
                Ok(e)
            };
            pair(make(true)?, make(false)?)
        };
        let point = |p: Point| Location {
            x: p[0] as f64,
            y: p[1] as f64,
        };
        match cmd {
            Command::Click(p) => {
                let mouse = |kind| -> Result<Owned> {
                    let e = self.event(
                        unsafe { CGEventCreateMouseEvent(source, kind, point(*p), 0) },
                        0,
                    )?;
                    unsafe { CGEventSetIntegerValueField(e.0, 1, 1) }
                    Ok(e)
                };
                pair(mouse(1)?, mouse(2)?)
            }
            Command::Scroll(p, dx, dy) => {
                let e = self.event(
                    unsafe { CGEventCreateScrollWheelEvent2(source, 0, 2, *dy, *dx, 0) },
                    0,
                )?;
                unsafe { CGEventSetLocation(e.0, point(*p)) }
                validate()?;
                unsafe { CGEventPostToPid(pid, e.0) }
                Ok(())
            }
            Command::Key(name) => {
                let (code, flags) = key_code(name).context("invalid_target")?;
                key(code, flags, &[])
            }
            Command::Type(text) => {
                for c in text.chars() {
                    key(0, 0, c.encode_utf16(&mut [0; 2]))?;
                }
                Ok(())
            }
            _ => bail!("invalid_target"),
        }
    }
}

#[cfg(test)]
#[test]
#[ignore = "requires Input Monitoring and event posting permissions"]
fn takeover_latency() {
    if !unsafe { CGPreflightPostEventAccess() } {
        println!("SKIP: Accessibility permission required");
        return;
    }
    let Some(tap) = escape::Tap::start(Some(123)) else {
        println!("SKIP: Input Monitoring listener unavailable");
        return;
    };
    // Send only a motion sample at the existing pointer position. Explicit
    // deltas exercise the real session tap without a click or key press.
    let current = Owned::new(unsafe { CGEventCreate(ptr::null()) }).unwrap();
    let point = unsafe { CGEventGetLocation(current.0) };
    let event = Owned::new(unsafe { CGEventCreateMouseEvent(ptr::null(), 5, point, 0) }).unwrap();
    unsafe {
        CGEventSetIntegerValueField(event.0, 4, 13);
        CGEventSetIntegerValueField(event.0, 42, 0);
    }
    assert!(!tap.cancelled());
    // CGEventPost itself can block for hundreds of ms in the window server, so the
    // bound is measured from the event timestamp to the abort flag inside the tap.
    let start = Instant::now();
    unsafe { CGEventPost(0, event.0) }
    while !tap.interrupted.load(Ordering::Acquire) {
        assert!(start.elapsed() < Duration::from_secs(2), "takeover never observed");
        std::thread::yield_now();
    }
    let delay = Duration::from_nanos(tap.delay_ns.load(Ordering::Acquire));
    eprintln!("takeover_ms={:.2}", delay.as_secs_f64() * 1000.0);
    assert!(delay < Duration::from_millis(50), "takeover exceeded 50 ms");
}
