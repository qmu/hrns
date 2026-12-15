use std::{fs, os::unix::fs::DirBuilderExt, process::Command};
#[test]
fn custom_bundle_inheritance_selectors_and_validation_errors() {
    let root = std::env::temp_dir()
        .canonicalize()
        .unwrap()
        .join(format!("hrns-bundle-{}", std::process::id()));
    fs::DirBuilder::new().mode(0o700).create(&root).unwrap();
    let file = root.join("edge-verify.json");
    let run = |args: &[&str]| {
        Command::new(env!("CARGO_BIN_EXE_hrns"))
            .current_dir(&root)
            .env("HOME", &root)
            .env_remove("HRNS_BUNDLE")
            .env_remove("HRNS_EXTENSIONS")
            .args(args)
            .output()
            .unwrap()
    };
    let write = |extends: &str, plugins: &[&str]| {
        fs::write(&file,serde_json::json!({"schema_version":1,"name":"edge-verify","extends":extends,"plugins":plugins}).to_string()).unwrap()
    };
    write("minimum", &[]);
    let show = || run(&["bundle", "show", "./edge-verify.json", "--json"]);
    let out = show();
    assert!(out.status.success(), "{:?}", out);
    assert_eq!(
        serde_json::from_slice::<serde_json::Value>(&out.stdout).unwrap()["bundle"],
        "edge-verify"
    );
    if cfg!(feature = "standard") {
        let select = |modules: &[&str]| {
            fs::write(&file,serde_json::json!({"schema_version":1,"name":"edge-verify",
                "extends":"standard","modules":modules}).to_string()).unwrap();
            show()
        };
        let out = select(&["-core.iteration_yield","+compaction.pace_all"]);
        assert!(out.status.success(), "{out:?}");
        let plan: serde_json::Value = serde_json::from_slice(&out.stdout).unwrap();
        assert_eq!(plan["policies"]["iteration_yield"], false);
        assert_eq!(plan["policies"]["pace_context"], "all");
        let modules = plan["enabled_modules"].as_array().unwrap();
        assert!(modules.iter().any(|m| m == "compaction.pace_all"));
        assert!(!modules.iter().any(|m| m == "compaction.pace_root"));
        for id in ["-tools.task_sleep_limit","+unknown.module"] {
            assert!(!select(&[id]).status.success());
        }
        write("minimum", &["+compaction", "+source_gate", "+verify"]);
        assert!(String::from_utf8_lossy(&show().stdout).contains("source_gate"));
        write("standard", &["none", "+memory"]);
        let task = run(&[
            "--access",
            "hermetic",
            "--bundle",
            "./edge-verify.json",
            "--task",
            "absent",
        ]);
        assert!(
            String::from_utf8_lossy(&task.stderr).contains("persistent memory"),
            "{task:?}"
        );
        write("minimum", &["+source_gate"]);
        let cfg = root.join("config.json");
        fs::write(&cfg, r#"{"bundle":"./edge-verify.json"}"#).unwrap();
        let config = run(&["--config", "config.json", "--list-tools"]);
        assert!(config.status.success(), "{config:?}");
        write("minimum", &["+verify", "-core"]);
        assert!(!show().status.success());
    }
    for surfaces in [vec!["unknown"], vec!["tui", "tui"]] {
        fs::write(&file, serde_json::json!({"schema_version":1,"name":"edge-verify",
            "extends":"minimum","surfaces":surfaces}).to_string()).unwrap();
        assert!(!show().status.success());
    }
    write("edge-verify", &[]);
    assert!(String::from_utf8_lossy(&show().stdout).contains("cycle"));
    write("minimum", &["verify", "+memory"]);
    assert!(!show().status.success());
    assert!(
        !run(&["--bundle", "minimum", "--preset", "minimum", "--list-tools"])
            .status
            .success()
    );
    assert!(
        !run(&["--bundle", "edge-verify", "--list-tools"])
            .status
            .success()
    );
    fs::remove_dir_all(root).unwrap();
}

#[path = "support/plugin_temp.rs"]
mod plugin_temp;
#[test]
fn named_parent_chain_and_descriptor_checks() {
    let temp = plugin_temp::Temp::new();
    let root = temp.path().canonicalize().unwrap();
    let home = root.join("home");
    let dir = home.join(".config/hrns/bundles");
    fs::create_dir_all(&dir).unwrap();
    let run = |name: &str| {
        Command::new(env!("CARGO_BIN_EXE_hrns"))
            .current_dir(&root)
            .env("HOME", &home)
            .args(["bundle", "show", name])
            .output()
            .unwrap()
    };
    for (name, parent) in [
        ("a", "minimum"),
        ("b", "a"),
        ("c", "b"),
        ("d", "c"),
        ("e", "d"),
    ] {
        fs::write(
            dir.join(format!("{name}.json")),
            serde_json::json!({"schema_version":1,"name":name,"extends":parent}).to_string(),
        )
        .unwrap();
    }
    assert!(run("d").status.success());
    fs::rename(dir.join("e.json"), root.join("too-deep.json")).unwrap();
    let list = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .current_dir(&root)
        .env("HOME", &home)
        .args(["bundle", "list"])
        .output()
        .unwrap();
    assert!(
        list.status.success() && String::from_utf8_lossy(&list.stdout).contains("d minimum"),
        "{list:?}"
    );
    fs::rename(root.join("too-deep.json"), dir.join("e.json")).unwrap();
    assert!(String::from_utf8_lossy(&run("e").stderr).contains("depth"));
    for relative in [".hrns/bundles", ".config/hrns/bundles"] {
        fs::create_dir_all(root.join(relative)).unwrap();
        fs::write(
            root.join(relative).join("evil.json"),
            r#"{"schema_version":1,"name":"evil","extends":"minimum"}"#,
        )
        .unwrap();
    }
    assert!(!run("evil").status.success());
    std::os::unix::fs::symlink(&dir, root.join("alias")).unwrap();
    assert!(!run("alias/a.json").status.success());
    fs::rename(&dir, root.join("other")).unwrap();
    std::os::unix::fs::symlink(root.join("other"), &dir).unwrap();
    assert!(!run("a").status.success());
}

fn probe(extra: serde_json::Value, args: &[&str], hook: &str) -> std::process::Output {
    let temp = plugin_temp::Temp::new();
    let root = temp.path().canonicalize().unwrap();
    let mut bundle = serde_json::json!({"schema_version":1,"name":"probe","extends":"minimum"});
    bundle
        .as_object_mut()
        .unwrap()
        .extend(extra.as_object().unwrap().clone());
    fs::write(root.join("probe.json"), bundle.to_string()).unwrap();
    fs::write(
        root.join("hook.lua"),
        format!("-- hrns-plugin: adds\nhrns.on('request_ready',function(r) {hook} end)"),
    )
    .unwrap();
    fs::write(
        root.join("reply.json"),
        r#"[{"role":"assistant","content":"ok"}]"#,
    )
    .unwrap();
    Command::new(env!("CARGO_BIN_EXE_hrns"))
        .current_dir(&root)
        .env("HOME", &root)
        .env_remove("HRNS_BUNDLE")
        .env_remove("HRNS_EXTENSIONS")
        .args([
            "--bundle",
            "./probe.json",
            "--fixture",
            "reply.json",
            "--plugin",
            "hook.lua",
        ])
        .args(args)
        .output()
        .unwrap()
}
#[test]
fn reject_sleep_override() {
    let out = probe(
        serde_json::json!({"policies":{"task_sleep_limit":false}}),
        &["--list-tools"],
        "",
    );
    assert!(
        !out.status.success() && String::from_utf8_lossy(&out.stderr).contains("task_sleep_limit"),
        "{out:?}"
    );
}
#[test]
fn check_after_ready() {
    for hook in [
        "r.messages[1].content=string.rep('a',2000)",
        "table.insert(r.messages,{role='developer',content=string.rep('z',2000)})",
        "r.tools[1]['function'].description=string.rep('b',4000)",
    ] {
        let out = probe(
            serde_json::json!({"ceilings":{"max_system_prompt_bytes":1600}}),
            &["-p", "x"],
            hook,
        );
        assert!(
            String::from_utf8_lossy(&out.stderr).contains("bundle request budget exceeded"),
            "{out:?}"
        );
    }
}
#[cfg(feature = "standard")]
#[test]
fn partial_ceiling_keeps_no_exec_budget() {
    let out = probe(
        serde_json::json!({"extends":"standard","ceilings":{"max_system_prompt_bytes":1600}}),
        &["--no-exec", "-p", "x"],
        "assert(#r.tools==6)",
    );
    assert!(
        out.status.success() && String::from_utf8_lossy(&out.stdout).contains("ok"),
        "{out:?}"
    );
}

#[cfg(feature = "full")]
#[test]
fn edition_declarations_keep_surfaces_and_opt_ins_out_of_headless_loads() {
    let temp = plugin_temp::Temp::new();
    let run = |args: &[&str]| {
        let out = Command::new(env!("CARGO_BIN_EXE_hrns"))
            .current_dir(temp.path())
            .env("HOME", temp.path())
            .env_remove("HRNS_EXTENSIONS")
            .args(args)
            .output().unwrap();
        assert!(out.status.success(), "{out:?}");
        String::from_utf8(out.stdout).unwrap()
    };
    let show = |name: &str| serde_json::from_str::<serde_json::Value>(
        &run(&["bundle", "show", name, "--json"])).unwrap();
    let minimum = show("minimum");
    let standard = show("standard");
    let full = show("full");
    let web = show("web");
    assert_eq!(minimum["available_plugins"], serde_json::json!([]));
    assert_eq!(standard["surfaces"], serde_json::json!([]));
    assert_eq!(full["surfaces"], serde_json::json!(["tui"]));
    assert_eq!(web["surfaces"], serde_json::json!(["web"]));
    assert_eq!(minimum["enabled_modules"], serde_json::json!([]));
    assert_eq!(web["enabled_modules"], full["enabled_modules"]);
    for (plan, present, absent) in [
        (&standard, "live.model_tools", "subagent.full"),
        (&full, "subagent.full", "live.model_tools"),
    ] {
        let modules = plan["enabled_modules"].as_array().unwrap();
        assert!(modules.iter().any(|m| m == present));
        assert!(!modules.iter().any(|m| m == absent));
    }
    assert_eq!(web["ordered_modules"], full["ordered_modules"]);
    for id in ["skills", "steer"] {
        let id = serde_json::json!(id);
        assert!(web["ui_plugins"].as_array().unwrap().contains(&id));
        assert!(!full["plugins"].as_array().unwrap().contains(&id));
    }
    assert_eq!(web["conditional_plugins"]["web_custom_flow"], serde_json::json!(["flow"]));
    for id in ["todo", "flow", "broker", "web_fetch"] {
        let id = serde_json::json!(id);
        assert!(full["available_plugins"].as_array().unwrap().contains(&id));
        assert!(!standard["available_plugins"].as_array().unwrap().contains(&id));
        assert!(!web["plugins"].as_array().unwrap().contains(&id));
    }
    let list = run(&["bundle", "list"]);
    assert!(list.lines().any(|line| line.starts_with("standard ") && line.contains("live.model_tools")));
    assert!(list.lines().any(|line| line.starts_with("full ") && line.contains("subagent.full")));
    for (name, surface) in [("full", "tui"), ("web", "web")] {
        assert!(list.lines().any(|line| line.starts_with(name) && line.contains(&format!("surface={surface}"))));
    }
    fs::write(temp.path().join("desk.json"),
        r#"{"schema_version":1,"name":"desk","extends":"full","surfaces":["web"],"plugins":["+todo"]}"#).unwrap();
    let desk = show("./desk.json");
    assert_eq!(desk["surfaces"], web["surfaces"]);
    assert!(desk["plugins"].as_array().unwrap().contains(&serde_json::json!("todo")));
    assert!(desk["conditional_plugins"]["web_custom_flow"].is_null());
}
