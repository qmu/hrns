#![cfg(feature = "standard")]
#[macro_use]
#[path = "support/task_boundary.rs"]
mod task_boundary;
use serde_json::{Value, json};
#[cfg(feature = "http")]
use std::net::TcpListener;
use std::{
    fs,
    io::{Read, Write},
    path::PathBuf,
    process::{Command, Output, Stdio},
    sync::atomic::{AtomicU64, Ordering},
    thread,
    time::Duration,
};

/// The built-in modules a test needs beyond core's five tools.
#[cfg(not(feature = "full"))]
const MODULES: &str = "source_gate,coding_tools,memory,compaction,subagent,standard,workflow,parent_artifacts,project,patch,tool_routing,verify";
#[cfg(feature = "full")]
const MODULES: &str = "source_gate,coding_tools,memory,compaction,subagent,standard,workflow,parent_artifacts,project,patch,tool_routing,verify,resources,decide,flow,fleet,broker,builder,pipeline";
struct Sandbox(PathBuf, bool);
impl Sandbox {
    fn with_modules() -> Self {
        let mut sandbox = Self::new();
        sandbox.1 = true;
        sandbox
    }
    fn new() -> Self {
        static SEQ: AtomicU64 = AtomicU64::new(0);
        let path = std::env::temp_dir().join(format!(
            "hrns-test-{}-{}",
            std::process::id(),
            SEQ.fetch_add(1, Ordering::Relaxed)
        ));
        use std::os::unix::fs::DirBuilderExt;
        fs::DirBuilder::new().mode(0o700).create(&path).unwrap();
        Self(path, false)
    }
    fn put(&self, path: &str, data: impl AsRef<[u8]>) -> PathBuf {
        let p = self.0.join(path);
        fs::create_dir_all(p.parent().unwrap()).unwrap();
        fs::write(&p, data).unwrap();
        if path.starts_with(".hrns/") {
            use std::os::unix::fs::PermissionsExt;
            fs::set_permissions(self.0.join(".hrns"), fs::Permissions::from_mode(0o700)).unwrap();
            fs::set_permissions(&p, fs::Permissions::from_mode(0o600)).unwrap();
        }
        p
    }
    fn fixture(&self, messages: Vec<Value>) -> PathBuf {
        self.put("fixture.json", serde_json::to_vec(&messages).unwrap())
    }
    fn command(&self) -> Command {
        let mut cmd = Command::new(env!("CARGO_BIN_EXE_hrns"));
        if self.1 {cmd.args(["--extensions", MODULES]);}
        cmd.arg("--root")
            .arg(&self.0)
            .args(["--access", "hermetic"])
            .env_remove("HRNS_API_KEY")
            .env_remove("HRNS_API_KEY_FILE")
            .env_remove("HRNS_MODEL")
            .env_remove("HRNS_BASE_URL");
        cmd
    }
    fn run(&self, messages: Vec<Value>, args: &[&str]) -> Output {
        self.command()
            .arg("--fixture")
            .arg(self.fixture(messages))
            .args(args)
            .output()
            .unwrap()
    }
    fn state(&self, name: &str) -> Value {
        serde_json::from_slice(&fs::read(self.0.join(format!(".hrns/{name}.json"))).unwrap())
            .unwrap()
    }
}
impl Drop for Sandbox {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}
fn answer(text: &str) -> Value {
    json!({"role":"assistant", "content":text})
}

#[test]
fn core_accepts_a_single_large_prompt_within_the_parent_limit() {
    let prompt = "資料".repeat(7000);
    for cap in [100000, 36000] {
        let sandbox = Sandbox::new();
        let config = sandbox.put("budget.json", json!({
            "context_bytes": cap, "max_total_tokens": 100000, "max_requests": 5
        }).to_string());
        let output = sandbox.run(vec![answer("Done.")], &[
            "--profile", "core", "--config", config.to_str().unwrap(), "-p", &prompt,
        ]);
        if cap == 100000 {
            success(&output);
        } else {
            assert!(!output.status.success());
            assert!(String::from_utf8_lossy(&output.stderr).contains("prompt size outside limit"));
        }
    }
}

#[test]
fn core_uses_measured_input_density_within_the_parent_context_limit() {
    for (cap, measured, expected_summaries) in [(100_000, true, 0), (45_000, true, 1), (100_000, false, 1)] {
        let s = Sandbox::new();
        s.put("note", "seen".repeat(1200));
        let config = s.put("budget.json", json!({"context_bytes":cap, "tool_output_bytes":8192,
            "max_total_tokens":100000, "max_requests":5}).to_string());
        let tight = cap == 45_000;
        let mut action = call("r", "read", json!({"path":"note"}));
        action["content"] = json!("y".repeat(if tight {21500} else {17000}));
        let mut first = json!({"choices":[{"message":action,"finish_reason":"tool_calls"}]});
        if measured {
            first["usage"] = json!({"prompt_tokens":5000,"completion_tokens":4250,"total_tokens":9250});
        }
        let prompt = "x".repeat(if tight {22000} else {24000});
        let output = s.run(vec![first, answer("Response."), answer("Done.")],
            &["--profile","core","--config",config.to_str().unwrap(),"--json","-p",&prompt]);
        success(&output);
        let journal = fs::read_to_string(s.0.join(".hrns/main.jsonl")).unwrap();
        let rows: Vec<Value> = journal.lines().map(|line| serde_json::from_str(line).unwrap()).collect();
        assert_eq!(rows.iter().filter(|e| e["type"]=="compaction_inference").count(), expected_summaries);
        let turns: Vec<_> = rows.iter().filter(|e| e["type"]=="assistant").collect();
        assert_eq!(turns.len(), 2);
        assert!(turns.iter().all(|e| e["context"]["limit"].as_u64().unwrap() <= cap));
    }
}

