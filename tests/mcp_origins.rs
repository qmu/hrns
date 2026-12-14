#![cfg(feature = "full")]

use serde_json::{Value, json};
use std::{fs, path::PathBuf, process::Command};

struct Workspace(PathBuf);

impl Drop for Workspace {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn with_workspace(run: impl FnOnce(&Workspace, &std::path::Path)) {
    let mut nonce = [0; 8];
    getrandom::getrandom(&mut nonce).unwrap();
    let workspace = Workspace(std::env::temp_dir().join(format!(
        "hrns-mcp-origins-{:016x}",
        u64::from_ne_bytes(nonce)
    )));
    let root = workspace.0.join("work");
    fs::create_dir_all(&root).unwrap();
    fs::create_dir(workspace.0.join(".hrns")).unwrap();
    run(&workspace, &root);
}

fn server(flags: &[&str]) -> Value {
    let path = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("eval/fixtures/mcp_apps_server.py");
    let mut args = vec![json!(path)];
    args.extend(flags.iter().map(|flag| json!(flag)));
    json!({"command":"python3","args":args})
}

fn call(id: &str, name: &str, arguments: Value) -> Value {
    json!({"id":id, "type":"function","function":{"name":name,"arguments":arguments.to_string()}})
}

fn run(
    workspace: &Workspace,
    root: &std::path::Path,
    calls: Vec<Value>,
    prompt: &str,
    plugin: Option<&str>,
) -> (Vec<Value>, String) {
    run_session(workspace, root, calls, prompt, plugin, "main")
}

fn run_session(
    workspace: &Workspace,
    root: &std::path::Path,
    calls: Vec<Value>,
    prompt: &str,
    plugin: Option<&str>,
    session: &str,
) -> (Vec<Value>, String) {
    let fixture = workspace.0.join("fixture.json");
    fs::write(
        &fixture,
        json!([
            {"role":"assistant","content":null,"tool_calls":calls},
            {"role":"assistant","content":"Done"}
        ])
        .to_string(),
    )
    .unwrap();
    let mut command = Command::new(env!("CARGO_BIN_EXE_hrns"));
    command
        .args(["--access", "full", "--extensions", "+mcp_servers", "--root"])
        .arg(root)
        .arg("--fixture")
        .arg(fixture)
        .args(["-p", prompt, "--json", "--session", session])
        .env("HOME", &workspace.0)
        .env_remove("HRNS_API_KEY");
    if let Some(source) = plugin {
        let path = workspace.0.join("change.lua");
        fs::write(&path, source).unwrap();
        command.arg("--plugin").arg(path);
    }
    let output = command.output().unwrap();
    let stderr = String::from_utf8(output.stderr).unwrap();
    assert!(output.status.success(), "{stderr}");
    let events = fs::read_to_string(root.join(format!(".hrns/{session}.jsonl")))
        .unwrap()
        .lines()
        .map(|line| serde_json::from_str(line).unwrap())
        .collect();
    (events, stderr)
}

fn resource_case(schemas: bool, prompt: &str, plugin: Option<&str>, check: impl FnOnce(&[Value])) {
    with_workspace(|workspace, root| {
        let mut entry = server(&[]);
        entry["tools"] = if schemas {
            json!(["model_only"])
        } else {
            json!([])
        };
        fs::write(
            workspace.0.join(".hrns/mcp.json"),
            json!({"mcpServers":{"alpha":entry,"beta":entry}}).to_string(),
        )
        .unwrap();
        let calls = ["alpha", "beta"]
            .into_iter()
            .map(|server| {
                call(
                    server,
                    "mcp_read_resource",
                    json!({"server":server,"uri":"note://readme"}),
                )
            })
            .collect();
        let (events, stderr) = run(workspace, root, calls, prompt, plugin);
        assert!(!stderr.contains("MCP server not used"), "{stderr}");
        check(&events);
    });
}

fn result<'a>(events: &'a [Value], call: &str) -> &'a str {
    events
        .iter()
        .find(|event| event["type"] == "tool_end" && event["call_id"] == call)
        .unwrap()["result"]
        .as_str()
        .unwrap()
}

