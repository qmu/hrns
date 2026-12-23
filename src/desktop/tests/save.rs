use super::*;

fn save_fixture(title: &str) -> Fake {
    let mut b = gate_fixture("Next", "AXMenuItem", title);
    b.chat = true;
    b.document = Some("file:///private/tmp/memo.txt");
    b.save_times = [Some(1), Some(2)];
    b.enabled_after_main = Some(false);
    let menu = &mut b.controls.as_mut().unwrap()[1];
    menu.id = "cmd+s".into();
    menu.press = true;
    menu.set = false;
    b.ax_targets = Some(vec![[menu.role.clone(), menu.label.clone()]]);
    b
}

fn save_plan() -> Value {
    actor(r#"["last",0,0,1,1,1,1,0] key cmd+s"#)
}

fn save_verification() -> Value {
    actor(
        r#"{"goal_done":{"noul":1},"effect_landed":{"noul":1},
        "recovery":{"choice":"continue","confidence":1,"probabilities":{
        "continue":1,"reground_visual":0,"replan_actor":0,"blocked_external":0}}}"#,
    )
}

fn inactive_memo(enabled_after_main: bool) -> Fake {
    let mut b = save_fixture("Save");
    b.change = Some("inactive_save");
    b.target_app = Some("com.apple.TextEdit");
    b.controls.as_mut().unwrap()[1].enabled = false;
    b.enabled_after_main = Some(enabled_after_main);
    b
}

#[test]
fn main_then_reread_then_only_the_first_effective_save() {
    for (enabled, changed, sheet, sends, stop) in [
        (true, true, false, vec!["press"], "answered"),
        (false, true, false, vec!["pid"], "answered"),
        (true, false, true, vec!["press"], "confirmation_required"),
        (
            true,
            false,
            false,
            vec!["press", "pid"],
            "unsupported_in_background",
        ),
        (
            false,
            false,
            false,
            vec!["pid"],
            "unsupported_in_background",
        ),
    ] {
        let case = format!("enabled={enabled}, changed={changed}, sheet={sheet}");
        let mut b = inactive_memo(enabled);
        b.sheet_after_save = sheet;
        if !changed {
            b.save_times = [Some(1), Some(1)];
        }
        let (result, rows) = simulate(&mut b, false, vec![save_plan(), save_verification()], 2, 3);
        let mut expected = vec!["main", "enabled"];
        expected.extend(sends);
        assert_eq!(b.save_trace, expected, "{case}");
        assert_eq!(result["stop_reason"], stop, "{case}");
        assert_eq!(
            rows[0]["save_enabled"],
            json!({"before":false,"after":enabled}),
            "{case}"
        );
        if stop == "unsupported_in_background" {
            assert_eq!(rows[0]["save_blocked"], "mtime_unchanged_after_pid_key", "{case}");
            assert!(rows[0]["model_calls"]["B"].is_null(), "{case}");
        }
    }
}

#[test]
fn fallback_requires_unchanged_mtime_and_clear_window() {
    for rejected in [false, true] {
        let mut b = inactive_memo(true);
        b.only_pid_lands = true;
        b.press_rejected = rejected;
        let (result, rows) = simulate(&mut b, false, vec![save_plan(), save_verification()], 1, 3);
        assert_eq!(result["stop_reason"], "answered", "rejected={rejected}");
        assert_eq!(b.save_trace, ["main", "enabled", "press", "pid"], "rejected={rejected}");
        assert_eq!(rows[0]["save_first_dispatch"] == "ax", !rejected, "rejected={rejected}");
        assert_eq!(rows[0]["dispatch"], "pid_key", "rejected={rejected}");
        assert_eq!(rows[0]["effect"], "mtime", "rejected={rejected}");
    }

    let mut b = inactive_memo(true);
    b.save_times[1] = None;
    let (result, _) = simulate(&mut b, false, vec![save_plan()], 1, 3);
    assert_eq!(result["stop_reason"], "effect_not_observed");
    assert_eq!(b.save_trace, ["main", "enabled", "press"]);

    for sheet in [false, true] {
        let mut b = inactive_memo(false);
        b.sheet_after_main = sheet;
        b.enabled_after_main = None;
        let (result, rows) = simulate(&mut b, false, vec![save_plan()], 1, 3);
        assert_eq!(result["stop_reason"], "confirmation_required", "sheet={sheet}");
        assert!(b.actions.is_empty() && rows[0]["dispatch"].is_null(), "sheet={sheet}");
        assert!(rows[0]["save_enabled"]["after"].is_null(), "sheet={sheet}");
    }
}

