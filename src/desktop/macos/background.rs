//! AX dispatch and locked scroll targeting. Never raise or activate a window.
use super::*;
use crate::desktop::run::SaveBlocked;
mod set;
pub(super) use set::target_difference;

const UNSUPPORTED: &str = "unsupported_in_background";
const VERTICAL: &str = "AXVerticalScrollBar";
const HORIZONTAL: &str = "AXHorizontalScrollBar";

#[repr(C)]
struct Range {
    location: isize,
    length: isize,
}

unsafe extern "C" {
    fn CFNumberGetTypeID() -> usize;
    fn CFNumberGetValue(number: Ref, kind: i32, out: *mut f64) -> u8;
    fn CFNumberCreate(allocator: Ref, kind: i32, value: *const f64) -> Ref;
    fn CFStringGetLength(s: Ref) -> isize;
    fn CFStringCreateMutableCopy(allocator: Ref, capacity: isize, s: Ref) -> Ref;
    fn CFStringAppend(s: Ref, suffix: Ref);
    fn AXValueCreate(kind: u32, range: *const Range) -> Ref;
}

impl Owned {
    pub(super) fn same(&self, other: &Self) -> bool {
        unsafe { CFEqual(self.0, other.0) != 0 }
    }

    pub(super) fn number(&self, key: &str) -> Option<f64> {
        self.attr(key)?.as_number()
    }

    pub(super) fn binary_flag(&self) -> Option<bool> {
        self.as_bool().or_else(|| match self.as_number()? {
            0.0 => Some(false),
            1.0 => Some(true),
            _ => None,
        })
    }

    fn as_number(&self) -> Option<f64> {
        let mut n: f64 = 0.;
        unsafe {
            (CFGetTypeID(self.0) == CFNumberGetTypeID()
                && CFNumberGetValue(self.0, 13, &mut n) != 0
                && n.is_finite())
            .then_some(n)
        }
    }

    pub(super) fn select_full_range(&self, length: isize) -> Result<()> {
        let range = Range { location: 0, length };
        let value = Owned::new(unsafe { AXValueCreate(4, &range) }).context("nonempty_unselectable")?;
        self.set_attr("AXSelectedTextRange", value.0)
    }

    pub(super) fn selected_range_is(&self, length: isize) -> bool {
        let mut actual = Range {
            location: -1,
            length: -1,
        };
        self.attr("AXSelectedTextRange").is_some_and(|v| unsafe {
            CFGetTypeID(v.0) == AXValueGetTypeID()
                && AXValueGetValue(v.0, 4, ptr::addr_of_mut!(actual).cast()) != 0
                && actual.location == 0
                && actual.length == length
        })
    }

    fn field_value(&self) -> Option<Self> {
        let value = self.attr("AXValue")?;
        unsafe { (CFGetTypeID(value.0) == CFStringGetTypeID()).then_some(value) }
    }

    fn set_attr(&self, key: &str, value: Ref) -> Result<()> {
        if unsafe { AXUIElementSetAttributeValue(self.0, Self::string(key).0, value) } != 0 {
            bail!("action_failed")
        }
        Ok(())
    }

    fn perform(&self, action: &str) -> Result<()> {
        // An application may answer a press only after its animation. At the
        // usual 0.3 s limit a press that landed was reported as failed.
        let code = unsafe {
            AXUIElementSetMessagingTimeout(self.0, 1.);
            let code = AXUIElementPerformAction(self.0, Self::string(action).0);
            AXUIElementSetMessagingTimeout(self.0, 0.3);
            code
        };
        if code != 0 {
            bail!("action_failed")
        }
        Ok(())
    }
}

fn scroll_axis(cmd: &Command) -> Option<(&'static str, i32)> {
    match cmd {
        Command::Key(k) if k == "pagedown" => Some((VERTICAL, -360)),
        Command::Key(k) if k == "pageup" => Some((VERTICAL, 360)),
        Command::Scroll(_, dx, dy) if dx.abs() > dy.abs() => Some((HORIZONTAL, *dx)),
        Command::Scroll(_, _, dy) => Some((VERTICAL, *dy)),
        _ => None,
    }
}

// AppKit reports AXEnabled false on the scroll bar of a window that is not key,
// yet its AXValue stays writable and setting it scrolls (measured 2026-12-18).
fn bar_usable(role: Option<&str>, disabled: bool, writable: bool) -> bool {
    role == Some("AXScrollBar") && (!disabled || writable)
}