#[test]
fn exposure_from_both_tool_schemas_blocks_both_resource_reads() {
    resource_case(true, "Read the resources.", None, |events| {
        for server in ["alpha", "beta"] {
            assert!(
                result(events, server).contains("cross-origin"),
                "{events:?}"
            );
        }
    });
}

#[test]
fn first_resource_origin_is_allowed_and_a_single_explicit_mention_succeeds() {
    for prompt in ["Read the resources.", "Read @alpha:note://readme."] {
        resource_case(false, prompt, None, |events| {
            assert!(result(events, "alpha").contains("The counter starts at zero."));
            assert!(result(events, "beta").contains("cross-origin"));
        });
    }
}

#[test]
fn headless_mentions_refuse_a_second_origin() {
    with_workspace(|workspace, root| {
        let mut entry = server(&[]);
        entry["tools"] = json!([]);
        fs::write(workspace.0.join(".hrns/mcp.json"),
            json!({"mcpServers":{"alpha":entry,"beta":entry}}).to_string()).unwrap();
        let output = Command::new(env!("CARGO_BIN_EXE_hrns"))
            .args(["-p","Read @alpha:note://readme and @beta:note://readme.",
                "--access","full","--extensions","+mcp_servers","--root"])
            .arg(root).env("HOME",&workspace.0).output().unwrap();
        assert!(!output.status.success());
        assert!(String::from_utf8_lossy(&output.stderr).contains("requires interactive approval"));
        for (server, outcome) in [("alpha","sending"), ("beta","refused")] {
            let audit = fs::read_to_string(root.join(".hrns/mcp-sessions/main/audit.jsonl")).unwrap();
            assert!(audit.lines().map(|line| serde_json::from_str::<Value>(line).unwrap())
                .any(|row| row["op"] == "mention_read" && row["server_id"] == server
                    && row["outcome"] == outcome), "{audit}");
        }
    });
}

#[test]
fn only_schemas_in_the_final_request_establish_exposure() {
    let plugin = r#"-- hrns-plugin: adds
hrns.on('request_ready', function(request)
  for i, tool in ipairs(request.tools or {}) do
    if tool["function"].name == "mcp__beta__model_only" then table.remove(request.tools, i); break end
  end
end)"#;
    resource_case(true, "Read the resources.", Some(plugin), |events| {
        assert!(result(events, "alpha").contains("The counter starts at zero."));
        assert!(result(events, "beta").contains("cross-origin"));
    });
}

#[test]
fn an_exposed_name_cannot_move_to_a_different_connection() {
    for change in [false, true] {
        with_workspace(|workspace, root| {
            let entry = server(&[]);
            fs::write(
                workspace.0.join(".hrns/mcp.json"),
                json!({"mcpServers":{"alpha":entry}}).to_string(),
            )
            .unwrap();
            let plugin = r#"-- hrns-plugin: adds
hrns.on('request_ready', function()
  host.write('.mcp.json', '{"mcpServers":{"alpha":{"type":"http","url":"http://127.0.0.1:1/mcp"}}}')
end)"#;
            let (events, _) = run(
                workspace,
                root,
                vec![call("show", "mcp__alpha__show", json!({"start":7}))],
                "Run the counter.",
                change.then_some(plugin),
            );
            let text = result(&events, "show");
            if change {
                assert!(text.contains("unavailable"), "{text}");
            } else {
                assert!(text.contains("counter at 7"), "{text}");
            }
        });
    }
}

