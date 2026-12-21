use super::*;
use crate::desktop::run::{FocusMismatch, WebSet};

#[derive(PartialEq)]
enum FocusBinding {
    Direct,
    WebAreaScan,
    WindowScan,
}

trait SetBackend {
    fn recheck(&self) -> Result<()>;
    fn background(&self) -> bool;
    fn writable(&self, attr: &str) -> bool;
    fn value(&self) -> Result<Owned>;
    fn set_ax_value(&mut self, value: &Owned) -> Result<()>;
    fn focus(&mut self) -> Result<()>;
    fn focused(&self) -> bool;
    fn app_focus(&self) -> Result<FocusBinding>;
    fn other_focused_input(&self) -> Result<bool>;
    fn select_all(&mut self, length: isize) -> Result<()>;
    fn selected_all(&self, length: isize) -> bool;
    fn post(&mut self, chunk: &[u16]) -> Result<()>;
}

// AXValue, focus and selection change as a consequence of the edit. The
// caller independently pins the AX handle, process, window, subrole and DOM ID.
pub(in crate::desktop::macos) fn target_difference(
    expected: &Element,
    current: Option<&Element>,
    owned: bool,
) -> Option<&'static str> {
    let Some(e) = current else {
        return Some("description_unavailable");
    };
    if !owned {
        Some("pid_or_window")
    } else if !expected.enabled || !e.enabled {
        Some("enabled")
    } else if !expected.set || !e.set {
        Some("settable")
    } else if e.id != expected.id {
        Some("id")
    } else if e.role != expected.role {
        Some("role")
    } else if e.label != expected.label {
        Some("label")
    } else if !e
        .rect
        .iter()
        .zip(expected.rect)
        .all(|(a, b)| (a - b).abs() < 1.)
    {
        Some("frame")
    } else {
        None
    }
}

fn chunks(text: &str) -> Result<Vec<&str>> {
    use unicode_segmentation::UnicodeSegmentation;
    if text.is_empty()
        || text
            .chars()
            .any(|c| c.is_control() || matches!(c, '\u{2028}' | '\u{2029}'))
    {
        bail!("unsupported_in_background")
    }
    let mut parts = text.grapheme_indices(true);
    let (_, first) = parts.next().context(UNSUPPORTED)?;
    if first.encode_utf16().count() > 16 {
        bail!("unsupported_in_background")
    }
    let mut result = vec![first];
    let mut start = first.len();
    let mut units = 0;
    for (offset, part) in parts {
        let length = part.encode_utf16().count();
        if length > 16 {
            bail!("unsupported_in_background")
        }
        if units + length > 16 {
            result.push(&text[start..offset]);
            start = offset;
            units = 0;
        }
        units += length;
    }
    if start < text.len() {
        result.push(&text[start..]);
    }
    Ok(result)
}

fn scan_on_focus_error(code: i32, background: bool) -> bool {
    // CannotComplete, unsupported attribute, not implemented, or no value.
    background && matches!(code, -25204 | -25205 | -25208 | -25212)
}

fn web_focus_proxy(role: &str, background: bool, ancestor: impl FnOnce() -> bool) -> bool {
    background && role == "AXWebArea" && ancestor()
}

fn check_focus(b: &impl SetBackend) -> Result<FocusBinding> {
    b.recheck()?;
    if !b.focused() {
        bail!("focus_mismatch")
    }
    let binding = b.app_focus()?;
    if binding != FocusBinding::Direct {
        if b.other_focused_input()? {
            bail!("focus_mismatch")
        }
        // A complete window scan may take longer than a single AX query.
        b.recheck()?;
        if !b.focused() {
            bail!("focus_mismatch")
        }
        b.app_focus()?;
    }
    Ok(binding)
}

fn verify_background(b: &impl SetBackend, observed: &mut Option<bool>) -> Result<()> {
    let background = b.background();
    *observed = Some(background);
    if !background {
        bail!("unsupported_in_background")
    }
    Ok(())
}

