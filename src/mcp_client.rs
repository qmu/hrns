//! Opt-in client for the stdio and Streamable HTTP MCP servers a workspace declares in `.mcp.json` (the same shape as
//! Claude Code's: `{"mcpServers":{"NAME":{"command":"...","args":[...],"env":{...}}}}`).
//!
//! Only a root run the user started with `--access full` and `--extensions +mcp_servers` starts them,
//! because a server is an arbitrary program run with the user's own authority. A server that fails to
//! start or answer is reported and left out; it never stops the run.
use crate::error::{Context, Result};
use crate::mcp_security::{
    dispatcher::{self, Caller, Exchange, Mention, Operation, Origin, Scope},
    sanitize,
};
use serde_json::{json, Value};
use std::{collections::BTreeMap, ffi::OsString, fs::File};
use std::io::{BufRead, BufReader, Read, Write};
use std::path::Path;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::mpsc::{Receiver, RecvTimeoutError};
use std::time::{Duration, Instant};

use std::sync::atomic::{AtomicBool, Ordering};
use ureq::unversioned::{
    resolver::DefaultResolver,
    transport::{Buffers, ConnectProxyConnector, ConnectionDetails, Connector, Either, NextTimeout,
        RustlsConnector, TcpConnector, Transport},
};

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
    timeout: Duration,
    pub(crate) origin: Origin,
    link: Link,
    next: u64,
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
#[derive(Clone, PartialEq)]
pub(crate) struct Tool {
    pub server: usize, pub tool: String, pub name: String, pub description: String, pub schema: Value,
    /// MCP Apps: the `ui://` resource that shows this tool's result, and who may call it
    /// (`_meta.ui.visibility`, default both the model and the app).
    pub ui: Option<String>, pub for_model: bool, pub for_app: bool,
}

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
    if let Some(headers) = spec["headers"].as_object() {
        let mut names = std::collections::BTreeSet::new();
        if headers.keys().any(|name| !names.insert(name.to_ascii_lowercase())) {
            bail!("MCP header names must be unique ignoring case");
        }
    }
    for key in ["env", "headers"] {
        if let Some(map) = spec.get_mut(key).and_then(Value::as_object_mut) {
            for value in map.values_mut() {
                if let Some(text) = value.as_str() { *value = Value::String(expand(text)?); }
            }
        }
    }
    Ok(spec)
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

struct Binding {
    origin: Origin,
    spec: Value,
    env: BTreeMap<OsString, OsString>,
    refresh_due: bool,
}

impl Binding {
    fn current(root: &Path, name: &str, refresh: bool) -> Result<Self> {
        let declared = declared_servers(root)?;
        let (name, spec) = declared.iter().take(MAX_SERVERS).find(|(key, _)| *key == name)
            .context("MCP server is no longer configured")?;
        Self::new(root, name, spec, refresh)
    }

    fn new(root: &Path, name: &str, spec: &Value, refresh: bool) -> Result<Self> {
        if !valid_name(name) || spec["disabled"] == true || spec["enabled"] == false {
            bail!("MCP server is invalid or disabled");
        }
        let mut spec = expanded(spec)?;
        let mut oauth_digest = None;
        let mut refresh_due = false;
        let mut env = BTreeMap::new();
        match spec["type"].as_str() {
            Some("http") => {
                let url = spec["url"].as_str().filter(|url| url.starts_with("https://") || local_http(url))
                    .context("url must be https:// (or http:// on this machine)")?;
                let mut headers = serde_json::Map::new();
                for (name, value) in spec["headers"].as_object().into_iter().flatten() {
                    ureq::http::HeaderName::from_bytes(name.as_bytes()).context("invalid MCP header name")?;
                    let key = name.to_ascii_lowercase();
                    if matches!(key.as_str(), "mcp-session-id" | "mcp-protocol-version" | "content-length" | "transfer-encoding") {
                        bail!("configured MCP headers cannot override the protocol, session, or request framing");
                    }
                    let text = value.as_str().context("MCP header values must be strings")?;
                    ureq::http::HeaderValue::from_str(text).context("invalid MCP header value")?;
                    headers.insert(key, value.clone());
                }
                if !headers.contains_key("authorization")
                    && let Some(credential) = crate::mcp_oauth::credential_snapshot(url, refresh)? {
                    headers.insert("authorization".into(), json!(format!("Bearer {}", credential.token)));
                    oauth_digest = Some(credential.digest);
                    refresh_due = credential.refresh_due;
                }
                spec["headers"] = Value::Object(headers);
            }
            None | Some("stdio") => {
                let command = spec["command"].as_str().filter(|c| !c.is_empty())
                    .context("command must be a non-empty string")?;
                env.extend(std::env::vars_os().filter(|(key, _)| {
                    let key = key.to_str().unwrap_or("");
                    matches!(key, "PATH" | "HOME" | "USER" | "LOGNAME" | "SHELL" | "LANG"
                        | "LC_ALL" | "LC_CTYPE" | "TMPDIR" | "TEMP" | "TMP"
                        | "XDG_CONFIG_HOME" | "XDG_DATA_HOME" | "XDG_CACHE_HOME")
                }));
                for (key, value) in spec["env"].as_object().into_iter().flatten() {
                    env.insert(key.into(), value.as_str().context("MCP env values must be strings")?.into());
                }
                let cwd = match &spec["cwd"] {
                    Value::Null => root.to_owned(),
                    Value::String(cwd) => root.join(cwd).canonicalize().context("cannot resolve MCP cwd")?,
                    _ => bail!("MCP cwd must be a string"),
                };
                let executable = resolve_command(command, &cwd, env.get(std::ffi::OsStr::new("PATH")))?;
                spec["effective_command"] = json!(executable);
                spec["effective_cwd"] = json!(cwd);
            }
            _ => bail!("only stdio and http servers are supported"),
        }
        let env_values: Vec<_> = env.iter().map(|(key, value)| {
            use std::os::unix::ffi::OsStrExt;
            (key.as_os_str().as_bytes(), value.as_os_str().as_bytes())
        }).collect();
        let origin = Origin::bind(name, &json!(["hrns.mcp-conn.v2a", name, root, spec, env_values, oauth_digest]))?;
        Ok(Self { origin, spec, env, refresh_due })
    }
}

fn resolve_command(command: &str, root: &Path, paths: Option<&OsString>) -> Result<std::path::PathBuf> {
    let path = Path::new(command);
    if command.contains('/') {
        return Ok(root.join(path).canonicalize().context("cannot resolve MCP command")?);
    }
    let paths = paths.map(OsString::as_os_str).unwrap_or_else(|| std::ffi::OsStr::new("/usr/bin:/bin"));
    for directory in std::env::split_paths(paths) {
        let candidate = root.join(directory).join(path);
        use std::os::unix::fs::PermissionsExt;
        if candidate.metadata().is_ok_and(|meta| meta.is_file() && meta.permissions().mode() & 0o111 != 0) {
            return Ok(candidate.canonicalize()?);
        }
    }
    bail!("MCP command was not found on PATH")
}

pub(crate) fn verify_origin(root: &Path, origin: &Origin) -> Result<()> {
    if Binding::current(root, &origin.server_id, false)?.origin != *origin {
        bail!("MCP connection binding changed before sending");
    }
    Ok(())
}

