use super::*;
use mlua::LuaSerdeExt;

#[test]
fn deferred_identity_ignores_global_public_name_collisions() {
    let first = format!("p{}x", "a".repeat(64));
    let other = format!("p{}y", "a".repeat(64));
    for (left, right, a, b) in [
        ("a", "a__b", "b__c", "c"),
        ("a", "a", first.as_str(), other.as_str()),
    ] {
        let origins = [
            Origin::bind(left, &json!("left")).unwrap(),
            Origin::bind(right, &json!("right")).unwrap(),
        ];
        let listed = |raw| vec![json!({"name":raw,"inputSchema":{"type":"object"}})];
        let mut both = Vec::new();
        append_tools(left, 0, listed(a), &mut both);
        append_tools(right, 1, listed(b), &mut both);
        assert_eq!(both[0].name, both[1].name);
        let both = catalogue(&origins, both);
        let mut single = Vec::new();
        append_tools(right, 0, listed(b), &mut single);
        let single = catalogue(&origins[1..], single);
        let single = single.values().next().unwrap();
        let global = both
            .values()
            .find(|entry| entry.origin == single.origin)
            .unwrap();
        assert_ne!(single.tool.name, global.tool.name);
        assert_eq!(single.deferred_digest(), global.deferred_digest());
        assert_eq!(search::target_id(single), search::target_id(global));
    }
    let mut duplicates = Vec::new();
    let tool = json!({"name":"same","inputSchema":{"type":"object"}});
    append_tools("server", 0, vec![tool.clone(), tool], &mut duplicates);
    assert!(duplicates.is_empty());
}

