//! `hrns fan`: sends every job to a node, keeps credentials and model calls here, and
//! gathers exactly one settled record per job.
use super::node::vm;
use crate::error::{Context, Result};
use mlua::LuaSerdeExt;
use serde_json::{Value, json};
use sha2::Digest;
use std::collections::VecDeque;
use std::io::{BufRead, BufReader, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::{Arc, Condvar, Mutex, mpsc,atomic::{AtomicBool,Ordering}};
use std::time::{Duration, Instant};

const USAGE: &str = "hrns fan --worker FILE.lua [--jobs FILE.jsonl | --args JSON] --nodes NODE:WORKERS[,NODE:WORKERS] --out NEW_DIR --model MODEL\n\
  [--resume] [--node-binary FILE] [--deadline SECONDS] [--retries N] [--model-parallel N] [--model-timeout SECONDS] [--memory-mib N]\n\
  [--root DIR] [--access hermetic] [--allow-write] [--allow-exec] [--allow-agents] [--agent-parallel N] [--agent-start-interval-ms N] [--agent-config FILE] [--agent-checkpoint-slots] [--exec-timeout SECONDS]\n\
  [--broker-socket ABSOLUTE_PATH] [--broker-options JSON] [--max-jobs N] [--max-tokens N] [--max-model-calls N] [--http any|loopback|none] [--http-start-batch N]\n\
Without --jobs, one root job gets --args (default {}) and may add jobs itself with fan.spawn and fan.map.\n\
--resume continues an interrupted run in an existing --out, skipping jobs already settled there (static job lists only).\n\
NODE is `local` or an SSH host. MODEL is claude-*, gpt-* (ChatGPT plan sign-in), fixture:MILLISECONDS, or a Chat Completions model named with HRNS_BASE_URL and HRNS_API_KEY[_FILE].";

struct Options {
    broker_socket: Option<PathBuf>,
    broker_options: Option<Value>, worker: PathBuf, jobs: Option<PathBuf>, args: Value, nodes: Vec<(String, usize)>, out: PathBuf, model: String,
    node_binary: Option<PathBuf>, resume: bool, deadline: u64, retries: u64, model_parallel: usize, model_timeout: u64, memory_mib: u64,
    root: PathBuf, allow_write: bool, allow_exec: bool, allow_agents: bool, agent_parallel: usize, agent_start_interval: Duration, agent_config: Option<PathBuf>, agent_checkpoint_slots: bool,
    access: crate::config::Access,
    exec_timeout: u64, max_jobs: usize, max_tokens: Option<u64>, max_model_calls: Option<u64>, http: String, http_start_batch: Option<u64>,
}

fn options(args: impl Iterator<Item = String>) -> Result<Options> {
    let mut map = std::collections::HashMap::new();
    let mut args = args;
    let mut switches = std::collections::HashSet::new();
    while let Some(flag) = args.next() {
        if !flag.starts_with("--") { bail!("unexpected {flag}\n{USAGE}"); }
        if ["--resume", "--allow-write", "--allow-exec", "--allow-agents", "--agent-checkpoint-slots"].contains(&flag.as_str()) { switches.insert(flag); continue; }
        map.insert(flag, args.next().with_context_usage()?);
    }
    let mut take = |name: &str| map.remove(name);
    let need = |value: Option<String>, name: &str| value.ok_or_else(|| crate::err!("{name} is required\n{USAGE}"));
    let nodes = need(take("--nodes"), "--nodes")?.split(',').map(|part| {
        let (host, count) = part.rsplit_once(':').context("--nodes entries are NODE:WORKERS")?;
        let count: usize = count.parse().context("bad worker count")?;
        if host.is_empty() || host.starts_with('-') || count == 0 { bail!("bad node {part}"); }
        Ok((host.to_string(), count))
    }).collect::<Result<Vec<_>>>()?;
    let number = |value: Option<String>, default: u64| value.map_or(Ok(default), |v| v.parse::<u64>().context("bad number"));
    let total: usize = nodes.iter().map(|node| node.1).sum();
    let root = PathBuf::from(take("--root").unwrap_or_else(|| ".".into())).canonicalize().context("--root must exist")?;
    let access=crate::config::Access::parse(&take("--access").unwrap_or_else(|| "hermetic".into()))?;
    if access!=crate::config::Access::Hermetic {bail!("fan requires --access hermetic");}
    let http = take("--http").unwrap_or_else(|| "any".into());
    if !["any", "loopback", "none"].contains(&http.as_str()) { bail!("--http is any, loopback or none"); }
    let http_start_batch = take("--http-start-batch").map(|v| v.parse().context("bad number")).transpose()?;
    if http_start_batch.is_some_and(|batch| !(1..=1000).contains(&batch)) {
        bail!("--http-start-batch must be between 1 and 1000");
    }
    let agent_start_interval = number(take("--agent-start-interval-ms"), 0)?;
    if agent_start_interval > 60_000 { bail!("--agent-start-interval-ms must be between 0 and 60000"); }
    let broker_socket = take("--broker-socket").map(PathBuf::from);
    if broker_socket.as_ref().is_some_and(|path| !path.is_absolute()) {
        bail!("--broker-socket must be absolute");
    }
    let broker_options=take("--broker-options").map(|s|crate::json_bounds::parse(s.as_bytes())).transpose()?;
    if broker_options.is_some() && broker_socket.is_none() {bail!("--broker-options requires --broker-socket");}
    let parsed = Options {
        broker_socket, broker_options,
        worker: need(take("--worker"), "--worker")?.into(), jobs: take("--jobs").map(PathBuf::from),
        args: serde_json::from_str(&take("--args").unwrap_or_else(|| "{}".into())).context("--args must be JSON")?, nodes,
        out: need(take("--out"), "--out")?.into(), model: need(take("--model"), "--model")?,
        node_binary: take("--node-binary").map(PathBuf::from), resume: switches.contains("--resume"),
        root, access, allow_write: switches.contains("--allow-write"), allow_exec: switches.contains("--allow-exec"),
        allow_agents: switches.contains("--allow-agents"), agent_parallel: number(take("--agent-parallel"), 8)?.max(1) as usize,
        agent_start_interval: Duration::from_millis(agent_start_interval),
        agent_checkpoint_slots: switches.contains("--agent-checkpoint-slots"),
        agent_config: take("--agent-config").map(PathBuf::from), exec_timeout: number(take("--exec-timeout"), 300)?,
        max_jobs: number(take("--max-jobs"), 10_000)? as usize,
        max_tokens: take("--max-tokens").map(|v| v.parse().context("bad number")).transpose()?,
        max_model_calls: take("--max-model-calls").map(|v| v.parse().context("bad number")).transpose()?, http, http_start_batch,
        deadline: number(take("--deadline"), 600)?, retries: number(take("--retries"), 1)?,
        model_parallel: number(take("--model-parallel"), total as u64)? as usize,
        model_timeout: number(take("--model-timeout"), 110)?,
        memory_mib: number(take("--memory-mib"), 256)?,
    };
    if let Some(flag) = map.keys().next() { bail!("unknown option {flag}\n{USAGE}"); }
    if let Some(value)=&parsed.broker_options {super::broker_options::parse(value,&parsed.model)?;}
    Ok(parsed)
}

trait UsageValue { fn with_context_usage(self) -> Result<String>; }
impl UsageValue for Option<String> {
    fn with_context_usage(self) -> Result<String> { self.ok_or_else(|| crate::err!("a flag is missing its value\n{USAGE}")) }
}

/// The subset of JSON Schema a fan-in needs. Returns the first mismatch.
pub fn check(schema: &Value, value: &Value, path: &str) -> std::result::Result<(), String> {
    if let Some(kind) = schema["type"].as_str() {
        let fits = match kind {
            "object" => value.is_object(), "array" => value.is_array(), "string" => value.is_string(),
            "number" => value.is_number(), "integer" => value.is_i64() || value.is_u64() || value.as_f64().is_some_and(|n| n.fract() == 0.0),
            "boolean" => value.is_boolean(), _ => false,
        };
        if !fits { return Err(format!("{path} is not {kind}")); }
    }
    if let Some(allowed) = schema["enum"].as_array() && !allowed.contains(value) { return Err(format!("{path} is outside its enum")); }
    if let Some(text) = value.as_str() {
        let length = text.chars().count() as u64;
        if schema["minLength"].as_u64().is_some_and(|min| length < min) { return Err(format!("{path} is too short")); }
        if schema["maxLength"].as_u64().is_some_and(|max| length > max) { return Err(format!("{path} is too long")); }
    }
    for name in schema["required"].as_array().into_iter().flatten().filter_map(Value::as_str) {
        if value.get(name).is_none_or(Value::is_null) { return Err(format!("{path}.{name} is missing")); }
    }
    if let Some(properties) = schema["properties"].as_object() {
        for (name, inner) in properties {
            if let Some(found) = value.get(name) { check(inner, found, &format!("{path}.{name}"))?; }
        }
    }
    if let (Some(items), Some(list)) = (schema.get("items"), value.as_array()) {
        for (index, found) in list.iter().enumerate() { check(items, found, &format!("{path}[{index}]"))?; }
    }
    Ok(())
}

#[derive(Clone, PartialEq)]
enum Phase { Queued, Running(usize), Settled }

struct Job {
    input: Value, phase: Phase, attempt: u64, record: Option<Value>, errors: Vec<String>,
    /// The job whose worker added this one, and the group it belongs to.
    parent: Option<usize>, group: Option<usize>,
    /// Waiting in `fan.map`: its worker slot is lent to the jobs it waits for.
    suspended: bool,
    /// Calls to `fan.spawn`/`fan.map` in the current attempt; with the job, the key that makes a retry reuse its children.
    seq: u64,
    effects_may_have_occurred: bool,
}

impl Job {
    fn new(input: Value, parent: Option<usize>, group: Option<usize>) -> Self {
        Job { input, phase: Phase::Queued, attempt: 0, record: None, errors: Vec::new(), parent, group, suspended: false, seq: 0, effects_may_have_occurred: false }
    }
}

/// Jobs added by one `fan.spawn` or `fan.map` call. A `map` caller waits until all of them settle.
struct Group { members: Vec<usize>, remaining: usize, waiter: Option<(usize, u64, usize, Value)> }

struct NodeState { http_start_batch: Option<u64>, name: String, capacity: usize, inflight: usize, ready: bool, alive: bool, tx: mpsc::Sender<String>, stats: Value }

struct AgentCall {
    node: usize,
    job: usize,
    attempt: u64,
    call: Value,
    body: Value,
}

fn op_reply(call: Value, result: std::result::Result<Value, String>) -> String {
    match result {
        Ok(value) => json!({"t":"op","call":call,"result":value}),
        Err(error) => json!({"t":"op","call":call,"error":error}),
    }.to_string()
}

struct Shared {
    jobs: Vec<Job>, queue: VecDeque<usize>, nodes: Vec<NodeState>, settled: usize,
    model_log: Vec<Value>, stopping: bool, agent_effect_intended: bool,
    agent_calls: VecDeque<AgentCall>, agent_workers: usize, next_agent_start: Instant,
    groups: Vec<Group>, group_keys: std::collections::HashMap<(usize, u64), usize>, tokens: u64, model_calls: u64,
    /// Records settled but not yet on disk. The journal thread appends and syncs them in one batch
    /// outside this lock, and only then counts them in `settled`, so a parent crash loses at most
    /// the jobs not yet counted.
    pending: Vec<JournalEntry>,
}

enum JournalEntry {
    Settled(Value),
    Effect { record: Value, committed: mpsc::Sender<bool> },
}

struct Fan {
    state: Mutex<Shared>, changed: Condvar, journal_wake: Condvar, epoch: Instant, schema: Value, retries: u64,
    /// `schemas[role]` checks the output of a job with that role; `schema` checks the rest.
    schemas: Value, max_jobs: usize, agent_parallel: usize, agent_start_interval: Duration, host: Arc<HostOps>,
}

/// Snapshot operator-selected child authority before untrusted jobs can edit files.
fn load_agent_config(path:Option<&Path>)->Result<Value> {
    let mut value=match path {
        Some(path)=>crate::json_bounds::parse(crate::storage::read_bounded(path,16*1024)?.as_bytes())?,
        None=>json!({}),
    };
    let object=value.as_object_mut().context("agent config must be an object")?;
    let children=object.entry("max_subagents").or_insert(json!(0));
    if children.as_u64().is_none_or(|n|n>128) {bail!("agent max_subagents must be 0..128");}
    Ok(value)
}

/// What the parent does for workers beyond model calls: all of it is confined to `root` and off unless allowed.
struct HostOps {
    cancelled:AtomicBool,
    access: crate::config::Access,
    root: PathBuf, out: PathBuf, allow_write: bool, allow_exec: bool, allow_agents: bool, exec_timeout: u64,
    broker_socket: Option<PathBuf>, broker_model: String, broker_options: Option<Value>,
    agent_config: std::result::Result<Value,String>, agent_input:Mutex<Option<Arc<std::fs::File>>>, agent_checkpoint_slots: bool, agent_usage: Mutex<AgentUsage>,
    max_tokens: Option<u64>, max_model_calls: Option<u64>,
}

#[derive(Default)]
struct AgentUsage {
    attempts: u64,
    exits_observed: u64,
    successful_exits: u64,
    request_reports: u64,
    token_reports: u64,
    requests: u64,
    tokens: u64,
}

impl AgentUsage {
    fn observe_exit(&mut self, requests: Option<u64>, tokens: Option<u64>, clean: bool) {
        self.exits_observed += 1;
        if clean {self.successful_exits+=1;}
        if let Some(requests) = requests {
            self.request_reports += 1;
            self.requests = self.requests.saturating_add(requests);
        }
        if let Some(tokens) = tokens {
            self.token_reports += 1;
            self.tokens = self.tokens.saturating_add(tokens);
        }
    }

    fn report(&self) -> Value {
        json!({"attempts":self.attempts,"exits_observed":self.exits_observed,
            "request_reports":self.request_reports,"token_reports":self.token_reports,
            "requests":(self.request_reports > 0).then_some(self.requests),
            "tokens":(self.token_reports > 0).then_some(self.tokens)})
    }
}

impl Fan {
    fn ms(&self) -> u64 { self.epoch.elapsed().as_millis() as u64 }

    /// Hands queued jobs to every node with a free worker.
    fn dispatch(&self, shared: &mut Shared) {
        if shared.stopping { return; }
        for index in 0..shared.nodes.len() {
            while shared.nodes[index].alive && shared.nodes[index].ready && shared.nodes[index].inflight < shared.nodes[index].capacity {
                let Some(job) = shared.queue.pop_front() else { return };
                let entry = &mut shared.jobs[job];
                entry.phase = Phase::Running(index);
                entry.attempt += 1;
                entry.seq = 0;
                let frame = json!({"t":"job","id":job,"attempt":entry.attempt,"input":entry.input});
                shared.nodes[index].inflight += 1;
                let _ = shared.nodes[index].tx.send(frame.to_string());
            }
        }
    }

    /// `outcome` is the checked output or the error that ends the job; the record keeps both fields.
    fn settle(&self, shared: &mut Shared, job: usize, node: Option<&str>, took: Option<u64>, outcome: std::result::Result<Value, String>) {
        let (ok, output, error) = match outcome { Ok(output) => (true, output, None), Err(error) => (false, Value::Null, Some(error)) };
        let at = self.ms();
        let entry = &mut shared.jobs[job];
        if entry.phase == Phase::Settled { return; }
        entry.phase = Phase::Settled;
        entry.record = Some(json!({"id":job,"ok":ok,"input":entry.input,"output":output,"error":error,"attempts":entry.attempt,
            "earlier_errors":entry.errors,"parent":entry.parent,"node":node,"worker_ms":took,"settled_ms":at,"effects_may_have_occurred":entry.effects_may_have_occurred}));
        if let Some(record) = shared.jobs[job].record.clone() { shared.pending.push(JournalEntry::Settled(record)); }
        self.journal_wake.notify_one();
        if let Some(group) = shared.jobs[job].group {
            shared.groups[group].remaining -= 1;
            if shared.groups[group].remaining == 0 { self.join(shared, group); }
        }
    }

    /// Every job of a group has settled: the `fan.map` caller, if it still holds its job, gets their records in order.
    fn join(&self, shared: &mut Shared, group: usize) {
        let Some((job, attempt, node, call)) = shared.groups[group].waiter.take() else { return };
        let entry = &shared.jobs[job];
        if entry.phase != Phase::Running(node) || entry.attempt != attempt || !shared.nodes[node].alive { return; }
        let results: Vec<Value> = shared.groups[group].members.iter().map(|member| {
            let record = shared.jobs[*member].record.clone().unwrap_or(Value::Null);
            json!({"id":member,"ok":record["ok"],"output":record["output"],"error":record["error"]})
        }).collect();
        shared.jobs[job].suspended = false;
        shared.nodes[node].inflight += 1;
        let _ = shared.nodes[node].tx.send(json!({"t":"op","call":call,"result":results}).to_string());
    }

    /// `fan.spawn` and `fan.map`: new jobs join the queue, keyed so that a retried caller gets the same ones back.
    fn add_jobs(&self, shared: &mut Shared, job: usize, node: usize, call: Value, body: &Value) -> std::result::Result<Option<Value>, String> {
        let inputs = body["jobs"].as_array().filter(|list| !list.is_empty()).ok_or("fan.spawn and fan.map take a non-empty list of jobs")?;
        let key = (job, shared.jobs[job].seq);
        shared.jobs[job].seq += 1;
        let group = match shared.group_keys.get(&key) {
            Some(group) => *group,
            None => {
                if shared.jobs.len() + inputs.len() > self.max_jobs { return Err(format!("the fan would exceed --max-jobs {}", self.max_jobs)); }
                let group = shared.groups.len();
                let first = shared.jobs.len();
                for input in inputs { shared.jobs.push(Job::new(input.clone(), Some(job), Some(group))); shared.queue.push_back(shared.jobs.len() - 1); }
                shared.groups.push(Group { members: (first..shared.jobs.len()).collect(), remaining: inputs.len(), waiter: None });
                shared.group_keys.insert(key, group);
                group
            }
        };
        let ids = json!(shared.groups[group].members);
        if body["kind"] == "spawn" { return Ok(Some(ids)); }
        shared.groups[group].waiter = Some((job, shared.jobs[job].attempt, node, call));
        shared.jobs[job].suspended = true;
        shared.nodes[node].inflight -= 1;
        if shared.groups[group].remaining == 0 { self.join(shared, group); }
        Ok(None)
    }

    /// Group commit: one append and one sync per batch, outside the state lock. A record counts as
    /// settled only after its batch is on disk. A failed append is reported once and stops further
    /// appends; records still count, and the final results still get written.
    fn journal(&self, mut file: Option<std::fs::File>) {
        let Ok(mut shared) = self.state.lock() else { return };
        loop {
            while shared.pending.is_empty() {
                let Ok(next) = self.journal_wake.wait(shared) else { return };
                shared = next;
            }
            let batch = std::mem::take(&mut shared.pending);
            drop(shared);
            if let Some(journal) = file.as_mut() {
                let mut text = String::new();
                for entry in &batch {
                    let record = match entry {
                        JournalEntry::Settled(record) | JournalEntry::Effect { record, .. } => record,
                    };
                    text.push_str(&record.to_string());
                    text.push('\n');
                }
                if journal.write_all(text.as_bytes()).and_then(|()| journal.sync_data()).is_err() {
                    eprintln!("hrns fan: cannot sync settled.jsonl; new parent effects are blocked");
                    file = None;
                }
            }
            let Ok(next) = self.state.lock() else { return };
            shared = next;
            for entry in batch {
                match entry {
                    JournalEntry::Settled(_) => shared.settled += 1,
                    JournalEntry::Effect { committed, .. } => { let _ = committed.send(file.is_some()); }
                }
            }
            self.changed.notify_all();
        }
    }

    fn run_effect(&self, node: usize, job: usize, attempt: u64, body: &Value) -> std::result::Result<Value, String> {
        let (committed, received) = mpsc::channel();
        {
            let mut shared = self.state.lock().map_err(|_| "fan state poisoned")?;
            let entry = &shared.jobs[job];
            if shared.stopping || entry.phase != Phase::Running(node) || entry.attempt != attempt {
                return Err("job no longer owns the parent operation".into());
            }
            let record = json!({"t":"effect_intent","id":job,"attempts":attempt,"parent":entry.parent,
                "node":shared.nodes[node].name,"operation":body["kind"]});
            shared.jobs[job].effects_may_have_occurred = true;
            shared.agent_effect_intended |= body["kind"] == "agent.run";
            shared.pending.push(JournalEntry::Effect { record, committed });
            self.journal_wake.notify_one();
        }
        if received.recv() != Ok(true) {
            return Err("parent operation blocked because its intent was not durable".into());
        }
        {
            let shared = self.state.lock().map_err(|_| "fan state poisoned")?;
            let entry = &shared.jobs[job];
            if shared.stopping || entry.phase != Phase::Running(node) || entry.attempt != attempt {
                return Err("job no longer owns the parent operation".into());
            }
        }
        self.host.op(body)
    }

    /// One attempt failed: try again while attempts remain, else settle as failed.
    fn failed(&self, shared: &mut Shared, job: usize, node: &str, took: Option<u64>, error: String) {
        let entry = &mut shared.jobs[job];
        if entry.attempt <= self.retries && !entry.effects_may_have_occurred && !shared.stopping {
            entry.errors.push(error);
            entry.phase = Phase::Queued;
            shared.queue.push_back(job);
        } else {
            self.settle(shared, job, Some(node), took, Err(error));
        }
    }

    fn queue_agent(self: &Arc<Self>, shared: &mut Shared, request: AgentCall) {
        // Agent inference is separate from direct fan model calls today, but an
        // explicitly empty grant must never launch a separately funded child.
        if !self.host.agent_budget_nonempty() {
            let _ = shared.nodes[request.node].tx.send(op_reply(request.call,
                Err("the fan's agent model budget is empty".into())));
            return;
        }
        if !self.agent_start_interval.is_zero() {
            shared.agent_calls.push_back(request);
            self.changed.notify_one();
            return;
        }
        if shared.agent_workers < self.agent_parallel {
            let fan = self.clone();
            match std::thread::Builder::new().spawn(move || fan.run_agents()) {
                Ok(_) => shared.agent_workers += 1,
                Err(error) if shared.agent_workers == 0 => {
                    let reply = op_reply(request.call, Err(format!("cannot start an agent worker: {error}")));
                    let _ = shared.nodes[request.node].tx.send(reply);
                    return;
                }
                Err(_) => {} // An existing worker will take this request.
            }
        }
        shared.agent_calls.push_back(request);
    }

    // The parent loop admits one call at a time while spacing is selected.
    // Queued calls consume no worker threads, including while waiting for the clock.
    fn pace_agents(self: &Arc<Self>, shared: &mut Shared) -> Option<Duration> {
        if self.agent_start_interval.is_zero() || shared.stopping || shared.agent_calls.is_empty()
            || shared.agent_workers >= self.agent_parallel
        {
            return None;
        }
        let now = Instant::now();
        if shared.next_agent_start <= now {
            shared.next_agent_start = now + self.agent_start_interval;
            let fan = self.clone();
            match std::thread::Builder::new().spawn(move || fan.run_agents()) {
                Ok(_) => shared.agent_workers += 1,
                Err(error) => {
                    if let Some(request) = shared.agent_calls.pop_front() {
                        let reply = op_reply(request.call, Err(format!("cannot start an agent worker: {error}")));
                        let _ = shared.nodes[request.node].tx.send(reply);
                    }
                }
            }
        }
        Some(shared.next_agent_start.saturating_duration_since(Instant::now()))
    }

    fn run_agents(&self) {
        loop {
            let (request, tx) = {
                let Ok(mut shared) = self.state.lock() else { return };
                if shared.stopping {
                    shared.agent_workers -= 1;
                    return;
                }
                let Some(request) = shared.agent_calls.pop_front() else {
                    shared.agent_workers -= 1;
                    return;
                };
                let entry = &shared.jobs[request.job];
                if entry.phase != Phase::Running(request.node) || entry.attempt != request.attempt {
                    continue;
                }
                let tx = shared.nodes[request.node].tx.clone();
                (request, tx)
            };
            let result = self.run_effect(request.node, request.job, request.attempt, &request.body);
            let _ = tx.send(op_reply(request.call, result));
            if !self.agent_start_interval.is_zero() {
                if let Ok(mut shared) = self.state.lock() {
                    shared.agent_workers -= 1;
                    self.changed.notify_one();
                }
                return;
            }
        }
    }

    fn node_frame(self: &Arc<Self>, node: usize, line: &str, models: &mpsc::Sender<(usize, Value)>) -> Result<()> {
        let frame: Value = serde_json::from_str(line).context("bad node frame")?;
        let mut shared = self.state.lock().map_err(|_| "fan state poisoned")?;
        let shared = &mut *shared;
        let name = shared.nodes[node].name.clone();
        match frame["t"].as_str().unwrap_or("") {
            "ready" => {
                if let Some(batch) = shared.nodes[node].http_start_batch
                    && frame["http_start_batch"].as_u64() != Some(batch)
                {
                    bail!("node does not support the requested --http-start-batch");
                }
                shared.nodes[node].ready = true;
            }
            "stats" => shared.nodes[node].stats = frame["stats"].clone(),
            "model" => { let _ = models.send((node, frame)); return Ok(()); }
            "op" => {
                let job = frame["id"].as_u64().context("job id")? as usize;
                let entry = shared.jobs.get(job).context("unknown job")?;
                if entry.phase != Phase::Running(node) || Some(entry.attempt) != frame["attempt"].as_u64() { return Ok(()); }
                let body = frame["body"].clone();
                let call = frame["call"].clone();
                let reply = |result| op_reply(call.clone(), result);
                match body["kind"].as_str().unwrap_or("") {
                    "spawn" | "map" => match self.add_jobs(shared, job, node, frame["call"].clone(), &body) {
                        Ok(Some(ids)) => { let _ = shared.nodes[node].tx.send(reply(Ok(ids))); }
                        Ok(None) => {}
                        Err(error) => { let _ = shared.nodes[node].tx.send(reply(Err(error))); }
                    },
                    "agent.run" if self.host.allow_agents => {
                        let attempt = entry.attempt;
                        self.queue_agent(shared, AgentCall { node, job, attempt, call, body });
                    }
                    "fs.write" | "proc.run" if self.host.authorizes_effect(&body) => {
                        let attempt = entry.attempt;
                        let tx = shared.nodes[node].tx.clone();
                        let fan = self.clone();
                        std::thread::spawn(move || {
                            let result = fan.run_effect(node, job, attempt, &body);
                            let _ = tx.send(op_reply(call, result));
                        });
                    }
                    _ => {
                        // Files and commands can take a while: never under the fan's lock.
                        let tx = shared.nodes[node].tx.clone();
                        let host = self.host.clone();
                        std::thread::spawn(move || { let _ = tx.send(op_reply(call, host.op(&body))); });
                    }
                }
            }
            kind @ ("done" | "fail") => {
                let job = frame["id"].as_u64().context("job id")? as usize;
                let entry = shared.jobs.get(job).context("unknown job")?;
                // A result only counts from the attempt and node that currently hold the job.
                if entry.phase != Phase::Running(node) || Some(entry.attempt) != frame["attempt"].as_u64() { return Ok(()); }
                if !shared.jobs[job].suspended { shared.nodes[node].inflight -= 1; }
                let took = frame["took_ms"].as_u64();
                if kind == "done" {
                    // A role checks against its own schema, if it has one; the top-level schema is for jobs without a role.
                    let open = json!({});
                    let schema = match shared.jobs[job].input["role"].as_str() { Some(role) => self.schemas.get(role).unwrap_or(&open), None => &self.schema };
                    match check(schema, &frame["output"], "output") {
                        Ok(()) => self.settle(shared, job, Some(&name), took, Ok(frame["output"].clone())),
                        Err(error) => self.failed(shared, job, &name, took, format!("schema: {error}")),
                    }
                } else {
                    self.failed(shared, job, &name, took, frame["error"].as_str().unwrap_or("worker failed").to_string());
                }
            }
            other => bail!("unknown node frame {other}"),
        }
        self.dispatch(shared);
        Ok(())
    }

    fn node_lost(&self, node: usize, reason: &str) {
        let Ok(mut shared) = self.state.lock() else { return };
        let shared = &mut *shared;
        shared.nodes[node].alive = false;
        shared.agent_calls.retain(|request| request.node != node);
        let name = shared.nodes[node].name.clone();
        let held: Vec<usize> = shared.jobs.iter().enumerate().filter(|(_, job)| job.phase == Phase::Running(node)).map(|(index, _)| index).collect();
        for job in held { self.failed(shared, job, &name, None, format!("node {name} lost: {reason}")); }
        if !shared.nodes.iter().any(|state| state.alive) {
            while let Some(job) = shared.queue.pop_front() {
                self.settle(shared, job, None, None, Err(format!("no live node remained; last node {name}: {reason}")));
            }
        }
        self.dispatch(shared);
        self.changed.notify_all();
    }
}

/// Child execution gets platform settings, not the inference controller's secrets.
/// Only the trusted SSH transport gets the explicitly selected SSH agent socket.
fn child_environment(command: &mut Command, ssh: bool) -> &mut Command {
    command.env_clear();
    for key in ["PATH", "HOME", "USER", "LOGNAME", "TMPDIR", "TMP", "TEMP", "LANG", "LC_ALL", "LC_CTYPE", "TERM"] {
        if let Some(value) = std::env::var_os(key) { command.env(key, value); }
    }
    if ssh && let Some(value) = std::env::var_os("SSH_AUTH_SOCK") { command.env("SSH_AUTH_SOCK", value); }
    command
}

/// Copies this node's binary once, named by its content.
fn deploy(host: &str, binary: &Path) -> Result<String> {
    let bytes = std::fs::read(binary).context("cannot read --node-binary")?;
    let hash: String = sha2::Sha256::digest(&bytes).iter().take(8).map(|byte| format!("{byte:02x}")).collect();
    let (dir, path) = (format!(".cache/hrns-fan/{hash}"), format!(".cache/hrns-fan/{hash}/hrns"));
    let ssh = |script: String| {
        let mut command = Command::new("ssh");
        child_environment(&mut command, true).args(["-T", "-o", "BatchMode=yes", host, &script]);
        command
    };
    if ssh(format!("test -x {path}")).stderr(Stdio::null()).status()?.success() { return Ok(path); }
    let mut upload = ssh(format!("mkdir -p {dir} && cat > {path}.tmp && chmod 700 {path}.tmp && mv {path}.tmp {path}")).stdin(Stdio::piped()).spawn()?;
    upload.stdin.take().context("ssh stdin")?.write_all(&bytes)?;
    if !upload.wait()?.success() { bail!("deploying to {host} failed"); }
    Ok(path)
}

fn spawn_node(host: &str, binary: Option<&Path>) -> Result<Child> {
    let mut command = if host == "local" {
        let mut command = crate::spawn::control()?;
        command.arg("fan-node");
        command
    } else {
        let path = deploy(host, binary.context("SSH nodes need --node-binary")?)?;
        let mut command = Command::new("ssh");
        command.args(["-T", "-o", "BatchMode=yes", "-o", "ServerAliveInterval=15", host, &format!("{path} fan-node")]);
        command
    };
    child_environment(&mut command, host != "local");
    if host=="local" {command.env(crate::spawn::LAUNCHED,"1");}
    command.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped()).spawn().with_host(host)
}

