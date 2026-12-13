//! Minimum edits candidates; a frozen Rust-side validator measures real workers.
use serde_json::{Value, json};
use std::{
    fs,
    io::{BufRead, BufReader, Write},
    path::PathBuf,
    process::{Command, Stdio},
    sync::atomic::{AtomicU64, Ordering},
};

struct Tree(PathBuf);
impl Tree {
    fn new() -> Self {
        static ID: AtomicU64 = AtomicU64::new(0);
        let path = std::env::temp_dir().join(format!(
            "hrns-candidate-{}-{}",
            std::process::id(),
            ID.fetch_add(1, Ordering::Relaxed)
        ));
        fs::create_dir(&path).unwrap();
        fs::create_dir(path.join("workspace")).unwrap();
        Self(path)
    }
    fn put(&self, path: &str, value: impl AsRef<[u8]>) -> PathBuf {
        let path = self.0.join(path);
        fs::write(&path, value).unwrap();
        path
    }
}
impl Drop for Tree {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn call(name: &str, args: Value) -> Value {
    json!({"role":"assistant","tool_calls":[{"id":name,"type":"function",
        "function":{"name":name,"arguments":args.to_string()}}]})
}
fn finish(status: &str, paths: Value) -> Value {
    call(
        "finish",
        json!({"status":status,"reason_code":"observed","summary":"Candidate validation observed; activation remains pending.",
        "handoff":"Use only the independently retained source when implementing activation.","changed_paths":paths}),
    )
}

const GOOD: &str = r#"hrns.tool {
  name='normalize_write', description='Write normalized UTF-8 text.',
  parameters=hrns.object({path={type='string'},text={type='string'}},{'path','text'}),
  run=function(a) host.write(a.path,string.lower(a.text)); return {written=a.path} end
}
"#;

#[path = "support/candidate_behavior.rs"]
mod candidate_behavior;
use candidate_behavior::behavioral_receipt;

