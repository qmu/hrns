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
    fn CGEventSourceSetUserData(source: Ref, data: i64);
    fn CGEventSetType(event: Ref, kind: u32);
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
            bail!("Event posting permission required")
        }
        let mut bytes = [0; 8];
        getrandom::getrandom(&mut bytes).context("event nonce unavailable")?;
        Self::with_nonce(i64::from_ne_bytes(bytes) | 1)
    }

    fn with_nonce(nonce: i64) -> Result<Self> {
        let source =
            Owned::new(unsafe { CGEventSourceCreate(-1) }).context("event source unavailable")?;
        unsafe {
            CGEventSourceSetLocalEventsSuppressionInterval(source.0, 0.);
            CGEventSourceSetUserData(source.0, nonce);
        }
        Ok(Self { source, nonce })
    }

    fn event(&self, raw: Ref, flags: u64) -> Result<Owned> {
        let e = Owned::new(raw).context("action_failed")?;
        unsafe {
            CGEventSetFlags(e.0, flags);
            CGEventSetIntegerValueField(e.0, 42, self.nonce);
        }
        Ok(e)
    }

    pub fn current() -> Result<[f64; 2]> {
        let current = Owned::new(unsafe { CGEventCreate(ptr::null()) }).context("action_failed")?;
        Ok(position(current.0))
    }

    pub fn move_to(&self, [x, y]: [f64; 2], active: &dyn Fn() -> bool) -> Result<()> {
        let e = self.event(
            unsafe { CGEventCreateMouseEvent(self.source.0, 5, Location { x, y }, 0) },
            0,
        )?;
        if !active() {
            bail!("cancelled")
        }
        unsafe { CGEventPost(0, e.0) }
        Ok(())
    }

    fn keys(&self, code: u16, flags: u64, text: &[u16]) -> Result<Vec<Owned>> {
        let make = |key, down, modifier| -> Result<Owned> {
            let event = Owned::new(unsafe { CGEventCreateKeyboardEvent(self.source.0, key, down) })
                .context("action_failed")?;
            unsafe {
                if modifier {
                    CGEventSetType(event.0, 12); // kCGEventFlagsChanged
                } else if !text.is_empty() {
                    CGEventKeyboardSetUnicodeString(event.0, text.len(), text.as_ptr());
                }
                CGEventSetFlags(event.0, if modifier && !down { 0 } else { flags });
                CGEventSetIntegerValueField(event.0, 42, self.nonce);
            }
            Ok(event)
        };
        if flags == 0 {
            Ok(vec![make(code, true, false)?, make(code, false, false)?])
        } else {
            // The bounded key table allows only Command (virtual key 55).
            Ok(vec![
                make(55, true, true)?,
                make(code, true, false)?,
                make(code, false, false)?,
                make(55, false, true)?,
            ])
        }
    }

    fn text_events(&self, chunk: &[u16]) -> Result<Vec<Owned>> {
        if !(1..=16).contains(&chunk.len()) {
            bail!("invalid_target")
        }
        self.keys(0, 0, chunk)
    }

    pub(super) fn post_text(&self, pid: i32, chunk: &[u16], live: &dyn Fn() -> bool) -> Result<()> {
        let events = self.text_events(chunk)?;
        if !live() {
            bail!("cancelled")
        }
        for event in &events {
            unsafe { CGEventPostToPid(pid, event.0) }
        }
        Ok(())
    }

    pub fn send(
        &self,
        pid: i32,
        cmd: &Command,
        validate: &dyn Fn() -> Result<()>,
        first_input: &mut Option<Input>,
    ) -> Result<()> {
        // Allocate the whole chord before validation. No fallible work or
        // cancellation between a down and its matching release.
        let mut post = |events: &[Owned]| -> Result<()> {
            validate()?;
            for e in events {
                unsafe { CGEventPostToPid(pid, e.0) }
            }
            first_input.get_or_insert_with(|| Input::Events(crate::desktop::run::clock_ns()));
            Ok(())
        };
        let source = self.source.0;
        let point = |p: Point| Location {
            x: p[0] as f64,
            y: p[1] as f64,
        };
        match cmd {
            Command::Click(p) | Command::Drag(p, _) => {
                let mouse = |kind, at| -> Result<Owned> {
                    let e = self.event(
                        unsafe { CGEventCreateMouseEvent(source, kind, point(at), 0) },
                        0,
                    )?;
                    unsafe { CGEventSetIntegerValueField(e.0, 1, 1) }
                    Ok(e)
                };
                if let Command::Drag(_, end) = cmd {
                    // One bounded gesture, allocated and revalidated as a unit.
                    post(&[mouse(1, *p)?, mouse(6, *end)?, mouse(2, *end)?])
                } else {
                    post(&[mouse(1, *p)?, mouse(2, *p)?])
                }
            }
            Command::Scroll(p, dx, dy) => {
                let e = self.event(
                    unsafe { CGEventCreateScrollWheelEvent2(source, 0, 2, *dy, *dx, 0) },
                    0,
                )?;
                unsafe { CGEventSetLocation(e.0, point(*p)) }
                post(&[e])
            }
            Command::Key(name) => {
                let (code, flags) = key_code(name).context("invalid_target")?;
                post(&self.keys(code, flags, &[])?)
            }
            Command::Type(text) => {
                for c in text.chars() {
                    post(&self.keys(0, 0, c.encode_utf16(&mut [0; 2]))?)?;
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
        assert!(
            start.elapsed() < Duration::from_secs(2),
            "takeover never observed"
        );
        std::thread::yield_now();
    }
    let delay = Duration::from_nanos(tap.delay_ns.load(Ordering::Acquire));
    eprintln!("takeover_ms={:.2}", delay.as_secs_f64() * 1000.0);
    assert!(delay < Duration::from_millis(50), "takeover exceeded 50 ms");
}

#[test]
#[ignore = "requires a GUI session for CGEventSourceCreate"]
fn chord_including_flags_and_unicode_carries_nonce() {
    unsafe extern "C" {
        fn CGEventGetIntegerValueField(event: Ref, field: u32) -> i64;
        fn CGEventGetType(event: Ref) -> u32;
        fn CGEventGetFlags(event: Ref) -> u64;
    }
    let drive = Drive::with_nonce(12345).unwrap();
    let (code, flags) = key_code("cmd+f").unwrap();
    let keys = drive.keys(code, flags, &[]).unwrap();
    let kinds: Vec<_> = keys
        .iter()
        .map(|e| unsafe { CGEventGetType(e.0) })
        .collect();
    assert_eq!(kinds, [12, 10, 11, 12]);
    assert_eq!(unsafe { CGEventGetFlags(keys[3].0) } & flags, 0);
    for e in keys.into_iter().chain(drive.keys(0, 0, &[0x96ea]).unwrap()) {
        assert_eq!(unsafe { CGEventGetIntegerValueField(e.0, 42) }, drive.nonce);
    }
}

#[test]
fn l3fix14_pid_save_chord_only_sets_command() {
    unsafe extern "C" {
        fn CGEventGetFlags(event: Ref) -> u64;
        fn CGEventGetType(event: Ref) -> u32;
        fn CGEventGetIntegerValueField(event: Ref, field: u32) -> i64;
    }
    // Construct the chord without posting to any process.
    let drive = Drive::with_nonce(12345).unwrap();
    let (code, flags) = key_code("cmd+s").unwrap();
    assert_eq!((code, flags), (1, 1 << 20));
    let events = drive.keys(code, flags, &[]).unwrap();
    assert_eq!(events.len(), 4);
    for (event, (kind, key, mask)) in
        events
            .iter()
            .zip([(12, 55, flags), (10, 1, flags), (11, 1, flags), (12, 55, 0)])
    {
        assert_eq!(unsafe { CGEventGetType(event.0) }, kind);
        assert_eq!(unsafe { CGEventGetIntegerValueField(event.0, 9) }, key);
        assert_eq!(unsafe { CGEventGetFlags(event.0) }, mask);
        assert_eq!(
            unsafe { CGEventGetIntegerValueField(event.0, 42) },
            drive.nonce
        );
    }
}

#[test]
fn background_text_events_are_unmodified_unicode_pairs() {
    unsafe extern "C" {
        fn CGEventGetFlags(event: Ref) -> u64;
        fn CGEventGetType(event: Ref) -> u32;
        fn CGEventGetIntegerValueField(event: Ref, field: u32) -> i64;
    }
    // Construct only. Never post an event from a unit test.
    let drive = Drive::with_nonce(12345).unwrap();
    let events = drive
        .text_events(&"日本😀".encode_utf16().collect::<Vec<_>>())
        .unwrap();
    assert_eq!(events.len(), 2);
    for (event, kind) in events.iter().zip([10, 11]) {
        assert_eq!(unsafe { CGEventGetFlags(event.0) }, 0);
        assert_eq!(unsafe { CGEventGetType(event.0) }, kind);
        assert_eq!(unsafe { CGEventGetIntegerValueField(event.0, 9) }, 0);
    }
}
