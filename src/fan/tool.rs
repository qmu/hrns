//! The `fan` tool: the model writes a worker and hrns runs it as `hrns fan` on this machine, inside the workspace.
//! The run goes under `.hrns/fan/` so its records outlive the tool output, which shows only a bounded part of them.
use crate::error::{Context, Result};
use serde_json::{Value, json};
use std::path::Path;
use std::process::Stdio;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Duration;
use std::io::Read;

/// What of all records reaches the model: their full text stays in results.jsonl.
const SHOWN: usize = 48 * 1024;

/// `broker` is the parent broker socket with the options the fan passes to it.
pub fn run(root: &Path, model: &str, base_url: &str, request: &Value, broker: Option<(&Path, &Value)>, cancelled: &AtomicBool, started: &mut bool) -> Result<(Value, Value)> {
    if let Some((_, broker_options)) = broker {super::broker_options::parse(broker_options,model)?;}
    let root = root.canonicalize()?;
    let worker = request["worker"].as_str().filter(|source| !source.trim().is_empty()).context("fan needs a worker")?;
    // A syntax failure has made no inference request and can be repaired by the parent.
    super::node::vm(8 * 1024 * 1024)?.load(worker).into_function()?;
    let stamp = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |time| time.as_nanos());
    let base = root.join(".hrns/fan");
    std::fs::create_dir_all(&base)?;
    let work = base.join(format!("{stamp}"));
    std::fs::create_dir(&work)?;
    std::fs::write(work.join("worker.lua"), worker)?;
    let out = work.join("run");
    let number = |key: &str, default: u64, most: u64| request[key].as_u64().unwrap_or(default).clamp(1, most).to_string();
    let mut command = crate::spawn::control()?;
    command.args(["fan", "--access", "hermetic", "--worker", &work.join("worker.lua").to_string_lossy(), "--root", &root.to_string_lossy(),
        "--out", &out.to_string_lossy(), "--model", model, "--retries", "0",
        "--nodes", &format!("local:{}", number("width", 32, 256)),
        "--max-jobs", &number("max_jobs", 1000, 10_000), "--deadline", &number("deadline_s", 600, 3600),
        "--http", request["http"].as_str().unwrap_or("none"), "--allow-write"]);
    if let Some(jobs) = request["jobs"].as_array() {
        let lines: String = jobs.iter().map(|job| format!("{job}\n")).collect();
        std::fs::write(work.join("jobs.jsonl"), lines)?;
        command.args(["--jobs", &work.join("jobs.jsonl").to_string_lossy()]);
    } else {
        command.args(["--args", &request["args"].as_object().map_or_else(|| "{}".into(), |args| Value::Object(args.clone()).to_string())]);
    }
    for (key, flag) in [("max_model_calls", "--max-model-calls"), ("max_tokens", "--max-tokens"), ("agent_parallel", "--agent-parallel")] {
        if let Some(value) = request[key].as_u64() { command.args([flag, &value.to_string()]); }
    }
    if request["allow_agents"] == true { command.arg("--allow-agents"); }
    if let Some((socket, broker_options)) = broker { command.arg("--broker-socket").arg(socket).arg("--broker-options").arg(broker_options.to_string()); }
    if !(model.starts_with("claude-") || model.starts_with("gpt-") || model.starts_with("fixture:")) {
        command.env("HRNS_BASE_URL", base_url);
    }
    let stderr = std::fs::File::create(work.join("stderr.txt"))?;
    // The Full owner can disappear without running this function's cancellation path.
    // Reuse the native parent watchdog so its fan cannot continue indefinitely.
    command.env("HRNS_PARENT_PID",std::process::id().to_string());
    let mut child = command.stdin(Stdio::null()).stdout(Stdio::piped()).stderr(stderr).spawn().context("cannot start hrns fan")?;
    *started = true;
    // The worker cannot write this pipe. Never settle budgets from workspace files.
    let stdout = child.stdout.take().context("fan stdout")?;
    let receipt = std::thread::spawn(move || {
        let mut bytes = Vec::new();
        stdout.take(64 * 1024 + 1).read_to_end(&mut bytes).ok()?;
        if bytes.len() > 64 * 1024 { return None; }
        serde_json::from_slice::<Value>(&bytes).ok()
    });
    let status = loop {
        if let Some(status) = child.try_wait()? { break Some(status); }
        if cancelled.load(Ordering::Relaxed) { let _ = child.kill(); let _ = child.wait(); break None; }
        std::thread::sleep(Duration::from_millis(20));
    };
    let relative = out.strip_prefix(&root).map(|path| path.to_string_lossy().into_owned()).unwrap_or_default();
    let summary = receipt.join().ok().flatten().unwrap_or(Value::Null);
    let children=&summary["agent_usage_observed"];
    let children_exited=request["allow_agents"]!=true || children["attempts"].as_u64().zip(children["exits_observed"].as_u64()).is_some_and(|(a,b)|a==b && summary["agent_successful_exits"].as_u64()==Some(a));
    let native_drained=status.as_ref().is_some_and(|s|s.success()) && summary.is_object() && children_exited;
    let usage = json!({"requests":summary["requests"],"tokens":summary["tokens"],"complete":summary["usage_complete"] == true,"native_run_drained":native_drained});
    if summary.is_null() {
        let error = std::fs::read_to_string(work.join("stderr.txt")).unwrap_or_default();
        let tail: String = error.chars().rev().take(2000).collect::<Vec<_>>().into_iter().rev().collect();
        return Ok((json!({"ok":false,"cancelled":status.is_none(),"error":if tail.is_empty() { "the fan ended without a summary".into() } else { tail }}), usage));
    }
    let records: Vec<Value> = std::fs::read_to_string(out.join("results.jsonl")).unwrap_or_default().lines()
        .filter_map(|line| serde_json::from_str(line).ok()).collect();
    let each = (SHOWN / records.len().max(1)).max(160);
    let mut shown = Vec::new();
    let mut used = 0;
    for record in &records {
        let mut text = json!({"id":record["id"],"ok":record["ok"],"role":record["input"]["role"],"parent":record["parent"],
            "output":record["output"],"error":record["error"]}).to_string();
        if text.len() > each { let mut cut = each; while !text.is_char_boundary(cut) { cut -= 1; } text.truncate(cut); text.push('…'); }
        used += text.len();
        if used > SHOWN { shown.push(Value::String(format!("[{} more records in {relative}/results.jsonl]", records.len() - shown.len()))); break; }
        shown.push(serde_json::from_str(&text).unwrap_or(Value::String(text)));
    }
    let report = std::fs::read_to_string(out.join("report.md")).ok().map(|text| text.chars().take(8000).collect::<String>());
    Ok((json!({"ok":status.is_some_and(|status| status.success()) && summary["failed"] == 0,"out":relative,"summary":{"jobs":summary["jobs"],"passed":summary["passed"],"failed":summary["failed"],
        "elapsed_ms":summary["elapsed_ms"],"model_calls":summary["model_calls"],"requests":summary["requests"],"tokens":summary["tokens"],
        "usage_complete":summary["usage_complete"],"agent_usage_observed":summary["agent_usage_observed"],"agent_successful_exits":summary["agent_successful_exits"],
        "report_error":summary["report_error"]},"report":report,"records":shown}), usage))
}
