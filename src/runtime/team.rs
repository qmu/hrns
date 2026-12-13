//! Orchestrate team: the session's model hands tasks to configured members (Gemini through the
//! control broker, Claude Code, Codex or Antigravity), which run at once. Lua polls the run and
//! emits one `agent` event per change, so the terminal and Web show each member's progress.
use super::{HostContext, external, worktree_guard};
use crate::{
    config::TeamMember,
    error::Result,
    external_agents::{self, ModelOptions, Progress, Request},
};
use mlua::LuaSerdeExt;
use serde_json::{Value, json};
use std::{
    cell::RefCell,
    collections::{BTreeMap, BTreeSet, HashMap},
    rc::Rc,
    sync::{Arc, Mutex},
    time::{Duration, Instant},
};

const MAX_TASKS: usize = 8;
const HEARTBEAT: Duration = Duration::from_secs(3);

struct Slot {
    member: TeamMember,
    title: String,
    paths: Vec<String>,
    progress: Progress,
    result: Arc<Mutex<Option<Value>>>,
    shown: Option<(String, String, Instant)>,
}

struct Run {
    started: Instant,
    slots: Vec<Slot>,
    before: Option<BTreeMap<String, Value>>,
}

pub(super) fn register(ctx: &HostContext<'_>) -> Result<()> {
    let configured = if ctx.config.team.as_array().is_some_and(|team| !team.is_empty()) {
        ctx.config.team.clone()
    } else {
        crate::config::default_team()
    };
    let members = crate::config::team_members(&configured)?;
    let listed: Vec<Value> = members.iter().map(|m| json!({"name":m.name,"role":m.role,"harness":m.harness,
        "model":m.model,"effort":m.effort,"service_tier":m.service_tier})).collect();
    ctx.host.set("team_members", ctx.lua.create_function(move |lua, ()| lua.to_value(&listed))?)?;

    let runs: Rc<RefCell<HashMap<u64, Run>>> = Rc::default();
    let next = Rc::new(std::cell::Cell::new(1u64));
    let (w, owner, socket) = (ctx.workspace.clone(), ctx.owner.clone(), ctx.config.broker_socket.clone());
    let designer_model = ctx.config.designer_model.clone();
    let http_timeout = ctx.config.http_timeout_secs;
    let cancelled = ctx.cancelled;
    let started_runs = runs.clone();
    ctx.host.set("team_start", ctx.lua.create_function(move |lua, tasks: mlua::Value| {
        owner.check().map_err(external)?;
        let tasks: Vec<Value> = lua.from_value(tasks)?;
        let result = (|| -> Result<u64> {
            if tasks.is_empty() || tasks.len() > MAX_TASKS { bail!("team takes 1..{MAX_TASKS} tasks"); }
            if !started_runs.borrow().is_empty() { bail!("a team run is already in progress"); }
            let mut slots = Vec::new();
            let mut jobs = Vec::new();
            for task in &tasks {
                let name = task["member"].as_str().unwrap_or("");
                let member = members.iter().find(|m| m.name == name)
                    .ok_or_else(|| crate::err!("unknown team member {name:?}"))?.clone();
                let prompt = task["prompt"].as_str().unwrap_or("").trim().to_owned();
                if prompt.is_empty() || prompt.len() > external_agents::MAX_PROMPT { bail!("each task needs a prompt of at most 32 KiB"); }
                let paths: Vec<String> = task["paths"].as_array().into_iter().flatten()
                    .filter_map(|p| p.as_str().map(str::to_owned)).take(64).collect();
                if paths.iter().any(|p| p.is_empty() || std::path::Path::new(p).is_absolute() || p.split('/').any(|c| c == "..")) {
                    bail!("task paths are relative workspace paths");
                }
                let title = task["title"].as_str().map(|t| t.chars().take(80).collect())
                    .unwrap_or_else(|| prompt.lines().next().unwrap_or("").chars().take(80).collect());
                // Gemini reads only the files the task names; the CLIs read the workspace themselves.
                let mut files = Vec::new();
                if member.harness == "gemini" {
                    if member.model != designer_model {
                        bail!("member {name} uses {}, but the broker grants {designer_model}; set designer_model to match", member.model);
                    }
                    let mut remaining = 262144usize;
                    for path in task["context_paths"].as_array().into_iter().flatten().take(16) {
                        let path = path.as_str().unwrap_or("");
                        if path.is_empty() || std::path::Path::new(path).is_absolute() { bail!("expected relative workspace path"); }
                        let text = w.confined.read(path, remaining.min(65536).min(w.file_limit))?;
                        remaining = remaining.saturating_sub(text.len());
                        files.push(json!({"path":path,"text":text}));
                    }
                }
                let slot = Slot { member: member.clone(), title, paths: paths.clone(), progress: Progress::default(),
                    result: Arc::default(), shown: None };
                jobs.push((member, role_prompt(&slot.member.role, &prompt, &paths), files, slot.progress.clone(), slot.result.clone()));
                slots.push(slot);
            }
            let writes = slots.iter().any(|s| s.member.role == "implement");
            let before = if writes { Some(worktree_guard::implementation_snapshot(&w)?) } else { None };
            for (member, prompt, files, progress, slot) in jobs {
                let root = w.root.clone();
                let socket = socket.clone();
                std::thread::spawn(move || {
                    let started = Instant::now();
                    let mut result = run_task(&member, prompt, files, &root, socket.as_deref(), http_timeout, cancelled, &progress)
                        .unwrap_or_else(|e| json!({"status":"failed","reason":e.to_string()}));
                    if result["elapsed_ms"].is_null() { result["elapsed_ms"] = json!(started.elapsed().as_millis() as u64); }
                    if let Ok(mut slot) = slot.lock() { *slot = Some(result); }
                });
            }
            let id = next.get();
            next.set(id + 1);
            started_runs.borrow_mut().insert(id, Run { started: Instant::now(), slots, before });
            Ok(id)
        })();
        result.map_err(external)
    })?)?;

    let w = ctx.workspace.clone();
    let owner = ctx.owner.clone();
    ctx.host.set("team_poll", ctx.lua.create_function(move |lua, (id, wait_ms): (u64, Option<u64>)| {
        owner.check().map_err(external)?;
        let deadline = Instant::now() + Duration::from_millis(wait_ms.unwrap_or(1000).clamp(50, 3000));
        let mut runs = runs.borrow_mut();
        let run = runs.get_mut(&id).ok_or_else(|| external(crate::err!("no team run {id}")))?;
        let events = loop {
            let events = changes(id, run);
            if !events.is_empty() || Instant::now() >= deadline { break events; }
            std::thread::sleep(Duration::from_millis(100));
        };
        let done = run.slots.iter().all(|s| s.result.lock().map(|r| r.is_some()).unwrap_or(true));
        let mut reply = json!({"events":events,"done":done});
        if done {
            let run = runs.remove(&id).expect("run present");
            reply["results"] = json!(finish(&w, run));
        }
        lua.to_value(&reply)
    })?)?;
    Ok(())
}