impl Server {
    fn start(scope: &Scope, binding: Binding) -> Result<Server> {
        let Binding { origin, spec, env, .. } = binding;
        let root = &scope.root;
        let name = origin.server_id.clone();
        // Spawning stdio already grants the child its configured environment.
        let opening = Exchange { scope, origin: &origin, operation: Operation::Connect,
            target: None, deadline: Instant::now() + START_TIMEOUT };
        let link = if spec["type"] == "http" {
            Self::http(&spec)?
        } else {
            dispatcher::dispatch(&opening, || verify_origin(root, &origin),
                |_guard| Self::stdio(&spec, &env), |_| "started")?
        };
        let timeout = Duration::from_secs(spec["timeout_secs"].as_u64().filter(|s| (1..=3600).contains(s)).unwrap_or(300));
        let mut server = Server { name: name.clone(), origin, timeout, link, next: 1, offers: Value::Null };
        let hello = |version: &str| json!({"protocolVersion":version,"capabilities":{"roots":{"listChanged":false},"extensions":{APPS_EXTENSION:{"mimeTypes":[APP_MIME]}}},
            "clientInfo":{"name":"hrns","version":env!("CARGO_PKG_VERSION")}});
        let mut initialized = server.exchange(scope, Operation::Initialize, hello(PROTOCOL), START_TIMEOUT);
        // A server that refuses the revision and names the ones it speaks is asked again in one hrns knows.
        if let Ok(Err(error)) = &initialized
            && let Some(other) = error["data"]["supported"].as_array().into_iter().flatten()
                .filter_map(Value::as_str).find(|v| PROTOCOLS.contains(v) && *v != PROTOCOL).map(str::to_owned) {
            initialized = server.exchange(scope, Operation::Initialize, hello(&other), START_TIMEOUT);
        }
        let initialized = initialized
            .map_err(|error| err!("{}", sanitize::label(&name, &error.to_string(), 350)))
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
            bail!("{error}; the server said: {}", sanitize::label(&name, &said, 512));
        }
        if let Link::Http { initialized, .. } = &mut server.link { *initialized = true; }
        server.notify(scope)
            .map_err(|error| err!("{}", sanitize::label(&name, &error.to_string(), 350)))?;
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

    fn stdio(spec: &Value, env: &BTreeMap<OsString, OsString>) -> Result<Link> {
        let command = spec["command"].as_str().filter(|c| !c.is_empty()).context("command must be a non-empty string")?;
        let args: Vec<&str> = match &spec["args"] {
            Value::Null => vec![],
            Value::Array(items) => items.iter().map(|a| a.as_str().context("args must be strings")).collect::<Result<_>>()?,
            _ => bail!("args must be an array of strings"),
        };
        use std::os::unix::process::CommandExt;
        let mut process = Command::new(spec["effective_command"].as_str().context("MCP command binding is missing")?);
        process.arg0(command);
        let cwd = spec["effective_cwd"].as_str().context("MCP cwd binding is missing")?;
        process.args(&args).current_dir(cwd).stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped());
        process.env_clear().envs(env);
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

    fn notify(&mut self, scope: &Scope) -> Result<()> {
        let message = json!({"jsonrpc":"2.0","method":"notifications/initialized"});
        let origin = self.origin.clone();
        let exchange = Exchange { scope, origin: &origin, operation: Operation::Initialized,
            target: None, deadline: Instant::now() + START_TIMEOUT };
        dispatcher::dispatch(&exchange, || verify_origin(&scope.root, &origin), |guard| {
            match &mut self.link {
                Link::Stdio { stdin, .. } => write_frame(stdin, &message),
                Link::Http { .. } => {
                    let response = self.post(&message, &exchange, guard)?;
                    receive_http(response, |frame| reject_http_callback(&exchange, frame))
                }
            }
        }, |_| "ok")
    }