// An AX write can return before the new value is visible. Only the exact old
// value warrants another read. Never repeat the write or look up a new field.
fn replacement_visible(
    old: &Owned,
    value: &Owned,
    mut read: impl FnMut() -> Result<Owned>,
    recheck: impl Fn() -> Result<()>,
) -> Result<bool> {
    for attempt in 0..=3 {
        if attempt != 0 {
            std::thread::sleep(Duration::from_millis(20));
            recheck()?;
        }
        let after = read()?;
        if after.same(value) {
            return Ok(true);
        }
        if !old.same(&after) {
            bail!("effect_not_observed")
        }
    }
    Ok(false)
}

fn scroll_value(current: f64, amount: i32, viewport: f64, content: Option<f64>) -> f64 {
    let step = content.map_or(0.4, |size| {
        (amount.abs() as f64 / (size - viewport).max(viewport)).clamp(0.15, 0.85)
    });
    (current - amount.signum() as f64 * step).clamp(0., 1.)
}

fn file_save(menu: &str, title: &str, key: &str, modifiers: f64) -> bool {
    matches!(menu, "File" | "ファイル")
        && matches!(title, "Save" | "保存")
        && key.eq_ignore_ascii_case("s")
        && modifiers == 0.
}

// Evaluate a direct File > Save entry before preparing the menu target.
fn save_candidate(
    shortcut: bool,
    found: bool,
    enabled: Option<bool>,
    pressable: bool,
    inactive: bool,
) -> Result<bool> {
    // A title alone does not identify a shortcut. Discard alternates
    // before checking uniqueness and availability of the plain command.
    if !shortcut {
        return Ok(false);
    }
    if found {
        return Err(Box::new(SaveBlocked("duplicate_shortcut")));
    }
    // An inactive app can expose AXPress but report its closed menu
    // disabled. Preserve the actual flag for the gate and dispatch recheck.
    match enabled {
        Some(true) => {}
        Some(false) if inactive => {}
        Some(false) => return Err(Box::new(SaveBlocked("disabled"))),
        None => return Err(Box::new(SaveBlocked("AXEnabled"))),
    }
    if !pressable {
        return Err(Box::new(SaveBlocked("AXPress")));
    }
    Ok(true)
}

#[test]
fn l3fix12_textedit_prepare_plain_save_after_edit() {
    let url = "file:///private/tmp/hrns_bench_sample/memo.txt";
    let cmd = Command::parse("key cmd+s").unwrap();
    let screen = crate::desktop::gate::Screen {
        window_role: "AXWindow".into(),
        title: "Save".into(),
        save_document: Some(url.into()),
        ..Default::default()
    };
    let target = Element {
        id: "cmd+s".into(),
        role: "AXMenuItem".into(),
        label: "Save".into(),
        rect: [0., 0., 100., 28.],
        enabled: true,
        focused: false,
        selected: None,
        press: true,
        focus: false,
        set: false,
    };
    assert!(cmd.save() && screen.local_save(&target));
    // A same-title alternate must not preempt the plain shortcut in either order.
    for modifiers in [[1., 0.], [0., 1.]] {
        let mut found = false;
        for mask in modifiers {
            let shortcut = file_save("File", "Save", "S", mask);
            found |=
                save_candidate(shortcut, found, shortcut.then_some(true), shortcut, false).unwrap();
        }
        assert!(found);
    }
    for (n, ok) in [(1., true), (0., false), (2., false)] {
        let flag = Owned::new(unsafe { CFNumberCreate(ptr::null(), 13, &n) }).unwrap();
        assert_eq!(
            save_candidate(true, false, flag.binary_flag(), true, false).is_ok(),
            ok
        );
    }
    assert!(save_candidate(true, true, Some(true), true, false).is_err());
    assert!(save_candidate(true, false, Some(true), false, false).is_err());
    assert!(save_candidate(true, false, None, true, false).is_err());
    assert!(save_candidate(true, false, None, true, true).is_err());
    assert!(save_candidate(true, false, Some(false), false, true).is_err());
    assert!(save_candidate(true, true, Some(false), true, true).is_err());
}