trait WithHost<T> { fn with_host(self, host: &str) -> Result<T>; }
impl<T> WithHost<T> for std::io::Result<T> {
    fn with_host(self, host: &str) -> Result<T> { self.map_err(|error| crate::err!("cannot start node {host}: {error}")) }
}

const OUTPUT_LIMIT: usize = 64 * 1024;



impl HostOps {
    fn agent_budget_nonempty(&self) -> bool {
        self.max_model_calls != Some(0) && self.max_tokens != Some(0)
    }

    /// A relative path that stays inside the root after symlinks: no absolute paths, no `..`.
    fn inside(&self, path: &str, writing: bool) -> std::result::Result<PathBuf, String> {
        let relative = Path::new(path);
        if relative.is_absolute() || relative.components().any(|part| !matches!(part, std::path::Component::Normal(_) | std::path::Component::CurDir)) {
            return Err(format!("{path}: paths are relative to the fan root and must not use .."));
        }
        let joined = self.root.join(relative);
        let checked = if writing && !joined.exists() {
            let mut existing = joined.parent().map(Path::to_path_buf).unwrap_or_else(|| self.root.clone());
            while !existing.exists() { existing = existing.parent().map(Path::to_path_buf).unwrap_or_else(|| self.root.clone()); }
            existing.canonicalize().map_err(|error| format!("{path}: {error}"))?
        } else {
            joined.canonicalize().map_err(|error| format!("{path}: {error}"))?
        };
        if !checked.starts_with(&self.root) { return Err(format!("{path} is outside the fan root")); }
        Ok(joined)
    }