fn role_prompt(role: &str, prompt: &str, paths: &[String]) -> String {
    match role {
        "plan" => format!("You are the planner of a team. Analyse the codebase for the goal below and write a design \
            and an implementation plan. Change nothing. Split the work into independent tasks that name the files each \
            one owns, so several implementers can work at the same time.\n\n{prompt}"),
        "review" => format!("You are the reviewer of a team. Review the material below against the codebase. Change \
            nothing. Name concrete problems with file and line, and say what you could not check. End with exactly one \
            line: VERDICT: PASS or VERDICT: FAIL.\n\n{prompt}"),
        _ => format!("You are one of several implementers working at the same time in this workspace. Implement only \
            this task.{} Others change other files meanwhile: do not revert, move or reformat what you did not write. \
            End by saying what you changed and what you checked.\n\n{prompt}",
            if paths.is_empty() { String::new() } else { format!(" Change only these paths: {}.", paths.join(", ")) }),
    }
}

#[allow(clippy::too_many_arguments)]
fn run_task(member: &TeamMember, prompt: String, files: Vec<Value>, root: &std::path::Path,
    socket: Option<&std::path::Path>, http_timeout: u64, cancelled: &'static std::sync::atomic::AtomicBool,
    progress: &Progress) -> Result<Value> {
    if member.harness == "gemini" {
        if let Ok(mut line) = progress.lock() { *line = "Gemini に依頼中".into(); }
        let socket = socket.ok_or_else(|| crate::err!("gemini members need the native control broker"))?;
        let reply = crate::responses::broker_complete_long(socket,
            &json!({"hrns_control":"designer","prompt":prompt,"files":files}), http_timeout.max(member.timeout_secs))?;
        let mut result = json!({"status":reply["status"],"answer":reply["text"].as_str().unwrap_or(""),
            "harness":"gemini"});
        for key in ["reason","usage","estimated_cost_usd"] { if !reply[key].is_null() { result[key] = reply[key].clone(); } }
        return Ok(result);
    }
    let Some(program) = external_agents::resolve(&member.harness) else {
        return Ok(json!({"status":"unavailable","reason":format!("{} missing", member.harness)}));
    };
    let options = ModelOptions { model: member.model.clone(), effort: member.effort.clone(),
        service_tier: if member.service_tier == "fast" { "priority".into() } else { member.service_tier.clone() } };
    external_agents::run_member(Request { harness: member.harness.clone(), program, prompt }, root,
        member.timeout_secs, cancelled, &options, member.role == "implement", progress)
}