impl Mac {
    // Resolve only immediate File menu children. Walking Apple, Services
    // and Open Recent first can exhaust the generic shortcut search.
    fn save_item(&self, bar: &Owned, start: Instant) -> Result<(Owned, bool)> {
        let pid = self.target.pid;
        let check = |node: &Owned| -> Result<()> {
            if self.cancelled() || start.elapsed() > Duration::from_secs(4) || !node.belongs(pid) {
                bail!("target_changed")
            }
            Ok(())
        };
        check(bar)?;
        if bar.text("AXRole").as_deref() != Some("AXMenuBar") {
            bail!("unsupported_in_background")
        }
        let mut found = None;
        let mut seen_file = false;
        for file in bar.bounded_list("AXChildren", 32).context(UNSUPPORTED)? {
            check(&file)?;
            let title = file.optional_text("AXTitle").context(UNSUPPORTED)?;
            if !matches!(title.as_str(), "File" | "ファイル")
                || file.text("AXRole").as_deref() != Some("AXMenuBarItem")
            {
                continue;
            }
            if seen_file {
                return Err(Box::new(SaveBlocked("duplicate_file_menu")));
            }
            seen_file = true;
            let menus = file.bounded_list("AXChildren", 1).context(UNSUPPORTED)?;
            let menu = menus.first().context(UNSUPPORTED)?;
            check(menu)?;
            if menu.text("AXRole").as_deref() != Some("AXMenu") {
                bail!("unsupported_in_background")
            }
            for item in menu.bounded_list("AXChildren", 128).context(UNSUPPORTED)? {
                check(&item)?;
                let label = item.optional_text("AXTitle").context(UNSUPPORTED)?;
                if item.text("AXRole").as_deref() != Some("AXMenuItem")
                    || !matches!(label.as_str(), "Save" | "保存")
                {
                    continue;
                }
                let shortcut = file_save(
                    &title,
                    &label,
                    &item
                        .optional_text("AXMenuItemCmdChar")
                        .context(UNSUPPORTED)?,
                    item.number("AXMenuItemCmdModifiers").context(UNSUPPORTED)?,
                );
                let enabled = item.attr("AXEnabled").and_then(|v| v.binary_flag());
                if save_candidate(
                    shortcut,
                    found.is_some(),
                    enabled,
                    item.pressable(),
                    enabled == Some(false) && self.save_inactive(),
                )? {
                    found = Some((item, enabled == Some(true)));
                }
            }
        }
        Ok(found.ok_or(SaveBlocked("missing_shortcut"))?)
    }

    pub(super) fn in_window(&self, e: &Owned, window: &Owned) -> bool {
        e.belongs(self.target.pid) && e.attr("AXWindow").is_some_and(|w| w.same(window))
    }

    pub(super) fn popup_owner(&self, item: &Owned, window: &Owned) -> Option<Owned> {
        let menu = item.attr("AXParent")?;
        if !item.belongs(self.target.pid)
            || !menu.belongs(self.target.pid)
            || menu.text("AXRole")? != "AXMenu"
        {
            return None;
        }
        let button = menu.attr("AXParent")?;
        (self.in_window(&button, window)
            && button.text("AXRole")? == "AXPopUpButton"
            && button.flag("AXEnabled")
            && button.children(16).iter().any(|m| m.same(&menu))
            && menu.children(96).iter().any(|i| i.same(item)))
        .then_some(button)
    }

    pub(super) fn focus_web_field(
        &self,
        element: &Owned,
        cmd: &Command,
        expected: &Element,
        live: &dyn Fn() -> bool,
        first_input: &mut Option<Input>,
    ) -> Result<()> {
        // WebKit may still have the previous input's editing session.
        // Move AX focus within the pinned background page before changing
        // a second field. Never use a click, Tab or a global key event.
        if !element.flag("AXFocused") {
            self.require_background()?;
            self.recheck(element, cmd, expected)?;
            if !live() {
                bail!("cancelled")
            }
            element.set_attr("AXFocused", unsafe { kCFBooleanTrue })?;
            *first_input = Some(Input::Ax(super::super::run::clock_ns()));
        }
        self.recheck(element, cmd, expected)?;
        if !live() {
            bail!("cancelled")
        }
        self.require_background()?;
        if !element.flag("AXFocused") {
            bail!("focus_mismatch")
        }
        Ok(())
    }

    fn require_background(&self) -> Result<()> {
        let pid = unsafe { desktop_frontmost_pid() };
        if pid <= 0 || pid == self.target.pid || self.app.flag("AXFrontmost") {
            bail!("unsupported_in_background")
        }
        Ok(())
    }

    pub(super) fn save_inactive(&self) -> bool {
        self.unattended_background
            && self.require_background().is_ok()
            && self.app.attr("AXFrontmost").and_then(|v| v.binary_flag()) == Some(false)
    }

    // Menus are app-level objects. Even before attempting AXMain, require
    // the pinned main window or a single-window app.
    fn check_main(&self, window: &Owned) -> Result<()> {
        if let Some(main) = self.app.attr("AXMainWindow") {
            if !main.same(window) {
                bail!("target_changed")
            }
        } else if !self.app.attr("AXWindows").is_some_and(|v| unsafe {
            CFGetTypeID(v.0) == CFArrayGetTypeID()
                && CFArrayGetCount(v.0) == 1
                && CFEqual(CFArrayGetValueAtIndex(v.0, 0), window.0) != 0
        }) {
            bail!("target_changed")
        }
        Ok(())
    }

