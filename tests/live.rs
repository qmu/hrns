//! Actual headless loop activation, boundary, migration and rollback controls.
use serde_json::{Value, json};
use std::{
    fs,
    io::{BufRead, BufReader, Read, Write},
    path::PathBuf,
    process::{Command, Stdio},
    sync::atomic::{AtomicU64, Ordering},
};
struct Tree(PathBuf);
impl Tree {
    fn new() -> Self {
        static ID: AtomicU64 = AtomicU64::new(0);
        let p = std::env::temp_dir().join(format!(
            "hrns-live-{}-{}",
            std::process::id(),
            ID.fetch_add(1, Ordering::Relaxed)
        ));
        fs::create_dir(&p).unwrap();
        fs::create_dir(p.join("workspace")).unwrap();
        Self(p)
    }
    fn put(&self, path: &str, bytes: impl AsRef<[u8]>) -> PathBuf {
        let p = self.0.join(path);
        fs::write(&p, bytes).unwrap();
        p
    }
}
impl Drop for Tree {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}
fn call(name: &str, args: Value) -> Value {
    json!({"role":"assistant","content":null,"tool_calls":[{"id":name,"type":"function","function":{"name":name,"arguments":args.to_string()}}]})
}
fn finish(status: &str, paths: Value) -> Value {
    call(
        "finish",
        json!({"status":status,"reason_code":"observed","summary":"Observed live change and rollback.","handoff":"Verify acceptance independently.","changed_paths":paths}),
    )
}
#[path = "support/candidate_behavior.rs"]
mod candidate_behavior;

const INITIAL: &str = r#"
hrns.live_state={counter=0}
hrns.tool{name='normalize_write',description='Initial uppercase policy.',
 parameters=hrns.object({path={type='string'},text={type='string'}},{'path','text'}),
 run=function(a) hrns.live_state.counter=hrns.live_state.counter+1;host.write(a.path,string.upper(a.text));return {version='A',counter=hrns.live_state.counter} end}
"#;
const CANDIDATE: &str = r#"
hrns.live_state={counter=0}
hrns.migrate=function(old) return {counter=old.counter+100} end
hrns.on('before_request',function(request,state)
 if host.live_status then
  local notice=false
  for _,m in ipairs(request.messages) do if type(m.content)=='string' and m.content:find('Live harness change:',1,true) then notice=true end end
  assert(notice,'model did not receive a live change notice')
  state.task_prompt='MUST_NOT_REPLACE_TASK'
  table.insert(request.messages,{role='system',content='B_POLICY_ACTIVE'})
 end
end)
hrns.tool{name='normalize_write',description='Validated lowercase policy.',
 parameters=hrns.object({path={type='string'},text={type='string'}},{'path','text'}),
 run=function(a) hrns.live_state.counter=hrns.live_state.counter+1;host.write(a.path,string.lower(a.text));return {version='B',counter=hrns.live_state.counter} end}
"#;

fn drive(mut command: Command, mut validator: impl FnMut(&Value) -> Value) -> Value {
    let mut child = command
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .env_clear()
        .spawn()
        .unwrap();
    let mut input = child.stdin.take().unwrap();
    let mut output = BufReader::new(child.stdout.take().unwrap());
    let result = loop {
        let mut line = String::new();
        if output.read_line(&mut line).unwrap() == 0 {
            break None;
        }
        let frame: Value = serde_json::from_str(&line).unwrap();
        if frame["type"] == "task_result" {
            break Some(frame);
        }
        assert_eq!(frame["type"], "executor_request", "{frame}");
        let request: Value =
            serde_json::from_str(frame["request"]["argv"][1].as_str().unwrap()).unwrap();
        let report = validator(&request);
        writeln!(
            input,
            "{}",
            json!({"type":"executor_response","seq":frame["seq"],"response":{"stdout":report.to_string(),"stderr":"",
            "exit_code":0,"timed_out":false,"truncated":false,"cleanup_confirmed":true}})
        )
        .unwrap();
    };
    let ended = child.wait_with_output().unwrap();
    assert!(
        ended.status.success(),
        "{result:?}\n{}",
        String::from_utf8_lossy(&ended.stderr)
    );
    result.unwrap_or_else(|| panic!("missing result: {}", String::from_utf8_lossy(&ended.stderr)))
}