    fn authorizes_effect(&self, body: &Value) -> bool {
        match body["kind"].as_str() {
            Some("fs.write") => self.allow_write,
            Some("proc.run") => self.allow_exec,
            _ => false,
        }
    }

    fn op(&self, body: &Value) -> std::result::Result<Value, String> {
        if self.cancelled.load(Ordering::Acquire) {return Err("fan stopped before host operation".into());}
        let path = |key: &str| body[key].as_str().unwrap_or(".").to_string();
        match body["kind"].as_str().unwrap_or("") {
            "fs.read" => {
                let file = self.inside(&path("path"), false)?;
                let limit = body["max_bytes"].as_u64().unwrap_or(1024 * 1024) as usize;
                let mut bytes = Vec::new();
                std::fs::File::open(&file).and_then(|f| std::io::Read::read_to_end(&mut std::io::Read::take(f, limit as u64), &mut bytes))
                    .map_err(|error| format!("{}: {error}", path("path")))?;
                Ok(json!(String::from_utf8_lossy(&bytes)))
            }
            "fs.list" => {
                let base = self.inside(&path("path"), false)?;
                let (recursive, max) = (body["recursive"].as_bool().unwrap_or(false), body["max"].as_u64().unwrap_or(10_000) as usize);
                let mut found = Vec::new();
                let mut pending = vec![base];
                while let Some(dir) = pending.pop() {
                    let mut entries: Vec<_> = std::fs::read_dir(&dir).map_err(|error| error.to_string())?.filter_map(std::result::Result::ok).collect();
                    entries.sort_by_key(|entry| entry.file_name());
                    for entry in entries {
                        let name = entry.file_name();
                        if name == ".git" || name == ".hrns" { continue; }
                        let Ok(kind) = entry.file_type() else { continue };
                        let relative = entry.path().strip_prefix(&self.root).map(|p| p.to_string_lossy().into_owned()).unwrap_or_default();
                        if found.len() >= max { return Err(format!("more than {max} entries; pass a larger max or a narrower path")); }
                        found.push(json!({"path":relative,"dir":kind.is_dir(),"bytes":entry.metadata().map(|m| m.len()).unwrap_or(0)}));
                        if recursive && kind.is_dir() { pending.push(entry.path()); }
                    }
                }
                Ok(json!(found))
            }
            "fs.write" => {
                if !self.allow_write { return Err("fs.write needs --allow-write".into()); }
                let file = self.inside(&path("path"), true)?;
                if let Some(dir) = file.parent() { std::fs::create_dir_all(dir).map_err(|error| error.to_string())?; }
                self.inside(&path("path"), true)?;
                let text = body["text"].as_str().ok_or("fs.write takes text")?;
                std::fs::write(&file, text).map_err(|error| error.to_string())?;
                Ok(json!(text.len()))
            }
            "proc.run" => {
                if !self.allow_exec { return Err("proc.run needs --allow-exec".into()); }
                let argv: Vec<String> = body["argv"].as_array().ok_or("proc.run takes a list of arguments")?.iter()
                    .map(|arg| arg.as_str().map(str::to_string).ok_or("arguments are strings")).collect::<std::result::Result<_, _>>()?;
                let dir = self.inside(&path("dir"), false)?;
                let program = argv.first().ok_or("proc.run needs a program")?;
                let mut command = Command::new(program);
                use std::os::unix::process::CommandExt;
                command.process_group(0);
                let child = child_environment(&mut command, false).args(&argv[1..]).current_dir(&dir).stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::piped()).spawn();
                let ran = super::child_io::wait_command(child.map_err(|error| format!("{program}: {error}"))?,
                    body["timeout_s"].as_u64().unwrap_or(self.exec_timeout), OUTPUT_LIMIT,&self.cancelled)
                    .map_err(|error| error.to_string())?;
                Ok(json!({"exit_code":ran.code,"stdout":ran.stdout,"stderr":ran.stderr,"timed_out":ran.timed_out,"cancelled":ran.cancelled}))
            }
            "agent.run" => {
                if !self.allow_agents { return Err("agent.run needs --allow-agents".into()); }
                if !self.agent_budget_nonempty() { return Err("the fan's agent model budget is empty".into()); }
                let dir = self.inside(&path("dir"), false)?;
                if !dir.is_dir() { return Err(format!("{} is not a directory", path("dir"))); }
                let objective = body["objective"].as_str().filter(|text| !text.is_empty()).ok_or("agent.run takes an objective")?;
                let number = {
                    let mut usage = self.agent_usage.lock().map_err(|_| "agent usage lock poisoned")?;
                    let number = usage.attempts;
                    usage.attempts += 1;
                    number
                };
                self.agent(&dir, objective, number, body["timeout_s"].as_u64().unwrap_or(self.exec_timeout.saturating_mul(4)))
            }
            other => Err(format!("unknown host operation {other}")),
        }
    }

    /// Publish one immutable prepared input per fan. Preparation errors are not
    /// cached: later jobs may recover local I/O, but never reread worker-edited config.
    fn agent_input(&self)->std::result::Result<Arc<std::fs::File>,String> {
        let mut slot=self.agent_input.lock().map_err(|_|"agent config cache poisoned")?;
        if let Some(file)=slot.as_ref() {return Ok(file.clone());}
        let mut config=self.agent_config.clone()?;
        if let Some(socket)=&self.broker_socket {
            if let Some(selected)=&self.broker_options {super::broker_options::child(&mut config,selected).map_err(|e|e.to_string())?;}
            let object=config.as_object_mut().ok_or("agent config must be an object")?;
            object.remove("api_key");object.remove("api_key_file");
            object.insert("broker_socket".into(),json!(socket));
            object.insert("model".into(),json!(self.broker_model));
            object.insert("broker_stdio".into(),json!(false));
        }
        let bytes = serde_json::to_vec(&config).map_err(|error| error.to_string())?;
        let read=crate::config::input::anonymous(&bytes).map_err(|error|error.to_string())?;
        let read=Arc::new(read);*slot=Some(read.clone());Ok(read)
    }

    /// One full hrns agent in `dir`, sandboxed by its own Full preset; its stderr is kept under the fan's output.
    fn agent(&self, dir: &Path, objective: &str, number: u64, timeout: u64) -> std::result::Result<Value, String> {
        let logs = self.out.join("agents");
        std::fs::create_dir_all(&logs).map_err(|error| error.to_string())?;
        // Attempts restart at zero on resume. Never truncate an earlier child's
        // diagnostic, even when the process or clock identity collides.
        let stamp = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap_or_default().as_nanos();
        let log_name = format!("{number}-{}-{stamp}.stderr", std::process::id());
        use std::os::unix::fs::OpenOptionsExt;
        let stderr = std::fs::OpenOptions::new().write(true).create_new(true).mode(0o600)
            .open(logs.join(&log_name)).map_err(|error| error.to_string())?;
        let mut command = crate::spawn::agent(self.access,crate::config::Access::Hermetic)
            .map_err(|error|error.to_string())?;
        child_environment(&mut command, false);
        command.env(crate::spawn::LAUNCHED,"1");
        command.args(["--root", &dir.to_string_lossy(), "--preset", "full", "--allow-exec"]);
        if self.agent_checkpoint_slots { command.arg("--checkpoint-slots"); }
        use std::os::{fd::AsRawFd, unix::process::CommandExt};
        let read=self.agent_input()?;
        let fd = read.as_raw_fd();
        command.args(["--config-fd",&fd.to_string()]);
        unsafe { command.pre_exec(move || {
            if libc::fcntl(fd,libc::F_SETFD,0) < 0 { return Err(std::io::Error::last_os_error()); }
            Ok(())
        }); }
        // The fan's own model route and key stay here: an agent uses its own configuration and sign-in.
        command.args(["-p", objective]).env("HRNS_PARENT_PID", std::process::id().to_string())
            .env_remove("HRNS_BASE_URL").env_remove("HRNS_API_KEY").env_remove("HRNS_API_KEY_FILE");
        let usage = crate::storage::child_usage::Cursor::start(dir).ok();
        let started = Instant::now();
        if self.cancelled.load(Ordering::Acquire) {return Err("fan stopped before child start".into());}
        let child = command.stdin(Stdio::null()).stdout(Stdio::piped()).stderr(stderr).spawn().map_err(|error| error.to_string())?;
        drop(read);
        let ran = super::child_io::wait_agent(child, timeout, 16 * 1024,&self.cancelled).map_err(|error| error.to_string())?;
        let (requests, tokens) = usage.and_then(|cursor| cursor.read().ok()).unwrap_or_default();
        self.agent_usage.lock().map_err(|_| "agent usage lock poisoned")?.observe_exit(requests, tokens, ran.code==Some(0) && !ran.timed_out && !ran.cancelled);
        Ok(json!({"exit_code":ran.code,"answer":ran.stdout,"ms":started.elapsed().as_millis() as u64,"timed_out":ran.timed_out,"cancelled":ran.cancelled,
            "requests":requests,"tokens":tokens,
            "stderr_file":format!("agents/{log_name}")}))
    }


}