    // Keep the original disabled gate snapshot. Only AXEnabled may change
    // on the same plain Save handle after making its document main.
    pub(super) fn validate_inactive_save(
        &self,
        target: &Element,
        active: &dyn Fn() -> bool,
        before: std::time::SystemTime,
    ) -> Result<bool> {
        let cmd = Command::Key("cmd+s".into());
        let item = self.prepared.as_ref().context("target_changed")?;
        let screen = self.prepared_screen.as_ref().context("target_changed")?;
        if self.settings_read || !self.unattended_background || !screen.pid_save(&cmd, target) {
            bail!("confirmation_required")
        }
        let mut refreshed = target.clone();
        refreshed.enabled = item
            .attr("AXEnabled")
            .and_then(|v| v.binary_flag())
            .context(UNSUPPORTED)?;
        self.recheck(item, &cmd, &refreshed)?;
        if !self.save_clear() {
            bail!("confirmation_required")
        }
        if !self.save_inactive() || self.action_screen(item, target, &cmd)? != *screen {
            bail!("target_changed")
        }
        let url = screen.save_document.as_deref().context("target_changed")?;
        if self.save_mtime(url).context("effect_not_observed")? != before {
            bail!("target_changed")
        }
        if locked() {
            bail!("screen_locked")
        }
        if !active()
            || self.cancelled()
            || self
                .tap
                .as_ref()
                .is_none_or(|t| t.prompting.load(Ordering::Acquire))
        {
            bail!("cancelled")
        }
        Ok(refreshed.enabled)
    }

    pub(super) fn make_document_main(&self) -> Result<()> {
        let w = self.window.as_ref().context("target_changed")?;
        // Do not raise or activate the app. If the setter is rejected,
        // retain only the original main/single-window authority. The next
        // step still reads AXEnabled and revalidates before either input.
        if w.set_attr("AXMain", unsafe { kCFBooleanTrue }).is_err() {
            self.check_main(w)?;
        }
        Ok(())
    }

    pub(super) fn menu(&self, window: &Owned, key: &str) -> Result<(Owned, Element)> {
        let ch = key.strip_prefix("cmd+").context(UNSUPPORTED)?;
        if key_code(key).is_none() || ch.len() != 1 {
            bail!("unsupported_in_background")
        }
        self.check_main(window)?;
        let target = |item: Owned, enabled: bool| -> Result<(Owned, Element)> {
            let label = item
                .text("AXTitle")
                .filter(|s| !s.is_empty() && !s.chars().any(char::is_control))
                .context(UNSUPPORTED)?;
            let [x, y, width, height] = window.rect().context("target_changed")?;
            // Menu items have no useful screen rect while their menu is closed.
            let rect = [x, y, width, height.min(28.)];
            Ok((
                item,
                Element {
                    id: key.into(),
                    role: "AXMenuItem".into(),
                    label,
                    rect,
                    enabled,
                    focused: false,
                    selected: None,
                    press: true,
                    focus: false,
                    set: false,
                },
            ))
        };
        let start = Instant::now();
        if key == "cmd+s" {
            if !self.unattended_background {
                return Err(Box::new(SaveBlocked("mode")));
            }
            let document = self
                .observed_document
                .as_ref()
                .ok_or(SaveBlocked("AXDocument"))?;
            let bar = self.app.attr("AXMenuBar").context(UNSUPPORTED)?;
            let (item, enabled) = self.save_item(&bar, start)?;
            // Re-read after resolving the shortcut, including on dispatch.
            if window.local_document().as_ref() != Some(document) {
                return Err(Box::new(SaveBlocked("document_changed")));
            }
            return target(item, enabled);
        }
        let mut stack = vec![(self.app.attr("AXMenuBar").context(UNSUPPORTED)?, 0)];
        for visited in 1..=400 {
            let Some((item, depth)) = stack.pop() else {
                break;
            };
            if self.cancelled() || start.elapsed() > Duration::from_secs(4) {
                break;
            }
            if !item.belongs(self.target.pid) {
                continue;
            }
            if item.text("AXRole").as_deref() == Some("AXMenuItem")
                && item
                    .text("AXMenuItemCmdChar")
                    .is_some_and(|c| c.eq_ignore_ascii_case(ch))
                && item.number("AXMenuItemCmdModifiers") == Some(0.)
                && item.flag("AXEnabled")
                && item.pressable()
            {
                return target(item, true);
            }
            if depth < 5 {
                stack.extend(
                    item.children(400 - visited - stack.len())
                        .into_iter()
                        .rev()
                        .map(|e| (e, depth + 1)),
                );
            }
        }
        bail!("unsupported_in_background")
    }

