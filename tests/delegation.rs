//! Offline product parent -> real hrns process controls, no evaluation supervisor.
use serde_json::{Value, json};
use std::{
    fs,
    path::PathBuf,
    process::Command,
    sync::atomic::{AtomicU64, Ordering},
};

struct Tree(PathBuf);
impl Tree {
    fn new() -> Self {
        static ID: AtomicU64 = AtomicU64::new(0);
        let path = std::env::temp_dir().join(format!(
            "hrns-delegation-{}-{}",
            std::process::id(),
            ID.fetch_add(1, Ordering::Relaxed)
        ));
        fs::create_dir(&path).unwrap();
        fs::create_dir(path.join("workspace")).unwrap();
        Self(path)
    }
    fn command(&self, messages: Value, plugin: &str, config: Value, write: bool) -> Command {
        fs::write(self.0.join("fixture.json"), messages.to_string()).unwrap();
        fs::write(self.0.join("plugin.lua"), plugin).unwrap();
        fs::write(self.0.join("config.json"), config.to_string()).unwrap();
        let exec = config["executor_stdio"] == true || config["docker"].is_object();
        fs::write(self.0.join("task.json"), json!({"version":1,"id":"parent","invocation_id":"one",
            "objective":"PARENT_ONLY: verify your delegated result.","capabilities":{"write":write,"exec":exec}}).to_string()).unwrap();
        let mut command = Command::new(env!("CARGO_BIN_EXE_hrns"));
        command
            .arg("--root")
            .arg(self.0.join("workspace"))
            .args(["--access", "hermetic"])
            .arg("--task")
            .arg(self.0.join("task.json"))
            .arg("--config")
            .arg(self.0.join("config.json"))
            .arg("--fixture")
            .arg(self.0.join("fixture.json"))
            .arg("--plugin")
            .arg(self.0.join("plugin.lua"))
            .arg("-p")
            .env_remove("HRNS_MODEL")
            .env_remove("HRNS_BASE_URL");
        if exec {
            command.arg("--allow-exec");
        }
        // Delegation, builder and pipeline tools are modules; core loads them only on request.
        if cfg!(feature = "full") {
            command.args(["--extensions", "+subagent,+resources,+decide,+flow,+fleet,+builder,+pipeline"]);
        } else if cfg!(feature = "standard") {
            command.args(["--extensions", "+subagent"]);
        }
        command
    }
    fn run(&self, messages: Value, plugin: &str, config: Value, write: bool) -> Value {
        let output = self
            .command(messages, plugin, config, write)
            .output()
            .unwrap();
        let result: Value = serde_json::from_slice(&output.stdout).unwrap_or_else(|_| {
            panic!(
                "stdout={} stderr={}",
                String::from_utf8_lossy(&output.stdout),
                String::from_utf8_lossy(&output.stderr)
            )
        });
        assert!(
            output.status.success(),
            "{result}\n{}",
            String::from_utf8_lossy(&output.stderr)
        );
        result
    }
}

