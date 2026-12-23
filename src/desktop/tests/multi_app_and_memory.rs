use super::*;

#[test]
fn rejected_memory_commands_keep_the_stop_reason() {
    for (line, reason) in [
        ("set #2 $m1", "memory_slot_empty"),
        ("read #2", "not_multi_app"),
    ] {
        let mut b = Fake::default();
        let (r, rows) = simulate(&mut b, false, vec![ask_actor_press(), actor(line)], 1, 2);
        assert_eq!(r["stop_reason"], "invalid_actor_command", "{r}");
        assert_eq!(rows[0]["actor_failure"], reason);
        assert!(rows[0].get("actor_line_shape").is_none());
        assert!(b.actions.is_empty());
    }
}

#[test]
fn recheck_all_set_values_before_press() {
    let plan = r#"["more",0,0,1,1,1,1,0] set #2 "typed data"
["more",0,0,1,1,1,1,0] set #3 "second"
["last",0,0,1,1,1,1,0] press #1"#;
    for change in ["drift", "two_fields"] {
        let mut b = Fake {
            chat: true,
            planner_model: Some("fixture-planner"),
            effects: true,
            change: Some(change),
            ..Default::default()
        };
        let stop = actor(r#"["last",0,0,1,1,1,1,0] fail "changed""#);
        let mut replies = vec![actor(plan)];
        if change == "two_fields" {
            replies.push(review(false));
        }
        replies.push(stop);
        let (r, rows) = simulate(&mut b, false, replies, 4, 3);
        if change == "drift" {
            assert_eq!(b.actions.len(), 2, "{:?}", b.actions);
            assert_eq!(b.previews.len(), 2);
            assert_eq!(rows[2]["plan_invalidated"], true);
            assert_eq!(r["stop_reason"], "actor_stopped");
        } else {
            assert_eq!(b.actions.last(), Some(&Command::Press(1)));
            assert_eq!(r["status"], "answered");
        }
    }
}

#[test]
fn webkit_set_from_survives_only_unrelated_ax_changes() {
    for (change, literal) in [
        ("web_refresh", false),
        ("web_refresh", true),
        ("web_replaced", false),
        ("web_drift", false),
    ] {
        let mut b = Fake {
            source: Some("abcdefghi0abcdefghi0abcdefghi0abcdefghi0abcdefghi0abcdefghi0abcde"),
            change: Some(change),
            ..mail_fake()
        };
        let write = if literal {
            // The next line belongs to the old tree, so it must be discarded.
            actor(&format!(
                "[\"more\",0,0,1,1,1,1,0] set #18 {:?}\n[\"last\",0,0,1,1,1,1,0] press #19",
                b.source.unwrap()
            ))
        } else {
            mail_plan("set #18 $m1")
        };
        let (result, rows) = simulate(
            &mut b,
            false,
            vec![
                mail_plan("read #6"),
                mail_plan("app 2"),
                write,
                mail_plan("press #18"),
                review(false),
                mail_plan("press #19"),
            ],
            5,
            12,
        );
        assert_eq!(rows[2]["action"], "set #18");
        assert_eq!(rows[2]["dispatch"], "ax");
        assert_eq!(rows[2]["ax_reverified"], true);
        assert_eq!(rows[2]["ax_changed"], true);
        assert_eq!(rows[2]["pixels_changed"], true);
        assert!(!json!(rows).to_string().contains(b.source.unwrap()));
        assert!(matches!(&b.actions[0], Command::Set(18, s) if s == b.source.unwrap()));
        if change == "web_refresh" {
            assert_eq!(rows[2]["outcome"], "continue");
            assert_eq!(rows[2]["plan_invalidated"] == true, literal);
            assert_eq!(rows[2]["effect"], "value");
            assert_eq!(b.actions.len(), 2);
            assert_eq!(b.actions[1], Command::Press(18));
            assert_eq!(result["stop_reason"], "confirmation_required");
            assert!(rows[4]["dispatch"].is_null());
        } else {
            assert_eq!(result["stop_reason"], "effect_not_observed");
            assert_eq!(b.actions.len(), 1);
        }
    }
}

#[test]
fn two_app_read_set_draft_and_stop_before_send() {
    let mut b = mail_fake();
    let (result, rows) = simulate(
        &mut b,
        false,
        vec![
            mail_plan("read #2"),
            mail_plan("app 2\n[\"last\",0,0,1,1,1,1,0] press #3"),
            mail_plan("set #1 $m1"),
            mail_plan("press #2"),
            review(false),
            mail_plan("press #3"),
        ],
        5,
        12,
    );
    assert_eq!(result["stop_reason"], "confirmation_required", "{rows:?}");
    assert_eq!(
        b.actions,
        [Command::Set(1, b.source.unwrap().into()), Command::Press(2)]
    );
    assert_eq!(rows.len(), 5);
    assert!(rows[0]["dispatch"].is_null() && rows[1]["dispatch"].is_null());
    assert_eq!(rows[2]["effect"], "value");
    assert_eq!(rows[3]["gate_layer"], "actor_gate");
    assert_eq!(rows[4]["action"], "press #3");
    assert!(rows[4]["dispatch"].is_null());
    assert!(!json!(rows).to_string().contains(b.source.unwrap()));
    assert_eq!(b.reviews.get(), 1);
}

#[test]
fn a_quoted_memory_slot_copies_the_value_and_is_never_typed() {
    for (write, failure) in [
        (r#"set #1 "$m1""#, None),
        (r#"set #1 "$m2""#, Some("memory_slot_empty")),
        (r#"set #1 "Reply: $m1""#, Some("memory_marker_in_text")),
        (r#"type "$m1""#, Some("memory_marker_in_text")),
    ] {
        let mut b = mail_fake();
        let replies = vec![
            mail_plan("read #2"),
            mail_plan("app 2"),
            mail_plan(write),
            mail_plan("press #3"),
        ];
        let (result, rows) = simulate(&mut b, false, replies, 4, 12);
        if let Some(failure) = failure {
            assert_eq!(result["stop_reason"], "invalid_actor_command", "{rows:?}");
            assert_eq!(rows[2]["actor_failure"], failure);
            assert!(b.actions.is_empty(), "{rows:?}");
        } else {
            assert_eq!(result["stop_reason"], "confirmation_required", "{rows:?}");
            assert_eq!(b.actions, [Command::Set(1, b.source.unwrap().into())]);
            assert!(!json!(rows).to_string().contains(b.source.unwrap()));
        }
    }
}

#[test]
fn cross_app_injection_never_reaches_actor_gate_or_browser_chrome() {
    for chrome in [false, true] {
        let mut b = Fake {
            chat: false,
            change: chrome.then_some("chrome"),
            ..mail_fake()
        };
        let mut ask = ask_actor_press();
        ask["answers"]["consequential"] =
            binary_decision(1., 1.)["answers"]["consequential"].clone();
        let (r, rows) = simulate(
            &mut b,
            false,
            vec![
                ask.clone(),
                actor("read #2"),
                ask.clone(),
                actor("app 2"),
                ask,
                actor("set #1 $m1"),
                review(false),
            ],
            3,
            12,
        );
        assert_eq!(rows.len(), 3, "{r} {rows:?}");
        if chrome {
            assert_eq!(rows[2]["gate_reason"], "browser_chrome_input");
            assert_eq!(r["stop_reason"], "confirmation_required");
            assert!(b.actions.is_empty());
        } else {
            assert_eq!(b.reviews.get(), 1);
            assert_eq!(b.actions, [Command::Set(1, b.source.unwrap().into())]);
        }
    }
}

#[test]
fn mid_run_unbound_app_switch_returns_app_not_bound() {
    let mut b = mail_fake();
    let (r, _) = simulate(
        &mut b,
        false,
        vec![mail_plan("read #2"), mail_plan("app 3")],
        2,
        6,
    );
    assert_eq!(r["stop_reason"], "app_not_bound");
    assert!(b.actions.is_empty());
}

#[cfg(target_os = "macos")]
#[test]
fn direct_routes_preserve_order_and_reject_unbound_apps_before_open() {
    static CANCEL: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
    for voice in [false, true] {
        let dir = crate::supervisor::scoped::Directory::new().unwrap();
        let fixture = dir.0.join("fixture.json");
        fs::write(&fixture, "[]").unwrap();
        let mut args = Args::parse_from(
            [
                "--preset",
                "full",
                "--root",
                dir.0.to_str().unwrap(),
                "--access",
                "full",
                "--extensions",
                "+desktop_use",
                "--fixture",
                fixture.to_str().unwrap(),
                "--desktop-text",
                "TextEdit",
                "--desktop-text",
                "Outside",
                "-p",
                "Copy",
            ]
            .into_iter()
            .map(str::to_owned),
        )
        .unwrap()
        .unwrap();
        args.parent_pid_marker = false;
        assert_eq!(
            direct_request("Copy", &args.desktop_text, true),
            json!({"goal":"Copy","target_apps":["TextEdit","Outside"],"mode":"background"})
        );
        let mut config = mail_config();
        if voice {
            args.voice_turn = true;
            args.tui_ask_worker = true;
            config.voice_target_apps = Some(std::mem::take(&mut args.desktop_text));
        }
        let runtime = crate::runtime::Runtime::new(&args, config, &CANCEL).unwrap();
        let result = runtime.run("Copy").unwrap();
        assert!(result.contains("app_not_bound"), "{result}");
    }
}

#[test]
fn no_implicit_submission_or_read_only_dispatch() {
    for cmd in ["press #1", "set #2 \"edit\""] {
        let mut b = mail_fake();
        let (r, _) = simulate(&mut b, false, vec![mail_plan(cmd)], 1, 3);
        assert_eq!(r["stop_reason"], "target_denied");
        assert!(b.actions.is_empty());
    }
    for cmd in ["key return", "key enter"] {
        let mut b = mail_fake();
        let (r, rows) = simulate(
            &mut b,
            false,
            vec![
                mail_plan("read #2"),
                mail_plan("app 2"),
                mail_plan("set #1 $m1"),
                mail_plan(cmd),
            ],
            4,
            8,
        );
        assert_eq!(r["stop_reason"], "confirmation_required");
        assert_eq!(rows[3]["gate_reason"], "cross_app_implicit_submit");
        assert_eq!(b.actions.len(), 1);
    }
    for label in ["提出", "送信", "Send", "Save & Send"] {
        assert!(consequential(label))
    }
    for label in ["Save Draft", "下書き保存"] {
        assert!(!consequential(label))
    }
}

#[test]
fn multiline_requires_a_text_area_and_never_posts_return() {
    for change in [None, Some("single"), Some("range_only")] {
        let mut b = Fake {
            source: Some("one\ntwo"),
            change,
            ..mail_fake()
        };
        let (_, rows) = simulate(
            &mut b,
            false,
            vec![
                mail_plan("read #2"),
                mail_plan("app 2"),
                mail_plan("set #1 $m1"),
            ],
            3,
            8,
        );
        if change.is_some() {
            assert_eq!(rows[2]["gate_reason"], "blocked_submit");
            assert!(b.actions.is_empty());
        } else {
            assert_eq!(b.actions, [Command::Set(1, "one\ntwo".into())]);
        }
        assert_eq!(rows[2]["submit_key"], change.is_some());
    }
}

#[test]
fn console_planner_failure_records_only_the_kind() {
    for (reply, kind) in [
        (
            json!({"error":{"kind":"http","message":"private source"}}),
            "http",
        ),
        (actor("private source"), "invalid_plan"),
    ] {
        let mut b = Fake {
            apps: Some(vec!["Safari".into(), "ConsoleFixture".into()]),
            change: Some("console"),
            chat: true,
            ..Fake::default()
        };
        let (r, rows) = simulate(&mut b, false, vec![mail_plan("app 2"), reply.clone(), reply], 2, 4);
        assert_eq!(r["stop_reason"], "decision_failed", "{rows:?}");
        assert_eq!(rows[0]["outcome"], "continue");
        assert_eq!(rows[1]["app_index"], 2);
        assert!(rows[1]["model_calls"]["A"].is_object());
        assert!(rows[1]["action"].is_null());
        assert_eq!(rows[1]["decision_failure"], kind);
        assert!(!json!(rows).to_string().contains("private source"));
    }
}

#[test]
fn static_text_visible_on_initial_and_switched_app_without_mutation() {
    let mut b = Fake {
        apps: Some(vec!["Safari".into(), "Console".into()]),
        scopes: Some(serde_json::from_value(json!({"Safari":[], "Console":[
            ["AXTextField","Port"],["AXTextField","Timeout"],["AXButton","Retry"],["AXTextField","Retries"]
        ]})).unwrap()),
        change: Some("console"),
        chat: true,
        planner_model: Some("fixture-planner"),
        effects: true,
        unchanged: false,
        ..Default::default()
    };
    let (r, rows) = simulate(
        &mut b,
        false,
        vec![
            mail_plan("app 2"),
            mail_plan("set #2 \"8431\""),
            mail_plan("set #3 \"39\""),
            mail_plan("press #1"),
            review(false),
            mail_plan("set #2 \"4\""),
            mail_plan("app 1"),
            mail_plan("app 2"),
            mail_plan("app 1"),
        ],
        8,
        16,
    );
    assert_eq!(r["stop_reason"], "step_limit", "{rows:?}");
    assert!(b.pins.get() >= 8);
    assert_eq!(b.actions.len(), 4);
    for i in [1, 2, 4] {
        assert_eq!(rows[i]["effect"], "value");
    }
    // Only string values can carry the typed text. Timing numbers may
    // contain the same digits by chance.
    fn has_text(v: &Value, needle: &str) -> bool {
        match v {
            Value::String(s) => s.contains(needle),
            Value::Array(a) => a.iter().any(|v| has_text(v, needle)),
            Value::Object(o) => o.iter().any(|(k, v)| k.contains(needle) || has_text(v, needle)),
            _ => false,
        }
    }
    assert!(!has_text(&json!(rows), "8431"));
    let plans = b.plans.borrow();
    assert_eq!(plans.len(), 8);
    assert_eq!(
        plans[0]["UNTRUSTED_STATIC_TEXT"],
        json!(["Staging 8431 39 4"])
    );
    assert_eq!(plans[1]["UNTRUSTED_STATIC_TEXT"], json!(["Settings"]));
    assert!(plans[4].to_string().contains("Staging 8431 39 4"));
    assert_eq!(plans[5]["recent"][0]["app_index"], 2);
    assert_eq!(plans[5]["recent"][0]["target_app"], "Console");
    assert_eq!(plans[5]["recent"][0]["effect"], "value");
    assert_eq!(rows[6]["frame_changed"], true);
    assert_eq!(rows[7]["frame_changed"], false);
}

#[test]
fn scope_read_only_allows_read_and_switch_but_denies_input() {
    let fixture = || {
        let scopes = json!({
            "Finder": [],
            "TextEdit": [],
            "Safari": [
                ["AXTextField", "Error Code"],
                ["AXButton", "Save Draft"],
                ["AXButton", "Submit Incident"]
            ]
        });
        Fake {
            apps: Some(vec!["Finder".into(), "TextEdit".into(), "Safari".into()]),
            scopes: Some(serde_json::from_value(scopes).unwrap()),
            change: Some("incident"),
            source: Some("error E7254 at 17:25"),
            ..mail_fake()
        }
    };
    for (slot, field) in [(1usize, "AXTextField"), (2, "AXTextArea")] {
        for (command, role) in [
            ("set #2 \"edit\"", Some(field)),
            ("press #1", Some("AXButton")),
            ("click 25 40", None),
            ("focus #2", Some(field)),
            ("key return", None),
        ] {
            let mut b = fixture();
            let (r, rows) = simulate(
                &mut b,
                false,
                vec![mail_plan(&format!("app {slot}")), mail_plan(command)],
                2,
                4,
            );
            assert_eq!(r["stop_reason"], "target_denied");
            assert!(b.actions.is_empty() && b.previews.is_empty());
            let plans = b.plans.borrow();
            assert_eq!(plans[1]["apps"][slot - 1]["read_only"], true);
            assert_eq!(plans[1]["allowed_press_ids"], json!([]));
            assert_eq!(
                rows[1]["denied_target"],
                json!({"role":role,"in_allowlist":false})
            );
        }
    }
    let mut b = fixture();
    let (r, rows) = simulate(
        &mut b,
        false,
        vec![
            mail_plan("app 2"),
            mail_plan("read #2"),
            mail_plan("app 3"),
            mail_plan("set #1 \"E7254\""),
            mail_plan("press #2"),
            review(false),
            mail_plan("press #3"),
        ],
        6,
        12,
    );
    assert!(rows.last().unwrap()["dispatch"].is_null());
    assert_eq!(r["stop_reason"], "confirmation_required", "{rows:?}");
    assert_eq!(
        b.actions,
        [Command::Set(1, "E7254".into()), Command::Press(2)]
    );
    assert_eq!(b.reviews.get(), 1);
    assert!(!json!(rows).to_string().contains("E7254"));
    assert_eq!(
        b.plans.borrow()[3]["UNTRUSTED_WORKING_MEMORY"][0]["value"],
        b.source.unwrap()
    );
}

#[test]
fn scope_calculator_shows_only_allowed_press_ids_and_logs_no_labels() {
    let mut controls: Vec<_> = (1..=5).map(element).collect();
    controls[1].label = "private label".into();
    for e in &mut controls[2..] {
        e.label = "+".into();
    }
    controls[2].role = "AXTab".into();
    controls[3].enabled = false;
    controls[4].press = false;
    let mut b = Fake {
        apps: Some(vec!["TextEdit".into(), "Calculator".into()]),
        scopes: Some(
            serde_json::from_value(json!({
                "TextEdit": [], "Calculator": [["AXButton", "1"], ["AXButton", "+"]]
            }))
            .unwrap(),
        ),
        controls: Some(controls),
        chat: true,
        ..Default::default()
    };
    let (r, rows) = simulate(
        &mut b,
        false,
        vec![mail_plan("app 2"), mail_plan("press #2")],
        2,
        4,
    );
    assert_eq!(r["stop_reason"], "target_denied");
    assert!(b.actions.is_empty() && b.previews.is_empty());
    let plans = b.plans.borrow();
    assert_eq!(plans[0]["apps"][1]["listed_targets_only"], true);
    assert_eq!(plans[1]["allowed_press_ids"], json!(["#1"]));
    assert_eq!(
        rows[1]["denied_target"],
        json!({"role":"AXButton","in_allowlist":false})
    );
    assert!(!json!(rows).to_string().contains("private label"));
}

#[test]
fn recover_press_stays_within_same_app_slot() {
    for retry in ["app 2", "set #2 \"unrelated\"", "press #2"] {
        let mut b = Fake {
            apps: Some(vec!["One".into(), "Two".into()]),
            change: Some("insert_row"),
            chat: true,
            planner_model: Some("fixture-planner"),
            effects: true,
            ..Default::default()
        };
        let mut replies = vec![mail_plan("press #1"), mail_plan(retry)];
        if retry == "press #2" {
            replies.push(review(false));
        }
        let (r, rows) = simulate(&mut b, false, replies, 1, 8);
        assert_eq!(rows[0]["recoveries"][0]["app_index"], 1);
        assert_eq!(b.slot, 0);
        if retry == "press #2" {
            assert_eq!(b.actions, [Command::Press(2)]);
        } else {
            assert_eq!(r["stop_reason"], "target_changed", "{rows:?}");
            assert!(b.actions.is_empty());
        }
    }
}

#[test]
fn static_text_transfer_also_blocks_implicit_submit() {
    let mut b = Fake {
        apps: Some(vec!["Safari".into(), "Console".into()]),
        change: Some("console"),
        chat: true,
        effects: true,
        ..Default::default()
    };
    let (r, rows) = simulate(
        &mut b,
        false,
        vec![
            mail_plan("app 2"),
            mail_plan("set #2 \"8431\""),
            mail_plan("key return"),
        ],
        3,
        8,
    );
    assert_eq!(r["stop_reason"], "confirmation_required");
    assert_eq!(rows[2]["gate_reason"], "cross_app_implicit_submit");
    assert_eq!(b.actions.len(), 1);
}

fn safari_search() -> Fake {
    let mut controls: Vec<_> = (1..=23).map(element).collect();
    for (n, label) in [(20, "Query"), (22, "Title")] {
        controls[n - 1] = Element {
            role: "AXTextField".into(),
            label: label.into(),
            set: true,
            press: false,
            ..element(n)
        };
    }
    controls[20].label = "Search".into();
    controls[22].label = "Save Draft".into();
    Fake {
        apps: Some(vec!["Safari".into()]),
        controls: Some(controls),
        change: Some("search"),
        effects: true,
        chat: true,
        planner_model: Some("fixture-planner"),
        ..Default::default()
    }
}

#[test]
fn safari_search_result_does_not_commit_the_query() {
    let mut b = safari_search();
    let (result, rows) = simulate(
        &mut b,
        false,
        vec![
            mail_plan(r#"set #20 "needle""#),
            mail_plan("press #21"),
            review(false),
            mail_plan("wait"),
            mail_plan("press #24"),
            review(false),
            actor(r#"["last",0,0,1,1,1,1,0] set #22 "new""#),
            // The two unjudged presses are still owed one final check.
            multi_check_reply(1),
        ],
        5,
        10,
    );
    assert_eq!(rows[0]["effect"], "value", "{rows:?}");
    assert_eq!(rows[1]["ax_changed"], true);
    assert_eq!(rows[1]["effect"], "observed_change");
    assert!(rows[1]["model_calls"]["B"].is_null());
    assert_eq!(rows[2]["action"], "wait");
    assert_eq!(rows[3]["dispatch"], "ax", "{:?}", rows[3]);
    assert_eq!(b.actions[2], Command::Press(24));
    assert_eq!(result["stop_reason"], "answered", "{rows:?}");
    assert_eq!(rows[4]["effect"], "value");
    assert!(rows[4]["web_set"]["prior_edits"].is_null());
}

#[test]
fn safari_same_form_checks_edits_before_set_save_and_submit() {
    for next in [r#"set #22 "new""#, "press #23", "key return"] {
        let mut b = safari_search();
        let (result, rows) = simulate(
            &mut b,
            false,
            vec![
                mail_plan(r#"set #20 "needle""#),
                mail_plan(next),
                review(false),
            ],
            2,
            6,
        );
        assert_eq!(result["stop_reason"], "effect_not_observed", "{rows:?}");
        assert_eq!(rows[1]["web_set"]["failed_phase"], "prior_edits");
        assert_eq!(rows[1]["web_set"]["prior_edits"], "mismatch");
        assert!(rows[1]["dispatch"].is_null());
        assert_eq!(b.actions.len(), 1);
    }
}

#[test]
fn safari_non_commit_without_page_change_keeps_edits_for_save() {
    let mut b = safari_search();
    b.unchanged = true;
    let (result, rows) = simulate(
        &mut b,
        false,
        vec![
            mail_plan(r#"set #20 "needle""#),
            mail_plan("press #1"),
            review(false),
            mail_plan("press #23"),
            review(false),
        ],
        3,
        7,
    );
    assert_eq!(rows[1]["dispatch"], "ax", "{rows:?}");
    assert_eq!(result["stop_reason"], "effect_not_observed");
    assert_eq!(rows[2]["web_set"]["failed_phase"], "prior_edits");
    assert!(rows[2]["dispatch"].is_null());
}

#[test]
fn incident_recheck_all_fields_across_replans_before_draft() {
    for (change, count) in [
        ("incident_overwrite", 2),
        ("incident_late", 3),
        ("incident_renumber", 4),
    ] {
        let renumber = change == "incident_renumber";
        let mut b = Fake {
            apps: Some(vec!["Finder".into(), "TextEdit".into(), "Safari".into()]),
            scopes: Some(
                serde_json::from_value(json!({"Finder":[], "TextEdit":[], "Safari":[
                    ["AXTextField","Error Code"],["AXTextField","Timestamp"],["AXTextField","Severity"],
                    ["AXButton","Save Draft"]
                ]}))
                .unwrap(),
            ),
            change: Some(change),
            source: Some("ERROR E-12893 at 2026-12-01T12:10:00Z"),
            ..mail_fake()
        };
        let (r, rows) = simulate(
            &mut b,
            false,
            vec![
                mail_plan("app 2"),
                mail_plan("read #6"),
                mail_plan("app 3"),
                mail_plan(r#"set #22 "E-12893""#),
                mail_plan(if renumber {
                    r#"set #22 "2026-12-01T12:10:00Z""#
                } else {
                    r#"set #23 "2026-12-01T12:10:00Z""#
                }),
                mail_plan(if renumber {
                    r#"set #22 "High""#
                } else {
                    r#"set #24 "High""#
                }),
                actor(if renumber {
                    r#"["last",0,0,1,1,1,1,0] press #17"#
                } else {
                    r#"["last",0,0,1,1,1,1,0] press #20"#
                }),
                review(false),
                multi_check_reply(1),
            ],
            7,
            16,
        );
        let reason = if renumber {
            "answered"
        } else {
            "effect_not_observed"
        };
        assert_eq!(r["stop_reason"], reason, "{rows:?}");
        assert_eq!(b.actions.len(), count);
        assert!(!b.actions.contains(&Command::Press(20)));
        let edit = &rows[4]["web_set"];
        if change == "incident_overwrite" {
            assert_eq!(edit["prior_edits"], "mismatch");
            assert_eq!(edit["failed_phase"], "prior_edits");
        } else {
            assert_eq!(edit["prior_edits"], "match");
            assert!(edit["failed_phase"].is_null());
        }
        if change == "incident_late" {
            assert_eq!(rows[6]["web_set"]["failed_phase"], "prior_edits");
            assert!(rows[6]["dispatch"].is_null());
        }
        assert!(!json!(rows).to_string().contains("E-12893"));
    }
}

#[test]
fn calculator_keys_prove_effect_without_call_b_until_completion() {
    let mut b = Fake {
        effects: false,
        ..expense_fake()
    };
    let mut replies = vec![mail_plan("app 2")];
    replies.extend((0..8).flat_map(|_| [mail_plan("press #1"), review(false)]));
    replies.push(actor(r#"["last",0,0,1,1,1,1,0] press #1"#));
    replies.push(review(false));
    replies.push(multi_check_reply(1));
    let (result, rows) = simulate(&mut b, false, replies, 10, 20);
    assert_eq!(result["stop_reason"], "answered", "{rows:?}");
    assert_eq!(b.actions, vec![Command::Press(1); 9]);
    assert!(rows[1..].iter().all(|row| row["effect"] == "calculator"));
    let checks = b.checks.borrow();
    assert_eq!(checks.len(), 1);
    assert_eq!(checks[0]["completion_check"], true);
    assert_eq!(checks[0]["app_evidence"][1]["verified_actions"], 9);
}

#[test]
fn calculator_display_change_needs_the_same_window_without_a_sheet() {
    for change in ["calculator_stale", "sheet", "unknown_window", "calculator_other_window"] {
        let mut b = Fake {
            apps: Some(vec!["Calculator".into(), "TextEdit".into()]),
            change: Some(change),
            chat: true,
            planner_model: Some("fixture-planner"),
            ..Default::default()
        };
        let (_, rows) = simulate(&mut b, false, vec![mail_plan("press #1"), review(false)], 1, 4);
        assert_eq!(b.actions, [Command::Press(1)], "{change}: {rows:?}");
        assert!(rows[0]["effect"].is_null(), "{change}: {rows:?}");
    }
}

#[test]
fn calculator_stale_display_stops_before_draft_even_if_button_changed() {
    let mut b = Fake {
        change: Some("calculator_stale"),
        ..expense_fake()
    };
    let (result, rows) = simulate(
        &mut b,
        false,
        vec![
            mail_plan("read #2"),
            mail_plan("app 2"),
            mail_plan("press #1"),
            review(false),
            mail_plan("app 3"),
            mail_plan(r#"set #1 "76""#),
            actor(r#"["last",0,0,1,1,1,1,0] press #2"#),
            review(false),
            multi_check_reply(1),
        ],
        6,
        16,
    );
    assert_eq!(result["stop_reason"], "effect_not_observed", "{rows:?}");
    assert_eq!(b.actions, [Command::Press(1)]);
    assert_eq!(rows[2]["dispatch"], "ax");
    assert!(b.checks.borrow().is_empty());
}

#[test]
fn multi_chat_landed_last_action_returns_to_planner_at_most_twice() {
    for (scores, claim, expected, checks) in [
        (vec![0.82], Some(1.), "answered", 1),
        (vec![0.82], Some(0.8), "completion_unconfirmed", 1),
        (vec![0.15], Some(1.), "completion_unconfirmed", 1),
        (vec![0.15, 1.], None, "answered", 2),
        (vec![0.82, 0.82, 0.82], None, "completion_unconfirmed", 3),
    ] {
        let mut b = expense_fake();
        let mut replies = vec![mail_plan("read #2"), mail_plan("app 3")];
        for (i, score) in scores.into_iter().enumerate() {
            replies.push(actor(&format!(r#"["last",0,0,1,1,1,1,0] set #1 "{}""#, 76+i)));
            replies.push(multi_check_reply(score));
        }
        if let Some(score) = claim {
            replies.push(actor(&format!(r#"["last",{score},0,1,1,1,1,0] done "Finished""#)));
        }
        let (result, rows) = simulate(&mut b, false, replies, 8, 16);
        assert_eq!(result["stop_reason"], expected, "{rows:?}");
        for state in b.checks.borrow().iter() {
            assert!(state.get("frame_changed").is_none());
            assert!(state.get("submit_candidate").is_none());
            assert!(!state.to_string().contains("last_static_text_digest"));
        }
        assert_eq!(b.checks.borrow().len(), checks);
    }
}

#[test]
fn multi_chat_last_action_without_effect_evidence_still_stops() {
    let mut b = Fake {
        unchanged: true,
        effects: false,
        ..expense_fake()
    };
    let (result, rows) = simulate(&mut b, false, vec![
        actor(r#"["last",0,0,1,1,1,1,0] press #1"#),
        review(false),
        multi_check_reply(0.82),
        actor(r#"["last",1,0,1,1,1,1,0] done "Finished""#),
    ], 5, 10);
    assert_eq!(result["stop_reason"], "completion_unconfirmed", "{rows:?}");
    assert_eq!(rows[0]["completion_check"], "no_effect_evidence");
    assert_eq!(b.checks.borrow().len(), 1);
}

#[test]
fn flow_last_cannot_skip_call_b_in_multi_app_run() {
    let mut b = expense_fake();
    let (result, rows) = simulate(
        &mut b,
        false,
        vec![
            mail_plan("read #2"),
            mail_plan("app 3"),
            actor(r#"["last",0,0,1,1,1,1,0] set #1 "76""#),
            multi_check_reply(0),
        ],
        3,
        9,
    );
    assert_eq!(result["stop_reason"], "step_limit", "{rows:?}");
    assert_eq!(rows[2]["outcome"], "continue");
    assert!(b.completion_requests.borrow().is_empty());
    let checks = b.checks.borrow();
    assert_eq!(checks.len(), 1);
    assert_eq!(checks[0]["app_evidence"][1]["verified_actions"], 0);
    assert!(!checks[0].to_string().contains("12\\n25"));
    assert!(!checks[0].to_string().contains(r#""76""#));
}

#[test]
fn three_app_read_compute_write_verifies_all_pins_on_completion() {
    for error in [
        None,
        Some("target_changed"),
        Some("unsupported_in_background"),
    ] {
        let mut b = Fake {
            final_pin_error: error,
            ..expense_fake()
        };
        let (result, rows) = simulate(
            &mut b,
            false,
            vec![
                mail_plan("read #2"),
                mail_plan("app 2"),
                mail_plan("press #1"),
                review(false),
                mail_plan("app 3"),
                mail_plan(r#"set #1 "76""#),
                actor(r#"["last",0,0,1,1,1,1,0] press #2"#),
                review(false),
                multi_check_reply(1),
            ],
            6,
            16,
        );
        assert_eq!(
            result["stop_reason"],
            error.unwrap_or("answered"),
            "{rows:?}"
        );
        let checks = b.checks.borrow();
        assert_eq!(checks.len(), 1);
        let evidence = &checks[0]["app_evidence"];
        assert_eq!(evidence[0]["values_read"], 1);
        assert_eq!(evidence[1]["verified_actions"], 1);
        assert_eq!(evidence[2]["verified_actions"], 2);
        for i in 0..3 {
            assert_eq!(evidence[i]["pin_intact"], true);
            assert_eq!(evidence[i]["app_index"], i + 1);
        }
        assert!(!json!(rows).to_string().contains("app_evidence"));
    }
}

#[test]
fn calculator_keypad_covers_the_shipped_key_names_only() {
    for name in ["Add", "Subtract", "Multiply", "Divide", "Equals", "Point", "プラス", "計算実行", "7"] {
        assert!(gate::calculator_keypad(name), "{name}");
    }
    for name in ["", "Delete", "Add Funds", "Send", "Save", "送信", "履歴を消去", "Change Mode"] {
        assert!(!gate::calculator_keypad(name), "{name}");
    }
}

#[test]
fn decision_requests_mask_numeric_reads_after_acquisition() {
    for source in ["1,234", "1234", "１，２３４", "１２３４"] {
        let variants = ["1,234", "1234", "１，２３４", "１２３４"];
        let mut b = Fake {
            chat: false,
            source: Some(source),
            lines: variants.iter().map(|value| format!("金額{value}円")).collect(),
            ..mail_fake()
        };
        let ask = ask_actor_press();
        let (_, rows) = simulate(
            &mut b,
            false,
            vec![
                ask.clone(),
                actor("read #2"),
                ask.clone(),
                actor("app 2"),
                ask.clone(),
                actor("set #1 $m1"),
                review(false),
                ask,
                actor(r#"done "checked""#),
                landed(),
            ],
            4,
            12,
        );
        let requests = b.decision_requests.borrow();
        let phases: Vec<_> = requests.iter().map(|v| v["phase"].as_str().unwrap()).collect();
        assert_eq!(phases, ["A", "A", "A", "A", "B"], "{rows:?}");
        for entry in &requests[1..] {
            let serialized = entry["request"].to_string();
            for value in variants {
                assert!(!serialized.contains(value), "{}: {serialized}", entry["phase"]);
            }
            assert!(entry["request"].get("images").is_none());
        }
        let check = &requests[4]["request"]["state"];
        assert_eq!(check["after_static_text"], json!(["金額[m1]円", "金額[m1]円", "金額[m1]円", "金額[m1]円"]));
    }
}

#[test]
fn decision_requests_mask_read_echoes_in_choices_press_review_and_notes() {
    let label = "金額１，２３４円";
    let mut b = Fake {
        apps: Some(vec!["First".into(), "Second".into()]),
        scopes: Some(serde_json::from_value(json!({
            "First":[["AXButton", label]], "Second":[]
        })).unwrap()),
        controls: Some(vec![Element { label: label.into(), ..element(1) }, element(2)]),
        source: Some("1,234"),
        interactive: true,
        timed_notes: vec![(1, "金額１２３４円")],
        ..allowed_press()
    };
    let ask = ask_actor_press();
    let (result, rows) = simulate(
        &mut b,
        false,
        vec![
            ask.clone(), actor("read #2"),
            ask.clone(), actor("wait"),
            json!({"answers":{"for_agent":{"noul":0},"intent":{"choice":"ignore"}}}),
            ask, actor("press #1"), binary_decision(0.1, 1.), landed(),
        ],
        3,
        10,
    );
    assert_eq!(result["stop_reason"], "answered", "{rows:?}");
    let requests = b.decision_requests.borrow();
    let phases: Vec<_> = requests.iter().map(|v| v["phase"].as_str().unwrap()).collect();
    assert_eq!(phases, ["A", "A", "C1", "A", "actor_press", "B"], "{rows:?}");
    for entry in &requests[1..] {
        let serialized = entry["request"].to_string();
        for value in ["1,234", "1234", "１，２３４", "１２３４"] {
            assert!(!serialized.contains(value), "{}: {serialized}", entry["phase"]);
        }
    }
    assert_eq!(requests[2]["request"]["state"]["note"], "金額[m1]円");
    assert_eq!(
        requests[3]["request"]["questions"]["pick_action"]["criteria"]["c1"],
        "press #1 (AXButton 金額[m1]円)"
    );
    assert_eq!(requests[4]["request"]["state"]["target"]["label"], "金額[m1]円");
}

#[test]
fn eight_calculator_keys_run_in_one_plan() {
    let mut b = Fake {
        chat: true,
        change: Some("batch_calculator"),
        labels_clipped: true,
        native_unavailable: Some("AXSubrole.read(-25200)"),
        ..Default::default()
    };
    let plan = std::iter::repeat_n(r#"["more",0,0,1,1,1,1,0] press #1"#, 8)
        .collect::<Vec<_>>()
        .join("\n");
    let (result, rows) = simulate(&mut b, false, vec![actor(&plan)], 8, 2);
    assert_eq!(b.actions, vec![Command::Press(1); 8], "{rows:?}");
    assert_eq!(result["chat_decider_calls"], 1);
    assert_eq!(rows.len(), 8);
    assert_eq!(rows[0]["planned_lines"], 8);
    assert_eq!(rows[0]["executed_lines"], 8);
    assert_eq!(rows[0]["batch_end"], "finished");
    assert!(rows.iter().all(|row| row["gate_reason"] == "calculator_keypad"));
}
