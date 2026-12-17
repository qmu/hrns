#![cfg(feature = "full")]
//! Full preset: runtime-elastic resources and decision-model calls, offline.
use serde_json::{Value, json};
use std::{fs, path::{Path, PathBuf}, process::Command};

/// Full's built-in modules; core loads them only on request.
const MODULES: &str = "memory,compaction,subagent,standard,workflow,parent_artifacts,project,patch,tool_routing,verify,resources,decide,flow,fleet,broker,builder,pipeline";

fn dir(name: &str) -> PathBuf {
    let root = std::env::temp_dir().join(format!("hrns-full-{name}-{}", std::process::id()));
    let _ = fs::remove_dir_all(&root);
    fs::create_dir_all(root.join("ws")).unwrap();
    root
}

fn run(root: &Path, fixture: Value, probe: &str) -> (bool, Vec<Value>, String) {
    fs::write(root.join("fixture.json"), fixture.to_string()).unwrap();
    fs::write(root.join("config.json"), json!({"model":"main","max_output_tokens":1024,
        "model_options":{"reasoning_effort":"low"},
        "elastic":{"max_output_tokens":4096,"efforts":["high"],"models":["decider"]}}).to_string()).unwrap();
    fs::write(root.join("probe.lua"), probe).unwrap();
    let output = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .args(["-p", "--json", "--preset", "full", "--extensions", MODULES, "--read-only", "--access", "hermetic"])
        .arg("--root").arg(root.join("ws"))
        .arg("--config").arg(root.join("config.json"))
        .arg("--fixture").arg(root.join("fixture.json"))
        .arg("--plugin").arg(root.join("probe.lua"))
        .arg("go")
        .output()
        .unwrap();
    let events = String::from_utf8_lossy(&output.stdout)
        .lines()
        .filter_map(|l| serde_json::from_str::<Value>(l).ok())
        .filter_map(|v| v.get("event").cloned())
        .collect();
    (output.status.success(), events, String::from_utf8_lossy(&output.stderr).into_owned())
}

fn reply(text: &str, finish: &str) -> Value {
    json!({"choices":[{"message":{"role":"assistant","content":text},"finish_reason":finish}],"usage":{"total_tokens":10}})
}

