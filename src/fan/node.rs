//! A worker node: every worker is one Lua coroutine on one poll loop.
//! A waiting worker holds a coroutine and at most one socket, never a thread.
use super::net::{self, Conn};
use crate::error::{Context, Result};
use mlua::thread::ThreadStatus;
use mlua::{HookTriggers, Lua, LuaSerdeExt, StdLib, Value as Lua_, VmState};
use serde_json::{Value, json};
use std::cell::Cell;
use std::collections::{BTreeMap, HashMap, VecDeque};
use std::io::{self, Read, Write};
use std::net::{SocketAddr, ToSocketAddrs};
use std::os::fd::{AsRawFd, FromRawFd, RawFd};
use std::rc::Rc;
use std::sync::{Arc, Mutex, mpsc};
use std::time::{Duration, Instant};

const FRAME_LIMIT: usize = 4 * 1024 * 1024;
const RESUME_INSTRUCTIONS: usize = 50_000_000;
const REDIRECTS: u8 = 5;
const RESOLVERS: usize = 4;

const PRELUDE: &str = r#"
local yield, native_text = coroutine.yield, html_text
http = { get = function(url, options)
  options = options or {}
  local reply, err = yield({ op = "http", url = url, max_bytes = options.max_bytes, timeout_ms = options.timeout_ms })
  if not reply then error(err, 0) end
  return reply
end }
model = { complete = function(request)
  local text, err = yield({ op = "model", system = request.system, prompt = request.prompt, max_tokens = request.max_tokens })
  if not text then error(err, 0) end
  return text
end }
function sleep(ms) yield({ op = "sleep", ms = ms }) end
local function parent(body)
  local reply, err = yield({ op = "parent", body = body })
  if err then error(err, 0) end
  return reply
end
model.complete = function(request)
  local text, err = yield({ op = "model", system = request.system, prompt = request.prompt, max_tokens = request.max_tokens, model = request.model })
  if not text then error(err, 0) end
  return text
end
model.json = function(request)
  local text = model.complete(request)
  local found = text:match("%b{}") or text:match("%b[]")
  if not found then error("model reply has no JSON", 0) end
  return json.decode(found)
end
fs = {
  read = function(path, options) return parent({ kind = "fs.read", path = path, max_bytes = options and options.max_bytes }) end,
  list = function(path, options)
    options = options or {}
    return parent({ kind = "fs.list", path = path or ".", recursive = options.recursive, max = options.max })
  end,
  write = function(path, text) return parent({ kind = "fs.write", path = path, text = text }) end,
}
proc = { run = function(argv, options)
  options = options or {}
  return parent({ kind = "proc.run", argv = argv, dir = options.dir, timeout_s = options.timeout_s })
end }
agent = { run = function(task)
  return parent({ kind = "agent.run", dir = task.dir, objective = task.objective, timeout_s = task.timeout_s })
end }
fan = {
  spawn = function(jobs) return parent({ kind = "spawn", jobs = jobs }) end,
  map = function(jobs) return parent({ kind = "map", jobs = jobs }) end,
}
"#;

/// The restricted VM workers and fan-in run in: no files, processes or environment.
pub fn vm(memory: usize) -> Result<Lua> {
    let lua = Lua::new_with(StdLib::TABLE | StdLib::STRING | StdLib::MATH | StdLib::UTF8 | StdLib::COROUTINE, mlua::LuaOptions::default())?;
    // Stdout belongs to the Rust protocol, including the parent fan-in receipt.
    lua.globals().set("print", mlua::Value::Nil)?;
    lua.set_memory_limit(memory)?;
    lua.globals().set("html_text", lua.create_function(|_, (html, limit): (mlua::LuaString, Option<usize>)| {
        Ok(net::html_text(&html.as_bytes(), limit.unwrap_or(32 * 1024)))
    })?)?;
    let json_table = lua.create_table()?;
    json_table.set("decode", lua.create_function(|lua, text: String| {
        let value: Value = serde_json::from_str(&text).map_err(mlua::Error::external)?;
        lua.to_value(&value)
    })?)?;
    json_table.set("encode", lua.create_function(|lua, value: Lua_| {
        let value: Value = lua.from_value(value)?;
        Ok(value.to_string())
    })?)?;
    lua.globals().set("json", json_table)?;
    lua.load(PRELUDE).set_name("fan").exec()?;
    Ok(lua)
}