// WebKit can apply AX setters asynchronously. Poll only the retained field.
// A selection can move the DOM editing session even when AXValue never lands.
fn replace_web_field(b: &mut impl SetBackend, text: &str, web: &mut WebSet) -> Result<()> {
    web.failed_phase = Some("preflight");
    b.recheck()?;
    let old = b.value()?;
    let value = Owned::string(text);
    let length = unsafe { CFStringGetLength(old.0) };
    web.value_writable = Some(b.writable("AXValue"));
    web.range_writable = Some(b.writable("AXSelectedTextRange"));
    if web.value_writable != Some(true) || web.range_writable != Some(true) {
        bail!("unsupported_in_background")
    }
    verify_background(b, &mut web.background_before)?;

    web.failed_phase = Some("range_dispatch");
    b.select_all(length)?;
    web.range_sent = Some(true);
    for attempt in 0..=3 {
        if attempt != 0 {
            std::thread::sleep(Duration::from_millis(20));
        }
        web.failed_phase = Some("background_after_range");
        verify_background(b, &mut web.background_after_range)?;
        web.failed_phase = Some("range_readback");
        b.recheck()?;
        if !b.value()?.same(&old) {
            return Err(Box::new(TargetChanged("value_before_typing")));
        }
        web.range_verified = Some(b.selected_all(length));
        web.field_focused = Some(b.focused());
        if web.range_verified == Some(true) && web.field_focused == Some(true) {
            break;
        }
    }
    if web.range_verified != Some(true) {
        bail!("nonempty_unselectable")
    }
    web.failed_phase = Some("focus_binding");
    if web.field_focused != Some(true) {
        bail!("focus_mismatch")
    }
    web.focus_binding = Some(match check_focus(b)? {
        FocusBinding::Direct => "direct",
        FocusBinding::WebAreaScan => "web_area_scan",
        FocusBinding::WindowScan => "window_scan",
    });
    web.failed_phase = Some("range_readback");
    web.range_verified = Some(b.selected_all(length));
    if web.range_verified != Some(true) || !b.value()?.same(&old) {
        return Err(Box::new(TargetChanged("selection_or_value")));
    }
    web.failed_phase = Some("background_after_range");
    verify_background(b, &mut web.background_after_range)?;
    web.failed_phase = Some("value_dispatch");
    b.set_ax_value(&value)?;
    web.value_sent = Some(true);

    let visible = replacement_visible(
        &old,
        &value,
        || {
            web.failed_phase = Some("background_after_value");
            verify_background(b, &mut web.background_after_value)?;
            web.failed_phase = Some("value_readback");
            b.recheck()?;
            let actual = b.value()?;
            web.readback = Some(if actual.same(&value) {
                if old.same(&value) {
                    "already_matched"
                } else {
                    "match"
                }
            } else if actual.same(&old) {
                "unchanged"
            } else {
                "mismatch"
            });
            Ok(actual)
        },
        || Ok(()),
    )?;
    if !visible {
        bail!("effect_not_observed")
    }
    web.failed_phase = None;
    Ok(())
}

fn verify_delivery(b: &impl SetBackend, expected: &Owned, old: Option<&Owned>) -> Result<()> {
    for _ in 0..8 {
        std::thread::sleep(Duration::from_millis(20));
        check_focus(b)?;
        let actual = b.value()?;
        if actual.same(expected) {
            return Ok(());
        }
        if old.is_some_and(|prior| !actual.same(prior)) {
            break;
        }
    }
    bail!("key_delivery_unverified")
}

fn replace(b: &mut impl SetBackend, text: &str) -> Result<()> {
    let value = Owned::string(text);
    b.recheck()?;
    let old = b.value()?;
    b.set_ax_value(&value)?;
    b.recheck()?;
    if replacement_visible(&old, &value, || b.value(), || b.recheck())? {
        return Ok(());
    }

    if crate::desktop::gate::line_break(text) {
        bail!("unsupported_in_background")
    }
    // Preflight *all* graphemes before moving focus. A canary identical to
    // the previous value cannot prove that any event reached this field.
    let chunks = chunks(text)?;
    let canary = Owned::string(chunks[0]);
    if canary.same(&old) {
        bail!("key_delivery_unverified")
    }
    b.focus()?;
    for _ in 0..5 {
        b.recheck()?;
        if b.focused() {
            break;
        }
        std::thread::sleep(Duration::from_millis(20));
    }
    check_focus(b)?;
    if !b.value()?.same(&old) {
        return Err(Box::new(TargetChanged("value_before_typing")));
    }
    let length = unsafe { CFStringGetLength(old.0) };
    if length > 0 {
        b.select_all(length)?;
        check_focus(b)?;
        if !b.selected_all(length) {
            bail!("nonempty_unselectable")
        }
        if !b.value()?.same(&old) {
            return Err(Box::new(TargetChanged("value_before_typing")));
        }
    }
    b.post(&chunks[0].encode_utf16().collect::<Vec<_>>())?;
    verify_delivery(b, &canary, Some(&old))?;
    if chunks.len() == 1 {
        return Ok(());
    }
    for chunk in &chunks[1..] {
        check_focus(b)?;
        b.post(&chunk.encode_utf16().collect::<Vec<_>>())?;
    }
    verify_delivery(b, &value, None)
}