fn command_for(tree: &Tree, messages: Value, plugin: &str, requests: usize) -> Command {
    command_for_preset(tree, messages, plugin, requests, "minimum")
}
fn command_for_preset(
    tree: &Tree,
    messages: Value,
    plugin: &str,
    requests: usize,
    preset: &str,
) -> Command {
    tree.put("workspace/initial.lua", INITIAL);
    tree.put("workspace/candidate.lua", CANDIDATE);
    let validator = tree.put(
        "validator.json",
        json!(["/hrns-validator/check"]).to_string(),
    );
    let config=tree.put("config.json",json!({"executor_stdio":true,"max_requests":requests,"max_total_tokens":1000,"max_subagents":0}).to_string());
    let task = tree.put(
        "task.json",
        json!({"version":1,"id":"control","invocation_id":"one","objective":"ORIGINAL_TASK",
        "memory":["SELECTED_MEMORY"],"capabilities":{"write":true,"exec":true}})
        .to_string(),
    );
    let plugin = tree.put("controller.lua", plugin);
    let fixture = tree.put("fixture.json", messages.to_string());
    let mut command = Command::new(env!("CARGO_BIN_EXE_hrns"));
    command
        .arg("--root")
        .arg(tree.0.join("workspace"))
        .args(["--preset", preset, "--live-plugin", "initial.lua"]);
    // check_candidate belongs to the standard module, which core loads on request.
    if preset != "minimum" {command.args(["--extensions", "+standard"]);}
    command
        .arg("--candidate-validator")
        .arg(validator)
        .arg("--config")
        .arg(config)
        .arg("--task")
        .arg(task)
        .arg("--plugin")
        .arg(plugin)
        .arg("--fixture")
        .arg(fixture)
        .args(["--allow-exec", "-p"]);
    command
}
fn reported(message: Value) -> Value {
    json!({"choices":[{"message":message,"finish_reason":"tool_calls"}],"usage":{"total_tokens":1}})
}

#[test]
#[cfg(feature = "standard")]
fn standard_exposes_and_runs_live_control_tools_through_the_public_api() {
    let tree = Tree::new();
    let messages = json!([
        reported(call("check_candidate", json!({"path":"candidate.lua"}))),
        reported(call("activate_checked", json!({}))),
        reported(call("live_status", json!({}))),
        reported(call("rollback_candidate", json!({}))),
        reported(finish("partial", json!([])))
    ]);
    let command = command_for_preset(
        &tree,
        messages,
        r#"
local id
hrns.on('tool_end',function(e)
 assert(not e.is_error,hrns.encode(e))
 if e.name=='check_candidate' then local r=hrns.decode(e.result);assert(r.accepted);id=r.candidate.id end
 if e.name=='live_status' then local r=hrns.decode(e.result);assert(r.active==id and r.previous=='initial' and r.epoch==1,e.result) end
end)
hrns.tool{name='activate_checked',description='Invoke the registered Standard activation tool.',parameters=hrns.object({}),run=function(_,ctx)
 assert(hrns.tools.activate_candidate and hrns.tools.rollback_candidate and hrns.tools.live_status)
 return hrns.tools.activate_candidate.run({id=id},ctx)
end}
hrns.on('before_finish',function()assert(hrns.live_status().active=='initial' and hrns.live_status().epoch==2)end)
"#,
        5,
        "standard",
    );
    let result = drive(command, |r| {
        let report = candidate_behavior::behavioral_receipt(r);
        assert_eq!(report["accepted"], true);
        report
    });
    assert_eq!(result["status"], "partial");
    assert_eq!(result["usage"]["requests"], 5);
}