/// The worker's own message, without Lua's traceback.
fn reason(error: &mlua::Error) -> String {
    let text = error.to_string();
    let line = text.lines().next().unwrap_or("worker failed");
    line.strip_prefix("runtime error: ").unwrap_or(line).to_string()
}

/// Where a worker's `http.get` may connect: set by the parent, checked on every resolved address.
#[derive(Clone, Copy, PartialEq)]
enum HttpScope { Any, Loopback, None }

struct Fiber { thread: mlua::Thread, id: u64, attempt: u64, started: Instant }

enum Wake { Http(Result<net::Response>), Model(Option<String>, Option<String>), Parent(std::result::Result<Value, String>), Timer }

struct HttpStarts {
    batch: usize,
    next: Instant,
    queued: VecDeque<(Conn, Vec<SocketAddr>)>,
}

struct Node {
    lua: Lua,
    run: mlua::Function,
    /// `roles[name]` handles a job whose input has `role = name`; any other job goes to `run`.
    roles: Option<mlua::Table>,
    http: HttpScope,
    http_starts: Option<HttpStarts>,
    budget: Rc<Cell<usize>>,
    fibers: HashMap<usize, Fiber>,
    next_fiber: usize,
    conns: Vec<Conn>,
    waiting_dns: HashMap<String, Vec<Conn>>,
    dns_cache: HashMap<String, Vec<SocketAddr>>,
    dns_tx: mpsc::Sender<String>,
    timers: BTreeMap<(Instant, usize), ()>,
    out: Vec<u8>,
    sent: usize,
    epoch: Instant,
    peak_fibers: usize,
    peak_conns: usize,
    default_limit: usize,
}

pub(super) fn nonblocking(fd: RawFd) -> Result<()> {
    unsafe {
        let flags = libc::fcntl(fd, libc::F_GETFL);
        if flags < 0 || libc::fcntl(fd, libc::F_SETFL, flags | libc::O_NONBLOCK) < 0 {
            return Err(io::Error::last_os_error().into());
        }
    }
    Ok(())
}

/// Status-file value in KiB on Linux; absent elsewhere rather than guessed.
fn proc_kib(key: &str) -> Option<u64> {
    let status = std::fs::read_to_string("/proc/self/status").ok()?;
    status.lines().find(|line| line.starts_with(key))?.split_whitespace().nth(1)?.parse().ok()
}

fn cpu_ms() -> u64 {
    unsafe {
        let mut usage: libc::rusage = std::mem::zeroed();
        libc::getrusage(libc::RUSAGE_SELF, &mut usage);
        let ms = |time: libc::timeval| time.tv_sec as u64 * 1000 + time.tv_usec as u64 / 1000;
        ms(usage.ru_utime) + ms(usage.ru_stime)
    }
}

impl Node {
    fn send(&mut self, frame: Value) {
        self.out.extend_from_slice(frame.to_string().as_bytes());
        self.out.push(b'\n');
    }

    fn start_job(&mut self, id: u64, attempt: u64, input: &Value) {
        let started = Instant::now();
        let fiber = self.next_fiber;
        self.next_fiber += 1;
        let budget = self.budget.clone();
        let begin = || -> Result<mlua::Thread> {
            let handler = match (input["role"].as_str(), &self.roles) {
                (Some(role), Some(roles)) => roles.get::<Option<mlua::Function>>(role)?.unwrap_or_else(|| self.run.clone()),
                _ => self.run.clone(),
            };
            let thread = self.lua.create_thread(handler)?;
            thread.set_hook(HookTriggers::new().every_nth_instruction(10_000), move |_, _| {
                budget.set(budget.get() + 10_000);
                if budget.get() > RESUME_INSTRUCTIONS { return Err(mlua::Error::RuntimeError("worker instruction limit".into())); }
                Ok(VmState::Continue)
            })?;
            Ok(thread)
        };
        match begin() {
            Ok(thread) => {
                self.fibers.insert(fiber, Fiber { thread, id, attempt, started });
                self.peak_fibers = self.peak_fibers.max(self.fibers.len());
                match self.lua.to_value(input) {
                    Ok(value) => self.resume(fiber, mlua::MultiValue::from_iter([value])),
                    Err(error) => self.settle(fiber, Err(error.to_string())),
                }
            }
            Err(error) => {
                let at = self.epoch.elapsed().as_millis() as u64;
                self.send(json!({"t":"fail","id":id,"attempt":attempt,"error":error.to_string(),"at_ms":at}));
            }
        }
    }