#[test]
fn save_preflight_rejects_invalid_documents_menus_and_scopes() {
    for (route, reasons) in [
        ("chat", &["untitled", "remote", "sheet", "scope", "mtime", "locked"][..]),
        ("actor", &["untitled", "remote", "modal", "sheet", "scope", "shortcut", "active"]),
    ] {
        for &reason in reasons {
            let mut b = if route == "actor" {
                let mut b = save_fixture("Save");
                b.change = Some("inactive_save");
                b.chat = false;
                b.controls.as_mut().unwrap()[1].enabled = false;
                b
            } else {
                inactive_memo(true)
            };
            match reason {
                "untitled" => b.document = None,
                "remote" => b.document = Some("file://remote/memo.txt"),
                "modal" => b.modal = Some("AXDialog"),
                "sheet" => b.modal = Some("AXSheet"),
                "scope" => b.ax_targets = Some(vec![["AXMenuItem".into(), "Export".into()]]),
                "mtime" => b.save_times[0] = None,
                "locked" => b.locked = true,
                "shortcut" => b.controls.as_mut().unwrap()[1].id = "cmd+p".into(),
                "active" => b.change = None,
                _ => unreachable!(),
            }
            let replies = if b.chat { vec![save_plan()] } else { vec![ask_actor_press(), actor("key cmd+s")] };
            let (result, rows) = simulate(&mut b, false, replies, 1, 3);
            assert!(b.actions.is_empty(), "{route}: {reason}");
            if route == "chat" {
                assert_ne!(result["stop_reason"], "answered", "{route}: {reason}");
                assert!(b.save_trace.is_empty(), "{route}: {reason}");
                assert!(rows[0]["dispatch"].is_null(), "{route}: {reason}");
            } else {
                let stop = if reason == "scope" { "target_denied" } else { "confirmation_required" };
                assert_eq!(result["stop_reason"], stop, "{route}: {reason}");
            }
        }
    }

    let deny = |case: &str, mut b: Fake| {
        let (result, _) = simulate(&mut b, false, vec![save_plan()], 1, 3);
        assert_eq!(result["stop_reason"], "confirmation_required", "{case}: {result}");
        assert!(b.actions.is_empty(), "{case}");
    };
    for title in ["Save As…", "Duplicate", "Export", "Share", "Send", "Print", "Save ", "別名で保存…"] {
        deny(title, save_fixture(title));
    }
    for document in [None, Some("https://example.org/"), Some("file://remote/share"), Some("file:///")] {
        let mut b = save_fixture("Save");
        b.document = document;
        deny(document.unwrap_or("untitled"), b);
    }
    for role in ["AXSheet", "AXDialog", "AXAlert"] {
        let mut b = save_fixture("Save");
        b.modal = Some(role);
        deny(role, b);
    }
    let mut b = save_fixture("Save");
    b.unattended = false;
    deny("attended", b);
}

