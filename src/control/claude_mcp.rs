//! Claude subscription route with hrns tools shown to `claude` as native tools.
//!
//! `claude` sees hrns's tools through a small MCP server (`hrns control mcp-bridge`). When the model
//! calls one, the bridge hands the call to the broker over a Unix socket and waits. The broker
//! returns the calls as this request's outcome; hrns runs them for real and sends the results with
//! the next request, which the broker gives back to the waiting bridge so the same `claude` turn
//! continues. A tool call then costs the model a native call instead of a JSON answer wrapping it,
//! and the final answer is written once.

use super::anthropic::{cli_turn_text, continuation_start, item_anchor, response_usage_value, tool_list};
use super::stream::Outcome;
use crate::error::{Context, Result};
use serde_json::{Value, json};
use std::collections::HashMap;
use std::io::{BufRead, BufReader, Write};
use std::os::unix::net::{UnixListener, UnixStream};
use std::path::{Path, PathBuf};
use std::sync::mpsc::{Receiver, RecvTimeoutError, SyncSender, sync_channel};
use std::time::{Duration, Instant};

const SERVER: &str = "hrns";
const PREFIX: &str = "mcp__hrns__";
const LINE_LIMIT: usize = 4 << 20;
/// A tool call waits for hrns to run it; hrns tools and the user decide how long that takes.
const TOOL_WAIT_MS: &str = "86400000";

/// `hrns control mcp-bridge SOCKET TOOLS`: an MCP server on stdio whose tool calls go to the broker.
pub fn bridge(mut args: impl Iterator<Item = String>) -> Result<()> {
    let socket = PathBuf::from(args.next().context("mcp-bridge needs a socket path")?);
    let tools: Value = serde_json::from_slice(&std::fs::read(args.next().context("mcp-bridge needs a tools file")?)?)?;
    let stdin = std::io::stdin();
    let mut out = std::io::stdout();
    for line in stdin.lock().lines() {
        let line = line?;
        let Ok(message) = serde_json::from_str::<Value>(&line) else { continue };
        let Some(id) = message.get("id").cloned() else { continue };
        let result = match message["method"].as_str().unwrap_or("") {
            "initialize" => json!({"protocolVersion": message.pointer("/params/protocolVersion").cloned().unwrap_or(json!("2024-11-05")),
                "capabilities": {"tools": {}}, "serverInfo": {"name": SERVER, "version": env!("CARGO_PKG_VERSION")}}),
            "tools/list" => json!({"tools": tools}),
            "tools/call" => call(&socket, &message["params"]),
            _ => json!({}),
        };
        writeln!(out, "{}", json!({"jsonrpc": "2.0", "id": id, "result": result}))?;
        out.flush()?;
    }
    Ok(())
}

fn call(socket: &Path, params: &Value) -> Value {
    let reply = (|| -> Result<Value> {
        let mut stream = UnixStream::connect(socket)?;
        let request = json!({"id": params.pointer("/_meta/claudecode~1toolUseId").cloned().unwrap_or(Value::Null),
            "name": params["name"], "arguments": params["arguments"]});
        writeln!(stream, "{request}")?;
        let mut line = String::new();
        BufReader::new(stream).read_line(&mut line)?;
        Ok(serde_json::from_str(&line)?)
    })();
    match reply {
        Ok(reply) => json!({"content": [{"type": "text", "text": reply["text"].as_str().unwrap_or("")}],
            "isError": reply["is_error"].as_bool().unwrap_or(false)}),
        Err(error) => json!({"content": [{"type": "text", "text": format!("hrns did not return this result: {error}")}], "isError": true}),
    }
}

struct Call { id: String, stream: UnixStream }

/// A `claude` process with the bridge, kept between requests while its turn waits for results.
pub struct Native {
    child: std::process::Child,
    stdin: std::process::ChildStdin,
    lines: Receiver<std::io::Result<String>>,
    calls: Receiver<Call>,
    dir: PathBuf,
    pub system: String,
    pub model: String,
    pub effort: Option<String>,
    pub seen: Vec<String>,
    pub idle_since: Instant,
    /// Tool calls returned to hrns whose results the next request carries.
    pending: Vec<String>,
    /// Results that arrived before `claude` asked for them; it asks one call at a time.
    results: HashMap<String, (String, bool)>,
    waiting: Vec<Call>,
    /// Usage already reported for requests of the current `claude` turn; the turn's result settles it.
    reported: [u64; 4],
}