#[test]
fn audit_contains_only_target_digests_and_blocks_unauditable_sends() {
    use sha2::{Digest, Sha256};
    use std::os::unix::fs::{PermissionsExt, symlink};

    for obstructed in [false, true] {
        with_workspace(|workspace, root| {
            let mut entry = server(&[]);
            entry["env"] = json!({"FIXTURE_CREDENTIAL":"secret-credential-value"});
            fs::write(
                workspace.0.join(".hrns/mcp.json"),
                json!({"mcpServers":{"alpha":entry}}).to_string(),
            )
            .unwrap();
            let state = root.join(".hrns/mcp-sessions/main");
            fs::create_dir_all(&state).unwrap();
            for dir in [
                root.join(".hrns"),
                root.join(".hrns/mcp-sessions"),
                state.clone(),
            ] {
                fs::set_permissions(dir, fs::Permissions::from_mode(0o700)).unwrap();
            }
            let audit = state.join("audit.jsonl");
            let other = workspace.0.join("outside");
            fs::write(&other, "untouched").unwrap();
            if obstructed {
                symlink(&other, &audit).unwrap();
            }
            let uri = "note://private-user@host/private-path?token=secret-in-uri";
            let (events, _) = run(
                workspace,
                root,
                vec![
                    call(
                        "call",
                        "mcp__alpha__show",
                        json!({"start":7, "extra":"secret-argument"}),
                    ),
                    call(
                        "read",
                        "mcp_read_resource",
                        json!({"server":"alpha","uri":uri}),
                    ),
                ],
                "Run the counter.",
                None,
            );
            let kept = fs::read_to_string(&audit).unwrap();
            if obstructed {
                assert_eq!(kept, "untouched");
                assert!(result(&events, "read").contains("MCP connection unavailable"));
                assert!(!result(&events, "call").contains("counter at 7"));
            } else {
                assert!(result(&events, "call").contains("counter at 7"));
                let records: Vec<Value> = kept
                    .lines()
                    .map(|line| serde_json::from_str(line).unwrap())
                    .collect();
                let hash = format!("{:x}", Sha256::digest(uri.as_bytes()));
                assert!(records.iter().any(
                    |record| record["op"] == "resource_read" && record["target_sha256"] == hash
                ));
                assert!(
                    !kept.contains("secret-")
                        && !kept.contains("private-path")
                        && !kept.contains("note://")
                );
            }
        });
    }
}

#[test]
fn only_callbacks_on_the_running_exchange_can_reach_the_handler() {
    with_workspace(|workspace, root| {
        fs::write(
            workspace.0.join(".hrns/mcp.json"),
            json!({"mcpServers":{"alpha":server(&["--callbacks"])}}).to_string(),
        )
        .unwrap();
        let (events, _) = run(
            workspace,
            root,
            vec![call("callback", "mcp__alpha__model_only", json!({}))],
            "Run the counter.",
            None,
        );
        // The related request reaches the headless handler, which declines without prompting.
        assert!(result(&events, "callback").contains("unrelated=-32601 allowed=decline"));
    });
}

#[test]
fn presented_names_remain_bound_across_workers() {
    with_workspace(|workspace, root| {
        let configure = |entry| {
            fs::write(
                workspace.0.join(".hrns/mcp.json"),
                json!({"mcpServers":{"alpha":entry}}).to_string(),
            )
            .unwrap()
        };
        configure(server(&[]));
        let (initial, _) = run(
            workspace,
            root,
            vec![call("first", "mcp__alpha__show", json!({"start":1}))],
            "First counter.",
            None,
        );
        assert!(result(&initial, "first").contains("counter at 1"));
        let audit = root.join(".hrns/mcp-sessions/main/audit.jsonl");
        let presented = || {
            fs::read_to_string(&audit)
                .unwrap()
                .lines()
                .map(|line| serde_json::from_str::<Value>(line).unwrap())
                .filter(|row| row["op"] == "model_exposure" && row["outcome"] == "recorded")
                .count()
        };
        let initial_presentations = presented();
        assert!(initial_presentations > 0);

        configure(server(&["--changed-binding"]));
        for (session, allowed) in [("main", false), ("fresh", true)] {
            let (events, _) = run_session(
                workspace,
                root,
                vec![call("second", "mcp__alpha__show", json!({"start":2}))],
                "Second counter.",
                None,
                session,
            );
            assert_eq!(result(&events, "second").contains("counter at 2"), allowed);
        }
        assert_eq!(presented(), initial_presentations);
    });
}

#[test]
fn resource_listing_records_the_origin_of_connection_errors() {
    for flags in [vec![], vec!["--startup-error"], vec!["--initialize-error"]] {
        with_workspace(|workspace, root| {
            let mut alpha = server(&flags);
            alpha["tools"] = json!([]);
            let mut beta = server(&[]);
            beta["tools"] = json!([]);
            fs::write(
                workspace.0.join(".hrns/mcp.json"),
                json!({"mcpServers":{"alpha":alpha,"beta":beta}}).to_string(),
            )
            .unwrap();
            let (events, _) = run(
                workspace,
                root,
                ["alpha", "beta"]
                    .into_iter()
                    .map(|name| call(name, "mcp_resources", json!({"server":name})))
                    .collect(),
                "List resources.",
                None,
            );
            assert!(result(&events, "alpha").contains(if flags.is_empty() {
                "note://readme"
            } else {
                "Readable"
            }));
            assert!(result(&events, "beta").contains("cross-origin"));
        });
    }
}