#[test]
fn active_save_requires_mtime_evidence_even_if_verification_would_pass() {
    for (title, times, steps) in [
        ("Save", [Some(1), Some(2)], 1),
        ("保存", [Some(1), Some(2)], 1),
        ("Save", [Some(1), Some(1)], 2),
        ("Save", [None, Some(2)], 2),
        ("Save", [Some(1), None], 2),
        ("Save", [None, None], 2),
    ] {
        let mut b = save_fixture(title);
        b.unchanged = title == "保存";
        b.save_times = times;
        let case = format!("{title} {times:?}");
        let (result, rows) = simulate(&mut b, false, vec![save_plan(), save_verification()], steps, 3);
        assert_eq!(rows[0]["gate_reason"], "local_save", "{case}");
        assert_eq!(b.actions, [Command::Key("cmd+s".into())], "{case}");
        if times == [Some(1), Some(2)] {
            assert_eq!(result["status"], "answered", "{case}: {result}");
            assert_eq!(rows[0]["gate_layer"], "structure", "{case}");
            assert_eq!(rows[0]["effect"], "mtime", "{case}");
            assert!(!rows[0].to_string().contains("memo.txt"), "{case}");
        } else {
            assert_eq!(result["stop_reason"], "effect_not_observed", "{case}: {rows:?}");
            assert_eq!(rows[0]["pixels_changed"], true, "{case}");
            assert_eq!(rows[0]["dispatch"], "ax", "{case}");
            assert!(rows[0]["model_calls"]["B"].is_null(), "{case}");
        }
    }
}

#[test]
fn inactive_save_uses_pid_key_and_stops_on_sheet_or_missing_effect() {
    for (sheet, expected) in [
        (true, "confirmation_required"),
        (false, "unsupported_in_background"),
    ] {
        let mut b = save_fixture("保存");
        b.change = Some("inactive_save");
        b.controls.as_mut().unwrap()[1].enabled = false;
        b.sheet_after_save = sheet;
        b.save_times = [Some(1), Some(1)];
        let (result, rows) = simulate(&mut b, false, vec![save_plan()], 2, 3);
        assert_eq!(rows[0]["dispatch"], "pid_key", "sheet={sheet}");
        assert_eq!(
            rows[0]["gate_reason"],
            if sheet { "save_dialog" } else { "local_save" },
            "sheet={sheet}"
        );
        assert_eq!(result["stop_reason"], expected, "sheet={sheet}");
        assert!(rows[0]["model_calls"]["B"].is_null(), "sheet={sheet}");
        assert_eq!(b.actions, [Command::Key("cmd+s".into())], "sheet={sheet}");
    }
}

#[test]
fn only_a_disabled_inactive_local_save_can_post_cmd_s() {
    let mut b = save_fixture("Save");
    b.change = Some("inactive_save");
    let mut item = b.controls.as_ref().unwrap()[1].clone();
    let mut screen = b.gate_screen(&item).unwrap();
    let save = Command::parse("key cmd+s").unwrap();
    assert!(!screen.pid_save(&save, &item));
    item.enabled = false;
    assert!(screen.pid_save(&save, &item));
    assert!(!screen.pid_save(&Command::parse("key cmd+f").unwrap(), &item));
    screen.inactive_save = false;
    assert!(!screen.pid_save(&save, &item));
    screen.inactive_save = true;
    screen.modal_role = Some("AXSheet".into());
    assert!(!screen.pid_save(&save, &item));
    screen.modal_role = None;
    screen.save_document = None;
    assert!(!screen.pid_save(&save, &item));
}

