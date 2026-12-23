use super::*;

#[test]
fn one_line_dsl_only() {
    for (text, cmd) in [
        ("press #1", Command::Press(1)),
        ("focus #96", Command::Focus(96)),
        (r#"set #2 "A \"雪\"""#, Command::Set(2, "A \"雪\"".into())),
        ("done \"ok\"\n", Command::Done("ok".into())),
        ("fail \"no\"", Command::Fail("no".into())),
    ] {
        assert_eq!(Command::parse(text).unwrap(), cmd);
    }
    for bad in [
        "press #0",
        "focus #-1",
        "press #01",
        "press #97",
        "press #1\npress #2",
        "click 1 2 3",
        "set #1 abc",
        "set #1 \"{{secret}}\"",
        "set #1 \"a\\nb\"",
        "fail \"\"",
        "done \"a\" extra",
    ] {
        assert!(Command::parse(bad).is_err(), "{bad}");
    }
}

#[test]
fn rejected_actor_line_shapes() {
    let long = "x".repeat(4097);
    for (line, shape) in [
        (" \n", "empty"),
        (long.as_str(), "too_long"),
        ("`wait`", "fenced"),
        ("```\npress #1\n```", "fenced"),
        ("wait\n\npress #1", "multiline"),
        ("  press #1 \n", "surrounding_space"),
        ("wait.\n", "trailing_punctuation"),
        ("press #1。", "trailing_punctuation"),
        ("Action: press #1", "prefixed"),
        ("Command: wait", "prefixed"),
        ("> click 1 2", "prefixed"),
        ("  {\"action\":\"press #3\"}", "json"),
        ("[\"wait\"]", "json"),
        ("Press #3", "wrong_case"),
        ("WAIT", "wrong_case"),
        ("I will press #3", "embedded"),
        ("Try \"press #3\" next", "embedded"),
        ("操作は「wait」です", "embedded"),
        (r#"Try 'set #2 "private text"'."#, "embedded"),
        ("I will press #97", "unknown_verb"),
        ("suppress #3", "unknown_verb"),
        ("please waitlist", "unknown_verb"),
        ("I will\npress #3", "multiline"),
        ("Action: invent #1", "unknown_verb"),
        ("press #97", "bad_argument"),
        ("wait..", "unknown_verb"),
        ("click", "bad_argument"),
    ] {
        assert!(Command::parse(line).is_err());
        assert_eq!(line_shape(line), shape);
    }
}

#[test]
fn protected_apps_and_invalid_scopes() {
    for name in [
        "hrns",
        "com.apple.Terminal",
        "com.googlecode.iterm2",
        "Ghostty",
        "Alacritty",
        "net.kovidgoyal.kitty",
        "SecurityAgent",
        "System Settings",
        "com.apple.systempreferences",
        "Keychain Access",
        "1Password",
        "com.bitwarden.desktop",
        "KeePassXC",
        "Dashlane",
        "com.apple.Passwords",
        "Warp",
    ] {
        assert!(denied(name), "{name}")
    }
    assert!(!denied("com.apple.TextEdit"));
    for v in [
        json!({"goal":"do it"}),
        json!({"goal":"g","target_app":"x","mode":"drive"}),
        json!({"goal":"g","target_app":"x","max_steps":61}),
        json!({"goal":"g","target_app":"x","pid":3}),
    ] {
        assert!(Job::parse(&v.to_string(), &Config::default()).is_err());
    }
}

#[test]
fn candidate_slots_and_secure_fields() {
    let mut ax = (1..=96).map(element).collect::<Vec<_>>();
    ax[0].enabled = false;
    ax[1].role = "AXSecureTextField".into();
    ax[1].set = true;
    ax[2].press = false;
    let (criteria, cmds) = candidates(&ax, Mode::Background);
    assert_eq!(criteria.as_object().unwrap().len(), 16);
    assert!(criteria["ask_actor"].is_string());
    assert_eq!(cmds[0], Command::Focus(3));
    assert_eq!(cmds[14], Command::Press(17));
    for cmd in [
        Command::Press(1),
        Command::Focus(2),
        Command::Set(2, "x".into()),
        Command::Set(3, "x".into()),
    ] {
        assert!(cmd.target(&ax).is_none());
    }
}

#[test]
fn target_must_still_match() {
    let expected = element(1);
    assert!(unchanged(&expected, Some(&expected), true));
    assert!(!unchanged(&expected, None, true));
    assert!(!unchanged(&expected, Some(&expected), false));
    let mut moved = expected.clone();
    moved.rect[0] += 1.;
    assert!(!unchanged(&expected, Some(&moved), true));
    moved = expected.clone();
    moved.label = "Pay".into();
    assert!(!unchanged(&expected, Some(&moved), true));
}

#[test]
fn visibility_requires_an_opted_in_parent() {
    let mut args = Args::parse_from(
        [
            "--preset",
            "full",
            "--extensions",
            "+desktop_use",
            "--access",
            "full",
            "-p",
            "x",
        ]
        .into_iter()
        .map(String::from),
    )
    .unwrap()
    .unwrap();
    let config = Config::default();
    args.launched_by_hrns = false;
    args.parent_pid_marker = false;
    assert!(enabled(&args, &config));
    args.daemon = Some("/queue".into());
    assert!(!enabled(&args, &config));
    args.daemon = None;
    args.task = Some(crate::config::TaskInput::Pipe(3));
    assert!(!enabled(&args, &config));
    args.task = None;
    args.launched_by_hrns = true;
    assert!(!enabled(&args, &config));
    args.tui_ask_worker = true;
    assert!(enabled(&args, &config));
    // The ordinary interactive worker can also expose queue tools. It is not the daemon.
    args.tui_queue_worker = Some("/queue".into());
    assert!(enabled(&args, &config));
    args.web = true;
    args.launched_by_hrns = false;
    args.tui_ask_worker = false;
    assert!(!enabled(&args, &config));
    // A previous Web prompt may already have attached the shared queue.
    assert!(eligible(&args, &config));
    args.launched_by_hrns = true;
    args.tui_ask_worker = true;
    args.web = false;
    args.web_worker = true;
    assert!(!enabled(&args, &config));
    #[cfg(target_os = "macos")]
    {
        let mut config = config.clone();
        config.desktop_web_use = true;
        config.desktop_live_view = true;
        assert!(!enabled(&args, &config));
        let grant = WebGrant { parent: unsafe { libc::getppid() }, deadline_ns: clock_ns() + 5_000_000_000, tailnet: false };
        args.desktop_grant = Some(grant);
        assert!(enabled(&args, &config));
        args.desktop_grant = Some(WebGrant { deadline_ns: 0, ..grant });
        assert!(!enabled(&args, &config));
        args.desktop_grant = Some(WebGrant { tailnet: true, ..grant });
        assert!(!enabled(&args, &config));
        config.desktop_live_view_tailnet = true;
        assert!(!enabled(&args, &config));
        config.desktop_web_use_tailnet = true;
        assert!(enabled(&args, &config));
        config.desktop_live_view = false;
        assert!(!enabled(&args, &config));
        config.desktop_live_view = true;
        config.executor_socket = Some("/tmp/not-used".into());
        assert!(!enabled(&args, &config));
        config.executor_socket = None;
        args.resume = true;
        assert!(!enabled(&args, &config));
        args.resume = false;
        args.followup_ids.push("queue".into());
        assert!(!enabled(&args, &config));
        args.followup_ids.clear();
        args.task = Some(crate::config::TaskInput::Pipe(3));
        assert!(!enabled(&args, &config));
    }
    args.extensions = None;
    assert!(!enabled(&args, &config));
}

#[test]
fn web_desktop_never_confirms_and_preserves_the_operator_uncertainty_policy() {
    for unattended in [false, true] {
        for label in ["Send", "Confirm Delete", "Pay", "Grant permission", "Confirm Purchase", "Overwrite"] {
            let mut b = gate_fixture(label, "AXTextField", "Chat");
            b.web = true;
            b.interactive = true;
            b.unattended = unattended;
            let (r, _) = simulate(&mut b, false, vec![decision(), review(false)], 1, 3);
            assert_eq!(r["stop_reason"], "confirmation_required", "{label}: {r}");
            assert_eq!(b.prompts, 0);
            assert!(b.actions.is_empty());
        }
        let mut secure = gate_fixture("OK", "AXSecureTextField", "");
        secure.chat = true;
        secure.web = true;
        secure.interactive = true;
        secure.unattended = unattended;
        let (r, _) = simulate(&mut secure, false, vec![actor(r#"["last",0,0,1,1,1,1,0] key tab"#)], 1, 3);
        assert_eq!(r["stop_reason"], "confirmation_required");
        assert!(secure.actions.is_empty() && secure.prompts == 0);

        let mut a = decision();
        a["answers"]["pick_action"]["confidence"] = json!(0.59);
        let mut b = Fake { web: true, interactive: true, unattended, ..Default::default() };
        let (r, _) = simulate(&mut b, false, vec![a, actor("press #1"), review(false), landed()], 1, 3);
        assert_eq!(b.prompts, 0);
        assert_eq!(b.actions.len(), usize::from(unattended), "{r}");
        if !unattended { assert_eq!(r["stop_reason"], "confirmation_required"); }

        let mut b = Fake { web: true, interactive: true, unattended, locked: true, ..Default::default() };
        let (r, _) = simulate(&mut b, false, vec![decision()], 1, 3);
        assert_eq!(r["stop_reason"], "screen_locked");
        assert!(b.actions.is_empty());
    }
}

#[cfg(target_os="macos")]
#[test]
fn web_desktop_excludes_a_second_run_in_the_same_root() {
    let root = crate::supervisor::scoped::Directory::new().unwrap();
    let lock = run::lock(&root.0).unwrap().unwrap();
    assert!(run::lock(&root.0).unwrap().is_none());
    drop(lock);
    assert!(run::lock(&root.0).unwrap().is_some());
}

#[cfg(target_os="macos")]
#[test]
fn web_desktop_refuses_drive_and_guide_even_with_permission() {
    let root = crate::supervisor::scoped::Directory::new().unwrap();
    let config = Config { desktop_allow_drive: true, desktop_unattended: true, ..Default::default() };
    let mut provider = Provider::new(config.clone(), None, &root.0).unwrap();
    for mode in ["drive", "guide"] {
        let input = json!({"goal":"next","target_app":"Calculator","mode":mode});
        let r = operate(&root.0, &config, &mut provider, &input.to_string(),
            Interaction { web:true, direct:false, session:Some("main"), prompt:"fixture" }, None, &|| false);
        assert_eq!(r["stop_reason"], "unsupported_web_mode");
    }
}

#[test]
fn nested_lua_turns_cannot_disclose_or_run_the_tool() {
    let lua = mlua::Lua::new();
    lua.load(
        r#"
        host={operate_desktop=function() called=true end}
        hrns={on=function(_,fn) hook=fn end,object=function(v) return v end,
            encode=function() return "{}" end, tool=function(t) spec=t end}
    "#,
    )
    .exec()
    .unwrap();
    lua.load(include_str!("../../../lua/desktop_use.lua"))
        .exec()
        .unwrap();
    lua.load(
        r#"
        local req={tools={{["function"]={name="read"}},{["function"]={name=spec.name}}}}
        hook(req,{depth=0})
        assert(#req.tools==2)
        hook(req,{depth=1})
        assert(#req.tools==1 and req.tools[1]["function"].name=="read")
        assert(not pcall(spec.run,{}, {depth=1}) and not called)
    "#,
    )
    .exec()
    .unwrap();
}

#[test]
fn actor_lines_are_mode_and_window_scoped() {
    let window = [-20., 10., 200., 200.];
    for line in [
        r#"circle #2 "here""#,
        r#"label -20 10 "雪""#,
        "arrow 1 10 179 209",
        r#"say "go""#,
        "click 0 10",
        r#"type "typed data""#,
        "key cmd+s",
        "scroll 10 40 0 -360",
    ] {
        let cmd = Command::parse(line).unwrap();
        assert_eq!(cmd.line(), line);
        let annotation = matches!(
            cmd,
            Command::Circle(..) | Command::Label(..) | Command::Arrow(..) | Command::Say(_)
        );
        assert_eq!(cmd.permitted(Mode::Guide, window), annotation);
        assert_eq!(cmd.permitted(Mode::Drive, window), !annotation);
        assert!(!cmd.permitted(Mode::DryRun, window));
        assert_eq!(cmd.permitted(Mode::Background, window), !annotation);
        assert!(!cmd.action().contains("typed data"));
    }
    for line in [
        "click 180 10",
        "scroll 0 210 -3 1",
        "click -21 10",
        "arrow 0 30 0 9",
        "label 20 0 \"x\"",
    ] {
        let cmd = Command::parse(line).unwrap();
        assert!(!cmd.permitted(Mode::Guide, window) && !cmd.permitted(Mode::Drive, window));
    }
    for bad in [
        "circle #97 \"a\"",
        "type \"{{secret}}\"",
        "click 1.5 2",
        "scroll 1 2 0 0",
        "scroll 1 2 0 -2147483648",
        "key cmd+tab",
        "key cmd+space",
        "type \"x\"\nkey return",
        "arrow 1 2 3",
        "say \"\"",
    ] {
        assert!(Command::parse(bad).is_err(), "{bad}");
    }
}

#[test]
fn drive_requires_explicit_operator_boolean() {
    let root = crate::supervisor::scoped::Directory::new().unwrap();
    let path = root.0.join("config.json");
    let args = Args::parse_from(
        ["--preset", "full", "--config", path.to_str().unwrap()]
            .into_iter()
            .map(str::to_owned),
    )
    .unwrap()
    .unwrap();
    let input = r#"{"mode":"drive","goal":"focus","target_app":"Fixture"}"#;
    for flag in [json!(false), json!(true), json!("true")] {
        fs::write(&path, json!({"desktop_allow_drive":flag}).to_string()).unwrap();
        let config = Config::load(&args);
        if !flag.is_boolean() {
            assert!(config.is_err());
            continue;
        }
        let config = config.unwrap();
        assert_eq!(
            config.to_json().get("desktop_allow_drive").is_some(),
            flag == true
        );
        assert_eq!(Job::parse(input, &config).is_ok(), flag == true);
    }
}

#[test]
fn desktop_ax_targets_restrict_background_before_dispatch() {
    let press = r#"["last",0,0,1,1,1,1,0] press #1"#;
    for (targets, reply, stop) in [
        (vec![], "press #1", "invalid_answer"),
        (vec![], r#"done "answer""#, "answered"),
        (vec![["AXButton", "Other"]], press, "target_denied"),
        (vec![["AXTab", "Next"]], press, "target_denied"),
        (vec![["AXButton", "Next"]], r#"["last",0,0,1,1,1,0,1] press #1"#, "confirmation_required"),
        (vec![["AXButton", "Next"]], press, "answered"),
    ] {
        let read = targets.is_empty();
        let mut b = Fake {
            ax_targets: Some(targets.into_iter().map(|pair| pair.map(String::from)).collect()),
            chat: true,
            planner_model: Some("fixture-planner"),
            unattended: true,
            effects: true,
            voice_goal: Some("Inspect this folder"),
            lines: vec!["answer".into()],
            ..Default::default()
        };
        let mut replies = vec![actor(reply)];
        if !read && stop == "answered" {
            replies.push(review(false));
        }
        let (result, rows) = simulate(&mut b, false, replies, 1, 3);
        assert_eq!(result["stop_reason"], stop, "{rows:?}");
        assert_eq!(b.actions.len(), usize::from(!read && stop == "answered"));
        if read {
            assert_eq!(rows[0]["lane"], "answer");
        }
    }
}

#[test]
fn denied_target_records_names_without_field_values() {
    for command in ["focus #2", r#"set #2 "private input""#] {
        let mut b = gate_fixture("Search", "AXTextField", "Address");
        b.chat = true;
        b.ax_targets = Some(vec![
            ["AXTextField".into(), "Project".into()],
            ["AXButton".into(), "Search".into()],
        ]);
        let line = format!(r#"["last",0,0,1,1,1,1,0] {command}"#);
        let (result, rows) = simulate(&mut b, false, vec![actor(&line)], 1, 3);
        assert_eq!(result["stop_reason"], "target_denied", "{rows:?}");
        assert_eq!(
            rows[0]["denied_target"],
            json!({"role":"AXTextField","label":"Address"})
        );
        assert_eq!(rows[0]["desktop_ax_targets"], json!(b.ax_targets));
        assert!(!rows[0].to_string().contains("private input"));
        assert!(b.actions.is_empty());
    }
    // A popup's selection or a row's cell contents can supply its fallback name.
    for role in ["AXPopUpButton", "AXRow"] {
        let mut b = allowed_press();
        let control = &mut b.controls.as_mut().unwrap()[0];
        control.role = role.into();
        control.label = "private selection".into();
        let (_, rows) = simulate(&mut b, false, vec![decision(), landed()], 1, 3);
        assert_eq!(rows[0]["denied_target"], json!({"role":role,"label":null}));
        assert!(!rows[0].to_string().contains("private selection"));
    }
}

#[test]
fn desktop_selection_and_nondefault_config() {
    let tmp = crate::supervisor::scoped::Directory::new().unwrap();
    let path = tmp.0.join("config.json");
    let args = Args::parse_from(
        ["--preset", "full", "--config", path.to_str().unwrap()]
            .into_iter()
            .map(str::to_owned),
    )
    .unwrap()
    .unwrap();
    let load = |v: Value| {
        fs::write(&path, v.to_string()).unwrap();
        Config::load(&args)
    };
    let default = load(json!({"desktop_decider":"chat","voice_mode":"push-to-talk"})).unwrap();
    assert_eq!(default.desktop_decider(), "chat");
    assert!(default.to_json().get("desktop_ax_targets").is_none());
    for targets in [json!([]), json!([["AXButton", "Next"]])] {
        let c = load(json!({"desktop_ax_targets": targets})).unwrap();
        assert_eq!(c.to_json()["desktop_ax_targets"], targets);
    }
    for bad in [json!(null), json!(["Next"]), json!([["AXButton", "a".repeat(48)]])] {
        assert!(load(json!({"desktop_ax_targets": bad})).is_err());
    }
    for key in [
        "desktop_decider",
        "desktop_decider_model",
        "desktop_decider_effort",
        "voice_mode",
        "voice_locale",
        "voice_target_app",
    ] {
        assert!(default.to_json().get(key).is_none());
    }
    assert_eq!(
        load(json!({"desktop_decider_effort":"minimal"}))
            .unwrap()
            .to_json()["desktop_decider_effort"],
        "minimal"
    );
    assert!(load(json!({"desktop_decider_effort":"bad!"})).is_err());
    assert_eq!(default.desktop_call_timeout_ms, 15_000);
    assert!(default.to_json().get("desktop_call_timeout_ms").is_none());
    assert!(
        load(json!({"desktop_call_timeout_ms":15000}))
            .unwrap()
            .to_json()
            .get("desktop_call_timeout_ms")
            .is_none()
    );
    assert_eq!(
        load(json!({"desktop_call_timeout_ms":37}))
            .unwrap()
            .to_json()["desktop_call_timeout_ms"],
        37
    );
    assert_eq!(default.desktop_feedback_ms, 250);
    assert_eq!(default.desktop_pointer_speed, pointer::PointerSpeed::Normal);
    for speed in ["slow", "normal", "fast", "instant"] {
        let c = load(json!({"desktop_pointer_speed":speed,"desktop_feedback_ms":250}))
            .unwrap()
            .to_json();
        assert!(c.get("desktop_feedback_ms").is_none());
        assert_eq!(
            c.get("desktop_pointer_speed").and_then(Value::as_str),
            (speed != "normal").then_some(speed)
        );
    }
    assert_eq!(
        load(json!({"desktop_feedback_ms":0})).unwrap().to_json()["desktop_feedback_ms"],
        0
    );
    for bad in [
        json!({"desktop_pointer_speed":"rapid"}),
        json!({"desktop_call_timeout_ms":0}),
        json!({"desktop_call_timeout_ms":1_800_001}),
        json!({"desktop_call_timeout_ms":"15000"}),
        json!({"desktop_feedback_ms":5001}),
        json!({"desktop_feedback_ms":-1}),
    ] {
        assert!(load(bad).is_err());
    }
    let grant = json!({"decision":{"max_calls":3,"models":{"clef-2":"cloudflare"}}});
    let auto = load(json!({"elastic":grant})).unwrap();
    assert_eq!(auto.desktop_decider(), "clef-2");
    assert!(auto.to_json().get("desktop_decider").is_none());
    for name in ["clef", "clef-flash", "chat"] {
        let c = load(
            json!({"desktop_decider":name,"desktop_decider_model":"fast","elastic":grant,
            "voice_locale":"ja-JP","voice_mode":"open","voice_target_app":"Fixture"}),
        )
        .unwrap();
        assert_eq!(c.desktop_decider(), name);
        let v = c.to_json();
        assert_eq!(v["desktop_decider"], name);
        assert_eq!(v["desktop_decider_model"], "fast");
        assert_eq!(v["voice_mode"], "open");
        assert_eq!(v["voice_locale"], "ja-JP");
        assert_eq!(v["voice_target_app"], "Fixture");
        let budget = json!({"requests_remaining":2,"decision_calls_remaining":1});
        assert!(!decider::available(&c, &budget));
        let mut allowed = c;
        allowed.elastic["models"] = json!(["fast"]);
        assert_eq!(decider::available(&allowed, &budget), name == "chat");
    }
    for bad in [
        json!({"desktop_decider":"unknown"}),
        json!({"voice_locale":false}),
        json!({"voice_target_app":" "}),
        json!({"voice_mode":"auto"}),
    ] {
        assert!(load(bad).is_err());
    }
}

#[test]
fn edges_removed_decider_is_refused() {
    let tmp = crate::supervisor::scoped::Directory::new().unwrap();
    let path = tmp.0.join("config.json");
    let args = Args::parse_from(
        ["--preset", "full", "--config", path.to_str().unwrap()]
            .into_iter()
            .map(str::to_owned),
    )
    .unwrap()
    .unwrap();
    let load = |v: Value| {
        fs::write(&path, v.to_string()).unwrap();
        Config::load(&args)
    };
    for settings in [
        json!({"desktop_decider":"jev"}),
        json!({"elastic":{"decision":{"models":{"jev":"openrouter"},"max_calls":24}}}),
        json!({"elastic":{"decision":{"models":{"jev":"https://example.invalid"}}}}),
    ] {
        let error = load(settings).err().expect("retired decider accepted");
        assert!(error.to_string().contains("jev"), "{error}");
    }
}

#[test]
fn locked_session_allows_frames_menu_and_scroll_without_controls() {
    for goal in ["scroll down", "scroll up", "検索バーを開いて"] {
        let mut b = Fake {
            locked: true,
            change: Some("no_controls"),
            voice_goal: Some(goal),
            ..Default::default()
        };
        let (r, rows) = simulate(&mut b, false, vec![], 1, 1);
        assert_eq!(r["stop_reason"], "answered", "{r}");
        assert_eq!(rows[0]["controls"], 0);
        assert_eq!(
            rows[0]["dispatch"],
            if goal.starts_with("scroll") {
                "pid_key"
            } else {
                "ax"
            }
        );
        assert_eq!(rows[0]["frame"], "available");
        assert!(b.captures >= 2);
        assert_eq!(b.actions, [spoken::shortcut(goal, false).unwrap()]);
    }
    for goal in ["What color is on the screen?", "Read this"] {
        let mut b = Fake {
            locked: true,
            change: Some("no_controls"),
            voice_goal: Some(goal),
            lines: vec!["stale".into()],
            ..Default::default()
        };
        let (r, _) = simulate(&mut b, false, vec![actor(r#"done "blue""#)], 1, 1);
        assert_eq!(r["answer"], "blue");
        assert_eq!(r["frames_sent"], 1);
        assert!(b.actions.is_empty());
    }
}

#[test]
fn locked_session_blocks_controls_even_if_exposed() {
    for mode in [Mode::Drive, Mode::Guide] {
        let mut b = Fake {
            mode: Some(mode),
            locked: true,
            ..Default::default()
        };
        let (r, _) = simulate(&mut b, false, vec![], 1, 1);
        assert_eq!(r["stop_reason"], "screen_locked");
        assert_eq!(b.observations, 0);
    }
    for goal in ["Press Next", "Type apple into Draft"] {
        let mut b = Fake {
            locked: true,
            voice_goal: Some(goal),
            ..Default::default()
        };
        let (r, _) = simulate(&mut b, false, vec![], 1, 1);
        assert_eq!(r["stop_reason"], "screen_locked");
        assert!(b.actions.is_empty());
    }
    for change in ["no_window", "empty"] {
        let mut b = Fake {
            locked: true,
            change: Some(change),
            voice_goal: Some("What color is on the screen?"),
            ..Default::default()
        };
        let (r, _) = simulate(&mut b, false, vec![], 1, 1);
        assert_eq!(r["stop_reason"], "screen_locked");
        assert_eq!(r["actor_calls"], 0);
    }
    let mut b = Fake {
        locked: true,
        ..Default::default()
    };
    let (r, _) = simulate(&mut b, true, vec![decision()], 1, 1);
    assert_eq!(r["stop_reason"], "dry-run");
    assert_eq!(b.captures, 1);
    assert!(b.actions.is_empty());
}

#[test]
fn background_menu_gates_and_drive_actor_scope() {
    assert_eq!(Command::parse(r#"key "cmd+f""#).unwrap(), Command::Key("cmd+f".into()));
    assert!(Command::parse("key cmd+q").is_err());
    for (mode, key, expected) in [
        (Mode::Background, "cmd+s", "confirmation_required"),
        (Mode::Background, "return", "confirmation_required"),

        (Mode::Drive, "cmd+f", "invalid_actor_command"),
        (Mode::Drive, "escape", "invalid_actor_command"),
    ] {
        let mut b = Fake { mode: Some(mode), unattended: true, chat: true, ..Default::default() };
        let line = format!(r#"["last",0,0,1,1,1,1,0] key {key}"#);
        let (r, _) = simulate(&mut b, false, vec![actor(&line)], 1, 3);
        assert_eq!(r["stop_reason"], expected, "{r}");
        assert!(b.actions.is_empty());
    }
}

#[test]
fn locked_chat_plan_cannot_dispatch_window_input() {
    for cmd in [
        "press #1",
        "focus #2",
        r#"set #2 "apple""#,
        "click 152 38",
        r#"type "a""#,
        "key return",
        "key escape",
        "key delete",
        "key tab",
    ] {
        let mut b = Fake {
            locked: true,
            chat: true,
            change: Some("no_controls"),
            ..Default::default()
        };
        let plan = actor(&format!(r#"["last",0,0,1,1,1,1,0] {cmd}"#));
        let (r, _) = simulate(&mut b, false, vec![plan], 1, 3);
        assert_eq!(r["stop_reason"], "screen_locked", "{cmd}: {r}");
        assert!(b.actions.is_empty());
        assert_eq!(r["frames_sent"], 1);
    }
}

#[test]
fn locked_scroll_posts_only_navigation() {
    for (dx, dy, key) in [
        (0, -100, "pagedown"),
        (0, 100, "pageup"),
        (20, 1, "left"),
        (-20, 0, "right"),
    ] {
        assert_eq!(Command::Scroll([25, 40], dx, dy).locked_scroll(), Some(key));
    }
    for key in ["up", "down", "left", "right", "pageup", "pagedown"] {
        assert_eq!(Command::Key(key.into()).locked_scroll(), Some(key));
        assert_eq!(key_code(key).unwrap().1, 0);
    }
    for key in ["cmd+f", "cmd+a", "return", "tab", "delete", "escape"] {
        assert!(Command::Key(key.into()).locked_scroll().is_none());
    }
}

#[test]
fn settings_questions_and_empty_scope_can_only_answer() {
    for goal in [
        "What does the screen say?",
        "Read System Settings and tell me which appearance mode is currently selected.",
    ] {
        let mut b = Fake {
            target_app: Some("com.apple.systempreferences"),
            voice_goal: Some(goal),
            ax_targets: (!spoken::question(goal)).then(Vec::new),
            ..Default::default()
        };
        let (result, rows) = simulate(&mut b, false, vec![actor(r#"done "Dark""#)], 1, 3);
        assert_eq!(result["answer"], "Dark");
        assert_eq!(rows[0]["lane"], "answer");
        assert!(b.actions.is_empty());
        for cmd in [
            "press #1",
            "focus #2",
            r#"set #2 "x""#,
            "key return",
            "key cmd+s",
            "scroll 25 40 0 50",
            "click 25 40",
            r#"type "x""#,
        ] {
            let (result, _) = simulate(&mut b, false, vec![actor(cmd)], 1, 3);
            assert_eq!(result["stop_reason"], "invalid_answer", "{cmd}");
            assert!(b.actions.is_empty());
        }
    }
}

#[test]
fn settings_input_and_other_protected_reads_are_denied_before_observation() {
    for app in [
        "System Settings",
        "com.apple.systempreferences",
        "com.apple.Passwords",
        "com.apple.Terminal",
    ] {
        let read = matches!(app, "com.apple.Passwords" | "com.apple.Terminal");
        let mut b = Fake {
            target_app: Some(app),
            voice_goal: Some(if read {
                "Read the screen"
            } else {
                "Press Next"
            }),
            ax_targets: read.then(Vec::new),
            ..Default::default()
        };
        let (r, _) = simulate(&mut b, false, vec![actor(r#"done "Dark""#)], 1, 3);
        assert_eq!(r["stop_reason"], "target_denied", "{app}");
        assert_eq!(b.observations, 0);
        assert!(b.actions.is_empty());
    }
}

#[test]
fn settings_fail_keeps_a_bounded_reason_without_an_answer() {
    let mut b = Fake {
        target_app: Some("com.apple.systempreferences"),
        voice_goal: Some("What does the screen say?"),
        ax_targets: Some(vec![]),
        ..Default::default()
    };
    let reason = "表示を判別できません".repeat(24);
    let (r, rows) = simulate(
        &mut b,
        false,
        vec![actor(&format!("fail {}", json!(reason)))],
        1,
        3,
    );
    assert_eq!(r["stop_reason"], "actor_stopped");
    assert_eq!(
        rows[0]["actor_stop_reason"],
        reason.chars().take(180).collect::<String>()
    );
    assert!(r["answer"].is_null() && b.actions.is_empty());
}

#[test]
fn settings_answer_supplements_incomplete_choices_with_a_frame() {
    let settings = || Fake {
        target_app: Some(SETTINGS),
        voice_goal: Some("Which appearance mode is currently selected?"),
        ax_targets: Some(vec![]),
        lines: vec!["Appearance".into()],
        ..Default::default()
    };
    let choice = |role: &str, label: &str, selected| run::ReadChoice {
        role: role.into(), label: label.into(), selected,
    };
    let mut b = settings();
    b.change = Some("appearance");
    b.choices = vec![
        choice("AXRadioButton", "Dark", Some(false)),
        choice("AXCheckBox", "Light", Some(true)),
        choice("AXCheckBox", "Auto", None),
    ];
    for (case, frames) in [("unknown Auto", 1), ("all known", 0)] {
        if frames == 0 {
            b.change = None;
            b.controls = Some(vec![]);
            b.choices[2].selected = Some(false);
        }
        let (result, rows) = simulate(&mut b, false, vec![actor(r#"done "Light""#)], 1, 2);
        if frames == 1 {
            assert_eq!(result["answer"], "Light", "{case}");
        }
        assert_eq!(rows[0]["image_counts"]["answer"], frames, "{case}");
        assert!(b.actions.is_empty(), "{case}");
    }

    for (case, reply, stop) in [
        ("sidebar", r#"fail "Unknown""#, None),
        ("unrelated selection", r#"done "Light""#, Some("answered")),
        ("input", "press #1", Some("invalid_answer")),
    ] {
        let mut b = settings();
        if stop.is_none() {
            b.voice_goal = Some("Read System Settings and tell me which appearance mode is currently selected.");
            b.lines.push("General".into());
        } else {
            b.controls = Some(
                ["Light", "Dark", "Auto"].into_iter().enumerate()
                    .map(|(i, label)| Element { label: label.into(), selected: None, ..element(i + 1) })
                    .collect(),
            );
            b.choices = vec![choice("AXCheckBox", "Show scroll bars", Some(true))];
        }
        let (result, rows) = simulate(&mut b, false, vec![actor(reply)], 1, 2);
        assert_eq!(rows[0]["image_counts"]["answer"], 1, "{case}");
        assert!(b.actions.is_empty(), "{case}");
        if let Some(stop) = stop {
            assert_eq!(result["frames_sent"], 1, "{case}");
            assert_eq!(result["stop_reason"], stop, "{case}");
        }
    }
}

#[test]
fn job_rejects_unbound_duplicate_or_drive_multi_app() {
    let cfg = mail_config();
    for (apps, mode, reason) in [
        (json!(["TextEdit", "Other"]), "background", "app_not_bound"),
        (
            json!(["Safari", "Safari"]),
            "background",
            "duplicate_target_app",
        ),
        (
            json!(["TextEdit", "Safari"]),
            "drive",
            "unsupported_mode_for_multi_app",
        ),
        (
            json!(["TextEdit", "Safari"]),
            "guide",
            "unsupported_mode_for_multi_app",
        ),
    ] {
        let input = json!({"goal":"g","target_apps":apps,"mode":mode});
        assert_eq!(
            Job::parse(&input.to_string(), &cfg)
                .err()
                .unwrap()
                .to_string(),
            reason
        );
    }
    assert!(
        Job::parse(
            r#"{"goal":"g","target_apps":["Safari"],"target_app":"TextEdit"}"#,
            &cfg
        )
        .is_err()
    );
    assert!(Job::parse(r#"{"goal":"g","target_app":"Other"}"#, &cfg).is_err());
    assert!(Job::parse(r#"{"goal":"g","target_app":"Safari"}"#, &cfg).is_ok());
}

#[test]
fn single_json_action_uses_existing_press_review() {
    let mut b = allowed_press();
    let (r, rows) = simulate(
        &mut b,
        false,
        vec![
            ask_actor_press(),
            actor(r#"{"command":"press","id":1}"#),
            binary_decision(0.1, 1.),
            landed(),
        ],
        1,
        3,
    );
    assert_eq!(b.actions, [Command::Press(1)], "{r}");
    assert_eq!(r["actor_calls"], 1);
    assert_eq!(rows[0]["gate_reason"], "actor_press_safe");
}

#[test]
fn single_json_rejects_ambiguous_or_oversized_commands() {
    for line in [
        r#"{"command":"press","id":"1"}"#,
        r#"{"command":"press","id":1,"id":2}"#,
        r#"{"command":"press","id":1,"text":null}"#,
        r#"{"command":"press","id":97}"#,
        r#"{"command":"wait","id":1}"#,
        r#"Try {"command":"press","id":1}"#,
        r#"{"command":"press","id":1} {"command":"wait"}"#,
        r#"{"command":"press","id":1,"command":"key","key":"cmd+return"}"#,
        &format!(r#"{{"command":"type","text":"{}"}}"#, "x".repeat(2049)),
    ] {
        let mut b = Fake::default();
        let (r, _) = simulate(
            &mut b,
            false,
            vec![ask_actor_press(), actor(line), actor(line)],
            1,
            3,
        );
        assert!(b.actions.is_empty() && b.previews.is_empty(), "{line}");
        assert_ne!(r["status"], "answered");
    }
}

#[test]
fn quoted_mixed_case_keys_keep_the_allowlist() {
    for key in ["cmd+s", "cmd+a", "tab", "return", "delete", "left", "right", "up",
        "down", "cmd+f", "cmd+z", "escape"] {
        let upper = key.to_uppercase();
        for line in [format!("key {upper}"), format!("key \"{upper}\"")] {
            assert_eq!(Command::parse(&line).unwrap(), Command::Key(key.into()));
        }
    }
    assert!(Command::parse("key \"CMD+Q\"").is_err());
}

#[test]
fn single_app_slot_requires_an_explicit_literal() {
    for literal in [false, true] {
        let mut b = Fake { chat: true, voice_goal: literal.then_some("Type $m1"), ..Default::default() };
        let (_, rows) = simulate(&mut b, false, vec![mail_plan(r#"set #2 "$m1""#)], 1, 2);
        assert_eq!(!b.actions.is_empty(), literal, "{rows:?}");
        if !literal {
            assert_eq!(rows[0]["actor_failure"], "memory_slot_empty");
        }
    }
}