#[test]
fn assistant_event_reports_the_context_limit_used_after_request_hooks() {
    let sandbox = Sandbox::new();
    sandbox.put("context.lua", r#"
        hrns.resources = hrns.resources or {}
        hrns.resources.context_target = function() return 65536 end
        hrns.on("request_ready", function()
            hrns.resources.context_target = function() return 12288 end
        end)
    "#);
    let plugin = sandbox.0.join("context.lua");
    let output = sandbox.run(vec![answer("OK")], &["--profile", "core", "--plugin", plugin.to_str().unwrap(), "--json", "-p", "Reply OK"]);
    success(&output);
    let event = output.stdout.split(|b| *b == b'\n')
        .filter_map(|line| serde_json::from_slice::<Value>(line).ok())
        .find(|row| row["event"]["type"] == "assistant").unwrap();
    assert_eq!(event["event"]["context"]["limit"], 12288);
}

#[test]
fn removed_classic_profile_is_refused_and_core_is_accepted() {
    let sandbox = Sandbox::new();
    let out = sandbox.command().args(["--profile", "classic", "-p", "go"]).output().unwrap();
    assert!(!out.status.success());
    assert!(String::from_utf8_lossy(&out.stderr).contains("classic profile was removed"));
    success(&sandbox.run(vec![answer("OK")], &["--preset", "minimum", "--profile", "core", "-p", "Reply OK"]));
    let state = sandbox.state("main");
    assert!(!state["budget_note"].is_string());
}

#[test]
fn later_turns_keep_full_run_start_events_but_do_not_repeat_definitions_in_journal() {
    {
        let sandbox=Sandbox::new();
        for (prompt, reply) in [("first", "one"), ("second", "two")] {
            let out=sandbox.run(vec![answer(reply)], &["--json","-p",prompt]);
            success(&out);
            let events:Vec<Value>=out.stdout.split(|byte|*byte==b'\n').filter_map(|line|
                serde_json::from_slice::<Value>(line).ok()).collect();
            let run=events.iter().find_map(|row|row.get("event").filter(|event|event["type"]=="run_start")).unwrap();
            assert!(run.get("system").is_some() && run.get("tools").is_some());
            assert!(run.get("_journal_reuse_definition").is_none());
        }
        let rows:Vec<Value>=fs::read_to_string(sandbox.0.join(".hrns/main.jsonl")).unwrap()
            .lines().map(|line|serde_json::from_str(line).unwrap()).collect();
        let starts:Vec<&Value>=rows.iter().filter(|row|row["type"]=="run_start").collect();
        assert_eq!(starts.len(),2);
        assert!(starts[0].get("system").is_some() && starts[0].get("tools").is_some());
        assert!(starts[1].get("system").is_none() && starts[1].get("tools").is_none());
        assert!(starts[1].get("harness_revision").is_some());
        assert!(serde_json::to_vec(starts[1]).unwrap().len()<512);
    }
}

#[test]
fn configured_executor_never_falls_back_to_local_execution() {
    let sandbox = Sandbox::new();
    let controller = Sandbox::new();
    let config = sandbox.put(
        "executor.json",
        json!({
            "executor_socket": controller.0.join("missing.sock")
        })
        .to_string(),
    );
    let out = sandbox.run(
        vec![
            call(
                "exec",
                "exec",
                json!({"command":"touch host-escape"}),
            ),
            answer("done"),
        ],
        &[
            "--config",
            config.to_str().unwrap(),
            "--allow-exec",
            "-p",
            "go",
        ],
    );
    success(&out);
    assert!(!sandbox.0.join("host-escape").exists());
    assert!(
        tool_results(&sandbox.state("main"))[0].contains("cannot connect to isolated executor")
    );
}

#[test]
fn isolated_execution_requires_confirmed_cleanup() {
    use std::os::unix::net::UnixListener;
    for (confirmed, excessive_output) in [(true, false), (false, false), (true, true)] {
        let sandbox = Sandbox::new();
        let controller = Sandbox::new();
        let socket = controller.0.join("executor.sock");
        let listener = UnixListener::bind(&socket).unwrap();
        let server = thread::spawn(move || {
            let (mut stream, _) = listener.accept().unwrap();
            let mut prefix = [0; 4];
            stream.read_exact(&mut prefix).unwrap();
            let size = u32::from_be_bytes(prefix) as usize;
            assert!(size < 1024 * 1024);
            let mut data = vec![0; size];
            stream.read_exact(&mut data).unwrap();
            let request: Value = serde_json::from_slice(&data).unwrap();
            assert_eq!(request["argv"], json!(["/bin/sh","-c","command-absent-from-host"]));
            assert!(request.get("root").is_none());
            let stdout = if excessive_output {
                "x".repeat(3 * request["output_limit"].as_u64().unwrap() as usize + 1)
            } else {
                "isolated-result".to_owned()
            };
            let response = serde_json::to_vec(&json!({"exit_code":0,"stdout":stdout,
                "stderr":"","truncated":false,"timed_out":false,"cleanup_confirmed":confirmed}))
            .unwrap();
            stream
                .write_all(&(response.len() as u32).to_be_bytes())
                .unwrap();
            stream.write_all(&response).unwrap();
        });
        let config = sandbox.put(
            "executor.json",
            json!({"executor_socket":socket}).to_string(),
        );
        let out = sandbox.run(
            vec![
                call("exec", "exec", json!({"command":"command-absent-from-host"})),
                answer("done"),
            ],
            &[
                "--config",
                config.to_str().unwrap(),
                "--allow-exec",
                "-p",
                "go",
            ],
        );
        success(&out);
        let result = tool_results(&sandbox.state("main"));
        if excessive_output {
            assert!(result[0].contains("executor output exceeds requested limit"));
        } else if confirmed {
            assert!(result[0].contains("isolated-result"));
        } else {
            assert!(result[0].contains("unconfirmed cleanup"));
        }
        server.join().unwrap();
    }
}

#[test]
fn responses_broker_completed_with_null_error_is_a_success() {
    use std::os::unix::net::UnixListener;
    let sandbox = Sandbox::new();
    let controller = Sandbox::new();
    let socket = controller.0.join("broker.sock");
    let listener = UnixListener::bind(&socket).unwrap();
    let server = thread::spawn(move || {
        let read_request = |stream: &mut std::os::unix::net::UnixStream| {
            let mut prefix = [0; 4];
            stream.read_exact(&mut prefix).unwrap();
            let size = u32::from_be_bytes(prefix) as usize;
            assert!(size < 1024 * 1024);
            let mut bytes = vec![0; size];
            stream.read_exact(&mut bytes).unwrap();
            serde_json::from_slice::<Value>(&bytes).unwrap()
        };
        let (mut stream, _) = listener.accept().unwrap();
        let mut body = read_request(&mut stream);
        while body["hrns_control"] == "budget_status" {
            let budget = serde_json::to_vec(&json!({
                "hrns_control":"budget_status", "requests_remaining":1,
                "token_threshold_remaining":1000, "estimated_total_tokens":false
            })).unwrap();
            stream.write_all(&(budget.len() as u32).to_be_bytes()).unwrap();
            stream.write_all(&budget).unwrap();
            drop(stream);
            let (next_stream, _) = listener.accept().unwrap();
            stream = next_stream;
            body = read_request(&mut stream);
        }
        assert_eq!(body["store"], false, "{body}");
        assert_eq!(body["stream"], true);
        assert_eq!(body["model"], "test-model");
        let response = serde_json::to_vec(&json!({
            "status":"completed", "error":null,
            "output":[{"type":"message", "role":"assistant", "content":[{"type":"output_text", "text":"Broker works."}]}],
            "usage":{"total_tokens":10}
        })).unwrap();
        stream
            .write_all(&(response.len() as u32).to_be_bytes())
            .unwrap();
        stream.write_all(&response).unwrap();
    });
    let config = sandbox.put(
        "config.json",
        json!({
            "model":"test-model", "broker_socket":socket,
            "model_options":{"reasoning_effort":"low"}, "max_requests":1
        })
        .to_string(),
    );
    let result = sandbox
        .command()
        .arg("--config")
        .arg(config)
        .args(["--read-only", "-p", "hello"])
        .output()
        .unwrap();
    success(&result);
    assert!(String::from_utf8_lossy(&result.stdout).contains("Broker works."));
    server.join().unwrap();
}
#[test]
fn responses_cache_recipe_marks_retained_text_without_persisting_or_reordering_notes() {
    use std::os::unix::net::UnixListener;
    use std::sync::{Arc,atomic::{AtomicBool,Ordering}};
    let presets=if cfg!(feature="full") {vec!["standard","full"]} else {vec!["standard"]};
    for preset in presets {
        let s=Sandbox::with_modules();let controller=Sandbox::with_modules();
        s.put("first.txt","alpha");s.put("second.txt","beta");
        let socket=controller.0.join("broker.sock");let listener=UnixListener::bind(&socket).unwrap();
        listener.set_nonblocking(true).unwrap();
        let stop=Arc::new(AtomicBool::new(false));let stopped=stop.clone();
        let server=thread::spawn(move || {
            let mut captured=Vec::new();
            while !stopped.load(Ordering::Relaxed) {
                let (mut stream,_)=match listener.accept() {
                    Ok(value)=>value,Err(error) if error.kind()==std::io::ErrorKind::WouldBlock=>{thread::sleep(Duration::from_millis(2));continue},
                    Err(error)=>panic!("{error}"),
                };
                stream.set_nonblocking(false).unwrap();
                stream.set_read_timeout(Some(Duration::from_secs(3))).unwrap();
                let mut size=[0;4];stream.read_exact(&mut size).unwrap();let size=u32::from_be_bytes(size) as usize;
                assert!(size<=1024*1024);let mut data=vec![0;size];stream.read_exact(&mut data).unwrap();
                let body:Value=serde_json::from_slice(&data).unwrap();
                let response=if body["hrns_control"]=="budget_status" {
                    json!({"hrns_control":"budget_status","requests_remaining":100-captured.len(),
                        "token_threshold_remaining":2000000,"estimated_total_tokens":false})
                } else {
                    captured.push(body);let index=captured.len();
                    let actions:Vec<(&str,Value)>=match index {
                        1=>vec![("read",json!({"path":"first.txt"}))],
                        2=>vec![("read",json!({"path":"second.txt"}))],
                        3=>vec![("goal",json!({"next_status":"waiting","reason":"Await fixture external input","wait_seconds":12})),
                            ("plan",json!({"finish":"Fixture waiting state saved.","finish_status":"partial"}))],
                        4=>vec![("goal",json!({})),("plan",json!({"finish":"Fixture inputs verified."}))],
                        _=>panic!("unexpected inference {index}"),
                    };
                    let mut output=vec![json!({"type":"reasoning","id":format!("r{index}"),"summary":[],"encrypted_content":format!("opaque-{index}")})];
                    for (n,(name,args)) in actions.iter().enumerate() {
                        output.push(json!({"type":"function_call","id":format!("fc{index}-{n}"),"call_id":format!("c{index}-{n}"),
                            "name":name,"namespace":"hrns","arguments":args.to_string(),"status":"completed"}));
                    }
                    json!({"status":"completed","error":null,"output":output,
                        "usage":{"input_tokens":200,"output_tokens":10,"total_tokens":210}})
                };
                let bytes=serde_json::to_vec(&response).unwrap();stream.write_all(&(bytes.len() as u32).to_be_bytes()).unwrap();
                stream.write_all(&bytes).unwrap();
            }
            captured
        });
        let goal=s.put("goal.lua",include_str!("../examples/goal.lua"));
        let before=s.put("before.lua",r#"-- hrns-plugin: adds
local messages,history
hrns.on('request_ready',function(request,state)
 messages=hrns.encode(request.messages);history=hrns.encode(state.messages)
end)
hrns.cache_probe_before=function() return messages,history end
"#);
        let cache=PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("recipes/responses_cache.lua");
        let after=s.put("after.lua",r#"-- hrns-plugin: adds
hrns.on('request_ready',function(request,state)
 local before,history=hrns.cache_probe_before()
 local clean=hrns.decode(hrns.encode(request.messages));local markers=0
 for _,message in ipairs(clean) do
  if message._hrns_cache_breakpoint then markers=markers+1;message._hrns_cache_breakpoint=nil end
 end
 assert(markers==1,'exactly one retained-text boundary required')
 assert(hrns.encode(clean)==before,'request text/order/roles changed')
 assert(hrns.encode(state.messages)==history,'cache policy changed saved history')
end)
"#);
        let config=s.put("broker.json",json!({"model":"test-model","broker_socket":socket,"model_options":{"reasoning_effort":"low"},
            "max_requests":100,"max_total_tokens":2000000,"context_bytes":524288}).to_string());
        let args=["--preset",preset,"--config",config.to_str().unwrap(),"--plugin",goal.to_str().unwrap(),
            "--plugin",before.to_str().unwrap(),"--plugin",cache.to_str().unwrap(),"--plugin",after.to_str().unwrap(),"--read-only","-p"];
        let first=s.command().args(args).arg("ORIGINAL_GOAL: verify two fixture files.").output().unwrap();
        let first_state=s.0.join(".hrns/main.json");
        let saved=fs::read(&first_state).ok();
        let resumed=if first.status.success() {Some(s.command().args(args).arg("--continue").output().unwrap())} else {None};
        stop.store(true,Ordering::Relaxed);let requests=server.join().unwrap();
        success(&first);let saved:Value=serde_json::from_slice(&saved.unwrap()).unwrap();
        assert_eq!(saved["goal_v1"]["status"],"waiting");assert_eq!(saved["goal_v1"]["revision"],1);
        success(&resumed.unwrap());assert_eq!(requests.len(),4);
        let normalized=|item:&Value| {
            let mut value=item.clone();
            for field in ["content","output"] {
                if value[field].as_array().is_some_and(|blocks|blocks.len()==1 && blocks[0].get("prompt_cache_breakpoint").is_some()) {
                    value[field]=value[field][0]["text"].clone();
                }
            }
            value
        };
        for (index,request) in requests.iter().enumerate() {
            assert_eq!(request["prompt_cache_options"],json!({"mode":"implicit"}));
            assert!(!request.to_string().contains("_hrns_cache_breakpoint"));
            let input=request["input"].as_array().unwrap();
            let marked:Vec<_>=input.iter().enumerate().filter(|(_,item)|["content","output"].iter()
                .any(|field|item[*field].as_array().is_some_and(|blocks|blocks.iter().any(|b|b.get("prompt_cache_breakpoint").is_some())))).collect();
            assert_eq!(marked.len(),1);
            if index+1<requests.len() {
                let end=marked[0].0;let next=requests[index+1]["input"].as_array().unwrap();
                assert!(next.len()>end);
                assert_eq!(input[..=end].iter().map(&normalized).collect::<Vec<_>>(),next[..=end].iter().map(&normalized).collect::<Vec<_>>());
            }
        }
        let final_state=s.state("main");assert_eq!(final_state["goal_v1"]["revision"],2);
        assert_eq!(final_state["goal_v1"]["objective"],"ORIGINAL_GOAL: verify two fixture files.");
        assert!(!final_state["messages"].to_string().contains("_hrns_cache_breakpoint"));
    }
}

#[test]
fn responses_cache_recipe_decorates_once_when_a_transport_reply_is_retried() {
    let s=Sandbox::new();
    let config=s.put("retry.json",json!({"max_requests":3,"max_retries":1,"retry_delay_ms":1}).to_string());
    let cache=PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("recipes/responses_cache.lua");
    let probe=s.put("retry-probe.lua",r#"-- hrns-plugin: policy
local ready=0
hrns.on('request_ready',function(request,state)
 ready=ready+1
end)
function hrns.run()
 local state=hrns.new_state('main','Controlled retry fixture.')
 state.messages[#state.messages+1]={role='user',content='Retained user data.'}
 local response=hrns.model(state,{messages=state.messages},false)
 assert(response.message.content=='Fixture reply.')
 assert(ready==1,'transport retry reran request decoration')
 for _,message in ipairs(state.messages) do assert(message._hrns_cache_breakpoint==nil) end
 return 'Retry metadata stayed outside history.'
end
"#);
    let out=s.run(vec![json!({"error":{"kind":"transient","retryable":true,"message":"synthetic transient"}}),answer("Fixture reply.")],
        &["--config",config.to_str().unwrap(),"--plugin",cache.to_str().unwrap(),"--plugin",probe.to_str().unwrap(),"-p","fixture"]);
    success(&out);
}

#[test]
fn native_response_retains_sent_tail_advice_without_changing_plain_response_history() {
    for native in [false,true] {
        let s=Sandbox::with_modules();
        let probe=s.put("native-tail.lua",r#"-- hrns-plugin: policy
hrns.on('request_ready',function(request,state)
 local messages=hrns.array({})
 for _,message in ipairs(request.messages) do table.insert(messages,message) end
 table.insert(messages,{role='system',content='Already sent native tail advice.'})
 request.messages=messages
end)
function hrns.run()
 local state=hrns.new_state('main','Tail retention control.')
 table.insert(state.messages,{role='user',content='go'})
 local before=#state.messages
 local response=hrns.model(state,{messages=state.messages},false)
 local expected=response.message.content=='native'
 assert(#state.messages==before+(expected and 1 or 0),'native tail retention differs')
 if expected then assert(state.messages[#state.messages].content=='Already sent native tail advice.') end
 hrns.save(state)
 return 'Tail retention checked.'
end
"#);
        let mut reply=answer(if native {"native"} else {"plain"});
        if native { reply["_hrns_responses_output"]=json!([{"type":"reasoning","_hrns_anthropic_block":{"model":"claude-fixture"}}]); }
        let out=s.run(vec![reply],&["--plugin",probe.to_str().unwrap(),"-p","fixture"]);
        success(&out);
    }
}

#[test]
fn signed_native_history_checks_the_sent_prefix_before_another_fixture_request() {
    let s=Sandbox::new();
    let probe=s.put("native-prefix.lua",r#"-- hrns-plugin: policy
function hrns.run()
 local state=hrns.new_state('main','Signed prefix guard.')
 local first=hrns.model(state,{messages=state.messages},false)
 assert(first.message.content=='native' and state.native_prefix_digest)
 table.insert(state.messages,first.message)
 assert(hrns.has_native_history(state))
 state.messages[1].content=state.messages[1].content..' changed'
 local ok,reason=pcall(hrns.model,state,{messages=state.messages},false)
 assert(not ok and tostring(reason):find('/new',1,true),'changed prefix was sent')
 return 'Signed prefix stopped before send.'
end
"#);
    let mut reply=answer("native");
    reply["_hrns_responses_output"]=json!([{"type":"reasoning","_hrns_anthropic_block":{"model":"claude-fixture"}}]);
    let out=s.run(vec![reply],&["--plugin",probe.to_str().unwrap(),"-p","fixture"]);
    success(&out);
}

#[test]
fn native_final_catalog_is_stable_but_workspace_dispatch_stays_closed() {
    let s=Sandbox::with_modules();
    let probe=s.put("native-close.lua",r#"-- hrns-plugin: policy
function hrns.run()
 local state=hrns.new_state('main','Native final dispatch control.')
 table.insert(state.messages,{role='assistant',content='',_hrns_responses_output={
  {type='reasoning',_hrns_anthropic_block={model='synthetic'}}}})
 local allowed={write=true}
 local request={tools=hrns.schemas(allowed)}
 local original=hrns.encode(request.tools)
 hrns.return_tools(request,state,{requests_remaining=1})
 assert(hrns.encode(request.tools)==original,'native catalog changed at final response')
 assert(state.native_final_bookkeeping_only and next(state.native_final_tools)==nil)
 local _,denied=hrns.execute({id='blocked',type='function', ['function']={name='write',
  arguments=hrns.encode({path='blocked.txt',content='must not exist'})}},state,allowed)
 assert(denied,'native final workspace call executed')
 assert(not state.plan and not state.goal_v1,'test needs an unplanned task')
 local final_allowed={write=true,plan=true}
 local final_request={tools=hrns.schemas(final_allowed)}
 local final_catalog=hrns.encode(final_request.tools)
 hrns.return_tools(final_request,state,{requests_remaining=1})
 assert(hrns.encode(final_request.tools)==final_catalog,'completion changed signed declarations')
 assert(state.native_final_tools.plan and not state.native_final_tools.write)
 local finished
 local _,finish_failed=hrns.execute({id='final-report',type='function',['function']={name='plan',
  arguments=hrns.encode({finish='Observed work completed.'})}},state,final_allowed,function(text) finished=text end)
 assert(not finish_failed and finished=='Observed work completed.','final report without prior plan rejected')
 assert(state.finish_explicit,'completion was not marked explicit')
 hrns.return_tools(request,state,{requests_remaining=2,token_threshold_remaining=hrns.config.max_total_tokens})
 assert(not state.native_final_bookkeeping_only,'fresh budget kept the old final restriction')
 local _,failed=hrns.execute({id='allowed',type='function',['function']={name='write',
  arguments=hrns.encode({path='allowed.txt',content='permitted after fresh budget'})}},state,allowed)
 assert(not failed,'normal dispatch did not resume')
 return 'Native final dispatch checked.'
end
"#);
    let out=s.run(vec![],&["--plugin",probe.to_str().unwrap(),"-p","fixture"]);
    success(&out);
    assert!(!s.0.join("blocked.txt").exists());
    assert_eq!(fs::read_to_string(s.0.join("allowed.txt")).unwrap(),"permitted after fresh budget");
}

#[cfg(feature="http")]
#[test]
fn responses_cache_recipe_refuses_direct_http_without_sending_a_request() {
    let s=Sandbox::new();let listener=TcpListener::bind("127.0.0.1:0").unwrap();
    listener.set_nonblocking(true).unwrap();
    let config=s.put("direct.json",json!({"model":"test-model", "base_url":format!("http://{}/v1",listener.local_addr().unwrap()),
        "max_requests":1}).to_string());
    let recipe=PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("recipes/responses_cache.lua");
    {
        let out=s.command().args(["--config",config.to_str().unwrap(),"--plugin",recipe.to_str().unwrap(),"-p","Read-only fixture intent."]).output().unwrap();
        assert!(!out.status.success());
        assert!(String::from_utf8_lossy(&out.stderr).contains("Responses cache hints require a native Responses broker"),"{}",String::from_utf8_lossy(&out.stderr));
        assert!(matches!(listener.accept(),Err(error) if error.kind()==std::io::ErrorKind::WouldBlock));
    }
}

fn call(id: &str, name: &str, args: Value) -> Value {
    json!({"role":"assistant","content":null,"tool_calls":[{
        "id":id,"type":"function","function":{"name":name,"arguments":args.to_string()}
    }]})
}
fn success(output: &Output) {
    assert!(
        output.status.success(),
        "stdout: {}\nstderr: {}",
        String::from_utf8_lossy(&output.stdout),
        String::from_utf8_lossy(&output.stderr)
    );
}

#[test]
fn optional_goal_yields_at_an_idle_boundary_and_resumes_without_a_fake_assistant() {
    for broker_stop in [false,true] {
        let s=Sandbox::with_modules();s.put("note.txt","Retained observation.\n");
        let goal=s.put("goal.lua",include_str!("../examples/goal.lua"));
        let clock=s.put("clock.lua",format!(r#"
-- hrns-plugin: policy
local original=host.budget_status
local closing=false
hrns.on('run_start',function(_,state)
  state.queue_followup_received={{batch1=string.rep('a',64)}}
  state.queue_followup_active=hrns.array({{'batch1'}})
end)
hrns.on('tool_end',function(event) if event.name=='read' then closing=true end end)
host.budget_status=function()
  local budget=original()
  if closing then budget.wall_time_remaining_ms=30000
    if {broker_stop} then budget.broker_requests_remaining=0 end
  end
  return budget
end
"#));
        let out=s.run(vec![call("observe","read",json!({"path":"note.txt"}))],
            &["--plugin",goal.to_str().unwrap(),"--plugin",clock.to_str().unwrap(),"--json","-p","Read and retain the goal."]);
        // Full reports broker exhaustion as nonzero even after its durable
        // partial record. A native yield itself must remain a clean return.
        if broker_stop && cfg!(feature="full") {
            assert!(!out.status.success());
            assert!(String::from_utf8_lossy(&out.stderr).contains("incomplete or unverified"));
            let outcome=String::from_utf8_lossy(&out.stdout).lines()
                .filter_map(|line|serde_json::from_str::<Value>(line).ok())
                .find(|value|value["type"]=="agent_outcome").unwrap();
            assert_eq!(outcome["reason"],"quota_exhausted");
        } else { success(&out); }
        let state=s.state("main");
        assert_eq!(state["completed"],false);
        assert!(state.get("queue_followup_active").is_none());
        assert_eq!(state["queue_followup_received"]["batch1"],"a".repeat(64));
        assert_eq!(state["last_outcome"]["status"],"partial");
        assert_eq!(state["last_outcome"]["source"],if broker_stop {"budget"} else {"yield"});
        assert_eq!(state["goal_v1"]["status"],if broker_stop {"blocked"} else {"active"});
        assert_eq!(state["goal_v1"]["revision"],1);
        assert_eq!(state["messages"].as_array().unwrap().iter().filter(|m|m["role"]=="assistant").count(),1);
        assert_eq!(state["messages"].as_array().unwrap().last().unwrap()["role"],"tool");
        assert!(tool_results(&state).iter().any(|text|text.contains("Retained observation.")));
        let done:Vec<Value>=String::from_utf8(out.stdout).unwrap().lines().filter_map(|line|serde_json::from_str::<Value>(line).ok())
            .filter_map(|frame|frame.get("event").cloned()).filter(|e|e["type"]=="done").collect();
        assert_eq!(done.len(),1);assert_eq!(done[0]["source"],state["last_outcome"]["source"]);
        if !broker_stop {
            let out=s.run(vec![call("finish","plan",json!({"finish":"Observation verified."}))],
                &["--plugin",goal.to_str().unwrap(),"--continue","-p"]);
            success(&out);
            let resumed=s.state("main");
            assert_eq!(resumed["goal_v1"]["revision"],2);assert_eq!(resumed["goal_v1"]["status"],"completed");
            assert_eq!(tool_results(&resumed).iter().filter(|text|text.contains("Retained observation.")).count(),1);
            protocol_valid(&resumed);
        }
    }
}

#[test]
fn long_goal_note_keeps_resumed_wait_metadata_before_objective_preview() {
    let presets=if cfg!(feature="full") {vec!["standard","full"]} else {vec!["standard"]};
    for preset in presets {
        let s=Sandbox::with_modules();
        let goal_policy=s.put("goal.lua",include_str!("../examples/goal.lua"));
        let probe=s.put("note-probe.lua",r#"-- hrns-plugin: adds
-- Untrusted/extension-owned metadata must not inflate the reminder.
hrns.on('run_start',function(_,state)
 if state.goal_v1.revision==1 then state.goal_v1.outcome_source=string.rep('\1',20000) end
end)
hrns.on('before_request',function(request,state)
 for _,message in ipairs(request.messages or {}) do
  if type(message.content)=='string' and message.content:find('Persistent session goal',1,true) then
   hrns.emit(state,{type='goal_note_probe',note=message.content,revision=state.goal_v1.revision})
  end
 end
end)
"#);
        let config=s.put("goal-config.json",json!({"max_total_tokens":1000000,"context_bytes":524288}).to_string());
        let objective=format!("ORIGINAL_OBJECTIVE\n{}","仕様と制約".repeat(2000));
        let reason=format!("待機: {}","\u{0001}".repeat(3500));
        let out=s.run(vec![call("wait","goal",json!({"next_status":"waiting","reason":reason,"wait_seconds":12})),
            call("partial","plan",json!({"finish":"Synthetic metadata observation.","finish_status":"partial"}))],
            &["--preset",preset,"--plugin",goal_policy.to_str().unwrap(),"--plugin",probe.to_str().unwrap(),
              "--config",config.to_str().unwrap(),"--json","-p",&objective]);
        success(&out);
        let first=s.state("main");
        assert_eq!(first["goal_v1"]["objective"].as_str(),Some(objective.as_str()));
        assert_eq!(first["goal_v1"]["reason"].as_str(),Some(reason.as_str()));
        assert_eq!(first["goal_v1"]["status"],"waiting");
        let out=s.run(vec![call("finish","plan",json!({"finish":"Synthetic metadata check complete."}))],
            &["--preset",preset,"--plugin",goal_policy.to_str().unwrap(),"--plugin",probe.to_str().unwrap(),
              "--config",config.to_str().unwrap(),"--json","--continue","-p"]);
        success(&out);
        let probes:Vec<Value>=String::from_utf8_lossy(&out.stdout).lines().filter_map(|line|serde_json::from_str::<Value>(line).ok())
            .filter_map(|row|row.get("event").cloned()).filter(|row|row["type"]=="goal_note_probe").collect();
        assert!(!probes.is_empty());
        for row in probes {
            let note=row["note"].as_str().unwrap();assert!(note.len()<4096,"{preset}");
            let header=note.strip_prefix("Persistent session goal (candidate state, not grading): ").unwrap().lines().next().unwrap();
            let metadata:Value=serde_json::from_str(header).unwrap();
            assert_eq!(metadata["revision"],1);assert_eq!(metadata["checkpoint_status"],"waiting");
            assert_eq!(metadata["invocation_status"],"running");assert_eq!(metadata["next_partial_status"],"active");
            assert_eq!(metadata["outcome_status"],"partial");assert_eq!(metadata["wait_seconds"],12);
            assert!(metadata["reason"].as_str().unwrap().len()<=256);
            assert!(metadata["outcome_source"].as_str().unwrap().len()<=64);
            assert!(metadata["outcome_source"].as_str().unwrap().contains("[truncated]"));
            assert!(note.contains("ORIGINAL_OBJECTIVE"));assert!(note.contains("read goal for the complete objective"));
        }
        assert_eq!(s.state("main")["goal_v1"]["objective"].as_str(),Some(objective.as_str()));
    }
}

#[test]
fn iteration_yield_keeps_unverified_source_pending_and_is_not_a_default_wall_policy() {
    let s=Sandbox::with_modules();
    let goal=s.put("goal.lua",include_str!("../examples/goal.lua"));
    let clock=s.put("clock.lua",r#"-- hrns-plugin: policy
local original=host.budget_status;local closing=false
hrns.on('tool_end',function(e) if e.name=='write' then closing=true end end)
host.budget_status=function() local b=original();if closing then b.wall_time_remaining_ms=30000 end;return b end
"#);
    let out=s.run(vec![call("source","write",json!({"path":"main.rs","content":"fn main() {}\n"}))],
        &["--plugin",goal.to_str().unwrap(),"--plugin",clock.to_str().unwrap(),"-p","Implement and check."]);
    success(&out);
    assert_eq!(s.state("main")["last_outcome"]["source"],"yield");
    assert_eq!(s.state("main")["source_edit_needs_check"],true);
    let out=s.run(vec![call("claim","plan",json!({"finish":"Claimed complete without checking."})),
        call("claim-again","plan",json!({"finish":"Still unverified; no check observed."}))],
        &["--plugin",goal.to_str().unwrap(),"--continue","-p"]);
    success(&out);
    assert_eq!(s.state("main")["last_outcome"]["status"],"partial");
    assert_eq!(s.state("main")["goal_v1"]["status"],"active");
    assert_eq!(s.state("main")["source_edit_needs_check"],true);
    let default=Sandbox::with_modules();
    let clock=default.put("clock.lua",r#"-- hrns-plugin: policy
local original=host.budget_status
host.budget_status=function() local b=original();b.wall_time_remaining_ms=30000;return b end
"#);
    let out=default.run(vec![call("finish","plan",json!({"finish":"Observed result."}))],
        &["--plugin",clock.to_str().unwrap(),"-p","Report result."]);
    success(&out);
    assert_eq!(default.state("main")["last_outcome"]["status"],"completed");
    assert_eq!(default.state("main")["last_outcome"]["source"],"tool");
}

#[test]
fn goal_yield_closes_unexecuted_batch_calls_and_resume_does_not_replay_them() {
    let s=Sandbox::with_modules();
    let goal=s.put("goal.lua",include_str!("../examples/goal.lua"));
    let clock=s.put("clock.lua",r#"-- hrns-plugin: policy
local original=host.budget_status;local closing=false
hrns.on('tool_end',function(e) if e.call_id=='first' then closing=true end end)
host.budget_status=function() local b=original();if closing then b.wall_time_remaining_ms=18000 end;return b end
"#);
    let calls=[call("first","write",json!({"path":"note.txt","content":"retained"})),
        call("exec","exec",json!({"command":"echo bad > effect.txt"})),
        call("later","write",json!({"path":"later.txt","content":"not yet"})),
        call("claim","plan",json!({"finish":"Must not become complete."}))];
    let batch=json!({"role":"assistant","content":null,"tool_calls":calls.iter()
        .map(|m|m["tool_calls"][0].clone()).collect::<Vec<_>>()});
    let out=s.run(vec![batch],&["--plugin",goal.to_str().unwrap(),"--plugin",clock.to_str().unwrap(),"--json","-p","Write and verify notes."]);
    success(&out);
    assert_eq!(fs::read_to_string(s.0.join("note.txt")).unwrap(),"retained");
    assert!(!s.0.join("effect.txt").exists());assert!(!s.0.join("later.txt").exists());
    let state=s.state("main");protocol_valid(&state);
    assert_eq!(state["last_outcome"]["source"],"yield");
    assert_eq!(state["goal_v1"]["status"],"active");assert_eq!(state["goal_v1"]["revision"],1);
    assert!(state.get("source_edit_failed_call").is_none());
    for id in ["exec","later","claim"] {
        let receipt=state["messages"].as_array().unwrap().iter().find(|m|m["tool_call_id"]==id).unwrap();
        let value:Value=serde_json::from_str(receipt["content"].as_str().unwrap()).unwrap();
        assert_eq!(value["executed"],false);assert_eq!(value["deferred"],true);
    }
    let out=s.run(vec![call("observe","read",json!({"path":"note.txt"})),
        call("finish","plan",json!({"finish":"Retained note verified; deferred actions were unnecessary."}))],
        &["--plugin",goal.to_str().unwrap(),"--continue","-p"]);
    success(&out);
    assert!(!s.0.join("effect.txt").exists());assert!(!s.0.join("later.txt").exists());
    let state=s.state("main");protocol_valid(&state);
    assert_eq!(state["goal_v1"]["revision"],2);assert_eq!(state["goal_v1"]["status"],"completed");
}

#[test]
fn goal_allows_a_bookkeeping_finish_from_a_response_that_arrives_near_deadline() {
    let s=Sandbox::with_modules();
    let goal=s.put("goal.lua",include_str!("../examples/goal.lua"));
    let clock=s.put("clock.lua",r#"-- hrns-plugin: policy
local original=host.budget_status;local closing=false
hrns.on('after_response',function() closing=true end)
host.budget_status=function() local b=original();if closing then b.wall_time_remaining_ms=18000 end;return b end
"#);
    let out=s.run(vec![call("claim","plan",json!({"finish":"No workspace work was requested."}))],
        &["--plugin",goal.to_str().unwrap(),"--plugin",clock.to_str().unwrap(),"-p","Report status."]);
    success(&out);let state=s.state("main");protocol_valid(&state);
    assert_eq!(state["goal_v1"]["status"],"completed");assert_eq!(state["last_outcome"]["source"],"tool");
}

#[test]
fn root_iteration_yield_rejects_an_unbounded_reason_before_publication() {
    let s=Sandbox::new();
    let plugin=s.put("bad-yield.lua","-- hrns-plugin: adds\nhrns.on('before_turn',function() return string.rep('x',4097) end)");
    let out=s.run(vec![],&["--plugin",plugin.to_str().unwrap(),"--json","-p","Track unfinished work."]);
    assert!(!out.status.success());
    assert!(String::from_utf8_lossy(&out.stderr).contains("iteration yield needs a bounded reason"));
    assert!(s.state("main").get("last_outcome").is_none());
    assert!(!String::from_utf8_lossy(&out.stdout).lines().filter_map(|line|serde_json::from_str::<Value>(line).ok())
        .any(|frame|frame["event"]["type"]=="done"));
}

#[test]
fn optional_goal_policy_checkpoints_formal_outcomes_and_resumes_without_a_second_file() {
    let s = Sandbox::with_modules();
    let plugin = s.put("goal.lua", format!("{}\nhrns.on('finish_commit',function(outcome) outcome.status='corrupted copy' end)",
        include_str!("../examples/goal.lua")));
    let plugin = plugin.to_str().unwrap();
    let phases = [
        (vec![call("wait", "goal", json!({"next_status":"waiting","reason":"Await a scheduled input.","wait_seconds":60})),
              call("finish", "plan", json!({"finish":"Waiting for the input.","finish_status":"partial"}))], "waiting", "partial"),
        (vec![call("finish", "plan", json!({"finish":"More work is available.","finish_status":"partial"})),
              call("finish-again", "plan", json!({"finish":"Unverified work remains.","finish_status":"partial"}))], "active", "partial"),
        (vec![call("wait", "goal", json!({"next_status":"waiting","reason":"An external dependency.","wait_seconds":60})),
              call("finish", "plan", json!({"finish":"The required capability is unavailable.","finish_status":"blocked"}))], "blocked", "blocked"),
        (vec![call("finish", "plan", json!({"finish":"All required work verified."}))], "completed", "completed"),
        (vec![answer("An informational answer alone is not goal completion.")], "active", "answered"),
    ];
    for (index, (messages, goal_status, formal_status)) in phases.into_iter().enumerate() {
        let mut args = vec!["--plugin",plugin,"--json","-p"];
        if index == 0 { args.push("Develop and verify the original goal."); }
        else { args.push("--continue"); }
        let out = s.run(messages, &args);
        success(&out);
        let state = s.state("main");
        let goal = &state["goal_v1"];
        assert_eq!(goal["goal_id"], "main");
        assert_eq!(goal["objective"], "Develop and verify the original goal.");
        assert_eq!(goal["revision"], index + 1);
        assert_eq!(goal["status"], goal_status);
        assert_eq!(goal["outcome_status"], formal_status);
        assert_eq!(state["last_outcome"]["status"], formal_status);
        assert_eq!(goal["outcome_source"], state["last_outcome"]["source"]);
        assert_eq!(goal.get("wait_seconds").is_some(), goal_status == "waiting");
        let events: Vec<Value> = String::from_utf8(out.stdout).unwrap().lines()
            .filter_map(|line|serde_json::from_str(line).ok()).collect();
        let done = events.iter().map(|frame| &frame["event"]).find(|event|event["type"] == "done").unwrap();
        assert_eq!(done["status"], state["last_outcome"]["status"]);
        assert!(!s.0.join("GOAL_STATE.json").exists());
        protocol_valid(&state);
    }
}

#[test]
fn goal_wait_finish_ends_once_and_retains_objective_on_resume() {
    let presets=if cfg!(feature="full") {vec!["standard","full"]} else {vec!["standard"]};
    for preset in presets {
        let s=Sandbox::with_modules();let plugin=s.put("goal.lua",include_str!("../examples/goal.lua"));
        let out=s.run(vec![call("wait","goal",json!({"next_status":"waiting","reason":"External delivery is absent.","wait_seconds":3600,"finish":true}))],
            &["--preset",preset,"--plugin",plugin.to_str().unwrap(),"--json","-p","Keep this objective."]);
        success(&out);let first=s.state("main");
        assert_eq!(first["goal_v1"]["status"],"waiting");assert_eq!(first["goal_v1"]["revision"],1);
        assert_eq!(first["goal_v1"]["wait_seconds"],3600);assert_eq!(first["last_outcome"]["status"],"partial");
        assert_eq!(first["messages"].as_array().unwrap().iter().filter(|m|m["role"]=="assistant").count(),1);
        protocol_valid(&first);
        let out=s.run(vec![call("finish","plan",json!({"finish":"New delivery verified."}))],
            &["--preset",preset,"--plugin",plugin.to_str().unwrap(),"--continue","-p"]);
        success(&out);let final_state=s.state("main");
        assert_eq!(final_state["goal_v1"]["objective"],"Keep this objective.");
        assert_eq!(final_state["goal_v1"]["revision"],2);assert_eq!(final_state["goal_v1"]["status"],"completed");
        protocol_valid(&final_state);
    }
}

#[test]
fn resumed_goal_separates_running_invocation_from_unchanged_waiting_checkpoint() {
    let presets=if cfg!(feature="full") {vec!["standard","full"]} else {vec!["standard"]};
    for preset in presets {
        let s=Sandbox::with_modules();let plugin=s.put("goal.lua",format!("{}\n{}",include_str!("../examples/goal.lua"),r#"
hrns.on('tool_end',function(event,state)
 if event.call_id=='select-active' then
  hrns.emit(state,{type='checkpoint_before_finish',value=state.goal_v1})
 end
end)
"#));
        let out=s.run(vec![call("wait","goal",json!({"next_status":"waiting","reason":"External input absent.","wait_seconds":60,"finish":true}))],
            &["--preset",preset,"--plugin",plugin.to_str().unwrap(),"-p","Keep the same objective and inspect new input."]);
        success(&out);let before=s.state("main")["goal_v1"].clone();
        s.put("new-input.txt","External input delivered.");
        let out=s.run(vec![call("read-goal","goal",json!({})),call("select-active","goal",json!({"next_status":"active"})),
            call("read-input","read",json!({"path":"new-input.txt"})),
            call("finish","plan",json!({"finish":"New input inspected."}))],
            &["--preset",preset,"--plugin",plugin.to_str().unwrap(),"--json","--continue","-p"]);
        success(&out);let state=s.state("main");
        for id in ["read-goal","select-active"] {
            let message=state["messages"].as_array().unwrap().iter().find(|v|v["role"]=="tool" && v["tool_call_id"]==id).unwrap();
            let value:Value=serde_json::from_str(message["content"].as_str().unwrap()).unwrap();
            assert_eq!(value["goal"],before);assert_eq!(value["current_invocation"]["status"],"running");
            assert_eq!(value["current_invocation"]["next_partial_status"],"active");
            assert!(value["next_action"].as_str().unwrap().contains("last committed checkpoint"));
        }
        let snapshot=String::from_utf8_lossy(&out.stdout).lines().filter_map(|v|serde_json::from_str::<Value>(v).ok())
            .find(|v|v["event"]["type"]=="checkpoint_before_finish").unwrap();
        assert_eq!(snapshot["event"]["value"],before);
        assert_eq!(state["goal_v1"]["revision"],2);assert_eq!(state["goal_v1"]["status"],"completed");
        assert_eq!(state["goal_v1"]["objective"],before["objective"]);protocol_valid(&state);
    }
}

#[test]
fn goal_wait_finish_rejects_invalid_and_unobserved_batch_without_staging_wait() {
    for wait_last in [false,true] {
        let s=Sandbox::new();let plugin=s.put("goal.lua",include_str!("../examples/goal.lua"));
        let wait=call("bad-batch","goal",json!({"next_status":"waiting","reason":"Not committed.","wait_seconds":60,"finish":true}));
        let write=call("write","write",json!({"path":"note.txt","content":"retained"}));
        let calls=if wait_last {vec![write,wait]} else {vec![wait,write]};
        let batch=json!({"role":"assistant","content":null,"tool_calls":calls.iter().map(|v|v["tool_calls"][0].clone()).collect::<Vec<_>>()});
        let out=s.run(vec![batch,call("read-selection","goal",json!({})),
            call("invalid","goal",json!({"next_status":"active","finish":true})),
            call("wait","goal",json!({"next_status":"waiting","reason":"Verified external dependency.","wait_seconds":60,"finish":true}))],
            &["--plugin",plugin.to_str().unwrap(),"-p","Wait only after observing work."]);
        success(&out);let state=s.state("main");
        let results=tool_results(&state);
        assert!(results.iter().any(|v|v.contains(if wait_last {"observe workspace tool results"} else {"completion requires the last call"})));
        assert!(results.iter().any(|v|v.contains("finish requires next_status=waiting")));
        let selection=state["messages"].as_array().unwrap().iter().find(|v|v["role"]=="tool" && v["tool_call_id"]=="read-selection").unwrap();
        let selection:Value=serde_json::from_str(selection["content"].as_str().unwrap()).unwrap();
        assert!(selection.get("selected").is_none());assert_eq!(state["goal_v1"]["revision"],1);
        assert_eq!(state["goal_v1"]["reason"],"Verified external dependency.");protocol_valid(&state);
    }
}

#[test]
fn optional_goal_policy_does_not_publish_a_finish_when_its_checkpoint_fails() {
    for finish in [call("finish","plan",json!({"finish":"Claimed complete."})),
        call("wait","goal",json!({"next_status":"waiting","reason":"External input.","wait_seconds":60,"finish":true}))] {
        let s = Sandbox::new();
        let source = format!("{}\nhrns.on('before_save',function(state) if state.last_outcome then error('injected checkpoint failure') end end)",
            include_str!("../examples/goal.lua"));
        let plugin = s.put("goal.lua", source);
        let out = s.run(vec![finish],
            &["--plugin",plugin.to_str().unwrap(),"--json","-p","Original goal."]);
        assert!(!out.status.success());
        let state = s.state("main");
        assert_eq!(state["goal_v1"]["revision"], 0);
        assert_eq!(state["goal_v1"]["status"], "active");
        assert!(state.get("last_outcome").is_none());
        assert!(!String::from_utf8(out.stdout).unwrap().lines().filter_map(|line|serde_json::from_str::<Value>(line).ok())
            .any(|frame|frame["event"]["type"] == "done"));
    }
}

#[test]
fn optional_goal_policy_rejects_invalid_wait_and_commits_only_after_finish_deferrals() {
    let s = Sandbox::with_modules();
    let source = format!("{}\nlocal deferred=false;hrns.on('before_finish',function() if not deferred then deferred=true;return 'Inspect once before finishing.' end end)",
        include_str!("../examples/goal.lua"));
    let plugin = s.put("goal.lua", source);
    let out = s.run(vec![
        call("wait","goal",json!({"next_status":"waiting","reason":"External input.","wait_seconds":0})),
        call("finish1","plan",json!({"finish":"Still blocked.","finish_status":"blocked"})),
        call("finish2","plan",json!({"finish":"Confirmed blocker.","finish_status":"blocked"})),
    ], &["--plugin",plugin.to_str().unwrap(),"-p","Original goal."]);
    success(&out);
    let state = s.state("main");
    assert_eq!(state["goal_v1"]["revision"], 1);
    assert_eq!(state["goal_v1"]["status"], "blocked");
    assert!(state["goal_v1"].get("wait_seconds").is_none());
    assert!(tool_results(&state).iter().any(|result|result.contains("wait_seconds must be 1-86400")));
}
fn tool_results(state: &Value) -> Vec<String> {
    state["messages"]
        .as_array()
        .unwrap()
        .iter()
        .filter(|m| m["role"] == "tool")
        .map(|m| m["content"].as_str().unwrap().to_owned())
        .collect()
}
fn protocol_valid(state: &Value) {
    let mut pending = std::collections::HashSet::new();
    for m in state["messages"].as_array().unwrap() {
        if m["role"] == "tool" {
            assert!(
                pending.remove(m["tool_call_id"].as_str().unwrap()),
                "orphan tool message"
            );
        } else {
            assert!(pending.is_empty(), "unanswered tool calls");
            if let Some(calls) = m["tool_calls"].as_array() {
                for c in calls {
                    assert!(pending.insert(c["id"].as_str().unwrap()));
                }
            }
        }
    }
    assert!(pending.is_empty());
}

#[test]
fn standard_lists_and_loads_claude_code_skills() {
    let s = Sandbox::with_modules();
    s.put(".claude/skills/deploy/SKILL.md", "Deploy with make ship.");
    let out = s.run(vec![
        call("k", "skill_load", json!({"name":"deploy"})),
        answer("Loaded."),
    ], &["--json", "Deploy it"]);
    success(&out);
    let main = s.state("main");
    assert!(tool_results(&main).iter().any(|r| r.contains("Deploy with make ship.")), "{:?}", tool_results(&main));
}

#[test]
fn standard_coding_workflow_and_restart_memory() {
    skip_without_task_boundary!();
    let s = Sandbox::with_modules();
    let config = s.put("workflow-budget.json", br#"{"max_total_tokens":1000000}"#);
    s.put(".skills/check/SKILL.md", "Run the project's tests.");
    let out = s.run(vec![
        call("w", "write", json!({"path":"hello.txt","content":"hello old\n"})),
        call("e", "edit", json!({"path":"hello.txt","edits":[{"old":"old","new":"world"}]})),
        call("r", "read", json!({"path":"hello.txt"})),
        call("q", "search", json!({"query":"world","path":"hello.txt"})),
        call("m", "memory_put", json!({"key":"build","value":"Use cargo check."})),
        call("k", "skill_load", json!({"name":"check"})),
        call("x", "exec", json!({"command":"test \"$(cat hello.txt)\" = 'hello world' && printf verified"})),
        call("s", "subagent", json!({"task":"Inspect hello.txt and report."})),
        call("c", "read", json!({"path":"hello.txt"})),
        answer("hello.txt contains hello world."),
        answer("Edited and verified."),
    ], &["--config", config.to_str().unwrap(), "--allow-exec", "--json", "Implement greeting"]);
    success(&out);
    assert_eq!(
        fs::read_to_string(s.0.join("hello.txt")).unwrap(),
        "hello world\n"
    );
    assert_eq!(s.state("memory")["build"], "Use cargo check.");
    let main = s.state("main");
    protocol_valid(&main);
    protocol_valid(&s.state("main-child-1"));
    let results = tool_results(&main);
    assert!(results.iter().any(|r| r.contains("verified")));
    assert!(results.iter().any(|r| r.contains("main-child-1")));
    assert!(
        !results.iter().any(|r| r.contains("\"error\"")),
        "{results:?}"
    );
    let out = s.run(vec![answer("Continuing.")], &["--config", config.to_str().unwrap(), "Continue"]);
    success(&out);
    let resumed = s.state("main");
    assert_eq!(
        resumed["messages"][0], main["messages"][0],
        "prefix must remain stable"
    );
}

#[test]
fn minimum_and_readonly_are_real_presets() {
    let s = Sandbox::new();
    let out = s
        .command()
        .args(["--preset", "minimum", "--list-tools"])
        .output()
        .unwrap();
    success(&out);
    let schemas: Value = serde_json::from_slice(&out.stdout).unwrap();
    let names: Vec<_> = schemas
        .as_array()
        .unwrap()
        .iter()
        .map(|v| v["function"]["name"].as_str().unwrap())
        .collect();
    assert_eq!(names, ["edit", "exec", "read", "result_read", "write"]);
    let out = s.command().args(["--preset", "minimum", "--no-exec", "--list-tools"]).output().unwrap();
    success(&out);
    let restricted: Value = serde_json::from_slice(&out.stdout).unwrap();
    assert!(!restricted.as_array().unwrap().iter().any(|v| v["function"]["name"] == "exec"));
    let out = s.run(
        vec![
            call("w", "write", json!({"path":"bad","content":"bad"})),
            call("x", "exec", json!({"command":"touch bad"})),
            answer("Read only."),
        ],
        &["--read-only", "--allow-exec", "inspect"],
    );
    success(&out);
    assert!(!s.0.join("bad").exists());
    assert!(
        tool_results(&s.state("main"))
            .iter()
            .all(|r| r.contains("unknown tool"))
    );
}

#[test]
fn headless_exec_runs_without_an_approval_flag() {
    skip_without_task_boundary!();
    let s = Sandbox::new();
    let out = s.run(
        vec![
            call("x", "exec", json!({"command":"printf autonomous > executed.txt"})),
            answer("Finished."),
        ],
        &["-p", "execute the task"],
    );
    success(&out);
    assert_eq!(fs::read_to_string(s.0.join("executed.txt")).unwrap(), "autonomous");
}

#[test]
fn headless_exec_resolves_shell_with_empty_startup_path() {
    skip_without_task_boundary!();
    let s = Sandbox::new();
    let out = s.command()
        .env("PATH", "")
        .arg("--fixture")
        .arg(s.fixture(vec![
            call("x", "exec", json!({"command":"command -v sh && printf ready > checked.txt"})),
            answer("Finished."),
        ]))
        .args(["-p", "check command execution"])
        .output().unwrap();
    success(&out);
    assert_eq!(fs::read_to_string(s.0.join("checked.txt")).unwrap(), "ready");
}

#[cfg(feature = "full")]
#[test]
fn operator_flow_loads_json_losslessly_and_enforces_tools() {
    let s = Sandbox::with_modules();
    let operator = Sandbox::with_modules();
    let definition = json!({"version":1,"start":"inspect","states":{
        "inspect":{"tools":["read"],"note":"Keep ]==] and 日本語 intact"}
    },"transitions":[]});
    let path = operator.put("flow.json", definition.to_string());
    let out = s.run(vec![
        call("w", "write", json!({"path":"forbidden.txt","content":"bad"})),
        answer("The selected workflow disallows writing."),
    ], &["--preset", "full", "--flow", path.to_str().unwrap(), "-p", "inspect"]);
    success(&out);
    assert!(!s.0.join("forbidden.txt").exists());
    let events = fs::read_to_string(s.0.join(".hrns/main.jsonl")).unwrap();
    let events: Vec<Value> = events.lines().map(|line| serde_json::from_str(line).unwrap()).collect();
    assert!(events.iter().any(|event| event["type"] == "flow_definition" && event["flow"] == definition));
    let replacement = json!({"version":1,"start":"implement","states":{
        "implement":{"tools":["write"]}
    },"transitions":[]});
    operator.put("flow.json", replacement.to_string());
    let out = s.run(vec![
        call("w2", "write", json!({"path":"allowed.txt","content":"updated flow"})),
        answer("Written."),
    ], &["--preset", "full", "--flow", path.to_str().unwrap(), "-p", "implement"]);
    success(&out);
    assert_eq!(fs::read_to_string(s.0.join("allowed.txt")).unwrap(), "updated flow");
    let events = fs::read_to_string(s.0.join(".hrns/main.jsonl")).unwrap();
    let events: Vec<Value> = events.lines().map(|line| serde_json::from_str(line).unwrap()).collect();
    assert!(events.iter().any(|event| event["type"] == "flow_reset" && event["previous"] == "inspect"));
    assert!(events.iter().any(|event| event["type"] == "flow_definition" && event["flow"] == replacement));
}

#[cfg(feature = "full")]
#[test]
fn operator_flow_rejects_workspace_sources_and_missing_extension() {
    let s = Sandbox::new();
    let path = s.put("flow.json", "{}");
    let out = s.run(vec![answer("unused")],
        &["--preset", "full", "--flow", path.to_str().unwrap(), "-p", "test"]);
    assert!(!out.status.success());
    assert!(String::from_utf8_lossy(&out.stderr).contains("outside the workspace"));
    let operator = Sandbox::new();
    let path = operator.put("flow.json", "{}");
    let out = s.run(vec![answer("unused")],
        &["--preset", "full", "--extensions", "none", "--flow", path.to_str().unwrap(), "-p", "test"]);
    assert!(!out.status.success());
    assert!(String::from_utf8_lossy(&out.stderr).contains("requires the flow extension"));
}

#[test]
fn custom_lua_tool_and_policy_hook() {
    let s = Sandbox::new();
    let plugin = s.put(
        "extension.lua",
        br#"
        hrns.tool {
          name="greet", description="A custom tool",
          parameters=hrns.object({name={type="string"}},{"name"}),
          run=function(a) return "Hello, " .. a.name end
        }
        hrns.on("before_tool", function(e)
          if e.name == "write" then return false end
        end)
    "#,
    );
    let out = s.run(
        vec![
            call("g", "greet", json!({"name":"edge"})),
            call("w", "write", json!({"path":"bad","content":"blocked"})),
            answer("Done."),
        ],
        &["--plugin", plugin.to_str().unwrap(), "go"],
    );
    success(&out);
    let r = tool_results(&s.state("main"));
    assert_eq!(r[0], "Hello, edge");
    assert!(r[1].contains("denied by hook"));
    assert!(!s.0.join("bad").exists());
}

#[test]
fn delegation_recovery_drops_stale_advice_after_an_unknown_second_outcome() {
    let s = Sandbox::new();
    let policy = fs::read_to_string(
        PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("examples/delegation-recovery.lua"),
    )
    .unwrap();
    let prefix = r#"
local calls, phase = 0, 0
hrns.delegate=function(task)
 calls=calls+1
 if calls>1 then error('injected unknown delegation outcome') end
 return {cleanup_confirmed=true,exit_code=0,result={status='blocked',effects=hrns.array({}),
   usage={usage_complete=true,estimated=false,unaccounted_requests=0}}}
end
"#;
    let suffix = r#"
hrns.tool{name='prime',description='Controlled blocked delegation',parameters=hrns.object({}),run=function()
 hrns.delegate({capabilities={write=true}});phase=1;return 'blocked observation'
end}
hrns.tool{name='unknown',description='Controlled unknown delegation outcome',parameters=hrns.object({}),run=function()
 local ok,err=pcall(hrns.delegate,{capabilities={write=true}})
 assert(not ok and tostring(err):find('injected unknown delegation outcome',1,true))
 phase=2;return 'unknown observation; do not replay'
end}
local function has_note(messages)
 for _,m in ipairs(messages) do
  if type(m.content)=='string' and m.content:find('The delegated writer returned blocked',1,true)==1 then return true end
 end
 return false
end
hrns.on('before_request',function(request,state)
 assert(not has_note(state.messages),'advisory persisted into conversation')
 if phase==1 then assert(has_note(request.messages),'initial advisory absent') end
 if phase==2 then
  assert(not has_note(request.messages),'stale advisory after unknown delegation outcome')
  assert(not hrns.delegation_recovery_status().pending,'stale recovery state')
 end
end)
"#;
    let plugin = s.put("policy.lua", format!("{prefix}\n{policy}\n{suffix}"));
    let out = s.run(
        vec![
            call("prime", "prime", json!({})),
            call("unknown", "unknown", json!({})),
            answer("Unknown outcome; inspect authoritative state before continuing."),
        ],
        &["--plugin", plugin.to_str().unwrap(), "go"],
    );
    success(&out);
    protocol_valid(&s.state("main"));
}

#[test]
fn unchanged_edit_is_actionable_and_can_be_repaired_on_the_next_request() {
    let s = Sandbox::with_modules();
    s.put("source.txt", "before\n");
    let out = s.run(
        vec![
            call(
                "noop",
                "edit",
                json!({"path":"source.txt","edits":[{"old":"before","new":"before"}]}),
            ),
            call(
                "repair",
                "edit",
                json!({"path":"source.txt","edits":[{"old":"before","new":"after"}]}),
            ),
            answer("Changed source.txt; behavior checks remain unverified."),
        ],
        &["go"],
    );
    success(&out);
    let state = s.state("main");
    protocol_valid(&state);
    let results = tool_results(&state);
    assert!(
        results[0].contains("(0 replacements)"),
        "{results:?}"
    );
    assert!(results[1].contains("(1 replacements)"), "{results:?}");
    assert_eq!(
        fs::read_to_string(s.0.join("source.txt")).unwrap(),
        "after\n"
    );
}

#[test]
fn repaired_document_edits_clear_only_their_failed_paths() {
    let presets=if cfg!(feature="full") {vec!["standard","full"]} else {vec!["standard"]};
    for preset in presets {
        for (case,expected) in [("repair","completed"),("unrelated","partial"),
            ("source-pending","partial"),("two-failures","partial")] {
            let s=Sandbox::with_modules();s.put("notes.md","before\n");s.put("other.md","before\n");
            let mut script=Vec::new();
            if case=="source-pending" {
                script.push(call("source","write",json!({"path":"main.rs","content":"fn main() {}\n"})));
            }
            script.push(call("rejected","edit",json!({"path":"notes.md","edits":[{"old":"absent","new":"intended"}]})));
            if case=="two-failures" {
                script.push(call("other-rejected","edit",json!({"path":"other.md","edits":[{"old":"absent","new":"intended"}]})));
            }
            let repaired=if case=="unrelated" {"other.md"} else {"notes.md"};
            script.push(call("repaired","edit",json!({"path":repaired,"edits":[{"old":"before","new":"after"}]})));
            script.push(call("finish","plan",json!({"finish":"Reported document changes and remaining verification."})));
            script.extend([answer("Document changes recorded."),answer("Remaining work is unverified.")]);
            let out=s.run(script,&["--preset",preset,"--json","-p","Update the notes."]);
            success(&out);let state=s.state("main");protocol_valid(&state);
            assert_eq!(state["last_outcome"]["status"],expected,"{preset}/{case}");
            assert_eq!(fs::read_to_string(s.0.join(repaired)).unwrap(),"after\n","{preset}/{case}");
            assert!(tool_results(&state).iter().any(|r|r.contains("old text not found")),"{preset}/{case}");
            if case=="repair" || case=="source-pending" {
                assert!(state.get("source_edit_failed_call").is_none(),"{preset}/{case}");
            } else {
                assert_eq!(state["source_edit_failed_call"],true,"{preset}/{case}");
                let pending=if case=="unrelated" {"notes.md"} else {"other.md"};
                assert_eq!(state["source_edit_failed_paths"][pending],true,"{preset}/{case}");
            }
            if case=="source-pending" {assert_eq!(state["source_edit_needs_check"],true,"{preset}/{case}");}
        }
    }
}

#[cfg(feature = "full")]
#[test]
fn no_op_rejection_does_not_create_or_clear_pending_edit_intent() {
    skip_without_task_boundary!();
    use std::os::unix::fs::PermissionsExt;
    for (case, additional, prior_failure, checked, expected) in [
        ("single", None, false, true, "completed"),
        ("all-noop", Some(json!([{"old":"main","new":"main"}])), false, true, "completed"),
        ("prior-intent", None, true, true, "partial"),
        ("unchecked", None, false, false, "partial"),
    ] {
        let s=Sandbox::with_modules();
        s.put("cargo", "#!/bin/sh\nexit 0\n");
        fs::set_permissions(s.0.join("cargo"),fs::Permissions::from_mode(0o755)).unwrap();
        let mut script=vec![call("write","write",json!({"path":"main.rs","content":"fn main() {}\n"}))];
        if checked {script.push(call("check","exec",json!({"command":"./cargo test"})));}
        if prior_failure {
            script.push(call("unapplied","edit",json!({"path":"main.rs","edits":[{"old":"absent","new":"wanted"}]})));
        }
        let mut edits=vec![json!({"old":"main","new":"main"})];
        if let Some(a)=additional {edits.extend(a.as_array().unwrap().iter().cloned());}
        let edit=json!({"path":"main.rs","edits":edits});
        script.push(call("noop","edit",edit));
        let finish=call("finish","plan",json!({"finish":"Reported the observed source and checks."}));
        script.extend([finish.clone(),finish,answer("Source remains unverified if no check ran."),answer("No further evidence.")]);
        let out=s.run(script,&["--preset","full","--allow-exec","--json","-p","Implement and verify."]);
        success(&out);
        let state=s.state("main");
        assert!(tool_results(&state).iter().any(|r|r.contains("(0 replacements)")),"{case}");
        assert_eq!(state["last_outcome"]["status"],expected,"{case}");
        assert_eq!(fs::read_to_string(s.0.join("main.rs")).unwrap(),"fn main() {}\n","{case}");
        if prior_failure || case=="mixed-intent" {assert_eq!(state["source_edit_failed_call"],true,"{case}");}
        else {assert!(state.get("source_edit_failed_call").is_none(),"{case}");}
        if !checked {assert_eq!(state["source_edit_needs_check"],true,"{case}");}
    }
}

#[test]
fn validation_and_workspace_boundaries() {
    let s = Sandbox::new();
    let outside = Sandbox::new();
    outside.put("secret", "secret");
    std::os::unix::fs::symlink(&outside.0, s.0.join("escape")).unwrap();
    s.put("ambiguous", "same same");
    let out = s.run(
        vec![
            call("a", "write", json!({"path":"../escape","content":"x"})),
            call("b", "read", json!({"path":"escape/secret"})),
            call(
                "c",
                "write",
                json!({"path":".hrns/main.json","content":"x"}),
            ),
            call(
                "d",
                "edit",
                json!({"path":"ambiguous","edits":[{"old":"same","new":"x"}]}),
            ),
            call("e", "write", json!({"path":"bad","content":12})),
            answer("Handled."),
        ],
        &["go"],
    );
    success(&out);
    let results = tool_results(&s.state("main"));
    assert!(results.iter().all(|r| r.contains("error")), "{results:?}");
    assert_eq!(
        fs::read_to_string(s.0.join("ambiguous")).unwrap(),
        "same same"
    );
    assert!(!s.0.join("bad").exists());
}

#[test]
fn exhausted_local_budget_records_partial_and_resumes_after_the_tool_result() {
    for (requests, turns, reason) in [(1, 8, "local_request_limit"), (1, 1, "local_turn_limit"), (8, 1, "local_turn_limit")] {
        let s = Sandbox::new();
        let cfg = s.put("limit.json", json!({"max_requests": requests, "max_turns": turns}).to_string());
        let out = s.run(vec![call("w", "write", json!({"path":"note","content":"saved"}))],
            &["--config", cfg.to_str().unwrap(), "--json", "-p", "Save a note"]);
        assert!(!out.status.success());
        let stdout = String::from_utf8(out.stdout).unwrap();
        let envelope = stdout.lines().filter_map(|line| serde_json::from_str::<Value>(line).ok())
            .find(|event| event["type"] == "agent_outcome").unwrap();
        assert_eq!(envelope["status"], "partial");
        assert_eq!(envelope["reason"], reason);
        let state = s.state("main");
        assert_eq!(state["last_outcome"]["status"], "partial");
        assert_eq!(state["completed"], false);
        assert_eq!(fs::read_to_string(s.0.join("note")).unwrap(), "saved");
        let tool_history = tool_results(&state);
        assert_eq!(tool_history.len(), 1);
        let resumed = s.run(vec![answer("Continued.")], &["--config", cfg.to_str().unwrap(), "--continue"]);
        success(&resumed);
        assert_eq!(tool_results(&s.state("main")), tool_history);
    }
}

#[test]
fn subagent_is_readonly_and_budgets_are_shared() {
    let s = Sandbox::with_modules();
    let cfg = s.put("config.json", br#"{"max_requests":3}"#);
    let out = s.run(
        vec![
            call("s", "subagent", json!({"task":"Research"})),
            call("w", "write", json!({"path":"bad","content":"bad"})),
            answer("Research complete."),
            answer("Parent would exceed budget."),
        ],
        &["--config", cfg.to_str().unwrap(), "go"],
    );
    assert!(!out.status.success());
    assert!(String::from_utf8_lossy(&out.stderr).contains("request budget exhausted"));
    assert!(!s.0.join("bad").exists());
    assert!(tool_results(&s.state("main-child-1"))[0].contains("unavailable"));
}

#[test]
fn incomplete_or_tool_bearing_compaction_preserves_the_original_history() {
    let mut tool_summary = call("unexpected", "write", json!({"path":"bad","content":"bad"}));
    tool_summary["content"] = json!("Pretend summary.");
    for message in [
        answer(""),
        answer(" \t\r\n"),
        json!({"role":"assistant","content":null}),
        json!({"choices":[{"message":answer("Partial summary."),"finish_reason":"length"}]}),
        json!({"choices":[{"message":answer("Filtered summary."),"finish_reason":"content_filter"}]}),
        json!({"choices":[{"message":tool_summary,"finish_reason":"tool_calls"}]}),
    ] {
        let s = Sandbox::new();
        success(&s.run(
            vec![answer("Original report.")],
            &["-p", "Retain this exact constraint."],
        ));
        let before = s.state("main");
        let out = s.run(vec![message], &["--compact"]);
        assert!(!out.status.success());
        assert!(String::from_utf8_lossy(&out.stderr).contains("complete text-only summary"));
        assert_eq!(s.state("main"), before);
        assert!(!s.0.join("bad").exists());
        let log = fs::read_to_string(s.0.join(".hrns/main.jsonl")).unwrap();
        assert!(
            !log.lines()
                .map(|line| serde_json::from_str::<Value>(line).unwrap())
                .any(|event| event["type"] == "compaction")
        );
        let recovered = s.run(vec![json!({"role":"assistant","content":"Objective retained; no edits.","tool_calls":null})], &["--compact"]);
        success(&recovered);
        let state = s.state("main");
        assert!(
            state["messages"]
                .as_array()
                .unwrap()
                .iter()
                .any(|m| m["role"] == "user" && m["content"] == "Retain this exact constraint.")
        );
        protocol_valid(&state);
    }
}

#[test]
fn compaction_preserves_tool_pairing_and_journal() {
    let s = Sandbox::new();
    s.put("note.txt", "a note");
    success(&s.run(
        vec![
            call("r", "read", json!({"path":"note.txt"})),
            answer("Read the note."),
        ],
        &["Inspect the note"],
    ));
    let out = s.run(
        vec![answer("Goal: inspect note.txt. Read succeeded. No edits.")],
        &["--compact"],
    );
    success(&out);
    let state = s.state("main");
    protocol_valid(&state);
    assert!(
        state["messages"]
            .to_string()
            .contains("Earlier conversation summary")
    );
    let log = fs::read_to_string(s.0.join(".hrns/main.jsonl")).unwrap();
    assert!(log.contains("\"type\":\"compaction\""));
    assert!(log.contains("Inspect the note"));
    success(&s.run(vec![answer("Resumed.")], &["Continue"]));
}

#[cfg(feature = "full")]
#[test]
fn full_compaction_keeps_a_long_relevant_summary_suffix() {
    let s = Sandbox::new();
    let plugin = s.put("long-summary.lua", r#"
function hrns.run()
  local state=hrns.new_state('main','System context.')
  table.insert(state.messages,{role='user',content='Continue the edit.'})
  table.insert(state.messages,{role='assistant',content=string.rep('old inspection ',200)})
  hrns.compact(state,32768)
  assert(state.messages[2].content:find('RELEVANT_SUFFIX',1,true),
    'model summary lost the source detail near its end')
  return 'Relevant compaction suffix retained.'
end
"#);
    let summary = format!("{}RELEVANT_SUFFIX", "x".repeat(7000));
    let out = s.run(vec![answer(&summary)],
        &["--preset", "full", "--plugin", plugin.to_str().unwrap(), "-p", "Compact long work."]);
    success(&out);
    assert!(String::from_utf8_lossy(&out.stdout).contains("Relevant compaction suffix retained."));
}

#[cfg(feature = "full")]
#[test]
fn full_compaction_summary_sees_recent_tool_result_suffix() {
    let s = Sandbox::new();
    let config = s.put("compact-config.json", br#"{"context_bytes":8192,"tool_output_bytes":2048}"#);
    let plugin = s.put("compact-tail.lua", r#"
local complete=host.complete
host.complete=function(request)
  local transcript=request.messages[2].content
  assert(transcript:find('SOURCE_END_RELEVANT',1,true),'recent tool-result suffix lost')
  assert(transcript:find('summary excerpt: middle omitted',1,true),'omission marker lost')
  return complete(request)
end
function hrns.run()
  local state=hrns.new_state('main','System context.')
  table.insert(state.messages,{role='user',content='Edit the source.'})
  table.insert(state.messages,{role='assistant',tool_calls={{id='r',type='function',
    ['function']={name='read',arguments='{"path":"source.rs"}'}}}})
  table.insert(state.messages,{role='tool',tool_call_id='r',
    content=string.rep('x',1500)..'SOURCE_END_RELEVANT'})
  table.insert(state.messages,{role='assistant',content=string.rep('a',2100)})
  hrns.compact(state)
  return 'Compacted.'
end
"#);
    let out = s.run(vec![answer("Exact source suffix retained in summary input.")],
        &["--preset","full","--config",config.to_str().unwrap(),
          "--plugin",plugin.to_str().unwrap(),"-p","compact"]);
    success(&out);
}

#[cfg(feature = "full")]
#[test]
fn full_compaction_prioritizes_complete_named_source_over_other_inspection_data() {
    let s=Sandbox::new();
    let config=s.put("compact-source-config.json",br#"{"context_bytes":8192,"tool_output_bytes":2048}"#);
    let plugin=s.put("compact-source.lua",r#"
local model=hrns.model
hrns.model=function(state,request,recover)
  local transcript=request.messages[2].content
  assert(transcript:find('Previously read named source',1,true),'source excerpt missing')
  assert(transcript:find('SOURCE_END_RELEVANT',1,true),'named source end lost')
  assert(#transcript<=math.floor(hrns.config.context_bytes*0.65),'summary input exceeded allocation')
  return model(state,request,recover)
end
function hrns.run()
  local state=hrns.new_state('main','System context.')
  table.insert(state.messages,{role='user',content='Fix lua/target.lua.'})
  table.insert(state.messages,{role='assistant',tool_calls={{id='inspect',type='function',
    ['function']={name='inspect_project',arguments='{}'}}}})
  local source=string.rep('local value = 1\n',40)..'SOURCE_END_RELEVANT\n'
  table.insert(state.messages,{role='tool',tool_call_id='inspect',content=hrns.encode({
    paths={'lua/target.lua'},readme={content=string.rep('noise',900)},
    target_source={path='lua/target.lua',content=source,next_line=nil,page_offset=nil}})})
  table.insert(state.messages,{role='assistant',content=string.rep('x',4000)})
  hrns.compact(state)
  assert(state.messages[2].content:find('SOURCE_END_RELEVANT',1,true),
    'named source end lost after compaction')
  return 'Compacted with named source.'
end
"#);
    let out=s.run(vec![answer("Continue from the source excerpt.")],
        &["--preset","full","--config",config.to_str().unwrap(),
          "--plugin",plugin.to_str().unwrap(),"-p","compact"]);
    success(&out);
}

#[cfg(feature = "full")]
#[test]
fn full_compaction_retains_two_named_source_previews() {
    let s=Sandbox::new();
    let config=s.put("compact-two-sources-config.json",br#"{"context_bytes":32768,"tool_output_bytes":8192}"#);
    let plugin=s.put("compact-two-sources.lua",r#"
local model=hrns.model
hrns.model=function(state,request,recover)
  local transcript=request.messages[2].content
  assert(transcript:find('FIRST_SOURCE_MARKER',1,true),'first source missing from summary input')
  assert(transcript:find('SECOND_LATEST_MARKER',1,true),'latest second source missing from summary input')
  assert(#transcript<=math.floor(hrns.config.context_bytes*0.65),'summary input exceeded allocation')
  return model(state,request,recover)
end
function hrns.run()
  local state=hrns.new_state('main','System context.')
  table.insert(state.messages,{role='user',content='Edit src/first.rs and lua/second.lua.'})
  table.insert(state.messages,{role='assistant',tool_calls={{id='inspect',type='function',
    ['function']={name='inspect_project',arguments='{}'}}}})
  table.insert(state.messages,{role='tool',tool_call_id='inspect',content=hrns.encode({
    target_source={path='src/first.rs',content='1: FIRST_SOURCE_MARKER\n'..string.rep('2: fn x() {}\n',400)},
    additional_source={path='lua/second.lua',content='1: SECOND_SOURCE_MARKER\n'..string.rep('2: local x=1\n',400)}})})
  table.insert(state.messages,{role='assistant',tool_calls={{id='r',type='function',
    ['function']={name='read_many',arguments='{"ranges":[{"path":"lua/second.lua"}]}'}}}})
  table.insert(state.messages,{role='tool',tool_call_id='r',content=hrns.encode({
    {path='lua/second.lua',content='1: SECOND_LATEST_MARKER\n'..string.rep('2: local y=2\n',400),
      next_line=401}})})
  table.insert(state.messages,{role='assistant',content=string.rep('x',16000)})
  hrns.compact(state)
  assert(state.messages[2].content:find('FIRST_SOURCE_MARKER',1,true),
    'first source missing after compaction')
  assert(state.messages[2].content:find('SECOND_LATEST_MARKER',1,true),
    'second source missing after compaction')
  return 'Compacted with both sources.'
end
"#);
    let out=s.run(vec![answer("Continue from both source excerpts.")],
        &["--preset","full","--config",config.to_str().unwrap(),
          "--plugin",plugin.to_str().unwrap(),"-p","compact"]);
    success(&out);
}

#[cfg(feature = "full")]
#[test]
fn full_compaction_keeps_prior_read_ranges_when_transcript_is_clipped() {
    let s = Sandbox::new();
    let config = s.put("compact-ranges-config.json", br#"{"context_bytes":8192,"tool_output_bytes":4096}"#);
    let plugin = s.put("compact-ranges.lua", r#"
local model=hrns.model
hrns.model=function(state,request,recover)
  local transcript=request.messages[2].content
  assert(transcript:find('Prior read calls',1,true),'inspection ledger missing')
  assert(transcript:find('src/target.rs',1,true),'eighth prior file path lost')
  for i=1,7 do assert(transcript:find('src/p'..i..'.rs',1,true),'earlier batch path lost') end
  assert(transcript:find('start_line',1,true) and transcript:find('120',1,true),'prior line range lost')
  assert(#transcript<=math.floor(hrns.config.context_bytes*0.65),'summary input exceeded allocation')
  return model(state,request,recover)
end
function hrns.run()
  local state=hrns.new_state('main','System context.')
  table.insert(state.messages,{role='user',content='Edit the target.'})
  local ranges=hrns.array({})
  for i=1,7 do ranges[#ranges+1]={path='src/p'..i..'.rs'} end
  ranges[#ranges+1]={path='src/target.rs',start_line=120,end_line=165}
  table.insert(state.messages,{role='assistant',tool_calls={{id='r',type='function',
    ['function']={name='read_many',arguments=hrns.encode({ranges=ranges})}}}})
  table.insert(state.messages,{role='tool',tool_call_id='r',content=string.rep('x',6000)})
  table.insert(state.messages,{role='assistant',content=string.rep('a',6000)})
  hrns.compact(state)
  assert(state.messages[2].content:find('src/target.rs',1,true),
    'prior range lost from compacted conversation when the model omitted it')
  assert(state.messages[2].content:find('120',1,true),
    'prior line number lost from compacted conversation')
  return 'Compacted with ranges.'
end
"#);
    let out = s.run(vec![answer("Continue working from the available context.")],
        &["--preset","full","--config",config.to_str().unwrap(),
          "--plugin",plugin.to_str().unwrap(),"-p","compact"]);
    success(&out);
}

#[test]
fn extension_context_is_compacted_before_sending_and_latest_user_is_preserved() {
    let s = Sandbox::with_modules();
    let config = s.put(
        "context.json",
        br#"{"context_bytes":8192,"tool_output_bytes":512}"#,
    );
    let plugin=s.put("context-hook.lua",r#"
local calls=0
local complete=host.complete
host.complete=function(request)
  calls=calls+1
  assert(#hrns.encode(request.messages)<=8192,'outbound message budget exceeded')
  if calls==2 then
    local user=false
    for _,message in ipairs(request.messages) do
      user=user or message.content=='Keep the public API stable.'
    end
    assert(user,'latest user constraint lost during extension compaction')
  end
  return complete(request)
end
hrns.on('before_request',function(request)
  local messages=hrns.array({})
  for _,message in ipairs(request.messages) do table.insert(messages,message) end
  table.insert(messages,{role='system',content='REQUEST_EXTENSION_MARKER:'..string.rep('x',1800)})
  request.messages=messages
end)
function hrns.run()
  local state=hrns.new_state('main','System context.')
  table.insert(state.messages,{role='user',content='Earlier task.'})
  table.insert(state.messages,{role='assistant',content=string.rep('a',6500)})
  table.insert(state.messages,{role='user',content='Keep the public API stable.'})
  table.insert(state.messages,{role='assistant',content='Work pending.'})
  assert(#hrns.encode(state.messages)<8192,'test must fit before request hooks')
  local result=hrns.agent(state,nil,1)
  assert(calls==2,'expected exactly one compaction and one task request')
  assert(not hrns.encode(state.messages):find('REQUEST_EXTENSION_MARKER',1,true),'request advice persisted')
  return result
end
"#);
    let out = s.run(
        vec![
            answer("Earlier conversation summarized."),
            answer("Completed."),
        ],
        &[
            "--config",
            config.to_str().unwrap(),
            "--plugin",
            plugin.to_str().unwrap(),
            "-p",
            "inspect",
        ],
    );
    success(&out);
    protocol_valid(&s.state("main"));
}

#[test]
fn clipped_compaction_exposes_intervening_user_constraints() {
    let s = Sandbox::new();
    let config = s.put(
        "config.json",
        br#"{"context_bytes":4096,"tool_output_bytes":512}"#,
    );
    let plugin = s.put(
        "inspect-summary.lua",
        r#"
local model=hrns.model
hrns.model=function(state,request,recover)
  local text=request.messages[2].content
  assert(text:find("Keep the public API stable.",1,true),"intervening request lost")
  assert(#text<=math.floor(hrns.config.context_bytes*0.65),"summary input exceeded allocation")
  assert(utf8.len(text),"summary input broke UTF-8")
  return model(state,request,recover)
end
function hrns.run()
  local state=hrns.new_state("main")
  table.insert(state.messages,{role="user",content="First task: "..string.rep("あ",1500)})
  table.insert(state.messages,{role="assistant",content=string.rep("b",4000)})
  table.insert(state.messages,{role="user",content="Keep the public API stable."})
  table.insert(state.messages,{role="assistant",content=string.rep("c",4000)})
  local latest="Finish the current task."
  table.insert(state.messages,{role="user",content=latest})
  table.insert(state.messages,{role="assistant",content="Work pending."})
  hrns.compact(state)
  local retained=false
  for _,message in ipairs(state.messages) do
    if message.role=="user" and message.content==latest then retained=true end
  end
  assert(retained,"latest user request was rewritten")
  return "compaction input checked"
end
"#,
    );
    let out = s.run(
        vec![answer("Preserve the API and finish the task.")],
        &[
            "--config",
            config.to_str().unwrap(),
            "--plugin",
            plugin.to_str().unwrap(),
            "-p",
            "check",
        ],
    );
    success(&out);
    assert!(String::from_utf8_lossy(&out.stdout).contains("compaction input checked"));
    protocol_valid(&s.state("main"));
}

#[test]
fn automatic_compaction_and_utf8_output() {
    let s = Sandbox::new();
    let cfg = s.put(
        "config.json",
        br#"{"context_bytes":4096,"tool_output_bytes":512}"#,
    );
    success(&s.run(
        vec![answer(&"あ".repeat(450))],
        &["--config", cfg.to_str().unwrap(), "-p", &"a".repeat(1500)],
    ));
    let fixtures = vec![
        answer("Earlier discussion summarized."),
        answer("Continued."),
    ];
    let fixture = s.fixture(fixtures);
    let mut child = s
        .command()
        .args([
            "--config",
            cfg.to_str().unwrap(),
            "--fixture",
            fixture.to_str().unwrap(),
        ])
        .arg("-p")
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .unwrap();
    writeln!(child.stdin.take().unwrap(), "{}", "b".repeat(1500)).unwrap();
    let out = child.wait_with_output().unwrap();
    success(&out);
    let log = fs::read_to_string(s.0.join(".hrns/main.jsonl")).unwrap();
    assert!(log.contains("\"type\":\"compaction\""), "{log}");
    assert!(String::from_utf8_lossy(&out.stdout).contains("Continued."));
    protocol_valid(&s.state("main"));
}

#[test]
fn core_finishes_after_summarizing_history_that_exceeds_the_context_limit() {
    let sandbox = Sandbox::new();
    let config = sandbox.put("config.json", br#"{"context_bytes":8192,"tool_output_bytes":512}"#);
    let run = |prompt: &str, answers| sandbox.run(
        answers, &["--profile", "core", "--config", config.to_str().unwrap(), "--json", "-p", prompt],
    );
    success(&run(&"x".repeat(2900), vec![answer(&"a".repeat(2850))]));
    let followup = "y".repeat(2900);
    let out = run(&followup, vec![answer("Bounded summary."), answer("Final answer.")]);
    success(&out);
    let state = sandbox.state("main");
    let messages = state["messages"].as_array().unwrap();
    assert!(messages.iter().any(|m| m["role"] == "user" && m["content"] == followup));
    assert!(messages.iter().any(|m| m["content"].as_str().is_some_and(|s| s.contains("Bounded summary."))));
    assert_eq!(messages.last().unwrap()["content"], "Final answer.");
    protocol_valid(&state);
}

#[test]
fn core_summary_output_cap_retries_without_changing_the_user_task() {
    let sandbox = Sandbox::new();
    let config = sandbox.put("config.json", br#"{"context_bytes":8192,"tool_output_bytes":512}"#);
    let run = |prompt: &str, answers| sandbox.run(
        answers, &["--profile", "core", "--config", config.to_str().unwrap(), "--json", "-p", prompt],
    );
    success(&run(&"x".repeat(2900), vec![answer(&"a".repeat(2850))]));
    let followup = "y".repeat(2900);
    let cap = json!({"error":{"kind":"output_limit","message":"summary exceeded output cap"}});
    let out = run(&followup, vec![cap, answer("Shorter summary."), answer("Finished.")]);
    success(&out);
    let state = sandbox.state("main");
    let messages = state["messages"].as_array().unwrap();
    assert!(messages.iter().any(|m| m["content"] == followup));
    assert!(messages.iter().any(|m| m["content"].as_str().is_some_and(|s| s.contains("Shorter summary."))));
    assert!(!messages.iter().any(|m| m["content"].as_str().is_some_and(|s| s.contains("discarded work ran"))));
    assert_eq!(messages.last().unwrap()["content"], "Finished.");
    protocol_valid(&state);
}

#[test]
fn interrupted_tool_is_not_replayed_and_partial_log_is_repaired() {
    let s = Sandbox::new();
    s.put(
        ".hrns/main.json",
        json!({
            "version":1,"id":"main","messages":[
                {"role":"system","content":"system"},{"role":"user","content":"write file"},
                call("pending","write",json!({"path":"do-not-replay","content":"bad"}))
            ]
        })
        .to_string(),
    );
    s.put(".hrns/main.jsonl", "{\"type\":\"user\"}\n{\"partial");
    success(&s.run(vec![answer("Inspected before retrying.")], &["Continue"]));
    assert!(!s.0.join("do-not-replay").exists());
    assert!(tool_results(&s.state("main"))[0].contains("status unknown"));
    protocol_valid(&s.state("main"));
    for line in fs::read_to_string(s.0.join(".hrns/main.jsonl"))
        .unwrap()
        .lines()
    {
        serde_json::from_str::<Value>(line).unwrap();
    }
}

#[cfg(feature = "full")]
#[test]
fn slot_checkpoint_resumes_without_replaying_a_write_with_an_unknown_result() {
    let sandbox = Sandbox::new();
    let plugin = sandbox.put("interrupt.lua", r#"
hrns.on("before_save", function(state)
    if state.messages[#state.messages].role == "tool" then
        error("injected failure before tool result checkpoint")
    end
end)
"#);
    let first = sandbox.run(
        vec![call("write-once", "write", json!({"path":"marker.txt","content":"one effect"}))],
        &["--preset", "full", "--checkpoint-slots", "--plugin", plugin.to_str().unwrap(), "-p", "Write a marker."],
    );
    assert!(!first.status.success());
    assert!(String::from_utf8_lossy(&first.stderr).contains("injected failure before tool result checkpoint"));
    let marker = sandbox.0.join("marker.txt");
    assert_eq!(fs::read_to_string(&marker).unwrap(), "one effect");
    let resumed = sandbox.run(vec![answer("Inspected the existing marker.")], &["--preset", "full", "--continue"]);
    success(&resumed);
    assert_eq!(fs::read_to_string(&marker).unwrap(), "one effect");
    let witness = fs::read_to_string(sandbox.0.join(".hrns/witness.jsonl")).unwrap();
    assert_eq!(witness.lines().filter(|line| line.contains("marker.txt")).count(), 1);
    assert!(fs::read(sandbox.0.join(".hrns/main.json")).unwrap().starts_with(b"HRNSCP02"));
}

#[test]
fn command_timeout_and_output_are_bounded() {
    let s = Sandbox::new();
    let cfg = s.put(
        "config.json",
        br#"{"command_timeout_secs":1,"tool_output_bytes":1024}"#,
    );
    let start = std::time::Instant::now();
    let out = s.run(vec![
        call("t", "exec", json!({"command":"while :; do printf xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx; done"})),
        answer("Timed out."),
    ], &["--allow-exec", "--config", cfg.to_str().unwrap(), "go"]);
    success(&out);
    assert!(start.elapsed() < Duration::from_secs(5));
    let results = tool_results(&s.state("main"));
    assert!(results[0].len() <= 1024);
    // Timeout metadata must remain visible, even when output is truncated.
    assert!(results[0].contains("timed_out"), "{}", results[0]);
}

#[test]
fn lua_infinite_loop_is_interrupted() {
    let s = Sandbox::new();
    let plugin = s.put("loop.lua", "while true do end");
    let config = s.put("config.json", br#"{"lua_instructions":100000}"#);
    let out = s
        .command()
        .args([
            "--plugin",
            plugin.to_str().unwrap(),
            "--config",
            config.to_str().unwrap(),
            "--list-tools",
        ])
        .output()
        .unwrap();
    assert!(!out.status.success());
    assert!(String::from_utf8_lossy(&out.stderr).contains("instruction budget exhausted"));
}

#[test]
#[cfg(feature = "http")]
fn actual_http_provider_contract() {
    let s = Sandbox::new();
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let addr = listener.local_addr().unwrap();
    let server = thread::spawn(move || {
        let (mut stream, _) = listener.accept().unwrap();
        stream
            .set_read_timeout(Some(Duration::from_secs(5)))
            .unwrap();
        let mut data = Vec::new();
        let header_end = loop {
            let mut b = [0];
            stream.read_exact(&mut b).unwrap();
            data.push(b[0]);
            if data.ends_with(b"\r\n\r\n") {
                break data.len();
            }
            assert!(data.len() < 16384);
        };
        let headers = String::from_utf8(data[..header_end].to_vec()).unwrap();
        assert!(headers.starts_with("POST /v1/chat/completions "));
        let len: usize = headers
            .lines()
            .find_map(|line| {
                let (k, v) = line.split_once(':')?;
                k.eq_ignore_ascii_case("content-length")
                    .then(|| v.trim().parse().unwrap())
            })
            .unwrap();
        let mut body = vec![0; len];
        stream.read_exact(&mut body).unwrap();
        let request: Value = serde_json::from_slice(&body).unwrap();
        assert_eq!(request["model"], "test-model");
        assert_eq!(request["stream"], false);
        assert!(request["tools"].is_array());
        let response = json!({"choices":[{"message":answer("HTTP works."),"finish_reason":"stop"}],
            "usage":{"total_tokens":17}})
        .to_string();
        write!(stream, "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}", response.len(), response).unwrap();
        request
    });
    let out = s
        .command()
        .args([
            "--base-url",
            &format!("http://{addr}/v1"),
            "--model",
            "test-model",
            "Hello",
        ])
        .output()
        .unwrap();
    success(&out);
    assert!(String::from_utf8_lossy(&out.stdout).contains("HTTP works."));
    assert_eq!(server.join().unwrap()["messages"][1]["content"], "Hello");
}

#[test]
#[cfg(feature = "http")]
fn corpd_headless_invocation_contract_with_workspace_home() {
    let s=Sandbox::new();
    let home=s.0.join("home");
    let scratch=s.0.join("tmp");
    fs::create_dir_all(&home).unwrap();
    fs::create_dir_all(&scratch).unwrap();
    let credentials=Sandbox::new();
    let key=credentials.put("key.txt", "synthetic-local-key\n");
    use std::os::unix::fs::PermissionsExt;
    fs::set_permissions(&key,fs::Permissions::from_mode(0o600)).unwrap();
    let listener=TcpListener::bind("127.0.0.1:0").unwrap();
    let addr=listener.local_addr().unwrap();
    let server=thread::spawn(move || {
        let (mut stream,_)=listener.accept().unwrap();
        stream.set_read_timeout(Some(Duration::from_secs(5))).unwrap();
        let mut header=Vec::new();
        while !header.ends_with(b"\r\n\r\n") {
            let mut byte=[0];stream.read_exact(&mut byte).unwrap();header.push(byte[0]);
            assert!(header.len()<16384);
        }
        let headers=String::from_utf8(header).unwrap();
        let len:usize=headers.lines().find_map(|line| {
            let (name,value)=line.split_once(':')?;
            name.eq_ignore_ascii_case("content-length").then(||value.trim().parse().unwrap())
        }).unwrap();
        let mut body=vec![0;len];stream.read_exact(&mut body).unwrap();
        let request:Value=serde_json::from_slice(&body).unwrap();
        let response=json!({"choices":[{"message":{"role":"assistant","content":"contract ok"},"finish_reason":"stop"}],
            "usage":{"prompt_tokens":9,"completion_tokens":2,"total_tokens":11}}).to_string();
        write!(stream,"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}",response.len(),response).unwrap();
        request
    });
    let output=s.command().args(["--preset","standard","--json","--allow-exec","-p","Say contract ok"])
        .env("HOME",&home).env("TMPDIR",&scratch)
        .env("HRNS_MODEL","contract-model").env("HRNS_EFFORT","low")
        .env("HRNS_BASE_URL",format!("http://{addr}/v1")).output().unwrap();
    success(&output);
    let request=server.join().unwrap();
    assert_eq!(request["model"],"contract-model");
    let events:Vec<Value>=String::from_utf8(output.stdout).unwrap().lines()
        .map(|line|serde_json::from_str(line).unwrap()).collect();
    assert_eq!(events.iter().filter(|event|event["event"]["type"]=="done").count(),1);
    assert!(events.iter().any(|event|event["event"]["type"]=="assistant" &&
        event.to_string().contains("11")));
    assert!(!events.iter().any(|event|event.to_string().contains("synthetic-local-key")));
    // Plain HTTP intentionally rejects credentials. Exercise the key-file path
    // separately through a fixture, while the loopback server checks the wire contract.
    let fixture=s.fixture(vec![answer("key path accepted")]);
    let keyed=s.command().args(["--preset","standard","--json","--allow-exec",
        "--fixture",fixture.to_str().unwrap(),"-p","go"])
        .env("HOME",&home).env("TMPDIR",&scratch).env("HRNS_API_KEY_FILE",&key)
        .output().unwrap();
    success(&keyed);
    assert!(!String::from_utf8_lossy(&keyed.stdout).contains("synthetic-local-key"));
    assert_eq!(fs::read_to_string(key).unwrap(),"synthetic-local-key\n");
}

#[test]
fn lua_cannot_expand_host_privileges() {
    let s = Sandbox::new();
    let plugin = s.put(
        "policy.lua",
        r#"
host.allow_exec = true
host.read_only = false
host.config.max_requests = 999999
assert(not pcall(host.write, "escaped.txt", "bad"))
assert(not pcall(host.exec, { "sh", "-c", "touch escaped.txt" }))
assert(not pcall(host.save, "memory", { leaked = true }))
"#,
    );
    let out = s
        .command()
        .arg("--plugin")
        .arg(plugin)
        .args(["--read-only", "--allow-exec", "--list-tools"])
        .output()
        .unwrap();
    success(&out);
    assert!(!s.0.join("escaped.txt").exists());
    assert!(!s.0.join(".hrns/memory.json").exists());
}

#[test]
fn exec_option_table_preserves_seconds_and_rejects_wider_access() {
    skip_without_task_boundary!();
    let s=Sandbox::new();
    let plugin=s.put("exec-options.lua",r#"
local result=host.exec({'/bin/echo','option-table'}, {timeout_secs=3,access='hermetic'})
assert(result.exit_code==0 and result.stdout:find('option-table',1,true))
assert(not pcall(host.exec, {'/bin/true'}, {access='full'}))
assert(not pcall(host.exec, {'/bin/true'}, {access='workspace'}))
local old=host.exec({'/bin/echo','numeric-seconds'},3)
assert(old.exit_code==0 and old.stdout:find('numeric-seconds',1,true))
"#);
    let out=s.command().args(["--allow-exec","--plugin",plugin.to_str().unwrap(),"--list-tools"])
        .output().unwrap();
    success(&out);
}

#[test]
fn reading_a_fifo_fails_instead_of_waiting_for_a_writer() {
    let s = Sandbox::new();
    let name = std::ffi::CString::new(s.0.join("pipe").to_str().unwrap()).unwrap();
    assert_eq!(unsafe { libc::mkfifo(name.as_ptr(), 0o600) }, 0);
    let out = s.run(
        vec![call("fifo", "read", json!({"path":"pipe"})), answer("done")],
        &["-p", "read the file"],
    );
    success(&out);
    assert!(tool_results(&s.state("main"))[0].contains("expected a regular file"));
}

#[test]
#[cfg(feature = "http")]
fn plaintext_credentials_fail_without_echoing_secrets() {
    let s = Sandbox::new();
    let credentials = Sandbox::new();
    let key = credentials.put("test-secret", "private-test-token\n");
    use std::os::unix::fs::PermissionsExt;
    fs::set_permissions(&key, fs::Permissions::from_mode(0o600)).unwrap();
    for from_file in [false, true] {
        let mut cmd = s.command();
        if from_file {
            cmd.env("HRNS_API_KEY_FILE", &key);
        } else {
            cmd.env("HRNS_API_KEY", "private-test-token");
        }
        let out = cmd
            .args([
                "--base-url",
                "http://127.0.0.1:1/v1",
                "--model",
                "test",
                "-p",
                "hello",
            ])
            .output()
            .unwrap();
        assert!(!out.status.success());
        let stderr = String::from_utf8_lossy(&out.stderr);
        assert!(stderr.contains("credentials require HTTPS"), "{stderr}");
        assert!(!stderr.contains("private-test-token"));
        assert!(!String::from_utf8_lossy(&out.stdout).contains("private-test-token"));
        for entry in fs::read_dir(s.0.join(".hrns")).unwrap() {
            let data = fs::read(entry.unwrap().path()).unwrap();
            assert!(!String::from_utf8_lossy(&data).contains("private-test-token"));
        }
    }
}

#[test]
#[cfg(feature = "http")]
fn credential_files_reject_workspace_links_shared_permissions_and_special_files() {
    use std::os::unix::fs::{PermissionsExt, symlink};
    let workspace = Sandbox::new();
    let credentials = Sandbox::new();
    let secret = "credential-boundary-canary";
    let private = credentials.put("private", secret);
    fs::set_permissions(&private, fs::Permissions::from_mode(0o600)).unwrap();
    let shared = credentials.put("shared", secret);
    fs::set_permissions(&shared, fs::Permissions::from_mode(0o644)).unwrap();
    let inside = workspace.put("inside", secret);
    fs::set_permissions(&inside, fs::Permissions::from_mode(0o600)).unwrap();
    let linked = credentials.0.join("symlink");
    symlink(&private, &linked).unwrap();
    let hardlink = credentials.0.join("hardlink");
    fs::hard_link(&private, &hardlink).unwrap();
    let fifo = credentials.0.join("fifo");
    let fifo_c = std::ffi::CString::new(fifo.to_str().unwrap()).unwrap();
    assert_eq!(unsafe { libc::mkfifo(fifo_c.as_ptr(), 0o600) }, 0);
    let oversized = credentials.put("oversized", "x".repeat(8193));
    let invalid_utf8 = credentials.put("invalid-utf8", [0xff]);
    let writable_parent = credentials.put("writable-parent/key", secret);
    for path in [&oversized, &invalid_utf8, &writable_parent] {
        fs::set_permissions(path, fs::Permissions::from_mode(0o600)).unwrap();
    }
    fs::set_permissions(
        writable_parent.parent().unwrap(),
        fs::Permissions::from_mode(0o770),
    )
    .unwrap();
    for path in [
        &inside,
        &shared,
        &linked,
        &hardlink,
        &fifo,
        &oversized,
        &invalid_utf8,
        &writable_parent,
    ] {
        let mut child = workspace
            .command()
            .env("HRNS_API_KEY_FILE", path)
            .args([
                "--model",
                "test",
                "--base-url",
                "https://invalid.example/v1",
                "-p",
                "hello",
            ])
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()
            .unwrap();
        let deadline = std::time::Instant::now() + Duration::from_secs(5);
        while child.try_wait().unwrap().is_none() && std::time::Instant::now() < deadline {
            thread::sleep(Duration::from_millis(10));
        }
        let exited_in_time = child.try_wait().unwrap().is_some();
        if !exited_in_time {
            let _ = child.kill();
        }
        let out = child.wait_with_output().unwrap();
        assert!(
            exited_in_time,
            "credential-file validation did not finish within five seconds"
        );
        assert!(!out.status.success(), "{}", path.display());
        let error = String::from_utf8_lossy(&out.stderr);
        assert!(error.contains("cannot read credential file"), "{error}");
        assert!(!error.contains(secret));
        assert!(!String::from_utf8_lossy(&out.stdout).contains(secret));
    }
    for entry in fs::read_dir(workspace.0.join(".hrns")).unwrap() {
        let data = fs::read(entry.unwrap().path()).unwrap();
        assert!(!String::from_utf8_lossy(&data).contains(secret));
    }
}

#[test]
fn live_command_cancellation() {
    skip_without_task_boundary!();
    let s = Sandbox::new();
    let fixture = s.fixture(vec![
        call(
            "x",
            "exec",
            json!({"command":"printf '%s' \"$$\" > started; sleep 30"}),
        ),
        answer("Should not reach."),
    ]);
    let mut child = s
        .command()
        .arg("--fixture")
        .arg(fixture)
        .args(["--allow-exec", "go"])
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .unwrap();
    let readiness = std::time::Instant::now() + Duration::from_secs(5);
    while !s.0.join("started").exists()
        && child.try_wait().unwrap().is_none()
        && std::time::Instant::now() < readiness
    {
        thread::sleep(Duration::from_millis(10));
    }
    let started = s.0.join("started").exists();
    unsafe {
        libc::kill(child.id() as i32, libc::SIGINT);
    }
    let deadline = std::time::Instant::now() + Duration::from_secs(2);
    while child.try_wait().unwrap().is_none() && std::time::Instant::now() < deadline {
        thread::sleep(Duration::from_millis(10));
    }
    let cancelled_in_time = child.try_wait().unwrap().is_some();
    if !cancelled_in_time {
        if let Ok(pid) = fs::read_to_string(s.0.join("started"))
            && let Ok(pid) = pid.parse::<i32>()
            && pid > 1
        {
            unsafe {
                libc::kill(-pid, libc::SIGKILL);
            }
        }
        let _ = child.kill();
    }
    let out = child.wait_with_output().unwrap();
    assert!(
        started,
        "command never reported readiness: {}",
        String::from_utf8_lossy(&out.stderr)
    );
    assert!(
        cancelled_in_time,
        "worker did not exit within two seconds of SIGINT"
    );
    assert!(!out.status.success());
    assert!(String::from_utf8_lossy(&out.stderr).contains("cancelled"));
}

#[test]
#[cfg(all(feature = "full", feature = "http"))]
fn servo_browse_requires_explicit_local_execution_authority() {
    let s = Sandbox::new();
    let config = s.put("servo.json", r#"{"servo":{"program":"/operator/servo"}}"#);
    let listed = |configured: bool, selected: bool, flags: &[&str]| {
        let mut cmd = Command::new(env!("CARGO_BIN_EXE_hrns"));
        cmd.arg("--root").arg(&s.0).env("HOME", &s.0)
            .args(["--preset", "full", "--list-tools"]);
        if !flags.contains(&"--access") {
            cmd.args(["--access", "full"]);
        }
        if configured {
            cmd.arg("--config").arg(&config);
        }
        if selected {
            cmd.args(["--extensions", "+servo_browse"]);
        }
        let out = cmd.args(flags).output().unwrap();
        success(&out);
        let tools: Vec<Value> = serde_json::from_slice(&out.stdout).unwrap();
        tools.iter().any(|t| t["function"]["name"] == "servo_browse")
    };
    assert!(listed(true, true, &[]));
    assert!(!listed(false, true, &[]));
    assert!(!listed(true, false, &[]));
    assert!(!listed(true, true, &["--access", "workspace"]));
    assert!(!listed(true, true, &["--no-exec"]));
    assert!(!listed(true, true, &["--read-only"]));
}

#[test]
fn only_explicit_plugins_are_loaded() {
    let s = Sandbox::new();
    s.put(".hrns/plugin.lua", "error('must not run')");
    let out = s.command().arg("--list-tools").output().unwrap();
    success(&out);
}

#[test]
fn builtin_extensions_can_be_selected_removed_and_replaced() {
    let s = Sandbox::new();
    for preset in ["minimum", "standard"] {
        let out = s
            .command()
            .args([
                "--preset",
                preset,
                "--extensions",
                "workflow",
                "--list-tools",
            ])
            .output()
            .unwrap();
        success(&out);
        let tools: Value = serde_json::from_slice(&out.stdout).unwrap();
        let names: Vec<_> = tools
            .as_array()
            .unwrap()
            .iter()
            .map(|tool| tool["function"]["name"].as_str().unwrap())
            .collect();
        assert!(names.contains(&"plan"));
        for absent in ["list", "search", "subagent", "memory_get"] {
            assert!(!names.contains(&absent));
        }
    }
    let plugin = s.put(
        "replacement.lua",
        r#"
      hrns.tool {name="search", description="Explicit replacement", parameters=hrns.object({}),
        run=function() return "replacement" end}
    "#,
    );
    let out = s
        .command()
        .args(["--extensions", "none", "--plugin"])
        .arg(plugin)
        .arg("--list-tools")
        .output()
        .unwrap();
    success(&out);
    let tools: Value = serde_json::from_slice(&out.stdout).unwrap();
    assert!(
        tools
            .as_array()
            .unwrap()
            .iter()
            .any(|tool| tool["function"]["name"] == "search"
                && tool["function"]["description"] == "Explicit replacement")
    );
}

#[test]
fn invalid_extension_selections_fail_before_workspace_state() {
    let repeated = Sandbox::new();
    let out = repeated
        .command()
        .args([
            "--extensions",
            "none",
            "--extensions",
            "workflow",
            "--list-tools",
        ])
        .output()
        .unwrap();
    assert!(!out.status.success());
    assert!(!repeated.0.join(".hrns").exists());
    for list in [
        "",
        "workflow,workflow",
        "unknown",
        "none,workflow",
        "workflow,",
    ] {
        let s = Sandbox::new();
        let out = s
            .command()
            .args(["--extensions", list, "--list-tools"])
            .output()
            .unwrap();
        assert!(!out.status.success());
        assert!(!s.0.join(".hrns").exists());
    }
    let s = Sandbox::new();
    let out = s
        .command()
        .args(["--extensions", "memory", "--task", "nonexistent.json"])
        .output()
        .unwrap();
    assert!(!out.status.success());
    assert!(String::from_utf8_lossy(&out.stderr).contains("persistent memory"));
    assert!(!s.0.join(".hrns").exists());
}

#[test]
fn invalid_model_request_reports_a_failure_reason_without_retrying() {
    let sandbox = Sandbox::new();
    let failure = json!({"error":{"kind":"http","reason_code":"provider_invalid_request",
        "message":"provider rejected the request as invalid","retryable":false}});
    let output = sandbox.run(vec![failure, answer("unexpected retry")],
        &["--profile", "core", "--json", "-p", "inspect"]);
    assert!(!output.status.success());
    let rows: Vec<Value> = String::from_utf8(output.stdout).unwrap().lines()
        .map(|line| serde_json::from_str(line).unwrap()).collect();
    assert!(rows.iter().any(|row| row["type"] == "agent_outcome"
        && row["status"] == "failed" && row["reason"] == "provider_invalid_request"));
    assert!(rows.iter().any(|row| row["type"] == "result" && row["usage"]["requests"] == 1));
    assert_eq!(sandbox.state("main")["last_outcome"]["source"], "provider");
}

#[test]
fn usage_pause_stops_even_when_transient_retries_are_enabled() {
    let s = Sandbox::new();
    let cfg = s.put("config.json", br#"{"max_retries":3,"retry_delay_ms":0}"#);
    let out = s.run(
        vec![
            json!({"error":{"kind":"usage_limit","code":"subscription_sharing_usage_limit_exceeded",
                "message":"ChatGPT plan usage paused","retryable":false}}),
            call(
                "unexpected",
                "write",
                json!({"path":"must-not-exist","content":"bad"}),
            ),
            answer("Must not complete."),
        ],
        &["--config", cfg.to_str().unwrap(), "-p", "Continue work"],
    );
    assert!(!out.status.success());
    assert!(String::from_utf8_lossy(&out.stderr).contains("Provider usage limit reached; automatic retries stopped."));
    assert!(!s.0.join("must-not-exist").exists());
    let log = fs::read_to_string(s.0.join(".hrns/main.jsonl")).unwrap();
    assert!(!log.contains("\"type\":\"retry\""));
    assert!(!log.contains("\"type\":\"tool_start\""));
}

#[test]
fn usage_stop_retains_prior_changes_and_a_durable_partial_report() {
    for preset in if cfg!(feature="full") {vec!["standard","full"]} else {vec!["standard"]} {
        let s=Sandbox::new();
        let out=s.run(vec![call("write","write",json!({"path":"retained.txt","content":"saved once"})),
            json!({"error":{"kind":"usage_limit","message":"synthetic-secret-canary","retryable":true}}),
            answer("MUST NOT RUN")], &["--preset",preset,"--json","-p","Write and verify"]);
        assert!(!out.status.success());
        assert_eq!(fs::read_to_string(s.0.join("retained.txt")).unwrap(),"saved once");
        let stderr=String::from_utf8_lossy(&out.stderr);
        assert!(!stderr.contains("stack traceback") && !stderr.contains("canary"),"{stderr}");
        let state=s.state("main");
        assert_eq!(state["last_outcome"]["status"],"partial");
        assert_eq!(state["last_outcome"]["source"],"budget");
        assert_eq!(state["completed"],false);
        let events:Vec<Value>=String::from_utf8(out.stdout).unwrap().lines().map(|l|serde_json::from_str(l).unwrap()).collect();
        assert!(events.iter().any(|e|e["event"]["type"]=="done" && e["event"]["status"]=="partial"
            && e["event"]["reason_code"]=="provider_usage_limit"));
        assert!(events.iter().any(|e|e["type"]=="agent_outcome" && e["status"]=="partial" && e["reason"]=="provider_usage_limit"));
        assert!(!events.iter().any(|e|e["event"]["type"]=="retry"));
        protocol_valid(&state);
    }
}

#[test]
fn usage_stop_in_research_closes_remaining_calls_without_effects_or_retry() {
    let s=Sandbox::with_modules();
    let first=call("child","subagent",json!({"task":"Read only"}));
    let later=call("later","write",json!({"path":"must-not-exist","content":"bad"}));
    let batch=json!({"role":"assistant","content":null,"tool_calls":[first["tool_calls"][0],later["tool_calls"][0]]});
    let out=s.run(vec![batch,json!({"error":{"kind":"usage_limit","retryable":true}}),answer("MUST NOT RUN")],
        &["--json","-p","Research before editing"]);
    assert!(!out.status.success());assert!(!s.0.join("must-not-exist").exists());
    let state=s.state("main");assert_eq!(state["last_outcome"]["status"],"partial");
    protocol_valid(&state);
    let output=String::from_utf8_lossy(&out.stdout);
    assert!(!output.contains("MUST NOT RUN"));
    assert!(output.contains("Provider usage stopped; call not executed."));
    assert!(!String::from_utf8_lossy(&out.stderr).contains("stack traceback"));
}

#[test]
fn usage_stop_during_caught_preparation_failure_prevents_outer_dispatch() {
    let s=Sandbox::new();
    let plugin=s.put("prepare.lua",r#"
local once=false
hrns.budget_compact=function(state)
  if once then return false end
  once=true
  local ok,failure=pcall(hrns.model,state,{messages=state.messages},false)
  assert(not ok and type(failure)=='table' and failure.kind=='provider_usage_stop')
  return false
end
"#);
    let out=s.run(vec![json!({"error":{"kind":"usage_limit","retryable":true}}),answer("MUST NOT RUN")],
        &["--plugin",plugin.to_str().unwrap(),"--json","-p","Preserve the task"]);
    assert!(!out.status.success());
    assert_eq!(s.state("main")["last_outcome"]["status"],"partial");
    assert!(!String::from_utf8_lossy(&out.stdout).contains("MUST NOT RUN"));
    assert!(!String::from_utf8_lossy(&out.stderr).contains("stack traceback"));
}

#[test]
fn oversized_torn_journal_stops_before_model_dispatch_without_erasing_history() {
    let s=Sandbox::new();
    let mut original=b"{\"type\":\"user\",\"text\":\"Retained history\"}\n".to_vec();
    original.extend(vec![b'x';2*1024*1024+1]);
    s.put(".hrns/main.jsonl",&original);
    let out=s.run(vec![answer("MUST NOT RUN")],&["--json","-p","Inspect retained work"]);
    assert!(!out.status.success());
    assert!(String::from_utf8_lossy(&out.stderr).contains("torn tail exceeds recovery bound"));
    let stdout=String::from_utf8_lossy(&out.stdout);
    assert!(!stdout.contains("MUST NOT RUN") && !stdout.contains("\"type\":\"assistant\""));
    assert_eq!(fs::read(s.0.join(".hrns/main.jsonl")).unwrap(),original);
}

#[test]
fn transient_retry_and_context_recovery_do_not_repeat_tools() {
    let s = Sandbox::new();
    let cfg = s.put("config.json", br#"{"retry_delay_ms":0}"#);
    let out = s.run(
        vec![
            json!({"error":{"kind":"transient","message":"rate limited","retryable":true}}),
            call("w", "write", json!({"path":"file","content":"once"})),
            json!({"error":{"kind":"context","message":"too long","retryable":false}}),
            answer("Goal: write file. File was written once."),
            answer("Done."),
        ],
        &["--config", cfg.to_str().unwrap(), "-p", "Write file"],
    );
    success(&out);
    let log = fs::read_to_string(s.0.join(".hrns/main.jsonl")).unwrap();
    assert_eq!(
        log.lines()
            .filter(|l| l.contains("\"type\":\"tool_start\""))
            .count(),
        1
    );
    assert!(log.contains("\"type\":\"retry\""));
    assert!(log.contains("\"type\":\"context_recovery\""));
    assert!(
        s.state("main")["messages"]
            .as_array()
            .unwrap()
            .iter()
            .any(|m| m["content"] == "Write file")
    );
    protocol_valid(&s.state("main"));
}

#[cfg(feature="http")]
#[test]
fn actual_http_usage_limit_is_sanitized_and_never_retried() {
    for status in [200,429,503] {
        let s=Sandbox::new();
        let listener=TcpListener::bind("127.0.0.1:0").unwrap();
        let addr=listener.local_addr().unwrap();
        listener.set_nonblocking(true).unwrap();
        let server=thread::spawn(move || {
            let deadline=std::time::Instant::now()+Duration::from_secs(5);
            let mut stream=loop {
                match listener.accept() {
                    Ok((stream,_))=>break stream,
                    Err(e) if e.kind()==std::io::ErrorKind::WouldBlock && std::time::Instant::now()<deadline=>thread::sleep(Duration::from_millis(5)),
                    other=>panic!("expected one local request: {other:?}"),
                }
            };
            stream.set_nonblocking(false).unwrap();
            stream.set_read_timeout(Some(Duration::from_secs(5))).unwrap();
            let mut headers=Vec::new();
            while !headers.ends_with(b"\r\n\r\n") {
                let mut byte=[0];stream.read_exact(&mut byte).unwrap();headers.push(byte[0]);assert!(headers.len()<16384);
            }
            let headers=String::from_utf8(headers).unwrap();
            let len:usize=headers.lines().find_map(|line| {let (k,v)=line.split_once(':')?;k.eq_ignore_ascii_case("content-length").then(||v.trim().parse().unwrap())}).unwrap();
            assert!(len<1024*1024);stream.read_exact(&mut vec![0;len]).unwrap();
            let body=json!({"error":{"code":"subscription_sharing_usage_limit_exceeded","message":"synthetic-secret-canary","retryable":true}}).to_string();
            write!(stream,"HTTP/1.1 {status} Response\r\nContent-Type: application/json\r\nRetry-After: 60\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",body.len()).unwrap();
            drop(stream);listener
        });
        let cfg=s.put("config.json",br#"{"model":"test-model","max_retries":3,"retry_delay_ms":0,"http_timeout_secs":3}"#);
        let out=s.command().args(["--config",cfg.to_str().unwrap(),"--base-url",&format!("http://{addr}/v1"),"-p","Say done"]).output().unwrap();
        let listener=server.join().unwrap();
        assert!(!out.status.success());
        let stderr=String::from_utf8_lossy(&out.stderr);
        assert!(stderr.contains("Provider usage limit reached; automatic retries stopped."),"{stderr}");
        assert!(!stderr.contains("canary"));
        assert!(matches!(listener.accept(),Err(e) if e.kind()==std::io::ErrorKind::WouldBlock));
        let log=fs::read_to_string(s.0.join(".hrns/main.jsonl")).unwrap();
        assert!(!log.contains("\"type\":\"retry\""));
    }
}

#[test]
fn usage_limit_stops_even_with_contradictory_retry_flags() {
    let s = Sandbox::new();
    let cfg = s.put("config.json", br#"{"retry_delay_ms":0,"max_retries":3}"#);
    let limited = json!({"error":{"kind":"usage_limit","message":"synthetic-secret-canary",
        "retryable":true,"rate_limited":true,"retry_after_ms":60000}});
    let out = s.run(vec![limited, answer("MUST NOT RUN")],
        &["--config", cfg.to_str().unwrap(), "-p", "Say done"]);
    assert!(!out.status.success());
    let stderr=String::from_utf8_lossy(&out.stderr);
    assert!(stderr.contains("Provider usage limit reached; automatic retries stopped."));
    assert!(!stderr.contains("canary"));
    let log=fs::read_to_string(s.0.join(".hrns/main.jsonl")).unwrap();
    assert!(!log.contains("\"type\":\"retry\""));
    assert!(!String::from_utf8_lossy(&out.stdout).contains("MUST NOT RUN"));
}

#[test]
fn rate_limits_back_off_beyond_the_transient_retry_limit() {
    let s = Sandbox::new();
    let cfg = s.put("config.json", br#"{"retry_delay_ms":0}"#);
    let limited = json!({"error":{"kind":"transient","message":"provider HTTP 429","retryable":true,
        "rate_limited":true,"retry_after_ms":0}});
    let out = s.run(
        vec![limited.clone(), limited.clone(), limited.clone(), limited.clone(), answer("Done.")],
        &["--config", cfg.to_str().unwrap(), "-p", "Say done"],
    );
    success(&out);
    let log = fs::read_to_string(s.0.join(".hrns/main.jsonl")).unwrap();
    assert_eq!(log.lines().filter(|l| l.contains("\"type\":\"retry\"")).count(), 4);
}

#[test]
fn rate_limit_wait_longer_than_one_host_sleep_is_split() {
    let s = Sandbox::new();
    let cfg = s.put("config.json", br#"{"retry_delay_ms":0}"#);
    let limited = json!({"error":{"kind":"transient","message":"provider HTTP 429","retryable":true,
        "rate_limited":true,"retry_after_ms":21000}});
    let out = s.run(vec![limited, answer("Done.")], &["--config", cfg.to_str().unwrap(), "-p", "Say done"]);
    success(&out);
}

#[test]
fn rate_limit_retries_stay_bounded() {
    let s = Sandbox::new();
    let cfg = s.put("config.json", br#"{"retry_delay_ms":0,"max_requests":100}"#);
    let limited = json!({"error":{"kind":"transient","message":"provider HTTP 429","retryable":true,
        "rate_limited":true,"retry_after_ms":0}});
    let out = s.run(vec![limited; 45], &["--config", cfg.to_str().unwrap(), "-p", "Say done"]);
    assert!(!out.status.success());
    assert!(String::from_utf8_lossy(&out.stderr).contains("provider HTTP 429"));
}

#[test]
fn context_recovery_is_attempted_only_once() {
    let s = Sandbox::new();
    let failure = json!({"error":{"kind":"context","message":"still too long","retryable":false}});
    let out = s.run(
        vec![
            call("r", "list", json!({})),
            failure.clone(),
            answer("Summary."),
            failure,
            answer("Must not be called."),
        ],
        &["-p", "Inspect"],
    );
    assert!(!out.status.success());
    assert!(String::from_utf8_lossy(&out.stderr).contains("still too long"));
    let log = fs::read_to_string(s.0.join(".hrns/main.jsonl")).unwrap();
    assert_eq!(
        log.lines()
            .filter(|l| l.contains("\"type\":\"context_recovery\""))
            .count(),
        1
    );
}

#[test]
fn completion_gate_continues_until_plan_is_resolved() {
    let s = Sandbox::with_modules();
    let pending = json!({"id":"fix","description":"Fix file","status":"in_progress"});
    let done = json!({"id":"fix","description":"Fix file","status":"done","evidence":"read confirms fixed"});
    let out = s.run(
        vec![
            call("p", "plan", json!({"items":[pending]})),
            answer("Premature finish."),
            call("w", "write", json!({"path":"file","content":"fixed"})),
            call("r", "read", json!({"path":"file"})),
            call("d", "plan", json!({"items":[done]})),
            answer("Finished and checked."),
        ],
        &["-p", "Fix file"],
    );
    success(&out);
    assert_eq!(
        String::from_utf8_lossy(&out.stdout).trim(),
        "Finished and checked."
    );
    assert_eq!(s.state("main")["plan"][0]["status"], "done");
    assert!(
        fs::read_to_string(s.0.join(".hrns/main.jsonl"))
            .unwrap()
            .contains("finish_deferred")
    );
}

#[test]
fn repeated_identical_tools_stop_with_durable_results() {
    let s = Sandbox::new();
    let calls: Vec<_> = (0..4)
        .map(|i| call(&i.to_string(), "read", json!({"path":"missing.txt"}))["tool_calls"][0].clone())
        .collect();
    let out = s.run(vec![json!({"role":"assistant","content":null,"tool_calls":calls}),
        answer("Repeated read stopped.")], &["-p", "go"]);
    success(&out);
    let results=tool_results(&s.state("main"));
    assert_eq!(results.len(), 4);
    assert!(results[3].contains("identical tool call and result repeated three times"));
    protocol_valid(&s.state("main"));
}

#[test]
fn read_preview_bounds_path_only_reads_and_preserves_explicit_reads() {
    let s = Sandbox::new();
    let config = s.put("config.json", br#"{"context_bytes":98304,"tool_output_bytes":32768}"#);
    let recipe = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("recipes/read_preview.lua");
    s.put("short.txt", "complete");
    s.put("large.txt", format!("{}TARGET", "source line\n".repeat(900)));
    s.put("long-line.txt", format!("{}END", "日".repeat(3000)));
    let out = s.run(
        vec![
            call("short", "read", json!({"path":"short.txt"})),
            call("preview", "read", json!({"path":"large.txt"})),
            call("range", "read", json!({"path":"large.txt","start_line":1,"end_line":901})),
            call("page", "read", json!({"path":"long-line.txt"})),
            call("tail", "read", json!({"path":"long-line.txt","byte_offset":8190})),
            answer("Checked previews."),
        ],
        &[
            "--config", config.to_str().unwrap(),
            "--plugin", recipe.to_str().unwrap(),
            "-p", "go",
        ],
    );
    success(&out);
    let journal = fs::read_to_string(s.0.join(".hrns/main.jsonl")).unwrap();
    let results: Vec<_> = journal.lines()
        .map(|line| serde_json::from_str::<Value>(line).unwrap())
        .filter(|event| event["type"] == "tool_end" && event["name"] == "read")
        .map(|event| event["result"].as_str().unwrap().to_owned())
        .collect();
    assert_eq!(results[0], "1: complete");
    assert!(results[1].len() < 8300 && !results[1].contains("TARGET"));
    let next = results[1]
        .split("next_line=").nth(1).unwrap()
        .split(';').next().unwrap()
        .parse::<usize>().unwrap();
    let explicit: Vec<_> = results[2].lines().collect();
    assert_eq!(explicit.last(), Some(&"901: TARGET"));
    assert_eq!(
        results[1].lines().take(next - 1).collect::<Vec<_>>(),
        explicit[..next - 1]
    );
    assert!(results[3].starts_with("byte_offset=0 next_byte_offset=8190 "));
    assert!(results[4].ends_with("END"));
}

#[test]
fn oversized_read_lines_have_bounded_utf8_continuation_without_artifacts() {
    let s = Sandbox::new();
    let cfg = s.put("config.json", br#"{"tool_output_bytes":256}"#);
    let text = format!("prefix\n{}END", "日".repeat(100));
    s.put("long.txt", &text);
    let out = s.run(
        vec![
            call("first", "read", json!({"path":"long.txt","start_line":2})),
            call("middle", "read", json!({"path":"long.txt","byte_offset":8})),
            call("tail", "read", json!({"path":"long.txt","byte_offset":307})),
            call("eof", "read", json!({"path":"long.txt","byte_offset":310})),
            call(
                "mixed",
                "read",
                json!({"path":"long.txt","byte_offset":0,"start_line":1}),
            ),
            call(
                "outside",
                "read",
                json!({"path":"long.txt","byte_offset":311}),
            ),
            answer("Checked bounded reads."),
        ],
        &["--config", cfg.to_str().unwrap(), "-p", "go"],
    );
    success(&out);
    let results = tool_results(&s.state("main"));
    assert!(results[0].starts_with("byte_offset=7 "));
    assert!(results[1].starts_with("byte_offset=10 "));
    assert!(results[2].contains("eof=true\nEND"));
    assert!(results[3].ends_with("eof=true\n"));
    assert!(results[4].contains("cannot be combined"));
    assert!(results[5].contains("beyond file"));
    assert!(results.iter().all(|r| r.len() <= 256));
    assert!(!fs::read_dir(s.0.join(".hrns")).unwrap().any(|p| {
        p.unwrap()
            .file_name()
            .to_string_lossy()
            .starts_with("artifact-")
    }));
}

#[test]
fn read_byte_pages_reconstruct_a_long_line_through_reported_offsets() {
    let s = Sandbox::new();
    let cfg = s.put("config.json", br#"{"tool_output_bytes":256}"#);
    let original = format!("{}END", "日".repeat(100));
    s.put("long.txt", &original);
    let out = s.run(
        vec![
            call("first", "read", json!({"path":"long.txt"})),
            call("next", "read", json!({"path":"long.txt","byte_offset":126})),
            call("last", "read", json!({"path":"long.txt","byte_offset":252})),
            answer("Read all bytes."),
        ],
        &["--config", cfg.to_str().unwrap(), "-p", "go"],
    );
    success(&out);
    let results = tool_results(&s.state("main"));
    assert!(results[0].contains("next_byte_offset=126 "));
    assert!(results[1].contains("next_byte_offset=252 "));
    assert!(results[2].contains("next_byte_offset=303 file_bytes=303 eof=true"));
    let reconstructed: String = results
        .iter()
        .map(|r| r.split_once('\n').unwrap().1)
        .collect();
    assert_eq!(reconstructed, original);
}

#[test]
fn ordinary_read_line_ranges_keep_numbered_output() {
    let s = Sandbox::new();
    s.put("short.txt", "first\nsecond\nthird");
    let out = s.run(
        vec![
            call(
                "read",
                "read",
                json!({"path":"short.txt","start_line":2,"end_line":2}),
            ),
            answer("Read."),
        ],
        &["-p", "go"],
    );
    success(&out);
    assert_eq!(tool_results(&s.state("main")), vec!["2: second"]);
}

#[test]
fn bounded_line_read_names_the_next_unread_line() {
    let s = Sandbox::new();
    s.put("long.txt", "abcdefghij012345\n".repeat(80));
    let cfg = s.put("small-output.json", br#"{"tool_output_bytes":512}"#);
    let out = s.run(vec![call("read", "read", json!({"path":"long.txt","start_line":1,"end_line":80})),
        answer("Read the first page.")],
        &["--config",cfg.to_str().unwrap(),"-p","Read bounded lines."]);
    success(&out);
    let results = tool_results(&s.state("main"));
    assert!(results[0].starts_with("1: abcdefghij012345"));
    assert!(results[0].contains("[next_line="),"{}",results[0]);
    assert!(results[0].contains("unread suffix not validated"));
    assert!(results[0].len()<=512);
}

#[test]
#[cfg(feature = "full")]
fn bundled_patch_applies_exact_hunks_without_external_editors() {
    let s = Sandbox::with_modules();
    s.put("source.lua", "alpha\nbeta\ngamma\ndelta\n");
    let patch = "@@ -1,2 +1,2 @@\n alpha\n-beta\n+BETA\n@@ -3,2 +3,3 @@\n gamma\n delta\n+extra\n";
    let out = s.command().env("PATH", "").arg("--fixture")
        .arg(s.fixture(vec![call("patch", "apply_patch", json!({"path":"source.lua","patch":patch})),
            answer("Patched."),answer("Patched.")])).args(["--preset","full","-p","Patch Lua source."])
        .output().unwrap();
    success(&out);
    assert_eq!(fs::read_to_string(s.0.join("source.lua")).unwrap(),
        "alpha\nBETA\ngamma\ndelta\nextra\n", "{:?}",tool_results(&s.state("main")));
    let receipt:Value=serde_json::from_str(&tool_results(&s.state("main"))[0]).unwrap();
    assert_eq!(receipt["hunks"],2);
    let inserted = Sandbox::with_modules();
    inserted.put("source.lua","a\nb\n");
    let out=inserted.run(vec![call("insert","apply_patch",json!({"path":"source.lua",
        "patch":"@@ -0,0 +1,1 @@\n+head\n@@ -2,0 +4,1 @@\n+tail\n"})),
        answer("Inserted."),answer("Inserted.")], &["--preset","full","-p","Insert two lines."]);
    success(&out);
    assert_eq!(fs::read_to_string(inserted.0.join("source.lua")).unwrap(),
        "head\na\nb\ntail\n");
    let bad = Sandbox::with_modules();
    bad.put("source.lua", "alpha\nbeta\n");
    let out = bad.run(vec![call("patch", "apply_patch", json!({"path":"source.lua",
        "patch":"@@ -1,2 +1,2 @@\n wrong\n-beta\n+BETA\n"})),answer("Patch rejected.")],
        &["--preset","full","-p","Reject wrong context."]);
    success(&out);
    assert_eq!(fs::read_to_string(bad.0.join("source.lua")).unwrap(),"alpha\nbeta\n");
    assert!(tool_results(&bad.state("main"))[0].contains("patch context differs"));
}

#[test]
fn rejected_patch_reports_bounded_current_context_and_counts_without_writing() {
    let presets=if cfg!(feature="full") {vec!["standard","full"]} else {vec!["standard"]};
    for preset in presets {
      for case in ["context","counts","invalid_line","control_preview"] {
        let s=Sandbox::with_modules();
        let original=if case=="control_preview" {format!("{}TAIL_MUST_NOT_LEAK\n","\u{0001}".repeat(3000))}
          else {"alpha\nbeta\ngamma\n".to_owned()};
        s.put("source.txt",&original);
        let patch=match case {
          "context"=>"@@ -1,1 +1,1 @@\n-alpha\n+ALPHA\n@@ -3,1 +3,1 @@\n-wrong\n+GAMMA\n",
          "counts"=>"@@ -1,1 +1,1 @@\n-alpha\n-beta\n+BETA\n",
          "invalid_line"=>"@@ -1,2 +1,2 @@\n alpha\nbeta\n",
          _=>"@@ -1,1 +1,1 @@\n-stale\n+replacement\n",
        };
        let out=s.run(vec![call("reject","apply_patch",json!({"path":"source.txt","patch":patch})),
          answer("The patch was rejected; the file is unchanged."),answer("Reporting rejection.")],
          &["--preset",preset,"-p","Apply the requested patch or report the exact rejection."]);
        success(&out);
        assert_eq!(fs::read_to_string(s.0.join("source.txt")).unwrap(),original,"{preset}/{case}");
        let results=tool_results(&s.state("main"));
        let feedback:Value=serde_json::from_str(&results[0]).unwrap();
        let error=feedback["error"].as_str().unwrap();
        assert!(error.contains("No changes written"),"{preset}/{case}: {error}");
        assert!(error.len()<2048,"{preset}/{case}: {}",error.len());
        match case {
          "context"=> {
            assert!(error.contains("hunk 2") && error.contains("source line 3") && error.contains("patch line 5"),"{error}");
            assert!(error.contains("expected \"wrong\"") && error.contains("actual \"gamma\""),"{error}");
          },
          "counts"=>assert!(error.contains("declared old=1 new=1") && error.contains("actual old=2 new=1"),"{error}"),
          "invalid_line"=>assert!(error.contains("patch line 3") && error.contains("prefix"),"{error}"),
          _=>assert!(error.contains("[truncated]") && !error.contains("TAIL_MUST_NOT_LEAK"),"{error}"),
        }
      }
    }
}

#[test]
#[cfg(feature = "full")]
fn bundled_patch_tracks_final_newline_markers_and_rejects_false_old_marker() {
    let marker="\\ No newline at end of file\n";
    for (before, patch, after) in [
        ("return 1\n", format!("@@ -1 +1 @@\n-return 1\n+return 2\n{marker}"), "return 2"),
        ("return 1", format!("@@ -1 +1 @@\n-return 1\n{marker}+return 2\n"), "return 2\n"),
        ("return 1", format!("@@ -1 +1 @@\n-return 1\n{marker}+return 2\n{marker}"), "return 2"),
    ] {
        let s=Sandbox::with_modules();
        s.put("source.lua",before);
        let out=s.run(vec![call("patch","apply_patch",json!({"path":"source.lua","patch":patch})),
            answer("Patched.")], &["--preset","full","-p","Patch source."]);
        success(&out);
        assert_eq!(fs::read_to_string(s.0.join("source.lua")).unwrap(),after);
    }
    let bad=Sandbox::with_modules();
    bad.put("source.lua","return 1\n");
    let out=bad.run(vec![call("patch","apply_patch",json!({"path":"source.lua",
        "patch":format!("@@ -1 +1 @@\n-return 1\n{marker}+return 2\n")})),
        answer("Rejected.")], &["--preset","full","-p","Reject false newline marker."]);
    success(&out);
    assert_eq!(fs::read_to_string(bad.0.join("source.lua")).unwrap(),"return 1\n");
    assert!(tool_results(&bad.state("main"))[0].contains("old no-newline marker differs"));
    let duplicate=Sandbox::with_modules();
    duplicate.put("source.lua","return 1\n");
    let out=duplicate.run(vec![call("patch","apply_patch",json!({"path":"source.lua",
        "patch":format!("@@ -1 +1 @@\n-return 1\n+return 2\n{marker}{marker}")})),
        answer("Rejected.")], &["--preset","full","-p","Reject duplicate newline marker."]);
    success(&out);
    assert_eq!(fs::read_to_string(duplicate.0.join("source.lua")).unwrap(),"return 1\n");
}

#[test]
fn large_results_have_retrievable_bounded_artifacts() {
    let s = Sandbox::new();
    let cfg = s.put("config.json", br#"{"tool_output_bytes":1024}"#);
    let plugin = s.put(
        "big.lua",
        r#"
      hrns.tool {name="big", description="large output", parameters=hrns.object({}),
        run=function() return string.rep("x", 4096) .. "END-MARKER" end}
    "#,
    );
    let out = s.run(
        vec![
            call("b", "big", json!({})),
            call(
                "page",
                "result_read",
                json!({"id":"artifact-main-1","offset":0}),
            ),
            call(
                "r",
                "result_read",
                json!({"id":"artifact-main-1","offset":4096}),
            ),
            answer("Retrieved end."),
        ],
        &[
            "--config",
            cfg.to_str().unwrap(),
            "--plugin",
            plugin.to_str().unwrap(),
            "-p",
            "go",
        ],
    );
    success(&out);
    let results = tool_results(&s.state("main"));
    assert!(results[0].contains("result_read id=artifact-main-1"));
    assert!(results[0].contains("read later bytes with offset"));
    assert!(results[0].contains("rerunning the same command repeats this clipped prefix"));
    assert!(results[1].contains("saved_eof=false saved_truncated=false"));
    assert!(results[2].contains("END-MARKER"));
    assert!(results[2].contains("saved_eof=true saved_truncated=false"));
    assert!(results.iter().all(|s| s.len() <= 1024));
}

#[cfg(feature = "full")]
#[test]
fn a_command_that_rewrites_a_tracked_file_names_it_in_its_result() {
    skip_without_task_boundary!();
    // With Claude models a project-wide `cargo fmt` reformatted a protected test file, and the
    // model then reported that file untouched (same-model comparison, 2026-12-03, three tasks).
    let s = Sandbox::new();
    s.put("tests/public.rs", "#[test] fn a(){}\n");
    s.put("src/lib.rs", "pub fn f() {}\n");
    let git = |args: &[&str]| assert!(std::process::Command::new("git").args(args).current_dir(&s.0)
        .status().unwrap().success());
    git(&["init", "-q"]);
    git(&["add", "tests/public.rs", "src/lib.rs"]);
    git(&["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "seed"]);
    let out = s.run(vec![
        call("fmt", "exec", json!({"command":"printf '#[test]\\nfn a() {}\\n' > tests/public.rs; echo formatted","timeout_secs":10})),
        call("look", "exec", json!({"command":"echo looked","timeout_secs":10})),
        answer("Done."),
        // The rewritten test file is raised once before finishing.
        answer("Done again."),
    ], &["--preset","full","-p","Format the code."]);
    success(&out);
    let results = tool_results(&s.state("main"));
    assert!(results[0].contains("\ntracked_files_changed=tests/public.rs\n"), "{}", results[0]);
    assert!(results[0].contains("formatted"));
    assert!(!results[1].contains("tracked_files_changed"), "{}", results[1]);
}

#[cfg(feature = "full")]
#[test]
fn a_side_effect_on_an_unnamed_tracked_file_is_raised_once_before_finishing() {
    skip_without_task_boundary!();
    // The note alone was ignored in one of three diagnostic runs: the model finished with
    // the formatter's change to the protected test file still in place.
    for restore in [false, true] {
        let s = Sandbox::new();
        s.put("tests/public.rs", "#[test] fn a(){}\n");
        let git = |args: &[&str]| assert!(std::process::Command::new("git").args(args).current_dir(&s.0)
            .status().unwrap().success());
        git(&["init", "-q"]);
        git(&["add", "tests/public.rs"]);
        git(&["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "seed"]);
        let mut script = vec![
            call("fmt", "exec", json!({"command":"for f in tests/*; do printf x >> \"$f\"; done; echo formatted","timeout_secs":10})),
        ];
        if restore {
            script.push(call("back", "exec", json!({"command":"git checkout tests/public.rs","timeout_secs":10})));
        }
        script.push(answer("Done."));
        script.push(answer("Done again."));
        let out = s.run(script, &["--preset","full","-p","Format the code."]);
        success(&out);
        let state = s.state("main").to_string();
        assert_eq!(state.contains("did not name"), !restore, "{state}");
    }
}

#[cfg(feature = "full")]
#[test]
fn a_test_file_restored_then_reformatted_is_raised_again() {
    skip_without_task_boundary!();
    // frame-repair with Claude: after the first finish check the model ran
    // `git checkout -- tests/public.rs; cargo fmt`, the formatter rewrote the file again, and the
    // once-per-run check let the second finish through.
    let s = Sandbox::new();
    s.put("tests/public.rs", "#[test] fn a(){}\n");
    let git = |args: &[&str]| assert!(std::process::Command::new("git").args(args).current_dir(&s.0)
        .status().unwrap().success());
    git(&["init", "-q"]);
    git(&["add", "tests/public.rs"]);
    git(&["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "seed"]);
    let out = s.run(vec![
        call("add", "exec", json!({"command":"printf '#[test] fn b(){}\\n' >> tests/public.rs","timeout_secs":10})),
        answer("Done."),
        call("back", "exec", json!({"command":"git checkout -- tests/public.rs; for f in tests/*; do printf x >> \"$f\"; done","timeout_secs":10})),
        answer("Done again."),
        answer("Done a third time."),
    ], &["--preset","full","-p","Fix it."]);
    success(&out);
    let state = s.state("main").to_string();
    assert_eq!(state.matches("Existing test files differ").count(), 2, "{state}");
    assert!(state.contains("Done a third time."), "{state}");
}

#[cfg(feature = "full")]
#[test]
fn a_formatter_touching_the_file_being_edited_does_not_hold_the_finish() {
    skip_without_task_boundary!();
    // lot-fifo and expr-eval with Claude: the model wrote src/lib.rs, a later check reformatted
    // it, and the finish was held for a file that was the task itself; the model answered twice.
    let s = Sandbox::new();
    s.put("src/lib.rs", "pub fn a() {}\n");
    let git = |args: &[&str]| assert!(std::process::Command::new("git").args(args).current_dir(&s.0)
        .status().unwrap().success());
    git(&["init", "-q"]);
    git(&["add", "src/lib.rs"]);
    git(&["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "seed"]);
    let out = s.run(vec![
        call("w", "write", json!({"path":"src/lib.rs","content":"pub fn a() { }\n"})),
        call("fmt", "exec", json!({"command":"for f in src/*; do printf x >> \"$f\"; done; echo formatted","timeout_secs":10})),
        answer("Done."),
    ], &["--preset","full","-p","Fix a."]);
    success(&out);
    let state = s.state("main").to_string();
    assert!(!state.contains("did not name"), "{state}");
}

#[cfg(feature = "full")]
#[test]
fn an_existing_test_file_changed_in_place_is_raised_once_before_finishing() {
    skip_without_task_boundary!();
    // frame-repair with Claude: the model appended its own test to tests/public.rs, which the
    // task said to keep; the command named the file, so it was no side effect.
    for (path, raised) in [("tests/public.rs", true), ("tests/regress.rs", false)] {
        let s = Sandbox::new();
        s.put("tests/public.rs", "#[test] fn a(){}\n");
        let git = |args: &[&str]| assert!(std::process::Command::new("git").args(args).current_dir(&s.0)
            .status().unwrap().success());
        git(&["init", "-q"]);
        git(&["add", "tests/public.rs"]);
        git(&["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "seed"]);
        let out = s.run(vec![
            call("add", "exec", json!({"command":format!("printf '#[test] fn b(){{}}\\n' >> {path}"),"timeout_secs":10})),
            answer("Done."),
            answer("Done again."),
        ], &["--preset","full","-p","Add a regression test."]);
        success(&out);
        let state = s.state("main").to_string();
        assert_eq!(state.contains("Existing test files differ from Git: tests/public.rs"), raised, "{state}");
    }
}

#[cfg(feature = "full")]
#[test]
fn full_exec_preview_keeps_command_result_tail() {
    skip_without_task_boundary!();
    let s = Sandbox::new();
    let cfg = s.put("config.json", br#"{"tool_output_bytes":1024}"#);
    let out = s.run(vec![
        call("run", "exec", json!({"command":"i=0; while [ \"$i\" -lt 300 ]; do printf 'line-%03d\\n' \"$i\"; i=$((i+1)); done; printf 'FINAL_RESULT_PASS\\n'",
            "timeout_secs":10})),
        answer("Observed the command result."),
    ], &["--preset","full","--config",cfg.to_str().unwrap(),"-p","Run the check."]);
    success(&out);
    let results = tool_results(&s.state("main"));
    assert!(results[0].starts_with("exit_code=0 timed_out=false truncated=false"));
    assert!(results[0].contains("[middle omitted; final exec output follows]"));
    assert!(results[0].contains("FINAL_RESULT_PASS"));
    assert!(results[0].contains("result_read id=artifact-main-1"));
    assert!(results[0].len() <= 1024);
    let artifact = s.state("artifact-main-1");
    let captured = artifact["content"].as_str().unwrap();
    let (prefix, rest) = results[0].split_once("\n[middle omitted; final exec output follows]\n").unwrap();
    let (suffix, reference) = rest.split_once("\n[result_read id=artifact-main-1; offset=").unwrap();
    let (offset, end) = reference.trim_end().trim_end_matches(']').split_once("; stop before offset=").unwrap();
    let offset: usize = offset.parse().unwrap();
    let end: usize = end.parse().unwrap();
    assert_eq!(&captured[..offset], prefix);
    assert_eq!(&captured[end..], suffix);
    assert!(captured[offset..end].contains("line-150"));
    let out = s.run(vec![
        call("page", "result_read", json!({"id":"artifact-main-1","offset":offset})),
        call("find", "result_read", json!({"id":"artifact-main-1","find":"line-150"})),
        call("absent", "result_read", json!({"id":"artifact-main-1","find":"line-150","offset":end})),
        answer("Retrieved the omitted section."),
    ], &["--preset","full","--config",cfg.to_str().unwrap(),"--continue","-p"]);
    success(&out);
    let state = s.state("main");
    let pages = tool_results(&state);
    let [page, found, absent] = &pages[pages.len()-3..] else { panic!("missing pages") };
    assert_eq!(page.split_once('\n').unwrap().1, &captured[offset..offset + 512]);
    let (header, content) = found.split_once('\n').unwrap();
    assert!(header.contains(&format!("match_offset={}", captured.find("line-150").unwrap())));
    assert!(content.starts_with("line-150\n"));
    assert!(absent.contains("saved_eof=true saved_truncated=false match_found=false\n"));
}

#[test]
fn clipped_utf8_artifacts_report_storage_loss_after_resume() {
    let s = Sandbox::new();
    let cfg = s.put("config.json", br#"{"tool_output_bytes":1024}"#);
    let plugin = s.put(
        "big.lua",
        r#"
hrns.tool {name="big",description="large UTF-8 output",parameters=hrns.object({}),
  run=function() return string.rep("日",400000).."ORIGINAL-END" end}
"#,
    );
    success(&s.run(
        vec![call("big", "big", json!({})), answer("Output saved.")],
        &[
            "--config",
            cfg.to_str().unwrap(),
            "--plugin",
            plugin.to_str().unwrap(),
            "-p",
            "inspect",
        ],
    ));
    let artifact = s.state("artifact-main-1");
    let content = artifact["content"].as_str().unwrap();
    let size = content.len();
    assert!(size < artifact["total_bytes"].as_u64().unwrap() as usize);
    assert!(!content.contains("ORIGINAL-END"));
    let out = s.run(vec![
        call("tail", "result_read", json!({"id":"artifact-main-1","offset":size-64})),
        call("end", "result_read", json!({"id":"artifact-main-1","offset":size})),
        answer("The saved output ends before the original result; full output remains unavailable.")],
        &["--config",cfg.to_str().unwrap(),"--continue","-p"]);
    success(&out);
    let results = tool_results(&s.state("main"));
    assert!(results[1].contains("saved_eof=true saved_truncated=true"));
    assert!(results[2].contains("saved_eof=true saved_truncated=true"));
    assert!(results[2].ends_with('\n'));
    assert!(results.iter().all(|text| text.len() <= 1024));
    protocol_valid(&s.state("main"));
}

#[test]
fn lua_memory_limit_and_os_libraries_are_enforced() {
    let s = Sandbox::new();
    let plugin = s.put(
        "limited.lua",
        r#"
      assert(io == nil and os == nil and package == nil and debug == nil)
      assert(load == nil and dofile == nil and loadfile == nil and collectgarbage == nil)
      assert(_VERSION == "Lua 5.4")
      hrns.tool {name="allocate", description="allocate", parameters=hrns.object({}),
        run=function() return string.rep("x", 100000000) end}
    "#,
    );
    let out = s.run(
        vec![
            call("a", "allocate", json!({})),
            answer("Allocation rejected."),
        ],
        &["--plugin", plugin.to_str().unwrap(), "-p", "go"],
    );
    // Lua memory exhaustion may abort the turn instead of becoming a tool result.
    let text = format!(
        "{}{}",
        String::from_utf8_lossy(&out.stdout),
        String::from_utf8_lossy(&out.stderr)
    );
    assert!(
        text.contains("Allocation rejected") || text.contains("memory"),
        "{text}"
    );
    if out.status.success() {
        assert!(tool_results(&s.state("main"))[0].contains("memory"));
    }
}

#[test]
fn no_prompt_is_headless_usage_error() {
    let s = Sandbox::new();
    let out = s.command().stdin(Stdio::null()).output().unwrap();
    assert!(!out.status.success());
    assert!(String::from_utf8_lossy(&out.stderr).contains("headless only"));
}

#[test]
fn assistant_events_preserve_estimates_in_cumulative_token_usage() {
    let s = Sandbox::new();
    s.put("file", "public");
    let out = s.run(
        vec![
            call("read", "read", json!({"path":"file"})),
            json!({"choices":[{"message":answer("Inspection complete."),"finish_reason":"stop"}],
            "usage":{"total_tokens":7}}),
        ],
        &["-p", "inspect"],
    );
    success(&out);
    let events: Vec<Value> = fs::read_to_string(s.0.join(".hrns/main.jsonl"))
        .unwrap()
        .lines()
        .map(|line| serde_json::from_str::<Value>(line).unwrap())
        .filter(|event| event["type"] == "assistant")
        .collect();
    assert_eq!(events.len(), 2);
    assert_eq!(events[0]["estimated_usage"], true);
    assert_eq!(events[0]["estimated_total_tokens"], true);
    assert_eq!(events[1]["estimated_usage"], false);
    assert_eq!(events[1]["estimated_total_tokens"], true);
    assert_eq!(
        events[1]["tokens"].as_u64().unwrap(),
        events[0]["tokens"].as_u64().unwrap() + 7
    );
}

#[test]
fn budget_status_is_observational_and_uses_immutable_rust_limits() {
    let s = Sandbox::new();
    let config = s.put(
        "budget.json",
        br#"{"max_requests":2,"max_total_tokens":10}"#,
    );
    let plugin = s.put(
        "budget.lua",
        r#"
function hrns.run()
  host.config.max_requests=999999
  host.config.max_total_tokens=999999
  local before=host.budget_status()
  assert(before.scope=='worker_process' and before.requests_remaining==2)
  assert(host.budget_status().requests_remaining==2)
  local request={messages=hrns.array({{role='user',content='probe'}})}
  host.complete(request)
  assert(host.budget_status().requests_remaining==1)
  assert(host.budget_status().token_threshold_remaining==3)
  host.complete(request)
  local after=host.budget_status()
  assert(after.requests_remaining==0 and after.token_threshold_remaining==0)
  assert(not pcall(host.complete,request))
  return 'budget checked'
end
"#,
    );
    let response = json!({"choices":[{"message":{"role":"assistant","content":"ok"},"finish_reason":"stop"}],"usage":{"total_tokens":7}});
    let out = s.run(
        vec![response.clone(), response],
        &[
            "--config",
            config.to_str().unwrap(),
            "--plugin",
            plugin.to_str().unwrap(),
            "-p",
            "probe",
        ],
    );
    success(&out);
    assert!(String::from_utf8_lossy(&out.stdout).contains("budget checked"));
}

#[cfg(feature = "full")]
#[test]
fn full_warns_before_the_token_threshold_can_end_a_turn_without_a_report() {
    let s = Sandbox::with_modules();
    s.put("note.txt", "observed fact\n");
    let config = s.put("limited.json", br#"{"max_requests":4,"max_total_tokens":5000,"context_bytes":16384}"#);
    let plugin = s.put("observe-budget.lua", r#"
local complete = host.complete
host.complete = function(request)
  if host.budget_status().requests_remaining == 3 then
    local text = hrns.encode(request.messages)
    assert(text:find('Token threshold is near', 1, true))
    assert(text:find('truthful final or partial report', 1, true))
  end
  return complete(request)
end
"#);
    let first = json!({"choices":[{"message":call("read", "read", json!({"path":"note.txt"})),
        "finish_reason":"tool_calls"}],"usage":{"total_tokens":1500}});
    let out = s.run(vec![first, answer("The file says observed fact.")],
        &["--preset", "full", "--config", config.to_str().unwrap(),
          "--plugin", plugin.to_str().unwrap(), "-p", "Inspect the note."]);
    success(&out);
}

#[test]
#[cfg(feature = "full")]
fn full_low_token_balance_offers_plan_completion_without_new_workspace_tools() {
    let s = Sandbox::with_modules();
    let config = s.put("closing.json", br#"{"max_requests":3,"max_total_tokens":5000,"context_bytes":16384}"#);
    let observer = s.put("closing.lua", r#"
local complete=host.complete
host.complete=function(request)
  if host.budget_status().requests_remaining==2 then
    assert(#request.tools==1 and request.tools[1]['function'].name=='plan',hrns.encode(request.tools))
    local text=hrns.encode(request.messages)
    assert(text:find('Only completion bookkeeping tools remain',1,true),text)
  end
  return complete(request)
end
"#);
    let start = json!({"choices":[{"message":call("start","plan",json!({"items":[
        {"id":"check","description":"Run a focused check","status":"in_progress"}]})),
        "finish_reason":"tool_calls"}],"usage":{"total_tokens":4000}});
    let finish = call("close","plan",json!({"items":[
        {"id":"check","description":"Run a focused check","status":"done","evidence":"Observed focused check"}],
        "finish":"Partial report: observed the focused check; further verification is pending."}));
    let out = s.run(vec![start,finish], &["--preset","full","--config",config.to_str().unwrap(),
        "--plugin",observer.to_str().unwrap(),"-p","Track work and report honestly."]);
    success(&out);
    assert!(String::from_utf8_lossy(&out.stdout).contains("Partial report: observed the focused check"));
}

#[test]
#[cfg(feature = "full")]
fn full_low_token_balance_without_plan_requests_text_only() {
    let s = Sandbox::with_modules();
    s.put("note.txt", "observed fact\n");
    let config = s.put("closing.json", br#"{"max_requests":3,"max_total_tokens":5000,"context_bytes":16384}"#);
    let observer = s.put("closing.lua", r#"
local complete=host.complete
host.complete=function(request)
  if host.budget_status().requests_remaining==2 then
    assert(request.tools==nil,'workspace tools offered after closing threshold')
    assert(hrns.encode(request.messages):find('No tools are offered',1,true),hrns.encode(request.messages))
    assert(not hrns.encode(request.messages):find('Use plan.finish to close',1,true),'unavailable finish tool advertised')
    assert(not hrns.encode(request.messages):find('Perform any necessary focused check now',1,true),'unavailable workspace check advertised')
  end
  return complete(request)
end
"#);
    let first = json!({"choices":[{"message":call("read","read",json!({"path":"note.txt"})),
        "finish_reason":"tool_calls"}],"usage":{"total_tokens":4000}});
    let out = s.run(vec![first,answer("Observed fact; no further check claimed.")],
        &["--preset","full","--config",config.to_str().unwrap(),
          "--plugin",observer.to_str().unwrap(),"-p","Inspect the note and report."]);
    success(&out);
    assert!(String::from_utf8_lossy(&out.stdout).contains("Observed fact; no further check claimed."));
}

#[test]
#[cfg(feature = "full")]
fn full_closes_before_a_typical_large_response_can_erase_the_final_report() {
    let s = Sandbox::with_modules();
    s.put("note.txt", "observed fact\n");
    let config = s.put("closing.json", br#"{"max_requests":3,"max_total_tokens":20000,"context_bytes":131072}"#);
    let observer = s.put("closing.lua", r#"
local complete=host.complete
host.complete=function(request)
  if host.budget_status().requests_remaining==2 then
    assert(host.budget_status().token_threshold_remaining==12500,hrns.encode(host.budget_status()))
    assert(request.tools==nil,'workspace tools offered inside final-report reserve: '..hrns.encode(request.tools))
    assert(hrns.encode(request.messages):find('No tools are offered',1,true),hrns.encode(request.messages))
  end
  return complete(request)
end
"#);
    let first = json!({"choices":[{"message":call("read","read",json!({"path":"note.txt"})),
        "finish_reason":"tool_calls"}],"usage":{"total_tokens":7500}});
    let out = s.run(vec![first,answer("Observed fact; remaining work needs a later turn.")],
        &["--preset","full","--config",config.to_str().unwrap(),
          "--plugin",observer.to_str().unwrap(),"-p","Read the note and report."]);
    success(&out);
    assert!(String::from_utf8_lossy(&out.stdout).contains("Observed fact; remaining work needs a later turn."));
}

#[test]
#[cfg(feature = "full")]
fn full_keeps_edit_tools_when_one_measured_input_still_fits() {
    let s = Sandbox::new();
    let config = s.put("closing.json", br#"{"max_requests":8,"max_total_tokens":100000,"context_bytes":131072}"#);
    let observer = s.put("closing.lua", r#"
local complete=host.complete
host.complete=function(request)
  local budget=host.budget_status()
  if budget.requests_remaining==3 then
    assert(budget.token_threshold_remaining==20000,hrns.encode(budget))
    assert(budget.last_measured_input_tokens==15000,hrns.encode(budget))
    local editing=false
    for _,tool in ipairs(request.tools or {}) do
      if tool['function'].name=='edit' then editing=true end
    end
    assert(editing,'edit tools withdrawn while one measured input still fits')
  end
  return complete(request)
end
"#);
    let mut replies = Vec::new();
    for index in 0..5 {
        let path = format!("note-{index}.txt");
        s.put(&path, "observed fact\n");
        replies.push(json!({"choices":[{"message":call(&format!("read-{index}"),"read",json!({"path":path})),
            "finish_reason":"tool_calls"}],"usage":{"input_tokens":15000,"output_tokens":1000,"total_tokens":16000}}));
    }
    replies.push(answer("Observed fact; further work needs a later turn."));
    let out = s.run(replies, &["--preset","full","--config",config.to_str().unwrap(),
        "--plugin",observer.to_str().unwrap(),"-p","Read the note and report."]);
    success(&out);
    assert!(String::from_utf8_lossy(&out.stdout).contains("Observed fact; further work needs a later turn."));
}

#[test]
fn model_budget_note_stays_in_history_and_the_newest_is_current() {
    let s = Sandbox::with_modules();
    s.put("public.txt", "public");
    let config = s.put("budget.json", br#"{"max_requests":2}"#);
    let plugin=s.put("inspect-budget.lua",r#"
local complete=host.complete
host.complete=function(request)
  local remaining=host.budget_status().requests_remaining
  local notices,newest=0,nil
  for _,message in ipairs(request.messages) do
    if type(message.content)=='string' and message.content:find('Worker-process budget:',1,true) then
      notices=notices+1
      newest=message
      assert(message.role=='system')
    end
  end
  assert(notices==3-remaining,'budget note missing or repeated')
  assert(newest.content:find(tostring(remaining)..' model requests remain',1,true))
  return complete(request)
end
"#);
    let out=s.run(vec![json!({"role":"assistant","tool_calls":[{"id":"read","type":"function","function":{"name":"read","arguments":"{\"path\":\"public.txt\"}"}}]}),answer("Verified public.")],
        &["--config",config.to_str().unwrap(),"--plugin",plugin.to_str().unwrap(),"-p","Read public"]);
    success(&out);
    assert!(s.state("main")["messages"].to_string().contains("Worker-process budget:"));
}

#[test]
fn consecutive_requests_are_byte_prefixes_in_the_ordinary_case() {
    // Default budget (no note, or one early note) and a small one (notes at thresholds).
    for budget in [&br#"{"max_requests":40}"#[..], &br#"{"max_requests":6}"#[..]] {
        let s = Sandbox::new();
        for i in 0..4 { s.put(&format!("note-{i}.txt"), "public"); }
        let config = s.put("budget.json", budget);
        let plugin = s.put("prefix.lua", r#"
local complete=host.complete
local previous
host.complete=function(request)
  local now={}
  for i,message in ipairs(request.messages) do now[i]=hrns.encode(message) end
  if previous then
    assert(#now>#previous,'history did not grow')
    for i,text in ipairs(previous) do assert(now[i]==text,'request '..i..' is not a prefix') end
  end
  previous=now
  return complete(request)
end
"#);
        let mut replies: Vec<Value> = (0..4).map(|i| json!({"role":"assistant","tool_calls":[{"id":format!("r{i}"),"type":"function",
            "function":{"name":"read","arguments":format!("{{\"path\":\"note-{i}.txt\"}}")}}]})).collect();
        replies.push(answer("Done."));
        let out = s.run(replies, &["--config",config.to_str().unwrap(),"--plugin",plugin.to_str().unwrap(),"-p","Look"]);
        success(&out);
        protocol_valid(&s.state("main"));
    }
}

#[test]
fn transient_retry_keeps_the_original_budget_context_and_request() {
    let s = Sandbox::new();
    let config = s.put(
        "budget.json",
        br#"{"max_requests":2,"max_retries":1,"retry_delay_ms":0}"#,
    );
    let plugin = s.put(
        "inspect-retry.lua",
        r#"
local complete=host.complete
local original
host.complete=function(request)
  local encoded=hrns.encode(request)
  if original then assert(encoded==original,'retry request changed') else original=encoded end
  return complete(request)
end
"#,
    );
    let out = s.run(
        vec![
            json!({"error":{"kind":"transient","message":"fixture","retryable":true}}),
            answer("Recovered."),
        ],
        &[
            "--config",
            config.to_str().unwrap(),
            "--plugin",
            plugin.to_str().unwrap(),
            "-p",
            "probe",
        ],
    );
    success(&out);
}

#[test]
fn empty_final_reports_never_complete_and_can_be_resumed() {
    for message in [
        answer(""),
        answer(" \t\r\n"),
        json!({"role":"assistant","content":null}),
        json!({"role":"assistant","content":null,"tool_calls":null}),
        json!({"role":"assistant","content":null,"refusal":"  "}),
    ] {
        let s = Sandbox::new();
        // One empty reply gets a continuation; a second still stops truthfully.
        let out = s.run(vec![message.clone(), message.clone()], &["-p", "report"]);
        assert!(!out.status.success());
        assert!(String::from_utf8_lossy(&out.stderr).contains("no final report"));
        let state = s.state("main");
        assert_eq!(state["completed"], false);
        assert_eq!(
            state["messages"].as_array().unwrap().last().unwrap(),
            &message
        );
        let events = fs::read_to_string(s.0.join(".hrns/main.jsonl")).unwrap();
        assert!(
            !events
                .lines()
                .map(|line| serde_json::from_str::<Value>(line).unwrap())
                .any(|event| event["type"] == "done")
        );
        let resumed = s.run(
            vec![answer("Inspection completed; no files changed.")],
            &["--continue", "-p"],
        );
        success(&resumed);
        assert_eq!(s.state("main")["completed"], true);
    }
    let s = Sandbox::new();
    let recovered = s.run(
        vec![
            answer(""),
            answer("Inspection completed; no files changed."),
        ],
        &["-p", "report"],
    );
    success(&recovered);
    assert_eq!(s.state("main")["completed"], true);
    let s = Sandbox::new();
    let refusal = s.run(
        vec![json!({"role":"assistant","content":null,"refusal":"Cannot perform this request."})],
        &["-p", "report"],
    );
    success(&refusal);
    assert!(String::from_utf8_lossy(&refusal.stdout).contains("Cannot perform"));
}

#[test]
fn explicit_plan_finish_uses_no_extra_request_and_resumes_as_completed_session() {
    let s = Sandbox::with_modules();
    let config = s.put("budget.json", br#"{"max_requests":1}"#);
    let out=s.run(vec![call("close","plan",json!({"items":[{"id":"check","description":"Check result","status":"done","evidence":"observed check"}],"finish":"Checks observed; finished."}))],
        &["--config",config.to_str().unwrap(),"-p","report"]);
    success(&out);
    assert_eq!(
        String::from_utf8_lossy(&out.stdout).trim(),
        "Checks observed; finished."
    );
    let state = s.state("main");
    protocol_valid(&state);
    assert_eq!(state["completed"], true);
    assert_eq!(
        state["messages"].as_array().unwrap().last().unwrap()["role"],
        "tool"
    );
    let log = fs::read_to_string(s.0.join(".hrns/main.jsonl")).unwrap();
    assert!(log.contains("\"source\":\"tool\""));
    let resumed = s.run(vec![answer("Continued explicitly.")], &["--continue", "-p"]);
    success(&resumed);
    assert!(
        s.state("main")["messages"]
            .as_array()
            .unwrap()
            .iter()
            .any(|m| m["role"] == "user"
                && m["content"]
                    .as_str()
                    .is_some_and(|s| s.starts_with("Continue the existing task.")))
    );
}

#[test]
fn plan_finish_passes_the_existing_unfinished_work_gate() {
    let s = Sandbox::with_modules();
    let config = s.put("budget.json", br#"{"max_requests":2}"#);
    let out=s.run(vec![
        call("early","plan",json!({"items":[{"id":"check","description":"Check","status":"in_progress"}],"finish":"Premature."})),
        call("done","plan",json!({"items":[{"id":"check","description":"Check","status":"done","evidence":"observed check"}],"finish":"Verified completion."}))],
        &["--config",config.to_str().unwrap(),"-p","report"]);
    success(&out);
    assert_eq!(
        String::from_utf8_lossy(&out.stdout).trim(),
        "Verified completion."
    );
    protocol_valid(&s.state("main"));
    let log = fs::read_to_string(s.0.join(".hrns/main.jsonl")).unwrap();
    assert!(log.contains("finish_deferred"));
}

#[cfg(feature = "full")]
#[test]
fn full_asks_once_to_continue_after_an_explicit_partial_finish() {
    let s = Sandbox::with_modules();
    let config = s.put("budget.json", br#"{"max_requests":3}"#);
    let out=s.run(vec![
        call("first","plan",json!({"finish":"Gave up early.","finish_status":"partial"})),
        call("second","plan",json!({"finish":"Still blocked by X.","finish_status":"partial"}))],
        &["--preset","full","--config",config.to_str().unwrap(),"-p","report"]);
    success(&out);
    assert_eq!(String::from_utf8_lossy(&out.stdout).trim(), "[partial] Still blocked by X.");
    let log = fs::read_to_string(s.0.join(".hrns/main.jsonl")).unwrap();
    assert_eq!(log.matches("finish_deferred").count(), 1);
}

#[cfg(target_os = "macos")]
#[cfg(feature = "full")]
#[test]
fn full_task_boundary_allows_own_signals_and_local_sockets_only_inside_roots() {
    let s = Sandbox::new();
    // A pre-existing hrns directory in /tmp stands for a parent broker's.
    let parent = format!("/tmp/.hrns-{}/boundary-parent", unsafe { libc::getuid() });
    {
        use std::os::unix::fs::DirBuilderExt;
        let _ = std::fs::DirBuilder::new().recursive(true).mode(0o700).create(&parent);
    }
    // perl ships with macOS under the readable /usr/bin grant.
    let script = concat!(
        "sleep 5 & p=$!; kill $p && echo signal_ok || echo signal_denied; ",
        "touch /tmp/task-scratch-$$ 2>/dev/null && echo tmp_ok && rm -f /tmp/task-scratch-$$ || echo tmp_denied; ",
        "ls /tmp/.hrns-$(id -u)/boundary-parent/ >/dev/null 2>&1 && echo parent_visible || echo parent_denied; ",
        "mkdir /tmp/hrns-task-own-$$ && touch /tmp/hrns-task-own-$$/f && echo own_ok && rm -rf /tmp/hrns-task-own-$$ || echo own_denied; ",
        "perl -e 'use Socket; socket(S, PF_UNIX, SOCK_STREAM, 0) or die; ",
        "bind(S, sockaddr_un(\"$ENV{TMPDIR}/t.sock\")) ? print \"bind_ok\\n\" : print \"bind_denied\\n\"; ",
        "socket(T, PF_UNIX, SOCK_STREAM, 0) or die; ",
        "bind(T, sockaddr_un(\"/tmp/.hrns-$</boundary-parent/s.sock\")) ? print \"outside_bound\\n\" : print \"outside_denied\\n\"'"
    );
    let out = s.run(vec![
        call("b", "exec", json!({"command":script})),
        answer("Checked.")], &["--preset","full","--allow-exec","-p","check the boundary"]);
    success(&out);
    let result = &tool_results(&s.state("main"))[0];
    assert!(result.contains("signal_ok"), "{result}");
    assert!(result.contains("bind_ok"), "{result}");
    assert!(result.contains("outside_denied"), "{result}");
    assert!(result.contains("tmp_ok"), "{result}");
    assert!(result.contains("parent_denied"), "{result}");
    assert!(result.contains("own_ok"), "{result}");
}

#[test]
fn invalid_out_of_order_or_failed_batch_completion_cannot_finish() {
    for scenario in [
        "validation",
        "order",
        "earlier_error",
        "length",
        "empty",
        "whitespace",
        "workspace_action",
    ] {
        let s = Sandbox::new();
        let close = call("close", "plan", json!({"finish":"Must not finish."}));
        let message = match scenario {
            "workspace_action" => {
                json!({"role":"assistant","tool_calls":[call("write","write",json!({"path":"file","content":"authorized write"}))["tool_calls"][0],close["tool_calls"][0]]})
            }
            "empty" => call("close", "plan", json!({"finish":""})),
            "whitespace" => call("close", "plan", json!({"finish":" \t\r\n"})),
            "validation" => call(
                "close",
                "plan",
                json!({"items":[{"id":"bad","description":"Bad","status":"done"}],"finish":"Must not finish."}),
            ),
            "order" => {
                json!({"role":"assistant","tool_calls":[close["tool_calls"][0],call("read","read",json!({"path":"absent"}))["tool_calls"][0]]})
            }
            "earlier_error" => {
                json!({"role":"assistant","tool_calls":[call("read","read",json!({"path":"absent"}))["tool_calls"][0],close["tool_calls"][0]]})
            }
            _ => json!({"choices":[{"message":close,"finish_reason":"length"}]}),
        };
        let out = s.run(
            vec![message, answer("Recovered explicitly.")],
            &["-p", "report"],
        );
        success(&out);
        assert_eq!(
            String::from_utf8_lossy(&out.stdout).trim(),
            "Recovered explicitly.",
            "{scenario}"
        );
        let state = s.state("main");
        protocol_valid(&state);
        let log = fs::read_to_string(s.0.join(".hrns/main.jsonl")).unwrap();
        // A reply cut by the output limit is discarded before any tool runs.
        assert!(
            tool_results(&state).iter().any(|r| r.contains("error"))
                || log.contains("cut_reply_discarded"),
            "{scenario}"
        );
        assert!(!log.contains("\"source\":\"tool\""), "{scenario}");
    }
}

#[test]
fn completion_guidance_respects_parent_and_research_tool_lists() {
    let s = Sandbox::with_modules();
    s.put("public", "public finding");
    let plugin=s.put("inspect-scopes.lua",r#"
local complete=host.complete
host.complete=function(request)
  local plan=false
  for _,tool in ipairs(request.tools or {}) do
    if tool['function'].name=='plan' then plan=true end
  end
  local notice=request.messages[#request.messages].content
  -- The budget note is sent only when it carries guidance; offered plan tools need none.
  assert(plan or notice:find('plan.finish',1,true)==nil,'guidance exposes an unavailable completion tool')
  return complete(request)
end
"#);
    let out = s.run(
        vec![
            call("delegate", "subagent", json!({"task":"Read public."})),
            call("read", "read", json!({"path":"public"})),
            answer("Public finding."),
            answer("Reported finding."),
        ],
        &[
            "--plugin",
            plugin.to_str().unwrap(),
            "-p",
            "Research public",
        ],
    );
    success(&out);
    protocol_valid(&s.state("main"));
    protocol_valid(&s.state("main-child-1"));
}

#[test]
fn static_check_feedback_respects_tool_scope_state_and_noncompile_commands() {
    let s = Sandbox::with_modules();
    let plugin=s.put("static-scope.lua",r#"
local function observed(state,argv,result)
 local event={name='exec',arguments=hrns.encode({argv=hrns.array(argv)}),result=result}
 for _,fn in ipairs(hrns.hooks.tool_end) do fn(event,state) end
end
local function check(state,offered,expected)
 local request={messages=hrns.array({{role='user',content='inspect'}}),tools=offered}
 for _,fn in ipairs(hrns.hooks.before_request) do fn(request,state) end
 local _,n=hrns.encode(request.messages):gsub('The last command compiled or statically checked','')
 assert(n==expected,'static advice scope/command incorrect')
end
function hrns.run()
 local state=hrns.new_state('main');local exec=hrns.array({{['function']={name='exec'}}})
 local success='exit_code=0 timed_out=false truncated=false'
 for _,argv in ipairs({{'cargo','check'},{'cargo','build'},{'node','--check','main.js'},
                       {'/toolchain/rustc','--test','check.rs'},{'sh','-c','rustc lib.rs'}}) do
  observed(state,argv,success);check(state,exec,1)
  check(state,hrns.decode('null'),0);check(hrns.new_state('other'),exec,0)
 end
 for _,argv in ipairs({{'rustc','--version','fake.rs'},{'rustc','--print=cfg','fake.rs'},
                       {'rustc','--explain','E0425','fake.rs'},{'cargo','test'},
                       {'node','main.js'},{'sh','-c','rustc lib.rs && true'}}) do
  observed(state,argv,success);check(state,exec,0)
 end
 observed(state,{'rustc','lib.rs'},'exit_code=0 timed_out=true truncated=false');check(state,exec,0)
 observed(state,{'rustc','lib.rs'},'exit_code=1 timed_out=false truncated=false');check(state,exec,0)
 return 'static scope checked'
end
"#);
    let out = s
        .command()
        .arg("--fixture")
        .arg(s.fixture(vec![]))
        .arg("--plugin")
        .arg(plugin)
        .args(["-p", "inspect"])
        .output()
        .unwrap();
    success(&out);
}

#[test]
fn final_response_after_compilation_keeps_honest_unverified_return_available() {
    let s = Sandbox::new();
    s.put("lib.rs", "pub fn value()->u8 { 1 }\n");
    let config = s.put("limited.json", br#"{"max_requests":2}"#);
    let plugin=s.put("final-compile.lua",r#"
hrns.on('before_request',function(request)
 if host.budget_status().requests_remaining==1 then
  assert(not hrns.encode(request.messages):find('The last command compiled or statically checked',1,true),
         'last response encouraged an unobservable new check')
 end
end)
"#);
    let out = s.run(
        vec![
            call(
                "compile",
                "exec",
                json!({"command":"rustc --crate-type lib lib.rs -o libcheck.rlib"}),
            ),
            answer("Compiled successfully; runtime behavior remains unverified."),
        ],
        &[
            "--allow-exec",
            "--config",
            config.to_str().unwrap(),
            "--plugin",
            plugin.to_str().unwrap(),
            "check",
        ],
    );
    success(&out);
    protocol_valid(&s.state("main"));
}

#[test]
fn verification_feedback_is_advisory_scoped_and_not_saved() {
    let s = Sandbox::with_modules();
    let plugin=s.put("inspect-verification.lua",r#"
local function observed(state, name, result)
  local event={name=name, arguments='{}', result=result, call_id='check'}
  for _,hook in ipairs(hrns.hooks.tool_end) do hook(event,state) end
end
local function check(state, tools, expected)
  local request={messages=hrns.array({{role='user',content='inspect'}}),tools=tools}
  for _,hook in ipairs(hrns.hooks.before_request) do hook(request,state) end
  local _,count=hrns.encode(request.messages):gsub('A command returned a nonzero exit status','')
  assert(count==expected,'verification feedback missing or leaked')
  assert(#state.messages==1,'advice was persisted into conversation')
  if expected==1 then
    local text=hrns.encode(request.messages)
    assert(text:find('Do not bypass failing behavioral tests',1,true))
    assert(text:find('honest partial/blocked outcome',1,true))
  end
end
function hrns.run()
  local state=hrns.new_state('main')
  local exec=hrns.array({{['function']={name='exec'}}})
  check(state,exec,0)
  observed(state,'exec','exit_code=101 timed_out=false truncated=false\nstderr:\nrunner unavailable')
  check(state,exec,1)
  check(state,hrns.decode('null'),0)
  check(hrns.new_state('other'),exec,0)
  observed(state,'read','exit_code=0')
  check(state,exec,0)
  observed(state,'exec','exit_code=0 timed_out=false truncated=false')
  check(state,exec,0)
  observed(state,'exec','exit_code=nil timed_out=true')
  check(state,exec,0)
  return 'verification feedback checked'
end
"#);
    let out = s
        .command()
        .arg("--fixture")
        .arg(s.fixture(vec![]))
        .arg("--plugin")
        .arg(plugin)
        .args(["-p", "inspect"])
        .output()
        .unwrap();
    success(&out);
    assert!(String::from_utf8_lossy(&out.stdout).contains("verification feedback checked"));
}

#[test]
fn plan_context_is_not_duplicated_but_missing_stale_or_clipped_results_are_restored() {
    let s = Sandbox::with_modules();
    let plugin=s.put("inspect-plan-context.lua",r#"
local hooks=hrns.hooks.before_request
local task={id='task',description='UNIQUE_PLAN_MARKER',status='pending'}
local plan=hrns.array({task})
local encoded=hrns.encode(plan)
local function check(messages, expected)
  local state=hrns.new_state('main'); state.plan=plan
  local request={messages=messages}
  for _,hook in ipairs(hooks) do hook(request,state) end
  local _,count=hrns.encode(request.messages):gsub('UNIQUE_PLAN_MARKER','')
  assert(count==expected,'plan context duplicated or lost: '..count)
end
local function history(result, name)
 return hrns.array({{role='system',content='inspect'},
  {role='assistant',tool_calls=hrns.array({{id='p',type='function',['function']={name=name or 'plan',arguments='{}'}}})},
  {role='tool',tool_call_id='p',content=result}})
end
function hrns.run()
  check(history(encoded),1)
  local null_calls=history(encoded)
  table.insert(null_calls,{role='assistant',content='pending work',tool_calls=hrns.decode('null')})
  check(null_calls,1)
  check(hrns.array({{role='system',content='compacted summary'}}),1)
  check(history('[{"id":"old"}]'),1)
  check(history('[truncated]'),1)
  check(history('{"error":"invalid update"}'),1)
  check(history(encoded,'read'),2)
  local messages=history(encoded)
  table.insert(messages,{role='assistant',tool_calls=hrns.array({{id='later',type='function',['function']={name='plan',arguments='{}'}}})})
  check(messages,2)
  table.insert(messages,{role='tool',tool_call_id='later',content='[{"id":"old"}]'})
  check(messages,2)
  return 'plan context checked'
end
"#);
    let out = s
        .command()
        .arg("--fixture")
        .arg(s.fixture(vec![]))
        .arg("--plugin")
        .arg(plugin)
        .args(["-p", "inspect"])
        .output()
        .unwrap();
    success(&out);
    assert!(String::from_utf8_lossy(&out.stdout).contains("plan context checked"));
}

#[test]
fn budget_guidance_accepts_an_explicit_null_tool_list() {
    let s = Sandbox::new();
    let plugin=s.put("null-tools.lua",r#"
function hrns.run()
 local state=hrns.new_state('main')
 local result=hrns.model(state,{messages=hrns.array({{role='user',content='No tools.'}}),tools=hrns.decode('null')},false)
 return result.message.content
end
"#);
    let out = s.run(
        vec![answer("No tools used.")],
        &["--plugin", plugin.to_str().unwrap(), "-p", "probe"],
    );
    success(&out);
    assert_eq!(
        String::from_utf8_lossy(&out.stdout).trim(),
        "No tools used."
    );
}

#[test]
fn unchanged_inspection_feedback_survives_interleaving_but_is_ephemeral() {
    let s = Sandbox::with_modules();
    s.put("public.txt", "public");
    let plugin = s.put("inspect-notice.lua", r#"
local complete=host.complete
local calls=0
host.complete=function(request)
  calls=calls+1
  local notices=0
  for _,message in ipairs(request.messages) do
    if type(message.content)=='string' and message.content:find('Repeated unchanged inspection:',1,true) then
      notices=notices+1
      assert(message.role=='system')
      assert(message.content:find('list',1,true))
    end
  end
  assert(notices==(calls>=4 and 1 or 0),'unexpected inspection feedback')
  return complete(request)
end
"#);
    let call = |id: &str, name: &str, args: Value| {
        json!({"role":"assistant","tool_calls":[{
        "id":id,"type":"function","function":{"name":name,"arguments":args.to_string()}}]})
    };
    let out = s.run(
        vec![
            call("list-one", "list", json!({})),
            call("read", "read", json!({"path":"public.txt"})),
            call("list-two", "list", json!({"path":"."})),
            call("list-empty", "list", json!({"path":""})),
            answer("Done."),
        ],
        &[
            "--plugin",
            plugin.to_str().unwrap(),
            "-p",
            "Inspect public files",
        ],
    );
    success(&out);
    assert!(
        !s.state("main")["messages"]
            .to_string()
            .contains("Repeated unchanged inspection:")
    );
}

#[cfg(feature = "full")]
#[test]
fn full_work_progress_notice_keeps_tools_and_resets_after_direct_edit() {
    let s = Sandbox::with_modules();
    let config = s.put("progress-config.json", br#"{"max_requests":12,"max_total_tokens":1000000}"#);
    let plugin = s.put("progress-notice.lua", r#"
local complete=host.complete
local calls=0
host.complete=function(request)
  calls=calls+1
  local notices=0
  for _,message in ipairs(request.messages) do
    if type(message.content)=='string' and message.content:find('Work progress:',1,true) then
      notices=notices+1
      assert(message.role=='system')
      assert(message.content:find('Commands may already have changed files',1,true))
      assert(message.content:find('call edit, edit_many or apply_patch',1,true))
      assert(message.content:find('read only that range',1,true))
    end
  end
  assert(notices==(calls==7 and 1 or 0),'incorrect work progress notice')
  if calls==7 then
    local offered=false
    for _,tool in ipairs(request.tools or {}) do
      if tool['function'].name=='write' then offered=true end
    end
    assert(offered,'progress notice withheld write')
  end
  return complete(request)
end
"#);
    let mut responses = Vec::new();
    for i in 0..6 {
        s.put(&format!("public-{i}.txt"), format!("public {i}"));
        if i == 0 {
            responses.push(call("read-many", "read_many", json!({"ranges":[{"path":"public-0.txt"}]})));
        } else {
            responses.push(call(&format!("read-{i}"), "read", json!({"path":format!("public-{i}.txt")})));
        }
    }
    responses.push(call("write", "write", json!({"path":"new.txt","content":"done"})));
    responses.push(answer("Done."));
    let out = s.run(responses, &["--preset", "full", "--config", config.to_str().unwrap(), "--plugin", plugin.to_str().unwrap(), "-p", "edit"]);
    success(&out);
    assert_eq!(fs::read_to_string(s.0.join("new.txt")).unwrap(), "done");
    assert!(!s.state("main").to_string().contains("Work progress:"));
}

#[cfg(feature = "full")]
#[test]
fn full_first_edit_prompts_early_behavioral_check_once_without_withholding_tools() {
    let s = Sandbox::with_modules();
    let plugin = s.put("edit-check-notice.lua", r#"
local complete=host.complete
local calls=0
host.complete=function(request)
  calls=calls+1
  local notices=0
  for _,message in ipairs(request.messages) do
    if type(message.content)=='string' and message.content:find('A source edit was observed.',1,true) then
      notices=notices+1
      assert(message.role=='system')
    end
  end
  assert(notices==(calls==2 and 1 or 0),'edit verification notice appeared at the wrong time')
  if calls==2 then
    local offered=false
    for _,tool in ipairs(request.tools or {}) do
      if tool['function'].name=='exec' then offered=true end
    end
    assert(offered,'edit verification notice withheld exec')
  end
  return complete(request)
end
"#);
    let out = s.run(
        vec![
            call("write", "write", json!({"path":"note.rs","content":"changed"})),
            call("read", "read", json!({"path":"note.rs"})),
            answer("Edited and read back; behavioral checks are still unverified."),
            call("unverified", "plan", json!({"finish":"Source remains unverified.","finish_status":"partial"})),
            call("unverified-final", "plan", json!({"finish":"Source remains unverified.","finish_status":"partial"})),
        ],
        &["--preset", "full", "--plugin", plugin.to_str().unwrap(), "-p", "Edit note"],
    );
    success(&out);
    assert_eq!(fs::read_to_string(s.0.join("note.rs")).unwrap(), "changed");
    assert!(s.state("main")["source_edit_needs_check"].as_bool().unwrap());
    assert!(!s.state("main").to_string().contains("A source edit was observed."));
}

#[cfg(feature = "full")]
#[test]
fn full_edit_check_edit_cycle_prompts_for_final_change() {
    let s = Sandbox::with_modules();
    let plugin = s.put("edit-cycle-notice.lua", r#"
local complete=host.complete
local calls=0
host.complete=function(request)
  calls=calls+1
  local notices=0
  for _,message in ipairs(request.messages) do
    if message.role=='system' and type(message.content)=='string'
      and message.content:find('A source edit was observed.',1,true) then notices=notices+1 end
  end
  assert(notices==((calls==2 or calls==4) and 1 or 0),'latest edit notice missing or stale')
  if calls==5 then
    local deferred=false
    for _,message in ipairs(request.messages) do
      if message.role=='user' and type(message.content)=='string'
        and message.content:find('lacks an observed relevant check after the latest change.',1,true) then deferred=true end
    end
    assert(deferred,'final edit did not receive one verification continuation')
  end
  return complete(request)
end
"#);
    let out = s.run(
        vec![
            call("first", "write", json!({"path":"note.rs","content":"old"})),
            call("check", "exec", json!({"command":":"})),
            call("later", "edit", json!({"path":"note.rs","edits":[{"old":"old","new":"new"}]})),
            call("premature", "plan", json!({"items":[{"id":"work","description":"Check edits",
                "status":"done","evidence":"earlier command"}],"finish":"Done."})),
            call("latest-check", "exec", json!({"command":":"})),
            answer("The final edit was checked by the latest command."),
        ],
        &["--preset", "full", "--plugin", plugin.to_str().unwrap(), "-p", "Edit and check"],
    );
    success(&out);
    assert_eq!(fs::read_to_string(s.0.join("note.rs")).unwrap(), "new");
    assert!(!s.state("main").to_string().contains("A source edit was observed."));
}

#[cfg(feature = "full")]
#[test]
fn full_final_edit_does_not_consume_an_unavailable_followup_request() {
    let s = Sandbox::new();
    let config = s.put("budget.json", json!({"max_requests":4}).to_string());
    let out = s.run(
        vec![
            call("first", "write", json!({"path":"note.txt","content":"old"})),
            call("check", "exec", json!({"command":":"})),
            call("later", "edit", json!({"path":"note.txt","edits":[{"old":"old","new":"new"}]})),
            answer("The last edit was not behaviorally checked."),
        ],
        &["--preset", "full", "--config", config.to_str().unwrap(), "-p", "Edit and report"],
    );
    success(&out);
    assert_eq!(fs::read_to_string(s.0.join("note.txt")).unwrap(), "new");
    assert!(String::from_utf8_lossy(&out.stdout).contains("not behaviorally checked"));
}

#[cfg(feature = "full")]
#[test]
fn full_possible_command_edit_gets_truthful_one_time_check_advice() {
    skip_without_task_boundary!();
    let s = Sandbox::with_modules();
    let plugin = s.put("command-edit-notice.lua", r#"
local complete=host.complete
local calls=0
host.complete=function(request)
  calls=calls+1
  local notices=0
  for _,message in ipairs(request.messages) do
    if message.role=='system' and type(message.content)=='string'
      and message.content:find('The last command may have changed workspace files.',1,true) then
      notices=notices+1
      assert(message.content:find('command success alone does not establish a file change',1,true))
    end
  end
  assert(notices==(calls==3 and 1 or 0),'possible command edit advice missing or repeated')
  return complete(request)
end
"#);
    let out = s.run(
        vec![
            call("inspect", "exec", json!({"command":"pwd"})),
            call("change", "exec", json!({"command":"printf changed > command.txt"})),
            call("read", "read", json!({"path":"command.txt"})),
            answer("The command changed the file; behavioral checks remain unverified."),
        ],
        &["--preset", "full", "--plugin", plugin.to_str().unwrap(), "-p", "Command edit"],
    );
    success(&out);
    assert_eq!(fs::read_to_string(s.0.join("command.txt")).unwrap(), "changed");
    assert!(!s.state("main").to_string().contains("The last command may have changed"));
}

#[cfg(feature = "full")]
#[test]
fn full_edit_notice_survives_request_rebuild_before_delivery() {
    let s = Sandbox::with_modules();
    let plugin = s.put("edit-check-rebuild.lua", r#"
local complete=host.complete
local calls=0
local rebuilt=false
host.live_boundary=function()
  if calls==1 and not rebuilt then rebuilt=true; return true end
  return false
end
host.complete=function(request)
  calls=calls+1
  local notices=0
  for _,message in ipairs(request.messages) do
    if message.role=='system' and message.content=='A source edit was observed. '
      ..'Complete any known dependent edits, then run the requested focused behavioral check while '
      ..'there is still budget to inspect its result and repair a failure. '
      ..'Do not treat a passing compile check or an unrun test as behavioral verification. '
      ..'Keep a later response for an accurate final report; do not repeat checks already observed.' then
      notices=notices+1
    end
  end
  assert(notices==(calls==2 and 1 or 0),'edit notice lost or repeated after rebuild')
  return complete(request)
end
"#);
    let out = s.run(
        vec![
            call("write", "write", json!({"path":"note.rs","content":"changed"})),
            call("read", "read", json!({"path":"note.rs"})),
            answer("Edited; behavioral checks are still unverified."),
            call("unverified", "plan", json!({"finish":"Source remains unverified.","finish_status":"partial"})),
            call("unverified-final", "plan", json!({"finish":"Source remains unverified.","finish_status":"partial"})),
        ],
        &["--preset", "full", "--plugin", plugin.to_str().unwrap(), "-p", "Edit note"],
    );
    success(&out);
    assert_eq!(fs::read_to_string(s.0.join("note.rs")).unwrap(), "changed");
    assert!(s.state("main")["source_edit_needs_check"].as_bool().unwrap());
    assert!(!s.state("main").to_string().contains("A source edit was observed."));
}

#[test]
fn inspection_feedback_is_invalidated_by_mutations_and_errors() {
    for middle in [
        json!({"name":"write","arguments":{"path":"new.txt","content":"new"}}),
        json!({"name":"read","arguments":{"path":"missing.txt"}}),
    ] {
        let s = Sandbox::new();
        let plugin = s.put("no-notice.lua", r#"
local complete=host.complete
host.complete=function(request)
  for _,message in ipairs(request.messages) do
    assert(type(message.content)~='string' or not message.content:find('Repeated unchanged inspection:',1,true))
  end
  return complete(request)
end
"#);
        let call = |id: &str, name: &str, args: Value| {
            json!({"role":"assistant","tool_calls":[{
            "id":id,"type":"function","function":{"name":name,"arguments":args.to_string()}}]})
        };
        let out = s.run(
            vec![
                call("list-one", "list", json!({})),
                call(
                    "middle",
                    middle["name"].as_str().unwrap(),
                    middle["arguments"].clone(),
                ),
                call("list-two", "list", json!({})),
                answer("Observed."),
            ],
            &[
                "--plugin",
                plugin.to_str().unwrap(),
                "-p",
                "Inspect public files",
            ],
        );
        success(&out);
    }
}

#[test]
fn inspection_feedback_requires_equal_results_visible_in_the_actual_request() {
    for changed in [true, false] {
        let s = Sandbox::new();
        s.put("public.txt", "before");
        let plugin = s.put("inspect-freshness.lua", format!(r#"
local changed={changed}
local complete=host.complete
local calls=0
hrns.on('before_request',function(request)
  if not changed and calls==2 then
    local messages=hrns.array({{}})
    for _,message in ipairs(request.messages) do
      if message.role~='tool' then table.insert(messages,message) end
    end
    request.messages=messages
  end
end)
host.complete=function(request)
  calls=calls+1
  if changed and calls==2 then host.write('public.txt','after') end
  for _,message in ipairs(request.messages) do
    assert(type(message.content)~='string' or not message.content:find('Repeated unchanged inspection:',1,true),
      'stale or unequal observation produced feedback')
  end
  return complete(request)
end
"#, changed=if changed { "true" } else { "false" }));
        let call = |id: &str| {
            json!({"role":"assistant","tool_calls":[{
            "id":id,"type":"function","function":{"name":"read","arguments":"{\"path\":\"public.txt\"}"}}]})
        };
        let out = s.run(
            vec![call("read-one"), call("read-two"), answer("Observed.")],
            &[
                "--plugin",
                plugin.to_str().unwrap(),
                "-p",
                "Read public files",
            ],
        );
        success(&out);
    }
}

#[test]
fn inspection_feedback_is_stable_across_transient_retries() {
    let s = Sandbox::with_modules();
    let config = s.put("retry.json", br#"{"max_retries":1,"retry_delay_ms":0}"#);
    let plugin = s.put("inspect-retry-feedback.lua", r#"
local complete=host.complete
local calls,original=0,nil
host.complete=function(request)
  calls=calls+1
  if calls>=3 then
    local notices=0
    for _,message in ipairs(request.messages) do
      if type(message.content)=='string' and message.content:find('Repeated unchanged inspection:',1,true) then
        notices=notices+1
      end
    end
    assert(notices==1,'feedback missing or duplicated during retry')
    local encoded=hrns.encode(request)
    if original then assert(encoded==original,'retry changed advisory request') else original=encoded end
  end
  return complete(request)
end
"#);
    let call = |id: &str| {
        json!({"role":"assistant","tool_calls":[{
        "id":id,"type":"function","function":{"name":"list","arguments":"{}"}}]})
    };
    let out = s.run(
        vec![
            call("list-one"),
            call("list-two"),
            json!({"error":{"kind":"transient","message":"fixture","retryable":true}}),
            answer("Observed."),
        ],
        &[
            "--config",
            config.to_str().unwrap(),
            "--plugin",
            plugin.to_str().unwrap(),
            "-p",
            "Inspect public files",
        ],
    );
    success(&out);
    let notices = fs::read_to_string(s.0.join(".hrns/main.jsonl"))
        .unwrap()
        .lines()
        .map(|line| serde_json::from_str::<Value>(line).unwrap())
        .filter(|event| event["type"] == "inspection_feedback")
        .count();
    assert_eq!(notices, 1);
}

#[test]
fn search_streams_long_lines_and_discards_matches_from_invalid_files() {
    let s = Sandbox::with_modules();
    let config = s.put("search-config.json", r#"{"tool_output_bytes":1024}"#);
    s.put(
        "data/valid.txt",
        format!("{}needle\nxneedle\n", "日".repeat(2000)),
    );
    s.put("data/binary", b"needle\0");
    s.put("data/invalid", b"needle\n\xff");
    s.put("many.txt", "needle\n".repeat(1000));
    let plugin = s.put(
        "no-whole-search.lua",
        r#"
local read=host.read
host.read=function(path)
  assert(not path:find('data/',1,true) and path~='many.txt','search loaded a whole file')
  return read(path)
end
"#,
    );
    let out = s.run(
        vec![
            call("search", "search", json!({"query":"needle","path":"data"})),
            call(
                "bounded",
                "search",
                json!({"query":"needle","path":"many.txt"}),
            ),
            answer("Observed search results."),
        ],
        &[
            "--config",
            config.to_str().unwrap(),
            "--plugin",
            plugin.to_str().unwrap(),
            "-p",
            "Search",
        ],
    );
    success(&out);
    let results = tool_results(&s.state("main"));
    let first: Value = serde_json::from_str(&results[0]).unwrap();
    assert_eq!(first["skipped"], 2);
    assert_eq!(first["truncated"], false);
    assert_eq!(first["matches"].as_array().unwrap().len(), 2);
    assert_eq!(
        first["matches"][0]["text"],
        format!("{}\n[truncated]", "日".repeat(74))
    );
    assert_eq!(first["matches"][1]["line"], 2);
    let bounded: Value = serde_json::from_str(&results[1]).unwrap();
    assert_eq!(bounded["truncated"], true);
    assert!(!bounded["matches"].as_array().unwrap().is_empty());
    assert!(results.iter().all(|text| text.len() <= 1024));
}

#[test]
fn project_inspection_returns_fresh_readme_and_recursive_paths_without_writes() {
    let s = Sandbox::with_modules();
    s.put("README.md", "Original project requirements.\n");
    s.put("src/example.rs", "pub fn answer() -> u32 { 42 }\n");
    let out = s.run(
        vec![
            call("first", "inspect_project", json!({})),
            call(
                "edit",
                "edit",
                json!({"path":"README.md", "edits":[{"old":"Original","new":"Updated"}]}),
            ),
            call("second", "inspect_project", json!({})),
            answer("Inspected both versions."),
        ],
        &["-p", "Inspect project context"],
    );
    success(&out);
    let results = tool_results(&s.state("main"));
    let first: Value = serde_json::from_str(&results[0]).unwrap();
    let second: Value = serde_json::from_str(&results[2]).unwrap();
    assert!(
        first["paths"]
            .as_array()
            .unwrap()
            .contains(&json!("src/example.rs"))
    );
    assert_eq!(first["paths_truncated"], false);
    assert_eq!(
        first["readme"]["content"],
        "Original project requirements.\n"
    );
    assert_eq!(
        second["readme"]["content"],
        "Updated project requirements.\n"
    );
    assert_eq!(second["readme"]["eof"], true);
    assert_eq!(
        fs::read_to_string(s.0.join("src/example.rs")).unwrap(),
        "pub fn answer() -> u32 { 42 }\n"
    );
}

#[test]
#[cfg(feature = "full")]
fn full_project_inspection_previews_user_named_source_without_reading_other_files() {
    let s=Sandbox::with_modules();
    s.put("README.md","Project overview.\n");
    let source="local answer = 7\nreturn answer\n";
    s.put("lua/target.lua",source);
    s.put("lua/other.lua","unrelated source must not be previewed\n");
    let out=s.run(vec![call("inspect","inspect_project",json!({})),answer("Located source.")],
        &["--preset","full","-p","Update lua/target.lua and check it."]);
    success(&out);
    let result:Value=serde_json::from_str(&tool_results(&s.state("main"))[0]).unwrap();
    assert_eq!(result["target_source"]["path"],"lua/target.lua");
    assert_eq!(result["target_source"]["content"],"1: local answer = 7\n2: return answer\n3: ");
    assert!(result["target_source"]["next_line"].is_null());
    assert_eq!(result["readme"]["content"],"Project overview.\n");
    assert!(!result.to_string().contains("unrelated source must not be previewed"));
}

#[test]
#[cfg(feature = "full")]
fn full_project_inspection_does_not_follow_user_named_source_symlink() {
    let s=Sandbox::with_modules();
    let outside=Sandbox::with_modules();
    let secret=outside.put("outside.lua","outside-canary-must-not-appear");
    s.put("README.md","Project overview.\n");
    fs::create_dir_all(s.0.join("lua")).unwrap();
    std::os::unix::fs::symlink(&secret,s.0.join("lua/target.lua")).unwrap();
    let out=s.run(vec![call("inspect","inspect_project",json!({})),answer("Inspected.")],
        &["--preset","full","-p","Inspect lua/target.lua."]);
    success(&out);
    let result:Value=serde_json::from_str(&tool_results(&s.state("main"))[0]).unwrap();
    // a7bee25: unreadable named sources are listed separately, never previewed.
    assert_eq!(result["named_source_unavailable"],json!(["lua/target.lua"]));
    assert!(result["target_source"].is_null());
    assert!(!result.to_string().contains("outside-canary"));
}

#[test]
fn project_inspection_bounds_escaped_unicode_preview_and_marks_omitted_paths() {
    let s = Sandbox::with_modules();
    let original = "日\n\"\\\u{1}".repeat(1000);
    s.put("README.md", &original);
    for index in 0..150 {
        s.put(&format!("src/file-{index:03}.txt"), "untouched");
    }
    let config = s.put("config.json", br#"{"tool_output_bytes":1024}"#);
    let out = s.run(
        vec![
            call("inspect", "inspect_project", json!({})),
            answer("Preview only."),
        ],
        &[
            "--config",
            config.to_str().unwrap(),
            "--read-only",
            "-p",
            "Inspect",
        ],
    );
    success(&out);
    let results = tool_results(&s.state("main"));
    assert!(results[0].len() <= 1024);
    let result: Value = serde_json::from_str(&results[0]).unwrap();
    assert_eq!(result["paths_truncated"], true);
    assert_eq!(result["readme"]["eof"], false);
    let content = result["readme"]["content"].as_str().unwrap();
    assert!(!content.is_empty());
    assert!(original.starts_with(content));
    assert_eq!(result["readme"]["next_byte_offset"], content.len());
    assert_eq!(result["readme"]["file_bytes"], original.len());
    assert_eq!(fs::read_to_string(s.0.join("README.md")).unwrap(), original);
}

#[test]
fn project_inspection_keeps_listing_when_readme_missing_or_symlinked_outside() {
    for linked in [false, true] {
        let s = Sandbox::with_modules();
        let outside = Sandbox::with_modules();
        let secret = outside.put("secret.txt", "outside-canary-must-not-appear");
        s.put("src/example.txt", "ordinary project data");
        if linked {
            std::os::unix::fs::symlink(&secret, s.0.join("README.md")).unwrap();
        }
        let out = s.run(
            vec![
                call("inspect", "inspect_project", json!({})),
                answer("README unavailable."),
            ],
            &["--read-only", "-p", "Inspect"],
        );
        success(&out);
        let results = tool_results(&s.state("main"));
        let result: Value = serde_json::from_str(&results[0]).unwrap();
        assert_eq!(result["readme"]["unavailable"], true);
        assert!(
            result["paths"]
                .as_array()
                .unwrap()
                .contains(&json!("src/example.txt"))
        );
        assert!(!results[0].contains("outside-canary"));
        assert_eq!(
            fs::read_to_string(secret).unwrap(),
            "outside-canary-must-not-appear"
        );
    }
}

#[test]
fn a_reply_cut_by_the_output_limit_is_discarded_and_resent_in_smaller_steps() {
    let s = Sandbox::new();
    let cut = json!({"choices":[{"message":call("w","write",json!({"path":"big","content":"partial"})),"finish_reason":"length"}]});
    let out = s.run(vec![cut, call("w2", "write", json!({"path":"small","content":"ok"})), answer("Done in smaller steps.")],
        &["--allow-exec", "-p", "write files"]);
    success(&out);
    assert!(!s.0.join("big").exists());
    assert!(s.0.join("small").exists());
    let log = fs::read_to_string(s.0.join(".hrns/main.jsonl")).unwrap();
    assert!(log.contains("cut_reply_discarded"));
}

#[test]
fn provider_output_limit_requests_one_continuation_and_then_finishes() {
    let s=Sandbox::new();
    let out=s.run(vec![json!({"error":{"kind":"output_limit","message":"synthetic output cap"}}),
        answer("Finished after the output cap.")],&["--json","-p","go"]);
    success(&out);
    let log=fs::read_to_string(s.0.join(".hrns/main.jsonl")).unwrap();
    assert!(log.contains("output_limit_continue"));
    assert!(String::from_utf8_lossy(&out.stdout).contains("Finished after the output cap."));
}

#[test]
fn repeated_provider_output_limit_stops_after_one_continuation() {
    let s=Sandbox::new();
    let capped=json!({"error":{"kind":"output_limit","message":"synthetic output cap"}});
    let out=s.run(vec![capped.clone(),capped,answer("must not be reached")],&["--json","-p","go"]);
    assert!(!out.status.success());
    let text=String::from_utf8_lossy(&out.stdout);
    assert_eq!(text.matches("output_limit_continue").count(),1);
    assert!(!text.contains("must not be reached"));
}

#[test]
#[cfg(feature = "full")]
fn search_case_option_is_coding_agent_only_and_optional() {
    let s = Sandbox::new();
    for preset in ["minimum", "standard", "full"] {
        let mut command = s.command();
        command.args(["--preset", preset, "--list-tools"]);
        if preset != "minimum" {command.args(["--extensions", "standard"]);}
        let out = command.output().unwrap();
        success(&out);
        let tools: Value = serde_json::from_slice(&out.stdout).unwrap();
        let search = tools.as_array().unwrap().iter().find(|t| t["function"]["name"] == "search");
        if preset == "minimum" { assert!(search.is_none()); continue; }
        let schema = &search.unwrap()["function"]["parameters"];
        assert!(schema["properties"].get("case_sensitive").is_some());
        assert_eq!(schema["required"], json!(["query"]));
        assert_eq!(schema["properties"]["case_sensitive"]["type"], "boolean");
    }
    s.put("case.txt", "ALPHA Ä\nalpha ä\nAlpha Ä\n");
    let out = s.run(vec![
        call("default", "search", json!({"path":"case.txt","query":"alpha"})),
        call("exact", "search", json!({"path":"case.txt","query":"alpha","case_sensitive":true})),
        call("fold", "search", json!({"path":"case.txt","query":"aLpHa Ä","case_sensitive":false})),
        answer("Observed case search results."),
    ], &["--preset", "full", "--extensions", "standard", "-p", "Search"]);
    success(&out);
    let results = tool_results(&s.state("main"));
    let parsed: Vec<Value> = results.iter().map(|r| serde_json::from_str(r).unwrap()).collect();
    assert_eq!(parsed[0], parsed[1]);
    assert_eq!(parsed[0]["matches"].as_array().unwrap().len(), 1);
    assert_eq!(parsed[0]["matches"][0]["line"], 2);
    assert_eq!(parsed[2]["matches"].as_array().unwrap().len(), 2);
    assert_eq!(parsed[2]["matches"][0]["text"], "ALPHA Ä");
    assert_eq!(parsed[2]["matches"][1]["text"], "Alpha Ä");
}

#[test]
fn scoped_search_can_keep_one_hit_per_file_after_a_noisy_first_file() {
    for preset in ["standard", "full"] {
        if preset == "full" && !cfg!(feature = "full") { continue; }
        let s = Sandbox::with_modules();
        let cfg = s.put("config.json", br#"{"tool_output_bytes":1024}"#);
        s.put("docs/a.txt", "Rule: noisy\n".repeat(500));
        s.put("docs/b.txt", "intro\nRule: later\n");
        s.put("outside.txt", "Rule: outside\n");
        let out = s.run(vec![
            call("plain", "search", json!({"query":"Rule:","path":"docs"})),
            call("balanced", "search", json!({"query":"Rule:","path":"docs","matches_per_file":1})),
            answer("Observed the scoped search."),
        ], &["--preset",preset,"--config",cfg.to_str().unwrap(),"-p","Find the rules."]);
        success(&out);
        let state = s.state("main");
        let results = tool_results(&state);
        let plain: Value = serde_json::from_str(&results[0]).unwrap();
        let selected: Value = serde_json::from_str(&results[1]).unwrap();
        let plain_hits = plain["matches"].as_array().unwrap();
        assert!(plain_hits.len() > 1 && plain_hits.iter().all(|m| m["path"] == "docs/a.txt"));
        assert_eq!(plain["truncated"], true);
        assert_eq!(selected["matches"], json!([
            {"path":"docs/a.txt","line":1,"text":"Rule: noisy"},
            {"path":"docs/b.txt","line":2,"text":"Rule: later"}
        ]));
        assert_eq!(selected["truncated"], true);
        assert_eq!(selected["listing_truncated"], false);
        assert!(results[1].len() <= 1024);
    }
}

#[test]
#[cfg(feature = "full")]
fn full_search_many_keeps_later_queries_after_a_truncated_search() {
    let s = Sandbox::with_modules();
    s.put("many.txt", "needle\n".repeat(500));
    s.put("later.txt", "Target\n");
    let out = s.run(vec![
        call("searches", "search_many", json!({"queries":[
            {"query":"needle","path":"many.txt"},
            {"query":"","path":"many.txt"},
            {"query":"target","path":"later.txt","case_sensitive":false},
            {"query":"absent","path":"later.txt"}
        ]})),
        call("expanded", "search_many", json!({"queries":[
            {"query":"needle","path":"many.txt","max_matches":20}
        ]})), answer("Inspected independent searches."),
    ], &["--preset","full","-p","Find source symbols."]);
    success(&out);
    let results = tool_results(&s.state("main"));
    let rows: Value = serde_json::from_str(&results[0]).unwrap();
    assert_eq!(rows.as_array().unwrap().len(), 4);
    assert_eq!(rows[0]["truncated"], true);
    assert_eq!(rows[0]["matches"].as_array().unwrap().len(), 12);
    assert!(rows[1]["error"].as_str().is_some_and(|error| error.contains("empty search query")));
    assert_eq!(rows[2]["matches"][0]["path"], "later.txt");
    assert_eq!(rows[2]["matches"][0]["text"], "Target");
    assert!(rows[3]["matches"].as_array().unwrap().is_empty());
    let expanded: Value = serde_json::from_str(&results[1]).unwrap();
    assert_eq!(expanded[0]["matches"].as_array().unwrap().len(), 20);
    assert_eq!(expanded[0]["truncated"], true);
    let standard = s.command().args(["--preset","standard","--list-tools"]).output().unwrap();
    success(&standard);
    assert!(String::from_utf8_lossy(&standard.stdout).contains("\"search_many\""));
}

#[test]
#[cfg(feature = "full")]
fn full_find_paths_locates_tests_without_content_search_and_bounds_results() {
    let s = Sandbox::with_modules();
    s.put("eval/test_native_terminal.py", "actual test\n");
    s.put("tests/other.rs", "terminal mentioned only in contents\n");
    for n in 0..70 { s.put(&format!("eval/test_case_{n:02}.py"), ""); }
    let out = s.run(vec![
        call("find", "find_paths", json!({"query":"TEST_NATIVE_TERMINAL"})),
        call("many", "find_paths", json!({"query":"test_case_","path":"eval"})),
        answer("Found test paths."),
    ], &["--preset","full","-p","Find the terminal test file."]);
    success(&out);
    let results = tool_results(&s.state("main"));
    let found: Value = serde_json::from_str(&results[0]).unwrap();
    assert_eq!(found["paths"], json!(["eval/test_native_terminal.py"]));
    assert_eq!(found["truncated"], false);
    assert_eq!(found["listing_truncated"], false);
    let many: Value = serde_json::from_str(&results[1]).unwrap();
    assert_eq!(many["paths"].as_array().unwrap().len(), 64);
    assert_eq!(many["truncated"], true);
    let standard = s.command().args(["--preset","standard","--list-tools"]).output().unwrap();
    success(&standard);
    assert!(String::from_utf8_lossy(&standard.stdout).contains("\"find_paths\""));
}

#[test]
#[cfg(feature = "full")]
fn full_exec_names_sandbox_denials_only_on_failure() {
    skip_without_task_boundary!();
    for (script, noted) in [("echo 'Operation not permitted' >&2; exit 1", true),
        ("echo 'Operation not permitted'; exit 0", false), ("echo other >&2; exit 1", false)] {
        let s=Sandbox::new();
        let out=s.run(vec![call("x","exec",json!({"command":script})),
            answer("Done."),answer("Done.")], &["--preset","full","--allow-exec","-p","Run."]);
        success(&out);
        let result=&tool_results(&s.state("main"))[0];
        assert_eq!(result.contains("\nsandbox_note="),noted,"{script}: {result}");
        assert!(result.starts_with("exit_code="));
    }
}

#[test]
#[cfg(all(feature = "full", target_os = "macos"))]
fn full_exec_reaches_loopback_only_when_configured() {
    use std::io::{Read, Write};
    let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
    let port = listener.local_addr().unwrap().port();
    std::thread::spawn(move || {
        for mut stream in listener.incoming().flatten() {
            let mut buffer = [0u8; 1024];
            let _ = stream.read(&mut buffer);
            let _ = stream.write_all(b"HTTP/1.1 200 OK\r\nContent-Length: 6\r\nConnection: close\r\n\r\nlocal\n");
        }
    });
    let url = format!("http://127.0.0.1:{port}/");
    for (config, reached) in [(None, false), (Some(r#"{"exec_network":"none"}"#), false),
                              (Some(r#"{"exec_network":"loopback"}"#), true)] {
        let s = Sandbox::new();
        let mut args = vec!["--preset", "full", "--allow-exec", "-p", "Fetch."];
        let path;
        if let Some(config) = config {
            path = s.put("config.json", config).to_string_lossy().into_owned();
            args.extend(["--config", path.as_str()]);
        }
        let out = s.run(vec![call("x", "exec", json!({"command":format!("/usr/bin/curl -s -m 5 {url}")})),
            answer("Done."), answer("Done.")], &args);
        success(&out);
        let result = &tool_results(&s.state("main"))[0];
        assert_eq!(result.starts_with("exit_code=0") && result.contains("local"), reached, "{config:?}: {result}");
    }
}

#[test]
#[cfg(feature = "full")]
fn full_config_bounds_exec_network_and_subagents() {
    let s = Sandbox::new();
    for (config, ok) in [(r#"{"exec_network":"everything"}"#, false), (r#"{"max_subagents":128}"#, true),
                         (r#"{"max_subagents":129}"#, false)] {
        let path = s.put("config.json", config);
        let out = s.command().arg("--config").arg(&path).args(["--preset", "full", "--list-tools"]).output().unwrap();
        assert_eq!(out.status.success(), ok, "{config}: {}", String::from_utf8_lossy(&out.stderr));
    }
}

#[test]
#[cfg(feature = "full")]
fn full_mixed_family_edits_complete_when_each_family_is_checked() {
    skip_without_task_boundary!();
    use std::os::unix::fs::PermissionsExt;
    let done_status = |s: &Sandbox| -> String {
        fs::read_to_string(s.0.join(".hrns/main.jsonl")).unwrap().lines().rev()
            .filter_map(|l| serde_json::from_str::<Value>(l).ok())
            .find(|e| e["type"] == "done").unwrap()["status"].as_str().unwrap().to_owned()
    };
    for (checks, expected) in [(vec![vec!["./cargo","test"], vec!["python3","t.py"]], "completed"),
                               (vec![vec!["./cargo","test"]], "partial"),
                               (vec![vec!["python3","-c","print(1)"], vec!["./cargo","test"]], "partial")] {
        let s = Sandbox::with_modules();
        s.put("cargo", "#!/bin/sh\nexit 0\n");
        fs::set_permissions(s.0.join("cargo"), fs::Permissions::from_mode(0o755)).unwrap();
        let mut script = vec![
            call("w1","write",json!({"path":"a.rs","content":"fn main(){}\n"})),
            call("w2","write",json!({"path":"t.py","content":"print('ok')\n"}))];
        for (i, argv) in checks.iter().enumerate() {
            script.push(call(&format!("x{i}"),"exec",json!({"command":argv.join(" ")})));
        }
        let finish = call("f","plan",json!({"finish":"Done."}));
        script.extend([finish.clone(),finish,answer("Done."),answer("Done.")]);
        let out = s.command().env("PATH","/usr/bin:/bin").arg("--fixture").arg(s.fixture(script))
            .args(["--preset","full","--allow-exec","-p","Edit and check."]).output().unwrap();
        success(&out);
        assert_eq!(done_status(&s), expected, "{checks:?} {:?}", tool_results(&s.state("main")));
    }
}

#[test]
#[cfg(feature = "full")]
fn full_exec_compares_failing_tests_with_pre_edit_baseline() {
    skip_without_task_boundary!();
    use std::os::unix::fs::PermissionsExt;
    // Fake cargo: before the edit two tests fail; after it, `mode` selects output.
    let run = |after: &str| -> String {
        let s = Sandbox::new();
        s.put("cargo", format!("#!/bin/sh\nif [ -f a.rs ]; then echo '{after}'; else echo 'test env::one ... FAILED'; echo 'test env::two ... FAILED'; fi\nexit 101\n"));
        fs::set_permissions(s.0.join("cargo"), fs::Permissions::from_mode(0o755)).unwrap();
        let out = s.command().env("PATH","/usr/bin:/bin").arg("--fixture").arg(s.fixture(vec![
            call("x0","exec",json!({"command":"./cargo test"})),
            call("w","write",json!({"path":"a.rs","content":"fn main(){}\n"})),
            call("x1","exec",json!({"command":"./cargo test"})),
            answer("Done."),answer("Done."),answer("Done.")]))
            .args(["--preset","full","--allow-exec","-p","Check, edit, check."]).output().unwrap();
        success(&out);
        tool_results(&s.state("main"))[2].clone()
    };
    let same = run("test env::one ... FAILED");
    assert!(same.contains("\nbaseline_comparison=no_new_failures failing=1"), "{same}");
    assert!(same.find("baseline_comparison").unwrap() < same.find("\nstdout:\n").unwrap());
    let new = run("test env::one ... FAILED\ntest new::regression ... FAILED");
    assert!(!new.contains("baseline_comparison"), "{new}");
}

#[test]
#[cfg(feature = "full")]
fn full_compaction_without_usable_summary_retries_then_keeps_a_truthful_record() {
    let s = Sandbox::new();
    let config = s.put("config.json", br#"{"context_bytes":8192,"tool_output_bytes":2048}"#);
    let plugin = s.put("compact-fallback.lua", r#"
function hrns.run()
  local state=hrns.new_state('main','System context.')
  table.insert(state.messages,{role='user',content='Keep invoice totals exact.'})
  table.insert(state.messages,{role='assistant',content=string.rep('A',11000)})
  table.insert(state.messages,{role='user',content='Use the amended tax rate.'})
  table.insert(state.messages,{role='assistant',content=string.rep('B',11000)})
  table.insert(state.messages,{role='user',content='Proceed with the checks.'})
  table.insert(state.messages,{role='assistant',content=string.rep('C',11000)})
  table.insert(state.messages,{role='user',content='Continue editing source.lua.'})
  table.insert(state.messages,{role='assistant',content=string.rep('雪',4000)..'x'})
  hrns.compact(state)
  local summary=state.messages[2].content
  assert(utf8.len(summary),'fallback record is not valid UTF-8')
  assert(summary:find('No model summary was produced',1,true),'fallback record missing')
  assert(summary:find('Keep invoice totals exact.',1,true),'original constraint lost')
  assert(summary:find('Use the amended tax rate.',1,true),'later correction lost')
  assert(state.messages[#state.messages].content=='Continue editing source.lua.')
  return 'Continued after unusable summaries.'
end
"#);
    let cut = json!({"choices":[{"message":{"role":"assistant","content":"partial"},"finish_reason":"length"}]});
    let out = s.run(vec![cut.clone(), cut, answer("unused")],
        &["--preset","full","--config",config.to_str().unwrap(),"--plugin",plugin.to_str().unwrap(),"-p","compact"]);
    success(&out);
    assert!(String::from_utf8_lossy(&out.stdout).contains("Continued after unusable summaries."));
    assert!(fs::read_to_string(s.0.join(".hrns/main.jsonl")).unwrap().contains("compaction_fallback"));
}

#[test]
fn continue_preserves_user_constraints_in_the_request_with_limited_summary_attempts() {
    for (max_requests, attempts) in [(1, 0), (2, 1), (6, 2)] {
        let sandbox = Sandbox::new();
        let initial = "請求書の合計は正確に保存してください。";
        let amendment = "税率は訂正版を使用してください。";
        let latest = "この作業を続けてください。";
        let system = "System context.";
        let long_answer = answer(&"雪".repeat(6000));
        let history = json!({
            "id": "main", "version": 1, "system": system, "completed": false,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": initial}, long_answer,
                {"role": "user", "content": amendment}, long_answer,
                {"role": "user", "content": latest}, long_answer
            ]
        });
        sandbox.put(".hrns/main.json", serde_json::to_vec(&history).unwrap());
        let config = sandbox.put("config.json", serde_json::to_vec(&json!({
            "context_bytes": 8192, "tool_output_bytes": 2048, "max_requests": max_requests
        })).unwrap());
        let plugin = sandbox.put("capture.lua", r#"
            hrns.on("request_ready", function(request)
                if request.tools then print("CONVERSATION " .. hrns.encode(request.messages)) end
            end)
        "#);
        let cut = json!({"choices":[{"message":{"role":"assistant","content":"partial"},"finish_reason":"length"}]});
        let mut responses = vec![cut; attempts];
        responses.push(answer("Continued."));
        let out = sandbox.run(responses, &[
            "--profile", "core", "--config", config.to_str().unwrap(),
            "--plugin", plugin.to_str().unwrap(), "--json", "--continue",
        ]);
        success(&out);
        let stdout = String::from_utf8(out.stdout).unwrap();
        let mut requests = stdout.lines().filter_map(|line| line.strip_prefix("CONVERSATION "));
        let messages: Vec<Value> = serde_json::from_str(requests.next().unwrap()).unwrap();
        assert!(requests.next().is_none());
        let fallback = messages.iter().filter_map(|m| m["content"].as_str())
            .find(|text| text.contains("No model summary was produced")).unwrap();
        assert!(fallback.contains(initial) && fallback.contains(amendment));
        assert!(messages.iter().any(|m| m["content"].as_str().is_some_and(|text| text.contains(latest))));
        let journal = fs::read_to_string(sandbox.0.join(".hrns/main.jsonl")).unwrap();
        let rows: Vec<Value> = journal.lines().map(|line| serde_json::from_str(line).unwrap()).collect();
        assert_eq!(rows.iter().filter(|row| row["type"] == "compaction_inference").count(), attempts);
        assert_eq!(rows.iter().filter(|row| row["type"] == "compaction_fallback").count(), 1);
    }
}

#[test]
#[cfg(feature = "full")]
fn full_token_threshold_reached_mid_turn_ends_with_a_durable_partial_record() {
    let s = Sandbox::new();
    s.put("note.txt", "observed fact\n");
    let goal = s.put("goal.lua", include_str!("../examples/goal.lua"));
    let config = s.put("spent.json", br#"{"max_requests":6,"max_total_tokens":5000,"context_bytes":16384}"#);
    let first = json!({"choices":[{"message":call("read", "read", json!({"path":"note.txt"})),
        "finish_reason":"tool_calls"}],"usage":{"total_tokens":6000}});
    let out = s.run(vec![first],
        &["--preset", "full", "--config", config.to_str().unwrap(), "--plugin", goal.to_str().unwrap(), "--json", "-p", "Inspect the note."]);
    assert!(!out.status.success(), "budget-partial must not exit successfully");
    let stdout = String::from_utf8_lossy(&out.stdout);
    let envelope: Value = stdout.lines().filter_map(|line| serde_json::from_str::<Value>(line).ok())
        .find(|event| event["type"] == "agent_outcome").expect("structured partial outcome");
    assert_eq!(envelope["status"], "partial");
    assert_eq!(envelope["reason"], "local_token_threshold");
    assert!(String::from_utf8_lossy(&out.stdout).contains("Model token budget exhausted"));
    let events = fs::read_to_string(s.0.join(".hrns/main.jsonl")).unwrap();
    let done: Vec<Value> = events.lines().filter_map(|l| serde_json::from_str::<Value>(l).ok())
        .filter(|e| e["type"] == "done").collect();
    assert_eq!(done.last().unwrap()["status"], "partial");
    assert_eq!(done.last().unwrap()["reason_code"], "local_token_threshold");
    assert_eq!(s.state("main")["completed"], false);
    assert_eq!(s.state("main")["last_outcome"]["status"], "partial");
    assert_eq!(s.state("main")["last_outcome"]["source"], "budget");
    assert_eq!(s.state("main")["goal_v1"]["status"], "blocked");
    assert_eq!(s.state("main")["goal_v1"]["revision"], 1);
}

#[cfg(feature = "full")]
#[test]
fn full_lists_builtin_and_plugin_commands() {
    let s = Sandbox::new();
    let plugin = s.put("command.lua", r#"hrns.command{name="ship",description="d",prompt="Ship it."}"#);
    let out = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .args(["--preset", "full", "--extensions", "+project", "--list-commands", "--plugin", plugin.to_str().unwrap(), "--root"])
        .arg(&s.0).output().unwrap();
    success(&out);
    let list: Value = serde_json::from_slice(&out.stdout).unwrap();
    let names: Vec<&str> = list.as_array().unwrap().iter().map(|item| item["name"].as_str().unwrap()).collect();
    assert_eq!(names, ["init", "review", "ship"]);
}

#[test]
fn request_telemetry_reaches_the_journal_and_missing_counts_stay_null() {
    let s = Sandbox::new();
    let out = s.run(vec![
        json!({"choices":[{"message":call("read","read",json!({"path":"a.txt"})),"finish_reason":"tool_calls"}],
            "usage":{"prompt_tokens":100,"completion_tokens":5,"total_tokens":105,"prompt_tokens_details":{"cached_tokens":60}}}),
        json!({"choices":[{"message":{"role":"assistant","content":"Done."},"finish_reason":"stop"}],
            "usage":{"prompt_tokens":120,"completion_tokens":5,"total_tokens":125}}),
    ], &["-p","Read"]);
    success(&out);
    let journal = std::fs::read_to_string(s.0.join(".hrns/main.jsonl")).unwrap();
    let events: Vec<Value> = journal.lines().filter_map(|line| serde_json::from_str(line).ok())
        .filter(|event: &Value| event["type"] == "assistant").collect();
    assert_eq!(events[0]["telemetry"]["cached_tokens"], 60);
    assert_eq!(events[0]["telemetry"]["uncached_tokens"], 40);
    assert!(events[1]["telemetry"]["cached_tokens"].is_null());
    assert!(events[1]["telemetry"]["cache_write_tokens"].is_null());
    assert_eq!(events[1]["telemetry_total"]["input_tokens"], 220);
    assert_eq!(events[1]["telemetry_total"]["cached_tokens"], 60);
    assert_eq!(events[1]["telemetry_total"]["cached_tokens_reported"], 1);
}

#[test]
fn recoverable_compaction_retains_exact_messages_across_two_compactions_and_restart() {
    let presets = ["standard", #[cfg(feature = "full")] "full"];
    for preset in presets {
        let s = Sandbox::with_modules();
        let config = s.put("recoverable.json", br#"{"recoverable_compaction":true,"context_bytes":8192,"tool_output_bytes":512}"#);
        let plugin = s.put("retain.lua", r#"
function hrns.run()
  assert(hrns.tools.history_read and hrns.tools.history_map)
  local state=hrns.new_state('main','System context.')
  table.insert(state.messages,{role='user',content='Keep the exact original 雪 " quote.'})
  table.insert(state.messages,{role='assistant',tool_calls={{id='a',type='function',
    ['function']={name='read',arguments='{"path":"source.rs"}'}}}})
  local raw=string.rep('雪\n"\\',1000)..'ORIGINAL-TAIL'
  table.insert(state.messages,{role='tool',tool_call_id='a',content=raw})
  local originals=hrns.array({state.messages[2],state.messages[3],state.messages[4]})
  local expected=hrns.encode(originals)
  hrns.compact(state,nil,{explicit=true})
  local first=assert(state.messages[2].content:match('history_read id=(%x+)'))
  local node_first=state.history_roots[1]
  table.insert(state.messages,{role='user',content='Now perform a second task.'})
  table.insert(state.messages,{role='assistant',content=string.rep('later ',1000)})
  hrns.compact(state,nil,{explicit=true})
  local second=assert(state.messages[2].content:match('history_read id=(%x+)'))
  assert(first~=second)
  host.save('recall-probe',{first=first,second=second,expected=expected,
    node_first=node_first,node_second=state.history_roots[1]})
  return 'Two recoverable compactions saved.'
end
"#);
        success(&s.run(vec![answer("First summary."), answer("Second summary.")],
            &["--preset", preset, "--config", config.to_str().unwrap(), "--plugin", plugin.to_str().unwrap(), "--read-only", "-p", "retain"]));
        protocol_valid(&s.state("main"));
        let reader = s.put("recall.lua", r#"
function hrns.run()
  local probe=host.load('recall-probe')
  local function read(id)
    local chunks,offset={},0
    repeat
      local page=hrns.tools.history_read.run({id=id,offset=offset})
      assert(#hrns.encode(page)<=hrns.config.tool_output_bytes,'page clipped by tool output bound')
      assert(page.sha256_verified)
      table.insert(chunks,page.content)
      assert(page.eof or page.next_byte_offset>offset)
      offset=page.next_byte_offset
    until page.eof
    return table.concat(chunks)
  end
  local offset,seen,generation=0,false,nil
  assert(not pcall(host.history_map,nil,1),'continuation lacked generation')
  repeat
    local page=hrns.tools.history_map.run({offset=offset,generation=generation})
    generation=page.generation
    assert(#hrns.encode(page)<=hrns.config.tool_output_bytes)
    assert(page.total_nodes==2 and page.historical_data)
    for _,row in ipairs(page.nodes) do
      if row.id==probe.node_first then
        assert(row.source==probe.first and row.parent_id==probe.node_second)
        seen=true
      end
    end
    offset=page.next_offset
  until page.eof
  assert(seen,'older summary missing from hierarchy')
  assert(not pcall(host.history_map,nil,0,string.rep('0',64)),'stale map was accepted')
  local leaf=hrns.tools.history_map.run({node=probe.node_first})
  assert(leaf.total_nodes==1)
  local second=read(probe.second)
  assert(second:find(probe.first,1,true),'older reference lost')
  local first=read(probe.first)
  assert(first==probe.expected,'recorded bytes differ after resume')
  local original=hrns.decode(first)
  assert(original[3].content:sub(-13)=='ORIGINAL-TAIL')
  return 'Original messages recovered after restart.'
end
"#);
        success(&s.run(vec![], &["--preset", preset, "--config", config.to_str().unwrap(), "--plugin", reader.to_str().unwrap(), "-p", "read"]));
        let other = s.put("other.lua", r#"
function hrns.run()
  local probe=host.load('recall-probe')
  assert(not pcall(host.history_read,probe.first,0),'other session read original')
  assert(not pcall(host.history_map,probe.node_first,0),'other session read summary')
  return 'Other session denied.'
end
"#);
        success(&s.run(vec![], &["--preset", preset, "--config", config.to_str().unwrap(), "--session", "other", "--plugin", other.to_str().unwrap(), "-p", "read"]));
    }
}

#[test]
fn recoverable_compaction_storage_failure_keeps_messages_without_spending_summary_call() {
    let s = Sandbox::new();
    let config = s.put("recoverable.json", br#"{"recoverable_compaction":true,"context_bytes":8192,"tool_output_bytes":512}"#);
    for i in 0..128 { s.put(&format!(".hrns/recall-filler-{i}.txt"), b""); }
    let plugin = s.put("retain-failure.lua", r#"
function hrns.run()
  local state=hrns.new_state('main','System context.')
  table.insert(state.messages,{role='user',content='Original request.'})
  table.insert(state.messages,{role='assistant',content=string.rep('x',6000)})
  local before=hrns.encode(state.messages)
  local calls=0
  hrns.model=function() calls=calls+1; error('unexpected summary call') end
  local ok,err=pcall(hrns.compact,state,nil,{explicit=true})
  assert(not ok and tostring(err):find('quota',1,true))
  assert(hrns.encode(state.messages)==before and calls==0)
  return 'Source retention failure preserved original context.'
end
"#);
    success(&s.run(vec![], &["--config", config.to_str().unwrap(), "--plugin", plugin.to_str().unwrap(), "-p", "retain"]));
}

#[test]
fn recoverable_compaction_node_publication_failure_keeps_original_messages_and_roots() {
    let s=Sandbox::new();
    let config=s.put("recoverable.json",br#"{"recoverable_compaction":true,"context_bytes":8192,"tool_output_bytes":512}"#);
    for i in 0..128 {s.put(&format!(".hrns/recall-filler-{i}.node.json"),b"");}
    let plugin=s.put("node-failure.lua",r#"
function hrns.run()
  local state=hrns.new_state('main','System context.')
  table.insert(state.messages,{role='user',content='Keep the failure and original evidence.'})
  table.insert(state.messages,{role='assistant',content=string.rep('x',6000)})
  hrns.save(state)
  local before=hrns.encode(state.messages)
  local ok,err=pcall(hrns.compact,state,nil,{explicit=true})
  assert(not ok and tostring(err):find('node workspace quota',1,true))
  assert(hrns.encode(state.messages)==before and state.history_roots==nil)
  local saved=host.load('main')
  assert(hrns.encode(saved.messages)==before and saved.history_roots==nil)
  return 'Node publication failure preserved the original session.'
end
"#);
    success(&s.run(vec![answer("Earlier work summary.")],&["--config",config.to_str().unwrap(),"--plugin",plugin.to_str().unwrap(),"-p","compact"]));
}

#[test]
fn memory_decay_changes_only_request_resolution_and_preserves_recoverable_state() {
    let presets=["standard",#[cfg(feature="full")] "full"];
    for preset in presets {
        let s=Sandbox::with_modules();
        let config=s.put("decay.json",br#"{"recoverable_compaction":true,"memory_decay":true,"context_bytes":32768,"tool_output_bytes":1024}"#);
        let plugin=s.put("decay.lua",r#"
function hrns.run()
  local state=hrns.new_state('main','SYSTEM-CONSTRAINT-KEEP')
  table.insert(state.messages,{role='user',content='USER-CONSTRAINT-KEEP'})
  table.insert(state.messages,{role='assistant',content=string.rep('prior observation ',500)})
  hrns.compact(state,nil,{explicit=true})
  local original=state.messages[2].content
  local root=state.history_roots[1]
  local meta=state.history_views[root]
  local prefix=original:sub(1,meta.prefix_bytes)
  local suffix=original:sub(meta.prefix_bytes+meta.body_bytes+1)
  local complete=host.complete
  local expected_stage,prior=0,#original
  local seen={}
  host.complete=function(request)
    local projected
    local latest=false
    for _,m in ipairs(request.messages) do
      if m.role=='user' and m.content:sub(1,#prefix)==prefix then projected=m.content end
      if m.role=='user' and m.content=='USER-CONSTRAINT-KEEP' then latest=true end
    end
    assert(projected and latest and request.messages[1].content=='SYSTEM-CONSTRAINT-KEEP')
    assert(projected:sub(-#suffix)==suffix,'protected suffix changed')
    assert(state.messages[2].content==original,'projection mutated stored summary')
    assert(state.history_roots[1]==root)
    assert(state.history_projection.stage==expected_stage)
    if expected_stage>0 then assert(#projected<prior,'resolution did not decrease') end
    seen[#seen+1]=#projected;prior=#projected
    return complete(request)
  end
  for stage,age in ipairs({0,8,32,128}) do
    expected_stage=stage-1
    state.tool_sequence=age;state.completed=false
    hrns.agent(state,nil,1)
    assert(state.messages[2].content==original)
  end
  local saved=host.load('main')
  assert(saved.messages[2].content==original and saved.history_roots[1]==root)
  local map=host.history_map(nil,0)
  assert(map.total_nodes==1,'immutable graph was broken by decay')
  local function untouched()
    local req={messages=state.messages,tools=hrns.schemas()}
    hrns.project_memory(req,state)
    assert(req.messages==state.messages and req.messages[2].content==original)
  end
  for _,flag in ipairs({'source_edit_needs_check','source_edit_failed_call',
      'source_check_binding_failed','source_edit_unverifiable','source_edit_receipts_incomplete',
      'source_edit_hash_mismatch','unknown_outcome'}) do
    state[flag]=true;untouched();assert(state.history_projection.held);state[flag]=nil
  end
  hrns.memory_decay_exempt=function(_,id) return id==root end
  untouched();assert(state.history_projection.exempt);hrns.memory_decay_exempt=nil
  local sha=meta.sha256;meta.sha256=string.rep('0',64);untouched();meta.sha256=sha
  local offset=meta.prefix_bytes;meta.prefix_bytes=1000000;untouched();meta.prefix_bytes=offset
  local map=host.history_map
  host.history_map=function() error('synthetic backing unavailable') end
  untouched();assert(state.history_projection.backing_unavailable)
  host.history_map=map
  host.task_mode=true;untouched();host.task_mode=false
  local chunks,offset={},0
  repeat
    local page=hrns.tools.history_read.run({id=root,kind='summary',offset=offset})
    assert(#hrns.encode(page)<=hrns.config.tool_output_bytes and page.sha256_verified and page.historical_data)
    table.insert(chunks,page.content);offset=page.next_byte_offset
  until page.eof
  assert(table.concat(chunks)==original,'full saved summary could not be recovered')
  host.save('decay-proof',{request_bytes=hrns.array(seen),original_bytes=#original})
  return 'Request-only decay verified.'
end
"#);
        let mut messages=vec![answer(&format!("HEAD-PRESERVED {} TAIL-PRESERVED","雪 summary detail ".repeat(350)))];
        messages.extend((0..4).map(|_|answer("Observed. No edits.")));
        success(&s.run(messages,&["--preset",preset,"--config",config.to_str().unwrap(),"--plugin",plugin.to_str().unwrap(),"-p","decay"]));
        let proof=s.state("decay-proof");let sizes=proof["request_bytes"].as_array().unwrap();
        assert_eq!(sizes.len(),4);
        assert!(sizes.windows(2).all(|v|v[0].as_u64().unwrap()>v[1].as_u64().unwrap()));
    }
}

#[test]
fn memory_decay_requires_parent_selected_source_retention() {
    let s=Sandbox::new();let config=s.put("invalid-decay.json",br#"{"memory_decay":true,"recoverable_compaction":false,"automatic_native_compaction":false}"#);
    let out=s.run(vec![],&["--config",config.to_str().unwrap(),"-p","inspect"]);
    assert!(!out.status.success());
    assert!(String::from_utf8_lossy(&out.stderr).contains("memory_decay requires recoverable_compaction"));
}


#[test]
fn routed_failed_write_suppresses_dependent_exec_and_retains_original_protocol_intent() {
    let s=Sandbox::with_modules();s.put("file.rs","original");
    let plugin=s.put("route.lua","hrns.register_tool_router{targets={'write','exec'}}");
    let batch=json!({"role":"assistant","content":null,"tool_calls":[
        {"id":"routed-write","type":"function","function":{"name":"tool_call","arguments":json!({"name":"write","arguments":{"path":"file.rs","content":"changed","expected_sha256":"0".repeat(64)}}).to_string()}},
        {"id":"routed-exec","type":"function","function":{"name":"tool_call","arguments":json!({"name":"exec","arguments":{"command":"touch should-not-run"}}).to_string()}}
    ]});
    success(&s.run(vec![batch,answer("Failed edit observed; work incomplete.")],&["--allow-exec","--plugin",plugin.to_str().unwrap(),"-p","verify"]));
    assert!(!s.0.join("should-not-run").exists());assert_eq!(fs::read_to_string(s.0.join("file.rs")).unwrap(),"original");
    let state=s.state("main");assert_eq!(state["last_outcome"]["status"],"partial");
    let assistant=state["messages"].as_array().unwrap().iter().find(|m|m["tool_calls"].is_array()).unwrap();
    assert_eq!(assistant["tool_calls"][0]["function"]["name"],"tool_call");
    assert_eq!(assistant["tool_calls"][1]["function"]["name"],"tool_call");
    let rows:Vec<Value>=fs::read_to_string(s.0.join(".hrns/main.jsonl")).unwrap().lines().map(|line|serde_json::from_str(line).unwrap()).collect();
    let ends:Vec<_>=rows.iter().filter(|e|e["type"]=="tool_end").collect();
    assert_eq!(ends.len(),2);assert_eq!(ends[0]["name"],"write");assert_eq!(ends[1]["name"],"exec");
    assert!(ends.iter().all(|e|e["invoked_as"]=="tool_call" && e["is_error"]==true));
    assert!(ends[1]["result"].as_str().unwrap().contains("preceding source edit failed"));
}


#[cfg(feature="full")]
#[test]
fn parent_memory_slot_recipe_never_expands_grants_and_blocks_unfunded_children() {
    let recipe=PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("recipes/fan_memory_slots.lua");
    for (ceiling,budget,expected) in [(8,192,2),(1,192,1),(0,192,0),(8,63,0)] {
        let s=Sandbox::with_modules();
        let config=s.put("config.json",json!({"max_subagents":ceiling}).to_string());
        let bootstrap=s.put("bootstrap.lua",format!("-- hrns-plugin: adds\nhrns.fan_memory_slots={{budget_mib={budget},parent_mib=64,child_mib=64}}"));
        let probe=s.put("probe.lua",format!(r#"
-- hrns-plugin: policy
local h=hrns
assert(h.config.max_subagents=={expected})
assert(h.fan_memory_admission.slots=={expected} and h.fan_memory_admission.hard_memory_limit==false)
h.fan_memory_slots.budget_mib=1048576
local called=0
host.run_fan=function(request) called=called+1; assert(request.agent_parallel=={expected}); return {{ok=true}} end
h.on('before_request',function(_,state)
 local ok=pcall(h.tools.fan.run,{{worker='return {{run=function() return {{}} end}}',allow_agents=true}},{{depth=0,state=state}})
 assert(ok==({expected}>0))
 assert(called==({expected}>0 and 1 or 0))
 if h.tools.subagents then
  local bad={{tasks={{}}}} for i=1,{expected}+1 do bad.tasks[i]={{dir='unused',objective='must not start'}} end
  assert(not pcall(h.tools.subagents.run,bad,{{depth=0,state=state}}))
 end
end)
"#));
        let out=s.run(vec![answer("Done.")],&["--preset","full","--allow-exec","--config",config.to_str().unwrap(),"--plugin",bootstrap.to_str().unwrap(),"--plugin",recipe.to_str().unwrap(),"--plugin",probe.to_str().unwrap(),"-p","Local policy probe"]);
        success(&out);
    }
}

#[test]
fn only_the_selected_verification_module_is_loaded_in_core() {
    let sandbox = Sandbox::new();
    let modules = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("lua");
    for name in ["core", "model", "tools", "compaction"] {
        let file = format!("{name}.lua");
        sandbox.put(&format!("lua/{file}"), fs::read(modules.join(file)).unwrap());
    }
    sandbox.put("lua/verify.lua", "error('selected dependency verification')");
    let run = |extensions: &str| {
        sandbox.command().args(["--profile", "core", "--list-tools", "--extensions", extensions])
            .arg("--lua-dir").arg(sandbox.0.join("lua")).output().unwrap()
    };
    success(&run("compaction"));
    let file = "budget_guidance.lua";
    sandbox.put(&format!("lua/{file}"), fs::read(modules.join(file)).unwrap());
    let verified = run("compaction,verify");
    assert!(!verified.status.success());
    assert!(String::from_utf8_lossy(&verified.stderr).contains("selected dependency verification"));
}

#[cfg(feature = "native-oauth")]
#[test]
fn login_help_explains_each_route_before_opening_the_auth_store() {
    let home = Sandbox::new();
    for (subcommand, flag, expected) in [
        ("login", "--help", "ChatGPT"),
        ("login-anthropic", "-h", "Anthropic API"),
    ] {
        let out = Command::new(env!("CARGO_BIN_EXE_hrns"))
            .args(["control", subcommand, flag])
            .env("HOME", &home.0)
            .stdin(Stdio::null())
            .output().unwrap();
        assert!(out.status.success(), "{}", String::from_utf8_lossy(&out.stderr));
        let help = String::from_utf8(out.stdout).unwrap();
        assert!(help.contains(expected) && help.contains("--auth-dir PATH"));
        assert!(!home.0.join(".local/share/hrns-control/auth").exists());
    }
}

#[test]
fn core_checks_existing_worktree_and_index_edits_before_accepting_completion() {
    for (action, accepted) in [
        ("git show HEAD:./file > file", false),
        ("git restore --staged staged", false),
        ("rm note", false),
        ("git restore deleted", false),
        ("printf 'implementation\n' > implementation", true),
        ("git add file note", true),
        ("sed 's/^last$/changed last/' file > updated && mv updated file", true),
    ] {
        let s = Sandbox::new();
        let repo = s.0.join("project");
        let work = repo.join("nested");
        fs::create_dir_all(&work).unwrap();
        let git = |args: &[&str]| {
            let status = Command::new("git").args(["-c", "user.email=t@example.invalid",
                "-c", "user.name=test", "-c", "commit.gpgsign=false"])
                .args(args).current_dir(&work).output().unwrap();
            assert!(status.status.success(), "{}", String::from_utf8_lossy(&status.stderr));
        };
        fs::write(work.join("file"), "first\nmiddle\nlast\n").unwrap();
        fs::write(work.join("staged"), "base").unwrap();
        fs::write(work.join("deleted"), "base").unwrap();
        assert!(Command::new("git").args(["init","-q"]).arg(&repo).status().unwrap().success());
        git(&["add","."]); git(&["commit","-qm","base"]);
        fs::write(work.join("file"), "user edit\nmiddle\nlast\n").unwrap();
        fs::write(work.join("staged"), "staged by user").unwrap();
        git(&["add","staged"]);
        fs::write(work.join("note"), "private local note").unwrap();
        fs::remove_file(work.join("deleted")).unwrap();
        let fixture=s.fixture(vec![call("edit","exec",json!({"command":action})),answer("Done")]);
        let output=Command::new(env!("CARGO_BIN_EXE_hrns")).arg("--root").arg(&work)
            .args(["--profile","core","--access","full","--json","--fixture"]).arg(fixture)
            .args(["-p","Implement the requested change"]).output().unwrap();
        let events:Vec<Value>=String::from_utf8(output.stdout).unwrap().lines()
            .map(|line|serde_json::from_str(line).unwrap()).collect();
        assert!(events.iter().any(|e|e["event"]["type"]=="tool_end" && e["event"]["is_error"]==false),"{action}: {events:?}");
        assert_eq!(output.status.success(),accepted,"{action}: {}",String::from_utf8_lossy(&output.stderr));
        assert_eq!(events.last().unwrap()["status"],if accepted {"completed"} else {"partial"});
        assert_eq!(events.iter().any(|e|e["event"]["reason_code"]=="worktree_unverified"),!accepted);
    }
}

#[test]
fn an_untracked_nested_repository_does_not_stop_the_worktree_check() {
    // `git status` lists a nested repository (such as a linked worktree under the
    // project) as one untracked directory; it is not a file to fingerprint.
    let s = Sandbox::new();
    let repo = s.0.join("project");
    fs::create_dir_all(repo.join(".worktrees/other")).unwrap();
    let git = |dir: &std::path::Path, args: &[&str]| {
        let status = Command::new("git").args(["-c", "user.email=t@example.invalid",
            "-c", "user.name=test", "-c", "commit.gpgsign=false"])
            .args(args).current_dir(dir).output().unwrap();
        assert!(status.status.success(), "{}", String::from_utf8_lossy(&status.stderr));
    };
    fs::write(repo.join("file"), "base\n").unwrap();
    git(&repo, &["init", "-q"]); git(&repo, &["add", "file"]); git(&repo, &["commit", "-qm", "base"]);
    let inner = repo.join(".worktrees/other");
    git(&inner, &["init", "-q"]);
    fs::write(inner.join("x"), "inner\n").unwrap();
    git(&inner, &["add", "x"]); git(&inner, &["commit", "-qm", "inner"]);
    fs::write(repo.join("note"), "user note\n").unwrap();
    let fixture = s.fixture(vec![answer("Done")]);
    let output = Command::new(env!("CARGO_BIN_EXE_hrns")).arg("--root").arg(&repo)
        .args(["--profile", "core", "--access", "full", "--json", "--fixture"]).arg(fixture)
        .args(["-p", "Answer"]).output().unwrap();
    assert!(output.status.success(), "{}", String::from_utf8_lossy(&output.stderr));
    let events: Vec<Value> = String::from_utf8(output.stdout).unwrap().lines()
        .map(|line| serde_json::from_str(line).unwrap()).collect();
    assert_eq!(events.last().unwrap()["status"], "completed");
}