const RETRIES: u32 = 4;

/// The key `hrns control login-anthropic` stored, read here on the parent and never sent to a node.
fn stored_anthropic_key() -> Option<String> {
    let home = std::env::var_os("HOME")?;
    let path = std::path::Path::new(&home).join(".local/share/hrns-control/auth/anthropic.json");
    let value: Value = serde_json::from_slice(&std::fs::read(path).ok()?).ok()?;
    value.get("api_key")?.as_str().map(str::to_owned)
}

/// The Anthropic Messages route for a fan model call, in the parent's thread.
fn messages_api(key: &str, body: &Value, timeout: u64) -> Result<crate::controller::stream::Outcome> {
    let sent = crate::controller::anthropic::request(body)?;
    // One agent for the run: connections are reused instead of a new TLS handshake per call.
    static AGENT: std::sync::OnceLock<ureq::Agent> = std::sync::OnceLock::new();
    let agent = AGENT.get_or_init(|| ureq::Agent::config_builder().timeout_global(Some(Duration::from_secs(timeout)))
        .http_status_as_error(false).max_idle_connections_per_host(128).max_idle_connections(256).build().into());
    let mut response = agent.post(crate::controller::anthropic::ENDPOINT)
        .header("x-api-key", key).header("anthropic-version", crate::controller::anthropic::VERSION)
        .header("Accept", "text/event-stream").header("Content-Type", "application/json")
        .send(serde_json::to_vec(&sent)?)?;
    let status = response.status().as_u16();
    if status != 200 { return Ok(crate::controller::stream::Outcome::Failed { status, body: Value::Null, parsed: false }); }
    crate::controller::anthropic::collect(std::io::BufReader::new(response.body_mut().as_reader()))
}

