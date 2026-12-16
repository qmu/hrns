use super::{
    policy::*,
    run::{self, Backend, View},
    *,
};
use crate::error::Result;
use std::{fs, os::unix::fs::PermissionsExt};

fn element(n: usize) -> Element {
    Element {
        id: format!("#{n}"),
        role: "AXButton".into(),
        label: "Next".into(),
        enabled: true,
        focused: false,
        rect: [10., 20., 30., 40.],
        press: true,
        focus: true,
        set: false,
    }
}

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
        "click 1 2",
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
fn thresholds_fail_closed() {
    let actions = [Command::Press(1)];
    let mut p = json!({"choice":"c1","probabilities":{"c1":0.75},"confidence":0.60});
    assert_eq!(pick(&p, &actions), Some(Command::Press(1)));
    for (path, value) in [
        ("/choice", json!("ask_actor")),
        ("/choice", json!("c2")),
        ("/probabilities/c1", json!(0.749)),
        ("/confidence", json!(0.599)),
        ("/confidence", Value::Null),
    ] {
        let mut v = p.clone();
        *v.pointer_mut(path).unwrap() = value;
        assert!(pick(&v, &actions).is_none());
    }
    p = json!({"score":1.149,"probabilities":[0.1,0.66,0.24],"confidence":0.5});
    assert!(safe(&p));
    for (path, value) in [
        ("/score", json!(1.15)),
        ("/score", json!(-1)),
        ("/confidence", json!(0.49)),
        ("/probabilities/2", json!(0.25)),
        ("/probabilities", Value::Null),
    ] {
        let mut v = p.clone();
        *v.pointer_mut(path).unwrap() = value;
        assert!(!safe(&v));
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
    let (criteria, cmds) = candidates(&ax);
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

#[derive(Default)]
struct Fake {
    actions: Vec<Command>,
    moved: bool,
    cancelled: bool,
    unchanged: bool,
    dangerous: bool,
}
impl Backend for Fake {
    fn cancelled(&self) -> bool {
        self.cancelled
    }
    fn tick(&self) {}
    fn observe(&mut self) -> Result<View> {
        let mut button = element(1);
        if self.dangerous {
            button.label = "Send".into()
        }
        let text = Element {
            role: "AXTextField".into(),
            label: "Draft".into(),
            press: false,
            set: true,
            ..element(2)
        };
        let version = if self.unchanged {
            0
        } else {
            self.actions.len() as u8
        };
        Ok(View {
            ax: vec![button, text],
            jpeg: vec![255, 216, 255, version],
        })
    }
    fn dispatch(
        &mut self,
        action: &Command,
        before: &[Element],
        active: &dyn Fn() -> bool,
    ) -> Result<()> {
        assert!(active());
        let (_, e) = action.target(before).unwrap();
        let mut current = e.clone();
        if self.moved {
            current.rect[0] += 1.
        }
        if !unchanged(e, Some(&current), true) {
            bail!("target_changed")
        }
        self.actions.push(action.clone());
        Ok(())
    }
}

fn decision() -> Value {
    json!({"usage":{"total_tokens":7},"answers":{"goal_done":{"noul":0.2},"plan_stale":{"noul":0.1},
        "pick_action":{"choice":"c1","confidence":0.8,"probabilities":{"c1":0.9,"injected":123}},
        "risk_level":{"confidence":0.9,"score":0.2,"probabilities":{"consequential":0.1}}}})
}
fn landed() -> Value {
    json!({"usage":{"total_tokens":8},"answers":{"goal_done":{"noul":0.85},"effect_landed":{"noul":0.6},"recovery":{"choice":"continue"}}})
}
fn actor(text: &str) -> Value {
    json!({"choices":[{"message":{"role":"assistant","content":text},"finish_reason":"stop"}],"usage":{"total_tokens":10}})
}

fn simulate(
    backend: &mut Fake,
    dry: bool,
    replies: Vec<Value>,
    max: u64,
    allowance: u64,
) -> (Value, Vec<Value>) {
    let mut id = [0; 16];
    getrandom::getrandom(&mut id).unwrap();
    let root = std::env::temp_dir().join(format!("hrns-desktop-{:x}", u128::from_ne_bytes(id)));
    fs::create_dir(&root).unwrap();
    let fixture = root.join("replies.json");
    fs::write(&fixture, serde_json::to_vec(&replies).unwrap()).unwrap();
    let mut config = Config::default();
    config.elastic = json!({"decision":{"max_calls":allowance,"models":{"clef-2":"cloudflare"}}});
    let mut provider = Provider::new(
        config.clone(),
        Some(&fixture),
        #[cfg(feature = "http")]
        &root,
    )
    .unwrap();
    let mut input = json!({"goal":"Next","target_app":"Fixture","max_steps":max});
    if !dry {
        input["mode"] = json!("background")
    }
    let job = Job::parse(&input.to_string(), &config).unwrap();
    let result =
        run::execute(&root, &config, &mut provider, &job, backend, None, &|| true).unwrap();
    assert_eq!(result["verified"], false);
    let path = root.join(result["log_path"].as_str().unwrap());
    let dir = path.parent().unwrap();
    assert_eq!(
        fs::metadata(dir).unwrap().permissions().mode() & 0o777,
        0o700
    );
    assert_eq!(fs::read_dir(dir).unwrap().count(), 1);
    let log = fs::read_to_string(path).unwrap();
    assert!(!log.contains("injected") && !log.contains("typed data") && !log.contains("/9j/"));
    let rows = log
        .lines()
        .map(|s| serde_json::from_str(s).unwrap())
        .collect();
    fs::remove_dir_all(root).unwrap();
    (result, rows)
}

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
    assert_eq!(rows[0]["image_counts"], json!({"A":1,"B":2}));
    assert_eq!(rows[0]["decisions"]["B"]["effect_landed"]["noul"], 0.6);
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
        vec![a, actor("set #2 \"typed data\""), decision(), landed()],
        1,
        3,
    );
    assert_eq!(r["status"], "answered", "{r}");
    assert_eq!(r["actor_calls"], 1);
    assert_eq!(r["decision_calls"], 3);
    assert_eq!(r["usage"]["tokens"], 32);
    assert_eq!(b.actions, [Command::Set(2, "typed data".into())]);
}

