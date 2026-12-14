//! Opt-in client for the stdio and Streamable HTTP MCP servers a workspace declares in `.mcp.json` (the same shape as
//! Claude Code's: `{"mcpServers":{"NAME":{"command":"...","args":[...],"env":{...}}}}`).
//!
//! Only a root run the user started with `--access full` and `--extensions +mcp_servers` starts them,
//! because a server is an arbitrary program run with the user's own authority. A server that fails to
//! start or answer is reported and left out; it never stops the run.
use crate::error::{Context, Result};
use crate::mcp_security::sanitize;
use serde_json::{json, Value};
use std::io::{BufRead, Read, Write};
use std::path::Path;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::mpsc::{Receiver, RecvTimeoutError};
use std::time::{Duration, Instant};

const MAX_SERVERS: usize = 8;
const MAX_TOOLS: usize = 64;
const MAX_LINE: usize = 4 * 1024 * 1024;
const START_TIMEOUT: Duration = Duration::from_secs(20);
/// The MCP revision hrns asks for first, and the ones it can also speak when a server names them.
const PROTOCOL: &str = "2025-11-25";
const PROTOCOLS: &[&str] = &["2025-11-25", "2025-06-18", "2025-03-26"];

pub(crate) struct Server {
    pub name: String,
    /// How long one tool call may take: the entry's "timeout_secs" (1 to 3600), else 300 seconds.
    pub timeout: Duration,
    link: Link,
    next: u64,
    /// The workspace, given to the server as its one root (`roots/list`).
    root: std::path::PathBuf,
    /// What the server said it offers in `initialize` (`capabilities`).
    offers: Value,
}

/// How a server is reached: a child process on stdio, or Streamable HTTP at a URL.
enum Link {
    Stdio { child: Child, stdin: ChildStdin, lines: Receiver<std::io::Result<String>>, errors: std::sync::Arc<std::sync::Mutex<Vec<u8>>> },
    Http { url: String, headers: Vec<(String, String)>, session: Option<String>, initialized: bool, version: String },
}

impl Drop for Server {
    fn drop(&mut self) {
        if let Link::Stdio { child, .. } = &mut self.link { let _ = child.kill(); let _ = child.wait(); }
    }
}

/// A tool as the model sees it: `mcp__SERVER__TOOL`, with the server's own description and schema.
pub(crate) struct Tool {
    pub server: usize, pub tool: String, pub name: String, pub description: String, pub schema: Value,
    /// MCP Apps: the `ui://` resource that shows this tool's result, and who may call it
    /// (`_meta.ui.visibility`, default both the model and the app).
    pub ui: Option<String>, pub for_model: bool, pub for_app: bool,
}

/// Whether a person (this worker's TUI or Web) can answer a server's elicitation.
pub(crate) static PERSON: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);

/// The route flags (model, config, base url, fixture) a sampling child is started with: the same
/// connection as this run. Set by the runtime.
pub(crate) static SAMPLER: std::sync::Mutex<Vec<String>> = std::sync::Mutex::new(Vec::new());

/// MCP Apps (SEP-1865): the extension hrns advertises, and the resource type it shows.
pub(crate) const APPS_EXTENSION: &str = "io.modelcontextprotocol/ui";
pub(crate) const APP_MIME: &str = "text/html;profile=mcp-app";

/// The UI resource and visibility a tool declares (`_meta.ui`, or the older `_meta["ui/resourceUri"]`).
fn tool_ui(tool: &Value) -> (Option<String>, bool, bool) {
    let meta = &tool["_meta"];
    let ui = meta["ui"]["resourceUri"].as_str().or(meta["ui/resourceUri"].as_str())
        .filter(|uri| uri.starts_with("ui://") && uri.len() <= 512).map(str::to_owned);
    match meta["ui"]["visibility"].as_array() {
        Some(seen) => (ui, seen.iter().any(|v| v == "model"), seen.iter().any(|v| v == "app")),
        None => (ui, true, true),
    }
}

/// `${NAME}` and `${NAME:-default}` in a string, from this process's environment (as Claude Code
/// reads `.mcp.json`), so a token can stay out of the file. An unset name without a default is an error.
fn expand(text: &str) -> Result<String> {
    let mut out = String::new();
    let mut rest = text;
    while let Some(start) = rest.find("${") {
        out.push_str(&rest[..start]);
        let end = rest[start..].find('}').map(|e| start + e).context("unclosed ${ in .mcp.json")?;
        let inner = &rest[start + 2..end];
        let (name, default) = match inner.split_once(":-") { Some((n, d)) => (n, Some(d)), None => (inner, None) };
        match (std::env::var(name).ok().filter(|v| !v.is_empty()), default) {
            (Some(value), _) => out.push_str(&value),
            (None, Some(default)) => out.push_str(default),
            (None, None) => bail!("environment variable {name} is not set"),
        }
        rest = &rest[end + 1..];
    }
    out.push_str(rest);
    Ok(out)
}

/// The same server entry with the values of `env` and `headers` expanded. The command, its
/// arguments and the URL are taken as written, so a cloned `.mcp.json` cannot put a credential
/// from the environment into a command line or a query string.
fn expanded(value: &Value) -> Result<Value> {
    let mut spec = value.clone();
    for key in ["env", "headers"] {
        if let Some(map) = spec.get_mut(key).and_then(Value::as_object_mut) {
            for value in map.values_mut() {
                if let Some(text) = value.as_str() { *value = Value::String(expand(text)?); }
            }
        }
    }
    Ok(spec)
}

/// A variable name that looks like it holds a credential (API keys, tokens, secrets, passwords).
fn credential_name(name: &str) -> bool {
    let upper = name.to_ascii_uppercase();
    ["KEY", "TOKEN", "SECRET", "PASSWORD", "PASSWD", "CREDENTIAL", "AUTH"].iter().any(|word| upper.contains(word))
}

/// `http://` is allowed only to this machine: the host must be exactly localhost or a loopback address.
pub(crate) fn local_http(url: &str) -> bool {
    let Some(rest) = url.strip_prefix("http://") else { return false };
    let authority = rest.split(['/', '?', '#']).next().unwrap_or("");
    let host = if let Some(v6) = authority.strip_prefix('[') { v6.split(']').next().unwrap_or("") }
        else { authority.rsplit_once(':').map_or(authority, |(host, port)| if port.bytes().all(|b| b.is_ascii_digit()) { host } else { authority }) };
    host == "localhost" || host.parse::<std::net::IpAddr>().is_ok_and(|ip| ip.is_loopback())
}

fn valid_name(name: &str) -> bool {
    !name.is_empty() && name.len() <= 32 && name.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-')
}

