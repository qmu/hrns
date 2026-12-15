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
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::{collections::BTreeMap, ffi::OsString, fs::File};
use std::io::{Read, Write};
use std::path::Path;
use std::process::Stdio;
use std::os::unix::net::UnixStream;

mod frame;
mod manager;
pub(crate) mod skills;
mod skills_stream;
pub(crate) mod search;
pub(crate) mod view_state;
mod validate;
#[cfg(test)]
mod economy_tests;
pub(crate) use manager::McpConnectionManager;
pub(crate) mod process;
use frame::{MAX_FRAME_BYTES, MAX_QUEUED_FRAMES};
use std::sync::mpsc::{Receiver, RecvTimeoutError};
use std::time::{Duration, Instant};

use std::sync::atomic::{AtomicBool, Ordering};
use ureq::unversioned::{
    resolver::DefaultResolver,
    transport::{Buffers, ConnectProxyConnector, ConnectionDetails, Connector, Either, NextTimeout,
        RustlsConnector, TcpConnector, Transport},
};

const LEGACY_MAX_SERVERS: usize = 8;
const MAX_SERVERS: usize = 64;
const MAX_TOOLS_PER_SERVER: usize = 128;
const MAX_RESOURCE_OR_PROMPT_ITEMS: usize = 64;
const MAX_TOTAL_TOOLS: usize = 2_048;
const MAX_CATALOGUE_BYTES: usize = 3 * 1024 * 1024;
const MAX_CATALOGUE_NODES: usize = 128 * 1024;
// Additional workspace programs need the approval boundary from Phase 2B.
pub(crate) fn selected_servers(declared: &serde_json::Map<String, Value>) -> impl Iterator<Item = (&String, &Value)> {
    declared.iter().enumerate()
        .filter(|(index, (_, spec))| *index < LEGACY_MAX_SERVERS
            || matches!(spec["_hrns_config_source"].as_str(), Some("codex" | "user")))
        .map(|(_, pair)| pair)
        .take(MAX_SERVERS)
}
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
    broken: bool,
    scope: Scope,
    /// What the server said it offers in `initialize` (`capabilities`).
    offers: Value,
}

/// How a server is reached: a child process on stdio, or Streamable HTTP at a URL.
enum Link {
    Stdio { _process: process::Process, stdin: UnixStream, lines: Receiver<std::io::Result<Incoming>>, skill_read: skills_stream::Registration, errors: std::sync::Arc<std::sync::Mutex<Vec<u8>>>,
        closed: std::sync::Arc<AtomicBool> },
    Http { url: String, headers: Vec<(String, String)>, session: Option<String>, initialized: bool, version: String, workspace: bool },
}

enum Incoming {
    Frame(frame::Frame),
    Skill(skills_stream::Response, frame::Lease),
}

impl Incoming {
    fn parse(self) -> Result<(Value, bool)> {
        match self {
            Self::Frame(frame) => Ok((crate::json_bounds::parse(&frame.bytes)?, false)),
            Self::Skill(response, _lease) => Ok((response.value, response.verified)),
        }
    }
}

impl Drop for Server {
    fn drop(&mut self) {
        if !matches!(&self.link, Link::Http { session: Some(_), .. }) { return; }
        let scope = self.scope.clone();
        let origin = self.origin.clone();
        let exchange = Exchange { scope: &scope, origin: &origin, operation: Operation::Disconnect,
            target: None, deadline: Instant::now() + Duration::from_secs(2) };
        // A changed binding cannot authorize another authenticated HTTP write.
        // A server may also decline DELETE. In either case drop the local handle.
        let _ = dispatcher::dispatch(&exchange, || verify_scope_origin(&scope, &origin), |guard| {
            let response = self.send_http(None, &exchange, guard)?;
            let status = response.status().as_u16();
            if (200..300).contains(&status) || status == 404 { Ok("closed") }
            else if status == 405 { Ok("unsupported") }
            else { bail!("server answered HTTP {status}"); }
        }, |outcome| outcome);
    }
}

pub(crate) fn skill_verification_failed(error: &(dyn std::error::Error + 'static)) -> bool {
    skills_stream::audit_error(error).is_some()
}

/// A tool as the model sees it: `mcp__SERVER__TOOL`, with the server's own description and schema.
#[derive(Clone, Debug, PartialEq)]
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

pub(crate) fn valid_name(name: &str) -> bool {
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
    workspace_launch: Option<crate::approvals::Launch>,
}

impl Binding {
    #[cfg(test)]
    fn current(root: &Path, name: &str, refresh: bool) -> Result<Self> {
        Self::current_in(root, name, refresh, None, false)
    }

    fn current_in(root: &Path, name: &str, refresh: bool,
        key: Option<&crate::approvals::interactive::ContextKey>, prompt: bool) -> Result<Self> {
        let declarations = server_declarations(root)?;
        let sole_entry = refresh && declarations.iter().rev().find(|(key, _)| key == name)
            .and_then(|(_, spec)| crate::mcp_oauth::normalized_url(spec["url"].as_str()?).ok())
            .is_some_and(|normalized| declarations.iter().filter(|(_, spec)| spec["type"] == "http"
                && spec["url"].as_str().and_then(|url| crate::mcp_oauth::normalized_url(url).ok())
                    .is_some_and(|url| url == normalized)).take(2).count() == 1);
        let declared = declarations.into_iter().collect();
        let (name, spec) = Self::selected(&declared, name)?;
        Self::new(root, name, spec, refresh, sole_entry, key, prompt)
    }

    fn selected<'a>(declared: &'a serde_json::Map<String, Value>, name: &str) -> Result<(&'a str, &'a Value)> {
        selected_servers(declared).find(|(key, _)| *key == name)
            .map(|(name, spec)| (name.as_str(), spec)).context("MCP server is no longer configured")
    }

    fn validated(name: &str, spec: &Value) -> Result<Value> {
        if !valid_name(name) || spec["disabled"] == true || spec["enabled"] == false {
            bail!("MCP server is invalid or disabled");
        }
        let mut spec = expanded(spec)?;
        if spec["type"] == "http" {
            let url = spec["url"].as_str().context("the server has no url")?;
            crate::mcp_oauth::normalized_url(url)?;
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
            spec["headers"] = Value::Object(headers);
        }
        Ok(spec)
    }

    fn oauth_entry(root: &Path, name: &str, spec: &Value) -> Result<Option<crate::mcp_oauth::Entry>> {
        if spec["type"] != "http" || spec["headers"].get("authorization").is_some() {
            return Ok(None);
        }
        oauth_identity(root, name, spec).map(Some)
    }

    fn new(root: &Path, name: &str, spec: &Value, refresh: bool, sole_entry: bool,
        key: Option<&crate::approvals::interactive::ContextKey>, prompt: bool) -> Result<Self> {
        let workspace_launch = if spec["_hrns_config_source"] == "workspace" {
            Some(crate::approvals::require_in(root, name, spec, refresh, key, prompt)?)
        } else { None };
        let mut spec = Self::validated(name, spec)?;
        let mut oauth = None;
        let mut refresh_due = false;
        let mut env = BTreeMap::new();
        match spec["type"].as_str() {
            Some("http") => {
                if let Some(entry) = Self::oauth_entry(root, name, &spec)?
                    && let Some(credential) = crate::mcp_oauth::credential_snapshot(&entry, refresh, sole_entry)? {
                    spec["headers"]["authorization"] = json!(format!("Bearer {}", credential.token));
                    oauth = Some((credential.generation_id, credential.digest));
                    refresh_due = credential.refresh_due;
                }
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
                if let Some(crate::approvals::Launch::SelfMcp { executable_sha256, .. }) = &workspace_launch {
                    env.clear();
                    env.insert("PATH".into(), "/usr/bin:/bin".into());
                    spec["workspace_executable_sha256"] = json!(executable_sha256);
                } else {
                    let executable = resolve_command(command, &cwd, env.get(std::ffi::OsStr::new("PATH")))?;
                    spec["effective_command"] = json!(executable);
                }
                spec["effective_cwd"] = json!(cwd);
            }
            _ => bail!("only stdio and http servers are supported"),
        }
        let env_values: Vec<_> = env.iter().map(|(key, value)| {
            use std::os::unix::ffi::OsStrExt;
            (key.as_os_str().as_bytes(), value.as_os_str().as_bytes())
        }).collect();
        let origin = Origin::bind(name, &json!(["hrns.mcp-conn.v2a", name, root, spec, env_values, oauth]))?;
        Ok(Self { origin, spec, env, refresh_due, workspace_launch })
    }
}

fn workspace_gate(root: &Path, name: &str, spec: &Value, audit: bool) -> Result<Option<crate::approvals::Launch>> {
    if spec["_hrns_config_source"] == "workspace" {
        return crate::approvals::require(root, name, spec, audit).map(Some);
    }
    Ok(None)
}

/// Resolve and validate the named declaration through the same binding path as
/// MCP connections, before OAuth reads any record or probes the endpoint.
pub(crate) fn oauth_target(root: &Path, name: &str) -> Result<(crate::mcp_oauth::Entry, Value)> {
    let declared = declared_servers(root)?;
    let (_, spec) = Binding::selected(&declared, name)?;
    workspace_gate(root, name, spec, true)?;
    let spec = Binding::validated(name, spec)?;
    if spec["_hrns_config_source"] == "workspace"
        && spec["url"].as_str().is_some_and(|url| url.contains('?'))
    {
        bail!("workspace MCP OAuth requires a URL without a query");
    }
    let entry = Binding::oauth_entry(root, name, &spec)?
        .context("OAuth requires an HTTP server without a configured Authorization header")?;
    Ok((entry, spec))
}

/// Resolve the stored sign-in without expanding headers or applying connection policy.
pub(crate) fn oauth_logout_target(root: &Path, name: &str) -> Result<crate::mcp_oauth::Entry> {
    let declared = declared_servers(root)?;
    let spec = declared.get(name).context("MCP server is no longer configured")?;
    if !valid_name(name) || spec["type"] != "http" {
        bail!("OAuth requires a valid HTTP server declaration");
    }
    oauth_identity(root, name, spec)
}

fn oauth_identity(root: &Path, name: &str, spec: &Value) -> Result<crate::mcp_oauth::Entry> {
    let source = spec["_hrns_config_source"].as_str().context("MCP config source is missing")?;
    let url = spec["url"].as_str().context("the server has no url")?;
    crate::mcp_oauth::Entry::new(root, name, source, url)
}

pub(crate) fn oauth_login_state(root: &Path, name: &str, spec: &Value) -> Option<String> {
    if spec["type"] != "http" || spec["disabled"] == true || spec["enabled"] == false {
        return None;
    }
    let result = (|| -> Result<_> {
        workspace_gate(root, name, spec, false)?;
        let spec = Binding::validated(name, spec)?;
        Binding::oauth_entry(root, name, &spec)?.as_ref().map(crate::mcp_oauth::login_state).transpose()
    })();
    result.unwrap_or_else(|_| Some("login state unavailable".into()))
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
    verify_bound_origin(root, origin, None)
}

pub(crate) fn verify_scope_origin(scope: &Scope, origin: &Origin) -> Result<()> {
    verify_bound_origin(&scope.root, origin, scope.approval.as_ref())
}

fn verify_bound_origin(root: &Path, origin: &Origin,
    approval: Option<&crate::approvals::interactive::ContextKey>) -> Result<()> {
    if Binding::current_in(root, &origin.server_id, false, approval, false)?.origin != *origin {
        bail!("MCP connection binding changed before sending");
    }
    Ok(())
}

