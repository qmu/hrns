//! Execution environment: the workspace's files and commands served by another process,
//! usually on another machine (`["ssh","host","hrns","env-serve","--root","/srv/w"]`).
//! The loop, the model and every credential stay in this process; the environment only
//! sees file operations and commands, and serves them with its own confinement and sandbox.
//! A configured environment never falls back to the local workspace.
//!
//! Wire: newline-delimited JSON. The server first prints
//! `{"type":"environment","version":1,"host":…,"root":…,"sandbox":…}`; then each request
//! `{"op":…,…}` gets exactly one `{"ok":…}` or `{"error":"…"}`. Bytes travel as hex.
use crate::error::{Context, Result};
use serde_json::{Value, json};
use std::io::{BufRead, BufReader, Read, Write};
use std::process::{Child, ChildStdin, ChildStdout, Command, Stdio};
use std::sync::Mutex;

const LINE_LIMIT: u64 = 8 * 1024 * 1024;

pub fn hex(bytes: &[u8]) -> String { bytes.iter().map(|b| format!("{b:02x}")).collect() }

pub fn unhex(text: &str) -> Result<Vec<u8>> {
    if !text.len().is_multiple_of(2) { bail!("invalid hex"); }
    (0..text.len()).step_by(2)
        .map(|i| u8::from_str_radix(&text[i..i + 2], 16).map_err(|_| crate::err!("invalid hex")))
        .collect()
}

pub struct Client {
    io: Mutex<(ChildStdin, BufReader<ChildStdout>)>,
    child: Mutex<Child>,
    pub description: Value,
}

impl Client {
    pub fn start(argv: &[String]) -> Result<Self> {
        let (program, args) = argv.split_first().context("environment_command is empty")?;
        let mut child = Command::new(program).args(args).stdin(Stdio::piped()).stdout(Stdio::piped())
            .stderr(Stdio::inherit()).spawn().map_err(|error| crate::err!("cannot start environment {program}: {error}"))?;
        let stdin = child.stdin.take().context("environment stdin")?;
        let mut stdout = BufReader::new(child.stdout.take().context("environment stdout")?);
        let description = read_line(&mut stdout)?;
        if description["type"] != "environment" || description["version"] != 1 {
            let _ = child.kill();
            bail!("environment did not identify itself as an hrns environment v1");
        }
        Ok(Self { io: Mutex::new((stdin, stdout)), child: Mutex::new(child), description })
    }

    pub fn call(&self, request: Value) -> Result<Value> {
        let mut io = self.io.lock().map_err(|_| crate::err!("environment connection poisoned"))?;
        let mut line = request.to_string();
        line.push('\n');
        io.0.write_all(line.as_bytes()).and_then(|()| io.0.flush()).context("environment connection lost")?;
        let reply = read_line(&mut io.1)?;
        if let Some(error) = reply.get("error") {
            bail!("{}", error.as_str().unwrap_or("environment error"));
        }
        reply.get("ok").cloned().context("environment reply has neither ok nor error")
    }

    pub fn text(&self, op: &str, args: Value) -> Result<String> {
        let mut request = args;
        request["op"] = json!(op);
        Ok(self.call(request)?.as_str().context("environment returned no text")?.to_owned())
    }
}

impl Drop for Client {
    fn drop(&mut self) {
        if let Ok(mut child) = self.child.lock() { let _ = child.kill(); let _ = child.wait(); }
    }
}

fn read_line(reader: &mut impl BufRead) -> Result<Value> {
    let mut line = String::new();
    let read = reader.take(LINE_LIMIT).read_line(&mut line).context("environment connection lost")?;
    if read == 0 { bail!("environment connection closed"); }
    if !line.ends_with('\n') { bail!("environment reply exceeds limit"); }
    serde_json::from_str(&line).context("environment reply is not JSON")
}

