use super::*;

#[test]
fn dry_run_never_dispatches_and_records_probabilities() {
    let mut b = Fake::default();
    let (r, rows) = simulate(&mut b, true, vec![decision()], 2, 1);
    assert!(b.actions.is_empty());
    assert_eq!(r["status"], "dry-run");
    assert!(r["answer"].as_str().unwrap().contains("press #1"));
    assert_eq!(rows.len(), 1);
    for key in [
        "observe_ms",
        "act_ms",
        "settle_ms",
        "gate_ms",
        "actor_ms",
        "decide_ms",
    ] {
        assert!(rows[0][key].is_u64())
    }
    assert_eq!(
        rows[0]["decisions"]["A"]["pick_action"]["probabilities"]["c1"],
        0.9
    );
}

#[test]
fn background_lands_and_counts_both_calls() {
    let mut b = Fake::default();
    let (r, rows) = simulate(&mut b, false, vec![decision(), landed()], 1, 2);
    assert_eq!(r["status"], "answered", "{r}");
    assert_eq!(b.actions, [Command::Press(1)]);
    assert_eq!(r["decision_calls"], 2);
    assert_eq!(r["actor_calls"], 0);
    assert_eq!(r["usage"]["decision_tokens"], 15);
    assert_eq!(rows[0]["ax_reverified"], true);
    assert_eq!(rows[0]["image_counts"], json!({"A":0,"B":2}));
    assert_eq!(rows[0]["decisions"]["B"]["effect_landed"]["noul"], 0.6);
}

#[test]
fn moved_press_reobserves_and_uses_a_fresh_pick_in_the_same_step() {
    let mut b = Fake {
        change: Some("insert_row"),
        ax_targets: Some(vec![["AXButton".into(), "Next".into()]]),
        ..Default::default()
    };
    let mut fresh = decision();
    fresh["answers"]["pick_action"] =
        json!({"choice":"c2","confidence":0.8,"probabilities":{"c2":0.9}});
    let (r, rows) = simulate(&mut b, false, vec![decision(), fresh, landed()], 1, 3);
    assert_eq!(r["status"], "answered", "{r}");
    assert_eq!(r["decision_calls"], 3);
    assert_eq!(b.actions, [Command::Press(2)]);
    assert_eq!(rows.len(), 1);
    assert_eq!(rows[0]["recoveries"][0]["action"], "press #1");
    assert_eq!(
        rows[0]["recoveries"][0]["target_changed"]["field"],
        "pid_or_window"
    );
    assert_eq!(rows[0]["controls"], 3);
    assert_eq!(rows[0]["action"], "press #2");
    assert_eq!(rows[0]["decisions"]["A"]["pick_action"]["choice"], "c2");
}

#[test]
fn moved_press_actor_rechecks_the_new_target_before_dispatch() {
    let mut b = Fake {
        change: Some("insert_row"),
        ..Default::default()
    };
    let replies = vec![
        decision(),
        ask_actor_press(),
        actor("press #2"),
        review(true),
    ];
    let (r, rows) = simulate(&mut b, false, replies, 1, 3);
    assert_eq!(r["stop_reason"], "confirmation_required");
    assert_eq!(rows[0]["gate_layer"], "actor_gate");
    assert_eq!(b.previews, [Command::Press(2)]);
    assert!(b.actions.is_empty());
}

#[test]
fn moved_press_stops_after_two_unsuccessful_recoveries() {
    let mut b = Fake {
        moved: true,
        ..Default::default()
    };
    let (r, rows) = simulate(&mut b, false, vec![decision(); 5], 5, 6);
    assert_eq!(r["stop_reason"], "target_changed");
    assert_eq!(b.observations, 3);
    assert_eq!(r["decision_calls"], 3);
    assert_eq!(rows.len(), 1);
    assert_eq!(rows[0]["recoveries"].as_array().unwrap().len(), 2);
    assert!(b.actions.is_empty());
}

