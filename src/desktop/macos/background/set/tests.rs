use super::*;
use crate::desktop::gate::Screen;

#[derive(Default)]
struct Field {
    memo: bool,
    value: String,
    direct: bool,
    delayed: Option<&'static str>,
    reads: std::cell::Cell<usize>,
    focused: bool,
    app_focus: Option<bool>,
    web_area: bool,
    other: bool,
    lost_after: Option<usize>,
    moved_after: Option<usize>,
    dropped: Option<usize>,
    unselectable: bool,
    activate_on: Option<&'static str>,
    no_focus: bool,
    changed_on_select: bool,
    readonly: Option<&'static str>,
    stop_after_range: Option<&'static str>,
    selection: Option<isize>,
    sent: Vec<String>,
    actions: Vec<&'static str>,
}

fn same_target_identity(expected: &Element, current: Option<&Element>, owned: bool) -> bool {
    target_difference(expected, current, owned).is_none()
}

fn target() -> Element {
    Element {
        id: "#1".into(),
        role: "AXTextField".into(),
        label: "Message".into(),
        rect: [0., 0., 25., 20.],
        enabled: true,
        focused: false,
        selected: None,
        press: false,
        focus: true,
        set: true,
    }
}

impl SetBackend for Field {
    fn recheck(&self) -> Result<()> {
        if let Some(reason) = self.stop_after_range
            && self.selection.is_some()
        {
            bail!("{reason}")
        }
        let mut expected = target();
        if self.memo {
            expected.id = "#6".into();
            expected.role = "AXTextArea".into();
            expected.label.clear();
            expected.enabled = enabled(Err(-25205), &expected.role, false, true, expected.set);
        }
        let mut current = expected.clone();
        current.focused = self.focused;
        if self.moved_after == Some(self.sent.len()) {
            current.rect[0] += 3.;
        }
        if !same_target_identity(&expected, Some(&current), true) {
            bail!("target_changed")
        }
        Ok(())
    }
    fn background(&self) -> bool {
        !self
            .activate_on
            .is_some_and(|action| self.actions.contains(&action))
    }
    fn writable(&self, attr: &str) -> bool {
        self.readonly != Some(attr)
    }
    fn value(&self) -> Result<Owned> {
        if self.actions.contains(&"value") {
            self.reads.set(self.reads.get() + 1);
            if let Some(value) = self.delayed
                && self.reads.get() == 3
            {
                return Ok(Owned::string(value));
            }
        }
        Ok(Owned::string(&self.value))
    }
    fn set_ax_value(&mut self, value: &Owned) -> Result<()> {
        self.actions.push("value");
        self.focused = true;
        if self.direct {
            self.value = value.as_text().unwrap();
        }
        Ok(())
    }
    fn focus(&mut self) -> Result<()> {
        self.actions.push("focus");
        self.focused = true;
        Ok(())
    }
    fn focused(&self) -> bool {
        self.focused
    }
    fn app_focus(&self) -> Result<FocusBinding> {
        if self.web_area && web_focus_proxy("AXWebArea", true, || true) {
            return Ok(FocusBinding::WebAreaScan);
        }
        match self.app_focus {
            Some(true) => Ok(FocusBinding::Direct),
            Some(false) => bail!("focus_mismatch"),
            None => Ok(FocusBinding::WindowScan),
        }
    }
    fn other_focused_input(&self) -> Result<bool> {
        Ok(self.other)
    }
    fn select_all(&mut self, length: isize) -> Result<()> {
        self.actions.push("select");
        assert_eq!(length as usize, self.value.encode_utf16().count());
        self.focused = !self.no_focus;
        if self.changed_on_select {
            self.value.push('!');
        }

        if !self.unselectable {
            self.selection = Some(length);
        }
        Ok(())
    }
    fn selected_all(&self, length: isize) -> bool {
        self.selection == Some(length)
    }
    fn post(&mut self, chunk: &[u16]) -> Result<()> {
        self.actions.push("post");
        assert!((1..=16).contains(&chunk.len()));
        let text = String::from_utf16(chunk).unwrap();
        self.sent.push(text.clone());
        if self.dropped != Some(self.sent.len()) {
            if self.selection.take().is_some() {
                self.value.clear();
            }
            self.value.push_str(&text);
        }
        if self.lost_after == Some(self.sent.len()) {
            self.focused = false;
        }
        Ok(())
    }
}

