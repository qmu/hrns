//! Collect context only for the retained target. Do not read editable values
//! or flatten unrelated windows, groups or nested dialogs into this scope.
use super::*;
use crate::desktop::gate::{NativePress, Screen};

fn is_modal(role: &str) -> bool {
    matches!(role, "AXAlert" | "AXSheet" | "AXDialog" | "AXSystemDialog")
}

fn document_role(role: &str) -> bool {
    matches!(
        role,
        "AXWebArea" | "AXDocument" | "AXTextArea" | "AXTextField" | "AXEditableText"
    )
}

fn native_container(role: &str, subrole: &str, editable: Option<bool>) -> Option<bool> {
    Some(!document_role(role) && !document_role(subrole) && !editable?)
}

pub(super) fn control_label(
    text: impl Fn(&str) -> Option<String>,
) -> std::result::Result<String, &'static str> {
    for key in ["AXTitle", "AXDescription", "AXPlaceholderValue"] {
        let value = text(key).ok_or(key)?;
        if !value.is_empty() {
            return Ok(value);
        }
    }
    Ok(String::new())
}

impl Owned {
    fn modal_role(&self) -> Option<String> {
        [self.text("AXRole"), self.text("AXSubrole")]
            .into_iter()
            .flatten()
            .find(|r| is_modal(r))
            .or_else(|| self.flag("AXModal").then(|| "AXDialog".into()))
    }

    pub(super) fn secure(&self) -> bool {
        ["AXRole", "AXSubrole"]
            .iter()
            .any(|a| self.text(a).as_deref() == Some("AXSecureTextField"))
    }
}

impl Mac {
    fn modal_text(&self, modal: &Owned, screen: &mut Screen, start: Instant) {
        let mut queue = std::collections::VecDeque::from(modal.children(128));
        for visited in 1..=128 {
            let Some(node) = queue.pop_front() else {
                return;
            };
            if start.elapsed() > Duration::from_secs(2) || self.cancelled() {
                break;
            }
            if !node.belongs(self.target.pid) || node.modal_role().is_some() || node.secure() {
                continue;
            }
            if node.text("AXRole").as_deref() == Some("AXStaticText") {
                let Some(line) = node.text("AXValue").or_else(|| node.text("AXTitle")) else {
                    screen.incomplete = true;
                    continue;
                };
                if screen.modal_static_text.len() >= 32 {
                    break;
                }
                screen.modal_static_text.push(line);
            } else {
                queue.extend(node.children(128 - visited - queue.len()));
            }
        }
        screen.incomplete = true;
    }