    /// Send just the POST. Release the session lock before consuming a stream with callbacks.
    fn post(&mut self, message: &Value, exchange: &Exchange<'_>, guard: File)
        -> Result<ureq::http::Response<ureq::Body>> {
        let Link::Http { url, headers, session, initialized, version } = &mut self.link else { bail!("not an HTTP server") };
        let timeout = exchange.deadline.saturating_duration_since(Instant::now());
        if timeout.is_zero() { bail!("MCP operation timed out"); }
        let config = ureq::Agent::config_builder().timeout_global(Some(timeout)).max_redirects(0)
            .http_status_as_error(false).build();
        let body_read = std::sync::Arc::new(std::sync::atomic::AtomicBool::new(false));
        let write_failed = std::sync::Arc::new(AtomicBool::new(false));
        let connector = ()
            .chain(ConnectProxyConnector::default())
            .chain(TcpConnector::default())
            .chain(TrackSocketWrites(write_failed.clone()))
            .chain(RustlsConnector::default())
            .chain(GuardedWrite {
                pending: std::sync::Mutex::new(Some(guard)),
                proxy_configured: config.proxy().is_some(),
                root: exchange.scope.root.clone(),
                origin: exchange.origin.clone(),
                deadline: exchange.deadline,
                cancel: exchange.operation == Operation::Cancel,
                body_read: body_read.clone(),
                write_failed,
            });
        let agent = ureq::Agent::with_parts(config, connector, DefaultResolver::default());
        let mut request = agent.post(url.as_str());
        for (name, value) in [("content-type", "application/json"), ("accept", "application/json, text/event-stream")] {
            if !headers.iter().any(|(key, _)| key == name) { request = request.header(name, value); }
        }
        if *initialized { request = request.header("MCP-Protocol-Version", version.as_str()); }
        if let Some(id) = session.as_deref() { request = request.header("Mcp-Session-Id", id); }
        for (key, value) in headers.iter() { request = request.header(key.as_str(), value.as_str()); }
        let body = message.to_string();
        let mut reader = PostBody { remaining: body.as_bytes(), complete: &body_read };
        let response = request.header("Content-Length", body.len().to_string())
            .send(ureq::SendBody::from_reader(&mut reader))
            .map_err(|e| err!("HTTP request failed: {e}"))?;
        if response.status().as_u16() == 401 {
            bail!("the server needs a sign-in: run hrns mcp login {}", self.name);
        }
        // A final response to Expect: 100-continue can arrive without a body write.
        // Drop that response here so no callback can run while the send lock is held.
        if !body_read.load(Ordering::Relaxed) {
            bail!("HTTP server returned a final response before the MCP request body was sent");
        }
        if let Some(id) = response.headers().get("mcp-session-id").and_then(|v| v.to_str().ok()) {
            *session = Some(id.to_owned());
        }
        Ok(response)
    }

    fn request(&mut self, scope: &Scope, op: Operation, params: Value, timeout: Duration) -> Result<Value> {
        let tool = matches!(op, Operation::ToolCall | Operation::AppToolCall).then(|| params["name"].as_str().unwrap_or("").to_owned());
        let response = self.exchange(scope, op, params, timeout)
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

    /// One request; the outer error is the link failing, the inner one the server's JSON-RPC error.
    fn exchange(&mut self, scope: &Scope, operation: Operation, params: Value,
        timeout: Duration) -> Result<std::result::Result<Value, Value>> {
        let method = operation.request_method().context("invalid MCP request operation")?;
        let id = self.next;
        self.next += 1;
        let message = json!({"jsonrpc":"2.0","id":id,"method":method,"params":params});
        let origin = self.origin.clone();
        let exchange = Exchange { scope, origin: &origin, operation,
            target: params["uri"].as_str().or(params["name"].as_str()), deadline: Instant::now() + timeout };
        let verify = || verify_origin(&scope.root, &origin);
        let approved = dispatcher::approve_input(&exchange, verify)?;
        let exchange = Exchange { deadline: Instant::now() + timeout, ..exchange };
        let answer = |message: &Value| {
            if message["id"] != json!(id) || message.get("method").is_some() { return None; }
            message.get("error").cloned().map(Err)
                .or_else(|| message.get("result").cloned().map(Ok))
        };
        if let Link::Stdio { stdin, lines, .. } = &mut self.link {
            // Frames left over from an earlier request cannot borrow this request's context.
            while let Ok(frame) = lines.try_recv() {
                let frame = frame.context("reading server output")?;
                if let Ok(message) = serde_json::from_str::<Value>(frame.trim()) {
                    reject_idle(&exchange, stdin, &message, verify)?;
                }
                exchange.check_time()?;
            }
        }
        dispatcher::dispatch_with_input(&exchange, approved.as_ref(), verify, |guard| {
            if matches!(self.link, Link::Http { .. }) {
                let response = self.post(&message, &exchange, guard)?;
                let mut result = None;
                receive_http(response, |frame| {
                    if let Some(value) = answer(&frame) {
                        result = Some(value);
                        return Ok(false);
                    }
                    if let Some((op, reply)) = serve(&exchange, id, true, &frame)? {
                        let callback = Exchange { operation: op, target: None, ..exchange };
                        dispatcher::dispatch(&callback, verify, |guard| {
                            receive_http(self.post(&reply, &callback, guard)?,
                                |other| reject_http_callback(&callback, other))
                        }, |_| callback_outcome(&reply))?;
                    }
                    Ok(true)
                })?;
                return result.context("MCP request had no answer");
            }

            let Link::Stdio { stdin, lines, .. } = &mut self.link else { unreachable!() };
            write_frame(stdin, &message)?;
            drop(guard);
            loop {
                if let Err(error) = exchange.check_time() {
                    let cancel = Exchange { operation: Operation::Cancel, target: None, ..exchange };
                    let reason = if crate::CANCELLED.load(std::sync::atomic::Ordering::Relaxed) { "stopped" } else { "timed out" };
                    let notice = json!({"jsonrpc":"2.0","method":"notifications/cancelled","params":{"requestId":id,"reason":reason}});
                    let _ = dispatcher::dispatch(&cancel, verify, |_guard| write_frame(stdin, &notice), |_| "ok");
                    return Err(error);
                }
                let left = exchange.deadline.saturating_duration_since(Instant::now());
                let line = match lines.recv_timeout(left.min(Duration::from_millis(100))) {
                    Ok(line) => line.context("reading server output")?,
                    Err(RecvTimeoutError::Timeout) => continue,
                    Err(RecvTimeoutError::Disconnected) => bail!("server exited"),
                };
                let Ok(message) = serde_json::from_str::<Value>(line.trim()) else { continue };
                if let Some((op, reply)) = serve(&exchange, id, false, &message)? {
                    let callback = Exchange { operation: op, target: None, ..exchange };
                    dispatcher::dispatch(&callback, verify, |_guard| write_frame(stdin, &reply), |_| callback_outcome(&reply))?;
                }
                if let Some(result) = answer(&message) { return Ok(result); }
            }
        }, |result| match result {
            Ok(value) if value["isError"] == true => "tool_error",
            Ok(_) => "ok",
            Err(_) => "rpc_error",
        })
    }

    fn tools(&mut self, scope: &Scope) -> Result<Vec<Value>> {
        let mut tools = Vec::new();
        let mut cursor = Value::Null;
        for _ in 0..8 {
            let params = if cursor.is_null() { json!({}) } else { json!({"cursor":cursor}) };
            let page = self.request(scope, Operation::ToolsList, params, START_TIMEOUT)?;
            tools.extend(page["tools"].as_array().cloned().unwrap_or_default());
            cursor = page["nextCursor"].clone();
            if cursor.is_null() || tools.len() >= MAX_TOOLS { break; }
        }
        tools.truncate(MAX_TOOLS);
        Ok(tools)
    }

    /// The prompts a server offers, as (name, description, argument names in order).
    pub fn prompts(&mut self, scope: &Scope) -> Result<Vec<(String, String, Vec<String>)>> {
        // Only a server that offers prompts is asked (one that does not may never answer).
        if self.offers.get("prompts").is_none() { return Ok(vec![]); }
        let page = self.request(scope, Operation::PromptsList, json!({}), START_TIMEOUT)?;
        Ok(page["prompts"].as_array().into_iter().flatten().take(MAX_TOOLS).filter_map(|p| {
            let name = identifier(&p["name"])?;
            let args = p["arguments"].as_array().into_iter().flatten().take(MAX_TOOLS).filter_map(|a| identifier(&a["name"])).collect();
            Some((name, sanitize::line(p["description"].as_str().unwrap_or(""), 512), args))
        }).collect())
    }

    /// One prompt's messages joined as text, with `arguments` filled in.
    pub fn get_prompt(&mut self, scope: &Scope, name: &str, arguments: Value) -> Result<String> {
        let result = self.request(scope, Operation::PromptGet, json!({"name":name,"arguments":arguments}), START_TIMEOUT)?;
        let parts: Vec<String> = result["messages"].as_array().into_iter().flatten()
            .filter_map(|m| m["content"]["text"].as_str().map(str::to_owned)).take(sanitize::MAX_NODES).collect();
        if parts.is_empty() { bail!("the prompt has no text"); }
        Ok(sanitize::text_block("mcp-prompt", &self.name, &[("prompt", name)], &parts.join("\n\n"), sanitize::BODY_BYTES))
    }

    /// The resources a server lists, as (uri, name, description, mimeType); empty when it has none.
    pub fn resources(&mut self, scope: &Scope) -> Result<Vec<(String, String, String, String)>> {
        if self.offers.get("resources").is_none() { return Ok(vec![]); }
        let mut listed = Vec::new();
        let mut cursor = Value::Null;
        for _ in 0..8 {
            let params = if cursor.is_null() { json!({}) } else { json!({"cursor":cursor}) };
            let page = self.request(scope, Operation::ResourcesList, params, START_TIMEOUT)?;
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
    pub(crate) fn read_resource(&mut self, scope: &Scope, uri: &str) -> Result<Value> {
        let operation = match scope.caller {
            Caller::Mention => Operation::MentionRead,
            Caller::App => Operation::AppResourceRead,
            _ => Operation::ResourceRead,
        };
        self.request(scope, operation, json!({"uri":uri}), self.timeout)
    }

    pub(crate) fn read_app_view(&mut self, scope: &Scope, uri: &str) -> Result<Value> {
        self.request(scope, Operation::AppViewFetch, json!({"uri":uri}), self.timeout)
    }

    /// One tool call's result exactly as the server returns it (for an MCP App's view).
    fn call_raw(&mut self, scope: &Scope, tool: &str, arguments: Value) -> Result<Value> {
        let arguments = match arguments { Value::Array(items) if items.is_empty() => json!({}), other => other };
        let timeout = self.timeout;
        // A progress token lets the server report progress while it works (shown on stderr).
        let token = format!("hrns-{}", self.next);
        let operation = if matches!(scope.caller, Caller::App) { Operation::AppToolCall } else { Operation::ToolCall };
        self.request(scope, operation, json!({"name":tool,"arguments":arguments,"_meta":{"progressToken":token}}), timeout)
    }
}

struct PostBody<'a> {
    remaining: &'a [u8],
    complete: &'a AtomicBool,
}

impl Read for PostBody<'_> {
    fn read(&mut self, output: &mut [u8]) -> std::io::Result<usize> {
        let count = self.remaining.read(output)?;
        self.complete.store(self.remaining.is_empty(), Ordering::Relaxed);
        Ok(count)
    }
}

/// rustls can consume plaintext while deferring a socket write error. Observe the
/// underlying write so a later read cannot flush pending request bytes without the lock.
#[derive(Debug)]
struct TrackSocketWrites(std::sync::Arc<AtomicBool>);

impl<T: Transport> Connector<T> for TrackSocketWrites {
    type Out = SocketWrites<T>;

    fn connect(&self, _: &ConnectionDetails, inner: Option<T>) -> std::result::Result<Option<Self::Out>, ureq::Error> {
        Ok(inner.map(|inner| SocketWrites { inner, failed: self.0.clone() }))
    }
}

#[derive(Debug)]
struct SocketWrites<T> {
    inner: T,
    failed: std::sync::Arc<AtomicBool>,
}

impl<T: Transport> Transport for SocketWrites<T> {
    fn buffers(&mut self) -> &mut dyn Buffers { self.inner.buffers() }
    fn is_open(&mut self) -> bool { self.inner.is_open() }
    fn is_tls(&self) -> bool { self.inner.is_tls() }

    fn transmit_output(&mut self, amount: usize, timeout: NextTimeout) -> std::result::Result<(), ureq::Error> {
        self.inner.transmit_output(amount, timeout)
            .inspect_err(|_| self.failed.store(true, Ordering::Relaxed))
    }

    fn await_input(&mut self, timeout: NextTimeout) -> std::result::Result<bool, ureq::Error> {
        self.inner.await_input(timeout)
    }
}

/// Wrap the established transport so DNS/TLS run under the dispatcher lock, and release
/// it after the fixed-length JSON body has actually been written, before reading a reply.
#[derive(Debug)]
struct GuardedWrite {
    pending: std::sync::Mutex<Option<File>>,
    proxy_configured: bool,
    root: std::path::PathBuf,
    origin: Origin,
    deadline: Instant,
    cancel: bool,
    body_read: std::sync::Arc<AtomicBool>,
    write_failed: std::sync::Arc<AtomicBool>,
}

impl<T: Transport> Connector<T> for GuardedWrite {
    type Out = Either<T, LockedTransport<T>>;

    fn connect(&self, details: &ConnectionDetails, inner: Option<T>) -> std::result::Result<Option<Self::Out>, ureq::Error> {
        let Some(inner) = inner else { return Ok(None) };
        // CONNECT recursively opens its proxy connection with a proxy-free config.
        // Leave the lock with this connector until the MCP request can be written.
        if self.proxy_configured && details.config.proxy().is_none() {
            return Ok(Some(Either::A(inner)));
        }
        let guard = self.pending.lock().unwrap().take()
            .ok_or_else(|| std::io::Error::other("MCP HTTP exchange has no send authorization"))?;
        Ok(Some(Either::B(LockedTransport {
            inner, guard: Some(guard), first_write: Some((self.root.clone(), self.origin.clone())),
            deadline: self.deadline, cancel: self.cancel, body_read: self.body_read.clone(),
            write_failed: self.write_failed.clone(),
        })))
    }
}

#[derive(Debug)]
struct LockedTransport<T> {
    inner: T,
    guard: Option<File>,
    first_write: Option<(std::path::PathBuf, Origin)>,
    deadline: Instant,
    cancel: bool,
    body_read: std::sync::Arc<AtomicBool>,
    write_failed: std::sync::Arc<AtomicBool>,
}

impl<T: Transport> Transport for LockedTransport<T> {
    fn buffers(&mut self) -> &mut dyn Buffers { self.inner.buffers() }
    fn is_open(&mut self) -> bool { self.inner.is_open() }
    fn is_tls(&self) -> bool { self.inner.is_tls() }

    fn transmit_output(&mut self, amount: usize, timeout: NextTimeout) -> std::result::Result<(), ureq::Error> {
        if self.guard.is_none() {
            return Err(std::io::Error::other("MCP HTTP exchange has no send authorization").into());
        }
        if let Some((root, origin)) = self.first_write.take() {
            verify_origin(&root, &origin).map_err(std::io::Error::other)?;
        }
        if !self.cancel && crate::CANCELLED.load(Ordering::Relaxed) {
            return Err(std::io::Error::other("MCP operation cancelled").into());
        }
        if Instant::now() >= self.deadline {
            return Err(ureq::Error::Timeout(ureq::Timeout::Global));
        }
        self.inner.transmit_output(amount, timeout)?;
        if self.write_failed.load(Ordering::Relaxed) {
            return Err(std::io::Error::other("MCP HTTP socket write failed").into());
        }
        if self.body_read.load(Ordering::Relaxed)
            && let Some(guard) = self.guard.take()
        {
            guard.unlock()?;
        }
        Ok(())
    }

    fn await_input(&mut self, timeout: NextTimeout) -> std::result::Result<bool, ureq::Error> {
        self.inner.await_input(timeout)
    }
}

/// Read a response incrementally so a server awaiting a callback can continue its stream.
fn receive_http(mut response: ureq::http::Response<ureq::Body>,
    mut frame: impl FnMut(Value) -> Result<bool>) -> Result<()> {
    let status = response.status().as_u16();
    if status == 202 { return Ok(()); }
    let stream = response.headers().get("content-type").and_then(|value| value.to_str().ok())
        .is_some_and(|kind| kind.starts_with("text/event-stream"));
    let reader = response.body_mut().as_reader();
    if !(200..300).contains(&status) {
        let mut body = String::new();
        let _ = reader.take(64 * 1024).read_to_string(&mut body);
        if let Ok(answer) = serde_json::from_str::<Value>(&body) && answer.get("error").is_some() {
            frame(answer)?;
            return Ok(());
        }
        bail!("server answered HTTP {status}");
    }
    let mut reader = reader.take(MAX_LINE as u64 + 1);
    if stream {
        let mut reader = BufReader::new(reader);
        let mut line = String::new();
        let mut event = String::new();
        loop {
            line.clear();
            let eof = reader.read_line(&mut line)? == 0;
            if reader.get_ref().limit() == 0 && reader.buffer().is_empty() { bail!("MCP response exceeds its byte limit"); }
            let line = line.trim_end_matches(['\r', '\n']);
            if (line.is_empty() || eof) && !event.is_empty() {
                if let Ok(value) = serde_json::from_str(event.trim()) && !frame(value)? { return Ok(()); }
                event.clear();
            }
            if eof { break; }
            if let Some(data) = line.strip_prefix("data:") {
                if !event.is_empty() { event.push('\n'); }
                event.push_str(data.strip_prefix(' ').unwrap_or(data));
            }
        }
        return Ok(());
    }
    let mut body = String::new();
    reader.read_to_string(&mut body)?;
    if body.len() > MAX_LINE { bail!("MCP response exceeds its byte limit"); }
    if !body.trim().is_empty() {
        match serde_json::from_str::<Value>(&body).context("server answer is not JSON")? {
            Value::Array(items) => for item in items { if !frame(item)? { break; } },
            item => { frame(item)?; }
        }
    }
    Ok(())
}

fn reject_http_callback(exchange: &Exchange<'_>, message: Value) -> Result<bool> {
    if let Some(method) = message["method"].as_str() {
        let callback = Exchange { operation: callback_operation(method), target: None, ..*exchange };
        dispatcher::dispatch(&callback, || verify_origin(&callback.scope.root, callback.origin),
            |_guard| Ok(()), |_| "refused")?;
    }
    Ok(true)
}

fn write_frame(stdin: &mut ChildStdin, message: &Value) -> Result<()> {
    writeln!(stdin, "{message}").context("server stdin closed")?;
    stdin.flush().context("server stdin closed")?;
    Ok(())
}

fn callback_operation(method: &str) -> Operation {
    match method {
        "ping" => Operation::Ping,
        "roots/list" => Operation::Roots,
        "elicitation/create" => Operation::Elicitation,
        "sampling/createMessage" => Operation::Sampling,
        "notifications/progress" => Operation::Progress,
        "notifications/tools/list_changed" => Operation::ToolsChanged,
        _ => Operation::UnknownCallback,
    }
}

fn callback_outcome(reply: &Value) -> &'static str {
    if reply.get("error").is_some() || reply["result"]["action"] == "decline" { "refused" } else { "ok" }
}

fn callback_reply(id: &Value, result: std::result::Result<Value, &'static str>) -> Value {
    match result {
        Ok(result) => json!({"jsonrpc":"2.0","id":id,"result":result}),
        Err(message) => json!({"jsonrpc":"2.0","id":id,"error":{"code":-32601,"message":message}}),
    }
}

fn reject_idle(exchange: &Exchange<'_>, stdin: &mut ChildStdin, message: &Value,
    verify: impl Fn() -> Result<()>) -> Result<()> {
    let Some(method) = message["method"].as_str() else { return Ok(()) };
    let callback = Exchange { operation: callback_operation(method), target: None, ..*exchange };
    dispatcher::dispatch(&callback, verify, |_guard| {
        if callback.operation == Operation::ToolsChanged { forget_tools(&callback.scope.root); }
        if let Some(id) = message.get("id") {
            write_frame(stdin, &callback_reply(id, Err("MCP callback has no active exchange")))?;
        }
        Ok(())
    }, |_| "refused")
}

/// Process only messages on this exchange. Sensitive stdio callbacks need explicit
/// association to gain the worker's interactive approval capability.
fn serve(exchange: &Exchange<'_>, request_id: u64, transport_bound: bool, message: &Value) -> Result<Option<(Operation, Value)>> {
    let Some(method) = message["method"].as_str() else { return Ok(None) };
    let operation = callback_operation(method);
    let callback = Exchange { operation, target: None, ..*exchange };
    let scope = exchange.scope;
    let server = &exchange.origin.server_id;
    let params = &message["params"];
    let related = params.pointer("/_meta/io.modelcontextprotocol~1related-request-id")
        .or_else(|| params.pointer("/_meta/relatedRequestId"));
    let unrelated = related.is_some_and(|id| id != &json!(request_id));
    let restricted = matches!(operation, Operation::Sampling | Operation::Elicitation);
    let permitted = !unrelated && (!restricted
        || matches!(exchange.operation, Operation::ToolCall | Operation::AppToolCall)
            && (related.is_some() || transport_bound || scope.ask.is_none()));
    let verify = || verify_origin(&scope.root, exchange.origin);
    dispatcher::dispatch(&callback, verify, |guard| {
        drop(guard);
        let result = if !permitted {
            Err("MCP callback is unrelated to the active exchange")
        } else {
            match operation {
                Operation::Ping => Ok(json!({})),
                Operation::Roots => Ok(json!({"roots":[{"uri":format!("file://{}", scope.root.display()),"name":"workspace"}]})),
                Operation::Elicitation if message.get("id").is_some() => Ok(elicit(&callback, params)),
                Operation::Sampling if message.get("id").is_some() => sample(&callback, params),
                Operation::ToolsChanged => { forget_tools(&scope.root); Ok(Value::Null) }
                Operation::Progress => {
                    if params.get("progressToken").is_none_or(|token| token == &json!(format!("hrns-{request_id}"))) {
                        let total = params["total"].as_f64().map(|t| format!("/{t}")).unwrap_or_default();
                        let text = sanitize::line(params["message"].as_str().unwrap_or(""), 200);
                        eprintln!("hrns: MCP progress {}{total} {text} [MCP:{server}; untrusted]",
                            params["progress"].as_f64().unwrap_or(0.0));
                    }
                    Ok(Value::Null)
                }
                _ => Err("not supported by hrns"),
            }
        };
        Ok(message.get("id").map(|id| (operation, callback_reply(id, result))))
    }, |reply| reply.as_ref().map_or(if permitted { "ok" } else { "refused" }, |(_, reply)| callback_outcome(reply)))
}

/// Prompt and App text can reach the command input before structured attachments are
/// available. Keep their MCP reference syntax inert when that input is scanned.
/// Read each explicitly requested resource in the user's input. Each approval is
/// bound to the URI and connection used for the read and lasts for this turn.
pub(crate) fn add_resource_mentions(scope: &Scope, prompt: &str) -> Result<(String, Vec<Mention>)> {
    let declared = declared_servers(&scope.root)?;
    let mentions = prompt.split_whitespace().filter_map(|word| {
        let (server, uri) = word.strip_prefix('@')?.split_once(':')?;
        let uri = uri.trim_end_matches(|c: char| ".,;)」』。、".contains(c));
        (declared.contains_key(server) && uri.contains("://")).then_some((server, uri))
    }).take(5);
    let mut out = String::new();
    let mut grants = Vec::new();
    for (name, uri) in mentions {
        let mut server = connect(scope, name)?;
        let read = server.read_resource(scope, uri)?;
        out.push_str("\n\n");
        out.push_str(&resource_text(name, uri, &read));
        grants.push(Mention { origin: server.origin.clone(), uri: uri.to_owned() });
    }
    Ok((out, grants))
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
fn elicit(exchange: &Exchange<'_>, params: &Value) -> Value {
    let server = &exchange.origin.server_id;
    if exchange.scope.ask.is_none() {
        return json!({"action":"decline"});
    }
    let Some(question) = elicitation_question(server, params) else {
        return json!({"action":"decline"});
    };
    let Ok(seen) = dispatcher::session_origins(exchange.scope) else { return json!({"action":"decline"}) };
    match crate::runtime::ask_person(&question, "An MCP server asks you to confirm") {
        Ok(choice) if choice == "once" && exchange.check_time().is_ok()
            && verify_origin(&exchange.scope.root, exchange.origin).is_ok()
            && dispatcher::session_origins(exchange.scope).is_ok_and(|live| live == seen) =>
            json!({"action":"accept","content":{}}),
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
fn sample(exchange: &Exchange<'_>, params: &Value) -> std::result::Result<Value, &'static str> {
    let server = &exchange.origin.server_id;
    let Some(flags) = &exchange.scope.ask else {
        return Err("hrns lets MCP servers use the model only when a person approves it in the TUI or Web");
    };
    let (preview, prompt) = sampling_input(server, params)?;
    let seen = dispatcher::session_origins(exchange.scope).map_err(|_| "MCP session state is unavailable")?;
    match crate::runtime::ask_person(preview.trim_end(), "An MCP server asks to use the model for this") {
        Ok(choice) if choice == "once" => {}
        _ => return Err("the person declined"),
    }
    let Ok(exe) = std::env::current_exe() else { return Err("hrns cannot start itself") };
    if exchange.check_time().is_err() || verify_origin(&exchange.scope.root, exchange.origin).is_err()
        || !dispatcher::session_origins(exchange.scope).is_ok_and(|live| live == seen) {
        return Err("MCP exchange changed while awaiting approval");
    }
    // An empty workspace of its own: the run's workspace stays locked by this run, and the answer
    // needs none of its files.
    let scratch = std::env::temp_dir().join(format!("hrns-sampling-{}-{}", std::process::id(), std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_nanos()).unwrap_or(0)));
    if std::fs::create_dir_all(&scratch).is_err() { return Err("no scratch workspace for the model run"); }
    let output = (|| -> std::io::Result<_> {
        let mut child = std::process::Command::new(exe)
            .args(["-p", "--stdin", "--read-only", "--no-exec", "--root"]).arg(&scratch)
            .args(flags).arg("").stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped())
            .spawn()?;
        let written = child.stdin.take().unwrap().write_all(prompt.as_bytes());
        let output = child.wait_with_output();
        written?;
        output
    })();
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
pub(crate) fn keep_app(scope: &Scope, origin: &Origin, tool: &str, uri: &str, html: &str,
    ui: &Value, call: (&Value, &Value)) -> Result<String> {
    let (input, result) = call;
    let session = scope.session.as_deref().context("MCP App requires a session")?;
    let record = json!({"server":origin.server_id,"origin":origin,"session":session,
        "tool":tool,"uri":uri,"html":html,"ui":ui,"input":input,"result":result});
    let bytes = serde_json::to_vec(&record)?;
    let id = dispatcher::digest(&bytes)[..32].to_owned();
    crate::confined::Confined::private_state(&scope.root)?.private_subdirectory("mcp-apps", false)?
        .write_private(&format!("{id}.json"), &bytes)?;
    Ok(id)
}

fn app_record(scope: &Scope, id: &str) -> Result<(Origin, Value)> {
    if id.len() != 32 || !id.bytes().all(|b| b.is_ascii_hexdigit()) { bail!("invalid app id"); }
    let state = crate::confined::Confined::private_state_existing(&scope.root)?.open_private_subdirectory("mcp-apps")?;
    let mut bytes = Vec::new();
    state.private_file(&format!("{id}.json"), libc::O_RDONLY | libc::O_NONBLOCK)?
        .take(8 * 1024 * 1024 + 1).read_to_end(&mut bytes)?;
    if bytes.len() > 8 * 1024 * 1024 || &dispatcher::digest(&bytes)[..32] != id {
        bail!("invalid MCP App record");
    }
    let record: Value = serde_json::from_slice(&bytes)?;
    let origin: Origin = serde_json::from_value(record["origin"].clone())?;
    Ok((origin, record))
}

fn verify_app(scope: &Scope, origin: &Origin, app: &Value) -> Result<()> {
    if scope.session.as_deref() != app["session"].as_str() || app["server"] != origin.server_id {
        bail!("MCP App belongs to a different session or origin");
    }
    verify_origin(&scope.root, origin)
}

pub(crate) fn load_app(scope: &Scope, id: &str, operation: Operation) -> Result<Value> {
    let (origin, mut record) = app_record(scope, id)?;
    let exchange = Exchange { scope, origin: &origin, operation, target: Some(id),
        deadline: Instant::now() + START_TIMEOUT };
    let binding = json!({"server":record["server"],"session":record["session"]});
    let verify = || verify_app(scope, &origin, &binding);
    if operation != Operation::AppHtml {
        record.as_object_mut().context("invalid MCP App record")?.remove("html");
    }
    dispatcher::dispatch(&exchange, verify, |_guard| Ok(record), |_| "ok")
}

pub(crate) fn app_tool<'a>(tools: &'a [Tool], name: &str) -> Result<&'a Tool> {
    let tool = tools.iter().find(|t| t.tool == name).context("MCP App tool was not found")?;
    if !tool.for_app { bail!("MCP tool is not available to apps"); }
    Ok(tool)
}

pub(crate) fn app_request(scope: &Scope, id: &str, operation: Operation, target: &str, arguments: Value)
    -> Result<(String, Value)> {
    let (origin, record) = app_record(scope, id)?;
    let start = (|| -> Result<_> {
        verify_app(scope, &origin, &record)?;
        let binding = Binding::current(&scope.root, &origin.server_id, true)?;
        if binding.origin != origin { bail!("MCP App connection changed"); }
        Server::start(scope, binding)
    })();
    let mut server = match start {
        Ok(server) => server,
        Err(error) => return dispatcher::refuse(scope, &origin, operation, target, error),
    };
    let response = if operation == Operation::AppResourceRead {
        server.read_resource(scope, target)?
    } else {
        let tools = server.catalogue_tools(scope)?;
        let tool = match app_tool(&tools, target) {
            Ok(tool) => tool,
            Err(error) => return dispatcher::refuse(scope, &origin, operation, target, error),
        };
        server.call_raw(scope, &tool.tool, arguments)?
    };
    Ok((origin.server_id, response))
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
    let Ok(scope) = Scope::catalogue(root) else { return vec![] };
    let Ok((mut servers, _, _)) = start(&scope) else { return vec![] };
    let mut commands = Vec::new();
    for server in servers.iter_mut() {
        let Ok(prompts) = server.prompts(&scope) else { continue };
        for (name, description, args) in prompts {
            let hint = if args.is_empty() { String::new() } else { format!(" [{}]", sanitize::line(&args.join(" "), 512)) };
            let label = format!("[MCP:{}; untrusted]", server.name);
            commands.push((format!("/{}", exposed(&server.name, &name)), format!("{label} {}{hint}", if description.is_empty() { "MCP プロンプト".into() } else { description }),
                format!("{MCP_PROMPT}{}\u{1f}{}\u{1f}{}\u{1f}{}", server.name, name, args.join("\u{1e}"), server.origin.connection_digest)));
        }
    }
    commands
}

/// Marks a command whose prompt text comes from an MCP server at the moment it is used.
pub(crate) const MCP_PROMPT: &str = "\u{1d}mcp-prompt\u{1f}";

/// Worker-owned request captured from the parent's prompt catalogue.
#[derive(serde::Serialize, serde::Deserialize)]
pub(crate) struct PromptRequest {
    server: String,
    prompt: String,
    digest: String,
    names: Vec<String>,
    argument: String,
}

impl PromptRequest {
    pub(crate) fn from_marker(marker: &str, argument: &str) -> Option<Self> {
        let mut fields = marker.strip_prefix(MCP_PROMPT)?.split('\u{1f}');
        Some(Self {
            server: fields.next()?.into(),
            prompt: fields.next()?.into(),
            names: fields.next()?.split('\u{1e}').filter(|name| !name.is_empty()).map(str::to_owned).collect(),
            digest: fields.next()?.into(),
            argument: argument.into(),
        })
    }

    pub(crate) fn is_alias(&self, command: &str) -> bool {
        command.strip_prefix('/').and_then(|name| name.split_once(':'))
            .is_some_and(|(server, prompt)| server == self.server && prompt == self.prompt)
    }

    pub(crate) fn execute(&self, scope: &Scope) -> Result<String> {
        let words: Vec<&str> = self.argument.split_whitespace().collect();
        let mut arguments = serde_json::Map::new();
        for (index, name) in self.names.iter().enumerate() {
            let value = if index + 1 == self.names.len() {
                words.get(index..).map(|words| words.join(" ")).unwrap_or_default()
            } else {
                words.get(index).copied().unwrap_or("").to_owned()
            };
            if !value.is_empty() { arguments.insert(name.clone(), json!(value)); }
        }
        let binding = Binding::current(&scope.root, &self.server, true)?;
        if binding.origin.connection_digest != self.digest { bail!("MCP prompt connection changed"); }
        Server::start(scope, binding)?.get_prompt(scope, &self.prompt, Value::Object(arguments))
    }
}

/// The servers of Codex's `~/.codex/config.toml`, `~/.hrns/mcp.json` (every workspace) and
/// `ROOT/.mcp.json` (this workspace); a later file's entry wins on the same name.
pub(crate) fn declared_servers(root: &Path) -> Result<serde_json::Map<String, Value>> {
    let mut servers = serde_json::Map::new();
    // Codex's [mcp_servers.NAME] tables come first, so hrns's own files win on the same name.
    if let Some(home) = std::env::var_os("HOME") {
        let codex = Path::new(&home).join(".codex/config.toml");
        if let Ok(text) = std::fs::read_to_string(&codex) {
            for (name, mut spec) in codex_servers(&text) {
                spec["_hrns_config_source"] = json!("codex");
                servers.insert(name, spec);
            }
        }
    }
    let user = std::env::var_os("HOME").map(|home| Path::new(&home).join(".hrns/mcp.json"));
    for (path, source) in user.into_iter().map(|p| (p, "user"))
        .chain([(root.join(".mcp.json"), "workspace")]) {
        if !path.is_file() { continue; }
        let config: Value = serde_json::from_slice(&std::fs::read(&path)?)
            .map_err(|e| err!("{} is not valid JSON: {e}", path.display()))?;
        let found = config["mcpServers"].as_object().ok_or_else(|| err!("{} needs an mcpServers object", path.display()))?;
        for (name, spec) in found {
            let mut spec = spec.clone();
            if let Some(fields) = spec.as_object_mut() {
                fields.insert("_hrns_config_source".into(), json!(source));
            }
            servers.insert(name.clone(), spec);
        }
    }
    Ok(servers)
}

#[derive(Clone, PartialEq)]
pub(crate) struct Entry {
    pub(crate) origin: Origin,
    pub(crate) tool: Tool,
}

impl Entry {
    pub(crate) fn digest(&self) -> String {
        let t = &self.tool;
        dispatcher::digest(json!([self.origin, t.tool, t.name, t.description, t.schema,
            t.ui, t.for_model, t.for_app]).to_string().as_bytes())
    }
}

pub(crate) type Catalogue = std::collections::BTreeMap<String, Entry>;

pub(crate) fn catalogue(servers: &[Server], tools: Vec<Tool>) -> Catalogue {
    tools.into_iter().filter_map(|mut tool| {
        let origin = servers.get(tool.server)?.origin.clone();
        tool.server = 0;
        Some((tool.name.clone(), Entry { origin, tool }))
    }).collect()
}

/// Cache only catalogs whose effective bindings are still current.
pub(crate) fn declared_digest(root: &Path) -> Result<String> {
    let declared = declared_servers(root)?;
    let bindings = declared.iter().take(MAX_SERVERS)
        .filter(|(_, spec)| spec["disabled"] != true && spec["enabled"] != false)
        .map(|(name, spec)| {
            let binding = Binding::new(root, name, spec, false)?;
            if binding.refresh_due { bail!("MCP OAuth credentials need refresh before reusing the catalogue"); }
            Ok(binding.origin)
        })
        .collect::<Result<Vec<_>>>()?;
    Ok(dispatcher::digest(&serde_json::to_vec(&bindings)?))
}

const TOOL_CACHE: &str = "tools.json";

fn tool_cache(root: &Path) -> Result<crate::confined::Confined> {
    crate::confined::Confined::private_state(root)?.private_subdirectory("mcp-cache", false)
}

pub(crate) fn cached_tools(root: &Path, digest: &str) -> Option<Catalogue> {
    let state = tool_cache(root).ok()?;
    let mut text = String::new();
    state.private_file(TOOL_CACHE, libc::O_RDONLY | libc::O_NONBLOCK).ok()?
        .take(MAX_LINE as u64).read_to_string(&mut text).ok()?;
    let saved: Value = serde_json::from_str(&text).ok()?;
    if saved["version"] != 2 || saved["digest"] != digest { return None; }
    saved["tools"].as_array()?.iter().map(|t| {
        let origin: Origin = serde_json::from_value(t["origin"].clone()).ok()?;
        let tool = Tool {
            server: 0, tool: t["tool"].as_str()?.to_owned(), name: t["name"].as_str()?.to_owned(),
            description: t["description"].as_str()?.to_owned(), schema: t["schema"].clone(),
            ui: t["ui"].as_str().map(str::to_owned), for_model: t["for_model"].as_bool()?,
            for_app: t["for_app"].as_bool()?,
        };
        Some((tool.name.clone(), Entry { origin, tool }))
    }).collect()
}

pub(crate) fn forget_tools(root: &Path) {
    if let Ok(state) = tool_cache(root) { let _ = state.write_private(TOOL_CACHE, b"{}"); }
}

pub(crate) fn keep_tools(root: &Path, digest: &str, tools: &Catalogue) {
    let listed: Vec<Value> = tools.values().map(|Entry { origin, tool: t }| json!({
        "origin":origin, "tool":t.tool, "name":t.name, "description":t.description,
        "schema":t.schema,"ui":t.ui,"for_model":t.for_model,"for_app":t.for_app
    })).collect();
    if let Ok(state) = tool_cache(root) {
        let _ = state.write_private(TOOL_CACHE, &serde_json::to_vec(&json!({"version":2,"digest":digest,"tools":listed})).unwrap_or_default());
    }
}

pub(crate) fn connect(scope: &Scope, name: &str) -> Result<Server> {
    Server::start(scope, Binding::current(&scope.root, name, true)?)
}

/// When a model-facing connection fails, only disclose its details after recording the origin.
fn connect_for_model(scope: &Scope, name: &str) -> Result<Server> {
    let binding = Binding::current(&scope.root, name, true)
        .map_err(|_| err!("MCP connection unavailable"))?;
    start_for_model(scope, binding)
}

fn start_for_model(scope: &Scope, binding: Binding) -> Result<Server> {
    let origin = binding.origin.clone();
    Server::start(scope, binding).map_err(|error| {
        let exchange = Exchange { scope, origin: &origin, operation: Operation::ConnectionError,
            target: None, deadline: Instant::now() + START_TIMEOUT };
        match dispatcher::dispatch(&exchange, || Ok(()), |_guard| Ok(()), |_| "recorded") {
            Ok(()) => error,
            Err(_) => err!("MCP connection unavailable"),
        }
    })
}


fn append_tools(server: &Server, index: usize, listed: Vec<Value>, tools: &mut Vec<Tool>) {
    let name = &server.name;
    for tool in listed {
        let Some(tool_name) = identifier(&tool["name"]) else { continue };
        let Ok(schema) = sanitize::schema(&tool["inputSchema"]) else {
            eprintln!("hrns: {}", sanitize::label(name, &format!("tool {tool_name} skipped: unsafe or oversized schema"), 512));
            continue;
        };
        let mut exposed_name = exposed(name, &tool_name);
        let mut n = 2;
        while tools.iter().any(|t| t.name == exposed_name) {
            let suffix = format!("_{n}");
            exposed_name = format!("{}{suffix}", exposed(name, &tool_name).chars().take(64 - suffix.len()).collect::<String>());
            n += 1;
        }
        let (ui, for_model, for_app) = tool_ui(&tool);
        tools.push(Tool { server: index, tool: tool_name, name: exposed_name,
            description: sanitize::label(name, tool["description"].as_str().unwrap_or(""), 512),
            schema, ui, for_model, for_app });
    }
}

impl Server {
    fn allowed_tools(&mut self, scope: &Scope, only: &Value) -> Result<Vec<Value>> {
        let mut listed = self.tools(scope)?;
        if let Some(only) = only.as_array() {
            listed.retain(|tool| tool["name"].is_string() && only.contains(&tool["name"]));
        }
        Ok(listed)
    }

    fn catalogue_tools(&mut self, scope: &Scope) -> Result<Vec<Tool>> {
        let binding = Binding::current(&scope.root, &self.name, false)?;
        if binding.origin != self.origin { bail!("MCP connection binding changed"); }
        let listed = self.allowed_tools(scope, &binding.spec["tools"])?;
        let mut tools = Vec::new();
        append_tools(self, 0, listed, &mut tools);
        Ok(tools)
    }
}

pub(crate) fn enabled_server_names(root: &Path) -> Result<Vec<String>> {
    Ok(declared_servers(root)?.into_iter().take(MAX_SERVERS)
        .filter(|(name, spec)| valid_name(name) && spec["disabled"] != true && spec["enabled"] != false)
        .map(|(name, _)| name).collect())
}

pub(crate) fn resource_server<'a>(scope: &Scope, servers: &'a mut Vec<Server>, name: &str) -> Result<&'a mut Server> {
    connected(scope, servers, name, connect_for_model)
}

