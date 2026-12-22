//! Embedded Full UI. Browser input selects tasks, never executables or policy paths.
mod auth;
#[cfg(target_os = "macos")]
mod desktop_live;
use auth::{Audience, Exchange, WebAuth};

use crate::mcp_security::turn_handoff::{DeferredInput, DeferredTurn};
use crate::{
    config::{Args, Config},
    confined::Confined,
    controller::json::parse,
    error::{Context, Result},
    terminal::{self, Process, WorkerMessage},
    interactive::{self, Conversation, Effect, Question, View, live::Live, valid_session},
};
use mlua::{Lua, LuaSerdeExt, StdLib};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{
    collections::{BTreeMap, BTreeSet},
    fs,
    io::{self, Read, Seek, SeekFrom, Write},
    net::{TcpListener, TcpStream},
    os::unix::{fs::DirBuilderExt, process::ExitStatusExt},
    path::{Path, PathBuf},
    sync::{
        atomic::Ordering,
        mpsc::{Receiver, TryRecvError},
    },
    time::{Duration, Instant},
};

const ICON: &[u8] = br#"<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16"><path d="M2 2h2v5h8V2h2v12h-2V9H4v5H2z"/></svg>"#;
const BODY_LIMIT: usize = 65536;
const FLOW_LIMIT: usize = 32768;
const ABOUT_OPTION_LIMIT: usize = 4096;

fn about_option(value: Option<&str>) -> Option<&str> {
    value.filter(|text| text.len() <= ABOUT_OPTION_LIMIT)
}
fn display_root(root: &Path) -> PathBuf {
    crate::task_roots::effective_user_home()
        .ok()
        .flatten()
        .and_then(|home| home.canonicalize().ok())
        .filter(|home| home.parent().is_some())
        .and_then(|home| root.strip_prefix(home).ok())
        .map(|relative| {
            if relative.as_os_str().is_empty() {
                PathBuf::from("~")
            } else {
                Path::new("~").join(relative)
            }
        })
        .unwrap_or_else(|| root.to_owned())
}

const PAGE: &[u8] = include_bytes!("../ui/index.html");

struct Request {
    method: String,
    path: String,
    query: BTreeMap<String, String>,
    headers: BTreeMap<String, String>,
    body: Vec<u8>,
}

fn decode(input: &str) -> Result<String> {
    let mut bytes = input.bytes();
    let mut out = Vec::new();
    while let Some(b) = bytes.next() {
        out.push(match b {
            b'+' => b' ',
            b'%' => {
                let a = bytes.next().and_then(|c| (c as char).to_digit(16));
                let b = bytes.next().and_then(|c| (c as char).to_digit(16));
                let (a, b) = a.zip(b).context("invalid query escape")?;
                (a * 16 + b) as u8
            }
            _ => b,
        });
    }
    Ok(String::from_utf8(out)?)
}

fn read_request(stream: &mut TcpStream) -> Result<Request> {
    let deadline = Instant::now() + Duration::from_secs(2);
    let mut data = Vec::new();
    let end = loop {
        if let Some(i) = data.windows(4).position(|w| w == b"\r\n\r\n") {
            break i + 4;
        }
        if data.len() >= 16384 {
            bail!("HTTP header limit exceeded");
        }
        let left = deadline
            .checked_duration_since(Instant::now())
            .context("HTTP read timeout")?;
        stream.set_read_timeout(Some(left))?;
        let mut buf = [0; 1024];
        let n = stream.read(&mut buf)?;
        if n == 0 {
            bail!("incomplete HTTP request");
        }
        data.extend_from_slice(&buf[..n]);
    };
    if end > 16384 {
        bail!("HTTP header limit exceeded");
    }
    let head = std::str::from_utf8(&data[..end - 4])?;
    let mut lines = head.split("\r\n");
    let parts: Vec<_> = lines.next().unwrap_or_default().split(' ').collect();
    if parts.len() != 3 || parts[2] != "HTTP/1.1" || !matches!(parts[0], "GET" | "POST") {
        bail!("expected GET or POST HTTP/1.1");
    }
    if parts[1].len() > 4096 || !parts[1].starts_with('/') || parts[1].contains('#') {
        bail!("invalid request target");
    }
    let (path, query) = parts[1].split_once('?').unwrap_or((parts[1], ""));
    let mut parsed = BTreeMap::new();
    for pair in query.split('&').filter(|p| !p.is_empty()) {
        let (key, value) = pair.split_once('=').context("invalid query")?;
        if parsed.insert(decode(key)?, decode(value)?).is_some() {
            bail!("duplicate query field");
        }
    }
    let mut headers = BTreeMap::new();
    for line in lines {
        let (name, value) = line.split_once(':').context("invalid HTTP header")?;
        if name.is_empty()
            || !name.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-')
            || value.bytes().any(|b| b < 32 && b != b'\t')
        {
            bail!("invalid HTTP header");
        }
        if headers
            .insert(name.to_ascii_lowercase(), value.trim().to_owned())
            .is_some()
        {
            bail!("duplicate HTTP header");
        }
    }
    if headers.contains_key("transfer-encoding") || headers.contains_key("expect") {
        bail!("unsupported HTTP framing");
    }
    let length = match headers.get("content-length") {
        Some(v) if !v.is_empty() && v.bytes().all(|b| b.is_ascii_digit()) => v.parse::<usize>()?,
        None if parts[0] == "GET" => 0,
        _ => bail!("content-length required"),
    };
    // Only the exact upload targets accept a larger body for a base64-encoded file.
    let limit = if path.starts_with("/api/auth/") {
        256
    } else if parts[0] == "POST" && matches!(parts[1], "/api/paste-image" | "/api/attach") {
        7 * 1024 * 1024
    } else {
        BODY_LIMIT
    };
    if length > limit || (parts[0] == "GET" && length != 0) {
        bail!("HTTP body limit exceeded");
    }
    let mut request = Request {
        method: parts[0].into(),
        path: path.into(),
        query: parsed,
        headers,
        body: data[end..].to_vec(),
    };
    while request.body.len() < length {
        let left = deadline
            .checked_duration_since(Instant::now())
            .context("HTTP read timeout")?;
        stream.set_read_timeout(Some(left))?;
        let mut buf = [0; 4096];
        let bound = buf.len().min(length - request.body.len());
        let n = stream.read(&mut buf[..bound])?;
        if n == 0 {
            bail!("incomplete HTTP body");
        }
        request.body.extend_from_slice(&buf[..n]);
    }
    if request.body.len() != length {
        bail!("HTTP body length mismatch");
    }
    Ok(request)
}

fn respond(stream: &mut TcpStream, status: u16, kind: &str, body: &[u8]) -> Result<()> {
    stream.set_write_timeout(Some(Duration::from_secs(2)))?;
    write_response(stream, status, kind, body)
}

fn write_response(stream: &mut TcpStream, status: u16, kind: &str, body: &[u8]) -> Result<()> {
    write_response_with_csp(stream, status, kind, body, "default-src 'none'; frame-ancestors 'none'; base-uri 'none'")
}

fn respond_page(stream: &mut TcpStream) -> Result<()> {
    let nonce = crate::execution_journal::owner()?;
    let page = std::str::from_utf8(PAGE)?
        .replace("nonce=\"__HRNS_PAGE_NONCE__\"", &format!("nonce=\"{nonce}\""));
    let policy = format!("default-src 'none'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; frame-src 'self'; font-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'");
    stream.set_write_timeout(Some(Duration::from_secs(2)))?;
    write_response_with_csp(stream, 200, "text/html; charset=utf-8", page.as_bytes(), &policy)
}

fn write_response_with_csp(
    stream: &mut TcpStream, status: u16, kind: &str, body: &[u8], policy: &str,
) -> Result<()> {
    let reason = match status {
        200 => "OK",
        403 => "Forbidden",
        429 => "Too Many Requests",
        404 => "Not Found",
        409 => "Conflict",
        _ => "Bad Request",
    };
    write!(
        stream,
        "HTTP/1.1 {status} {reason}\r\nContent-Type: {kind}\r\nContent-Length: {}\r\nConnection: close\r\nCache-Control: no-store\r\nReferrer-Policy: no-referrer\r\nX-Content-Type-Options: nosniff\r\nContent-Security-Policy: {policy}\r\n\r\n",
        body.len()
    )?;
    stream.write_all(body)?;
    Ok(())
}

/// The CSP of an MCP App's view: nothing beyond what its `_meta.ui.csp` declares (https origins only).
fn app_csp(csp: &Value) -> String {
    let list = |key: &str| -> String {
        csp[key].as_array().into_iter().flatten().filter_map(Value::as_str)
            .filter(|d| d.starts_with("https://") && d.len() < 200 && !d.contains(|c: char| c.is_whitespace() || ";'\",".contains(c)))
            .take(32).collect::<Vec<_>>().join(" ")
    };
    let or_none = |v: String| if v.is_empty() { "'none'".to_owned() } else { v };
    let resources = list("resourceDomains");
    format!("default-src 'none'; script-src 'unsafe-inline' {resources}; style-src 'unsafe-inline' {resources}; \
        img-src data: blob: {resources}; font-src data: {resources}; media-src data: blob: {resources}; \
        connect-src {}; frame-src {}; base-uri {}; object-src 'none'; form-action 'none'; sandbox allow-scripts allow-forms",
        or_none(list("connectDomains")), or_none(list("frameDomains")), or_none(list("baseUriDomains")))
}

fn respond_app(stream: &mut TcpStream, app: &Value) -> Result<()> {
    let html = app["html"].as_str().unwrap_or("");
    write!(stream, "HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: {}\r\nConnection: close\r\n\
        Cache-Control: no-store\r\nReferrer-Policy: no-referrer\r\nX-Content-Type-Options: nosniff\r\n\
        Content-Security-Policy: {}\r\n\r\n", html.len(), app_csp(&app["ui"]["csp"]))?;
    stream.write_all(html.as_bytes())?;
    Ok(())
}

fn events(state: &Confined, session: &str, offset: u64) -> Result<Value> {
    if !valid_session(session) || offset > 16 * 1024 * 1024 {
        bail!("invalid session or offset");
    }
    let mut file = match state.private_file(&format!("{session}.jsonl"), libc::O_RDONLY) {
        Ok(file) => file,
        Err(e) if e.kind() == io::ErrorKind::NotFound => return Ok(json!({"events":[],"next":0})),
        Err(e) => return Err(e.into()),
    };
    if !crate::storage::session_has_conversation(&file) {
        bail!("session has no conversation log");
    }
    let offset = if offset <= file.metadata()?.len() {
        offset
    } else {
        0
    };
    file.seek(SeekFrom::Start(offset))?;
    let mut data = Vec::new();
    file.take(4 * 1024 * 1024).read_to_end(&mut data)?;
    let mut out = Vec::new();
    let mut consumed = 0;
    let mut malformed = 0;
    for line in data.split_inclusive(|b| *b == b'\n').take(400) {
        if !line.ends_with(b"\n") {
            break;
        }
        consumed += line.len();
        match crate::json_bounds::parse(line) {
            Ok(mut value) => {
                if let Some(label) = crate::mcp_client::view_state::event_label(&value) {
                    value["display"] = json!(label);
                }
                out.push(value);
            }
            Err(_) => malformed += 1,
        }
    }
    Ok(json!({"events":out,"next":offset + consumed as u64,"malformed":malformed}))
}

// The list reads only a bounded tail. Opening the conversation reads the full journal.
fn session_summary(state: &Confined, name: &str) -> Result<Value> {
    if !valid_session(name) {
        bail!("invalid session");
    }
    let unknown = || json!({"outcome":"unknown"});
    let Ok(mut file) = state.private_file(&format!("{name}.jsonl"), libc::O_RDONLY) else {
        return Ok(unknown());
    };
    if !crate::storage::session_has_conversation(&file) {
        return Ok(unknown());
    }
    let limit = 1024 * 1024;
    let offset = file.metadata()?.len().saturating_sub(limit);
    file.seek(SeekFrom::Start(offset))?;
    let mut data = Vec::new();
    file.take(limit).read_to_end(&mut data)?;

    let mut started = offset == 0;
    let mut outcome = "unknown";
    let mut operations = 0;
    let mut failures = 0;
    let mut pending = BTreeMap::<String, usize>::new();
    for line in data.split_inclusive(|b| *b == b'\n').skip(usize::from(offset > 0)) {
        if !line.ends_with(b"\n") {
            break;
        }
        let Ok(row) = crate::json_bounds::parse(line) else {
            started = false;
            continue;
        };
        let event = row.get("event").unwrap_or(&row);
        match event["type"].as_str() {
            Some("run_start") => {
                started = true;
                outcome = "unknown";
                operations = 0;
                failures = 0;
                pending.clear();
            }
            Some("done") => outcome = match event["status"].as_str() {
                None | Some("answered" | "completed") => "completed",
                Some("failed") => "failed",
                Some("queued") => "queued",
                _ => "unknown",
            },
            Some("queue_yield") => outcome = "queued",
            Some("tui_worker_exit") if event["interrupted"] == true => outcome = "stopped",
            Some("tui_worker_exit") if event["exit_signal"].is_number()
                || event["exit_code"].as_i64().is_some_and(|code| code != 0) => outcome = "failed",
            Some(kind @ ("tool_start" | "tool_end")) => {
                let Some(tool) = event["name"].as_str() else { continue };
                let key = event["call_id"].as_str().unwrap_or(tool);
                if kind == "tool_start" {
                    operations += 1;
                    *pending.entry(key.to_owned()).or_default() += 1;
                } else {
                    match pending.get_mut(key) {
                        Some(count) if *count > 0 => *count -= 1,
                        _ => operations += 1,
                    }
                    let line = event["result"].as_str().and_then(|s| s.lines().next()).unwrap_or("");
                    let exec_failure = tool == "exec" && line.starts_with("exit_code=")
                        && (!line.starts_with("exit_code=0 ") || line.contains(" timed_out=true"));
                    if event["deferred"] != true && !(tool == "exec" && line.contains(" outcome_unknown=true"))
                        && (event["is_error"] == true || exec_failure
                            || (line.starts_with('{') && event["result"].as_str()
                                .and_then(|result| crate::json_bounds::parse(result.as_bytes()).ok())
                                .is_some_and(|result| result["error"].is_string())))
                    {
                        failures += 1;
                    }
                }
            }
            _ => {}
        }
    }
    if !started && matches!(outcome, "completed" | "unknown") {
        return Ok(unknown());
    }
    Ok(json!({"outcome":outcome, "operations":operations, "failures":failures}))
}

