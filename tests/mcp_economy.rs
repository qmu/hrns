#![cfg(feature = "full")]

#[path = "support/workspace_mcp.rs"]
mod workspace_mcp;

use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{fs, path::PathBuf, process::Command};

struct Workspace {
    home: PathBuf,
    root: PathBuf,
    hrns: PathBuf,
}

impl Workspace {
    fn new(servers: usize, tools: usize) -> Self {
        let mut nonce = [0; 8];
        getrandom::getrandom(&mut nonce).unwrap();
        let home =
            std::env::temp_dir().join(format!("hrns-mcp-economy-{}", u64::from_ne_bytes(nonce)));
        let root = home.join("work");
        workspace_mcp::create_home(&home);
        fs::create_dir(&root).unwrap();
        fs::create_dir_all(home.join(".hrns")).unwrap();
        let script =
            PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("eval/fixtures/mcp_economy_server.py");
        let definitions = (1..=servers)
            .map(|i| {
                let name = format!("srv{i:02}");
                (
                    name.clone(),
                    json!({"command":"python3","args":[script,home,name,tools.to_string()]}),
                )
            })
            .collect::<serde_json::Map<_, _>>();
        fs::write(
            home.join(".hrns/mcp.json"),
            json!({"mcpServers":definitions}).to_string(),
        )
        .unwrap();
        Self {
            home,
            root,
            hrns: env!("CARGO_BIN_EXE_hrns").into(),
        }
    }

    fn spelling(&self, mode: &str) {
        fs::write(
            self.home.join("config.json"),
            json!({"mcp_disclosure":mode}).to_string(),
        )
        .unwrap();
    }

    fn run(
        &self,
        session: &str,
        selected: bool,
        replies: Vec<Value>,
        extra_hook: &str,
    ) -> Vec<Value> {
        let output = self.request(
            session,
            selected,
            replies,
            extra_hook,
            &["-p", "Use the supplied fixture."],
        );
        assert!(
            output.status.success(),
            "{}",
            String::from_utf8_lossy(&output.stderr)
        );
        Self::shapes(output)
    }

    fn request(
        &self,
        session: &str,
        selected: bool,
        replies: Vec<Value>,
        extra_hook: &str,
        invocation: &[&str],
    ) -> std::process::Output {
        let fixture = self.home.join("fixture.json");
        let capture = self.home.join("capture.lua");
        fs::write(&fixture, json!(replies).to_string()).unwrap();
        fs::write(&capture, format!(
            "-- hrns-plugin: adds\n{extra_hook}\nhrns.on('request_ready',function(r) print('MCP-SHAPE:' .. hrns.encode({{tools=r.tools,system=r.messages[1].content}})) end)\n"
        )).unwrap();
        let mut command = Command::new(&self.hrns);
        command
            .args(["--preset", "full", "--access", "full", "--root"])
            .arg(&self.root)
            .arg("--fixture")
            .arg(fixture)
            .arg("--plugin")
            .arg(capture)
            .args(["--session", session])
            .args(invocation)
            .env("HOME", &self.home)
            .env_remove("HRNS_API_KEY")
            .env_remove("HRNS_MODEL");
        if selected {
            command.args(["--extensions", "+mcp_servers"]);
        }
        let config = self.home.join("config.json");
        if config.is_file() {
            command.arg("--config").arg(config);
        }
        command.output().unwrap()
    }

    fn shapes(output: std::process::Output) -> Vec<Value> {
        String::from_utf8(output.stdout)
            .unwrap()
            .lines()
            .filter_map(|line| {
                line.strip_prefix("MCP-SHAPE:")
                    .map(|line| serde_json::from_str(line).unwrap())
            })
            .collect()
    }

    fn result(&self, session: &str, call_id: &str) -> String {
        fs::read_to_string(self.root.join(format!(".hrns/{session}.jsonl")))
            .unwrap()
            .lines()
            .map(|line| serde_json::from_str::<Value>(line).unwrap())
            .find(|event| event["type"] == "tool_end" && event["call_id"] == call_id)
            .unwrap()["result"]
            .as_str()
            .unwrap()
            .to_owned()
    }

    fn starts(&self) -> Vec<String> {
        fs::read_to_string(self.home.join("started"))
            .unwrap_or_default()
            .lines()
            .map(str::to_owned)
            .collect()
    }
}

impl Drop for Workspace {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.home);
    }
}

fn call(id: &str, name: &str, arguments: Value) -> Value {
    json!({"id":id, "type":"function", "function":{"name":name,"arguments":arguments.to_string()}})
}