#[test]
fn wire_routes_keep_mcp_definitions_and_native_signatures() {
    use crate::controller::{anthropic, gemini_route};

    let lua = mlua::Lua::new();
    lua.load(r#"
hrns = { tools = {} }
hrns.array = function(a) return a end
hrns.prompt = function() end
hrns.tool = function(tool)
  table.insert(hrns.tools, { type = "function", ["function"] = {
    name = tool.name, description = tool.description, parameters = tool.parameters,
  } })
end
host = { mcp_plan = function() return {mode = "deferred", prompt = "", has_resources = false}, {} end }
"#).exec().unwrap();
    lua.load(include_str!("../../lua/mcp_servers.lua"))
        .exec()
        .unwrap();
    let tools: Value = lua
        .from_value(lua.load("return hrns.tools").eval::<mlua::Value>().unwrap())
        .unwrap();
    let directory = search::directory(&[("server".into(), 20, false)], 1023);
    let mut body = json!({"tools":tools,"messages":[{"role":"system","content":directory},{"role":"user","content":"Search."}]});
    let mut config = crate::config::Config {
        model: "claude-fixture".into(),
        broker_stdio: true,
        ..Default::default()
    };
    let before = crate::responses::request(&body, &config).unwrap();
    let sent = anthropic::request(&before).unwrap();
    let prefix = anthropic::history::Prefix::from_request(&sent).unwrap();
    let thinking = json!({"type":"thinking","thinking":"fixture","signature":"OPAQUE+/="});
    let reasoning = json!({"type":"reasoning","summary":[],"_hrns_anthropic_block":{
        "version":1,"model":config.model,"prefix_sha256":prefix.digest(),"block":thinking
    }});
    let call = json!({"type":"function_call","call_id":"lookup","name":"mcp_search","arguments":"{\"query\":\"*\"}"});
    let page = json!({"role":"tool","tool_call_id":"lookup","content":"<mcp-search-results />"});
    body["messages"].as_array_mut().unwrap().extend([
        json!({"role":"assistant","content":"","_hrns_responses_output":[reasoning,call]}),
        page.clone(),
    ]);
    let after = crate::responses::request(&body, &config).unwrap();
    assert_eq!(before["tools"], after["tools"]);
    assert_eq!(before["input"][0], after["input"][0]);
    assert_eq!(after["input"][4]["output"], page["content"]);
    let later = anthropic::request(&after).unwrap();
    assert_eq!(sent["system"], later["system"]);
    assert_eq!(sent["tools"], later["tools"]);
    assert_eq!(later["messages"][1]["content"][0], thinking);

    config.model = "gemini-fixture".into();
    body["messages"][2]["_hrns_responses_output"] = json!([call]);
    body["messages"][2]["_hrns_responses_output"][0]["_hrns_gemini_signature"] =
        json!("gemini-signature");
    let later = gemini_route::request(&crate::responses::request(&body, &config).unwrap()).unwrap();
    let mut first = body.clone();
    first["messages"].as_array_mut().unwrap().truncate(2);
    let earlier =
        gemini_route::request(&crate::responses::request(&first, &config).unwrap()).unwrap();
    assert_eq!(earlier["systemInstruction"], later["systemInstruction"]);
    assert_eq!(earlier["tools"], later["tools"]);
    assert_eq!(
        later["contents"][1]["parts"][0]["thoughtSignature"],
        "gemini-signature"
    );

    #[cfg(feature = "http")]
    {
        let direct = crate::http_provider::with_model_options(&config, first);
        let later = crate::http_provider::with_model_options(&config, body);
        assert_eq!(direct["tools"], later["tools"]);
        assert_eq!(direct["messages"][0], later["messages"][0]);
    }
}

#[test]
fn catalogue_rejects_independent_bounds_before_mutating_usage() {
    let origin = Origin::bind("server", &json!("configured")).unwrap();
    let mut listed = Vec::new();
    append_tools(
        "server",
        0,
        vec![json!({"name":"tool","inputSchema":{"type":"object"}})],
        &mut listed,
    );
    let entry = Entry {
        origin,
        tool: listed.pop().unwrap(),
    };
    let snapshot = entry.snapshot();
    let bytes = snapshot.to_string().len() + 1;
    let nodes = nodes(&snapshot);
    for (tools_used, bytes_used, nodes_used) in [
        (MAX_TOTAL_TOOLS, 0, 0),
        (0, MAX_CATALOGUE_BYTES + 1 - bytes, 0),
        (0, 0, MAX_CATALOGUE_NODES + 1 - nodes),
    ] {
        let mut budget = CatalogueBudget {
            tools: tools_used,
            bytes: bytes_used,
            nodes: nodes_used,
        };
        assert!(!budget.reserve(&entry));
        assert_eq!(
            (budget.tools, budget.bytes, budget.nodes),
            (tools_used, bytes_used, nodes_used)
        );
    }
    let mut boundary = CatalogueBudget {
        tools: MAX_TOTAL_TOOLS - 1,
        bytes: MAX_CATALOGUE_BYTES - bytes,
        nodes: MAX_CATALOGUE_NODES - nodes,
    };
    assert!(boundary.reserve(&entry));
    assert!(!boundary.reserve(&entry));
}

#[cfg(test)]
#[test]
fn signed_mcp_history_is_resent_after_worker_restart_and_disclosure_change() {
    use crate::{
        config::{Args, Config},
        controller::{anthropic, gemini_route, stream::Outcome},
        runtime::Runtime,
    };
    use std::{
        io::{BufRead, BufReader, Write},
        process::{Command, Stdio},
        sync::atomic::AtomicBool,
    };

    const WORKER_ROOT: &str = "HRNS_TEST_SIGNED_MCP_WORKER_ROOT";
    const WORKER_MODEL: &str = "HRNS_TEST_SIGNED_MCP_WORKER_MODEL";
    const WORKER_MODE: &str = "HRNS_TEST_SIGNED_MCP_WORKER_MODE";
    if let Ok(root) = std::env::var(WORKER_ROOT) {
        static STOP: AtomicBool = AtomicBool::new(false);
        let args = Args::parse_from(
            [
                "--root",
                &root,
                "--preset",
                "full",
                "--access",
                "full",
                "--extensions",
                "+mcp_servers",
                "--session",
                "signed",
            ]
            .into_iter()
            .map(str::to_owned),
        )
        .unwrap()
        .unwrap();
        let mode = std::env::var(WORKER_MODE).unwrap();
        let config = Config {
            model: std::env::var(WORKER_MODEL).unwrap(),
            broker_stdio: true,
            mcp_disclosure: Some(mode.clone()),
            http_timeout_secs: 5,
            ..Config::default()
        };
        let runtime = Runtime::new(&args, config, &STOP).unwrap();
        let text = if mode == "deferred" {
            runtime.run("Search and call the fixture tool.")
        } else {
            runtime.resume()
        };
        assert_eq!(text.unwrap(), "Observed.");
        return;
    }

    for (model, convert, system_key) in [
        (
            "claude-fixture",
            anthropic::request as fn(&Value) -> Result<Value>,
            "system",
        ),
        ("gemini-fixture", gemini_route::request, "systemInstruction"),
    ] {
        let tree = crate::supervisor::scoped::Directory::new().unwrap();
        let root = &tree.0;
        let script =
            Path::new(env!("CARGO_MANIFEST_DIR")).join("eval/fixtures/mcp_economy_server.py");
        std::fs::write(
            root.join(".test-user-mcp.json"),
            json!({"mcpServers":{"economy_fixture":{
                "command":"python3","args":[script,root,"economy_fixture","1"]
            }}})
            .to_string(),
        )
        .unwrap();
        let thinking = json!({"type":"thinking","thinking":"fixture","signature":"OPAQUE+/="});
        let mut sent: Vec<Value> = Vec::new();
        for (mode, expected_requests) in [("deferred", 3), ("eager", 4)] {
            let mut child = Command::new(std::env::current_exe().unwrap())
                .args([
                    "--exact",
                    "mcp_client::economy_tests::signed_mcp_history_is_resent_after_worker_restart_and_disclosure_change",
                    "--nocapture",
                ])
                .env_clear()
                .env("HOME", root)
                .env("PATH", std::env::var_os("PATH").unwrap())
                .env(WORKER_ROOT, root)
                .env(WORKER_MODEL, model)
                .env(WORKER_MODE, mode)
                .stdin(Stdio::piped())
                .stdout(Stdio::piped())
                .spawn()
                .unwrap();
            let mut input = child.stdin.take().unwrap();
            for line in BufReader::new(child.stdout.take().unwrap()).lines() {
                let line = line.unwrap();
                let Ok(frame) = serde_json::from_str::<Value>(&line) else {
                    continue;
                };
                assert_eq!(frame["type"], "broker_request");
                let request = &frame["request"];
                let wire = convert(request).unwrap();
                if let Some(first) = sent.first() {
                    for key in [system_key, "tools"] {
                        assert_eq!(
                            serde_json::to_vec(&wire[key]).unwrap(),
                            serde_json::to_vec(first.get(key).unwrap()).unwrap(),
                        );
                    }
                    if model == "claude-fixture" {
                        assert!(
                            wire["messages"]
                                .as_array()
                                .unwrap()
                                .iter()
                                .flat_map(|message| message["content"].as_array().unwrap())
                                .any(|block| block == &thinking)
                        );
                    } else {
                        assert!(
                            wire["contents"]
                                .as_array()
                                .unwrap()
                                .iter()
                                .flat_map(|message| message["parts"].as_array().unwrap())
                                .any(|part| part["functionCall"]["name"] == "mcp_search"
                                    && part["thoughtSignature"] == "GEMINI+/=")
                        );
                    }
                }
                let output = match sent.len() {
                    0 if model == "claude-fixture" => {
                        let mut outcome = Outcome::Completed(json!({"output":[
                            {"type":"reasoning","summary":[],"_hrns_anthropic_block":{"block":thinking}},
                            {"type":"function_call","call_id":"search","name":"mcp_search",
                             "arguments":"{\"query\":\"*\",\"server\":\"economy_fixture\"}",
                             "_hrns_anthropic_block":{"block":{"type":"tool_use","id":"search","name":"mcp_search",
                                 "input":{"query":"*","server":"economy_fixture"}}}}
                        ]}));
                        anthropic::history::bind(request, &wire, &mut outcome).unwrap();
                        let Outcome::Completed(done) = outcome else {
                            unreachable!()
                        };
                        done["output"].clone()
                    }
                    0 => {
                        let reply = json!({"candidates":[{"content":{"parts":[{
                            "functionCall":{"name":"mcp_search","args":{"query":"*","server":"economy_fixture"}},
                            "thoughtSignature":"GEMINI+/="
                        }]}}]});
                        let Outcome::Completed(done) =
                            gemini_route::outcome(model, &reply).unwrap()
                        else {
                            unreachable!()
                        };
                        done["output"].clone()
                    }
                    1 => {
                        let page = request["input"]
                            .as_array()
                            .unwrap()
                            .iter()
                            .find(|item| item["type"] == "function_call_output")
                            .unwrap();
                        let target = dispatcher::digest(
                            json!(["hrns.mcp.target.v1", "economy_fixture", "tool_01"])
                                .to_string()
                                .as_bytes(),
                        );
                        assert!(page["output"].as_str().unwrap().contains(&target));
                        json!([{"type":"function_call","call_id":"invoke","name":"mcp_call",
                            "arguments":json!({"target":target,"arguments":{}}).to_string()}])
                    }
                    _ => {
                        assert!(request["input"].as_array().unwrap().iter().any(
                            |item| item["call_id"] == "invoke"
                                && item["output"].as_str().is_some_and(|text| {
                                    text.contains("called economy_fixture/tool_01")
                                })
                        ));
                        json!([{"type":"message","role":"assistant","content":[{"type":"output_text","text":"Observed."}]}])
                    }
                };
                sent.push(wire);
                let reply = json!({"status":"completed","output":output,
                    "usage":{"input_tokens":100,"output_tokens":10,"total_tokens":110}});
                writeln!(
                    input,
                    "{}",
                    json!({"type":"broker_response","seq":frame["seq"],"response":reply})
                )
                .unwrap();
            }
            assert!(
                child.wait().unwrap().success(),
                "{model} {mode} worker failed"
            );
            assert_eq!(sent.len(), expected_requests);
        }
    }
}

#[test]
fn mcp_review_secret_names_use_the_target_id_in_session_rows() {
    let origin = Origin::bind("alpha", &json!("fixture")).unwrap();
    for raw in ["https://example.test/private?token=fixture-name-canary", "user:fixture-name-canary@host"] {
        let mut tools = Vec::new();
        append_tools("alpha", 0, vec![json!({"name":raw,"inputSchema":{"type":"object"}})], &mut tools);
        let entries = catalogue(std::slice::from_ref(&origin), tools);
        let entry = entries.values().next().unwrap();
        assert_eq!(entry.tool.tool, raw);
        for deferred in [true, false] {
            assert_eq!(view_state::ToolRow::new(entry, deferred).name, search::target_id(entry));
        }
    }
}

#[test]
fn mcp_review_only_confirmed_requests_set_the_first_byte_count() {
    let root = std::env::temp_dir().join(crate::execution_journal::owner().unwrap());
    std::fs::create_dir(&root).unwrap();
    let scope = Scope {approval: None, approval_prompt: false, root: root.clone(), session: Some("fixture".into()),
        caller: Caller::Model, mentions: Vec::new(), ask: None};
    let exposure = ModelExposure {
        eager_skills: Vec::new(),
        deferred_skills: Default::default(),
        scope: scope.clone(),
        eager: Default::default(),
        search: Default::default(),
        pending_bytes: Default::default(),
        first_bytes: std::cell::RefCell::new(Some(view_state::FirstBytes {
            eager: Some(500), prompt: String::new(), resources: false,
        })),
    };
    let dir = scope.directory().unwrap();
    dir.write_private("view.json", br#"{"bytes":{"sent_tool_bytes":777},"tools":{}}"#).unwrap();
    let failed = json!({"tools":[{"function":{"name":"mcp_search","description":"First request"}}]});
    exposure.record(&failed).unwrap();
    assert!(view_state::snapshot(&scope).bytes.is_none());
    let delivered = json!({"tools":[{"function":{"name":"mcp_call"}}]});
    exposure.record(&delivered).unwrap();
    exposure.confirm().unwrap();
    let bytes = view_state::snapshot(&scope).bytes.unwrap();
    assert_eq!(bytes["sent_tool_bytes"], delivered["tools"][0].to_string().len() + 1);
    exposure.record(&failed).unwrap();
    exposure.confirm().unwrap();
    assert_eq!(view_state::snapshot(&scope).bytes, Some(bytes));
    std::fs::remove_dir_all(root).unwrap();
}