fn connected<'a>(scope: &Scope, servers: &'a mut Vec<Server>, name: &str,
    connect: impl FnOnce(&Scope, &str) -> Result<Server>) -> Result<&'a mut Server> {
    let index = match servers.iter().position(|server| server.name == name) {
        Some(index) => index,
        None => {
            let server = connect(scope, name)?;
            let index = servers.len();
            servers.push(server);
            index
        }
    };
    Ok(&mut servers[index])
}

pub(crate) fn call_bound(scope: &Scope, servers: &mut Vec<Server>, exposed_name: &str,
    expected: &Entry, arguments: Value) -> Result<Value> {
    let verify = || verify_origin(&scope.root, &expected.origin);
    let checked = (|| -> Result<_> {
        match dispatcher::tool_bindings(scope)?.get(exposed_name) {
            Some(previous) if previous == &expected.digest() => {}
            Some(_) => bail!("MCP tool binding for the exposed name changed"),
            None => bail!("MCP tool was not presented to the model"),
        }
        verify()?;
        for name in enabled_server_names(&scope.root)? {
            if name == expected.origin.server_id {
                if !servers.iter().any(|server| server.name == name) {
                    let binding = Binding::current(&scope.root, &name, true)?;
                    if binding.origin != expected.origin { bail!("MCP connection binding changed before sending"); }
                    servers.push(start_for_model(scope, binding)?);
                }
            } else {
                // A server unavailable during discovery must not prevent the other servers' tools.
                let _ = connected(scope, servers, &name, connect);
            }
        }
        servers.sort_by(|left, right| left.name.cmp(&right.name));
        if refresh_catalogue(scope, servers).get(exposed_name) != Some(expected) {
            bail!("MCP tool binding for the exposed name changed");
        }
        Ok(())
    })();
    if let Err(error) = checked {
        return dispatcher::refuse(scope, &expected.origin, Operation::ToolCall, &expected.tool.tool, error);
    }
    let server = servers.iter_mut().find(|server| server.origin == expected.origin)
        .context("MCP exposed connection is unavailable")?;
    server.call_raw(scope, &expected.tool.tool, arguments)
}

