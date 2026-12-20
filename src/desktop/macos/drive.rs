//! Only cursor motion goes to the session. Send button, wheel and key
//! events directly to the pinned PID. Drive never activates an application.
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
    fn desktop_window_at_point(point: Location) -> u32;
    fn desktop_create_mouse_event(
        source: Ref,
        window: u32,
        kind: u32,
        point: Location,
        number: u16,
    ) -> Ref;
    fn CGEventSetTimestamp(event: Ref, timestamp: u64);
    fn clock_gettime_nsec_np(clock: libc::clockid_t) -> u64;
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

fn pointer_hit([x, y]: [f64; 2]) -> (i32, u32) {
    unsafe {
        (
            desktop_frontmost_pid(),
            desktop_window_at_point(Location { x, y }),
        )
    }
}

fn require_hit(pin: (i32, u32), hit: (i32, u32)) -> Result<()> {
    if hit.1 != 0 && hit.1 != pin.1 {
        bail!("unsupported_covered_window")
    }
    if hit.0 <= 1 || hit.1 == 0 || hit.0 != pin.0 {
        bail!("unsupported_pointer_target")
    }
    Ok(())
}

pub(super) fn check_point(target: &Target, point: [f64; 2]) -> Result<()> {
    require_hit((target.pid, target.window), pointer_hit(point))
}

pub(super) struct Drive {
    source: Owned,
    pub nonce: i64,
}

const LEFT_DRAGGED: u32 = 6;
const NON_COALESCED: u64 = 0x100; // kCGEventFlagMaskNonCoalesced
const DRAG_MOVES: usize = 8;
const DRAG_INTERVAL: Duration = Duration::from_millis(12);