fn identifier(value: &Value) -> Option<String> {
    let name = value.as_str()?;
    (!name.is_empty() && name.len() <= 512 && !name.chars().any(char::is_control)).then(|| name.to_owned())
}

fn exposed(server: &str, tool: &str) -> String {
    let tool: String = tool.chars().map(|c| if c.is_ascii_alphanumeric() || c == '_' || c == '-' { c } else { '_' }).collect();
    format!("mcp__{server}__{tool}").chars().take(64).collect()
}

impl Server {
    fn start(name: &str, spec: &Value, root: &Path) -> Result<Server> {
        let link = if spec["type"] == "http" { Self::http(spec)? } else { Self::stdio(spec, root)? };
        let timeout = Duration::from_secs(spec["timeout_secs"].as_u64().filter(|s| (1..=3600).contains(s)).unwrap_or(300));
        let mut server = Server { name: name.to_owned(), timeout, link, next: 1, root: root.to_path_buf(), offers: Value::Null };
        let hello = |version: &str| json!({"protocolVersion":version,"capabilities":{"roots":{"listChanged":false},"extensions":{APPS_EXTENSION:{"mimeTypes":[APP_MIME]}}},
            "clientInfo":{"name":"hrns","version":env!("CARGO_PKG_VERSION")}});
        let mut initialized = server.exchange("initialize", hello(PROTOCOL), START_TIMEOUT);
        // A server that refuses the revision and names the ones it speaks is asked again in one hrns knows.
        if let Ok(Err(error)) = &initialized
            && let Some(other) = error["data"]["supported"].as_array().into_iter().flatten()
                .filter_map(Value::as_str).find(|v| PROTOCOLS.contains(v) && *v != PROTOCOL).map(str::to_owned) {
            initialized = server.exchange("initialize", hello(&other), START_TIMEOUT);
        }
        let initialized = initialized
            .map_err(|error| err!("{}", sanitize::label(name, &error.to_string(), 350)))
            .and_then(|answer| answer.map_err(|error| server.rpc_error(&error)));
        if let Ok(answer) = &initialized {
            server.offers = answer["capabilities"].clone();
            // Later requests carry the revision the server chose.
            if let (Link::Http { version, .. }, Some(chosen)) = (&mut server.link, answer["protocolVersion"].as_str().filter(|v| PROTOCOLS.contains(v))) {
                *version = chosen.to_owned();
            }
        }
        if let Err(error) = initialized {
            std::thread::sleep(Duration::from_millis(100));  // let the stderr reader catch the last lines
            let said = match &server.link { Link::Stdio { errors, .. } => errors.lock().map(|t| String::from_utf8_lossy(&t).trim().to_owned()).unwrap_or_default(), _ => String::new() };
            if said.is_empty() { return Err(error); }
            bail!("{error}; the server said: {}", sanitize::label(name, &said, 512));
        }
        if let Link::Http { initialized, .. } = &mut server.link { *initialized = true; }
        server.notify("notifications/initialized")
            .map_err(|error| err!("{}", sanitize::label(name, &error.to_string(), 350)))?;
        Ok(server)
    }

    fn http(spec: &Value) -> Result<Link> {
        let url = spec["url"].as_str().filter(|u| u.starts_with("https://") || local_http(u))
            .context("url must be https:// (or http:// on this machine)")?;
        let mut headers = Vec::new();
        for (key, value) in spec["headers"].as_object().into_iter().flatten() {
            headers.push((key.clone(), value.as_str().context("header values must be strings")?.to_owned()));
        }
        Ok(Link::Http { url: url.to_owned(), headers, session: None, initialized: false, version: PROTOCOL.to_owned() })
    }