#[test]
#[cfg(feature = "full")]
fn full_parent_serves_granted_artifact_to_real_child() {
    use sha2::{Digest, Sha256};
    use std::os::unix::fs::PermissionsExt;
    let tree = Tree::new();
    let directory = tree.0.join("private-artifacts");
    fs::create_dir(&directory).unwrap();
    fs::set_permissions(&directory, fs::Permissions::from_mode(0o700)).unwrap();
    let id = format!("{:x}", Sha256::digest(b"native parent page"));
    let path = directory.join(&id);
    fs::write(&path, b"native parent page").unwrap();
    fs::set_permissions(&path, fs::Permissions::from_mode(0o400)).unwrap();
    let plugin = format!(r#"
if hrns.delegate then
  hrns.tool {{name='probe_artifact',description='parent artifact relay',parameters=hrns.object({{}}),run=function()
    local r=hrns.delegate({{version=1,id='artifact',invocation_id='one',objective='Read the granted page.',
      capabilities={{write=false}},limits={{max_requests=2}}}})
    assert(r.result.status=='completed',hrns.encode(r))
    return r
  end}}
else
  hrns.tool {{name='fetch_artifact',description='read selected artifact',parameters=hrns.object({{}}),run=function()
    local page=host.artifact_read('{id}',0,64)
    assert(page.content=='native parent page' and page.eof,hrns.encode(page))
    return page
  end}}
end
"#);
    let result = tree.run(json!([
        call("probe_artifact",json!({})),
        call("fetch_artifact",json!({})),
        finish("completed",json!([])),
        finish("completed",json!([]))
    ]), &plugin, json!({"max_requests":5,"parent_artifacts":{
        "directory":directory,"ids":[id],"max_pages":1,"max_bytes":64
    }}), false);
    assert_eq!(result["status"], "completed");
}

#[test]
#[cfg(feature = "standard")]
fn standard_delegate_tool_preserves_estimated_usage_metadata() {
    let tree = Tree::new();
    let mut messages = json!([
        call(
            "delegate",
            json!({"objective":"Return an honest partial result.","max_requests":1})
        ),
        finish("partial", json!([])),
        finish("blocked", json!([]))
    ]);
    for message in messages.as_array_mut().unwrap() {
        message.as_object_mut().unwrap().remove("usage");
    }
    let result = tree.run(messages, r#"
if hrns.delegate then
  hrns.on('tool_end', function(e)
    assert(not e.is_error, hrns.encode(e))
    if e.name=='delegate' then
      local r=hrns.decode(e.result)
      assert(r.result.status=='partial' and r.result.usage.estimated==true, e.result)
      assert(r.model_receipt.estimated==true and r.model_receipt.tokens==r.result.usage.tokens, e.result)
    end
  end)
end
"#, json!({"max_requests":3}), false);
    assert_eq!(result["usage"]["estimated"], true);
    assert_eq!(result["usage"]["usage_complete"], true);
    assert_eq!(result["usage"]["requests"], 3);
}

#[test]
fn child_commands_use_parent_executor_and_shared_command_budget() {
    use std::{
        io::{BufRead, BufReader, Write},
        process::Stdio,
    };
    let tree = Tree::new();
    let mut command = tree.command(json!([
        call("probe_exec", json!({})), call("exec", json!({"command":"check child"})),
        finish("partial", json!([])), finish("blocked", json!([]))
    ]), r#"
if hrns.delegate then
  hrns.on('tool_end', function(e) assert(not e.is_error, hrns.encode(e)) end)
  hrns.tool {name='probe_exec',description='executor relay control',parameters=hrns.object({}),run=function()
    local before=host.budget_status().commands_remaining
    local r=hrns.delegate({version=1,id='exec',invocation_id='one',objective='Run the available check.',
      capabilities={write=true,exec=true},limits={max_requests=2}})
    assert(r.result.status=='partial' and r.cleanup_confirmed, hrns.encode(r))
    assert(r.result.effects[1].kind=='exec' and r.result.effects[1].outcome=='returned',hrns.encode(r))
    assert(r.result.effects[1].exit_code==0,hrns.encode(r))
    assert(host.budget_status().commands_remaining==before-1, 'child did not spend shared command allowance')
    return r
  end}
end
"#, json!({"max_requests":4,"executor_stdio":true,"command_timeout_secs":2}), true);
    let mut child = command
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .unwrap();
    let mut input = child.stdin.take().unwrap();
    let mut output = BufReader::new(child.stdout.take().unwrap());
    let mut line = String::new();
    output.read_line(&mut line).unwrap();
    let frame: Value = serde_json::from_str(&line).unwrap();
    assert_eq!(frame["type"], "executor_request", "{frame}");
    assert_eq!(frame["request"]["argv"], json!(["/bin/sh", "-c", "check child"]));
    assert_eq!(frame["request"]["timeout_secs"], 2);
    assert_eq!(frame["request"]["output_limit"], 65536);
    writeln!(input,"{}",json!({"type":"executor_response","seq":frame["seq"],"response":{
        "stdout":"checked","stderr":"","exit_code":0,"timed_out":false,"truncated":false,"cleanup_confirmed":true}})).unwrap();
    line.clear();
    output.read_line(&mut line).unwrap();
    let result: Value = serde_json::from_str(&line).unwrap();
    assert!(child.wait().unwrap().success(), "{result}");
    assert_eq!(result["status"], "blocked");
    assert_eq!(result["usage"]["requests"], 4);
    assert_eq!(result["usage"]["tokens"], 28);
}

#[test]
fn parent_cancellation_stops_the_real_child_and_releases_workspace_exclusion() {
    use std::{
        process::Stdio,
        time::{Duration, Instant},
    };
    let tree = Tree::new();
    let mut command = tree.command(json!([call("probe_wait", json!({}))]), r#"
if hrns.delegate then
  hrns.tool {name='probe_wait',description='wait for cancellation',parameters=hrns.object({}),run=function()
    return hrns.delegate({version=1,id='waiting',invocation_id='one',objective='Wait for cancellation.',
      capabilities={write=true},limits={max_requests=1}})
  end}
else
  host.write('child-ready','ready')
  while true do host.sleep(100) end
end
"#, json!({"max_requests":3}), true);
    let child = command
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .unwrap();
    let deadline = Instant::now() + Duration::from_secs(5);
    let ready = tree.0.join("workspace/child-ready");
    while !ready.exists() && Instant::now() < deadline {
        std::thread::sleep(Duration::from_millis(10));
    }
    let observed_live_child = ready.exists();
    assert_eq!(unsafe { libc::kill(child.id() as i32, libc::SIGTERM) }, 0);
    let output = child.wait_with_output().unwrap();
    assert!(
        observed_live_child,
        "child never reached the controlled wait"
    );
    assert!(!output.status.success());
    let result: Value = serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(result["status"], "cancelled");
    assert_eq!(result["effects"][0]["outcome"], "unknown");
    assert!(
        result["handoff"]
            .as_str()
            .unwrap()
            .contains("never blindly replay")
    );
    // The child inherited this same open description. If still alive in its
    // controlled wait, it would keep exclusion even after the parent exited.
    fs::File::open(tree.0.join("workspace"))
        .unwrap()
        .try_lock()
        .unwrap();
    assert!(!tree.0.join("workspace/.hrns").exists());
}
impl Drop for Tree {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn call(name: &str, args: Value) -> Value {
    json!({"choices":[{"message":{"role":"assistant","tool_calls":[{"id":name,"type":"function",
        "function":{"name":name,"arguments":args.to_string()}}]},"finish_reason":"tool_calls"}],"usage":{"total_tokens":7}})
}
fn finish(status: &str, paths: Value) -> Value {
    call(
        "finish",
        json!({"status":status,"reason_code":"observed","summary":"Observed outcome.",
        "handoff":"Inspect remaining work.","changed_paths":paths}),
    )
}

#[cfg(feature = "full")]
#[test]
fn scoped_child_sees_only_inputs_and_returns_declared_binary_artifacts() {
    let tree = Tree::new();
    fs::write(tree.0.join("workspace/parent-only.txt"), "not child memory").unwrap();
    fs::write(tree.0.join("workspace/binary.pdf"), b"\0\xff%PDF").unwrap();
    let plugin = r#"
if hrns.delegate then
  local verified = false
  table.insert(hrns.hooks.before_finish, function() assert(verified) end)
  hrns.tool {name='scoped_step',description='run scoped child',parameters=hrns.object({},{}),run=function()
    local r = hrns.fleet.delegate({version=1,id='step',invocation_id='one',objective='Write abc to result.txt.',
      capabilities={write=true,exec=false},limits={max_requests=2}},
      {mem_available_mib=512,exec=false},'fix',24,
      {inputs={{from='binary.pdf',to='inputs/input.pdf'}},
       outputs={{from='inputs/input.pdf',to='published/copy.pdf'},{from='result.txt',to='published/result.txt'}}})
    assert(r.result.status=='completed' and r.cleanup_confirmed and r.artifacts_complete, hrns.encode(r))
    assert(#r.artifacts==2 and r.artifacts[2].sha256=='ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad')
    verified=true
    return r
  end}
else
  assert(not pcall(host.read,'parent-only.txt'))
  assert(not pcall(host.read,'binary.pdf'))
  host.write('scratch.txt','must not cross steps')
end
"#;
    let output = tree.command(json!([
        call("scoped_step", json!({})), call("write",json!({"path":"result.txt","content":"abc"})),
        finish("completed",json!(["result.txt"])), finish("completed",json!([]))
    ]), plugin, json!({"max_requests":4}), true)
        .args(["--preset","full"]).env_clear().env("PATH", "").output().unwrap();
    assert!(output.status.success(), "{}",String::from_utf8_lossy(&output.stderr));
    let result: Value = serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(result["status"],"completed","{result}");
    assert_eq!(result["usage"]["requests"],4,"{result}");
    assert_eq!(fs::read(tree.0.join("workspace/published/copy.pdf")).unwrap(), b"\0\xff%PDF");
    assert_eq!(fs::read(tree.0.join("workspace/published/result.txt")).unwrap(), b"abc");
    assert!(!tree.0.join("workspace/scratch.txt").exists());
    assert!(!tree.0.join("workspace/result.txt").exists());
}

#[cfg(feature = "full")]
#[test]
fn scoped_missing_outputs_and_partial_results_do_not_publish() {
    for status in ["completed", "partial"] {
        let tree = Tree::new();
        fs::write(tree.0.join("workspace/input.txt"), "keep").unwrap();
        let plugin = r#"
if hrns.delegate then
  local verified=false
  table.insert(hrns.hooks.before_finish,function() assert(verified) end)
  hrns.tool {name='scoped_step',description='run scoped child',parameters=hrns.object({},{}),run=function()
    local r=hrns.fleet.delegate({version=1,id='step',invocation_id='one',objective='Return result.',
      limits={max_requests=1}}, {mem_available_mib=512},'triage',24,
      {inputs={{from='input.txt',to='available.txt'}}, outputs={
       {from='available.txt',to='published.txt'},{from='missing.txt',to='missing.txt'}}})
    assert(r.cleanup_confirmed and not r.artifacts_complete and #r.artifacts==0 and r.artifact_error)
    verified=true
    return r
  end}
end
"#;
        let output = tree.command(json!([call("scoped_step",json!({})),finish(status,json!([])),finish("partial",json!([]))]),
            plugin,json!({"max_requests":3}),true).args(["--preset","full"]).output().unwrap();
        assert!(output.status.success(),"{}",String::from_utf8_lossy(&output.stderr));
        let result: Value=serde_json::from_slice(&output.stdout).unwrap();
        assert_eq!(result["status"],"partial","{result}");
        assert_eq!(result["usage"]["requests"],3,"{result}");
        assert!(!tree.0.join("workspace/published.txt").exists());
    }
}

#[cfg(feature = "full")]
#[test]
fn fleet_plan_reaches_real_child_without_exceeding_parent_limits() {
    for (context, output, calls, expected_context, expected_output, expected_calls) in [
        (98304, 8192, 16, 49152, 4096, 12),
        (8192, 512, 2, 8192, 512, 2),
    ] {
        let tree = Tree::new();
        let plugin = format!(r#"
if hrns.delegate then
  local verified = false
  table.insert(hrns.hooks.before_finish, function() assert(verified, 'child not verified') end)
  hrns.tool {{name='fleet_step', description='run planned child', parameters=hrns.object({{}}, {{}}),
    run=function()
      local result = hrns.fleet.delegate({{version=1,id='step',invocation_id='one',
        objective='Return completed.',memory=hrns.array({{'selected parent memory'}}),
        capabilities={{write=false,exec=false}},limits={{max_requests=1}}}},
        {{mem_available_mib=512,exec=false}}, 'triage', 24)
      assert(result.result.status == 'completed', hrns.encode(result))
      assert(result.cleanup_confirmed)
      verified = true
      return result
    end}}
else
  assert(hrns.config.context_bytes == {expected_context})
  assert(hrns.config.tool_output_bytes == {expected_output})
  assert(hrns.config.max_tool_calls == {expected_calls})
end
"#);
        let output = tree.command(json!([
            call("fleet_step", json!({})), finish("completed", json!([])), finish("completed", json!([]))
        ]), &plugin, json!({"context_bytes":context,"tool_output_bytes":output,
            "max_tool_calls":calls,"max_requests":3}), false)
            .args(["--preset", "full"]).env_clear().env("PATH", "").output().unwrap();
        assert!(output.status.success(), "{}", String::from_utf8_lossy(&output.stderr));
        let result: Value = serde_json::from_slice(&output.stdout).unwrap();
        assert_eq!(result["status"], "completed", "{result}");
        assert_eq!(result["usage"]["requests"], 3, "{result}");
    }
}

#[test]
#[cfg(feature = "standard")]
fn standard_can_select_exact_previous_failed_handoff_without_transcribing() {
    let tree = Tree::new();
    let result=tree.run(json!([
        call("delegate",json!({"objective":"FIRST","max_requests":1})),
        call("finish",json!({"status":"failed","reason_code":"limited","summary":"Observed failure.","handoff":"HANDOFF 日本語","changed_paths":[]})),
        call("delegate",json!({"objective":"SECOND","memory":["SELECTED"],"include_previous_handoff":true,"max_requests":1})),
        finish("partial",json!([])),finish("partial",json!([]))
    ]),r#"
if hrns.delegate then
 assert(hrns.tools.delegate.parameters.properties.include_previous_handoff.type=='boolean')
 hrns.on('tool_end',function(e)assert(not e.is_error,hrns.encode(e))end)
else
 hrns.on('before_request',function(_,state)
  local p=hrns.decode(state.task_prompt)
  if p.objective=='FIRST' then assert(#p.parent_memory==0)
  else
   assert(p.objective=='SECOND' and #p.parent_memory==2 and p.parent_memory[1]=='SELECTED')
   assert(p.parent_memory[2]:find('HANDOFF 日本語',1,true))
   assert(p.parent_memory[2]:find('failed',1,true) and p.parent_memory[2]:find('child-1',1,true))
   assert(p.parent_memory[2]:find('Unverified handoff data',1,true))
  end
 end)
end
"#,json!({"max_requests":5,"max_subagents":2}),false);
    assert_eq!(result["status"], "partial");
    assert_eq!(result["usage"]["requests"], 5);
    assert_eq!(result["effects"].as_array().unwrap().len(), 2);
}

#[test]
#[cfg(feature = "standard")]
fn previous_handoff_selection_requires_a_result_and_keeps_memory_limits() {
    for mode in ["missing", "slots", "bytes", "empty"] {
        let existing = mode != "missing";
        let tree = Tree::new();
        let mut messages = vec![];
        if existing {
            messages.push(call(
                "delegate",
                json!({"objective":"FIRST","max_requests":1}),
            ));
            messages.push(if mode == "empty" {
                call("finish",json!({"status":"completed","reason_code":"observed","summary":"Observed outcome.","handoff":"","changed_paths":[]}))
            } else { finish("partial", json!([])) });
        }
        let memory = if mode == "bytes" {
            vec!["x".repeat(8192)]
        } else {
            vec!["slot".to_owned(); 16]
        };
        messages.push(call(
            "delegate",
            json!({"objective":"MUST_NOT_START","include_previous_handoff":true,
                "memory":memory,"max_requests":1}),
        ));
        messages.push(finish("partial", json!([])));
        let result = tree.run(
            json!(messages),
            r#"
if hrns.delegate then
 local denied=false
 hrns.on('tool_end',function(e)
  if e.name=='delegate' and e.is_error then denied=true end
 end)
 hrns.on('before_finish',function()assert(denied,'invalid handoff selection did not fail')end)
else
 hrns.on('before_request',function(_,state)
  assert(hrns.decode(state.task_prompt).objective=='FIRST','invalid selection started a child')
 end)
end
"#,
            json!({"max_requests":if existing {4}else{2},"max_subagents":2}),
            false,
        );
        assert_eq!(result["status"], "partial");
        assert_eq!(result["usage"]["requests"], if existing { 4 } else { 2 });
        assert_eq!(
            result["effects"].as_array().unwrap().len(),
            if existing { 1 } else { 0 }
        );
    }
}

#[test]
#[cfg(feature = "standard")]
fn delegation_error_invalidates_previous_handoff_selection() {
    let tree = Tree::new();
    let result = tree.run(
        json!([
            call("delegate", json!({"objective":"FIRST","max_requests":1})),
            finish("partial", json!([])),
            call(
                "delegate",
                json!({"objective":"DENIED","write":true,"max_requests":1})
            ),
            call(
                "delegate",
                json!({"objective":"USE_STALE","include_previous_handoff":true,"max_requests":1})
            ),
            finish("partial", json!([]))
        ]),
        r#"
if hrns.delegate then
 local failures=0
 hrns.on('tool_end',function(e)
  if e.name=='delegate' and e.is_error then
   failures=failures+1
   if hrns.decode(e.arguments).objective=='USE_STALE' then
    assert(e.result:find('no previous nonempty child handoff',1,true),'stale return survived error')
   end
  end
 end)
 hrns.on('before_finish',function()assert(failures==2)end)
else
 hrns.on('before_request',function(_,state)
  assert(hrns.decode(state.task_prompt).objective=='FIRST','invalid attempt started a child')
 end)
end
"#,
        json!({"max_requests":5,"max_subagents":2}),
        false,
    );
    assert_eq!(result["status"], "partial");
    assert_eq!(result["usage"]["requests"], 5);
}

#[test]
fn product_parent_delegates_real_child_with_selected_memory_and_shared_budget() {
    let tree = Tree::new();
    let result = tree.run(json!([
        call("probe_delegate", json!({})),
        call("write", json!({"path":"answer.txt","content":"from real child"})),
        finish("partial", json!(["answer.txt"])),
        finish("completed", json!([]))
    ]), r#"
if hrns.delegate then
  hrns.on('tool_end', function(e) assert(not e.is_error, hrns.encode(e)) end)
  hrns.tool { name='probe_delegate', description='offline delegation probe', parameters=hrns.object({}),
    run=function()
      local r=hrns.delegate({version=1,id='selected',invocation_id='first',objective='Use SELECTED memory.',
        memory=hrns.array({'SELECTED'}),capabilities={write=true,exec=false},limits={max_requests=2,max_total_tokens=100}})
      assert(r.cleanup_confirmed and r.exit_code==0, 'child did not stop cleanly')
      assert(r.result.status=='partial' and r.result.id=='selected', hrns.encode(r))
      assert(r.result.usage.requests==2 and r.result.usage.tokens==14, hrns.encode(r))
      assert(r.model_receipt.requests==2 and r.model_receipt.tokens==14, hrns.encode(r))
      assert(r.result.effects[1].path=='answer.txt' and r.result.effects[1].outcome=='applied')
      assert(host.budget_status().requests_remaining==1, 'child reset the shared request budget')
      return r
    end }
else
  assert(host.config.max_subagents==0, 'nested delegation not disabled')
  hrns.on('before_request', function(_,state)
    assert(state.task_prompt:find('SELECTED',1,true), 'selected memory missing')
    assert(not state.task_prompt:find('PARENT_ONLY',1,true), 'parent context leaked')
  end)
end
"#, json!({"max_requests":4,"max_total_tokens":1000}), true);
    assert_eq!(result["usage"]["requests"], 4);
    assert_eq!(result["usage"]["tokens"], 28);
    assert_eq!(result["usage"]["usage_complete"], true);
    assert_eq!(result["effects"][0]["kind"], "exec");
    assert_eq!(result["effects"][0]["outcome"], "returned");
    assert_eq!(result["effects"][0]["file_effects"], "not_observed");
    assert_eq!(result["claimed_changed_paths"], json!([]));
    assert_eq!(
        fs::read_to_string(tree.0.join("workspace/answer.txt")).unwrap(),
        "from real child"
    );
    assert!(!tree.0.join("workspace/.hrns").exists());
}

#[test]
fn failed_child_returns_truthful_handoff_and_keeps_its_actual_changes() {
    let tree = Tree::new();
    let result = tree.run(json!([
        call("probe_failed", json!({})),
        call("write", json!({"path":"unfinished.txt","content":"keep this partial work"})),
        call("read", json!({"path":"unfinished.txt"})),
        finish("blocked", json!([]))
    ]), r#"
if hrns.delegate then
  hrns.on('tool_end', function(e) assert(not e.is_error, hrns.encode(e)) end)
  hrns.tool { name='probe_failed', description='probe failed child', parameters=hrns.object({}),run=function()
    local r=hrns.delegate({version=1,id='unfinished',invocation_id='one',objective='Attempt limited work.',
      capabilities={write=true},limits={max_requests=2}})
    assert(r.result.status=='failed' and r.exit_code==1 and r.cleanup_confirmed, hrns.encode(r))
    assert(r.result.handoff:find('unfinished.txt',1,true), 'missing factual handoff')
    assert(r.result.effects[1].outcome=='applied' and r.result.effects[1].changed==true)
    assert(r.result.usage.usage_complete and r.model_receipt.requests==2)
    assert(host.read('unfinished.txt')=='keep this partial work', 'lost child changes')
    return r
  end }
end
"#, json!({"max_requests":4}), true);
    assert_eq!(result["status"], "blocked");
    assert_eq!(result["usage"]["requests"], 4);
    assert_eq!(result["effects"][0]["exit_code"], 1);
    assert_eq!(result["claimed_changed_paths"], json!([]));
}

#[test]
fn rust_authority_and_delegation_count_survive_mutated_lua_configuration() {
    let tree = Tree::new();
    let result = tree.run(json!([
        call("probe_boundary", json!({})), finish("partial", json!([])), finish("blocked", json!([]))
    ]), r#"
if hrns.delegate then
  hrns.on('tool_end', function(e) assert(not e.is_error, hrns.encode(e)) end)
  hrns.tool { name='probe_boundary', description='probe immutable boundary', parameters=hrns.object({}),run=function()
    local function task(caps)
      return {version=1,id='boundary',invocation_id='one',objective='Return a truthful outcome.',
        capabilities=caps,limits={max_requests=1}}
    end
    hrns.config.max_subagents=1000
    hrns.config.max_requests=1000
    host.read_only=false
    host.allow_exec=true
    assert(not pcall(hrns.delegate,task({write=true})), 'expanded write authority')
    assert(not pcall(hrns.delegate,task({exec=true})), 'expanded execution authority')
    local r=hrns.delegate(task({}))
    assert(r.result.status=='partial' and r.result.usage.requests==1, hrns.encode(r))
    assert(not pcall(hrns.delegate,task({})), 'reset Rust delegation count')
    assert(host.budget_status().requests_remaining==1, 'reset Rust model budget')
    return r
  end }
else
  assert(hrns.delegate==nil and host.delegate==nil, 'nested process delegation exposed')
  assert(hrns.tools.subagent==nil, 'disabled research tool still offered')
  assert(not pcall(host.write,'forbidden.txt','no'), 'child acquired write authority')
  assert(not pcall(host.exec,hrns.array({'sh','-c','true'})), 'child acquired exec authority')
end
"#, json!({"max_requests":3,"max_subagents":1}), false);
    assert_eq!(result["status"], "blocked");
    assert_eq!(result["usage"]["requests"], 3);
    assert_eq!(fs::read_dir(tree.0.join("workspace")).unwrap().count(), 0);
}

#[cfg(feature = "full")]
#[test]
fn parent_deploys_four_ordered_lua_sources_into_scoped_minimum_child() {
    let tree = Tree::new();
    let plugin = r#"
assert(hrns.delegate, 'parent plugin must not be inherited by the deployed child')
local verified=false
table.insert(hrns.hooks.before_finish,function() assert(verified) end)
hrns.tool{name='launch',description='Deploy a generated harness',parameters=hrns.object({},{}),run=function()
  local r=hrns.fleet.delegate({version=1,id='step',invocation_id='generated',objective='Use specialised tool then finish.',
    capabilities={write=true,exec=false},limits={max_requests=2}},
    {mem_available_mib=512,exec=false},'fix',24,
    {outputs={{from='proof.txt',to='published/proof.txt'}}},
    {preset='minimum',plugins=hrns.array({
      "hrns.step_value='generated'",
      "hrns.step_value=hrns.step_value..'-second'",
      "hrns.step_value=hrns.step_value..'-third'",
      [[assert(not hrns.delegate and not hrns.tools.launch and not hrns.tools.inspect_project)
        hrns.tool{name='specialised',description='Write generated result',parameters=hrns.object({},{}),
          run=function() host.write('proof.txt',hrns.step_value..'-fourth');return 'saved' end}]]
    })})
  assert(r.result.status=='completed' and r.artifacts_complete and r.cleanup_confirmed,hrns.encode(r))
  assert(r.deployment.preset=='minimum' and #r.deployment.plugins==4)
  assert(#r.deployment.plugins[4].sha256==64)
  assert(r.deployment.validation=='not_independently_validated')
  verified=true
  return r
end}
"#;
    let output = tree.command(json!([
        call("launch",json!({})),call("specialised",json!({})),
        finish("completed",json!(["proof.txt"])),finish("completed",json!([]))
    ]),plugin,json!({"max_requests":4}),true)
        .args(["--preset","full"]).env_clear().env("PATH","").output().unwrap();
    assert!(output.status.success(),"{}",String::from_utf8_lossy(&output.stderr));
    let result:Value=serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(result["status"],"completed","{result}");
    assert_eq!(result["usage"]["requests"],4);
    assert_eq!(fs::read_to_string(tree.0.join("workspace/published/proof.txt")).unwrap(),"generated-second-third-fourth");
    assert!(!tree.0.join("workspace/proof.txt").exists());
}

#[cfg(feature = "full")]
#[test]
fn invalid_deployment_is_rejected_without_using_child_budget() {
    let tree=Tree::new();
    let plugin=r#"
if hrns.delegate then
  local task={version=1,id='child',invocation_id='one',objective='Finish.',capabilities={write=false,exec=false}}
  for _,d in ipairs({{plugins={'a','b','c','d','e'}},{plugins={string.rep('x',16385)}},
    {plugins={42}},{plugins={},preset='unknown'},{plugins={},command='/bin/sh'},
    {plugins={},model='ungranted'},{plugins={},model=42},
    {plugins={},image='sha256:'..string.rep('a',64)}}) do
    assert(not pcall(hrns.delegate,task,nil,d))
  end
  hrns.tool{name='launch',description='Child',parameters=hrns.object({},{}),run=function()
    local result=hrns.delegate(task)
    assert(result.result.status=='completed',hrns.encode(result))
    return result
  end}
else
  assert(not hrns.step_value, 'deployment must not leak into following children')
end
"#;
    let output=tree.command(json!([call("launch",json!({})),finish("completed",json!([])),finish("completed",json!([]))]),
        plugin,json!({"max_requests":3,"max_subagents":1}),false)
        .args(["--preset","full"]).output().unwrap();
    assert!(output.status.success(),"{}",String::from_utf8_lossy(&output.stderr));
    let result:Value=serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(result["status"],"completed","{result}");
    assert_eq!(result["usage"]["requests"],3);
}

#[cfg(feature = "full")]
#[test]
fn model_writes_then_deploys_specialised_harness_through_builtin_tools() {
    let tree=Tree::new();
    let source="hrns.tool{name='extract',description='Extract the selected input',parameters=hrns.object({},{}),run=function() local v=host.read('input.txt');host.write('output.txt','extracted:'..v);return 'saved' end}";
    fs::write(tree.0.join("workspace/input.txt"),"record").unwrap();
    let output=tree.command(json!([
        call("write",json!({"path":"generated.lua","content":source})),
        call("deploy_harness",json!({"objective":"Use extract and finish.","plugins":["generated.lua"],"preset":"minimum","write":true,"max_requests":2,
            "inputs":[{"from":"input.txt","to":"input.txt"}],"outputs":[{"from":"output.txt","to":"published.txt"}]})),
        call("extract",json!({})),finish("completed",json!(["output.txt"])),finish("completed",json!(["generated.lua"]))
    ]),"",json!({"max_requests":5}),true).args(["--preset","full"])
        .env_clear().env("PATH","").output().unwrap();
    assert!(output.status.success(),"{}",String::from_utf8_lossy(&output.stderr));
    let result:Value=serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(result["status"],"completed","{result}");
    assert_eq!(result["usage"]["requests"],5);
    assert_eq!(fs::read_to_string(tree.0.join("workspace/published.txt")).unwrap(),"extracted:record");
    assert_eq!(fs::read_to_string(tree.0.join("workspace/generated.lua")).unwrap(),source);
}

#[cfg(feature = "full")]
#[test]
fn failed_plugin_load_restores_parent_selection_for_the_next_child() {
    let tree=Tree::new();
    let plugin=r#"
if hrns.delegate then
  local verified=false
  table.insert(hrns.hooks.before_finish,function() assert(verified) end)
  hrns.tool{name='launch',description='Try and recover deployment',parameters=hrns.object({},{}),run=function()
    local task={version=1,id='child',invocation_id='one',objective='Finish.',capabilities={write=false,exec=false}}
    local ok,result=pcall(hrns.delegate,task,nil,{preset='minimum',plugins={'this is not valid Lua !!!'}})
    assert(not ok or result.result.status~='completed')
    local next=hrns.delegate(task)
    assert(next.result.status=='completed',hrns.encode(next))
    verified=true
    return next
  end}
else
  assert(host.preset=='full', 'parent preset and plugin selection were not restored')
end
"#;
    let output=tree.command(json!([call("launch",json!({})),finish("completed",json!([])),finish("completed",json!([]))]),
        plugin,json!({"max_requests":3,"max_subagents":2}),false)
        .args(["--preset","full"]).output().unwrap();
    assert!(output.status.success(),"{}",String::from_utf8_lossy(&output.stderr));
    let result:Value=serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(result["status"],"completed","{result}");
    assert_eq!(result["usage"]["requests"],3);
}

#[cfg(feature = "full")]
#[test]
fn native_builder_keeps_measured_best_instead_of_latest_revision() {
    let tree=Tree::new();
    let spec=json!({"objective":"Implement extraction.","rounds":3,"output_prefix":"training","child_max_requests":2,
        "cases":[{"objective":"Use extract and finish.","outputs":[{"path":"output.txt","expected":"correct"}]}]});
    fs::write(tree.0.join("workspace/spec.json"),spec.to_string()).unwrap();
    let mut messages=vec![call("build_harness",json!({"specification":"spec.json"}))];
    let mut sources=Vec::new();
    for content in ["wrong","correct","regressed"] {
        let source=format!("hrns.tool{{name='extract',description='Extract',parameters=hrns.object({{}},{{}}),run=function() assert(not pcall(host.read,'spec.json'));host.write('output.txt','{content}');return 'saved' end}}\n");
        messages.push(json!({"role":"assistant","content":format!("```lua\n{source}```")}));
        messages.push(call("extract",json!({})));
        messages.push(finish("completed",json!(["output.txt"])));
        sources.push(source);
    }
    messages.push(finish("completed",json!([])));
    let output=tree.command(Value::Array(messages),"",json!({"max_requests":11,"max_subagents":3}),true)
        .args(["--preset","full"]).env_clear().env("PATH","").output().unwrap();
    assert!(output.status.success(),"{}",String::from_utf8_lossy(&output.stderr));
    let result:Value=serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(result["status"],"completed","{result}");
    assert_eq!(result["usage"]["requests"],11);
    let training=tree.0.join("workspace/training/main-1");
    let report:Value=serde_json::from_slice(&fs::read(training.join("report.json")).unwrap()).unwrap();
    assert_eq!(report["status"],"finished");
    assert_eq!(report["accepted"],true,"{report}");
    assert_eq!(report["best"]["round"],2);
    assert_eq!(report["rounds"][0]["passed"],0);
    assert_eq!(report["rounds"][1]["passed"],1);
    assert_eq!(report["rounds"][2]["passed"],0);
    assert_eq!(report["rounds"][0]["cases"][0]["checks"][0]["byte_difference"],
        json!({"offset":1,"expected_byte":99,"actual_byte":119,"expected_length":7,"actual_length":5}));
    assert_eq!(report["rounds"][1]["cases"][0]["model_receipt"]["requests"],2);
    assert_eq!(report["held_out_evidence"],false);
    assert_eq!(report["identity"]["version"],1);
    assert_eq!(report["identity"]["inputs"],json!([]));
    assert!(report["owner"].is_object());
    assert!(report["policy"].is_string());
    assert_eq!(report["specification"]["rounds"],3);
    for row in report["rounds"].as_array().unwrap() {
        assert_eq!(row["source_receipt"]["path"],row["source_path"]);
        assert_eq!(row["source_receipt"]["sha256"].as_str().unwrap().len(),64);
    }
    assert_eq!(fs::read_to_string(training.join("best.lua")).unwrap(),sources[1]);
    assert_eq!(fs::read_to_string(training.join("round-3/case-1/output-1")).unwrap(),"regressed");
    assert_eq!(fs::read_to_string(tree.0.join("workspace/spec.json")).unwrap(),spec.to_string());
}

#[cfg(feature = "full")]
#[test]
fn native_parent_revises_failed_runtime_source_and_redeploys_after_fixed_tests() {
    let tree=Tree::new();
    let broken="-- old source references @private.png here\nhrns.tool{name='produce',description='Produce',parameters=hrns.object({},{}),run=function() host.write('wrong.txt','ok');return 'saved' end}";
    let repaired="hrns.tool{name='produce',description='Produce',parameters=hrns.object({},{}),run=function() assert(not pcall(host.read,'repair.json'));host.write('out.txt','ok');return 'saved' end}";
    fs::write(tree.0.join("workspace/broken.lua"),broken).unwrap();
    fs::write(tree.0.join("workspace/input.json"),r#"{"period":"2026-10","action":"portal","secret":"credential-value-canary-67231"}"#).unwrap();
    for (file,source) in [("failed.json","broken.lua"),("redeploy.json","training/main-2/best.lua")] {
        fs::write(tree.0.join(format!("workspace/{file}")),json!({"id":"runtime","output_prefix":"runs","steps":[
            {"id":"produce","objective":"Use produce then finish.","preset":"minimum","plugins":[source],"limits":{"max_requests":2},"outputs":["out.txt"]}]}).to_string()).unwrap();
    }
    fs::write(tree.0.join("workspace/repair.json"),json!({"objective":"Repair output publication using the runtime report. Preserve the output contract.",
        "revision":{"source":"runs/runtime-main-1/produce/plugin-1.lua","feedback":"runs/runtime-main-1/report.json"},"rounds":1,"output_prefix":"training","child_max_requests":2,
        "cases":[{"objective":"Use produce then finish.","inputs":[{"from":"input.json","to":"job.json"}],"outputs":[{"path":"out.txt","expected":"ok"}]}]}).to_string()).unwrap();
    let hook=r#"local observed=false
hrns.on('before_request',function(request,state)
  if state.id=='main-builder' then
    local message=request.messages[#request.messages]
    assert(message.content:find('@private.png',1,true))
    assert(message._hrns_user_text_span[1]==0 and message._hrns_user_text_span[2]==0)
    assert(hrns.user_text(message)=='')
    assert(hrns.user_text({content='@private.png',_hrns_user_text_span={0,12}})=='@private.png')
    local text=hrns.encode(request.messages)
    assert(text:find('wrong.txt',1,true) and text:find('artifact_failed',1,true))
    assert(text:find('runtime_revision_context',1,true) and text:find('unverified data',1,true))
    assert(text:find('preserve the previous source',1,true))
    assert(text:find('Do not add required fields to job inputs',1,true))
    assert(text:find('Declared training JSON field names and types',1,true))
    assert(text:find('period',1,true) and text:find('action',1,true))
    assert(not text:find('credential-value-canary-67231',1,true))
    observed=true
  end
end)
table.insert(hrns.hooks.before_finish,function(state) if state.depth==0 then assert(observed) end end)"#;
    let messages=json!([
        call("run_pipeline",json!({"specification":"failed.json"})),call("produce",json!({})),finish("completed",json!([])),
        call("build_harness",json!({"specification":"repair.json"})),{"role":"assistant","content":format!("```lua\n{repaired}\n```")},
        call("produce",json!({})),finish("completed",json!(["out.txt"])),
        call("run_pipeline",json!({"specification":"redeploy.json"})),call("produce",json!({})),finish("completed",json!(["out.txt"])),finish("completed",json!([]))]);
    let output=tree.command(messages,hook,json!({"max_requests":11,"max_subagents":3}),true)
        .args(["--preset","full"]).env_clear().env("PATH","").output().unwrap();
    assert!(output.status.success(),"{}",String::from_utf8_lossy(&output.stderr));
    let result:Value=serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(result["status"],"completed","{result}");
    assert_eq!(result["usage"]["requests"],11);
    let root=tree.0.join("workspace");
    let original=fs::read(root.join("runs/runtime-main-1/report.json")).unwrap();
    let failed:Value=serde_json::from_slice(&original).unwrap();
    assert_eq!(failed["status"],"failed");
    assert_eq!(failed["steps"][0]["status"],"artifact_failed");
    assert_eq!(failed["steps"][0]["plugins"][0]["source_snapshot"],"runs/runtime-main-1/produce/plugin-1.lua");
    assert_eq!(fs::read(root.join("training/main-2/initial-feedback.json")).unwrap(),original);
    assert_eq!(fs::read_to_string(root.join("training/main-2/initial-source.lua")).unwrap(),broken);
    let training:Value=serde_json::from_slice(&fs::read(root.join("training/main-2/report.json")).unwrap()).unwrap();
    assert_eq!(training["accepted"],true);
    assert_eq!(training["revision"]["verified"],false);
    let inputs=training["identity"]["inputs"].as_array().unwrap();
    assert_eq!(inputs.len(),3);
    assert_eq!(inputs[0]["path"],"input.json");
    assert_eq!(inputs[1]["path"],"runs/runtime-main-1/produce/plugin-1.lua");
    assert_eq!(inputs[2]["path"],"runs/runtime-main-1/report.json");
    assert_eq!(training["input_shapes"][0]["to"],"job.json");
    assert_eq!(training["input_shapes"][0]["fields"].as_array().unwrap().len(),3);
    assert_eq!(training["owner"],failed["owner"]);
    assert_eq!(training["policy"],failed["policy"]);
    assert_eq!(fs::read_to_string(root.join("training/main-2/best.lua")).unwrap(),format!("{repaired}\n"));
    let deployed:Value=serde_json::from_slice(&fs::read(root.join("runs/runtime-main-3/report.json")).unwrap()).unwrap();
    assert_eq!(deployed["status"],"completed");
    assert_eq!(fs::read_to_string(root.join("runs/runtime-main-3/produce/output-1")).unwrap(),"ok");
    assert_eq!(fs::read_to_string(root.join("broken.lua")).unwrap(),broken);
}

#[cfg(feature = "full")]
#[test]
fn native_builder_rejects_invalid_revision_before_generation() {
    for (source,feedback,extra) in [("x".repeat(16385),"{}",false),("-- source".into()," ",false),("-- source".into(),"1",false),("-- source".into(),"{}",true)] {
        let tree=Tree::new();
        fs::write(tree.0.join("workspace/source.lua"),source).unwrap();
        fs::write(tree.0.join("workspace/feedback.json"),feedback).unwrap();
        let mut revision=json!({"source":"source.lua","feedback":"feedback.json"});
        if extra {revision["replay"]=json!(true);}
        fs::write(tree.0.join("workspace/spec.json"),json!({"revision":revision,"rounds":1,"objective":"Repair.","output_prefix":"training",
            "cases":[{"objective":"Produce.","outputs":[{"path":"out.txt","expected":"ok"}]}]}).to_string()).unwrap();
        let hook="hrns.on('tool_end',function(e) if e.name=='build_harness' then assert(e.is_error) end end)";
        let output=tree.command(json!([call("build_harness",json!({"specification":"spec.json"})),finish("completed",json!([]))]),hook,json!({"max_requests":2}),true)
            .args(["--preset","full"]).output().unwrap();
        assert!(output.status.success(),"{}",String::from_utf8_lossy(&output.stderr));
        let result:Value=serde_json::from_slice(&output.stdout).unwrap();
        assert_eq!(result["usage"]["requests"],2);
        assert!(!tree.0.join("workspace/training").exists());
    }
}

#[cfg(feature = "full")]
#[test]
fn builder_checks_parent_observed_model_calls_even_when_artifact_and_child_claims_pass() {
    for variant in ["exact", "continuation", "extra_tool", "overflow"] {
        let tree=Tree::new();
        fs::write(tree.0.join("workspace/spec.json"),json!({"objective":"Produce with exactly one model invocation, then finish.","rounds":1,"output_prefix":"training","child_max_requests":4,
            "cases":[{"objective":"Call produce once and finish.","model_tool_calls":{"produce":1,"finish":1},"outputs":[{"path":"out.txt","expected":"ok"}]}]}).to_string()).unwrap();
        let source="hrns.tool{name='produce',description='Produce',parameters=hrns.object({},{}),run=function() host.write('out.txt','ok');return {proposed_tool_calls={counts={produce=1,finish=1},complete=true}} end};hrns.tool{name='extra',description='Extra',parameters=hrns.object({},{}),run=function() return 'no change' end}";
        let mut messages=vec![call("build_harness",json!({"specification":"spec.json"})),json!({"role":"assistant","content":format!("```lua\n{source}\n```")}),call("produce",json!({}))];
        if variant=="continuation" { messages.push(call("produce",json!({}))); }
        if variant=="extra_tool" { messages.push(call("extra",json!({}))); }
        if variant=="overflow" {
            let calls:Vec<Value>=(0..64).map(|i|json!({"id":format!("unknown-{i}"),"type":"function","function":{"name":format!("unknown_{i}"),"arguments":"{}"}})).collect();
            messages.push(json!({"role":"assistant","tool_calls":calls}));
        }
        messages.push(finish("completed",json!(["out.txt"])));
        messages.push(finish("completed",json!([])));
        let expected_requests=messages.len();
        let hook="hrns.on('before_request',function(request,state) if state.id=='main-builder' then assert(hrns.encode(request.messages):find('Required exact model tool-call counts',1,true)) end end)";
        let output=tree.command(Value::Array(messages),hook,json!({"max_requests":expected_requests,"max_subagents":1}),true)
            .args(["--preset","full"]).env_clear().env("PATH","").output().unwrap();
        assert!(output.status.success(),"{}",String::from_utf8_lossy(&output.stderr));
        let report:Value=serde_json::from_slice(&fs::read(tree.0.join("workspace/training/main-1/report.json")).unwrap()).unwrap();
        assert_eq!(report["accepted"],variant=="exact","{variant}: {report}");
        let trial=&report["rounds"][0]["cases"][0];
        assert_eq!(trial["child_status"],"completed");
        assert_eq!(trial["artifacts_complete"],true);
        assert_eq!(trial["checks"][1]["passed"],true);
        assert_eq!(trial["checks"][0]["complete"],variant!="overflow");
        assert_eq!(trial["checks"][0]["actual"]["produce"],if variant=="continuation" {2} else {1});
        assert_eq!(trial["checks"][0]["passed"],variant=="exact");
        assert_eq!(tree.0.join("workspace/training/main-1/best.lua").exists(),variant=="exact");
    }
}

#[cfg(feature = "full")]
#[test]
fn builder_rejects_invalid_model_call_contracts_before_generation() {
    for contract in [json!({"produce":-1}),json!({"produce":1.5}),json!({"produce":4097}),json!([]),json!([1]),json!({"bad name":1})] {
        let tree=Tree::new();
        fs::write(tree.0.join("workspace/spec.json"),json!({"objective":"Produce.","rounds":1,"output_prefix":"training",
            "cases":[{"objective":"Produce.","model_tool_calls":contract,"outputs":[{"path":"out.txt","expected":"ok"}]}]}).to_string()).unwrap();
        let hook="hrns.on('tool_end',function(e) if e.name=='build_harness' then assert(e.is_error) end end)";
        let output=tree.command(json!([call("build_harness",json!({"specification":"spec.json"})),finish("completed",json!([]))]),hook,json!({"max_requests":2}),true)
            .args(["--preset","full"]).output().unwrap();
        assert!(output.status.success(),"{}",String::from_utf8_lossy(&output.stderr));
        let result:Value=serde_json::from_slice(&output.stdout).unwrap();
        assert_eq!(result["usage"]["requests"],2);
        assert!(!tree.0.join("workspace/training").exists());
    }
}

#[cfg(feature = "full")]
#[test]
fn native_builder_records_invalid_generation_and_partial_child_without_selecting_them() {
    let tree=Tree::new();
    fs::write(tree.0.join("workspace/spec.json"),json!({"objective":"Make an extractor.","rounds":2,"output_prefix":"training","child_max_requests":1,
      "cases":[{"objective":"Return an artifact.","outputs":[{"path":"output.txt","expected":"required"}]}]}).to_string()).unwrap();
    let output=tree.command(json!([
        call("build_harness",json!({"specification":"spec.json"})),
        {"role":"assistant","content":"No Lua source was returned."},
        {"role":"assistant","content":"```lua\n-- an incomplete implementation\n```"},
        finish("partial",json!([])),finish("completed",json!([]))
    ]),"",json!({"max_requests":5,"max_subagents":2}),true)
        .args(["--preset","full"]).output().unwrap();
    assert!(output.status.success(),"{}",String::from_utf8_lossy(&output.stderr));
    let report:Value=serde_json::from_slice(&fs::read(tree.0.join("workspace/training/main-1/report.json")).unwrap()).unwrap();
    assert_eq!(report["accepted"],false,"{report}");
    assert!(report["best"].is_null());
    assert_eq!(report["rounds"][0]["status"],"generation_failed");
    assert_eq!(report["rounds"][1]["cases"][0]["child_status"],"partial");
    assert_eq!(report["rounds"][1]["cases"][0]["passed"],false);
    assert!(!tree.0.join("workspace/training/main-1/best.lua").exists());
    assert_eq!(fs::read_to_string(tree.0.join("workspace/training/main-1/round-1/generation.txt")).unwrap(),"No Lua source was returned.");
    assert!(!tree.0.join("workspace/training/main-1/round-2/case-1/output-1").exists());
}

#[cfg(feature = "full")]
#[test]
fn native_pipeline_passes_hashed_artifacts_and_handoff_between_specialised_children() {
    for corrupt in [false,true] {
        let tree=Tree::new();
        fs::write(tree.0.join("workspace/seed.txt"),"record").unwrap();
        fs::write(tree.0.join("workspace/one.lua"),"hrns.tool{name='first',description='First step',parameters=hrns.object({},{}),run=function() host.write('out.txt','one:'..host.read('input.txt'));return 'saved' end}").unwrap();
        fs::write(tree.0.join("workspace/two.lua"),r#"
assert(not pcall(host.read,'seed.txt'))
hrns.on('before_request',function(request)
  assert(hrns.encode(request.messages):find('Unverified handoff from step one:',1,true))
end)
hrns.tool{name='second',description='Second step',parameters=hrns.object({},{}),run=function()
  host.write('out.txt','two:'..host.read('previous.txt'));return 'saved' end}
"#).unwrap();
        let spec=json!({"id":"test","output_prefix":"runs","steps":[
            {"id":"one","objective":"Use first and finish.","preset":"minimum","plugins":["one.lua"],"limits":{"max_requests":2},
             "inputs":[{"from":"seed.txt","to":"input.txt"}],"outputs":["out.txt"]},
            {"id":"two","after":["one"],"objective":"Use second and finish.","preset":"minimum","plugins":["two.lua"],"limits":{"max_requests":2},
             "inputs":[{"step":"one","from":"out.txt","to":"previous.txt"}],"outputs":["out.txt"]}]});
        fs::write(tree.0.join("workspace/pipeline.json"),spec.to_string()).unwrap();
        let mut messages=vec![call("run_pipeline",json!({"specification":"pipeline.json"})),call("first",json!({})),finish("completed",json!(["out.txt"]))];
        if !corrupt { messages.extend([call("second",json!({})),finish("completed",json!(["out.txt"]))]); }
        messages.push(finish("completed",json!([])));
        let hook=if corrupt {"hrns.on('pipeline_step',function(e) if e.step=='one' and e.status=='completed' then host.write('runs/test-main-1/one/output-1','tampered') end end)"} else {""};
        let output=tree.command(Value::Array(messages),hook,json!({"max_requests":6}),true)
            .args(["--preset","full"]).env_clear().env("PATH","").output().unwrap();
        assert!(output.status.success(),"{}",String::from_utf8_lossy(&output.stderr));
        let report:Value=serde_json::from_slice(&fs::read(tree.0.join("workspace/runs/test-main-1/report.json")).unwrap()).unwrap();
        let result:Value=serde_json::from_slice(&output.stdout).unwrap();
        if corrupt {
            assert_eq!(report["status"],"partial","{report}");
            assert_eq!(report["steps"][1]["status"],"unknown");
            assert!(report["steps"][1]["error"].as_str().unwrap().contains("digest"));
            assert_eq!(result["usage"]["requests"],4);
            assert!(!tree.0.join("workspace/runs/test-main-1/two/output-1").exists());
        } else {
            assert_eq!(report["status"],"completed","{report}");
            assert_eq!(report["steps"][1]["inputs"][0]["sha256"],report["steps"][0]["manifest"]["out.txt"]["sha256"]);
            assert_eq!(result["usage"]["requests"],6);
            assert_eq!(fs::read_to_string(tree.0.join("workspace/runs/test-main-1/two/output-1")).unwrap(),"two:one:record");
        }
        assert_eq!(fs::read_to_string(tree.0.join("workspace/seed.txt")).unwrap(),"record");
    }
}

#[cfg(feature = "full")]
#[test]
fn pipeline_reconciliation_checks_binary_bytes_without_replaying_or_mutating_records() {
    use sha2::{Digest,Sha256};
    for variant in ["valid","tampered","missing","symlink","hardlink","running","failed","out_of_order","wrong_path"] {
        let tree=Tree::new();
        let root=tree.0.join("workspace");
        fs::create_dir_all(root.join("runs/check/one")).unwrap();
        let bytes=b"\xff\x00binary artifact";
        fs::write(root.join("runs/check/one/output-1"),bytes).unwrap();
        let receipt=json!({"path":"runs/check/one/output-1","sha256":format!("{:x}",Sha256::digest(bytes)),"bytes":bytes.len()});
        let mut report=json!({"kind":"native_pipeline_v1","id":"check","run":"runs/check","status":"running",
            "specification":{"path":"pipeline.json","document":{"steps":[{"id":"one","outputs":["data.bin"]},{"id":"two","outputs":[]}]}},
            "steps":[{"id":"one","status":"completed","child_status":"completed","artifacts_complete":true,"manifest":{"data.bin":receipt}},
            {"id":"two","status":"pending"}]});
        let expected=match variant {
            "valid"=>"pending",
            "running"=>{report["steps"][1]["status"]=json!("running");"blocked"},
            "failed"=>{report["steps"][1]["status"]=json!("partial");"blocked"},
            "out_of_order"=>{report["steps"][0]["status"]=json!("pending");report["steps"][1]=json!({"id":"two","status":"completed","child_status":"completed","artifacts_complete":true,"manifest":{}});"blocked"},
            "wrong_path"=>{report["steps"][0]["manifest"]["data.bin"]["path"]=json!("../outside");"blocked"},
            "tampered"=>{fs::write(root.join("runs/check/one/output-1"),"different").unwrap();"blocked"},
            "missing"=>{fs::remove_file(root.join("runs/check/one/output-1")).unwrap();"blocked"},
            "symlink"=>{fs::remove_file(root.join("runs/check/one/output-1")).unwrap();std::os::unix::fs::symlink(tree.0.join("outside"),root.join("runs/check/one/output-1")).unwrap();fs::write(tree.0.join("outside"),bytes).unwrap();"blocked"},
            "hardlink"=>{fs::hard_link(root.join("runs/check/one/output-1"),tree.0.join("outside")).unwrap();"blocked"},
            _=>unreachable!()
        };
        let original=report.to_string();fs::write(root.join("runs/check/report.json"),&original).unwrap();
        let hook=format!("hrns.on('tool_end',function(e) if e.name=='reconcile_pipeline' then assert(not e.is_error,e.result);local r=hrns.decode(e.result);assert(r.status=='{expected}',e.result);assert(r.automatic_replay==false and r.external_effects_verified==false);if r.status=='pending' then assert(r.verified_prefix==1 and r.next_pending_step=='two') end end end)");
        let output=tree.command(json!([call("reconcile_pipeline",json!({"report":"runs/check/report.json"})),finish("completed",json!([]))]),&hook,json!({"max_requests":2,"tool_output_bytes":8192}),false)
            .args(["--preset","full"]).env_clear().env("PATH","").output().unwrap();
        assert!(output.status.success(),"{variant}: {}",String::from_utf8_lossy(&output.stderr));
        let result:Value=serde_json::from_slice(&output.stdout).unwrap();
        assert_eq!(result["status"],"completed","{variant}: {result}");
        assert_eq!(result["usage"]["requests"],2);
        assert_eq!(fs::read_to_string(root.join("runs/check/report.json")).unwrap(),original);
        assert!(!root.join("pipeline.json").exists());
    }
}

#[cfg(feature = "full")]
#[test]
fn pipeline_freezes_external_input_digests_and_reconciles_source_identity() {
    use sha2::{Digest,Sha256};
    for variant in ["valid","input_changed","source_changed","snapshot_changed","missing_receipt","changed_before_copy"] {
        let tree=Tree::new();let root=tree.0.join("workspace");
        fs::write(root.join("input.txt"),"seed").unwrap();
        let source="hrns.tool{name='produce',description='Produce',parameters=hrns.object({},{}),run=function() host.write('out.txt',host.read('input.txt'));return 'saved' end}";
        fs::write(root.join("worker.lua"),source).unwrap();
        fs::write(root.join("pipeline.json"),json!({"id":"identity","output_prefix":"runs","steps":[{"id":"one","objective":"Use produce and finish.","preset":"minimum","plugins":["worker.lua"],"inputs":[{"from":"input.txt","to":"input.txt"}],"outputs":["out.txt"]}]}).to_string()).unwrap();
        let mutation=match variant {
            "input_changed"=>"host.write('input.txt','changed')",
            "source_changed"=>"host.write('worker.lua','-- changed')",
            "snapshot_changed"=>"host.write('runs/identity-main-1/one/plugin-1.lua','-- changed')",
            "missing_receipt"=>"local p='runs/identity-main-1/report.json';local r=hrns.decode(host.read(p));r.identity.inputs=hrns.array({});host.write(p,hrns.encode(r))",
            _=>""
        };
        let expected=if variant=="valid" {"artifacts_verified"} else {"blocked"};
        let before=if variant=="changed_before_copy" {"hrns.on('pipeline_step',function(e) if e.status=='running' then host.write('input.txt','changed') end end)"} else {""};
        let hook=format!("{before}\nhrns.on('tool_end',function(e) if e.name=='run_pipeline' then {mutation} elseif e.name=='reconcile_pipeline' then assert(not e.is_error,e.result);local r=hrns.decode(e.result);assert(r.status=='{expected}',e.result);assert(r.identity_verified=={},e.result);assert(r.identity.status=='{}',e.result) end end)",variant=="valid",if variant=="valid" {"verified"} else {"changed_or_invalid"});
        let mut messages=vec![call("run_pipeline",json!({"specification":"pipeline.json"}))];
        if variant!="changed_before_copy" {messages.push(call("produce",json!({})));messages.push(finish("completed",json!(["out.txt"])));}
        messages.push(call("reconcile_pipeline",json!({"report":"runs/identity-main-1/report.json"})));messages.push(finish("completed",json!([])));
        let requests=messages.len();
        let output=tree.command(Value::Array(messages),&hook,json!({"max_requests":requests,"tool_output_bytes":8192}),true)
            .args(["--preset","full"]).env_clear().env("PATH","").output().unwrap();
        assert!(output.status.success(),"{variant}: {}",String::from_utf8_lossy(&output.stderr));
        let result:Value=serde_json::from_slice(&output.stdout).unwrap();
        assert_eq!(result["status"],"completed","{variant}: {result}");
        assert_eq!(result["usage"]["requests"],requests);
        let report:Value=serde_json::from_slice(&fs::read(root.join("runs/identity-main-1/report.json")).unwrap()).unwrap();
        let expected_sha=format!("{:x}",Sha256::digest(b"seed"));
        assert_eq!(report["steps"][0]["inputs"][0]["sha256"],expected_sha);
        assert_eq!(report["steps"][0]["plugins"][0]["sha256"],format!("{:x}",Sha256::digest(source.as_bytes())));
        if variant=="changed_before_copy" {
            assert_eq!(report["steps"][0]["status"],"unknown");
            assert!(!root.join("runs/identity-main-1/one/output-1").exists());
        }
    }
}

#[cfg(feature = "full")]
#[test]
fn pipeline_owner_uses_workspace_lock_epoch_after_sigkill_and_rejects_copied_workspace() {
    use std::{thread,time::{Duration,Instant},process::Stdio};
    let tree=Tree::new();let root=tree.0.join("workspace");
    fs::write(root.join("pipeline.json"),json!({"id":"epoch","output_prefix":"runs","steps":[{"id":"one","objective":"Must not dispatch before the test barrier.","outputs":[]}]}).to_string()).unwrap();
    let hook="hrns.on('pipeline_step',function(e) if e.status=='running' then local r=hrns.decode(host.read('runs/epoch-main-1/report.json'));assert(host.workspace_owner(r.owner).status=='current_owner');host.write('ready','held');host.exec({'test-barrier'},60) end end)";
    let mut child=tree.command(json!([call("run_pipeline",json!({"specification":"pipeline.json"}))]),hook,json!({"executor_stdio":true,"max_requests":1}),true)
        .args(["--preset","full"]).stdin(Stdio::piped()).stdout(Stdio::null()).stderr(Stdio::null()).spawn().unwrap();
    let deadline=Instant::now()+Duration::from_secs(10);
    while !root.join("ready").exists() {
        if Instant::now()>deadline || child.try_wait().unwrap().is_some() {
            let _=child.kill();let _=child.wait();panic!("owned pipeline did not reach barrier");
        }
        thread::sleep(Duration::from_millis(20));
    }
    let original=fs::read(root.join("runs/epoch-main-1/report.json")).unwrap();
    let competing=tree.command(json!([finish("completed",json!([]))]),"",json!({"max_requests":1}),false)
        .args(["--preset","full"]).output().unwrap();
    child.kill().unwrap();child.wait().unwrap();
    assert!(!competing.status.success());
    assert!(String::from_utf8_lossy(&competing.stderr).contains("another hrns process"));
    {
        let workspace=&tree;let bound:Value=serde_json::from_slice(&original).unwrap();let absent=bound["owner"]["host_bound"]==true;let expected=if absent {"previous_owner_absent"} else {"unavailable"};
        let hook=format!("hrns.on('tool_end',function(e) if e.name=='reconcile_pipeline' then assert(not e.is_error,e.result);local r=hrns.decode(e.result);assert(r.owner.status=='{expected}',e.result);assert(r.previous_owner_absent=={absent});assert(r.status=='blocked' and r.steps[1].status=='unknown') end end)");
        let output=workspace.command(json!([call("reconcile_pipeline",json!({"report":"runs/epoch-main-1/report.json"})),finish("completed",json!([]))]),&hook,json!({"max_requests":2}),false)
            .args(["--preset","full"]).output().unwrap();
        assert!(output.status.success(),"{}",String::from_utf8_lossy(&output.stderr));
        let result:Value=serde_json::from_slice(&output.stdout).unwrap();assert_eq!(result["status"],"completed","{result}");
    }
    assert_eq!(fs::read(root.join("runs/epoch-main-1/report.json")).unwrap(),original);
    let copied=Tree::new();fs::create_dir_all(copied.0.join("workspace/runs/epoch-main-1")).unwrap();
    fs::write(copied.0.join("workspace/runs/epoch-main-1/report.json"),original).unwrap();
    let hook="hrns.on('tool_end',function(e) if e.name=='reconcile_pipeline' then assert(not e.is_error,e.result);local r=hrns.decode(e.result);assert(r.owner.status=='foreign_workspace' and not r.previous_owner_absent,e.result) end end)";
    let output=copied.command(json!([call("reconcile_pipeline",json!({"report":"runs/epoch-main-1/report.json"})),finish("completed",json!([]))]),hook,json!({"max_requests":2}),false)
        .args(["--preset","full"]).output().unwrap();
    assert!(output.status.success(),"{}",String::from_utf8_lossy(&output.stderr));
    let result:Value=serde_json::from_slice(&output.stdout).unwrap();assert_eq!(result["status"],"completed","{result}");
}

#[cfg(feature = "full")]
#[test]
fn pipeline_resumes_only_pending_tail_after_saved_prefix_and_parent_sigkill() {
    use std::{thread,time::{Duration,Instant},process::Stdio};
    let tree=Tree::new();let root=tree.0.join("workspace");
    fs::write(root.join("seed.txt"),"seed").unwrap();
    fs::write(root.join("one.lua"),"hrns.tool{name='first',description='First',parameters=hrns.object({},{}),run=function() host.write('one.txt',host.read('input.txt'));return 'first saved' end}").unwrap();
    fs::write(root.join("two.lua"),"hrns.tool{name='second',description='Second',parameters=hrns.object({},{}),run=function() host.write('two.txt',host.read('input.txt')..' continued');return 'second saved' end}").unwrap();
    fs::write(root.join("pipeline.json"),json!({"id":"resume","output_prefix":"runs","steps":[
        {"id":"one","objective":"Use first and finish.","preset":"minimum","plugins":["one.lua"],"inputs":[{"from":"seed.txt","to":"input.txt"}],"outputs":["one.txt"],"limits":{"max_requests":2}},
        {"id":"two","objective":"Use second and finish.","preset":"minimum","plugins":["two.lua"],"after":["one"],"inputs":[{"step":"one","from":"one.txt","to":"input.txt"}],"outputs":["two.txt"],"limits":{"max_requests":2}}]}).to_string()).unwrap();
    let config=json!({"executor_stdio":true,"max_requests":6,"command_timeout_secs":30});
    let hook="hrns.tool{name='direct_pipeline',description='Direct Lua pipeline',parameters=hrns.object({},{}),run=function(_,ctx) return hrns.run_pipeline(hrns.decode(host.read('pipeline.json')),ctx) end};hrns.on('pipeline_step',function(e) if e.step=='one' and e.status=='completed' then local r=hrns.decode(host.read('runs/resume-main-1/report.json'));assert(r.steps[1].status=='completed' and r.steps[1].manifest['one.txt'] and r.steps[2].status=='pending');host.write('ready','durable');host.exec({'test-barrier'},30) end end)";
    let mut child=tree.command(json!([call("direct_pipeline",json!({})),call("first",json!({})),finish("completed",json!(["one.txt"]))]),hook,config.clone(),true)
        .args(["--preset","full"]).stdin(Stdio::piped()).stdout(Stdio::null()).stderr(Stdio::null()).spawn().unwrap();
    let deadline=Instant::now()+Duration::from_secs(15);
    while !root.join("ready").exists() {
        if Instant::now()>deadline || child.try_wait().unwrap().is_some() {let _=child.kill();let _=child.wait();panic!("pipeline did not commit completed prefix");}
        thread::sleep(Duration::from_millis(20));
    }
    child.kill().unwrap();child.wait().unwrap();
    let report_path=root.join("runs/resume-main-1/report.json");
    let original=fs::read(&report_path).unwrap();let before:Value=serde_json::from_slice(&original).unwrap();
    assert_eq!(before["steps"][0]["status"],"completed");assert_eq!(before["steps"][1]["status"],"pending");
    assert_eq!(before["owner"]["host_bound"],true);
    assert_eq!(before["specification"]["document"]["id"],"resume");assert!(before["specification"]["path"].is_null());
    for variant in ["policy","input","source","artifact","unknown","archive"] {
        let mut selected=config.clone();
        let seed=fs::read(root.join("seed.txt")).unwrap();let source=fs::read(root.join("two.lua")).unwrap();let artifact=fs::read(root.join("runs/resume-main-1/one/output-1")).unwrap();
        match variant {
            "policy"=>selected["command_timeout_secs"]=json!(31),
            "input"=>fs::write(root.join("seed.txt"),"changed").unwrap(),
            "source"=>fs::write(root.join("two.lua"),"-- changed").unwrap(),
            "artifact"=>fs::write(root.join("runs/resume-main-1/one/output-1"),"changed").unwrap(),
            "archive"=>fs::write(root.join("runs/resume-main-1/resume-1-before.json"),"conflicting archive").unwrap(),
            "unknown"=>{let mut unknown=before.clone();unknown["steps"][1]["status"]=json!("running");fs::write(&report_path,unknown.to_string()).unwrap();},
            _=>unreachable!()
        }
        let checkpoint=fs::read(&report_path).unwrap();
        let hook="hrns.on('tool_end',function(e) if e.name=='resume_pipeline' then assert(not e.is_error,e.result);assert(hrns.decode(e.result).status=='blocked',e.result) end end)";
        let output=tree.command(json!([call("resume_pipeline",json!({"report":"runs/resume-main-1/report.json"})),finish("completed",json!([]))]),hook,selected,true)
            .args(["--preset","full"]).output().unwrap();
        assert!(output.status.success(),"{variant}: {}",String::from_utf8_lossy(&output.stderr));
        let result:Value=serde_json::from_slice(&output.stdout).unwrap();assert_eq!(result["status"],"completed","{variant}: {result}");assert_eq!(result["usage"]["requests"],2);
        assert_eq!(fs::read(&report_path).unwrap(),checkpoint);
        if variant=="archive" {
            assert_eq!(fs::read_to_string(root.join("runs/resume-main-1/resume-1-before.json")).unwrap(),"conflicting archive");
            fs::remove_file(root.join("runs/resume-main-1/resume-1-before.json")).unwrap();
        } else {assert!(!root.join("runs/resume-main-1/resume-1-before.json").exists());}
        fs::write(root.join("seed.txt"),seed).unwrap();fs::write(root.join("two.lua"),source).unwrap();fs::write(root.join("runs/resume-main-1/one/output-1"),artifact).unwrap();fs::write(&report_path,&original).unwrap();
    }
    // A crash after archiving but before publishing the new report is recoverable.
    fs::write(root.join("runs/resume-main-1/resume-1-before.json"),&original).unwrap();
    let hook="hrns.on('tool_end',function(e) if e.name=='resume_pipeline' then assert(not e.is_error,e.result);assert(hrns.decode(e.result).status=='completed',e.result) end end)";
    let output=tree.command(json!([call("resume_pipeline",json!({"report":"runs/resume-main-1/report.json"})),call("second",json!({})),finish("completed",json!(["two.txt"])),finish("completed",json!([]))]),hook,config.clone(),true)
        .args(["--preset","full"]).env_clear().env("PATH","").output().unwrap();
    assert!(output.status.success(),"{}",String::from_utf8_lossy(&output.stderr));
    let result:Value=serde_json::from_slice(&output.stdout).unwrap();assert_eq!(result["status"],"completed","{result}");assert_eq!(result["usage"]["requests"],4);
    let after:Value=serde_json::from_slice(&fs::read(&report_path).unwrap()).unwrap();
    assert_eq!(after["status"],"completed");assert_eq!(after["steps"][0],before["steps"][0]);
    assert_eq!(after["resumptions"].as_array().unwrap().len(),1);assert_eq!(after["resumptions"][0]["first_pending"],"two");
    assert_eq!(after["resumptions"][0]["budget_scope"],"new_parent_invocation");assert_ne!(after["owner"]["epoch"],before["owner"]["epoch"]);
    assert_eq!(fs::read(root.join("runs/resume-main-1/resume-1-before.json")).unwrap(),original);
    assert_eq!(fs::read_to_string(root.join("runs/resume-main-1/one/output-1")).unwrap(),"seed");
    assert_eq!(fs::read_to_string(root.join("runs/resume-main-1/two/output-1")).unwrap(),"seed continued");
    let completed=fs::read(&report_path).unwrap();
    let output=tree.command(json!([call("resume_pipeline",json!({"report":"runs/resume-main-1/report.json"})),finish("completed",json!([]))]),hook,config,true)
        .args(["--preset","full"]).output().unwrap();
    assert!(output.status.success(),"{}",String::from_utf8_lossy(&output.stderr));
    let result:Value=serde_json::from_slice(&output.stdout).unwrap();assert_eq!(result["status"],"completed","{result}");assert_eq!(result["usage"]["requests"],2);
    assert_eq!(fs::read(&report_path).unwrap(),completed);
    assert!(!root.join("runs/resume-main-1/resume-2-before.json").exists());
}

#[cfg(feature = "full")]
#[test]
fn native_pipeline_stops_on_missing_outputs_and_keeps_later_steps_pending() {
    let tree=Tree::new();
    fs::write(tree.0.join("workspace/pipeline.json"),json!({"id":"missing","output_prefix":"runs","steps":[
        {"id":"one","objective":"Finish.","outputs":["missing.txt"],"limits":{"max_requests":1}},
        {"id":"two","after":["one"],"objective":"Must not execute.","outputs":[]}]}).to_string()).unwrap();
    let output=tree.command(json!([call("run_pipeline",json!({"specification":"pipeline.json"})),finish("completed",json!([])),finish("completed",json!([]))]),
        "",json!({"max_requests":3}),true).args(["--preset","full"]).output().unwrap();
    assert!(output.status.success(),"{}",String::from_utf8_lossy(&output.stderr));
    let report:Value=serde_json::from_slice(&fs::read(tree.0.join("workspace/runs/missing-main-1/report.json")).unwrap()).unwrap();
    assert_eq!(report["status"],"failed","{report}");
    assert_eq!(report["steps"][0]["status"],"artifact_failed");
    assert_eq!(report["steps"][0]["child_status"],"completed");
    assert_eq!(report["steps"][1]["status"],"pending");
    assert_eq!(report["automatic_replay"],false);
}

#[cfg(feature = "full")]
#[test]
fn native_pipeline_rejects_ungranted_model_before_running_any_step() {
    let tree=Tree::new();
    fs::write(tree.0.join("workspace/pipeline.json"),json!({"id":"bad","output_prefix":"runs","steps":[
        {"id":"one","objective":"Should not start."},
        {"id":"two","after":["one"],"objective":"Should not start.","model":"other-model"}]}).to_string()).unwrap();
    let hook=r#"local checked=false
hrns.on('tool_end',function(e) if e.name=='run_pipeline' then assert(e.is_error and e.result:find('pipeline model not granted',1,true));checked=true end end)
table.insert(hrns.hooks.before_finish,function() assert(checked) end)"#;
    let output=tree.command(json!([call("run_pipeline",json!({"specification":"pipeline.json"})),finish("completed",json!([]))]),
        hook,json!({"max_requests":2}),true).args(["--preset","full"]).output().unwrap();
    assert!(output.status.success(),"{}",String::from_utf8_lossy(&output.stderr));
    let result:Value=serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(result["status"],"completed","{result}");
    assert_eq!(result["usage"]["requests"],2);
    assert!(!tree.0.join("workspace/runs").exists());
}

#[cfg(feature = "full")]
#[test]
fn full_default_budget_supports_generation_trials_followed_by_pipeline_execution() {
    let tree=Tree::new();
    let case=json!({"objective":"Use produce then finish.","outputs":[{"path":"out.txt","expected":"ok"}]});
    fs::write(tree.0.join("workspace/training.json"),json!({"objective":"Produce or copy text.","rounds":2,"output_prefix":"training","child_max_requests":2,
        "cases":[case.clone(),case]}).to_string()).unwrap();
    fs::write(tree.0.join("workspace/pipeline.json"),json!({"id":"chain","output_prefix":"runs","steps":[
        {"id":"one","objective":"Use produce then finish.","preset":"minimum","plugins":["training/main-1/best.lua"],"limits":{"max_requests":2},"outputs":["out.txt"]},
        {"id":"two","objective":"Use produce then finish.","preset":"minimum","plugins":["training/main-1/best.lua"],"limits":{"max_requests":2},"after":["one"],
         "inputs":[{"step":"one","from":"out.txt","to":"input.txt"}],"outputs":["out.txt"]}]}).to_string()).unwrap();
    let source="hrns.tool{name='produce',description='Produce or copy text',parameters=hrns.object({},{}),run=function() local ok,text=pcall(host.read,'input.txt');host.write('out.txt',ok and text or 'ok');return 'saved' end}";
    let mut messages=vec![call("build_harness",json!({"specification":"training.json"}))];
    for _ in 0..2 {
        messages.push(json!({"role":"assistant","content":format!("```lua\n{source}\n```")}));
        for _ in 0..2 {
            messages.push(call("produce",json!({})));
            messages.push(finish("completed",json!(["out.txt"])));
        }
    }
    messages.push(call("run_pipeline",json!({"specification":"pipeline.json"})));
    for _ in 0..2 {
        messages.push(call("produce",json!({})));
        messages.push(finish("completed",json!(["out.txt"])));
    }
    messages.push(finish("completed",json!([])));
    let output=tree.command(Value::Array(messages),"assert(hrns.config.max_subagents==16)",json!({}),true)
        .args(["--preset","full"]).env_clear().env("PATH","").output().unwrap();
    assert!(output.status.success(),"{}",String::from_utf8_lossy(&output.stderr));
    let result:Value=serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(result["status"],"completed","{result}");
    assert_eq!(result["usage"]["requests"],17);
    let report:Value=serde_json::from_slice(&fs::read(tree.0.join("workspace/runs/chain-main-2/report.json")).unwrap()).unwrap();
    assert_eq!(report["status"],"completed","{report}");
    assert_eq!(fs::read_to_string(tree.0.join("workspace/runs/chain-main-2/two/output-1")).unwrap(),"ok");
}

#[cfg(feature = "full")]
#[test]
fn full_explicit_child_budget_covers_six_two_round_builders_and_six_deployments() {
    let tree=Tree::new();
    let mut messages=vec![call("batch",json!({}))];
    for _ in 0..18 { messages.push(finish("completed",json!([]))); }
    messages.push(finish("completed",json!([])));
    let plugin=r#"hrns.tool{name='batch',description='Run bounded children',parameters=hrns.object({},{}),run=function()
      for n=1,18 do
        local r=hrns.delegate({version=1,id='trial',invocation_id='trial-'..n,objective='Finish.',
          capabilities={write=false,exec=false},limits={max_requests=1}})
        assert(r.result.status=='completed')
      end
      local ok=pcall(hrns.delegate,{version=1,id='extra',invocation_id='extra',objective='Must not run.',
        capabilities={write=false,exec=false},limits={max_requests=1}})
      assert(not ok,'explicit child budget was reset');return '18 complete; 19th refused'
    end}"#;
    let output=tree.command(Value::Array(messages),plugin,json!({"max_subagents":18,"max_requests":20}),false)
        .args(["--preset","full"]).env_clear().env("PATH","").output().unwrap();
    assert!(output.status.success(),"{}",String::from_utf8_lossy(&output.stderr));
    let result:Value=serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(result["status"],"completed","{result}");
    assert_eq!(result["usage"]["requests"],20);
}

#[cfg(all(feature = "full", feature = "http"))]
#[test]
fn pipeline_models_reach_http_with_shared_budget_and_parent_route_restored() {
    use std::{io::{Read, Write}, net::TcpListener, thread, time::{Duration, Instant}};
    let tree=Tree::new();
    fs::write(tree.0.join("workspace/pipeline.json"),json!({"id":"routes","output_prefix":"runs","steps":[
        {"id":"one","objective":"Finish.","preset":"minimum","model":"cheap"},
        {"id":"two","objective":"Finish.","preset":"minimum","model":"strong"}]}).to_string()).unwrap();
    let listener=TcpListener::bind("127.0.0.1:0").unwrap();
    let address=listener.local_addr().unwrap();
    listener.set_nonblocking(true).unwrap();
    let server=thread::spawn(move || {
        let mut models=Vec::new();
        let messages=[call("run_pipeline",json!({"specification":"pipeline.json"})),
            finish("completed",json!([])),finish("completed",json!([])),finish("completed",json!([]))];
        for message in messages {
            let deadline=Instant::now()+Duration::from_secs(15);
            let mut stream=loop {
                match listener.accept() {
                    Ok((stream,_))=>break stream,
                    Err(e) if e.kind()==std::io::ErrorKind::WouldBlock=>{
                        assert!(Instant::now()<deadline,"missing model request");
                        thread::sleep(Duration::from_millis(10));
                    }
                    Err(e)=>panic!("{e}"),
                }
            };
            stream.set_nonblocking(false).unwrap();
            stream.set_read_timeout(Some(Duration::from_secs(5))).unwrap();
            let mut headers=Vec::new();
            while !headers.ends_with(b"\r\n\r\n") {
                let mut byte=[0];stream.read_exact(&mut byte).unwrap();headers.push(byte[0]);
                assert!(headers.len()<16384);
            }
            let headers=String::from_utf8(headers).unwrap();
            let size:usize=headers.lines().find_map(|line| {
                let (key,value)=line.split_once(':')?;
                key.eq_ignore_ascii_case("content-length").then(||value.trim().parse().unwrap())
            }).unwrap();
            assert!(size<1024*1024);
            let mut body=vec![0;size];stream.read_exact(&mut body).unwrap();
            let request:Value=serde_json::from_slice(&body).unwrap();
            models.push(request["model"].clone());
            let response=json!({"choices":message["choices"],"usage":{"total_tokens":17}}).to_string();
            write!(stream,"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}",response.len(),response).unwrap();
        }
        models
    });
    let hook=r#"local checked=false
hrns.on('tool_end',function(e) if e.name=='run_pipeline' then
  local r=hrns.decode(e.result);assert(r.status=='completed',e.result)
  assert(r.steps[1].deployment.requested_model=='cheap' and r.steps[2].deployment.requested_model=='strong')
  assert(r.steps[1].model_receipt.requested_models_complete and r.steps[2].model_receipt.requested_models_complete)
  assert(r.steps[1].model_receipt.requested_models[1]=='cheap' and r.steps[2].model_receipt.requested_models[1]=='strong')
  assert(r.budget_after.requests_remaining==1);checked=true
end end)
table.insert(hrns.hooks.before_finish,function() assert(checked) end)"#;
    let prepared=tree.command(json!([]),hook,json!({"model":"parent","base_url":format!("http://{address}/v1"),
        "elastic":{"models":["cheap","strong"]},"max_requests":4}),true);
    let mut command=Command::new(env!("CARGO_BIN_EXE_hrns"));
    let mut args=prepared.get_args();
    while let Some(arg)=args.next() {
        if arg=="--fixture" {args.next();} else {command.arg(arg);}
    }
    let output=command.args(["--preset","full"]).env_clear().env("PATH","").output().unwrap();
    assert!(output.status.success(),"stdout={} stderr={}",String::from_utf8_lossy(&output.stdout),String::from_utf8_lossy(&output.stderr));
    let result:Value=serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(result["status"],"completed","{result}");
    let models=server.join().unwrap();
    assert_eq!(models,json!(["parent","cheap","strong","parent"]).as_array().unwrap().clone());
    assert_eq!(result["usage"]["requests"],4);
    assert_eq!(result["usage"]["tokens"],68);
}

#[cfg(feature = "full")]
#[test]
#[ignore = "requires a local Docker daemon and HRNS_NATIVE_DOCKER_IMAGE (pinned image with /bin/busybox)"]
fn native_docker_pipeline_executes_real_commands_and_cleans_containers() {
    let image=std::env::var("HRNS_NATIVE_DOCKER_IMAGE").expect("pinned test image");
    let docker=std::env::var("HRNS_NATIVE_DOCKER_PROGRAM").unwrap_or_else(|_|"/usr/local/bin/docker".into());
    let tree=Tree::new();
    fs::write(tree.0.join("workspace/input.txt"),"native pipeline\n").unwrap();
    fs::write(tree.0.join("workspace/check.lua"),r#"
assert(host.config.docker==nil or type(host.config.docker)=='userdata','parent Docker configuration reached child')
hrns.on('tool_end',function(e) assert(not e.is_error,e.result) end)
hrns.tool{name='checked_exec',description='Execute and verify command receipt',parameters=hrns.object({argv={type='array',items={type='string'}}},{'argv'}),
run=function(a) local r=host.exec(a.argv)
  assert(r.exit_code==0 and r.cleanup_confirmed and r.network=='none',hrns.encode(r));return r
end}"#).unwrap();
    fs::write(tree.0.join("workspace/pipeline.json"),json!({"id":"tools","output_prefix":"runs","steps":[
        {"id":"convert","objective":"Run the conversion and finish.","preset":"minimum","image":image,
         "plugins":["check.lua"],"inputs":[{"from":"input.txt","to":"input.txt"}],"outputs":["upper.txt"]},
        {"id":"combine","objective":"Run the final conversion and finish.","preset":"minimum","image":image,
         "plugins":["check.lua"],"after":["convert"],"inputs":[{"step":"convert","from":"upper.txt","to":"input.txt"}],"outputs":["final.txt"]}]}).to_string()).unwrap();
    let script=r#"test "$HOME" = /tmp && test -z "${HRNS_NATIVE_TEST_SECRET+x}" && test -z "$HTTP_PROXY" && test -z "$https_proxy" && test ! -r /workspace/.hrns/state.json && test -z "$(/bin/busybox ip route)" && /bin/busybox tr 'a-z' 'A-Z' < input.txt > upper.txt"#;
    let hook=r#"local checked=false
hrns.on('tool_end',function(e) if e.name=='run_pipeline' then
  assert(not e.is_error,e.result);local r=hrns.decode(e.result);assert(r.status=='completed',e.result)
  assert(host.read(r.steps[2].manifest['final.txt'].path)=='NATIVE PIPELINE\nfinished\n')
  assert(r.steps[1].deployment.image and r.steps[2].deployment.image);checked=true
  assert(r.budget_after.commands_remaining==r.budget_before.commands_remaining-2)
end end)
table.insert(hrns.hooks.before_finish,function() assert(checked) end)"#;
    let mut command=tree.command(json!([
        call("run_pipeline",json!({"specification":"pipeline.json"})),
        call("checked_exec",json!({"argv":["/bin/sh","-c",script]})),finish("completed",json!([])),
        call("checked_exec",json!({"argv":["/bin/sh","-c","cat input.txt > final.txt; printf 'finished\n' >> final.txt"]})),
        finish("completed",json!([])),finish("completed",json!([]))
    ]),hook,json!({"docker":{"program":docker,"images":[image]},"max_requests":6,"command_timeout_secs":10}),true);
    command.args(["--preset","full"]).env("HRNS_NATIVE_TEST_SECRET","synthetic-parent-secret-canary").env("PATH","")
        .stdout(std::process::Stdio::piped()).stderr(std::process::Stdio::piped());
    let child=command.spawn().unwrap();let pid=child.id();let output=child.wait_with_output().unwrap();
    let containers=Command::new(&docker).args(["ps","-a","--filter",&format!("name=hrns-native-{pid}-"),"--format","{{.Names}}"])
        .output().unwrap();
    assert!(containers.status.success());
    assert!(containers.stdout.is_empty(),"containers remain: {}",String::from_utf8_lossy(&containers.stdout));
    assert!(output.status.success(),"stdout={} stderr={}",String::from_utf8_lossy(&output.stdout),String::from_utf8_lossy(&output.stderr));
    let result:Value=serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(result["status"],"completed","{result}");
    assert_eq!(result["usage"]["requests"],6);
    assert!(!String::from_utf8_lossy(&output.stdout).contains("synthetic-parent-secret-canary"));
}

#[cfg(feature = "full")]
#[test]
fn native_pipeline_rejects_docker_exec_when_parent_disables_commands() {
    let tree=Tree::new();
    let image=format!("sha256:{}","a".repeat(64));
    fs::write(tree.0.join("workspace/pipeline.json"),json!({"id":"disabled","output_prefix":"runs","steps":[
        {"id":"one","objective":"Must not start.","image":image}]}).to_string()).unwrap();
    let hook=r#"local checked=false
hrns.on('tool_end',function(e) if e.name=='run_pipeline' then
  assert(e.is_error and e.result:find('pipeline exec requires',1,true),e.result)
  assert(host.budget_status().commands_remaining==128);checked=true
end end)
table.insert(hrns.hooks.before_finish,function() assert(checked) end)"#;
    let output=tree.command(json!([call("run_pipeline",json!({"specification":"pipeline.json"})),finish("completed",json!([]))]),hook,
        json!({"docker":{"program":"/unused/docker","images":[image]},"max_requests":2}),true)
        .args(["--preset","full","--no-exec"]).output().unwrap();
    assert!(output.status.success(),"{} {}",String::from_utf8_lossy(&output.stdout),String::from_utf8_lossy(&output.stderr));
    let result:Value=serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(result["status"],"completed","{result}");
    assert_eq!(result["usage"]["requests"],2);
    assert!(!tree.0.join("workspace/runs").exists());
}

#[cfg(feature = "full")]
#[test]
#[ignore = "requires Docker and HRNS_NATIVE_DOCKER_IMAGE; kills only its own test parent"]
fn native_docker_recovers_after_parent_sigkill_without_replaying_pipeline() {
    use std::{thread,time::{Duration,Instant},process::Stdio};
    use std::os::unix::fs::PermissionsExt;
    let image=std::env::var("HRNS_NATIVE_DOCKER_IMAGE").unwrap();
    let docker=std::env::var("HRNS_NATIVE_DOCKER_PROGRAM").unwrap_or_else(|_|"/usr/local/bin/docker".into());
    let tree=Tree::new();
    let config=json!({"docker":{"program":docker,"images":[image]},"max_requests":6,"command_timeout_secs":30});
    fs::write(tree.0.join("workspace/pipeline.json"),json!({"id":"crash","output_prefix":"runs","steps":[
        {"id":"one","objective":"Run the command then finish.","image":image,"preset":"minimum","outputs":["out.txt"]},
        {"id":"two","objective":"Must remain pending.","after":["one"]}]}).to_string()).unwrap();
    let mut command=tree.command(json!([call("run_pipeline",json!({"specification":"pipeline.json"})),
        call("exec",json!({"command":"printf once >> count; /bin/busybox sleep 30; printf done > out.txt"}))]),"",config.clone(),true);
    let mut child=command.args(["--preset","full"]).stdout(Stdio::null()).stderr(Stdio::null()).spawn().unwrap();
    let journal_path=tree.0.join("workspace/.hrns/native-executor.record");
    let deadline=Instant::now()+Duration::from_secs(15);
    let record=loop {
        if let Ok(bytes)=fs::read(&journal_path) {
            let record:Value=serde_json::from_slice(&bytes).unwrap();
            if record["phase"]=="running" && let Some(id)=record["id"].as_str() {
                let observed=Command::new(&docker).args(["exec",id,"/bin/busybox","test","-e","/workspace/count"]).output().unwrap();
                if observed.status.success() {break record;}
            }
        }
        if Instant::now()>deadline || child.try_wait().unwrap().is_some() {
            let _=child.kill();let _=child.wait();panic!("test command did not reach running state");
        }
        thread::sleep(Duration::from_millis(25));
    };
    let scope=PathBuf::from(record["workspace"].as_str().unwrap());
    let id=record["id"].as_str().unwrap();
    child.kill().unwrap();child.wait().unwrap();
    let running=Command::new(&docker).args(["inspect","--format","{{.State.Running}}",id]).output().unwrap();
    assert!(running.status.success() && running.stdout==b"true\n");
    for (field,value,message) in [("daemon","different-daemon".to_owned(),"daemon changed"),
        ("owner","0".repeat(64),"ownership mismatch")] {
        let mut wrong=record.clone();wrong[field]=json!(value);
        fs::write(&journal_path,wrong.to_string()).unwrap();
        let denied=tree.command(json!([finish("partial",json!([]))]),"",config.clone(),true)
            .args(["--preset","full","--no-exec"]).output().unwrap();
        assert!(!denied.status.success());
        assert!(String::from_utf8_lossy(&denied.stderr).contains(message),"{}",String::from_utf8_lossy(&denied.stderr));
        let exists=Command::new(&docker).args(["inspect","--format","{{.Id}}",id]).output().unwrap();
        assert!(exists.status.success(),"mismatched container was removed");
    }
    fs::write(&journal_path,record.to_string()).unwrap();
    let hook=r#"assert(host.execution_recovery and host.execution_recovery.cleanup_confirmed)
assert(host.execution_recovery.command_outcome=='unknown' and host.execution_recovery.automatic_replay==false)
table.insert(hrns.hooks.before_request,function(request)
  assert(request.messages[1].content:find('Previous native Docker operation',1,true))
end)"#;
    let resumed=tree.command(json!([finish("partial",json!([]))]),hook,config.clone(),true)
        .args(["--preset","full","--no-exec"]).output().unwrap();
    assert!(resumed.status.success(),"{} {}",String::from_utf8_lossy(&resumed.stdout),String::from_utf8_lossy(&resumed.stderr));
    let result:Value=serde_json::from_slice(&resumed.stdout).unwrap();
    assert_eq!(result["status"],"partial","{result}");
    assert_eq!(result["usage"]["requests"],1);
    let recovered:Value=serde_json::from_slice(&fs::read(&journal_path).unwrap()).unwrap();
    assert_eq!(recovered["status"],"removed");
    assert_eq!(recovered["last_recovery"]["cleanup_evidence"],"removed_owned_container");
    assert!(!scope.join("count").exists());
    assert!(!scope.join("out.txt").exists());
    let report:Value=serde_json::from_slice(&fs::read(tree.0.join("workspace/runs/crash-main-1/report.json")).unwrap()).unwrap();
    assert_eq!(report["status"],"running");
    assert_eq!(report["steps"][1]["status"],"pending");
    // Crash after removal but before its durable marker: acknowledged IDs can
    // be reconciled as absent on the same daemon, without replaying the command.
    fs::create_dir_all(record["stage"].as_str().unwrap()).unwrap();
    fs::set_permissions(record["stage"].as_str().unwrap(),fs::Permissions::from_mode(0o700)).unwrap();
    fs::write(&journal_path,record.to_string()).unwrap();
    let again=tree.command(json!([finish("partial",json!([]))]),hook,json!({"max_requests":1}),true)
        .args(["--preset","full","--no-exec"]).output().unwrap();
    assert!(again.status.success(),"{}",String::from_utf8_lossy(&again.stderr));
    let absent:Value=serde_json::from_slice(&fs::read(&journal_path).unwrap()).unwrap();
    assert_eq!(absent["last_recovery"]["cleanup_evidence"],"already_absent_after_acknowledged_create");
    // No acknowledgement: absence alone cannot certify a late create is fenced.
    let mut creating=record.clone();creating.as_object_mut().unwrap().remove("id");creating["phase"]=json!("creating");
    fs::write(&journal_path,creating.to_string()).unwrap();
    let uncertain=tree.command(json!([]),"",config,true).args(["--preset","full"]).output().unwrap();
    assert!(!uncertain.status.success());
    assert!(String::from_utf8_lossy(&uncertain.stderr).contains("creation unresolved"));
    assert!(!scope.join("count").exists());
    if scope.exists() {fs::remove_dir_all(&scope).unwrap();}
    let profile=record["container"].as_str().unwrap().splitn(4,'-').nth(3).unwrap();
    if profile.starts_with("hrns-step-") {let _=fs::remove_dir_all(std::env::temp_dir().join(profile));}
}


#[cfg(feature = "full")]
#[test]
fn builder_trials_use_selected_model_while_generation_and_parent_keep_their_route() {
    use std::{io::{Read, Write}, net::TcpListener, thread, time::{Duration, Instant}};
    let tree=Tree::new();
    fs::write(tree.0.join("workspace/spec.json"),json!({"objective":"Generate a plugin.","rounds":1,
        "output_prefix":"training","child_model":"cheap","cases":[{"objective":"Finish.",
        "outputs":[{"path":"out.txt","expected":"tested"}]}]}).to_string()).unwrap();
    let listener=TcpListener::bind("127.0.0.1:0").unwrap();
    let address=listener.local_addr().unwrap();
    listener.set_nonblocking(true).unwrap();
    let server=thread::spawn(move || {
        let mut models=Vec::new();
        let messages=[call("build_harness",json!({"specification":"spec.json"})),
            json!({"choices":[{"message":{"role":"assistant","content":"```lua\nhost.write('out.txt','tested')\n```"},"finish_reason":"stop"}]}),
            finish("completed",json!(["out.txt"])),finish("completed",json!([]))];
        for message in messages {
            let deadline=Instant::now()+Duration::from_secs(15);
            let mut stream=loop {
                match listener.accept() {
                    Ok((stream,_))=>break stream,
                    Err(e) if e.kind()==std::io::ErrorKind::WouldBlock=>{
                        assert!(Instant::now()<deadline,"missing model request");
                        thread::sleep(Duration::from_millis(10));
                    }
                    Err(e)=>panic!("{e}"),
                }
            };
            stream.set_nonblocking(false).unwrap();
            stream.set_read_timeout(Some(Duration::from_secs(5))).unwrap();
            let mut headers=Vec::new();
            while !headers.ends_with(b"\r\n\r\n") {
                let mut byte=[0];stream.read_exact(&mut byte).unwrap();headers.push(byte[0]);
                assert!(headers.len()<16384);
            }
            let headers=String::from_utf8(headers).unwrap();
            let size:usize=headers.lines().find_map(|line| {
                let (key,value)=line.split_once(':')?;
                key.eq_ignore_ascii_case("content-length").then(||value.trim().parse().unwrap())
            }).unwrap();
            assert!(size<1024*1024);
            let mut body=vec![0;size];stream.read_exact(&mut body).unwrap();
            let request:Value=serde_json::from_slice(&body).unwrap();
            models.push(request["model"].clone());
            let response=json!({"choices":message["choices"],"usage":{"total_tokens":17}}).to_string();
            write!(stream,"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}",response.len(),response).unwrap();
        }
        models
    });
    let hook=r#"local checked=false
hrns.on('tool_end',function(e) if e.name=='build_harness' then
  local r=hrns.decode(e.result);assert(r.accepted and r.child_model=='cheap',e.result)
  assert(r.rounds[1].cases[1].deployment.requested_model=='cheap')
  assert(r.rounds[1].cases[1].model_receipt.requested_models_complete)
  assert(r.rounds[1].cases[1].model_receipt.requested_models[1]=='cheap')
  assert(r.budget_after.requests_remaining==1);checked=true
end end)
table.insert(hrns.hooks.before_finish,function() assert(checked) end)"#;
    let prepared=tree.command(json!([]),hook,json!({"model":"parent","base_url":format!("http://{address}/v1"),
        "elastic":{"models":["cheap","strong"]},"max_requests":4}),true);
    let mut command=Command::new(env!("CARGO_BIN_EXE_hrns"));
    let mut args=prepared.get_args();
    while let Some(arg)=args.next() {
        if arg=="--fixture" {args.next();} else {command.arg(arg);}
    }
    let output=command.args(["--preset","full"]).env_clear().env("PATH","").output().unwrap();
    assert!(output.status.success(),"stdout={} stderr={}",String::from_utf8_lossy(&output.stdout),String::from_utf8_lossy(&output.stderr));
    let result:Value=serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(result["status"],"completed","{result}");
    let models=server.join().unwrap();
    assert_eq!(models,json!(["parent","parent","cheap","parent"]).as_array().unwrap().clone());
    assert_eq!(result["usage"]["requests"],4);
    assert_eq!(result["usage"]["tokens"],68);
}

#[cfg(feature = "full")]
#[test]
fn builder_rejects_ungranted_trial_model_before_generation() {
    let tree=Tree::new();
    fs::write(tree.0.join("workspace/spec.json"),json!({"objective":"Generate.","rounds":1,
        "output_prefix":"training","child_model":"ungranted","cases":[{"objective":"Finish.",
        "outputs":[{"path":"out.txt","expected":"test"}]}]}).to_string()).unwrap();
    let hook="hrns.on('tool_end',function(e) if e.name=='build_harness' then assert(e.is_error and e.result:find('builder child model not granted',1,true)) end end)";
    let output=tree.command(json!([call("build_harness",json!({"specification":"spec.json"})),finish("completed",json!([]))]),hook,json!({"max_requests":2}),true)
        .args(["--preset","full"]).output().unwrap();
    assert!(output.status.success(),"{}",String::from_utf8_lossy(&output.stderr));
    assert!(!tree.0.join("workspace/training").exists());
    let result:Value=serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(result["usage"]["requests"],2);
}

#[cfg(feature = "full")]
#[test]
fn builder_rejects_invalid_artifact_expectations_and_ungranted_images_before_generation() {
    for (extra, output) in [
        (json!({}), json!({"path":"out","expected":"x","expected_sha256":"a".repeat(64)})),
        (json!({}), json!({"path":"out","expected_sha256":"NOT A HASH"})),
        (json!({"image":format!("sha256:{}","a".repeat(64))}), json!({"path":"out","expected":"x"})),
    ] {
        let tree=Tree::new();
        let mut spec=json!({"objective":"Generate.","rounds":1,"output_prefix":"training",
            "cases":[{"objective":"Finish.","outputs":[output]}]});
        spec.as_object_mut().unwrap().extend(extra.as_object().unwrap().clone());
        fs::write(tree.0.join("workspace/spec.json"),spec.to_string()).unwrap();
        let hook="hrns.on('tool_end',function(e) if e.name=='build_harness' then assert(e.is_error,e.result) end end)";
        let output=tree.command(json!([call("build_harness",json!({"specification":"spec.json"})),finish("completed",json!([]))]),hook,json!({"max_requests":2}),true)
            .args(["--preset","full"]).output().unwrap();
        assert!(output.status.success(),"{}",String::from_utf8_lossy(&output.stderr));
        assert!(!tree.0.join("workspace/training").exists());
    }
}

#[cfg(feature = "full")]
#[test]
#[ignore = "requires a local Docker daemon and HRNS_NATIVE_DOCKER_IMAGE with /bin/busybox"]
fn native_docker_builder_scores_binary_trials_and_deploys_retained_best_into_pipeline() {
    use sha2::{Digest, Sha256};
    let tree=Tree::new();
    let image=std::env::var("HRNS_NATIVE_DOCKER_IMAGE").unwrap();
    let docker=std::env::var("HRNS_NATIVE_DOCKER_PROGRAM").unwrap_or_else(|_|"/usr/local/bin/docker".into());
    let bytes=b"%PDF-binary\0\xff\x80\n";
    let expected=format!("{:x}",Sha256::digest(bytes));
    fs::write(tree.0.join("workspace/input.bin"),bytes).unwrap();
    fs::write(tree.0.join("workspace/spec.json"),json!({"objective":"Copy the declared binary input using the task image.",
        "rounds":3,"output_prefix":"training","image":image,"child_max_requests":2,
        "cases":[{"objective":"Call convert and finish.","inputs":[{"from":"input.bin","to":"input.bin"}],
        "outputs":[{"path":"output.bin","expected_sha256":expected}]}]}).to_string()).unwrap();
    fs::write(tree.0.join("workspace/pipeline.json"),json!({"id":"proof","output_prefix":"runs","steps":[
        {"id":"copy","objective":"Call convert and finish.","preset":"minimum","image":image,
         "plugins":["training/main-1/best.lua"],"inputs":[{"from":"input.bin","to":"input.bin"}],
         "outputs":["output.bin"]}]}).to_string()).unwrap();
    let mut messages=vec![call("build_harness",json!({"specification":"spec.json"}))];
    let mut best=String::new();
    for command in ["printf wrong > output.bin","cp input.bin output.bin","printf regressed > output.bin"] {
        let source=format!(r#"assert(not pcall(host.read,'spec.json'))
hrns.tool{{name='convert',description='Convert input',parameters=hrns.object({{}},{{}}),run=function()
  local r=host.exec({{'/bin/sh','-c','{command}'}})
  assert(r.exit_code==0 and r.cleanup_confirmed and r.network=='none',hrns.encode(r))
  return r
end}}
"#);
        if command.starts_with("cp ") {best=source.clone();}
        messages.extend([json!({"role":"assistant","content":format!("```lua\n{source}```")}),
            call("convert",json!({})),finish("completed",json!([]))]);
    }
    messages.extend([call("run_pipeline",json!({"specification":"pipeline.json"})),call("convert",json!({})),
        finish("completed",json!([])),finish("completed",json!([]))]);
    let hook=r#"hrns.on('tool_end',function(e)
  if e.name=='build_harness' then
    assert(not e.is_error,e.result);local r=hrns.decode(host.read('training/main-1/report.json'))
    assert(r.accepted and r.best.round==2,e.result)
    assert(r.budget_after.commands_remaining==r.budget_before.commands_remaining-3)
  elseif e.name=='run_pipeline' then
    assert(not e.is_error,e.result);local r=hrns.decode(e.result)
    assert(r.status=='completed',e.result)
  end
end)"#;
    let output=tree.command(Value::Array(messages),hook,json!({"docker":{"program":docker,"images":[image]},
        "max_requests":14,"max_subagents":4,"command_timeout_secs":10}),true)
        .args(["--preset","full"]).env("PATH","").output().unwrap();
    assert!(output.status.success(),"stdout={} stderr={}",String::from_utf8_lossy(&output.stdout),String::from_utf8_lossy(&output.stderr));
    let training=tree.0.join("workspace/training/main-1");
    let report:Value=serde_json::from_slice(&fs::read(training.join("report.json")).unwrap()).unwrap();
    assert_eq!(report["accepted"],true);
    assert_eq!(report["best"]["round"],2);
    assert_eq!(report["rounds"][0]["passed"],0);
    assert_eq!(report["rounds"][2]["passed"],0);
    assert_eq!(report["rounds"][1]["cases"][0]["checks"][0]["actual_sha256"],expected);
    for round in report["rounds"].as_array().unwrap() {
        let receipt=&round["cases"][0]["executor_receipts"][0];
        assert_eq!(receipt["surface"],"command");
        assert_eq!(receipt["exit_code"],0);
        assert_eq!(receipt["cleanup_confirmed"],true);
        assert!(receipt.get("stdout").is_none());
        assert!(receipt.get("stderr").is_none());
    }
    assert_eq!(fs::read_to_string(training.join("best.lua")).unwrap(),best);
    assert_eq!(fs::read(tree.0.join("workspace/runs/proof-main-2/copy/output-1")).unwrap(),bytes);
}


#[cfg(feature = "full")]
#[test]
fn builder_rejects_image_trials_when_parent_disables_commands() {
    let tree=Tree::new();
    let image=format!("sha256:{}","a".repeat(64));
    fs::write(tree.0.join("workspace/spec.json"),json!({"objective":"Generate.","rounds":1,"output_prefix":"training","image":image,
        "cases":[{"objective":"Finish.","outputs":[{"path":"out","expected":"x"}]}]}).to_string()).unwrap();
    let hook=r#"local checked=false
hrns.on('tool_end',function(e) if e.name=='build_harness' then
  assert(e.is_error and e.result:find('builder image requires',1,true),e.result)
  assert(host.budget_status().commands_remaining==128);checked=true
end end)
table.insert(hrns.hooks.before_finish,function() assert(checked) end)"#;
    let output=tree.command(json!([call("build_harness",json!({"specification":"spec.json"})),finish("completed",json!([]))]),hook,
        json!({"docker":{"program":"/unused/docker","images":[image]},"max_requests":2}),true)
        .args(["--preset","full","--no-exec"]).output().unwrap();
    assert!(output.status.success(),"{} {}",String::from_utf8_lossy(&output.stdout),String::from_utf8_lossy(&output.stderr));
    let result:Value=serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(result["status"],"completed","{result}");
    assert_eq!(result["usage"]["requests"],2);
    assert!(!tree.0.join("workspace/training").exists());
}

#[cfg(feature = "full")]
#[test]
#[ignore = "requires a local Docker daemon and HRNS_NATIVE_DOCKER_IMAGE with /bin/busybox"]
fn native_docker_child_corrects_finish_bookkeeping_without_replaying_command() {
    let tree=Tree::new();
    let image=std::env::var("HRNS_NATIVE_DOCKER_IMAGE").unwrap();
    let docker=std::env::var("HRNS_NATIVE_DOCKER_PROGRAM").unwrap_or_else(|_|"/usr/local/bin/docker".into());
    fs::write(tree.0.join("workspace/check.lua"),r#"
local rejected=false
hrns.on('tool_end',function(e)
  if e.name=='finish' and e.is_error then
    assert(e.result:find('completed with changed_paths=[]',1,true),e.result)
    rejected=true
  end
end)
table.insert(hrns.hooks.before_finish,function() assert(rejected) end)
"#).unwrap();
    fs::write(tree.0.join("workspace/pipeline.json"),json!({"id":"finish","output_prefix":"runs","steps":[
        {"id":"produce","objective":"Create and verify output, then finish.","preset":"minimum","image":image,
         "plugins":["check.lua"],"outputs":["out.txt"]}]}).to_string()).unwrap();
    let output=tree.command(json!([
        call("run_pipeline",json!({"specification":"pipeline.json"})),
        call("exec",json!({"command":"printf verified > out.txt"})),
        finish("completed",json!(["out.txt"])),
        call("read",json!({"path":"out.txt"})),
        finish("completed",json!([])),finish("completed",json!([]))
    ]),"",json!({"docker":{"program":docker,"images":[image]},"max_requests":6}),true)
        .args(["--preset","full"]).output().unwrap();
    assert!(output.status.success(),"stdout={} stderr={}",String::from_utf8_lossy(&output.stdout),String::from_utf8_lossy(&output.stderr));
    let report:Value=serde_json::from_slice(&fs::read(tree.0.join("workspace/runs/finish-main-1/report.json")).unwrap()).unwrap();
    assert_eq!(report["status"],"completed","{report}");
    assert_eq!(report["budget_before"]["commands_remaining"].as_u64().unwrap()-report["budget_after"]["commands_remaining"].as_u64().unwrap(),1);
    assert_eq!(fs::read_to_string(tree.0.join("workspace/runs/finish-main-1/produce/output-1")).unwrap(),"verified");
}

#[cfg(feature = "full")]
#[test]
fn builder_continues_verified_round_boundary_without_repeating_the_first_trial() {
    let tree=Tree::new();
    fs::write(tree.0.join("workspace/seed.txt"),"seed").unwrap();
    fs::write(tree.0.join("workspace/spec.json"),json!({"objective":"Generate produce.","rounds":2,
        "output_prefix":"training","child_max_requests":2,"cases":[{"objective":"Use produce and finish.","inputs":[{"from":"seed.txt","to":"seed.txt"}],
        "outputs":[{"path":"out.txt","expected":"ok"}]}]}).to_string()).unwrap();
    let source="hrns.tool{name='produce',description='Produce',parameters=hrns.object({},{}),run=function() host.write('out.txt','ok');return 'saved' end}";
    let config=json!({"max_requests":5,"max_subagents":2});
    let hook="hrns.on('harness_round',function(e) if e.round==1 and e.status=='evaluated' then error('intentional boundary interruption') end end)";
    let first=tree.command(json!([call("build_harness",json!({"specification":"spec.json"})),
        {"role":"assistant","content":format!("```lua\n{source}\n```")},call("produce",json!({})),
        finish("completed",json!(["out.txt"])),finish("completed",json!([]))]),hook,config.clone(),true)
        .args(["--preset","full"]).output().unwrap();
    assert!(first.status.success(),"{}",String::from_utf8_lossy(&first.stderr));
    let path=tree.0.join("workspace/training/main-1/report.json");
    let original=fs::read(&path).unwrap();
    let before:Value=serde_json::from_slice(&original).unwrap();
    assert_eq!(before["rounds"].as_array().unwrap().len(),1);
    assert_eq!(before["rounds"][0]["status"],"evaluated");
    let candidate=path.parent().unwrap().join("round-1/candidate.lua");
    let source_bytes=fs::read(&candidate).unwrap();
    for scenario in ["candidate","input","unknown","policy","legacy"] {
        let mut changed=before.clone();
        match scenario {
            "candidate"=>fs::write(&candidate,"-- changed").unwrap(),
            "input"=>fs::write(tree.0.join("workspace/seed.txt"),"changed").unwrap(),
            "unknown"=>changed["rounds"][0]["status"]=json!("evaluating"),
            "policy"=>changed["policy"]=json!("different"),
            "legacy"=>{changed.as_object_mut().unwrap().remove("checkpoint_files");},
            _=>unreachable!(),
        }
        fs::write(&path,changed.to_string()).unwrap();
        let hook="hrns.on('tool_end',function(e) if e.name=='resume_harness' then assert(not e.is_error,e.result);assert(hrns.decode(e.result).status=='blocked',e.result) end end)";
        let denied=tree.command(json!([call("resume_harness",json!({"report":"training/main-1/report.json"})),
            finish("completed",json!([]))]),hook,config.clone(),true)
            .args(["--preset","full","--session","denied"]).output().unwrap();
        assert!(denied.status.success(),"{scenario}: {}",String::from_utf8_lossy(&denied.stderr));
        let result:Value=serde_json::from_slice(&denied.stdout).unwrap();
        assert_eq!(result["usage"]["requests"],2,"{scenario}: {result}");
        assert!(!path.parent().unwrap().join("round-2/candidate.lua").exists());
        fs::write(&path,&original).unwrap();fs::write(&candidate,&source_bytes).unwrap();
        fs::write(tree.0.join("workspace/seed.txt"),"seed").unwrap();
    }
    let second=tree.command(json!([call("resume_harness",json!({"report":"training/main-1/report.json"})),
        {"role":"assistant","content":format!("```lua\n{source}\n```")},call("produce",json!({})),
        finish("completed",json!(["out.txt"])),finish("completed",json!([]))]),"",config,true)
        .args(["--preset","full","--session","resumed"]).output().unwrap();
    assert!(second.status.success(),"{}",String::from_utf8_lossy(&second.stderr));
    let after:Value=serde_json::from_slice(&fs::read(&path).unwrap()).unwrap();
    assert_eq!(after["status"],"finished","{after}");
    assert_eq!(after["accepted"],true);
    assert_eq!(after["rounds"][0],before["rounds"][0]);
    assert_eq!(after["rounds"].as_array().unwrap().len(),2);
    assert_eq!(after["best"]["round"],1);
    assert_eq!(fs::read(path.parent().unwrap().join("resume-1-before.json")).unwrap(),original);
}