fn calls(calls: Vec<Value>) -> Value {
    json!({"role":"assistant","content":null,"tool_calls":calls})
}

fn done() -> Value {
    json!({"role":"assistant","content":"Observed."})
}

fn target(server: &str, raw: &str) -> String {
    format!(
        "{:x}",
        Sha256::digest(json!(["hrns.mcp.target.v1", server, raw]).to_string())
    )
}

fn search(id: &str, server: Option<&str>, limit: usize) -> Value {
    let mut args = json!({"query":"*", "limit":limit});
    if let Some(server) = server {
        args["server"] = json!(server);
    }
    call(id, "mcp_search", args)
}

fn invoke(id: &str, server: &str) -> Value {
    call(
        id,
        "mcp_call",
        json!({"target":target(server,"tool_01"),"arguments":{}}),
    )
}

#[test]
fn turn1_byte_ledger_0_1_10_50_servers() {
    for count in [0, 1, 10, 50] {
        let env = Workspace::new(count, 20);
        let baseline = env.run("core", false, vec![done()], "").remove(0);
        let actual = env.run("mcp", true, vec![done()], "").remove(0);
        let len = |request: &Value| request["tools"].to_string().len();
        let delta = len(&actual) - len(&baseline);
        assert_eq!(len(&baseline), 1809);
        assert_eq!(delta, if count == 0 { 0 } else { 1326 }, "{actual}");
        if count == 0 {
            assert_eq!(actual, baseline);
        } else {
            assert_eq!(env.starts().len(), count);
            let warm = env.run("warm", true, vec![done()], "").remove(0);
            assert_eq!(warm, actual);
            assert_eq!(env.starts().len(), count);
        }
        println!(
            "servers={count} core={} with_mcp={} delta={delta} system_delta={}",
            len(&baseline),
            len(&actual),
            actual["system"].as_str().unwrap().len() - baseline["system"].as_str().unwrap().len()
        );
    }
}

#[test]
fn unpresented_target_and_same_batch_are_refused_then_only_target_is_started() {
    let env = Workspace::new(10, 20);
    env.run("warm", true, vec![done()], "");
    fs::write(env.home.join("started"), "").unwrap();
    let shapes = env.run(
        "main",
        true,
        vec![
            calls(vec![invoke("unsearched", "srv10")]),
            calls(vec![
                search("search", Some("srv10"), 1),
                invoke("premature", "srv10"),
            ]),
            calls(vec![invoke("allowed", "srv10")]),
            done(),
        ],
        "",
    );
    assert_eq!(shapes.len(), 4);
    assert!(shapes.windows(2).all(|pair| pair[0] == pair[1]));
    for attempt in ["unsearched", "premature"] {
        assert!(env.result("main", attempt).contains("not presented"));
    }
    assert!(
        env.result("main", "allowed")
            .contains("called srv10/tool_01")
    );
    assert_eq!(env.starts(), ["srv10"]);
    let view: Value = serde_json::from_slice(&fs::read(
        env.root.join(".hrns/mcp-sessions/main/view.json")
    ).unwrap()).unwrap();
    let key = format!("mcp:{}", target("srv10", "tool_01"));
    assert_eq!(view["tools"][&key][1]["called"], true);
    assert_eq!(view["tools"][&key][1]["server"], "srv10");
    assert_eq!(view["bytes"]["sent_tool_bytes"], 1326);
    assert!(view["bytes"]["sent_prompt_bytes"].as_u64().is_some_and(|bytes| bytes > 0));

}

#[test]
fn removed_search_result_never_authorizes_a_resumed_call() {
    let env = Workspace::new(1, 20);
    let remove = r#"
hrns.on('request_ready',function(r)
  for _, message in ipairs(r.messages) do
    if message.role == "tool" and message.tool_call_id == "search" then message.content = "removed" end
  end
end)
"#;
    env.run(
        "main",
        true,
        vec![
            calls(vec![search("search", Some("srv01"), 1)]),
            calls(vec![invoke("removed", "srv01")]),
            done(),
        ],
        remove,
    );
    assert!(env.result("main", "removed").contains("not presented"));
    env.run(
        "main",
        true,
        vec![calls(vec![invoke("resumed", "srv01")]), done()],
        "",
    );
    assert!(env.result("main", "resumed").contains("not presented"));
}