struct NativeSet<'a> {
    mac: &'a Mac,
    field: &'a Owned,
    cmd: &'a Command,
    target: &'a Element,
    live: &'a dyn Fn() -> bool,
    first: &'a mut Option<Input>,
    source: Option<drive::Drive>,
}

impl NativeSet<'_> {
    fn mismatch(&self, focused: Option<&Owned>) -> FocusMismatch {
        let win = self.mac.window.as_ref();
        let pid = self.mac.target.pid;
        let node = focused.filter(|e| e.belongs(pid));
        let role = node.and_then(|e| e.text("AXRole"));
        let public = node.filter(|e| {
            role.as_ref().is_some_and(|s| !s.contains("Secure"))
                && e.optional_text("AXSubrole")
                    .is_some_and(|s| !s.contains("Secure"))
        });
        // AXFocusedWindow is the app's key-window signal. Do not infer it
        // from AXMain, and preserve unknown values in an inactive app.
        FocusMismatch {
            role,
            label: public.and_then(|e| {
                ["AXLabel", "AXTitle", "AXDescription"]
                    .into_iter()
                    .find_map(|key| e.text(key).filter(|s| !s.is_empty()))
            }),
            placeholder: public.and_then(|e| e.text("AXPlaceholderValue")),
            window_main: win.and_then(|w| w.attr("AXMain")?.as_bool()),
            window_key: win.and_then(|w| {
                self.mac
                    .app
                    .attr("AXFocusedWindow")
                    .filter(|f| f.belongs(pid))
                    .map(|f| f.same(w))
            }),
            app_focus_matches: focused.map(|e| e.same(self.field)),
            scan: None,
        }
    }

    fn web_ancestor(&self, node: &Owned) -> bool {
        let Some(w) = self.mac.window.as_ref() else {
            return false;
        };
        if !self.mac.in_window(node, w) {
            return false;
        }
        let mut parent = self.field.attr("AXParent");
        for _ in 0..16 {
            let Some(ancestor) = parent else { return false };
            if !ancestor.belongs(self.mac.target.pid) || ancestor.same(w) {
                return false;
            }
            if ancestor.same(node) {
                return true;
            }
            parent = ancestor.attr("AXParent");
        }
        false
    }

    fn active(&self) -> Result<()> {
        if !(self.live)() {
            bail!("cancelled")
        }
        Ok(())
    }

    fn destination(&self) -> Result<()> {
        let w = self.mac.window.as_ref().context("target_changed")?;
        if self.mac.drive.is_none() {
            self.mac.require_background()?;
        }
        self.mac.check_main(w)?;
        let windows = self.mac.app.attr("AXWindows").context("focus_mismatch")?;
        if unsafe {
            CFGetTypeID(windows.0) != CFArrayGetTypeID()
                || CFArrayGetCount(windows.0) < 1
                || (CFArrayGetCount(windows.0) > 1 && !w.flag("AXMain"))
        } {
            bail!("focus_mismatch")
        }
        self.active()
    }
}

