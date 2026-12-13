#![cfg(all(feature = "full", feature = "evaluation-compat"))]

use serde_json::{Value, json};
use std::{
    fs,
    io::{BufRead, BufReader, Read, Write},
    net::TcpListener,
    os::unix::fs::{DirBuilderExt, PermissionsExt},
    path::PathBuf,
    process::{Child, Command, Stdio},
    time::{Duration, Instant},
};

struct Run(PathBuf, Option<Child>);
impl Drop for Run {
    fn drop(&mut self) {
        if let Some(mut child) = self.1.take() {
            let _ = child.kill();
            let _ = child.wait();
        }
        let _ = fs::remove_dir_all(&self.0);
    }
}
fn call(id: &str, name: &str, args: Value) -> Value {
    json!({"role":"assistant","tool_calls":[{"id":id,"type":"function","function":{"name":name,"arguments":args.to_string()}}]})
}

#[test]
fn moderator_checks_verifies_and_fixes_the_workspace() {
    let path = PathBuf::from(format!("/tmp/hrns-orch-it-{}", std::process::id()));
    fs::DirBuilder::new().mode(0o700).create(&path).unwrap();
    let mut run = Run(path.clone(), None);
    let work = path.join("work");
    fs::create_dir(&work).unwrap();
    let git = |args: &[&str]| {
        assert!(
            Command::new("git")
                .current_dir(&work)
                .args(args)
                .status()
                .unwrap()
                .success()
        )
    };
    git(&["init", "-q"]);
    fs::write(work.join("result"), "original\n").unwrap();
    git(&["add", "result"]);
    git(&[
        "-c",
        "user.name=fixture",
        "-c",
        "user.email=fixture@localhost",
        "commit",
        "-qm",
        "baseline",
    ]);
    fs::write(
        work.join(".git/info/exclude"),
        "checked-first\nchecked-final\n",
    )
    .unwrap();
    fs::write(work.join("preexisting"), "user work\n").unwrap();
    let codex = path.join("codex");
    fs::write(
        &codex,
        r#"#!/bin/sh
set -eu
test -f ../designed && test "${GEMINI_API_KEY:-}" = ""
sand="$3"
shift 7
test "$1" = "-m"
case "$sand" in
workspace-write)
    test "$2" = "gpt-6.2-sol"
    test "$3 $4" = '-c model_reasoning_effort="low"'
    test "$5 $6" = '-c service_tier="ultrafast"'
    case "$(cat)" in
    "Apply settled design")
        echo implemented > result
        echo first > first-change
        ;;
    "Fix verifier finding")
        test -f ../verified-first
        echo fixed > result
        ;;
    *) exit 11 ;;
    esac
    echo ready
    ;;
read-only)
    test "$2" = "gpt-6.2-astra"
    test "$3 $4" = '-c model_reasoning_effort="high"'
    test "$5" = "-C"
    test "$7" = "-o"
    test "$9" = "-"
    prompt="$(cat)"
    printf '%s' "$prompt" | grep -F 'Review the uncommitted workspace changes'
    printf '%s' "$prompt" | grep -F '"goal":"update result"'
    printf '%s' "$prompt" | grep -F '"changed_paths":["first-change","result"]'
    printf '%s' "$prompt" | grep -F 'insertions (new)'
    if grep -qx implemented result; then
        test -f checked-first
        printf '%s' "$prompt" | grep -F '"evidence":"first grep passed"'
        touch ../verified-first
        printf 'result:1: final value must be fixed\nVERDICT: FAIL\n' > "$8"
    else
        grep -qx fixed result
        test -f checked-final
        printf '%s' "$prompt" | grep -F '"evidence":"final grep passed"'
        printf 'VERDICT: PASS\n' > "$8"
    fi
    ;;