#[test]
fn continuation_freezes_prefix_and_rejects_changed_schema() {
    let env = Workspace::new(1, 20);
    let before = env.run(
        "main",
        true,
        vec![calls(vec![search("search", Some("srv01"), 1)]), done()],
        "",
    );
    fs::write(env.home.join("srv01-changed"), "").unwrap();
    env.spelling("eager");
    let after = env.run(
        "main",
        true,
        vec![calls(vec![invoke("changed", "srv01")]), done()],
        "",
    );
    assert_eq!(before[0], after[0]);
    assert!(env.result("main", "changed").contains("binding changed"));
    let disabled = env.run("main", false, vec![done()], "");
    assert!(disabled[0]["tools"].as_array().unwrap().iter().all(|tool| {
        !tool["function"]["name"]
            .as_str()
            .unwrap()
            .starts_with("mcp_")
    }));
}

#[test]
fn search_only_taints_origins_in_the_final_page() {
    let env = Workspace::new(2, 20);
    for (session, query, allowed) in [
        ("one", search("search", Some("srv01"), 1), true),
        (
            "both",
            call(
                "search",
                "mcp_search",
                json!({"query":"/^tool_01$/","limit":2}),
            ),
            false,
        ),
    ] {
        env.run(
            session,
            true,
            vec![
                calls(vec![query]),
                calls(vec![call(
                    "read",
                    "mcp_read_resource",
                    json!({"server":"srv01","uri":"note://example"}),
                )]),
                done(),
            ],
            "",
        );
        let result = env.result(session, "read");
        assert_eq!(result.contains("resource srv01"), allowed, "{result}");
        assert_eq!(result.contains("cross-origin"), !allowed, "{result}");
    }
}

#[test]
fn interrupted_delivery_does_not_authorize_on_continue() {
    let env = Workspace::new(2, 20);
    let stopped = env.request(
        "main",
        true,
        vec![calls(vec![search("search", Some("srv01"), 1)])],
        "",
        &["-p", "Search once."],
    );
    assert!(
        !stopped.status.success()
            || String::from_utf8_lossy(&stopped.stderr).contains("offline fixture exhausted")
    );
    let page = env.result("main", "search");
    assert!(page.contains(&target("srv01", "tool_01")), "{page}");
    let continued = env.request(
        "main",
        true,
        vec![
            calls(vec![
                invoke("interrupted", "srv01"),
                call(
                    "other",
                    "mcp_read_resource",
                    json!({"server":"srv02","uri":"note://example"}),
                ),
            ]),
            calls(vec![search("second_search", Some("srv01"), 1)]),
            calls(vec![invoke("presented", "srv01")]),
            done(),
        ],
        "",
        &["--continue"],
    );
    assert!(
        continued.status.success(),
        "{}",
        String::from_utf8_lossy(&continued.stderr)
    );
    assert!(env.result("main", "interrupted").contains("not presented"));
    let other = env.result("main", "other");
    assert!(other.contains("cross-origin"), "{other}");
    assert!(
        env.result("main", "presented")
            .contains("called srv01/tool_01")
    );
}

#[test]
fn old_search_cannot_authorize_a_replaced_connection_when_latest_page_is_omitted() {
    let env = Workspace::new(1, 1);
    env.spelling("deferred");
    let stopped = env.request(
        "main",
        true,
        vec![calls(vec![search("reused", Some("srv01"), 1)])],
        "",
        &["-p", "Search once."],
    );
    assert!(String::from_utf8_lossy(&stopped.stderr).contains("offline fixture exhausted"));
    assert!(
        env.result("main", "reused")
            .contains(&target("srv01", "tool_01"))
    );

    let config = env.home.join(".hrns/mcp.json");
    let mut servers: Value = serde_json::from_slice(&fs::read(&config).unwrap()).unwrap();
    servers["mcpServers"]["srv01"]["args"]
        .as_array_mut()
        .unwrap()
        .push(json!("replacement"));
    fs::write(config, servers.to_string()).unwrap();
    let omit_latest = r#"
hrns.on('request_ready', function(r)
  local first
  for _, message in ipairs(r.messages) do
    if message.role == "tool" and message.tool_call_id == "reused" then
      if first then message.content = "removed" else first = message end
    end
  end
end)
"#;
    env.run(
        "main",
        true,
        vec![
            calls(vec![search("reused", Some("srv01"), 1)]),
            calls(vec![invoke("omitted", "srv01")]),
            calls(vec![search("fresh", Some("srv01"), 1)]),
            calls(vec![invoke("allowed", "srv01")]),
            done(),
        ],
        omit_latest,
    );
    let omitted = env.result("main", "omitted");
    assert!(omitted.contains("not presented"), "{omitted}");
    assert!(
        env.result("main", "allowed")
            .contains("called srv01/tool_01")
    );
    assert_eq!(
        fs::read_to_string(env.home.join("called")).unwrap(),
        "srv01\n"
    );
}