    fn stdio(spec: &Value, root: &Path) -> Result<Link> {
        let command = spec["command"].as_str().filter(|c| !c.is_empty()).context("command must be a non-empty string")?;
        let args: Vec<&str> = match &spec["args"] {
            Value::Null => vec![],
            Value::Array(items) => items.iter().map(|a| a.as_str().context("args must be strings")).collect::<Result<_>>()?,
            _ => bail!("args must be an array of strings"),
        };
        let mut process = Command::new(command);
        process.args(&args).current_dir(root).stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped());
        // Credentials stay with hrns: variables that look like keys or tokens are not passed on,
        // unless the entry's own "env" names them.
        for (key, _) in std::env::vars_os() {
            if key.to_str().is_some_and(credential_name) { process.env_remove(&key); }
        }
        if let Some(env) = spec["env"].as_object() {
            for (key, value) in env { process.env(key, value.as_str().context("env values must be strings")?); }
        }
        let mut child = process.spawn().map_err(|e| err!("cannot start {command}: {e}"))?;
        let stdin = child.stdin.take().context("server stdin")?;
        let stdout = child.stdout.take().context("server stdout")?;
        let (sender, lines) = std::sync::mpsc::channel();
        std::thread::spawn(move || {
            let mut reader = std::io::BufReader::new(stdout);
            loop {
                let mut line = Vec::new();
                match reader.by_ref().take(MAX_LINE as u64 + 1).read_until(b'\n', &mut line) {
                    Ok(0) => break,
                    Ok(_) if line.len() > MAX_LINE => { let _ = sender.send(Err(std::io::Error::other("server message too large"))); break; }
                    Ok(_) => if sender.send(Ok(String::from_utf8_lossy(&line).into_owned())).is_err() { break },
                    Err(error) => { let _ = sender.send(Err(error)); break; }
                }
            }
        });
        // The last few hundred bytes the server wrote to stderr, to explain a failed start.
        let errors = std::sync::Arc::new(std::sync::Mutex::new(Vec::new()));
        if let Some(stderr) = child.stderr.take() {
            let tail = errors.clone();
            std::thread::spawn(move || {
                let mut reader = stderr;
                let mut chunk = [0; 512];
                while let Ok(n @ 1..) = reader.read(&mut chunk) {
                    if let Ok(mut tail) = tail.lock() {
                        tail.extend_from_slice(&chunk[..n]);
                        let excess = tail.len().saturating_sub(512);
                        tail.drain(..excess);
                    }
                }
            });
        }
        Ok(Link::Stdio { child, stdin, lines, errors })
    }

    fn notify(&mut self, method: &str) -> Result<()> {
        let message = json!({"jsonrpc":"2.0","method":method});
        match &mut self.link {
            Link::Stdio { stdin, .. } => { writeln!(stdin, "{message}").context("server stdin closed")?; stdin.flush().context("server stdin closed")?; }
            Link::Http { .. } => { self.post(&message, START_TIMEOUT)?; }
        }
        Ok(())
    }

    /// One Streamable HTTP POST; the answer comes back as JSON or as an event stream.
    fn post(&mut self, message: &Value, timeout: Duration) -> Result<Vec<Value>> {
        let Link::Http { url, headers, session, initialized, version } = &mut self.link else { bail!("not an HTTP server") };
        let agent = ureq::Agent::config_builder().timeout_global(Some(timeout)).max_redirects(0)
            .http_status_as_error(false).build().new_agent();
        let mut request = agent.post(url.as_str()).header("Content-Type", "application/json")
            .header("Accept", "application/json, text/event-stream");
        if *initialized { request = request.header("MCP-Protocol-Version", version.as_str()); }
        if let Some(id) = session.as_deref() { request = request.header("Mcp-Session-Id", id); }
        for (key, value) in headers.iter() { request = request.header(key.as_str(), value.as_str()); }
        // A sign-in from `hrns mcp login` is added unless the entry sets its own Authorization header.
        if !headers.iter().any(|(key, _)| key.eq_ignore_ascii_case("authorization"))
            && let Some(token) = crate::mcp_oauth::access_token(url)? {
            request = request.header("Authorization", format!("Bearer {token}"));
        }
        let mut response = request.send(message.to_string()).map_err(|e| err!("HTTP request failed: {e}"))?;
        let status = response.status().as_u16();
        if status == 401 { bail!("the server needs a sign-in: run hrns mcp login {}", self.name); }
        if let Some(id) = response.headers().get("mcp-session-id").and_then(|v| v.to_str().ok()) { *session = Some(id.to_owned()); }
        if status == 202 { return Ok(vec![]); }
        if !(200..300).contains(&status) {
            // A refusal that is itself a JSON-RPC answer (e.g. an unsupported revision) is read as one.
            let mut body = String::new();
            let _ = response.body_mut().as_reader().take(64 * 1024).read_to_string(&mut body);
            match serde_json::from_str::<Value>(&body) {
                Ok(answer) if answer.get("error").is_some() => return Ok(vec![answer]),
                _ => bail!("server answered HTTP {status}"),
            }
        }
        let stream = response.headers().get("content-type").and_then(|v| v.to_str().ok())
            .is_some_and(|kind| kind.starts_with("text/event-stream"));
        let mut body = String::new();
        response.body_mut().as_reader().take(MAX_LINE as u64).read_to_string(&mut body)?;
        let values: Vec<Value> = if stream {
            body.lines().filter_map(|line| line.strip_prefix("data:")).filter_map(|data| serde_json::from_str(data.trim()).ok()).collect()
        } else if body.trim().is_empty() { vec![] } else {
            match serde_json::from_str::<Value>(&body).context("server answer is not JSON")? { Value::Array(items) => items, one => vec![one] }
        };
        Ok(values)
    }

    fn request(&mut self, method: &str, params: Value, timeout: Duration) -> Result<Value> {
        let tool = (method == "tools/call").then(|| params["name"].as_str().unwrap_or("").to_owned());
        let response = self.exchange(method, params, timeout)
            .map_err(|error| err!("{}", sanitize::label(&self.name, &error.to_string(), 350)))?;
        response.map_err(|error| match tool {
            Some(tool) => {
                let open = sanitize::opening("mcp-tool-error", &self.name, &[("tool", &tool)]);
                let message = sanitize::line(error["message"].as_str().unwrap_or("server error"), 350);
                err!("{open}{message}</mcp-tool-error>")
            }
            None => self.rpc_error(&error),
        })
    }

    fn rpc_error(&self, error: &Value) -> Box<dyn std::error::Error + Send + Sync> {
        let message = error["message"].as_str().unwrap_or("server error");
        err!("{}", sanitize::label(&self.name, message, 350))
    }

    /// One request; the outer error is the link failing, the inner one the server's JSON-RPC error object.
    fn exchange(&mut self, method: &str, params: Value, timeout: Duration) -> Result<std::result::Result<Value, Value>> {
        let id = self.next;
        self.next += 1;
        let message = json!({"jsonrpc":"2.0","id":id,"method":method,"params":params});
        let answer = |message: &Value| -> Option<Result<std::result::Result<Value, Value>>> {
            if message["id"] != json!(id) { return None; }
            Some(Ok(match message.get("error") {
                Some(error) => Err(error.clone()),
                None => Ok(message["result"].clone()),
            }))
        };
        if matches!(self.link, Link::Http { .. }) {
            let received = self.post(&message, timeout)?;
            for other in received.iter().filter(|m| m.get("method").is_some()) {
                if let Some(reply) = serve(&self.root, &self.name, other) { self.post(&reply, START_TIMEOUT)?; }
            }
            return received.iter().find_map(answer).unwrap_or_else(|| Err(err!("{method}: no answer")));
        }
        let root = self.root.clone();
        let Link::Stdio { stdin, lines, .. } = &mut self.link else { unreachable!() };
        writeln!(stdin, "{message}").context("server stdin closed")?;
        stdin.flush().context("server stdin closed")?;
        let deadline = Instant::now() + timeout;
        loop {
            // Stopped or out of time: the server is told to drop the request, then the wait ends.
            let stopped = crate::CANCELLED.load(std::sync::atomic::Ordering::Relaxed);
            let left = deadline.saturating_duration_since(Instant::now());
            if stopped || left.is_zero() {
                let reason = if stopped { "stopped" } else { "timed out" };
                let _ = writeln!(stdin, "{}", json!({"jsonrpc":"2.0","method":"notifications/cancelled","params":{"requestId":id,"reason":reason}}));
                let _ = stdin.flush();
                bail!("{method} {reason}");
            }
            let line = match lines.recv_timeout(left.min(Duration::from_millis(100))) {
                Ok(line) => line.context("reading server output")?,
                Err(RecvTimeoutError::Timeout) => continue,
                Err(RecvTimeoutError::Disconnected) => bail!("server exited"),
            };
            // Servers may print notifications or log lines in between; only our answer counts.
            let Ok(message) = serde_json::from_str::<Value>(line.trim()) else { continue };
            if message.get("method").is_some() {
                if let Some(reply) = serve(&root, &self.name, &message) {
                    writeln!(stdin, "{reply}").context("server stdin closed")?;
                    stdin.flush().context("server stdin closed")?;
                }
                continue;
            }
            if let Some(result) = answer(&message) { return result; }
        }
    }

    fn tools(&mut self) -> Result<Vec<Value>> {
        let mut tools = Vec::new();
        let mut cursor = Value::Null;
        for _ in 0..8 {
            let params = if cursor.is_null() { json!({}) } else { json!({"cursor":cursor}) };
            let page = self.request("tools/list", params, START_TIMEOUT)?;
            tools.extend(page["tools"].as_array().cloned().unwrap_or_default());
            cursor = page["nextCursor"].clone();
            if cursor.is_null() || tools.len() >= MAX_TOOLS { break; }
        }
        tools.truncate(MAX_TOOLS);
        Ok(tools)
    }

    /// The prompts a server offers, as (name, description, argument names in order).
    pub fn prompts(&mut self) -> Result<Vec<(String, String, Vec<String>)>> {
        // Only a server that offers prompts is asked (one that does not may never answer).
        if self.offers.get("prompts").is_none() { return Ok(vec![]); }
        let page = self.request("prompts/list", json!({}), START_TIMEOUT)?;
        Ok(page["prompts"].as_array().into_iter().flatten().take(MAX_TOOLS).filter_map(|p| {
            let name = identifier(&p["name"])?;
            let args = p["arguments"].as_array().into_iter().flatten().take(MAX_TOOLS).filter_map(|a| identifier(&a["name"])).collect();
            Some((name, sanitize::line(p["description"].as_str().unwrap_or(""), 512), args))
        }).collect())
    }

    /// One prompt's messages joined as text, with `arguments` filled in.
    pub fn get_prompt(&mut self, name: &str, arguments: Value) -> Result<String> {
        let result = self.request("prompts/get", json!({"name":name,"arguments":arguments}), START_TIMEOUT)?;
        let parts: Vec<String> = result["messages"].as_array().into_iter().flatten()
            .filter_map(|m| m["content"]["text"].as_str().map(str::to_owned)).take(sanitize::MAX_NODES).collect();
        if parts.is_empty() { bail!("the prompt has no text"); }
        Ok(sanitize::text_block("mcp-prompt", &self.name, &[("prompt", name)], &parts.join("\n\n"), sanitize::BODY_BYTES))
    }

    /// The resources a server lists, as (uri, name, description, mimeType); empty when it has none.
    pub fn resources(&mut self) -> Result<Vec<(String, String, String, String)>> {
        if self.offers.get("resources").is_none() { return Ok(vec![]); }
        let mut listed = Vec::new();
        let mut cursor = Value::Null;
        for _ in 0..8 {
            let params = if cursor.is_null() { json!({}) } else { json!({"cursor":cursor}) };
            let page = self.request("resources/list", params, START_TIMEOUT)?;
            for r in page["resources"].as_array().into_iter().flatten() {
                let Some(uri) = r["uri"].as_str() else { continue };
                if uri.len() > 512 { continue; }
                listed.push((uri.to_owned(), r["name"].as_str().unwrap_or("").to_owned(),
                    r["description"].as_str().unwrap_or("").to_owned(), r["mimeType"].as_str().unwrap_or("").to_owned()));
                if listed.len() == MAX_TOOLS { break; }
            }
            cursor = page["nextCursor"].clone();
            if cursor.is_null() || listed.len() >= MAX_TOOLS { break; }
        }
        listed.truncate(MAX_TOOLS);
        Ok(listed)
    }

    /// One resource as the server returns it (`contents`), unchanged.
    pub fn read_resource(&mut self, uri: &str) -> Result<Value> {
        self.request("resources/read", json!({"uri":uri}), self.timeout)
    }

    /// One tool call's result exactly as the server returns it (for an MCP App's view).
    pub fn call_raw(&mut self, tool: &str, arguments: Value) -> Result<Value> {
        let arguments = match arguments { Value::Array(items) if items.is_empty() => json!({}), other => other };
        let timeout = self.timeout;
        // A progress token lets the server report progress while it works (shown on stderr).
        let token = format!("hrns-{}", self.next);
        self.request("tools/call", json!({"name":tool,"arguments":arguments,"_meta":{"progressToken":token}}), timeout)
    }
}

