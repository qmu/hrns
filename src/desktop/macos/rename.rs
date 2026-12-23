use super::*;
use crate::desktop::rename::{self, Editor};

pub(super) struct Rename {
    old: String,
    path: String,
    list: Owned,
    window: Owned,
    windows: Vec<Owned>,
    window_rect: [f64; 4],
}

impl Owned {
    fn file_name(&self) -> Option<String> {
        if !self.list_item() {
            return None;
        }
        let name = self.attr("AXFilename")?;
        let text = name.as_text()?;
        name.same(&Self::string(&text)).then_some(text)
    }

    fn value_is(&self, expected: &str) -> bool {
        self.attr("AXValue")
            .is_some_and(|value| value.same(&Self::string(expected)))
    }

    fn file_path(&self) -> Option<String> {
        Self::local_file_path(self.attr("AXURL")?)
    }

    fn ancestor_matches(&self, ancestor: &Self, pid: i32) -> bool {
        let mut next = self.attr("AXParent");
        for _ in 0..20 {
            let Some(node) = next else { break };
            if !node.belongs(pid) || node.modal_role().is_some() {
                break;
            }
            if node.same(ancestor) {
                return true;
            }
            next = node.attr("AXParent");
        }
        false
    }
}

impl Rename {
    pub(super) fn prepare(
        mac: &Mac,
        item: &Owned,
        target: &Element,
        view: &View,
        new: &str,
    ) -> Result<Self> {
        if mac.mode != Mode::Drive || view.surface.sheet || view.surface.dialog {
            bail!("confirmation_required")
        }
        let window = mac.window()?;
        let pid = mac.target.pid;
        let old = item
            .file_name()
            .filter(|name| !name.is_empty())
            .context("invalid_target")?;
        let path = item.file_path().context("confirmation_required")?;
        let list = item
            .item_list(&window, pid)
            .context("confirmation_required")?;
        if !rename::valid_name(
            &old,
            new,
            mac.elements
                .iter()
                .filter_map(Owned::file_name)
                .collect::<Vec<_>>()
                .iter()
                .map(String::as_str),
        ) {
            bail!("invalid_target")
        }
        let windows = mac
            .app
            .bounded_list("AXWindows", 32)
            .context("confirmation_required")?;
        if !windows.iter().any(|w| w.same(&window))
            || windows
                .iter()
                .any(|w| !w.belongs(pid) || w.modal_role().is_some() || mac.sheet(w))
        {
            bail!("confirmation_required")
        }
        let prepared = Self {
            old,
            path,
            list,
            window,
            windows,
            window_rect: view.window,
        };
        prepared.recheck(mac, item, target)?;
        Ok(prepared)
    }

    pub(super) fn source(&self) -> &str {
        &self.old
    }

    fn pinned_window(&self, mac: &Mac) -> Result<()> {
        if locked()
            || !mac.app.flag("AXFrontmost")
            || !mac.window()?.same(&self.window)
            || self.window.rect() != Some(self.window_rect)
        {
            bail!("target_changed")
        }
        Ok(())
    }

    pub(super) fn unexpected_window(&self, mac: &Mac) -> Option<bool> {
        let mut windows = mac.app.bounded_list("AXWindows", 32)?;
        // While a name is edited, Finder lists the focused text field itself
        // among its windows. One such field is not a window or a dialog.
        if let Some(i) = windows.iter().position(|w| self.name_editor(mac, w)) {
            windows.remove(i);
        }
        Some(
            windows.len() != self.windows.len()
                || windows.iter().any(|w| {
                    !self.windows.iter().any(|prior| prior.same(w)) || w.modal_role().is_some()
                }),
        )
    }

    fn name_editor(&self, mac: &Mac, node: &Owned) -> bool {
        node.belongs(mac.target.pid)
            && node.text("AXRole").as_deref() == Some("AXTextField")
            && !node.secure()
            && node.attr("AXParent").is_some_and(|parent| parent.same(&mac.app))
            && mac.app.attr("AXFocusedUIElement").is_some_and(|focus| focus.same(node))
    }

    fn window_clear(&self, mac: &Mac) -> Result<()> {
        self.pinned_window(mac)?;
        if self.unexpected_window(mac) != Some(false) || self.windows.iter().any(|w| mac.sheet(w)) {
            bail!("confirmation_required")
        }
        Ok(())
    }