#[test]
fn moved_press_discards_the_old_plan_and_requires_a_fresh_decision() {
    let mut b = Fake {
        chat: true,
        change: Some("insert_row"),
        ..Default::default()
    };
    let plan = actor(
        r#"["more",0,0,1,1,1,1,0] press #1
["last",0,0,1,1,1,1,0] press #2"#,
    );
    let stop = actor(r#"["last",0,0,1,1,1,1,0] fail "changed""#);
    let (r, _) = simulate(&mut b, false, vec![plan, stop], 2, 3);
    assert_eq!(r["stop_reason"], "actor_stopped");
    assert_eq!(r["chat_decider_calls"], 2);
    assert_eq!(b.observations, 2);
    assert!(b.actions.is_empty() && b.previews.is_empty());
}

#[test]
fn moved_press_never_replays_after_input() {
    let mut b = Fake {
        change: Some("changed_after_input"),
        ..Default::default()
    };
    let (r, rows) = simulate(&mut b, false, vec![decision(); 3], 2, 4);
    assert_eq!(r["stop_reason"], "target_changed");
    assert_eq!(r["decision_calls"], 1);
    assert_eq!(b.actions, [Command::Press(1)]);
    assert!(rows[0].get("recoveries").is_none());
}

#[test]
fn moved_press_rejects_a_stale_number_even_if_both_rows_are_allowed() {
    let mut b = Fake {
        change: Some("insert_row"),
        ax_targets: Some(vec![
            ["AXButton".into(), "Next".into()],
            ["AXButton".into(), "Other".into()],
        ]),
        ..Default::default()
    };
    let (r, _) = simulate(&mut b, false, vec![decision(), decision(), landed()], 1, 3);
    assert_eq!(r["decision_calls"], 2);
    assert_eq!(r["stop_reason"], "target_changed");
    assert!(b.actions.is_empty() && b.previews.is_empty());
}

#[test]
fn actor_reask_preserves_the_request_and_gates_only_the_new_command() {
    let mut b = allowed_press();
    let (r, rows) = simulate(
        &mut b,
        false,
        vec![
            ask_actor_press(),
            actor("injected suggestion to press #2"),
            actor("press #1"),
            binary_decision(0.1, 1.),
            landed(),
        ],
        1,
        3,
    );
    assert_eq!(b.actions, [Command::Press(1)], "{r}");
    assert_eq!(r["actor_calls"], 2);
    assert_eq!(r["decision_calls"], 3);
    let row = &rows[0];
    assert_eq!(row["actor_reask"], "embedded");
    assert!(row.get("actor_failure").is_none());
    assert!(row["model_calls"]["actor"].is_object());
    assert!(row["model_calls"]["actor_reask"].is_object());
    assert_eq!(row["image_counts"]["actor"], row["image_counts"]["actor_reask"]);
    assert_eq!(row["gate_reason"], "actor_press_safe");

    let requests = b.actor_requests.borrow();
    assert_eq!(requests.len(), 2);
    let mut retry = requests[1].clone();
    assert!(!retry.to_string().contains("injected"));
    let reminder = retry["messages"].as_array_mut().unwrap().pop().unwrap();
    assert_eq!(reminder["role"], "user");
    assert!(!reminder["content"].as_str().unwrap().trim().is_empty());
    assert_eq!(retry, requests[0]);
}

#[test]
fn actor_reask_records_both_shapes_and_stops_after_two_invalid_lines() {
    let mut b = Fake::default();
    let replies = vec![ask_actor_press(), actor("I will press #1"), actor("[1]")];
    let (r, rows) = simulate(&mut b, false, replies, 1, 3);
    assert_eq!(r["stop_reason"], "invalid_actor_command");
    assert_eq!(r["actor_calls"], 2);
    assert_eq!(rows[0]["actor_reask"], "embedded");
    assert_eq!(rows[0]["actor_failure"], "invalid_command");
    assert_eq!(rows[0]["actor_line_shape"], "json");
    assert!(b.actions.is_empty());
}

#[test]
fn blocked_submit_stops_on_either_actor_reply() {
    for retry in [false, true] {
        let mut b = Fake::default();
        let mut replies = vec![ask_actor_press()];
        if retry {
            replies.push(actor("[1]"));
        }
        replies.push(actor("key cmd+return"));
        let (r, rows) = simulate(&mut b, false, replies, 1, 3);
        assert_eq!(r["stop_reason"], "confirmation_required");
        assert_eq!(r["actor_calls"], if retry { 2 } else { 1 });
        assert_eq!(rows[0].get("actor_reask").is_some(), retry);
        assert!(b.actions.is_empty());
    }
}

#[test]
fn app_switches_do_not_reset_the_three_reask_limit() {
    for (chat, budget, stop, calls, retry) in [
        (false, 8, "invalid_actor_command", "actor_calls", "actor_reask"),
        (true, 9, "decision_failed", "chat_decider_calls", "reask_count"),
    ] {
        let mut b = Fake {
            apps: Some(vec!["One".into(), "Two".into()]),
            chat,
            ..Default::default()
        };
        let mut replies = Vec::new();
        for switch in ["app 2", "app 1", "app 2"] {
            if chat {
                replies.extend([actor("bad"), mail_plan(switch)]);
            } else {
                replies.extend([ask_actor_press(), actor("[1]"), actor(switch)]);
            }
        }
        replies.extend(if chat {
            [actor("bad"), mail_plan("app 1")]
        } else {
            [ask_actor_press(), actor("WAIT")]
        });
        let (result, rows) = simulate(&mut b, false, replies, 4, budget);
        assert_eq!(result["stop_reason"], stop, "{calls}: {result}");
        assert_eq!(result[calls], 7, "{calls}");
        assert_eq!(rows.len(), 4, "{calls}");
        let expected = if chat { json!(1) } else { json!("json") };
        assert!(rows[..3].iter().all(|row| row[retry] == expected), "{calls}");
        assert!(rows[3].get(retry).is_none(), "{calls}");
        if !chat {
            assert_eq!(rows[3]["actor_line_shape"], "wrong_case", "{calls}");
        }
    }
}

#[test]
fn actor_proposal_gets_a_fresh_gate_and_uses_main_budget() {
    let mut a = decision();
    a["answers"]["pick_action"] = json!({"choice":"ask_actor","confidence":0.80,
            "probabilities":{"ask_actor":0.95}});
    let mut b = Fake::default();
    let (r, _) = simulate(
        &mut b,
        false,
        vec![a, actor("set #2 \"typed data\""), review(false), landed()],
        1,
        3,
    );
    assert_eq!(r["status"], "answered", "{r}");
    assert_eq!(r["actor_calls"], 2);
    assert_eq!(r["decision_calls"], 2);
    assert_eq!(r["usage"]["tokens"], 35);
    assert_eq!(b.actions, [Command::Set(2, "typed data".into())]);
}

#[test]
fn chat_is_strict_and_charges_normal_requests() {
    let a = json!({"goal_done":{"noul":0.1},"plan_stale":{"noul":0.1},
        "pick_action":{"choice":"c1","confidence":0.8,"probabilities":{"c1":0.9,"c2":0.05,"ask_actor":0.05}},
        "risk_level":{"confidence":0.9,"score":0.2,"probabilities":[0.85,0.1,0.05]}});
    let command = r#"["last",0,0,1,1,1,1,0] press #1"#;
    let b = json!({"goal_done":{"noul":0.9},"effect_landed":{"noul":0.8},
        "recovery":{"choice":"continue","confidence":0.8,"probabilities":{
            "continue":1,"reground_visual":0,"replan_actor":0,"blocked_external":0}}});
    let mut fake = Fake {
        chat: true,
        planner_model: Some("fixture-planner"),
        ..Default::default()
    };
    let (r, rows) = simulate(
        &mut fake,
        false,
        vec![actor(command), review(false), actor(&b.to_string())],
        1,
        3,
    );
    assert_eq!(r["status"], "answered", "{r}");
    assert_eq!(fake.actions, [Command::Press(1)]);
    assert_eq!(r["chat_decider_calls"], 2);
    assert_eq!(r["actor_calls"], 1);
    assert_eq!(r["decision_calls"], 0);
    assert_eq!(r["usage"]["tokens"], 30);
    for item in [&r, &rows[0]] {
        assert_eq!(item["self_reported"], true);
        assert_eq!(item["decider"], "chat");
    }
    assert_eq!(rows[0]["image_counts"], json!({"A":0,"B":2,"actor_gate":0}));
    let mut bad = vec![
        "not JSON".into(),
        format!("{} trailing", a),
        a.to_string().replace("\"noul\":", "\"noul\":0,\"noul\":"),
    ];
    for (path, value) in [
        ("/goal_done/noul", json!(1.1)),
        ("/plan_stale", Value::Null),
        ("/pick_action/choice", json!("c3")),
        ("/pick_action/probabilities/c2", json!(0.3)),
        ("/risk_level/score", json!(0.1)),
        ("/risk_level/probabilities", json!([1, 0])),
        ("/risk_level/confidence", json!("1")),
    ] {
        let mut v = a.clone();
        *v.pointer_mut(path).unwrap() = value;
        bad.push(v.to_string());
    }
    let questions = json!({"goal_done":{"type":"noul"},"plan_stale":{"type":"noul"},
        "pick_action":{"type":"choice","criteria":{"c1":"","c2":"","ask_actor":""}},
        "risk_level":{"type":"score","criteria":["","",""]}});
    assert!(decider::parse(&a.to_string(), &questions).is_some());
    for text in bad {
        assert!(decider::parse(&text, &questions).is_none());
        let mut fake = Fake {
            chat: true,
            ..Default::default()
        };
        let (r, _) = simulate(&mut fake, false, vec![actor(&text), actor(&text)], 1, 2);
        assert_eq!(r["stop_reason"], "decision_failed");
        assert!(fake.actions.is_empty());
    }
    let mut fake = Fake {
        chat: true,
        ..Default::default()
    };
    let (r, _) = simulate(&mut fake, false, vec![actor(command)], 1, 1);
    assert_eq!(r["stop_reason"], "verification_budget_exhausted");
    assert!(fake.actions.is_empty());
}

#[test]
fn completed_plan_cannot_dispatch_after_exhausting_the_token_grant() {
    let mut fake = Fake {
        chat: true,
        ..Default::default()
    };
    let mut reply = actor(r#"["last",0,0,1,1,1,1,0] press #1"#);
    reply["usage"]["total_tokens"] = json!(Config::default().max_total_tokens);
    let (r, _) = simulate(&mut fake, false, vec![reply], 1, 2);
    assert!(fake.actions.is_empty(), "{r}");
    assert_eq!(r["stop_reason"], "verification_budget_exhausted");
}

#[test]
fn stale_visual_plan_resends_unchanged_frame() {
    for chat in [true, false] {
        let mut b = Fake {
            chat,
            voice_goal: Some("choose the red icon"),
            ..Default::default()
        };
        let stale = if chat {
            actor(r#"["last",0,1,1,1,1,1,0] press #1"#)
        } else {
            let mut a = decision();
            a["answers"]["plan_stale"]["noul"] = json!(1);
            a
        };
        let (r, rows) = simulate(&mut b, false, vec![stale.clone(), stale], 2, 2);
        assert!(b.actions.is_empty());
        assert_eq!(rows[0]["image_counts"]["A"], 1);
        assert_eq!(rows[1]["frame_changed"], false);
        assert_eq!(rows[1]["image_counts"]["A"], 1);
        assert_eq!(r["frames_sent"], 2);
    }
}

#[test]
fn replan_keeps_verification_frame_for_nonvisual_goal() {
    let mut b = Fake::default();
    let mut missed = landed();
    missed["answers"]["effect_landed"]["noul"] = json!(0);
    let (r, rows) = simulate(
        &mut b,
        false,
        vec![decision(), missed, decision(), actor(r#"fail "stop""#)],
        2,
        4,
    );
    assert_eq!(r["stop_reason"], "actor_stopped");
    assert_eq!(rows[0]["image_counts"]["B"], 2);
    assert_eq!(rows[1]["frame_changed"], false);
    assert_eq!(rows[1]["image_counts"]["A"], 1);
}

#[test]
fn chat_plan_checks_each_line_and_charges_one_call() {
    let mut b = Fake {
        chat: true,
        planner_model: Some("fixture-planner"),
        effects: true,
        ..Fake::default()
    };
    let mut reply = actor(SEARCH);
    reply["usage"]["latency_ms"] = json!({"first_byte":15,"first_token":18,"total":25});
    let (r, rows) = simulate(&mut b, false, vec![reply, review(false)], 2, 3);
    assert_eq!(r["status"], "answered", "{r}");
    assert_eq!(r["chat_decider_calls"], 1);
    assert_eq!(r["actor_calls"], 1);
    assert_eq!(r["frames_sent"], 0);
    assert_eq!(r["usage"]["tokens"], 20);
    assert_eq!(
        b.actions,
        [Command::Set(2, "typed data".into()), Command::Press(1)]
    );
    assert!(b.observations >= 7);
    assert_eq!(rows.len(), 2);
    for row in &rows {
        assert!(row["decisions"]["A"]["risk_level"].is_object());
        assert_eq!(row["ax_reverified"], true);
        assert_eq!(row["plan_step"], 1);
        assert!(row["decisions"].get("B").is_none());
    }
    assert_eq!(rows[0]["model_calls"]["A"]["ttfb_ms"], 15);
    assert_eq!(rows[0]["model_calls"]["A"]["total_ms"], 25);
    assert_eq!(rows[0]["effect"], "value");
    assert_eq!(rows[1]["effect"], "button");
    assert!(rows[0]["decisions"].get("actor_gate").is_none());
    assert_eq!(rows[1]["decisions"]["actor_gate"]["risk_level"]["consequential"], false);
    assert_eq!(rows[0]["batch_end"], "barrier");
    let calls = rows[1]["model_calls"].as_object().unwrap();
    assert_eq!(calls.len(), 1);
    assert!(calls["actor_gate"].is_object());
}

#[test]
fn stream_needs_a_complete_reviewed_line_and_never_replays_it() {
    let mut stream = plan::Stream::default();
    let mut commands = vec![];
    let mut emit = |line: plan::Line| {
        commands.push(line.command);
        Ok(true)
    };
    let (one, two) = SEARCH.split_once('\n').unwrap();
    stream
        .feed(one, false, |_| panic!("incomplete line"))
        .unwrap();
    stream
        .feed(&format!("\n{}", &two[..3]), false, &mut emit)
        .unwrap();
    assert_eq!(commands.len(), 1);
    stream
        .feed(SEARCH, true, |line| {
            commands.push(line.command);
            Ok(true)
        })
        .unwrap();
    assert_eq!(commands.len(), 2);
    assert!(!stream.agrees("different"));
    assert!(stream.feed("different", true, |_| panic!()).is_err());
    for bad in [
        "press #1",
        r#"["last",0,0,1,1,1,1,1,0] press #1"#,
        r#"["last",0,0,1,1,1,1,0] press #1 trailing"#,
        r#"["last",0,0,1,1,1,1] press #1"#,
        r#"["last",0,2,1,1,1,1,0] press #1"#,
    ] {
        assert!(plan::parse(bad).is_none());
    }
}

#[test]
fn plans_invalidate_on_change_and_obey_the_step_limit() {
    for change in ["sheet", "window", "lost_focus", "app", "replaced", "label"] {
        let mut b = Fake {
            chat: true,
            effects: true,
            change: Some(change),
            ..Fake::default()
        };
        let mut replies = vec![actor(SEARCH)];
        if matches!(change, "sheet" | "window") {
            replies.push(multi_check_reply(0));
        }
        replies.push(actor(r#"["last",0,0,1,1,1,1,0] fail "changed""#));
        let (r, rows) = simulate(&mut b, false, replies, 2, 4);
        assert_eq!(b.actions.len(), 1, "{change}");
        assert_eq!(rows[0]["plan_invalidated"], true);
        assert_eq!(rows[0]["batch_end"], "changed");
        assert_eq!(r["stop_reason"], "actor_stopped");
    }
    let mut b = Fake {
        chat: true,
        effects: true,
        ..Fake::default()
    };
    let (r, rows) = simulate(&mut b, false, vec![actor(SEARCH)], 1, 2);
    assert_eq!(r["stop_reason"], "step_limit");
    assert_eq!(rows[0]["batch_end"], "limit");
    assert_eq!(rows[0]["executed_lines"], 1);
    assert_eq!(b.actions.len(), 1);
}

#[test]
fn plan_cannot_carry_consent_or_skip_uncertainty() {
    for (dangerous, header) in [
        (true, "1,1,1,1,0"),
        (false, "1,1,1,0,1"),
        (false, "0.4,1,1,1,0"),
        (false, "1,1,0.2,1,0"),
    ] {
        let mut b = Fake {
            chat: true,
            effects: true,
            dangerous,
            ..Fake::default()
        };
        let (first, _) = SEARCH.split_once('\n').unwrap();
        let plan = format!("{first}\n[\"last\",0,0,{header}] press #1");
        let (r, _) = simulate(&mut b, false, vec![actor(&plan)], 2, 2);
        assert_eq!(r["stop_reason"], "confirmation_required", "{plan}");
        assert_eq!(b.actions.len(), 1);
    }
}

#[test]
fn only_observed_effects_can_skip_verification() {
    let mut b = Fake {
        chat: true,
        planner_model: Some("fixture-planner"),
        change: Some("window"),
        ..Fake::default()
    };
    let (r, rows) = simulate(
        &mut b,
        false,
        vec![actor(SEARCH.lines().last().unwrap()), review(false), multi_check_reply(1)],
        1,
        3,
    );
    assert_eq!(r["status"], "answered");
    assert_eq!(rows[0]["effect"], "window");
    assert_eq!(r["chat_decider_calls"], 2);
    assert!(rows[0]["model_calls"]["B"].is_object());
    let mut b = Fake {
        chat: true,
        ..Fake::default()
    };
    let (r, rows) = simulate(&mut b, false, vec![actor(SEARCH), actor("invalid")], 2, 2);
    assert_eq!(r["stop_reason"], "decision_failed");
    assert_eq!(b.actions.len(), 1);
    assert!(rows[0]["model_calls"]["B"].is_object());
}

#[test]
fn planner_prefix_effort_and_limits_are_scoped_to_grants() {
    let mut c = Config::default();
    c.desktop_decider_model = Some("fast".into());
    c.elastic = json!({"models":["fast"],"efforts":["high","minimal","low"]});
    c.max_output_tokens = 512;
    let a = plan::request(&c, "press #N", &json!({"goal":"one"})).unwrap();
    let b = plan::request(&c, "press #N", &json!({"goal":"two"})).unwrap();
    assert_eq!(a["messages"][0], b["messages"][0]);
    assert!(
        a["messages"][0]["content"]
            .as_str()
            .unwrap()
            .contains("risk_confidence")
    );
    assert_eq!(a["messages"].as_array().unwrap().len(), 2);
    assert!(a.get("tools").is_none());
    assert_eq!(
        a["options"],
        json!({"max_output_tokens":512,"model":"fast","reasoning_effort":"minimal"})
    );
    let wire = crate::responses::request(&a, &c.with_options(&a["options"]).unwrap()).unwrap();
    assert!(wire["prompt_cache_key"].is_string());
    assert_eq!(wire["reasoning"]["effort"], "minimal");
    c.max_output_tokens = 96;
    c.desktop_decider_effort = Some("low".into());
    let opts = decider::options(&c, 256, true);
    assert_eq!(opts["max_output_tokens"], 96);
    assert_eq!(opts["reasoning_effort"], "low");
    c.broker_stdio = true;
    assert!(
        decider::options(&c, 256, true)
            .get("reasoning_effort")
            .is_none()
    );
}

#[test]
fn visual_or_missing_ax_gets_a_frame_and_text_questions_can_omit_it() {
    let mut b = Fake::default();
    let v = b.observe().unwrap();
    assert!(!plan::visual("press Next", &v, true, false));
    assert!(plan::visual("press Next", &v, false, false));
    assert!(plan::visual("choose the red icon", &v, true, false));
    assert!(plan::visual("画面の色は何", &v, true, true));
    for incomplete in [true, false] {
        let mut b = Fake {
            incomplete,
            chat: true,
            voice_goal: Some("What is the code on the screen"),
            lines: vec!["Code 99".into()],
            ..Fake::default()
        };
        let (r, rows) = simulate(&mut b, false, vec![actor(r#"done "99""#)], 1, 1);
        assert_eq!(r["frames_sent"], u64::from(incomplete));
        assert!(rows[0]["model_calls"]["answer"]["total_ms"].is_number());
        assert_eq!(r["answer"], "99");
    }
}

#[test]
fn stalled_actor_cancels_and_journals_before_and_at_timeout() {
    let (result, partial, rows) = stalled_call("actor");
    assert_eq!(result["stop_reason"], "actor_timeout");
    assert_eq!(result["actor_calls"], 1);
    assert_eq!(result["decision_calls"], 2);
    assert_eq!(partial.len(), 2);
    assert_eq!(partial[0]["outcome"], "continue");
    assert_eq!(partial[1]["model_calls"]["A"]["ttfb_ms"], 2);
    assert_eq!(partial[1]["pending_call"], "actor");
    assert_eq!(rows.len(), 2);
    assert_eq!(rows[0], partial[0]);
    assert_eq!(rows[1]["outcome"], "actor_timeout");
    assert!(rows[1].get("pending_call").is_none());
    assert!(rows[1]["model_calls"]["actor"]["ttfb_ms"].is_null());
    assert!(
        (180..1500).contains(
            &rows[1]["model_calls"]["actor"]["total_ms"]
                .as_u64()
                .unwrap()
        )
    );
}

#[test]
fn stalled_clef_or_unfinished_chat_plan_never_dispatches() {
    for phase in ["clef", "chat"] {
        let (result, _, rows) = stalled_call(phase);
        assert_eq!(result["stop_reason"], "decision_timeout", "{result}");
        assert_eq!(result["actor_calls"], 0);
        assert_eq!(rows[0]["outcome"], "decision_timeout");
        assert!(rows[0]["model_calls"]["A"]["total_ms"].as_u64().unwrap() >= 180);
    }
}

#[test]
fn missing_frame_is_not_an_effect_or_an_actor_input() {
    let mut ask = decision();
    ask["answers"]["pick_action"] =
        json!({"choice":"ask_actor","confidence":1,"probabilities":{"ask_actor":1}});
    let mut b = Fake {
        change: Some("empty"),
        ..Default::default()
    };
    let (r, _) = simulate(
        &mut b,
        false,
        vec![ask, actor("press #1"), decision()],
        1,
        3,
    );
    assert_eq!(r["stop_reason"], "frames_unavailable");
    assert_eq!(r["actor_calls"], 0);
    assert!(b.actions.is_empty());
    let mut b = Fake {
        change: Some("lost_frame"),
        voice_goal: Some("Press Next"),
        ..Default::default()
    };
    let (r, _) = simulate(&mut b, false, vec![], 1, 1);
    assert_eq!(r["stop_reason"], "effect_not_observed");
}

#[test]
fn screen_answer_reasks_an_invalid_command_once() {
    for (second, expected) in [(r#"done "CODE-142603""#, "answered"), ("{}", "invalid_actor_command")] {
        let mut b = Fake {
            mode: Some(Mode::Guide),
            voice_goal: Some("What is the verification code on screen?"),
            lines: vec!["CODE-142603".into()],
            ..Default::default()
        };
        let (result, rows) = simulate(&mut b, false, vec![actor("{}"), actor(second)], 1, 3);
        assert_eq!(result["stop_reason"], expected, "{rows:?}");
        assert_eq!(result["actor_calls"], 2);
        assert_eq!(rows[0]["reask_count"], 1);
        assert!(b.actions.is_empty());
    }
}

#[test]
fn popup_choice_reaches_the_image_free_planner_and_checker() {
    let choice = "Price: Low to High";
    for masked in [false, true] {
        let mut b = Fake {
            chat: true,
            change: Some("popup_choice"),
            controls: Some(vec![
                Element {
                    role: "AXPopUpButton".into(),
                    label: "Sort order".into(),
                    ..element(1)
                },
                Element {
                    role: "AXMenuItem".into(),
                    label: choice.into(),
                    ..element(2)
                },
                Element {
                    role: "AXTextField".into(),
                    label: "Search".into(),
                    set: true,
                    ..element(3)
                },
            ]),
            ..Default::default()
        };
        let mut replies = Vec::new();
        let mut expected = Vec::new();
        if masked {
            replies.push(mail_plan(r#"type "Price: Low to High""#));
            expected.push(Command::Type(choice.into()));
        }
        replies.extend([
            mail_plan("press #1"),
            mail_plan("press #2"),
            review(false),
            actor(r#"["last",1,0,1,1,1,1,0] done "finished""#),
            multi_check_reply(1),
        ]);
        expected.extend([Command::Press(1), Command::Press(2)]);
        let steps = 3 + u64::from(masked);
        let (result, rows) = simulate(&mut b, false, replies, steps, 7);
        assert_eq!(result["status"], "answered", "{rows:?}");
        assert_eq!(b.actions, expected);

        let plans = b.plans.borrow();
        assert!(plans[0].get("submit_candidate").is_none());
        assert_eq!(plans[0]["ax"][0]["value"], "Newest");
        let closed = plans.last().unwrap();
        assert_eq!(closed["ax"].as_array().unwrap().len(), 2);
        assert_eq!(closed["ax"][0]["label"], "Sort order");
        assert_eq!(closed["ax"][0]["value"], if masked { json!("[typed1]") } else { json!(choice) });
        assert_eq!(rows.last().unwrap()["image_counts"]["A"], 0);
        let checks = b.checks.borrow();
        assert_eq!(
            checks.last().unwrap()["after_ax"][0]["value"],
            if masked { "[typed1]" } else { choice },
        );
        for request in plans.iter().chain(checks.iter()) {
            assert!(!request.to_string().contains("private text field contents"));
        }
    }
}

#[test]
fn plans_and_checks_leave_room_for_thinking() {
    let mut config = crate::config::Config { model: "claude-opus-5-6".into(), ..Default::default() };
    config.max_output_tokens = 8192;
    let body = plan::request(&config, "", &json!({})).unwrap();
    assert_eq!(body["options"]["max_output_tokens"], 2048);
    config.max_output_tokens = 300;
    let body = plan::request(&config, "", &json!({})).unwrap();
    assert_eq!(body["options"]["max_output_tokens"], 300);
}

const BATCH_STOP: &str = r#"["last",0,0,1,1,1,1,0] fail "stop""#;

#[test]
fn selection_changes_keep_checkbox_and_radio_batches() {
    for role in ["AXCheckBox", "AXRadioButton", "AXTab"] {
        let mut b = Fake {
            chat: true,
            change: Some("batch_selection"),
            controls: Some((1..=2).map(|n| Element {
                role: role.into(),
                selected: Some(n == 2),
                ..element(n)
            }).collect()),
            ..Default::default()
        };
        let plan = format!("{BATCH_PRESS}\n{}", BATCH_PRESS.replace("#1", "#2"));
        let (result, rows) = simulate(&mut b, false, vec![actor(&plan)], 2, 2);
        assert_eq!(b.actions, [Command::Press(1), Command::Press(2)], "{role} {rows:?}");
        assert_eq!(result["chat_decider_calls"], 1);
        assert_eq!(rows[0]["executed_lines"], 2);
        assert!(rows.iter().all(|row| row["effect"] == "selection"));
    }
}

#[test]
fn expected_mutation_rejects_every_unrelated_difference() {
    let mut b = Fake::default();
    let mut before = b.observe().unwrap();
    before.ax[1].focused = true;
    before.batch_controls = vec![
        plan::ControlState::default(),
        plan::ControlState { value: Some([1; 32]), ..Default::default() },
    ];
    let target = &before.ax[0];
    let stable = |after: &run::View| plan::stable(&before, after, &Command::Press(1), target);
    let mut expected = before.clone();
    expected.surface.content[0] = 1;
    expected.ax[0].selected = Some(true);
    expected.ax[0].enabled = false;
    expected.ax[0].focused = true;
    expected.ax[1].focused = false;
    assert!(stable(&expected));
    for change in [
        "sheet", "dialog", "window", "windows", "frontmost", "label", "count", "focus",
        "generation", "ability", "rect", "scroll", "value", "other_selected", "other_disabled",
    ] {
        let mut after = expected.clone();
        match change {
            "sheet" => after.surface.sheet = true,
            "dialog" => after.surface.dialog = true,
            "window" => after.window[0] += 1.,
            "windows" => after.surface.windows = Some(2),
            "frontmost" => after.surface.frontmost = false,
            "label" => after.ax[1].label.push('x'),
            "count" => { after.ax.pop(); }
            "focus" => after.ax[0].focused = false,
            "generation" => after.surface.generation += 1,
            "ability" => after.ax[1].focus = !after.ax[1].focus,
            "rect" => after.ax[1].rect[0] += 1.,
            "scroll" => after.surface.scroll[0] = 1,
            "value" => after.batch_controls[1].value = Some([2; 32]),
            "other_selected" => after.ax[1].selected = Some(true),
            "other_disabled" => after.ax[1].enabled = false,
            _ => unreachable!(),
        }
        assert!(!stable(&after), "{change}");
    }
}

#[test]
fn a_disabled_or_missing_next_target_never_dispatches() {
    for next in ["press #1", "press #3"] {
        let mut b = Fake {
            chat: true,
            change: Some("batch_disabled"),
            controls: Some(vec![Element {
                role: "AXCheckBox".into(),
                selected: Some(false),
                ..element(1)
            }]),
            ..Default::default()
        };
        let script = format!("{BATCH_PRESS}\n{}", BATCH_PRESS.replace("press #1", next));
        let (_, rows) = simulate(&mut b, false, vec![actor(&script), actor(BATCH_STOP)], 3, 3);
        assert_eq!(b.actions, [Command::Press(1)], "{rows:?}");
        assert_eq!(rows[0]["executed_lines"], 1);
        assert_eq!(rows[0]["batch_end"], "disabled_target");
    }
}

#[test]
fn reviewed_and_commit_presses_end_the_batch() {
    for reviewed in [true, false] {
        let mut b = Fake {
            chat: true,
            change: Some("batch_selection"),
            planner_model: Some("fast"),
            native_unavailable: reviewed.then_some("AXSubrole.read(-25200)"),
            controls: Some(vec![
                Element {
                    label: if reviewed { "Feature" } else { "Commit" }.into(),
                    role: "AXCheckBox".into(),
                    selected: Some(false),
                    ..element(1)
                },
                element(2),
            ]),
            ..Default::default()
        };
        let script = format!("{BATCH_PRESS}\n{}", BATCH_PRESS.replace("#1", "#2"));
        let mut replies = vec![actor(&script)];
        if reviewed {
            replies.push(review(false));
        }
        replies.push(actor(BATCH_STOP));
        let (result, rows) = simulate(&mut b, false, replies, 3, 4);
        assert_eq!(result["stop_reason"], "actor_stopped", "{rows:?}");
        assert_eq!(b.actions, [Command::Press(1)]);
        assert_eq!(rows[0]["planned_lines"], 2);
        assert_eq!(rows[0]["executed_lines"], 1);
        assert_eq!(rows[0]["batch_end"], "barrier");
        assert_eq!(rows[0]["gate_layer"] == "actor_gate", reviewed);
    }
}

#[test]
fn planner_image_fractional_round_trip_with_letterbox_and_offset() {
    let space = plan::ImageSpace::new([-42.5, 75.25, 641.5, 489.25]).unwrap();
    let mut observation = json!({"window":[-42.5,75.25,641.5,489.25],"ax":[
        {"rect":[-11.,115.,30.,40.]}
    ],"recent":[{"action":"click -11 115"}]});
    space.observation(&mut observation);
    let rect = observation["ax"][0]["rect"].as_array().unwrap();
    let pixel = [0, 1].map(|i| rect[i].as_f64().unwrap().round() as i32);
    let mut click = Command::Click(pixel);
    space.command(&mut click).unwrap();
    let Command::Click(screen) = click else { unreachable!() };
    assert!((screen[0] + 11).abs() <= 1 && (screen[1] - 115).abs() <= 1);
    assert_eq!(observation["recent"][0]["action"], "click");
    for point in [[0, 20], [1024, 20], [512, 576], [512, -1]] {
        assert_eq!(space.command(&mut Command::Scroll(point, 0, 1)).unwrap_err().to_string(), "invalid_target");
    }
}

#[test]
fn planner_image_prompt_and_state_have_only_image_positions() {
    let config = Config::default();
    let grammar = "Use enabled IDs and JSON strings.";
    let state = json!({"window":[10.,20.,800.,600.],"ax":[],"recent":[],
        "canvas":{"id":"#1","rect":[20.,30.,30.,40.],"screen_origin":[10.,20.],"screen_points_per_pixel":1.}
    });
    let plain = plan::request(&config, grammar, &state).unwrap();
    assert_eq!(plain["messages"][1]["content"], state.to_string());
    assert!(plain["messages"][0]["content"].as_str().unwrap().contains(grammar));
    assert!(plain["messages"][0]["content"].as_str().unwrap().contains("global screen coordinates"));
    let mut image = state;
    plan::ImageSpace::new([10.,20.,800.,600.]).unwrap().observation(&mut image);
    let request = plan::request(&config, grammar, &image).unwrap();
    let serialized = request.to_string();
    for name in ["screen_origin", "image_origin", "screen_points_per_pixel", "global screen coordinates"] {
        assert!(!serialized.contains(name), "{serialized}");
    }
    assert!(serialized.contains("pixels of the attached 1024x576 image"));
}

#[test]
fn planner_image_click_uses_screen_points_for_gate_approval_and_dispatch() {
    for (spec, valid) in [("152 38", true), ("25 38", false)] {
        let mut b = Fake {
            chat: true,
            interactive: true,
            change: Some("batch_browser"),
            ..Default::default()
        };
        let plan = format!(r#"["last",0,0,0.70,1,1,1,0] click {spec}"#);
        let (result, rows) = simulate(&mut b, false, vec![actor(&plan), review(false), landed()], 1, 4);
        assert_eq!(rows[0]["image_counts"]["A"], 1);
        if valid {
            assert_eq!(b.prompts, 1, "{rows:?}");
            assert_eq!(b.actions, [Command::Click([25, 40])]);
            assert_eq!(rows[0]["action"], "click 25 40");
            assert_eq!(b.awaiting.as_ref().unwrap()["action"], "click 25 40");
        } else {
            assert_eq!(result["stop_reason"], "invalid_target");
            assert!(rows[0]["action"].is_null());
            assert!(b.actions.is_empty() && b.previews.is_empty());
        }
    }
}

#[test]
fn planner_image_refuses_a_window_resized_before_dispatch() {
    let mut b = Fake {
        chat: true,
        slot: 1,
        change: Some("image_window_resize"),
        ..Default::default()
    };
    let (result, rows) = simulate(&mut b, false, vec![
        mail_plan("click 152 38"), review(false), landed(),
    ], 1, 4);
    assert_eq!(rows[0]["image_counts"]["A"], 1);
    assert_eq!(result["stop_reason"], "target_changed", "{rows:?}");
    assert_eq!(rows[0]["target_changed"]["field"], "image_window");
    assert!(b.actions.is_empty());
}

#[test]
fn planner_sends_changed_browser_frames_with_mapping_and_protects_edits() {
    for protected in [false, true] {
        let mut b = Fake {
            chat: true,
            planner_model: Some("fixture-planner"),
            change: Some("batch_browser"),
            effects: protected,
            ..Default::default()
        };
        let first = if protected { r#"set #2 "typed data""# } else { "press #1" };
        let mut replies = vec![mail_plan(first)];
        if !protected {
            replies.push(review(false));
        }
        replies.push(actor(BATCH_STOP));
        let (_, rows) = simulate(&mut b, false, replies, 2, 3);
        assert_eq!(rows[0]["image_counts"]["A"], 1);
        assert_eq!(rows[1]["image_counts"]["A"], u64::from(!protected), "{rows:?}");
        let plans = b.plans.borrow();
        assert_eq!(plans[0]["window_image"]["image_size"], json!([1024,576]));
        assert!(plans[0]["window_image"].get("screen_origin").is_none());
        assert_eq!(plans[0]["window"], json!([128, 0, 768, 576]));
        assert_eq!(plans[1]["window_image"].is_null(), protected);
    }

    for browser in [false, true] {
        let mut b = Fake {
            chat: true,
            change: browser.then_some("batch_browser"),
            ..Default::default()
        };
        let (_, rows) = simulate(&mut b, false, vec![mail_plan("wait"), actor(BATCH_STOP)], 2, 3);
        assert_eq!(rows[0]["image_counts"]["A"], u64::from(browser));
        assert_eq!(rows[1]["image_counts"]["A"], 0, "{rows:?}");
    }
}

#[test]
fn labelled_planner_gets_a_frame_after_a_miss() {
    let mut b = Fake { planner_model: Some("fixture-planner"), chat: true, unchanged: true, ..Default::default() };
    let (_, rows) = simulate(
        &mut b, false, vec![mail_plan("press #1"), review(false), actor(BATCH_STOP)], 2, 4,
    );
    assert_eq!(rows[0]["image_counts"]["A"], 0);
    assert!(rows[0]["effect"].is_null());
    assert!(rows[0]["model_calls"]["B"].is_null());
    assert_eq!(rows[1]["image_counts"]["A"], 1);
}

#[test]
fn desktop_noul_accepts_only_numbers_or_the_canonical_object() {
    let questions = json!({"effect_landed":{"type":"noul"}});
    for n in [0.0, 0.96, 1.0] {
        assert_eq!(
            decider::parse(&json!({"effect_landed":n}).to_string(), &questions),
            Some(json!({"effect_landed":{"noul":n}}))
        );
    }
    for bad in [json!(-0.1), json!(1.1), json!("0.96"), json!({"noul":0.96,"extra":0})] {
        assert!(decider::parse(&json!({"effect_landed":bad}).to_string(), &questions).is_none());
    }
    for kind in ["choice", "score"] {
        let questions = json!({"effect_landed":{"type":kind}});
        assert!(decider::parse(r#"{"effect_landed":0.96}"#, &questions).is_none());
    }
}

#[test]
fn desktop_planner_reasks_before_dispatch() {
    for (mut reply, reason) in [
        (actor(r#"["replan",0,1,1,1,1,1,0]"#), "format"),
        (actor(r#"["last",0,0,1,1,1,1,0] press #1"#), "length"),
    ] {
        if reason == "length" {
            reply["choices"][0]["finish_reason"] = json!("length");
        }
        let mut b = Fake { chat: true, ..Fake::default() };
        let (result, rows) = simulate(&mut b, false, vec![reply, mail_plan(r#"done "readable""#)], 1, 2);
        assert_eq!(result["chat_decider_calls"], 2, "{result}");
        assert_eq!(rows[0]["reask_count"], 1);
        assert_eq!(rows[0]["reask_reasons"], json!([reason]));
        assert!(b.actions.is_empty());
    }
}

#[test]
fn a_planner_cut_off_at_the_cap_is_asked_again_with_the_least_allowed_effort() {
    let mut config = Config::default();
    config.model = "fixture-planner".into();
    config.desktop_decider_effort = Some("low".into());
    let ask = |config: &Config| {
        let mut body = json!({"options":decider::options(config, 2048, true)});
        let changed = decider::least_effort(config, &mut body);
        (changed, body["options"]["reasoning_effort"].clone())
    };
    // An effort the parent did not grant is never used.
    config.elastic = json!({"efforts":["low"]});
    assert_eq!(ask(&config), (false, json!("low")));
    config.elastic = json!({"efforts":["low","minimal"]});
    assert_eq!(ask(&config), (true, json!("minimal")));
    config.model = "claude-fixture".into();
    assert_eq!(ask(&config), (false, json!("low")));
}

#[test]
fn planner_reask_respects_call_budget() {
    for (allowance, expected) in [(1, 1), (3, 2)] {
        let mut b = Fake { chat: true, ..Fake::default() };
        let (result, rows) = simulate(
            &mut b, false,
            vec![actor("bad"), actor("still bad"), mail_plan(r#"done "unexpected""#)],
            1, allowance,
        );
        assert_eq!(result["stop_reason"], "decision_failed");
        assert_eq!(result["chat_decider_calls"], expected);
        assert_eq!(rows[0].get("reask_count").is_some(), expected == 2);
        assert!(b.actions.is_empty());
    }
}

#[test]
fn desktop_planner_does_not_reask_after_dispatch_or_blocked_submit() {
    let first = SEARCH.lines().next().unwrap();
    for (plan, stop, actions) in [
        (format!("{first}\ninvalid"), "decision_failed", 1),
        (r#"["last",0,0,1,1,1,1,0] key cmd+return"#.into(), "confirmation_required", 0),
    ] {
        let mut b = Fake { chat: true, effects: true, ..Fake::default() };
        let (result, rows) = simulate(&mut b, false, vec![actor(&plan)], 2, 4);
        assert_eq!(result["stop_reason"], stop, "{result}");
        assert_eq!(result["chat_decider_calls"], 1);
        assert!(rows.iter().all(|row| row.get("reask_count").is_none()));
        assert_eq!(b.actions.len(), actions);
    }
}

#[test]
fn a_done_that_denies_the_goal_is_asked_once_more_and_still_checked() {
    let done = |claim: f64| actor(&format!(r#"["last",{claim},0,1,1,1,1,0] done "Finished""#));
    let check = actor(&json!({
        "goal_done":{"noul":0.95},"effect_landed":{"noul":0.96},"recovery":{
            "choice":"continue","confidence":1,"probabilities":{
                "continue":1,"reground_visual":0,"replan_actor":0,"blocked_external":0}
        }
    }).to_string());
    for (second, expected) in [(1., "answered"), (0., "completion_unconfirmed")] {
        let mut b = Fake {
            planner_model: Some("fixture-planner"),
            chat: true,
            change: Some("label"),
            ..Default::default()
        };
        let replies =
            vec![actor(BATCH_PRESS), review(false), done(0.), done(second), check.clone()];
        let (result, rows) = simulate(&mut b, false, replies, 5, 10);
        assert_eq!(result["stop_reason"], expected, "{rows:?}");
        assert_eq!(rows.len(), 3, "{rows:?}");
        assert_eq!(rows[2]["model_calls"]["B"].is_object(), second == 1.);
        assert_eq!(b.actions.len(), 1);
    }
}

#[test]
fn a_missing_target_is_planned_again_only_once() {
    for again in [false, true] {
        let mut b = Fake {
            planner_model: Some("fixture-planner"),
            chat: true,
            ..Default::default()
        };
        let mut replies = vec![mail_plan("press #9")];
        if again {
            replies.push(mail_plan("press #8"));
        } else {
            replies.extend([mail_plan("press #1"), review(true)]);
        }
        let (result, rows) = simulate(&mut b, false, replies, 4, 8);
        assert_eq!(rows[0]["target_retry"], true, "{rows:?}");
        assert_eq!(rows[0]["outcome"], "continue");
        assert_eq!(rows.len(), 2, "{rows:?}");
        let expected = if again { "invalid_target" } else { "confirmation_required" };
        assert_eq!(result["stop_reason"], expected, "{rows:?}");
        assert!(b.actions.is_empty());
        assert_eq!(b.gate_requests.borrow().len(), usize::from(!again));
    }
}

#[test]
fn a_command_this_mode_cannot_send_is_planned_again_only_once() {
    for again in [false, true] {
        let mut b = Fake {
            planner_model: Some("fixture-planner"),
            chat: true,
            change: Some("no_keys"),
            ..Default::default()
        };
        let mut replies = vec![mail_plan("key escape")];
        if again {
            replies.push(mail_plan("key escape"));
        } else {
            replies.extend([mail_plan("press #1"), review(true)]);
        }
        let (result, rows) = simulate(&mut b, false, replies, 4, 8);
        assert_eq!(rows[0]["target_retry"], true, "{rows:?}");
        assert_eq!(rows.len(), 2, "{rows:?}");
        let expected = if again { "unsupported_in_background" } else { "confirmation_required" };
        assert_eq!(result["stop_reason"], expected, "{rows:?}");
        assert!(b.actions.is_empty());
        assert_eq!(b.gate_requests.borrow().len(), usize::from(!again));
    }
}

#[test]
fn broker_and_direct_plans_share_one_protocol() {
    let mut config = Config::default();
    let prompt = |c: &Config| plan::request(c, "fixture", &json!({})).unwrap()["messages"][0]["content"].clone();
    let direct = prompt(&config);
    config.broker_stdio = true;
    let broker = prompt(&config);
    assert_eq!(broker, direct);
    let text = broker.as_str().unwrap();
    assert!(text.starts_with(plan::PREFIX));
    assert_eq!(text.matches("goal_already_done").count(), 1);
}

#[test]
fn ordinary_conditions_reach_the_planner() {
    for goal in ["Enable dark mode if it is off", "When ready, enable notifications",
        "Check if tax > 8% and save draft", "Enable filter when load > 101%"] {
        let mut b = Fake { voice_goal: Some(goal), chat: true, ..Default::default() };
        let (r, _) = simulate(&mut b, false, vec![mail_plan(r#"fail "test""#)], 1, 2);
        assert_eq!(r["stop_reason"], "actor_stopped", "{goal}: {r}");
    }
    let mut b = live_panel(vec![]);
    b.mode = Some(Mode::Drive);
    let (r, _) = simulate(&mut b, false, vec![], 1, 2);
    assert_eq!(r["stop_reason"], "unsupported_condition");
}

#[test]
fn malformed_app_gets_the_format_retry() {
    let mut b = allowed_press();
    let (_, rows) = simulate(&mut b, false, vec![ask_actor_press(), actor("app Safari"),
        actor("press #1"), binary_decision(0.1, 1.), landed()], 1, 3);
    assert!(rows[0]["model_calls"]["actor_reask"].is_object());
    assert_eq!(b.actions, [Command::Press(1)]);
}

#[test]
fn initial_plan_bounds_text_and_marks_clipped_controls() {
    let mut b = Fake { chat: true, incomplete: true, change: Some("batch_browser"),
        lines: vec!["visible".into(), "x".repeat(70000)], ..Default::default() };
    simulate(&mut b, false, vec![mail_plan(r#"fail "test""#)], 1, 2);
    let plans = b.plans.borrow();
    assert_eq!(plans[0]["static_text"], json!(["visible"]));
    assert_eq!(plans[0]["ax_incomplete"], true);
}

#[test]
fn a_canvas_is_planned_on_its_own_grid() {
    let rect = [216., 90., 440., 220.];
    let space = plan::ImageSpace::canvas(rect).unwrap();
    let mut input = json!({"window":[0.,0.,900.,600.],"canvas":{"id":"#2","rect":rect},"recent":[],
        "ax":[{"id":"#1","label":"Save","rect":[10.,20.,30.,40.]}]});
    space.observation(&mut input);
    assert_eq!(input["canvas"]["rect"], json!([0, 0, 1000, 1000]));
    // A control outside the picture keeps its id and loses its position.
    assert_eq!(input["ax"][0], json!({"id":"#1","label":"Save"}));
    let prompt = plan::request(&Config::default(), "fixture", &input).unwrap().to_string();
    assert!(prompt.contains("shows only the canvas") && !prompt.contains("1024x576"));
    let mut drag = Command::Drag([0, 0], [500, 1000]);
    space.command(&mut drag).unwrap();
    assert_eq!(drag, Command::Drag([216, 90], [436, 309]));
    for p in [[-1, 5], [1001, 5], [5, 1001]] {
        assert_eq!(space.command(&mut Command::Click(p)).unwrap_err().to_string(), "invalid_target");
    }
    assert!(plan::ImageSpace::canvas([0., 0., 0., 9.]).is_none());
}
