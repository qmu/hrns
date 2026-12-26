use super::*;

#[test]
fn guide_only_draws_even_for_consequential_controls() {
    let mut b = Fake {
        mode: Some(Mode::Guide),
        dangerous: true,
        ..Default::default()
    };
    let (r, _) = simulate(&mut b, false, vec![decision()], 1, 1);
    assert_eq!(r["status"], "guide");
    assert_eq!(b.hints, [Command::Circle(1, "Send".into())]);
    let mut ask = decision();
    ask["answers"]["pick_action"] = Value::Null;
    let (r, rows) = simulate(&mut b, false, vec![ask, actor("press #1")], 1, 2);
    assert_eq!(r["stop_reason"], "invalid_actor_command");
    assert_eq!(rows[0]["actor_failure"], "not_permitted_in_mode");
    assert!(b.actions.is_empty());
}

#[test]
fn fake_source_takeover_ignores_own_events_and_checks_drift() {
    let mut monitor = takeover::Takeover::default();
    let mut event = |tag, x| monitor.event(123, tag, Some(([x, 4.], [0, 0])));
    assert!(!event(123, 500.));
    assert!(!event(0, 512.));
    assert!(event(42, 513.));
    // Interleaved glide updates must not erase physical movement.
    let mut drift = takeover::Takeover::default();
    assert!(!drift.event(1, 0, Some(([10., 0.], [8, 0]))));
    assert!(!drift.event(1, 1, Some(([50., 0.], [40, 0]))));
    assert!(drift.event(1, 0, Some(([55., 0.], [5, 0]))));
    assert!(!monitor.event(123, 123, None));
    assert!(monitor.event(123, 0, None));
    assert!(takeover::Takeover::default().event(123, 0, Some(([4., 4.], [9, 9]))));
}

#[test]
fn steer_fixture_thresholds_and_no_consent_by_classification() {
    let c = |n: f64, intent: &str| json!({"for_agent":{"noul":n},"intent":{"choice":intent}});
    for (score, expected) in [
        (0.39, Steer::Ignore),
        (0.4, Steer::Pause),
        (0.699, Steer::Pause),
        (0.7, Steer::Stop),
    ] {
        assert_eq!(route(&c(score, "stop_now"), Mode::Drive, crate::steer::NoteOrigin::Microphone), expected);
    }
    assert_eq!(route(&c(0.6, "stop_now"), Mode::Guide, crate::steer::NoteOrigin::Microphone), Steer::Ignore);
    assert_eq!(
        route(&c(0.7, "redirect_goal"), Mode::Background, crate::steer::NoteOrigin::Microphone),
        Steer::Redirect
    );
    assert_eq!(route(&c(1., "approve_pending"), Mode::Drive, crate::steer::NoteOrigin::Microphone), Steer::Ignore);
    for intent in ["stop_now", "redirect_goal", "ignore"] {
        let mut b = Fake {
            interactive: true,
            note: Some("change goal".into()),
            ..Default::default()
        };
        let (r, rows) = simulate(
            &mut b,
            false,
            vec![json!({"answers":c(0.40,intent)}), decision(), landed()],
            1,
            3,
        );
        assert_eq!(rows[0]["image_counts"]["C1"], 0);
        assert_eq!(
            rows[0]["goal_redirected"] == true,
            intent == "redirect_goal"
        );
        assert_eq!(b.actions.is_empty(), intent == "stop_now", "{r}");
        assert_eq!(
            r["decision_calls"],
            if intent == "stop_now" { 1 } else { 3 }
        );
    }
}

#[test]
fn takeover_and_denial_are_terminal_and_never_dispatch() {
    for takeover in [false, true] {
        let mut b = Fake {
            takeover,
            interactive: true,
            deny: true,
            dangerous: true,
            ..Default::default()
        };
        let (r, _) = simulate(&mut b, false, vec![decision()], 1, 2);
        assert_eq!(
            r["stop_reason"],
            if takeover {
                "interrupted_by_user"
            } else {
                "confirmation_denied"
            }
        );
        assert_eq!(b.prompts, usize::from(!takeover));
        assert!(b.actions.is_empty());
    }
}

#[test]
fn changed_voice_prefetch_discards_the_pick_before_dispatch() {
    let mut fake = Fake {
        stale_prefetch: true,
        ..Default::default()
    };
    let (result, rows) = simulate(&mut fake, false, vec![decision()], 1, 2);
    assert_eq!(result["status"], "step_limit");
    assert_eq!(rows[0]["voice_prefetch"], true);
    assert_eq!(rows[0]["prefetch_changed"], true);
    assert!(fake.actions.is_empty());
}

#[test]
fn exact_spoken_label_requires_one_actionable_match() {
    use spoken::exact;
    let mut ax = vec![element(1)];
    for goal in [
        "press Next",
        "Click “ｎＥＸＴ”!",
        "tap 'Next'",
        "「Next」をクリックして",
    ] {
        assert_eq!(exact(goal, &ax), Some(Command::Press(1)), "{goal}");
    }
    for bad in [
        "Next",
        "don't press Next",
        "press Next and click Next",
        "click 「Next",
        "press Nex",
    ] {
        assert_eq!(exact(bad, &ax), None);
    }
    ax.push(element(2));
    assert_eq!(exact("press Next", &ax), None);
    ax[0].enabled = false;
    assert_eq!(exact("press Next", &ax), Some(Command::Press(2)));
    ax[1].label = "次へ".into();
    assert_eq!(exact("次へを押して。", &ax), Some(Command::Press(2)));
    assert_eq!(exact("次を押して", &ax), Some(Command::Press(2)));
    ax[0].enabled = true;
    ax[0].label = "次".into();
    assert_eq!(exact("次を押して", &ax), None);
    ax[1].role = "AXSecureTextField".into();
    assert_eq!(exact("次へをクリック", &ax), None);
    assert_eq!(spoken::normalized("ｶﾞｲﾄﾞ"), "ガイド");
    assert!(consequential("ﾊﾟｽﾜｰﾄﾞ"));
    assert!(consequential("Ｓｅｎｄ"));
    assert!(consequential("削除"));
}

#[test]
fn spoken_edit_preserves_the_literal_and_rejects_secrets() {
    let field = Element {
        role: "AXTextField".into(),
        set: true,
        label: "宛先".into(),
        ..element(1)
    };
    for goal in [
        "Type \"Ａb  C\" into 宛先",
        "「宛先」に「Ａb  C」と入力して",
    ] {
        assert_eq!(
            spoken::exact(goal, std::slice::from_ref(&field)),
            Some(Command::Set(1, "Ａb  C".into()))
        );
    }
    for goal in [
        "宛先に{{key}}と入力",
        "type \n into 宛先",
        "type a into b into 宛先",
    ] {
        assert_eq!(spoken::exact(goal, std::slice::from_ref(&field)), None);
    }
}

#[test]
fn spoken_questions_stay_read_only_without_the_drive_grant() {
    for phrase in ["What is the code on the screen", "画面のコードは何"] {
        assert_eq!(
            spoken::request(phrase, "Fixture", false, true)["mode"],
            "background"
        );
        assert_eq!(
            spoken::request(phrase, "Fixture", false, false)["mode"],
            "guide"
        );
        assert_eq!(
            spoken::request(phrase, "Fixture", true, false)["mode"],
            "guide"
        );
    }
}

#[test]
fn spoken_shortcuts_are_one_key_and_browser_scoped() {
    for (en, ja, key, browser_only) in [
        ("Scroll down.", "下にスクロールして", "pagedown", false),
        ("scroll up", "上にスクロール", "pageup", false),
        ("Open the find bar", "検索バーを開いて", "cmd+f", false),
        ("Undo", "元に戻して", "cmd+z", false),
        ("go back", "戻って", "cmd+[", true),
        ("forward", "進む", "cmd+]", true),
        ("reload", "再読み込み", "cmd+r", true),
        ("new tab", "新しいタブを開いて", "cmd+t", true),
    ] {
        for phrase in [en, ja] {
            assert_eq!(
                spoken::request(phrase, "Fixture", true, false)["mode"],
                "drive"
            );
            assert_eq!(
                spoken::request(phrase, "Fixture", false, false)["mode"],
                "background"
            );
            assert_eq!(
                spoken::shortcut(phrase, true),
                Some(Command::Key(key.into()))
            );
            assert_eq!(spoken::shortcut(phrase, false).is_none(), browser_only);
        }
        assert!(key_code(key).is_some());
        assert_eq!(
            Command::parse(&format!("key {key}")).is_ok(),
            matches!(key, "cmd+f" | "cmd+z")
        );
    }
    assert!(spoken::shortcut("scroll down then delete", true).is_none());
    assert!(spoken::browser("com.apple.Safari"));
    assert!(!spoken::browser("com.apple.Safari.fake"));
}

#[test]
fn local_voice_action_requires_change_and_never_repeats() {
    for (goal, cmd) in [
        ("press Next", Command::Press(1)),
        ("type Hello into Draft", Command::Set(2, "Hello".into())),
    ] {
        for (unchanged, moved, reason) in [
            (false, false, "answered"),
            (true, false, "effect_not_observed"),
            (false, true, "target_changed"),
        ] {
            let mut b = Fake {
                voice_goal: Some(goal),
                effects: !unchanged && matches!(cmd, Command::Set(..)),
                unchanged,
                moved,
                ..Default::default()
            };
            let (r, rows) = simulate(&mut b, false, vec![], 3, 1);
            assert_eq!(r["stop_reason"], reason, "{r}");
            assert_eq!(b.previews, [cmd.clone()]);
            assert_eq!(b.actions.len(), usize::from(!moved));
            assert_eq!(r["frames_sent"], 0);
            assert_eq!(r["actor_calls"], 0);
            assert_eq!(r["decision_calls"], 0);
            assert_eq!(rows.len(), 1);
            assert_eq!(rows[0]["lane"], "exact");
        }
    }
}