impl Drop for Native {
    fn drop(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
        let _ = std::fs::remove_dir_all(&self.dir);
    }
}

fn private_dir() -> Result<PathBuf> {
    use std::os::unix::fs::DirBuilderExt;
    static COUNT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
    let dir = std::env::temp_dir().join(format!("hrns-claude-{}-{}", std::process::id(),
        COUNT.fetch_add(1, std::sync::atomic::Ordering::Relaxed)));
    std::fs::DirBuilder::new().mode(0o700).create(&dir).context("cannot create the Claude tool bridge directory")?;
    Ok(dir)
}

/// The hrns system text for a native session; the tools arrive through MCP.
pub fn system(body: &Value) -> Result<String> {
    let mut system = Vec::new();
    for item in body["input"].as_array().context("input must be an array")? {
        if let Some("system" | "developer") = item["role"].as_str() { system.push(super::anthropic::text_of(&item["content"])); }
    }
    system.push("You are the model for the hrns harness. Its tools are yours to call; they run for real in the user's workspace.".into());
    Ok(system.join("\n\n"))
}

impl Native {
    pub fn spawn(body: &Value, model: &str, effort: Option<&str>, system: &str) -> Result<Native> {
        use std::process::{Command, Stdio};
        let dir = private_dir()?;
        let socket = dir.join("bridge.sock");
        let listener = UnixListener::bind(&socket).context("cannot open the Claude tool bridge")?;
        let tools: Vec<Value> = tool_list(body).into_iter()
            .map(|tool| json!({"name": tool["name"], "description": tool["description"], "inputSchema": tool["parameters"]})).collect();
        std::fs::write(dir.join("tools.json"), serde_json::to_vec(&tools)?)?;
        let exe = std::env::current_exe().context("cannot find the hrns executable for the tool bridge")?;
        let config = json!({"mcpServers": {SERVER: {"command": exe, "args": ["control", "mcp-bridge", socket, dir.join("tools.json")]}}});
        std::fs::write(dir.join("mcp.json"), serde_json::to_vec(&config)?)?;
        let mut command = Command::new("claude");
        if model != "claude-default" { command.args(["--model", model]); }
        let mut child = command
            .args(["-p", "--tools", "", "--mcp-config"]).arg(dir.join("mcp.json"))
            .args(["--strict-mcp-config", "--allowedTools", "mcp__hrns", "--setting-sources", "", "--disable-slash-commands",
                "--no-session-persistence", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
                "--system-prompt", system])
            .args(effort.map(|effort| ["--effort", effort]).into_iter().flatten())
            .current_dir(std::env::temp_dir()).env_remove("CLAUDECODE").env_remove("GEMINI_API_KEY")
            .env("MCP_TOOL_TIMEOUT", TOOL_WAIT_MS)
            .stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null())
            .spawn().context("cannot start the claude command; install Claude Code and sign in")?;
        let stdin = child.stdin.take().context("claude stdin")?;
        let stdout = child.stdout.take().context("claude stdout")?;
        let (sender, lines) = sync_channel(0);
        std::thread::spawn(move || super::anthropic::read_lines(BufReader::new(stdout), sender, LINE_LIMIT));
        let (call_sender, calls) = sync_channel(16);
        std::thread::spawn(move || accept(listener, call_sender));
        Ok(Native { child, stdin, lines, calls, dir, system: system.into(), model: model.into(), effort: effort.map(str::to_string),
            seen: Vec::new(), idle_since: Instant::now(), pending: Vec::new(), results: HashMap::new(), waiting: Vec::new(), reported: [0; 4] })
    }

    pub fn alive(&mut self) -> bool { matches!(self.child.try_wait(), Ok(None)) }
    pub fn waiting_for_results(&self) -> bool { !self.pending.is_empty() }

    /// Sends `items` (the unsent tail of the conversation): tool results go back to the waiting
    /// calls; anything else is a new user message, or is appended to the last result.
    pub fn send(&mut self, items: &[Value]) -> Result<()> {
        if self.pending.is_empty() {
            let (text, images) = cli_turn_text(items)?;
            let mut content = vec![json!({"type": "text", "text": text})];
            content.extend(images);
            writeln!(self.stdin, "{}", json!({"type": "user", "message": {"role": "user", "content": content}}))
                .context("claude command stdin closed")?;
            return Ok(());
        }
        let mut last = None;
        let mut notes = Vec::new();
        for item in items {
            if item["type"] == "function_call_output" {
                let id = item["call_id"].as_str().unwrap_or("").to_string();
                let text = match &item["output"] { Value::String(text) => text.clone(), other => super::anthropic::text_of(other) };
                self.results.insert(id.clone(), (text, false));
                last = Some(id);
            } else {
                let (text, _) = cli_turn_text(std::slice::from_ref(item))?;
                if !text.is_empty() { notes.push(text); }
            }
        }
        if let (Some(id), false) = (&last, notes.is_empty()) && let Some((text, _)) = self.results.get_mut(id) {
            text.push_str("\n\n");
            text.push_str(&notes.join("\n\n"));
        }
        for id in std::mem::take(&mut self.pending) {
            self.results.entry(id).or_insert_with(|| ("hrns returned no result for this call.".into(), true));
        }
        self.answer_waiting()
    }

    fn answer_waiting(&mut self) -> Result<()> {
        let mut still = Vec::new();
        for mut call in std::mem::take(&mut self.waiting) {
            match self.results.remove(&call.id) {
                Some((text, is_error)) => { let _ = writeln!(call.stream, "{}", json!({"text": text, "is_error": is_error})); }
                None => still.push(call),
            }
        }
        self.waiting = still;
        Ok(())
    }

    /// Reads until the model has called tools (and `claude` asks for the first result) or the turn ends.
    pub fn advance(&mut self, body: &Value, timeout: Duration) -> Result<Outcome> {
        let deadline = Instant::now() + timeout;
        let mut text = String::new();
        let mut uses: Vec<Value> = Vec::new();
        let mut usage: HashMap<String, Value> = HashMap::new();
        let mut remaining = LINE_LIMIT * 4;
        loop {
            if crate::controller::stopped() { bail!("claude command stopped"); }
            if Instant::now() >= deadline { bail!("timeout expired"); }
            while let Ok(call) = self.calls.try_recv() { self.waiting.push(call); }
            self.answer_waiting()?;
            if !uses.is_empty() && self.waiting.iter().any(|call| uses.iter().any(|item| item["id"] == call.id.as_str())) {
                self.pending = uses.iter().filter_map(|item| item["id"].as_str().map(str::to_string)).collect();
                return Ok(self.calls_outcome(body, &text, &uses, &usage));
            }
            match self.lines.recv_timeout(Duration::from_millis(20)) {
                Ok(line) => {
                    let line = line.context("claude command output")?;
                    remaining = remaining.checked_sub(line.len()).context("claude turn exceeds bound")?;
                    let Ok(event) = serde_json::from_str::<Value>(&line) else { continue };
                    match event["type"].as_str() {
                        Some("assistant") => {
                            let message = &event["message"];
                            if let Some(id) = message["id"].as_str() { usage.insert(id.into(), message["usage"].clone()); }
                            for block in message["content"].as_array().into_iter().flatten() {
                                match block["type"].as_str() {
                                    Some("text") => { if let Some(t) = block["text"].as_str() { text.push_str(t); } }
                                    Some("tool_use") if block["name"].as_str().is_some_and(|n| n.starts_with(PREFIX)) => uses.push(block.clone()),
                                    _ => {}
                                }
                            }
                        }
                        Some("result") => return self.final_outcome(body, &event),
                        _ => {}
                    }
                }
                Err(RecvTimeoutError::Timeout) => {}
                Err(RecvTimeoutError::Disconnected) => bail!("claude command ended"),
            }
        }
    }

    fn calls_outcome(&mut self, body: &Value, text: &str, uses: &[Value], usage: &HashMap<String, Value>) -> Outcome {
        let mut sum = [0u64; 4];
        for value in usage.values() {
            for (slot, key) in sum.iter_mut().zip(["input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens"]) {
                *slot += value[key].as_u64().unwrap_or(0);
            }
        }
        for (total, part) in self.reported.iter_mut().zip(sum) { *total += part; }
        let mut output = Vec::new();
        if !text.is_empty() {
            output.push(json!({"type":"message","role":"assistant","status":"completed","content":[{"type":"output_text","text":text}]}));
        }
        let tools = super::anthropic::tool_spaces(body);
        for item in uses {
            let name = item["name"].as_str().unwrap_or("").trim_start_matches(PREFIX).to_string();
            let mut call = json!({"type":"function_call","status":"completed","call_id":item["id"],"name":name,
                "arguments":item["input"].to_string()});
            if let Some(space) = tools.get(&name) { call["namespace"] = space.clone(); }
            output.push(call);
        }
        Outcome::Completed(json!({"status":"completed","model":body["model"],"output":output,"usage":usage_value(sum)}))
    }

    fn final_outcome(&mut self, body: &Value, event: &Value) -> Result<Outcome> {
        let reported = std::mem::take(&mut self.reported);
        if event["is_error"].as_bool() != Some(false) {
            return super::anthropic::cli_outcome(event, body, "native");
        }
        let total = &event["usage"];
        let mut rest = [0u64; 4];
        for ((slot, key), done) in rest.iter_mut().zip(["input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens"]).zip(reported) {
            *slot = total[key].as_u64().unwrap_or(0).saturating_sub(done);
        }
        let mut output = Vec::new();
        if let Some(text) = event["result"].as_str().filter(|text| !text.is_empty()) {
            output.push(json!({"type":"message","role":"assistant","status":"completed","content":[{"type":"output_text","text":text}]}));
        }
        let model = event["modelUsage"].as_object().and_then(|m| m.keys().next().cloned()).map_or_else(|| body["model"].clone(), Value::String);
        Ok(Outcome::Completed(json!({"status":"completed","model":model,"output":output,"usage":usage_value(rest)})))
    }
}