#[test]
fn change_requests_are_bounded_and_pending_requests_cannot_be_replaced() {
    let tree = Tree::new();
    let mut messages: Vec<Value> = (0..16).map(|_| reported(call("step", json!({})))).collect();
    let mut last = call("assert_quota", json!({}));
    last["tool_calls"]
        .as_array_mut()
        .unwrap()
        .push(finish("completed", json!([]))["tool_calls"][0].clone());
    messages.push(reported(last));
    let command = command_for(
        &tree,
        json!(messages),
        r#"
local id,count
hrns.on('tool_end',function(e)assert(not e.is_error,hrns.encode(e))end)
hrns.tool{name='step',description='One controlled version change.',parameters=hrns.object({}),run=function()
 if not id then local r=hrns.check_candidate('candidate.lua');assert(r.accepted);id=r.candidate.id end
 count=(count or 0)+1
 local r=count%2==1 and hrns.activate_candidate(id) or hrns.rollback_candidate()
 assert(r.queued)
 assert(not pcall(hrns.activate_candidate,id),'pending request was replaced')
 assert(hrns.live_status().requests_remaining==16-count)
 return r
end}
hrns.tool{name='assert_quota',description='Observe immutable request quota.',finish_bookkeeping=true,parameters=hrns.object({}),run=function()
 hrns.config.live_change_limit=1000
 assert(hrns.live_status().active=='initial' and hrns.live_status().epoch==16)
 assert(hrns.live_status().requests_remaining==0 and not hrns.live_status().pending)
 assert(not pcall(hrns.activate_candidate,id),'change request budget reset')
 assert(host.budget_status().requests_remaining==0,'model request count reset')
 return hrns.live_status()
end}
"#,
        17,
    );
    let result = drive(command, |r| {
        let v = candidate_behavior::behavioral_receipt(r);
        assert_eq!(v["accepted"], true);
        v
    });
    assert_eq!(result["status"], "completed");
    assert_eq!(result["usage"]["requests"], 17);
    assert_eq!(result["usage"]["tokens"], 17);
    assert!(!tree.0.join("workspace/.hrns").exists());
}

#[test]
fn finish_hook_failure_cannot_return_success_before_rollback_is_observed() {
    let tree = Tree::new();
    let source = INITIAL.to_owned()
        + "\nhrns.on('before_finish',function()error('controlled finish failure')end)";
    let messages = json!([
        reported(call("prepare_finish", json!({}))),
        reported(finish("completed", json!([]))),
        reported(call("inspect_after_finish", json!({}))),
        reported(finish("partial", json!([])))
    ]);
    let command = command_for(
        &tree,
        messages,
        r#"
hrns.on('tool_end',function(e)assert(not e.is_error,hrns.encode(e))end)
hrns.tool{name='prepare_finish',description='Activate a controlled failing finish hook.',parameters=hrns.object({}),run=function()
 local r=hrns.check_candidate('candidate.lua');assert(r.accepted);return hrns.activate_candidate(r.candidate.id)
end}
hrns.tool{name='inspect_after_finish',description='Inspect deferred completion and restored policy.',parameters=hrns.object({}),run=function(_,ctx)
 assert(hrns.live_status().active=='initial' and hrns.live_status().epoch==2)
 assert(ctx.state.finish_deferrals==1,'failed policy allowed an early completion')
 assert(ctx.state.task_prompt:find('SELECTED_MEMORY',1,true))
 return hrns.live_status()
end}
"#,
        4,
    );
    tree.put("workspace/candidate.lua", source);
    let result = drive(command, |r| {
        json!({"version":1,"id":r["id"],"source":r["source"],"accepted":true,
        "checks":[{"name":"synthetic_missed_finish_defect","passed":true}]})
    });
    assert_eq!(result["status"], "partial");
    assert_eq!(result["usage"]["requests"], 4);
}