    fn key_target(&self, window: &Owned, key: &str) -> Result<Owned> {
        let button = match key {
            "return" => {
                if let Some(e) = self.app.attr("AXFocusedUIElement")
                    && self.in_window(&e, window)
                    && e.supports("AXConfirm")
                {
                    return Ok(e);
                }
                "AXDefaultButton"
            }
            "escape" => "AXCancelButton",
            _ => bail!("unsupported_in_background"),
        };
        window
            .attr(button)
            .filter(|e| self.in_window(e, window) && e.pressable())
            .context(UNSUPPORTED)
    }

    pub(super) fn background_target(&self, cmd: &Command, view: &View) -> Result<(Owned, Element)> {
        let w = self.window()?;
        if self.sheet(&w) {
            return Err(Box::new(TargetChanged("sheet")));
        }
        if locked() && !cmd.locked_menu() {
            let key = cmd.locked_scroll().context("screen_locked")?;
            self.check_main(&w)?;
            return Ok((
                w,
                Element {
                    id: key.into(),
                    role: "AXWindow".into(),
                    label: key.into(),
                    rect: view.window,
                    enabled: true,
                    focused: false,
                    selected: None,
                    press: false,
                    focus: false,
                    set: false,
                },
            ));
        }
        let index = if scroll_axis(cmd).is_some() {
            // AX controls are collected breadth first. The last enclosing
            // area is deepest. For page commands use the largest viewport.
            let areas = view.ax.iter().enumerate().filter(|(_, e)| {
                e.enabled && e.role == "AXScrollArea" && contains(view.window, e.center())
            });
            areas
                .clone()
                .rev()
                .find(|(_, e)| matches!(cmd, Command::Scroll(p,..) if contains(e.rect,*p)))
                .or_else(|| {
                    areas.max_by(|(_, a), (_, b)| {
                        (a.rect[2] * a.rect[3]).total_cmp(&(b.rect[2] * b.rect[3]))
                    })
                })
                .map(|(i, _)| i)
                .context(UNSUPPORTED)?
        } else {
            match cmd {
                Command::Click(p) => {
                    let mut hits = view.ax.iter().enumerate().filter(|(_, e)| {
                        contains(e.rect, *p)
                            && (e.press
                                || (e.focus
                                    && matches!(e.role.as_str(), "AXTextField" | "AXTextArea")))
                    });
                    let (i, e) = hits.next().context(UNSUPPORTED)?;
                    if !self.complete || !e.enabled || hits.next().is_some() {
                        bail!("invalid_target")
                    }
                    i
                }
                Command::Key(key) if key.starts_with("cmd+") => return self.menu(&w, key),
                Command::Key(_) | Command::Type(_) => {
                    let handle = if let Command::Key(key) = cmd {
                        self.key_target(&w, key)?
                    } else {
                        self.require_background()?;
                        self.app.attr("AXFocusedUIElement").context(UNSUPPORTED)?
                    };
                    self.elements
                        .iter()
                        .position(|e| e.same(&handle))
                        .context("invalid_target")?
                }
                _ => cmd.target(&view.ax).context("invalid_target")?.0,
            }
        };
        let target = view.ax.get(index).context("invalid_target")?;
        if !target.enabled
            || (matches!(cmd, Command::Type(_))
                && (!target.focused
                    || !matches!(target.role.as_str(), "AXTextField" | "AXTextArea")))
        {
            bail!("invalid_target")
        }
        let handle = self.elements.get(index).context("invalid_target")?;
        Ok((
            Owned::new(unsafe { CFRetain(handle.0) }).unwrap(),
            target.clone(),
        ))
    }