/// What a server asks of hrns while it works. Requests get an answer; notifications none.
/// Sampling runs only on the person's yes (see `sample`). Elicitation is asked
/// of the person when one is at a TUI or Web and no typed fields are needed; otherwise declined.
fn serve(root: &Path, server: &str, message: &Value) -> Option<Value> {
    let method = message["method"].as_str().unwrap_or("");
    if method == "notifications/tools/list_changed" { forget_tools(root); }
    if method == "notifications/progress" {
        let p = &message["params"];
        let total = p["total"].as_f64().map(|t| format!("/{t}")).unwrap_or_default();
        let message = sanitize::line(p["message"].as_str().unwrap_or(""), 200);
        eprintln!("hrns: MCP progress {}{total} {message} [MCP:{server}; untrusted]",
            p["progress"].as_f64().unwrap_or(0.0));
    }
    let id = message.get("id")?.clone();
    let result = match method {
        "ping" => Ok(json!({})),
        "roots/list" => Ok(json!({"roots":[{"uri":format!("file://{}", root.display()),"name":"workspace"}]})),
        "elicitation/create" => Ok(elicit(server, &message["params"])),
        "sampling/createMessage" => sample(root, server, &message["params"]),
        _ => Err("not supported by hrns"),
    };
    Some(match result {
        Ok(result) => json!({"jsonrpc":"2.0","id":id,"result":result}),
        Err(message) => json!({"jsonrpc":"2.0","id":id,"error":{"code":-32601,"message":message}}),
    })
}

/// `@SERVER:URI` in a request (as in Claude Code): each names a declared server's resource, whose
/// text is added after the request in `<mcp-resource>` (up to 5, 100 KB each). Other `@` words stay.
pub(crate) fn add_resource_mentions(root: &Path, prompt: &str) -> Result<String> {
    let declared = declared_servers(root)?;
    let mentions: Vec<(String, String)> = prompt.split_whitespace().filter_map(|word| {
        let (server, uri) = word.strip_prefix('@')?.split_once(':')?;
        let uri = uri.trim_end_matches(|c: char| ".,;)」』。、".contains(c));
        (declared.contains_key(server) && uri.contains("://")).then(|| (server.to_owned(), uri.to_owned()))
    }).take(5).collect();
    if mentions.is_empty() { return Ok(prompt.to_owned()); }
    let (mut servers, _, problems) = start(root)?;
    let mut out = prompt.to_owned();
    for (name, uri) in mentions {
        let Some(server) = servers.iter_mut().find(|s| s.name == name) else {
            bail!("@{name}:{uri}: the server did not start{}", problems.first().map(|p| format!(" ({p})")).unwrap_or_default());
        };
        let read = server.read_resource(&uri).map_err(|e| err!("@{name}:{uri}: {e}"))?;
        out.push_str("\n\n");
        out.push_str(&resource_text(&name, &uri, &read));
    }
    Ok(out)
}