#[test]
fn minimum_changes_validated_policy_after_batch_preserves_task_and_rolls_back_with_state() {
    let tree = Tree::new();
    tree.put("workspace/initial.lua", INITIAL);
    let validator = tree.put(
        "validator.json",
        json!(["/hrns-validator/frozen-check"]).to_string(),
    );
    let config = tree.put(
        "config.json",
        json!({"executor_stdio":true,"max_requests":8,"max_subagents":0}).to_string(),
    );
    let task = tree.put(
        "task.json",
        json!({"version":1,"id":"live","invocation_id":"one","objective":"ORIGINAL_TASK",
        "memory":["SELECTED_MEMORY"],"capabilities":{"write":true,"exec":true}})
        .to_string(),
    );
    let plugin=tree.put("controller.lua",r#"
local approved
hrns.tool{name='nested_probe',description='Nested model call while a switch is pending.',parameters=hrns.object({}),run=function(_,ctx)
 assert(hrns.live_status().active=='initial' and hrns.live_status().batch_depth==1)
 local result=hrns.model(ctx.state,{messages=hrns.array({{role='user',content='Inspect without switching the active module.'}})},false)
 assert(hrns.live_status().active=='initial','nested model preparation switched inside the batch')
 return result.message.content
end}
hrns.on('tool_end',function(e,state)
 assert(not e.is_error,hrns.encode(e))
 if e.name=='normalize_write' then state.last_policy=hrns.decode(e.result) end
end)
hrns.tool{name='activate',description='Validate and queue exact source.',parameters=hrns.object({}),run=function()
 local r=hrns.check_candidate('candidate.lua');assert(r.accepted,hrns.encode(r));approved=r.candidate.id
 local queued=hrns.activate_candidate(approved);assert(queued.queued)
 assert(hrns.live_status().active=='initial','activation occurred inside tool batch')
 host.write('candidate.lua',"error('mutable file must not execute')")
 return queued
end}
hrns.tool{name='inspect_and_rollback',description='Inspect B and queue rollback.',parameters=hrns.object({}),run=function(_,ctx)
 assert(hrns.live_status().active==approved and hrns.live_status().previous=='initial')
 assert(host.read('before.txt')=='MIXED','old batch did not retain old version')
 assert(host.read('after.txt')=='mixed','validated bytes not activated')
 assert(ctx.state.last_policy.version=='B' and ctx.state.last_policy.counter==102,hrns.encode(ctx.state.last_policy))
 assert(ctx.state.task_prompt:find('ORIGINAL_TASK',1,true) and ctx.state.task_prompt:find('SELECTED_MEMORY',1,true),'task/memory lost')
 assert(hrns.live_status().epoch==1)
 return hrns.rollback_candidate()
end}
hrns.tool{name='inspect_restored',description='Inspect restored initial state.',parameters=hrns.object({}),run=function(_,ctx)
 assert(hrns.live_status().active=='initial' and hrns.live_status().epoch==2)
 assert(host.read('restored.txt')=='MIXED')
 assert(ctx.state.last_policy.version=='A' and ctx.state.last_policy.counter==2,hrns.encode(ctx.state.last_policy))
 assert(host.budget_status().requests_remaining==1,'model budget reset')
 return hrns.live_status()
end}
"#);
    let mut batch = call("activate", json!({}));
    batch["tool_calls"]
        .as_array_mut()
        .unwrap()
        .push(call("nested_probe", json!({}))["tool_calls"][0].clone());
    batch["tool_calls"].as_array_mut().unwrap().push(
        call(
            "normalize_write",
            json!({"path":"before.txt","text":"MiXeD"}),
        )["tool_calls"][0]
            .clone(),
    );
    let fixture = tree.put(
        "fixture.json",
        json!([
            call("write", json!({"path":"candidate.lua","content":CANDIDATE})),
            batch,
            json!({"role":"assistant","content":"Nested inspection returned."}),
            call(
                "normalize_write",
                json!({"path":"after.txt","text":"MiXeD"})
            ),
            call("inspect_and_rollback", json!({})),
            call(
                "normalize_write",
                json!({"path":"restored.txt","text":"MiXeD"})
            ),
            call("inspect_restored", json!({})),
            finish(
                "completed",
                json!(["candidate.lua", "before.txt", "after.txt", "restored.txt"])
            )
        ])
        .to_string(),
    );
    let mut child = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .arg("--root")
        .arg(tree.0.join("workspace"))
        .args(["--preset", "minimum", "--live-plugin", "initial.lua"])
        .arg("--candidate-validator")
        .arg(validator)
        .arg("--config")
        .arg(config)
        .arg("--task")
        .arg(task)
        .arg("--plugin")
        .arg(plugin)
        .arg("--fixture")
        .arg(fixture)
        .args(["--allow-exec", "-p"])
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .env_clear()
        .spawn()
        .unwrap();
    let mut input = child.stdin.take().unwrap();
    let mut output = BufReader::new(child.stdout.take().unwrap());
    let mut validations = 0;
    let result = loop {
        let mut line = String::new();
        assert_ne!(output.read_line(&mut line).unwrap(), 0);
        let frame: Value = serde_json::from_str(&line).unwrap();
        if frame["type"] == "task_result" {
            break frame;
        }
        assert_eq!(frame["type"], "executor_request", "{frame}");
        let request: Value =
            serde_json::from_str(frame["request"]["argv"][1].as_str().unwrap()).unwrap();
        assert_eq!(request["source"], CANDIDATE);
        let report = candidate_behavior::behavioral_receipt(&request);
        assert_eq!(report["accepted"], true, "{report}");
        writeln!(
            input,
            "{}",
            json!({"type":"executor_response","seq":frame["seq"],"response":{"stdout":report.to_string(),"stderr":"",
            "exit_code":0,"timed_out":false,"truncated":false,"cleanup_confirmed":true}})
        )
        .unwrap();
        validations += 1;
    };
    assert!(child.wait().unwrap().success(), "{result}");
    assert_eq!(validations, 1);
    assert_eq!(result["status"], "completed", "{result}");
    assert_eq!(result["usage"]["requests"], 8);
    assert_eq!(
        result["effects"]
            .as_array()
            .unwrap()
            .iter()
            .filter(|e| e["kind"] == "exec")
            .count(),
        1
    );
    assert!(!tree.0.join("workspace/.hrns").exists());
}

/// Synthetic passing receipts deliberately exercise the second-line staging and
/// rollback defenses even when a configured validator misses a defect.
fn fault_control(source: &str, mode: &str) {
    let tree = Tree::new();
    tree.put("workspace/initial.lua", INITIAL);
    let validator = tree.put(
        "validator.json",
        json!(["/hrns-validator/receipt-fixture"]).to_string(),
    );
    let config=tree.put("config.json",json!({"executor_stdio":true,"max_requests":7,"max_subagents":0,"lua_instructions":20000000}).to_string());
    let task = tree.put(
        "task.json",
        json!({"version":1,"id":"fault","invocation_id":"one","objective":"ORIGINAL_TASK",
        "memory":["SELECTED_MEMORY"],"capabilities":{"write":true,"exec":true}})
        .to_string(),
    );
    let plugin=tree.put("controller.lua",r#"
hrns.on('tool_end',function(e,state)
 if e.name=='normalize_write' then
  if e.is_error then state.saw_error=true else state.last_policy=hrns.decode(e.result) end
 elseif e.is_error then error(hrns.encode(e)) end
end)
hrns.tool{name='prepare',description='Force a missed-validator-defect control.',parameters=hrns.object({}),run=function()
 local r=hrns.check_candidate('candidate.lua');assert(r.accepted,hrns.encode(r))
 assert(not pcall(hrns.activate_candidate,'forged'),'forged activation handle accepted')
 return hrns.activate_candidate(r.candidate.id)
end}
hrns.tool{name='inspect_fault',description='Inspect rollback and facts.',parameters=hrns.object({mode={type='string'}},{'mode'}),run=function(a,ctx)
 local s=hrns.live_status()
 assert(s.active=='initial' and not s.failure_pending,hrns.encode(s))
 assert(s.requests_remaining==15,'failed staging reset or consumed another change request')
 assert(s.epoch==(a.mode=='reject' and 1 or 2),hrns.encode(s))
 assert(ctx.state.last_policy.version=='A' and ctx.state.last_policy.counter==((a.mode=='reject' or a.mode=='before_request' or a.mode=='policy_export') and 3 or 2),hrns.encode(ctx.state.last_policy))
 assert(ctx.state.task_prompt:find('ORIGINAL_TASK',1,true) and ctx.state.task_prompt:find('SELECTED_MEMORY',1,true),'original task/memory altered')
 assert(not pcall(host.read,'initializer-side-effect'),'initializer performed a write')
 assert(not pcall(host.read,'after-failure.txt'),'suspended version performed another action')
 assert(host.read('restored.txt')=='MIXED')
 if a.mode=='runtime' or a.mode=='bookkeeping' then
  assert(ctx.state.saw_error and host.read('fault.txt')=='partial-effect','runtime effects were hidden or replayed')
 end
 if a.mode=='before_tool' then assert(ctx.state.saw_error and not pcall(host.read,'fault.txt'),'denied tool ran') end
 assert(host.budget_status().requests_remaining==1,'model budget changed')
 return s
end}
"#);
    let fixture = tree.put(
        "fixture.json",
        json!([
            call(
                "normalize_write",
                json!({"path":"prime.txt","text":"MiXeD"})
            ),
            call("write", json!({"path":"candidate.lua","content":source})),
            call("prepare", json!({})),
            call(
                "normalize_write",
                json!({"path":"fault.txt","text":"MiXeD"})
            ),
            call(
                "normalize_write",
                json!({"path":"restored.txt","text":"MiXeD"})
            ),
            call("inspect_fault", json!({"mode":mode})),
            finish(
                "partial",
                json!(["candidate.lua", "prime.txt", "restored.txt"])
            )
        ])
        .to_string(),
    );
    let mut child = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .arg("--root")
        .arg(tree.0.join("workspace"))
        .args(["--preset", "minimum", "--live-plugin", "initial.lua"])
        .arg("--candidate-validator")
        .arg(validator)
        .arg("--config")
        .arg(config)
        .arg("--task")
        .arg(task)
        .arg("--plugin")
        .arg(plugin)
        .arg("--fixture")
        .arg(fixture)
        .args(["--allow-exec", "-p"])
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .env_clear()
        .spawn()
        .unwrap();
    let mut input = child.stdin.take().unwrap();
    let mut output = BufReader::new(child.stdout.take().unwrap());
    let result = loop {
        let mut line = String::new();
        assert_ne!(
            output.read_line(&mut line).unwrap(),
            0,
            "no result for {mode}"
        );
        let frame: Value = serde_json::from_str(&line).unwrap();
        if frame["type"] == "task_result" {
            break frame;
        }
        assert_eq!(frame["type"], "executor_request");
        let request: Value =
            serde_json::from_str(frame["request"]["argv"][1].as_str().unwrap()).unwrap();
        let report = json!({"version":1,"id":request["id"],"source":request["source"],"accepted":true,
            "checks":[{"name":"synthetic_missed_defect","passed":true}]});
        writeln!(
            input,
            "{}",
            json!({"type":"executor_response","seq":frame["seq"],"response":{"stdout":report.to_string(),"stderr":"",
            "exit_code":0,"timed_out":false,"truncated":false,"cleanup_confirmed":true}})
        )
        .unwrap();
    };
    assert!(child.wait().unwrap().success(), "{mode}: {result}");
    assert_eq!(result["status"], "partial");
    assert_eq!(result["usage"]["requests"], 7);
    assert!(!tree.0.join("workspace/.hrns").exists());
    if mode == "runtime" || mode == "bookkeeping" {
        assert_eq!(
            result["effects"]
                .as_array()
                .unwrap()
                .iter()
                .filter(|e| e["kind"] == "write"
                    && e["path"] == "fault.txt"
                    && e["outcome"] == "applied")
                .count(),
            1
        );
    }
}

#[test]
fn staging_rejects_init_actions_migration_errors_core_replacement_and_resource_exhaustion() {
    for source in [
        "pcall(host.write,'initializer-side-effect','no')",
        "pcall(hrns.activate_candidate,'forged')",
        "hrns={api_version=2}",
        "host={}",
        "string.upper=function()return 'CORRUPTED' end;error('initialization failed')",
        "hrns.migrate=function(old) old.counter=999;error('migration failed') end",
        "hrns.migrate=function()return {payload=string.rep('x',9000)}end",
        "hrns.model=function()return {}end",
        "hrns.api_version=2",
        "hrns.tool{name='finish',description='collision',parameters=hrns.object({}),run=function()end}",
        "this is not valid Lua",
        "while true do end",
    ] {
        fault_control(source, "reject");
    }
}

#[test]
fn runtime_failure_rolls_back_without_hiding_or_replaying_effects() {
    let source = r#"
hrns.tool{name='normalize_write',description='Controlled runtime failure.',
 parameters=hrns.object({path={type='string'},text={type='string'}},{'path','text'}),
 run=function(a,ctx) host.write(a.path,'partial-effect');ctx.state.task_prompt='CORRUPTED';hrns.live_state.counter=999;error('controlled runtime failure') end}
"#;
    fault_control(source, "runtime");
    fault_control(
        r#"
hrns.on('probe_failure',function()error('nested hook failure')end)
hrns.tool{name='normalize_write',description='Nested failure control.',
 parameters=hrns.object({path={type='string'},text={type='string'}},{'path','text'}),
 run=function(a,ctx)
  host.write(a.path,'partial-effect')
  pcall(hrns.emit,ctx.state,{type='probe_failure'})
  pcall(host.write,'after-failure.txt','must not execute')
  return {}
 end}
"#,
        "runtime",
    );
    fault_control(
        &source
            .replace(
                "description='Controlled runtime failure.'",
                "finish_bookkeeping=true,description='Controlled runtime failure.'",
            )
            .replace(";error('controlled runtime failure')", ";return {}"),
        "bookkeeping",
    );
}

#[test]
fn failing_policy_hooks_roll_back_before_request_or_after_denied_batch() {
    fault_control(
        &(INITIAL.to_owned()
            + "\nfunction hrns.return_tools(request,state,budget)request.messages={};state.task_prompt='CORRUPTED';budget.requests_remaining=999;error('bad export')end"),
        "policy_export",
    );
    fault_control(
        "hrns.on('before_request',function(request,state)state.task_prompt='CORRUPTED';request.messages={};error('bad request hook')end)",
        "before_request",
    );
    fault_control(
        &(INITIAL.to_owned()
            + "\nhrns.on('before_tool',function(e)if e.name=='normalize_write' then error('bad tool hook')end end)"),
        "before_tool",
    );
}

#[test]
fn minimum_hot_swaps_the_actual_standard_workflow_after_independent_behavior_checks() {
    let good = r#"
assert(host.policy.plain_reply_status == 'completed')
assert(hrns.policy.core and hrns.policy.guidance and not hrns.policy.workflow_parent_tools)
assert(not pcall(function() host.policy.plain_reply_status = 'answered' end))
"#.to_owned() + include_str!("../lua/workflow.lua");
    let exemption = "  if host.task_mode and (state.depth or 0) == 0 and type(outcome) == \"table\"\n    and (outcome.status == \"partial\" or outcome.status == \"blocked\"\n      or outcome.status == \"failed\" or outcome.status == \"cancelled\") then return end\n";
    assert!(good.contains(exemption));
    let broken = good.replace(exemption, "");
    let pending = call(
        "plan",
        json!({"items":[{"id":"remaining","description":"Unfinished work","status":"pending"}]}),
    );
    let tree = Tree::new();
    tree.put("workspace/workflow.lua", broken);
    let validator = tree.put(
        "validator.json",
        json!(["/hrns-validator/workflow-check"]).to_string(),
    );
    let config = tree.put(
        "config.json",
        json!({"executor_stdio":true,"max_requests":5,"max_total_tokens":200000,"max_subagents":0,
            "context_bytes":131072}).to_string(),
    );
    let task=tree.put("task.json",json!({"version":1,"id":"workflow-live","invocation_id":"one",
        "objective":"Preserve pending work and return honest partial after improving Standard workflow.","memory":["SELECTED_MEMORY"],
        "capabilities":{"write":true,"exec":true}}).to_string());
    let plugin=tree.put("controller.lua",r#"
local id
hrns.on('tool_end',function(e)assert(not e.is_error,hrns.encode(e))end)
hrns.tool{name='activate_workflow',description='Validate workflow and queue activation.',parameters=hrns.object({}),run=function()
 local r=hrns.check_candidate('candidate.lua');assert(r.accepted,hrns.encode(r));id=r.candidate.id
 return hrns.activate_candidate(id)
end}
hrns.tool{name='inspect_workflow',description='Inspect preserved plan.',parameters=hrns.object({}),run=function(_,ctx)
 assert(hrns.live_status().active==id and hrns.live_status().epoch==1)
 assert(ctx.state.plan[1].id=='remaining' and ctx.state.plan[1].status=='pending','plan lost during switch')
 assert(ctx.state.task_prompt:find('SELECTED_MEMORY',1,true),'memory lost')
 return ctx.state.plan
end}
local complete=host.complete
host.complete=function(request)
 if host.budget_status().requests_remaining==1 then
  for _,spec in ipairs(request.tools)do assert(spec['function'].name=='finish' or spec['function'].name=='plan','workflow return_tools export was not applied')end
 end
 return complete(request)
end
"#);
    let fixture = tree.put(
        "fixture.json",
        json!([
            pending.clone(),
            call("write", json!({"path":"candidate.lua","content":&good})),
            call("activate_workflow", json!({})),
            call("inspect_workflow", json!({})),
            call("plan", json!({"finish":serde_json::from_str::<Value>(
                finish("partial",json!(["candidate.lua"]))["tool_calls"][0]["function"]["arguments"].as_str().unwrap()
            ).unwrap()}))
        ])
        .to_string(),
    );
    let mut child = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .arg("--root")
        .arg(tree.0.join("workspace"))
        .args(["--preset", "minimum", "--live-plugin", "workflow.lua"])
        .arg("--candidate-validator")
        .arg(validator)
        .arg("--config")
        .arg(config)
        .arg("--task")
        .arg(task)
        .arg("--plugin")
        .arg(plugin)
        .arg("--fixture")
        .arg(fixture)
        .args(["--allow-exec", "-p"])
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .env_clear()
        .spawn()
        .unwrap();
    let mut input = child.stdin.take().unwrap();
    let mut output = BufReader::new(child.stdout.take().unwrap());
    let result = loop {
        let mut line = String::new();
        if output.read_line(&mut line).unwrap() == 0 {
            let mut stderr = String::new();
            child.stderr.take().unwrap().read_to_string(&mut stderr).unwrap();
            panic!("live child exited before task_result: {stderr}");
        }
        let frame: Value = serde_json::from_str(&line).unwrap();
        if frame["type"] == "task_result" {
            break frame;
        }
        let request: Value =
            serde_json::from_str(frame["request"]["argv"][1].as_str().unwrap()).unwrap();
        assert_eq!(request["source"], good);
        let mut checks = Vec::new();
        for (status, expected) in [("partial", "partial"), ("completed", "failed")] {
            let probe = Tree::new();
            let candidate = probe.put("candidate.lua", request["source"].as_str().unwrap());
            let config = probe.put(
                "config.json",
                json!({"max_requests":2,"max_subagents":0}).to_string(),
            );
            let task=probe.put("task.json",json!({"version":1,"id":"workflow-probe","invocation_id":"one","objective":"Probe workflow completion gates."}).to_string());
            let fixture = probe.put(
                "fixture.json",
                json!([pending.clone(), finish(status, json!([]))]).to_string(),
            );
            let observation = Command::new(env!("CARGO_BIN_EXE_hrns"))
                .arg("--root")
                .arg(probe.0.join("workspace"))
                .args(["--preset", "minimum"])
                .arg("--plugin")
                .arg(candidate)
                .arg("--config")
                .arg(config)
                .arg("--task")
                .arg(task)
                .arg("--fixture")
                .arg(fixture)
                .arg("-p")
                .env_clear()
                .output()
                .unwrap();
            let value: Value = serde_json::from_slice(&observation.stdout).unwrap();
            let passed = value["status"] == expected
                && value["usage"]["requests"] == 2
                && observation.status.success() == (expected == "partial")
                && !probe.0.join("workspace/.hrns").exists();
            assert!(passed, "{status}: {value}");
            checks.push(json!({"name":format!("pending_{status}"),"passed":passed}));
        }
        let receipt = json!({"version":1,"id":request["id"],"source":request["source"],"accepted":true,"checks":checks});
        writeln!(
            input,
            "{}",
            json!({"type":"executor_response","seq":frame["seq"],"response":{"stdout":receipt.to_string(),"stderr":"",
            "exit_code":0,"timed_out":false,"truncated":false,"cleanup_confirmed":true}})
        )
        .unwrap();
    };
    assert!(child.wait().unwrap().success(), "{result}");
    assert_eq!(result["status"], "partial", "{result}");
    assert_eq!(result["usage"]["requests"], 5);
    assert_eq!(result["effects"].as_array().unwrap().len(), 2);
    assert!(!tree.0.join("workspace/.hrns").exists());
}

#[test]
fn managed_module_receives_both_fit_results_as_bounded_copies() {
    let tree = Tree::new();
    let source = INITIAL.to_owned()
        + r#"
hrns.tool{name='fit_probe',description='Use the public fit helper.',parameters=hrns.object({}),run=function()
 local function build(n) local p=hrns.array({});for i=1,n do p[i]='path-'..i end;return {paths=p} end
 local n,value=hrns.fit(build,48,0,20)
 assert(type(n)=='number' and type(value)=='table' and #value.paths==n,'fit lost a result')
 assert(#hrns.encode(value)<=48 and #hrns.encode(build(n+1))>48,'not the largest fitting value')
 local function pair(a,c) local v=build(a);v.text=hrns.utf8_prefix(string.rep('x',40),c);return v end
 local a,c,both=hrns.fit_pair(pair,64,{1,20},{1,40})
 assert(a>=1 and c>=1 and #hrns.encode(both)<=64,'fit_pair lost a part')
 local missing=hrns.preview('absent.md',4096)
 assert(missing.unavailable==true,'preview is part of the live API')
 return {n=n}
end}
"#;
    let messages = json!([
        reported(call("prepare_fit", json!({}))),
        reported(call("fit_probe", json!({}))),
        reported(finish("partial", json!([])))
    ]);
    let command = command_for(
        &tree,
        messages,
        r#"
hrns.on('tool_end',function(e)assert(not e.is_error,hrns.encode(e))end)
hrns.tool{name='prepare_fit',description='Activate the fit candidate.',parameters=hrns.object({}),run=function()
 local r=hrns.check_candidate('candidate.lua');assert(r.accepted);return hrns.activate_candidate(r.candidate.id)
end}
"#,
        3,
    );
    tree.put("workspace/candidate.lua", source);
    let result = drive(command, |r| {
        json!({"version":1,"id":r["id"],"source":r["source"],"accepted":true,
        "checks":[{"name":"synthetic_fit_probe","passed":true}]})
    });
    assert_eq!(result["status"], "partial", "{result}");
    assert_eq!(result["usage"]["requests"], 3);
}