*) exit 12 ;;
esac
printf 'tokens used\n137,059\n' >&2
"#,
    )
    .unwrap();
    fs::set_permissions(&codex, fs::Permissions::from_mode(0o700)).unwrap();
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let port = listener.local_addr().unwrap().port();
    listener.set_nonblocking(true).unwrap();
    let marker = path.join("designed");
    let endpoint = std::thread::spawn(move || {
        let until = Instant::now() + Duration::from_secs(30);
        let mut socket = loop {
            if let Ok((s, _)) = listener.accept() {
                break s;
            }
            assert!(
                Instant::now() < until,
                "designer never reached the Gemini endpoint"
            );
            std::thread::sleep(Duration::from_millis(10));
        };
        // An accepted socket inherits the listener's non-blocking mode on macOS.
        socket.set_nonblocking(false).unwrap();
        socket
            .set_read_timeout(Some(Duration::from_secs(5)))
            .unwrap();
        let mut reader = BufReader::new(&socket);
        let mut headers = String::new();
        loop {
            let mut line = String::new();
            assert!(reader.read_line(&mut line).unwrap() > 0);
            if line == "\r\n" {
                break;
            }
            headers += &line;
        }
        assert!(headers.starts_with("POST /v1beta/models/gemini-4-carbon:generateContent "));
        let headers = headers.to_ascii_lowercase();
        assert!(headers.contains("x-goog-api-key: synthetic-fixture-key"));
        let size = headers
            .lines()
            .find_map(|s| s.strip_prefix("content-length: "))
            .unwrap()
            .trim()
            .parse()
            .unwrap();
        let mut body = vec![0; size];
        reader.read_exact(&mut body).unwrap();
        let body = String::from_utf8(body).unwrap();
        assert!(body.contains("original") && !body.contains("synthetic-fixture-key"));
        fs::write(marker, "ok").unwrap();
        let reply=json!({"candidates":[{"finishReason":"STOP","content":{"parts":[{"text":"settled proposal"}]}}],
            "usageMetadata":{"promptTokenCount":80,"candidatesTokenCount":20}}).to_string();
        write!(socket,"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}",reply.len(),reply).unwrap();
    });
    let auth = path.join("auth");
    fs::DirBuilder::new().mode(0o700).create(&auth).unwrap();
    let binary = env!("CARGO_BIN_EXE_hrns");
    let transport = path.join("broker");
    run.1 = Some(
        Command::new(binary)
            .args(["control", "serve", "--model", "gpt-fixture", "--auth-dir"])
            .arg(&auth)
            .arg("--run-dir")
            .arg(&transport)
            .args([
                "--designer-model",
                "gemini-4-carbon",
                "--designer-max-requests",
                "1",
            ])
            .env("HRNS_EVAL_GEMINI_LOOPBACK_PORT", port.to_string())
            .env("HOME", &path)
            .stdout(Stdio::null())
            .spawn()
            .unwrap(),
    );
    let socket = transport.join("inference.sock");
    let until = Instant::now() + Duration::from_secs(5);
    while !socket.exists() {
        assert!(
            run.1.as_mut().unwrap().try_wait().unwrap().is_none() && Instant::now() < until,
            "broker startup failed"
        );
        std::thread::sleep(Duration::from_millis(10));
    }
    let fixture = path.join("fixture.json");
    let day = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap()
        .as_secs()
        / 86400;
    let usd = if day < 20788 { 0.00036 } else { 0.00072 };
    let report = format!(
        "claude-fable-5-2 checked the diff and grep results. gemini-4-carbon design estimate USD {usd}. gpt-6.2-sol implemented the fix and gpt-6.2-astra verified it."
    );

    fs::write(
        &fixture,
        json!([
            call("design","ask_designer",json!({"prompt":"design","context_paths":["result"]})),
            call("implement","delegate_implementation",json!({"instructions":"Apply settled design"})),
            call("check-first","exec",json!({"command":"grep -qx implemented result && touch checked-first"})),
            call("verify-first","verify_implementation",json!({"goal":"update result","evidence":"first grep passed"})),
            call("fix","delegate_implementation",json!({"instructions":"Fix verifier finding"})),
            call("check-final","exec",json!({"command":"grep -qx fixed result && touch checked-final"})),
            call("verify-final","verify_implementation",json!({"goal":"update result","evidence":"final grep passed"})),
            {"role":"assistant","content":report}
        ])
        .to_string(),
    )
    .unwrap();
    let config = path.join("config.json");
    fs::write(
        &config,
        json!({
            "broker_socket":socket, "designer_model":"gemini-4-carbon",
            "implementer_model":"gpt-6.2-sol", "implementer_effort":"low",
            "implementer_service_tier":"ultrafast", "verifier_model":"gpt-6.2-astra",
            "verifier_effort":"high"
        })
        .to_string(),
    )
    .unwrap();
    let cmd = || {
        let mut cmd = Command::new(binary);
        cmd.args([
            "--preset",
            "full",
            "--access",
            "full",
            "--model",
            "claude-fable-5-2",
            "--extensions",
            "+orchestrate",
            "--root",
        ])
        .arg(&work)
        .env("HOME", &path)
        .env("PATH", format!("{}:/usr/bin:/bin", path.display()))
        .env_remove("GEMINI_API_KEY");
        cmd
    };
    let catalog = cmd().arg("--list-commands").output().unwrap();
    let commands: Value = serde_json::from_slice(&catalog.stdout).unwrap();
    let prompt = commands
        .as_array()
        .unwrap()
        .iter()
        .find(|v| v["name"] == "orchestrate")
        .unwrap()["prompt"]
        .as_str()
        .unwrap();
    assert!(prompt.contains("verify_implementation") && prompt.contains("at most twice"));
    let plugin = path.join("capture.lua");
    fs::write(&plugin,"-- hrns-plugin: adds\nhrns.on('request_ready',function(r) for _,m in ipairs(r.messages) do if m.role=='tool' then print('RECEIPT '..m.content) end end end)").unwrap();
    let output = cmd()
        .arg("--config")
        .arg(config)
        .arg("--fixture")
        .arg(fixture)
        .arg("--plugin")
        .arg(plugin)
        .arg("-p")
        .arg(format!("{prompt}\n\nArguments: update result"))
        .output()
        .unwrap();
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    let text = String::from_utf8(output.stdout).unwrap();
    assert!(
        text.contains("estimated_cost_usd") && text.contains("settled proposal"),
        "{text}"
    );
    assert!(
        text.contains("changed_paths") && text.contains("insertion") && text.contains(&report),
        "{text}"
    );
    let receipts: Vec<Value> = text
        .lines()
        .filter_map(|line| line.strip_prefix("RECEIPT "))
        .filter_map(|s| serde_json::from_str(s).ok())
        .collect();
    assert!(
        receipts
            .iter()
            .any(|r| r["estimated_cost_usd"] == json!(usd)
                && r["model"] == "gemini-4-carbon"
                && r["elapsed_ms"].is_u64()),
        "{receipts:?}"
    );
    assert!(
        receipts
            .iter()
            .any(|r| r["changed_paths"] == json!(["result"]) && r["tokens_used"] == 137059),
        "{receipts:?}"
    );
    for verdict in ["fail", "pass"] {
        assert!(
            receipts.iter().any(|r| r["status"] == "completed"
                && r["verdict"] == verdict
                && r["harness"] == "codex"
                && r["tokens_used"] == 137059
                && r["model"] == "gpt-6.2-astra"
                && r["effort"] == "high"
                && r["elapsed_ms"].is_u64()),
            "{receipts:?}"
        );
    }
    assert!(
        receipts
            .iter()
            .any(|r| r["changed_paths"] == json!(["first-change", "result"])
                && r["model"] == "gpt-6.2-sol"
                && r["effort"] == "low"
                && r["service_tier"] == "ultrafast"),
        "{receipts:?}"
    );
    assert!(work.join("checked-final").is_file());
    assert_eq!(
        fs::read_to_string(work.join("preexisting")).unwrap(),
        "user work\n"
    );
    endpoint.join().unwrap();
}