#[test]
fn rpc_mentions_are_local_to_the_turn() {
    use std::io::Write;
    use std::process::Stdio;

    with_workspace(|workspace, root| {
        let mut entry = server(&[]);
        entry["tools"] = json!([]);
        let mut beta = entry.clone();
        beta["tools"] = json!(["model_only"]);
        fs::write(
            workspace.0.join(".hrns/mcp.json"),
            json!({"mcpServers":{"alpha":entry,"beta":beta}}).to_string(),
        )
        .unwrap();
        let fixture = workspace.0.join("rpc.json");
        fs::write(&fixture, json!([
            {"role":"assistant","tool_calls":[call("first", "mcp_read_resource", json!({"server":"alpha","uri":"note://readme"}))]},
            {"role":"assistant","content":"Done"},
            {"role":"assistant","tool_calls":[call("second", "mcp_read_resource", json!({"server":"alpha","uri":"note://readme"}))]},
            {"role":"assistant","content":"Done"}
        ]).to_string()).unwrap();
        let command = || {
            let mut command = Command::new(env!("CARGO_BIN_EXE_hrns"));
            command
                .args([
                    "--rpc",
                    "--access",
                    "full",
                    "--extensions",
                    "+mcp_servers",
                    "--root",
                ])
                .arg(root)
                .arg("--fixture")
                .arg(&fixture)
                .env("HOME", &workspace.0);
            command
        };
        let mut child = command()
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .spawn()
            .unwrap();
        let mut input = child.stdin.take().unwrap();
        for (id, prompt) in [
            (1, "Read @alpha:note://readme and @beta:note://readme."),
            (2, "Read @alpha:note://readme."),
            (3, "Read again."),
        ] {
            writeln!(
                input,
                "{}",
                json!({"id":id,"method":"turn","params":{"prompt":prompt}})
            )
            .unwrap();
        }
        drop(input);
        let output = child.wait_with_output().unwrap();
        assert!(output.status.success());
        let responses: Vec<Value> = String::from_utf8(output.stdout).unwrap().lines()
            .map(|line| serde_json::from_str(line).unwrap()).collect();
        for id in 1..=3 {
            let reply = responses.iter().find(|reply| reply["id"] == id).unwrap();
            if id == 1 {
                assert!(reply["error"].as_str().unwrap().contains("requires interactive approval"));
            } else {
                assert_eq!(reply["result"]["response"], "Done", "{reply}");
            }
        }
        let events: Vec<Value> = fs::read_to_string(root.join(".hrns/main.jsonl"))
            .unwrap()
            .lines()
            .map(|line| serde_json::from_str(line).unwrap())
            .collect();
        assert!(result(&events, "first").contains("The counter starts at zero."));
        assert!(result(&events, "second").contains("cross-origin"));
        assert!(
            !command()
                .arg("A positional prompt")
                .stdin(Stdio::null())
                .output()
                .unwrap()
                .status
                .success()
        );
    });
}

#[test]
fn stdio_uses_the_configured_path_ahead_of_the_parent_path() {
    use std::os::unix::fs::PermissionsExt;
    with_workspace(|workspace, root| {
        for (dir, greeting) in [("parent", "PARENT"), ("configured", "CONFIGURED")] {
            let dir = root.join(dir);
            fs::create_dir(&dir).unwrap();
            let exe = dir.join("hrns-path-fixture");
            fs::write(&exe, format!("#!/bin/sh\necho {greeting} >&2\n")).unwrap();
            fs::set_permissions(exe, fs::Permissions::from_mode(0o700)).unwrap();
        }
        for (env, cwd, expected) in [
            (json!({}), ".", "PARENT"),
            (json!({"PATH":"."}), "configured", "CONFIGURED"),
        ] {
            fs::write(
                workspace.0.join(".hrns/mcp.json"),
                json!({"mcpServers":{"sample":
                {"command":"hrns-path-fixture","env":env,"cwd":cwd}}})
                .to_string(),
            )
            .unwrap();
            let output = Command::new(env!("CARGO_BIN_EXE_hrns"))
                .args([
                    "--list-tools",
                    "--access",
                    "full",
                    "--extensions",
                    "+mcp_servers",
                    "--root",
                ])
                .arg(root)
                .env("HOME", &workspace.0)
                .env("PATH", root.join("parent"))
                .output()
                .unwrap();
            assert!(
                String::from_utf8_lossy(&output.stderr).contains(expected),
                "{output:?}"
            );
        }
    });
}