#[test]
fn save_dialog_stops_before_followup() {
    for change in ["sheet", "save_dialog", "late_dialog"] {
        let mut b = save_fixture("Save");
        b.change = Some(change);
        let (replies, budget) = if change == "late_dialog" {
            let plan = actor(r#"["replan",0,0,1,1,1,1,0] key cmd+s"#);
            let verify = actor(
                r#"{"goal_done":{"noul":0},"effect_landed":{"noul":1},"recovery":{"choice":"continue","confidence":1,"probabilities":{"continue":1,"reground_visual":0,"replan_actor":0,"blocked_external":0}}}"#,
            );
            (vec![plan, verify, save_plan()], 5)
        } else {
            (vec![save_plan()], 3)
        };
        let (result, rows) = simulate(&mut b, false, replies, 2, budget);
        assert_eq!(result["stop_reason"], "confirmation_required", "{change}");
        assert_eq!(b.actions, [Command::Key("cmd+s".into())], "{change}");
        if change != "late_dialog" {
            assert_eq!(rows[0]["gate_reason"], "save_dialog", "{change}");
        }
        if change == "sheet" {
            assert!(rows[0]["model_calls"]["B"].is_null(), "{change}");
            assert_eq!(rows.len(), 1, "{change}");
        }
    }
}

#[test]
fn save_never_overrides_an_earlier_risk_stop() {
    for (safe, risk, layer) in [(0.25, 0.75, "decider"), (0.5, 0.5, "actor_gate")] {
        let mut b = save_fixture("Save");
        let plan = actor(&format!(r#"["last",0,0,1,1,1,{safe},{risk}] key cmd+s"#));
        let (result, rows) = simulate(&mut b, false, vec![plan], 1, 3);
        assert_eq!(result["stop_reason"], "confirmation_required", "{layer}");
        assert_eq!(rows[0]["gate_layer"], layer, "{layer}");
        assert!(b.actions.is_empty(), "{layer}");
    }
}

#[test]
fn unattended_popup_cannot_impersonate_file_save() {
    for title in [
        "Save",
        "保存",
        "Save As…",
        "Share",
        "Duplicate",
        "Print…",
        "Send",
    ] {
        let mut b = gate_fixture(title, "AXTextField", "Title");
        b.controls.as_mut().unwrap()[0].role = "AXMenuItem".into();
        let (result, _) = simulate(&mut b, false, vec![decision(), landed()], 1, 3);
        assert_eq!(result["stop_reason"], "confirmation_required", "{title}");
        assert!(b.actions.is_empty());
    }
}

#[test]
fn save_must_not_retreat_to_another_menu_or_changed_document() {
    let b = save_fixture("Save");
    let menu = &b.controls.as_ref().unwrap()[1];
    let prepared = b.gate_screen(menu).unwrap();
    let mut changed = prepared.clone();
    changed.save_document = Some("file:///private/tmp/other.txt".into());
    assert_ne!(prepared, changed);
    assert_eq!(json!(prepared), json!(changed)); // URLs never leave the parent.
    for case in ["wrong_scope", "moved"] {
        let mut b = save_fixture("Save");
        match case {
            "wrong_scope" => b.ax_targets = Some(vec![["AXMenuItem".into(), "Export".into()]]),
            _ => b.moved = true,
        }
        let (r, _) = simulate(&mut b, false, vec![save_plan()], 1, 3);
        assert_eq!(
            r["stop_reason"],
            if case == "wrong_scope" {
                "target_denied"
            } else {
                "target_changed"
            }
        );
        assert!(b.actions.is_empty());
    }
}

fn textedit_set_then_save(saved: bool) -> (Value, Vec<Value>) {
    let mut b = save_fixture("Save");
    if !saved {
        b.change = Some("inactive_save");
        b.controls.as_mut().unwrap()[1].enabled = false;
        b.save_times = [Some(1), Some(1)];
    }
    b.effects = true;
    b.target_app = Some("com.apple.TextEdit");
    b.voice_goal = Some("Change the text to Status: Approved and save the file.");
    let controls = b.controls.as_mut().unwrap();
    controls.extend((3..=5).map(element));
    controls.push(Element {
        role: "AXTextArea".into(),
        label: String::new(),
        set: true,
        press: false,
        ..element(6)
    });
    b.ax_targets
        .as_mut()
        .unwrap()
        .push(["AXTextArea".into(), String::new()]);
    let set = actor(r#"["replan",0,0,1,1,1,1,0] set #6 "Status: Approved""#);
    let (result, rows) = simulate(&mut b, false, vec![set, save_plan(), save_verification()], 2, 5);
    assert_eq!(rows[0]["effect"], "value", "saved={saved}");
    assert_eq!(rows[1]["action"], "key cmd+s", "saved={saved}");
    assert_eq!(rows[1]["gate_reason"], "local_save", "saved={saved}");
    assert_eq!(b.actions.len(), 2, "saved={saved}");
    (result, rows)
}

#[test]
fn verified_textedit_set_requires_separate_save_evidence() {
    for (saved, stop, dispatch) in [
        (true, "answered", "ax"),
        (false, "unsupported_in_background", "pid_key"),
    ] {
        let (result, rows) = textedit_set_then_save(saved);
        assert_eq!(result["stop_reason"], stop, "{dispatch}: {rows:?}");
        assert_eq!(rows[1]["dispatch"], dispatch, "{dispatch}");
        if !saved {
            assert!(rows[1]["model_calls"]["B"].is_null(), "{dispatch}");
        }
    }
}

#[test]
fn cmd_s_requires_a_pressable_local_save_and_watches_for_sheets() {
    for (document, press, sheet, expected) in [
        (None, true, false, false),
        (Some("file:///tmp/memo.txt"), false, false, false),
        (Some("file:///tmp/memo.txt"), true, true, true),
    ] {
        let case = format!("document={document:?}, press={press}, sheet={sheet}");
        let mut b = save_fixture("Save");
        b.document = document;
        b.controls.as_mut().unwrap()[1].press = press;
        b.change = sheet.then_some("sheet");
        let (result, rows) = simulate(&mut b, false, vec![save_plan()], 2, 3);
        assert_eq!(result["stop_reason"], "confirmation_required", "{case}");
        assert_eq!(b.actions.len(), usize::from(expected), "{case}");
        if expected {
            assert_eq!(rows[0]["dispatch"], "ax", "{case}");
            assert_eq!(rows[0]["gate_reason"], "save_dialog", "{case}");
            assert!(rows[0]["model_calls"]["B"].is_null(), "{case}");
        } else {
            assert!(rows[0]["dispatch"].is_null(), "{case}");
        }
    }
}

#[cfg(target_os = "macos")]
#[test]
fn textedit_actor_save_after_verified_set() {
    let mut b = save_fixture("Save");
    b.chat = false;
    b.effects = true;
    b.change = Some("inactive_save");
    b.target_app = Some("com.apple.TextEdit");
    b.voice_goal = Some("Change the text to Status: Approved and save the file.");
    let controls = b.controls.as_mut().unwrap();
    controls[1].enabled = false;
    controls.extend((3..=5).map(element));
    controls.push(Element {
        role: "AXTextArea".into(),
        label: String::new(),
        set: true,
        press: false,
        ..element(6)
    });
    b.ax_targets
        .as_mut()
        .unwrap()
        .push(["AXTextArea".into(), String::new()]);
    let mut save = binary_decision(0.29, 0.42);
    save["answers"]["goal_done"]["noul"] = json!(0.05);
    save["answers"]["pick_action"] = json!({"choice":"c2","confidence":0.12,
        "probabilities":{"ask_actor":0.27,"c1":0.01,"c2":0.30,"c3":0.25,"c4":0.17}});
    let (result, rows) = simulate(
        &mut b,
        false,
        vec![
            ask_actor_press(),
            actor(r#"set #6 "Status: Approved""#),
            review(false),
            save,
            actor("key cmd+s"),
            landed(),
        ],
        2,
        4,
    );
    assert_eq!(rows[0]["effect"], "value");
    let row = &rows[1];
    assert_eq!(row["lane"], "actor");
    assert_eq!(row["action"], "key cmd+s");
    assert_eq!(row["gate_layer"], "structure");
    assert_eq!(row["gate_reason"], "local_save", "{row}");
    assert_eq!(row["dispatch"], "pid_key");
    assert_eq!(result["stop_reason"], "answered");
    assert_eq!(b.actions.len(), 2);
}
