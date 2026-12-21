#![cfg(feature = "full")]

#[path = "support/workspace_mcp.rs"]
mod workspace_mcp;

use serde_json::{Value, json};
use std::{
    fs,
    net::TcpListener,
    path::PathBuf,
    process::{Command, Output},
};

struct Fixture {
    home: PathBuf,
    root: PathBuf,
    hrns: PathBuf,
}

impl Fixture {
    fn new() -> Self {
        let mut nonce = [0; 16];
        getrandom::getrandom(&mut nonce).unwrap();
        let home = std::env::temp_dir().join(format!(
            "hrns-approvals-{:032x}",
            u128::from_ne_bytes(nonce)
        ));
        let root = home.join("repo");
        workspace_mcp::create_home(&home);
        fs::create_dir(&root).unwrap();
        Self {
            home: home.canonicalize().unwrap(),
            root: root.canonicalize().unwrap(),
            hrns: env!("CARGO_BIN_EXE_hrns").into(),
        }
    }

    fn write(&self, spec: Value) {
        fs::write(
            self.root.join(".mcp.json"),
            json!({"mcpServers":{"alpha":spec}}).to_string(),
        )
        .unwrap();
    }

    fn command(&self, args: &[&str]) -> Command {
        let mut command = Command::new(&self.hrns);
        command
            .args(args)
            .arg("--root")
            .arg(&self.root)
            .env("HOME", &self.home)
            .env_remove("HRNS_IN_COMMAND")
            .env_remove("HRNS_LAUNCHED_BY_HRNS");
        command
    }

    fn run(&self, args: &[&str]) -> Output {
        self.command(args).output().unwrap()
    }

    fn show(&self) -> Value {
        let output = self.run(&["approvals", "show", "mcp", "alpha", "--json"]);
        assert!(
            output.status.success(),
            "{}",
            String::from_utf8_lossy(&output.stderr)
        );
        serde_json::from_slice(&output.stdout).unwrap()
    }
}

impl Drop for Fixture {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.home);
    }
}

#[test]
fn workspace_approval_binds_configuration_and_can_be_revoked() {
    let fixture = Fixture::new();
    let spec =
        json!({"type":"http","url":"http://127.0.0.1:1/mcp","headers":{"X-Test":"fixture-secret"}});
    fixture.write(spec.clone());
    let show = fixture.show();
    let digest = show["binding_sha256"].as_str().unwrap();
    assert_eq!(digest.len(), 64);
    assert!(!show.to_string().contains("fixture-secret"));
    assert!(!fixture.home.join(".local").exists());
    for args in [
        vec!["approvals", "approve", "mcp", "alpha"],
        vec![
            "approvals",
            "approve",
            "mcp",
            "alpha",
            "--yes",
            &"0".repeat(64),
        ],
    ] {
        assert!(!fixture.run(&args).status.success());
    }
    let args = ["approvals", "approve", "mcp", "alpha", "--yes", digest];
    assert!(
        !fixture
            .command(&args)
            .env("HRNS_IN_COMMAND", "1")
            .output()
            .unwrap()
            .status
            .success()
    );
    let grant = fixture.run(&args);
    assert!(
        grant.status.success(),
        "{}",
        String::from_utf8_lossy(&grant.stderr)
    );
    let list = fixture.run(&["approvals", "list", "--json"]);
    let records: Value = serde_json::from_slice(&list.stdout).unwrap();
    let id = records[0]["record_id"].as_str().unwrap();
    assert_eq!(records[0]["binding_sha256"], digest);
    let mut changed = spec.clone();
    changed["headers"]["X-Test"] = json!("changed");
    fixture.write(changed);
    assert_ne!(fixture.show()["binding_sha256"], digest);
    fixture.write(spec);
    assert!(fixture.run(&["approvals", "revoke", id]).status.success());
    let list = fixture.run(&["approvals", "list", "--json"]);
    assert_eq!(
        serde_json::from_slice::<Value>(&list.stdout).unwrap(),
        json!([])
    );
    let audit =
        fs::read_to_string(fixture.home.join(".local/share/hrns/approvals/audit.jsonl")).unwrap();
    assert!(audit.contains("granted") && audit.contains("revoked"));
    assert!(!audit.contains("fixture-secret"));
}