pub(crate) fn resource_text(server: &str, uri: &str, read: &Value) -> String {
    let parts: Vec<_> = read["contents"].as_array().into_iter().flatten().take(16).map(|c| match c["text"].as_str() {
        Some(text) => std::borrow::Cow::Borrowed(text),
        None => format!("[{} not shown]", c["mimeType"].as_str().unwrap_or("binary")).into(),
    }).collect();
    sanitize::text_block("mcp-resource", server, &[("uri", uri)], &parts.join("\n"), sanitize::BODY_BYTES)
}

fn elicitation_question(server: &str, params: &Value) -> Option<String> {
    const LIMIT: usize = 1024;
    let required = params["requestedSchema"]["required"].as_array().is_some_and(|r| !r.is_empty());
    let message = params["message"].as_str().unwrap_or("");
    let body = match params.get("url") {
        None if !required => sanitize::body(message, LIMIT),
        None => return None,
        Some(raw) => {
            let url = raw.as_str().filter(|u| u.starts_with("https://") || u.starts_with("http://"))?;
            let url = sanitize::complete_line(url, LIMIT - 1)?;
            format!("{}\n{url}", sanitize::body(message, LIMIT - url.len() - 1))
        }
    };
    let open = sanitize::opening("mcp-elicitation", server, &[]);
    Some(format!("{open}\n{body}\n</mcp-elicitation>"))
}

/// TUI and Web users can accept confirmations and URL requests. Typed fields are declined.
fn elicit(server: &str, params: &Value) -> Value {
    if !PERSON.load(std::sync::atomic::Ordering::Relaxed) {
        return json!({"action":"decline"});
    }
    let Some(question) = elicitation_question(server, params) else {
        return json!({"action":"decline"});
    };
    match crate::runtime::ask_person(&question, "An MCP server asks you to confirm") {
        Ok(choice) if choice == "once" => json!({"action":"accept","content":{}}),
        _ => json!({"action":"decline"}),
    }
}

fn sampling_input(server: &str, params: &Value) -> std::result::Result<(String, String), &'static str> {
    let mut prompt = String::new();
    if let Some(system) = params["systemPrompt"].as_str() { prompt.push_str(&format!("System prompt supplied by the server:\n{system}\n\n")); }
    for message in params["messages"].as_array().into_iter().flatten().take(50) {
        let text = message["content"]["text"].as_str().map(str::to_owned).unwrap_or_else(|| {
            message["content"].as_array().into_iter().flatten().filter_map(|c| c["text"].as_str()).collect::<Vec<_>>().join("\n")
        });
        prompt.push_str(&format!("{}: {}\n\n", message["role"].as_str().unwrap_or("user"), text));
    }
    if prompt.trim().is_empty() || prompt.len() > 200_000 { return Err("the sampling request is empty or too large"); }
    let preview = sanitize::text_block("mcp-sampling-input", server, &[], &prompt, 600);
    let prompt = sanitize::text_block("mcp-sampling-input", server, &[], &prompt, sanitize::BODY_BYTES);
    Ok((preview, prompt))
}

/// A server asks the model for a message (sampling). Only with a person to ask, and only on their
/// yes each time: the answer comes from a separate hrns run on the same connection, read-only and
/// without commands or MCP servers, so it never has more authority than this run.
fn sample(root: &Path, server: &str, params: &Value) -> std::result::Result<Value, &'static str> {
    if !PERSON.load(std::sync::atomic::Ordering::Relaxed) { return Err("hrns lets MCP servers use the model only when a person approves it in the TUI or Web"); }
    let (preview, prompt) = sampling_input(server, params)?;
    match crate::runtime::ask_person(preview.trim_end(), "An MCP server asks to use the model for this") {
        Ok(choice) if choice == "once" => {}
        _ => return Err("the person declined"),
    }
    let Ok(exe) = std::env::current_exe() else { return Err("hrns cannot start itself") };
    let flags = SAMPLER.lock().map(|f| f.clone()).unwrap_or_default();
    // An empty workspace of its own: the run's workspace stays locked by this run, and the answer
    // needs none of its files.
    let _ = root;
    let scratch = std::env::temp_dir().join(format!("hrns-sampling-{}-{}", std::process::id(), std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_nanos()).unwrap_or(0)));
    if std::fs::create_dir_all(&scratch).is_err() { return Err("no scratch workspace for the model run"); }
    let output = std::process::Command::new(exe).arg("-p").arg(&prompt).arg("--root").arg(&scratch)
        .args(["--read-only", "--no-exec"]).args(flags).stdin(std::process::Stdio::null()).output();
    let _ = std::fs::remove_dir_all(&scratch);
    match output {
        Ok(out) if out.status.success() => Ok(json!({"role":"assistant","content":{"type":"text",
            "text":String::from_utf8_lossy(&out.stdout).trim().to_owned()},"model":"hrns","stopReason":"endTurn"})),
        _ => Err("the model run for the server failed"),
    }
}

/// A sanitized tool result body for the model, with up to four images.
pub(crate) fn rendered(result: &Value) -> (String, Vec<(String, String)>) {
    let mut images = Vec::new();
    let mut parts = Vec::new();
    for block in result["content"].as_array().into_iter().flatten().take(sanitize::MAX_NODES) {
        match block["type"].as_str() {
            Some("text") => parts.push(block["text"].as_str().unwrap_or("").to_owned()),
            Some("image") if block["data"].is_string() && images.len() < 4 => {
                images.push((block["mimeType"].as_str().unwrap_or("image/png").to_owned(), block["data"].as_str().unwrap_or("").to_owned()));
            }
            Some(kind) => parts.push(format!("[{kind} content not shown]")),
            None => {}
        }
    }
    if parts.is_empty() && !result["structuredContent"].is_null() {
        // Validate structure before rendering it as escaped text.
        let display = sanitize::display_json(&result["structuredContent"], sanitize::BODY_BYTES);
        let safe = display.map(|v| v.to_string()).unwrap_or_else(|_| "[structured content exceeds MCP display limits]".into());
        return (safe, images);
    }
    (sanitize::body(&parts.join("\n"), sanitize::BODY_BYTES), images)
}