fn sessions(state: &Confined) -> Result<Vec<(std::time::SystemTime, String, String)>> {
    let mut names = Vec::new();
    for name in state.names(4096)? {
        let Some(name) = name.to_str() else { continue };
        let Some(session) = name.strip_suffix(".jsonl").filter(|s| valid_session(s)) else {
            continue;
        };
        if let Ok(file) = state.private_file(name, libc::O_RDONLY)
            && let Some(title) = crate::storage::session_first_prompt(&file)
        {
            names.push((file.metadata()?.modified()?, session.to_owned(), title));
        }
    }
    names.sort_by(|a, b| b.cmp(a));
    Ok(names)
}

fn validate_flow(value: &Value) -> Result<()> {
    if serde_json::to_vec(value)?.len() > FLOW_LIMIT {
        bail!("flow exceeds 32 KiB");
    }
    let lua = Lua::new_with(
        StdLib::TABLE | StdLib::STRING | StdLib::MATH | StdLib::UTF8,
        Default::default(),
    )?;
    lua.set_memory_limit(4 * 1024 * 1024)?;
    lua.set_hook(
        mlua::HookTriggers::new().every_nth_instruction(100_000),
        |_, _| {
            Err(mlua::Error::RuntimeError(
                "flow validation instruction limit".into(),
            ))
        },
    )?;
    lua.load("hrns={hooks={},on=function() end}").exec()?;
    lua.load(include_str!("../lua/flow.lua")).exec()?;
    let h: mlua::Table = lua.globals().get("hrns")?;
    let flow: mlua::Table = h.get("flow")?;
    let validate: mlua::Function = flow.get("validate")?;
    validate.call::<mlua::Value>(lua.to_value(value)?)?;
    Ok(())
}

pub(crate) fn initial_flow() -> Value {
    json!({"version":1,"name":"default workflow","start":"explore",
        "states":{"explore":{"label":"Explore","x":80,"y":80}},"transitions":[]})
}

struct FlowFile {
    directory: Option<Confined>,
    leaf: String,
    path: PathBuf,
}
impl FlowFile {
    fn open(args: &Args) -> Result<Self> {
        let path = if let Some(path) = &args.flow {
            path.clone()
        } else {
            let home =
                std::env::var_os("HOME").context("HOME or --flow is required for Web workflows")?;
            let hash = format!(
                "{:x}",
                Sha256::digest(args.root.as_os_str().as_encoded_bytes())
            );
            let parent = PathBuf::from(home).join(".local/share/hrns-ui").join(hash);
            if !args.read_only {
                fs::DirBuilder::new()
                    .recursive(true)
                    .mode(0o700)
                    .create(&parent)?;
            }
            parent.join("flow.json")
        };
        let leaf = path
            .file_name()
            .and_then(|s| s.to_str())
            .context("invalid flow filename")?
            .to_owned();
        let parent = path
            .parent()
            .filter(|p| !p.as_os_str().is_empty())
            .unwrap_or(Path::new("."));
        let parent = match parent.canonicalize() {
            Ok(parent) => Some(parent),
            Err(error) if args.read_only && args.flow.is_none()
                && error.kind()==io::ErrorKind::NotFound => None,
            Err(error) => return Err(error.into()),
        };
        if parent.as_ref().is_some_and(|parent|parent.starts_with(&args.root)) {
            bail!("Web workflow must live outside the workspace; select --flow FILE");
        }
        let file = Self {
            directory: parent.as_ref().map(|parent|Confined::open(parent)).transpose()?,
            path: parent.map_or(path.clone(),|parent|parent.join(&leaf)),
            leaf,
        };
        if let Some(value) = file.read()? {
            validate_flow(&value)?;
        }
        Ok(file)
    }
    fn read(&self) -> Result<Option<Value>> {
        let Some(directory)=&self.directory else {return Ok(None)};
        // Confined reads reject symlinks and nonregular files; absence is the only empty state.
        match directory.read_bytes(&self.leaf, FLOW_LIMIT) {
            Ok(bytes) => Ok(Some(parse(&bytes)?)),
            Err(e)
                if e.downcast_ref::<io::Error>()
                    .is_some_and(|e| e.kind() == io::ErrorKind::NotFound) =>
            {
                Ok(None)
            }
            Err(e) => Err(e),
        }
    }
    fn save(&self, value: &Value) -> Result<()> {
        validate_flow(value)?;
        self.directory.as_ref().context("workflow directory is absent")?
            .write(&self.leaf, &serde_json::to_vec(value)?)
    }
}

// Keep the manually started parent and Web on the same default workflow.
pub(crate) fn prepare_daemon_flow(args: &mut Args) -> Result<()> {
    if args.flow.is_some() || !args.selected_extensions().contains(&"flow") {
        return Ok(());
    }
    let flow = FlowFile::open(args)?;
    if !args.read_only && flow.read()?.is_none() {
        flow.save(&initial_flow())?;
    }
    if flow.read()?.is_some() {
        args.flow = Some(flow.path);
    }
    Ok(())
}

#[cfg(target_os = "macos")]
const DESKTOP_BUSY: &str = "別の画面操作が実行中です。終了してからもう一度お試しください。";

struct Runner {
    #[cfg(target_os = "macos")]
    desktop: Option<desktop_live::Server>,
    conversation: Conversation,
    worker: Option<(Process, Receiver<WorkerMessage>)>,
    shell: Option<interactive::shell::Shell>,
    login: Option<interactive::connections::Login>,
    live: Live,
    ask: Option<(u64, Question)>,
    ask_number: u64,
    stopped_approval_workers: Vec<Process>,
    mcp_refresh_result: Option<interactive::views::McpRefresh>,
    worker_log_start: u64,
    worker_tools: Option<Vec<String>>,
    status: Value,
    tail: String,
    queue_error: Option<String>,
    /// The stop was asked to send the waiting notes at once.
    send_now: bool,
    queue_recovery: terminal::QueueParentRecovery,
    watched_jobs: BTreeMap<String,String>,
    ready_jobs: Vec<(String,String,Value)>,
    current_queued_jobs: BTreeSet<String>,
    watched_checked: Instant,
    auto_retry_after: Instant,
    auto_hops: BTreeMap<String,usize>,
    auto_start_failures: BTreeMap<String,usize>,
}
impl Runner {
    fn writable_queue(&self) -> bool {
        !self.conversation.args.read_only && self.conversation.args.allow_exec
    }

    fn observe_worker_tools(&mut self, state: &Confined) {
        if self.worker_tools.is_some() || self.status["session"].is_null() {
            return;
        }
        let Ok(page) = events(state, &self.conversation.args.session, self.worker_log_start) else { return };
        // A truncated or replaced journal cannot establish this worker's inventory.
        if page["next"].as_u64().is_none_or(|next| next <= self.worker_log_start) {
            return;
        }
        let Some(start) = page["events"].as_array().into_iter().flatten()
            .map(|row| row.get("event").unwrap_or(row))
            .find(|event| event["type"] == "run_start") else { return };
        self.worker_tools = if let Some(names) = start["tool_names"].as_array() {
            names.iter().map(|name| name.as_str().map(str::to_owned)).collect()
        } else {
            start["tools"].as_array().and_then(|tools| tools.iter().map(|tool| {
                tool["function"]["name"].as_str().or_else(|| tool["name"].as_str()).map(str::to_owned)
            }).collect())
        };
    }

    fn notice(&mut self, message: &str) {
        self.tail.push_str(message);
        self.tail.push('\n');
        if self.tail.len()>4000 {
            let mut at=self.tail.len()-4000;
            while !self.tail.is_char_boundary(at) {at+=1;}
            self.tail.drain(..at);
        }
    }
    fn restore_watches(&mut self, session:&str) {
        match terminal::saved_auto_watches(&self.conversation.args.root,session) {
            Ok(saved)=>for id in saved {
                if !self.watched_jobs.contains_key(&id)
                    && !self.ready_jobs.iter().any(|(_,ready,_)|ready==&id) {
                    self.watched_jobs.insert(id,session.to_owned());
                }
            },
            Err(error)=>self.status["followup_error"]=json!(format!(
                "Could not restore queued work for {session}: {error}. Inspect Fleet.")),
        }
    }
    #[cfg(target_os = "macos")]
    fn check_desktop(&mut self) {
        if self.desktop.as_ref().and_then(|d| d.turn.as_ref()).is_some_and(|t| !t.lease.valid(Instant::now())) {
            self.send_now = false;
            self.conversation.pending_submission = None;
            self.stop();
        }
    }

