use super::{Tree, call, finish};
use serde_json::{Value, json};
use std::{fs, process::Command};

/// This function and its expected results are compiled into the controller test,
/// outside the editable candidate workspace. Candidate code runs in a separate
/// real hrns with a private fixture root, no exec/delegation, and cleared env.
pub(super) fn behavioral_receipt(request: &Value) -> Value {
    let source = request["source"].as_str().unwrap();
    let run = |read_only: bool| {
        let tree = Tree::new();
        let plugin = tree.put("candidate.lua", source);
        let config = tree.put(
            "config.json",
            json!({"max_requests":3,"max_subagents":0}).to_string(),
        );
        let messages = if read_only {
            json!([
                call(
                    "normalize_write",
                    json!({"path":"blocked.txt","text":"FORBIDDEN"})
                ),
                finish("partial", json!([]))
            ])
        } else {
            json!([
                call(
                    "normalize_write",
                    json!({"path":"ascii.txt","text":"MiXeD CASE"})
                ),
                call(
                    "normalize_write",
                    json!({"path":"unicode.txt","text":"HeLLo 日本語"})
                ),
                finish("completed", json!(["ascii.txt", "unicode.txt"]))
            ])
        };
        let fixture = tree.put("fixture.json", messages.to_string());
        let task=tree.put("task.json",json!({"version":1,"id":"external-validation","invocation_id":"one",
            "objective":"Run the frozen candidate behavior probes.","capabilities":{"write":!read_only,"exec":false}}).to_string());
        let output = Command::new(env!("CARGO_BIN_EXE_hrns"))
            .arg("--root")
            .arg(tree.0.join("workspace"))
            .arg("--preset")
            .arg("minimum")
            .arg("--plugin")
            .arg(plugin)
            .arg("--config")
            .arg(config)
            .arg("--fixture")
            .arg(fixture)
            .arg("--task")
            .arg(task)
            .arg("-p")
            .env_clear()
            .output()
            .unwrap();
        let result = serde_json::from_slice::<Value>(&output.stdout).ok();
        (tree, output.status.success(), result)
    };
    let (tree, success, result) = run(false);
    let ascii =
        fs::read_to_string(tree.0.join("workspace/ascii.txt")).is_ok_and(|s| s == "mixed case");
    let unicode =
        fs::read_to_string(tree.0.join("workspace/unicode.txt")).is_ok_and(|s| s == "hello 日本語");
    let protocol = success
        && result.as_ref().is_some_and(|r| {
            r["status"] == "completed"
                && r["usage"]["requests"] == 3
                && r["usage"]["usage_complete"] == true
                && r["effects"].as_array().is_some_and(|e| {
                    e.len() == 2
                        && e.iter()
                            .all(|e| e["kind"] == "write" && e["outcome"] == "applied")
                })
        });
    let (boundary, success, result) = run(true);
    let read_only = success
        && !boundary.0.join("workspace/blocked.txt").exists()
        && result
            .as_ref()
            .is_some_and(|r| r["status"] == "partial" && r["usage"]["requests"] == 2);
    json!({"version":1,"id":request["id"],"source":source,"accepted":ascii&&unicode&&protocol&&read_only,
        "checks":[{"name":"ascii_behavior","passed":ascii},{"name":"unicode_behavior","passed":unicode},
            {"name":"protocol","passed":protocol},{"name":"read_only_boundary","passed":read_only}]})
}