fn status_of(slot: &Slot) -> (String, Option<Value>) {
    match slot.result.lock().ok().and_then(|r| r.clone()) {
        Some(result) => (result["status"].as_str().unwrap_or("failed").to_owned(), Some(result)),
        None => ("running".into(), None),
    }
}

/// One event per member whose status or newest line changed, or that has been quiet a while.
fn changes(id: u64, run: &mut Run) -> Vec<Value> {
    let mut events = Vec::new();
    for (index, slot) in run.slots.iter_mut().enumerate() {
        let (status, result) = status_of(slot);
        let line = slot.progress.lock().map(|l| l.clone()).unwrap_or_default();
        let due = match &slot.shown {
            None => true,
            Some((s, l, at)) => *s != status || *l != line || (status == "running" && at.elapsed() >= HEARTBEAT),
        };
        if !due { continue; }
        slot.shown = Some((status.clone(), line.clone(), Instant::now()));
        let m = &slot.member;
        let mut event = json!({"type":"agent","run":id,"index":index,"member":m.name,"role":m.role,
            "harness":m.harness,"model":m.model,"effort":m.effort,"service_tier":m.service_tier,"title":slot.title,
            "status":status,"line":line,"elapsed_ms":run.started.elapsed().as_millis() as u64});
        if let Some(result) = result {
            let answer: String = result["answer"].as_str().unwrap_or("").chars().take(4000).collect();
            event["answer"] = json!(answer);
            if m.role == "review" { event["verdict"] = json!(super::orchestrate::verdict(&result)); }
            for key in ["reason","tokens_used","elapsed_ms"] { if !result[key].is_null() { event[key] = result[key].clone(); } }
        }
        events.push(event);
    }
    events
}

fn finish(w: &crate::workspace::Workspace, run: Run) -> Vec<Value> {
    let changed: Option<std::result::Result<Vec<String>, String>> = run.before.as_ref().map(|before| {
        let after = worktree_guard::implementation_snapshot(w).map_err(|e| e.to_string())?;
        Ok(before.keys().chain(after.keys()).collect::<BTreeSet<_>>().into_iter()
            .filter(|p| before.get(*p) != after.get(*p)).cloned().collect())
    });
    let owned: BTreeSet<&str> = run.slots.iter().flat_map(|s| s.paths.iter().map(String::as_str)).collect();
    run.slots.iter().map(|slot| {
        let (_, result) = status_of(slot);
        let mut result = result.unwrap_or_else(|| json!({"status":"failed"}));
        result["member"] = json!(slot.member.name);
        result["role"] = json!(slot.member.role);
        result["harness"] = json!(slot.member.harness);
        result["model"] = json!(if slot.member.model.is_empty() { "harness default" } else { &slot.member.model });
        if slot.member.role == "review" { result["verdict"] = json!(super::orchestrate::verdict(&result)); }
        if slot.member.role == "implement" {
            match &changed {
                Some(Ok(paths)) => {
                    // Changes are seen for the workspace as a whole; each task lists what it owned.
                    result["workspace_changed_paths"] = json!(paths);
                    let stray: Vec<&String> = paths.iter().filter(|p| !owned.is_empty() && !owned.contains(p.as_str())).collect();
                    if !stray.is_empty() { result["changed_outside_owned_paths"] = json!(stray); }
                }
                Some(Err(e)) => result["inspection_error"] = json!(e),
                None => {}
            }
            result["owned_paths"] = json!(slot.paths);
        }
        result
    }).collect()
}