    pub(super) fn recheck(&self, mac: &Mac, item: &Owned, target: &Element) -> Result<()> {
        self.window_clear(mac)?;
        if !contains(self.window_rect, target.center())
            || !contains(target.rect, target.center())
            || !item.current_item(target)
            || item.file_name().as_deref() != Some(&self.old)
            || item.file_path().as_deref() != Some(&self.path)
            || !item
                .item_list(&self.window, mac.target.pid)
                .is_some_and(|list| list.same(&self.list))
        {
            bail!("target_changed")
        }
        mac.drive.as_ref().context("drive_disabled")?.check_point(
            mac,
            target.center().map(f64::from),
            Some(item),
        )?;
        Ok(())
    }

    fn selected(&self, mac: &Mac, item: &Owned) -> bool {
        let pid = mac.target.pid;
        let Some(focus) = mac.app.attr("AXFocusedUIElement") else {
            return false;
        };
        if !focus.belongs(pid) || focus.secure() {
            return false;
        }
        // List view selects the containing row, icon view the group that
        // directly holds the item. Each advertised selection must agree.
        let mut selected = false;
        for attribute in ["AXSelectedChildren", "AXSelectedRows"] {
            let Some(nodes) = self.list.bounded_list(attribute, 1) else {
                return false;
            };
            match nodes.as_slice() {
                [] => {}
                [node]
                    if node.belongs(pid)
                        && (node.same(item)
                            || (node.text("AXRole").as_deref() == Some("AXRow")
                                && item.ancestor_matches(node, pid))
                            || (node.text("AXRole").as_deref() == Some("AXGroup")
                                && item.attr("AXParent").is_some_and(|p| p.same(node)))) =>
                {
                    if !focus.same(&self.list) && !focus.same(node) && !focus.same(item) {
                        return false;
                    }
                    selected = true;
                }
                _ => return false,
            }
        }
        selected
    }

    pub(super) fn observed(&self, mac: &Mac, name: &str) -> bool {
        if self.window_clear(mac).is_err() {
            return false;
        }
        let mut found = false;
        for item in &mac.elements {
            match item.file_name().as_deref() {
                Some(old) if old == self.old => return false,
                Some(new) if new == name && item.ancestor_matches(&self.list, mac.target.pid) => {
                    found = true;
                }
                _ => {}
            }
        }
        found
    }

    pub(super) fn send(
        &self,
        mac: &Mac,
        item: &Owned,
        target: &Element,
        name: &str,
        validate: &dyn Fn() -> Result<()>,
        live: &dyn Fn() -> bool,
        first: &mut Option<Input>,
    ) -> Result<()> {
        let drive = mac.drive.as_ref().context("drive_disabled")?;
        let escape = drive.cleanup_escape()?;
        drive.rename_click(mac, target.center(), validate, live, first)?;
        let selected = || {
            validate()?;
            Ok(self.selected(mac, item))
        };
        wait_for(selected, Duration::from_millis(300), "focus_mismatch")?;
        drive.rename_keys(
            mac,
            &Command::Key("return".into()),
            &|| {
                if !selected()? {
                    bail!("focus_mismatch")
                }
                require_live(live)
            },
            first,
        )?;
        rename::finish(&mut Edit {
            mac,
            rename: self,
            drive,
            item_rect: target.rect,
            name,
            live,
            escape,
            editor: None,
        })
    }
}

fn require_live(live: &dyn Fn() -> bool) -> Result<()> {
    if !live() {
        bail!("cancelled")
    }
    Ok(())
}

fn wait_for(
    mut check: impl FnMut() -> Result<bool>,
    duration: Duration,
    reason: &str,
) -> Result<()> {
    let deadline = Instant::now() + duration;
    loop {
        let matches = check()?;
        let now = Instant::now();
        if now >= deadline {
            bail!("{reason}")
        }
        if matches {
            return Ok(());
        }
        std::thread::sleep((deadline - now).min(Duration::from_millis(15)));
    }
}

struct Edit<'a> {
    mac: &'a Mac,
    rename: &'a Rename,
    drive: &'a drive::Drive,
    item_rect: [f64; 4],
    name: &'a str,
    live: &'a dyn Fn() -> bool,
    escape: Vec<Owned>,
    editor: Option<Owned>,
}