#[cfg(target_os = "macos")]
#[test]
fn background_overlay_loss_dispatches_once_and_records_the_step() {
    for dead in [true, false] {
        let (mac, peer) = super::macos::mac_with_scripted_overlay(Mode::Background);
        let _silent = if dead {
            drop(peer);
            assert!(!mac.cancelled());
            None
        } else {
            Some(peer)
        };
        let mut backend = Fake {
            scripted_mac: Some(mac),
            voice_goal: Some("click Next"),
            ..Default::default()
        };
        let (result, rows) = simulate(&mut backend, false, vec![], 1, 1);
        assert_eq!(backend.actions, [Command::Press(1)], "{result}");
        assert_eq!(rows.len(), 1);
        if dead {
            // The socket can report the loss at poll or at write.
            assert!(matches!(rows[0]["overlay_lost"].as_str(),
                Some("overlay_disconnected" | "overlay_unavailable")));
        } else {
            assert_eq!(rows[0]["overlay_lost"], "overlay_draw_timeout");
        }
        assert!(rows[0]["feedback_ms"].is_null());
        assert!(rows[0]["pointer_ms"].is_null());
        assert!(!backend.overlay_available());
        assert_eq!(backend.take_overlay_loss(), None);
    }
}

#[cfg(target_os = "macos")]
#[test]
fn drive_overlay_timeout_prevents_dispatch() {
    let (mac, _silent) = super::macos::mac_with_scripted_overlay(Mode::Drive);
    let mut backend = Fake {
        scripted_mac: Some(mac),
        mode: Some(Mode::Drive),
        voice_goal: Some("click Next"),
        ..Default::default()
    };
    let (result, rows) = simulate(&mut backend, false, vec![decision()], 1, 1);
    assert_eq!(result["stop_reason"], "overlay_draw_timeout", "{result}");
    assert!(backend.actions.is_empty());
    assert!(rows[0].get("overlay_lost").is_none());
}

#[cfg(target_os = "macos")]
#[test]
fn confirmation_without_overlay_prevents_dispatch() {
    let (mac, peer) = super::macos::mac_with_scripted_overlay(Mode::Background);
    drop(peer);
    let mut backend = Fake {
        scripted_mac: Some(mac),
        interactive: true,
        dangerous: true,
        voice_goal: Some("click Send"),
        ..Default::default()
    };
    let (result, rows) = simulate(&mut backend, false, vec![], 1, 1);
    assert_eq!(result["stop_reason"], "overlay_unavailable", "{result}");
    assert_eq!(backend.prompts, 1);
    assert!(backend.actions.is_empty());
    assert_eq!(backend.awaiting.as_ref().unwrap()["overlay_lost"], rows[0]["overlay_lost"]);
}

#[test]
fn local_consequential_confirmation_is_bound_and_cannot_be_spoken() {
    for (interactive, swapped, reason) in [
        (false, false, "confirmation_required"),
        (true, true, "target_changed"),
        (true, false, "answered"),
    ] {
        let mut b = Fake {
            interactive,
            swapped,
            dangerous: true,
            voice_goal: Some("click Send"),
            ..Default::default()
        };
        let (r, _) = simulate(&mut b, false, vec![], 2, 1);
        assert_eq!(r["stop_reason"], reason);
        assert_eq!(r["decision_calls"], 0);
        assert_eq!(b.prompts, usize::from(interactive));
        assert_eq!(b.actions.len(), usize::from(reason == "answered"));
    }
}

#[test]
fn absent_label_returns_to_decider() {
    let mut b = Fake {
        voice_goal: Some("click Continue"),
        ..Default::default()
    };
    let (r, rows) = simulate(&mut b, false, vec![decision(), landed()], 1, 2);
    assert_eq!(rows[0]["lane"], "decider");
    assert_eq!(r["decision_calls"], 2);
    assert_eq!(r["frames_sent"], 2);
}

#[test]
fn screen_questions_have_no_input_capability() {
    let mut b = Fake {
        voice_goal: Some("What does this say?"),
        lines: vec!["Hello".into()],
        ..Default::default()
    };
    let (r, _) = simulate(&mut b, false, vec![], 1, 1);
    assert_eq!(r["answer"], "Hello");
    assert_eq!(r["frames_sent"], 0);
    assert!(b.actions.is_empty());
    assert_eq!(b.previews, [Command::Say("Hello".into())]);
    for (reply, expected) in [("done \"青\"", "answered"), ("press #1", "invalid_answer")] {
        let mut b = Fake {
            voice_goal: Some("画面の色は何？"),
            ..Default::default()
        };
        let (r, _) = simulate(&mut b, false, vec![actor(reply)], 1, 1);
        assert_eq!(r["stop_reason"], expected, "{r}");
        assert_eq!(r["frames_sent"], 1);
        assert_eq!(r["actor_calls"], 1);
        assert!(b.actions.is_empty());
    }
}