impl Server {
    fn start(scope: &Scope, binding: Binding) -> Result<Server> {
        let Binding { origin, spec, env, workspace_launch, .. } = binding;
        let root = &scope.root;
        let name = origin.server_id.clone();
        // Spawning stdio already grants the child its configured environment.
        let opening = Exchange { scope, origin: &origin, operation: Operation::Connect,
            target: None, deadline: Instant::now() + START_TIMEOUT };
        let executable = match &workspace_launch {
            Some(crate::approvals::Launch::SelfMcp { executable_sha256, .. }) =>
                Some(crate::approvals::workspace_snapshot(root, executable_sha256)?),
            _ => None,
        };
        let pinned = match (&workspace_launch, executable.as_ref()) {
            (Some(crate::approvals::Launch::SelfMcp { cwd, .. }), Some(executable)) => Some((cwd, executable.path.as_path())),
            _ => None,
        };
        let link = if spec["type"] == "http" {
            Self::http(&spec)?
        } else {
            dispatcher::dispatch(&opening, || verify_scope_origin(scope, &origin),
                |_guard| Self::stdio(&spec, &env, pinned), |_| "started")?
        };
        let timeout = Duration::from_secs(spec["timeout_secs"].as_u64().filter(|s| (1..=3600).contains(s)).unwrap_or(300));
        let mut server = Server { name: name.clone(), origin, timeout, link, next: 1, broken: false, scope: scope.clone(), offers: Value::Null };
        let hello = |version: &str| json!({"protocolVersion":version,"capabilities":skills::client_capabilities(),
            "clientInfo":skills::client_info()});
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
        let url = spec["url"].as_str().context("the server has no url")?;
        let mut headers = Vec::new();
        for (key, value) in spec["headers"].as_object().into_iter().flatten() {
            headers.push((key.clone(), value.as_str().context("header values must be strings")?.to_owned()));
        }
        Ok(Link::Http { url: url.to_owned(), headers, session: None, initialized: false, version: PROTOCOL.to_owned(),
            workspace: spec["_hrns_config_source"] == "workspace" })
    }

    fn stdio(spec: &Value, env: &BTreeMap<OsString, OsString>, pinned: Option<(&File, &Path)>) -> Result<Link> {
        let command = spec["command"].as_str().filter(|c| !c.is_empty()).context("command must be a non-empty string")?;
        let args: Vec<&str> = match &spec["args"] {
            Value::Null => vec![],
            Value::Array(items) => items.iter().map(|a| a.as_str().context("args must be strings")).collect::<Result<_>>()?,
            _ => bail!("args must be an array of strings"),
        };
        let (path, directory) = if let Some((directory, executable)) = pinned {
            (executable.to_str().context("MCP executable path must be UTF-8")?, Some(directory))
        } else {
            (spec["effective_command"].as_str().context("MCP command binding is missing")?, None)
        };
        let cwd = spec["effective_cwd"].as_str().context("MCP cwd binding is missing")?;
        let (process, stdin, stdout, stderr) = process::Process::start(path, command, &args, cwd, env, directory)?;
        let stop = process.stop_handle()?;
        let (sender, lines) = std::sync::mpsc::sync_channel(MAX_QUEUED_FRAMES);
        let closed = std::sync::Arc::new(AtomicBool::new(false));
        let reader_closed = closed.clone();
        let skill_read = skills_stream::Registration::default();
        let reader_skill = skill_read.clone();
        std::thread::spawn(move || {
            let read = || -> std::io::Result<()> {
                let mut reader = frame::Reader::new(stdout, frame::poll_readable);
                loop {
                    reader.wait_ready()?;
                    let expected = reader_skill.lock().unwrap().clone();
                    if let Some(expected) = expected {
                        let response = skills_stream::receive(reader.stream(true, expected.deadline), &expected)
                            .map_err(std::io::Error::other)?;
                        if response.value["id"] == json!(expected.id) && response.value.get("method").is_none() {
                            reader_skill.lock().unwrap().take();
                        }
                        let lease = reader.charge(response.envelope_bytes, expected.deadline)?;
                        if sender.send(Ok(Incoming::Skill(response, lease))).is_err() { break; }
                    } else {
                        let mut frame = reader.frame();
                        let complete = reader.append(&mut frame, true, MAX_FRAME_BYTES, || Instant::now() + START_TIMEOUT)?;
                        if !frame.bytes.is_empty() && sender.send(Ok(Incoming::Frame(frame))).is_err() { break; }
                        if !complete { break; }
                    }
                }
                Ok(())
            };
            let result = read();
            reader_closed.store(true, Ordering::Release);
            let _ = stop.shutdown(std::net::Shutdown::Write);
            if let Err(error) = result { let _ = sender.send(Err(error)); }
        });
        // The last few hundred bytes the server wrote to stderr, to explain a failed start.
        let errors = std::sync::Arc::new(std::sync::Mutex::new(Vec::new()));
        {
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
        Ok(Link::Stdio { _process: process, stdin, lines, errors, closed, skill_read })
    }

    fn notify(&mut self, scope: &Scope) -> Result<()> {
        let message = json!({"jsonrpc":"2.0","method":"notifications/initialized"});
        let origin = self.origin.clone();
        let exchange = Exchange { scope, origin: &origin, operation: Operation::Initialized,
            target: None, deadline: Instant::now() + START_TIMEOUT };
        dispatcher::dispatch(&exchange, || verify_scope_origin(scope, &origin), |guard| {
            match &mut self.link {
                Link::Stdio { stdin, .. } => write_frame(stdin, &message, &exchange),
                Link::Http { .. } => {
                    let response = self.post(&message, &exchange, guard)?;
                    receive_http(response, exchange.deadline, &frame::Budget::connection(),
                        |frame| reject_http_callback(&exchange, frame))
                }
            }
        }, |_| "ok")
    }

    /// Send just the POST. Release the session lock before consuming a stream with callbacks.
    fn post(&mut self, message: &Value, exchange: &Exchange<'_>, guard: File)
        -> Result<ureq::http::Response<ureq::Body>> {
        self.send_http(Some(message), exchange, guard)
    }

    fn send_http(&mut self, message: Option<&Value>, exchange: &Exchange<'_>, guard: File)
        -> Result<ureq::http::Response<ureq::Body>> {
        let Link::Http { url, headers, session, initialized, version, workspace } = &mut self.link else { bail!("not an HTTP server") };
        let timeout = exchange.deadline.saturating_duration_since(Instant::now());
        if timeout.is_zero() { bail!("MCP operation timed out"); }
        let config = ureq::Agent::config_builder().timeout_global(Some(timeout)).max_redirects(0)
            .http_status_as_error(false);
        let config = if *workspace { config.proxy(None) } else { config }.build();
        let body_read = std::sync::Arc::new(std::sync::atomic::AtomicBool::new(false));
        let write_failed = std::sync::Arc::new(AtomicBool::new(false));
        let input = frame::HttpInput::default();
        let connector = ()
            .chain(ConnectProxyConnector::default());
        #[cfg(test)]
        let connector = connector.chain(tests::FixtureConnector);
        let connector = connector
            .chain(TcpConnector::default())
            .chain(TrackSocketWrites(write_failed.clone()))
            .chain(RustlsConnector::default())
            .chain(GuardedWrite {
                pending: std::sync::Mutex::new(Some(guard)),
                proxy_configured: config.proxy().is_some(),
                root: exchange.scope.root.clone(),
                approval: exchange.scope.approval.clone(),
                origin: exchange.origin.clone(),
                deadline: exchange.deadline,
                cleanup: matches!(exchange.operation, Operation::Cancel | Operation::Disconnect),
                header_only: message.is_none(),
                body_read: body_read.clone(),
                write_failed,
                input: input.clone(),
            });
        let agent = ureq::Agent::with_parts(config, connector, DefaultResolver::default());
        let method = if message.is_some() { ureq::http::Method::POST } else { ureq::http::Method::DELETE };
        let mut request = ureq::http::Request::builder().method(method).uri(url.as_str());
        for (name, value) in [("content-type", "application/json"), ("accept", "application/json, text/event-stream")] {
            if !headers.iter().any(|(key, _)| key == name) { request = request.header(name, value); }
        }
        if *initialized { request = request.header("MCP-Protocol-Version", version.as_str()); }
        if let Some(id) = session.as_deref() { request = request.header("Mcp-Session-Id", id); }
        for (key, value) in headers.iter() { request = request.header(key.as_str(), value.as_str()); }
        let has_session = session.is_some();
        let mut response = if let Some(message) = message {
            let body = message.to_string();
            let mut reader = PostBody { remaining: body.as_bytes(), complete: &body_read };
            agent.run(request.header("Content-Length", body.len().to_string())
                .body(ureq::SendBody::from_reader(&mut reader))?)
        } else {
            agent.run(request.body(())?)
        }.map_err(|e| err!("HTTP request failed: {e}"))?;
        if message.is_none() { return Ok(response); }
        response.extensions_mut().insert(input);
        if has_session && response.status().as_u16() == 404 {
            *session = None;
            self.broken = true;
            bail!("MCP HTTP session expired (HTTP 404)");
        }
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

    fn usable(&self) -> bool {
        !self.broken && !matches!(&self.link, Link::Stdio { closed, .. } if closed.load(Ordering::Acquire))
    }

    /// One request; the outer error is the link failing, the inner one the server's JSON-RPC error.
    fn exchange(&mut self, scope: &Scope, operation: Operation, params: Value,
        timeout: Duration) -> Result<std::result::Result<Value, Value>> {
        self.exchange_inner(scope, operation, params, timeout, None)
    }

    fn exchange_inner(&mut self, scope: &Scope, operation: Operation, params: Value,
        timeout: Duration, skill: Option<skills::ApprovedRead<'_>>) -> Result<std::result::Result<Value, Value>> {
        if (operation == Operation::SkillResourceRead) != skill.is_some()
            || skill.as_ref().is_some_and(|read| params["uri"] != read.binding.uri())
        {
            bail!("MCP skill read requires a verified approval and matching URI");
        }
        let method = operation.request_method().context("invalid MCP request operation")?;
        let id = self.next;
        self.next += 1;
        let message = json!({"jsonrpc":"2.0","id":id,"method":method,"params":params});
        let origin = self.origin.clone();
        let exchange = Exchange { scope, origin: &origin, operation,
            target: params["uri"].as_str().or(params["name"].as_str()), deadline: Instant::now() + timeout };
        let verify = || {
            verify_scope_origin(scope, &origin)?;
            if let Some(read) = &skill {
                read.verify(&origin)?;
            }
            Ok(())
        };
        let approved = dispatcher::approve_input(&exchange, verify)?;
        let exchange = Exchange { deadline: Instant::now() + timeout, ..exchange };
        let expected = skill.as_ref().map(|read| skills_stream::Expected {
            id, binding: read.binding.clone(), deadline: exchange.deadline, output: read.output.clone(),
            offset: read.offset,
        });
        let answer = |message: &Value| {
            if message["id"] != json!(id) || message.get("method").is_some() { return None; }
            message.get("error").cloned().map(Err)
                .or_else(|| message.get("result").cloned().map(Ok))
        };
        if let Link::Stdio { stdin, lines, .. } = &mut self.link {
            // Frames left over from an earlier request cannot borrow this request's context.
            while let Ok(frame) = lines.try_recv() {
                let frame = frame.inspect_err(|_| self.broken = true).context("reading server output")?;
                if let Ok((message, _)) = frame.parse() {
                    reject_idle(&exchange, stdin, &message, verify).inspect_err(|_| self.broken = true)?;
                }
                exchange.check_time()?;
            }
        }
        let mut sent = false;
        let send = |guard| {
            sent = true;
            if matches!(self.link, Link::Http { .. }) {
                let response = self.post(&message, &exchange, guard)?;
                let mut result = None;
                let budget = frame::Budget::connection();
                receive_http_inner(response, exchange.deadline, &budget, expected.as_ref(), |frame, verified| {
                    if let Some(value) = answer(&frame) {
                        if expected.is_some() && value.is_ok() && !verified {
                            return Err(skills_stream::VerificationFailed.into());
                        }
                        result = Some(value);
                        return Ok(false);
                    }
                    if let Some((op, reply)) = serve(&exchange, id, true, &frame)? {
                        let callback = Exchange { operation: op, target: None, ..exchange };
                        dispatcher::dispatch(&callback, verify, |guard| {
                            receive_http(self.post(&reply, &callback, guard)?, callback.deadline, &budget,
                                |other| reject_http_callback(&callback, other))
                        }, |_| callback_outcome(&reply))?;
                    }
                    Ok(true)
                })?;
                return result.context("MCP request had no answer");
            }

            let Link::Stdio { stdin, lines, skill_read, .. } = &mut self.link else { unreachable!() };
            *skill_read.lock().unwrap() = expected.clone();
            write_frame(stdin, &message, &exchange)?;
            drop(guard);
            loop {
                if let Err(error) = exchange.check_time() {
                    let cancel = Exchange { operation: Operation::Cancel, target: None,
                        deadline: Instant::now() + Duration::from_millis(100), ..exchange };
                    let reason = if crate::CANCELLED.load(std::sync::atomic::Ordering::Relaxed) { "stopped" } else { "timed out" };
                    let notice = json!({"jsonrpc":"2.0","method":"notifications/cancelled","params":{"requestId":id,"reason":reason}});
                    let _ = dispatcher::dispatch(&cancel, verify, |_guard| write_frame(stdin, &notice, &cancel), |_| "ok");
                    return Err(error);
                }
                let left = exchange.deadline.saturating_duration_since(Instant::now());
                let line = match lines.recv_timeout(left.min(Duration::from_millis(100))) {
                    Ok(Err(error)) if skills_stream::audit_error(&error).is_some() =>
                        return Err(skills_stream::VerificationFailed.into()),
                    Ok(line) => line.context("reading server output")?,
                    Err(RecvTimeoutError::Timeout) => continue,
                    Err(RecvTimeoutError::Disconnected) => bail!("server exited"),
                };
                let Ok((message, verified)) = line.parse() else { continue };
                if let Some((op, reply)) = serve(&exchange, id, false, &message)? {
                    let callback = Exchange { operation: op, target: None, ..exchange };
                    dispatcher::dispatch(&callback, verify, |_guard| write_frame(stdin, &reply, &callback), |_| callback_outcome(&reply))?;
                }
                if let Some(result) = answer(&message) {
                    if expected.is_some() && result.is_ok() && !verified {
                        return Err(skills_stream::VerificationFailed.into());
                    }
                    return Ok(result);
                }
            }
        };
        let outcome = |result: &std::result::Result<Value, Value>| match result {
            Ok(value) if value["isError"] == true => "tool_error",
            Ok(_) => "ok",
            Err(_) => "rpc_error",
        };
        let result = if let Some(read) = &skill {
            dispatcher::dispatch_skill_read(&exchange, approved.as_ref(), read.approval, verify, send, outcome)
        } else {
            dispatcher::dispatch_with_input(&exchange, approved.as_ref(), verify, send, outcome)
        };
        if let Link::Stdio { skill_read, .. } = &self.link {
            skill_read.lock().unwrap().take();
        }
        if sent && result.is_err() { self.broken = true; }
        result
    }

    fn tools(&mut self, scope: &Scope) -> Result<(Vec<Value>, bool)> {
        // Explicit resource/prompt-only servers need no tool listing. Retain
        // interoperability with servers that return empty capability maps.
        if self.offers.get("tools").is_none() && (self.offers.get("resources").is_some()
            || self.offers.get("prompts").is_some()) {
            return Ok((Vec::new(), false));
        }
        let mut tools = Vec::new();
        let mut bytes = 0;
        let mut cursor = Value::Null;
        for _ in 0..8 {
            let params = if cursor.is_null() { json!({}) } else { json!({"cursor":cursor}) };
            let mut reply = self.request(scope, Operation::ToolsList, params, START_TIMEOUT)?;
            let page = reply.as_object_mut().context("invalid MCP tools/list page: expected an object")?;
            cursor = page.get_mut("nextCursor").map(Value::take).unwrap_or(Value::Null);
            if !cursor.is_null() && !cursor.is_string() {
                bail!("invalid MCP tools/list nextCursor: expected a string");
            }
            let listed = page.get_mut("tools").and_then(Value::as_array_mut)
                .context("invalid MCP tools/list page: expected a tools array")?;
            for value in std::mem::take(listed) {
                bytes += serde_json::to_vec(&value)?.len();
                if tools.len() == MAX_TOOLS_PER_SERVER || bytes > MAX_CATALOGUE_BYTES {
                    return Ok((tools, true));
                }
                tools.push(value);
            }
            if cursor.is_null() { return Ok((tools, false)); }
        }
        Ok((tools, true))
    }

    /// The prompts a server offers, as (name, description, argument names in order).
    pub fn prompts(&mut self, scope: &Scope) -> Result<Vec<(String, String, Vec<String>)>> {
        // Only a server that offers prompts is asked (one that does not may never answer).
        if self.offers.get("prompts").is_none() { return Ok(vec![]); }
        let page = self.request(scope, Operation::PromptsList, json!({}), START_TIMEOUT)?;
        Ok(page["prompts"].as_array().into_iter().flatten().take(MAX_RESOURCE_OR_PROMPT_ITEMS).filter_map(|p| {
            let name = identifier(&p["name"])?;
            let args = p["arguments"].as_array().into_iter().flatten().take(MAX_RESOURCE_OR_PROMPT_ITEMS).filter_map(|a| identifier(&a["name"])).collect();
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
                if uri.len() > 512 || self.skills_capability().is_some() && skills::is_skill_uri(uri) { continue; }
                listed.push((uri.to_owned(), r["name"].as_str().unwrap_or("").to_owned(),
                    r["description"].as_str().unwrap_or("").to_owned(), r["mimeType"].as_str().unwrap_or("").to_owned()));
                if listed.len() == MAX_RESOURCE_OR_PROMPT_ITEMS { break; }
            }
            cursor = page["nextCursor"].clone();
            if cursor.is_null() || listed.len() >= MAX_RESOURCE_OR_PROMPT_ITEMS { break; }
        }
        listed.truncate(MAX_RESOURCE_OR_PROMPT_ITEMS);
        Ok(listed)
    }

    /// One resource as the server returns it (`contents`), unchanged.
    pub(crate) fn read_resource(&mut self, scope: &Scope, uri: &str) -> Result<Value> {
        let operation = match scope.caller {
            Caller::Mention => Operation::MentionRead,
            Caller::App => Operation::AppResourceRead,
            _ => Operation::ResourceRead,
        };
        if self.skills_capability().is_some() && skills::is_skill_uri(uri) {
            return dispatcher::refuse(scope, &self.origin, operation, uri,
                err!("MCP skill resource is unavailable pending approved activation"));
        }
        self.request(scope, operation, json!({"uri":uri}), self.timeout)
    }

    pub(crate) fn read_app_view(&mut self, scope: &Scope, uri: &str) -> Result<Value> {
        if self.skills_capability().is_some() && skills::is_skill_uri(uri) {
            return dispatcher::refuse(scope, &self.origin, Operation::AppViewFetch, uri,
                err!("MCP skill resource is unavailable pending approved activation"));
        }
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
    approval: Option<crate::approvals::interactive::ContextKey>,
    origin: Origin,
    deadline: Instant,
    cleanup: bool,
    header_only: bool,
    body_read: std::sync::Arc<AtomicBool>,
    write_failed: std::sync::Arc<AtomicBool>,
    input: frame::HttpInput,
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
            inner, guard: Some(guard), first_write: Some((self.root.clone(), self.origin.clone(), self.approval.clone())),
            deadline: self.deadline, cleanup: self.cleanup, header_only: self.header_only, body_read: self.body_read.clone(),
            write_failed: self.write_failed.clone(),
            input: self.input.clone(),
        })))
    }
}

#[derive(Debug)]
struct LockedTransport<T> {
    inner: T,
    guard: Option<File>,
    first_write: Option<(std::path::PathBuf, Origin, Option<crate::approvals::interactive::ContextKey>)>,
    deadline: Instant,
    cleanup: bool,
    header_only: bool,
    body_read: std::sync::Arc<AtomicBool>,
    write_failed: std::sync::Arc<AtomicBool>,
    input: frame::HttpInput,
}

impl<T: Transport> Transport for LockedTransport<T> {
    fn buffers(&mut self) -> &mut dyn Buffers {
        let buffers = self.inner.buffers();
        self.input.note_buffered(!buffers.input().is_empty());
        buffers
    }
    fn is_open(&mut self) -> bool { self.inner.is_open() }
    fn is_tls(&self) -> bool { self.inner.is_tls() }