#[test]
fn l3_nstextview_set_pins_native_metadata_and_lands_without_typing() {
    // A native text view advertises AXDescription, but no DOM identifier,
    // placeholder or title. A failed probe alone is not proof of absence.
    let metadata = |key: &str| match key {
        "AXSubrole" | "AXDescription" => Some(String::new()),
        _ => None,
    };
    let read = || FieldId::read(metadata, |key| Some(key == "AXDescription"));
    let original = read().expect("native AXTextArea has no web metadata");
    let mut b = Field {
        memo: true,
        direct: true,
        value: "Status: Pending".into(),
        ..Default::default()
    };
    replace(&mut b, "Draft").unwrap();
    assert!(b.focused && b.sent.is_empty());
    assert_eq!(b.actions, ["value"]);
    assert_eq!(b.value, "Draft");
    assert!(read().as_ref() == Ok(&original));
    assert!(FieldId::read(metadata, |_| None).is_err());
    for attr in ["AXTitle", "AXPlaceholderValue", "AXDOMIdentifier"] {
        assert!(FieldId::read(metadata, |key| Some(key == attr)).is_err());
    }
    assert!(FieldId::read(|_| Some("other".into()), |_| None).as_ref() != Ok(&original));
}

#[test]
fn set_does_not_fail_target_changed_when_only_ax_focused_flips() {
    let mut b = Field {
        direct: true,
        ..Default::default()
    };
    replace(&mut b, "Draft").unwrap();
    assert!(b.focused);
    b.recheck().unwrap();
    assert_eq!(b.actions, ["value"]);
    assert_eq!(b.value, "Draft");
}

#[test]
fn l5_webkit_delayed_multiline_value_never_types_or_repeats_the_write() {
    let text = "first\nsecond";
    for delayed in [Some(text), Some("first"), None] {
        let mut b = Field {
            web_area: true,
            delayed,
            ..Default::default()
        };
        let result = replace(&mut b, text);
        assert_eq!(result.is_ok(), delayed == Some(text));
        assert_eq!(b.actions, ["value"]);
        assert!(b.sent.is_empty());
    }
}

#[test]
fn l5_webkit_printable_reply_checks_the_canary_before_the_remaining_chunks() {
    let reply = "0123456789abcdef".repeat(4) + "z";
    for dropped in [None, Some(1), Some(4)] {
        let mut b = Field {
            web_area: true,
            dropped,
            ..Default::default()
        };
        let result = replace(&mut b, &reply);
        assert_eq!(result.is_ok(), dropped.is_none());
        assert_eq!(b.actions[..2], ["value", "focus"]);
        assert_eq!(b.sent[0], "0");
        assert_eq!(b.sent.len(), if dropped == Some(1) { 1 } else { 5 });
    }
}

#[test]
fn set_webkit_empty_after_ax_value_falls_back_to_focused_pid_typing() {
    let mut b = Field {
        app_focus: Some(true),
        ..Default::default()
    };
    replace(&mut b, "Draft").unwrap();
    assert_eq!(b.actions, ["value", "focus", "post", "post"]);
    assert_eq!(b.sent, ["D", "raft"]);
    assert_eq!(b.value, "Draft");
}

#[test]
fn set_aborts_before_any_key_when_app_focused_element_is_url_bar() {
    for (app_focus, other) in [(Some(false), false), (None, true)] {
        let mut b = Field {
            app_focus,
            other,
            ..Default::default()
        };
        assert_eq!(
            replace(&mut b, "Draft").unwrap_err().to_string(),
            "focus_mismatch"
        );
        assert!(b.sent.is_empty());
    }
}

#[test]
fn set_canary_stops_after_first_char_if_target_value_unchanged() {
    let mut b = Field {
        dropped: Some(1),
        ..Default::default()
    };
    assert_eq!(
        replace(&mut b, "Draft").unwrap_err().to_string(),
        "key_delivery_unverified"
    );
    assert_eq!(b.sent, ["D"]);
}