    fn wake(&mut self, fiber: usize, wake: Wake) {
        let values = (|| -> mlua::Result<mlua::MultiValue> {
            Ok(match wake {
                Wake::Timer => mlua::MultiValue::new(),
                Wake::Model(Some(text), _) => mlua::MultiValue::from_iter([Lua_::String(self.lua.create_string(&text)?)]),
                Wake::Model(None, error) => mlua::MultiValue::from_iter([Lua_::Nil,
                    Lua_::String(self.lua.create_string(error.as_deref().unwrap_or("model failed"))?)]),
                Wake::Http(Ok(response)) => {
                    let table = self.lua.create_table()?;
                    table.set("status", response.status)?;
                    table.set("truncated", response.truncated)?;
                    table.set("bytes", response.body.len())?;
                    table.set("body", self.lua.create_string(&response.body)?)?;
                    mlua::MultiValue::from_iter([Lua_::Table(table)])
                }
                Wake::Http(Err(error)) => mlua::MultiValue::from_iter([Lua_::Nil,
                    Lua_::String(self.lua.create_string(error.to_string())?)]),
                Wake::Parent(Ok(value)) => mlua::MultiValue::from_iter([self.lua.to_value(&value)?]),
                Wake::Parent(Err(error)) => mlua::MultiValue::from_iter([Lua_::Nil, Lua_::String(self.lua.create_string(&error)?)]),
            })
        })();
        match values {
            Ok(values) => self.resume(fiber, values),
            Err(error) => self.settle(fiber, Err(error.to_string())),
        }
    }

    fn resume(&mut self, fiber: usize, values: mlua::MultiValue) {
        let Some(thread) = self.fibers.get(&fiber).map(|state| state.thread.clone()) else { return };
        self.budget.set(0);
        match thread.resume::<mlua::MultiValue>(values) {
            Err(error) => self.settle(fiber, Err(reason(&error))),
            Ok(result) if thread.status() == ThreadStatus::Resumable => {
                match result.into_iter().next() {
                    Some(Lua_::Table(op)) => if let Err(error) = self.begin_op(fiber, &op) {
                        self.wake(fiber, Wake::Http(Err(error)));
                    },
                    _ => self.settle(fiber, Err("worker yielded an unknown operation".into())),
                }
            }
            Ok(result) => {
                let first = result.into_iter().next().unwrap_or(Lua_::Nil);
                let output = self.lua.from_value::<Value>(first).map_err(|error| error.to_string());
                self.settle(fiber, output);
            }
        }
    }

    fn begin_op(&mut self, fiber: usize, op: &mlua::Table) -> Result<()> {
        match op.get::<String>("op")?.as_str() {
            "http" => {
                let url = net::parse_url(&op.get::<String>("url").context("http.get needs a URL")?)?;
                let limit = op.get::<Option<usize>>("max_bytes")?.unwrap_or(self.default_limit);
                let timeout = op.get::<Option<u64>>("timeout_ms")?.unwrap_or(30_000);
                self.open(Conn::new(url, fiber, 0, limit, Instant::now() + Duration::from_millis(timeout)));
            }
            "model" => {
                let (id, attempt) = self.fibers.get(&fiber).map(|state| (state.id, state.attempt)).context("gone")?;
                let request = json!({"t":"model","call":fiber,"id":id,"attempt":attempt,
                    "system":op.get::<Option<String>>("system")?,"prompt":op.get::<String>("prompt").context("model needs a prompt")?,
                    "max_tokens":op.get::<Option<u64>>("max_tokens")?,"model":op.get::<Option<String>>("model")?});
                self.send(request);
            }
            "parent" => {
                let (id, attempt) = self.fibers.get(&fiber).map(|state| (state.id, state.attempt)).context("gone")?;
                let body: Value = self.lua.from_value(op.get::<Lua_>("body")?)?;
                self.send(json!({"t":"op","call":fiber,"id":id,"attempt":attempt,"body":body}));
            }
            "sleep" => {
                let ms = op.get::<u64>("ms")?;
                self.timers.insert((Instant::now() + Duration::from_millis(ms), fiber), ());
            }
            other => bail!("unknown worker operation {other}"),
        }
        Ok(())
    }