    fn poll(&mut self, flow:&FlowFile) -> Result<()> {
        #[cfg(target_os = "macos")]
        self.check_desktop();
        if let Some(login) = &mut self.login {
            let result = login.poll(&mut self.conversation);
            let session = &self.conversation.args.session;
            match result {
                Ok((url, done)) => {
                    if let Some(url) = url { self.live.push(session, "login_url", json!(url)); }
                    if let Some(done) = done {
                        self.login = None;
                        self.live.push(session, "login_finished", json!({"ok":done}));
                    }
                }
                Err(_) => {
                    self.login = None;
                    self.live.push(session, "login_finished", json!({"ok":false}));
                }
            }
        }
        if let Some(shell) = &mut self.shell {
            let (output, finished) = match shell.poll() {
                Ok(result) => result,
                Err(_) => (None, Some(json!({"error":"シェルの出力を読み込めませんでした。"}))),
            };
            let session = &self.conversation.args.session;
            if let Some(output) = output { self.live.push(session, "shell_output", json!(output)); }
            if let Some(finished) = finished {
                self.shell = None;
                self.status["active"] = json!(false);
                self.status["shell"] = json!(false);
                self.status["stop_requested"] = json!(false);
                self.live.push(session, "shell_finished", finished);
            }
            return Ok(());
        }
        self.stopped_approval_workers.retain_mut(|process| matches!(process.poll(), Ok(None)));
        if self.ask.as_mut().and_then(|(_, question)| question.approval.as_mut())
            .is_some_and(|pending| pending.invalidated(&self.conversation.args.root))
            && let Some((number, question)) = self.ask.as_ref()
        {
            let answer = json!({"number":number,"choice":"deny","binding_sha256":question.hash});
            if let Err(error) = self.answer(&answer) { self.notice(&error.to_string()); }
        }
        let mut queued=Vec::new();
        let mut lines=Vec::new();
        let mut exit=None;
        let session = self.conversation.args.session.clone();
        if let Some((process, rx)) = &mut self.worker {
            let mut drained = false;
            for _ in 0..256 {
                match rx.try_recv() {
                    Ok(WorkerMessage::QueuedJob(id,persisted)) => queued.push((id,persisted)),
                    Ok(WorkerMessage::Line(line)) => {
                        self.live.push(&session, "line", json!(line));
                        lines.push(line);
                    }
                    // The Web opens a tool's output from its own operation list.
                    #[cfg(target_os = "macos")]
                    Ok(WorkerMessage::Desktop(msg)) => {
                        if self.status["stop_requested"] != true
                            && let Some(turn) = self.desktop.as_mut().and_then(|d| d.turn.as_mut())
                            && let Some(line) = turn.message(&msg)
                        {
                            self.live.push(&session, "notice", json!(line));
                        }
                    }
                    Ok(WorkerMessage::Detail(_) | WorkerMessage::Agents) => {}
                    Ok(WorkerMessage::Tool(kind, line)) => {
                        self.live.push(&session, kind, json!(line));
                        lines.push(line);
                    }
                    Ok(WorkerMessage::TurnStats(line)) => {
                        self.live.push(&session, "stats", json!(line));
                        lines.push(line);
                    }
                    Ok(WorkerMessage::Activity(activity)) => {
                        self.live.push(&session, "activity", json!(activity.map(|(text, _)| text)));
                    }
                    Ok(WorkerMessage::Preview(delta)) => {
                        self.live.push(&session, "preview", json!(delta));
                    }
                    Ok(WorkerMessage::PreviewDone) => {
                        self.live.push(&session, "preview_done", Value::Null);
                    }
                    Ok(WorkerMessage::Ask(value)) if self.status["stop_requested"] != true => {
                        match Question::parse(&self.conversation.args.root, &value, self.conversation.args.approval_context()) {
                            Ok(question) if interactive::approval_question_allowed(
                                &question, self.conversation.approval_session.as_ref()) =>
                            {
                                self.ask_number += 1;
                                let number = self.ask_number;
                                let mut display = question.approval.as_ref().map_or_else(
                                    || json!({"allow_session":question.allow_session}),
                                    crate::approvals::interactive::Pending::display,
                                );
                                display["number"] = json!(number);
                                display["text"] = json!(question.text);
                                self.status["ask"] = display.clone();
                                self.live.push(&session, "ask", display);
                                self.ask = Some((number, question));
                            }
                            Ok(_) => interactive::deny_worker_approval(process, &value)?,
                            Err(error) if value["kind"] == "approval" => {
                                lines.push(error.to_string());
                                interactive::deny_worker_approval(process, &value)?;
                            }
                            Err(error) => {
                                lines.push(error.to_string());
                                process.stop();
                            }
                        }
                    }
                    Ok(WorkerMessage::Ask(_)) => (),
                    Ok(WorkerMessage::McpRefreshed(result)) => {
                        if self.status["mcp_refresh"] == true && result.session == session {
                            self.mcp_refresh_result = Some(result);
                        }
                    }
                    Err(TryRecvError::Empty) => break,
                    Err(TryRecvError::Disconnected) => { drained = true; break; }
                }
            }
            exit = process.poll()?.filter(|_| drained);
        }
        for line in lines {self.notice(&line);}
        for (id,persisted) in queued {
            self.current_queued_jobs.insert(id.clone());
            self.watched_jobs.insert(id.clone(),self.conversation.args.session.clone());
            if !persisted {self.notice(&format!(
                "Job {id} was saved, but its automatic follow-up watch was not persisted. Inspect Fleet after Web closes."));}
        }
        if let Some(exit)=exit {
            #[cfg(target_os = "macos")]
            let desktop_stopped = self.desktop.as_mut().is_some_and(|d| {
                let stopped = d.turn.is_some() && self.status["stop_requested"] == true;
                d.exit();
                stopped
            });
            #[cfg(not(target_os = "macos"))]
            let desktop_stopped = false;
            if self.status["mcp_refresh"] == true {
                self.worker = None;
                self.ask = None;
                self.status = json!({"active":false,"session":session,"exit_code":exit.code().unwrap_or(-1)});
                if !exit.success() {
                    self.mcp_refresh_result = None;
                    self.notice("MCP カタログを再取得できませんでした");
                }
                self.live.push(&session, "mcp_refreshed", Value::Null);
                return Ok(());
            }
            let final_state = terminal::latest_run_state_from(&self.conversation.args, self.worker_log_start).ok().flatten();
            let final_event=final_state.map(terminal::RunFinal::finished);
            let interrupted = self.status["stop_requested"] == true && !exit.success();
            let unconfirmed_exit = !exit.success() || final_event != Some(true);
            if unconfirmed_exit {
                for id in &self.current_queued_jobs {self.watched_jobs.remove(id);}
            }
            if unconfirmed_exit || final_state == Some(terminal::RunFinal::Failed) {
                let event=json!({"type":"tui_worker_exit","exit_code":exit.code(),
                    "final_event":final_event,"run_started":final_state.is_some(),"interrupted":interrupted,
                    "exit_signal":exit.signal(),"stderr_tail":self.tail});
                if let Err(error)=crate::storage::Storage::open(&self.conversation.args.root).and_then(|storage|
                    storage.append(&self.conversation.args.session,&event)) {
                    self.status["followup_error"]=json!(format!(
                        "Could not save worker exit: {error}. Inspect Fleet."));
                }
            }
            self.current_queued_jobs.clear();
            self.status["active"] = json!(false);
            self.status["exit_code"] = json!(exit.code().unwrap_or(-1));
            self.status["exit_signal"] = json!(exit.signal());
            self.status["interrupted"] = json!(interrupted);
            self.status["result_status"] = json!(final_state.map_or("missing",terminal::RunFinal::as_str));
            self.status["stderr_tail"] = json!(self.tail);
            self.worker = None;
            self.ask = None;
            self.status["ask"] = Value::Null;
            self.live.push(&session, "turn_finished", json!({"interrupted":interrupted}));
            let session=self.conversation.args.session.clone();
            self.restore_watches(&session);
            // Stopped: notes not yet passed come back to the draft, as in Claude Code. Sent now or
            // finished: they go next, ahead of a reserved /compact.
            let send_now = std::mem::take(&mut self.send_now);
            if (interrupted || desktop_stopped) && !send_now
                && let Some(notes) = self.conversation.take_leftover_notes() {
                self.live.push(&session, "draft_restore", json!(notes));
            } else if let Some(notes) = self.conversation.take_leftover_notes() {
                if self.conversation.pending_submission.as_deref() == Some("/compact") {
                    self.live.push(&session, "notice", json!("追記を先に送るため、予約したセッションの圧縮を取り消しました。"));
                }
                self.conversation.pending_submission = Some(match self.conversation.pending_submission.take() {
                    Some(text) if text != "/compact" => format!("{text}\n\n{notes}"),
                    _ => notes,
                });
                if !send_now {
                    self.live.push(&session, "notice", json!("作業中に渡せなかった追記を、同じセッションへ次の指示として送ります。"));
                }
            }
            if let Some(text) = self.conversation.pending_submission.take() {
                if text == "/compact" && (interrupted || !exit.success()
                    || !matches!(final_state, Some(terminal::RunFinal::Answered | terminal::RunFinal::Completed))) {
                    self.live.push(&session, "notice", json!("作業が正常に完了しなかったため、予約したセッションの圧縮を取り消しました。"));
                } else if let Err(error) = self.submit(&session, &text, flow) {
                    self.live.push(&session, "notice", json!(error.to_string()));
                }
            }

        }
        if let Some(queue)=&self.conversation.queue && self.watched_checked.elapsed()>=Duration::from_secs(1) {
            self.watched_checked=Instant::now();
            let snapshot=queue.status();
            match snapshot {
                Ok(snapshot)=>for (id,session) in self.watched_jobs.clone() {
                    let row=snapshot["jobs"].as_array().and_then(|rows|
                        rows.iter().find(|row|row["id"]==id));
                    if !row.is_none_or(|row|matches!(row["status"].as_str(),
                        Some("returned"|"failed"|"unknown"|"cancelled"))) {continue;}
                    match queue.result(&id) {
                        Ok(result)=>{
                            self.watched_jobs.remove(&id);
                            self.auto_start_failures.remove(&session);
                            self.ready_jobs.push((session,id.clone(),
                                crate::queue_continuation::auto_job_summary_with_report(&self.conversation.args.root,&id,&result)));
                        },
                        Err(error)=>self.status["followup_error"]=json!(format!(
                            "Could not read completed job {id}: {error}. Inspect Fleet.")),
                    }
                },
                Err(error)=>self.status["followup_error"]=json!(format!(
                    "Could not inspect queued work: {error}. Inspect Fleet.")),
            }
        }
        if self.worker.is_none() && !self.ready_jobs.is_empty()
            && Instant::now()>=self.auto_retry_after {
            let session=self.ready_jobs[0].0.clone();
            if *self.auto_hops.get(&session).unwrap_or(&0)>=8
                || *self.auto_start_failures.get(&session).unwrap_or(&0)>=3 {
                self.status["followup_error"]=json!(format!(
                    "Automatic continuation limit reached for {session}. Inspect Fleet."));
                self.auto_retry_after=Instant::now()+Duration::from_secs(60);
            } else {
                let ids=self.ready_jobs.iter().filter(|(origin,_,_)|origin==&session)
                    .take(16).map(|(_,id,_)|id.clone()).collect::<Vec<_>>();
                let saved=crate::storage::Storage::open(&self.conversation.args.root).and_then(|storage|
                    storage.append(&session,&json!({"type":"tui_queue_followup_start","ids":ids})));
                if let Err(error)=saved {
                    self.status["followup_error"]=json!(format!(
                        "Could not save automatic continuation: {error}. Inspect Fleet."));
                    self.auto_retry_after=Instant::now()+Duration::from_secs(2);
                } else {
                    let mut batch=Vec::new();
                    self.ready_jobs.retain(|item|{
                        if item.0==session && batch.len()<16 {batch.push(item.clone());false}
                        else {true}
                    });
                    let summaries=batch.iter().map(|(_,_,result)|result.to_string())
                        .collect::<Vec<_>>().join("\n");
                    let summaries=if summaries.len()>12000 {
                        batch.iter().map(|(_,id,result)|json!({"id":id,
                            "status":result["status"],"summary_truncated":true,
                            "repair_chain_outcome":result["repair_chain_outcome"],
                            "repair_effects_reason":result["repair_effects_reason"],
                            "repair_plan_count":result["repair_plan_count"],
                            "repair_suffix_may_have_started":result["repair_suffix_may_have_started"],
                            "repair_followup_submitted":result["repair_followup_submitted"],
                            "detail":"Read the exact saved result with queue_job_result when available"}).to_string())
                            .collect::<Vec<_>>().join("\n")
                    } else {summaries};
                    let repair_ready=batch.iter().any(|(_,_,result)|crate::queue_continuation::repair_ready(result));
                    let prompt=crate::queue_continuation::auto_completion_prompt(&summaries,repair_ready);
                    let deferred = DeferredTurn::external(None, prompt);
                    match self.start_turn(&session, "", false, flow, Some(deferred), None) {
                        Ok(_)=>{
                            *self.auto_hops.entry(session).or_default()+=1;
                            self.status["automatic_followup"]=json!(true);
                        },
                        Err(error)=>{
                            let ids=batch.iter().map(|(_,id,_)|id.clone()).collect::<Vec<_>>();
                            if let Err(save_error)=crate::storage::Storage::open(&self.conversation.args.root).and_then(|storage|
                                storage.append(&session,&json!({"type":"tui_queue_followup_start_failed","ids":ids}))) {
                                self.status["followup_error"]=json!(format!(
                                    "Could not save failed continuation: {save_error}. Inspect Fleet."));
                            }
                            self.ready_jobs.splice(0..0,batch);
                            let failures=self.auto_start_failures.entry(session).or_default();
                            *failures+=1;
                            self.auto_retry_after=Instant::now()+Duration::from_secs(2*(*failures as u64));
                            self.status["followup_error"]=json!(format!(
                                "Automatic continuation did not start: {error}. Saved job remains inspectable in Fleet."));
                        },
                    }
                }
            }
        }
        if let Some(result)=self.queue_recovery.poll(&self.conversation.args,&self.conversation.config,self.conversation.queue.as_ref()) {
            match result {
                Ok(())=>self.queue_error=None,
                Err(error)=>self.queue_error=Some(error.to_string()),
            }
        }
        Ok(())
    }
    fn active(&self) -> bool { self.worker.is_some() || self.shell.is_some() || self.ask.is_some() }

    fn start_shell(&mut self, session: &str, command: &str) -> Result<Value> {
        if self.active() || self.login.is_some() {
            return Ok(json!({"kind":"notice","text":"実行中はシェルを開始できません。"}));
        }
        let shell = interactive::shell::Shell::start(&self.conversation.args.root, command)?;
        self.conversation.select_session(session);
        self.shell = Some(shell);
        self.status = json!({"active":true,"session":session,"shell":true});
        self.live.push(session, "shell_started", json!(command));
        Ok(json!({"kind":"shell_started","session":session}))
    }

    fn stop(&mut self) -> bool {
        if let Some(shell) = &mut self.shell {
            shell.stop("cancelled");
            self.status["stop_requested"] = json!(true);
            return true;
        }
        if let Some((worker, _)) = &mut self.worker {
            if self.status["stop_requested"] != true {
                #[cfg(target_os = "macos")]
                if let Some(d) = &mut self.desktop { d.stop(true); }
                worker.stop();
                self.status["stop_requested"] = json!(true);
                self.ask = None;
                self.status["ask"] = Value::Null;
                self.live.push(&self.conversation.args.session, "stopping", Value::Null);
            }
            true
        } else { false }
    }

    fn live_page(&self, after: u64) -> Value {
        let mut status = self.status.clone();
        status["current_session"] = json!(self.conversation.args.session);
        status["pending"] = json!(self.conversation.pending_submission);
        self.live.page(after, &status)
    }

    fn answer(&mut self, body: &Value) -> Result<Value> {
        let number = body["number"].as_u64().context("number required")?;
        let choice = body["choice"].as_str().context("choice required")?;
        let (_, question) = self.ask.as_ref().filter(|(id, _)| *id == number)
            .context("no matching approval request")?;
        if question.approval.is_some() {
            if body["binding_sha256"] != question.hash || self.status["session"] != self.conversation.args.session
                || self.conversation.approval_session.is_none()
            {
                bail!("approval request changed");
            }
            if !matches!(choice, "session" | "persistent" | "deny") { bail!("invalid approval choice"); }
        } else if !matches!(choice, "once" | "deny") && !(choice == "session" && question.allow_session) {
            bail!("invalid approval choice");
        }
        let (_, question) = self.ask.take().unwrap();
        self.status["ask"] = Value::Null;
        self.live.push(&self.conversation.args.session, "ask_closed", Value::Null);
        let process = self.worker.as_mut().map(|(process, _)| process);
        if let Some(error) = interactive::answer_ask(
            &self.conversation.args, process, question.number, &question.hash, choice,
            question.approval.as_ref().map(|pending| (pending, self.conversation.approval_session.as_ref(), "web")),
        )? {
            bail!("承認記録を保存できず拒否しました: {error}");
        }
        Ok(json!({"answered":true}))
    }

    fn switch_session(&mut self, name: &str) -> Result<()> {
        if !valid_session(name) { bail!("invalid session"); }
        if self.conversation.args.session == name { return Ok(()); }
        if self.active() {
            #[cfg(target_os = "macos")]
            if self.desktop.as_ref().is_some_and(|d| d.turn.is_some()) { return Ok(()); }
            if !(self.ask.as_ref().is_some_and(|(_, question)| question.approval.is_some())
                || self.status["mcp_refresh"] == true)
            {
                // Browsing another session may invalidate approvals without
                // changing the owner of an already running turn.
                self.conversation.invalidate_approval_session();
                return Ok(());
            }
            if self.stopped_approval_workers.len() >= 4 { bail!("prior MCP workers are stopping"); }
            self.conversation.invalidate_approval_session();
            if let Some((mut process, _)) = self.worker.take() {
                process.stop();
                self.stopped_approval_workers.push(process);
            }
            self.live.push(&self.conversation.args.session, "turn_finished", json!({"interrupted":true}));
            self.ask = None;
            self.status = json!({"active":false,"session":name});
            self.conversation.pending_submission = None;
        }
        self.mcp_refresh_result = None;
        self.conversation.select_session(name);
        Ok(())
    }

    fn start_mcp_refresh(&mut self, session: &str) -> Result<Value> {
        if self.active() { bail!("a run is active"); }
        self.conversation.select_session(session);
        self.worker = Some(self.conversation.start_mcp_refresh()?);
        self.mcp_refresh_result = None;
        self.status = json!({"active":true,"session":session,"mcp_refresh":true});
        Ok(json!({"started":true,"session":session}))
    }

    fn submit(&mut self, session: &str, text: &str, flow: &FlowFile) -> Result<Value> {
        self.submit_with_context(session, text, flow, &Value::Null, &Value::Null, None)
    }