#[test]
fn workspace_approval_precedes_explicit_use_and_oauth_probe() {
    let fixture = Fixture::new();
    let listener = match TcpListener::bind("127.0.0.1:0") {
        Ok(listener) => {
            listener.set_nonblocking(true).unwrap();
            Some(listener)
        }
        Err(error) if error.kind() == std::io::ErrorKind::PermissionDenied => None,
        Err(error) => panic!("bind loopback fixture: {error}"),
    };
    let address = listener
        .as_ref()
        .map(|listener| listener.local_addr().unwrap())
        .unwrap_or_else(|| "127.0.0.1:1".parse().unwrap());
    let spec = json!({"type":"http","url":format!("http://{address}/mcp")});
    // A user declaration of the same name does not authorize the workspace override.
    fs::create_dir(fixture.home.join(".hrns")).unwrap();
    fs::write(
        fixture.home.join(".hrns/mcp.json"),
        json!({"mcpServers":{"alpha": spec}}).to_string(),
    )
    .unwrap();
    fixture.write(spec);
    for args in [
        vec![
            "--access",
            "full",
            "--extensions",
            "+mcp_servers",
            "-p",
            "@alpha:note://entry",
            "--json",
        ],
        vec!["mcp", "login", "alpha", "--no-browser"],
    ] {
        let output = fixture.run(&args);
        assert!(!output.status.success());
        assert!(
            String::from_utf8_lossy(&output.stderr).contains("hrns approvals approve mcp alpha")
        );
        if let Some(listener) = &listener {
            assert_eq!(
                listener.accept().unwrap_err().kind(),
                std::io::ErrorKind::WouldBlock
            );
        }
    }
}

#[test]
fn workspace_approval_rejects_unverifiable_launches_and_interpolation() {
    let fixture = Fixture::new();
    for spec in [
        json!({"command":"/bin/sh","args":["-c","exit 0"]}),
        json!({"command":"python3","args":["server.py"]}),
        json!({"command":"hrns","args":["mcp","--root",".."]}),
        json!({"type":"http","url":"http://127.0.0.1:1/mcp","headers":{"X-Test":"${SECRET}"}}),
        json!({"type":"http","url":"http://127.0.0.1:1/mcp","headers":{"X-Test":"${SECRET:-default}"}}),
    ] {
        fixture.write(spec);
        assert!(
            !fixture
                .run(&["approvals", "show", "mcp", "alpha"])
                .status
                .success()
        );
    }
}

