//! Drive posts checked pointer events through the HID tap. Keys and text
//! stay PID-directed. Drive never activates an application.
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
    fn CGEventSetDoubleValueField(event: Ref, field: u32, value: f64);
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
    fn CGEventGetIntegerValueField(event: Ref, field: u32) -> i64;
    fn CGEventSetIntegerValueField(event: Ref, field: u32, value: i64);
    fn CGEventPost(tap: u32, event: Ref);
    fn CGEventPostToPid(pid: i32, event: Ref);
}

pub(super) fn position(event: Ref) -> [f64; 2] {
    let p = unsafe { CGEventGetLocation(event) };
    [p.x, p.y]
}

// The cursor may start outside the pinned window, or cross another one on its
// way. No event is posted there: the check runs before every post. Only the
// last point, the target, has to pass. Cancellation always ends the glide.
pub(super) fn glide_step(moved: Result<()>, last: bool) -> Result<bool> {
    match moved {
        Err(e)
            if !last
                && matches!(
                    e.to_string().as_str(),
                    "unsupported_pointer_target" | "unsupported_covered_window"
                ) =>
        {
            Ok(false)
        }
        moved => moved.map(|()| true),
    }
}

pub(super) fn moves_pointer(cmd: &Command) -> bool {
    // Press, focus and set start with a real click in drive.
    matches!(
        cmd,
        Command::Click(_)
            | Command::Drag(..)
            | Command::Scroll(..)
            | Command::Press(_)
            | Command::Focus(_)
            | Command::Set(..)
            | Command::Rename(..)
    )
}

fn element_at([x, y]: [f64; 2]) -> Option<Owned> {
    let system = Owned::new(unsafe { AXUIElementCreateSystemWide() })?;
    let mut item = ptr::null();
    unsafe {
        if AXUIElementSetMessagingTimeout(system.0, 0.3) != 0
            || AXUIElementCopyElementAtPosition(system.0, x as f32, y as f32, &mut item) != 0
        {
            return None;
        }
    }
    Owned::new(item)
}

// Keep the hit test independent of the overlay and the visual window stack.
// Only follow window relationships, never names, frames or arbitrary parents.
trait HitElement: Sized {
    fn pid(&self) -> Option<i32>;
    fn role(&self) -> Option<String>;
    fn matches(&self, other: &Self) -> bool;
    fn link(&self, name: &str) -> std::result::Result<Self, i32>;

    fn window_link(&self) -> Option<Self> {
        match self.link("AXWindow") {
            Ok(window) => Some(window),
            // Unsupported attribute or no value. Do not mask AX transport errors.
            Err(-25205 | -25212) => self.link("AXTopLevelUIElement").ok(),
            Err(_) => None,
        }
    }
}

impl HitElement for Owned {
    fn pid(&self) -> Option<i32> {
        let mut pid = 0;
        unsafe {
            (CFGetTypeID(self.0) == AXUIElementGetTypeID()
                && AXUIElementSetMessagingTimeout(self.0, 0.3) == 0
                && AXUIElementGetPid(self.0, &mut pid) == 0
                && pid > 1)
                .then_some(pid)
        }
    }
    fn role(&self) -> Option<String> {
        self.text("AXRole")
    }
    fn matches(&self, other: &Self) -> bool {
        self.same(other)
    }
    fn link(&self, name: &str) -> std::result::Result<Self, i32> {
        self.attr_status(name)
    }
}

fn require_window<T: HitElement>(element: &T, role: Option<&str>, pid: i32, pin: &T) -> Result<()> {
    if element.matches(pin) {
        return Ok(());
    }
    if role == Some("AXWindow") {
        bail!("unsupported_covered_window")
    }
    // A top-level group may itself point to the containing window.
    // Bound cyclic chains and never cross another window or process.
    let mut current = element.window_link();
    for _ in 0..4 {
        let node = current.context("unsupported_pointer_target")?;
        if node.pid().context("unsupported_pointer_target")? != pid {
            bail!("unsupported_covered_window")
        }
        if node.matches(pin) {
            return Ok(());
        }
        if node.role().context("unsupported_pointer_target")? == "AXWindow" {
            bail!("unsupported_covered_window")
        }
        current = node.window_link();
    }
    bail!("unsupported_pointer_target")
}

fn verify_hit<T: HitElement>(
    sample: &mut Option<serde_json::Value>,
    point: [f64; 2],
    pid: i32,
    window: Option<&T>,
    canvas: Option<&T>,
    hit: Option<T>,
    frontmost: impl FnOnce() -> i32,
) -> Result<T> {
    let owner = hit.as_ref().and_then(HitElement::pid);
    let role = owner.and_then(|_| hit.as_ref()?.role());
    let check = (|| -> Result<()> {
        if owner.context("unsupported_pointer_target")? != pid {
            bail!("unsupported_covered_window")
        }
        let pin = window.context("unsupported_pointer_target")?;
        let element = hit.as_ref().context("unsupported_pointer_target")?;
        require_window(element, role.as_deref(), pid, pin)?;
        if canvas.is_some_and(|original| !element.matches(original)) {
            bail!("target_changed")
        }
        if frontmost() != pid {
            bail!("unsupported_pointer_target")
        }
        Ok(())
    })();
    // Preserve the first refusal even if a cleanup release is accepted.
    if sample
        .as_ref()
        .is_none_or(|v| check.is_err() && v["accepted"] == true)
    {
        *sample = Some(json!({
            "point": point, "pid": owner, "role": role,
            "accepted": check.is_ok(), "probe_failed": owner.is_none()
        }));
    }
    check?;
    hit.context("unsupported_pointer_target")
}