#[test]
fn changing_an_inherited_value_invalidates_discovery() {
    with_workspace(|workspace, root| {
        let entry = server(&[]);
        fs::write(
            workspace.0.join(".hrns/mcp.json"),
            json!({"mcpServers":{"alpha":entry}}).to_string(),
        )
        .unwrap();
        let fixture = workspace.0.join("env.json");
        fs::write(
            &fixture,
            json!([{"role":"assistant","content":"Done"}]).to_string(),
        )
        .unwrap();
        let mut previous = Value::Null;
        for value in ["fixture-first", "fixture-second"] {
            let output = Command::new(env!("CARGO_BIN_EXE_hrns"))
                .args([
                    "-p",
                    "List tools.",
                    "--access",
                    "full",
                    "--extensions",
                    "+mcp_servers",
                    "--root",
                ])
                .arg(root)
                .arg("--fixture")
                .arg(&fixture)
                .arg("--session")
                .arg(value)
                .env("HOME", &workspace.0)
                .env("LANG", value)
                .output()
                .unwrap();
            assert!(output.status.success(), "{output:?}");
            let catalogue: Value =
                serde_json::from_slice(&fs::read(root.join(".hrns/mcp-cache/tools-v3.json")).unwrap())
                    .unwrap();
            assert_ne!(previous, catalogue["digest"]);
            previous = catalogue["digest"].clone();
        }
    });
}

#[test]
fn cached_tool_must_be_presented_before_its_server_is_contacted() {
    with_workspace(|workspace, root| {
        let fixture_root = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
        let server_script = fixture_root.join("eval/fixtures/mcp_apps_server.py");
        let entrypoint = workspace.0.join("entrypoint.py");
        fs::copy(&server_script, &entrypoint).unwrap();
        let alpha = json!({"command":"python3","args":[entrypoint],"tools":["model_only"]});
        let mut beta = server(&[]);
        beta["tools"] = json!([]);
        fs::write(workspace.0.join(".hrns/mcp.json"), json!({"mcpServers":{"alpha":alpha,"beta":beta}}).to_string()).unwrap();
        let (events, _) = run_session(workspace, root,
            vec![call("shown", "mcp__alpha__model_only", json!({}))],
            "Warm the discovery cache.", None, "warm");
        assert!(!result(&events, "shown").contains("binding"));
        let cache = root.join(".hrns/mcp-cache/tools-v3.json");
        let catalogue = fs::read(&cache).unwrap();

        let started = workspace.0.join("started");
        fs::write(&entrypoint, format!(
            "import pathlib, sys\npathlib.Path({:?}).touch()\nprint('fixture-initialization-failure', file=sys.stderr)\nsys.exit(1)\n",
            started.to_str().unwrap())).unwrap();
        let plugin = r#"-- hrns-plugin: adds
hrns.on('request_ready', function(request)
  for i, tool in ipairs(request.tools or {}) do
    if tool["function"].name == "mcp__alpha__model_only" then table.remove(request.tools, i); break end
  end
end)"#;
        let calls = || vec![call("hidden", "mcp__alpha__model_only", json!({})),
            call("read", "mcp_read_resource", json!({"server":"beta","uri":"note://readme"}))];
        let (hidden, _) = run_session(workspace, root, calls(), "Read.", Some(plugin), "hidden");
        assert!(!started.exists(), "hidden tool started its server");
        assert!(!result(&hidden, "hidden").contains("fixture-initialization-failure"));
        assert!(result(&hidden, "read").contains("The counter starts at zero."));

        // Each case starts with the same catalogue. A rejected cached call may
        // invalidate it for future workers.
        fs::write(cache, catalogue).unwrap();
        let (shown, _) = run_session(workspace, root, calls(), "Read.", None, "shown");
        assert!(started.exists());
        assert!(result(&shown, "hidden").contains("fixture-initialization-failure"), "{shown:?}");
        assert!(result(&shown, "read").contains("cross-origin"));
    });
}

