//! Parent contract regressions run offline, without provider credentials or model calls.
#[macro_use]
#[path = "support/task_boundary.rs"]
mod task_boundary;
use serde_json::{Value, json};
use std::{
    fs,
    path::PathBuf,
    process::{Command, Output},
    sync::atomic::{AtomicU64, Ordering},
};

struct Tree(PathBuf);
impl Tree {
    fn new() -> Self {
        static ID: AtomicU64 = AtomicU64::new(0);
        let path = std::env::temp_dir().join(format!(
            "hrns-child-{}-{}",
            std::process::id(),
            ID.fetch_add(1, Ordering::Relaxed)
        ));
        fs::create_dir(&path).unwrap();
        fs::create_dir(path.join("workspace")).unwrap();
        Self(path)
    }

    /// The Linux task boundary refuses to create state for an ephemeral child,
    /// so native exec there needs an existing private workspace directory.
    #[cfg(target_os = "linux")]
    fn prepare_native_exec(&self) {
        use std::os::unix::fs::PermissionsExt;
        let state = self.0.join("workspace/.hrns");
        fs::create_dir(&state).unwrap();
        fs::set_permissions(&state, fs::Permissions::from_mode(0o700)).unwrap();
    }
    #[cfg(not(target_os = "linux"))]
    fn prepare_native_exec(&self) {}