    pub(super) fn screen_for(&self, handle: &Owned, target: &Element) -> Result<Screen> {
        let w = self.window.as_ref().context("target_changed")?;
        if !handle.belongs(self.target.pid) || !w.belongs(self.target.pid) {
            bail!("target_changed")
        }
        let start = Instant::now();
        let mut screen = Screen {
            window_role: w.text("AXRole").unwrap_or_default(),
            window_title: w.text("AXTitle").unwrap_or_default(),
            title: handle.text("AXTitle").unwrap_or_default(),
            label: handle.text("AXLabel").unwrap_or_default(),
            description: handle.text("AXDescription").unwrap_or_default(),
            identifier: handle.text("AXIdentifier").unwrap_or_default(),
            placeholder: handle.text("AXPlaceholderValue").unwrap_or_default(),
            subrole: handle.text("AXSubrole").unwrap_or_default(),
            default_or_destructive: handle.flag("AXDefaultButton")
                || handle.flag("AXDestructiveAction")
                || handle.supports("AXDestructiveAction"),
            ..Default::default()
        };
        if screen.subrole == "AXDefaultButton" || screen.subrole == "AXDestructiveAction" {
            screen.default_or_destructive = true;
        }
        if target.role == "AXWindow" || !target.id.starts_with('#') {
            return Ok(screen);
        }
        let mut parent = handle.attr("AXParent");
        for depth in 0..16 {
            let Some(node) = parent.take() else { break };
            if !node.belongs(self.target.pid)
                || start.elapsed() > Duration::from_secs(2)
                || self.cancelled()
            {
                bail!("target_changed")
            }
            if depth == 0 {
                let items = node.children(97);
                screen.incomplete = items.len() > 96;
                for b in items.iter().take(96) {
                    if start.elapsed() > Duration::from_secs(2) || self.cancelled() {
                        bail!("target_changed")
                    }
                    if !b.belongs(self.target.pid)
                        || unsafe { CFEqual(b.0, handle.0) != 0 }
                        || b.text("AXRole").as_deref() != Some("AXButton")
                    {
                        continue;
                    }
                    let name = ["AXTitle", "AXLabel", "AXDescription", "AXIdentifier"]
                        .iter()
                        .filter_map(|attr| b.text(attr))
                        .collect::<Vec<_>>()
                        .join(" ");
                    screen.sibling_buttons.push(name);
                }
            }
            screen.default_or_destructive |= node
                .attr("AXDefaultButton")
                .is_some_and(|b| unsafe { CFEqual(b.0, handle.0) != 0 });
            if let Some(role) = node.modal_role() {
                screen.modal_role = Some(role);
                screen.modal_title = node.text("AXTitle").unwrap_or_default();
                self.modal_text(&node, &mut screen, start);
                return Ok(screen);
            }
            if unsafe { CFEqual(node.0, w.0) != 0 } {
                return Ok(screen);
            }
            parent = node.attr("AXParent");
        }
        // Some controls have no AXParent. A modal window still owns them.
        if let Some(role) = w.modal_role() {
            screen.modal_role = Some(role);
            screen.modal_title = screen.window_title.clone();
            self.modal_text(w, &mut screen, start);
        }
        Ok(screen)
    }
}

// An empty array has no valid index 0. Also, a nonstandard AX name
// can be rejected as an invalid argument instead of "unsupported". In
// that case require a complete attribute list before treating it as absent.
fn absent_attribute(key: &str, code: i32, advertised: impl FnOnce() -> Option<bool>) -> bool {
    key != "AXWindows"
        && match code {
            -25205 | -25212 => true,
            -25200 | -25201 | -25208
                if matches!(key, "AXEditable" | "AXModal" | "AXSheets" | "AXChildren") =>
            {
                advertised() == Some(false)
            }
            _ => false,
        }
}

fn list_size(count: std::result::Result<isize, i32>, limit: usize) -> Option<usize> {
    let count = usize::try_from(count.ok()?).ok()?;
    (count <= limit).then_some(count)
}

// Unlike the observation path, these probes must distinguish an absent optional
// attribute from a failed read. Neither a partial tree nor a timeout proves absence.
impl Owned {
    fn optional(&self, key: &str) -> Option<Option<Self>> {
        match self.attr_status(key) {
            Ok(v) => Some(Some(v)),
            Err(code) if self.absent(key, code) => Some(None),
            Err(_) => None,
        }
    }

    pub(super) fn optional_text(&self, key: &str) -> Option<String> {
        match self.optional(key)? {
            None => Some(String::new()),
            Some(value) => {
                let s = value.as_text()?;
                // A C string conversion alone could silently truncate at NUL.
                value.same(&Self::string(&s)).then_some(s)
            }
        }
    }

    pub(super) fn optional_flag(&self, key: &str) -> Option<bool> {
        let Some(value) = self.optional(key)? else {
            return Some(false);
        };
        value.as_bool()
    }

    pub(super) fn as_bool(&self) -> Option<bool> {
        unsafe {
            if CFEqual(self.0, kCFBooleanTrue) != 0 {
                Some(true)
            } else if CFEqual(self.0, kCFBooleanFalse) != 0 {
                Some(false)
            } else {
                None
            }
        }
    }

    fn absent(&self, key: &str, code: i32) -> bool {
        absent_attribute(key, code, || Some(self.attribute_names()?.lists_name(key)))
    }