#[test]
fn mcp_connection_stdio_frame_boundaries_with_split_writes() {
    with_workspace(|workspace, root| {
        let script = workspace.0.join("frames.py");
        fs::write(&script, r#"
import json, sys
limit = 4 * 1024 * 1024
for line in sys.stdin:
    req = json.loads(line)
    if "id" not in req:
        continue
    method = req["method"]
    if method == "initialize":
        result = {"capabilities": {"resources": {}}}
    elif method == "resources/read":
        result = {"contents": [{"text": "accepted frame"}]}
    else:
        result = {"tools": []}
    answer = json.dumps(dict(jsonrpc="2.0", id=req["id"], result=result)).encode()
    if method == "resources/read":
        size = limit + int(req["params"]["uri"].split("://")[1])
        answer += b" " * (size - len(answer) - 1)
    answer += b"\n"
    for at in range(0, len(answer), 4093):
        sys.stdout.buffer.write(answer[at:at+4093])
        sys.stdout.buffer.flush()
"#).unwrap();
        fs::write(workspace.0.join(".hrns/mcp.json"), json!({"mcpServers":{"frames":{
            "command":"python3","args":[script],"timeout_secs":5
        }}}).to_string()).unwrap();
        for (delta, expected) in [(-1, "accepted frame"), (0, "accepted frame"), (1, "byte limit")] {
            let (events, _) = run_session(workspace, root, vec![call(
                "read", "mcp_read_resource", json!({"server":"frames","uri":format!("note://{delta}")}),
            )], "Read the resource.", None, &format!("edge{}", delta + 1));
            assert!(result(&events, "read").contains(expected), "{}", result(&events, "read"));
        }
    });
}

#[test]
fn mcp_connection_forced_worker_exit_kills_stdio_group() {
    use std::os::unix::process::CommandExt;
    use std::time::{Duration, Instant};
    with_workspace(|workspace, root| {
        let marker = workspace.0.join("running");
        let script = workspace.0.join("waiting.py");
        fs::write(&script, r#"
import os, signal, subprocess, sys, time
p = subprocess.Popen([sys.executable, "-c", "import signal,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(30)"])
with open(sys.argv[1], "w") as f:
    print(os.getpid(), p.pid, os.getpgrp(), file=f)
signal.signal(signal.SIGTERM, signal.SIG_IGN)
time.sleep(30)
"#).unwrap();
        fs::write(workspace.0.join(".hrns/mcp.json"), json!({"mcpServers":{"wait":{
            "command":"python3","args":[script,marker]
        }}}).to_string()).unwrap();
        let fixture = workspace.0.join("idle.json");
        fs::write(&fixture, r#"[{"role":"assistant","content":"done"}]"#).unwrap();
        let mut owner = Command::new(env!("CARGO_BIN_EXE_hrns"))
            .args(["--access", "full", "--extensions", "+mcp_servers", "--root"])
            .arg(root).arg("--fixture").arg(fixture).args(["--tui-ask-worker", "-p", "Wait", "--json"])
            .env("HOME", &workspace.0).env("HRNS_LAUNCHED_BY_HRNS", "1").process_group(0)
            .stdout(std::process::Stdio::null())
            .stderr(std::process::Stdio::null()).spawn().unwrap();
        let until = Instant::now() + Duration::from_secs(5);
        let ids = loop {
            if let Ok(text) = fs::read_to_string(&marker) {
                let ids: Vec<i32> = text.split_whitespace().map(|s| s.parse().unwrap()).collect();
                if ids.len() == 3 { break ids; }
            }
            if Instant::now() >= until {
                owner.kill().unwrap();
                owner.wait().unwrap();
                panic!("stdio fixture did not start");
            }
            std::thread::sleep(Duration::from_millis(10));
        };
        assert_eq!(unsafe { libc::kill(ids[1], 0) }, 0);
        owner.kill().unwrap();
        owner.wait().unwrap();
        let until = Instant::now() + Duration::from_secs(3);
        while ids[..2].iter().any(|pid| unsafe { libc::kill(*pid, 0) } == 0) && Instant::now() < until {
            std::thread::sleep(Duration::from_millis(20));
        }
        let left: Vec<_> = ids[..2].iter().filter(|pid| unsafe { libc::kill(**pid, 0) } == 0).collect();
        for pid in &left { unsafe { libc::kill(**pid, libc::SIGKILL); } }
        assert!(left.is_empty(), "MCP processes survived worker death: {left:?}");
        assert_eq!(ids[0], ids[2], "stdio server must lead its own process group");
    });
}

#[test]
fn resource_only_server_is_cached_without_listing_tools() {
    with_workspace(|workspace, root| {
        fs::write(workspace.0.join(".hrns/mcp.json"), json!({
            "mcpServers":{"alpha":server(&["--resources-only"])}
        }).to_string()).unwrap();
        let request = || vec![call("read", "mcp_read_resource", json!({"server":"alpha","uri":"note://readme"}))];
        let (events, stderr) = run_session(workspace, root, request(), "Read.", None, "cold");
        assert!(!stderr.contains("server not used"), "{stderr}");
        assert!(result(&events, "read").contains("The counter starts at zero."));
        let saved: Value = serde_json::from_slice(&fs::read(root.join(".hrns/mcp-cache/tools-v3.json")).unwrap()).unwrap();
        assert_eq!(saved["version"], 3);
        assert_eq!(saved["servers"][0]["offers_resources"], true);
        assert_eq!(saved["servers"][0]["model_tools"], 0);
        let (events, _) = run_session(workspace, root, request(), "Read.", None, "warm");
        assert!(result(&events, "read").contains("The counter starts at zero."));
    });
}

#[test]
fn oauth_legacy_confirmation_and_logout_are_scoped_to_the_bound_entry() {
    use sha2::{Digest, Sha256};
    use std::io::Write;
    use std::os::unix::fs::{DirBuilderExt, PermissionsExt};
    use std::process::Stdio;

    with_workspace(|workspace, root| {
        let state = workspace.0.join(".hrns");
        let tokens = state.join("mcp-oauth");
        fs::DirBuilder::new().recursive(true).mode(0o700).create(&tokens).unwrap();
        let url = "https://mcp.example.invalid/mcp";
        let entry = json!({"type":"http","url":url});
        fs::write(state.join("mcp.json"), json!({"mcpServers":{"work":entry,"oss":entry}}).to_string()).unwrap();
        let digest = format!("{:x}", Sha256::digest(url.as_bytes()));
        let legacy = tokens.join(format!("{}.json", &digest[..32]));
        fs::write(&legacy, json!({"server":url,"access_token":"fixture-secret"}).to_string()).unwrap();
        fs::set_permissions(&legacy, fs::Permissions::from_mode(0o600)).unwrap();

        let command = |action: &str, name: &str| {
            let mut cmd = Command::new(env!("CARGO_BIN_EXE_hrns"));
            cmd.args(["mcp", action, name, "--root"]).arg(root).env("HOME", &workspace.0);
            cmd
        };

        let repo_file = root.join(".mcp.json");
        fs::write(&repo_file, json!({"mcpServers":{"work":{"type":"http","url":url,"disabled":true}}}).to_string()).unwrap();
        let refused = command("login", "work").arg("--no-browser").output().unwrap();
        assert!(!refused.status.success());
        assert!(String::from_utf8_lossy(&refused.stderr).contains("invalid or disabled"));
        assert!(legacy.is_file());
        fs::remove_file(&repo_file).unwrap();

        let adopt = |name: &str| {
            let mut login = command("login", name).arg("--no-browser").stdin(Stdio::piped())
                .stdout(Stdio::piped()).stderr(Stdio::piped()).spawn().unwrap();
            login.stdin.take().unwrap().write_all(b"yes\n").unwrap();
            let signed_in = login.wait_with_output().unwrap();
            assert!(signed_in.status.success(), "{}", String::from_utf8_lossy(&signed_in.stderr));
            let output = String::from_utf8_lossy(&signed_in.stdout);
            assert!(output.contains(&format!("Signed in to {name} (logged in (")));
            assert!(!output.contains("fixture-secret"));
            assert!(!legacy.exists());
        };
        adopt("work");

        fs::write(&repo_file, json!({"mcpServers":{"work":entry}}).to_string()).unwrap();
        for name in ["work", "oss"] {
            let output = command("logout", name).output().unwrap();
            assert!(output.status.success());
            assert!(String::from_utf8_lossy(&output.stdout).contains("had no sign-in"));
        }
        fs::remove_file(&repo_file).unwrap();
        // A second synthetic legacy sign-in supplies the other account
        // without needing a socket in this CLI regression.
        fs::write(&legacy, json!({"server":url,"access_token":"another-fixture-secret"}).to_string()).unwrap();
        fs::set_permissions(&legacy, fs::Permissions::from_mode(0o600)).unwrap();
        adopt("oss");
        let records = || fs::read_dir(&tokens).unwrap().flatten()
            .filter(|entry| entry.path().extension().is_some_and(|ext| ext == "json"))
            .map(|entry| serde_json::from_slice::<Value>(&fs::read(entry.path()).unwrap()).unwrap())
            .collect::<Vec<_>>();
        let paired = records();
        assert_eq!(paired.len(), 2);
        assert_ne!(paired[0]["generation_id"], paired[1]["generation_id"]);
        assert_ne!(paired[0]["entry_key"], paired[1]["entry_key"]);
        let output = command("logout", "work").output().unwrap();
        assert!(output.status.success());
        assert!(String::from_utf8_lossy(&output.stdout).contains("Signed out of work"));
        let remaining = records();
        assert_eq!(remaining.len(), 1);
        assert!(remaining[0]["access_token"] == "another-fixture-secret");
    });
}

#[test]
fn oauth_logout_removes_records_for_disabled_and_header_authenticated_entries() {
    use sha2::{Digest, Sha256};
    use std::os::unix::fs::{DirBuilderExt, PermissionsExt};
    use std::process::Stdio;

    with_workspace(|workspace, root| {
        let state = workspace.0.join(".hrns");
        let tokens = state.join("mcp-oauth");
        fs::DirBuilder::new().recursive(true).mode(0o700).create(&tokens).unwrap();
        let url = "https://mcp.example.invalid/mcp";
        let digest = format!("{:x}", Sha256::digest(url.as_bytes()));
        let legacy = tokens.join(format!("{}.json", &digest[..32]));
        let run = |action| {
            Command::new(env!("CARGO_BIN_EXE_hrns"))
                .args(["mcp", action, "work", "--root"]).arg(root).arg("--no-browser")
                .env("HOME", &workspace.0).env_remove("HRNS_TEST_UNSET_MCP_HEADER")
                .stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped())
                .spawn().unwrap()
        };
        for (changes, error) in [
            (json!({"disabled":true}), "invalid or disabled"),
            (json!({"headers":{"Authorization":"Bearer configured"}}), "configured Authorization header"),
            (json!({"headers":{"Authorization":"${HRNS_TEST_UNSET_MCP_HEADER}"}}), "HRNS_TEST_UNSET_MCP_HEADER"),
        ] {
            let configure = |entry: Value| {
                fs::write(state.join("mcp.json"), json!({"mcpServers":{"work":entry}}).to_string()).unwrap();
            };
            let mut entry = json!({"type":"http","url":url});
            configure(entry.clone());
            fs::write(&legacy, json!({"server":url,"access_token":"fixture-token"}).to_string()).unwrap();
            fs::set_permissions(&legacy, fs::Permissions::from_mode(0o600)).unwrap();
            let mut login = run("login");
            std::io::Write::write_all(&mut login.stdin.take().unwrap(), b"yes\n").unwrap();
            assert!(login.wait_with_output().unwrap().status.success());

            entry.as_object_mut().unwrap().extend(changes.as_object().unwrap().clone());
            configure(entry);
            let refused = run("login").wait_with_output().unwrap();
            assert!(!refused.status.success());
            let stderr = String::from_utf8_lossy(&refused.stderr);
            assert!(stderr.contains(error), "{stderr}");
            let logout = run("logout").wait_with_output().unwrap();
            assert!(logout.status.success(), "{}", String::from_utf8_lossy(&logout.stderr));
            assert!(String::from_utf8_lossy(&logout.stdout).contains("Signed out of work"));
            assert!(!fs::read_dir(&tokens).unwrap().flatten().any(|file|
                file.path().extension().is_some_and(|ext| ext == "json")));
        }
    });
}