/// A rate limit or a provider outage is waited out, longer each time; anything else is final.
fn retry_after(attempt: u32, error: Option<&String>) -> Option<Duration> {
    let transient = error.is_some_and(|text| ["status 429", "status 500", "status 502", "status 503", "status 529",
        "No route to host", "timed out", "Connection reset", "Connection refused", "unexpected end of file"].iter().any(|code| text.contains(code)));
    (transient && attempt < RETRIES).then(|| Duration::from_secs(2u64 << attempt))
}

/// One model call. The worker's page text is data here: this route has no tools.
fn complete(broker: Option<&Path>, selected: Option<&Value>, model: &str, system: Option<&str>, prompt: &str, max_tokens: Option<u64>, timeout: u64) -> std::result::Result<(String, Option<u64>), String> {
    if let Some(socket) = broker {
        let mut input = Vec::new();
        if let Some(system) = system { input.push(json!({"role":"developer","content":system})); }
        input.push(json!({"role":"user","content":prompt}));
        let body=if let Some(selected)=selected {
            let mut config=super::broker_options::parse(selected,model).map_err(|e|e.to_string())?;
            if let Some(limit)=max_tokens {if limit>config.max_output_tokens as u64 {return Err("fan output exceeds parent policy".into());}config.max_output_tokens=limit as usize;}
            crate::responses::request(&json!({"messages":input}),&config).map_err(|e|e.to_string())?
        } else {json!({"model":model,"input":input,"store":false,"stream":true,"max_output_tokens":max_tokens.unwrap_or(1024)})};
        let result = crate::responses::broker_complete(socket,&body,timeout)
            .map_err(|_| "parent broker transport failed; not retried".to_owned())?;
        if result.get("error").is_some_and(|error| !error.is_null()) {
            return Err("parent broker rejected fan model request; not retried".into());
        }
        if result["status"] != "completed" || !result["output"].is_array() {
            return Err("invalid parent broker response; not retried".into());
        }
        let text = result["output"].as_array().into_iter().flatten()
            .flat_map(|item| item["content"].as_array().into_iter().flatten())
            .filter_map(|part| part["text"].as_str()).collect::<String>();
        return Ok((text,result.pointer("/usage/total_tokens").and_then(Value::as_u64)));
    }
    if let Some(delay) = model.strip_prefix("fixture:") {
        std::thread::sleep(Duration::from_millis(delay.parse().unwrap_or(0)));
        // A fixture echoes a JSON object with the prompt's length, or the prompt's `FIXTURE:` line when it has one.
        if let Some(line) = prompt.lines().find_map(|line| line.strip_prefix("FIXTURE:")) { return Ok((line.trim().to_string(), Some(10))); }
        return Ok((json!({"fixture":true,"prompt_chars":prompt.chars().count()}).to_string(), Some(0)));
    }
    let plan = model.starts_with("gpt-") && std::env::var_os("HRNS_BASE_URL").is_none();
    if !model.starts_with("claude-") && !plan { return chat_completion(model, system, prompt, max_tokens, timeout); }
    let mut input = Vec::new();
    if let Some(system) = system { input.push(json!({"role":"developer","content":system})); }
    input.push(json!({"role":"user","content":prompt}));
    let body = json!({"model":model,"input":input,"max_output_tokens":max_tokens.unwrap_or(1024)});
    use crate::controller::stream::Outcome;
    let outcome = if plan {
        let home = std::env::var_os("HOME").ok_or("HOME is not set")?;
        crate::controller::inference::plan_complete(&Path::new(&home).join(".local/share/hrns-control/auth"), &body, timeout)
    } else {
        match stored_anthropic_key() {
            Some(key) => messages_api(&key, &body, timeout),
            None => crate::controller::anthropic::cli_complete(&body, Duration::from_secs(timeout)),
        }
    };
    match outcome.map_err(|error| error.to_string())? {
        Outcome::Completed(done) => {
            let text = done["output"].as_array().into_iter().flatten().flat_map(|item| item["content"].as_array().into_iter().flatten())
                .filter_map(|part| part["text"].as_str()).collect::<String>();
            Ok((text, done.pointer("/usage/total_tokens").and_then(Value::as_u64)))
        }
        Outcome::Failed { status, .. } => Err(format!("model failed with status {status}")),
        Outcome::ClaudeCommandFailed => Err("Claude Code reported a failure without an HTTP status".into()),
        Outcome::Incomplete { .. } => Err("model reply was cut off".into()),
        #[allow(unreachable_patterns)]
        _ => Err("model reply had no result".into()),
    }
}