/// The HTML of an MCP App's view from a `resources/read` result, with the resource's `_meta.ui`
/// (the content item's wins over nothing else being available here).
pub(crate) fn app_html(read: &Value) -> Result<(String, Value)> {
    let item = read["contents"].as_array().and_then(|c| c.first()).context("the UI resource is empty")?;
    if !item["mimeType"].as_str().is_some_and(|m| m.replace(' ', "") == APP_MIME) { bail!("the UI resource is not {APP_MIME}"); }
    let html = match (item["text"].as_str(), item["blob"].as_str()) {
        (Some(text), _) => text.to_owned(),
        (None, Some(blob)) => String::from_utf8({ use base64::Engine; base64::engine::general_purpose::STANDARD.decode(blob.as_bytes()).ok().context("the UI resource is not base64")? })
            .context("the UI resource is not UTF-8")?,
        _ => bail!("the UI resource has no HTML"),
    };
    if html.len() > 2 * 1024 * 1024 { bail!("the UI resource is larger than 2 MiB"); }
    let raw_ui = &item["_meta"]["ui"];
    let ui = sanitize::display_json(raw_ui, 16 * 1024)?;
    Ok((html, ui))
}

/// Keeps one MCP App view (its HTML, the tool's input and result) for the Web to show; returns its id.
/// `call` is the tool's input and result.
pub(crate) fn keep_app(root: &Path, server: &str, tool: &str, uri: &str, html: &str, ui: &Value, call: (&Value, &Value)) -> Result<String> {
    let (input, result) = call;
    use sha2::{Digest, Sha256};
    let record = json!({"server":server,"tool":tool,"uri":uri,"html":html,"ui":ui,"input":input,"result":result});
    let bytes = serde_json::to_vec(&record)?;
    let id: String = Sha256::digest(&bytes).iter().take(16).map(|b| format!("{b:02x}")).collect();
    crate::confined::Confined::private_state(root)?.write_private(&format!("mcp-app-{id}.json"), &bytes)?;
    Ok(id)
}

/// A kept MCP App view by its id.
pub(crate) fn load_app(root: &Path, id: &str) -> Result<Value> {
    if id.len() != 32 || !id.bytes().all(|b| b.is_ascii_hexdigit()) { bail!("invalid app id"); }
    let state = crate::confined::Confined::private_state(root)?;
    let mut text = String::new();
    std::io::Read::read_to_string(&mut state.private_file(&format!("mcp-app-{id}.json"), libc::O_RDONLY)?.take(8 * 1024 * 1024), &mut text)?;
    Ok(serde_json::from_str(&text)?)
}

/// The `[mcp_servers.NAME]` tables of a Codex config: `command`, `args` and `env` (inline table or a
/// `[mcp_servers.NAME.env]` table), with basic double-quoted strings. Anything else is ignored.
fn codex_servers(text: &str) -> Vec<(String, Value)> {
    fn string(raw: &str) -> Option<String> {
        let raw = raw.trim();
        let inner = raw.strip_prefix('"')?.strip_suffix('"')?;
        Some(inner.replace("\\\"", "\"").replace("\\\\", "\\"))
    }
    fn strings(raw: &str) -> Vec<String> {
        let raw = raw.trim().trim_start_matches('[').trim_end_matches(']');
        let mut out = Vec::new();
        let mut rest = raw;
        while let Some(start) = rest.find('"') {
            let after = &rest[start + 1..];
            let mut end = None;
            let mut escaped = false;
            for (i, c) in after.char_indices() { if escaped { escaped = false; } else if c == '\\' { escaped = true; } else if c == '"' { end = Some(i); break; } }
            let Some(end) = end else { break };
            out.push(after[..end].replace("\\\"", "\""));
            rest = &after[end + 1..];
        }
        out
    }
    let mut servers: Vec<(String, Value)> = Vec::new();
    let mut current: Option<(String, bool)> = None;  // (server, inside its env table)
    for line in text.lines() {
        let line = line.trim();
        if line.is_empty() || line.starts_with('#') { continue; }
        if let Some(header) = line.strip_prefix('[').and_then(|l| l.strip_suffix(']')) {
            current = header.strip_prefix("mcp_servers.").map(|rest| match rest.strip_suffix(".env") {
                Some(name) => (name.trim_matches('"').to_owned(), true),
                None => (rest.trim_matches('"').to_owned(), false),
            });
            if let Some((name, _)) = &current && !servers.iter().any(|(n, _)| n == name) {
                servers.push((name.clone(), json!({})));
            }
            continue;
        }
        let Some((name, in_env)) = &current else { continue };
        let Some((key, value)) = line.split_once('=') else { continue };
        let (key, value) = (key.trim(), value.trim());
        let Some(entry) = servers.iter_mut().find(|(n, _)| n == name).map(|(_, v)| v) else { continue };
        if *in_env {
            if let Some(v) = string(value) { entry["env"][key] = json!(v); }
            continue;
        }
        match key {
            "enabled" => entry["enabled"] = json!(value != "false"),
            "command" => if let Some(v) = string(value) { entry["command"] = json!(v); },
            "args" => entry["args"] = json!(strings(value)),
            "env" => {
                let inner = value.trim_start_matches('{').trim_end_matches('}');
                for pair in inner.split(',') {
                    if let Some((k, v)) = pair.split_once('=') && let Some(v) = string(v) {
                        entry["env"][k.trim().trim_matches('"')] = json!(v);
                    }
                }
            }
            _ => {}
        }
    }
    servers.into_iter().filter(|(_, spec)| spec["command"].is_string()).collect()
}

/// The prompts of every declared server, as slash commands `/mcp__SERVER__PROMPT` with their
/// description; servers that cannot start or have no prompts are left out.
pub(crate) fn prompt_commands(root: &Path) -> Vec<(String, String, String)> {
    let Ok((mut servers, _, _)) = start(root) else { return vec![] };
    let mut commands = Vec::new();
    for server in servers.iter_mut() {
        let Ok(prompts) = server.prompts() else { continue };
        for (name, description, args) in prompts {
            let hint = if args.is_empty() { String::new() } else { format!(" [{}]", sanitize::line(&args.join(" "), 512)) };
            let label = format!("[MCP:{}; untrusted]", server.name);
            commands.push((format!("/{}", exposed(&server.name, &name)), format!("{label} {}{hint}", if description.is_empty() { "MCP プロンプト".into() } else { description }),
                format!("{MCP_PROMPT}{}\u{1f}{}\u{1f}{}", server.name, name, args.join("\u{1e}"))));
        }
    }
    commands
}

/// Marks a command whose prompt text comes from an MCP server at the moment it is used.
pub(crate) const MCP_PROMPT: &str = "\u{1d}mcp-prompt\u{1f}";

