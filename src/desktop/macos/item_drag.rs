use super::*;

pub(super) struct ItemDrag {
    destination: Owned,
    pub(super) target: Element,
    list: Owned,
    window_rect: [f64; 4],
}

impl Owned {
    // An editable field is never an item, unless it shows a file's name and
    // nobody is editing it.
    pub(super) fn list_item(&self) -> bool {
        self.text("AXRole").is_some_and(|role| {
            item_role(&role)
                && (role != "AXTextField"
                    || (!self.flag("AXFocused")
                        && self.text("AXFilename").is_some_and(|name| !name.trim().is_empty())))
        })
    }

    pub(super) fn describe_item(&self, id: String, loss: &mut ObservationLoss) -> Option<Element> {
        let role = self.text("AXRole")?;
        if !self.list_item() || self.secure() {
            return None;
        }
        let label = ["AXTitle", "AXDescription", "AXLabel", "AXFilename"]
            .into_iter()
            .find_map(|key| self.text(key).filter(|value| !value.trim().is_empty()))
            .or_else(|| match role.as_str() {
                "AXRow" => self.row_label(),
                "AXStaticText" => self.text("AXValue"),
                _ => None,
            })
            .unwrap_or_default();
        Some(Element {
            id,
            role,
            label: loss.label(label),
            rect: self.rect()?,
            enabled: self
                .attr("AXEnabled")
                .is_none_or(|value| value.binary_flag() == Some(true)),
            focused: self.flag("AXFocused"),
            selected: None,
            press: self.pressable(),
            focus: self.writable("AXFocused"),
            set: false,
        })
    }

    fn drop_location_protected(&self) -> bool {
        [
            "AXRole",
            "AXSubrole",
            "AXIdentifier",
            "AXTitle",
            "AXDescription",
            "AXLabel",
        ]
        .into_iter()
        .filter_map(|key| self.text(key))
        .any(|value| super::super::gate::protected_drop_name(&value))
            || self.attr("AXURL").is_some_and(|url| {
                Self::local_file_path(url)
                    .is_none_or(|path| {
                        path == "/Volumes"
                            || path.starts_with("/Volumes/")
                            || path == "/Network"
                            || path.starts_with("/Network/")
                            || path.contains("/Library/CloudStorage/")
                            || path.contains("/Library/Mobile Documents/")
                            || path
                                .split('/')
                                .any(|part| matches!(part, ".Trash" | ".Trashes"))
                    })
            })
    }

    pub(super) fn local_file_path(url: Owned) -> Option<String> {
        let string = if unsafe { CFGetTypeID(url.0) == CFURLGetTypeID() } {
            let string = unsafe { CFURLGetString(url.0) };
            (!string.is_null())
                .then(|| unsafe { CFRetain(string) })
                .and_then(Owned::new)
                .and_then(|value| value.as_text())
        } else {
            url.as_text()
        }?;
        document_path(string.trim_end_matches('/'))
    }

    pub(super) fn item_list(&self, window: &Owned, pid: i32) -> Option<Owned> {
        self.item_lists(window, pid)?.into_iter().next()
    }

    // Every list around the item, innermost first. Finder's icon view nests a
    // section list in the collection list that owns the focus and selection.
    pub(super) fn item_lists(&self, window: &Owned, pid: i32) -> Option<Vec<Owned>> {
        let mut lists = vec![];
        let mut node = Owned::new(unsafe { CFRetain(self.0) })?;
        for _ in 0..20 {
            if node.same(window) {
                return (!node.drop_location_protected() && !lists.is_empty()).then_some(lists);
            }
            if !node.belongs(pid) || node.drop_location_protected() {
                return None;
            }
            let role = node.text("AXRole")?;
            if matches!(
                role.as_str(),
                "AXList" | "AXTable" | "AXOutline" | "AXGrid" | "AXCollection"
            ) {
                lists.push(Owned::new(unsafe { CFRetain(node.0) })?);
            }
            node = node.attr("AXParent")?;
        }
        None
    }