    pub(super) fn check_background(
        &self,
        w: &Owned,
        e: &Owned,
        cmd: &Command,
        target: &Element,
    ) -> Result<()> {
        if target.role == "AXWindow" {
            if !locked()
                || !w.same(e)
                || w.rect() != Some(target.rect)
                || cmd.locked_scroll() != Some(target.id.as_str())
            {
                bail!("target_changed")
            }
            return self.check_main(w);
        }
        if locked() && !cmd.locked_menu() {
            bail!("screen_locked")
        }
        if let Command::Key(k) = cmd {
            if k.starts_with("cmd+") {
                let (item, current) = self.menu(w, k)?;
                if !item.same(e) || current != *target {
                    bail!("target_changed")
                }
                return Ok(());
            }
            if scroll_axis(cmd).is_none() && !self.key_target(w, k)?.same(e) {
                bail!("target_changed")
            }
        }
        if matches!(cmd, Command::Type(_))
            && !self
                .app
                .attr("AXFocusedUIElement")
                .is_some_and(|a| a.same(e))
        {
            bail!("target_changed")
        }
        // A pop-up menu can have a separate AX window. Bind its item
        // through the live menu and pop-up in the pinned window instead.
        let owned = if target.role == "AXMenuItem" {
            self.popup_owner(e, w).is_some()
        } else {
            self.in_window(e, w)
        };
        if !contains(
            w.rect().ok_or(TargetChanged("window_frame"))?,
            cmd.point(target),
        ) {
            return Err(Box::new(TargetChanged("outside_window")));
        }
        self.check_control(cmd, target, e, owned)
    }

    pub(super) fn scroll_positions(&self, area: &Owned) -> [Option<u64>; 2] {
        [VERTICAL, HORIZONTAL].map(|key| {
            let bar = area.attr(key)?;
            if !bar.belongs(self.target.pid) {
                return None;
            }
            bar.number("AXValue").map(f64::to_bits)
        })
    }

    fn scroll(
        &self,
        area: &Owned,
        target: &Element,
        cmd: &Command,
        (axis, amount): (&str, i32),
        live: &dyn Fn() -> bool,
        first: &mut Option<Input>,
    ) -> Result<()> {
        let w = self.window.as_ref().context("target_changed")?;
        let rect = target.rect;
        let validate = |object: &Owned| -> Result<()> {
            self.recheck(area, cmd, target)?;
            if !self.in_window(object, w) {
                bail!("target_changed")
            }
            if !live() {
                bail!("cancelled")
            }
            Ok(())
        };
        let i = usize::from(axis == VERTICAL);
        let forward = amount < 0;
        let page = match (i, forward) {
            (1, true) => "AXScrollDownByPage",
            (1, false) => "AXScrollUpByPage",
            (_, true) => "AXScrollRightByPage",
            (_, false) => "AXScrollLeftByPage",
        };
        let bar = area.attr(axis);
        if let Some(bar) = &bar {
            let disabled = bar
                .attr("AXEnabled")
                .is_some_and(|v| unsafe { CFEqual(v.0, kCFBooleanFalse) != 0 });
            if !self.in_window(bar, w)
                || !bar_usable(
                    bar.text("AXRole").as_deref(),
                    disabled,
                    bar.writable("AXValue"),
                )
            {
                bail!("invalid_target")
            }
            if let Some(cur) = bar.number("AXValue").filter(|v| (0.0..=1.).contains(v))
                && bar.writable("AXValue")
            {
                let content = area
                    .children(12)
                    .into_iter()
                    .filter(|c| self.in_window(c, w))
                    .filter_map(|c| c.rect())
                    .map(|r| r[i + 2])
                    .find(|s| *s > rect[i + 2]);
                let next = scroll_value(cur, amount, rect[i + 2], content);
                let number = Owned::new(unsafe { CFNumberCreate(ptr::null(), 13, &next) })
                    .context(UNSUPPORTED)?;
                if !area.attr(axis).is_some_and(|a| a.same(bar))
                    || bar.number("AXValue") != Some(cur)
                {
                    bail!("target_changed")
                }
                validate(bar)?;
                bar.set_attr("AXValue", number.0)?;
                first.get_or_insert_with(|| Input::Ax(super::super::run::clock_ns()));
                if bar.number("AXValue") != Some(cur) {
                    return Ok(());
                }
            }
        }
        let step = if forward {
            "AXIncrement"
        } else {
            "AXDecrement"
        };
        for (obj, action) in [
            (Some(area), page),
            (bar.as_ref(), page),
            (bar.as_ref(), step),
        ] {
            if let Some(obj) = obj
                && obj.supports(action)
            {
                validate(obj)?;
                return obj.perform(action);
            }
        }
        let mut queue = std::collections::VecDeque::from(area.children(128));
        let mut nearest: Option<(f64, Owned)> = None;
        let start = Instant::now();
        for visited in 1..=128 {
            let Some(child) = queue.pop_front() else {
                break;
            };
            if !live() {
                bail!("cancelled")
            }
            if start.elapsed() > Duration::from_secs(2) {
                break;
            }
            if !self.in_window(&child, w) {
                continue;
            }
            if let Some(r) = child.rect() {
                let gap = if forward {
                    r[i] - rect[i] - rect[i + 2]
                } else {
                    rect[i] - r[i] - r[i + 2]
                };
                if gap >= 0.
                    && nearest.as_ref().is_none_or(|(d, _)| gap < *d)
                    && child.supports("AXScrollToVisible")
                {
                    nearest = Some((gap, child));
                    continue;
                }
            }
            queue.extend(child.children(128 - visited - queue.len()));
        }
        if let Some((_, child)) = nearest {
            validate(&child)?;
            return child.perform("AXScrollToVisible");
        }
        if first.is_some() {
            return Ok(());
        }
        bail!("unsupported_in_background")
    }

