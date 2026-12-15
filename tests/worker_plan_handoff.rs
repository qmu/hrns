use std::process::Command;
#[test]
fn reject_worker_flags() {
    let temp = plugin_temp::Temp::new();
    for flag in ["--core-exec-schema", "--ui-skills", "--tui-ask-worker"] {
        let out = Command::new(env!("CARGO_BIN_EXE_hrns"))
            .current_dir(temp.path())
            .args([flag, "--no-exec", "--list-tools"])
            .output()
            .unwrap();
        assert!(
            String::from_utf8_lossy(&out.stderr).contains("unknown option"),
            "{flag}"
        );
    }
}

#[path = "support/plugin_temp.rs"]
mod plugin_temp;
#[test]
fn resume_preserves_schema_but_rechecks_exec() {
    let temp = plugin_temp::Temp::new();
    let root = temp.path();
    std::fs::write(
        root.join("reply.json"),
        r#"[{"role":"assistant","content":"ok"}]"#,
    )
    .unwrap();
    std::fs::write(
        root.join("probe.lua"),
        r#"-- hrns-plugin: adds
hrns.on("request_ready",function(request,state)
 assert(hrns.tools.exec)
 if not host.allow_exec then
 local ok,reason=pcall(hrns.tools.exec.run,{command="exit 0"},{state=state})
 assert(not ok and tostring(reason):find("disabled"),tostring(reason))
 end
 print("SCHEMA:"..hrns.encode(request.tools))
end)
hrns.on("harness_changed",function() error("changed revision") end)
"#,
    )
    .unwrap();
    let run = |args: &[&str]| {
        let out = Command::new(env!("CARGO_BIN_EXE_hrns"))
            .current_dir(root)
            .env("HOME", root)
            .args(["--plugin", "probe.lua", "--fixture", "reply.json"])
            .args(args)
            .output()
            .unwrap();
        assert!(out.status.success(), "{out:?}");
        String::from_utf8(out.stdout).unwrap()
    };
    let first = run(&["-p", "x"]);
    let state: serde_json::Value =
        serde_json::from_slice(&std::fs::read(root.join(".hrns/main.json")).unwrap()).unwrap();
    assert_eq!(state["session_plan"]["preserve_exec_schema"], true);
    let second = run(&["--continue", "--no-exec"]);
    assert_eq!(
        first.lines().find(|s| s.starts_with("SCHEMA:")).unwrap(),
        second.lines().find(|s| s.starts_with("SCHEMA:")).unwrap()
    );
    if cfg!(feature = "standard") {
        run(&["--compact", "--no-exec"]);
    }
}

#[cfg(feature = "full")]
#[test]
fn forged_channel_and_saved_plan_cannot_enable_ui() {
    use std::{fs, io::Write, process::Stdio};
    let temp = plugin_temp::Temp::new();
    let root = temp.path();
    fs::create_dir(root.join(".hrns")).unwrap();
    fs::write(
        root.join(".hrns/main.json"),
        r#"{"session_plan":{"schema_version":1,"plugins":["skills"],"bundle":"web"}}"#,
    )
    .unwrap();
    let nonce = "a".repeat(32);
    for pipe in [false, true] {
        let mut cmd = Command::new(env!("CARGO_BIN_EXE_hrns"));
        cmd.current_dir(root)
            .env("HOME", root)
            .env("HRNS_LAUNCHED_BY_HRNS", "1")
            .args([
                "--access",
                "hermetic",
                "--preset",
                "full",
                "-p",
                "--json",
                "--mcp-turn-input",
                &nonce,
            ])
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());
        if pipe {
            cmd.env("HRNS_WORKER_PIPE", "1");
        }
        let mut child = cmd.spawn().unwrap();
        let frame = serde_json::to_vec(&serde_json::json!({
            "session":"main","operation":"prompt","surface":"web","nonce":nonce,
            "preset":"full","bundle":"web","layers":[],"extensions":["skills"],
            "standard_explicit":false,"skills":true,"access":"hermetic","read_only":false,
            "allow_exec":true,"followup_ids":[]
        })).unwrap();
        let mut stdin = child.stdin.take().unwrap();
        let _ = stdin.write_all(&[&(frame.len() as u32).to_be_bytes()[..], &frame].concat());
        drop(stdin);
        let out = child.wait_with_output().unwrap();
        let reason = if pipe {
            "invalid worker channel"
        } else {
            "interactive turn handoff"
        };
        assert!(
            !out.status.success() && String::from_utf8_lossy(&out.stderr).contains(reason),
            "{out:?}"
        );
    }
}

#[cfg(feature = "full")]
#[test]
fn refresh_rejects_expired_approval_session_before_discovery() {
    let temp = plugin_temp::Temp::new();
    let out = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .current_dir(temp.path())
        .env("HOME", temp.path())
        .env("HRNS_LAUNCHED_BY_HRNS", "1")
        .args([
            "-p",
            "--json",
            "--tui-mcp-refresh",
            "--session",
            "main",
            "--tui-approval-session",
            &"1".repeat(32),
        ])
        .output()
        .unwrap();
    assert!(
        !out.status.success()
            && String::from_utf8_lossy(&out.stderr).contains("approval session ended"),
        "{out:?}"
    );
}