    fn bounded_list(&self, key: &str, limit: usize) -> Option<Vec<Self>> {
        let name = Self::string(key);
        let mut size = 0;
        let code = unsafe { AXUIElementGetAttributeValueCount(self.0, name.0, &mut size) };
        if self.absent(key, code) {
            return Some(vec![]);
        }
        let count = list_size(if code == 0 { Ok(size) } else { Err(code) }, limit)?;
        if count == 0 {
            return Some(vec![]);
        }
        let mut items = ptr::null();
        unsafe {
            // One extra slot detects growth between count and copy. Never
            // certify uniqueness on a truncated or changing child list.
            if AXUIElementCopyAttributeValues(self.0, name.0, 0, size + 1, &mut items) != 0 {
                return None;
            }
            let items = Self::new(items)?;
            if CFGetTypeID(items.0) != CFArrayGetTypeID() || CFArrayGetCount(items.0) != size {
                return None;
            }
            (0..size)
                .map(|i| Self::new(CFRetain(CFArrayGetValueAtIndex(items.0, i))))
                .collect()
        }
    }

    pub(super) fn native_path(&self, window: &Owned, pid: i32) -> Option<bool> {
        let mut parent = self.attr("AXParent");
        for _ in 0..16 {
            let node = parent?;
            if !node.belongs(pid) {
                return None;
            }
            if node.same(window) {
                return Some(true);
            }
            if !native_container(
                &node.text("AXRole")?,
                &node.optional_text("AXSubrole")?,
                node.optional_flag("AXEditable"),
            )? {
                return Some(false);
            }
            parent = node.attr("AXParent");
        }
        None
    }
}

impl Mac {
    // Share a bounded, complete walk between native Press and the focus fallback.
    // No field value is read. A false visitor result stops the walk immediately.
    pub(super) fn inspect_tree(
        &self,
        roots: Vec<Owned>,
        mut visit: impl FnMut(&Owned, &str) -> Option<bool>,
    ) -> Option<bool> {
        let start = Instant::now();
        let mut queue = std::collections::VecDeque::from(roots);
        let mut remaining = 512usize;
        while let Some(node) = queue.pop_front() {
            if self.cancelled()
                || start.elapsed() > Duration::from_secs(2)
                || !node.belongs(self.target.pid)
            {
                return None;
            }
            if !visit(&node, &node.text("AXRole")?)? {
                return Some(false);
            }
            remaining -= 1;
            queue.extend(node.bounded_list("AXChildren", remaining.checked_sub(queue.len())?)?);
        }
        (start.elapsed() <= Duration::from_secs(2)).then_some(true)
    }

    fn modal_free(node: &Owned, role: &str) -> Option<bool> {
        Some(
            !is_modal(role)
                && !is_modal(&node.optional_text("AXSubrole")?)
                && !node.optional_flag("AXModal")?
                && (role != "AXWindow" || node.bounded_list("AXSheets", 1)?.is_empty()),
        )
    }

    pub(super) fn no_modals(&self) -> Option<bool> {
        let w = self.window.as_ref()?;
        let windows = self.app.bounded_list("AXWindows", 32)?;
        if !windows.iter().any(|window| window.same(w)) {
            return None;
        }
        self.inspect_tree(windows, Self::modal_free)
    }