    fn open(&mut self, conn: Conn) {
        if self.http == HttpScope::None { return self.wake(conn.fiber, Wake::Http(Err(crate::err!("http is not allowed in this fan")))); }
        let host = conn.url.host.clone();
        if let Some(addrs) = self.dns_cache.get(&host) {
            let port = conn.url.port;
            let addrs: Vec<SocketAddr> = addrs.iter().map(|addr| SocketAddr::new(addr.ip(), port)).collect();
            if self.http == HttpScope::Loopback && !addrs.iter().all(|addr| addr.ip().is_loopback()) {
                return self.wake(conn.fiber, Wake::Http(Err(crate::err!("http is limited to loopback in this fan"))));
            }
            if let Some(starts) = &mut self.http_starts {
                starts.queued.push_back((conn, addrs));
            } else {
                self.connect(conn, addrs);
            }
            return;
        }
        let waiters = self.waiting_dns.entry(host.clone()).or_default();
        waiters.push(conn);
        if waiters.len() == 1 { let _ = self.dns_tx.send(host); }
    }

    fn connect(&mut self, mut conn: Conn, addrs: Vec<SocketAddr>) {
        if Instant::now() >= conn.deadline {
            return self.wake(conn.fiber, Wake::Http(Err(crate::err!("request timed out"))));
        }
        match conn.resolved(addrs) {
            Ok(()) => {
                self.conns.push(conn);
                self.peak_conns = self.peak_conns.max(self.conns.len());
            }
            Err(error) => self.wake(conn.fiber, Wake::Http(Err(error))),
        }
    }

    fn start_queued_http(&mut self, now: Instant) {
        let Some(starts) = &mut self.http_starts else { return };
        let mut expired = Vec::new();
        starts.queued.retain(|(conn, _)| {
            if conn.deadline > now { return true; }
            expired.push(conn.fiber);
            false
        });
        let batch = if now >= starts.next && !starts.queued.is_empty() {
            starts.next = now + Duration::from_millis(10);
            starts.queued.len().min(starts.batch)
        } else {
            0
        };
        let ready: Vec<_> = starts.queued.drain(..batch).collect();
        for fiber in expired {
            self.wake(fiber, Wake::Http(Err(crate::err!("request timed out"))));
        }
        for (conn, addrs) in ready {
            self.connect(conn, addrs);
        }
    }

    fn settle(&mut self, fiber: usize, output: std::result::Result<Value, String>) {
        let Some(state) = self.fibers.remove(&fiber) else { return };
        let (at, took) = (self.epoch.elapsed().as_millis() as u64, state.started.elapsed().as_millis() as u64);
        self.send(match output {
            Ok(output) => json!({"t":"done","id":state.id,"attempt":state.attempt,"output":output,"at_ms":at,"took_ms":took}),
            Err(error) => json!({"t":"fail","id":state.id,"attempt":state.attempt,"error":error,"at_ms":at,"took_ms":took}),
        });
    }

    fn finish_conn(&mut self, conn: Conn, result: Result<net::Response>) {
        match result {
            Ok(response) if (300..400).contains(&response.status) && response.location.is_some() => {
                let target = net::join(&conn.url, response.location.as_deref().unwrap_or(""));
                if conn.redirects >= REDIRECTS {
                    return self.wake(conn.fiber, Wake::Http(Err(crate::err!("too many redirects"))));
                }
                match net::parse_url(&target) {
                    Ok(url) => self.open(Conn::new(url, conn.fiber, conn.redirects + 1, conn.limit, conn.deadline)),
                    Err(error) => self.wake(conn.fiber, Wake::Http(Err(error))),
                }
            }
            result => self.wake(conn.fiber, Wake::Http(result)),
        }
    }

    fn frame(&mut self, line: &[u8], stopping: &mut bool) -> Result<()> {
        let frame: Value = serde_json::from_slice(line).context("bad frame")?;
        match frame["t"].as_str().unwrap_or("") {
            "job" => self.start_job(frame["id"].as_u64().context("job id")?, frame["attempt"].as_u64().unwrap_or(1), &frame["input"]),
            "model" => {
                let fiber = frame["call"].as_u64().context("call")? as usize;
                let (text, error) = (frame["text"].as_str().map(str::to_string), frame["error"].as_str().map(str::to_string));
                self.wake(fiber, Wake::Model(text, error));
            }
            "op" => {
                let fiber = frame["call"].as_u64().context("call")? as usize;
                let reply = match frame["error"].as_str() { Some(error) => Err(error.to_string()), None => Ok(frame["result"].clone()) };
                self.wake(fiber, Wake::Parent(reply));
            }
            "shutdown" => *stopping = true,
            other => bail!("unknown frame {other}"),
        }
        Ok(())
    }
}

