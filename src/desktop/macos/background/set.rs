use super::*;
use crate::desktop::run::FocusMismatch;

trait SetBackend {
    fn recheck(&self) -> Result<()>;
    fn value(&self) -> Result<Owned>;
    fn set_ax_value(&mut self, value: &Owned) -> Result<()>;
    fn focus(&mut self) -> Result<()>;
    fn focused(&self) -> bool;
    fn app_focus_matches(&self) -> Result<Option<bool>>;
    fn other_focused_input(&self) -> Result<bool>;
    fn select_all(&mut self, length: isize) -> Result<()>;
    fn selected_all(&self, length: isize) -> bool;
    fn post(&mut self, chunk: &[u16]) -> Result<()>;
}

// AXValue, focus and selection change as a consequence of the edit. The
// caller independently pins the AX handle, process, window, subrole and DOM ID.
pub(in crate::desktop::macos) fn same_target_identity(
    expected: &Element,
    current: Option<&Element>,
    owned: bool,
) -> bool {
    owned
        && expected.enabled
        && expected.set
        && current.is_some_and(|e| {
            e.enabled
                && e.set
                && e.id == expected.id
                && e.role == expected.role
                && e.label == expected.label
                && e.rect
                    .iter()
                    .zip(expected.rect)
                    .all(|(a, b)| (a - b).abs() < 1.)
        })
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

fn check_focus(b: &impl SetBackend) -> Result<()> {
    b.recheck()?;
    if !b.focused() {
        bail!("focus_mismatch")
    }
    match b.app_focus_matches()? {
        Some(true) => Ok(()),
        Some(false) => bail!("focus_mismatch"),
        None => {
            if b.other_focused_input()? {
                bail!("focus_mismatch")
            }
            // A complete window scan may take longer than a single AX query.
            b.recheck()?;
            if !b.focused() || b.app_focus_matches()? == Some(false) {
                bail!("focus_mismatch")
            }
            Ok(())
        }
    }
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
        bail!("target_changed")
    }
    let length = unsafe { CFStringGetLength(old.0) };
    if length > 0 {
        b.select_all(length)?;
        check_focus(b)?;
        if !b.selected_all(length) {
            bail!("nonempty_unselectable")
        }
        if !b.value()?.same(&old) {
            bail!("target_changed")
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
        }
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

    fn app_focus_matches(&self) -> Result<Option<bool>> {
        match self.mac.app.attr_status("AXFocusedUIElement") {
            Ok(e) if e.same(self.field) => Ok(Some(true)),
            // Keep the exact element that failed the comparison. A second
            // AXFocusedUIElement query may already name a different control.
            Ok(e) => Err(Box::new(self.mismatch(Some(&e)))),
            Err(-25204 | -25212) if self.mac.drive.is_none() => Ok(None), // CannotComplete / no value
            _ => bail!("focus_mismatch"),
        }
    }

    fn other_focused_input(&self) -> Result<bool> {
        let w = self.mac.window.as_ref().context("target_changed")?;
        let mut found = false;
        let clear = self
            .mac
            .inspect_tree(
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
                    ) || node.optional_flag("AXEditable")?
                    {
                        let focused = node.attr("AXFocused")?;
                        if unsafe { CFEqual(focused.0, kCFBooleanFalse) == 0 } {
                            return Some(false);
                        }
                    }
                    Some(true)
                },
            )
            .context("focus_mismatch")?;
        Ok(!clear || !found)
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
    pub(super) fn replace_field(
        &self,
        field: &Owned,
        cmd: &Command,
        target: &Element,
        live: &dyn Fn() -> bool,
        first: &mut Option<Input>,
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