#[test]
fn set_aborts_mid_stream_if_focus_leaves_target() {
    for moved in [false, true] {
        let mut b = Field::default();
        if moved {
            b.moved_after = Some(2)
        } else {
            b.lost_after = Some(2)
        }
        let err = replace(&mut b, "01234567890123456789").unwrap_err();
        assert_eq!(
            err.to_string(),
            if moved {
                "target_changed"
            } else {
                "focus_mismatch"
            }
        );
        assert_eq!(b.sent, ["0", "1234567890123456"]);
    }
}

#[test]
fn set_rejects_newline_tab_and_control_chars_and_triggers_layer2_submit_guard() {
    let screen = Screen::default();
    for c in ['\n', '\r', '\u{85}', '\u{2028}', '\u{2029}'] {
        let cmd = Command::Set(1, format!("hi{c}"));
        assert!(screen.submit_key(&target(), &cmd));
        assert_eq!(
            screen.guard("App", &target(), &cmd),
            Some(("structure", "composer_submit"))
        );
    }
    for c in [
        '\r', '\n', '\t', '\u{1b}', '\u{8}', '\u{7f}', '\0', '\u{1f}', '\u{85}', '\u{9f}',
        '\u{2028}', '\u{2029}',
    ] {
        let mut b = Field::default();
        assert!(replace(&mut b, &format!("hello{c}")).is_err());
        assert!(b.sent.is_empty());
        assert!(!b.actions.contains(&"focus"));
    }
}

#[test]
fn unicode_chunker_preserves_surrogate_pairs_and_clears_modifier_flags() {
    let text = "👩‍💻日本語123456789012😀e\u{301}終";
    let mut b = Field::default();
    replace(&mut b, text).unwrap();
    assert_eq!(b.sent, ["👩‍💻", "日本語123456789012", "😀e\u{301}終"]);
    assert_eq!(b.value, text);
    let mut b = Field::default();
    assert!(replace(&mut b, &format!("okZ{}", "\u{301}".repeat(16))).is_err());
    assert!(b.sent.is_empty());
}

#[test]
fn set_requires_verified_selection_and_final_value() {
    for unselectable in [true, false] {
        let mut b = Field {
            value: "旧😀".into(),
            unselectable,
            ..Default::default()
        };
        let result = replace(&mut b, "Draft");
        if unselectable {
            assert_eq!(result.unwrap_err().to_string(), "nonempty_unselectable");
            assert!(b.sent.is_empty());
        } else {
            result.unwrap();
            assert_eq!(b.actions, ["value", "focus", "select", "post", "post"]);
            assert_eq!(b.value, "Draft");
        }
    }
    let mut b = Field {
        dropped: Some(2),
        ..Default::default()
    };
    assert!(replace(&mut b, "Draft").is_err());
    assert_eq!(b.sent, ["D", "raft"]);
}

#[test]
fn set_does_not_treat_an_existing_canary_as_delivery() {
    let mut b = Field {
        value: "D".into(),
        ..Default::default()
    };
    assert_eq!(
        replace(&mut b, "Draft").unwrap_err().to_string(),
        "key_delivery_unverified"
    );
    assert!(b.sent.is_empty());
}

#[test]
fn set_identity_requires_the_same_enabled_field() {
    let mut current = target();
    current.focused = true;
    current.selected = Some(true);
    current.rect[0] += 0.25;
    assert!(same_target_identity(&target(), Some(&current), true));
    assert!(!same_target_identity(&target(), Some(&current), false));
    for changed in [
        Element {
            enabled: false,
            ..target()
        },
        Element {
            set: false,
            ..target()
        },
        Element {
            role: "AXTextArea".into(),
            ..target()
        },
        Element {
            label: "Address".into(),
            ..target()
        },
    ] {
        assert!(!same_target_identity(&target(), Some(&changed), true));
    }
}