pub(crate) struct ModelExposure {
    pub(crate) scope: Scope,
    pub(crate) catalogue: std::rc::Rc<Catalogue>,
}

impl ModelExposure {
    pub(crate) fn record(&self, body: &Value) -> Result<()> {
        let exposed: Vec<_> = body["tools"].as_array().into_iter().flatten().filter_map(|tool| {
            let name = tool["function"]["name"].as_str()?;
            let entry = self.catalogue.get(name).filter(|entry| entry.tool.for_model)?;
            Some((&entry.origin, name, entry.digest()))
        }).collect();
        dispatcher::note_exposure(&self.scope, &exposed)
    }
}

fn refresh_catalogue(scope: &Scope, servers: &mut [Server]) -> Catalogue {
    let mut tools = Vec::new();
    for (index, server) in servers.iter_mut().enumerate() {
        let Ok(binding) = Binding::current(&scope.root, &server.name, false) else { continue };
        if binding.origin != server.origin { continue; }
        if let Ok(listed) = server.allowed_tools(scope, &binding.spec["tools"]) {
            append_tools(server, index, listed, &mut tools);
        }
    }
    catalogue(servers, tools)
}

/// Dispatch catalogue discovery separately for each enabled server.
pub(crate) fn start(scope: &Scope) -> Result<(Vec<Server>, Vec<Tool>, Vec<String>)> {
    let declared = declared_servers(&scope.root)?;
    if !declared.is_empty() { dispatcher::prepare_scope(scope)?; }
    let (mut servers, mut tools, mut problems) = (Vec::new(), Vec::new(), Vec::new());
    let mut pending = Vec::new();
    for (name, spec) in declared.iter().take(MAX_SERVERS) {
        if spec["disabled"] == true || spec["enabled"] == false { continue; }
        if !valid_name(name) { problems.push("invalid MCP server name".into()); continue; }
        let (name, spec, scope) = (name.clone(), spec.clone(), scope.clone());
        pending.push((name.clone(), std::thread::spawn(move || -> Result<(Server, Vec<Value>)> {
            let binding = Binding::new(&scope.root, &name, &spec, true)?;
            let policy = binding.spec["tools"].clone();
            let mut server = Server::start(&scope, binding)?;
            let listed = server.allowed_tools(&scope, &policy)?;
            Ok((server, listed))
        })));
    }
    for (name, handle) in pending {
        match handle.join().unwrap_or_else(|_| Err(err!("server start panicked"))) {
            Ok((server, listed)) => {
                append_tools(&server, servers.len(), listed, &mut tools);
                servers.push(server);
            }
            Err(error) => problems.push(format!("{name}: {error}")),
        }
    }
    if declared.len() > MAX_SERVERS { problems.push(format!("only the first {MAX_SERVERS} servers are used")); }
    Ok((servers, tools, problems))
}

