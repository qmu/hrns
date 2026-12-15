//! Credential-free MCP adapter over the common Rust/Lua tools: stdio, or Streamable HTTP with OAuth (`--http`).
mod http;
use crate::{
    config::{Args, Config},
    error::{Context, Result},
    runtime::Runtime,
};
use serde_json::{Value, json};
use std::{
    collections::BTreeSet,
    fs::{File, OpenOptions},
    io::{Read, Write},
    os::{fd::FromRawFd, unix::fs::OpenOptionsExt},
    path::{Path, PathBuf},
    sync::atomic::Ordering,
};
const LIMIT: usize = 1024 * 1024;
const VERSIONS: &[&str] = &["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"];
fn error(id: Value, code: i64, message: &str) -> Value {
    json!({"jsonrpc":"2.0","id":id,"error":{"code":code,"message":message}})
}
struct Audit {
    file: Option<File>,
    count: usize,
}
impl Audit {
    fn record(&mut self, event: &str, request: Option<&Value>) -> Result<()> {
        if self.count >= 10002 {
            return Ok(());
        }
        if let Some(file) = &mut self.file {
            let mut item = json!({"event":event});
            if let Some(request) = request {
                let method = request["method"]
                    .as_str()
                    .filter(|m| {
                        matches!(
                            *m,
                            "initialize"
                                | "notifications/initialized"
                                | "ping"
                                | "tools/list"
                                | "tools/call"
                                | "resources/list"
                                | "resources/templates/list"
                                | "prompts/list"
                        )
                    })
                    .unwrap_or("other");
                item["method"] = json!(method);
            }
            serde_json::to_writer(&mut *file, &item)?;
            file.write_all(b"\n")?;
            file.flush()?;
            self.count += 1;
        }
        Ok(())
    }
}
/// Native clients commonly report absolute local paths. Convert only the three
/// standard file tools and only beneath the operator's already-canonical root.
/// The common runtime still performs no-follow, state-directory and effect checks.
fn local_file_arguments(root: &Path, tool: &str, arguments: &mut Value) -> Result<()> {
    if !matches!(tool,"read"|"write"|"edit") { return Ok(()); }
    let Some(path)=arguments["path"].as_str() else { return Ok(()); };
    let absolute=Path::new(path);
    if !absolute.is_absolute() { return Ok(()); }
    let relative=absolute.strip_prefix(root).map_err(|_|crate::err!("absolute file path is outside the declared workspace; use a workspace-relative path"))?;
    if relative.as_os_str().is_empty() || relative.components().any(|part|!matches!(part,
        std::path::Component::Normal(name) if name!=".hrns") && part!=std::path::Component::CurDir) {
        bail!("file path must stay in workspace and outside .hrns; parent traversal is not allowed");
    }
    arguments["path"]=json!(relative.to_str().context("workspace path must be UTF-8")?);
    Ok(())
}

fn workspace_root(root: &Path) -> Result<Option<crate::confined::Confined>> {
    let Some(expected) = std::env::var_os("HRNS_WORKSPACE_MCP_ROOT") else { return Ok(None); };
    use std::os::unix::fs::MetadataExt;
    let cwd = std::fs::metadata(".")?;
    let declared = root.metadata()?;
    if expected != format!("{}:{}", declared.dev(), declared.ino()).as_str()
        || (declared.dev(), declared.ino()) != (cwd.dev(), cwd.ino()) {
        bail!("workspace MCP launch directory changed");
    }
    Ok(Some(crate::confined::Confined::open(Path::new("."))?))
}