    fn submit_with_context(&mut self, session: &str, text: &str, flow: &FlowFile, context: &Value, files: &Value, lease: Option<auth::Lease>) -> Result<Value> {
        if !valid_session(session) || text.len() > 16384 { bail!("invalid session or input length"); }
        let context = if context.is_null() { &[][..] } else {
            context.as_array().context("app_context must be an array")?.as_slice()
        };
        let files = file_turn_context(files)?;
        if (!context.is_empty() || !files.is_empty())
            && (self.active() || text.trim_start().starts_with(['/', '!']))
        {
            bail!("attachments require an idle session and ordinary input");
        }
        if !context.is_empty()
            && (context.len() > 4 || text.trim().is_empty() || !mcp_apps_enabled(&self.conversation.args))
        {
            bail!("MCP App context requires a user message");
        }
        if text.trim().is_empty() && !files.is_empty() {
            let started = self.start_turn(session, "", false, flow, Some(DeferredTurn {
                original: Some(text.to_owned()),
                input: DeferredInput::Text { user: text.to_owned(), attachments: files },
            }), lease)?;
            return Ok(json!({"effects":[{"kind":"turn_started","session":session,"turn":started["turn"]}]}));
        }
        if self.active() && self.conversation.args.session != session {
            self.switch_session(session)?;
            if self.active() { bail!("another session is running"); }
        }
        let command = text.split_whitespace().next().unwrap_or_default();
        if self.login.is_some() && command != "/skills" && !matches!(text.trim(), "/help" | "/status" | "/plan" | "/usage" | "/cost" | "/diff") {
            return Ok(json!({"effects":[{"kind":"notice","text":"ログイン中です。"}]}));
        }
        if self.shell.is_some() && command != "/skills" && !matches!(text.trim(), "/help" | "/status" | "/plan" | "/usage" | "/cost" | "/diff") {
            return Ok(json!({"effects":[{"kind":"notice","text":"シェルを実行中です。"}]}));
        }
        if text.trim() == "/rewind" {
            if self.active() { return Ok(json!({"effects":[{"kind":"notice","text":"実行中は巻き戻せません。止めてからもう一度どうぞ。"}]})); }
            self.conversation.select_session(session);
            return Ok(json!({"effects":[match crate::rewind::rewind(&self.conversation.args.root, session) {
                Ok(prompt) => json!({"kind":"rewound","text":prompt}),
                Err(error) => json!({"kind":"notice","text":format!("巻き戻せませんでした: {error}")}),
            }]}));
        }
        if !self.active() && self.conversation.args.session != session
            && command.starts_with('/') && command != "/skills" && text.trim() != "/skill"
        {
            self.conversation.refresh_skills_on_session_change();
        }
        if command == "/mcp" && !self.active() {
            self.conversation.select_session(session);
        }
        if command == "/skills" && !self.active() && text.split_whitespace().nth(1)
            .is_some_and(|action| matches!(action, "inspect" | "approve" | "browse" | "revoke"))
        {
            self.conversation.select_session(session);
        }
        let skill_command = matches!(command, "/skills" | "/skill") || self.conversation.skill_shorthand(command);
        let effects = if skill_command || command.starts_with("/mcp__") || (self.worker.is_none() && matches!(command,
            "/status" | "/usage" | "/cost" | "/plan" | "/tools" | "/copy" | "/export" | "/memory")) {
            let running = self.active() && self.conversation.args.session == session;
            let previous = std::mem::replace(&mut self.conversation.args.session, session.to_owned());
            let effects = self.conversation.submit(text, running);
            self.conversation.args.session = previous;
            effects?
        } else {
            self.conversation.submit(text, self.active())?
        };
        let mut result = Vec::new();
        let mut lease = lease.filter(|_| !command.starts_with(['/', '!']));
        for effect in effects {
            result.push(match effect {
                Effect::Queued(id) => {
                    let mut data = json!({"id":id});
                    if let Some(queue) = &self.conversation.queue {
                        start_queued_parent(self, queue, &mut data);
                    }
                    json!({"kind":"view","view":{"type":"job","data":data}})
                }
                Effect::View(View::Connections(data)) => json!({"kind":"view","view":{"type":"connections","data":data}}),
                Effect::View(View::Login(id)) => json!({"kind":"view","view":{"type":"login","reconnect":id}}),
                Effect::View(View::Approvals(data)) => json!({"kind":"view","view":{"type":"approvals","data":data}}),
                Effect::View(View::Mcp(data)) => json!({"kind":"view","view":{"type":"mcp","data":data}}),
                Effect::View(View::Memory(data)) => json!({"kind":"view","view":{"type":"memory","data":data}}),
                Effect::SkillApproval(question) => {
                    let approval = question.approval.as_ref().context("skill approval proposal missing")?;
                    let mut display = approval.display();
                    display["number"] = json!(question.number);
                    self.status["ask"] = display;
                    self.status["session"] = json!(session);
                    self.ask = Some((question.number, question));
                    self.live.push(session, "ask", self.status["ask"].clone());
                    json!({"kind":"notice","text":"MCP スキルの承認を確認してください。"})
                }
                Effect::View(View::Skills(data)) => json!({"kind":"view","view":{"type":"skills","data":data}}),
                Effect::View(View::PipelineReport(data)) => json!({"kind":"view","view":{"type":"pipeline_report","data":data}}),
                Effect::View(View::Leave) => json!({"kind":"view","view":{"type":"leave"}}),
                Effect::View(View::Jobs(data)) => json!({"kind":"view","view":{"type":"jobs","data":data}}),
                Effect::View(View::Job(data)) => json!({"kind":"view","view":{"type":"job","data":data}}),
                Effect::Shell(command) => self.start_shell(session, &command)?,
                Effect::Notice(text) => json!({"kind":"notice","text":text}),
                Effect::View(View::Help) => json!({"kind":"view","view":{"type":"help",
                    "commands":self.conversation.catalogue(self.worker.is_some())}}),
                Effect::View(View::Sessions) => json!({"kind":"view","view":{"type":"sessions"}}),
                Effect::View(View::Models(data)) => json!({"kind":"view","view":{"type":"models","data":data}}),
                Effect::View(View::Efforts(data)) => json!({"kind":"view","view":{"type":"efforts","data":data}}),
                Effect::View(View::Status(data)) => json!({"kind":"view","view":{"type":"status","data":data}}),
                Effect::View(View::Plan(data)) => json!({"kind":"view","view":{"type":"plan","data":data}}),
                Effect::View(View::Tools(data)) => json!({"kind":"view","view":{"type":"tools","data":data}}),
                Effect::View(View::Report(data)) => json!({"kind":"view","view":{"type":"report","text":data}}),
                Effect::View(View::Export(data)) => json!({"kind":"view","view":{"type":"export","data":data}}),
                Effect::View(View::Diff(data)) => json!({"kind":"view","view":{"type":"diff","data":data}}),
                Effect::SessionChanged(name) => {
                    self.conversation.select_session(&name);
                    json!({"kind":"session_changed","session":name})
                }
                Effect::TurnStarted {prompt, resume} => {
                    let deferred = if !context.is_empty() || !files.is_empty() {
                        let mut attachments = files.clone();
                        attachments.extend(app_turn_context(&self.conversation.args, session, context)
                            .context("MCP App 添付を確認できませんでした。該当の添付を取り消してから再送してください")?);
                        Some(DeferredTurn {
                            original: Some(text.to_owned()),
                            input: DeferredInput::Text { user: prompt.clone(), attachments },
                        })
                    } else if resume || prompt == text {
                        None
                    } else {
                        Some(DeferredTurn {
                            original: Some(text.to_owned()),
                            input: DeferredInput::Text { user: prompt.clone(), attachments: Vec::new() },
                        })
                    };
                    let started = self.start_turn(session, &prompt, resume, flow, deferred, lease.take())?;
                    json!({"kind":"turn_started","session":session,"turn":started["turn"]})
                }
                Effect::RefreshMcp => {
                    self.start_mcp_refresh(session)?;
                    json!({"kind":"notice","text":"MCP カタログを再取得中"})
                }
                Effect::Compact => {
                    self.start_worker(session, "", crate::terminal::TurnMode::Compact, flow, None, None)?;
                    json!({"kind":"turn_started","session":session})
                }
                Effect::PreparedPrompt(turn) => {
                    self.start_turn(session, "", false, flow, Some(turn), None)?;
                    json!({"kind":"turn_started","session":session})
                }
                Effect::Stopping => {
                    self.stop();
                    json!({"kind":"stopping"})
                }
                Effect::Deferred => json!({"kind":"deferred"}),
                Effect::Noted(waiting) => json!({"kind":"noted","waiting":waiting,"text":text.trim()}),
            });
        }
        Ok(json!({"effects":result}))
    }

    fn start(&mut self, body: &Value, flow: &FlowFile, lease: Option<auth::Lease>) -> Result<Value> {
        let session = body
            .get("session")
            .map(|v| v.as_str().context("session must be text"))
            .transpose()?
            .unwrap_or("main");
        if !valid_session(session) {
            bail!("session must be 1–48 letters, digits, hyphens or underscores and cannot use a reserved name");
        }
        let resume = body
            .get("continue")
            .map(|v| v.as_bool().context("continue must be boolean"))
            .transpose()?
            .unwrap_or(false);
        let prompt = body
            .get("prompt")
            .map(|v| v.as_str().context("prompt must be text"))
            .transpose()?
            .unwrap_or("");
        if (!resume && prompt.trim().is_empty())
            || prompt.len() > 16384
            || (resume && !prompt.is_empty())
        {
            bail!("provide a prompt of 1–16384 bytes or continue=true");
        }
        self.start_turn(session, prompt, resume, flow, None, lease)
    }

    fn start_turn(&mut self, session: &str, prompt: &str, resume: bool, flow: &FlowFile, deferred: Option<DeferredTurn>, lease: Option<auth::Lease>) -> Result<Value> {
        use crate::terminal::TurnMode;
        self.start_worker(session, prompt, if resume { TurnMode::Resume } else { TurnMode::Prompt }, flow, deferred, lease)
    }