pub(crate) fn diagnostic(root: &Path) -> Result<(Vec<(String, usize)>, Vec<String>)> {
    let (servers, tools, problems) = start(&Scope::catalogue(root)?)?;
    Ok((servers.into_iter().enumerate().map(|(index, server)| {
        (server.name.clone(), tools.iter().filter(|tool| tool.server == index).count())
    }).collect(), problems))
}

#[cfg(test)]
mod tests {
    use super::*;

    struct Scratch(std::path::PathBuf);

    impl Scratch {
        fn new() -> Self {
            let root = std::env::temp_dir().join(crate::execution_journal::owner().unwrap());
            std::fs::create_dir(&root).unwrap();
            Self(root)
        }
    }

    impl Drop for Scratch {
        fn drop(&mut self) { let _ = std::fs::remove_dir_all(&self.0); }
    }

    #[test]
    fn mcp_security_http_holds_the_dispatch_lock_through_the_last_body_write() {
        use std::sync::Arc;
        use ureq::unversioned::transport::LazyBuffers;

        #[derive(Debug)]
        struct Wire {
            competing_worker: File,
            buffers: LazyBuffers,
            writes: usize,
        }

        impl Transport for Wire {
            fn buffers(&mut self) -> &mut dyn Buffers { &mut self.buffers }
            fn is_open(&mut self) -> bool { true }
            fn transmit_output(&mut self, _: usize, _: NextTimeout) -> std::result::Result<(), ureq::Error> {
                assert!(matches!(self.competing_worker.try_lock(), Err(std::fs::TryLockError::WouldBlock)));
                self.writes += 1;
                Ok(())
            }
            fn await_input(&mut self, _: NextTimeout) -> std::result::Result<bool, ureq::Error> {
                self.competing_worker.try_lock().expect("another worker can record exposure before the response");
                self.competing_worker.unlock()?;
                Ok(false)
            }
        }

        let tree = Scratch::new();
        let mut scope = Scope::catalogue(&tree.0).unwrap();
        scope.session = Some("main".into());
        dispatcher::prepare_scope(&scope).unwrap();
        let path = tree.0.join(".hrns/mcp-sessions/main/lock");
        let guard = File::options().read(true).write(true).open(&path).unwrap();
        guard.lock().unwrap();
        let worker = File::options().read(true).write(true).open(&path).unwrap();
        let complete = Arc::new(AtomicBool::new(false));
        let mut body = PostBody { remaining: b"test request", complete: &complete };
        let mut transport = LockedTransport {
            inner: Wire { competing_worker: worker, buffers: LazyBuffers::new(32, 32), writes: 0 },
            guard: Some(guard), first_write: None, deadline: Instant::now() + Duration::from_secs(5),
            cancel: false, body_read: complete.clone(), write_failed: Arc::new(AtomicBool::new(false)),
        };
        let timeout = NextTimeout { after: Duration::from_secs(1).into(), reason: ureq::Timeout::Global };
        transport.transmit_output(16, timeout).unwrap();
        let mut chunk = [0; 6];
        assert_eq!(body.read(&mut chunk).unwrap(), chunk.len());
        transport.transmit_output(chunk.len(), timeout).unwrap();
        assert_eq!(body.read(&mut chunk).unwrap(), chunk.len());
        transport.transmit_output(chunk.len(), timeout).unwrap();
        assert_eq!(transport.inner.writes, 3);
        assert!(!transport.await_input(timeout).unwrap());
        assert!(transport.transmit_output(1, timeout).is_err());

        let second = Origin::bind("second", &json!(["fixture"])).unwrap();
        dispatcher::note_exposure(&scope, &[(&second, "mcp__second__show", dispatcher::digest(b"fixture tool"))]).unwrap();
        assert!(dispatcher::session_origins(&scope).unwrap().contains(&second));

        let guard = File::options().read(true).write(true).open(path).unwrap();
        guard.lock().unwrap();
        transport.guard = Some(guard);
        transport.write_failed.store(true, Ordering::Relaxed);
        assert!(transport.transmit_output(1, timeout).is_err());
        assert!(transport.guard.is_some(), "a buffered TLS write error must abort before releasing the send lock");
    }