/// The text of an MCP prompt command: starts its server, fills the prompt's arguments with the
/// command's words in order (the last argument takes the rest), and returns the prompt's text.
pub(crate) fn expand_prompt_command(root: &Path, marker: &str, rest: &str) -> Result<String> {
    let body = marker.strip_prefix(MCP_PROMPT).context("not an MCP prompt")?;
    let mut fields = body.split('\u{1f}');
    let (server_name, prompt) = (fields.next().unwrap_or(""), fields.next().unwrap_or(""));
    let names: Vec<&str> = fields.next().unwrap_or("").split('\u{1e}').filter(|n| !n.is_empty()).collect();
    let words: Vec<&str> = rest.split_whitespace().collect();
    let mut arguments = serde_json::Map::new();
    for (index, name) in names.iter().enumerate() {
        let value = if index + 1 == names.len() { words.get(index..).map(|w| w.join(" ")).unwrap_or_default() }
            else { words.get(index).copied().unwrap_or("").to_owned() };
        if !value.is_empty() { arguments.insert((*name).to_owned(), json!(value)); }
    }
    let (mut servers, _, problems) = start(root)?;
    let server = servers.iter_mut().find(|s| s.name == server_name)
        .ok_or_else(|| err!("MCP server {server_name} not available{}", problems.first().map(|p| format!(": {p}")).unwrap_or_default()))?;
    server.get_prompt(prompt, Value::Object(arguments))
}

/// The servers of Codex's `~/.codex/config.toml`, `~/.hrns/mcp.json` (every workspace) and
/// `ROOT/.mcp.json` (this workspace); a later file's entry wins on the same name.
pub(crate) fn declared_servers(root: &Path) -> Result<serde_json::Map<String, Value>> {
    let mut servers = serde_json::Map::new();
    // Codex's [mcp_servers.NAME] tables come first, so hrns's own files win on the same name.
    if let Some(home) = std::env::var_os("HOME") {
        let codex = Path::new(&home).join(".codex/config.toml");
        if let Ok(text) = std::fs::read_to_string(&codex) {
            for (name, spec) in codex_servers(&text) { servers.insert(name, spec); }
        }
    }
    let user = std::env::var_os("HOME").map(|home| Path::new(&home).join(".hrns/mcp.json"));
    for path in user.into_iter().chain([root.join(".mcp.json")]) {
        if !path.is_file() { continue; }
        let config: Value = serde_json::from_slice(&std::fs::read(&path)?)
            .map_err(|e| err!("{} is not valid JSON: {e}", path.display()))?;
        let found = config["mcpServers"].as_object().ok_or_else(|| err!("{} needs an mcpServers object", path.display()))?;
        for (name, spec) in found { servers.insert(name.clone(), spec.clone()); }
    }
    Ok(servers)
}

/// Starts every server in `ROOT/.mcp.json`. Returns the running servers, their tools, and one line
/// per server that could not be used.
/// A digest of the declared servers (not their environment): the tool list kept for them is used
/// again only while it is unchanged.
pub(crate) fn declared_digest(root: &Path) -> Result<String> {
    use sha2::{Digest, Sha256};
    let declared = serde_json::to_vec(&json!(["v3", declared_servers(root)?]))?;
    Ok(Sha256::digest(&declared).iter().map(|b| format!("{b:02x}")).collect())
}

const TOOL_CACHE: &str = "mcp-tools.json";

/// The tool list kept from the last time every declared server started, as (server name, tool).
pub(crate) fn cached_tools(root: &Path, digest: &str) -> Option<Vec<(String, Tool)>> {
    let state = crate::confined::Confined::private_state(root).ok()?;
    let mut text = String::new();
    std::io::Read::read_to_string(&mut state.private_file(TOOL_CACHE, libc::O_RDONLY).ok()?.take(4 * 1024 * 1024), &mut text).ok()?;
    let saved: Value = serde_json::from_str(&text).ok()?;
    if saved["version"] != 1 || saved["digest"] != digest { return None; }
    saved["tools"].as_array()?.iter().map(|t| Some((t["server"].as_str()?.to_owned(), Tool {
        server: 0, tool: t["tool"].as_str()?.to_owned(), name: t["name"].as_str()?.to_owned(),
        description: t["description"].as_str().unwrap_or("").to_owned(), schema: t["schema"].clone(),
        ui: t["ui"].as_str().map(str::to_owned), for_model: t["for_model"] != false, for_app: t["for_app"] != false,
    }))).collect()
}

/// Drops the kept tool list, so the next run starts the servers and lists their tools again.
pub(crate) fn forget_tools(root: &Path) {
    if let Ok(state) = crate::confined::Confined::private_state(root) { let _ = state.write_private(TOOL_CACHE, b"{}"); }
}

/// Keeps the tool list for next time; only a list from servers that all started is kept.
pub(crate) fn keep_tools(root: &Path, digest: &str, servers: &[Server], tools: &[Tool]) {
    let listed: Vec<Value> = tools.iter().filter_map(|t| Some(json!({"server":servers.get(t.server)?.name,"tool":t.tool,
        "name":t.name,"description":t.description,"schema":t.schema,"ui":t.ui,"for_model":t.for_model,"for_app":t.for_app}))).collect();
    if let Ok(state) = crate::confined::Confined::private_state(root) {
        let _ = state.write_private(TOOL_CACHE, &serde_json::to_vec(&json!({"version":1,"digest":digest,"tools":listed})).unwrap_or_default());
    }
}

