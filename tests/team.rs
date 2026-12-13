#![cfg(all(feature = "full", feature = "evaluation-compat"))]
//! The orchestrate team: members run at the same time and each one's progress is an `agent` event.
use serde_json::{Value, json};
use std::{fs, os::unix::fs::{DirBuilderExt, PermissionsExt}, path::PathBuf, process::Command};

fn call(id: &str, name: &str, args: Value) -> Value {
    json!({"role":"assistant","tool_calls":[{"id":id,"type":"function","function":{"name":name,"arguments":args.to_string()}}]})
}

struct Dir(PathBuf);
impl Drop for Dir { fn drop(&mut self) { let _ = fs::remove_dir_all(&self.0); } }

#[test]
fn a_team_plans_reviews_and_implements_in_parallel_with_progress_events() {
    let path = PathBuf::from(format!("/tmp/hrns-team-it-{}", std::process::id()));
    let _ = fs::remove_dir_all(&path);
    fs::DirBuilder::new().mode(0o700).create(&path).unwrap();
    let _dir = Dir(path.clone());
    let work = path.join("work");
    fs::create_dir(&work).unwrap();
    assert!(Command::new("git").current_dir(&work).args(["init", "-q"]).status().unwrap().success());
    fs::write(work.join("a.txt"), "old\n").unwrap();
    assert!(Command::new("git").current_dir(&work).args(["add", "a.txt"]).status().unwrap().success());
    assert!(Command::new("git").current_dir(&work).args(["-c", "user.name=f", "-c", "user.email=f@localhost", "commit", "-qm", "base"])
        .status().unwrap().success());
    let script = |name: &str, body: &str| {
        let file = path.join(name);
        fs::write(&file, body).unwrap();
        fs::set_permissions(&file, fs::Permissions::from_mode(0o700)).unwrap();
    };
    // Codex: `exec -s MODE ... -o FILE -`; implementers write their file, then take a second.
    script("codex", r#"#!/bin/sh
mode="$3"; out=""
while [ $# -gt 0 ]; do [ "$1" = "-o" ] && out="$2"; shift; done
prompt="$(cat)"
echo "working on it" >&2
if [ "$mode" = "workspace-write" ]; then
  case "$prompt" in
    *"task A"*) echo new > a.txt ;;
    *"task B"*) echo new > b.txt ;;
  esac
  sleep 1
  printf 'done\n' > "$out"
else
  printf 'plan: task A owns a.txt, task B owns b.txt\n' > "$out"
fi
"#);
    script("claude", "#!/bin/sh\ncat >/dev/null\nprintf 'looks right\\nVERDICT: PASS\\n'\n");
    let config = path.join("config.json");
    fs::write(&config, json!({"team":[
        {"name":"planner","role":"plan","harness":"codex","model":"gpt-6.2-sol"},
        {"name":"reviewer","role":"review","harness":"claude","model":"claude-fable-5-2"},
        {"name":"builder","role":"implement","harness":"codex","model":"gpt-6.2-sol","effort":"low","service_tier":"fast"}
    ]}).to_string()).unwrap();
    let fixture = path.join("fixture.json");
    fs::write(&fixture, json!([
        call("p","team",json!({"tasks":[{"member":"planner","prompt":"plan the change"}]})),
        call("r","team",json!({"tasks":[{"member":"reviewer","prompt":"review the plan"}]})),
        call("i","team",json!({"tasks":[
            {"member":"builder","title":"A","prompt":"task A","paths":["a.txt"]},
            {"member":"builder","title":"B","prompt":"task B","paths":["b.txt"]}]})),
        {"role":"assistant","content":"team finished"}
    ]).to_string()).unwrap();
    let started = std::time::Instant::now();
    let output = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .args(["--preset", "full", "--access", "full", "--model", "claude-opus-5-5", "--extensions", "+orchestrate", "--json", "--root"])
        .arg(&work).arg("--config").arg(&config).arg("--fixture").arg(&fixture).args(["-p", "go"])
        .env("HOME", &path).env("PATH", format!("{}:/usr/bin:/bin", path.display()))
        .output().unwrap();
    let elapsed = started.elapsed();
    assert!(output.status.success(), "{}", String::from_utf8_lossy(&output.stderr));
    let events: Vec<Value> = String::from_utf8(output.stdout).unwrap().lines()
        .filter_map(|line| serde_json::from_str::<Value>(line).ok()).map(|v| v["event"].clone())
        .filter(|e| e["type"] == "agent").collect();
    for member in ["planner", "reviewer", "builder"] {
        assert!(events.iter().any(|e| e["member"] == member && e["status"] == "running"), "{events:?}");
        assert!(events.iter().any(|e| e["member"] == member && e["status"] == "completed"), "{events:?}");
    }
    assert!(events.iter().any(|e| e["member"] == "reviewer" && e["verdict"] == "pass"), "{events:?}");
    assert!(events.iter().any(|e| e["member"] == "planner" && e["answer"].as_str().unwrap_or("").contains("task A owns")), "{events:?}");
    assert!(events.iter().any(|e| e["title"] == "A") && events.iter().any(|e| e["title"] == "B"), "{events:?}");
    assert_eq!(fs::read_to_string(work.join("a.txt")).unwrap(), "new\n");
    assert_eq!(fs::read_to_string(work.join("b.txt")).unwrap(), "new\n");
    // Two one-second implementers ran at the same time.
    assert!(elapsed.as_secs_f64() < 6.0, "{elapsed:?}");
    let builder_ms: Vec<u64> = events.iter().filter(|e| e["member"] == "builder" && e["status"] == "completed")
        .filter_map(|e| e["elapsed_ms"].as_u64()).collect();
    assert_eq!(builder_ms.len(), 2, "{events:?}");
}