impl SetBackend for NativeSet<'_> {
    fn recheck(&self) -> Result<()> {
        self.active()?;
        self.mac.recheck(self.field, self.cmd, self.target)?;
        if self.source.is_some() || self.mac.drive.is_some() {
            self.destination()?;
        }
        self.active()
    }

    fn background(&self) -> bool {
        self.mac.check_background_pin().is_ok() && self.mac.require_background().is_ok()
    }

    fn writable(&self, attr: &str) -> bool {
        self.field.writable(attr)
    }

    fn value(&self) -> Result<Owned> {
        self.field.field_value().context("effect_not_observed")
    }

    fn set_ax_value(&mut self, value: &Owned) -> Result<()> {
        self.active()?;
        self.field.set_attr("AXValue", value.0)?;
        self.first
            .get_or_insert_with(|| Input::Ax(crate::desktop::run::clock_ns()));
        Ok(())
    }

    fn focus(&mut self) -> Result<()> {
        if self.mac.drive.is_none() {
            self.source = Some(drive::Drive::new()?);
        }
        self.recheck()?;
        self.field
            .set_attr("AXFocused", unsafe { kCFBooleanTrue })
            .ok()
            .context("focus_mismatch")
    }

    fn focused(&self) -> bool {
        self.field.flag("AXFocused")
    }

    fn app_focus(&self) -> Result<FocusBinding> {
        let background = self.mac.drive.is_none();
        match self.mac.app.attr_status("AXFocusedUIElement") {
            Ok(e) if e.same(self.field) => Ok(FocusBinding::Direct),
            // WebKit may expose the containing web area as first responder.
            // This still requires a full scan and target focus.
            Ok(e)
                if e.belongs(self.mac.target.pid)
                    && web_focus_proxy(
                        &e.text("AXRole").unwrap_or_default(),
                        background,
                        || self.web_ancestor(&e),
                    ) =>
            {
                Ok(FocusBinding::WebAreaScan)
            }
            Ok(e) => Err(Box::new(self.mismatch(Some(&e)))),
            Err(code) if scan_on_focus_error(code, background) => Ok(FocusBinding::WindowScan),
            _ => bail!("focus_mismatch"),
        }
    }

    fn other_focused_input(&self) -> Result<bool> {
        let w = self.mac.window.as_ref().ok_or(TargetChanged("window"))?;
        let mut found = false;
        let mut conflict = None;
        let clear = self.mac.inspect_tree(
            vec![Owned::new(unsafe { CFRetain(w.0) }).unwrap()],
            |node, role| {
                if node.same(self.field) {
                    found = true;
                } else if matches!(
                    role,
                    "AXTextField"
                        | "AXTextArea"
                        | "AXSearchField"
                        | "AXSecureTextField"
                        | "AXComboBox"
                        | "AXEditableText"
                ) || node.optional_flag("AXEditable").ok_or("AXEditable")?
                {
                    if node
                        .attr("AXFocused")
                        .and_then(|v| v.as_bool())
                        .ok_or("AXFocused")?
                        && !web_focus_proxy(role, self.mac.drive.is_none(), || {
                            self.web_ancestor(node)
                        })
                    {
                        // Capture this node at the conflict. Re-reading the
                        // app's focused element would lose the conflicting field.
                        conflict = Some(self.mismatch(Some(node)));
                        return Ok(false);
                    }
                }
                Ok(true)
            },
        );
        if clear == Ok(true) && found {
            return Ok(false);
        }
        let mut info = conflict.unwrap_or_else(|| self.mismatch(None));
        info.app_focus_matches = None;
        info.scan = Some(match clear {
            Ok(false) => "other_focused_input",
            Ok(true) => "target_missing",
            Err(_) => "incomplete",
        });
        Err(Box::new(info))
    }

    fn select_all(&mut self, length: isize) -> Result<()> {
        if !self.field.writable("AXSelectedTextRange") {
            bail!("nonempty_unselectable")
        }
        let range = Range {
            location: 0,
            length,
        };
        let all =
            Owned::new(unsafe { AXValueCreate(4, &range) }).context("nonempty_unselectable")?;
        self.active()?;
        self.field
            .set_attr("AXSelectedTextRange", all.0)
            .ok()
            .context("nonempty_unselectable")?;
        self.first
            .get_or_insert_with(|| Input::Ax(crate::desktop::run::clock_ns()));
        Ok(())
    }

    fn selected_all(&self, length: isize) -> bool {
        self.field.selected_range_is(length)
    }

    fn post(&mut self, chunk: &[u16]) -> Result<()> {
        let source = self
            .source
            .as_ref()
            .or(self.mac.drive.as_ref())
            .context(UNSUPPORTED)?;
        source.post_text(self.mac.target.pid, chunk, self.live)
    }
}

impl Mac {
    pub(in crate::desktop::macos) fn replace_field(
        &self,
        field: &Owned,
        cmd: &Command,
        target: &Element,
        live: &dyn Fn() -> bool,
        first: &mut Option<Input>,
        web: Option<&mut WebSet>,
    ) -> Result<()> {
        let Command::Set(_, text) = cmd else {
            bail!("invalid_target")
        };
        let mut backend = NativeSet {
            mac: self,
            field,
            cmd,
            target,
            live,
            first,
            source: None,
        };
        if let Some(web) = web {
            return replace_web_field(&mut backend, text, web);
        }
        replace(&mut backend, text).map_err(|err| {
            if !err.is::<FocusMismatch>() && err.to_string() == "focus_mismatch" {
                // Other focus stops (e.g. target never focused) have no
                // mismatched handle. Sample once at the stop, without retrying.
                Box::new(backend.mismatch(self.app.attr("AXFocusedUIElement").as_ref()))
            } else {
                err
            }
        })
    }
}

#[cfg(test)]
mod tests;