/// Any Chat Completions server: `HRNS_BASE_URL` with `HRNS_API_KEY` or `HRNS_API_KEY_FILE`, read on the parent only.
fn chat_completion(model: &str, system: Option<&str>, prompt: &str, max_tokens: Option<u64>, timeout: u64) -> std::result::Result<(String, Option<u64>), String> {
    let base = std::env::var("HRNS_BASE_URL").map_err(|_| format!("model {model} needs HRNS_BASE_URL"))?;
    let key = match std::env::var("HRNS_API_KEY") {
        Ok(key) => key,
        Err(_) => std::env::var("HRNS_API_KEY_FILE").ok().and_then(|path| std::fs::read_to_string(path).ok())
            .map(|key| key.trim().to_string()).ok_or("no API key on the parent")?,
    };
    let mut messages = Vec::new();
    if let Some(system) = system { messages.push(json!({"role":"system","content":system})); }
    messages.push(json!({"role":"user","content":prompt}));
    let body = json!({"model":model,"messages":messages,"max_tokens":max_tokens.unwrap_or(1024)}).to_string();
    let agent: ureq::Agent = ureq::Agent::config_builder().timeout_global(Some(Duration::from_secs(timeout))).http_status_as_error(false).build().into();
    let mut response = agent.post(format!("{}/chat/completions", base.trim_end_matches('/')))
        .header("Authorization", &format!("Bearer {key}")).header("Content-Type", "application/json")
        .send(body.as_str()).map_err(|error| format!("model request failed: {error}"))?;
    let status = response.status().as_u16();
    if status != 200 { return Err(format!("model failed with status {status}")); }
    let reply: Value = serde_json::from_str(&response.body_mut().read_to_string().map_err(|error| format!("model reply: {error}"))?)
        .map_err(|_| "model reply is not JSON".to_string())?;
    let text = reply.pointer("/choices/0/message/content").and_then(Value::as_str).filter(|text| !text.is_empty()).ok_or("model reply has no text")?;
    Ok((text.to_string(), reply.pointer("/usage/total_tokens").and_then(Value::as_u64)))
}

fn hex(bytes: &[u8]) -> String { bytes.iter().map(|byte| format!("{byte:02x}")).collect() }