    pub(super) fn send_ax(
        &self,
        e: &Owned,
        cmd: &Command,
        target: &Element,
        live: &dyn Fn() -> bool,
        first: &mut Option<Input>,
    ) -> Result<()> {
        if let Some(axis) = scroll_axis(cmd) {
            return self.scroll(e, target, cmd, axis, live, first);
        }
        match cmd {
            Command::Press(_) | Command::Click(_) if target.press => {
                if matches!(target.role.as_str(), "AXRow" | "AXTab") && e.writable("AXSelected") {
                    if !live() {
                        bail!("cancelled")
                    }
                    e.set_attr("AXSelected", unsafe { kCFBooleanTrue })
                } else if target.role == "AXPopUpButton"
                    && !e.pressable()
                    && e.supports("AXShowMenu")
                {
                    if !live() {
                        bail!("cancelled")
                    }
                    e.perform("AXShowMenu")
                } else {
                    if !live() {
                        bail!("cancelled")
                    }
                    e.perform("AXPress")
                }
            }
            Command::Focus(_) | Command::Click(_) => {
                self.require_background()?;
                if !live() {
                    bail!("cancelled")
                }
                e.set_attr("AXFocused", unsafe { kCFBooleanTrue })
            }
            Command::Key(key) => {
                let confirm = key == "return"
                    && e.supports("AXConfirm")
                    && self
                        .app
                        .attr("AXFocusedUIElement")
                        .is_some_and(|f| f.same(e));
                if !live() {
                    bail!("cancelled")
                }
                e.perform(if confirm { "AXConfirm" } else { "AXPress" })
            }
            Command::Type(text) => {
                self.require_background()?;
                let value = Owned::string(text);
                if e.writable("AXSelectedText") {
                    if !live() {
                        bail!("cancelled")
                    }
                    return e.set_attr("AXSelectedText", value.0);
                }
                let old = e.field_value().context(UNSUPPORTED)?;
                if !e.writable("AXValue") || unsafe { CFStringGetLength(old.0) } > 65536 {
                    bail!("unsupported_in_background")
                }
                let new = Owned::new(unsafe { CFStringCreateMutableCopy(ptr::null(), 0, old.0) })
                    .context(UNSUPPORTED)?;
                unsafe { CFStringAppend(new.0, value.0) };
                self.recheck(e, cmd, target)?;
                self.require_background()?;
                if !e.field_value().is_some_and(|v| v.same(&old)) {
                    bail!("target_changed")
                }
                if !live() {
                    bail!("cancelled")
                }
                e.set_attr("AXValue", new.0)
            }
            Command::Set(..) if e.writable("AXValue") => {
                self.replace_field(e, cmd, target, live, first, None)
            }
            // Some native editors expose only range replacement. This route
            // never posts keys and is unavailable to the foreground driver.
            Command::Set(..) if self.apps.len() > 1 && crate::desktop::gate::submit(cmd) => {
                // AXValue writability can disappear after the gate. Never
                // replace a selection or type a copied line break.
                bail!("confirmation_required")
            }
            Command::Set(_, text) if self.drive.is_none() => {
                let value = Owned::string(text);
                let old = e.field_value().context(UNSUPPORTED)?;
                let visible = || {
                    replacement_visible(
                        &old,
                        &value,
                        || e.field_value().context("effect_not_observed"),
                        || {
                            if !live() {
                                bail!("cancelled")
                            }
                            self.recheck(e, cmd, target)
                        },
                    )
                };
                if !e.writable("AXSelectedTextRange") || !e.writable("AXSelectedText") {
                    bail!("unsupported_in_background")
                }
                let range = Range {
                    location: 0,
                    length: unsafe { CFStringGetLength(old.0) },
                };
                let all = Owned::new(unsafe { AXValueCreate(4, &range) }).context(UNSUPPORTED)?;
                self.recheck(e, cmd, target)?;
                self.require_background()?;
                if !e.field_value().is_some_and(|v| v.same(&old)) {
                    bail!("target_changed")
                }
                if !live() {
                    bail!("cancelled")
                }
                e.set_attr("AXSelectedTextRange", all.0)?;
                first.get_or_insert_with(|| Input::Ax(super::super::run::clock_ns()));
                self.recheck(e, cmd, target)?;
                self.require_background()?;
                if !e.selected_range_is(range.length)
                    || !e.field_value().is_some_and(|v| v.same(&old))
                {
                    bail!("target_changed")
                }
                if !live() {
                    bail!("cancelled")
                }
                e.set_attr("AXSelectedText", value.0)?;
                self.recheck(e, cmd, target)?;
                if !visible()? {
                    bail!("effect_not_observed")
                }
                Ok(())
            }
            _ => bail!("unsupported_in_background"),
        }
    }
}

