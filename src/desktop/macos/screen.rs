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

pub(super) fn control_label(text: impl Fn(&str) -> Option<String>) -> Option<String> {
    for key in ["AXTitle", "AXDescription", "AXPlaceholderValue"] {
        let value = text(key)?;
        if !value.is_empty() {
            return Some(value);
        }
    }
    Some(String::new())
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

// Unlike the observation path, these probes must distinguish an absent optional
// attribute from a failed read. Neither a partial tree nor a timeout proves absence.
impl Owned {
    fn optional(&self, key: &str) -> Option<Option<Self>> {
        match self.attr_status(key) {
            Ok(v) => Some(Some(v)),
            Err(-25205 | -25212) => Some(None), // unsupported / no value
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

    fn bounded_list(&self, key: &str, limit: usize) -> Option<Vec<Self>> {
        let mut items = ptr::null();
        let status = unsafe {
            AXUIElementCopyAttributeValues(
                self.0,
                Self::string(key).0,
                0,
                (limit + 1) as isize,
                &mut items,
            )
        };
        if matches!(status, -25205 | -25212) && key != "AXWindows" {
            return Some(Vec::new());
        }
        if status != 0 {
            return None;
        }
        let items = Self::new(items)?;
        unsafe {
            if CFGetTypeID(items.0) != CFArrayGetTypeID() {
                return None;
            }
            let count = CFArrayGetCount(items.0);
            if count > limit as isize {
                return None;
            }
            (0..count)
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
            if document_role(&node.text("AXRole")?)
                || document_role(&node.optional_text("AXSubrole")?)
                || node.optional_flag("AXEditable")?
            {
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

    fn native_press(&self, handle: &Owned, target: &Element) -> Option<NativePress> {
        let w = self.window.as_ref()?;
        let pid = self.target.pid;
        if !self.complete || !self.in_window(handle, w) || !self.app.belongs(pid) {
            return None;
        }
        let windows = self.app.bounded_list("AXWindows", 32)?;
        if !windows.iter().any(|window| window.same(w)) {
            return None;
        }
        let mut found = false;
        let mut matches = 0;
        let no_modals = self.inspect_tree(windows, |node, role| {
            if !Self::modal_free(node, role)? {
                return Some(false);
            }
            if role == target.role {
                // Missing metadata for a potential duplicate cannot prove uniqueness.
                let label = control_label(|key| node.optional_text(key))?;
                if label.is_empty() && matches!(role, "AXRow" | "AXPopUpButton") {
                    return None;
                }
                if label == target.label
                    && node
                        .optional("AXEnabled")?
                        .is_none_or(|v| unsafe { CFEqual(v.0, kCFBooleanFalse) == 0 })
                {
                    matches += 1;
                    found |= node.same(handle);
                }
            }
            Some(true)
        })?;
        Some(NativePress {
            same_app: found,
            standard_window: w.text("AXSubrole")? == "AXStandardWindow",
            no_modals,
            native_ancestors: handle.native_path(w, pid)?,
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
            screen.native = self.native_press(handle, target);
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