// A convex path between the checked endpoints, including short and reverse drags.
pub(super) fn drag_samples(start: Point, end: Point) -> [(u32, [f64; 2]); DRAG_MOVES + 2] {
    let [x, y] = start.map(f64::from);
    let [u, v] = end.map(f64::from);
    std::array::from_fn(|i| {
        if i == 0 {
            (1, [x, y]) // leftMouseDown
        } else if i <= DRAG_MOVES {
            let t = i as f64 / DRAG_MOVES as f64;
            (LEFT_DRAGGED, [x + (u - x) * t, y + (v - y) * t])
        } else {
            (2, [u, v]) // leftMouseUp
        }
    })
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

    fn event(nonce: i64, raw: Ref, flags: u64) -> Result<Owned> {
        let e = Owned::new(raw).context("action_failed")?;
        unsafe {
            CGEventSetFlags(e.0, flags);
            CGEventSetIntegerValueField(e.0, 42, nonce);
        }
        Ok(e)
    }

    pub fn current() -> Result<[f64; 2]> {
        let current = Owned::new(unsafe { CGEventCreate(ptr::null()) }).context("action_failed")?;
        Ok(position(current.0))
    }

    pub fn move_to(
        &self,
        target: &Target,
        [x, y]: [f64; 2],
        active: &dyn Fn() -> bool,
    ) -> Result<()> {
        let e = Self::event(
            self.nonce,
            unsafe { CGEventCreateMouseEvent(self.source.0, 5, Location { x, y }, 0) },
            0,
        )?;
        if !active() {
            bail!("cancelled")
        }
        check_point(target, position(e.0))?;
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

    fn mouse_events(
        source: Ref,
        nonce: i64,
        window: u32,
        start: Point,
        end: Option<Point>,
    ) -> Result<Vec<Owned>> {
        // One positive event number pairs the down, held moves and release.
        use std::sync::atomic::AtomicU16;
        static NEXT: AtomicU16 = AtomicU16::new(0);
        let number = NEXT.fetch_add(1, Ordering::Relaxed) % 32767 + 1;
        let mouse = |kind, [x, y]: [f64; 2]| -> Result<Owned> {
            Self::event(
                nonce,
                unsafe {
                    desktop_create_mouse_event(source, window, kind, Location { x, y }, number)
                },
                if kind == LEFT_DRAGGED {
                    NON_COALESCED
                } else {
                    0
                },
            )
        };
        if let Some(end) = end {
            drag_samples(start, end)
                .into_iter()
                .map(|(kind, at)| mouse(kind, at))
                .collect()
        } else {
            let at = start.map(f64::from);
            Ok(vec![mouse(1, at)?, mouse(2, at)?])
        }
    }

    pub(super) fn drag(
        &self,
        target: &Target,
        start: Point,
        end: Point,
        validate: &dyn Fn() -> Result<()>,
        live: &dyn Fn() -> bool,
        first_input: &mut Option<Input>,
    ) -> Result<()> {
        // Allocate even the release before the final AX check. Timestamp on
        // posting so preallocation does not collapse the gesture in AppKit.
        let events =
            Self::mouse_events(self.source.0, self.nonce, target.window, start, Some(end))?;
        validate()?;
        Self::post_mouse(target, &events, live, first_input)
    }

    fn post_mouse(
        target: &Target,
        events: &[Owned],
        live: &dyn Fn() -> bool,
        first_input: &mut Option<Input>,
    ) -> Result<()> {
        post_gesture(
            (target.pid, target.window),
            events,
            live,
            first_input,
            pointer_hit,
            |event| unsafe {
                CGEventSetTimestamp(event.0, clock_gettime_nsec_np(libc::CLOCK_UPTIME_RAW));
                CGEventPostToPid(target.pid, event.0);
            },
        )
    }

    pub fn send(
        &self,
        target: &Target,
        cmd: &Command,
        validate: &dyn Fn() -> Result<()>,
        first_input: &mut Option<Input>,
    ) -> Result<()> {
        // Keep keyboard chords together after validation.
        let mut post = |events: &[Owned]| -> Result<()> {
            validate()?;
            for e in events {
                unsafe { CGEventPostToPid(target.pid, e.0) }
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
            Command::Click(p) => {
                let events = Self::mouse_events(source, self.nonce, target.window, *p, None)?;
                validate()?;
                Self::post_mouse(target, &events, &|| true, first_input)
            }
            Command::Scroll(p, dx, dy) => {
                let e = Self::event(
                    self.nonce,
                    unsafe { CGEventCreateScrollWheelEvent2(source, 0, 2, *dy, *dx, 0) },
                    0,
                )?;
                unsafe { CGEventSetLocation(e.0, point(*p)) }
                validate()?;
                Self::post_mouse(target, &[e], &|| true, first_input)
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

// A wheel event, a click pair, or a complete drag. Check the actual
// event location immediately before every post, including a cleanup release.
fn post_gesture(
    pin: (i32, u32),
    events: &[Owned],
    live: &dyn Fn() -> bool,
    first_input: &mut Option<Input>,
    mut hit: impl FnMut([f64; 2]) -> (i32, u32),
    mut post: impl FnMut(&Owned),
) -> Result<()> {
    let drag = events.len() == DRAG_MOVES + 2;
    for (i, event) in events.iter().enumerate() {
        if drag && i > 0 {
            std::thread::sleep(DRAG_INTERVAL);
        }
        let cancelled = !live();
        let at = hit(position(event.0));
        let check = if cancelled {
            Err(err!("cancelled"))
        } else {
            require_hit(pin, at)
        };
        if let Err(reason) = check {
            if drag && i > 0 && (i <= DRAG_MOVES || cancelled) {
                // Only release at the last posted point if it still belongs
                // to the pin. Never send the next move or a global mouse-up.
                let last = events[i - 1].0;
                let up = &events[DRAG_MOVES + 1];
                unsafe { CGEventSetLocation(up.0, CGEventGetLocation(last)) }
                if require_hit(pin, hit(position(up.0))).is_ok() {
                    post(up);
                }
            }
            return Err(reason);
        }
        post(event);
        first_input.get_or_insert_with(|| Input::Events(crate::desktop::run::clock_ns()));
    }
    Ok(())
}

#[test]
fn covered_pointer_never_posts_to_another_window() {
    let pin = (740, 113);
    let events =
        Drive::mouse_events(ptr::null(), 12345, pin.1, [396, 249], Some([538, 357])).unwrap();
    for (other, reason) in [
        ((740, 119), "unsupported_covered_window"),
        ((731, 112), "unsupported_covered_window"),
        ((731, 113), "unsupported_pointer_target"),
        ((740, 0), "unsupported_pointer_target"),
    ] {
        let mut sent = None;
        let mut posts = vec![];
        let result = post_gesture(
            pin,
            &events,
            &|| true,
            &mut sent,
            |_| other,
            |event| posts.push(position(event.0)),
        );
        assert!(
            posts.is_empty() && sent.is_none(),
            "unexpected posts: {posts:?}"
        );
        assert_eq!(result.unwrap_err().to_string(), reason);
    }
}

#[test]
fn covered_pointer_checks_click_release_and_drag_cleanup() {
    use std::cell::Cell;
    unsafe extern "C" {
        fn CGEventGetType(event: Ref) -> u32;
    }
    let pin = (740, 113);
    let start = [396, 249];
    for (end, can_release) in [
        (None, false),
        (Some([538, 357]), false),
        (Some([538, 357]), true),
    ] {
        let events = Drive::mouse_events(ptr::null(), 12345, pin.1, start, end).unwrap();
        let mut sent = None;
        let down = Cell::new(false);
        let mut posts = vec![];
        let result = post_gesture(
            pin,
            &events,
            &|| end.is_none() || !down.get(),
            &mut sent,
            |point| {
                if !down.get() || (can_release && point == start.map(f64::from)) {
                    pin
                } else {
                    (740, 119)
                }
            },
            |event| {
                down.set(true);
                posts.push(unsafe { CGEventGetType(event.0) });
            },
        );
        let reason = if end.is_some() {
            "cancelled"
        } else {
            "unsupported_covered_window"
        };
        assert_eq!(result.unwrap_err().to_string(), reason);
        assert_eq!(posts, if can_release { vec![1, 2] } else { vec![1] });
        assert!(matches!(sent, Some(Input::Events(_))));
    }
}

#[test]
fn covered_pointer_stops_even_after_a_verified_down() {
    let pin = (740, 113);
    let events =
        Drive::mouse_events(ptr::null(), 12345, pin.1, [396, 249], Some([538, 357])).unwrap();
    for blocked in [1, 4, DRAG_MOVES + 1, events.len()] {
        let mut sent = None;
        let mut posts = vec![];
        let mut checks = 0;
        let result = post_gesture(
            pin,
            &events,
            &|| true,
            &mut sent,
            |point| {
                if checks >= blocked {
                    return (740, 119);
                }
                assert_eq!(point, position(events[checks].0));
                checks += 1;
                pin
            },
            |event| posts.push(position(event.0)),
        );
        assert_eq!(posts.len(), blocked);
        assert!(matches!(sent, Some(Input::Events(_))));
        if blocked == events.len() {
            result.unwrap();
            assert_eq!(checks, events.len());
        } else {
            assert_eq!(
                result.unwrap_err().to_string(),
                "unsupported_covered_window"
            );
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

#[test]
fn canvas_drag_is_a_bounded_left_button_sequence() {
    for end in [[538, 357], [384, 249], [396, 248]] {
        let events = drag_samples([396, 249], end);
        assert!((5..=16).contains(&events.len()), "{}", events.len());
        let last = events.len() - 1;
        assert!((60..=200).contains(&(DRAG_INTERVAL.as_millis() * last as u128)));
        for (i, &(event, [x, y])) in events.iter().enumerate() {
            let kind = match i {
                0 => 1,
                n if n == last => 2,
                _ => 6,
            };
            assert_eq!(event, kind);
            let t = i.min(last - 1) as f64 / (last - 1) as f64;
            assert!((x - (396. + t * (end[0] - 396) as f64)).abs() < 0.001);
            assert!((y - (249. + t * (end[1] - 249) as f64)).abs() < 0.001);
        }
    }
}

#[test]
fn canvas_drag_native_fields() {
    unsafe extern "C" {
        fn desktop_mouse_window(event: Ref) -> u32;
        fn CGEventGetType(event: Ref) -> u32;
        fn CGEventGetIntegerValueField(event: Ref, field: u32) -> i64;
        fn CGEventGetFlags(event: Ref) -> u64;
        fn CGEventGetDoubleValueField(event: Ref, field: u32) -> f64;
    }
    // Inspect the actual CGEvents, without posting anything on this machine.
    // CoreGraphics also permits construction with a null source in headless tests.
    let private = Owned::new(unsafe { CGEventSourceCreate(-1) });
    let source = private.as_ref().map_or(ptr::null(), |s| s.0);
    let nonce = 12345;
    let window = 111;
    assert!(Drive::mouse_events(source, nonce, 0, [10, 10], None).is_err());
    let click = Drive::mouse_events(source, nonce, window, [10, 10], None).unwrap();
    assert_eq!(click.len(), 2);
    let events = Drive::mouse_events(source, nonce, window, [396, 249], Some([538, 357])).unwrap();
    assert_eq!(events.len(), DRAG_MOVES + 2);
    for gesture in [&events, &click] {
        let number = unsafe { CGEventGetIntegerValueField(gesture[0].0, 0) };
        for event in gesture {
            unsafe {
                CGEventSetTimestamp(event.0, clock_gettime_nsec_np(libc::CLOCK_UPTIME_RAW));
                assert_eq!(desktop_mouse_window(event.0), window);
                assert_eq!(CGEventGetIntegerValueField(event.0, 91), i64::from(window));
                assert_eq!(CGEventGetIntegerValueField(event.0, 92), i64::from(window));
                assert_ne!(number, 0);
                assert_eq!(CGEventGetIntegerValueField(event.0, 0), number);
                assert_eq!(CGEventGetIntegerValueField(event.0, 1), 1);
                assert_eq!(CGEventGetIntegerValueField(event.0, 3), 0);
                assert_eq!(CGEventGetIntegerValueField(event.0, 42), nonce);
                assert_eq!(
                    CGEventGetDoubleValueField(event.0, 2) > 0.,
                    CGEventGetType(event.0) != 2
                );
            }
        }
    }
    for (event, (kind, at)) in events.iter().zip(drag_samples([396, 249], [538, 357])) {
        unsafe {
            assert_eq!(CGEventGetType(event.0), kind);
            assert_eq!(
                CGEventGetFlags(event.0) & NON_COALESCED != 0,
                kind == LEFT_DRAGGED
            );
        }
        assert_eq!(position(event.0), at);
    }
}