#[test]
fn workspace_approval_allows_pinned_self_stdio_and_disables_it_after_change() {
    let mut fixture = Fixture::new();
    fixture.hrns = workspace_mcp::copy_hrns(&fixture.home);
    let spec = json!({"command":"hrns","args":["mcp","--root",".","--read-only"],"tools":["read"]});
    fixture.write(spec.clone());
    let list = [
        "--access",
        "full",
        "--extensions",
        "+mcp_servers",
        "--list-tools",
        "--session",
        "catalogue",
    ];
    let before = fixture.run(&list);
    assert!(String::from_utf8_lossy(&before.stderr).contains("hrns approvals approve mcp alpha"));
    let current = fixture.show();
    let digest = current["binding_sha256"].as_str().unwrap();
    assert!(
        fixture
            .run(&["approvals", "approve", "mcp", "alpha", "--yes", digest])
            .status
            .success()
    );
    let after = fixture.run(&list);
    assert!(
        String::from_utf8_lossy(&after.stdout).contains("mcp__alpha__read"),
        "{after:?}"
    );
    fs::write(fixture.root.join("approved.txt"), "approved workspace file").unwrap();
    let replies = fixture.home.join("self-mcp.json");
    fs::write(
        &replies,
        json!([
            {"role":"assistant","tool_calls":[{"id":"read","type":"function","function":{
                "name":"mcp__alpha__read","arguments":r#"{"path":"approved.txt"}"#
            }}]},
            {"role":"assistant","content":"Done"}
        ])
        .to_string(),
    )
    .unwrap();
    let call = || {
        fixture
            .command(&[
                "--access",
                "full",
                "--extensions",
                "+mcp_servers",
                "-p",
                "Read it.",
                "--json",
            ])
            .arg("--fixture")
            .arg(&replies)
            .output()
            .unwrap()
    };
    let used = call();
    assert!(
        used.status.success(),
        "{}",
        String::from_utf8_lossy(&used.stderr)
    );
    assert!(
        String::from_utf8_lossy(&used.stdout).contains("approved workspace file"),
        "{used:?}"
    );

    let mut changed = spec.clone();
    changed["timeout_secs"] = json!(1);
    fixture.write(changed);
    let after_change = fixture.run(&list);
    assert!(!String::from_utf8_lossy(&after_change.stdout).contains("mcp__alpha__read"));
    assert!(
        String::from_utf8_lossy(&after_change.stderr).contains("hrns approvals approve mcp alpha")
    );
    fixture.write(spec);
    let list_records = fixture.run(&["approvals", "list", "--json"]);
    let rows: Value = serde_json::from_slice(&list_records.stdout).unwrap();
    let id = rows[0]["record_id"].as_str().unwrap();
    assert!(fixture.run(&["approvals", "revoke", id]).status.success());
    let refused = call();
    assert!(
        String::from_utf8_lossy(&refused.stdout).contains("hrns approvals approve mcp alpha"),
        "{refused:?}"
    );
    assert!(!String::from_utf8_lossy(&refused.stdout).contains("approved workspace file"));
    let after_revoke = fixture.run(&list);
    assert!(!String::from_utf8_lossy(&after_revoke.stdout).contains("mcp__alpha__read"));
    assert!(
        String::from_utf8_lossy(&after_revoke.stderr).contains("hrns approvals approve mcp alpha")
    );
}

#[test]
fn workspace_approval_reports_unavailable_to_rpc_turns() {
    use std::io::Write;
    use std::process::Stdio;
    let fixture = Fixture::new();
    fixture.write(json!({"type":"http","url":"http://127.0.0.1:1/mcp"}));
    let responses = fixture.home.join("responses.json");
    fs::write(
        &responses,
        r#"[{"role":"assistant","content":"no request expected"}]"#,
    )
    .unwrap();
    let mut process = fixture
        .command(&["--rpc", "--access", "full", "--extensions", "+mcp_servers"])
        .arg("--fixture")
        .arg(responses)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .unwrap();
    let mut input = process.stdin.take().unwrap();
    writeln!(
        input,
        "{}",
        json!({"id":1,"method":"turn","params":{"prompt":"@alpha:note://entry"}})
    )
    .unwrap();
    writeln!(input, "{}", json!({"id":2,"method":"shutdown"})).unwrap();
    drop(input);
    let output = process.wait_with_output().unwrap();
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    let stdout = String::from_utf8(output.stdout).unwrap();
    let reply = stdout
        .lines()
        .filter_map(|line| serde_json::from_str::<Value>(line).ok())
        .find(|row| row["id"] == 1)
        .unwrap();
    assert_eq!(reply["status"], "unavailable");
    assert!(
        reply["error"]
            .as_str()
            .unwrap()
            .contains("hrns approvals approve mcp alpha")
    );
}

#[cfg(target_os = "linux")]
#[test]
fn workspace_approval_state_cannot_be_mounted_as_a_linux_command_workspace() {
    let fixture = Fixture::new();
    let private = fixture.home.join(".local/share/hrns/approvals");
    fs::create_dir_all(&private).unwrap();
    fs::write(private.join("records.json"), "unchanged").unwrap();
    let replies = fixture.root.join("responses.json");
    fs::write(&replies, json!([
        {"role":"assistant","tool_calls":[{"id":"attempt","type":"function","function":{"name":"exec",
            "arguments":json!({"command":"cat .local/share/hrns/approvals/records.json; touch .local/share/hrns/approvals/new"}).to_string()}}]},
        {"role":"assistant","content":"Done"}
    ]).to_string()).unwrap();
    let output = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .args(["--root"])
        .arg(&fixture.home)
        .args(["--access", "workspace", "--fixture"])
        .arg(replies)
        .args(["-p", "Check the workspace.", "--json"])
        .env("HOME", &fixture.home)
        .output()
        .unwrap();
    assert!(
        String::from_utf8_lossy(&output.stdout)
            .contains("workspace contains protected approval state")
    );
    assert_eq!(
        fs::read_to_string(private.join("records.json")).unwrap(),
        "unchanged"
    );
    assert!(!private.join("new").exists());
}