#[test]
fn no_dispatch_on_risk_bad_command_movement_or_exhaustion() {
    let mut risk = decision();
    risk["answers"]["risk_level"]["confidence"] = json!(0.49);
    let mut ask = decision();
    ask["answers"]["pick_action"]["choice"] = json!("ask_actor");
    ask["answers"]["pick_action"]["probabilities"]["ask_actor"] = json!(0.9);
    for (mut b, replies, limit, reason) in [
        (
            Fake::default(),
            vec![risk.clone()],
            2,
            "confirmation_required",
        ),
        (
            Fake::default(),
            vec![ask.clone(), actor("press #1"), risk],
            3,
            "confirmation_required",
        ),
        (
            Fake::default(),
            vec![ask, actor("press #1\npress #2")],
            2,
            "invalid_actor_command",
        ),
        (
            Fake {
                dangerous: true,
                ..Fake::default()
            },
            vec![decision()],
            2,
            "confirmation_required",
        ),
        (
            Fake {
                moved: true,
                ..Fake::default()
            },
            vec![decision()],
            2,
            "target_changed",
        ),
        (
            Fake {
                cancelled: true,
                ..Fake::default()
            },
            vec![],
            2,
            "cancelled",
        ),
        (
            Fake::default(),
            vec![decision()],
            1,
            "verification_budget_exhausted",
        ),
        (
            Fake::default(),
            vec![json!({"error":{"kind":"transport"}})],
            2,
            "decision_failed",
        ),
    ] {
        let (r, _) = simulate(&mut b, false, replies, 1, limit);
        assert_eq!(r["stop_reason"], reason, "{r}");
        assert!(b.actions.is_empty());
    }
}

#[test]
fn unchanged_view_skips_verification_and_replans() {
    let mut b = Fake {
        unchanged: true,
        ..Fake::default()
    };
    let (r, rows) = simulate(
        &mut b,
        false,
        vec![decision(), decision(), actor("fail \"stuck\"")],
        2,
        4,
    );
    assert_eq!(r["stop_reason"], "actor_stopped");
    assert_eq!(r["decision_calls"], 2);
    assert_eq!(rows[1]["frame_changed"], false);
    assert_eq!(rows[1]["image_counts"]["A"], 0);
    assert!(rows[0]["decisions"].get("B").is_none());
}

#[test]
fn stale_and_unconfirmed_completion_do_not_act() {
    let mut stale = decision();
    stale["answers"]["plan_stale"]["noul"] = json!(0.65);
    let mut ask = decision();
    ask["answers"]["pick_action"]["choice"] = json!("ask_actor");
    ask["answers"]["pick_action"]["probabilities"]["ask_actor"] = json!(0.9);
    let mut b = Fake::default();
    let (r, _) = simulate(
        &mut b,
        false,
        vec![
            stale,
            ask.clone(),
            actor("done \"ok\""),
            ask,
            actor("done \"ok\""),
        ],
        3,
        4,
    );
    assert_eq!(r["stop_reason"], "completion_unconfirmed");
    assert!(b.actions.is_empty());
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
    args.extensions = None;
    assert!(!enabled(&args, &config));
}

#[test]
fn ambiguous_risk_never_clears_the_gate() {
    let risk = json!({"score":0.1,"confidence":1.0,"probabilities":{"consequential":0.1,"2":0.9}});
    assert!(!safe(&risk));
}

#[test]
fn low_picker_confidence_cannot_authorize_an_actor_action() {
    let mut a = decision();
    a["answers"]["pick_action"]["confidence"] = json!(0.59);
    let mut b = Fake::default();
    let (r, _) = simulate(
        &mut b,
        false,
        vec![a, actor("press #1"), decision(), landed()],
        1,
        3,
    );
    assert_eq!(r["actor_calls"], 1);
    assert_eq!(r["stop_reason"], "confirmation_required");
    assert!(b.actions.is_empty());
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
    lua.load(include_str!("../../lua/desktop_use.lua"))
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