#[test]
fn l3fix9_inactive_app_focus_requires_window_scan_and_canary() {
    for code in [-25204, -25205, -25212, -25208] {
        assert!(scan_on_focus_error(code, true));
        assert!(!scan_on_focus_error(code, false));
    }
    assert!(!scan_on_focus_error(-25202, true));
    assert!(!web_focus_proxy("AXTextField", true, || true));
    assert!(!web_focus_proxy("AXWebArea", true, || false));
    assert!(!web_focus_proxy("AXWebArea", false, || true));
    let mut b = Field {
        web_area: true,
        ..Default::default()
    };
    replace(&mut b, "Draft").unwrap();
    assert_eq!(b.sent, ["D", "raft"]);
    let mut b = Field {
        web_area: true,
        other: true,
        ..Default::default()
    };
    assert_eq!(
        replace(&mut b, "Draft").unwrap_err().to_string(),
        "focus_mismatch"
    );
    assert!(b.sent.is_empty());
    let mut b = Field {
        web_area: true,
        dropped: Some(1),
        ..Default::default()
    };
    assert_eq!(
        replace(&mut b, "Draft").unwrap_err().to_string(),
        "key_delivery_unverified"
    );
    assert_eq!(b.sent, ["D"]);
}

#[test]
fn l3fix9_unlabelled_nstextview_in_native_scroll_area() {
    // The document body has no AXEnabled, no DOM identity and a nil
    // description. Missing optional flags on the scroll view are not edits.
    let mut memo = target();
    memo.id = "#6".into();
    memo.role = "AXTextArea".into();
    memo.label.clear();
    memo.enabled = enabled(Err(-25205), &memo.role, false, true, memo.set);
    let mut after = memo.clone();
    after.focused = true;
    let read = || {
        FieldId::read(
            |key| match key {
                "AXDescription" | "AXSubrole" => Some(String::new()),
                _ => None,
            },
            |key| Some(key == "AXDescription"),
        )
        .unwrap()
    };
    let id = read();
    assert_eq!(id.difference(&read()), None);
    assert_eq!(target_difference(&memo, Some(&after), true), None);
    after.rect[3] += 3.;
    assert_eq!(target_difference(&memo, Some(&after), true), Some("frame"));
    for (field, key) in [
        ("label", "AXTitle"),
        ("subrole", "AXSubrole"),
        ("dom_id", "AXDOMIdentifier"),
    ] {
        let changed = FieldId::read(
            |k| {
                Some(if k == key {
                    "other".into()
                } else {
                    String::new()
                })
            },
            |_| None,
        )
        .unwrap();
        assert_eq!(id.difference(&changed), Some(field));
    }
}

#[test]
fn l3fix10_nstextview_description_is_not_set_identity() {
    let read = |description: Option<&str>| {
        FieldId::read(
            |key| match key {
                "AXDescription" => description.map(String::from),
                "AXSubrole" => Some(String::new()),
                _ => None,
            },
            |key| Some(key == "AXDescription"),
        )
    };
    let before = read(Some("Status: Pending")).unwrap();
    for description in [None, Some(""), Some("Status: Approved")] {
        let after = read(description).expect("advertised description can become unreadable");
        assert_eq!(before.difference(&after), None);
    }
}

fn safari(b: &mut Field, text: &str) -> Result<()> {
    replace_web_field(b, text, &mut WebSet::default())
}

#[test]
fn safari_selects_even_empty_then_writes_once_without_focus_or_keys() {
    for old in ["", "旧😀e\u{301}", "Draft"] {
        let mut b = Field {
            value: old.into(),
            web_area: true,
            direct: true,
            ..Default::default()
        };
        let mut web = WebSet::default();
        replace_web_field(&mut b, "Draft", &mut web).unwrap();
        let readback = if old == "Draft" {
            "already_matched"
        } else {
            "match"
        };
        assert_eq!(
            json!(web),
            json!({
                "method":"selected_range_then_value", "range_writable":true, "value_writable":true,
                "range_sent":true, "range_verified":true, "field_focused":true, "focus_binding":"web_area_scan",
                "background_before":true, "background_after_range":true, "value_sent":true,
                "background_after_value":true, "readback":readback, "failed_phase":null, "prior_edits":null
            })
        );
        assert_eq!(b.actions, ["select", "value"]);
        assert_eq!(b.selection, Some(old.encode_utf16().count() as isize));
        assert_eq!(b.value, "Draft");
        assert!(b.sent.is_empty());
    }
}