    fn native_press(
        &self,
        handle: &Owned,
        target: &Element,
    ) -> std::result::Result<NativePress, &'static str> {
        let w = self.window.as_ref().ok_or("window")?;
        let pid = self.target.pid;
        if !self.complete {
            return Err("incomplete_observation");
        }
        if !self.in_window(handle, w) || !self.app.belongs(pid) {
            return Err("ownership");
        }
        let windows = self.app.bounded_list("AXWindows", 32).ok_or("AXWindows")?;
        if !windows.iter().any(|window| window.same(w)) {
            return Err("pinned_window");
        }
        let mut found = false;
        let mut matches = 0;
        let mut failure = "window_tree";
        let no_modals = self
            .inspect_tree(windows, |node, role| {
                failure = "modal_metadata";
                if !Self::modal_free(node, role)? {
                    return Some(false);
                }
                if role == target.role {
                    // Missing metadata for a potential duplicate cannot prove uniqueness.
                    let label = control_label(|key| node.optional_text(key))
                        .inspect_err(|&key| failure = key)
                        .ok()?;
                    if label.is_empty() && matches!(role, "AXRow" | "AXPopUpButton") {
                        failure = "ambiguous_label";
                        return None;
                    }
                    failure = "AXEnabled";
                    if label == target.label
                        && node
                            .optional("AXEnabled")?
                            .is_none_or(|v| unsafe { CFEqual(v.0, kCFBooleanFalse) == 0 })
                    {
                        matches += 1;
                        found |= node.same(handle);
                    }
                }
                failure = "window_tree";
                Some(true)
            })
            .ok_or(failure)?;
        Ok(NativePress {
            same_app: found,
            standard_window: w.text("AXSubrole").ok_or("window_subrole")? == "AXStandardWindow",
            no_modals,
            native_ancestors: handle.native_path(w, pid).ok_or("ancestors")?,
            matches,
        })
    }

    pub(super) fn action_screen(
        &self,
        handle: &Owned,
        target: &Element,
        cmd: &Command,
    ) -> Result<Screen> {
        let mut screen = self.screen_for(handle, target)?;
        if self.unattended_background && cmd.save() && self.save_clear() {
            screen.save_document = self
                .window
                .as_ref()
                .and_then(Owned::local_document)
                .filter(|url| self.observed_document.as_ref() == Some(url));
        }
        if self.restricted && self.mode == Mode::Background && matches!(cmd, Command::Press(_)) {
            match self.native_press(handle, target) {
                Ok(snapshot) => screen.native = Some(snapshot),
                Err(reason) => screen.native_unavailable = Some(reason),
            }
        }
        Ok(screen)
    }
}

#[test]
fn native_press_excludes_document_ancestors_and_modal_roles() {
    for role in ["AXWebArea", "AXDocument", "AXTextArea", "AXEditableText"] {
        assert!(document_role(role));
    }
    for role in ["AXSheet", "AXDialog", "AXAlert", "AXSystemDialog"] {
        assert!(is_modal(role));
    }
    assert!(!document_role("AXGroup"));
    assert!(!is_modal("AXDefaultButton"));
}

#[test]
fn l3fix9_native_optional_probes_require_evidence_of_absence() {
    // AppKit nodes need not advertise AXEditable, AXModal or AXSheets.
    // An unsupported array range can also mean an empty array.
    for key in ["AXEditable", "AXModal", "AXSheets", "AXChildren"] {
        assert!(absent_attribute(key, -25201, || Some(false)));
        assert!(!absent_attribute(key, -25201, || Some(true)));
        assert!(!absent_attribute(key, -25201, || None));
        assert!(!absent_attribute(key, -25204, || Some(false)));
    }
    assert!(!absent_attribute("AXWindows", -25205, || Some(false)));
    assert!(!absent_attribute("AXSubrole", -25201, || Some(false)));
    assert_eq!(list_size(Ok(0), 1), Some(0));
    assert_eq!(list_size(Ok(513), 512), None);
    assert_eq!(list_size(Err(-25204), 512), None);
    assert_eq!(list_size(Ok(25), 512), Some(25));
}

#[test]
fn l3fix9_native_path_checks_unadvertised_flags_for_keypad_and_editor() {
    // SwiftUI keypad groups and AppKit scroll views need not advertise
    // AXEditable. An unknown extension name can fail the entire snapshot.
    for role in ["AXGroup", "AXScrollArea"] {
        for code in [-25200, -25201, -25205, -25208, -25212] {
            let absent = absent_attribute("AXEditable", code, || Some(false));
            assert_eq!(
                native_container(role, "", absent.then_some(false)),
                Some(true)
            );
        }
        assert_eq!(native_container(role, "", Some(true)), Some(false));
        assert_eq!(native_container(role, "", None), None);
        assert_eq!(
            native_container(role, "AXWebArea", Some(false)),
            Some(false)
        );
    }
    assert!(!absent_attribute("AXModal", -25200, || Some(true)));
    assert!(!absent_attribute("AXEditable", -25200, || None));
    assert_eq!(native_container("AXWebArea", "", Some(false)), Some(false));
}