/// `hrns fan-node`: serves the parent over stdin and stdout until told to stop or the parent goes away.
pub fn serve() -> Result<()> {
    unsafe {
        // Sockets, not threads, bound a node: take every descriptor the system allows this user.
        let mut limit: libc::rlimit = std::mem::zeroed();
        if libc::getrlimit(libc::RLIMIT_NOFILE, &mut limit) == 0 {
            limit.rlim_cur = limit.rlim_max.min(65536);
            libc::setrlimit(libc::RLIMIT_NOFILE, &limit);
        }
    }
    let mut stdin = unsafe { std::fs::File::from_raw_fd(0) };
    let mut stdout = unsafe { std::fs::File::from_raw_fd(1) };
    let mut hello = Vec::new();
    let mut byte = [0u8; 1];
    while stdin.read(&mut byte)? == 1 && byte[0] != b'\n' {
        hello.push(byte[0]);
        if hello.len() > FRAME_LIMIT { bail!("hello frame too large"); }
    }
    let hello: Value = serde_json::from_slice(&hello).context("bad hello frame")?;
    let lua = vm(hello["memory_bytes"].as_u64().unwrap_or(256 * 1024 * 1024) as usize)?;
    let budget = Rc::new(Cell::new(0usize));
    let script: mlua::Table = lua.load(hello["worker"].as_str().context("worker source")?).set_name("worker").eval()?;
    let run: mlua::Function = script.get("run").context("worker must return a table with run")?;
    let roles: Option<mlua::Table> = script.get("roles")?;
    let http = match hello["http"].as_str().unwrap_or("any") { "none" => HttpScope::None, "loopback" => HttpScope::Loopback, _ => HttpScope::Any };

    let http_start_batch = hello["http_start_batch"].as_u64();
    let http_starts = match http_start_batch {
        Some(batch @ 1..=1000) => Some(HttpStarts { batch: batch as usize, next: Instant::now(), queued: VecDeque::new() }),
        None if hello["http_start_batch"].is_null() => None,
        _ => bail!("http_start_batch must be between 1 and 1000"),
    };

    // Name resolution is the one call with no nonblocking form, so a few small threads do it.
    let mut pipe = [0i32; 2];
    if unsafe { libc::pipe(pipe.as_mut_ptr()) } != 0 { return Err(io::Error::last_os_error().into()); }
    let (mut wake_read, wake_write) = unsafe { (std::fs::File::from_raw_fd(pipe[0]), std::fs::File::from_raw_fd(pipe[1])) };
    nonblocking(wake_read.as_raw_fd())?;
    let (dns_tx, dns_rx) = mpsc::channel::<String>();
    let dns_rx = Arc::new(Mutex::new(dns_rx));
    let answers = Arc::new(Mutex::new(Vec::<(String, io::Result<Vec<SocketAddr>>)>::new()));
    let wake_write = Arc::new(wake_write);
    for _ in 0..RESOLVERS {
        let (rx, answers, wake) = (dns_rx.clone(), answers.clone(), wake_write.clone());
        std::thread::Builder::new().stack_size(128 * 1024).spawn(move || loop {
            let host = { let Ok(host) = rx.lock().map(|rx| rx.recv()) else { return }; let Ok(host) = host else { return }; host };
            let found = (host.as_str(), 0u16).to_socket_addrs().map(|addrs| addrs.collect::<Vec<_>>());
            if let Ok(mut answers) = answers.lock() { answers.push((host, found)); }
            let _ = (&*wake).write(&[1]);
        })?;
    }

    nonblocking(0)?;
    nonblocking(1)?;
    let mut node = Node { lua, run, roles, http, http_starts, budget, fibers: HashMap::new(), next_fiber: 0, conns: Vec::new(), waiting_dns: HashMap::new(),
        dns_cache: HashMap::new(), dns_tx, timers: BTreeMap::new(), out: Vec::new(), sent: 0, epoch: Instant::now(),
        peak_fibers: 0, peak_conns: 0, default_limit: 256 * 1024 };
    node.send(json!({"t":"ready","http_start_batch":http_start_batch}));
    let (mut input, mut stopping, mut scratch) = (Vec::<u8>::new(), false, vec![0u8; 16 * 1024]);
    let mut polls: Vec<libc::pollfd> = Vec::new();
    loop {
        polls.clear();
        polls.push(libc::pollfd { fd: 0, events: libc::POLLIN, revents: 0 });
        polls.push(libc::pollfd { fd: 1, events: if node.sent < node.out.len() { libc::POLLOUT } else { 0 }, revents: 0 });
        polls.push(libc::pollfd { fd: wake_read.as_raw_fd(), events: libc::POLLIN, revents: 0 });
        for conn in &node.conns {
            let (fd, events) = conn.poll_interest().unwrap_or((-1, 0));
            polls.push(libc::pollfd { fd, events, revents: 0 });
        }
        let now = Instant::now();
        let http_next = node.http_starts.as_ref().filter(|starts| !starts.queued.is_empty())
            .map(|starts| starts.queued.iter().fold(starts.next, |next, (conn, _)| next.min(conn.deadline)));
        let next = node.timers.keys().next().map(|(at, _)| *at).into_iter()
            .chain(node.conns.iter().map(|conn| conn.deadline)).chain(http_next).min();
        let timeout = next.map_or(1000, |at| at.saturating_duration_since(now).as_millis().min(1000) as i32 + 1);
        if unsafe { libc::poll(polls.as_mut_ptr(), polls.len() as _, timeout) } < 0 {
            let error = io::Error::last_os_error();
            if error.kind() != io::ErrorKind::Interrupted { return Err(error.into()); }
            continue;
        }
        // Sockets first: `conns` still lines up with `polls` here.
        let now = Instant::now();
        let mut index = node.conns.len();
        while index > 0 {
            index -= 1;
            let ready = polls[index + 3].revents != 0;
            let expired = now >= node.conns[index].deadline;
            if !ready && !expired { continue; }
            let outcome = if expired { Some(Err(crate::err!("request timed out"))) } else { node.conns[index].drive(&mut scratch) };
            if let Some(result) = outcome {
                let conn = node.conns.swap_remove(index);
                node.finish_conn(conn, result);
            }
        }
        if polls[2].revents != 0 {
            let _ = wake_read.read(&mut scratch);
            let done: Vec<_> = answers.lock().map(|mut answers| std::mem::take(&mut *answers)).unwrap_or_default();
            for (host, found) in done {
                let waiters = node.waiting_dns.remove(&host).unwrap_or_default();
                match found {
                    Ok(addrs) if !addrs.is_empty() => {
                        node.dns_cache.insert(host, addrs);
                        for conn in waiters { node.open(conn); }
                    }
                    _ => for conn in waiters { node.wake(conn.fiber, Wake::Http(Err(crate::err!("cannot resolve {}", conn.url.host)))); },
                }
            }
        }
        while let Some(&(at, fiber)) = node.timers.keys().next() {
            if at > now { break; }
            node.timers.remove(&(at, fiber));
            node.wake(fiber, Wake::Timer);
        }
        if polls[0].revents != 0 {
            loop {
                match stdin.read(&mut scratch) {
                    Ok(0) => return Ok(()), // The parent is gone: nothing here may outlive it.
                    Ok(size) => input.extend_from_slice(&scratch[..size]),
                    Err(error) if error.kind() == io::ErrorKind::WouldBlock => break,
                    Err(error) => return Err(error.into()),
                }
                if input.len() > FRAME_LIMIT * 4 { bail!("input frames too large"); }
            }
            let mut start = 0;
            while let Some(end) = input[start..].iter().position(|byte| *byte == b'\n') {
                let line = input[start..start + end].to_vec();
                start += end + 1;
                node.frame(&line, &mut stopping)?;
            }
            input.drain(..start);
        }
        node.start_queued_http(Instant::now());
        if stopping && node.fibers.is_empty() && !node.out.ends_with(b"\"t\":\"stats\"}\n") {
            let stats = json!({"hwm_kib":proc_kib("VmHWM:"),"rss_kib":proc_kib("VmRSS:"),"swap_kib":proc_kib("VmSwap:"),"threads":proc_kib("Threads:"),
                "cpu_ms":cpu_ms(),"peak_workers":node.peak_fibers,"peak_sockets":node.peak_conns,"lua_bytes":node.lua.used_memory()});
            let line = format!("{{\"stats\":{stats},\"t\":\"stats\"}}\n");
            node.out.extend_from_slice(line.as_bytes());
        }
        while node.sent < node.out.len() {
            match stdout.write(&node.out[node.sent..]) {
                Ok(size) => node.sent += size,
                Err(error) if error.kind() == io::ErrorKind::WouldBlock => break,
                Err(error) => return Err(error.into()),
            }
        }
        if node.sent == node.out.len() {
            if stopping && node.fibers.is_empty() { return Ok(()); }
            node.out.clear();
            node.out.shrink_to(64 * 1024);
            node.sent = 0;
        }
    }
}