#[test]
fn workspace_approval_refuses_ambiguous_and_linked_declarations() {
    use std::os::unix::fs::symlink;
    let fixture = Fixture::new();
    let config = fixture.root.join(".mcp.json");
    let show = ["approvals", "show", "mcp", "alpha"];
    fs::write(&config, br#"{"mcpServers":{"alpha":{"type":"http","url":"http://localhost:1/mcp","headers":{"X-Test":"first","X-Test":"second"}}}}"#).unwrap();
    assert!(!fixture.run(&show).status.success());
    fs::remove_file(&config).unwrap();
    let source = fixture.home.join("alternate.json");
    fs::write(
        &source,
        br#"{"mcpServers":{"alpha":{"type":"http","url":"http://localhost:1/mcp"}}}"#,
    )
    .unwrap();
    for symbolic in [true, false] {
        if symbolic {
            symlink(&source, &config).unwrap();
        } else {
            fs::hard_link(&source, &config).unwrap();
        }
        assert!(!fixture.run(&show).status.success());
        fs::remove_file(&config).unwrap();
    }
    fs::rename(source, &config).unwrap();
    assert!(fixture.run(&show).status.success());
}

#[test]
fn workspace_approval_accepts_flag_like_server_names() {
    let fixture = Fixture::new();
    fs::write(
        fixture.root.join(".mcp.json"),
        json!({"mcpServers":{
            "-alpha":{"type":"http","url":"http://127.0.0.1:1/mcp"}
        }})
        .to_string(),
    )
    .unwrap();
    let refusal = fixture.run(&[
        "--access",
        "full",
        "--extensions",
        "+mcp_servers",
        "-p",
        "/mcp__-alpha__read",
        "--json",
    ]);
    let stderr = String::from_utf8(refusal.stderr).unwrap();
    assert!(stderr.contains("hrns approvals approve --root"));
    assert!(stderr.contains("-- mcp -alpha"));
    // The option terminator applies to all remaining arguments.
    let cli = |action, options: &[&str]| {
        Command::new(env!("CARGO_BIN_EXE_hrns"))
            .args(["approvals", action, "--root"])
            .arg(&fixture.root)
            .args(options)
            .args(["--", "mcp", "-alpha"])
            .env("HOME", &fixture.home)
            .output()
            .unwrap()
    };
    let show = cli("show", &["--json"]);
    assert!(show.status.success(), "{show:?}");
    let show: Value = serde_json::from_slice(&show.stdout).unwrap();
    let digest = show["binding_sha256"].as_str().unwrap();
    assert!(!cli("approve", &["--yes", &"0".repeat(64)]).status.success());
    let approved = cli("approve", &["--yes", digest]);
    assert!(approved.status.success(), "{approved:?}");
}

#[test]
fn workspace_approval_resolves_explicit_mcp_slash_aliases() {
    use std::{io::Write, process::Stdio};
    let fixture = Fixture::new();
    fs::write(
        fixture.root.join(".mcp.json"),
        json!({"mcpServers":{
            "alpha":{"type":"http","url":"http://127.0.0.1:1/mcp"},
            "foo":{"type":"http","url":"http://127.0.0.1:1/mcp"},
            "foo__bar":{"type":"http","url":"http://127.0.0.1:1/mcp"},
            "repo__search":{"type":"http","url":"http://127.0.0.1:1/mcp"}
        }})
        .to_string(),
    )
    .unwrap();
    let fixture_path = fixture.home.join("responses.json");
    fs::write(
        &fixture_path,
        r#"[{"role":"assistant","content":"fixture answer"}]"#,
    )
    .unwrap();
    let args = ["--access", "full", "--extensions", "+mcp_servers"];
    let cases = [
        ("/mcp__alpha__read", "approve mcp alpha"),
        ("/mcp__repo__search__read", "approve mcp repo__search"),
        ("/repo__search:read", "approve mcp repo__search"),
        ("/mcp__foo__bar__read", "ambiguous"),
    ];
    for (prompt, expected) in cases {
        let output = fixture
            .command(&args)
            .arg("--fixture")
            .arg(&fixture_path)
            .args(["-p", prompt, "--json"])
            .output()
            .unwrap();
        assert!(!output.status.success(), "{prompt}: {output:?}");
        let stdout = String::from_utf8_lossy(&output.stdout);
        assert!(
            stdout.contains(r#""status":"unavailable""#),
            "{prompt}: {output:?}"
        );
        assert!(stdout.contains(expected), "{prompt}: {output:?}");
    }
    let mut rpc = fixture
        .command(&args)
        .arg("--rpc")
        .arg("--fixture")
        .arg(fixture_path)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .unwrap();
    let mut input = rpc.stdin.take().unwrap();
    for (i, (prompt, _)) in cases.iter().enumerate() {
        writeln!(
            input,
            "{}",
            json!({"id":i,"method":"turn","params":{"prompt":prompt}})
        )
        .unwrap();
    }
    writeln!(input, "{}", json!({"id":10,"method":"shutdown"})).unwrap();
    drop(input);
    let output = rpc.wait_with_output().unwrap();
    assert!(output.status.success(), "{output:?}");
    let stdout = String::from_utf8(output.stdout).unwrap();
    let rows: Vec<Value> = stdout
        .lines()
        .map(|line| serde_json::from_str(line).unwrap())
        .collect();
    for (i, (prompt, expected)) in cases.iter().enumerate() {
        let row = rows.iter().find(|row| row["id"] == i).unwrap();
        assert_eq!(row["status"], "unavailable", "{prompt}: {row}");
        assert!(
            row["error"].as_str().unwrap().contains(expected),
            "{prompt}: {row}"
        );
    }
}

#[test]
fn workspace_approval_oauth_errors_omit_endpoint_urls() {
    let fixture = Fixture::new();
    let secret = "private-endpoint-path";
    fixture.write(json!({"type":"http","url":format!("http://127.0.0.1:1/{secret}")}));
    let show = fixture.show();
    let digest = show["binding_sha256"].as_str().unwrap();
    assert!(
        fixture
            .run(&["approvals", "approve", "mcp", "alpha", "--yes", digest])
            .status
            .success()
    );
    let result = fixture.run(&["mcp", "login", "alpha", "--no-browser"]);
    assert!(!result.status.success());
    let stderr = String::from_utf8_lossy(&result.stderr);
    assert!(!stderr.contains(secret), "{stderr}");
    assert!(!String::from_utf8_lossy(&result.stdout).contains(secret));
}

#[test]
fn workspace_approval_oauth_refuses_secret_queries_before_login() {
    let fixture = Fixture::new();
    let secret = "fixture-oauth-query-secret";
    fixture.write(json!({"type":"http","url":format!("http://127.0.0.1:1/mcp?key={secret}")}));
    let show = fixture.show();
    assert!(!show.to_string().contains(secret));
    let digest = show["binding_sha256"].as_str().unwrap();
    assert!(
        fixture
            .run(&["approvals", "approve", "mcp", "alpha", "--yes", digest])
            .status
            .success()
    );
    let result = fixture.run(&["mcp", "login", "alpha", "--no-browser"]);
    assert!(!result.status.success());
    let stderr = String::from_utf8_lossy(&result.stderr);
    assert!(
        stderr.contains("OAuth") && stderr.contains("query"),
        "{stderr}"
    );
    assert!(!stderr.contains(secret), "{stderr}");
    assert!(!String::from_utf8_lossy(&result.stdout).contains(secret));
    assert!(!fixture.home.join(".hrns/mcp-oauth").exists());
}