fn usage_value([input, read, write, output]: [u64; 4]) -> Value {
    response_usage_value(&json!({"input_tokens": input, "cache_read_input_tokens": read,
        "cache_creation_input_tokens": write, "output_tokens": output}))
}

fn accept(listener: UnixListener, sender: SyncSender<Call>) {
    for stream in listener.incoming() {
        let Ok(stream) = stream else { break };
        let Ok(reader) = stream.try_clone() else { continue };
        let mut line = String::new();
        if BufReader::new(reader).take_line(&mut line).is_err() { continue; }
        let Ok(request) = serde_json::from_str::<Value>(&line) else { continue };
        let id = request["id"].as_str().unwrap_or("").to_string();
        if sender.send(Call { id, stream }).is_err() { break; }
    }
}

trait TakeLine { fn take_line(&mut self, line: &mut String) -> std::io::Result<usize>; }
impl<R: BufRead> TakeLine for R {
    fn take_line(&mut self, line: &mut String) -> std::io::Result<usize> {
        use std::io::Read;
        self.take(LINE_LIMIT as u64).read_line(line)
    }
}

static SESSIONS: std::sync::Mutex<Vec<Native>> = std::sync::Mutex::new(Vec::new());
const IDLE: Duration = Duration::from_secs(600);
const MAX: usize = 16;