#[test]
fn malformed_tool_list_during_discovery_does_not_panic() {
    let env = Workspace::new(2, 20);
    let malformed = env.home.join("srv01-malformed");
    fs::write(&malformed, "[]").unwrap();
    let initial = env.request(
        "discovery",
        true,
        vec![
            calls(vec![invoke("malformed", "srv01")]),
            calls(vec![search("healthy", Some("srv02"), 1)]),
            done(),
        ],
        "",
        &["-p", "Search the healthy server."],
    );
    let stderr = String::from_utf8_lossy(&initial.stderr);
    assert!(
        initial.status.success() && !stderr.contains("panicked"),
        "{stderr}"
    );
    assert!(stderr.contains("invalid MCP tools/list"), "{stderr}");
    assert!(
        env.result("discovery", "malformed")
            .contains("unknown MCP tool")
    );
    assert!(
        env.result("discovery", "healthy")
            .contains(&target("srv02", "tool_01"))
    );
    assert!(!env.home.join("called").exists());
}

#[test]
fn malformed_tool_list_during_revalidation_does_not_panic_or_dispatch() {
    let env = Workspace::new(1, 20);
    env.run(
        "main",
        true,
        vec![calls(vec![search("search", Some("srv01"), 1)]), done()],
        "",
    );
    fs::write(env.home.join("srv01-malformed"), "\"invalid page\"").unwrap();
    let resumed = env.request(
        "main",
        true,
        vec![calls(vec![invoke("malformed", "srv01")]), done()],
        "",
        &["--continue"],
    );
    let stderr = String::from_utf8_lossy(&resumed.stderr);
    assert!(
        resumed.status.success() && !stderr.contains("panicked"),
        "{stderr}"
    );
    assert!(
        env.result("main", "malformed")
            .contains("invalid MCP tools/list")
    );
    assert!(!env.home.join("called").exists());
}

#[test]
fn eager_budget_and_workspace_launch_limits_apply() {
    let small = Workspace::new(1, 4);
    let eager = small.run("eager", true, vec![done()], "").remove(0);
    let tools = eager["tools"].to_string();
    assert!(tools.contains("mcp__srv01__tool_04"));
    assert!(!tools.contains("mcp_search"));
    small.spelling("deferred");
    let kept = small.run("eager", true, vec![done()], "").remove(0);
    assert_eq!(eager, kept);
    let fresh = small.run("deferred", true, vec![done()], "").remove(0);
    assert!(fresh["tools"].to_string().contains("mcp_search"));

    let large = Workspace::new(1, 20);
    large.spelling("eager");
    let refused = large.request(
        "over-budget",
        true,
        vec![done()],
        "",
        &["-p", "Check the budget."],
    );
    assert!(!refused.status.success());
    assert!(String::from_utf8_lossy(&refused.stderr).contains("MCP disclosure refused"));

    let workspace = Workspace::new(9, 20);
    let _ = workspace.run("bounded", true, vec![done()], "");
    assert_eq!(workspace.starts().len(), 9);
}

#[test]
fn approved_workspace_servers_keep_the_eight_server_launch_bound() {
    let mut workspace = Workspace::new(0, 0);
    workspace.hrns = workspace_mcp::copy_hrns(&workspace.home);
    let definitions = (1..=9)
        .map(|i| {
            (
                format!("srv{i:02}"),
                json!({
                    "command":"hrns","args":["mcp","--root",".","--read-only"],"tools":["read"]
                }),
            )
        })
        .collect::<serde_json::Map<_, _>>();
    fs::write(
        workspace.root.join(".mcp.json"),
        json!({"mcpServers":definitions}).to_string(),
    )
    .unwrap();
    for name in definitions.keys() {
        let approval = |action, options: &[&str]| {
            Command::new(&workspace.hrns)
                .args(["approvals", action, "mcp", name, "--root"])
                .arg(&workspace.root)
                .args(options)
                .env("HOME", &workspace.home)
                .output()
                .unwrap()
        };
        let shown = approval("show", &["--json"]);
        assert!(shown.status.success(), "{shown:?}");
        let shown: Value = serde_json::from_slice(&shown.stdout).unwrap();
        let granted = approval(
            "approve",
            &["--yes", shown["binding_sha256"].as_str().unwrap()],
        );
        assert!(granted.status.success(), "{granted:?}");
    }
    workspace.run("bounded-workspace", true, vec![done()], "");
    let data = fs::read(workspace.root.join(".hrns/mcp-cache/tools-v3.json")).unwrap();
    let catalogue: Value = serde_json::from_slice(&data).unwrap();
    assert_eq!(catalogue["errors"], json!({}));
    assert_eq!(catalogue["limited"], true);
    let names = catalogue["servers"]
        .as_array()
        .unwrap()
        .iter()
        .map(|row| row["origin"]["server_id"].as_str().unwrap())
        .collect::<Vec<_>>();
    assert_eq!(
        names,
        (1..=8).map(|i| format!("srv{i:02}")).collect::<Vec<_>>()
    );
}