fn invoke(args: &Args, config: &Config, request: Value, image:Option<&str>) -> Result<Value> {
    let pinned = workspace_root(&args.root)?;
    Runtime::tool_server(args, config.clone(), &crate::CANCELLED,image.map(str::to_owned), pinned)?.tool_request(&request)
}
struct Server<'a> {
    args: &'a Args,
    config: &'a Config,
    image:Option<&'a str>,
    tools: Value,
    phase: u8,
    seen: BTreeSet<String>,
}
impl Server<'_> {
    fn handle(&mut self, request: Value) -> Value {
        let id = request.get("id").cloned().unwrap_or(Value::Null);
        let Some(method) = request["method"]
            .as_str()
            .filter(|_| request.is_object() && request["jsonrpc"] == "2.0")
        else {
            return error(Value::Null, -32600, "invalid request");
        };
        if request.get("id").is_none() {
            if method == "notifications/initialized" && self.phase == 1 {
                self.phase = 2
            }
            return Value::Null;
        }
        if !(id.is_i64() || id.is_u64() || id.as_str().is_some_and(|s| s.chars().count() <= 128)) {
            return error(Value::Null, -32600, "invalid request id");
        }
        if self.seen.len() >= 10000 || !self.seen.insert(id.to_string()) {
            return error(id, -32600, "duplicate request id or request limit reached");
        }
        let empty = json!({});
        let params = request.get("params").unwrap_or(&empty);
        if !params.is_object() {
            return error(id, -32602, "invalid params");
        }
        let result = if method == "initialize" && self.phase == 0 {
            self.phase = 1;
            let version = params["protocolVersion"]
                .as_str()
                .filter(|s| VERSIONS.contains(s))
                .unwrap_or(VERSIONS[0]);
            json!({"protocolVersion":version,"capabilities":{"tools":{"listChanged":false}},"serverInfo":{"name":"hrns-confined-tools","version":"0.1.0"}})
        } else if method == "ping" {
            json!({})
        } else if self.phase != 2 {
            return error(id, -32002, "server not initialized");
        } else if method == "tools/list" {
            json!({"tools":self.tools})
        } else if method == "tools/call" {
            let arguments = params.get("arguments").unwrap_or(&empty);
            let Some(name) = params["name"].as_str().filter(|name| {
                arguments.is_object()
                    && self
                        .tools
                        .as_array()
                        .is_some_and(|tools| tools.iter().any(|tool| tool["name"] == *name))
            }) else {
                return error(id, -32602, "invalid tool name or arguments");
            };
            let mut random = [0u8; 16];
            if aws_lc_rs::rand::fill(&mut random).is_err() {
                return error(id, -32603, "tool sequence unavailable");
            }
            let sequence: String = random.iter().map(|b| format!("{b:02x}")).collect();
            let mut input =
                json!({"operation":"call","name":name,"arguments":arguments,"sequence":sequence});
            if serde_json::to_vec(&input)
                .map_or(true, |bytes| bytes.len() > self.config.context_bytes / 2)
            {
                return error(id, -32602, "tool arguments exceed configured input limit");
            }
            if self.config.environment_command.is_empty()
                && let Err(error)=local_file_arguments(&self.args.root,name,&mut input["arguments"]) {
                return json!({"jsonrpc":"2.0","id":id,"result":{"content":[{"type":"text","text":error.to_string()}],"isError":true}});
            }
            invoke(self.args,self.config,input,self.image).unwrap_or_else(|_|json!({"content":[{"type":"text","text":"tool request failed; not retried"}],"isError":true}))
        } else {
            return error(id, -32601, "method not found");
        };
        json!({"jsonrpc":"2.0","id":id,"result":result})
    }
}
fn outside(path: &Path, root: &Path, limit: u64) -> Result<PathBuf> {
    let path = path.canonicalize()?;
    if path.starts_with(root) || !path.is_file() || path.metadata()?.len() > limit {
        bail!("operator file must be bounded and outside workspace")
    }
    Ok(path)
}
pub fn run(values: Vec<String>) -> Result<()> {
    let mut parsed = vec![
        "--preset".to_owned(),
        "standard".to_owned(),
        "--no-exec".to_owned(),
        "--access".to_owned(),
        "hermetic".to_owned(),
    ];
    let mut values = values.into_iter();
    let mut audit_path = None;
    let mut image=None;
    let mut listen: Option<String> = None;
    while let Some(flag) = values.next() {
        match flag.as_str() {
            "--root" | "--config" => {
                parsed.push(flag);
                parsed.push(values.next().context("MCP option requires value")?);
            }
            "--exec-image" => {
                if image.is_some() {bail!("duplicate MCP execution image");}
                image=Some(values.next().context("MCP execution image required")?);
            }
            "--tool-plugin" => {
                parsed.push("--plugin".into());
                parsed.push(values.next().context("MCP plugin required")?);
            }
            "--allow-exec" | "--no-exec" | "--read-only" => parsed.push(flag),
            "--http" => {
                if listen.is_some() {bail!("duplicate MCP listen address");}
                listen=Some(values.next().context("MCP listen address required, e.g. 127.0.0.1:8765")?);
            }
            "--audit-log" => {
                if audit_path.is_some() {
                    bail!("duplicate audit log")
                };
                audit_path = Some(PathBuf::from(values.next().context("audit log required")?));
            }
            "--help" | "-h" => {
                eprintln!(
                    "hrns mcp --root DIR [--config FILE] [--read-only] [--allow-exec] [--exec-image SHA256] [--tool-plugin FILE] [--audit-log FILE] [--http 127.0.0.1:PORT]\nTool-only stdio server, or Streamable HTTP on a loopback address with OAuth sign-in (the sign-in code is printed on stderr); execution requires a configured isolated executor or explicit configured Docker image; no inference."
                );
                return Ok(());
            }
            _ => bail!("unsupported MCP option"),
        }
    }
    let mut args = Args::parse_from(parsed.into_iter())?.context("MCP arguments required")?;
    args.model = None;
    args.base_url = None;
    args.root = args.root.canonicalize()?;
    workspace_root(&args.root)?;
    if std::env::current_exe()?.canonicalize()?.starts_with(&args.root) {
        bail!("trusted MCP binary must be outside workspace");
    }
    if let Some(config) = args.config.as_mut() {
        *config = outside(config, &args.root, 16384)?
    }
    if args.plugin.len() > 1 {
        bail!("one trusted MCP tool plugin supported")
    }
    for plugin in &mut args.plugin {
        *plugin = outside(plugin, &args.root, 16384)?
    }
    let config = Config::load(&args)?;
    if config.parent_stdio
        || config.broker_stdio
        || config.broker_socket.is_some()
        || config.executor_stdio
        || config.artifact_stdio
        || config.secret_broker.is_some()
        || config.base_url_explicit
    {
        bail!("MCP cannot receive inference, credential or stdio-channel authority")
    }
    if let Some(selected)=image.as_ref() {
        if !args.allow_exec || args.read_only || config.executor_socket.is_some() {bail!("MCP Docker image requires explicit execution and no external executor");}
        if !config.docker["images"].as_array().is_some_and(|images|images.contains(&json!(selected))) {bail!("MCP Docker image not configured by parent");}
        let program=Path::new(config.docker["program"].as_str().context("MCP Docker program missing")?).canonicalize()?;
        if program.starts_with(&args.root) {bail!("MCP Docker program must be outside workspace");}
    }
    if args.allow_exec && config.executor_socket.is_none() && image.is_none() {
        bail!("MCP execution requires an isolated configured executor or explicit Docker image")
    }
    let file = if let Some(path) = audit_path {
        let parent = path
            .parent()
            .filter(|parent|!parent.as_os_str().is_empty())
            .unwrap_or(Path::new("."))
            .canonicalize()?;
        if parent.starts_with(&args.root) {
            bail!("audit must live outside workspace")
        }
        Some(
            OpenOptions::new()
                .write(true)
                .create_new(true)
                .mode(0o600)
                .custom_flags(libc::O_NOFOLLOW)
                .open(parent.join(path.file_name().context("audit filename required")?))?,
        )
    } else {
        None
    };
    let mut audit = Audit { file, count: 0 };
    audit.record("started", None)?;
    unsafe {
        let mut action: libc::sigaction = std::mem::zeroed();
        action.sa_sigaction = crate::on_signal as *const () as usize;
        libc::sigemptyset(&mut action.sa_mask);
        for signal in [libc::SIGTERM, libc::SIGINT] {
            if libc::sigaction(signal, &action, std::ptr::null_mut()) != 0 {
                return Err(std::io::Error::last_os_error().into());
            }
        }
    }
    let mut tools = invoke(&args, &config, json!({"operation":"list"}),image.as_deref())?["tools"].clone();
    if config.environment_command.is_empty() {
        for tool in tools.as_array_mut().into_iter().flatten() {
            if matches!(tool["name"].as_str(),Some("read"|"write"|"edit")) {
                tool["inputSchema"]["properties"]["path"]["description"]=json!("Workspace-relative file path, or an absolute path under this server's declared local workspace root. Parent traversal, .hrns and symlinks remain forbidden.");
            }
        }
    }
    if !tools.is_array() {
        bail!("invalid native tool schemas")
    }
    if let Some(listen) = listen {
        let make = || Server { args: &args, config: &config, image: image.as_deref(), tools: tools.clone(), phase: 0, seen: BTreeSet::new() };
        http::serve(&listen, make, &mut audit)?;
        audit.record("stopped", None)?;
        return Ok(());
    }
    let mut server = Server {
        args: &args,
        config: &config,
        image:image.as_deref(),
        tools,
        phase: 0,
        seen: BTreeSet::new(),
    };
    let mut pending = Vec::new();
    let input_fd=unsafe { libc::fcntl(libc::STDIN_FILENO,libc::F_DUPFD_CLOEXEC,3) };
    if input_fd<0 {return Err(std::io::Error::last_os_error().into())}
    let mut input=unsafe {File::from_raw_fd(input_fd)};
    let mut output = std::io::stdout().lock();
    while !crate::CANCELLED.load(Ordering::Relaxed) {
        let mut poll = libc::pollfd {
            fd: libc::STDIN_FILENO,
            events: libc::POLLIN,
            revents: 0,
        };
        let ready = unsafe { libc::poll(&mut poll, 1, 100) };
        if ready < 0 {
            if std::io::Error::last_os_error().kind() == std::io::ErrorKind::Interrupted {
                continue;
            }
            return Err(std::io::Error::last_os_error().into());
        }
        if ready == 0 {
            continue;
        }
        let mut bytes = [0u8; 4096];
        let size = match input.read(&mut bytes) {
            Ok(0) => break,
            Ok(size) => size,
            Err(e) if e.kind() == std::io::ErrorKind::Interrupted => continue,
            Err(e) => return Err(e.into()),
        };
        pending.extend_from_slice(&bytes[..size]);
        while let Some(end) = pending.iter().position(|&b| b == b'\n') {
            if end + 1 > LIMIT {
                bail!("MCP frame exceeds limit")
            }
            let line: Vec<_> = pending.drain(..=end).collect();
            let reply = match crate::controller::json::parse(&line) {
                Ok(request) => {
                    audit.record("request", Some(&request))?;
                    server.handle(request)
                }
                Err(_) => error(Value::Null, -32700, "invalid JSON request"),
            };
            if !reply.is_null() {
                let bytes = serde_json::to_vec(&reply)?;
                if bytes.len() > LIMIT {
                    bail!("MCP response exceeds limit")
                };
                output.write_all(&bytes)?;
                output.write_all(b"\n")?;
                output.flush()?
            }
        }
        if pending.len() >= LIMIT {
            bail!("MCP frame exceeds limit")
        }
    }
    audit.record("stopped", None)?;
    Ok(())
}

#[cfg(test)]
mod path_tests {
    use super::*;
    #[test]
    fn absolute_file_aliases_are_component_scoped_and_never_resolve_parent_or_private_paths() {
        let root=Path::new("/workspace");
        for tool in ["read","write","edit"] {
            let mut args=json!({"path":"/workspace/src/file.rs","content":"keep"});
            local_file_arguments(root,tool,&mut args).unwrap();
            assert_eq!(args,json!({"path":"src/file.rs","content":"keep"}));
            for path in ["/workspace2/file","/elsewhere/file","/workspace/../elsewhere/file",
                "/workspace/src/../file","/workspace/.hrns/private","/workspace/src/.hrns/private","/workspace"] {
                let mut args=json!({"path":path});let before=args.clone();
                assert!(local_file_arguments(root,tool,&mut args).is_err());assert_eq!(args,before);
            }
        }
        for (tool,path) in [("read","src/file"),("read","../file"),("custom","/elsewhere/file")] {
            let mut args=json!({"path":path});let before=args.clone();
            local_file_arguments(root,tool,&mut args).unwrap();assert_eq!(args,before);
        }
    }
}