pub fn end_sessions() { if let Ok(mut pool) = SESSIONS.lock() { pool.clear(); } }

/// One request through a native session: continue a kept one when `input` extends what it has seen.
pub fn complete(body: &Value, timeout: Duration) -> Result<Outcome> {
    let input = body["input"].as_array().context("input must be an array")?;
    let system = system(body)?;
    let model = body["model"].as_str().context("model missing")?;
    let effort = body.pointer("/reasoning/effort").and_then(Value::as_str);
    let kept = SESSIONS.lock().ok().and_then(|mut pool| {
        pool.retain_mut(|session| session.alive() && (session.waiting_for_results() || session.idle_since.elapsed() < IDLE));
        let found = pool.iter().position(|s| s.system == system && s.model == model && s.effort.as_deref() == effort
            && continuation_start(&s.seen, input).is_some())?;
        let session = pool.swap_remove(found);
        let start = continuation_start(&session.seen, input)?;
        Some((session, start))
    });
    let (mut session, start) = match kept {
        Some(found) => found,
        None => (Native::spawn(body, model, effort, &system)?, 0),
    };
    session.send(&input[start..])?;
    let outcome = session.advance(body, timeout)?;
    if let Outcome::Completed(done) = &outcome {
        session.seen = input.iter().chain(done["output"].as_array().into_iter().flatten()).filter_map(item_anchor).collect();
        session.idle_since = Instant::now();
        if let Ok(mut pool) = SESSIONS.lock() {
            if pool.len() >= MAX { pool.remove(0); }
            pool.push(session);
        }
    }
    Ok(outcome)
}