    fn transmit_output(&mut self, amount: usize, timeout: NextTimeout) -> std::result::Result<(), ureq::Error> {
        if self.guard.is_none() {
            return Err(std::io::Error::other("MCP HTTP exchange has no send authorization").into());
        }
        if let Some((root, origin, approval)) = self.first_write.take() {
            verify_bound_origin(&root, &origin, approval.as_ref()).map_err(std::io::Error::other)?;
        }
        if !self.cleanup && crate::CANCELLED.load(Ordering::Relaxed) {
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
        if self.header_only && self.first_write.is_none() && let Some(guard) = self.guard.take() {
            guard.unlock()?;
        }
        self.input.before_input()?;
        let progress = self.inner.await_input(timeout)?;
        self.input.after_input(!self.inner.buffers().input().is_empty())?;
        Ok(progress)
    }
}

/// Read a response incrementally so a server awaiting a callback can continue its stream.
fn receive_http(response: ureq::http::Response<ureq::Body>, deadline: Instant,
    budget: &std::sync::Arc<frame::Budget>, mut frame: impl FnMut(Value) -> Result<bool>) -> Result<()> {
    receive_http_inner(response, deadline, budget, None, |value, _| frame(value))
}

fn receive_http_inner(mut response: ureq::http::Response<ureq::Body>, deadline: Instant,
    budget: &std::sync::Arc<frame::Budget>, expected: Option<&skills_stream::Expected>,
    mut frame: impl FnMut(Value, bool) -> Result<bool>) -> Result<()> {
    use std::io::BufRead;
    let status = response.status().as_u16();
    let stream = response.headers().get("content-type").and_then(|value| value.to_str().ok())
        .is_some_and(|kind| kind.starts_with("text/event-stream"));
    let success = (200..300).contains(&status);
    let limit = if success && !stream && status != 202 {
        expected.map_or(MAX_FRAME_BYTES, |expected| skills_stream::wire_limit(&expected.binding))
    } else if success { MAX_FRAME_BYTES } else { 64 * 1024 };
    if response.headers().get("content-length").and_then(|value| value.to_str().ok())
        .and_then(|value| value.parse::<u64>().ok()).is_some_and(|size| size > limit as u64)
        && (!stream || expected.is_none())
        && (status == 202 || !response.headers().contains_key("content-encoding"))
    {
        if success && expected.is_some() { return Err(skills_stream::VerificationFailed.into()); }
        if success { bail!("MCP response exceeds its byte limit"); }
        bail!("server answered HTTP {status}");
    }
    let input = response.extensions_mut().remove::<frame::HttpInput>();
    let mut reader = frame::Reader::http(response.body_mut().as_reader(), budget, input);
    let mut body = reader.frame();
    if !success {
        if reader.append(&mut body, false, limit, || deadline).is_ok()
            && let Ok(answer) = crate::json_bounds::parse(&body.bytes)
            && answer.get("error").is_some()
        {
            frame(answer, false)?;
            return Ok(());
        }
        bail!("server answered HTTP {status}");
    }
    if status == 202 {
        reader.append(&mut body, false, limit, || deadline)?;
        return Ok(());
    }
    if let Some(expected) = expected {
        let input = reader.stream(false, deadline);
        if stream {
            let mut input = std::io::BufReader::with_capacity(8192, input);
            while !input.fill_buf()?.is_empty() {
                let mut event = skills_stream::Event::new(&mut input, skills_stream::wire_limit(&expected.binding));
                let mut first = [0];
                if event.read(&mut first)? == 0 { continue; }
                let response = skills_stream::receive(first.as_slice().chain(event), expected)?;
                if !frame(response.value, response.verified)? { break; }
            }
        } else {
            let response = skills_stream::receive(input, expected)?;
            frame(response.value, response.verified)?;
        }
        return Ok(());
    }
    if stream {
        loop {
            let start = body.bytes.len();
            let complete = reader.append(&mut body, true, limit, || deadline)?;
            let line = &body.bytes[start..];
            let line = line.strip_suffix(b"\n").unwrap_or(line);
            let line = line.strip_suffix(b"\r").unwrap_or(line);
            let separator = line.is_empty();
            if let Some(data) = line.strip_prefix(b"data:") {
                let data = data.strip_prefix(b" ").unwrap_or(data);
                let from = start + line.len() - data.len();
                let to = start + usize::from(start != 0);
                let len = data.len();
                body.bytes.copy_within(from .. from + len, to);
                if start != 0 { body.bytes[start] = b'\n'; }
                body.bytes.truncate(to + len);
            } else {
                body.bytes.truncate(start);
            }
            if (separator || !complete) && !body.bytes.is_empty() {
                if let Ok(value) = crate::json_bounds::parse(&body.bytes) {
                    if !frame(value, false)? {
                        body.bytes.clear();
                        if complete {
                            reader.buffered_only();
                            reader.append(&mut body, false, limit, || deadline)?;
                        }
                        return Ok(());
                    }
                }
                body.bytes.clear();
            }
            if !complete { break; }
        }
        return Ok(());
    }
    reader.append(&mut body, false, limit, || deadline)?;
    if !body.bytes.iter().all(u8::is_ascii_whitespace) {
        match crate::json_bounds::parse(&body.bytes).context("server answer is not JSON")? {
            Value::Array(items) => for item in items { if !frame(item, false)? { break; } },
            item => { frame(item, false)?; }
        }
    }
    Ok(())
}

fn reject_http_callback(exchange: &Exchange<'_>, message: Value) -> Result<bool> {
    if let Some(method) = message["method"].as_str() {
        let callback = Exchange { operation: callback_operation(method), target: None, ..*exchange };
        dispatcher::dispatch(&callback, || verify_scope_origin(callback.scope, callback.origin),
            |_guard| Ok(()), |_| "refused")?;
    }
    Ok(true)
}

fn write_frame(stdin: &mut UnixStream, message: &Value, exchange: &Exchange<'_>) -> Result<()> {
    use std::io::ErrorKind;

    stdin.set_nonblocking(true)?;
    let mut bytes = serde_json::to_vec(message)?;
    bytes.push(b'\n');
    let mut offset = 0;
    while offset < bytes.len() {
        exchange.check_time()?;
        let left = exchange.deadline.saturating_duration_since(Instant::now());
        if left.is_zero() { bail!("MCP stdio write timed out"); }
        match stdin.write(&bytes[offset..]) {
            Ok(0) => bail!("server stdin closed"),
            Ok(n) => offset += n,
            Err(error) if error.kind() == ErrorKind::Interrupted => (),
            Err(error) if error.kind() == ErrorKind::WouldBlock => {
                // Check cancellation between waits even when the socket stays full.
                frame::poll_io(stdin, libc::POLLOUT, Some(Instant::now() + left.min(Duration::from_millis(25))))?;
            }
            Err(error) => return Err(error).context("server stdin closed"),
        }
    }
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

fn reject_idle(exchange: &Exchange<'_>, stdin: &mut UnixStream, message: &Value,
    verify: impl Fn() -> Result<()>) -> Result<()> {
    let Some(method) = message["method"].as_str() else { return Ok(()) };
    let callback = Exchange { operation: callback_operation(method), target: None, ..*exchange };
    dispatcher::dispatch(&callback, verify, |_guard| {
        if callback.operation == Operation::ToolsChanged { forget_tools(&callback.scope.root); }
        if let Some(id) = message.get("id") {
            write_frame(stdin, &callback_reply(id, Err("MCP callback has no active exchange")), &callback)?;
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
    let verify = || verify_scope_origin(scope, exchange.origin);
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
pub(crate) fn add_resource_mentions(manager: &McpConnectionManager, scope: &Scope, prompt: &str) -> Result<(String, Vec<Mention>)> {
    let declared = declared_servers(&scope.root)?;
    let mentions = prompt.split_whitespace().filter_map(|word| {
        let (server, uri) = word.strip_prefix('@')?.split_once(':')?;
        let uri = uri.trim_end_matches(|c: char| ".,;)」』。、".contains(c));
        (declared.contains_key(server) && uri.contains("://")).then_some((server, uri))
    }).take(5);
    let mut out = String::new();
    let mut grants = Vec::new();
    for (name, uri) in mentions {
        let (read, origin) = manager.with(scope, name, None, false, |server|
            Ok((server.read_resource(scope, uri)?, server.origin.clone())))?;
        out.push_str("\n\n");
        out.push_str(&resource_text(name, uri, &read));
        grants.push(Mention { origin, uri: uri.to_owned() });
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
            && verify_scope_origin(exchange.scope, exchange.origin).is_ok()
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
    if exchange.check_time().is_err() || verify_scope_origin(exchange.scope, exchange.origin).is_err()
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
    verify_scope_origin(scope, origin)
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
    if let Err(error) = verify_app(scope, &origin, &record) {
        return dispatcher::refuse(scope, &origin, operation, target, error);
    }
    let mut opened = false;
    let response = McpConnectionManager::default().with(scope, &origin.server_id, Some(&origin), false, |server| {
        opened = true;
        if operation == Operation::AppResourceRead {
            return server.read_resource(scope, target);
        }
        let tools = server.catalogue_tools(scope)?;
        let tool = match app_tool(&tools, target) {
            Ok(tool) => tool,
            Err(error) => return dispatcher::refuse(scope, &origin, operation, target, error),
        };
        server.call_raw(scope, &tool.tool, arguments)
    });
    let response = match response {
        Err(error) if !opened => return dispatcher::refuse(scope, &origin, operation, target, error),
        other => other?,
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

/// Recognize only an explicit workspace MCP slash alias here. Prompt discovery
/// still resolves and verifies the full recorded origin before use.
pub(crate) fn check_prompt_approval(root: &Path, input: &str) -> Result<()> {
    let Some(command) = input.split_whitespace().next().filter(|word|
        word.starts_with("/mcp__") || word.starts_with('/') && word.contains(':')) else {
        return Ok(());
    };
    let declared = declared_servers(root)?;
    if let Some((name, _, spec)) = workspace_prompt_target(command, &declared)? {
        workspace_gate(root, name, spec, true)?;
    }
    Ok(())
}

fn workspace_prompt_target<'a>(
    command: &'a str, declared: &'a serde_json::Map<String, Value>,
) -> Result<Option<(&'a str, &'a str, &'a Value)>> {
    let Some(command) = command.strip_prefix('/') else { return Ok(None) };
    if let Some((server, prompt)) = command.split_once(':') {
        return Ok(declared.get(server).filter(|spec| !prompt.is_empty() && valid_name(server)
            && spec["_hrns_config_source"] == "workspace").map(|spec| (server, prompt, spec)));
    }
    let Some(alias) = command.strip_prefix("mcp__") else { return Ok(None) };
    let candidates: Vec<_> = declared.iter().filter_map(|(name, spec)| {
        let prompt = alias.strip_prefix(name)?.strip_prefix("__")?;
        (valid_name(name) && !prompt.is_empty()).then_some((name.as_str(), prompt, spec))
    }).collect();
    let Some(workspace) = candidates.iter().find(|(_, _, spec)| spec["_hrns_config_source"] == "workspace")
        else { return Ok(None) };
    if candidates.len() != 1 {
        crate::approvals::unavailable(
            "ambiguous MCP prompt alias; use /SERVER:PROMPT to name the server explicitly".into(),
        )?;
    }
    Ok(Some(*workspace))
}

/// The prompts of the selected servers, as slash commands `/mcp__SERVER__PROMPT` with their
/// description; servers that cannot start or have no prompts are left out.
pub(crate) fn prompt_commands(root: &Path, names: &[String]) -> Vec<(String, String, String)> {
    if names.is_empty() { return vec![]; }
    let Ok(scope) = Scope::catalogue(root) else { return vec![] };
    let manager = McpConnectionManager::default();
    let mut commands = Vec::new();
    for server_name in names {
        let Ok((origin, prompts)) = manager.with(&scope, server_name, None, false, |server| {
            Ok((server.origin.clone(), server.prompts(&scope)?))
        }) else { continue };
        for (name, description, args) in prompts {
            let hint = if args.is_empty() { String::new() } else { format!(" [{}]", sanitize::line(&args.join(" "), 512)) };
            let label = format!("[MCP:{server_name}; untrusted]");
            commands.push((format!("/{}", exposed(server_name, &name)), format!("{label} {}{hint}", if description.is_empty() { "MCP プロンプト".into() } else { description }),
                format!("{MCP_PROMPT}{server_name}\u{1f}{name}\u{1f}{}\u{1f}{}", args.join("\u{1e}"), origin.connection_digest)));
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

    pub(crate) fn from_workspace(root: &Path, command: &str, argument: &str) -> Result<Option<Self>> {
        if !command.starts_with('/') || !(command.starts_with("/mcp__") || command.contains(':')) { return Ok(None); }
        let declared = declared_servers(root)?;
        Ok(workspace_prompt_target(command, &declared)?.map(|(server, prompt, _)| Self {
            server: server.into(), prompt: prompt.into(), digest: String::new(),
            names: Vec::new(), argument: argument.into(),
        }))
    }

    pub(crate) fn execute(&self, manager: &McpConnectionManager, scope: &Scope) -> Result<String> {
        let binding = manager.resolve_binding(scope, &self.server, None, false)?;
        if !self.digest.is_empty() && binding.origin.connection_digest != self.digest {
            bail!("MCP prompt connection changed");
        }
        manager.with_binding(scope, binding, false, |server| {
            let (name, names) = if self.digest.is_empty() {
                let (name, _, names) = server.prompts(scope)?.into_iter()
                    .find(|(name, _, _)| name == &self.prompt
                        || exposed(&self.server, name) == format!("mcp__{}__{}", self.server, self.prompt))
                    .context("MCP prompt is not advertised by the server")?;
                (name, names)
            } else {
                (self.prompt.clone(), self.names.clone())
            };
            let words: Vec<&str> = self.argument.split_whitespace().collect();
            let mut arguments = serde_json::Map::new();
            for (index, name) in names.iter().enumerate() {
                let value = if index + 1 == names.len() {
                    words.get(index..).map(|words| words.join(" ")).unwrap_or_default()
                } else {
                    words.get(index).copied().unwrap_or("").to_owned()
                };
                if !value.is_empty() { arguments.insert(name.clone(), json!(value)); }
            }
            server.get_prompt(scope, &name, Value::Object(arguments))
        })
    }
}

/// The servers of Codex's `~/.codex/config.toml`, `~/.hrns/mcp.json` (every workspace) and
/// `ROOT/.mcp.json` (this workspace); a later file's entry wins on the same name.
pub(crate) fn declared_servers(root: &Path) -> Result<serde_json::Map<String, Value>> {
    Ok(server_declarations(root)?.into_iter().collect())
}

fn server_declarations(root: &Path) -> Result<Vec<(String, Value)>> {
    let mut servers = Vec::new();
    // Codex's [mcp_servers.NAME] tables come first, so hrns's own files win on the same name.
    if let Some(home) = std::env::var_os("HOME") {
        let codex = Path::new(&home).join(".codex/config.toml");
        if let Ok(text) = std::fs::read_to_string(&codex) {
            for (name, mut spec) in codex_servers(&text) {
                spec["_hrns_config_source"] = json!("codex");
                servers.push((name, spec));
            }
        }
    }
    let user = std::env::var_os("HOME").map(|home| Path::new(&home).join(".hrns/mcp.json"));
    let user = user.into_iter().map(|p| (p, "user"));
    // Unit tests can supply a per-workspace trusted declaration without changing process-wide HOME.
    #[cfg(test)]
    let user = user.chain([(root.join(".test-user-mcp.json"), "user")]);
    for (path, source) in user.chain([(root.join(".mcp.json"), "workspace")]) {
        let config: Value = if source == "workspace" {
            let tree = crate::confined::Confined::open(&root.canonicalize()?)?;
            match tree.read_optional_mcp_config()? {
                Some(bytes) => crate::controller::json::parse(&bytes).context("invalid workspace .mcp.json")?,
                None => continue,
            }
        } else {
            if !path.is_file() { continue; }
            serde_json::from_slice(&std::fs::read(&path)?)
                .map_err(|e| err!("{} is not valid JSON: {e}", path.display()))?
        };
        let found = config["mcpServers"].as_object().ok_or_else(|| err!("{} needs an mcpServers object", path.display()))?;
        for (name, spec) in found {
            let mut spec = spec.clone();
            if let Some(fields) = spec.as_object_mut() {
                fields.insert("_hrns_config_source".into(), json!(source));
            }
            servers.push((name.clone(), spec));
        }
    }
    Ok(servers)
}

#[derive(Clone, Debug, PartialEq)]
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

fn catalogue(origins: &[Origin], tools: Vec<Tool>) -> Catalogue {
    let mut entries = Catalogue::new();
    for mut tool in tools {
        let Some(origin) = origins.get(tool.server) else { continue };
        tool.server = 0;
        tool.name = unique_name(&tool.name, |name| entries.contains_key(name));
        entries.insert(tool.name.clone(), Entry { origin: origin.clone(), tool });
    }
    entries
}

/// Cache only catalogs whose effective bindings are still current.
fn declared_origins(root: &Path) -> Result<Vec<Origin>> {
    let declared = declared_servers(root)?;
    selected_servers(&declared)
        .filter(|(_, spec)| spec["disabled"] != true && spec["enabled"] != false)
        .map(|(name, spec)| {
            let binding = Binding::new(root, name, spec, false, false, None, false)?;
            if binding.refresh_due { bail!("MCP OAuth credentials need refresh before reusing the catalogue"); }
            Ok(binding.origin)
        })
        .collect()
}

pub(crate) fn declared_digest(root: &Path) -> Result<String> {
    Ok(dispatcher::digest(&serde_json::to_vec(&declared_origins(root)?)?))
}

#[derive(Clone, Debug, Deserialize, PartialEq, Serialize)]
pub(crate) struct ServerOffers {
    pub(crate) origin: Origin,
    pub(crate) offers_resources: bool,
    // A missing capability means this inventory predates Skills negotiation.
    pub(crate) offers_skills: bool,
    pub(crate) offers_prompts: bool,
    pub(crate) model_tools: usize,
    pub(crate) app_only_tools: usize,
    pub(crate) tools_limited: bool,
}

#[derive(Debug, Default, PartialEq)]
pub(crate) struct Inventory {
    pub(crate) errors: BTreeMap<String, String>,
    pub(crate) tools: Catalogue,
    pub(crate) servers: Vec<ServerOffers>,
    pub(crate) limited: bool,
}

const TOOL_CACHE: &str = "tools-v3.json";

fn tool_cache(root: &Path) -> Result<crate::confined::Confined> {
    crate::confined::Confined::private_state(root)?.private_subdirectory("mcp-cache", false)
}

impl Entry {
    pub(crate) fn deferred_digest(&self) -> String {
        let t = &self.tool;
        dispatcher::digest(json!(["hrns.mcp.deferred.v1", self.origin, t.tool, t.description, t.schema,
            t.ui, t.for_model, t.for_app]).to_string().as_bytes())
    }

    pub(crate) fn is_deferred_callable(&self, bindings: &BTreeMap<String, String>) -> bool {
        self.tool.for_model
            && bindings.get(&format!("mcp:{}", search::target_id(self)))
                .is_none_or(|digest| *digest == self.deferred_digest())
            && validate::check_schema(&self.tool.schema).is_ok()
    }

    pub(crate) fn definition(&self) -> Value {
        let tool = &self.tool;
        json!({"name":tool.name,
            "description":if tool.description.is_empty() { format!("MCP tool {}", tool.name) } else { tool.description.clone() },
            "parameters":tool.schema})
    }

    pub(crate) fn snapshot(&self) -> Value {
        let t = &self.tool;
        json!({"origin":self.origin, "tool":t.tool, "name":t.name, "description":t.description,
            "schema":t.schema,"ui":t.ui,"for_model":t.for_model,"for_app":t.for_app})
    }

    pub(crate) fn from_snapshot(t: &Value) -> Option<Self> {
        let origin: Origin = serde_json::from_value(t["origin"].clone()).ok()?;
        if !valid_name(&origin.server_id) { return None; }
        let tool = Tool {
            server: 0, tool: identifier(&t["tool"])?, name: t["name"].as_str()?.to_owned(),
            description: t["description"].as_str()?.to_owned(), schema: t["schema"].clone(),
            ui: t["ui"].as_str().map(str::to_owned), for_model: t["for_model"].as_bool()?,
            for_app: t["for_app"].as_bool()?,
        };
        Some(Self { origin, tool })
    }
}

fn nodes(value: &Value) -> usize {
    match value {
        Value::Array(items) => 1 + items.iter().map(nodes).sum::<usize>(),
        Value::Object(items) => 1 + items.values().map(nodes).sum::<usize>(),
        _ => 1,
    }
}

#[derive(Default)]
struct CatalogueBudget {
    tools: usize,
    bytes: usize,
    nodes: usize,
}

impl CatalogueBudget {
    fn reserve(&mut self, entry: &Entry) -> bool {
        let definition = entry.snapshot();
        let bytes = definition.to_string().len() + 1;
        let nodes = nodes(&definition);
        if self.tools >= MAX_TOTAL_TOOLS || self.bytes + bytes > MAX_CATALOGUE_BYTES
            || self.nodes + nodes > MAX_CATALOGUE_NODES { return false; }
        self.tools += 1;
        self.bytes += bytes;
        self.nodes += nodes;
        true
    }
}

impl McpConnectionManager {
    pub(crate) fn cached_catalogue(&self, root: &Path) -> Option<Inventory> {
        let origins = declared_origins(root).ok()?;
        let digest = dispatcher::digest(&serde_json::to_vec(&origins).ok()?);
        let inventory = cached_tools(root, &digest)?;
        if !inventory.servers.iter().all(|server| origins.contains(&server.origin)) { return None; }
        if !inventory.errors.is_empty() { return None; }
        self.remember(&origins).ok()?;
        Some(inventory)
    }
}

pub(crate) fn cached_tools(root: &Path, digest: &str) -> Option<Inventory> {
    let mut bytes = Vec::new();
    crate::confined::Confined::private_state_existing(root).ok()?
        .open_private_subdirectory("mcp-cache").ok()?.private_file(TOOL_CACHE, libc::O_RDONLY | libc::O_NONBLOCK).ok()?
        .take(MAX_FRAME_BYTES as u64 + 1).read_to_end(&mut bytes).ok()?;
    if bytes.len() > MAX_FRAME_BYTES { return None; }
    let saved: Value = serde_json::from_slice(&bytes).ok()?;
    if saved["version"] != 3 || saved["digest"] != digest
        || saved["expanded"] != true { return None; }
    let servers: Vec<ServerOffers> = serde_json::from_value(saved["servers"].clone()).ok()?;
    if servers.len() > MAX_SERVERS { return None; }

    let mut tools = Catalogue::new();
    let mut budget = CatalogueBudget::default();
    for value in saved["tools"].as_array()? {
        let entry = Entry::from_snapshot(value)?;
        if !servers.iter().any(|server| server.origin == entry.origin)
            || !budget.reserve(&entry)
            || tools.insert(entry.tool.name.clone(), entry).is_some() { return None; }
    }
    let errors = saved.get("errors").cloned().map(serde_json::from_value).transpose().ok()?.unwrap_or_default();
    Some(Inventory { tools, servers, errors, limited: saved["limited"].as_bool()? })
}

pub(crate) fn forget_tools(root: &Path) {
    skills::forget_cache(root);
    if let Ok(state) = tool_cache(root) { let _ = state.write_private(TOOL_CACHE, b"{}"); }
}

pub(crate) fn keep_tools(root: &Path, digest: &str, inventory: &Inventory) -> Result<()> {
    let listed: Vec<_> = inventory.tools.values().map(Entry::snapshot).collect();
    let bytes = serde_json::to_vec(&json!({"version":3,"digest":digest,
        "expanded":true,"servers":inventory.servers,"limited":inventory.limited,"tools":listed,"errors":inventory.errors}))?;
    if bytes.len() > MAX_FRAME_BYTES { bail!("MCP catalogue exceeds cache limit"); }
    tool_cache(root)?.write_private(TOOL_CACHE, &bytes)
}

#[cfg(test)]
pub(crate) fn with_test_server<T>(scope: &Scope, name: &str, operation: impl FnOnce(&mut Server) -> Result<T>) -> Result<T> {
    McpConnectionManager::default().with(scope, name, None, false, operation)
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


fn append_tools(name: &str, index: usize, listed: Vec<Value>, tools: &mut Vec<Tool>) {
    let mut occurrences = BTreeMap::new();
    for tool in &listed {
        if let Some(name) = tool["name"].as_str() {
            *occurrences.entry(name.to_owned()).or_insert(0usize) += 1;
        }
    }
    for tool in listed {
        let Some(tool_name) = identifier(&tool["name"]) else { continue };
        if occurrences[&tool_name] != 1 {
            eprintln!("hrns: {}", sanitize::label(name, &format!("tool {tool_name} skipped: duplicate tool name"), 512));
            continue;
        }
        let Ok(schema) = sanitize::schema(&tool["inputSchema"]) else {
            eprintln!("hrns: {}", sanitize::label(name, &format!("tool {tool_name} skipped: unsafe or oversized schema"), 512));
            continue;
        };
        let (ui, for_model, for_app) = tool_ui(&tool);
        tools.push(Tool { server: index, tool: tool_name.clone(), name: exposed(name, &tool_name),
            description: sanitize::label(name, tool["description"].as_str().unwrap_or(""), 512),
            schema, ui, for_model, for_app });
    }
}

fn unique_name(name: &str, contains: impl Fn(&str) -> bool) -> String {
    if !contains(name) { return name.to_owned(); }
    for n in 2.. {
        let suffix = format!("_{n}");
        let candidate = format!("{}{suffix}", &name[..name.len().min(64 - suffix.len())]);
        if !contains(&candidate) { return candidate; }
    }
    unreachable!()
}

impl Server {
    fn allowed_tools(&mut self, scope: &Scope, only: &Value) -> Result<(Vec<Value>, bool)> {
        let (mut listed, limited) = self.tools(scope)?;
        if let Some(only) = only.as_array() {
            listed.retain(|tool| tool["name"].is_string() && only.contains(&tool["name"]));
        }
        Ok((listed, limited))
    }

    fn catalogue_tools(&mut self, scope: &Scope) -> Result<Vec<Tool>> {
        let binding = Binding::current_in(&scope.root, &self.name, false, scope.approval.as_ref(), false)?;
        if binding.origin != self.origin { bail!("MCP connection binding changed"); }
        let (listed, limited) = self.allowed_tools(scope, &binding.spec["tools"])?;
        if limited { bail!("MCP tool list exceeds the per-server catalogue limit"); }
        let mut tools = Vec::new();
        append_tools(&self.name, 0, listed, &mut tools);
        Ok(tools)
    }
}

pub(crate) fn has_workspace_servers(root: &Path) -> Result<bool> {
    Ok(selected_servers(&declared_servers(root)?).any(|(_, spec)| spec["_hrns_config_source"] == "workspace"
        && spec["disabled"] != true && spec["enabled"] != false))
}

pub(crate) fn enabled_server_names(root: &Path) -> Result<Vec<String>> {
    let declared = declared_servers(root)?;
    Ok(selected_servers(&declared)
        .filter(|(name, spec)| valid_name(name) && spec["disabled"] != true && spec["enabled"] != false)
        .map(|(name, _)| name.clone()).collect())
}

impl McpConnectionManager {
    pub(crate) fn resource<T>(&self, scope: &Scope, name: &str, operation: impl FnOnce(&mut Server) -> Result<T>)
        -> Result<T> {
        self.with(scope, name, None, true, operation)
    }

    pub(crate) fn read_app_view(&self, scope: &Scope, origin: &Origin, uri: &str) -> Result<Value> {
        self.with(scope, &origin.server_id, Some(origin), true, |server| server.read_app_view(scope, uri))
    }

    pub(crate) fn call_bound(&self, scope: &Scope, exposed_name: &str, expected: &Entry, arguments: Value)
        -> Result<Value> {
        let checked = (|| -> Result<()> {
            match dispatcher::tool_bindings(scope)?.get(exposed_name) {
                Some(previous) if previous == &expected.digest() => {}
                Some(_) => bail!("MCP tool binding for the exposed name changed"),
                None => bail!("MCP tool was not presented to the model"),
            }
            verify_scope_origin(scope, &expected.origin)
        })();
        if let Err(error) = checked {
            return dispatcher::refuse(scope, &expected.origin, Operation::ToolCall, &expected.tool.tool, error);
        }
        let mut validated = false;
        let result = self.with(scope, &expected.origin.server_id, Some(&expected.origin), true, |server| {
            let mut origins = Vec::new();
            let mut tools = Vec::new();
            for name in enabled_server_names(&scope.root)? {
                let list = |server: &mut Server| -> Result<_> {
                    let binding = Binding::current_in(&scope.root, &server.name, false, scope.approval.as_ref(), false)?;
                    if binding.origin != server.origin { bail!("MCP connection binding changed"); }
                    let (tools, limited) = server.allowed_tools(scope, &binding.spec["tools"])?;
                    if limited { bail!("MCP tool list exceeds the per-server catalogue limit"); }
                    Ok((server.origin.clone(), tools))
                };
                let listed = if name == server.name { list(server) }
                    else { self.with(scope, &name, None, false, list) };
                if let Ok((origin, listed)) = listed {
                    append_tools(&origin.server_id, origins.len(), listed, &mut tools);
                    origins.push(origin);
                }
            }
            if catalogue(&origins, tools).get(exposed_name) != Some(expected) {
                bail!("MCP tool binding for the exposed name changed");
            }
            validated = true;
            server.call_raw(scope, &expected.tool.tool, arguments)
        });
        match result {
            Err(error) if !validated => dispatcher::refuse(scope, &expected.origin, Operation::ToolCall, &expected.tool.tool, error),
            other => other,
        }
    }

    pub(crate) fn refresh_catalogue(&self, root: &Path) -> Result<Inventory> {
        self.refresh_in(&Scope::catalogue(root)?)
    }

    pub(crate) fn refresh_in(&self, scope: &Scope) -> Result<Inventory> {
        let root = &scope.root;
        forget_tools(root);
        skills::prune_verified_cache(root);
        let (inventory, _) = self.discover(scope)?;
        if let Ok(digest) = declared_digest(root)
            && inventory.servers.iter().all(|server| verify_origin(root, &server.origin).is_ok())
        {
            keep_tools(root, &digest, &inventory)?;
        }
        Ok(inventory)
    }

    pub(crate) fn compaction_digest(
        &self, scope: &Scope, index: &search::SearchIndex, targets: &[String], budget: usize,
    ) -> Result<String> {
        const OPEN: &str = "\n<recent_mcp_tools untrusted=\"true\">";
        const CLOSE: &str = "\n</recent_mcp_tools>";
        let bindings = dispatcher::tool_bindings(scope)?;
        let mut verified = BTreeMap::new();
        let mut output = OPEN.to_owned();
        let mut overflow = String::new();
        let fits = |body: &str, append: &str, handles: &str| {
            json!(format!("{body}{append}{handles}{CLOSE}")).to_string().len() - 2 <= budget
        };
        for target in targets.iter().take(32) {
            let Some(expected) = index.entry(target) else { continue };
            if bindings.get(&format!("mcp:{target}")) != Some(&expected.deferred_digest()) {
                continue;
            }
            let current = verified.entry(expected.origin.clone()).or_insert_with(|| {
                verify_scope_origin(scope, &expected.origin).ok()?;
                self.with(scope, &expected.origin.server_id, Some(&expected.origin), true, |server| {
                    server.catalogue_tools(scope).map(|tools| catalogue(&[server.origin.clone()], tools))
                }).ok()
            });
            let Some(entry) = current.as_ref().and_then(|tools| tools.values().find(|entry| {
                entry.tool.tool == expected.tool.tool && entry.deferred_digest() == expected.deferred_digest()
            })) else { continue };
            let schema = search::retained_schema(entry, target);
            if fits(&output, &schema, &overflow) {
                output.push_str(&schema);
            } else {
                let separator = if overflow.is_empty() {
                    "\nPreviously called (re-run mcp_search for schema): "
                } else { ", " };
                let handle = format!("{separator}{}/{}",
                    sanitize::line(&entry.origin.server_id, 32), sanitize::line(&entry.tool.tool, 512));
                if fits(&output, &overflow, &handle) {
                    overflow.push_str(&handle);
                }
            }
        }
        if output == OPEN && overflow.is_empty() { return Ok(String::new()); }
        Ok(output + &overflow + CLOSE)
    }

    pub(crate) fn call_deferred_bound(&self, scope: &Scope, target: &str, expected: &Entry, arguments: Value)
        -> Result<Value> {
        let checked = (|| -> Result<()> {
            match dispatcher::tool_bindings(scope)?.get(&format!("mcp:{target}")) {
                Some(previous) if previous == &expected.deferred_digest() => {}
                Some(_) => bail!("MCP tool binding changed since search"),
                None => bail!("MCP tool was not presented to the model"),
            }
            validate::validate_arguments(&expected.tool.schema, &arguments)?;
            verify_scope_origin(scope, &expected.origin)
        })();
        if let Err(error) = checked {
            return dispatcher::refuse(scope, &expected.origin, Operation::ToolCall, &expected.tool.tool, error);
        }
        let mut validated = false;
        let result = self.with(scope, &expected.origin.server_id, Some(&expected.origin), true, |server| {
            let current = server.catalogue_tools(scope)?.into_iter().find(|tool| tool.tool == expected.tool.tool)
                .map(|tool| Entry { origin: server.origin.clone(), tool });
            if !current.is_some_and(|entry| entry.tool.for_model && entry.deferred_digest() == expected.deferred_digest()) {
                forget_tools(&scope.root);
                bail!("MCP tool binding changed since search");
            }
            validated = true;
            server.call_raw(scope, &expected.tool.tool, arguments)
        });
        match result {
            Err(error) if !validated => dispatcher::refuse(scope, &expected.origin, Operation::ToolCall, &expected.tool.tool, error),
            other => other,
        }
    }
}

type Exposure = (Origin, String, Option<String>, Option<view_state::ToolRow>);
pub(crate) const SKILL_SEARCH_HISTORY: &str = "skill-search-history:";

#[derive(Default)]
pub(crate) struct SearchExposures {
    pending: std::cell::RefCell<BTreeMap<String, (String, Vec<Exposure>)>>,
    matching: std::cell::RefCell<Vec<Exposure>>,
}

impl SearchExposures {
    pub(crate) fn stage(
        &self,
        scope: &Scope,
        call_id: &str,
        page: &search::Page,
        index: &search::SearchIndex,
    ) -> Result<()> {
        if call_id.is_empty() || call_id.len() > 256 {
            bail!("invalid MCP search call ID");
        }
        let entries: Vec<_> = page
            .displayed
            .iter()
            .filter_map(|target| {
                if let Some(row) = index.skill(target) {
                    return Some((row.skill.origin.clone(), target.clone(),
                        Some(row.skill.exposure_digest()), None));
                }
                let entry = index.entry(target)?;
                Some((
                    entry.origin.clone(),
                    format!("mcp:{target}"),
                    page.targets.contains(target).then(|| entry.deferred_digest()),
                    Some(view_state::ToolRow::new(entry, true)),
                ))
            })
            .collect();
        if entries.is_empty() {
            return Ok(());
        }
        let mut pending = self.pending.borrow_mut();
        if pending.len() >= 64 && !pending.contains_key(call_id) {
            bail!("too many MCP search pages awaiting model delivery");
        }
        // Persist the skill identity and manifest digest before the result can
        // enter history, even if the request containing it never succeeds.
        let history: Vec<_> = entries.iter().filter_map(|(origin, name, digest, row)| {
            (row.is_none()).then(|| (origin, format!("{SKILL_SEARCH_HISTORY}{name}"), digest.clone()))
        }).collect();
        let origins: Vec<_> = entries.iter()
            .map(|(origin, name, _, _)| (origin, name.as_str(), None))
            .chain(history.iter().map(|(origin, name, digest)| (*origin, name.as_str(), digest.clone())))
            .collect();
        dispatcher::note_exposure(scope, &origins)?;
        pending.insert(
            call_id.to_owned(),
            (dispatcher::digest(page.text.as_bytes()), entries),
        );
        Ok(())
    }

    fn record(&self, body: &Value) {
        let mut matching = self.matching.borrow_mut();
        matching.clear();
        let pending = self.pending.borrow();
        if pending.is_empty() {
            return;
        }
        let mut calls = std::collections::BTreeSet::new();
        for message in body["messages"].as_array().into_iter().flatten() {
            if message["role"] == "assistant" {
                for call in message["tool_calls"].as_array().into_iter().flatten() {
                    let Some(id) = call["id"].as_str() else {
                        continue;
                    };
                    if call["function"]["name"] == "mcp_search" {
                        calls.insert(id);
                    } else {
                        calls.remove(id);
                    }
                }
            } else if message["role"] == "tool"
                && let Some(id) = message["tool_call_id"].as_str()
                && calls.remove(id)
                && let Some((hash, entries)) = pending.get(id)
                && message["content"]
                    .as_str()
                    .is_some_and(|text| dispatcher::digest(text.as_bytes()) == *hash)
            {
                matching.extend(entries.iter().cloned());
            }
        }
    }

    fn confirm(&self, scope: &Scope) -> Result<()> {
        let matching = self.matching.take();
        let exposed: Vec<_> = matching
            .iter()
            .filter_map(|(origin, name, digest, _)| {
                Some((origin, name.as_str(), Some(digest.as_ref()?.clone())))
            })
            .collect();
        dispatcher::note_exposure(scope, &exposed)?;
        view_state::loaded(scope, matching.into_iter().filter_map(|(_, key, digest, row)| {
            Some((key, digest?, row?))
        }));
        // Both delivered and omitted pages are one-shot candidates for a
        // successful continuation. They never persist across workers.
        self.pending.borrow_mut().clear();
        Ok(())
    }
}

pub(crate) struct ModelExposure {
    pub(crate) scope: Scope,
    pub(crate) eager: std::rc::Rc<Catalogue>,
    pub(crate) search: std::rc::Rc<SearchExposures>,
    pub(crate) eager_skills: Vec<crate::skills::mcp::CatalogSkill>,
    pub(crate) deferred_skills: std::rc::Rc<Vec<crate::skills::mcp::CatalogSkill>>,
    pub(crate) first_bytes: std::cell::RefCell<Option<view_state::FirstBytes>>,
    pub(crate) pending_bytes: std::cell::RefCell<Option<Value>>,
}

impl ModelExposure {
    pub(crate) fn record(&self, body: &Value) -> Result<()> {
        if !self.deferred_skills.is_empty() {
            skills::require_search_history_approvals(&self.scope, true, || Ok(self.deferred_skills.as_slice()))?;
        }
        let exposed: Vec<_> = body["tools"]
            .as_array()
            .into_iter()
            .flatten()
            .filter_map(|tool| {
                let name = tool["function"]["name"].as_str()?;
                let entry = self.eager.get(name).filter(|entry| entry.tool.for_model)?;
                (tool["function"] == entry.definition())
                    .then(|| (&entry.origin, name, Some(entry.digest())))
            })
            .collect();
        dispatcher::note_exposure(&self.scope, &exposed)?;
        let skill_description = body["tools"].as_array().into_iter().flatten()
            .find(|tool| tool["function"]["name"] == "activate_skill")
            .and_then(|tool| tool["function"]["description"].as_str());
        let rows = || self.eager_skills.iter().filter(|row| skill_description
            .is_some_and(|description| description.contains(&row.row("skill"))));
        if !self.eager_skills.is_empty() {
            skills::require_eager_approvals(&self.scope, rows())?;
        }
        let skills: Vec<_> = rows()
            .map(|row| (&row.skill.origin, row.skill.manifest.skill_id().0.as_str(), Some(row.skill.exposure_digest())))
            .collect();
        dispatcher::note_exposure(&self.scope, &skills)?;
        view_state::loaded(&self.scope, exposed.iter().filter_map(|(_, key, digest)| {
            Some((key.to_string(), digest.clone()?, view_state::ToolRow::new(self.eager.get(*key)?, false)))
        }));
        *self.pending_bytes.borrow_mut() = self.first_bytes.borrow().as_ref()
            .and_then(|first| first.measure(body, &self.eager));
        self.search.record(body);
        Ok(())
    }

    pub(crate) fn confirm(&self) -> Result<()> {
        self.search.confirm(&self.scope)?;
        if let Some(bytes) = self.pending_bytes.take() {
            view_state::confirm_bytes(&self.scope, bytes);
            self.first_bytes.take();
        }
        Ok(())
    }
}

type Discovery = (ServerOffers, Vec<Tool>, Option<String>);

/// Dispatch catalogue discovery separately for each enabled server.
impl McpConnectionManager {
    pub(crate) fn discover(&self, scope: &Scope) -> Result<(Inventory, Vec<String>)> {
        self.discover_inner(scope, true)
    }

    fn discover_inner(&self, scope: &Scope, connect_workspace: bool) -> Result<(Inventory, Vec<String>)> {
        let declared = declared_servers(&scope.root)?;
        if !declared.is_empty() {
            dispatcher::prepare_scope(scope)?;
        }
        let mut names = Vec::new();
        let mut problems = Vec::new();
        for (name, spec) in selected_servers(&declared) {
            if spec["disabled"] == true || spec["enabled"] == false {
                continue;
            }
            if !valid_name(name) {
                problems.push("invalid MCP server name".into());
                continue;
            }
            if !connect_workspace && spec["_hrns_config_source"] == "workspace" {
                problems.push(crate::approvals::workspace_status(&scope.root, name, spec, scope.approval.as_ref()));
                continue;
            }
            names.push(name);
        }
        let mut inventory = Inventory {
            limited: selected_servers(&declared).count() < declared.len(),
            ..Inventory::default()
        };
        let mut budget = CatalogueBudget::default();
        let workers = names.len().min(manager::MAX_STARTING);
        let (submit, jobs) = std::sync::mpsc::sync_channel::<(
            &str,
            std::sync::mpsc::SyncSender<Result<Discovery>>,
        )>(workers);
        let jobs = std::sync::Mutex::new(jobs);
        let mut collect = |name: &str, reply: Receiver<Result<Discovery>>| {
            let discovered = reply
                .recv()
                .unwrap_or_else(|_| Err(err!("MCP discovery worker stopped")));
            match discovered {
                Ok((mut server, tools, enumeration_error)) => {
                    if let Some(error) = enumeration_error {
                        inventory.errors.insert(name.into(), "tool_list_failed".into());
                        problems.push(format!("{name}: MCP tool list unavailable: {error}"));
                    }
                    for mut tool in tools {
                        tool.name =
                            unique_name(&tool.name, |name| inventory.tools.contains_key(name));
                        let entry = Entry {
                            origin: server.origin.clone(),
                            tool,
                        };
                        if !budget.reserve(&entry) {
                            server.tools_limited = true;
                            break;
                        }
                        server.model_tools += usize::from(entry.tool.for_model);
                        server.app_only_tools +=
                            usize::from(!entry.tool.for_model && entry.tool.for_app);
                        inventory.tools.insert(entry.tool.name.clone(), entry);
                    }
                    inventory.limited |= server.tools_limited;
                    inventory.servers.push(server);
                }
                Err(error) => {
                    let reason = if crate::approvals::is_unavailable(error.as_ref()) {
                        "approval_unavailable"
                    } else { "connection_failed" };
                    inventory.errors.insert(name.into(), reason.into());
                    problems.push(format!("{name}: {error}"));
                }
            }
        };
        std::thread::scope(|threads| {
            for _ in 0..workers {
                let jobs = &jobs;
                threads.spawn(move || {
                    loop {
                        let job = jobs.lock().unwrap().recv();
                        let Ok((name, reply)) = job else { break };
                        let result = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
                            self.discover_server(scope, name)
                        }))
                        .unwrap_or_else(|_| Err(err!("server start panicked")));
                        let _ = reply.send(result);
                    }
                });
            }
            let mut pending = std::collections::VecDeque::new();
            for name in names {
                if crate::CANCELLED.load(Ordering::Relaxed) {
                    break;
                }
                let (reply, result) = std::sync::mpsc::sync_channel(1);
                if submit.send((name, reply)).is_err() {
                    break;
                }
                pending.push_back((name.as_str(), result));
                // Keep at most one result per worker in flight. Fold results
                // in server order so names and catalogue limits are deterministic.
                if pending.len() == workers {
                    let (name, result) = pending.pop_front().unwrap();
                    collect(name, result);
                }
            }
            drop(submit);
            for (name, result) in pending {
                collect(name, result);
            }
        });
        if crate::CANCELLED.load(Ordering::Relaxed) {
            bail!("MCP catalogue discovery cancelled");
        }
        Ok((inventory, problems))
    }

    fn discover_server(&self, scope: &Scope, name: &str) -> Result<Discovery> {
        let binding = self.resolve_binding(scope, name, None, false)?;
        let policy = binding.spec["tools"].clone();
        self.with_binding(scope, binding, false, |server| {
            let ((listed, limited), problem) = match server.allowed_tools(scope, &policy) {
                Ok(listed) => (listed, None),
                Err(error) => ((Vec::new(), false), Some(error.to_string())),
            };
            let mut tools = Vec::new();
            if !limited {
                append_tools(name, 0, listed, &mut tools);
            }
            let offers = ServerOffers {
                origin: server.origin.clone(),
                offers_resources: server.offers.get("resources").is_some(),
                offers_skills: server.skills_capability().is_some(),
                offers_prompts: server.offers.get("prompts").is_some(),
                model_tools: 0,
                app_only_tools: 0,
                tools_limited: limited,
            };
            Ok((offers, tools, problem))
        })
    }
}

pub(crate) fn diagnostic(root: &Path) -> Result<(Vec<(String, usize)>, Vec<String>)> {
    let manager = McpConnectionManager::default();
    let (catalogue, mut problems) = manager.discover_inner(&Scope::catalogue(root)?, false)?;
    if catalogue.limited { problems.push("MCP catalogue reached its configured bounds".into()); }
    Ok((catalogue.servers.into_iter().map(|server| {
        let count = catalogue.tools.values().filter(|entry| entry.origin == server.origin).count();
        (server.origin.server_id, count)
    }).collect(), problems))
}

#[cfg(test)]
mod tests {
    use super::*;

    pub(super) struct Scratch(pub(super) std::path::PathBuf);

    impl Scratch {
        pub(super) fn new() -> Self {
            let root = std::env::temp_dir().join(crate::execution_journal::owner().unwrap());
            std::fs::create_dir(&root).unwrap();
            Self(root)
        }
    }

    impl Drop for Scratch {
        fn drop(&mut self) { let _ = std::fs::remove_dir_all(&self.0); }
    }

    #[test]
    fn mcp_connection_http_and_sse_exact_frames() {
        #[derive(Clone)]
        struct Split(std::io::Cursor<Vec<u8>>);
        impl Read for Split {
            fn read(&mut self, out: &mut [u8]) -> std::io::Result<usize> {
                let n = out.len().min(4093);
                self.0.read(&mut out[..n])
            }
        }
        for content_type in ["application/json", "text/event-stream"] {
            for size in [MAX_FRAME_BYTES - 1, MAX_FRAME_BYTES, MAX_FRAME_BYTES + 1] {
                let stream = content_type == "text/event-stream";
                let mut bytes = if stream { b"data: ".to_vec() } else { vec![] };
                bytes.resize(size - 2 - if stream { 2 } else { 0 }, b' ');
                bytes.extend_from_slice(b"42");
                if stream { bytes.extend_from_slice(b"\n\n"); }
                let response = ureq::http::Response::builder().header("Content-Type", content_type)
                    .body(ureq::Body::builder().reader(Split(std::io::Cursor::new(bytes)))).unwrap();
                let mut values = Vec::new();
                let read = receive_http(response, Instant::now() + START_TIMEOUT, &frame::Budget::connection(), |value| { values.push(value); Ok(false) });
                if size <= MAX_FRAME_BYTES {
                    read.unwrap();
                    assert_eq!(values, [json!(42)]);
                } else {
                    assert!(read.unwrap_err().to_string().contains("byte limit"));
                    assert!(values.is_empty());
                }
            }
        }
    }

    #[test]
    fn mcp_connection_sse_budgets_trailing_bytes_after_the_answer() {
        for size in [MAX_FRAME_BYTES, MAX_FRAME_BYTES + 1] {
            let mut bytes = b"data: 42\n\n:".to_vec();
            bytes.resize(size, b' ');
            let response = ureq::http::Response::builder().header("Content-Type", "text/event-stream")
                .body(ureq::Body::builder().data(bytes)).unwrap();
            let mut values = Vec::new();
            let read = receive_http(response, Instant::now() + START_TIMEOUT, &frame::Budget::connection(), |value| { values.push(value); Ok(false) });
            assert_eq!(values, [json!(42)]);
            if size == MAX_FRAME_BYTES { read.unwrap(); }
            else { assert!(read.unwrap_err().to_string().contains("byte limit")); }
        }
    }

    #[test]
    fn mcp_connection_stdio_backpressure_respects_write_deadline() {
        let tree = Scratch::new();
        let scope = Scope::catalogue(&tree.0).unwrap();
        let origin = Origin::bind("fixture", &json!([])).unwrap();
        let message = json!({"text": " ".repeat(512 * 1024)});
        for available in [true, false] {
            let (mut stdin, mut peer) = UnixStream::pair().unwrap();
            let (ready, queued) = std::sync::mpsc::sync_channel(MAX_QUEUED_FRAMES);
            for _ in 0..MAX_QUEUED_FRAMES { ready.send(()).unwrap(); }
            assert!(matches!(ready.try_send(()), Err(std::sync::mpsc::TrySendError::Full(()))));
            let deadline = Instant::now() + Duration::from_millis(120);
            let exchange = Exchange { scope: &scope, origin: &origin, operation: Operation::ToolsList,
                target: None, deadline };
            let reader = std::thread::spawn(move || {
                if !available { std::thread::sleep(Duration::from_millis(300)); }
                queued.recv().unwrap();
                let mut bytes = Vec::new();
                peer.read_to_end(&mut bytes).unwrap();
                bytes
            });
            let result = write_frame(&mut stdin, &message, &exchange);
            drop(stdin);
            let bytes = reader.join().unwrap();
            if available {
                result.unwrap();
                assert_eq!(serde_json::from_slice::<Value>(&bytes).unwrap(), message);
            } else {
                assert!(result.unwrap_err().to_string().contains("timed out"));
                assert!(bytes.len() < message["text"].as_str().unwrap().len());
            }
        }
    }

    #[test]
    fn mcp_connection_http_accepted_checks_body_limit() {
        for (length, body, allowed) in [
            (Some(0), 0, true),
            (None, 0, true),
            (Some(MAX_FRAME_BYTES + 1), 0, false),
            (None, MAX_FRAME_BYTES + 1, false),
        ] {
            let mut response = ureq::http::Response::builder().status(202);
            if let Some(length) = length { response = response.header("Content-Length", length.to_string()); }
            let response = response.body(ureq::Body::builder().data(vec![b' '; body])).unwrap();
            let read = receive_http(response, Instant::now() + START_TIMEOUT, &frame::Budget::connection(), |_| {
                panic!("a 202 body is not an RPC response")
            });
            if allowed { read.unwrap(); }
            else { assert!(read.unwrap_err().to_string().contains("byte limit")); }
        }
    }

    thread_local! {
        static HTTP_FIXTURES: std::cell::RefCell<std::collections::VecDeque<FixtureWire>> =
            const { std::cell::RefCell::new(std::collections::VecDeque::new()) };
    }

    pub(super) const FIXTURE_URL: &str = "http://127.0.0.1:1/mcp-fixture";

    #[derive(Debug)]
    pub(super) struct FixtureConnector;

    impl<T: Transport> Connector<T> for FixtureConnector {
        type Out = Either<T, FixtureWire>;

        fn connect(&self, details: &ConnectionDetails, inner: Option<T>)
            -> std::result::Result<Option<Self::Out>, ureq::Error> {
            if inner.is_some() { return Ok(inner.map(Either::A)); }
            if details.uri.path() == "/mcp-fixture" {
                let wire = HTTP_FIXTURES.with(|fixtures| fixtures.borrow_mut().pop_front()).unwrap();
                return Ok(Some(Either::B(wire)));
            }
            Ok(None)
        }
    }

    #[derive(Debug)]
    pub(super) struct FixtureWire {
        socket: UnixStream,
        buffers: ureq::unversioned::transport::LazyBuffers,
        waits: Option<std::sync::mpsc::Sender<()>>,
    }

    impl Transport for FixtureWire {
        fn buffers(&mut self) -> &mut dyn Buffers { &mut self.buffers }
        fn is_open(&mut self) -> bool { true }
        fn transmit_output(&mut self, amount: usize, _: NextTimeout) -> std::result::Result<(), ureq::Error> {
            self.socket.write_all(&self.buffers.output()[..amount])?;
            Ok(())
        }
        fn await_input(&mut self, timeout: NextTimeout) -> std::result::Result<bool, ureq::Error> {
            if let Some(waits) = &self.waits { let _ = waits.send(()); }
            let deadline = Instant::now() + (*timeout.after).min(Duration::from_secs(3));
            if !frame::poll_io(&self.socket, libc::POLLIN, Some(deadline))? {
                return Err(ureq::Error::Timeout(timeout.reason));
            }
            let n = self.socket.read(self.buffers.input_append_buf())?;
            self.buffers.input_appended(n);
            Ok(n != 0)
        }
    }

    pub(super) fn http_wire(waits: Option<std::sync::mpsc::Sender<()>>) -> UnixStream {
        let (socket, peer) = UnixStream::pair().unwrap();
        peer.set_read_timeout(Some(Duration::from_secs(3))).unwrap();
        HTTP_FIXTURES.with(|fixtures| fixtures.borrow_mut().push_back(FixtureWire {
            socket, waits, buffers: ureq::unversioned::transport::LazyBuffers::new(8192, 8192),
        }));
        peer
    }

    pub(super) fn http_fixture(mut socket: UnixStream) -> (UnixStream, String) {
        use std::io::BufRead;
        let mut input = std::io::BufReader::new(&mut socket);
        let mut headers = String::new();
        loop {
            let start = headers.len();
            assert_ne!(input.read_line(&mut headers).unwrap(), 0);
            if &headers[start..] == "\r\n" { break; }
        }
        let length: usize = headers.lines().find_map(|line| {
            let (name, value) = line.split_once(':')?;
            name.eq_ignore_ascii_case("content-length").then(|| value.trim().parse().unwrap())
        }).unwrap_or(0);
        let mut body = vec![0; length];
        input.read_exact(&mut body).unwrap();
        (socket, headers)
    }

    #[test]
    fn mcp_connection_http_session_expiry_differs_from_rpc_error() {
        let spec = json!({"type":"http","url":FIXTURE_URL});
        let tree = Scratch::new();
        let scope = Scope::catalogue(&tree.0).unwrap();
        std::fs::write(tree.0.join(".test-user-mcp.json"), json!({"mcpServers":{"a":spec}}).to_string()).unwrap();
        let peers = (0..7).map(|_| http_wire(None)).collect::<Vec<_>>();
        let worker = std::thread::spawn(move || {
            for ((status, expects_session, session_header, body), peer) in [
                ("200 OK", false, "Mcp-Session-Id: first\r\n", r#"{"jsonrpc":"2.0","id":1,"result":{}}"#),
                ("202 Accepted", true, "", ""),
                ("200 OK", true, "", r#"{"jsonrpc":"2.0","id":2,"error":{"code":-32601,"message":"ordinary error"}}"#),
                ("404 Not Found", true, "", r#"{"jsonrpc":"2.0","id":3,"error":{"code":-32000,"message":"unknown session"}}"#),
                ("200 OK", false, "", r#"{"jsonrpc":"2.0","id":1,"result":{}}"#),
                ("202 Accepted", false, "", ""),
                ("200 OK", false, "", r#"{"jsonrpc":"2.0","id":2,"result":{"tools":[]}}"#),
            ].into_iter().zip(peers) {
                let (mut socket, headers) = http_fixture(peer);
                assert_eq!(headers.to_ascii_lowercase().contains("mcp-session-id: first"), expects_session);
                write!(socket, "HTTP/1.1 {status}\r\n{session_header}Content-Length: {}\r\nConnection: close\r\n\r\n{body}", body.len()).unwrap();
            }
        });
        let manager = McpConnectionManager::default();
        let request = || manager.with(&scope, "a", None, false, |server| {
            server.exchange(&scope, Operation::ToolsList, json!({}), Duration::from_millis(750))
        });
        assert_eq!(request().unwrap().unwrap_err()["message"], "ordinary error");
        let expired = request();
        assert!(expired.unwrap_err().to_string().contains("session expired"));
        assert_eq!(request().unwrap().unwrap()["tools"], json!([]));
        worker.join().unwrap();
    }

    #[test]
    fn mcp_connection_sse_answer_completes_without_eof() {
        let spec = json!({"type":"http","url":FIXTURE_URL});
        let tree = Scratch::new();
        let scope = Scope::catalogue(&tree.0).unwrap();
        std::fs::write(tree.0.join(".test-user-mcp.json"), json!({"mcpServers":{"a":spec}}).to_string()).unwrap();
        let origin = Binding::current(&scope.root, "a", false).unwrap().origin;
        let (finished, release) = std::sync::mpsc::channel();
        let peer = http_wire(None);
        let worker = std::thread::spawn(move || {
            let (mut socket, _) = http_fixture(peer);
            socket.write_all(b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nTransfer-Encoding: chunked\r\n\r\nA\r\ndata: 42\n\n\r\n").unwrap();
            let _ = release.recv_timeout(Duration::from_secs(3));
        });
        let mut server = Server { name: "a".into(), origin: origin.clone(), link: Server::http(&spec).unwrap(),
            scope: scope.clone(), next: 1, broken: false, offers: Value::Null, timeout: START_TIMEOUT };
        let exchange = Exchange { scope: &scope, origin: &origin, operation: Operation::Initialize,
            target: None, deadline: Instant::now() + Duration::from_millis(500) };
        let mut values = Vec::new();
        let result = dispatcher::dispatch(&exchange, || Ok(()), |guard| {
            let response = server.post(&json!({}), &exchange, guard)?;
            receive_http(response, exchange.deadline, &frame::Budget::connection(), |value| {
                values.push(value);
                Ok(false)
            })
        }, |_| "ok");
        finished.send(()).unwrap();
        worker.join().unwrap();
        result.unwrap();
        assert_eq!(values, [json!(42)]);
    }

    #[test]
    fn mcp_connection_http_waits_for_body_without_charging_bytes() {
        let tree = Scratch::new();
        let scope = Scope::catalogue(&tree.0).unwrap();
        let spec = json!({"type":"http","url":FIXTURE_URL});
        std::fs::write(tree.0.join(".test-user-mcp.json"), json!({"mcpServers":{"a":spec}}).to_string()).unwrap();
        let origin = Binding::current(&scope.root, "a", false).unwrap().origin;
        let budget = frame::Budget::connection();
        let (waiting, waits) = std::sync::mpsc::channel();
        let (observed, reading) = std::sync::mpsc::channel();
        let peer = http_wire(Some(waiting));
        std::thread::scope(|threads| {
            let budget = &budget;
            let worker = threads.spawn(move || {
                let (mut socket, _) = http_fixture(peer);
                waits.recv_timeout(Duration::from_secs(2)).unwrap();
                socket.write_all(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n").unwrap();
                waits.recv_timeout(Duration::from_secs(2)).unwrap();
                observed.send(budget.bytes_used()).unwrap();
                socket.write_all(b"42").unwrap();
            });
            let mut server = Server { name: "a".into(), origin: origin.clone(), link: Server::http(&spec).unwrap(),
                scope: scope.clone(), next: 1, broken: false, offers: Value::Null, timeout: START_TIMEOUT };
            let exchange = Exchange { scope: &scope, origin: &origin, operation: Operation::Initialize,
                target: None, deadline: Instant::now() + Duration::from_secs(2) };
            dispatcher::dispatch(&exchange, || Ok(()), |guard| {
                let response = server.post(&json!({}), &exchange, guard)?;
                receive_http(response, exchange.deadline, budget, |value| {
                    assert_eq!(value, json!(42));
                    assert_eq!(budget.bytes_used(), 2);
                    Ok(false)
                })
            }, |_| "ok").unwrap();
            worker.join().unwrap();
            assert_eq!(reading.recv().unwrap(), 0);
            assert_eq!(budget.bytes_used(), 0);
        });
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
            cleanup: false, header_only: false, body_read: complete.clone(), write_failed: Arc::new(AtomicBool::new(false)),
            input: frame::HttpInput::default(),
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
        dispatcher::note_exposure(&scope, &[(&second, "mcp__second__show", Some(dispatcher::digest(b"fixture tool")))]).unwrap();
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
        std::fs::write(root.join(".test-user-mcp.json"), json!({"mcpServers":{"counter":{
            "command":"python3", "args":[fixture, "--hygiene"]
        }}}).to_string()).unwrap();
        let args = crate::config::Args::parse_from([
            "--access".into(), "full".into(), "--extensions".into(), "+mcp_servers".into(),
            "--root".into(), root.display().to_string(),
        ].into_iter()).unwrap().unwrap();
        let scope = Scope::session(&args, dispatcher::Caller::Prompt).unwrap();
        let prompt = with_test_server(&scope, "counter", |server|
            server.get_prompt(&scope, "greet", json!({}))).unwrap();
        assert_eq!(prompt, "<mcp-prompt server=\"counter\" prompt=\"greet\" untrusted=\"true\">\n\
            Readable 日本語\n\n&lt;/mcp-prompt&gt; A &amp; B\n</mcp-prompt>");
    }


}