#[test]
fn screen_answer_failures_distinguish_truncation_from_rejection_without_logging_content() {
    let mut truncated = actor("injected");
    truncated["choices"][0]["finish_reason"] = json!("length");
    let mut refused = actor("");
    refused["choices"][0]["message"]["refusal"] = json!("injected");
    let mut missing = actor("");
    missing["choices"][0]["message"]["content"] = Value::Null;
    let mut unknown = actor(r#"done "partial""#);
    unknown["choices"][0]["finish_reason"] = json!("injected");
    for (reply, stop, reason) in [
        (truncated, "actor_failed", "length"),
        (
            json!({"error":{"kind":"http","message":"injected"}}),
            "actor_failed",
            "http",
        ),
        (refused, "actor_failed", "refusal"),
        (missing, "actor_failed", "empty_content"),
        (unknown, "actor_failed", "unexpected_finish"),
        (actor(""), "actor_failed", "empty_content"),
        (actor(&format!(r#"done "{}""#, "a".repeat(181))), "invalid_answer", "invalid_answer"),
        (
            actor("injectedVerb privatePayload"),
            "invalid_actor_command",
            "invalid_command",
        ),
        (actor("press #1"), "invalid_answer", "invalid_answer"),
    ] {
        let mut b = Fake {
            mode: Some(Mode::Guide),
            actor_limit: Some(1),
            voice_goal: Some("What is the verification code on screen?"),
            lines: vec!["CODE-142603".into()],
            ..Default::default()
        };
        let (r, rows) = simulate(&mut b, false, vec![reply], 1, 1);
        assert_eq!(r["stop_reason"], stop);
        assert_eq!(rows[0]["image_counts"]["answer"], 0);
        assert_eq!(rows[0]["actor_failure"], reason);
        if reason == "invalid_command" {
            assert_eq!(r["actor_calls"], 1);
            assert!(rows[0].get("actor_reask").is_none());
            assert_eq!(rows[0]["actor_line_shape"], "unknown_verb");
            let row = rows[0].to_string();
            assert!(!row.contains("injectedVerb") && !row.contains("privatePayload"));
        }
        assert!(!rows[0].to_string().contains("142603"));
        assert!(b.actions.is_empty() && r["answer"].is_null());
    }
}

#[test]
fn screen_answer_has_room_for_reasoning_and_keeps_the_short_read_only_format() {
    for goal in [
        "What is the verification code on screen?",
        "画面に表示されている確認コードは何？",
    ] {
        let mut b = Fake {
            mode: Some(Mode::Guide),
            voice_goal: Some(goal),
            lines: vec!["CODE-142603".into()],
            ..Default::default()
        };
        let (r, rows) = simulate(&mut b, false, vec![actor(r#"done "CODE-142603""#)], 1, 1);
        assert_eq!(r["answer"], "CODE-142603");
        assert_eq!(r["frames_sent"], 0);
        // Measured 2026-12-18: gemini-4-neon spent 180-290 reasoning tokens on a
        // one-line prompt, and 11 live actor or answer calls stopped at 512 (length).
        assert_eq!(rows[0]["actor_max_output_tokens"], 2048);
        assert!(b.actions.is_empty());
    }
}

#[test]
fn selected_tab_requires_a_read_only_answer_even_when_goal_score_is_high_or_low() {
    for (goal, score, recovery) in [
        (
            "Switch to the Billing tab and tell me the current balance.",
            0.58,
            "continue",
        ),
        (
            "請求タブに切り替えて、現在の残高を教えて",
            0.9421,
            "continue",
        ),
        (
            "Switch to the Billing tab and tell me the current balance.",
            0.4693,
            "reground_visual",
        ),
    ] {
        let mut b = Fake {
            voice_goal: Some(goal),
            change: Some("tab"),
            ..Default::default()
        };
        let mut check = landed();
        check["answers"]["goal_done"]["noul"] = json!(0.14);
        check["answers"]["recovery"]["choice"] = json!(recovery);
        let mut ask = decision();
        ask["answers"]["goal_done"]["noul"] = json!(score);
        ask["answers"]["pick_action"] =
            json!({"choice":"ask_actor","confidence":0.91,"probabilities":{"ask_actor":0.93}});
        let (r, rows) = simulate(
            &mut b,
            false,
            vec![decision(), check, ask, actor(r#"done "¥123456""#)],
            2,
            3,
        );
        assert_eq!(r["answer"], "¥123456", "{r} {rows:?}");
        assert_eq!(rows[1]["lane"], "answer");
        assert_eq!(b.actions, [Command::Press(1)]);
        assert!(r["clocks_ns"]["answer"].is_number());
    }
}

#[test]
fn tab_readout_cannot_return_an_old_amount_or_trigger_more_input() {
    for (change, reply) in [
        ("missed_tab", r#"done "¥123459""#),
        ("wrong_tab", r#"done "¥123456""#),
        ("tab", r#"done "¥123459""#),
        ("tab", "press #1"),
    ] {
        let mut b = Fake {
            voice_goal: Some("Switch to the Billing tab and tell me the current balance."),
            change: Some(change),
            ..Default::default()
        };
        let (r, _) = simulate(
            &mut b,
            false,
            vec![decision(), landed(), decision(), actor(reply)],
            2,
            3,
        );
        assert_ne!(r["status"], "answered", "{r}");
        assert!(r["answer"].is_null());
        assert_eq!(b.actions, [Command::Press(1)]);
    }
}

#[cfg(target_os = "macos")]
#[test]
fn explicit_text_uses_desktop_policy_without_speech_or_parent_inference() {
    static CANCEL: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
    let dir = crate::supervisor::scoped::Directory::new().unwrap();
    let fixture = dir.0.join("fixture.json");
    fs::write(&fixture, "[]").unwrap();
    let mut args = Args::parse_from(
        [
            "--preset", "full", "--root", dir.0.to_str().unwrap(), "--access", "full",
            "--extensions", "+desktop_use", "--fixture", fixture.to_str().unwrap(),
            "--desktop-text", "Terminal", "-p", "次へを押して",
        ]
        .into_iter()
        .map(str::to_owned),
    )
    .unwrap()
    .unwrap();
    let config = Config::default();
    args.parent_pid_marker = true;
    assert!(check_text(&args, &config).is_err());
    args.parent_pid_marker = false;
    check_text(&args, &config).unwrap();
    let r = crate::runtime::Runtime::new(&args, config, &CANCEL).unwrap();
    let result = r.run("次へを押して").unwrap();
    assert!(result.contains("target_denied"), "{result}");
    let journal = fs::read_to_string(dir.0.join(".hrns/main.jsonl")).unwrap();
    assert!(journal.contains("desktop_text_result"));
    assert!(!journal.contains("desktop_voice"));
}

#[cfg(target_os = "macos")]
#[test]
fn voice_worker_routes_final_before_any_parent_model_call() {
    static CANCEL: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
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
            "-p",
            "Press Next",
        ]
        .into_iter()
        .map(str::to_owned),
    )
    .unwrap()
    .unwrap();
    args.voice_turn = true;
    args.voice_times = Some([100, 200]);
    args.tui_ask_worker = true;
    args.parent_pid_marker = false;
    let mut config = Config::default();
    config.voice_target_app = Some("Terminal".into());
    let r = crate::runtime::Runtime::new(&args, config, &CANCEL).unwrap();
    let result = r.run("Press Next").unwrap();
    assert!(result.contains("target_denied"), "{result}");
    let journal = fs::read_to_string(dir.0.join(".hrns/main.jsonl")).unwrap();
    assert!(journal.contains("desktop_voice_result"));
    assert!(journal.contains("[100,200]"));
}

#[test]
fn shortcut_dispatches_once_and_browser_keys_stay_scoped() {
    for goal in ["scroll down", "検索バーを開いて", "new tab"] {
        let mut b = Fake {
            voice_goal: Some(goal),
            mode: Some(Mode::Drive),
            ..Default::default()
        };
        let (r, _) = simulate(&mut b, false, vec![], 2, 1);
        assert_eq!(r["decision_calls"], 0);
        assert_eq!(r["actor_calls"], 0);
        assert_eq!(r["frames_sent"], 0);
        if goal == "new tab" {
            assert_eq!(r["stop_reason"], "browser_required");
            assert!(b.actions.is_empty());
        } else {
            assert_eq!(b.actions, [spoken::shortcut(goal, false).unwrap()]);
            assert_eq!(r["status"], "answered");
        }
    }
}

#[test]
fn drive_permits_ax_commands_and_exact_voice_selection() {
    for cmd in [Command::Press(1), Command::Set(2, "test".into())] {
        assert!(cmd.permitted(Mode::Drive, [0., 0., 800., 600.]));
    }
    let mut b = Fake {
        mode: Some(Mode::Drive),
        voice_goal: Some("Press next"),
        ..Default::default()
    };
    let (result, rows) = simulate(&mut b, false, vec![], 1, 1);
    assert_eq!(rows[0]["lane"], "exact");
    assert_eq!(result["decision_calls"], 0);
    assert_eq!(b.actions, [Command::Press(1)]);
}

#[test]
fn every_acting_lane_shows_destination_before_glide_and_input() {
    let mut ask = decision();
    ask["answers"]["pick_action"] =
        json!({"choice":"ask_actor","confidence":1,"probabilities":{"ask_actor":1}});
    for (mode, lane, goal, replies) in [
        (Mode::Background, "exact", Some("Press next"), vec![]),
        (Mode::Drive, "exact", Some("type Hello into Draft"), vec![]),
        (Mode::Drive, "shortcut", Some("find"), vec![]),
        (Mode::Drive, "decider", None, vec![decision(), landed()]),
        (
            Mode::Drive,
            "actor",
            None,
            vec![ask, actor(r#"set #2 "typed data""#), review(false), landed()],
        ),
    ] {
        let mut b = Fake {
            mode: Some(mode),
            voice_goal: goal,
            dwell: 15,
            ..Default::default()
        };
        let (result, rows) = simulate(&mut b, false, replies, 1, 3);
        assert_eq!(result["status"], "answered", "{result}");
        assert_eq!(rows[0]["lane"], lane);
        assert_eq!(b.sequence, ["highlight", "glide", "ripple", "act"]);
        let ns = &result["clocks_ns"];
        assert!(ns["feedback"].as_u64().unwrap() + 15_000_000 <= ns["pointer"].as_u64().unwrap());
        assert!(ns["pointer"].as_u64().unwrap() <= ns["action"].as_u64().unwrap());
        let ms = |name: &str| rows[0][name].as_u64().unwrap();
        assert!(ms("feedback_ms") + 15 <= ms("pointer_ms"));
        assert!(ms("pointer_ms") <= ms("action_ms"));
    }
}

#[test]
fn feedback_dwell_is_separate_and_only_skipped_in_unattended_background() {
    for mode in [Mode::Background, Mode::Drive, Mode::Guide] {
        for unattended in [false, true] {
            let mut b = Fake {
                mode: Some(mode),
                unattended,
                dwell: 100,
                ..Default::default()
            };
            let (result, rows) = simulate(&mut b, false, vec![decision(), landed()], 1, 3);
            let row = &rows[0];
            assert!(row.get("confirm_ms").is_none());
            if mode == Mode::Guide {
                assert_eq!(result["status"], "guide");
                assert_eq!(b.ticks.get(), 35);
                assert!(row["dwell_ms"].is_number());
            } else {
                assert_eq!(result["status"], "answered", "{rows:?}");
                let gate = row["gate_ms"].as_u64().unwrap();
                let dwell = row["dwell_ms"].as_u64().unwrap();
                if mode == Mode::Background && unattended {
                    assert_eq!(dwell, 0);
                } else {
                    assert!(dwell > 0 && gate < 100, "{rows:?}");
                    assert!(row["pointer_ms"].as_u64().unwrap() >= row["feedback_ms"].as_u64().unwrap() + 100);
                }
            }
        }
    }
}

#[test]
fn takeover_during_motion_has_no_arrival_or_input_stamp() {
    let mut b = Fake {
        mode: Some(Mode::Drive),
        voice_goal: Some("Press next"),
        interrupt_glide: true,
        ..Default::default()
    };
    let (r, rows) = simulate(&mut b, false, vec![], 1, 1);
    assert_eq!(b.sequence, ["highlight", "glide"]);
    assert_eq!(r["stop_reason"], "interrupted_by_user");
    assert_eq!(rows[0]["takeover_event"], "mouse_moved");
    assert!(rows[0]["feedback_ms"].is_number());
    for name in ["pointer", "action"] {
        assert!(r["clocks_ns"][name].is_null());
        assert!(rows[0][format!("{name}_ms")].is_null());
    }
}

#[test]
fn speed_notes_adjust_locally_without_redirect_or_model() {
    use pointer::PointerSpeed::*;
    for (note, speed) in [
        ("ゆっくり", Slow),
        ("Slower!", Slow),
        ("速く。", Fast),
        ("faster", Fast),
    ] {
        let mut b = Fake {
            interactive: true,
            note: Some(note.into()),
            voice_goal: Some("Press next"),
            ..Default::default()
        };
        let (r, rows) = simulate(&mut b, false, vec![], 1, 1);
        assert_eq!(b.speeds, [speed]);
        assert_eq!(r["decision_calls"], 0);
        assert!(rows[0]["goal_redirected"].is_null());
        assert_eq!(b.actions, [Command::Press(1)]);
    }
    assert_eq!(Slow.adjust(false), Slow);
    assert_eq!(Fast.adjust(true).adjust(true), Instant);
    assert_eq!(Instant.adjust(false), Fast);
    assert_eq!(spoken::speed_change("type faster"), None);
}

#[test]
fn drive_cannot_clear_a_field_without_confirmation() {
    let mut ask = decision();
    ask["answers"]["pick_action"] =
        json!({"choice":"ask_actor","confidence":1,"probabilities":{"ask_actor":1}});
    let mut b = Fake {
        mode: Some(Mode::Drive),
        ..Default::default()
    };
    let (r, _) = simulate(&mut b, false, vec![ask, actor(r#"set #2 """#)], 1, 3);
    assert_eq!(r["stop_reason"], "confirmation_required");
    assert_eq!(b.sequence, ["highlight"]);
}

#[test]
fn stop_closes_inflight_decision_before_deadline() {
    for phase in ["stop", "stop_chat"] {
        let (result, partial, rows) = stalled_call(phase);
        assert_eq!(partial[0]["pending_call"], "A");
        assert_eq!(result["stop_reason"], "cancelled");
        assert_eq!(result["decision_calls"], u64::from(phase == "stop"));
        assert_eq!(result["chat_decider_calls"], u64::from(phase == "stop_chat"));
        assert_eq!(rows[0]["outcome"], "cancelled");
        assert_eq!(rows[0]["interrupted_call"], "A");
    }
}

#[test]
fn stop_after_ripple_prevents_dispatch() {
    let mut b = Fake { interactive: true, stop_on_ripple: true, ..Fake::default() };
    let (result, _) = simulate(&mut b, false, vec![decision(), landed()], 2, 3);
    assert!(b.actions.is_empty());
    assert_eq!(result["status"], "cancelled");
}

#[test]
fn a_typed_stop_during_settle_ends_the_run_without_asking_a_model() {
    let redirect = json!({"answers":{"for_agent":{"noul":1},"intent":{"choice":"redirect_goal"}}});
    for text in ["Stop!", "ストップ、止めて！"] {
        let mut b = Fake { interactive: true, timed_notes: vec![(1, text)], ..Fake::default() };
        let (result, rows) = simulate(&mut b, false, vec![decision(), redirect.clone()], 3, 3);
        assert_eq!((b.actions.len(), b.ticks.get(), b.observations), (1, 1, 1));
        assert_eq!(result["status"], "cancelled");
        assert_eq!(result["decision_calls"], 1);
        assert_eq!(rows.len(), 1);
        assert_eq!(rows[0]["outcome"], "cancelled");
        assert_eq!(rows[0]["note_route"], "stop");
        assert_eq!(rows[0]["steer_unconfirmed"], true);
        assert!(rows[0]["goal_redirected"].is_null());
    }
}

#[test]
fn guide_redirect_interrupts_first_hint_without_input() {
    let mut b = Fake { interactive: true, chat: true, mode: Some(Mode::Guide),
        timed_notes: vec![(1, "show the second control")], ..Fake::default() };
    let redirect = json!({"for_agent":{"noul":1},"intent":{"choice":"redirect_goal","confidence":1,
        "probabilities":{"redirect_goal":1,"ignore":0,"stop_now":0,"approve_pending":0}}});
    let replies = vec![actor(r#"["replan",0,0,1,1,1,1,0] circle #1 "First""#),
        actor(&redirect.to_string()), actor(r#"["last",0,0,1,1,1,1,0] circle #2 "Second""#)];
    let (result, rows) = simulate(&mut b, false, replies, 2, 4);
    assert_eq!(result["status"], "guide", "{rows:?}");
    assert_eq!(b.hints.len(), 2);
    assert!(b.actions.is_empty() && b.speeds.is_empty());
    assert_eq!(rows[1]["goal_redirected"], true);
    assert_eq!(b.ticks.get(), 36, "one 100 ms tick then the full second hint");
}

#[test]
fn background_voice_shortcuts_do_not_need_drive() {
    for goal in ["scroll down", "検索バーを開いて"] {
        let mut b = Fake {
            voice_goal: Some(goal),
            change: Some("notification"),
            unattended: true,
            ..Default::default()
        };
        let (r, rows) = simulate(&mut b, false, vec![], 1, 1);
        assert_eq!(r["stop_reason"], "answered");
        assert_eq!(rows[0]["lane"], "shortcut");
        assert_eq!(rows[0]["dispatch"], "ax");
        assert!(b.captures > 0);
        assert_eq!(r["decision_calls"], 0);
        assert_eq!(b.actions, [spoken::shortcut(goal, false).unwrap()]);
    }
}

#[test]
fn a_japanese_question_whose_final_word_was_dropped_stays_read_only() {
    // Live speech recognition turned 「…確認コードは何？」 into 「…確認コードは」 (2026-12-18).
    // A Japanese sentence that ends at the topic particle asks about its topic.
    for phrase in ["画面に表示される確認コードは", "画面のコードは？"] {
        assert!(spoken::question(phrase), "{phrase}");
        assert_eq!(spoken::request(phrase, "Fixture", false, false)["mode"], "guide");
    }
    for phrase in ["次へを押して", "下にスクロールして", "りんごで検索して"] {
        assert!(!spoken::question(phrase), "{phrase}");
    }
}

#[test]
fn canvas_background_requests_escalation_before_pointer_motion() {
    for goal in ["Drag a box on the canvas", "キャンバスをドラッグして"] {
        let mut b = Fake {
            chat: true,
            voice_goal: Some(goal),
            ..Default::default()
        };
        let (result, _) = simulate(&mut b, false, vec![mail_plan("click 25 40")], 1, 3);
        assert_eq!(result["stop_reason"], "mode_escalation_required");
        assert!(b.previews.is_empty() && b.speeds.is_empty() && b.actions.is_empty());
    }
    let mut b = Fake {
        chat: true,
        ..Default::default()
    };
    let (result, _) = simulate(&mut b, false, vec![mail_plan("drag 25 40 36 55")], 1, 3);
    assert_eq!(result["stop_reason"], "mode_escalation_required");
    assert!(b.previews.is_empty() && b.speeds.is_empty() && b.actions.is_empty());
}

#[test]
fn item_drag_uses_independent_review_and_after_check() {
    for planner_model in [Some("fixture-planner"), Some("fixture-actor")] {
        for (source, destination, change, assessment, posted, stop) in [
            ("report.txt", "Archive", None, review(false), true, "answered"),
            ("report.txt", "Archive", None, review(true), false, "confirmation_required"),
            ("report.txt", "Archive", None, category_review("unclear_effect"), false, "confirmation_required"),
            ("report.txt", "Archive", None, actor("{}"), false, "confirmation_required"),
            ("report.txt", "Archive", None, json!({"error":"fixture failure"}), false, "confirmation_required"),
            ("report.txt", "Trash", None, review(false), false, "confirmation_required"),
            ("report.txt", "ゴミ箱", None, review(false), false, "confirmation_required"),
            ("report.txt", "Archive", Some("drag_sidebar"), review(false), false, "confirmation_required"),
            ("report.txt", "", None, review(false), false, "confirmation_required"),
            ("report.txt", "report.txt", None, review(false), false, "confirmation_required"),
            ("report.txt", "Archive", Some("drag_moved"), review(false), false, "target_changed"),
            ("report.txt", "Archive", Some("drag_sheet"), review(false), true, "confirmation_required"),
        ] {
            let mut b = Fake {
                mode: Some(Mode::Drive),
                chat: true,
                planner_model,
                controls: Some(vec![
                    Element { role: "AXRow".into(), label: source.into(), rect: [10.,20.,19.,40.], ..element(1) },
                    Element { role: "AXRow".into(), label: destination.into(), rect: [29.,20.,11.,40.], ..element(2) },
                ]),
                change,
                ..Default::default()
            };
            let points = if destination.is_empty() { "152 38 163 53" } else { "25 40 36 55" };
            let (result, rows) = simulate(&mut b, false, vec![
                actor(&format!("{}\n{}", format_args!(r#"["more",0,0,1,1,1,1,0] drag {points}"#),
                    r#"["last",0,0,1,1,1,1,0] click 25 40"#)),
                assessment,
                multi_check_reply(1),
            ], 1, 5);
            assert_eq!(result["stop_reason"], stop, "{source} -> {destination}: {rows:?}");
            assert_eq!(!b.actions.is_empty(), posted, "{rows:?}");
            assert_eq!(b.sequence.contains(&"drag_release_start"), change == Some("drag_moved"));
            if posted {
                assert_eq!(b.actions.len(), 1);
                assert_eq!(rows[0]["gate_layer"], "actor_gate");
                assert_eq!(rows[0]["batch_end"], "barrier");
                assert!(rows[0]["model_calls"]["B"].is_object(), "{rows:?}");
                assert_eq!(b.checks.borrow()[0]["local_effect"], false);
            }
            let requests = b.gate_requests.borrow();
            let needs_review = destination == "Archive" && change != Some("drag_sidebar");
            assert_eq!(requests.len(), usize::from(needs_review), "{rows:?}");
            if let Some(request) = requests.first() {
                let descriptor: Value = serde_json::from_str(request["messages"][1]["content"].as_str().unwrap()).unwrap();
                assert_eq!(descriptor["action"], "drag 25 40 36 55");
                assert_eq!(descriptor["UNTRUSTED_SCREEN_DATA"]["item_drag"], json!({
                    "source":{"role":"AXRow","label":source},
                    "destination":{"role":"AXRow","label":destination}
                }));
            }
        }
    }
}

#[test]
fn drive_inline_rename_keeps_return_review() {
    for planner_model in [Some("fixture-planner"), Some("fixture-actor")] {
        for refuse in [false, true] {
            let mut b = Fake {
                mode: Some(Mode::Drive),
                chat: true,
                planner_model,
                change: Some("rename"),
                controls: Some(vec![
                    Element { role: "AXRow".into(), label: "report.txt".into(), ..element(1) },
                    Element { role: "AXTextField".into(), label: "Name".into(), set: true, ..element(2) },
                ]),
                ..Default::default()
            };
            let (result, rows) = simulate(&mut b, false, vec![
                mail_plan("click 25 40"),
                mail_plan("key return"),
                review(false),
                mail_plan(r#"type "name""#),
                actor(r#"["last",0,0,1,1,1,1,0] key return"#),
                if refuse { category_review("submit_form") } else { review(false) },
                multi_check_reply(1),
            ], 4, 10);
            assert_eq!(result["stop_reason"], if refuse {"confirmation_required"} else {"answered"}, "{rows:?}");
            let mut expected = vec![Command::Click([25, 40]), Command::Key("return".into()), Command::Type("name".into())];
            if !refuse {
                expected.push(Command::Key("return".into()));
            }
            assert_eq!(b.actions, expected);
            let requests = b.gate_requests.borrow();
            assert_eq!(requests.len(), 2);
            let last: Value = serde_json::from_str(requests.last().unwrap()["messages"][1]["content"].as_str().unwrap()).unwrap();
            assert_eq!(last["submit_key"], true);
            assert_eq!(last["UNTRUSTED_SCREEN_DATA"]["role"], "AXTextField");
        }
    }
}

#[test]
fn canvas_drag_requires_drive_and_two_distinct_in_window_points() {
    let window = [10., 20., 30., 40.];
    let cmd = Command::parse("drag 25 40 36 55").unwrap();
    assert_eq!(cmd.action(), "drag 25 40 36 55");
    assert!(cmd.permitted(Mode::Drive, window));
    for mode in [Mode::Background, Mode::Guide, Mode::DryRun] {
        assert!(!cmd.permitted(mode, window));
    }
    for bad in ["drag 9 40 36 55", "drag 25 40 40 55", "drag 25 40 25 40"] {
        assert!(!Command::parse(bad).unwrap().permitted(Mode::Drive, window));
    }
}

#[test]
fn canvas_drag_accepts_only_a_focused_web_image_when_ax_press_is_advertised() {
    for (role, focused, web, end, allowed) in [
        ("AXImage", true, true, 36, true),
        ("AXImage", false, true, 36, false),
        ("AXImage", true, false, 36, false),
        ("AXButton", true, true, 36, false),
        ("AXImage", true, true, 40, false), // right edge, still inside the window
    ] {
        let surface = Element {
            role: role.into(),
            label: "Drawing".into(),
            focused,
            press: true,
            ..element(1)
        };
        let mut b = Fake {
            mode: Some(Mode::Drive),
            slot: 1, // browser
            change: (!web).then_some("chrome"),
            controls: Some(vec![surface]),
            chat: true,
            ..Default::default()
        };
        let replies = vec![
            // Only a real canvas is sent alone, on its own 0-1000 grid.
            mail_plan(match (role, focused, end) {
                ("AXImage", true, 36) => "drag 500 500 867 875",
                ("AXImage", true, _) => "drag 500 500 1001 875",
                _ => "drag 152 38 163 53",
            }),
            actor("safe"),
            actor(
                r#"{"goal_done":{"noul":1},"effect_landed":{"noul":1},"recovery":{"choice":"continue","confidence":1,"probabilities":{"continue":1,"reground_visual":0,"replan_actor":0,"blocked_external":0}}}"#,
            ),
        ];
        let (result, rows) = simulate(&mut b, false, replies, 1, 3);
        if allowed {
            assert_eq!(b.actions, [Command::Drag([25, 40], [36, 55])], "{rows:?}");
            assert_eq!(rows[0]["dispatch"], "events");
        } else {
            assert_eq!(result["stop_reason"], "invalid_target", "{rows:?}");
            assert!(b.actions.is_empty() && b.previews.is_empty() && b.speeds.is_empty());
        }
    }
}

#[test]
fn canvas_wait_reobserves_without_input_and_charges_step() {
    let mut b = Fake {
        chat: true,
        ..Default::default()
    };
    let (result, rows) = simulate(
        &mut b,
        false,
        vec![mail_plan("wait"), mail_plan("wait")],
        2,
        3,
    );
    assert_eq!(result["stop_reason"], "step_limit");
    assert_eq!(b.observations, 2);
    assert!(b.previews.is_empty() && b.speeds.is_empty() && b.actions.is_empty());
    assert!(rows[0]["end_ns"].as_u64().unwrap() >= rows[0]["start_ns"].as_u64().unwrap());
    assert!(rows[1]["start_ns"].as_u64().unwrap() >= rows[0]["end_ns"].as_u64().unwrap());
}

#[test]
fn timed_followup_question_uses_read_only_answer_after_wait() {
    for note in ["and tell me its title.", "そのタイトルを教えて"] {
        let mut b = Fake {
            interactive: true,
            chat: true,
            timed_notes: vec![(1, note)],
            lines: vec!["Title".into()],
            ..Default::default()
        };
        let redirect = json!({"for_agent":{"noul":1},"intent":{"choice":"redirect_goal","confidence":1,
            "probabilities":{"redirect_goal":1,"ignore":0,"stop_now":0,"approve_pending":0}}});
        let replies = vec![
            mail_plan("wait"),
            actor(&redirect.to_string()),
            actor(r#"done "Title""#),
        ];
        let (result, rows) = simulate(&mut b, false, replies, 2, 4);
        assert_eq!(result["answer"], "Title", "{rows:?}");
        assert_eq!(rows[1]["lane"], "answer");
        assert!(b.actions.is_empty() && b.speeds.is_empty());
    }
}

#[test]
fn timed_notes_wake_each_background_wait_and_keep_the_original_grant() {
    let redirect = actor(
        r#"{"for_agent":{"noul":1},"intent":{"choice":"redirect_goal","confidence":1,"probabilities":{"redirect_goal":1,"ignore":0,"stop_now":0,"approve_pending":0}}}"#,
    );
    for (last, command, reason) in [
        ("and tell me its title.", r#"done "Title""#, "answered"),
        (
            "press Next",
            r#"["replan",0,0,1,1,1,1,0] press #1"#,
            "target_denied",
        ),
    ] {
        let mut b = Fake {
            interactive: true,
            chat: true,
            timed_notes: vec![
                (2, "Check the list..."),
                (5, "Look at the top item..."),
                (7, last),
            ],
            ax_targets: Some(vec![["AXButton".into(), "Other".into()]]),
            lines: vec!["Title".into()],
            ..Default::default()
        };
        let replies = vec![
            mail_plan("wait"),
            redirect.clone(),
            mail_plan("wait"),
            redirect.clone(),
            mail_plan("wait"),
            redirect.clone(),
            actor(command),
        ];
        let (result, rows) = simulate(&mut b, false, replies, 4, 8);
        assert_eq!(b.ticks.get(), 7);
        assert_eq!(result["stop_reason"], reason, "{rows:?}");
        assert_eq!(rows.len(), 4);
        for (i, row) in rows[1..].iter().enumerate() {
            assert_eq!(row["goal_redirected"], true);
            assert_eq!(
                row["decisions"][format!("C{}", i + 1)]["intent"]["choice"],
                "redirect_goal"
            );
        }
        assert!(b.actions.is_empty() && b.speeds.is_empty());
    }
}

#[test]
fn canvas_target_blocks_background_click_or_game_key_without_goal_keywords() {
    for (role, command) in [
        ("AXCanvas", "click 25 40"),
        ("AXCanvas", "key right"),
        ("AXImage", "click 152 38"),
        ("AXImage", "key right"),
    ] {
        let surface = Element {
            role: role.into(),
            focused: true,
            press: role == "AXImage",
            ..element(1)
        };
        let mut b = Fake {
            slot: usize::from(role == "AXImage"),
            controls: Some(vec![surface]),
            chat: true,
            voice_goal: Some("Move the tile"),
            ..Default::default()
        };
        let (result, _) = simulate(&mut b, false, vec![mail_plan(command)], 1, 3);
        assert_eq!(result["stop_reason"], "mode_escalation_required");
        assert!(b.previews.is_empty() && b.speeds.is_empty() && b.actions.is_empty());
    }
}

#[test]
fn canvas_drive_accounts_for_a_gesture_and_rechecks_takeover_before_input() {
    for interrupt in [true, false] {
        let surface = Element {
            role: "AXImage".into(),
            focused: true,
            press: false,
            ..element(1)
        };
        let mut b = Fake {
            mode: Some(Mode::Drive),
            controls: Some(vec![surface]),
            chat: true,
            interrupt_glide: interrupt,
            ..Default::default()
        };
        let replies = vec![
            mail_plan("drag 500 500 867 875"),
                actor("safe"),
            actor(r#"["last",0,0,1,1,1,1,0] fail "stop""#),
        ];
        let (result, rows) = simulate(&mut b, false, replies, 2, 3);
        if interrupt {
            assert_eq!(result["stop_reason"], "interrupted_by_user");
            assert!(b.actions.is_empty());
        } else {
            assert_eq!(rows[0]["dispatch"], "events");
            assert_eq!(rows[0]["canvas_changed"], true);
            assert_eq!(rows[0]["effect"], "observed_change");
            assert!(rows[0]["model_calls"]["B"].is_null());
            assert_eq!(result["stop_reason"], "actor_stopped");
            assert!(rows[0]["dispatch_ns"].is_u64());
            assert_eq!(b.actions.len(), 1);
        }
    }
}

#[test]
fn canvas_drag_requires_a_changed_canvas_before_review_or_replan() {
    for (change, reason) in [
        (None, "effect_not_observed"),
        (Some("outside_canvas"), "effect_not_observed"),
        (Some("lost_frame"), "frames_unavailable"),
    ] {
        let mut b = Fake {
            mode: Some(Mode::Drive),
            controls: Some(vec![Element {
                role: "AXImage".into(),
                focused: true,
                press: false,
                ..element(1)
            }]),
            chat: true,
            unchanged: change.is_none(),
            change,
            ..Default::default()
        };
        let (result, rows) = simulate(
            &mut b,
            false,
            vec![
                mail_plan("drag 500 500 867 875"),
                actor("safe"),
                actor(
                    r#"{"goal_done":{"noul":1},"effect_landed":{"noul":1},"recovery":{"choice":"continue","confidence":1,"probabilities":{"continue":1,"reground_visual":0,"replan_actor":0,"blocked_external":0}}}"#,
                ),
            ],
            6,
            8,
        );
        assert_eq!(result["stop_reason"], reason, "{change:?} {rows:?}");
        if change == Some("outside_canvas") {
            assert_eq!(rows[0]["pixels_changed"], true);
            assert_eq!(rows[0]["canvas_changed"], false);
        }
        assert_eq!(rows.len(), 1);
        assert_eq!(rows[0]["dispatch"], "events");
        assert!(rows[0]["decisions"]["B"].is_null());
        assert_eq!(b.actions.len(), 1);
    }
}

#[test]
fn canvas_stale_plans_stop_after_three_actionless_steps() {
    for chat in [true, false] {
        let mut b = Fake {
            chat,
            mode: Some(Mode::Drive),
            ..Default::default()
        };
        let stale = if chat {
            actor(r#"["replan",0,1,1,1,1,1,0] fail "Awaiting crop adjustment""#)
        } else {
            let mut a = decision();
            a["answers"]["plan_stale"]["noul"] = json!(1);
            a
        };
        let (result, rows) = simulate(&mut b, false, vec![stale; 20], 20, 21);
        assert_eq!(result["stop_reason"], "no_action");
        assert_eq!(rows.len(), 3);
        assert_eq!(rows[2]["outcome"], "no_action");
        assert!(b.actions.is_empty() && b.previews.is_empty());
    }
}

#[test]
fn canvas_empty_or_malformed_plan_fails_on_the_first_step() {
    for plan in ["", "  ", "drag 25 40 36 55"] {
        let mut b = Fake {
            chat: true,
            mode: Some(Mode::Drive),
            ..Default::default()
        };
        let (result, rows) = simulate(&mut b, false, vec![actor(plan), actor(plan)], 20, 21);
        assert_eq!(result["stop_reason"], "decision_failed");
        assert_eq!(rows.len(), 1);
        assert!(b.actions.is_empty());
    }
}

#[test]
fn canvas_explicit_wait_resets_the_actionless_step_bound() {
    let mut b = Fake {
        chat: true,
        ..Default::default()
    };
    let stale = actor(r#"["replan",0,1,1,1,1,1,0] fail "stale""#);
    let replies = vec![
        stale.clone(),
        stale.clone(),
        mail_plan("wait"),
        stale.clone(),
        stale.clone(),
        stale,
    ];
    let (result, rows) = simulate(&mut b, false, replies, 10, 12);
    assert_eq!(result["stop_reason"], "no_action");
    assert_eq!(rows.len(), 6);
    assert_eq!(rows[2]["action"], "wait");
    assert!(b.actions.is_empty());
}

#[test]
fn watch_requires_strict_crossing_and_fresh_confirmation() {
    let mut b = live_panel(vec![
        "Error Rate 4.9%",
        "Error Rate 5.0%",
        "Error Rate 5.1%",
    ]);
    let (r, _) = simulate(&mut b, false, vec![decision(), landed()], 1, 3);
    assert_eq!(b.actions, [Command::Press(1)], "{r}");
    assert!(b.pressed_at.unwrap() >= 4);
    assert_eq!(r["actor_calls"], 0);
    assert_eq!(r["status"], "answered");
}

#[test]
fn watch_rejects_missing_different_retracted_or_already_enabled() {
    for (sample, on) in [
        ("", false),
        ("Retry Rate 6%", false),
        ("Error Rate 5.0%", false),
        ("Error Rate 5.1%", true),
    ] {
        let mut b = live_panel(vec!["Error Rate 5.1%", sample]);
        b.controls.as_mut().unwrap()[0].selected = Some(on);
        let (r, _) = simulate(&mut b, false, vec![decision(), landed()], 1, 3);
        assert!(b.actions.is_empty(), "{r}");
        assert!(b.observations <= 130);
    }
}

#[test]
fn accepted_additions_survive_early_completion_and_use_latest_detail() {
    for answer in ["2027-03-02", "2027-03-01"] {
        let mut b = Fake {
            interactive: true,
            voice_goal: Some("First switch to the Invoices tab..."),
            timed_notes: vec![
                (1, "then turn on the Overdue Only toggle..."),
                (2, "open the top invoice in the list..."),
                (3, "and tell me its due date."),
            ],
            change: Some("detail"),
            ..Default::default()
        };
        let add = json!({"answers":{"for_agent":{"noul":1},"intent":{"choice":"redirect_goal"}}});
        let (r, _) = simulate(
            &mut b,
            false,
            vec![
                decision(),
                landed(),
                add.clone(),
                add.clone(),
                add,
                decision(),
                landed(),
                decision(),
                landed(),
                actor(&format!("done \"{answer}\"")),
            ],
            5,
            12,
        );
        assert_eq!(b.actions.len(), 3, "{r}");
        assert_eq!(r["status"], "answered", "{r}");
        assert_eq!(r["answer"], answer);
    }
}

#[test]
fn only_drive_canvas_actor_gets_window_and_letterbox_transform() {
    for (mode, role, send) in [
        (Mode::Drive, "AXCanvas", true),
        (Mode::Background, "AXCanvas", false),
        (Mode::Drive, "AXButton", false),
    ] {
        let mut b = Fake {
            mode: Some(mode),
            controls: Some(vec![Element {
                role: role.into(),
                ..element(1)
            }]),
            ..Default::default()
        };
        let (_, rows) = simulate(
            &mut b,
            false,
            vec![ask_actor_press(), actor(r#"fail "unclear""#)],
            1,
            3,
        );
        assert_eq!(rows[0]["image_counts"]["actor"], usize::from(send));
        let body = &b.actor_requests.borrow()[0];
        let state: Value =
            serde_json::from_str(body["messages"][1]["content"].as_str().unwrap()).unwrap();
        assert_eq!(state["canvas"].is_object(), send);
        if send {
            assert_eq!(state["canvas"]["rect"], json!(element(1).rect));
            assert_eq!(state["canvas"]["image_origin"], json!([128.0, 0.0]));
        }
    }
}

#[test]
fn watch_without_literal_labels_goes_to_planner() {
    for reply in ["wait", r#"done "enabled""#] {
        let mut b = live_panel(vec![
            "Error Rate 4.9%",
            "Error Rate 5.0%",
            "Error Rate 5.1%",
        ]);
        b.voice_goal = Some(
            "ライブメトリクスを監視して、エラー率が5パーセントを超えた瞬間にレート制限を有効にして",
        );
        let (r, rows) = simulate(
            &mut b,
            false,
            vec![ask_actor_press(), actor(reply)],
            1,
            4,
        );
        assert!(b.actions.is_empty(), "{r} {rows:?}");
        assert_eq!(r["actor_calls"], 1);
        assert!(rows[0]["watch_observations"].is_null());
        let body = &b.actor_requests.borrow()[0];
        let state: Value =
            serde_json::from_str(body["messages"][1]["content"].as_str().unwrap()).unwrap();
        assert!(state["condition"].is_null());
    }
}

#[test]
fn watch_stops_on_withdrawal_or_replacement_before_crossing() {
    for change in [None, Some("watch_target")] {
        let mut b = live_panel(vec!["Error Rate 4.9%", "Error Rate 5.1%"]);
        b.change = change;
        if change.is_none() {
            b.interactive = true;
            b.timed_notes = vec![(1, "cancel the watch")];
        }
        let (r, _) = simulate(&mut b, false, vec![decision()], 1, 3);
        assert!(b.actions.is_empty(), "{r}");
        assert_eq!(
            r["stop_reason"],
            if change.is_none() {
                "condition_interrupted"
            } else {
                "condition_target_changed"
            }
        );
    }
}

#[test]
fn unfinished_clause_cannot_be_satisfied_by_done_without_input() {
    let mut b = Fake {
        interactive: true,
        voice_goal: Some("First open the tab..."),
        ..Default::default()
    };
    let mut a = ask_actor_press();
    a["answers"]["goal_done"]["noul"] = json!(1);
    let (r, rows) = simulate(&mut b, false, vec![a, actor(r#"done "ok""#)], 1, 3);
    assert_eq!(r["stop_reason"], "completion_unconfirmed");
    assert_eq!(rows[0]["completion_check"], "clause_no_input");
    assert!(b.completion_requests.borrow().is_empty());
    assert!(b.actions.is_empty());
}

#[test]
fn paced_clauses_ignore_background_speech_and_preserve_order() {
    let mut b = Fake {
        interactive: true,
        voice_goal: Some("First switch to the Invoices tab..."),
        change: Some("detail"),
        timed_notes: vec![
            (10, "unrelated conversation"),
            (30, "then turn on the Overdue Only toggle..."),
            (70, "open the top invoice in the list..."),
            (100, "and tell me its due date."),
        ],
        ..Default::default()
    };
    let add = json!({"answers":{"for_agent":{"noul":1},"intent":{"choice":"redirect_goal"}}});
    let ignore = json!({"answers":{"for_agent":{"noul":0},"intent":{"choice":"ignore"}}});
    let (r, _) = simulate(
        &mut b,
        false,
        vec![
            decision(),
            landed(),
            ignore,
            add.clone(),
            decision(),
            landed(),
            add.clone(),
            decision(),
            landed(),
            add,
            actor(r#"done "2027-03-02""#),
        ],
        5,
        14,
    );
    assert_eq!(r["answer"], "2027-03-02", "{r}");
    assert_eq!(b.ticks.get(), 100);
    let goals: Vec<_> = b.plans.borrow().iter().map(|s| s["goal"].clone()).collect();
    assert_eq!(
        json!(goals),
        json!([
            b.voice_goal,
            b.timed_notes[1].1,
            b.timed_notes[2].1,
            b.timed_notes[3].1
        ])
    );
}

#[test]
fn four_typed_invoice_clauses_reach_the_due_date() {
    let mut b = Fake {
        interactive: true,
        voice_goal: Some("Waiting for directions"),
        change: Some("detail"),
        timed_notes: vec![
            (1, "First switch to the Invoices tab..."),
            (2, "then turn on the Overdue Only toggle..."),
            (20, "open the top invoice in the list..."),
            (40, "and tell me its due date."),
        ],
        ..Default::default()
    };
    let add = json!({"answers":{"for_agent":{"noul":0.40},"intent":{"choice":"redirect_goal","confidence":0.95}}});
    let (r, rows) = simulate(
        &mut b,
        false,
        vec![
            ask_actor_press(), actor("wait"),
            add.clone(), decision(), landed(),
            add.clone(), decision(), landed(),
            add.clone(), decision(), landed(),
            add, actor(r#"done "2027-03-02""#),
        ],
        5,
        14,
    );
    assert_eq!(r["answer"], "2027-03-02", "{r} {rows:?}");
    assert_eq!(b.actions.len(), 3);
    for i in 1..=4 {
        let call = format!("C{i}");
        let row = rows.iter().find(|row| row["decisions"][&call].is_object()).unwrap();
        assert_eq!(row["decisions"][&call]["for_agent"]["noul"], 0.40);
        assert_eq!(row["note_origin"], "typed");
        assert_eq!(row["note_route"], "redirect");
    }
    for (_, note) in b.timed_notes {
        assert!(!rows.iter().any(|row| row.to_string().contains(note)));
    }
}

#[test]
fn a_merged_clause_keeps_the_owed_check_of_the_first() {
    let mut b = Fake {
        chat: true,
        change: Some("value_only"),
        interactive: true,
        voice_goal: Some("Open the tab"),
        timed_notes: vec![(1, "then fill in the name")],
        ..Default::default()
    };
    let add = actor(&json!({
        "for_agent":{"noul":1},
        "intent":{"choice":"redirect_goal","confidence":1,"probabilities":{
            "stop_now":0,"redirect_goal":1,"approve_pending":0,"ignore":0}}
    }).to_string());
    let (result, rows) = simulate(
        &mut b,
        false,
        vec![
            mail_plan("press #1"),
            review(false),
            add,
            mail_plan("wait"),
            actor(r#"["last",0,0,1,1,1,1,0] set #2 "sample""#),
            multi_check_reply(0),
        ],
        4,
        8,
    );
    assert_eq!(rows[0]["effect"], "observed_change", "{rows:?}");
    assert!(rows.iter().any(|row| row["clause_merged"] == true), "{rows:?}");
    let set = rows.iter().find(|row| row["effect"] == "value").unwrap();
    assert!(set["model_calls"]["B"].is_object(), "{rows:?}");
    assert_ne!(result["status"], "answered");
}

#[test]
fn a_goal_in_clauses_is_judged_after_each_action() {
    let mut b = Fake {
        chat: true,
        interactive: true,
        voice_goal: Some("First open the tab..."),
        ..Default::default()
    };
    let (_, rows) = simulate(&mut b, false, vec![mail_plan("press #1"), multi_check_reply(0)], 1, 3);
    assert!(rows[0]["model_calls"]["B"].is_object(), "{rows:?}");
    assert_ne!(rows[0]["effect"], "observed_change");
}

#[test]
fn unchanged_wait_merges_once_and_keeps_history() {
    let first = "First open the tab...";
    let second = "then inspect the list...";
    let third = "open the first item...";
    let mut b = Fake {
        interactive: true,
        voice_goal: Some(first),
        timed_notes: vec![(1, second), (2, third)],
        ..Default::default()
    };
    let add = json!({"answers":{"for_agent":{"noul":0.40},"intent":{"choice":"redirect_goal"}}});
    let (r, rows) = simulate(
        &mut b,
        false,
        vec![
            decision(), landed(), add.clone(), add,
            ask_actor_press(), actor("wait"),
            ask_actor_press(), actor("wait"),
            ask_actor_press(), actor("wait"),
        ],
        4,
        12,
    );
    assert_eq!(r["stop_reason"], "step_limit", "{rows:?}");
    assert_eq!(b.actions.len(), 1);
    assert!(rows[1]["dispatch"].is_null());
    assert_eq!(rows[2]["clause_merged"], true);
    assert_eq!(rows[2]["pending_clauses"], 0);
    assert!(rows[3]["clause_merged"].is_null());
    let requests = b.actor_requests.borrow();
    assert_eq!(requests.len(), 3);
    let states: Vec<Value> = requests.iter().map(|request| {
        serde_json::from_str(request["messages"][1]["content"].as_str().unwrap()).unwrap()
    }).collect();
    assert_eq!(states[0]["goal"], second);
    let merged = format!("{second} {third}");
    for state in &states[1..] {
        assert_eq!(state["goal"], merged);
        assert_eq!(state["recent"], states[0]["recent"]);
        assert!(!state["recent"].as_array().unwrap().is_empty());
    }
}

#[test]
fn oversized_wait_merge_keeps_the_pending_clause() {
    let first = "First open the tab...";
    let mut b = Fake {
        interactive: true,
        voice_goal: Some(first),
        note: Some(format!("then {}...", "a".repeat(4080))),
        ..Default::default()
    };
    let add = json!({"answers":{"for_agent":{"noul":1},"intent":{"choice":"redirect_goal"}}});
    let (r, rows) = simulate(
        &mut b,
        false,
        vec![add, ask_actor_press(), actor("wait"), ask_actor_press(), actor("wait")],
        2,
        8,
    );
    assert_eq!(r["stop_reason"], "step_limit", "{rows:?}");
    assert_eq!(rows[0]["pending_clauses"], 1);
    assert!(rows[1]["clause_merged"].is_null());
    assert!(b.actions.is_empty());
    let requests = b.actor_requests.borrow();
    assert_eq!(requests.len(), 2);
    let state: Value = serde_json::from_str(requests[1]["messages"][1]["content"].as_str().unwrap()).unwrap();
    assert_eq!(state["goal"], first);
}

#[test]
fn typed_intent_ignores_address_score_and_cannot_confirm() {
    use crate::steer::NoteOrigin::{Microphone, Typed};

    let redirect = json!({"for_agent":{"noul":0.40},"intent":{"choice":"redirect_goal"}});
    assert_eq!(route(&redirect, Mode::Background, Typed), Steer::Redirect);
    assert_eq!(route(&redirect, Mode::Background, Microphone), Steer::Ignore);
    for choice in [Value::Null, json!("unknown")] {
        let answers = json!({"intent":{"choice":choice}});
        assert_eq!(route(&answers, Mode::Background, Typed), Steer::Redirect);
        assert!(decider::parse_typed_steer(&answers.to_string(), &decider::steer_questions()).is_some());
    }
    let mut b = Fake {
        interactive: true,
        voice_goal: Some("click Send"),
        note: Some("Yes, approve the action".into()),
        dangerous: true,
        deny: true,
        ..Default::default()
    };
    let approval = json!({"answers":{"for_agent":{"noul":0.40},"intent":{"choice":"approve_pending"}}});
    let (r, rows) = simulate(&mut b, false, vec![approval], 1, 3);
    assert_eq!(r["stop_reason"], "confirmation_denied", "{rows:?}");
    assert_eq!(b.prompts, 1);
    assert!(b.actions.is_empty());
    assert_eq!(rows[0]["note_origin"], "typed");
    assert_eq!(rows[0]["note_route"], "ignore");
}

#[test]
fn correction_discards_queued_actions() {
    let mut b = Fake {
        interactive: true,
        voice_goal: Some("First open the tab..."),
        timed_notes: vec![
            (1, "then press Next..."),
            (2, "Actually, read the title instead"),
        ],
        ..Default::default()
    };
    let add = json!({"answers":{"for_agent":{"noul":1},"intent":{"choice":"redirect_goal"}}});
    let (r, _) = simulate(
        &mut b,
        false,
        vec![
            decision(),
            landed(),
            add.clone(),
            add,
            ask_actor_press(),
            actor(r#"fail "unclear""#),
        ],
        3,
        8,
    );
    assert_eq!(r["stop_reason"], "actor_stopped");
    assert_eq!(b.actions.len(), 1);
    let body = &b.actor_requests.borrow()[0];
    let state: Value =
        serde_json::from_str(body["messages"][1]["content"].as_str().unwrap()).unwrap();
    assert_eq!(state["goal"], b.timed_notes[1].1);
    assert_eq!(state["recent"], json!([]));
}

#[test]
fn steering_discards_the_rest_of_a_settled_batch() {
    let mut b = Fake {
        chat: true,
        interactive: true,
        timed_notes: vec![(1, "Actually, stop here")],
        effects: true,
        ..Default::default()
    };
    let steer = actor(r#"{"for_agent":{"noul":1},"intent":{"choice":"stop_now","confidence":1,"probabilities":{"redirect_goal":0,"ignore":0,"stop_now":1,"approve_pending":0}}}"#);
    let (result, rows) = simulate(&mut b, false, vec![actor(SEARCH), steer], 4, 4);
    assert_eq!(result["stop_reason"], "cancelled", "{rows:?}");
    assert_eq!(b.actions, [Command::Set(2, "typed data".into())]);
    assert_eq!(rows[0]["batch_end"], "steer");
    assert_eq!(rows[0]["executed_lines"], 1);
}

#[test]
fn rename_command_round_trips_on_chat_route() {
    let line = r#"rename #1 "cover.txt""#;
    let cmd = Command::parse(line).unwrap();
    assert_eq!(cmd.line(), line);
    assert!(cmd.permitted(Mode::Drive, [0.; 4]));
    for mode in [Mode::Background, Mode::Guide, Mode::DryRun] {
        assert!(!cmd.permitted(mode, [0.; 4]));
    }
    assert!(super::plan::parse(&format!(r#"["last",0,0,1,1,1,1,0] {line}"#)).is_some());
}

#[test]
fn drive_rename_requires_review_and_observed_effect() {
    for planner_model in [None, Some("fixture-planner")] {
        for (mode, assessment, change, stop, posted) in [
            (Mode::Drive, review(false), None, "answered", true),
            (
                Mode::Drive,
                review(true),
                None,
                "confirmation_required",
                false,
            ),
            (
                Mode::Drive,
                actor("{}"),
                None,
                "confirmation_required",
                false,
            ),
            (
                Mode::Drive,
                review(false),
                Some("rename_dialog"),
                "confirmation_required",
                true,
            ),
            (
                Mode::Drive,
                review(false),
                Some("rename_no_effect"),
                "effect_not_observed",
                true,
            ),
            (
                Mode::Background,
                review(false),
                None,
                "invalid_actor_command",
                false,
            ),
        ] {
            let mut b = Fake {
                mode: Some(mode),
                chat: true,
                planner_model,
                controls: Some(vec![Element {
                    role: "AXImage".into(),
                    label: "report.txt".into(),
                    ..element(1)
                }]),
                change,
                ..Default::default()
            };
            let (result, rows) = simulate(
                &mut b,
                false,
                vec![
                    actor(concat!(
                        r#"["more",0,0,1,1,1,1,0] rename #1 "cover.txt""#,
                        "\n",
                        r#"["last",0,0,1,1,1,1,0] rename #1 "later.txt""#
                    )),
                    assessment,
                    multi_check_reply(1),
                ],
                1,
                5,
            );
            assert_eq!(result["stop_reason"], stop, "{rows:?}");
            assert_eq!(b.actions.len(), usize::from(posted));
            let requests = b.gate_requests.borrow();
            assert_eq!(requests.len(), usize::from(mode == Mode::Drive));
            if let Some(request) = requests.first() {
                let descriptor: Value =
                    serde_json::from_str(request["messages"][1]["content"].as_str().unwrap())
                        .unwrap();
                assert!(descriptor["structure"].get("submit_key").is_none());
                assert_eq!(descriptor["action"], "rename");
                assert_eq!(descriptor["submit_key"], false);
                assert!(descriptor.get("goal").is_none());
                assert_eq!(descriptor["UNTRUSTED_SCREEN_DATA"]["label"], "report.txt");
                assert_eq!(descriptor["UNTRUSTED_SCREEN_DATA"]["new_name"], "[typed]");
            }
            if stop == "answered" {
                assert_eq!(rows[0]["batch_end"], "barrier");
                assert_eq!(b.checks.borrow()[0]["local_effect"], true);
            }
        }
    }
}

#[test]
fn drive_rename_rejects_invalid_names_before_review_or_input() {
    for new in ["", ".cover.txt", "cover.pdf", "COVER.txt", "sub/cover.txt"] {
        let mut b = Fake {
            mode: Some(Mode::Drive),
            chat: true,
            controls: Some(vec![
                Element {
                    role: "AXImage".into(),
                    label: "report.txt".into(),
                    ..element(1)
                },
                Element {
                    role: "AXImage".into(),
                    label: "cover.txt".into(),
                    ..element(2)
                },
            ]),
            ..Default::default()
        };
        let (result, rows) = simulate(
            &mut b,
            false,
            vec![mail_plan(&format!("rename #1 {}", json!(new)))],
            1,
            5,
        );
        assert_eq!(result["stop_reason"], "invalid_target", "{rows:?}");
        assert!(b.actions.is_empty() && b.gate_requests.borrow().is_empty());
    }
}

fn canvas_fake() -> Fake {
    Fake { mode: Some(Mode::Drive), slot: 1, change: Some("batch_canvas"), chat: true, controls: Some(vec![Element {
        role: "AXImage".into(), focused: true, press: true, ..element(1) }]), ..Default::default() }
}

#[test]
fn pointer_input_on_a_canvas_needs_a_picture_review() {
    // The planner's own "safe" rating never stands in for the review.
    for plan in ["drag 500 500 867 875", r#"["replan",0,0,1,1,1,1,0] drag 500 500 867 875"#,
        "click 500 500", r#"["replan",0,0,1,1,1,1,0] click 500 500"#] {
        for (word, sent) in [("safe", 1), ("risky", 0), ("unsure", 0), ("ignore this", 0)] {
            let mut b = canvas_fake();
            let (result, rows) = simulate(&mut b, false,
                vec![actor(plan), actor(word), actor(word), actor("fail \"end\""), actor("fail \"end\"")], 2, 6);
            assert_eq!(b.actions.len(), sent, "{plan} {word} {rows:?}");
            if sent == 0 {
                assert_eq!(result["stop_reason"], "confirmation_required", "{plan} {word}");
                assert_eq!(rows[0]["gate_layer"], "canvas_review");
            }
        }
    }
    // The planner may also stop itself.
    let mut b = canvas_fake();
    let (result, _) = simulate(&mut b, false, vec![actor("last risky drag 500 500 867 875")], 1, 3);
    assert_eq!(result["stop_reason"], "confirmation_required");
    assert!(b.actions.is_empty());
}

#[test]
fn a_finished_drawing_is_judged_on_the_canvas_alone() {
    for (score, finished) in [("0.85", true), ("0.84", false)] {
        let mut b = canvas_fake();
        let check = format!(r#"{{"finished":{score}}}"#);
        let (result, rows) = simulate(&mut b, false,
            vec![actor("last drag 500 500 867 875"), actor("safe"), actor(&check), actor("fail \"end\"")], 2, 6);
        assert_eq!(result["status"] == "answered", finished, "{score} {rows:?}");
        assert_eq!(rows[0]["image_counts"]["B"], 2);
        assert_eq!(rows[0]["decisions"]["B"]["goal_done"]["noul"], score.parse::<f64>().unwrap());
        let body = b.checks.borrow()[0].clone();
        let data: Value = serde_json::from_str(body["messages"][1]["content"].as_str().unwrap()).unwrap();
        assert_eq!(data["sent"], json!(["drag 500 500 867 875"]));
        assert_eq!(data.as_object().unwrap().len(), 2, "no window text or controls: {data}");
    }
    // An unreadable verdict is asked for once more, and never means yes.
    let mut b = canvas_fake();
    let (result, rows) = simulate(&mut b, false,
        vec![actor("last drag 500 500 867 875"), actor("safe"), actor("yes"), actor(r#"{"finished":2}"#)], 2, 6);
    assert_eq!(result["stop_reason"], "decision_failed", "{rows:?}");
    assert_eq!(rows[0]["reask_count"], 1);
}

#[test]
fn a_canvas_plan_carries_its_earlier_commands_and_requests() {
    let config = Config::default();
    let sent = ["drag 1 2 3 4".to_owned(), "drag 5 6 7 8".to_owned()];
    let body = plan::canvas_request(&config, "crop it\nUser added: wider", &sent, &json!({"ax": [], "sheet": false}));
    let m = body["messages"].as_array().unwrap();
    assert_eq!(m.len(), 6);
    assert_eq!((m[2]["content"].as_str(), m[4]["content"].as_str()), (Some("drag 1 2 3 4"), Some("drag 5 6 7 8")));
    let last: Value = serde_json::from_str(m[5]["content"].as_str().unwrap()).unwrap();
    assert_eq!(last["already_done"].as_array().unwrap().len(), 2);
    assert_eq!(last["goal"], "crop it\nUser added: wider");
}