#[test]
fn minimum_edits_standard_api_candidate_and_preserves_only_independently_validated_bytes() {
    let tree = Tree::new();
    let bad = GOOD.replace("string.lower", "string.upper");
    let validator = tree.put(
        "validator.json",
        json!(["/hrns-validator/frozen-standard-check"]).to_string(),
    );
    let config = tree.put(
        "config.json",
        json!({"executor_stdio":true,"max_requests":6,"max_subagents":0,"command_timeout_secs":10})
            .to_string(),
    );
    let plugin=tree.put("controller.lua",r#"
local accepted_id
hrns.on('tool_end',function(e) assert(not e.is_error,hrns.encode(e)) end)
hrns.tool{name='validate',description='Validate exact candidate bytes.',parameters=hrns.object({accepted={type='boolean'}},{'accepted'}),run=function(a)
  local r=hrns.check_candidate('candidate.lua')
  assert(r.accepted==a.accepted,hrns.encode(r))
  if r.accepted then
    accepted_id=r.candidate.id
    assert(r.activation=='not_activated','validation silently activated code')
  end
  return r
end}
hrns.tool{name='inspect_approval',description='Inspect immutable validated bytes.',parameters=hrns.object({}),run=function()
  local status=hrns.candidate_status()
  assert(status.attempts_remaining==6 and #status.validated_candidates==1,hrns.encode(status))
  local source=hrns.candidate_source(accepted_id)
  assert(source:find('string.lower',1,true),'approved source was replaced')
  assert(host.read('candidate.lua'):find('string.upper',1,true),'mutable candidate did not change')
  assert(not pcall(hrns.candidate_source,'forged'),'forged approval handle accepted')
  assert(host.budget_status().commands_remaining==126,'validator bypassed shared command allowance')
  return status
end}
"#);
    let fixture = tree.put(
        "fixture.json",
        json!([
            call("write", json!({"path":"candidate.lua","content":GOOD})),
            call("validate", json!({"accepted":true})),
            call("write", json!({"path":"candidate.lua","content":bad})),
            call("validate", json!({"accepted":false})),
            call("inspect_approval", json!({})),
            finish("partial", json!(["candidate.lua"]))
        ])
        .to_string(),
    );
    let task=tree.put("task.json",json!({"version":1,"id":"dogfood","invocation_id":"one",
        "objective":"Improve a Standard API extension from Minimum; independently validate it.","capabilities":{"write":true,"exec":true}}).to_string());
    let mut child = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .arg("--root")
        .arg(tree.0.join("workspace"))
        .arg("--preset")
        .arg("minimum")
        .arg("--task")
        .arg(task)
        .arg("--config")
        .arg(config)
        .arg("--plugin")
        .arg(plugin)
        .arg("--fixture")
        .arg(fixture)
        .arg("--candidate-validator")
        .arg(validator)
        .args(["--allow-exec", "-p"])
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .env_clear()
        .spawn()
        .unwrap();
    let mut input = child.stdin.take().unwrap();
    let mut output = BufReader::new(child.stdout.take().unwrap());
    let mut calls = 0;
    let result = loop {
        let mut line = String::new();
        assert_ne!(output.read_line(&mut line).unwrap(), 0);
        let frame: Value = serde_json::from_str(&line).unwrap();
        if frame["type"] == "task_result" {
            break frame;
        }
        assert_eq!(frame["type"], "executor_request", "{frame}");
        let argv = frame["request"]["argv"].as_array().unwrap();
        assert_eq!(argv.len(), 2);
        assert_eq!(argv[0], "/hrns-validator/frozen-standard-check");
        let request: Value = serde_json::from_str(argv[1].as_str().unwrap()).unwrap();
        assert_eq!(request["source"], if calls == 0 { GOOD } else { &bad });
        let report = behavioral_receipt(&request);
        assert_eq!(report["accepted"], calls == 0);
        writeln!(input,"{}",json!({"type":"executor_response","seq":frame["seq"],"response":{"stdout":report.to_string(),
            "stderr":"","exit_code":0,"timed_out":false,"truncated":false,"cleanup_confirmed":true}})).unwrap();
        calls += 1;
    };
    assert!(child.wait().unwrap().success(), "{result}");
    assert_eq!(calls, 2);
    assert_eq!(result["status"], "partial");
    assert_eq!(result["usage"]["requests"], 6);
    assert_eq!(
        result["effects"]
            .as_array()
            .unwrap()
            .iter()
            .filter(|e| e["kind"] == "exec" && e["outcome"] == "returned")
            .count(),
        2
    );
    assert!(!tree.0.join("workspace/.hrns").exists());
    assert_eq!(
        fs::read_to_string(tree.0.join("workspace/candidate.lua")).unwrap(),
        bad
    );
}

#[test]
fn forged_incomplete_and_failed_receipts_never_replace_approval_or_reset_attempts() {
    let tree = Tree::new();
    tree.put("workspace/candidate.lua", GOOD);
    let validator = tree.put(
        "validator.json",
        json!(["/hrns-validator/frozen-check"]).to_string(),
    );
    let config = tree.put(
        "config.json",
        json!({"executor_stdio":true,"max_requests":2,"max_subagents":0}).to_string(),
    );
    let task = tree.put(
        "task.json",
        json!({"version":1,"id":"receipt-controls","invocation_id":"one",
        "objective":"Check validator failure handling.","capabilities":{"write":true,"exec":true}})
        .to_string(),
    );
    let plugin=tree.put("controller.lua",r#"
hrns.on('tool_end',function(e) assert(not e.is_error,hrns.encode(e)) end)
hrns.tool{name='receipt_matrix',description='Probe fail-closed receipts.',parameters=hrns.object({}),run=function()
  assert(not pcall(hrns.check_candidate,string.rep('./',2100)..'candidate.lua'),'unbounded retained path accepted')
  local approved
  for i=1,8 do
    local ok,r=pcall(hrns.check_candidate,'candidate.lua')
    if i==1 then assert(ok and r.accepted,hrns.encode(r));approved=r.candidate.id
    else assert(not ok or r.accepted==false,'invalid receipt accepted') end
  end
  hrns.config.candidate_attempts=1000
  assert(not pcall(hrns.check_candidate,'candidate.lua'),'validation attempts reset')
  local s=hrns.candidate_status()
  assert(s.attempts_remaining==0 and #s.validated_candidates==1,hrns.encode(s))
  assert(hrns.candidate_source(approved)==host.read('candidate.lua'),'approved bytes lost')
  return s
end}
"#);
    let fixture = tree.put(
        "fixture.json",
        json!([
            call("receipt_matrix", json!({})),
            finish("blocked", json!([]))
        ])
        .to_string(),
    );
    let mut child = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .arg("--root")
        .arg(tree.0.join("workspace"))
        .args(["--preset", "minimum"])
        .arg("--task")
        .arg(task)
        .arg("--config")
        .arg(config)
        .arg("--plugin")
        .arg(plugin)
        .arg("--fixture")
        .arg(fixture)
        .arg("--candidate-validator")
        .arg(validator)
        .args(["--allow-exec", "-p"])
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .env_clear()
        .spawn()
        .unwrap();
    let mut input = child.stdin.take().unwrap();
    let mut output = BufReader::new(child.stdout.take().unwrap());
    let mut count = 0;
    let result = loop {
        let mut line = String::new();
        assert_ne!(output.read_line(&mut line).unwrap(), 0);
        let frame: Value = serde_json::from_str(&line).unwrap();
        if frame["type"] == "task_result" {
            break frame;
        }
        assert_eq!(frame["type"], "executor_request");
        let request: Value =
            serde_json::from_str(frame["request"]["argv"][1].as_str().unwrap()).unwrap();
        let mut report = json!({"version":1,"id":request["id"],"source":request["source"],"accepted":true,
            "checks":[{"name":"frozen_control","passed":true}]});
        match count {
            1 => report["source"] = json!("different source"),
            2 => report["id"] = json!("different id"),
            3 => report["checks"][0]["passed"] = json!(false),
            4 => report["checks"] = json!([]),
            _ => (),
        }
        writeln!(input,"{}",json!({"type":"executor_response","seq":frame["seq"],"response":{"stdout":report.to_string(),"stderr":"",
            "exit_code":if count==5 {1}else{0},"timed_out":false,"truncated":count==6,"cleanup_confirmed":count!=7}})).unwrap();
        count += 1;
    };
    assert!(child.wait().unwrap().success(), "{result}");
    assert_eq!(count, 8);
    assert_eq!(result["status"], "blocked");
    let effects = result["effects"].as_array().unwrap();
    assert_eq!(effects.len(), 8);
    assert_eq!(effects[7]["outcome"], "unknown");
    assert_eq!(
        effects
            .iter()
            .filter(|e| e["outcome"] == "returned")
            .count(),
        7
    );
}

#[test]
fn validator_startup_rejects_mutable_configuration_interpreters_and_insufficient_authority() {
    let tree = Tree::new();
    let config = tree.put("config.json", json!({"executor_stdio":true}).to_string());
    let task = tree.put(
        "task.json",
        json!({"version":1,"id":"startup","invocation_id":"one",
        "objective":"Inspect startup guards.","capabilities":{"write":true,"exec":true}})
        .to_string(),
    );
    let fixture = tree.put(
        "fixture.json",
        json!([finish("partial", json!([]))]).to_string(),
    );
    for (file, argv, read_only, expected) in [
        (
            "workspace/validator.json",
            json!(["/hrns-validator/check"]),
            false,
            "outside the workspace",
        ),
        (
            "validator.json",
            json!(["/usr/bin/node", "/workspace/check.js"]),
            false,
            "one executable",
        ),
        (
            "validator.json",
            json!(["/hrns-validator/../workspace/check"]),
            false,
            "one executable",
        ),
        (
            "validator.json",
            json!(["/hrns-validator/check"]),
            true,
            "write/exec authority",
        ),
    ] {
        let validator = tree.put(file, argv.to_string());
        let mut command = Command::new(env!("CARGO_BIN_EXE_hrns"));
        command
            .arg("--root")
            .arg(tree.0.join("workspace"))
            .args(["--preset", "minimum"])
            .arg("--task")
            .arg(&task)
            .arg("--config")
            .arg(&config)
            .arg("--fixture")
            .arg(&fixture)
            .arg("--candidate-validator")
            .arg(validator)
            .args(["--allow-exec", "-p"])
            .env_clear();
        if read_only {
            command.arg("--read-only");
        }
        let output = command.output().unwrap();
        assert!(!output.status.success());
        assert!(
            String::from_utf8_lossy(&output.stderr).contains(expected),
            "{}",
            String::from_utf8_lossy(&output.stderr)
        );
        assert!(output.stdout.is_empty());
    }
    assert!(!tree.0.join("workspace/.hrns").exists());
}