#[test]
fn delayed_ax_value_does_not_start_a_second_replacement() {
    let old = Owned::string("");
    let value = Owned::string("Refund check");
    let mut replies = ["", "Refund check"].into_iter();
    let landed = replacement_visible(
        &old,
        &value,
        || Ok(Owned::string(replies.next().unwrap())),
        || Ok(()),
    )
    .unwrap();
    assert!(landed, "selection fallback would now find changed text");
}

#[test]
fn ax_readback_stops_on_changed_target_or_unexpected_value() {
    let old = Owned::string("");
    let value = Owned::string("new");
    let mut replies = ["", "new"].into_iter();
    let result = replacement_visible(
        &old,
        &value,
        || Ok(Owned::string(replies.next().unwrap())),
        || bail!("target_changed"),
    );
    assert_eq!(result.unwrap_err().to_string(), "target_changed");
    assert_eq!(replies.next(), Some("new"));
    let result = replacement_visible(
        &old,
        &value,
        || Ok(Owned::string("other")),
        || unreachable!(),
    );
    assert_eq!(result.unwrap_err().to_string(), "effect_not_observed");
    let mut reads = 0;
    assert!(
        !replacement_visible(
            &old,
            &value,
            || {
                reads += 1;
                Ok(Owned::string(""))
            },
            || Ok(())
        )
        .unwrap()
    );
    assert_eq!(reads, 4);
}

#[test]
fn scroll_matches_quartz_and_clamps_to_viewport() {
    assert_eq!(
        scroll_axis(&Command::Key("pagedown".into())),
        Some((VERTICAL, -360))
    );
    assert_eq!(
        scroll_axis(&Command::Scroll([20, 20], -40, 10)),
        Some((HORIZONTAL, -40))
    );
    assert_eq!(scroll_value(0., -1, 200., Some(2400.)), 0.15);
    assert_eq!(scroll_value(1., -360, 200., None), 1.);
    assert_eq!(scroll_value(0.5, 360, 200., Some(400.)), 0.);
    assert_eq!(scroll_value(0., -360, 200., None), 0.4);
}

#[test]
fn an_inactive_window_scroll_bar_is_usable_when_its_value_is_writable() {
    // Measured on the ladder fixture: AXEnabled 0, AXValue settable, setting it scrolled.
    assert!(bar_usable(Some("AXScrollBar"), true, true));
    assert!(bar_usable(Some("AXScrollBar"), false, false));
    assert!(!bar_usable(Some("AXScrollBar"), true, false));
    assert!(!bar_usable(Some("AXButton"), false, true));
    assert!(!bar_usable(None, false, true));
}

#[test]
fn l3policy_file_save_is_exact_and_command_only() {
    for (menu, title, key, modifiers, valid) in [
        ("File", "Save", "s", 0., true),
        ("ファイル", "保存", "S", 0., true),
        ("File", "Save As…", "S", 0., false),
        ("File", "Save", "s", 1., false),
        ("Edit", "Save", "s", 0., false),
        ("File", "Save", "e", 0., false),
    ] {
        assert_eq!(file_save(menu, title, key, modifiers), valid);
    }
}

#[test]
fn l3fix10_numeric_ax_modal_flags_are_binary_only() {
    for (n, expected) in [(0., Some(false)), (1., Some(true)), (2., None)] {
        let v = Owned::new(unsafe { CFNumberCreate(ptr::null(), 13, &n) }).unwrap();
        assert_eq!(v.binary_flag(), expected);
    }
}

#[cfg(test)]
pub(in crate::desktop) fn inactive_save_candidate(item: &Element) -> Result<bool> {
    let flag = Owned::new(unsafe { CFRetain(kCFBooleanFalse) }).unwrap();
    save_candidate(
        file_save("File", &item.label, "S", 0.),
        false,
        flag.binary_flag(),
        item.press,
        true,
    )
}