#[test]
fn safari_stops_on_activation_or_unverified_selection_before_value() {
    for (mut b, reason) in [
        (
            Field {
                activate_on: Some("select"),
                ..Default::default()
            },
            UNSUPPORTED,
        ),
        (
            Field {
                no_focus: true,
                ..Default::default()
            },
            "focus_mismatch",
        ),
        (
            Field {
                app_focus: Some(false),
                ..Default::default()
            },
            "focus_mismatch",
        ),
        (
            Field {
                web_area: true,
                other: true,
                ..Default::default()
            },
            "focus_mismatch",
        ),
        (
            Field {
                unselectable: true,
                ..Default::default()
            },
            "nonempty_unselectable",
        ),
        (
            Field {
                changed_on_select: true,
                ..Default::default()
            },
            "target_changed",
        ),
    ] {
        b.direct = true;
        assert_eq!(safari(&mut b, "Draft").unwrap_err().to_string(), reason);
        assert_eq!(b.actions, ["select"]);
    }
}

#[test]
fn safari_preflights_both_attributes_before_any_input() {
    for key in ["AXValue", "AXSelectedTextRange"] {
        let mut b = Field {
            readonly: Some(key),
            direct: true,
            ..Default::default()
        };
        assert_eq!(
            safari(&mut b, "Draft").unwrap_err().to_string(),
            UNSUPPORTED
        );
        assert!(b.actions.is_empty());
    }
}

#[test]
fn safari_bounded_readback_never_repeats_or_falls_back() {
    let text = "新😀e\u{301}";
    for (delayed, reads) in [(Some(text), 3), (Some("other"), 3), (None, 4)] {
        let mut b = Field {
            delayed,
            app_focus: Some(true),
            ..Default::default()
        };
        let mut web = WebSet::default();
        let result = replace_web_field(&mut b, text, &mut web);
        assert_eq!(web.focus_binding, Some("direct"));
        if delayed == Some(text) {
            result.unwrap();
            assert_eq!(web.readback, Some("match"));
        } else {
            assert_eq!(web.failed_phase, Some("value_readback"));
            assert_eq!(
                web.readback,
                Some(if delayed.is_some() {
                    "mismatch"
                } else {
                    "unchanged"
                })
            );
            assert_eq!(result.unwrap_err().to_string(), "effect_not_observed");
        }
        assert_eq!(b.actions, ["select", "value"]);
        assert!(b.sent.is_empty());
        assert_eq!(b.reads.get(), reads);
    }
}

#[test]
fn safari_activation_receipt_records_only_the_stages_observed() {
    for action in ["select", "value"] {
        let mut b = Field {
            activate_on: Some(action),
            direct: true,
            ..Default::default()
        };
        let mut web = WebSet::default();
        let err = replace_web_field(&mut b, "first\nsecond", &mut web).unwrap_err();
        assert_eq!(err.to_string(), UNSUPPORTED);
        assert_eq!(web.range_sent, Some(true));
        if action == "select" {
            assert_eq!(web.failed_phase, Some("background_after_range"));
            assert_eq!(web.background_after_range, Some(false));
            assert!(web.value_sent.is_none() && web.background_after_value.is_none());
            assert_eq!(b.actions, ["select"]);
        } else {
            assert_eq!(web.failed_phase, Some("background_after_value"));
            assert_eq!(web.background_after_value, Some(false));
            assert_eq!(web.value_sent, Some(true));
            assert_eq!(b.actions, ["select", "value"]);
        }
        assert!(web.readback.is_none());
    }
}

#[test]
fn safari_rechecks_liveness_and_identity_after_range() {
    for reason in ["cancelled", "timeout", "screen_locked", "target_changed"] {
        let mut b = Field {
            stop_after_range: Some(reason),
            ..Default::default()
        };
        assert_eq!(safari(&mut b, "Draft").unwrap_err().to_string(), reason);
        assert_eq!(b.actions, ["select"]);
    }
}
