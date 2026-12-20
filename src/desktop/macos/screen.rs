//! Collect context only for the retained target. Do not read editable values
//! or flatten unrelated windows, groups or nested dialogs into this scope.
use super::*;
use crate::desktop::gate::{NativePress, Screen};

type Probe<T> = std::result::Result<T, &'static str>;

unsafe extern "C" {
    fn CFArrayCreate(allocator: Ref, values: *const Ref, count: isize, callbacks: Ref) -> Ref;
    fn AXUIElementCopyMultipleAttributeValues(
        element: Ref,
        names: Ref,
        options: u32,
        values: *mut Ref,
    ) -> i32;
}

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
        let Some(title) = modal.optional_text("AXTitle") else {
            screen.incomplete = true;
            return;
        };
        screen.modal_title = title;
        // A limited or failed read must not hide a replacement warning
        // behind an otherwise ordinary export confirmation.
        let Some(children) = modal.bounded_list("AXChildren", 128) else {
            screen.incomplete = true;
            return;
        };
        let mut queue = std::collections::VecDeque::from(children);
        for visited in 1..=128 {
            let Some(node) = queue.pop_front() else {
                return;
            };
            if start.elapsed() > Duration::from_secs(2) || self.cancelled() {
                break;
            }
            if !node.belongs(self.target.pid) || node.modal_role().is_some() || node.secure() {
                break;
            }
            let Some(role) = node.text("AXRole") else {
                break;
            };
            if role == "AXStaticText" {
                let Some(line) = node.text("AXValue").or_else(|| node.text("AXTitle")) else {
                    screen.incomplete = true;
                    continue;
                };
                if screen.modal_static_text.len() >= 32 {
                    break;
                }
                screen.modal_static_text.push(line);
            } else {
                let Some(children) = node.bounded_list("AXChildren", 128 - visited - queue.len())
                else {
                    break;
                };
                queue.extend(children);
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
            default_button: handle.flag("AXDefaultButton"),
            destructive: handle.flag("AXDestructiveAction")
                || handle.supports("AXDestructiveAction"),
            ..Default::default()
        };
        screen.default_button |= screen.subrole == "AXDefaultButton";
        screen.destructive |= screen.subrole == "AXDestructiveAction";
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
            if self.apps.len() > 1 && node.text("AXRole").as_deref() == Some("AXWebArea") {
                screen.in_web_area = true;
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
            screen.default_button |= node
                .attr("AXDefaultButton")
                .is_some_and(|b| unsafe { CFEqual(b.0, handle.0) != 0 });
            if let Some(role) = node.modal_role() {
                // AppKit can publish the sheet's default on its parent window.
                if role == "AXSheet" {
                    screen.default_button |= w
                        .attr("AXDefaultButton")
                        .is_some_and(|button| button.same(handle));
                }
                screen.modal_role = Some(role);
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

// Only for structural traversal. The secure-field and retained Set
// probes continue to require their original, strict AXSubrole reads.
fn modal_subrole_absent(code: i32, advertised: impl FnOnce() -> Option<bool>) -> bool {
    matches!(code, -25205 | -25212)
        || (matches!(code, -25200 | -25201 | -25208) && advertised() == Some(false))
}

// The same traversal also visits other windows, controls and ancestors.
// Keep the failing AX status in the fixed diagnostic vocabulary.
fn subrole_read_error(code: i32) -> &'static str {
    match code {
        -25200 => "AXSubrole.read(-25200)",
        -25201 => "AXSubrole.read(-25201)",
        -25202 => "AXSubrole.read(-25202)",
        -25204 => "AXSubrole.read(-25204)",
        -25208 => "AXSubrole.read(-25208)",
        -25211 => "AXSubrole.read(-25211)",
        _ => "AXSubrole.read",
    }
}

// Only for the pinned member of this app's AXWindows. A missing subrole
// needs two independent, positive AX reads. Never override a reported
// non-standard subrole, a timeout, or a stale element.
fn standard_window(
    role: &str,
    subrole: std::result::Result<&str, i32>,
    main: Option<bool>,
    modal: Option<bool>,
) -> bool {
    role == "AXWindow"
        && match subrole {
            Ok(name) => name == "AXStandardWindow",
            Err(-25200 | -25201 | -25205 | -25208 | -25212) => {
                main == Some(true) && modal == Some(false)
            }
            Err(_) => false,
        }
}

fn structural_subrole(
    read: std::result::Result<Owned, i32>,
    advertised: impl FnOnce() -> Option<bool>,
    batch: impl FnOnce() -> std::result::Result<Owned, i32>,
) -> Probe<String> {
    let result = match read {
        Err(code) if modal_subrole_absent(code, advertised) => return Ok(String::new()),
        // A generic failure on a child need not mean its subrole is absent.
        // Ask for the role and subrole together once on that same handle.
        Err(-25200) => batch(),
        other => other,
    };
    match result {
        Ok(value) => {
            let s = value.as_text().ok_or("AXSubrole.type_or_size")?;
            value
                .same(&Owned::string(&s))
                .then_some(s)
                .ok_or("AXSubrole.invalid")
        }
        Err(-25205 | -25212) => Ok(String::new()),
        Err(code) => Err(subrole_read_error(code)),
    }
}

#[test]
fn l3fix13_keypad_subrole_requires_an_independent_result_after_failure() {
    let probe = |batch| structural_subrole(Err(-25200), || Some(true), || batch);
    assert_eq!(probe(Err(-25200)), Err("AXSubrole.read(-25200)"));
    assert_eq!(probe(Err(-25212)), Ok(String::new()));
    assert_eq!(probe(Ok(Owned::string("AXGroup"))), Ok("AXGroup".into()));
    assert_eq!(
        modal_metadata(
            "AXGroup",
            probe(Ok(Owned::string("AXDialog"))),
            |_| panic!()
        ),
        Ok(false)
    );
    assert_eq!(
        structural_subrole(Err(-25204), || None, || panic!()),
        Err("AXSubrole.read(-25204)")
    );
}

fn modal_metadata(
    role: &str,
    subrole: Probe<String>,
    optional: impl Fn(&str) -> Option<Option<Owned>>,
) -> Probe<bool> {
    if is_modal(role) || is_modal(&subrole?) {
        return Ok(false);
    }
    modal_flags(role, optional)
}

fn modal_flags(role: &str, optional: impl Fn(&str) -> Option<Option<Owned>>) -> Probe<bool> {
    if let Some(flag) = optional("AXModal").ok_or("AXModal.read")?
        && flag.binary_flag().ok_or("AXModal.type")?
    {
        return Ok(false);
    }
    if role == "AXWindow" {
        // An empty optional array may reject a range/count request.
        // Inspect the array itself, without enumerating its children.
        if let Some(sheets) = optional("AXSheets").ok_or("AXSheets.read")? {
            unsafe {
                if CFGetTypeID(sheets.0) != CFArrayGetTypeID() {
                    return Err("AXSheets.type");
                }
                return Ok(CFArrayGetCount(sheets.0) == 0);
            }
        }
    }
    Ok(true)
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

    pub(super) fn bounded_list(&self, key: &str, limit: usize) -> Option<Vec<Self>> {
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

    // Only an explicit per-attribute no-value/unsupported result counts
    // as absence. Reject partial arrays, CFNull and a changed role.
    fn batch_subrole(&self, role: &str) -> std::result::Result<Owned, i32> {
        let keys = [Self::string("AXRole"), Self::string("AXSubrole")];
        let names = [keys[0].0, keys[1].0];
        let mut values = ptr::null();
        unsafe {
            // The non-retaining array borrows the two keys until the call returns.
            let attrs = Self::new(CFArrayCreate(ptr::null(), names.as_ptr(), 2, ptr::null()))
                .ok_or(-25200)?;
            if AXUIElementCopyMultipleAttributeValues(self.0, attrs.0, 0, &mut values) != 0 {
                return Err(-25200);
            }
            let values = Self::new(values).ok_or(-25200)?;
            if CFGetTypeID(values.0) != CFArrayGetTypeID()
                || CFArrayGetCount(values.0) != 2
                || CFEqual(CFArrayGetValueAtIndex(values.0, 0), Self::string(role).0) == 0
            {
                return Err(-25200);
            }
            let sub = CFArrayGetValueAtIndex(values.0, 1);
            if CFGetTypeID(sub) == AXValueGetTypeID() {
                const AX_ERROR: u32 = 5;
                let mut code: i32 = -25200;
                if AXValueGetValue(sub, AX_ERROR, ptr::addr_of_mut!(code).cast()) == 0 {
                    return Err(-25200);
                }
                return Err(code);
            }
            Self::new(CFRetain(sub)).ok_or(-25200)
        }
    }

    fn structural_subrole(&self, role: &str) -> Probe<String> {
        structural_subrole(
            self.attr_status("AXSubrole"),
            || Some(self.attribute_names()?.lists_name("AXSubrole")),
            || self.batch_subrole(role),
        )
    }

    pub(super) fn native_path(&self, window: &Owned, pid: i32) -> Probe<bool> {
        let mut parent = self.attr("AXParent");
        for _ in 0..16 {
            let node = parent.ok_or("ancestor.AXParent")?;
            if !node.belongs(pid) {
                return Err("ancestor.ownership");
            }
            if node.same(window) {
                return Ok(true);
            }
            let role = node.text("AXRole").ok_or("ancestor.AXRole")?;
            if !native_container(
                &role,
                &node.structural_subrole(&role)?,
                node.optional_flag("AXEditable"),
            )
            .ok_or("ancestor.AXEditable")?
            {
                return Ok(false);
            }
            parent = node.attr("AXParent");
        }
        Err("ancestor.depth")
    }
}

impl Mac {
    // Share a bounded, complete walk between native Press and the focus fallback.
    // No field value is read. A false visitor result stops the walk immediately.
    pub(super) fn inspect_tree(
        &self,
        roots: Vec<Owned>,
        visit: impl FnMut(&Owned, &str) -> Probe<bool>,
    ) -> Probe<bool> {
        self.inspect_pid_tree(self.target.pid, roots, visit)
    }

    fn inspect_pid_tree(
        &self,
        pid: i32,
        roots: Vec<Owned>,
        mut visit: impl FnMut(&Owned, &str) -> Probe<bool>,
    ) -> Probe<bool> {
        let start = Instant::now();
        let mut queue = std::collections::VecDeque::from(roots);
        let mut remaining = 512usize;
        while let Some(node) = queue.pop_front() {
            if self.cancelled() || start.elapsed() > Duration::from_secs(2) {
                return Err("tree.interrupted");
            }
            if !node.belongs(pid) {
                return Err("tree.ownership");
            }
            if !visit(&node, &node.text("AXRole").ok_or("tree.AXRole")?)? {
                return Ok(false);
            }
            remaining -= 1;
            let limit = remaining.checked_sub(queue.len()).ok_or("tree.limit")?;
            queue.extend(
                node.bounded_list("AXChildren", limit)
                    .ok_or("tree.AXChildren")?,
            );
        }
        (start.elapsed() <= Duration::from_secs(2))
            .then_some(true)
            .ok_or("tree.timeout")
    }

    fn modal_free(node: &Owned, role: &str) -> Probe<bool> {
        modal_metadata(role, node.structural_subrole(role), |key| {
            node.optional(key)
        })
    }

    pub(super) fn no_modals(&self) -> Option<bool> {
        let w = self.window.as_ref()?;
        let windows = self.app.bounded_list("AXWindows", 32)?;
        if !windows.iter().any(|window| window.same(w)) {
            return None;
        }
        self.inspect_tree(windows, Self::modal_free).ok()
    }

    fn native_press(
        &self,
        handle: &Owned,
        target: &Element,
        window_status: &mut Option<i32>,
    ) -> Probe<NativePress> {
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
        let mut standard = false;
        let no_modals = self.inspect_tree(windows, |node, role| {
            if node.same(w) {
                // Use the same read for the modal and standard-window checks.
                // Record the numeric AX status even if the fallback succeeds.
                let raw = node.attr_status("AXSubrole");
                *window_status = Some(raw.as_ref().err().copied().unwrap_or(0));
                let (subrole, main, modal) = match raw {
                    Ok(value) => {
                        let name = value.as_text().ok_or("AXSubrole.type_or_size")?;
                        if !value.same(&Owned::string(&name)) {
                            return Err("AXSubrole.invalid");
                        }
                        (Ok(name), None, None)
                    }
                    Err(code) => (
                        Err(code),
                        node.attr("AXMain").and_then(|v| v.binary_flag()),
                        node.attr("AXModal").and_then(|v| v.binary_flag()),
                    ),
                };
                standard = standard_window(role, subrole.as_deref().map_err(|e| *e), main, modal);
                if !standard {
                    return Err("window_subrole");
                }
                return modal_flags(role, |key| node.optional(key));
            }
            if !Self::modal_free(node, role)? {
                return Ok(false);
            }
            if role == target.role {
                // Missing metadata for a potential duplicate cannot prove uniqueness.
                let label = control_label(|key| node.optional_text(key))?;
                if label.is_empty() && matches!(role, "AXRow" | "AXPopUpButton") {
                    return Err("ambiguous_label");
                }
                if label == target.label
                    && node
                        .optional("AXEnabled")
                        .ok_or("AXEnabled")?
                        .is_none_or(|v| unsafe { CFEqual(v.0, kCFBooleanFalse) == 0 })
                {
                    matches += 1;
                    found |= node.same(handle);
                }
            }
            Ok(true)
        })?;
        Ok(NativePress {
            same_app: found,
            standard_window: standard,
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
        if matches!(cmd, Command::Drag(..)) && target.focused_image() && !target.canvas() {
            // WebKit may expose an opaque canvas as a pressable image. Require
            // the focused leaf itself, directly in web content (no enclosing
            // link or button). action_screen is checked again before dispatch.
            screen.in_web_area = self.browser()
                && handle.bounded_list("AXChildren", 0).is_some()
                && self
                    .app
                    .attr("AXFocusedUIElement")
                    .is_some_and(|e| e.same(handle))
                && handle.attr("AXParent").is_some_and(|parent| {
                    parent.belongs(self.target.pid)
                        && parent.text("AXRole").as_deref() == Some("AXWebArea")
                });
        }
        if self.apps.len() > 1 && matches!(cmd, Command::Set(..)) && super::super::gate::submit(cmd)
        {
            screen.writable_value = handle.writable("AXValue");
        }
        if self.unattended_background && cmd.save() && self.save_clear() {
            screen.inactive_save = !target.enabled && self.save_inactive();
            screen.save_document = self
                .window
                .as_ref()
                .and_then(Owned::local_document)
                .filter(|url| self.observed_document.as_ref() == Some(url));
        }
        if self.restricted && self.mode == Mode::Background && matches!(cmd, Command::Press(_)) {
            match self.native_press(handle, target, &mut screen.window_subrole_status) {
                Ok(mut snapshot) => {
                    if snapshot.no_modals && self.apps.len() > 1 {
                        snapshot.no_modals = self.apps.iter().enumerate().all(|(i, slot)| {
                            i == self.active
                                || slot
                                    .app
                                    .bounded_list("AXWindows", 32)
                                    .is_some_and(|windows| {
                                        slot.window.as_ref().is_some_and(|w| {
                                            windows.iter().any(|item| item.same(w))
                                        }) && self.inspect_pid_tree(
                                            slot.target.pid,
                                            windows,
                                            Self::modal_free,
                                        ) == Ok(true)
                                    })
                        });
                    }
                    screen.native = Some(snapshot);
                }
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

#[test]
fn l3fix10_native_tree_handles_unadvertised_subrole_on_keypad_group() {
    // A non-window child can reject a probe even when the attribute list
    // positively excludes the optional subrole. Never ignore a timeout.
    for code in [-25200, -25201, -25208] {
        assert!(modal_subrole_absent(code, || Some(false)));
        assert!(!modal_subrole_absent(code, || Some(true)));
        assert!(!modal_subrole_absent(code, || None));
    }
    assert!(!modal_subrole_absent(-25204, || Some(false)));
}

#[test]
fn l3fix10_modal_metadata_identifies_every_failed_probe_and_stops_on_dialogs() {
    let window = || Ok("AXStandardWindow".into());
    assert_eq!(
        modal_metadata("AXWindow", window(), |_| Some(None)),
        Ok(true)
    );
    assert_eq!(
        modal_metadata("AXGroup", Err("AXSubrole.read"), |_| panic!()),
        Err("AXSubrole.read")
    );
    assert_eq!(
        modal_metadata("AXWindow", window(), |_| None),
        Err("AXModal.read")
    );
    assert_eq!(
        modal_metadata("AXWindow", window(), |key| (key == "AXModal")
            .then_some(None)),
        Err("AXSheets.read")
    );
    assert_eq!(
        modal_metadata("AXWindow", window(), |key| Some(
            (key == "AXSheets").then(|| Owned::string(""))
        )),
        Err("AXSheets.type")
    );
    assert_eq!(
        modal_metadata("AXWindow", Ok("AXDialog".into()), |_| panic!()),
        Ok(false)
    );
    assert_eq!(
        modal_metadata("AXGroup", Ok(String::new()), |_| Some(Owned::new(unsafe {
            CFRetain(kCFBooleanTrue)
        }))),
        Ok(false)
    );
}

#[test]
fn l3fix11_pinned_window_needs_independent_proof_when_subrole_is_unavailable() {
    for code in [-25200, -25201, -25205, -25208, -25212] {
        let check = |role, main, modal| standard_window(role, Err(code), main, modal);
        assert!(check("AXWindow", Some(true), Some(false)));
        assert!(!check("AXWindow", None, Some(false)));
        assert!(!check("AXWindow", Some(false), Some(false)));
        assert!(!check("AXWindow", Some(true), None));
        assert!(!check("AXWindow", Some(true), Some(true)));
        assert!(!check("AXSheet", Some(true), Some(false)));
    }
    for code in [-25202, -25204, -25211] {
        assert!(!standard_window(
            "AXWindow",
            Err(code),
            Some(true),
            Some(false)
        ));
    }
    assert!(standard_window(
        "AXWindow",
        Ok("AXStandardWindow"),
        None,
        None
    ));
    for subrole in ["AXDialog", "AXSystemDialog", "AXFloatingWindow", ""] {
        assert!(!standard_window(
            "AXWindow",
            Ok(subrole),
            Some(true),
            Some(false)
        ));
    }
}

#[test]
fn l3fix11_nonwindow_subrole_failure_keeps_its_code_and_blocks_the_walk() {
    let error = subrole_read_error(-25204);
    assert_eq!(error, "AXSubrole.read(-25204)");
    assert_eq!(
        modal_metadata("AXGroup", Err(error), |_| panic!()),
        Err(error)
    );
}