    pub(super) fn current_item(&self, expected: &Element) -> bool {
        let mut loss = ObservationLoss::default();
        self.describe_for_read(
            expected.id.clone(),
            None,
            None,
            false,
            false,
            &mut loss,
            None,
        )
        .or_else(|| self.describe_item(expected.id.clone(), &mut loss))
        .is_some_and(|item| {
            self.list_item()
                && !loss.labels_clipped
                && item.enabled
                && item.role == expected.role
                && item.label == expected.label
                && item.rect == expected.rect
        })
    }
}

impl Mac {
    pub(super) fn prepare_item_drag(
        &self,
        cmd: &Command,
        view: &View,
    ) -> Result<Option<(Owned, Element, ItemDrag)>> {
        let Command::Drag(start, end) = *cmd else {
            return Ok(None);
        };
        let drive = self.drive.as_ref().context("drive_disabled")?;
        let source = drive.check_point(self, start.map(f64::from), None)?;
        let listed = |handle: &Owned| {
            self.elements
                .iter()
                .position(|element| element.same(handle))
                .and_then(|index| view.ax.get(index))
                .filter(|_| handle.list_item())
        };
        let Some(target) = listed(&source) else {
            return Ok(None);
        };
        let window = self.window()?;
        let list = source.item_list(&window, self.target.pid);
        // A canvas image may also appear in the AX tree as an item. Keep the
        // existing surface rules unless it belongs to an actual list.
        let Some(list) = list else {
            if target.canvas() || target.focused_image() {
                return Ok(None);
            }
            bail!("confirmation_required")
        };
        let destination = drive
            .check_point(self, end.map(f64::from), None)
            .map_err(|_| err!("confirmation_required"))?;
        if source.same(&destination) {
            return Ok(None);
        }
        let dest = listed(&destination).context("confirmation_required")?;
        if !dest.enabled
            || !destination
                .item_list(&window, self.target.pid)
                .is_some_and(|other| other.same(&list))
        {
            bail!("confirmation_required")
        }
        let drag = ItemDrag {
            destination,
            target: dest.clone(),
            list,
            window_rect: view.window,
        };
        drag.recheck(self, &source, target, start)?;
        drag.recheck(self, &drag.destination, dest, end)?;
        Ok(Some((source, target.clone(), drag)))
    }
}

impl ItemDrag {
    pub(super) fn recheck(
        &self,
        mac: &Mac,
        handle: &Owned,
        expected: &Element,
        point: Point,
    ) -> Result<()> {
        let changed = || TargetChanged("item_drag_endpoint");
        let window = mac.window().map_err(|_| changed())?;
        if locked()
            || mac.sheet(&window)
            || window.modal_role().is_some()
            || window.rect() != Some(self.window_rect)
            || !contains(self.window_rect, point)
            || !contains(expected.rect, point)
            || !handle.current_item(expected)
            || !handle
                .item_list(&window, mac.target.pid)
                .is_some_and(|list| list.same(&self.list))
        {
            return Err(Box::new(changed()));
        }
        // Hit-test last, immediately before the event.
        mac.drive
            .as_ref()
            .context("drive_disabled")?
            .check_point(mac, point.map(f64::from), Some(handle))
            .map_err(|_| changed())?;
        Ok(())
    }

    pub(super) fn recheck_destination(&self, mac: &Mac, point: Point) -> Result<()> {
        self.recheck(mac, &self.destination, &self.target, point)
    }
}

#[test]
fn edges_item_url_requires_local_file() {
    for (url, expected) in [
        ("file://fileserver/share/doc.txt", None),
        ("https://example.com/doc.txt", None),
        ("file://localhost/tmp/a%20b/", Some("/tmp/a b")),
        ("file:///tmp/doc.txt", Some("/tmp/doc.txt")),
    ] {
        let text = Owned::string(url);
        let value = Owned::new(unsafe { CFURLCreateWithString(ptr::null(), text.0, ptr::null()) }).unwrap();
        assert_eq!(Owned::local_file_path(value).as_deref(), expected);
        assert_eq!(Owned::local_file_path(text).as_deref(), expected);
    }
}