#[test]
fn full_parent_has_embedded_fleet_policy() {
    let root = dir("fleet-policy");
    let (ok, _, stderr) = run(&root, json!([reply("done", "stop")]), r#"
      local plan = hrns.fleet.plan({mem_available_mib=180, exec=false}, 'fix', 4, 24)
      assert(plan.level == 'M1' and plan.memory_budget_mib == 24)
      assert(plan.capabilities.write and not plan.capabilities.exec)
      local empty = hrns.fleet.plan({mem_available_mib=68}, 'triage')
      assert(hrns.encode(empty.plugins) == '[]')
    "#);
    assert!(ok, "{stderr}");
    fs::remove_dir_all(root).unwrap();
}

const PROBE: &str = r#"
local h = hrns
table.insert(h.hooks.before_request, function(request, state)
  if state then h.emit(state, { type = "probe_options", options = request.options or {} }) end
end)
local asked = false
table.insert(h.hooks.after_response, function(state)
  if asked then return end
  asked = true
  local id = h.decide{question = "pick", options = {{id="a",text="x"},{id="b",text="y"}}, model = "decider"}
  h.emit(state, { type = "probe_decided", id = id or "none" })
end)
"#;

#[test]
fn cut_reply_doubles_output_limit_and_decision_picks_an_option() {
    let root = dir("elastic");
    let (ok, events, stderr) = run(&root, json!([reply("cut", "length"), reply("final", "stop"), reply("b", "stop")]), PROBE);
    assert!(ok, "{stderr}");
    let kinds: Vec<&str> = events.iter().filter_map(|e| e["type"].as_str()).collect();
    assert!(kinds.contains(&"length_retry"), "{kinds:?}");
    let options: Vec<&Value> = events.iter().filter(|e| e["type"] == "probe_options").map(|e| &e["options"]).collect();
    assert!(options.iter().any(|o| o["max_output_tokens"] == 2048), "{options:?}");
    assert!(events.iter().any(|e| e["type"] == "probe_decided" && e["id"] == "b"));
    fs::remove_dir_all(root).unwrap();
}

#[test]
fn ungranted_model_is_refused_by_rust_even_if_lua_asks() {
    let root = dir("refused");
    let probe = r#"
local h = hrns
table.insert(h.hooks.before_request, function(request) request.options = { model = "not-granted" } end)
"#;
    let (ok, _, stderr) = run(&root, json!([reply("final", "stop")]), probe);
    assert!(!ok);
    assert!(stderr.contains("model not granted"), "{stderr}");
    fs::remove_dir_all(root).unwrap();
}

fn call(id: &str, name: &str, args: Value) -> Value {
    json!({"choices":[{"message":{"role":"assistant","content":null,"tool_calls":[
        {"id":id,"type":"function","function":{"name":name,"arguments":args.to_string()}}]},"finish_reason":"tool_calls"}],
        "usage":{"total_tokens":10}})
}

#[test]
fn recipes_append_escalate_and_route_effort() {
    let root = dir("recipes");
    let recipes = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("recipes");
    fs::write(root.join("fixture.json"), json!([
        call("c1", "read", json!({"path":"missing.txt"})),
        call("c2", "list", json!({"path":"."})),
        call("c3", "write", json!({"path":"big.txt","content":"part one\n"})),
        call("c4", "append", json!({"path":"big.txt","content":"part two\n"})),
        reply("done", "stop"),
    ]).to_string()).unwrap();
    fs::write(root.join("config.json"), json!({"model":"main","max_output_tokens":1024,
        "model_options":{"reasoning_effort":"low"},
        "elastic":{"max_output_tokens":4096,"efforts":["none","high"],"models":[]}}).to_string()).unwrap();
    fs::write(root.join("probe.lua"), r#"
local h = hrns
table.insert(h.hooks.before_request, function(request, state)
  if state then h.emit(state, { type = "probe_options", options = request.options or {} }) end
end)
"#).unwrap();
    let mut command = Command::new(env!("CARGO_BIN_EXE_hrns"));
    command.args(["-p", "--json", "--preset", "full", "--extensions", MODULES])
        .arg("--root").arg(root.join("ws"))
        .arg("--config").arg(root.join("config.json"))
        .arg("--fixture").arg(root.join("fixture.json"));
    for recipe in ["append_writer", "effort_escalation", "step_router"] {
        command.arg("--plugin").arg(recipes.join(format!("{recipe}.lua")));
    }
    let output = command.arg("--plugin").arg(root.join("probe.lua")).arg("go").output().unwrap();
    assert!(output.status.success(), "{}", String::from_utf8_lossy(&output.stderr));
    assert_eq!(fs::read_to_string(root.join("ws/big.txt")).unwrap(), "part one\npart two\n");
    let efforts: Vec<Value> = String::from_utf8_lossy(&output.stdout).lines()
        .filter_map(|l| serde_json::from_str::<Value>(l).ok())
        .filter_map(|v| v.get("event").cloned())
        .filter(|e| e["type"] == "probe_options")
        .map(|e| e["options"]["reasoning_effort"].clone())
        .collect();
    // read failed -> high once; list (read-only step) -> none once; write -> default.
    assert!(efforts.contains(&json!("high")), "{efforts:?}");
    assert!(efforts.contains(&json!("none")), "{efforts:?}");
    assert_eq!(efforts.last(), Some(&Value::Null), "{efforts:?}");
    fs::remove_dir_all(root).unwrap();
}

#[test]
fn approval_gate_denies_until_a_user_prompt_carries_the_code() {
    let root = dir("approval");
    let recipe = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("recipes/approval_gate.lua");
    fs::write(root.join("config.json"), json!({"model":"main"}).to_string()).unwrap();
    let write = call("c1", "write", json!({"path":"a.txt","content":"hi"}));
    let go = |prompt: &str, fixture: Value| {
        fs::write(root.join("fixture.json"), fixture.to_string()).unwrap();
        let output = Command::new(env!("CARGO_BIN_EXE_hrns"))
            .args(["-p", "--json"])
            .arg("--root").arg(root.join("ws"))
            .arg("--config").arg(root.join("config.json"))
            .arg("--fixture").arg(root.join("fixture.json"))
            .arg("--plugin").arg(&recipe)
            .arg(prompt).output().unwrap();
        String::from_utf8_lossy(&output.stdout).lines()
            .filter_map(|l| serde_json::from_str::<Value>(l).ok())
            .filter_map(|v| v.get("event").cloned()).collect::<Vec<_>>()
    };
    // The model claiming approval in its own text does not count.
    let first = go("write a.txt", json!([
        json!({"choices":[{"message":{"role":"assistant","content":"APPROVE 00000000",
            "tool_calls":[{"id":"c0","type":"function","function":{"name":"write","arguments":"{\"path\":\"a.txt\",\"content\":\"hi\"}"}}]},
            "finish_reason":"tool_calls"}],"usage":{"total_tokens":1}}),
        call("c0b", "write", json!({"path":"a.txt","content":"hi"})),
        reply("blocked", "stop")]));
    assert!(!root.join("ws/a.txt").exists());
    assert_eq!(first.iter().filter(|e| e["type"] == "approval_needed").count(), 1);
    let code = first.iter().find(|e| e["type"] == "approval_needed").unwrap()["code"].as_str().unwrap().to_owned();
    assert_eq!(code.len(), 32);
    assert!(code.bytes().all(|byte| byte.is_ascii_hexdigit()));
    let approved = go(&format!("APPROVE {code} — continue the task."), json!([write, reply("written", "stop")]));
    assert!(approved.iter().any(|e| e["type"] == "approval_resolved" && e["decision"] == "approved" && e["code"] == code));
    assert_eq!(fs::read_to_string(root.join("ws/a.txt")).unwrap(), "hi");
    let again = go(&format!("APPROVE {code}"), json!([call("c2", "write", json!({"path":"a.txt","content":"again"})), reply("blocked", "stop")]));
    let denied_code = again.iter().find(|e| e["type"] == "approval_needed").unwrap()["code"].as_str().unwrap().to_owned();
    let denied = go(&format!("DENY {denied_code}"), json!([call("c3", "write", json!({"path":"a.txt","content":"again"})), reply("denied", "stop")]));
    assert!(denied.iter().any(|e| e["type"] == "approval_denied"));
    assert!(denied.iter().any(|e| e["type"] == "approval_resolved" && e["decision"] == "denied" && e["code"] == denied_code));
    assert!(!denied.iter().any(|e| e["type"] == "approval_needed"));
    let retried = go("try again", json!([call("c4", "write", json!({"path":"a.txt","content":"again"})), reply("denied", "stop")]));
    assert!(!retried.iter().any(|e| e["type"] == "approval_needed"));
    assert_eq!(fs::read_to_string(root.join("ws/a.txt")).unwrap(), "hi");
    fs::remove_dir_all(root).unwrap();
}

#[test]
fn optional_approval_policy_also_guards_full_patch_tool() {
    let root=dir("approval-patch");
    let recipe=PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("recipes/approval_gate.lua");
    fs::write(root.join("ws/source.lua"),"return 1\n").unwrap();
    let patch=call("patch","apply_patch",json!({"path":"source.lua",
        "patch":"@@ -1 +1 @@\n-return 1\n+return 2\n"}));
    let go=|prompt:&str,fixture:Value| {
        fs::write(root.join("fixture.json"),fixture.to_string()).unwrap();
        let output=Command::new(env!("CARGO_BIN_EXE_hrns"))
            .args(["--preset","full","--extensions",MODULES,"-p","--json"])
            .arg("--root").arg(root.join("ws"))
            .arg("--fixture").arg(root.join("fixture.json"))
            .arg("--plugin").arg(&recipe)
            .arg(prompt).output().unwrap();
        assert!(output.status.success(),"{}",String::from_utf8_lossy(&output.stderr));
        String::from_utf8_lossy(&output.stdout).lines()
            .filter_map(|line|serde_json::from_str::<Value>(line).ok())
            .filter_map(|frame|frame.get("event").cloned()).collect::<Vec<_>>()
    };
    let pending=go("Patch the Lua file.",json!([patch.clone(),reply("waiting","stop")]));
    let code=pending.iter().find(|event|event["type"]=="approval_needed")
        .unwrap()["code"].as_str().unwrap().to_owned();
    assert_eq!(fs::read_to_string(root.join("ws/source.lua")).unwrap(),"return 1\n");
    let approved=go(&format!("APPROVE {code}"),json!([patch,reply("patched","stop")]));
    assert!(approved.iter().any(|event|event["type"]=="approval_resolved"
        && event["decision"]=="approved"));
    assert_eq!(fs::read_to_string(root.join("ws/source.lua")).unwrap(),"return 2\n");
    fs::remove_dir_all(root).unwrap();
}

#[test]
fn budget_finisher_adds_a_transient_note_near_the_end() {
    let root = dir("finisher");
    let recipe = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("recipes/budget_finisher.lua");
    fs::write(root.join("config.json"), json!({"model":"main","max_requests":3}).to_string()).unwrap();
    fs::write(root.join("fixture.json"), json!([call("c1","list",json!({"path":"."})), call("c2","list",json!({"path":"."})), reply("done","stop")]).to_string()).unwrap();
    fs::write(root.join("probe.lua"), r#"
local h = hrns
table.insert(h.hooks.before_request, function(request, state)
  local last = request.messages[#request.messages]
  if state then h.emit(state, { type = "probe_last", note = (last.role == "user" and last.content:find("Budget nearly exhausted")) and true or false, saved = #state.messages, sent = #request.messages }) end
end)
"#).unwrap();
    let output = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .args(["-p", "--json"]).arg("--root").arg(root.join("ws"))
        .arg("--config").arg(root.join("config.json")).arg("--fixture").arg(root.join("fixture.json"))
        .arg("--plugin").arg(&recipe).arg("--plugin").arg(root.join("probe.lua")).arg("go").output().unwrap();
    assert!(output.status.success(), "{}", String::from_utf8_lossy(&output.stderr));
    let probes: Vec<Value> = String::from_utf8_lossy(&output.stdout).lines()
        .filter_map(|l| serde_json::from_str::<Value>(l).ok()).filter_map(|v| v.get("event").cloned())
        .filter(|e| e["type"] == "probe_last").collect();
    assert!(probes.iter().any(|p| p["note"] == true), "{probes:?}");
    assert!(probes.iter().all(|p| p["note"] == false || p["sent"].as_u64() == p["saved"].as_u64().map(|n| n + 1)), "{probes:?}");
    fs::remove_dir_all(root).unwrap();
}

#[test]
fn clef_decision_calls_are_granted_budgeted_and_shaped_by_lua() {
    let root = dir("clef");
    fs::write(root.join("config.json"), json!({"model":"main",
        "elastic":{"decision":{"max_calls":4,"models":{"clef-flash":"https://example.invalid/ai/run/%40cf/cloudflare/clef-flash"}}}}).to_string()).unwrap();
    // Fixture order: the decision answer, then the main model's final reply.
    fs::write(root.join("fixture.json"), json!([
        {"answers":{"decision":{"type":"choice","choice":"verify","probabilities":{"finish":0.3,"verify":0.7},"confidence":0.4}},
         "usage":{"input_tokens":120}},
        reply("done", "stop")]).to_string()).unwrap();
    fs::write(root.join("probe.lua"), r#"
local h = hrns
h.decision.clef_model = "clef-flash"
local asked = false
table.insert(h.hooks.before_request, function(request, state)
  if asked or not state then return end
  asked = true
  local choice, record = h.decide{ question = "next?", options = {{id="finish"},{id="verify"}}, fallback = "finish" }
  local low, low_record = choice, record
  h.emit(state, { type = "probe_clef", choice = choice, confidence = record.confidence, tokens = record.tokens,
    granted = h.resources.ceilings().decision_models })
  local ok, err = pcall(h.clef, "x", { q = { type = "noul", instructions = "?" } }, "not-granted")
  h.emit(state, { type = "probe_refused", ok = ok, err = tostring(err) })
end)
"#).unwrap();
    let output = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .args(["-p", "--json", "--preset", "full", "--extensions", MODULES, "--read-only"]).arg("--root").arg(root.join("ws"))
        .arg("--config").arg(root.join("config.json")).arg("--fixture").arg(root.join("fixture.json"))
        .arg("--plugin").arg(root.join("probe.lua")).arg("go").output().unwrap();
    assert!(output.status.success(), "{}", String::from_utf8_lossy(&output.stderr));
    let events: Vec<Value> = String::from_utf8_lossy(&output.stdout).lines()
        .filter_map(|l| serde_json::from_str::<Value>(l).ok()).filter_map(|v| v.get("event").cloned()).collect();
    let clef = events.iter().find(|e| e["type"] == "probe_clef").unwrap();
    assert_eq!(clef["choice"], "verify");
    assert_eq!(clef["confidence"], 0.4);
    assert_eq!(clef["tokens"], 120);
    assert_eq!(clef["granted"], json!(["clef-flash"]));
    let refused = events.iter().find(|e| e["type"] == "probe_refused").unwrap();
    assert_eq!(refused["ok"], false);
    assert!(refused["err"].as_str().unwrap().contains("decision model not granted"));
    fs::remove_dir_all(root).unwrap();
}

#[test]
fn clef_recipes_route_effort_and_gate_finish_from_probabilities() {
    let root = dir("clef-recipes");
    let recipes = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("recipes");
    fs::write(root.join("config.json"), json!({"model":"main","model_options":{"reasoning_effort":"low"},
        "elastic":{"efforts":["none","high"],"decision":{"max_calls":8,"models":{"clef-flash":"https://example.invalid/x"}}}}).to_string()).unwrap();
    fs::write(root.join("fixture.json"), json!([
        call("c1", "list", json!({"path":"."})),
        {"answers":{"difficulty":{"type":"score","score":1.8,"confidence":0.7}},"usage":{"input_tokens":300}},
        reply("All done.", "stop"),
        {"answers":{"done":{"type":"noul","noul":0.2}},"usage":{"input_tokens":200}},
        {"answers":{"difficulty":{"type":"score","score":1.0,"confidence":0.7}},"usage":{"input_tokens":300}},
        reply("Checked again; done.", "stop"),
    ]).to_string()).unwrap();
    fs::write(root.join("cfg.lua"), "hrns.decision.clef_model = \"clef-flash\"\n").unwrap();
    let mut command = Command::new(env!("CARGO_BIN_EXE_hrns"));
    command.args(["-p", "--json", "--preset", "full", "--extensions", MODULES, "--read-only"]).arg("--root").arg(root.join("ws"))
        .arg("--config").arg(root.join("config.json")).arg("--fixture").arg(root.join("fixture.json"))
        .arg("--plugin").arg(root.join("cfg.lua"));
    for recipe in ["clef_state", "clef_effort_router", "clef_finish_gate"] {
        command.arg("--plugin").arg(recipes.join(format!("{recipe}.lua")));
    }
    let output = command.arg("go").output().unwrap();
    assert!(output.status.success(), "{}", String::from_utf8_lossy(&output.stderr));
    let events: Vec<Value> = String::from_utf8_lossy(&output.stdout).lines()
        .filter_map(|l| serde_json::from_str::<Value>(l).ok()).filter_map(|v| v.get("event").cloned()).collect();
    let decisions: Vec<&Value> = events.iter().filter(|e| e["type"] == "decision").collect();
    assert_eq!(decisions[0]["effort"], "high", "{decisions:?}");
    assert_eq!(decisions[1]["probability_done"], 0.2);
    assert!(events.iter().any(|e| e["type"] == "finish_deferred"));
    assert!(events.iter().any(|e| e["type"] == "done" && e["text"] == "Checked again; done."));
    fs::remove_dir_all(root).unwrap();
}

#[test]
fn flow_narrows_tools_per_state_and_moves_on_conditions() {
    let root = dir("flow");
    let flow = fs::read_to_string(PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("recipes/flows/explore_implement_verify.json")).unwrap();
    fs::write(root.join("load.lua"), format!("hrns.flow.load([==[{flow}]==])\n")).unwrap();
    fs::write(root.join("probe.lua"), r#"
local h = hrns
table.insert(h.hooks.before_request, function(request, state)
  local names = {}
  for _, tool in ipairs(request.tools or {}) do table.insert(names, tool["function"].name) end
  if state then h.emit(state, { type = "probe_tools", tools = names, current = state.flow and state.flow.current }) end
end)
"#).unwrap();
    fs::write(root.join("config.json"), json!({"model":"main","model_options":{"reasoning_effort":"low"}}).to_string()).unwrap();
    fs::write(root.join("fixture.json"), json!([
        call("c1", "write", json!({"path":"a.txt","content":"early"})),
        call("c2", "list", json!({"path":"."})),
        call("c3", "write", json!({"path":"a.txt","content":"hi"})),
        reply("done", "stop"),
    ]).to_string()).unwrap();
    let output = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .args(["-p", "--json", "--preset", "full", "--extensions", MODULES]).arg("--root").arg(root.join("ws"))
        .arg("--config").arg(root.join("config.json")).arg("--fixture").arg(root.join("fixture.json"))
        .arg("--plugin").arg(root.join("load.lua")).arg("--plugin").arg(root.join("probe.lua")).arg("go").output().unwrap();
    assert!(output.status.success(), "{}", String::from_utf8_lossy(&output.stderr));
    let events: Vec<Value> = String::from_utf8_lossy(&output.stdout).lines()
        .filter_map(|l| serde_json::from_str::<Value>(l).ok()).filter_map(|v| v.get("event").cloned()).collect();
    assert!(events.iter().any(|e| e["type"] == "flow_definition"));
    let probes: Vec<&Value> = events.iter().filter(|e| e["type"] == "probe_tools").collect();
    assert_eq!(probes[0]["current"], "explore");
    assert!(!probes[0]["tools"].as_array().unwrap().contains(&json!("write")), "{:?}", probes[0]);
    let denied = events.iter().find(|e| e["type"] == "tool_end" && e["call_id"] == "c1").unwrap();
    assert_eq!(denied["is_error"], true);
    let moves: Vec<(String, String)> = events.iter().filter(|e| e["type"] == "flow_state")
        .map(|e| (e["from"].as_str().unwrap().to_owned(), e["to"].as_str().unwrap().to_owned())).collect();
    assert_eq!(moves, vec![("explore".to_owned(), "implement".to_owned()), ("implement".to_owned(), "verify".to_owned())]);
    assert_eq!(fs::read_to_string(root.join("ws/a.txt")).unwrap(), "hi");
    fs::remove_dir_all(root).unwrap();
}

#[test]
fn lua_can_shrink_the_working_context_at_runtime() {
    let run = |shrink: bool| {
        let root = dir(if shrink { "ctx-small" } else { "ctx-default" });
        for i in 1..=4 { fs::write(root.join(format!("ws/big{i}.txt")), format!("{i}").repeat(3000) + "\n").unwrap(); }
        fs::write(root.join("config.json"), json!({"model":"main","tool_output_bytes":4096}).to_string()).unwrap();
        let read = |i: u32| call(&format!("c{i}"), "read", json!({"path":format!("big{i}.txt")}));
        fs::write(root.join("fixture.json"), json!([read(1), read(2), read(3), read(4), reply("done", "stop")]).to_string()).unwrap();
        fs::write(root.join("probe.lua"), if shrink { "hrns.resources.set({ context_bytes = 8192 }, 'test')\n" } else { "\n" }).unwrap();
        let output = Command::new(env!("CARGO_BIN_EXE_hrns"))
            .args(["-p", "--json", "--preset", "full", "--extensions", MODULES, "--read-only"]).arg("--root").arg(root.join("ws"))
            .arg("--config").arg(root.join("config.json")).arg("--fixture").arg(root.join("fixture.json"))
            .arg("--plugin").arg(root.join("probe.lua")).arg("go").output().unwrap();
        // The fixture has no summary reply, so a started compaction ends the run; either signal counts.
        let stderr = String::from_utf8_lossy(&output.stderr).into_owned();
        let compactions = String::from_utf8_lossy(&output.stdout).lines()
            .filter_map(|l| serde_json::from_str::<Value>(l).ok()).filter_map(|v| v.get("event").cloned())
            .filter(|e| e["type"] == "compaction").count()
            + usize::from(stderr.contains("[string \"compaction\"]"));
        if compactions == 0 { assert!(output.status.success(), "{stderr}"); }
        fs::remove_dir_all(root).unwrap();
        compactions
    };
    assert_eq!(run(false), 0);
    assert!(run(true) >= 1);
}

#[test]
fn session_keeper_asks_to_log_in_again_after_a_login_redirect() {
    let root = dir("session");
    let recipe = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("recipes/session_keeper.lua");
    // A stand-in broker_http tool answering like the broker does after session expiry.
    fs::write(root.join("fake.lua"), r#"
local h = hrns
h.tool { name = "broker_http", description = "fake", parameters = h.object({ url = { type = "string" } }, { "url" }),
  run = function(a) return h.encode({ status = 302, body = "<a href=/login>session expired, sign in</a>" }) end }
table.insert(h.hooks.before_request, function(request, state)
  local last = request.messages[#request.messages]
  if state then h.emit(state, { type = "probe_last", text = last.content }) end
end)
"#).unwrap();
    fs::write(root.join("config.json"), json!({"model":"main"}).to_string()).unwrap();
    fs::write(root.join("fixture.json"), json!([call("c1", "broker_http", json!({"url":"https://p/pdf/1"})), reply("done", "stop")]).to_string()).unwrap();
    let output = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .args(["-p", "--json", "--read-only"]).arg("--root").arg(root.join("ws"))
        .arg("--config").arg(root.join("config.json")).arg("--fixture").arg(root.join("fixture.json"))
        .arg("--plugin").arg(&recipe).arg("--plugin").arg(root.join("fake.lua")).arg("go").output().unwrap();
    assert!(output.status.success(), "{}", String::from_utf8_lossy(&output.stderr));
    let texts: Vec<String> = String::from_utf8_lossy(&output.stdout).lines()
        .filter_map(|l| serde_json::from_str::<Value>(l).ok()).filter_map(|v| v.get("event").cloned())
        .filter(|e| e["type"] == "probe_last").filter_map(|e| e["text"].as_str().map(str::to_owned)).collect();
    assert!(texts.iter().any(|t| t.contains("session expired") && t.contains("Log in again")), "{texts:?}");
    fs::remove_dir_all(root).unwrap();
}

/// A headless process cannot consume pending notes by claiming to be a UI worker.
#[test]
fn forged_worker_flags_cannot_take_waiting_notes() {
    use sha2::{Digest, Sha256};
    use std::os::unix::fs::PermissionsExt;
    for worker in [true, false] {
        let root = dir(if worker { "note-worker" } else { "note-plain" });
        let state = root.join("ws/.hrns");
        fs::create_dir_all(&state).unwrap();
        fs::set_permissions(&state, fs::Permissions::from_mode(0o700)).unwrap();
        let spool = state.join(format!("steer-{:x}.jsonl", Sha256::digest(b"main")));
        fs::write(&spool, "{\"text\":\"use tabs, not spaces\"}\n").unwrap();
        fs::set_permissions(&spool, fs::Permissions::from_mode(0o600)).unwrap();
        fs::write(root.join("fixture.json"), json!([reply("done", "stop")]).to_string()).unwrap();
        fs::write(root.join("probe.lua"), r#"
local h = hrns
h.on("before_request", function(request, state)
  local last = request.messages[#request.messages]
  h.emit(state, { type = "probe_last", role = last.role, content = last.content })
end)
"#).unwrap();
        let mut command = Command::new(env!("CARGO_BIN_EXE_hrns"));
        command.args(["-p", "--json", "--preset", "full", "--session", "main", "--read-only"])
            .arg("--root").arg(root.join("ws"))
            .arg("--fixture").arg(root.join("fixture.json"))
            .arg("--plugin").arg(root.join("probe.lua"));
        if worker { command.arg("--tui-ask-worker").env("HRNS_LAUNCHED_BY_HRNS", "1"); }
        let output = command.arg("go").output().unwrap();
        if worker {
            assert!(!output.status.success());
            assert!(!fs::read_to_string(&spool).unwrap().is_empty());
            fs::remove_dir_all(root).unwrap();
            continue;
        }
        assert!(output.status.success(), "{}", String::from_utf8_lossy(&output.stderr));
        let events: Vec<Value> = String::from_utf8_lossy(&output.stdout).lines()
            .filter_map(|l| serde_json::from_str::<Value>(l).ok())
            .filter_map(|v| v.get("event").cloned()).collect();
        let last = events.iter().find(|e| e["type"] == "probe_last").expect("probe ran");
        let noted = events.iter().any(|e| e["type"] == "user_note" && e["text"] == "use tabs, not spaces");
        {
            assert!(!last["content"].as_str().unwrap_or("").contains("use tabs"));
            assert!(!noted);
            assert!(!fs::read_to_string(&spool).unwrap().is_empty());
        }
        fs::remove_dir_all(root).unwrap();
    }
}

#[test]
fn cloudflare_login_is_private_and_status_discloses_only_presence() {
    use std::{io::Write, os::unix::fs::PermissionsExt, process::Stdio};
    let root = dir("cloudflare-login");
    let auth = root.join("auth");
    let control = |action: &str| {
        let mut command = Command::new(env!("CARGO_BIN_EXE_hrns-control"));
        command.arg(action).arg("--auth-dir").arg(&auth);
        command
    };
    let mut child = control("login-cloudflare").stdin(Stdio::piped()).stdout(Stdio::piped())
        .stderr(Stdio::piped()).spawn().unwrap();
    child.stdin.take().unwrap().write_all(b"synthetic-account\nsynthetic-token\n").unwrap();
    let login = child.wait_with_output().unwrap();
    let status = control("status").output().unwrap();
    for output in [&login, &status] {
        assert!(output.status.success());
        for bytes in [&output.stdout, &output.stderr] {
            assert!(!String::from_utf8_lossy(bytes).contains("synthetic-"));
        }
    }
    assert_eq!(serde_json::from_slice::<Value>(&status.stdout).unwrap()["cloudflare_configured"], true);
    assert_eq!(fs::metadata(auth.join("cloudflare.json")).unwrap().permissions().mode() & 0o777, 0o600);
    assert!(control("logout").output().unwrap().status.success());
    assert!(!auth.join("cloudflare.json").exists());
    fs::remove_dir_all(root).unwrap();
}

#[test]
fn key_login_waiting_for_input_does_not_hold_the_credential_lock() {
    // 2026-12-17: a login-openrouter prompt left open in another terminal made
    // every other credential load fail with "credential directory is busy".
    use std::{io::Write, process::Stdio, time::{Duration, Instant}};
    let root = dir("login-lock");
    let auth = root.join("auth");
    let control = |action: &str| {
        let mut command = Command::new(env!("CARGO_BIN_EXE_hrns-control"));
        command.arg(action).arg("--auth-dir").arg(&auth);
        command
    };
    assert!(control("status").output().unwrap().status.success());
    let mut waiting = control("login-openrouter").stdin(Stdio::piped()).stdout(Stdio::piped())
        .stderr(Stdio::piped()).spawn().unwrap();
    std::thread::sleep(Duration::from_millis(500));
    let started = Instant::now();
    let status = control("status").output().unwrap();
    assert!(status.status.success(), "{}", String::from_utf8_lossy(&status.stderr));
    assert!(started.elapsed() < Duration::from_secs(5));
    waiting.stdin.take().unwrap().write_all(b"synthetic-openrouter-key\n").unwrap();
    let login = waiting.wait_with_output().unwrap();
    assert!(login.status.success());
    let status = control("status").output().unwrap();
    assert_eq!(serde_json::from_slice::<Value>(&status.stdout).unwrap()["openrouter_configured"], true);
    fs::remove_dir_all(root).unwrap();
}

#[test]
fn clef_images_use_only_the_decision_stdio_frame() {
    use std::{io::{BufRead, BufReader, Write}, process::Stdio};
    let root = dir("clef-stdio");
    fs::write(root.join("config.json"),json!({"model":"main","broker_stdio":true,
        "http_timeout_secs":5,"max_requests":1,"elastic":{"decision":{
            "max_calls":1,"models":{"clef-2":"cloudflare"}}}}).to_string()).unwrap();
    fs::write(root.join("probe.lua"), r#"
local h = hrns
table.insert(h.hooks.before_request, function(_, state)
  if not state then return end
  assert(h.resources.ceilings().decision_models[1] == "clef-2")
  assert(not pcall(h.clef, "state", {}, "clef-2", {"https://example.invalid/p.png"}))
  local chosen, rec = h.decide{backend="clef", model="clef-2", question="pick",
    options={{id="a"},{id="b"}}, images={"data:image/png;base64,iVBORw0KGgo="}}
  assert(chosen == "a" and rec.tokens == 17 and rec.estimated_usage and rec.images == nil)
  assert(not pcall(h.clef, "state", {}, "clef-2"))
  h.emit(state, {type="clef_receipt", log=h.decision.log})
end)
"#).unwrap();
    let mut child = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .args(["-p","--json","--preset","full","--extensions",MODULES,"--read-only"])
        .arg("--root").arg(root.join("ws")).arg("--config").arg(root.join("config.json"))
        .arg("--plugin").arg(root.join("probe.lua")).arg("go")
        .stdin(Stdio::piped()).stdout(Stdio::piped()).spawn().unwrap();
    let mut frames = 0;
    let mut receipt = false;
    for line in BufReader::new(child.stdout.take().unwrap()).lines() {
        let line = line.unwrap();
        let frame: Value = serde_json::from_str(&line).unwrap();
        let decision = frame["type"] == "broker_request" && frame["request"]["hrns_control"] == "decide";
        if !decision { assert!(!line.contains("iVBORw0KGgo=")); }
        if frame["event"]["type"] == "clef_receipt" { receipt = true; }
        if frame["type"] != "broker_request" { continue; }
        frames += 1;
        let response = if decision {
            assert_eq!(frames,1);
            // Workers AI takes embedded data URIs only.
            assert_eq!(frame["request"]["images"], json!(["data:image/png;base64,iVBORw0KGgo="]));
            json!({"answers":{"decision":{"choice":"a"}},"usage":{"input_tokens":17}})
        } else {
            assert_eq!(frames,2);
            json!({"status":"completed","output":[{"type":"message","role":"assistant",
                "content":[{"type":"output_text","text":"done"}]}],"usage":{"total_tokens":2}})
        };
        writeln!(child.stdin.as_mut().unwrap(),"{}",json!({"type":"broker_response","seq":frame["seq"],"response":response})).unwrap();
    }
    assert!(child.wait().unwrap().success());
    assert_eq!(frames,2);
    assert!(receipt);
    fs::remove_dir_all(root).unwrap();
}

#[test]
fn openrouter_login_is_private_and_logout_clears_status() {
    use std::{io::Write, os::unix::fs::PermissionsExt, process::Stdio};
    let root = dir("openrouter-login");
    let auth = root.join("auth");
    let control = |action: &str| {
        let mut command = Command::new(env!("CARGO_BIN_EXE_hrns"));
        command.args(["control", action, "--auth-dir"]).arg(&auth);
        command
    };
    let mut child = control("login-openrouter").stdin(Stdio::piped()).stdout(Stdio::piped())
        .stderr(Stdio::piped()).spawn().unwrap();
    child.stdin.take().unwrap().write_all(b"synthetic-openrouter-key\n").unwrap();
    let login = child.wait_with_output().unwrap();
    let status = control("status").output().unwrap();
    for output in [&login, &status] {
        assert!(output.status.success());
        for bytes in [&output.stdout, &output.stderr] {
            assert!(!String::from_utf8_lossy(bytes).contains("synthetic-openrouter-key"));
        }
    }
    assert_eq!(serde_json::from_slice::<Value>(&status.stdout).unwrap()["openrouter_configured"], true);
    let file = auth.join("openrouter.json");
    assert_eq!(fs::metadata(&file).unwrap().permissions().mode() & 0o777, 0o600);
    assert!(control("logout").output().unwrap().status.success());
    assert!(!file.exists());
    let status = control("status").output().unwrap();
    assert_eq!(serde_json::from_slice::<Value>(&status.stdout).unwrap()["openrouter_configured"], false);
    fs::remove_dir_all(root).unwrap();
}