impl Edit<'_> {
    fn check_window(&self) -> Result<()> {
        require_live(self.live)?;
        self.rename.window_clear(self.mac)
    }

    fn matches_editor(&self, field: &Owned) -> bool {
        let pid = self.mac.target.pid;
        field.belongs(pid)
            && field.text("AXRole").as_deref() == Some("AXTextField")
            && field.flag("AXFocused")
            && field
                .optional_text("AXSubrole")
                .is_some_and(|role| role != "AXSecureTextField")
            && field.writable("AXValue")
            && matches!(field.attr_status("AXFilename"), Err(-25205 | -25212))
            && field
                .rect()
                .is_some_and(|rect| rename::near_item(self.item_rect, rect))
            && (field
                .attr("AXParent")
                .is_some_and(|parent| parent.same(&self.mac.app))
                || field.ancestor_matches(&self.rename.window, pid))
    }

    fn current_editor(&self) -> Result<Owned> {
        self.check_window()?;
        let field = self
            .mac
            .app
            .attr("AXFocusedUIElement")
            .context("focus_mismatch")?;
        if !self
            .editor
            .as_ref()
            .is_some_and(|editor| editor.same(&field))
            || !self.matches_editor(&field)
        {
            bail!("focus_mismatch")
        }
        require_live(self.live)?;
        Ok(field)
    }
}

impl Editor for Edit<'_> {
    fn wait_for_old_name(&mut self) -> Result<()> {
        wait_for(
            || {
                self.check_window()?;
                let Some(field) = self.mac.app.attr("AXFocusedUIElement") else {
                    return Ok(false);
                };
                if !self.matches_editor(&field) {
                    return Ok(false);
                }
                if !field.value_is(self.rename.source()) {
                    bail!("focus_mismatch")
                }
                self.editor = Some(field);
                Ok(true)
            },
            Duration::from_secs(1),
            "focus_mismatch",
        )
    }

    fn select_all(&mut self) -> Result<()> {
        let field = self.current_editor()?;
        if !field.value_is(self.rename.source()) {
            bail!("focus_mismatch")
        }
        let length = self.rename.old.encode_utf16().count() as isize;
        require_live(self.live)?;
        field.select_full_range(length)?;
        if !field.selected_range_is(length) {
            bail!("nonempty_unselectable")
        }
        Ok(())
    }

    fn type_name(&mut self) -> Result<()> {
        let first = std::cell::Cell::new(true);
        self.drive.rename_keys(
            self.mac,
            &Command::Type(self.name.into()),
            &|| {
                let editor = self.current_editor()?;
                if first.replace(false)
                    && (!editor.value_is(self.rename.source())
                        || !editor
                            .selected_range_is(self.rename.old.encode_utf16().count() as isize))
                {
                    bail!("focus_mismatch")
                }
                require_live(self.live)
            },
            &mut None,
        )
    }

    fn commit_if_new_name(&mut self) -> Result<()> {
        wait_for(
            || Ok(self.current_editor()?.value_is(self.name)),
            Duration::from_millis(300),
            "effect_not_observed",
        )?;
        self.drive.rename_keys(
            self.mac,
            &Command::Key("return".into()),
            &|| {
                if !self.current_editor()?.value_is(self.name) {
                    bail!("effect_not_observed")
                }
                require_live(self.live)
            },
            &mut None,
        )?;
        // The field stays listed as a window for a moment. Let it close, or
        // the next observation takes it for a new window. A dialog that keeps
        // it open is judged there.
        let deadline = Instant::now() + Duration::from_millis(500);
        while Instant::now() < deadline
            && self.mac.app.bounded_list("AXWindows", 32).is_none_or(|windows| {
                windows.iter().any(|w| self.editor.as_ref().is_some_and(|e| e.same(w)))
            })
        {
            std::thread::sleep(Duration::from_millis(15));
        }
        Ok(())
    }

    fn escape(&mut self) -> Result<()> {
        // Geometry can change while editing. Escape is bound to the retained
        // window and process, even when its layout no longer permits typing.
        if locked() {
            bail!("screen_locked")
        }
        self.mac.pinned_target(self.mac.target.window)?;
        let focus = self
            .mac
            .app
            .attr("AXFocusedWindow")
            .context("target_changed")?;
        if !focus.same(&self.rename.window)
            && !self
                .mac
                .attached_sheet(&self.rename.window)?
                .is_some_and(|sheet| focus.same(&sheet))
        {
            bail!("target_changed")
        }
        self.drive.send_cleanup_escape(self.mac, &self.escape)
    }
}
