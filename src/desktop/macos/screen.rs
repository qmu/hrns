//! Collect context only for the retained target. Do not read editable values
//! or flatten unrelated windows, groups or nested dialogs into this scope.
use super::*;
use crate::desktop::gate::Screen;

impl Owned {
    fn modal_role(&self) -> Option<String> {
        [self.text("AXRole"), self.text("AXSubrole")]
            .into_iter()
            .flatten()
            .find(|r| {
                matches!(
                    r.as_str(),
                    "AXAlert" | "AXSheet" | "AXDialog" | "AXSystemDialog"
                )
            })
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