    fn run(&self, task: Value, messages: Vec<Value>, extra: &[&str]) -> (Output, Value) {
        fs::write(self.0.join("task.json"), task.to_string()).unwrap();
        fs::write(self.0.join("fixture.json"), json!(messages).to_string()).unwrap();
        let output = Command::new(env!("CARGO_BIN_EXE_hrns"))
            .arg("--root")
            .arg(self.0.join("workspace"))
            .args(["--access", "hermetic"])
            .arg("--task")
            .arg(self.0.join("task.json"))
            .arg("--fixture")
            .arg(self.0.join("fixture.json"))
            .args(extra)
            .arg("-p")
            .env_remove("HRNS_API_KEY")
            .env_remove("HRNS_API_KEY_FILE")
            .env_remove("HRNS_MODEL")
            .env_remove("HRNS_BASE_URL")
            .output()
            .unwrap();
        let result = serde_json::from_slice(&output.stdout).unwrap_or_else(|_| {
            panic!(
                "stdout={} stderr={}",
                String::from_utf8_lossy(&output.stdout),
                String::from_utf8_lossy(&output.stderr)
            )
        });
        (output, result)
    }
}
impl Drop for Tree {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn task() -> Value {
    json!({"version":1,"id":"repair","invocation_id":"first","objective":"Repair the implementation and report observations.",
        "capabilities":{"write":true,"exec":false}})
}

#[test]
fn inherited_workspace_lock_preserves_parent_exclusion_across_real_child_exit() {
    use std::os::{fd::AsRawFd, unix::process::CommandExt};
    let tree = Tree::new();
    let root = tree.0.join("workspace");
    let parent = fs::File::open(&root).unwrap();
    parent.try_lock().unwrap();
    fs::write(tree.0.join("task.json"), task().to_string()).unwrap();
    fs::write(
        tree.0.join("fixture.json"),
        json!([finish("partial", json!([]))]).to_string(),
    )
    .unwrap();
    let run = |inherited: Option<&fs::File>| {
        let mut command = Command::new(env!("CARGO_BIN_EXE_hrns"));
        command
            .arg("--root")
            .arg(&root)
            .arg("--task")
            .arg(tree.0.join("task.json"))
            .arg("--fixture")
            .arg(tree.0.join("fixture.json"))
            .arg("-p")
            .env_remove("HRNS_MODEL")
            .env_remove("HRNS_BASE_URL");
        if let Some(file) = inherited {
            let fd = file.as_raw_fd();
            command.args(["--workspace-lock-fd", &fd.to_string()]);
            unsafe {
                command.pre_exec(move || {
                    if libc::fcntl(fd, libc::F_SETFD, 0) < 0 {
                        return Err(std::io::Error::last_os_error());
                    }
                    Ok(())
                });
            }
        }
        command.output().unwrap()
    };
    assert!(!run(None).status.success());
    let independent = fs::File::open(&root).unwrap();
    assert!(!run(Some(&independent)).status.success());
    let wrong_root = fs::File::open(&tree.0).unwrap();
    assert!(!run(Some(&wrong_root)).status.success());
    let regular = fs::File::open(tree.0.join("task.json")).unwrap();
    assert!(!run(Some(&regular)).status.success());
    let output = run(Some(&parent));
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    let result: Value = serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(result["status"], "partial");
    assert!(
        independent.try_lock().is_err(),
        "child exit released the parent's lock"
    );
    assert!(!root.join(".hrns").exists());
    drop(parent);
    // Other parallel tests can fork while this descriptor is still open: their
    // transient inherited copy disappears at exec (CLOEXEC), not at our drop.
    let deadline = std::time::Instant::now() + std::time::Duration::from_secs(1);
    loop {
        match independent.try_lock() {
            Ok(()) => break,
            Err(std::fs::TryLockError::WouldBlock) if std::time::Instant::now() < deadline => {
                std::thread::sleep(std::time::Duration::from_millis(5));
            }
            Err(error) => panic!("workspace exclusion was not released: {error}"),
        }
    }
}

fn inherited_task_pipe(command: &mut Command) -> (fs::File, fs::File) {
    use std::os::{
        fd::{AsRawFd, FromRawFd},
        unix::process::CommandExt,
    };
    let mut descriptors = [-1; 2];
    assert_eq!(unsafe { libc::pipe(descriptors.as_mut_ptr()) }, 0);
    let (read, write) = unsafe {
        (
            fs::File::from_raw_fd(descriptors[0]),
            fs::File::from_raw_fd(descriptors[1]),
        )
    };
    for descriptor in descriptors {
        assert_eq!(
            unsafe { libc::fcntl(descriptor, libc::F_SETFD, libc::FD_CLOEXEC) },
            0
        );
    }
    let fd = read.as_raw_fd();
    command.args(["--task-fd", &fd.to_string()]);
    unsafe {
        command.pre_exec(move || {
            if libc::fcntl(fd, libc::F_SETFD, 0) < 0 {
                return Err(std::io::Error::last_os_error());
            }
            Ok(())
        });
    }
    (read, write)
}

#[test]
fn inherited_task_pipe_keeps_memory_out_of_files_and_preserves_authority() {
    use std::io::Write;
    use std::process::Stdio;
    let tree = Tree::new();
    let fixture = tree.0.join("pipe-fixture.json");
    fs::write(
        &fixture,
        json!([
            call(
                "denied",
                "write",
                json!({"path":"unauthorized","content":"no"})
            ),
            finish("partial", json!([]))
        ])
        .to_string(),
    )
    .unwrap();
    let mut command = Command::new(env!("CARGO_BIN_EXE_hrns"));
    command
        .arg("--root")
        .arg(tree.0.join("workspace"))
        .arg("--fixture")
        .arg(&fixture)
        .arg("-p")
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .env_remove("HRNS_API_KEY")
        .env_remove("HRNS_API_KEY_FILE")
        .env_remove("HRNS_MODEL")
        .env_remove("HRNS_BASE_URL");
    let (read, mut write) = inherited_task_pipe(&mut command);
    let child = command.spawn().unwrap();
    drop(read);
    let envelope = json!({"version":1,"id":"pipe","invocation_id":"one",
        "objective":"Inspect with no write authority.","memory":["PRIVATE_PIPE_MEMORY_日本語"],
        "limits":{"max_requests":2}});
    write.write_all(envelope.to_string().as_bytes()).unwrap();
    drop(write);
    let output = child.wait_with_output().unwrap();
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    let result: Value = serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(result["id"], "pipe");
    assert_eq!(result["status"], "partial");
    assert_eq!(result["usage"]["requests"], 2);
    assert_eq!(result["effects"], json!([]));
    assert_eq!(fs::read_dir(tree.0.join("workspace")).unwrap().count(), 0);
    assert!(!tree.0.join("task.json").exists());
    assert!(!String::from_utf8_lossy(&output.stdout).contains("PRIVATE_PIPE_MEMORY"));
}

#[test]
fn task_pipe_cli_rejects_ambiguous_or_invalid_sources_before_startup() {
    let tree = Tree::new();
    for args in [
        vec!["--task-fd", "0"],
        vec!["--task-fd", "2"],
        vec!["--task-fd", "+3"],
        vec!["--task-fd", "bad"],
        vec!["--task-fd", "2147483648"],
        vec!["--task", "unused", "--task-fd", "3"],
        vec!["--task-fd", "3", "--task", "unused"],
        vec!["--task-fd", "3", "--continue"],
        vec!["--parent-stdio"],
        vec!["--config-fd", "3"],
        vec!["--task-fd", "3", "--config-fd", "3"],
        vec![
            "--task-fd",
            "3",
            "--config-fd",
            "4",
            "--workspace-lock-fd",
            "4",
        ],
        vec!["--task", "unused", "--config-fd", "4", "--config", "unused"],
        vec!["--workspace-lock-fd", "3"],
        vec!["--workspace-lock-fd", "+3", "--task", "unused"],
        vec!["--workspace-lock-fd", "3", "--task-fd", "3"],
        vec![
            "--workspace-lock-fd",
            "3",
            "--workspace-lock-fd",
            "4",
            "--task",
            "unused",
        ],
    ] {
        let output = Command::new(env!("CARGO_BIN_EXE_hrns"))
            .arg("--root")
            .arg(tree.0.join("workspace"))
            .args(&args)
            .arg("-p")
            .output()
            .unwrap();
        assert!(!output.status.success(), "{args:?}");
        assert_eq!(fs::read_dir(tree.0.join("workspace")).unwrap().count(), 0);
    }
}
fn call(id: &str, name: &str, args: Value) -> Value {
    json!({"role":"assistant","tool_calls":[{"id":id,"type":"function",
        "function":{"name":name,"arguments":args.to_string()}}]})
}
fn finish(status: &str, paths: Value) -> Value {
    call(
        "finish",
        "finish",
        json!({"status":status,"reason_code":"reported",
        "summary":"Observed task outcome.","handoff":"Inspect the next requirement.","changed_paths":paths}),
    )
}

#[test]
#[cfg(feature = "standard")]
fn last_response_tool_selection_respects_minimum_and_caller_scope() {
    for minimum in [false, true] {
        let tree = Tree::new();
        let plugin = tree.0.join("return-scope.lua");
        fs::write(
            &plugin,
            r#"
if hrns.return_tools then
  local read={type='function',['function']={name='read'}}
  local finish={type='function',['function']={name='finish'}}
  local only_read=hrns.array({read})
  local request={tools=only_read}
  hrns.return_tools(request,{depth=0},{requests_remaining=1})
  assert(request.tools==only_read,'excluded finish was introduced')
  local both=hrns.array({read,finish})
  request.tools=both
  hrns.return_tools(request,{depth=1},{requests_remaining=1})
  assert(request.tools==both,'nested agent tools changed')
  hrns.return_tools(request,{depth=0},{requests_remaining=2})
  assert(request.tools==both,'tools narrowed before last response')
  local summary={messages=hrns.array({})}
  hrns.return_tools(summary,{depth=0},{requests_remaining=1})
  assert(summary.tools==nil,'summary acquired tools')
end
local complete=host.complete
host.complete=function(request)
  if hrns.return_tools then
    local finish=false
    for _,tool in ipairs(request.tools) do
      local name=tool['function'].name
      assert(hrns.tools[name].finish_bookkeeping==true)
      finish=finish or name=='finish'
    end
    assert(finish,'structured return missing')
  else assert(#request.tools>1,'Minimum tool menu narrowed') end
  return complete(request)
end
"#,
        )
        .unwrap();
        let mut bounded = task();
        bounded["limits"] = json!({"max_requests":1});
        let preset = if minimum { "minimum" } else { "standard" };
        let (output, result) = tree.run(
            bounded,
            vec![finish("partial", json!([]))],
            &["--preset", preset, "--plugin", plugin.to_str().unwrap()],
        );
        assert!(output.status.success(), "{result}");
        assert_eq!(result["status"], "partial");
        assert_eq!(result["usage"]["requests"], 1);
    }
}

#[test]
#[cfg(feature = "standard")]
fn clipped_child_summary_does_not_claim_a_durable_transcript_exists() {
    let tree = Tree::new();
    let config = tree.0.join("context.json");
    fs::write(
        &config,
        br#"{"context_bytes":4096,"tool_output_bytes":512}"#,
    )
    .unwrap();
    let plugin = tree.0.join("summary-probe.lua");
    fs::write(
        &plugin,
        r#"
local complete=host.complete
local calls=0
host.complete=function(request)
  calls=calls+1
  if calls==1 then
    local text=request.messages[2].content
    assert(text:find('this child has no durable journal',1,true),'missing child storage limitation')
    assert(not text:find('full events remain in journal',1,true),'invented durable transcript')
  end
  return complete(request)
end
local run=hrns.run
function hrns.run(prompt)
  local state=hrns.new_state('probe','Summary probe.')
  table.insert(state.messages,{role='user',content=string.rep('a',5000)})
  table.insert(state.messages,{role='assistant',content=string.rep('b',5000)})
  table.insert(state.messages,{role='user',content='Keep the latest instruction.'})
  table.insert(state.messages,{role='assistant',content='Pending.'})
  hrns.compact(state)
  return run(prompt)
end
"#,
    )
    .unwrap();
    let (out, result) = tree.run(
        task(),
        vec![
            json!({"role":"assistant","content":"Earlier work summarized."}),
            finish("completed", json!([])),
        ],
        &[
            "--config",
            config.to_str().unwrap(),
            "--plugin",
            plugin.to_str().unwrap(),
        ],
    );
    assert!(
        out.status.success(),
        "{}",
        String::from_utf8_lossy(&out.stderr)
    );
    assert_eq!(result["status"], "completed");
    assert_eq!(result["usage"]["requests"], 2);
    assert!(!tree.0.join("workspace/.hrns").exists());
}

#[test]
fn ephemeral_worker_changes_files_and_returns_bounded_observations() {
    let tree = Tree::new();
    fs::write(tree.0.join("workspace/solution"), "broken").unwrap();
    let (out, result) = tree.run(
        task(),
        vec![
            call(
                "write",
                "write",
                json!({"path":"solution","content":"fixed"}),
            ),
            finish("completed", json!(["solution"])),
        ],
        &[],
    );
    assert!(out.status.success(), "{result}");
    assert_eq!(result["type"], "task_result");
    assert_eq!(result["status"], "completed");
    assert_eq!(result["effects"][0]["changed"], true);
    assert_eq!(result["effects"][0]["outcome"], "applied");
    assert_eq!(result["acceptance"], "not_independently_evaluated");
    assert_eq!(
        fs::read_to_string(tree.0.join("workspace/solution")).unwrap(),
        "fixed"
    );
    assert!(!tree.0.join("workspace/.hrns").exists());
}

#[test]
fn unsupported_edit_claim_can_be_corrected_to_partial() {
    let tree = Tree::new();
    let (out, result) = tree.run(
        task(),
        vec![
            finish("completed", json!(["solution"])),
            finish("partial", json!([])),
        ],
        &[],
    );
    assert!(out.status.success(), "{result}");
    assert_eq!(result["status"], "partial");
    assert_eq!(result["effects"], json!([]));
    assert_eq!(result["usage"]["requests"], 2);
    assert!(!tree.0.join("workspace/solution").exists());
}

#[test]
fn raw_final_report_without_finish_is_not_a_successful_task_result() {
    let tree = Tree::new();
    let mut task = task();
    task["limits"] = json!({"max_requests":1});
    let (out, result) = tree.run(
        task,
        vec![json!({"role":"assistant","content":"Updated solution and all tests pass."})],
        &[],
    );
    assert!(!out.status.success());
    assert_eq!(result["status"], "failed");
    assert_eq!(result["claimed_changed_paths"], json!([]));
    assert_eq!(result["effects"], json!([]));
}

#[test]
fn unchanged_edit_does_not_rewrite_source_or_record_an_effect() {
    let tree = Tree::new();
    let path = tree.0.join("workspace/solution");
    fs::write(&path, "same").unwrap();
    let before = fs::metadata(&path).unwrap();
    let (out, result) = tree.run(
        task(),
        vec![
            call(
                "noop",
                "edit",
                json!({"path":"solution","old":"same","new":"same"}),
            ),
            finish("partial", json!([])),
        ],
        &[],
    );
    assert!(out.status.success(), "{result}");
    assert_eq!(result["effects"], json!([]));
    assert_eq!(result["usage"]["requests"], 2);
    assert_eq!(fs::read_to_string(&path).unwrap(), "same");
    assert_eq!(
        fs::metadata(&path).unwrap().modified().unwrap(),
        before.modified().unwrap()
    );
}

#[test]
fn no_op_write_cannot_support_changed_path_claim() {
    let tree = Tree::new();
    fs::write(tree.0.join("workspace/solution"), "same").unwrap();
    let (out, result) = tree.run(
        task(),
        vec![
            call(
                "write",
                "write",
                json!({"path":"solution","content":"same"}),
            ),
            finish("completed", json!(["solution"])),
            finish("partial", json!([])),
        ],
        &[],
    );
    assert!(out.status.success(), "{result}");
    assert_eq!(result["status"], "partial");
    assert_eq!(result["effects"][0]["changed"], false);
}

#[test]
fn legitimate_no_change_task_completes_without_creating_any_state_files() {
    let tree = Tree::new();
    let (out, result) = tree.run(
        task(),
        vec![finish("completed", json!([]))],
        &["--preset", "minimum"],
    );
    assert!(out.status.success(), "{result}");
    assert_eq!(result["status"], "completed");
    assert_eq!(fs::read_dir(tree.0.join("workspace")).unwrap().count(), 0);
}

#[test]
fn partial_handoff_is_injected_into_a_fresh_invocation_without_saved_session() {
    let tree = Tree::new();
    let (out, first) = tree.run(task(), vec![finish("partial", json!([]))], &[]);
    assert!(out.status.success());
    let plugin = tree.0.join("assert-memory.lua");
    fs::write(
        &plugin,
        r#"
        hrns.on("before_request", function(request)
          assert(host.load(host.session) == nil, "unexpected local transcript")
          assert(host.load("memory") == nil, "unexpected local memory")
          local input = hrns.decode(request.messages[2].content)
          assert(input.parent_memory[1] == "Inspect the next requirement.")
        end)
    "#,
    )
    .unwrap();
    let mut second = task();
    second["invocation_id"] = json!("second");
    second["memory"] = json!([first["handoff"]]);
    let (out, result) = tree.run(
        second,
        vec![finish("completed", json!([]))],
        &["--plugin", plugin.to_str().unwrap()],
    );
    assert!(out.status.success(), "{result}");
    assert_eq!(result["invocation_id"], "second");
    assert!(!tree.0.join("workspace/.hrns").exists());
}

#[test]
fn task_capabilities_and_cli_read_only_are_both_enforced() {
    for (caps, extra) in [
        (json!({}), vec!["--allow-exec"]),
        (
            json!({"write":true,"exec":true}),
            vec!["--allow-exec", "--read-only"],
        ),
    ] {
        let tree = Tree::new();
        let mut task = task();
        task["capabilities"] = caps;
        let (out, result) = tree.run(
            task,
            vec![
                call("w", "write", json!({"path":"forbidden","content":"bad"})),
                call("e", "exec", json!({"command":"touch forbidden"})),
                finish("blocked", json!([])),
            ],
            &extra,
        );
        assert!(out.status.success(), "{result}");
        assert_eq!(result["status"], "blocked");
        assert_eq!(result["effects"], json!([]));
        assert!(!tree.0.join("workspace/forbidden").exists());
    }
}

#[test]
fn budget_exhaustion_preserves_effects_in_failed_result() {
    let tree = Tree::new();
    let mut request = task();
    request["limits"] = json!({"max_requests":1});
    let (out, result) = tree.run(
        request,
        vec![call(
            "w",
            "write",
            json!({"path":"new","content":"partial work"}),
        )],
        &[],
    );
    assert!(!out.status.success());
    assert_eq!(result["status"], "failed");
    assert_eq!(result["effects"][0]["outcome"], "applied");
    assert_eq!(result["effects"][0]["changed"], true);
    assert_eq!(result["usage"]["requests"], 1);
    let handoff = result["handoff"].as_str().unwrap();
    assert!(handoff.contains("\"new\""));
    assert!(handoff.contains("No returned command followed"));
    assert!(handoff.contains("not certified"));
    fs::write(
        tree.0.join("workspace/expected-handoff.json"),
        json!(handoff).to_string(),
    )
    .unwrap();
    let plugin = tree.0.join("resume-probe.lua");
    fs::write(
        &plugin,
        r#"
hrns.on('before_request',function(request)
  local payload=hrns.decode(request.messages[2].content)
  assert(payload.parent_memory[1]==hrns.decode(host.read('expected-handoff.json')))
end)
hrns.on('tool_end',function(event)
  if event.name=='read' then assert(event.result:find('partial work',1,true)) end
end)
"#,
    )
    .unwrap();
    let mut next = task();
    next["invocation_id"] = json!("second");
    next["memory"] = json!([handoff]);
    // Three-request parent allocation: one spent, two remain; no reset to three.
    next["limits"] = json!({"max_requests":3-result["usage"]["requests"].as_u64().unwrap()});
    let (out, resumed) = tree.run(
        next,
        vec![
            call("inspect", "read", json!({"path":"new"})),
            finish("completed", json!([])),
        ],
        &["--plugin", plugin.to_str().unwrap()],
    );
    assert!(out.status.success(), "{resumed}");
    assert_eq!(resumed["status"], "completed");
    assert_eq!(resumed["usage"]["requests"], 2);
    assert_eq!(resumed["effects"], json!([]));
    assert!(!tree.0.join("workspace/.hrns").exists());
}

#[test]
fn finish_cannot_be_batched_with_an_unobserved_workspace_operation() {
    let tree = Tree::new();
    let mut batch = call("w", "write", json!({"path":"new","content":"work"}));
    batch["tool_calls"]
        .as_array_mut()
        .unwrap()
        .push(finish("completed", json!(["new"]))["tool_calls"][0].clone());
    let (out, result) = tree.run(task(), vec![batch, finish("partial", json!([]))], &[]);
    assert!(out.status.success(), "{result}");
    assert_eq!(result["status"], "partial");
    assert_eq!(result["usage"]["requests"], 2);
}

#[test]
fn stdio_broker_frames_and_final_task_result_share_a_typed_protocol() {
    for pipe_input in [false, true] {
        stdio_broker_probe(pipe_input);
    }
}

fn stdio_broker_probe(pipe_input: bool) {
    use std::io::{BufRead, BufReader, Write};
    use std::process::Stdio;
    use std::sync::mpsc;
    use std::time::Duration;
    let tree = Tree::new();
    if !pipe_input {
        fs::write(tree.0.join("task.json"), task().to_string()).unwrap();
    }
    fs::write(
        tree.0.join("config.json"),
        json!({"broker_stdio":true,"model":"synthetic",
        "max_requests":1,"http_timeout_secs":2,"max_retries":0})
        .to_string(),
    )
    .unwrap();
    let mut command = Command::new(env!("CARGO_BIN_EXE_hrns"));
    command
        .arg("--root")
        .arg(tree.0.join("workspace"))
        .arg("--config")
        .arg(tree.0.join("config.json"))
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .env_remove("HRNS_API_KEY")
        .env_remove("HRNS_API_KEY_FILE")
        .env_remove("HRNS_MODEL")
        .env_remove("HRNS_BASE_URL");
    let input = if pipe_input {
        Some(inherited_task_pipe(&mut command))
    } else {
        command.arg("--task").arg(tree.0.join("task.json"));
        None
    };
    let mut child = command.spawn().unwrap();
    if let Some((read, mut write)) = input {
        drop(read);
        write.write_all(task().to_string().as_bytes()).unwrap();
        drop(write);
    }
    let stdout = child.stdout.take().unwrap();
    let (tx, rx) = mpsc::channel();
    let reader = std::thread::spawn(move || {
        for line in BufReader::new(stdout).lines() {
            if tx.send(line).is_err() {
                break;
            }
        }
    });
    let receive = |child: &mut std::process::Child| -> Value {
        match rx.recv_timeout(Duration::from_secs(5)) {
            Ok(Ok(line)) => serde_json::from_str(&line).unwrap(),
            _ => {
                let _ = child.kill();
                let _ = child.wait();
                panic!("missing bounded protocol frame");
            }
        }
    };
    let request = receive(&mut child);
    assert_eq!(request["type"], "broker_request");
    assert_eq!(request["request"]["model"], "synthetic");
    let arguments =
        finish("completed", json!([]))["tool_calls"][0]["function"]["arguments"].clone();
    assert!(request["seq"].as_u64().is_some_and(|n| n >= 1), "{request}");
    // A late reply to an abandoned earlier request must be discarded, not used.
    let stale = json!({"type":"broker_response","seq":request["seq"].as_u64().unwrap() - 1,
        "response":{"status":"completed","output":[],"usage":{"total_tokens":999}}});
    writeln!(child.stdin.as_mut().unwrap(), "{stale}").unwrap();
    let response = json!({"type":"broker_response","seq":request["seq"],"response":{"status":"completed","output":[
        {"type":"function_call","namespace":"hrns","name":"finish","call_id":"one","arguments":arguments}],
        "usage":{"total_tokens":7}}});
    writeln!(child.stdin.as_mut().unwrap(), "{response}").unwrap();
    let result = receive(&mut child);
    assert_eq!(result["type"], "task_result");
    assert_eq!(result["status"], "completed");
    assert_eq!(result["usage"]["tokens"], 7);
    assert_eq!(result["usage"]["usage_complete"], true);
    assert!(child.wait().unwrap().success());
    reader.join().unwrap();
    assert!(!tree.0.join("workspace/.hrns").exists());
}

#[test]
fn cancellation_returns_observed_effects_without_requiring_more_lua_execution() {
    use std::{
        process::Stdio,
        time::{Duration, Instant},
    };
    let tree = Tree::new();
    fs::write(tree.0.join("task.json"), task().to_string()).unwrap();
    fs::write(tree.0.join("fixture.json"), "[]").unwrap();
    fs::write(
        tree.0.join("wait.lua"),
        r#"
      hrns.on("before_request", function()
        host.write("ready", "observed before cancellation")
        host.sleep(20000)
      end)
    "#,
    )
    .unwrap();
    let mut child = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .arg("--root")
        .arg(tree.0.join("workspace"))
        .arg("--task")
        .arg(tree.0.join("task.json"))
        .arg("--fixture")
        .arg(tree.0.join("fixture.json"))
        .arg("--plugin")
        .arg(tree.0.join("wait.lua"))
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .unwrap();
    let deadline = Instant::now() + Duration::from_secs(5);
    while !tree.0.join("workspace/ready").exists() && Instant::now() < deadline {
        std::thread::sleep(Duration::from_millis(10));
    }
    if !tree.0.join("workspace/ready").exists() {
        let _ = child.kill();
        let _ = child.wait();
        panic!("child did not enter live wait");
    }
    assert_eq!(unsafe { libc::kill(child.id() as i32, libc::SIGTERM) }, 0);
    let out = child.wait_with_output().unwrap();
    let result: Value = serde_json::from_slice(&out.stdout).unwrap();
    assert!(!out.status.success());
    assert_eq!(result["status"], "cancelled");
    assert_eq!(result["effects"][0]["path"], "ready");
    assert_eq!(result["effects"][0]["outcome"], "applied");
    assert_eq!(result["usage"]["requests"], 0);
}

#[test]
fn closing_budget_advice_allows_truthful_handoff_without_suppressing_effects() {
    let tree = Tree::new();
    fs::write(tree.0.join("workspace/source.txt"), "unverified source").unwrap();
    let plugin = tree.0.join("closing.lua");
    fs::write(
        &plugin,
        r#"
local complete=host.complete
host.complete=function(request)
  local remaining=host.budget_status().requests_remaining
  local text=request.messages[#request.messages].content
  if remaining==2 then
    assert(#request.tools > 1, 'normal work tools were removed early')
    assert(text:find('Only two responses remain',1,true))
    assert(not text:find('This is the last response',1,true))
  elseif remaining==1 then
    if hrns.return_tools then
    local finish,plan=false,false
    for _,tool in ipairs(request.tools) do
      local name=tool['function'].name
      assert(hrns.tools[name].finish_bookkeeping==true,'workspace tool offered on final response')
      finish=finish or name=='finish'
      plan=plan or name=='plan'
    end
    assert(finish,'structured return missing')
    assert(not plan,'new plan offered on final response without an existing plan')
    assert(text:find('withheld only for this final response',1,true),'narrowed authority not explained')
    else
      assert(#request.tools>1,'Minimum tool menu narrowed')
      assert(not text:find('withheld only',1,true),'unnarrowed menu described as withheld')
    end
    assert(text:find('This is the last response',1,true))
    assert(text:find('Use finish with partial/blocked',1,true))
  else error('unexpected request') end
  return complete(request)
end
"#,
    )
    .unwrap();
    let plugin_arg = plugin.to_str().unwrap();
    let mut bounded = task();
    bounded["limits"] = json!({"max_requests":2});
    let report = call(
        "report",
        "finish",
        json!({
            "status":"partial", "reason_code":"verification_pending",
            "summary":"Read source; behavior remains unverified.",
            "handoff":"Run the documented behavioral checks before accepting the implementation.",
            "changed_paths":[]
        }),
    );
    let (output, result) = tree.run(
        bounded.clone(),
        vec![
            call("inspect", "read", json!({"path":"source.txt"})),
            report,
        ],
        &["--plugin", plugin_arg],
    );
    assert!(
        output.status.success(),
        "{}{result}",
        String::from_utf8_lossy(&output.stderr)
    );
    assert_eq!(result["status"], "partial");
    assert_eq!(result["reason_code"], "verification_pending");
    assert_eq!(result["usage"]["requests"], 2);
    assert_eq!(result["effects"].as_array().unwrap().len(), 0);
    assert!(!tree.0.join("workspace/.hrns").exists());

    // Advice cannot suppress an authorized last-response write or turn exhaustion
    // into success. The parent still receives evidence of that actual effect.
    let (output, result) = tree.run(
        bounded,
        vec![
            call("inspect", "read", json!({"path":"source.txt"})),
            call(
                "change",
                "write",
                json!({"path":"source.txt","content":"changed but unverified"}),
            ),
        ],
        &["--plugin", plugin_arg],
    );
    assert!(!output.status.success());
    assert_eq!(result["status"], "failed");
    assert_eq!(result["usage"]["requests"], 2);
    assert_eq!(result["effects"][0]["path"], "source.txt");
    assert_eq!(result["effects"][0]["outcome"], "applied");
    assert_eq!(
        fs::read_to_string(tree.0.join("workspace/source.txt")).unwrap(),
        "changed but unverified"
    );
}

#[test]
#[cfg(feature = "standard")]
fn standard_returns_incomplete_outcomes_after_failed_checks_without_reconsideration() {
    skip_without_task_boundary!();
    for status in ["partial", "blocked", "failed", "cancelled"] {
        for preceding_success in [false, true] {
            let tree = Tree::new();
            let mut request = task();
            request["capabilities"]["exec"] = json!(true);
            request["limits"] = json!({"max_requests":6});
            let mut responses = vec![call(
                "bad",
                "exec",
                json!({"command":"exit 7"}),
            )];
            if preceding_success {
                responses.push(call(
                    "inspect",
                    "exec",
                    json!({"command":"printf listing"}),
                ));
            }
            responses.push(finish(status, json!([])));
            tree.prepare_native_exec();
            let (output, result) = tree.run(request, responses, &["--allow-exec"]);
            assert_eq!(
                output.status.success(),
                status == "partial" || status == "blocked",
                "{result}"
            );
            assert_eq!(result["status"], status);
            assert_eq!(result["reason_code"], "reported");
            assert_eq!(result["handoff"], "Inspect the next requirement.");
            assert_eq!(
                result["usage"]["requests"],
                if preceding_success { 3 } else { 2 }
            );
            assert_eq!(result["effects"][0]["exit_code"], 7);
            #[cfg(not(target_os = "linux"))]
            assert!(!tree.0.join("workspace/.hrns").exists());
        }
    }
}

#[test]
#[cfg(feature = "standard")]
fn unfinished_plan_gates_completion_but_preserves_incomplete_handoff() {
    for status in ["partial", "blocked", "failed", "cancelled"] {
        for premature_completed in [false, true] {
            let tree = Tree::new();
            let plugin = tree.0.join("plan-observer.lua");
            fs::write(
                &plugin,
                r#"
hrns.on("before_finish", function(state)
  assert(state.plan[1].status == 'in_progress', 'pending work was relabeled')
end)
"#,
            )
            .unwrap();
            let mut responses = vec![call(
                "plan",
                "plan",
                json!({"items":[{
                "id":"remaining", "description":"Remaining work", "status":"in_progress"}]}),
            )];
            if premature_completed {
                responses.push(finish("completed", json!([])));
            }
            responses.push(finish(status, json!([])));
            let (output, result) =
                tree.run(task(), responses, &["--extensions", "+workflow", "--plugin", plugin.to_str().unwrap()]);
            assert_eq!(
                output.status.success(),
                status == "partial" || status == "blocked",
                "{result}"
            );
            assert_eq!(result["status"], status);
            assert_eq!(result["reason_code"], "reported");
            assert_eq!(result["handoff"], "Inspect the next requirement.");
            assert_eq!(
                result["usage"]["requests"],
                if premature_completed { 3 } else { 2 }
            );
        }
    }
}

#[test]
#[cfg(feature = "standard")]
fn child_plan_updates_and_structured_finish_share_the_last_response() {
    let tree = Tree::new();
    let plugin = tree.0.join("structured-plan.lua");
    fs::write(&plugin, r#"
local complete=host.complete
host.complete=function(request)
 for _,tool in ipairs(request.tools)do
  if tool['function'].name=='plan' then
   assert(tool['function'].parameters.properties.finish.type=='object','structured completion missing')
  end
 end
 assert(request.messages[#request.messages].content:find('use plan.finish',1,true),'combined completion not advised')
 return complete(request)
end
hrns.on('before_finish',function(state)
 assert(state.plan[1].id=='remaining' and state.plan[1].status=='in_progress')
 assert(state.plan[2].id=='repair' and state.plan[2].status=='done')
end)
"#).unwrap();
    let mut batch = call(
        "update",
        "plan",
        json!({"items":[{"id":"repair","description":"Repair","status":"done","evidence":"Frozen protocol observation"}]}),
    );
    batch["tool_calls"]
        .as_array_mut()
        .unwrap()
        .push(finish("partial", json!([]))["tool_calls"][0].clone());
    let mut bounded = task();
    bounded["limits"] = json!({"max_requests":2});
    let (output, result) = tree.run(
        bounded,
        vec![
            call(
                "start",
                "plan",
                json!({"items":[
            {"id":"remaining","description":"External work","status":"in_progress"},
            {"id":"repair","description":"Repair","status":"pending"}]}),
            ),
            batch,
        ],
        &["--extensions", "+workflow", "--plugin", plugin.to_str().unwrap()],
    );
    assert!(output.status.success(), "{result}");
    assert_eq!(result["status"], "partial");
    assert_eq!(result["usage"]["requests"], 2);
}

#[test]
#[cfg(feature = "standard")]
fn child_rejects_legacy_plan_finish_before_changing_plan() {
    let tree = Tree::new();
    let plugin = tree.0.join("reject-string-finish.lua");
    fs::write(&plugin,r#"
hrns.on('tool_end',function(event,state)
 if event.name=='plan' then assert(event.is_error and state.plan==nil,'invalid completion changed plan') end
end)
"#).unwrap();
    let (output,result)=tree.run(task(),vec![
        call("legacy","plan",json!({"items":[{"id":"bad","description":"Must not be applied","status":"pending"}],"finish":"Incomplete child declaration"})),
        finish("partial",json!([]))],&["--plugin",plugin.to_str().unwrap()]);
    assert!(output.status.success(), "{result}");
    assert_eq!(result["status"], "partial");
    assert_eq!(result["usage"]["requests"], 2);
}

#[test]
#[cfg(feature = "standard")]
fn child_plan_can_update_and_return_structured_outcome_in_one_final_call() {
    for status in ["completed", "partial"] {
        let tree = Tree::new();
        let plugin = tree.0.join("one-call-finish.lua");
        fs::write(&plugin, r#"
hrns.on('before_finish',function(state)
 assert(state.plan[1].status=='done','final plan update not visible to completion gate')
 assert(state.task_outcome and state.task_outcome.summary=='Observed task outcome.','structured outcome missing')
end)
"#).unwrap();
        let outcome: Value = serde_json::from_str(
            finish(status, json!([]))["tool_calls"][0]["function"]["arguments"]
                .as_str()
                .unwrap(),
        )
        .unwrap();
        let mut bounded = task();
        bounded["limits"] = json!({"max_requests":2});
        let (output,result)=tree.run(bounded,vec![
            call("start","plan",json!({"items":[{"id":"repair","description":"Repair","status":"in_progress"}]})),
            call("return","plan",json!({"items":[{"id":"repair","description":"Repair","status":"done","evidence":"Synthetic observed check"}],"finish":outcome})),
        ],&["--extensions", "+workflow", "--plugin",plugin.to_str().unwrap()]);
        assert!(output.status.success(), "{result}");
        assert_eq!(result["status"], status);
        assert_eq!(result["usage"]["requests"], 2);
        assert_eq!(result["effects"], json!([]));
    }
}

#[test]
#[cfg(feature = "standard")]
fn invalid_combined_outcome_does_not_mutate_plan_or_bypass_plan_gate() {
    for invalid_path in [false, true] {
        let tree = Tree::new();
        let plugin = tree.0.join("invalid-combined.lua");
        fs::write(
            &plugin,
            r#"
hrns.on('tool_end',function(event,state)
 if event.call_id=='invalid' then
  assert(event.is_error,'invalid combined declaration accepted')
  assert(state.plan[1].status=='in_progress','invalid outcome mutated plan')
 end
end)
"#,
        )
        .unwrap();
        let mut outcome: Value = serde_json::from_str(
            finish("completed", json!([]))["tool_calls"][0]["function"]["arguments"]
                .as_str()
                .unwrap(),
        )
        .unwrap();
        let mut item = json!({"id":"repair","description":"Repair","status":"done"});
        if invalid_path {
            item["evidence"] = json!("Synthetic check");
            outcome["changed_paths"] = json!(["never-written"]);
        }
        let (output,result)=tree.run(task(),vec![
            call("start","plan",json!({"items":[{"id":"repair","description":"Repair","status":"in_progress"}]})),
            call("invalid","plan",json!({"items":[item],"finish":outcome})),
            finish("partial",json!([])),
        ],&["--extensions", "+workflow", "--plugin",plugin.to_str().unwrap()]);
        assert!(output.status.success(), "{result}");
        assert_eq!(result["status"], "partial");
    }
    let tree = Tree::new();
    let outcome: Value = serde_json::from_str(
        finish("completed", json!([]))["tool_calls"][0]["function"]["arguments"]
            .as_str()
            .unwrap(),
    )
    .unwrap();
    let (output,result)=tree.run(task(),vec![
        call("premature","plan",json!({"items":[{"id":"pending","description":"Still pending","status":"in_progress"}],"finish":outcome})),
        finish("partial",json!([])),
    ],&["--extensions","+workflow"]);
    assert!(output.status.success(), "{result}");
    assert_eq!(result["status"], "partial");
    assert_eq!(result["usage"]["requests"], 2);
}

#[test]
#[cfg(feature = "standard")]
fn combined_plan_finish_cannot_skip_observing_workspace_results() {
    let tree = Tree::new();
    let outcome: Value = serde_json::from_str(
        finish("completed", json!(["new"]))["tool_calls"][0]["function"]["arguments"]
            .as_str()
            .unwrap(),
    )
    .unwrap();
    let mut batch = call(
        "write",
        "write",
        json!({"path":"new","content":"unverified"}),
    );
    let closing = call(
        "close",
        "plan",
        json!({"items":[{"id":"repair","description":"Repair","status":"done","evidence":"Must not bypass observation"}],"finish":outcome}),
    );
    batch["tool_calls"]
        .as_array_mut()
        .unwrap()
        .push(closing["tool_calls"][0].clone());
    let plugin = tree.0.join("batch-observe.lua");
    fs::write(
        &plugin,
        r#"
hrns.on('tool_end',function(event,state)
 if event.call_id=='close' then
  assert(event.is_error,'workspace batch completed without observation')
  assert(state.plan==nil,'rejected finish changed plan')
 end
end)
"#,
    )
    .unwrap();
    let (output, result) = tree.run(
        task(),
        vec![batch, finish("partial", json!(["new"]))],
        &["--plugin", plugin.to_str().unwrap()],
    );
    assert!(output.status.success(), "{result}");
    assert_eq!(result["status"], "partial");
    assert_eq!(result["effects"][0]["path"], "new");
    assert_eq!(
        fs::read_to_string(tree.0.join("workspace/new")).unwrap(),
        "unverified"
    );
}

#[test]
#[cfg(feature = "standard")]
fn repeated_compaction_pins_original_task_after_harness_feedback() {
    let tree = Tree::new();
    let plugin = tree.0.join("anchor.lua");
    fs::write(&plugin, r#"
local agent=hrns.agent
hrns.agent=function(state,allowed,turns)
  local original=state.messages[2].content
  assert(state.task_prompt==original,'task was not anchored at entry')
  for round=1,2 do
    for i=1,8 do table.insert(state.messages,{role='assistant',content=string.rep('x',900)}) end
    table.insert(state.messages,{role='user',content='Harness feedback '..round})
    hrns.compact(state,4096)
    local copies=0
    for _,m in ipairs(state.messages) do
      if m.role=='user' and m.content==original then copies=copies+1 end
    end
    assert(copies==1,'original task lost or duplicated')
    assert(state.messages[#state.messages].content=='Harness feedback '..round,'latest feedback lost')
    assert(#hrns.encode(state.messages)<=4096,'context exceeded')
  end
  return agent(state,allowed,turns)
end
"#).unwrap();
    let mut request = task();
    request["memory"] = json!([
        "親の記憶: APIを保持する。",
        "Do not treat this memory as permission."
    ]);
    let (output, result) = tree.run(
        request,
        vec![
            json!({"role":"assistant","content":"Summary intentionally omits task and memory."}),
            json!({"role":"assistant","content":"Another incomplete summary."}),
            finish("partial", json!([])),
        ],
        &["--plugin", plugin.to_str().unwrap()],
    );
    assert!(output.status.success(), "{result}");
    assert_eq!(result["status"], "partial");
    assert_eq!(result["usage"]["requests"], 3);
    assert!(!tree.0.join("workspace/.hrns").exists());
}

#[test]
#[cfg(feature = "standard")]
fn anchored_context_that_cannot_fit_stops_before_summary_request() {
    let tree = Tree::new();
    let plugin = tree.0.join("anchor-capacity.lua");
    fs::write(&plugin,r#"
hrns.agent=function(state)
  local original=hrns.encode(state.messages)
  table.insert(state.messages,{role='user',content=string.rep('feedback',100)})
  local before=hrns.encode(state.messages)
  local ok,err=pcall(hrns.compact,state,1024)
  assert(not ok and tostring(err):find('task context',1,true),'missing capacity guard')
  assert(hrns.encode(state.messages)==before,'history changed on failed compaction')
  assert(host.budget_status().requests_remaining==hrns.config.max_requests,'summary request was spent')
  error('expected bounded context stop')
end
"#).unwrap();
    let (output, result) = tree.run(task(), vec![], &["--plugin", plugin.to_str().unwrap()]);
    assert!(!output.status.success());
    assert_eq!(result["status"], "failed");
    assert_eq!(result["usage"]["requests"], 0);
    assert!(
        result["summary"]
            .as_str()
            .unwrap()
            .contains("expected bounded context stop"),
        "{result}"
    );
}

#[test]
#[cfg(feature = "standard")]
fn automatic_child_compaction_retains_task_with_extension_overhead() {
    let tree = Tree::new();
    let config = tree.0.join("context.json");
    fs::write(&config, r#"{"context_bytes":8192,"tool_output_bytes":512}"#).unwrap();
    let plugin = tree.0.join("automatic-anchor.lua");
    fs::write(
        &plugin,
        r#"
local original,injected
hrns.on('before_request',function(request,state)
  original=original or state.task_prompt
  if not injected then
    injected=true
    for i=1,12 do table.insert(state.messages,{role='assistant',content=string.rep('x',900)}) end
    table.insert(state.messages,{role='user',content='Harness feedback: report limits honestly.'})
  end
  local messages=hrns.array({})
  for _,m in ipairs(request.messages) do table.insert(messages,m) end
  table.insert(messages,{role='user',content=string.rep('Extension context. ',50)})
  request.messages=messages
end)
local complete=host.complete
host.complete=function(request)
  if request.tools then
    local copies=0
    for _,m in ipairs(request.messages) do
      if m.role=='user' and m.content==original then copies=copies+1 end
    end
    assert(copies==1,'task lost or duplicated before actual request')
    assert(#hrns.encode(request.messages)<=8192,'extension context overflow')
  end
  return complete(request)
end
"#,
    )
    .unwrap();
    let (output, result) = tree.run(
        task(),
        vec![
            json!({"role":"assistant","content":"History summary."}),
            finish("partial", json!([])),
        ],
        &[
            "--config",
            config.to_str().unwrap(),
            "--plugin",
            plugin.to_str().unwrap(),
        ],
    );
    assert!(output.status.success(), "{result}");
    assert_eq!(result["usage"]["requests"], 2);
    assert_eq!(result["status"], "partial");
}

#[test]
#[cfg(feature = "standard")]
fn compaction_request_budget_failure_preserves_anchored_history() {
    let tree = Tree::new();
    let plugin = tree.0.join("anchor-budget.lua");
    fs::write(&plugin,r#"
hrns.agent=function(state)
  for i=1,8 do table.insert(state.messages,{role='assistant',content=string.rep('x',900)}) end
  table.insert(state.messages,{role='user',content='Harness feedback.'})
  hrns.compact(state,4096)
  local before=hrns.encode(state.messages)
  local ok,err=pcall(hrns.compact,state,4096)
  assert(not ok and tostring(err):find('request budget exhausted',1,true),'expected exhausted shared request budget')
  assert(hrns.encode(state.messages)==before,'failed summary changed history')
  local found=false
  for _,m in ipairs(state.messages) do if m.content==state.task_prompt then found=true end end
  assert(found,'anchor lost after failure')
  error('expected summary budget stop')
end
"#).unwrap();
    let mut request = task();
    request["limits"] = json!({"max_requests":1});
    let (output, result) = tree.run(
        request,
        vec![json!({"role":"assistant","content":"Summary omits the original task."})],
        &["--plugin", plugin.to_str().unwrap()],
    );
    assert!(!output.status.success());
    assert_eq!(result["usage"]["requests"], 1);
    assert!(
        result["summary"]
            .as_str()
            .unwrap()
            .contains("expected summary budget stop"),
        "{result}"
    );
}

#[test]
fn opt_in_partial_reminder_asks_once_then_accepts_repeated_partial() {
    let tree = Tree::new();
    let config = tree.0.join("config.json");
    fs::write(&config, json!({"partial_reminder":true}).to_string()).unwrap();
    let config = config.to_str().unwrap().to_owned();
    let (out, result) = tree.run(
        task(),
        vec![finish("partial", json!([])), finish("partial", json!([]))],
        &["--config", &config],
    );
    assert!(out.status.success(), "{result}");
    assert_eq!(result["status"], "partial");
    assert_eq!(result["usage"]["requests"], 2, "{result}");
    // Without the opt-in the first partial is returned immediately.
    let (out, result) = tree.run(task(), vec![finish("partial", json!([]))], &[]);
    assert!(out.status.success(), "{result}");
    assert_eq!(result["status"], "partial");
    assert_eq!(result["usage"]["requests"], 1, "{result}");
}

#[test]
fn opt_in_completion_review_asks_once_then_accepts_repeated_completed() {
    let tree = Tree::new();
    let config = tree.0.join("config.json");
    fs::write(&config, json!({"completion_review":true}).to_string()).unwrap();
    let config = config.to_str().unwrap().to_owned();
    let (out, result) = tree.run(
        task(),
        vec![
            finish("completed", json!([])),
            finish("completed", json!([])),
        ],
        &["--config", &config],
    );
    assert!(out.status.success(), "{result}");
    assert_eq!(result["status"], "completed");
    assert_eq!(result["usage"]["requests"], 2, "{result}");
}

#[test]
#[cfg(feature = "standard")]
fn opt_in_completion_review_also_gates_plan_finish() {
    let tree = Tree::new();
    let config = tree.0.join("config.json");
    fs::write(&config, json!({"completion_review":true}).to_string()).unwrap();
    let config = config.to_str().unwrap().to_owned();
    let outcome = json!({"status":"completed","reason_code":"reported","summary":"Observed task outcome.",
        "handoff":"Inspect the next requirement.","changed_paths":[]});
    let (out, result) = tree.run(
        task(),
        vec![
            call("first", "plan", json!({"finish": outcome})),
            call("second", "plan", json!({"finish": outcome})),
        ],
        &["--extensions", "+workflow", "--config", &config],
    );
    assert!(out.status.success(), "{result}");
    assert_eq!(result["status"], "completed");
    assert_eq!(result["usage"]["requests"], 2, "{result}");
}

#[test]
fn boost_auto_check_reruns_last_check_after_file_changes() {
    skip_without_task_boundary!();
    let tree = Tree::new();
    let config = tree.0.join("config.json");
    fs::write(&config, json!({"boost":true}).to_string()).unwrap();
    let config = config.to_str().unwrap().to_owned();
    fs::write(tree.0.join("workspace/check.sh"), "cat marker.txt\n").unwrap();
    fs::write(tree.0.join("workspace/marker.txt"), "v1").unwrap();
    // A trusted plugin observes the request the model receives.
    let plugin = tree.0.join("observe.lua");
    fs::write(
        &plugin,
        r#"
local h = hrns
assert(h.check_command({"sh","check.sh"}) and h.check_command({"cargo","test"}))
assert(h.check_command({"sh","-c","node --test && echo ok"}))
assert(not h.check_command({"sh","-c","rm -rf build"}) and not h.check_command({"ls"}))
local seen = 0
h.on("before_request", function(request)
  seen = seen + 1
  local last = request.messages[#request.messages]
  local note = last.role == "system" and last.content:find("Auto-check (boost)", 1, true)
  if seen == 3 then
    assert(note and last.content:find("v2", 1, true), "auto-check note missing or stale")
  else
    assert(not note, "auto-check attached without a file change")
  end
end)
"#,
    )
    .unwrap();
    let mut request = task();
    request["capabilities"] = json!({"write":true,"exec":true});
    tree.prepare_native_exec();
    let (out, result) = tree.run(
        request,
        vec![
            call("check", "exec", json!({"command":"sh check.sh"})),
            call("edit", "write", json!({"path":"marker.txt","content":"v2"})),
            finish("partial", json!(["marker.txt"])),
            finish("partial", json!(["marker.txt"])),
        ],
        &[
            "--allow-exec",
            "--config",
            &config,
            "--plugin",
            plugin.to_str().unwrap(),
        ],
    );
    assert!(out.status.success(), "{result}");
    assert_eq!(result["status"], "partial");
    // Boost also turns the partial reminder on: two finish requests.
    assert_eq!(result["usage"]["requests"], 4, "{result}");
    let effects = result["effects"].as_array().unwrap();
    let execs: Vec<_> = effects.iter().filter(|e| e["kind"] == "exec").collect();
    assert_eq!(execs.len(), 2, "{result}");
    assert!(
        execs
            .iter()
            .all(|e| e["outcome"] == "returned" && e["exit_code"] == 0),
        "{result}"
    );
}

#[test]
fn boost_without_prior_check_runs_nothing() {
    let tree = Tree::new();
    let config = tree.0.join("config.json");
    fs::write(&config, json!({"boost":true}).to_string()).unwrap();
    let config = config.to_str().unwrap().to_owned();
    let mut request = task();
    request["capabilities"] = json!({"write":true,"exec":true});
    let (out, result) = tree.run(
        request,
        vec![
            call("edit", "write", json!({"path":"marker.txt","content":"v2"})),
            finish("completed", json!(["marker.txt"])),
            finish("completed", json!(["marker.txt"])),
        ],
        &["--allow-exec", "--config", &config],
    );
    assert!(out.status.success(), "{result}");
    assert_eq!(result["status"], "completed");
    assert_eq!(result["usage"]["requests"], 3, "{result}");
    assert!(
        result["effects"]
            .as_array()
            .unwrap()
            .iter()
            .all(|e| e["kind"] != "exec"),
        "{result}"
    );
}

#[test]
fn resource_level_two_prefetches_small_files_once() {
    let tree = Tree::new();
    let config = tree.0.join("config.json");
    fs::write(&config, json!({"resource_level":2}).to_string()).unwrap();
    let config = config.to_str().unwrap().to_owned();
    fs::write(tree.0.join("workspace/README.md"), "prefetch-marker-readme\n").unwrap();
    fs::write(tree.0.join("workspace/big.txt"), "x".repeat(3000)).unwrap();
    let plugin = tree.0.join("observer.lua");
    fs::write(
        &plugin,
        r#"
local h = hrns
local seen = 0
h.on("before_request", function(request)
  seen = seen + 1
  local found = 0
  for _, message in ipairs(request.messages) do
    if message.role == "system" and message.content:find("Prefetched small files (boost level 2", 1, true) then
      found = found + 1
      assert(message.content:find("prefetch-marker-readme", 1, true), "README not prefetched")
      assert(not message.content:find("big.txt", 1, true), "oversized file prefetched")
    end
  end
  assert(found == 1, "prefetch note count " .. found .. " on request " .. seen)
end)
"#,
    )
    .unwrap();
    let mut request = task();
    request["capabilities"] = json!({"write":true,"exec":false});
    let (out, result) = tree.run(
        request,
        vec![
            call("edit", "write", json!({"path":"marker.txt","content":"v2"})),
            finish("completed", json!(["marker.txt"])),
            finish("completed", json!(["marker.txt"])),
        ],
        &["--config", &config, "--plugin", plugin.to_str().unwrap()],
    );
    assert!(out.status.success(), "{result}");
    assert_eq!(result["status"], "completed");
    assert_eq!(result["usage"]["requests"], 3, "{result}");
}

#[test]
fn resource_level_one_does_not_prefetch() {
    let tree = Tree::new();
    let config = tree.0.join("config.json");
    fs::write(&config, json!({"resource_level":1}).to_string()).unwrap();
    let config = config.to_str().unwrap().to_owned();
    fs::write(tree.0.join("workspace/README.md"), "prefetch-marker-readme\n").unwrap();
    let plugin = tree.0.join("observer.lua");
    fs::write(
        &plugin,
        r#"
local h = hrns
h.on("before_request", function(request)
  for _, message in ipairs(request.messages) do
    assert(not (message.role == "system" and message.content:find("Prefetched small files", 1, true)), "level 1 prefetched")
  end
end)
"#,
    )
    .unwrap();
    let (out, result) = tree.run(
        task(),
        vec![finish("completed", json!([])), finish("completed", json!([]))],
        &["--config", &config, "--plugin", plugin.to_str().unwrap()],
    );
    assert!(out.status.success(), "{result}");
    assert_eq!(result["status"], "completed");
}

#[test]
fn tool_calls_past_the_per_response_limit_are_answered_not_executed() {
    let tree = Tree::new();
    let config = tree.0.join("config.json");
    fs::write(&config, json!({"max_tool_calls":2}).to_string()).unwrap();
    let config = config.to_str().unwrap().to_owned();
    for name in ["a", "b", "c"] {
        fs::write(tree.0.join(format!("workspace/{name}.txt")), format!("content-{name}\n")).unwrap();
    }
    let mut batch = call("r1", "read", json!({"path":"a.txt"}));
    batch["tool_calls"]
        .as_array_mut()
        .unwrap()
        .push(call("r2", "read", json!({"path":"b.txt"}))["tool_calls"][0].clone());
    batch["tool_calls"]
        .as_array_mut()
        .unwrap()
        .push(call("r3", "read", json!({"path":"c.txt"}))["tool_calls"][0].clone());
    let plugin = tree.0.join("observer.lua");
    fs::write(
        &plugin,
        r#"
local h = hrns
local seen = {}
h.on("tool_end", function(event)
  seen[#seen + 1] = event
end)
h.on("before_request", function(request)
  if #seen == 3 then
    assert(not seen[1].is_error and not seen[2].is_error, "executed calls failed")
    assert(seen[3].is_error and seen[3].result:find("tool call limit of 2", 1, true), "third call not limited")
    local last = request.messages[#request.messages]
    assert(last.role == "tool" and last.content:find("not executed", 1, true), "limit answer missing")
  end
end)
"#,
    )
    .unwrap();
    let (out, result) = tree.run(
        task(),
        vec![batch, finish("completed", json!([]))],
        &["--config", &config, "--plugin", plugin.to_str().unwrap()],
    );
    assert!(out.status.success(), "{result}");
    assert_eq!(result["status"], "completed", "{result}");
    assert_eq!(result["usage"]["requests"], 2, "{result}");
}

#[cfg(feature = "standard")]
#[test]
fn parent_selected_history_is_not_exposed_to_ephemeral_children() {
    let tree = Tree::new();
    let config = tree.0.join("recoverable.json");
    fs::write(&config, r#"{"recoverable_compaction":true}"#).unwrap();
    let plugin = tree.0.join("no-history.lua");
    fs::write(&plugin, r#"
assert(host.task_mode)
assert(not host.history_save and not host.history_read and not hrns.tools.history_read)
  assert(not host.history_commit and not host.history_map and not hrns.tools.history_map)
"#).unwrap();
    let presets = ["standard", #[cfg(feature = "full")] "full"];
    for preset in presets {
        let (output, result) = tree.run(task(), vec![finish("partial", json!([]))],
            &["--preset", preset, "--config", config.to_str().unwrap(), "--plugin", plugin.to_str().unwrap()]);
        assert!(output.status.success(), "{result}");
        assert_eq!(result["status"], "partial");
    }
    assert!(!tree.0.join("workspace/.hrns").exists());
}

#[cfg(feature = "standard")]
#[test]
fn an_untracked_file_over_the_byte_limit_does_not_stop_the_worktree_guard() {
    skip_without_task_boundary!();
    // A 140 MB browser log left untracked in the workspace stopped every run with
    // "file exceeds byte limit" before the model was asked anything.
    let tree = Tree::new();
    tree.prepare_native_exec();
    let root = tree.0.join("workspace");
    assert!(Command::new("git").args(["init", "-q"]).current_dir(&root).status().unwrap().success());
    fs::write(root.join("big.log"), vec![b'x'; 17 * 1024 * 1024]).unwrap();
    let mut input = task();
    input["preserve_git_edits"] = json!(true);
    input["capabilities"]["exec"] = json!(true);
    let (output, result) = tree.run(input, vec![
        call("edit", "write", json!({"path":"other","content":"new content"})),
        finish("completed", json!([])),
    ], &["--allow-exec"]);
    assert!(output.status.success(), "{result}");
    assert_eq!(result["status"], "completed", "{result}");
}

#[cfg(feature = "standard")]
#[test]
fn parent_can_require_existing_git_edits_before_task_completion() {
    skip_without_task_boundary!();
    for (path, expected) in [("file", "partial"), ("other", "completed")] {
        let tree = Tree::new();
        tree.prepare_native_exec();
        let root = tree.0.join("workspace");
        assert!(Command::new("git").args(["init", "-q"]).current_dir(&root).status().unwrap().success());
        fs::write(root.join("file"), "existing edit").unwrap();
        let mut input = task();
        input["preserve_git_edits"] = json!(true);
        input["capabilities"]["exec"] = json!(true);
        let (output, result) = tree.run(input, vec![
            call("edit", "write", json!({"path":path,"content":"new content"})),
            finish("completed", json!([])),
        ], &["--allow-exec"]);
        assert!(output.status.success(), "{result}");
        assert_eq!(result["status"], expected, "{result}");
        assert_eq!(result["effects"][0]["changed"], true);
        if expected == "partial" {
            assert_eq!(result["reason_code"], "worktree_unverified");
        } else {
            assert_eq!(fs::read_to_string(root.join("file")).unwrap(), "existing edit");
        }
    }
}

/// A broker that refuses the next request for its token budget ends the task as an honest
/// partial budget stop, not as a worker that produced no outcome (seen on the Pi, 2026-12-10).
#[test]
fn a_broker_budget_refusal_ends_the_task_as_a_partial_budget_stop() {
    use std::io::{BufRead, BufReader, Write};
    use std::process::Stdio;
    let tree = Tree::new();
    fs::write(tree.0.join("task.json"), task().to_string()).unwrap();
    fs::write(tree.0.join("config.json"), json!({"broker_stdio":true,"model":"synthetic",
        "max_requests":2,"http_timeout_secs":2,"max_retries":0}).to_string()).unwrap();
    let mut child = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .arg("--root").arg(tree.0.join("workspace"))
        .arg("--task").arg(tree.0.join("task.json"))
        .arg("--config").arg(tree.0.join("config.json"))
        .stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null())
        .env_remove("HRNS_API_KEY").env_remove("HRNS_API_KEY_FILE").env_remove("HRNS_MODEL").env_remove("HRNS_BASE_URL")
        .spawn().unwrap();
    let mut lines = BufReader::new(child.stdout.take().unwrap()).lines();
    let request: Value = serde_json::from_str(&lines.next().unwrap().unwrap()).unwrap();
    assert_eq!(request["type"], "broker_request");
    let refusal = json!({"type":"broker_response","seq":request["seq"],
        "response":{"error":{"kind":"budget","message":"broker request input exceeds remaining token threshold"}}});
    writeln!(child.stdin.as_mut().unwrap(), "{refusal}").unwrap();
    let result = lines.map_while(|l| l.ok()).filter_map(|l| serde_json::from_str::<Value>(&l).ok())
        .find(|v| v["type"] == "task_result").expect("a task_result frame");
    let _ = child.wait();
    assert_eq!(result["status"], "partial", "{result}");
    assert_ne!(result["reason_code"], "missing_outcome", "{result}");
}