    fn start_worker(&mut self, session: &str, prompt: &str, mode: crate::terminal::TurnMode,
        flow: &FlowFile, deferred: Option<DeferredTurn>, lease: Option<auth::Lease>) -> Result<Value>
    {
        use crate::terminal::TurnMode;
        if self.login.is_some() { bail!("ログイン中です。"); }
        let definition = flow.read()?;
        if let Some(value) = &definition {
            validate_flow(value)?;
        }
        self.conversation.select_session(session);
        self.mcp_refresh_result = None;
        let args=&mut self.conversation.args;
        let selected=args.selected_extensions().contains(&"flow");
        let automatic=args.bundle_name()=="web" && args.extensions.is_none();
        args.flow=definition.filter(|v| selected || (automatic && v!=&initial_flow())).map(|_|flow.path.clone());
        let state = Confined::private_state(&self.conversation.args.root)?;
        let log_start = match state.private_file(&format!("{session}.jsonl"), libc::O_RDONLY) {
            Ok(file) => file.metadata()?.len(),
            Err(error) if error.kind() == io::ErrorKind::NotFound => 0,
            Err(error) => return Err(error.into()),
        };
        #[cfg(target_os = "macos")]
        let lease = lease.filter(|l| matches!(mode, TurnMode::Prompt) && l.valid(Instant::now())
            && crate::desktop::eligible(&self.conversation.args, &self.conversation.config));
        #[cfg(not(target_os = "macos"))]
        let _ = lease;
        let worker = self.conversation.start_worker(prompt, mode, None, deferred,
            #[cfg(target_os = "macos")] lease.as_ref().map(auth::Lease::grant))?;
        let (process, rx) = worker.worker;
        let queue_warning = worker.queue_warning;
        let pid = process.id();
        self.worker = Some((process, rx));
        self.worker_log_start = log_start;
        self.worker_tools = None;
        self.tail.clear();
        self.status = json!({"active":true,"session":session,"resume":matches!(mode, TurnMode::Resume)});
        let turn = self.live.push(session, "turn_started", Value::Null);
        #[cfg(target_os = "macos")]
        if let (Some(server), Some(lease)) = (&mut self.desktop, lease) {
            server.begin(desktop_live::Turn::new(lease, pid, session, turn));
        }
        if let Some(warning)=queue_warning {self.status["followup_error"]=json!(warning);}
        Ok(json!({"started":true,"pid":pid,"turn":turn}))
    }
}
impl Drop for Runner {
    fn drop(&mut self) {
        // The worker must unwind while its broker is still available.
        drop(self.worker.take());
    }
}

fn fleet(root: &Confined) -> Result<Value> {
    let (paths, mut truncated) = root.files(".", &crate::CANCELLED)?;
    let mut rows = Vec::new();
    let mut unreadable = 0;
    for (reports, path) in paths
        .into_iter()
        .filter(|p| p.ends_with("/report.json") || p == "report.json")
        .enumerate()
    {
        if reports >= 64 || rows.len() >= 500 {
            truncated = true;
            break;
        }
        let report = match root
            .read_bytes(&path, 1024 * 1024)
            .and_then(|bytes| parse(&bytes))
        {
            Ok(value) => value,
            Err(_) => {
                unreadable += 1;
                continue;
            }
        };
        if report["kind"] != "native_pipeline_v1" {
            continue;
        }
        let specification_path = report["specification"]["path"].as_str();
        let specification_matches = specification_path.and_then(|name| {
            crate::web_pipeline::matches(root, name, &report["specification"]["document"])
        });
        if let Some(steps) = report["steps"].as_array() {
            truncated |= steps.len() > 500 - rows.len();
            for step in steps.iter().take(500 - rows.len()) {
                let receipt = &step["model_receipt"];
                let checkpoint = step["status"].as_str().unwrap_or("unknown");
                let reported = step["deployment"].is_object();
                let requested = !reported && step["requested"].is_object();
                let deployment = if reported { &step["deployment"] } else { &step["requested"] };
                let remote = &step["remote_receipt"];
                let worker_seconds = remote["wall_seconds"].as_f64().filter(|n| n.is_finite() && *n>=0.0);
                let peak_kib = if remote["memory_available"] == true {
                    remote["peaks_bytes"]["VmHWM"].as_u64().filter(|n| *n>0).map(|n| n/1024)
                } else { None };

                rows.push(json!({
                    "task":format!("{}/{}", report["id"].as_str().unwrap_or("?"), step["id"].as_str().unwrap_or("?")),
                    "status":if checkpoint == "running" { "unknown" } else { checkpoint },
                    "checkpoint":checkpoint,"report":path,"level":deployment["preset"],
                    "pipeline_id":report["id"],"step_id":step["id"],
                    "specification_path":specification_path,"specification_matches":specification_matches,
                    "backend":if deployment["remote"].is_string() {"native-ssh"} else if deployment["image"].is_string() {"native-docker"} else if reported || requested {"native"} else {"unknown"},
                    "target":deployment["remote"],"deployment_requested":requested,
                    "requests":receipt["requests"],"tokens":receipt["tokens"],
                    "requested_models":receipt["requested_models"],
                    "requested_models_complete":receipt["requested_models_complete"],
                    "model":if requested {&deployment["model"]} else {&deployment["requested_model"]},
                    "model_inherited":requested && deployment["inherits_model"]==true,
                    "vmhwm_kib":peak_kib,"seconds":worker_seconds,
                    "metrics_scope":if peak_kib.is_some() || worker_seconds.is_some() {json!("remote_worker")} else {Value::Null},
                    "estimated":receipt["estimated"],"unaccounted_requests":receipt["unaccounted_requests"],
                    "error":step["error"],"handoff":step["handoff"].as_str().unwrap_or("").chars().take(300).collect::<String>()
                }));
            }
        }
    }
    Ok(json!({"rows":rows,"configured":true,"truncated":truncated,"unreadable":unreadable}))
}

// A submitted job is durable before the parent is started. A startup failure
// must not turn that committed submission into an ambiguous HTTP error.
fn start_queued_parent(runner:&Runner,queue:&crate::daemon::WebQueue,result:&mut Value) {
    if runner.conversation.args.queue_autostart && !runner.conversation.args.read_only && runner.conversation.args.allow_exec
        && let Err(error)=crate::terminal::ensure_queue_parent(&runner.conversation.args,&runner.conversation.config,queue) {
        result["parent_start_error"]=json!(error.to_string());
    }
}

fn queue_policy_matches(runner:&Runner,queue:&crate::daemon::WebQueue) -> Result<()> {
    let status=queue.status()?;
    if status["owner_active"] == true {
        let expected=crate::daemon::policy_identity(&runner.conversation.args,&runner.conversation.config)?;
        crate::daemon::parent_submission_ready(&status,&expected,false)?;
    }
    Ok(())
}

fn computer_get(request: &Request, state: &Confined) -> Result<Option<(&'static str, Vec<u8>)>> {
    use crate::computer_evidence;

    if request.method != "GET" {
        return Ok(None);
    }
    let id = || request.query.get("id").context("computer run id required");
    let value = match request.path.as_str() {
        "/api/computer/runs" => computer_evidence::list(state)?,
        "/api/computer/run" => computer_evidence::detail(state, id()?)?,
        "/api/computer/screenshot" => {
            let step = request
                .query
                .get("step")
                .context("computer screenshot step required")?;
            return Ok(Some((
                "image/png",
                computer_evidence::screenshot(state, id()?, step)?,
            )));
        }
        _ => return Ok(None),
    };
    Ok(Some(("application/json", serde_json::to_vec(&value)?)))
}

/// An MCP App may call back only where the conversation itself may use the servers.
fn mcp_apps_enabled(args: &crate::config::Args) -> bool {
    args.access == crate::config::Access::Full && !args.read_only && args.selected_extensions().contains(&"mcp_servers")
}

fn file_turn_context(value: &Value) -> Result<Vec<String>> {
    if value.is_null() { return Ok(Vec::new()); }
    let mut files = Vec::new();
    let mut bytes = 0;
    for file in value.as_array().context("file_context must be an array")? {
        let file = file.as_str().context("attachment must be text")?;
        bytes += file.len();
        if files.len() >= 4 || bytes > 16384 { bail!("text attachments exceed their limit"); }
        files.push(file.to_owned());
    }
    Ok(files)
}

fn app_turn_context(args: &crate::config::Args, session: &str, context: &[Value]) -> Result<Vec<String>> {
    context.iter().map(|item| {
        let item = item.as_object().context("MCP App context item must be an object")?;
        if item.keys().any(|key| !matches!(key.as_str(), "id" | "text" | "structuredContent")) {
            bail!("invalid MCP App context field");
        }
        let mut body = item.clone();
        body.insert("session".into(), json!(session));
        let rendered = mcp_app_request(args, "/api/mcp-app/context", &Value::Object(body))?;
        Ok(rendered["text"].as_str().context("missing MCP App attachment")?.to_owned())
    }).collect()
}

/// A request from a shown MCP App view: a `tools/call` or `resources/read` on the server that
/// provided the view, for a tool the server lets apps call (`_meta.ui.visibility` has "app").
fn mcp_app_request(args: &crate::config::Args, path: &str, body: &Value) -> Result<Value> {
    use crate::mcp_security::{dispatcher::{Caller, Operation, Scope}, sanitize};
    let id = body["id"].as_str().context("app id required")?;
    let mut args = args.clone();
    if let Some(session) = body["session"].as_str() && args.session != session {
        args.tui_approval_session = None;
        args.session = session.to_owned();
    }
    if path == "/api/mcp-app/context" {
        let scope = Scope::session(&args, Caller::AppView)?;
        let app = crate::mcp_client::load_app(&scope, id, Operation::AppContext)?;
        let server = app["server"].as_str().context("app without server")?;
        let tool = app["tool"].as_str().context("app without tool")?;
        const LIMIT: usize = 3000;
        let said = body["text"].as_str().context("app context text required")?;
        let mut text = sanitize::body(&format!("{server} · {tool}: {said}"), LIMIT);
        if let Some(structured) = body.get("structuredContent") {
            let available = LIMIT.saturating_sub(text.len() + 1);
            let safe = sanitize::display_json(structured, available)?;
            text.push('\n');
            text.push_str(&safe.to_string());
        }
        let open = sanitize::opening("mcp-app-context", server, &[("tool", tool), ("app_id", id)]);
        return Ok(json!({"text":format!("{open}\n{text}\n</mcp-app-context>")}));
    }
    let scope = Scope::session(&args, Caller::App)?;
    let (op, field) = if path == "/api/mcp-app/read" {
        (Operation::AppResourceRead, "uri")
    } else {
        (Operation::AppToolCall, "name")
    };
    let target = body[field].as_str().context("MCP App target required")?;
    let arguments = if body["arguments"].is_object() { body["arguments"].clone() } else { json!({}) };
    let (server, result) = crate::mcp_client::app_request(&scope, id, op, target, arguments)?;
    mcp_app_data(&result, &server)
}

/// An app's JSON payload, tagged using the server label from its host-owned record.
fn mcp_app_data(raw: &Value, server: &str) -> Result<Value> {
    let mut data = crate::mcp_security::sanitize::display_json(raw, 4 * 1024 * 1024)?;
    let fields = data.as_object_mut().context("MCP App result requires an object")?;
    let provenance = json!({"server":crate::mcp_security::sanitize::attribute(server, 32), "untrusted":true});
    // Keep MCP metadata provided for the app and replace any claimed hrns provenance.
    let meta = fields.entry("_meta").or_insert_with(|| json!({}));
    if !meta.is_object() { *meta = json!({}); }
    meta["hrns/provenance"] = provenance;
    Ok(data)
}

/// The command catalogue, filled once by a background thread at start.
static CATALOGUE: std::sync::OnceLock<std::sync::Mutex<Option<interactive::CommandCatalogue>>> =
    std::sync::OnceLock::new();

fn valid_conversation_view(kind: &str) -> bool {
    matches!(kind, "status" | "plan" | "tools" | "memory" | "skills" | "mcp")
}

fn route(
    request: Request,
    runner: &mut Runner,
    flow: &FlowFile,
    state: &Confined,
    root: &Confined,
    via_proxy: bool,
    lease: Option<auth::Lease>,
) -> Result<(u16, Value)> {
    // Asking for the commands or any write waits for the catalogue (bounded); other reads do not.
    // Writes wait too: loading the catalogue briefly holds the workspace lock.
    if CATALOGUE.get().is_none() && (request.method != "GET" || request.path == "/api/commands") {
        let deadline = std::time::Instant::now() + std::time::Duration::from_secs(30);
        while CATALOGUE.get().is_none() && std::time::Instant::now() < deadline {
            std::thread::sleep(std::time::Duration::from_millis(20));
        }
    }
    if let Some(commands) = CATALOGUE.get()
        && let Some(catalogue) = commands.lock().unwrap_or_else(|error| error.into_inner()).take()
    {
        runner.conversation.adopt_catalogue(catalogue);
    }
    if request.method == "GET" {
        return Ok((
            200,
            match request.path.as_str() {
                "/api/about" => {
                    runner.observe_worker_tools(state);
                    let args = &runner.conversation.args;
                    let config = &runner.conversation.config;
                    let queue = if runner.conversation.queue.is_none() { "none" }
                        else if args.queue_autostart && runner.writable_queue() { "attached" }
                        else { "external" };
                    json!({
                        "version":env!("CARGO_PKG_VERSION"),"commit":env!("HRNS_COMMIT"),"edition":"full","update":crate::update_check::notice(),"root":args.root,"root_display":display_root(&args.root),
                        "unread_instructions":interactive::unread_instructions_note(args),
                        "model":about_option(Some(&config.model)),"model_explicit":runner.conversation.model_explicit,
                        "connection":runner.conversation.connection(),
                        "effort":about_option(Some(runner.conversation.current_effort())),
                        "writes":!args.read_only,"exec":!args.read_only && args.allow_exec,
                        "command_access":args.access.as_str(),"approval":config.policy,
                        "command_platform":std::env::consts::OS,
                        "command_loopback":cfg!(target_os="macos") && args.access == crate::config::Access::Hermetic
                            && config.exec_network_loopback,
                        "extensions":about_option(args.extensions_selection.as_deref()),"plugins":args.plugin.len(),
                        "custom_tools":args.live_plugin.is_some() || args.lua_dir.is_some(),
                        "selected_extensions":args.selected_extensions(),"bundle":args.bundle_name(),"profile":"core","resolved_plugins":crate::forms::bundle_store::interactive_plan(args,config)?.plugins,
                        "browser_requirements":{
                            "broker_configured":config.secret_broker.is_some(),
                            "image":config.docker["browser"]["image"].is_string(),
                        },
                        "computer_use":config.computer_enabled(args),
                        "worker_tools":runner.worker_tools,
                        "queue":queue,"proxy_origin":about_option(args.web_origin.as_deref()),
                        "limits":{"requests_per_turn":config.max_requests,
                            "tokens_per_turn":config.max_total_tokens,
                            "max_turns":config.max_turns,"context_bytes":config.context_bytes,
                            "tool_output_bytes":config.tool_output_bytes,"max_tool_calls":config.max_tool_calls}
                    })
                }
                "/api/live" => {
                    let after = request.query.get("after").map(|raw| raw.parse::<u64>()).transpose()?.unwrap_or(0);
                    let mut page = runner.live_page(after);
                    if via_proxy && let Some(items) = page["items"].as_array_mut() {
                        items.retain(|event| event["kind"] != "login_url");
                    }
                    page
                }
                "/api/approvals" => {
                    let session = request.query.get("session").context("session required")?;
                    if !valid_session(session) { bail!("invalid session"); }
                    crate::approvals::interactive::list(&runner.conversation.args, session)?
                }
                "/api/conversation-view" => {
                    let session = request.query.get("session").context("session required")?;
                    let kind = request.query.get("type").context("view type required")?;
                    if !valid_session(session) || !valid_conversation_view(kind) { bail!("invalid view"); }
                    if kind == "mcp" {
                        let mut args = runner.conversation.args.clone();
                        if args.session != *session {
                            args.tui_approval_session = None;
                            args.session = session.to_owned();
                        }
                        let refreshed = runner.mcp_refresh_result.as_ref().filter(|_| !runner.active())
                            .and_then(|result| result.inventory(&args));
                        return Ok((200, interactive::views::mcp(
                            &args, &runner.conversation.config, runner.active(), None, refreshed)?));
                    }
                    let running = runner.active() && runner.conversation.args.session == *session;
                    let previous = std::mem::replace(&mut runner.conversation.args.session, session.to_owned());
                    let result = runner.conversation.submit(&format!("/{kind}"), running);
                    runner.conversation.args.session = previous;
                    match result?.pop() {
                        Some(Effect::View(View::Status(data))) => data,
                        Some(Effect::View(View::Plan(data))) => json!(data),
                        Some(Effect::View(View::Tools(data))) => json!(data),
                        Some(Effect::View(View::Memory(data))) => json!(data),
                        Some(Effect::View(View::Skills(data))) => data,
                        Some(Effect::Notice(text)) => json!({"error":text}),
                        _ => bail!("view unavailable"),
                    }
                }
                "/api/files" => json!({"files":interactive::views::web_files(
                    &runner.conversation.args.root, request.query.get("q").context("file query required")?,
                )?}),
                "/api/diff" => interactive::views::diff(&runner.conversation.args.root)?,
                "/api/recall" => {
                    let session = request.query.get("session").context("session required")?;
                    if !valid_session(session) { bail!("invalid session"); }
                    let previous = sessions(state)?.into_iter().map(|(_, name, _)| name).find(|name| name != session);
                    json!({"prompts":interactive::views::recall(&runner.conversation.args.root, session, previous.as_deref())?})
                }
                "/api/connections" => runner.conversation.connection_list()?,
                "/api/models" => match request.query.get("connection") {
                    Some(id) => runner.conversation.route_info(id, request.query.get("model").map(String::as_str))?,
                    None => runner.conversation.model_info(),
                },
                "/api/commands" => {
                    if let Some(session) = request.query.get("session") {
                        if !valid_session(session) { bail!("invalid session"); }
                        if runner.conversation.args.session != *session {
                            runner.conversation.refresh_skills_on_session_change();
                        }
                    }
                    let running = match request.query.get("running").map(String::as_str) {
                        Some("0") => false,
                        Some("1") => true,
                        None => runner.active(),
                        _ => bail!("running must be 0 or 1"),
                    };
                    runner.conversation.catalogue(running)
                }
                "/api/sessions" => {
                    runner.observe_worker_tools(state);
                    let sessions = sessions(state)?;
                    let titles: BTreeMap<_, _> = sessions.iter().map(|(_, name, title)| (name, title)).collect();
                    let times: BTreeMap<_, _> = sessions.iter().filter_map(|(time, name, _)| {
                        Some((name, time.duration_since(std::time::UNIX_EPOCH).ok()?.as_millis()))
                    }).collect();
                    json!({"sessions":sessions.iter().map(|(_, name, _)| name).collect::<Vec<_>>(),
                        "session_times":times,"session_titles":titles,"status":runner.status,"root":runner.conversation.args.root,"worker_tools":runner.worker_tools,
                        "limits":{"requests_per_turn":runner.conversation.config.max_requests,
                            "token_threshold_per_turn":runner.conversation.config.max_total_tokens}})
                }
                "/api/session-summary" => session_summary(
                    state, request.query.get("session").context("session required")?,
                )?,
                "/api/events" => events(
                    state,
                    request.query.get("session").context("session required")?,
                    request
                        .query
                        .get("from")
                        .map(|s| s.parse::<u64>())
                        .transpose()?
                        .unwrap_or(0),
                )?,
                "/api/flow" => json!({
                    "flow": flow.read()?,
                    "editable": !runner.conversation.args.read_only,
                    "path": flow.path,
                    "enabled": runner.conversation.args.selected_extensions().contains(&"flow"),
                }),
                "/api/fleet" => fleet(root)?,
                "/api/pipelines" => crate::web_pipeline::list(root,&runner.conversation.args,&runner.conversation.config)?,
                "/api/browser/plans" => crate::web_browser::list(root,runner.conversation.args.read_only)?,
                "/api/mcp-app" => {
                    use crate::mcp_security::sanitize;
                    let mut args = runner.conversation.args.clone();
                    let session = request.query.get("session").context("app session required")?;
                    if &args.session != session { args.tui_approval_session = None; }
                    args.session.clone_from(session);
                    let id = request.query.get("id").context("app id required")?;
                    let scope = crate::mcp_security::dispatcher::Scope::session(&args,
                        crate::mcp_security::dispatcher::Caller::AppView)?;
                    let app = crate::mcp_client::load_app(&scope, id,
                        crate::mcp_security::dispatcher::Operation::AppMetadata)?;
                    let server = app["server"].as_str().context("app without server")?;
                    json!({
                        "server": sanitize::attribute(server, 32),
                        "tool": sanitize::line(app["tool"].as_str().unwrap_or(""), 512),
                        "ui": {"prefersBorder": app["ui"]["prefersBorder"].as_bool()},
                        "input": app["input"],
                        "result": mcp_app_data(&app["result"], server)?,
                        "calls": mcp_apps_enabled(&runner.conversation.args),
                    })
                }
                "/api/browser/plan" => crate::web_browser::read(root,
                    request.query.get("path").context("browser plan path required")?)?,
                "/api/pipeline" => crate::web_pipeline::read(root,
                    request.query.get("path").context("pipeline path required")?, &runner.conversation.args, &runner.conversation.config)?,
                "/api/pipeline/report" => crate::web_pipeline::report_preview(root,
                    request.query.get("path").context("pipeline report path required")?)?,
                "/api/harness/preview" => crate::harness_queue::preview(root,
                    request.query.get("path").context("builder specification path required")?,
                    &runner.conversation.args,&runner.conversation.config)?,
                "/api/queue" => match &runner.conversation.queue {
                    Some(queue) => {
                        let mut status = queue.status()?;
                        let writable = runner.writable_queue();
                        status["writable"] = json!(writable);
                        let policy = queue_policy_matches(runner, queue);
                        status["submittable"] = json!(writable && policy.is_ok());
                        // Once the queue reports an active owner, startup is complete
                        // from the browser's perspective even if the helper thread
                        // has not yet returned from its final readiness check.
                        status["parent_recovery_starting"] = json!(status["owner_active"] != true
                            && runner.queue_recovery.starting());
                        status["autostart"] = json!(runner.conversation.args.queue_autostart);
                        if status["owner_active"] == true {
                            let recovery = &status["recovery"];
                            if recovery["owner_generation"].is_u64()
                                && recovery["owner_generation"] == status["owner_generation"]
                            {
                                status["run_conditions"] = recovery["run_conditions"].clone();
                            }
                        } else if writable && runner.conversation.args.queue_autostart && policy.is_ok() {
                            status["run_conditions"] = crate::daemon::queue_run_conditions(
                                &runner.conversation.args, &runner.conversation.config, crate::config::Access::Hermetic,
                            );
                        }
                        if writable && runner.conversation.args.queue_autostart && policy.is_ok() {
                            status["startup_limits"] = json!({
                                "requests": runner.conversation.config.daemon_max_requests,
                                "tokens": runner.conversation.config.daemon_max_tokens,
                            });
                        }
                        if let Err(error)=policy {status["policy_error"]=json!(error.to_string());}
                        if status["owner_active"] != true
                            && let Some(error)=&runner.queue_error {
                            status["last_parent_start_error"]=json!(error);
                        }
                        status
                    }
                    None => json!({"configured":false,"reason":&runner.queue_error}),
                },
                "/api/queue/result" => runner.conversation.queue.as_ref().context("no Web queue configured")?
                    .result(request.query.get("id").context("job id required")?)?,
                _ => return Ok((404, json!({"error":"not found"}))),
            },
        ));
    }
    if request
        .headers
        .get("content-type")
        .map(|v| v.split(';').next().unwrap_or("").trim())
        != Some("application/json")
    {
        bail!("application/json required");
    }
    let body = parse(&request.body)?;
    let object = body.as_object().context("JSON object required")?;
    let allowed: &[&str] = match request.path.as_str() {
        "/api/input" => &["session", "text", "app_context", "file_context"],
        "/api/shell" => &["command"],
        "/api/login" => &["kind"],
        "/api/model" => &["connection", "model", "effort"],
        "/api/ask" => &["number", "choice", "binding_sha256"],
        "/api/session/select" => &["session"],
        "/api/approvals/revoke" => &["session", "record_id"],
        "/api/cancel-input" => &[],
        "/api/run" => &["session", "prompt", "continue"],
        "/api/flow" => &["flow"],
        "/api/pipeline" => &["path", "specification", "sha256"],
        "/api/browser/plan" => &["path", "plan", "sha256"],
        "/api/mcp/refresh" => &["session"],
        "/api/mcp/mode" => &["session", "mode"],
        "/api/mcp-app/call" => &["id", "session", "name", "arguments"],
        "/api/mcp-app/read" => &["id", "session", "uri"],
        "/api/mcp-app/context" => &["id", "session", "text", "structuredContent"],
        "/api/pipeline/queue" => &["path", "sha256", "id", "repair_job"],
        "/api/pipeline/resume" => &["report", "sha256", "id"],
        "/api/harness/queue" => &["path", "sha256", "id"],
        "/api/stop" => &["send_now"],
        "/api/paste-image" => &["data"],
        "/api/attach" => &["name", "data"],
        "/api/queue/enqueue" => &["id", "prompt", "not_before"],
        "/api/queue/start" => &[],
        "/api/queue/cancel" => &["id"],
        _ => return Ok((404, json!({"error":"not found"}))),
    };
    if object.keys().any(|k| !allowed.contains(&k.as_str())) {
        bail!("unsupported request field");
    }
    #[cfg(target_os = "macos")]
    if let Some(turn) = runner.desktop.as_ref().and_then(|d| d.turn.as_ref())
        && turn.conflict(&request.path, &body, lease.as_ref(), runner.status["stop_requested"] == true)
    {
        return Ok((409, json!({"error":DESKTOP_BUSY})));
    }
    if matches!(request.path.as_str(), "/api/mcp-app/call" | "/api/mcp-app/read" | "/api/mcp-app/context") {
        body["session"].as_str().context("app session required")?;
        return Ok((200, mcp_app_request(&runner.conversation.args, &request.path, &body)?));
    }
    if request.path == "/api/queue/enqueue" {
        if runner.conversation.args.read_only || !runner.conversation.args.allow_exec {
            bail!("queue submission disabled by Web invocation restrictions");
        }
        let queue=runner.conversation.queue.as_ref().context("no Web queue configured")?;
        queue_policy_matches(runner,queue)?;
        let expected=crate::daemon::policy_identity(&runner.conversation.args,&runner.conversation.config)?;
        let mut result=queue.enqueue_for_policy(&body,&expected)?;
        start_queued_parent(runner,queue,&mut result);
        return Ok((200, result));
    }
    if request.path == "/api/queue/start" {
        if runner.conversation.args.read_only || !runner.conversation.args.allow_exec || !runner.conversation.args.queue_autostart {
            bail!("queue parent startup disabled by Web invocation restrictions");
        }
        let queue=runner.conversation.queue.as_ref().context("no Web queue configured")?;
        let status=queue.status()?;
        if !status["jobs"].as_array().is_some_and(|jobs|jobs.iter().any(|job|
            matches!(job["status"].as_str(),Some("queued"|"running")))) {
            bail!("no unfinished queue job requires a parent");
        }
        let started=crate::terminal::ensure_queue_parent(&runner.conversation.args,&runner.conversation.config,queue)?;
        runner.queue_error=None;
        return Ok((200,json!({"parent_ready":true,"started":started})));
    }
    if request.path == "/api/queue/cancel" {
        if runner.conversation.args.read_only || !runner.conversation.args.allow_exec {
            bail!("queue cancellation disabled by Web invocation restrictions");
        }
        let key = body["id"].as_str().context("job id required")?;
        return Ok((200, runner.conversation.queue.as_ref().context("no Web queue configured")?.cancel(key)?));
    }
    if request.path == "/api/paste-image" {
        use base64::Engine;
        let data = body["data"].as_str().context("image data required")?;
        let bytes = base64::engine::general_purpose::STANDARD.decode(data.as_bytes()).context("image data must be base64")?;
        if !bytes.starts_with(&[0x89, b'P', b'N', b'G']) { bail!("a pasted image must be PNG"); }
        return Ok((200, json!({"name":crate::prompt_images::keep_pasted(&runner.conversation.args.root, &bytes)?})));
    }
    // A file dropped on the composer: an image is kept like a pasted one, a text file goes in as a block.
    if request.path == "/api/attach" {
        use base64::Engine;
        let name = body["name"].as_str().unwrap_or("file");
        let data = body["data"].as_str().context("file data required")?;
        let bytes = base64::engine::general_purpose::STANDARD.decode(data.as_bytes()).context("file data must be base64")?;
        let file = match crate::prompt_images::attach_dropped(&runner.conversation.args.root, name, &bytes)? {
            crate::prompt_images::DroppedFile::Reference(text) => json!({"text":text}),
            crate::prompt_images::DroppedFile::Text(attachment) => json!({"attachment":attachment}),
        };
        return Ok((200, file));
    }
    if request.path == "/api/session/select" {
        runner.switch_session(body["session"].as_str().context("session required")?)?;
        return Ok((200, json!({"selected":true})));
    }
    if request.path == "/api/approvals/revoke" {
        let session = body["session"].as_str().context("session required")?;
        if !valid_session(session) { bail!("invalid session"); }
        crate::approvals::interactive::revoke(&runner.conversation.args, session,
            body["record_id"].as_str().context("record ID required")?)?;
        return Ok((200, json!({"revoked":true})));
    }
    if runner.active() && !matches!(request.path.as_str(), "/api/stop" | "/api/input" | "/api/ask" | "/api/cancel-input") {
        return Ok((
            409,
            json!({"error":"a run is active; stop or wait before starting work or editing its workflow"}),
        ));
    }
    if matches!(request.path.as_str(), "/api/mcp/refresh" | "/api/mcp/mode") {
        let session = body["session"].as_str().unwrap_or(&runner.conversation.args.session);
        if !valid_session(session) { bail!("invalid session"); }
        let argument = if request.path == "/api/mcp/refresh" { "refresh".to_owned() } else {
            let mode = body["mode"].as_str().filter(|mode| matches!(*mode, "adaptive" | "eager" | "deferred"))
                .context("invalid MCP disclosure mode")?;
            format!("mode {mode}")
        };
        let session = session.to_owned();
        runner.conversation.select_session(&session);
        runner.mcp_refresh_result = None;
        let effects = runner.conversation.mcp_command(&argument, false)?;
        let mut notice = None;
        let mut view = Value::Null;
        for effect in effects {
            match effect {
                Effect::RefreshMcp => return Ok((200, runner.start_mcp_refresh(&session)?)),
                Effect::Notice(text) => notice = Some(text),
                Effect::View(View::Mcp(data)) => view = data,
                _ => {}
            }
        }
        return Ok((200, json!({"session":runner.conversation.args.session, "notice":notice,"view":view})));
    }
    if request.path == "/api/pipeline/queue" {
        let queue=runner.conversation.queue.as_ref().context("no Web queue configured")?;
        queue_policy_matches(runner,queue)?;
        let (status,mut result)=crate::web_pipeline::enqueue(root,&body,&runner.conversation.args,&runner.conversation.config,queue)?;
        if status==200 {start_queued_parent(runner,queue,&mut result);}
        return Ok((status,result));
    }
    if request.path == "/api/pipeline/resume" {
        let queue=runner.conversation.queue.as_ref().context("no Web queue configured")?;
        queue_policy_matches(runner,queue)?;
        let (status,mut result)=crate::web_pipeline::enqueue_resume(root,&body,&runner.conversation.args,&runner.conversation.config,queue)?;
        if status==200 {start_queued_parent(runner,queue,&mut result);}
        return Ok((status,result));
    }
    if request.path == "/api/harness/queue" {
        let queue=runner.conversation.queue.as_ref().context("no Web queue configured")?;
        queue_policy_matches(runner,queue)?;
        let path=body["path"].as_str().context("builder specification path required")?;
        let id=body["id"].as_str().context("job id required")?;
        let sha=body["sha256"].as_str().context("preview hash required")?;
        let mut result=crate::harness_queue::enqueue_checked(root,path,id,sha,&runner.conversation.args,&runner.conversation.config,queue)?;
        start_queued_parent(runner,queue,&mut result);
        return Ok((200,result));
    }
    if request.path == "/api/pipeline" {
        return crate::web_pipeline::save(root,&body,&runner.conversation.args,&runner.conversation.config);
    }
    if request.path == "/api/browser/plan" {
        return crate::web_browser::save(root,&body,runner.conversation.args.read_only);
    }
    Ok((
        200,
        match request.path.as_str() {
            "/api/run" => runner.start(&body, flow, lease)?,
            "/api/flow" => {
                if runner.conversation.args.read_only {
                    bail!("workflow editing disabled by read-only invocation");
                }
                flow.save(body.get("flow").context("flow required")?)?;
                json!({"saved":true})
            }
            "/api/model" => {
                if runner.active() { bail!("実行中はモデルを変更できません。"); }
                json!({"notices":runner.conversation.choose_route_model(
                    body["connection"].as_str().context("connection required")?,
                    body["model"].as_str().context("model required")?,
                    body["effort"].as_str().context("effort required")?)?})
            }
            "/api/login" => {
                let kind = body["kind"].as_str().context("login kind required")?;
                let explicit_reconnect = kind.strip_prefix("chatgpt-reconnect:");
                let chatgpt = matches!(kind, "chatgpt" | "chatgpt-reconnect") || explicit_reconnect.is_some();
                if !chatgpt && !matches!(kind, "claude-code" | "anthropic") { bail!("invalid login kind"); }
                if chatgpt && via_proxy {
                    return Ok((403, json!({"error":"ホストの端末で hrns control login を実行してください。"})));
                }
                if runner.conversation.args.read_only || runner.conversation.connection_fixed() {
                    bail!("この実行では接続の認証を変更できません。");
                }
                if runner.login.is_some() { bail!("ログイン中です。"); }
                match kind {
                    _ if chatgpt => {
                        let reconnect = if kind == "chatgpt-reconnect" {
                            Some(interactive::connections::connection_id(&runner.conversation.config, &interactive::connections::home()?)?)
                        } else { explicit_reconnect.map(str::to_owned) };
                        runner.login = Some(interactive::connections::Login::start(reconnect.as_deref())?);
                        json!({"started":true})
                    }
                    "claude-code" => json!({"notices":runner.conversation.use_connection("claude-code")?}),
                    _ => json!({"notices":["端末で hrns control login-anthropic を実行してください。"]}),
                }
            }
            "/api/shell" => {
                let command = body["command"].as_str().context("shell command required")?;
                let session = runner.conversation.args.session.clone();
                match runner.conversation.shell_effect(command) {
                    Effect::Shell(command) => runner.start_shell(&session, &command)?,
                    Effect::Notice(text) => json!({"kind":"notice","text":text}),
                    _ => unreachable!(),
                }
            }
            "/api/input" => runner.submit_with_context(
                body["session"].as_str().context("session required")?,
                body["text"].as_str().context("text required")?, flow, &body["app_context"], &body["file_context"], lease)?,
            "/api/ask" => runner.answer(&body)?,
            "/api/cancel-input" => json!({"cancelled":runner.conversation.pending_submission.take().is_some()}),
            "/api/stop" => {
                runner.conversation.pending_submission = None;
                runner.send_now = body["send_now"] == true
                    && crate::steer::waiting(&runner.conversation.args.root, &runner.conversation.args.session) > 0;
                json!({"stopped":runner.stop()})
            }
            _ => unreachable!(),
        },
    ))
}

fn forbidden(stream: &mut TcpStream) -> Result<()> {
    respond(stream, 403, "application/json", br#"{"error":"forbidden"}"#)
}

fn session(request: &Request, auth: &WebAuth, audience: Audience, now: Instant) -> Option<[u8; 32]> {
    let bearer = request.headers.get("authorization")?.strip_prefix("Bearer ")?;
    auth.authorize(audience, bearer, now)
}

fn auth_route(
    stream: &mut TcpStream, request: &Request, auth: &mut WebAuth, audience: Audience,
    origin: &str, instance: &str,
) -> Result<()> {
    #[derive(serde::Deserialize)]
    #[serde(deny_unknown_fields)]
    struct EntryKey { key: String }
    #[derive(serde::Deserialize)]
    #[serde(deny_unknown_fields)]
    struct Empty {}
    let bad = |stream: &mut TcpStream| {
        respond(stream, 400, "application/json", br#"{"error":"invalid authentication request"}"#)
    };
    if !request.query.is_empty() {
        return bad(stream);
    }
    if request.method == "GET" && request.path == "/api/auth/instance" {
        return respond(stream, 200, "application/json", &serde_json::to_vec(&json!({"instance": instance}))?);
    }
    if request.method != "POST" || request.body.len() > 256
        || request.body.iter().copied().find(|byte| !byte.is_ascii_whitespace()) != Some(b'{')
        || request.headers.get("content-type").map(String::as_str) != Some("application/json")
    {
        return bad(stream);
    }
    let now = Instant::now();
    let value = match request.path.as_str() {
        "/api/auth/exchange" => {
            let Ok(input) = serde_json::from_slice::<EntryKey>(&request.body) else { return bad(stream) };
            match auth.exchange(audience, &input.key, now)? {
                Exchange::Issued(bearer) => json!({"bearer": bearer, "instance": instance,
                    "expires_in": auth::SESSION_LIFETIME.as_secs()}),
                Exchange::Denied => return forbidden(stream),
                Exchange::Capacity => return respond(stream, 429, "application/json", br#"{"error":"session limit reached"}"#),
            }
        }
        "/api/auth/link" | "/api/auth/logout" => {
            let Some(session) = session(request, auth, audience, now) else { return forbidden(stream) };
            if serde_json::from_slice::<Empty>(&request.body).is_err() {
                return bad(stream);
            }
            if request.path == "/api/auth/link" {
                let key = auth.issue_link(audience, now)?;
                json!({"url": format!("{origin}/#hrns={key}"), "expires_in": 300})
            } else {
                auth.revoke(audience, session);
                json!({"ok": true})
            }
        }
        _ => return bad(stream),
    };
    respond(stream, 200, "application/json", &serde_json::to_vec(&value)?)
}

pub fn run(mut args: Args, config: Config) -> Result<()> {
    let link_output = auth::link_output(args.web_link_fd)?;
    if (args.preset != "full" && args.bundle.name.is_empty())
        || args.print
        || args.json
        || args.list_tools
        || args.compact
        || args.task.is_some()
        || args.prompt.is_some()
        || args.resume
        || args.config_fd.is_some()
        || args.parent_stdio
        || config.broker_stdio
        || config.executor_stdio
        || config.artifact_stdio
    {
        bail!(
            "--web requires Full with ordinary file-based configuration and no headless task options"
        );
    }
    args.root = args.root.canonicalize()?;
    crate::update_check::start();
    let explicit_queue=args.web_queue.is_some();
    let mut queue_error=None;
    if !explicit_queue {
        match crate::terminal::default_queue_path(&args.root) {
            Ok(path)=>args.web_queue=Some(path),
            Err(error)=>queue_error=Some(error.to_string()),
        }
    }
    crate::task_roots::check(&args.root)?;
    crate::storage::event_owner::check_root(&args.root)?;
    let mut conversation = Conversation::open(args, config)?;
    // The command catalogue (Lua, markdown and MCP prompt commands) loads off the start path: MCP
    // servers may take seconds, and the URL should not wait for them. Requests pick it up when ready.
    {
        let args = conversation.args.clone();
        let config = conversation.config.clone();
        let mcp_servers = interactive::command_mcp_servers(&args);
        std::thread::spawn(move || {
            let commands = interactive::load_lua_commands(&args, &config, &mcp_servers).unwrap_or_else(|error| {
                eprintln!("Lua コマンドを読み込めませんでした: {error}");
                interactive::CommandCatalogue::default()
            });
            let _ = CATALOGUE.set(std::sync::Mutex::new(Some(commands)));
        });
    }
    let args = &mut conversation.args;
    let config = &conversation.config;
    let root = Confined::open(&args.root)?;
    let state = Confined::private_state(&args.root)?;
    #[cfg(target_os = "macos")]
    if (config.desktop_web_use && !config.desktop_live_view)
        || (config.desktop_web_use_tailnet && !(config.desktop_web_use && config.desktop_live_view && config.desktop_live_view_tailnet))
    {
        eprintln!("hrns: Web の画面操作には接続元ごとに視聴と操作の両方の許可が必要です。");
    }
    #[cfg(target_os = "macos")]
    let live_on_tailnet = config.desktop_live_view && config.desktop_live_view_tailnet;
    #[cfg(target_os = "macos")]
    let desktop = if config.desktop_live_view {
        eprintln!("hrns: デスクトップのライブ視聴を有効にします。対象の文書や個人情報が映る場合があります。");
        if config.desktop_live_view_screen {
            eprintln!("hrns: 画面全体を映します。操作の対象でないアプリや通知の内容も隠さずに映ります。");
        }
        Some(desktop_live::Server::open(&args.root, &state)?)
    } else { None };
    prepare_daemon_flow(args)?;
    let flow = FlowFile::open(args)?;
    if flow.read()?.is_some() && args.selected_extensions().contains(&"flow") {
        args.flow=Some(flow.path.clone());
    }
    let mut queue = match args.web_queue.as_ref().map(|path| crate::daemon::WebQueue::open(path, &args.root,args.queue_workspace_id.as_deref())).transpose() {
        Ok(queue)=>queue,
        Err(error) if !explicit_queue => {
            queue_error=Some(error.to_string());
            args.web_queue=None;
            None
        },
        Err(error)=>return Err(error),
    };
    let listener = TcpListener::bind((std::net::Ipv4Addr::LOCALHOST, args.web_port))?;
    listener.set_nonblocking(true)?;
    let recover_pending=if !explicit_queue && args.queue_autostart && !args.read_only && args.allow_exec {
        match queue.as_ref().map(|queue|crate::daemon::policy_identity(args,config)
            .and_then(|identity|queue.has_queued_for_policy(&identity))).transpose() {
            Ok(value)=>value.unwrap_or(false),
            Err(error)=>{
                queue_error=Some(format!("default queue status unavailable: {error}"));
                queue=None;
                args.web_queue=None;
                false
            },
        }
    } else {false};
    let host = listener.local_addr()?.to_string();
    let origin = format!("http://{host}");
    // --tailnet runs `tailscale serve` to this loopback port while Web lives; its MagicDNS
    // address becomes the one more origin below.
    let mut tailnet = match args.tailnet {
        Some(port) => Some(crate::tailnet::Serve::start(listener.local_addr()?.port(), port)?),
        None => None,
    };
    if let Some(serve) = &tailnet {
        args.web_origin = Some(serve.origin.clone());
        #[cfg(target_os = "macos")]
        if live_on_tailnet {
            eprintln!("hrns: tailnet の認証済み Web セッションからも視聴できます。");
        }
    }
    // A proxy the person runs (for example `tailscale serve`) may present one more origin.
    let uses_tailnet = args.tailnet.is_some();
    let external = args.web_origin.clone();
    let external_host = external.as_ref().map(|origin| origin["https://".len()..].to_owned());
    let mut auth = WebAuth::default();
    let instance = crate::execution_journal::owner()?;
    let local_key = auth::startup_key(&mut auth, &state, Audience::Local, &origin, args.web_keep_url)?;
    let local_link = format!("{origin}/#hrns={local_key}");
    let external_link = external.as_ref().map(|origin| -> Result<String> {
        let key = auth::startup_key(&mut auth, &state, Audience::External, origin, args.web_keep_url)?;
        Ok(format!("{origin}/#hrns={key}"))
    }).transpose()?;
    unsafe {
        let mut action: libc::sigaction = std::mem::zeroed();
        action.sa_sigaction = crate::on_signal as *const () as usize;
        libc::sigemptyset(&mut action.sa_mask);
        for signal in [libc::SIGINT, libc::SIGTERM, libc::SIGHUP] {
            if libc::sigaction(signal, &action, std::ptr::null_mut()) != 0 {
                return Err(io::Error::last_os_error().into());
            }
        }
    }
    if let Some(mut pipe) = link_output {
        let mut message = serde_json::to_vec(&json!({"local": local_link, "external": external_link}))?;
        message.push(b'\n');
        if message.len() > 512 || pipe.write(&message).ok() != Some(message.len()) {
            bail!("could not publish Web links to the private pipe");
        }
    } else {
        eprintln!("hrns UI link: {local_link}");
        if let Some(link) = &external_link {
            eprintln!("hrns UI link (external): {link}");
        }
    }
    drop(local_key);
    drop(local_link);
    drop(external_link);
    if (explicit_queue || recover_pending) && args.queue_autostart && !args.read_only && args.allow_exec && let Some(queue) = &queue
        && let Err(error)=crate::terminal::ensure_queue_parent(args, config, queue) {
        queue_error=Some(error.to_string());
    }
    conversation.queue = queue;
    let mut runner = Runner {
        #[cfg(target_os = "macos")]
        desktop,
        conversation,
        live: Live::default(),
        ask: None,
        ask_number: 0,
        stopped_approval_workers: Vec::new(),
        mcp_refresh_result: None,
        worker_log_start: 0,
        worker_tools: None,
        worker: None,
        shell: None,
        login: None,
        status: json!({"active":false}),
        tail: String::new(),
        send_now: false,
        queue_error,
        queue_recovery:terminal::QueueParentRecovery::new(),
        watched_jobs:BTreeMap::new(),
        ready_jobs:Vec::new(),
        current_queued_jobs:BTreeSet::new(),
        watched_checked:Instant::now(),
        auto_retry_after:Instant::now(),
        auto_hops:BTreeMap::new(),
        auto_start_failures:BTreeMap::new(),
    };
    if runner.conversation.queue.is_some() {
        let names=sessions(&state)?;
        for (_, session, _) in names {runner.restore_watches(&session);}
    }
    println!("hrns UI: {origin}/");
    if let Some(external) = &external {
        let label = if tailnet.is_some() { "your tailnet" } else { "through your proxy" };
        println!("hrns UI ({label}): {external}/");
    }
    io::stdout().flush()?;
    while !crate::CANCELLED.load(Ordering::Relaxed) {
        if tailnet.as_mut().is_some_and(crate::tailnet::Serve::ended) {
            tailnet = None;
            #[cfg(target_os = "macos")]
            auth.end_serve();
            eprintln!("hrns: tailscale serve が終了したため、tailnet からは開けなくなりました。この端末の URL は使えます。");
        }
        runner.poll(&flow)?;
        match listener.accept() {
            Ok((mut stream, _)) => {
                // A malformed request or disconnected browser never kills the service.
                let response = (|| -> Result<()> {
                    // macOS accept inherits O_NONBLOCK from the listener. Reads
                    // below use bounded blocking timeouts, including split headers.
                    stream.set_nonblocking(false)?;
                    let request = match read_request(&mut stream) {
                        Ok(request) => request,
                        Err(_) => return respond(&mut stream, 400, "application/json", br#"{"error":"invalid HTTP request"}"#),
                    };
                    // The host names the origin; a request's Origin must be that same one.
                    let expected = match request.headers.get("host") {
                        Some(value) if value == &host => Some(&origin),
                        Some(value) if external_host.as_ref() == Some(value)
                            && (!uses_tailnet || tailnet.is_some()) => external.as_ref(),
                        _ => None,
                    };
                    let Some(expected) = expected else { return forbidden(&mut stream) };
                    let sent_origin = request.headers.get("origin");
                    if request.query.contains_key("t")
                        || sent_origin.is_some_and(|value| value != expected)
                        || (request.method == "POST" && sent_origin.is_none())
                    {
                        return forbidden(&mut stream);
                    }
                    let audience = if expected == &origin { Audience::Local } else { Audience::External };
                    // The iframe receives a short-lived grant for this view only.
                    if request.method == "GET" && request.path == "/mcp-app" {
                        use crate::mcp_security::dispatcher::{Caller, Operation, Scope};
                        let (Some(id), Some(session), Some(ticket)) = (
                            request.query.get("id"), request.query.get("session"), request.query.get("v")
                        ) else { return forbidden(&mut stream) };
                        if !auth.authorize_app_view(audience, id, session, ticket, Instant::now()) {
                            return forbidden(&mut stream);
                        }
                        let mut args = runner.conversation.args.clone();
                        if &args.session != session { args.tui_approval_session = None; }
                        args.session.clone_from(session);
                        let app = Scope::session(&args, Caller::AppView)
                            .and_then(|scope| crate::mcp_client::load_app(&scope, id, Operation::AppHtml));
                        return match app {
                            Ok(app) => respond_app(&mut stream, &app),
                            Err(_) => forbidden(&mut stream),
                        };
                    }
                    if request.method == "GET" && request.path == "/" {
                        return respond_page(&mut stream);
                    }
                    if request.method == "GET" && request.path == "/favicon.svg" {
                        return respond(&mut stream, 200, "image/svg+xml", ICON);
                    }
                    if request.path.starts_with("/api/auth/") {
                        let result = auth_route(&mut stream, &request, &mut auth, audience, expected, &instance);
                        #[cfg(target_os = "macos")]
                        runner.check_desktop();
                        return result;
                    }
                    let Some(web_session) = session(&request, &auth, audience, Instant::now()) else {
                        return forbidden(&mut stream);
                    };
                    // Only a running Serve child qualifies. A --web-origin proxy can
                    // have the same hostname. Gate the UI's run ID just like the feed.
                    #[cfg(target_os = "macos")]
                    let live_lease = || auth.live_lease(audience, web_session,
                        live_on_tailnet, tailnet.is_some(), Instant::now());
                    #[cfg(target_os = "macos")]
                    if matches!(request.path.as_str(), "/api/desktop/live" | "/api/desktop/stream") {
                        let Some(lease) = live_lease() else {
                            return forbidden(&mut stream);
                        };
                        if let Some(server) = &runner.desktop {
                            return server.get(&request, &mut stream, lease);
                        }
                        return respond(&mut stream, 404, "application/json", b"{}");
                    }
                    if let Some((kind, body)) = computer_get(&request, &state)? {
                        return respond(&mut stream, 200, kind, &body);
                    }
                    let live = request.method == "GET" && request.path == "/api/live";
                    let via_proxy = external_host.as_ref().is_some_and(|host| request.headers.get("host") == Some(host));
                    let app_view = (request.method == "GET" && request.path == "/api/mcp-app")
                        .then(|| request.query.get("id").cloned().zip(request.query.get("session").cloned()))
                        .flatten();
                    #[cfg(target_os = "macos")]
                    let lease = auth.desktop_lease(audience, web_session, &runner.conversation.config,
                        tailnet.is_some(), Instant::now());
                    #[cfg(not(target_os = "macos"))]
                    let lease = None;
                    let (code, mut value) = route(request, &mut runner, &flow, &state, &root, via_proxy, lease)?;
                    #[cfg(target_os = "macos")]
                    if live && code == 200 && let Some(server) = &runner.desktop && let Some(lease) = live_lease() {
                        value["desktop"] = server.status(&lease);
                    }
                    if code == 200 && let Some((id, session)) = app_view {
                        value["view_ticket"] = json!(auth.issue_app_view(audience, web_session, id, session, Instant::now())?);
                    }
                    let bytes = serde_json::to_vec(&value)?;
                    if live {
                        stream.set_nonblocking(true)?;
                        let _ = write_response(&mut stream, code, "application/json", &bytes);
                        Ok(())
                    } else {
                        respond(&mut stream, code, "application/json", &bytes)
                    }
                })();
                if let Err(e) = response {
                    let _ = respond(
                        &mut stream,
                        400,
                        "application/json",
                        &serde_json::to_vec(&json!({"error":e.to_string()}))?,
                    );
                }
            }
            Err(e) if e.kind() == io::ErrorKind::WouldBlock => {
                std::thread::sleep(Duration::from_millis(20))
            }
            Err(e) if e.kind() == io::ErrorKind::Interrupted => continue,
            Err(e) => return Err(e.into()),
        }
    }
    Ok(())
}

#[cfg(test)]
mod computer_tests;

#[cfg(test)]
mod tests {
    use super::*;

    #[cfg(target_os = "macos")]
    pub(super) fn desktop_session(auth: &mut WebAuth) -> auth::Lease {
        let now = Instant::now();
        let key = auth.issue_link(Audience::Local, now).unwrap();
        let Exchange::Issued(token) = auth.exchange(Audience::Local, &key, now).unwrap() else { panic!() };
        let fp = auth.authorize(Audience::Local, &token, now).unwrap();
        auth.live_lease(Audience::Local, fp, false, false, now).unwrap()
    }

    #[cfg(target_os = "macos")]
    #[test]
    fn web_desktop_only_owner_controls_the_turn() {
        let mut auth = WebAuth::default();
        let owner = desktop_session(&mut auth);
        let other = desktop_session(&mut auth);
        let turn = desktop_live::Turn::new(owner.clone(), 42, "main", 7);
        let body = json!({"session":"main"});
        for caller in [Some(&owner), Some(&other), None] {
            assert!(!turn.conflict("/api/stop", &body, caller, false));
            assert!(!turn.conflict("/api/stop", &body, caller, true));
        }
        for path in ["/api/input", "/api/ask", "/api/cancel-input"] {
            assert!(!turn.conflict(path, &body, Some(&owner), false));
            assert!(turn.conflict(path, &body, Some(&owner), true));
            assert!(turn.conflict(path, &body, Some(&other), false));
            assert!(turn.conflict(path, &body, None, false));
        }
        assert!(turn.conflict("/api/run", &body, Some(&owner), false));
        assert!(turn.conflict("/api/input", &json!({"session":"other"}), Some(&owner), false));
        drop(auth);
        assert!(turn.conflict("/api/input", &body, Some(&owner), false));
    }

    fn with_mcp_app(test: impl FnOnce(&crate::config::Args, &str)) {
        struct Workspace(std::path::PathBuf);
        impl Drop for Workspace {
            fn drop(&mut self) {
                let _ = std::fs::remove_dir_all(&self.0);
            }
        }
        let mut nonce = [0; 8];
        getrandom::getrandom(&mut nonce).unwrap();
        let root = Workspace(std::env::temp_dir().join(format!("hrns-mcp-app-{:x}", u64::from_ne_bytes(nonce))));
        std::fs::create_dir(&root.0).unwrap();
        let args = crate::config::Args::parse_from([
            "--access", "full", "--extensions", "+mcp_servers", "--root", root.0.to_str().unwrap(),
        ].into_iter().map(str::to_owned)).unwrap().unwrap();
        std::fs::write(root.0.join(".test-user-mcp.json"), json!({"mcpServers":{"counter":{
            "command":"python3", "args":[std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("eval/fixtures/mcp_apps_server.py")]
        }}}).to_string()).unwrap();
        use crate::mcp_security::dispatcher::{Caller, Scope};
        let scope = Scope::session(&args, Caller::Model).unwrap();
        let id = crate::mcp_client::with_test_server(&scope, "counter", |server|
            crate::mcp_client::keep_app(&scope, &server.origin, "show", "ui://counter/view",
                "", &json!({}), (&json!({}), &json!({}))),
        ).unwrap();
        test(&args, &id);
    }

    #[test]
    fn mcp_security_app_errors_keep_tool_names_out_of_messages() {
        let tools = [("bump", true), ("model_only", false), ("model_<sample>", false)].map(|(name, for_app)| {
            crate::mcp_client::Tool {
                server: 0, tool: name.into(), name: name.into(), description: String::new(),
                schema: json!({"type":"object"}), ui: None, for_model: !for_app, for_app,
            }
        });
        assert_eq!(crate::mcp_client::app_tool(&tools, "bump").unwrap().tool, "bump");
        for (name, expected) in [
            ("missing", "MCP App tool was not found"),
            ("<sample>\x1b[31m", "MCP App tool was not found"),
            ("model_only", "MCP tool is not available to apps"),
            ("model_<sample>", "MCP tool is not available to apps"),
        ] {
            assert_eq!(crate::mcp_client::app_tool(&tools, name).err().unwrap().to_string(), expected);
        }
    }

    #[test]
    fn mcp_security_app_context_keeps_safe_structure_and_enforces_limits() {
        with_mcp_app(|args, id| {
            let context = |structured| mcp_app_request(args, "/api/mcp-app/context", &json!({
                "id":id, "text":"Readable 日本語 <sample>", "structuredContent":structured
            }));
            let mut deep = Value::Null;
            for _ in 0..17 { deep = json!({"nested":deep}); }
            assert!(context(deep).unwrap_err().to_string().contains("depth limit"));
            assert!(context(json!(vec![0; 1024])).unwrap_err().to_string().contains("node limit"));
            let result = context(json!({"normal":"Readable", "external":"\x1b[31m<sample> & value"})).unwrap();
            assert_eq!(result["text"], format!(
                "<mcp-app-context server=\"counter\" tool=\"show\" app_id=\"{id}\" untrusted=\"true\">\n\
                 counter · show: Readable 日本語 &lt;sample&gt;\n\
                 {{\"external\":\"&lt;sample&gt; &amp; value\",\"normal\":\"Readable\"}}\n</mcp-app-context>"
            ));
        });
    }

    #[test]
    fn turn_provenance_app_attachment_revalidation_allows_discarding_a_stale_item() {
        with_mcp_app(|args, id| {
            let context = [json!({"id":id,"text":"Pending context"})];
            assert_eq!(app_turn_context(args, &args.session, &context).unwrap().len(), 1);
            let path = args.root.join(".test-user-mcp.json");
            let mut changed: Value = serde_json::from_slice(&std::fs::read(&path).unwrap()).unwrap();
            changed["mcpServers"]["counter"]["timeout_secs"] = json!(10);
            std::fs::write(path, changed.to_string()).unwrap();
            assert!(app_turn_context(args, &args.session, &context).unwrap_err()
                .to_string().contains("binding changed"));
            assert!(app_turn_context(args, &args.session, &[]).unwrap().is_empty());
        });
    }

    #[test]
    fn mcp_security_app_callbacks_enforce_session_binding_and_read_only() {
        let calls = [
            ("/api/mcp-app/call", json!({"name":"bump","arguments":{"by":2}})),
            ("/api/mcp-app/read", json!({"uri":"note://readme"})),
        ];
        with_mcp_app(|args, id| {
            for (route, mut body) in calls {
                body["id"] = json!(id);
                assert!(mcp_app_request(args, route, &body).is_ok());
                let mut read_only = args.clone();
                read_only.read_only = true;
                assert!(mcp_app_request(&read_only, route, &body).is_err());
                body["session"] = json!("other");
                assert!(mcp_app_request(args, route, &body).is_err());
            }
            let path = args.root.join(".test-user-mcp.json");
            let mut changed: Value = serde_json::from_slice(&std::fs::read(&path).unwrap()).unwrap();
            changed["mcpServers"]["counter"]["timeout_secs"] = json!(10);
            std::fs::write(path, changed.to_string()).unwrap();
            let error = mcp_app_request(args, "/api/mcp-app/read", &json!({"id":id,"uri":"note://readme"})).unwrap_err();
            assert!(error.to_string().contains("binding changed"));
        });
    }

    #[test]
    fn conversation_views_allow_skills_and_mcp_without_allowing_commands() {
        for kind in ["skills", "status", "plan", "tools", "memory", "mcp"] {
            assert!(valid_conversation_view(kind), "{kind}");
        }
        for kind in ["skill", "skills 2", "new", "/skills", "export", "mcp refresh", "mcp mode eager"] {
            assert!(!valid_conversation_view(kind), "{kind}");
        }
    }

    #[test]
    fn larger_body_limit_requires_an_exact_upload_target() {
        for (target, expected) in [
            ("/api/paste-image", "incomplete HTTP body"),
            ("/api/attach", "incomplete HTTP body"),
            ("/api/paste-image?view=1", "HTTP body limit exceeded"),
            ("/api/attach?view=1", "HTTP body limit exceeded"),
            ("/api/auth/exchange", "HTTP body limit exceeded"),
        ] {
            let listener = TcpListener::bind(("127.0.0.1", 0)).unwrap();
            let mut client = TcpStream::connect(listener.local_addr().unwrap()).unwrap();
            let (mut server, _) = listener.accept().unwrap();
            write!(
                client,
                "POST {target} HTTP/1.1\r\nHost: localhost\r\nContent-Length: {}\r\n\r\n",
                BODY_LIMIT + 1
            )
            .unwrap();
            client.shutdown(std::net::Shutdown::Write).unwrap();

            let error = read_request(&mut server).err().expect("body is absent");
            assert_eq!(error.to_string(), expected, "{target}");
        }
    }

    #[test]
    fn about_abbreviates_only_paths_inside_the_effective_home() {
        let Some(home) = crate::task_roots::effective_user_home()
            .unwrap()
            .and_then(|path| path.canonicalize().ok())
            .filter(|path| path.parent().is_some())
        else {
            return;
        };

        assert_eq!(display_root(&home), Path::new("~"));
        assert_eq!(display_root(&home.join("workspace/task")), Path::new("~/workspace/task"));
        let sibling = home.with_file_name(format!("{}-other", home.file_name().unwrap().to_string_lossy()));
        assert_eq!(display_root(&sibling), sibling);
    }

    #[test]
    fn session_summary_counts_the_last_run_only() {
        let directory = crate::supervisor::scoped::Directory::new().unwrap();
        let store = crate::storage::Storage::open(&directory.0).unwrap();
        for event in [
            json!({"type":"user","text":"request"}),
            json!({"type":"tool_end","name":"read","is_error":true}),
            json!({"type":"run_start"}),
            json!({"type":"tool_start","name":"exec"}),
            json!({"type":"tool_end","name":"exec","result":"exit_code=0 timed_out=false truncated=false"}),
            json!({"type":"tool_start","name":"read"}),
            json!({"type":"tool_end","name":"read","is_error":true}),
            json!({"type":"done","status":"answered"}),
        ] {
            store.append("main", &event).unwrap();
        }
        let state = Confined::private_state(&directory.0).unwrap();
        assert_eq!(session_summary(&state, "main").unwrap(),
            json!({"outcome":"completed","operations":2,"failures":1}));
    }

    #[test]
    fn session_navigation_uses_conversation_journals() {
        let directory = crate::supervisor::scoped::Directory::new().unwrap();
        let store = crate::storage::Storage::open(&directory.0).unwrap();
        store.append("main", &json!({"type":"user","text":"request"})).unwrap();
        store.append_metric(&json!({"tokens":5})).unwrap();
        store.append("witness", &json!({"op":"write","path":"note.txt"})).unwrap();
        store.append("other", &json!({"type":"run_start"})).unwrap();

        let state = Confined::private_state(&directory.0).unwrap();
        let names = sessions(&state).unwrap();
        assert_eq!(names.len(), 1);
        assert_eq!(names[0].1, "main");
        assert_eq!(events(&state, "main", 0).unwrap()["events"][0]["text"], "request");
        for name in ["metrics", "witness", "other"] {
            assert!(events(&state, name, 0).is_err(), "{name} was exposed as a conversation");
        }
    }
}