/// `hrns env-serve --root DIR [--timeout SECONDS]`: serve one client on stdio.
pub fn serve(args: impl Iterator<Item = String>) -> Result<()> {
    let mut args = args;
    let (mut root, mut timeout) = (None, 900u64);
    while let Some(flag) = args.next() {
        match flag.as_str() {
            "--root" => root = args.next(),
            "--timeout" => timeout = args.next().context("--timeout needs seconds")?.parse().context("bad --timeout")?,
            _ => bail!("usage: hrns env-serve --root DIR [--timeout SECONDS]"),
        }
    }
    let root = std::path::PathBuf::from(root.context("env-serve needs --root DIR")?).canonicalize()?;
    // The Linux task sandbox needs the environment's own private state directory.
    crate::confined::Confined::private_state(&root)?;
    static CANCEL: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
    let workspace = crate::workspace::Workspace { access: crate::config::Access::Hermetic, full_groups: Default::default(), max_commands: crate::task::MAX_EFFECTS,
        commands: std::cell::Cell::new(0), mutations: std::cell::Cell::new(0), executor_socket: None,
        executor_stdio: false, confined: crate::confined::Confined::open(&root)?, root: root.clone(),
        file_limit: 1024 * 1024, output_limit: 512 * 1024, timeout_secs: timeout.clamp(1, 3600),
        allow_exec: true, read_only: false, cancelled: &CANCEL, witness: None,
    };
    let host = std::process::Command::new("hostname").output().ok()
        .map(|out| String::from_utf8_lossy(&out.stdout).trim().to_owned()).unwrap_or_default();
    let mut out = std::io::stdout().lock();
    writeln!(out, "{}", json!({"type":"environment","version":1,"host":host,"root":root,
        "sandbox":if cfg!(target_os = "macos") {"macos-sandbox"} else if cfg!(target_os = "linux") {"linux-namespaces"} else {"none"},"os":std::env::consts::OS,"arch":std::env::consts::ARCH}))?;
    out.flush()?;
    let mut input = BufReader::new(std::io::stdin().lock());
    loop {
        let request = match read_line(&mut input) {
            Ok(request) => request,
            Err(error) if error.to_string().contains("closed") => return Ok(()),
            Err(error) => return Err(error),
        };
        let reply = match handle(&workspace, &request) {
            Ok(value) => json!({"ok":value}),
            Err(error) => json!({"error":error.to_string()}),
        };
        writeln!(out, "{reply}")?;
        out.flush()?;
    }
}

fn s<'a>(request: &'a Value, key: &str) -> Result<&'a str> {
    request[key].as_str().ok_or_else(|| crate::err!("{key} must be a string"))
}
fn n(request: &Value, key: &str) -> Result<u64> {
    request[key].as_u64().ok_or_else(|| crate::err!("{key} must be a number"))
}

fn handle(w: &crate::workspace::Workspace, r: &Value) -> Result<Value> {
    let c = &w.confined;
    let cancel = w.cancelled;
    Ok(match s(r, "op")? {
        "read" => json!(c.read(s(r, "path")?, n(r, "limit")? as usize)?),
        "read_bytes" => json!(hex(&c.read_bytes(s(r, "path")?, n(r, "limit")? as usize)?)),
        "files" => { let (paths, truncated) = c.files(s(r, "path")?, cancel)?; json!([paths, truncated]) }
        #[cfg(feature = "standard")]
        "sha256_receipt" => { let (bytes, sha) = c.sha256_receipt(s(r, "path")?, n(r, "limit")? as usize, cancel)?; json!([bytes, sha]) }
        "text_page" => {
            let p = c.text_page(s(r, "path")?, n(r, "offset")?, n(r, "page_bytes")? as usize, n(r, "file_limit")? as usize, cancel)?;
            json!([p.content, p.byte_offset, p.file_bytes, p.bytes_read])
        }
        "text_lines" => {
            let p = c.text_lines(s(r, "path")?, n(r, "first")?, n(r, "last")?, n(r, "output_bytes")? as usize, n(r, "file_limit")? as usize, cancel)?;
            json!([p.content, p.page_offset, p.next_line, p.bytes_read])
        }
        "search_text" => {
            let m = c.search_text(s(r, "path")?, s(r, "query")?, r["case_sensitive"].as_bool().unwrap_or(true),
                n(r, "result_bytes")? as usize, n(r, "file_limit")? as usize, cancel)?;
            json!([m.matches, m.truncated, m.bytes_read])
        }
        "write" => { c.write(s(r, "path")?, &unhex(s(r, "bytes")?)?)?; Value::Null }
        #[cfg(feature = "full")]
        "create_new" => { c.create_new(s(r, "path")?, &unhex(s(r, "bytes")?)?)?; Value::Null }
        #[cfg(feature = "full")]
        "create_workspace_dir" => { c.create_workspace_dir(s(r, "path")?, n(r, "mode")? as u32)?; Value::Null }
        #[cfg(feature = "full")]
        "remove_workspace_entry" => { c.remove_workspace_entry(s(r, "path")?, r["directory"].as_bool().unwrap_or(false))?; Value::Null }
        #[cfg(feature = "full")]
        "set_workspace_mode" => { c.set_workspace_mode(s(r, "path")?, n(r, "mode")? as u32, r["directory"].as_bool().unwrap_or(false))?; Value::Null }
        #[cfg(feature = "full")]
        "find_paths" => {
            let (paths, truncated, listing) = c.find_paths(s(r, "path")?, s(r, "query")?, n(r, "byte_limit")? as usize, cancel)?;
            json!([paths, truncated, listing])
        }
        "exec" => {
            let argv: Vec<String> = serde_json::from_value(r["argv"].clone()).context("argv must be strings")?;
            w.exec(argv, r["timeout"].as_u64())?
        }
        other => bail!("unsupported environment op {other}"),
    })
}