#[test]
fn target_permissions_filter_search_and_are_checked_again_on_call() {
    let env = Workspace::new(1, 20);
    let allowed = target("srv01", "tool_01");
    let denied = target("srv01", "tool_02");
    let rule = format!(
        r#"
hrns.flow = {{ permits = function(name) return name == "mcp_search" or name == "mcp_call" or name == "mcp:{allowed}" end }}
hrns.on("before_tool", function(call)
  if call.name == "mcp:{allowed}" then return "fixture target denied at execution" end
end)
"#
    );
    env.run(
        "main",
        true,
        vec![
            calls(vec![search("filtered", Some("srv01"), 5)]),
            calls(vec![invoke("rechecked", "srv01")]),
            done(),
        ],
        &rule,
    );
    let page = env.result("main", "filtered");
    assert!(page.contains(&allowed), "{page}");
    assert!(!page.contains(&denied), "{page}");
    assert!(
        env.result("main", "rechecked")
            .contains("fixture target denied at execution")
    );
}

#[test]
fn compaction_packs_whole_called_schemas_within_2048b_drops_changed_digests_and_preserves_taint() {
    let env = Workspace::new(2, 20);
    let mut replies = vec![calls(vec![call(
        "directory",
        "mcp_search",
        json!({"query":"/^tool_0[1-4]$/","limit":8}),
    )])];
    replies.push(calls(vec![
        invoke("changed", "srv01"),
        invoke("retained", "srv02"),
        call("second", "mcp_call", json!({"target":target("srv02","tool_02"),"arguments":{}})),
        call("third", "mcp_call", json!({"target":target("srv02","tool_03"),"arguments":{}})),
        call("fourth", "mcp_call", json!({"target":target("srv02","tool_04"),"arguments":{}})),
    ]));
    replies.push(done());
    env.run("main", true, replies, "");
    assert!(env.result("main", "fourth").contains("called srv02/tool_04"));
    fs::write(env.home.join("srv01-changed"), "").unwrap();

    let unsearched = target("srv02", "tool_20");
    let compacted = env.request(
        "main", true,
        vec![json!({"role":"assistant","content":format!("Fixture summary mentions {unsearched}.")})],
        "", &["--compact"],
    );
    assert!(compacted.status.success(), "{}", String::from_utf8_lossy(&compacted.stderr));
    let state: Value = serde_json::from_slice(&fs::read(env.root.join(".hrns/main.json")).unwrap()).unwrap();
    let summary = &state["messages"][1];
    assert_eq!(summary["_hrns_user_text_span"], json!([0, 0]));
    let body = summary["content"].as_str().unwrap();
    let block = body.split_once("<recent_mcp_tools untrusted=\"true\">").expect(body).1;
    assert!(block.ends_with("</recent_mcp_tools>"));
    assert!(block.len() + "<recent_mcp_tools untrusted=\"true\">".len() <= 2048);
    assert_eq!(block.matches("<mcp-tool-schema ").count(), block.matches("</mcp-tool-schema>").count());
    assert!(block.contains(&target("srv02", "tool_04")));
    assert!(block.contains("Previously called"));
    assert!(!block.contains(&target("srv01", "tool_01")));
    assert!(!block.contains(&unsearched));
    env.run("main", true, vec![
        calls(vec![
            invoke("after", "srv02"),
            call("forged", "mcp_call", json!({"target":unsearched,"arguments":{}})),
            call("resource", "mcp_read_resource", json!({"server":"srv02","uri":"note://example"})),
        ]), done(),
    ], "");
    assert!(env.result("main", "after").contains("called srv02/tool_01"));
    assert!(env.result("main", "forged").contains("not presented"));
    assert!(env.result("main", "resource").contains("cross-origin"));
}