pub fn run(args: impl Iterator<Item = String>) -> Result<()> {
    let options = options(args)?;
    // Retain an invalid snapshot as a bounded per-agent failure; never re-read a
    // candidate-modified path or turn a transient configuration repair into authority.
    let agent_config=load_agent_config(options.agent_config.as_deref()).map_err(|e|e.to_string());
    let source = std::fs::read_to_string(&options.worker).context("cannot read --worker")?;
    let lua = vm(64 * 1024 * 1024)?;
    let script: mlua::Table = lua.load(&source).set_name("worker").eval().context("worker script")?;
    let _: mlua::Function = script.get("run").context("worker must return a table with run")?;
    let schema: Value = match script.get::<mlua::Value>("schema")? { mlua::Value::Nil => json!({}), value => lua.from_value(value)? };
    let schemas: Value = match script.get::<mlua::Value>("schemas")? { mlua::Value::Nil => json!({}), value => lua.from_value(value)? };
    let (inputs, jobs_bytes): (Vec<Value>, Vec<u8>) = match &options.jobs {
        Some(path) => {
            let bytes = std::fs::read(path).context("cannot read --jobs")?;
            (String::from_utf8_lossy(&bytes).lines().filter(|line| !line.trim().is_empty())
                .map(|line| serde_json::from_str(line).context("bad job line")).collect::<Result<_>>()?, bytes)
        }
        None => (vec![options.args.clone()], options.args.to_string().into_bytes()),
    };
    if inputs.is_empty() { bail!("no jobs"); }
    if inputs.len() > options.max_jobs { bail!("{} jobs exceed --max-jobs {}", inputs.len(), options.max_jobs); }
    let legacy_identity = json!({"jobs_sha256":hex(&sha2::Sha256::digest(&jobs_bytes)),
        "worker_sha256":hex(&sha2::Sha256::digest(source.as_bytes())),"jobs":inputs.len()});
    let mut identity = legacy_identity.clone();
    identity["journal_version"] = json!(2);
    if let Some(socket) = &options.broker_socket {
        identity["broker_socket_sha256"] = json!(hex(&sha2::Sha256::digest(socket.as_os_str().as_encoded_bytes())));
    }
    if let Some(selected)=&options.broker_options {identity["broker_options"]=selected.clone();}
    if options.allow_agents {identity["agent_max_subagents"]=agent_config.as_ref().map(|v|v["max_subagents"].clone()).unwrap_or(Value::Null);}
    if !options.resume {
        std::fs::create_dir(&options.out).context("--out must be a new directory")?;
    }
    let run_lock = std::fs::OpenOptions::new().create(true).truncate(false).write(true)
        .open(options.out.join("run.lock"))?;
    run_lock.try_lock().context("fan run is already active")?;
    let settled_path = options.out.join("settled.jsonl");
    let mut earlier: Vec<Option<Value>> = vec![None; inputs.len()];
    let journal = std::fs::OpenOptions::new().create(!options.resume).read(true).append(true)
        .open(&settled_path).context("open fan journal")?;
    if options.resume {
        let saved: Value = serde_json::from_slice(&std::fs::read(options.out.join("run.json")).context("--resume needs the run.json of an earlier run in --out")?)?;
        if saved != identity && (options.broker_socket.is_some() || saved != legacy_identity) {
            bail!("--resume: the jobs, worker, broker or child delegation grant differ from the earlier run in --out");
        }
        if saved == legacy_identity && (options.allow_write || options.allow_exec || options.allow_agents) {
            bail!("--resume: this older journal cannot verify past parent effects; resume with those operations disabled or start a new run");
        }
        if options.out.join("summary.json").exists() { bail!("--resume: the run in --out already finished"); }
        let bytes = std::fs::read(&settled_path)?;
        let end = bytes.iter().rposition(|byte| *byte == b'\n').map_or(0, |at| at + 1);
        for line in bytes[..end].split(|byte| *byte == b'\n').filter(|line| !line.is_empty()) {
            let record: Value = serde_json::from_slice(line).context("invalid complete fan journal record")?;
            if !record["parent"].is_null() { bail!("--resume supports static job lists only: this run added jobs with fan.spawn or fan.map"); }
            let id = record["id"].as_u64().and_then(|id| usize::try_from(id).ok())
                .filter(|id| *id < inputs.len()).context("invalid job id in fan journal")?;
            earlier[id] = Some(if record["t"] == "effect_intent" {
                json!({"id":id,"input":inputs[id],"ok":false,"output":null,"attempts":record["attempts"],
                    "parent":null,"node":record["node"],"worker_ms":null,"settled_ms":null,"earlier_errors":[],
                    "error":"parent stopped after recording an operation intent; effects may have occurred",
                    "effects_may_have_occurred":true})
            } else {
                record
            });
        }
        if end < bytes.len() {
            journal.set_len(end as u64)?;
            journal.sync_data()?;
        }
    } else {
        let mut run = std::fs::File::create(options.out.join("run.json"))?;
        run.write_all(&serde_json::to_vec_pretty(&identity)?)?;
        run.sync_all()?;
        let parent = options.out.parent().filter(|path| !path.as_os_str().is_empty()).unwrap_or(Path::new("."));
        std::fs::File::open(parent)?.sync_all()?;
    }
    std::fs::File::open(&options.out)?.sync_all()?;

    let initial = inputs.len();
    let total = initial;
    let resumed = earlier.iter().filter(|record| record.is_some()).count();
    let fan = Arc::new(Fan {
        state: Mutex::new(Shared {
            queue: (0..total).filter(|job| earlier[*job].is_none()).collect(),
            jobs: inputs.into_iter().zip(earlier).map(|(input, record)| Job {
                phase: if record.is_some() { Phase::Settled } else { Phase::Queued }, record, ..Job::new(input, None, None) }).collect(),
            nodes: Vec::new(), settled: resumed, model_log: Vec::new(), stopping: false, agent_effect_intended: false, agent_calls: VecDeque::new(), agent_workers: 0, next_agent_start: Instant::now(), pending: Vec::new(),
            groups: Vec::new(), group_keys: std::collections::HashMap::new(), tokens: 0, model_calls: 0,
        }),
        changed: Condvar::new(), journal_wake: Condvar::new(), epoch: Instant::now(), schema, retries: options.retries,
        schemas, max_jobs: options.max_jobs, agent_parallel: options.agent_parallel, agent_start_interval: options.agent_start_interval,
        host: Arc::new(HostOps {
            cancelled:AtomicBool::new(false),
            access: options.access,
            root: options.root.clone(), out: options.out.canonicalize()?, allow_write: options.allow_write, allow_exec: options.allow_exec,
            allow_agents: options.allow_agents, exec_timeout: options.exec_timeout, agent_config,agent_input:Mutex::new(None),
            agent_checkpoint_slots: options.agent_checkpoint_slots,
            agent_usage: Mutex::new(AgentUsage::default()),
            broker_socket: options.broker_socket.clone(), broker_model: options.model.clone(), broker_options: options.broker_options.clone(),
            max_tokens: options.max_tokens, max_model_calls: options.max_model_calls,
        }),
    });

    { let fan = fan.clone(); std::thread::spawn(move || fan.journal(Some(journal))); }

    // Model workers: bounded here, so a node's width never becomes unbounded provider load.
    let (model_tx, model_rx) = mpsc::channel::<(usize, Value)>();
    let model_rx = Arc::new(Mutex::new(model_rx));
    for _ in 0..options.model_parallel.max(1) {
        let (rx, fan, model, timeout) = (model_rx.clone(), fan.clone(), options.model.clone(), options.model_timeout);
        let broker_socket = options.broker_socket.clone();
        let broker_options = options.broker_options.clone();
        std::thread::spawn(move || loop {
            let Ok(Ok((node, frame))) = rx.lock().map(|rx| rx.recv()) else { return };
            let started = fan.ms();
            let mut result = Err(String::new());
            let model = frame["model"].as_str().map_or_else(|| model.clone(), str::to_string);
            // The run's model budget: a call past it fails instead of being sent.
            let mut sent = 0u64;
            for attempt in 0..=RETRIES {
                let granted = fan.state.lock().map_err(|_| "fan state poisoned").and_then(|mut shared| {
                    if shared.stopping {return Err("fan stopped before model admission");}
                    let owns=frame["id"].as_u64().and_then(|id|usize::try_from(id).ok()).and_then(|id|shared.jobs.get(id))
                        .is_some_and(|job|job.phase==Phase::Running(node) && frame["attempt"].as_u64()==Some(job.attempt));
                    if !owns {return Err("job no longer owns model admission");}
                    let over = fan.host.max_tokens.is_some_and(|limit| shared.tokens >= limit)
                        || fan.host.max_model_calls.is_some_and(|limit| shared.model_calls >= limit);
                    if over {return Err("the fan's model budget is spent");}
                    shared.model_calls += 1;Ok(())
                });
                if let Err(error)=granted {result=Err(error.into());break;}
                sent += 1;
                result = complete(broker_socket.as_deref(), broker_options.as_ref(), &model, frame["system"].as_str(), frame["prompt"].as_str().unwrap_or(""), frame["max_tokens"].as_u64(), timeout);
                match retry_after(attempt, result.as_ref().err()) {
                    Some(wait) if fan.state.lock().is_ok_and(|shared| !shared.stopping) => std::thread::sleep(wait),
                    _ => break,
                }
            }
            let ended = fan.ms();
            let Ok(mut shared) = fan.state.lock() else { return };
            let (reply, ok, tokens) = match result {
                Ok((text, tokens)) => (json!({"t":"model","call":frame["call"],"text":text}), true, tokens),
                Err(error) => (json!({"t":"model","call":frame["call"],"error":error}), false, None),
            };
            shared.tokens = shared.tokens.saturating_add(tokens.unwrap_or(0));
            let name = shared.nodes[node].name.clone();
            shared.model_log.push(json!({"job":frame["id"],"attempt":frame["attempt"],"node":name,"started_ms":started,"ended_ms":ended,"ok":ok,"tokens":tokens,
                "requests":sent,"usage_complete":sent == 0 || (sent == 1 && tokens.is_some())}));
            let _ = shared.nodes[node].tx.send(reply.to_string());
        });
    }

    let mut children = Vec::new();
    for (index, (host, capacity)) in options.nodes.iter().enumerate() {
        let mut child = spawn_node(host, options.node_binary.as_deref())?;
        let mut stdin = child.stdin.take().context("node stdin")?;
        let stdout = child.stdout.take().context("node stdout")?;
        let stderr = child.stderr.take().context("node stderr")?;
        let (tx, rx) = mpsc::channel::<String>();
        tx.send(json!({"worker":source,"memory_bytes":options.memory_mib * 1024 * 1024,"http":options.http,"http_start_batch":options.http_start_batch}).to_string()).map_err(|_| "node channel")?;
        fan.state.lock().map_err(|_| "fan state poisoned")?.nodes.push(NodeState {
            http_start_batch: options.http_start_batch, name: host.clone(), capacity: *capacity, inflight: 0, ready: false, alive: true, tx, stats: Value::Null });
        std::thread::spawn(move || {
            for line in rx { if writeln!(stdin, "{line}").is_err() { return; } }
        });
        let errors = Arc::new(Mutex::new(String::new()));
        let sink = errors.clone();
        std::thread::spawn(move || {
            for line in BufReader::new(stderr).lines().map_while(std::result::Result::ok).take(20) {
                if let Ok(mut sink) = sink.lock() { sink.push_str(&line); sink.push('\n'); }
            }
        });
        let (reader_fan, models) = (fan.clone(), model_tx.clone());
        std::thread::spawn(move || {
            let mut reason = "connection closed".to_string();
            for line in BufReader::new(stdout).lines() {
                let handled = line.map_err(|error| crate::err!("{error}")).and_then(|line| reader_fan.node_frame(index, &line, &models));
                if let Err(error) = handled { reason = error.to_string(); break; }
            }
            std::thread::sleep(Duration::from_millis(100)); // Lets stderr's last lines arrive.
            if let Ok(text) = errors.lock() && !text.is_empty() { reason = format!("{reason}: {}", text.trim()); }
            reader_fan.node_lost(index, &reason);
        });
        children.push(child);
    }

    // Wait for fan-in, or settle what is left at the deadline: no job may vanish.
    let deadline = Duration::from_secs(options.deadline);
    let mut shared = fan.state.lock().map_err(|_| "fan state poisoned")?;
    while shared.settled < shared.jobs.len() {
        let left = deadline.saturating_sub(fan.epoch.elapsed());
        if left.is_zero() && !shared.stopping {
            shared.stopping = true;
            fan.host.cancelled.store(true,Ordering::Release);
            while let Some(request) = shared.agent_calls.pop_front() {
                let reply = op_reply(request.call, Err("deadline passed".into()));
                let _ = shared.nodes[request.node].tx.send(reply);
            }
            for job in 0..shared.jobs.len() {
                fan.settle(&mut shared, job, None, None, Err("deadline passed".into()));
            }
            // Then wait for the journal thread to make them durable and count them.
        }
        let wait = left.clamp(Duration::from_millis(10), Duration::from_millis(500));
        let wait = fan.pace_agents(&mut shared).map_or(wait, |next| wait.min(next));
        shared = fan.changed.wait_timeout(shared, wait).map_err(|_| "fan state poisoned")?.0;
    }
    let elapsed_ms = fan.ms();
    shared.stopping = true;
    fan.host.cancelled.store(true,Ordering::Release);
    for node in &shared.nodes { let _ = node.tx.send(json!({"t":"shutdown"}).to_string()); }
    drop(shared);
    // Stats arrive after the workers stop; a deadline run may have to cut them off.
    let grace = Instant::now() + Duration::from_secs(10);
    loop {
        let quiet = fan.state.lock().map_err(|_| "fan state poisoned")?.nodes.iter().all(|node| !node.alive || !node.stats.is_null());
        if quiet || Instant::now() >= grace { break; }
        std::thread::sleep(Duration::from_millis(50));
    }
    for child in &mut children { let _ = child.kill(); let _ = child.wait(); }

    let shared = fan.state.lock().map_err(|_| "fan state poisoned")?;
    let records: Vec<Value> = shared.jobs.iter().map(|job| job.record.clone().unwrap_or(Value::Null)).collect();
    let mut results = std::fs::File::create(options.out.join("results.jsonl"))?;
    for record in &records { writeln!(results, "{record}")?; }
    let mut log = std::fs::File::create(options.out.join("model-calls.jsonl"))?;
    for call in &shared.model_log { writeln!(log, "{call}")?; }
    let passed = records.iter().filter(|record| record["ok"] == true).count();
    let total = records.len();

    // Fan-in sees every job, failures included, in input order.
    let reduce = script.get::<Option<mlua::Function>>("reduce")?;
    let mut report_error = None;
    if let Some(reduce) = reduce {
        match lua.to_value(&records).and_then(|value| reduce.call::<String>(value)) {
            Ok(text) => std::fs::write(options.out.join("report.md"), text)?,
            Err(error) => report_error = Some(error.to_string()),
        }
    }
    let (agent_usage,agent_successful_exits)={let usage=fan.host.agent_usage.lock().map_err(|_| "agent usage lock poisoned")?;(usage.report(),usage.successful_exits)};
    let summary = json!({"jobs":total,"added":total - initial,"resumed":resumed,"passed":passed,"failed":total - passed,"elapsed_ms":elapsed_ms,"model":options.model,"http_start_batch":options.http_start_batch,"agent_start_interval_ms":options.agent_start_interval.as_millis() as u64,
        "model_calls":shared.model_log.len(),"tokens":shared.model_log.iter().filter_map(|call| call["tokens"].as_u64()).fold(0u64, u64::saturating_add),
        "requests":shared.model_calls,
        "agent_usage_observed":agent_usage,"agent_successful_exits":agent_successful_exits,
        "usage_complete":!options.resume && !shared.agent_effect_intended
            && shared.model_log.iter().filter_map(|call| call["requests"].as_u64()).sum::<u64>() == shared.model_calls
            && shared.model_log.iter().all(|call| call["usage_complete"] == true),
        "report_error":report_error,
        "nodes":shared.nodes.iter().map(|node| json!({"name":node.name,"workers":node.capacity,"alive_at_end":node.alive,"stats":node.stats})).collect::<Vec<_>>()});
    std::fs::write(options.out.join("summary.json"), serde_json::to_vec_pretty(&summary)?)?;
    println!("{summary}");
    if passed != total || report_error.is_some() { bail!("{} of {total} jobs did not pass", total - passed); }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn rate_limits_are_retried_with_growing_waits_and_other_errors_are_not() {
        let limited = "model failed with status 429".to_string();
        assert_eq!(retry_after(0, Some(&limited)), Some(Duration::from_secs(2)));
        assert_eq!(retry_after(3, Some(&limited)), Some(Duration::from_secs(16)));
        assert_eq!(retry_after(4, Some(&limited)), None);
        assert_eq!(retry_after(0, Some(&"model failed with status 400".to_string())), None);
        assert_eq!(retry_after(1, Some(&"model request failed: io: No route to host (os error 65)".to_string())), Some(Duration::from_secs(4)));
        assert_eq!(retry_after(0, None), None);
    }
    #[test]
    fn schema_subset_catches_each_mismatch() {
        let schema = json!({"type":"object","required":["a"],"properties":{"a":{"type":"string","minLength":2,"maxLength":3},"b":{"type":"array","items":{"enum":[1]}}}});
        assert!(check(&schema, &json!({"a":"ab","b":[1]}), "o").is_ok());
        assert!(check(&schema, &json!({"b":[1]}), "o").unwrap_err().contains("o.a"));
        assert!(check(&schema, &json!({"a":"x"}), "o").is_err());
        assert!(check(&schema, &json!({"a":"xxxx"}), "o").is_err());
        assert!(check(&schema, &json!({"a":"ab","b":[2]}), "o").unwrap_err().contains("b[0]"));
        assert!(check(&schema, &json!([]), "o").is_err());
    }
}