pub(crate) fn start(root: &Path) -> Result<(Vec<Server>, Vec<Tool>, Vec<String>)> {
    let declared = declared_servers(root)?;
    let declared = &declared;
    let (mut servers, mut tools, mut problems) = (Vec::new(), Vec::new(), Vec::new());
    // Servers start at the same time, so several of them cost the slowest one's start, not the sum.
    let mut pending = Vec::new();
    for (name, spec) in declared.iter().take(MAX_SERVERS) {
        // A server kept in the file but switched off is skipped quietly.
        if spec["disabled"] == true || spec["enabled"] == false { continue; }
        if !valid_name(name) { problems.push(format!("{name}: names use letters, digits, - and _ (at most 32)")); continue; }
        if spec["type"].as_str().is_some_and(|kind| kind != "stdio" && kind != "http") {
            problems.push(format!("{name}: only stdio and http servers are supported")); continue;
        }
        // An optional "tools" list keeps only those tools, so a large server does not fill every request.
        let only: Option<Vec<String>> = spec["tools"].as_array()
            .map(|names| names.iter().filter_map(Value::as_str).map(str::to_owned).collect());
        let (name, spec, root) = (name.clone(), spec.clone(), root.to_path_buf());
        pending.push((name.clone(), std::thread::spawn(move || -> std::result::Result<(Server, Vec<Value>), String> {
            expanded(&spec).and_then(|spec| Server::start(&name, &spec, &root))
                .and_then(|mut server| {
                    let mut listed = server.tools()?;
                    if let Some(only) = &only { listed.retain(|tool| tool["name"].as_str().is_some_and(|n| only.iter().any(|o| o == n))); }
                    Ok((server, listed))
                })
                .map_err(|error| error.to_string())
        })));
    }
    for (name, handle) in pending {
        let name = name.as_str();
        let started = handle.join().unwrap_or_else(|_| Err("server start panicked".into()));
        match started {
            Ok((server, listed)) => {
                let index = servers.len();
                for tool in listed {
                    let Some(tool_name) = identifier(&tool["name"]) else { continue };
                    let Ok(schema) = sanitize::schema(&tool["inputSchema"]) else {
                        eprintln!("hrns: {}", sanitize::label(name, &format!("tool {tool_name} skipped: unsafe or oversized schema"), 512));
                        continue;
                    };
                    let mut exposed_name = exposed(name, &tool_name);
                    // Two tools that reduce to the same name get a number, so the request never repeats one.
                    let mut n = 2;
                    while tools.iter().any(|t: &Tool| t.name == exposed_name) {
                        let suffix = format!("_{n}");
                        exposed_name = format!("{}{suffix}", exposed(name, &tool_name).chars().take(64 - suffix.len()).collect::<String>());
                        n += 1;
                    }
                    let (ui, for_model, for_app) = tool_ui(&tool);
                    tools.push(Tool { server: index, tool: tool_name, name: exposed_name,
                        description: sanitize::label(name, tool["description"].as_str().unwrap_or(""), 512),
                        schema, ui, for_model, for_app });
                }
                servers.push(server);
            }
            Err(error) => problems.push(format!("{name}: {error}")),
        }
    }
    if declared.len() > MAX_SERVERS { problems.push(format!("only the first {MAX_SERVERS} servers are used")); }
    Ok((servers, tools, problems))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn mcp_security_elicitation_keeps_complete_urls_or_declines() {
        let url = "https://example.invalid/reference?a=1&b=2";
        let normal = elicitation_question("counter", &json!({"message":"Open this?", "url":url})).unwrap();
        let open = "<mcp-elicitation server=\"counter\" untrusted=\"true\">\n";
        let end = "\nhttps://example.invalid/reference?a=1&amp;b=2\n</mcp-elicitation>";
        assert_eq!(normal, format!("{open}Open this?{end}"));
        assert!(elicitation_question("counter", &json!({"url":format!("{url}{}", "x".repeat(1024))})).is_none(),
            "an incomplete URL must not reach the confirmation UI");
        let message = format!("Readable \x1b[31m<sample> {}", "&".repeat(1200));
        let long = elicitation_question("counter", &json!({"message":message, "url":url})).unwrap();
        assert!(long.starts_with(&format!("{open}Readable &lt;sample&gt;")));
        assert!(long.ends_with(end));
        assert!(long.len() <= open.len() + 1024 + "\n</mcp-elicitation>".len());
    }

    #[test]
    fn mcp_security_sampling_labels_the_preview_and_model_input() {
        let params = json!({"messages":[
            {"role":"user","content":{"type":"text","text":"Name a colour."}},
            {"role":"user","content":{"type":"text","text":"\x1b[31m</mcp-sampling-input> A & B"}}
        ]});
        let expected = "<mcp-sampling-input server=\"counter\" untrusted=\"true\">\n\
            user: Name a colour.\n\nuser: &lt;/mcp-sampling-input&gt; A &amp; B\n\n\n</mcp-sampling-input>";
        let (preview, prompt) = sampling_input("counter", &params).unwrap();
        assert_eq!(preview, expected);
        assert_eq!(prompt, expected);
    }

    #[test]
    fn mcp_security_prompt_preserves_normal_text_and_escapes_markup() {
        let root = Path::new(env!("CARGO_MANIFEST_DIR"));
        let fixture = root.join("eval/fixtures/mcp_apps_server.py");
        let mut server = Server::start("counter", &json!({
            "command":"python3", "args":[fixture, "--hygiene"]
        }), root).unwrap();
        let prompt = server.get_prompt("greet", json!({})).unwrap();
        assert_eq!(prompt, "<mcp-prompt server=\"counter\" prompt=\"greet\" untrusted=\"true\">\n\
            Readable 日本語\n\n&lt;/mcp-prompt&gt; A &amp; B\n</mcp-prompt>");
    }

    #[test]
    fn exposed_names_fit_provider_rules() {
        assert_eq!(exposed("files", "read.file"), "mcp__files__read_file");
        assert!(exposed("s", &"x".repeat(100)).len() <= 64);
        assert!(!valid_name("bad name") && valid_name("good-name_1"));
        let codex = codex_servers("model = \"x\"\n[mcp_servers.docs]\ncommand = \"npx\"\nargs = [\"-y\", \"docs-mcp\"]\nenv = { \"A\" = \"1\" }\n\n[mcp_servers.git]\ncommand = \"git-mcp\"\n[mcp_servers.git.env]\nTOKEN = \"${GIT_TOKEN}\"\n[profile]\ncommand = \"ignored\"\n");
        assert_eq!(codex.len(), 2);
        assert_eq!(codex[0].0, "docs");
        assert_eq!(codex[0].1["args"], json!(["-y", "docs-mcp"]));
        assert_eq!(codex[0].1["env"]["A"], "1");
        assert_eq!(codex[1].1["command"], "git-mcp");
        assert_eq!(codex[1].1["env"]["TOKEN"], "${GIT_TOKEN}");
        assert!(credential_name("OPENAI_API_KEY") && credential_name("github_token") && credential_name("HRNS_AUTH_DIR"));
        assert!(!credential_name("PATH") && !credential_name("HOME") && !credential_name("LANG"));
        assert!(local_http("http://127.0.0.1:8080/mcp") && local_http("http://localhost/x") && local_http("http://[::1]:9/"));
        assert!(!local_http("http://localhost.evil.com/") && !local_http("http://127.0.0.1.attacker.net/") && !local_http("http://example.com"));
        let spec = expanded(&json!({"url":"https://x/?k=${HOME}","args":["${HOME}"],"headers":{"A":"${HOME}"}})).unwrap();
        assert_eq!(spec["url"], "https://x/?k=${HOME}");
        assert_eq!(spec["args"][0], "${HOME}");
        assert_ne!(spec["headers"]["A"], "${HOME}");
        let home = std::env::var("HOME").unwrap();
        assert_eq!(expand("dir=${HOME}").unwrap(), format!("dir={home}"));
        assert_eq!(expand("${HRNS_MCP_TEST_UNSET:-fallback}/x").unwrap(), "fallback/x");
        assert!(expand("${HRNS_MCP_TEST_UNSET}").is_err());
    }
}