pub(super) struct Drive {
    source: Owned,
    pointer: PointerDispatch,
    pub nonce: i64,
}

#[derive(Default)]
struct PointerDispatch {
    hit: std::cell::RefCell<Option<serde_json::Value>>,
    posted_source: std::cell::Cell<Option<i32>>,
    drag: std::cell::RefCell<Option<DragStats>>,
}

#[derive(Default, serde::Serialize)]
struct DragStats {
    events_created: usize,
    events_posted: usize,
    post_event_access: bool,
    cursor_after_down: Option<[f64; 2]>,
}

fn require_post_access(allowed: bool) -> Result<()> {
    if !allowed {
        bail!("unsupported_post_event_access")
    }
    Ok(())
}

const HID_EVENT_TAP: u32 = 0; // kCGHIDEventTap
const LEFT_DRAGGED: u32 = 6;
const HID_SYSTEM_STATE: i32 = 1; // kCGEventSourceStateHIDSystemState
const SOURCE_STATE_ID: u32 = 45; // kCGEventSourceStateID
const MOUSE_DELTA_X: u32 = 4;
const MOUSE_DELTA_Y: u32 = 5;
const BUTTON_HOLD: Duration = Duration::from_millis(60);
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
        // Preserve the existing PID-only keyboard path in background mode.
        if !unsafe { CGPreflightPostEventAccess() } {
            bail!("Event posting permission required")
        }
        Self::with_random_nonce()
    }

    pub(super) fn for_drive() -> Result<Self> {
        require_post_access(unsafe { CGPreflightPostEventAccess() })?;
        Self::with_random_nonce()
    }

    fn with_random_nonce() -> Result<Self> {
        let mut bytes = [0; 8];
        getrandom::getrandom(&mut bytes).context("event nonce unavailable")?;
        Self::with_nonce(i64::from_ne_bytes(bytes) | 1)
    }

    fn event_source(state: i32, nonce: i64) -> Result<Owned> {
        let source = Owned::new(unsafe { CGEventSourceCreate(state) })
            .context("event source unavailable")?;
        unsafe {
            CGEventSourceSetLocalEventsSuppressionInterval(source.0, 0.);
            CGEventSourceSetUserData(source.0, nonce);
        }
        Ok(source)
    }

    fn with_nonce(nonce: i64) -> Result<Self> {
        Ok(Self {
            source: Self::event_source(-1, nonce)?,
            nonce,
            pointer: PointerDispatch::default(),
        })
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

    pub(super) fn begin_drag(&self) -> Result<()> {
        self.pointer
            .begin_drag(unsafe { CGPreflightPostEventAccess() })
    }

    pub(super) fn take_pointer_hit(&self) -> Option<serde_json::Value> {
        self.pointer.take()
    }

    pub(super) fn check_point(
        &self,
        app: &PinnedApp,
        point: [f64; 2],
        canvas: Option<&Owned>,
    ) -> Result<Owned> {
        verify_hit(
            &mut self.pointer.hit.borrow_mut(),
            point,
            app.target.pid,
            app.window.as_ref(),
            canvas,
            element_at(point),
            || unsafe { desktop_frontmost_pid() },
        )
    }

    pub fn move_to(
        &self,
        app: &PinnedApp,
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
        // Motion is feedback, not the action's first input.
        self.post_pointer(app, &[e], None, active, &mut None)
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
}

impl PointerDispatch {
    fn mouse_events(
        &self,
        nonce: i64,
        window: u32,
        start: Point,
        end: Option<Point>,
    ) -> Result<Vec<Owned>> {
        if window == 0 {
            bail!("action_failed")
        }
        // One positive event number pairs the down, held moves and release.
        use std::sync::atomic::AtomicU16;
        static NEXT: AtomicU16 = AtomicU16::new(0);
        let number = NEXT.fetch_add(1, Ordering::Relaxed) % 32767 + 1;
        let source = Drive::event_source(HID_SYSTEM_STATE, nonce)?;
        let mouse = |kind, [x, y]: [f64; 2]| -> Result<Owned> {
            let event = Drive::event(
                nonce,
                unsafe { CGEventCreateMouseEvent(source.0, kind, Location { x, y }, 0) },
                0,
            )?;
            unsafe {
                CGEventSetIntegerValueField(event.0, 0, i64::from(number));
                CGEventSetIntegerValueField(event.0, 1, 1);
                CGEventSetDoubleValueField(event.0, 2, if kind == 2 { 0. } else { 1. });
            }
            Ok(event)
        };
        if let Some(end) = end {
            let mut previous = start.map(i64::from);
            drag_samples(start, end)
                .into_iter()
                .map(|(kind, at)| {
                    let event = mouse(kind, at)?;
                    if let Some(stats) = self.drag.borrow_mut().as_mut() {
                        stats.events_created += 1;
                    }
                    if kind == LEFT_DRAGGED {
                        // Difference rounded positions so even fractional steps
                        // sum to the requested displacement in either direction.
                        let next = at.map(|v| v.round() as i64);
                        unsafe {
                            CGEventSetIntegerValueField(
                                event.0,
                                MOUSE_DELTA_X,
                                next[0] - previous[0],
                            );
                            CGEventSetIntegerValueField(
                                event.0,
                                MOUSE_DELTA_Y,
                                next[1] - previous[1],
                            );
                        }
                        previous = next;
                    }
                    Ok(event)
                })
                .collect()
        } else {
            let at = start.map(f64::from);
            Ok(vec![mouse(1, at)?, mouse(2, at)?])
        }
    }
}

impl Drive {
    pub fn send_pointer(
        &self,
        app: &PinnedApp,
        element: &Owned,
        cmd: &Command,
        validate: &dyn Fn() -> Result<()>,
        live: &dyn Fn() -> bool,
        first_input: &mut Option<Input>,
    ) -> Result<()> {
        // Allocate even the release before the final AX check. Timestamp on
        // posting so preallocation does not collapse the gesture in AppKit.
        let target = &app.target;
        let source = self.source.0;
        let events = match cmd {
            Command::Click(p) => {
                self.pointer
                    .mouse_events(self.nonce, target.window, *p, None)?
            }
            Command::Drag(p, end) => {
                self.pointer
                    .mouse_events(self.nonce, target.window, *p, Some(*end))?
            }
            Command::Scroll([x, y], dx, dy) => {
                let e = Self::event(
                    self.nonce,
                    unsafe { CGEventCreateScrollWheelEvent2(source, 0, 2, *dy, *dx, 0) },
                    0,
                )?;
                unsafe {
                    CGEventSetLocation(
                        e.0,
                        Location {
                            x: f64::from(*x),
                            y: f64::from(*y),
                        },
                    )
                }
                vec![e]
            }
            _ => bail!("invalid_target"),
        };
        validate()?;
        let canvas = matches!(cmd, Command::Drag(..)).then_some(element);
        self.post_pointer(app, &events, canvas, live, first_input)
    }

    pub(super) fn rename_click(
        &self,
        app: &PinnedApp,
        point: Point,
        validate: &dyn Fn() -> Result<()>,
        live: &dyn Fn() -> bool,
        first: &mut Option<Input>,
    ) -> Result<()> {
        let events = self.pointer.mouse_events(self.nonce, app.target.window, point, None)?;
        self.pointer.post_gesture(
            app.driving, &events, live, first,
            |_| validate(),
            || unsafe { CGPreflightPostEventAccess() },
            Self::current,
            |tap, event| unsafe { CGEventPost(tap, event.0) },
        )
    }

    pub(super) fn rename_keys(
        &self,
        app: &PinnedApp,
        command: &Command,
        validate: &dyn Fn() -> Result<()>,
        first: &mut Option<Input>,
    ) -> Result<()> {
        self.send_keys(&app.target, command, &|| {
            require_post_access(unsafe { CGPreflightPostEventAccess() })?;
            validate()
        }, first)
    }

    pub(super) fn cleanup_escape(&self) -> Result<Vec<Owned>> {
        self.keys(53, 0, &[])
    }

    pub(super) fn send_cleanup_escape(&self, app: &PinnedApp, events: &[Owned]) -> Result<()> {
        require_post_access(unsafe { CGPreflightPostEventAccess() })?;
        let pid = app.target.pid;
        let identity = process(pid)?;
        if app.birth != (identity.pbi_start_tvsec, identity.pbi_start_tvusec) {
            bail!("target_changed")
        }
        for event in events {
            unsafe { CGEventPostToPid(pid, event.0) }
        }
        Ok(())
    }

    pub(super) fn send_item_drag(
        &self,
        app: &PinnedApp,
        start: Point,
        end: Point,
        validate: &dyn Fn() -> Result<()>,
        live: &dyn Fn() -> bool,
        first_input: &mut Option<Input>,
        source: &dyn Fn(Point) -> Result<()>,
        destination: &dyn Fn(Point) -> Result<()>,
    ) -> Result<()> {
        let events = self.pointer.mouse_events(self.nonce, app.target.window, start, Some(end))?;
        let escape = self.keys(53, 0, &[])?;
        validate()?;
        self.pointer.post_gesture_with_cleanup(
            app.driving,
            &events,
            live,
            first_input,
            |point| {
                if point == start.map(f64::from) {
                    source(start)
                } else if point == end.map(f64::from) {
                    destination(end)
                } else {
                    self.check_point(app, point, None).map(drop)
                }
            },
            || unsafe { CGPreflightPostEventAccess() },
            Self::current,
            |tap, event| unsafe { CGEventPost(tap, event.0) },
            Some(&|| self.send_cleanup_escape(app, &escape)),
        )
    }

    fn post_pointer(
        &self,
        app: &PinnedApp,
        events: &[Owned],
        canvas: Option<&Owned>,
        live: &dyn Fn() -> bool,
        first_input: &mut Option<Input>,
    ) -> Result<()> {
        self.pointer.post_gesture(
            app.driving,
            events,
            live,
            first_input,
            |point| self.check_point(app, point, canvas).map(drop),
            || unsafe { CGPreflightPostEventAccess() },
            Drive::current,
            |tap, event| unsafe { CGEventPost(tap, event.0) },
        )
    }

    pub fn send_keys(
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
        match cmd {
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

impl PointerDispatch {
    fn begin_drag(&self, access: bool) -> Result<()> {
        self.drag.replace(Some(DragStats {
            post_event_access: access,
            ..Default::default()
        }));
        require_post_access(access)
    }

    fn take(&self) -> Option<serde_json::Value> {
        // A later refusal can replace the sample after an earlier post.
        let source = self.posted_source.take();
        let drag = self.drag.take();
        let mut hit = self
            .hit
            .take()
            .or_else(|| drag.as_ref().map(|_| json!({})))?;
        if let Some(stats) = drag {
            hit["drag"] = json!(stats);
        }
        if let Some(state) = source {
            hit["tap"] = json!("kCGHIDEventTap");
            hit["source_state_id"] = json!(state);
        }
        Some(hit)
    }

    // One move or wheel event, a click pair, or a complete drag. Check the actual
    // event location immediately before every post, including a cleanup release.
    fn post_gesture(
        &self,
        driving: bool,
        events: &[Owned],
        live: &dyn Fn() -> bool,
        first_input: &mut Option<Input>,
        hit: impl FnMut([f64; 2]) -> Result<()>,
        preflight: impl FnMut() -> bool,
        cursor: impl Fn() -> Result<[f64; 2]>,
        dispatch: impl FnMut(u32, &Owned),
    ) -> Result<()> {
        self.post_gesture_with_cleanup(
            driving, events, live, first_input, hit, preflight, cursor, dispatch, None,
        )
    }

    fn post_gesture_with_cleanup(
        &self,
        driving: bool,
        events: &[Owned],
        live: &dyn Fn() -> bool,
        first_input: &mut Option<Input>,
        mut hit: impl FnMut([f64; 2]) -> Result<()>,
        mut preflight: impl FnMut() -> bool,
        cursor: impl Fn() -> Result<[f64; 2]>,
        mut dispatch: impl FnMut(u32, &Owned),
        escape: Option<&dyn Fn() -> Result<()>>,
    ) -> Result<()> {
        // Background also constructs Drive for PID-only keyboard input.
        if !driving {
            bail!("drive_disabled")
        }
        let drag = events.len() == DRAG_MOVES + 2;
        let mut post = |event: &Owned| -> Result<()> {
            let access = preflight();
            if let Some(stats) = self.drag.borrow_mut().as_mut() {
                stats.post_event_access = access;
            }
            require_post_access(access)?;
            let source = unsafe { CGEventGetIntegerValueField(event.0, SOURCE_STATE_ID) };
            unsafe { CGEventSetTimestamp(event.0, clock_gettime_nsec_np(libc::CLOCK_UPTIME_RAW)) }
            dispatch(HID_EVENT_TAP, event);
            first_input.get_or_insert_with(|| Input::Events(crate::desktop::run::clock_ns()));
            // CGEventPost has no acknowledgement. Count calls that returned,
            // excluding glides and the fresh null event used to read the cursor.
            if drag && let Some(stats) = self.drag.borrow_mut().as_mut() {
                if stats.events_posted == 0 {
                    stats.cursor_after_down = cursor().ok();
                }
                stats.events_posted += 1;
            }
            self.posted_source.set(Some(source as i32));
            Ok(())
        };
        for (i, event) in events.iter().enumerate() {
            let mut cancelled = false;
            if i > 0 {
                // Match the calibration press interval without delaying takeover.
                let delay = if i == 1 { BUTTON_HOLD } else { DRAG_INTERVAL };
                let start = Instant::now();
                loop {
                    if !live() {
                        cancelled = true;
                        break;
                    }
                    let remaining = delay.saturating_sub(start.elapsed());
                    if remaining.is_zero() {
                        break;
                    }
                    std::thread::sleep(DRAG_INTERVAL.min(remaining));
                }
            }
            let check = hit(position(event.0));
            cancelled |= !live();
            if cancelled || check.is_err() {
                if cancelled && events.len() == 2 && i == 1 && check.is_ok() {
                    // A click already pressed here. Complete only its checked up.
                    post(event)?;
                } else if drag && i > 0 && let Some(escape) = escape {
                    let up = &events[DRAG_MOVES + 1];
                    unsafe { CGEventSetLocation(up.0, CGEventGetLocation(events[0].0)) }
                    if hit(position(up.0)).is_ok() {
                        post(up)?;
                    } else {
                        escape()?;
                    }
                } else if drag && i > 0 && (i <= DRAG_MOVES || cancelled) {
                    // Only release at the last posted point if it still belongs
                    // to the pin. Never release at an unchecked point.
                    let last = events[i - 1].0;
                    let up = &events[DRAG_MOVES + 1];
                    unsafe { CGEventSetLocation(up.0, CGEventGetLocation(last)) }
                    if hit(position(up.0)).is_ok() {
                        post(up)?;
                    }
                }
                if cancelled {
                    bail!("cancelled")
                }
                return check;
            }
            post(event)?;
        }
        Ok(())
    }
}

#[test]
fn pointer_tap_denied_preflight_stops_before_hid_post() {
    let denied = PointerDispatch::default();
    assert_eq!(
        denied.begin_drag(false).unwrap_err().to_string(),
        "unsupported_post_event_access"
    );
    assert_eq!(
        denied.take().unwrap()["drag"],
        json!({
            "events_created": 0, "events_posted": 0,
            "post_event_access": false, "cursor_after_down": null
        })
    );
    for allowed in [0, 1] {
        let pointer = PointerDispatch::default();
        pointer.begin_drag(true).unwrap();
        let events = pointer
            .mouse_events(12345, 114, [396, 249], Some([538, 357]))
            .unwrap();
        let mut sent = None;
        let mut posts = 0;
        let mut checks = 0;
        let result = pointer.post_gesture(
            true,
            &events,
            &|| true,
            &mut sent,
            |_| Ok(()),
            || {
                checks += 1;
                checks <= allowed
            },
            || Ok([401., 250.]),
            |_, _| posts += 1,
        );
        assert_eq!(posts, allowed);
        assert_eq!(sent.is_some(), allowed > 0);
        assert_eq!(
            result.unwrap_err().to_string(),
            "unsupported_post_event_access"
        );
        let record = pointer.take().unwrap();
        assert_eq!(
            record["drag"],
            json!({
                "events_created": 10, "events_posted": allowed,
                "post_event_access": false, "cursor_after_down": (allowed > 0).then_some([401., 250.])
            })
        );
        assert_eq!(record.get("tap").is_some(), allowed > 0);
    }
}

#[test]
fn pointer_tap_drive_checks_each_event_before_hid_post() {
    use std::cell::Cell;
    let start = [396, 249];
    let source = ptr::null();
    let wheel = Drive::event(
        12345,
        unsafe { CGEventCreateScrollWheelEvent2(source, 0, 2, 5, 0, 0) },
        0,
    )
    .unwrap();
    let motion = Drive::event(
        12345,
        unsafe { CGEventCreateMouseEvent(source, 5, Location { x: 396., y: 249. }, 0) },
        0,
    )
    .unwrap();
    for events in [
        vec![motion],
        PointerDispatch::default()
            .mouse_events(12345, 114, start, None)
            .unwrap(),
        PointerDispatch::default()
            .mouse_events(12345, 114, start, Some([538, 357]))
            .unwrap(),
        vec![wheel],
    ] {
        let denied = PointerDispatch::default().post_gesture(
            true,
            &events,
            &|| true,
            &mut None,
            |_| Ok(()),
            || false,
            || panic!("cursor sampled without a down"),
            |_, _| panic!("posted without permission"),
        );
        assert_eq!(
            denied.unwrap_err().to_string(),
            "unsupported_post_event_access"
        );
        let checked = Cell::new(None);
        let mut posts = 0;
        let mut sent = None;
        PointerDispatch::default()
            .post_gesture(
                true,
                &events,
                &|| true,
                &mut sent,
                |point| {
                    assert!(checked.replace(Some(point)).is_none());
                    Ok(())
                },
                || true,
                || Ok([401., 250.]),
                |tap, event| {
                    assert_eq!(tap, 0); // kCGHIDEventTap
                    assert_eq!(checked.take(), Some(position(event.0)));
                    posts += 1;
                },
            )
            .unwrap();
        assert_eq!(posts, events.len());
        assert!(sent.is_some());
    }
}

#[test]
fn pointer_tap_background_never_posts() {
    let events = PointerDispatch::default()
        .mouse_events(12345, 114, [396, 249], None)
        .unwrap();
    let mut sent = None;
    let result = PointerDispatch::default().post_gesture(
        false,
        &events,
        &|| true,
        &mut sent,
        |_| Ok(()),
        || true,
        || Ok([401., 250.]),
        |_, _| panic!("background posted a pointer event"),
    );
    assert_eq!(result.unwrap_err().to_string(), "drive_disabled");
    assert!(sent.is_none());
}

#[test]
fn pointer_tap_failed_hit_never_posts() {
    let events = PointerDispatch::default()
        .mouse_events(12345, 114, [396, 249], Some([538, 357]))
        .unwrap();
    let mut sent = None;
    let result = PointerDispatch::default().post_gesture(
        true,
        &events,
        &|| true,
        &mut sent,
        |_| Err(err!("unsupported_pointer_target")),
        || true,
        || Ok([401., 250.]),
        |_, _| panic!("posted after failed hit"),
    );
    assert_eq!(
        result.unwrap_err().to_string(),
        "unsupported_pointer_target"
    );
    assert!(sent.is_none());
}

#[test]
fn drive_hit_keys_never_start_a_system_glide() {
    for line in ["key up", "key cmd+a", r#"type "abc""#] {
        assert!(!moves_pointer(&Command::parse(line).unwrap()), "{line}");
    }
    for line in [
        "click 10 20",
        "drag 10 20 30 40",
        "scroll 10 20 0 5",
        "press #1",
        "focus #1",
        r#"set #1 "x""#,
    ] {
        assert!(moves_pointer(&Command::parse(line).unwrap()), "{line}");
    }
}

#[test]
fn drive_ax_hit_in_pinned_window_allows_click() {
    check_ax_click(Some(712), Some(true), None);
}

#[test]
fn drive_ax_hit_foreign_pid_never_posts() {
    check_ax_click(Some(411), None, Some("unsupported_covered_window"));
}

#[test]
fn drive_ax_hit_other_window_never_posts() {
    check_ax_click(Some(712), Some(false), Some("unsupported_covered_window"));
}

#[test]
fn drive_ax_hit_failure_never_posts() {
    check_ax_click(None, None, Some("unsupported_pointer_target"));
    check_ax_click(Some(712), None, Some("unsupported_pointer_target"));
}

#[cfg(test)]
#[derive(Clone, Copy, PartialEq, Eq)]
struct MockHit(i32, &'static str, u32);

#[cfg(test)]
impl HitElement for MockHit {
    fn pid(&self) -> Option<i32> {
        Some(self.0)
    }
    fn role(&self) -> Option<String> {
        Some(self.1.into())
    }
    fn matches(&self, other: &Self) -> bool {
        self == other
    }
    fn link(&self, name: &str) -> std::result::Result<Self, i32> {
        match (name, self.2) {
            (_, 0) => Err(-25212),
            ("AXWindow", 1..=3) => Err(-25205),
            ("AXWindow", 4) => Err(-25204), // cannot complete
            ("AXTopLevelUIElement", 1) => Ok(*self),
            ("AXTopLevelUIElement", 2 | 4) => Ok(Self(self.0, "AXGroup", 114)),
            ("AXTopLevelUIElement", 3) => Ok(Self(411, "AXGroup", 114)),
            ("AXWindow", n) => Ok(Self(self.0, "AXWindow", n)),
            _ => panic!("unexpected AX attribute"),
        }
    }
}

#[cfg(test)]
fn check_ax_click(pid: Option<i32>, inside: Option<bool>, reason: Option<&str>) {
    let pin = MockHit(712, "AXWindow", 114);
    let events = PointerDispatch::default()
        .mouse_events(12345, pin.2, [396, 249], None)
        .unwrap();
    let log = PointerDispatch::default();
    let mut sent = None;
    let mut posts = 0;
    let mut checks = 0;
    let result = log.post_gesture(
        true,
        &events,
        &|| true,
        &mut sent,
        |point| {
            checks += 1;
            let hit = pid.map(|p| {
                MockHit(
                    p,
                    "AXImage",
                    match inside {
                        Some(true) => 114,
                        Some(false) => 115,
                        None => 0,
                    },
                )
            });
            verify_hit(
                &mut log.hit.borrow_mut(),
                point,
                pin.0,
                Some(&pin),
                None,
                hit,
                || pin.0,
            )
            .map(drop)
        },
        || true,
        || Ok([401., 250.]),
        |_, _| posts += 1,
    );
    assert_eq!(posts, if reason.is_none() { 2 } else { 0 });
    assert_eq!(checks, posts.max(1));
    assert_eq!(sent.is_some(), reason.is_none());
    assert_eq!(result.err().map(|e| e.to_string()).as_deref(), reason);
    let sample = log.take().unwrap();
    assert_eq!(
        sample.get("tap").and_then(|t| t.as_str()),
        reason.is_none().then_some("kCGHIDEventTap")
    );
    assert!(log.posted_source.get().is_none());
    assert_eq!(sample.get("source_state_id").is_some(), reason.is_none());
    assert_eq!(sample["pid"], json!(pid));
    assert_eq!(sample["role"], json!(pid.map(|_| "AXImage")));
    assert_eq!(sample["accepted"], reason.is_none());
    assert_eq!(sample["probe_failed"], pid.is_none());
    assert!(sample.get("windows").is_none());
    assert!(sample.get("value").is_none());
}

#[test]
fn drive_ax_hit_requires_bounded_same_pid_path_and_foreground() {
    let pin = MockHit(712, "AXWindow", 114);
    let check = |hit, front| {
        verify_hit(
            &mut None,
            [1., 2.],
            pin.0,
            Some(&pin),
            None,
            Some(hit),
            || front,
        )
    };
    assert!(check(pin, 712).is_ok());
    // A different window cannot delegate its identity through a top-level group.
    assert!(check(MockHit(712, "AXWindow", 2), 712).is_err());
    assert!(check(MockHit(712, "AXImage", 2), 712).is_ok());
    assert!(check(MockHit(712, "AXImage", 1), 712).is_err());
    assert!(check(MockHit(712, "AXImage", 3), 712).is_err());
    assert!(check(MockHit(712, "AXImage", 4), 712).is_err());
    assert!(check(MockHit(712, "AXImage", 114), 711).is_err());
}

#[test]
fn drive_hit_records_the_blocker_even_after_cleanup() {
    let pointer = PointerDispatch::default();
    let pin = MockHit(712, "AXWindow", 114);
    let start = [396., 249.];
    let blocked = [413.75, 262.5];
    let other = MockHit(751, "AXButton", 130);
    pointer.begin_drag(true).unwrap();
    let events = pointer
        .mouse_events(12345, pin.2, [396, 249], Some([538, 357]))
        .unwrap();
    let mut checks = vec![];
    let mut posts = vec![];
    let result = pointer.post_gesture(
        true,
        &events,
        &|| true,
        &mut None,
        |at| {
            checks.push(at);
            let hit = if at == start { pin } else { other };
            verify_hit(
                &mut pointer.hit.borrow_mut(),
                at,
                pin.0,
                Some(&pin),
                None,
                Some(hit),
                || pin.0,
            )
            .map(drop)
        },
        || true,
        || Err(err!("action_failed")),
        |tap, event| posts.push((tap, position(event.0))),
    );
    assert_eq!(
        result.unwrap_err().to_string(),
        "unsupported_covered_window"
    );
    assert_eq!(checks, [start, blocked, start]);
    assert_eq!(posts, [(0, start), (0, start)]);
    let record = pointer.take().unwrap();
    assert_eq!(record["source_state_id"], 1);
    assert_eq!(record["tap"], "kCGHIDEventTap");
    assert_eq!(record["drag"]["events_created"], 10);
    assert_eq!(record["drag"]["events_posted"], 2);
    assert!(record["drag"]["cursor_after_down"].is_null());
    assert_eq!(record["point"], json!(blocked));
    assert_eq!(record["accepted"], false);
    assert_eq!(record["pid"], 751);
    assert_eq!(record["role"], "AXButton");
}

#[cfg(test)]
fn click_test_events() -> [Owned; 2] {
    // Exercise dispatch without asking the window server for mouse state.
    [1, 2].map(|kind| {
        let event = Drive::event(12345, unsafe { CGEventCreate(ptr::null()) }, 0).unwrap();
        unsafe {
            CGEventSetType(event.0, kind);
            CGEventSetLocation(event.0, Location { x: 396., y: 249. });
        }
        event
    })
}

#[test]
fn drive_click_holds_button_for_at_least_60_ms() {
    let pointer = PointerDispatch::default();
    let events = click_test_events();
    let mut posts = Vec::new();
    pointer
        .post_gesture(
            true,
            &events,
            &|| true,
            &mut None,
            |_| Ok(()),
            || true,
            || panic!("click sampled the cursor"),
            |_, _| posts.push(Instant::now()),
        )
        .unwrap();
    assert_eq!(posts.len(), 2);
    assert!(posts[1].duration_since(posts[0]) >= Duration::from_millis(60));
}

#[test]
fn drive_hit_cancelled_click_releases_only_on_the_verified_pin() {
    use std::cell::Cell;
    unsafe extern "C" {
        fn CGEventGetType(event: Ref) -> u32;
    }
    let pointer = PointerDispatch::default();
    let events = click_test_events();
    for covered in [false, true] {
        let pressed = Cell::new(false);
        let polls_while_pressed = Cell::new(0);
        let mut posts = Vec::new();
        let result = pointer.post_gesture(
            true,
            &events,
            &|| {
                if pressed.get() {
                    polls_while_pressed.set(polls_while_pressed.get() + 1);
                    return false;
                }
                true
            },
            &mut None,
            |point| {
                assert_eq!(point, [396., 249.]);
                if pressed.get() {
                    // The first failed poll exits the hold and goes straight
                    // to verifying the cleanup release.
                    assert_eq!(polls_while_pressed.get(), 1);
                    if covered {
                        bail!("unsupported_covered_window")
                    }
                }
                Ok(())
            },
            || true,
            || panic!("click sampled the cursor"),
            |_, event| {
                pressed.set(true);
                posts.push(unsafe { CGEventGetType(event.0) });
            },
        );
        assert_eq!(result.unwrap_err().to_string(), "cancelled");
        assert_eq!(posts.as_slice(), if covered { &[1][..] } else { &[1, 2] });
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
        let events = PointerDispatch::default()
            .mouse_events(12345, pin.1, start, end)
            .unwrap();
        let mut sent = None;
        let down = Cell::new(false);
        let mut posts = vec![];
        let result = PointerDispatch::default().post_gesture(
            true,
            &events,
            &|| end.is_none() || !down.get(),
            &mut sent,
            |point| {
                if !down.get() || (can_release && point == start.map(f64::from)) {
                    Ok(())
                } else {
                    Err(err!("unsupported_covered_window"))
                }
            },
            || true,
            || Ok([401., 250.]),
            |_, event| {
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
    let events = PointerDispatch::default()
        .mouse_events(12345, pin.1, [396, 249], Some([538, 357]))
        .unwrap();
    for blocked in [1, 4, DRAG_MOVES + 1, events.len()] {
        let mut sent = None;
        let mut posts = vec![];
        let mut checks = 0;
        let result = PointerDispatch::default().post_gesture(
            true,
            &events,
            &|| true,
            &mut sent,
            |point| {
                if checks >= blocked {
                    bail!("unsupported_covered_window")
                }
                assert_eq!(point, position(events[checks].0));
                checks += 1;
                Ok(())
            },
            || true,
            || Ok([401., 250.]),
            |_, event| posts.push(position(event.0)),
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
        let delay = BUTTON_HOLD + DRAG_INTERVAL * (last as u32 - 1);
        assert!((60..=200).contains(&delay.as_millis()));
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
fn drive_rejects_zero_window_for_click_and_drag() {
    let pointer = PointerDispatch::default();
    for end in [None, Some([20, 20])] {
        assert_eq!(
            pointer.mouse_events(12345, 0, [10, 10], end).err().unwrap().to_string(),
            "action_failed"
        );
    }
}

#[test]
fn canvas_drag_native_fields() {
    unsafe extern "C" {
        fn CGEventGetType(event: Ref) -> u32;
        fn CGEventGetFlags(event: Ref) -> u64;
        fn CGEventGetDoubleValueField(event: Ref, field: u32) -> f64;
    }
    // Inspect the actual CGEvents, without posting anything on this machine.
    let nonce = 12345;
    let window = 111;
    let click = PointerDispatch::default()
        .mouse_events(nonce, window, [10, 10], None)
        .unwrap();
    assert_eq!(click.len(), 2);
    for (event, kind) in click.iter().zip([1, 2]) {
        assert_eq!(unsafe { CGEventGetType(event.0) }, kind);
        assert_eq!(position(event.0), [10., 10.]);
    }
    let events = PointerDispatch::default()
        .mouse_events(nonce, window, [396, 249], Some([538, 357]))
        .unwrap();
    assert_eq!(events.len(), DRAG_MOVES + 2);
    for gesture in [&events, &click] {
        let number = unsafe { CGEventGetIntegerValueField(gesture[0].0, 0) };
        for event in gesture {
            unsafe {
                assert_eq!(CGEventGetIntegerValueField(event.0, SOURCE_STATE_ID), i64::from(HID_SYSTEM_STATE));
                assert_eq!(CGEventGetIntegerValueField(event.0, 91), 0);
                assert_eq!(CGEventGetIntegerValueField(event.0, 92), 0);
                assert_eq!(CGEventGetFlags(event.0), 0);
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
            assert_eq!(CGEventGetFlags(event.0), 0);
        }
        assert_eq!(position(event.0), at);
    }
}

#[test]
fn canvas_drag_calibration_fields() {
    unsafe extern "C" {
        fn CGEventGetType(event: Ref) -> u32;
        fn CGEventGetFlags(event: Ref) -> u64;
        fn CGEventGetDoubleValueField(event: Ref, field: u32) -> f64;
    }
    // Construct only. Include a reverse drag and sub-point increments.
    let start = [396, 249];
    for end in [[538, 357], [367, 248], [396, 250]] {
        let events = PointerDispatch::default()
            .mouse_events(12345, 114, start, Some(end))
            .unwrap();
        let mut previous = start.map(i64::from);
        let mut fields = Vec::new();
        let mut expected = Vec::new();
        for (event, (kind, point)) in events.iter().zip(drag_samples(start, end)) {
            let at = point.map(|v| v.round() as i64);
            let field = |key| unsafe { CGEventGetIntegerValueField(event.0, key) };
            fields.push((
                field(45),
                unsafe { CGEventGetFlags(event.0) },
                field(4),
                field(5),
            ));
            expected.push((1, 0, at[0] - previous[0], at[1] - previous[1]));
            assert_eq!(position(event.0), point);
            assert_eq!(unsafe { CGEventGetType(event.0) }, kind);
            assert_eq!((field(1), field(3), field(42)), (1, 0, 12345));
            assert_eq!(
                unsafe { CGEventGetDoubleValueField(event.0, 2) },
                if kind == 2 { 0. } else { 1. }
            );
            previous = at;
        }
        assert_eq!(fields, expected, "source state, flags, dx, dy");
    }
}

#[test]
fn canvas_drag_calibration_post_times_and_source_record() {
    unsafe extern "C" {
        fn CGEventGetTimestamp(event: Ref) -> u64;
    }
    let pointer = PointerDispatch::default();
    pointer.begin_drag(true).unwrap();
    let events = pointer
        .mouse_events(12345, 114, [396, 249], Some([538, 357]))
        .unwrap();
    let pin = MockHit(712, "AXWindow", 114);
    let mut stamps = Vec::new();
    let down = std::cell::Cell::new(false);
    let canvas = MockHit(712, "AXImage", 114);
    let checked_at = std::cell::Cell::new(0);
    pointer
        .post_gesture(
            true,
            &events,
            &|| true,
            &mut None,
            |at| {
                verify_hit(
                    &mut pointer.hit.borrow_mut(),
                    at,
                    pin.0,
                    Some(&pin),
                    Some(&canvas),
                    Some(canvas),
                    || pin.0,
                )?;
                checked_at.set(unsafe { clock_gettime_nsec_np(libc::CLOCK_UPTIME_RAW) });
                Ok(())
            },
            || true,
            || {
                assert!(down.replace(false));
                Ok([401., 250.])
            },
            |tap, event| {
                assert_eq!(tap, 0);
                assert!(!down.get());
                down.set(stamps.is_empty());
                let stamp = unsafe { CGEventGetTimestamp(event.0) };
                assert!(stamp >= checked_at.get());
                stamps.push(stamp);
            },
        )
        .unwrap();
    assert_eq!(stamps.len(), 10);
    for (i, pair) in stamps.windows(2).enumerate() {
        let gap = if i == 0 { 60 } else { 12 };
        assert!(pair[1] >= pair[0] + gap * 1_000_000, "{stamps:?}");
    }
    let record = pointer.take().unwrap();
    assert_eq!(record["source_state_id"], 1);
    assert_eq!(record["tap"], "kCGHIDEventTap");
    assert_eq!(
        record["drag"],
        json!({
            "events_created": 10, "events_posted": 10,
            "post_event_access": true, "cursor_after_down": [401., 250.]
        })
    );
    assert!(pointer.take().is_none());
}

#[test]
fn canvas_drag_rejects_a_replacement_control_in_the_same_window() {
    let pin = MockHit(712, "AXWindow", 114);
    let canvas = MockHit(712, "AXImage", 114);
    let control = MockHit(712, "AXButton", 114);
    let mut sample = None;
    for (hit, accepted) in [(canvas, true), (control, false)] {
        let result = verify_hit(
            &mut sample,
            [396., 249.],
            pin.0,
            Some(&pin),
            Some(&canvas),
            Some(hit),
            || pin.0,
        );
        assert_eq!(result.is_ok(), accepted);
    }
    assert_eq!(sample.unwrap()["accepted"], false);
}

#[test]
fn item_drag_changed_destination_releases_at_source() {
    let pointer = PointerDispatch::default();
    let start = [10, 20];
    let end = [70, 80];
    let events = pointer.mouse_events(12345, 42, start, Some(end)).unwrap();
    let mut posts = Vec::new();
    let mut end_checks = 0;
    let mut input = None;
    let error = pointer
        .post_gesture_with_cleanup(
            true,
            &events,
            &|| true,
            &mut input,
            |point| {
                if point == end.map(f64::from) {
                    end_checks += 1;
                    if end_checks == 2 {
                        bail!("target_changed")
                    }
                }
                Ok(())
            },
            || true,
            || Ok(start.map(f64::from)),
            |_, event| posts.push(position(event.0)),
            Some(&|| panic!("the source is still safe for release")),
        )
        .unwrap_err();
    assert_eq!(error.to_string(), "target_changed");
    assert_eq!(end_checks, 2);
    assert!(input.is_some());
    assert_eq!(posts.len(), events.len());
    assert_eq!(posts[posts.len() - 2], end.map(f64::from));
    assert_eq!(posts.last(), Some(&start.map(f64::from)));
}

#[test]
fn a_glide_from_outside_the_window_posts_only_over_it() {
    let pointer = PointerDispatch::default();
    let glide = |points: &[f64], cancel: bool| {
        let mut posts = Vec::new();
        let result = points.iter().enumerate().try_for_each(|(i, &x)| {
            let event = Drive::event(
                12345,
                unsafe { CGEventCreateMouseEvent(ptr::null(), 5, Location { x, y: 10. }, 0) },
                0,
            )?;
            let moved = if cancel {
                Err(err!("cancelled"))
            } else {
                pointer.post_gesture(
                    true,
                    &[event],
                    &|| true,
                    &mut None,
                    |[x, _]| {
                        if x < 50. { bail!("unsupported_pointer_target") }
                        Ok(())
                    },
                    || true,
                    || Ok([0., 0.]),
                    |_, event| posts.push(position(event.0)[0]),
                )
            };
            glide_step(moved, i + 1 == points.len()).map(drop)
        });
        (result.map_err(|e| e.to_string()), posts)
    };
    // The path starts over another window and ends on the target.
    assert_eq!(glide(&[10., 30., 60., 80.], false), (Ok(()), vec![60., 80.]));
    // A target outside the window still stops, with nothing posted there.
    assert_eq!(
        glide(&[60., 30.], false),
        (Err("unsupported_pointer_target".into()), vec![60.])
    );
    assert_eq!(glide(&[60., 80.], true), (Err("cancelled".into()), vec![]));
}