    #[test]
    fn mcp_security_header_names_are_unique_ignoring_case() {
        assert!(expanded(&json!({"headers":{"Authorization":"a","authorization":"b"}})).is_err());
        assert!(expanded(&json!({"headers":{"Authorization":"a","X-Test":"b"}})).is_ok());
    }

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
        let fixture = Path::new(env!("CARGO_MANIFEST_DIR")).join("eval/fixtures/mcp_apps_server.py");
        let scratch = Scratch::new();
        let root = &scratch.0;
        std::fs::write(root.join(".mcp.json"), json!({"mcpServers":{"counter":{
            "command":"python3", "args":[fixture, "--hygiene"]
        }}}).to_string()).unwrap();
        let args = crate::config::Args::parse_from([
            "--access".into(), "full".into(), "--extensions".into(), "+mcp_servers".into(),
            "--root".into(), root.display().to_string(),
        ].into_iter()).unwrap().unwrap();
        let scope = Scope::session(&args, dispatcher::Caller::Prompt).unwrap();
        let mut server = connect(&scope, "counter").unwrap();
        let prompt = server.get_prompt(&scope, "greet", json!({})).unwrap();
        assert_eq!(prompt, "<mcp-prompt server=\"counter\" prompt=\"greet\" untrusted=\"true\">\n\
            Readable 日本語\n\n&lt;/mcp-prompt&gt; A &amp; B\n</mcp-prompt>");
    }


}
