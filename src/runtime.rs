#[cfg(feature = "full")]
mod mcp_skills_host;
use crate::error::Result;
use crate::error::Context;
mod children;
#[cfg(feature="full")]
pub(crate) mod command_catalog;
#[cfg(feature = "standard")]
mod worktree_guard;
#[cfg(feature = "standard")]
mod skills_host;
#[cfg(feature = "full")]
mod orchestrate;
#[cfg(feature = "full")]
mod team;
#[cfg(feature = "full")]
mod full;
#[cfg(feature = "full")]
pub(crate) use full::request_worker_answer;
#[cfg(feature = "full")]
use full::*;
#[cfg(feature = "full")]
pub(crate) use full::check_dispatch_claim;
use crate::{
    config::{Args, Config},
    forms::{self, HostServices, LoadAction, LoadCondition, ModuleRef, ModuleSource, Origin,
        ResolutionError, SessionPlan},
    provider::Provider,
    storage::{Storage, read_bounded},
    workspace::Workspace,
};
use mlua::{HookTriggers, Lua, LuaSerdeExt, StdLib, Table, VmState};
use serde_json::{Value, json};
use std::{
    cell::{Cell, RefCell},
    io::Write,
    rc::Rc,
    sync::atomic::{AtomicBool, Ordering},
};



pub const CORE_LUA: &str = include_str!("../lua/core.lua");

fn stream_text(pending:&mut Vec<u8>,bytes:&[u8]) -> String {
    pending.extend_from_slice(bytes);
    let mut hold=0;
    for n in 1..=pending.len().min(3) {
        if let Err(error)=std::str::from_utf8(&pending[pending.len()-n..])
            && error.valid_up_to()==0 && error.error_len().is_none() {hold=n;}
    }
    let ready=pending.len()-hold;
    let text=String::from_utf8_lossy(&pending[..ready]).into_owned();
    pending.drain(..ready);
    text
}

pub struct Runtime {
    lua: Lua,
    #[cfg(feature = "full")]
    mcp: std::sync::Arc<crate::mcp_client::McpConnectionManager>,
    #[cfg(feature = "full")]
    goal_storage: Rc<Storage>,
    #[cfg(feature = "full")]
    goal_modules: Vec<ModuleRef>,
    #[cfg(feature = "full")]
    goal_session: String,
    #[cfg(feature = "full")]
    goal_finish: Rc<RefCell<crate::goal::FinishReceipt>>,
    #[cfg(feature = "full")]
    goal_run_complete: Cell<bool>,
    effects: Rc<RefCell<Vec<Value>>>,
    outcome: Rc<RefCell<Option<Value>>>,
    broker_budget_stop: Rc<Cell<Option<&'static str>>>,
    session_stop: Rc<Cell<Option<&'static str>>>,
    provider: Rc<RefCell<Provider>>,
    cancelled: &'static AtomicBool,
    #[cfg(feature = "full")]
    dispatch_claim: Rc<DispatchContext>,
    #[cfg(feature="full")]
    deployed_tools:Option<Rc<crate::deployment_tools::Tools>>,
    #[cfg(feature="full")]
    deployment_ready:Rc<Cell<bool>>,
    #[cfg(feature="full")]
    deployment_snapshot:Option<crate::deployment_snapshot::Prepared>,
}


#[derive(Default)]
struct RuntimeStartup {
    pinned_mcp_root: Option<crate::confined::Confined>,
    #[cfg(feature = "full")]
    mcp: std::sync::Arc<crate::mcp_client::McpConnectionManager>,
    workspace_lock:Option<std::fs::File>,
    #[cfg(feature="full")]
    claim:Option<DispatchClaim>,
    #[cfg(feature="full")]
    command_cache: Option<crate::secret_broker::SharedCommandCache>,
}





fn start_effect(effects: &RefCell<Vec<Value>>, effect: Value) -> Result<usize> {
    let mut effects = effects.borrow_mut();
    if effects.len() >= crate::task::MAX_EFFECTS
        || serde_json::to_vec(&*effects)?.len() + serde_json::to_vec(&effect)?.len() + 512
            > 32 * 1024
    {
        bail!("effect evidence budget exhausted; no further operation started");
    }
    let index = effects.len();
    effects.push(effect);
    Ok(index)
}

fn external(e: impl std::fmt::Display) -> mlua::Error {
    mlua::Error::RuntimeError(e.to_string())
}

/// The dispatch-owner checks. They cannot fail outside Full, which has no dispatch claim.
#[derive(Clone)]
struct Owner {
    #[cfg(feature = "full")]
    claim: Rc<DispatchContext>,
    #[cfg(feature = "full")]
    ready: Rc<Cell<bool>>,
}

impl Owner {
    #[cfg(feature = "full")]
    fn check(&self) -> Result<()> { check_dispatch_context(&self.claim) }
    #[cfg(not(feature = "full"))]
    fn check(&self) -> Result<()> { Ok(()) }
    #[cfg(feature = "full")]
    fn check_ready(&self) -> Result<()> { check_deployment_ready(&self.ready) }
    #[cfg(not(feature = "full"))]
    fn check_ready(&self) -> Result<()> { Ok(()) }
}

/// Shared handles for the host registration functions; each closure clones what it keeps.
struct HostContext<'a> {
    lua: &'a Lua,
    host: &'a Table,
    args: &'a Args,
    config: &'a Config,
    workspace: &'a Rc<Workspace>,
    storage: &'a Rc<Storage>,
    effects: &'a Rc<RefCell<Vec<Value>>>,
    outcome: &'a Rc<RefCell<Option<Value>>>,
    broker_budget_stop: &'a Rc<Cell<Option<&'static str>>>,
    session_stop: &'a Rc<Cell<Option<&'static str>>>,
    #[cfg(feature = "full")]
    goal_finish: &'a Rc<RefCell<crate::goal::FinishReceipt>>,
    provider: &'a Rc<RefCell<Provider>>,
    owner: &'a Owner,
    cancelled: &'static AtomicBool,
    child: bool,
    #[cfg(feature = "full")]
    deployed_tools: &'a Option<Rc<crate::deployment_tools::Tools>>,
}

/// What `exec` needs beyond the shared handles in Full.
#[cfg(feature = "full")]
struct ExecServices {
    tool_image: Option<String>,
    broker: Option<Rc<RefCell<crate::secret_broker::Broker>>>,
    journal: Option<Rc<crate::execution_journal::Journal>>,
}

fn check_controller_sockets(config: &Config, root: &std::path::Path) -> Result<()> {
    for socket in [&config.executor_socket, &config.broker_socket]
        .into_iter()
        .flatten()
    {
        use std::os::unix::fs::MetadataExt;
        let parent = socket
            .parent()
            .ok_or_else(|| crate::err!("socket must have a parent directory"))?
            .canonicalize()?;
        if parent.starts_with(root) {
            bail!("controller sockets must be outside the workspace");
        }
        let metadata = parent.metadata()?;
        if metadata.uid() != unsafe { libc::geteuid() } || metadata.mode() & 0o077 != 0 {
            bail!("controller sockets require a private directory owned by this user");
        }
        if std::fs::symlink_metadata(socket).is_ok_and(|m| m.file_type().is_symlink()) {
            bail!("controller socket must not be a symlink");
        }
    }
    Ok(())
}

/// A sandboxed Lua state with its budget hook. Returns the instruction counter and live-stage ceiling.
fn new_lua(config: &Config, cancelled: &'static AtomicBool, #[cfg(feature = "full")] dispatch_claim: &Rc<DispatchContext>)
    -> Result<(Lua, Rc<Cell<u64>>, Rc<Cell<Option<u64>>>)> {
    let lua = Lua::new_with(
        StdLib::TABLE | StdLib::STRING | StdLib::MATH | StdLib::UTF8 | StdLib::COROUTINE,
        Default::default(),
    )
    .map_err(external)?;
    lua.set_memory_limit(config.lua_memory_bytes)
        .map_err(external)?;
    let instructions = Rc::new(Cell::new(0_u64));
    let initialization_ceiling = Rc::new(Cell::new(None::<u64>));
    let stage_ceiling = initialization_ceiling.clone();
    let count = instructions.clone();
    let cancel = cancelled;
    let limit = config.lua_instructions;
    #[cfg(feature="full")]
    let integrity=dispatch_claim.clone();
    lua.set_hook(
        HookTriggers::new().every_nth_instruction(10_000),
        move |_, _| {
            count.set(count.get().saturating_add(10_000));
            #[cfg(feature="full")]
            if integrity.invalid.get() {return Err(external("deployment binding invalidated for this invocation"));}
            if cancel.load(Ordering::Relaxed) {
                return Err(external("cancelled"));
            }
            if count.get() > limit {
                return Err(external("Lua instruction budget exhausted"));
            }
            if stage_ceiling.get().is_some_and(|limit| count.get() > limit) {
                return Err(external("live initializer instruction budget exhausted"));
            }
            Ok(VmState::Continue)
        },
    )
    .map_err(external)?;
    // Only explicit text plugins, no loadfile/dofile, binary chunks, OS or native modules.
    for key in ["dofile", "loadfile", "load", "collectgarbage"] {
        lua.globals().set(key, mlua::Value::Nil).map_err(external)?;
    }
    Ok((lua, instructions, initialization_ceiling))
}

fn register_config_values(ctx: &HostContext<'_>) -> Result<()> {
    let HostContext { lua, host, args, config, .. } = *ctx;
    let remote_targets: Vec<String> = config.ssh.as_object().map(|m| m.keys().cloned().collect()).unwrap_or_default();
    host.set("remote_targets", lua.to_value(&remote_targets).map_err(external)?).map_err(external)?;
    host.set("config", lua.to_value(&config.to_json()).map_err(external)?)
        .map_err(external)?;
    host.set("read_only", args.read_only).map_err(external)?;
    host.set("allow_exec", args.allow_exec && !args.read_only)
        .map_err(external)?;
    let authority=json!({"access":args.access.as_str(),"write":!args.read_only,
        "exec":args.allow_exec && !args.read_only,"interactive":false});
    host.set("authority",lua.create_function(move |lua,()|lua.to_value(&authority))
        .map_err(external)?).map_err(external)?;
    Ok(())
}

fn register_mode_values(ctx: &HostContext<'_>, tool_image_present: bool) -> Result<()> {
    let HostContext { host, args, config, child, .. } = *ctx;
    // Deprecated compatibility fields for external Lua plugins.
    host.set("preset", args.preset.clone()).map_err(external)?;
    host.set("profile", crate::config::PROFILE).map_err(external)?;
    host.set("workspace_root", args.root.canonicalize()?.to_string_lossy().to_string()).map_err(external)?;
    host.set("root", args.root.canonicalize()?.to_string_lossy().to_string()).map_err(external)?;
    host.set("os", std::env::consts::OS).map_err(external)?;
    #[cfg(feature = "standard")]
    host.set("extensions", args.selected_extensions()).map_err(external)?;
    #[cfg(feature = "standard")]
    if args.skills_enabled(config) {
        skills_host::register(ctx.lua, host, args, config)?;
    }
    host.set("core_exec_schema", args.core_preserve_exec_schema).map_err(external)?;
    // Deprecated alongside host.preset. Built-ins use the resolved turn policies.
    host.set("coding_agent", args.preset != "minimum").map_err(external)?;
    // `read` on an image returns a marker the provider turns into the image itself (Full, a root
    // run, and a route whose tool results can carry images). The marker holds a per-process secret
    // so text from a page or a file cannot make hrns send an image the model never read.
    #[cfg(all(feature = "full", feature = "http"))]
    if !child && (config.parent_stdio || config.broker_stdio || config.broker_socket.is_some()) {
        let nonce = crate::prompt_images::nonce();
        host.set("attach_images", nonce)?;
        let workspace = ctx.workspace.clone();
        host.set("read_image_marker", ctx.lua.create_function(move |_, path: String| {
            workspace.confined.sha256_receipt(&path, workspace.file_limit, workspace.cancelled)
                .map_err(external)?;
            Ok(format!("Image {path} is attached to this result.\n[[hrns-image:{nonce}:{path}]]"))
        })?)?;
    }
    host.set("task_mode", child).map_err(external)?;

    host.set(
        "external_exec",
        config.executor_stdio || config.executor_socket.is_some(),
    )
    .map_err(external)?;
    host.set("delegate_exec_available", args.allow_exec && !args.read_only
        && (config.executor_stdio || config.executor_socket.is_some() || tool_image_present))
        .map_err(external)?;
    host.set("session", args.session.clone())
        .map_err(external)?;
    let tui_ask_worker=args.tui_ask_worker;
    host.set("ask", ctx.lua.create_function(move |_, request: mlua::Table| {
        let command: String = request.get("command")?;
        let reason: String = request.get("reason")?;
        let allow_session: bool = request.get("allow_session").unwrap_or(false);
        if command.is_empty() || command.len() > 8192 || reason.len() > 4096 {
            return Err(external("invalid ask request"));
        }
        #[cfg(feature = "full")]
        { if tui_ask_worker {full::request_tui_ask(&command, &reason, allow_session).map_err(external)}
            else {Ok("unavailable".to_owned())}}
        #[cfg(not(feature = "full"))]
        { let _=tui_ask_worker; Ok("unavailable".to_owned()) }
    }).map_err(external)?).map_err(external)?;
    // Notes the person adds in its own TUI or Web while this worker runs (lua/steer.lua).
    #[cfg(feature = "full")]
    if tui_ask_worker && !child {
        let (root, session) = (args.root.clone(), args.session.clone());
        host.set("take_notes", ctx.lua.create_function(move |_, ()| {
            Ok(crate::steer::take(&root, &session).unwrap_or_default())
        }).map_err(external)?).map_err(external)?;
    }
    Ok(())
}

fn register_json(ctx: &HostContext<'_>) -> Result<()> {
    let HostContext { lua, host, config, .. } = *ctx;
    let json_limit=config.file_bytes.max(config.context_bytes+65536).saturating_mul(2).min(crate::lua_json::MAX_BYTES);
    host.set(
        "json_encode",
        lua.create_function(move |lua, v: mlua::Value| {
            let value=crate::lua_json::snapshot(lua,v,json_limit).map_err(external)?;
            serde_json::to_string(&value).map_err(external)
        })
        .map_err(external)?,
    )
    .map_err(external)?;
    host.set(
        "json_decode",
        lua.create_function(move |lua, s: mlua::LuaString| {
            let value=crate::lua_json::decode(s.as_bytes().as_ref(),json_limit).map_err(external)?;
            lua.to_value(&value)
        })
        .map_err(external)?,
    )
    .map_err(external)?;
    host.set(
        "array",
        lua.create_function(|lua, t: Table| {
            t.set_metatable(Some(lua.array_metatable()))?;
            Ok(t)
        })
        .map_err(external)?,
    )
    .map_err(external)?;
    Ok(())
}

fn register_read(ctx: &HostContext<'_>) -> Result<()> {
    let HostContext { lua, host, workspace, .. } = *ctx;
    let w = workspace.clone();
    host.set(
        "read",
        lua.create_function(move |_, path: String| w.read(&path).map_err(external))
            .map_err(external)?,
    )
    .map_err(external)?;
    Ok(())
}

/// Workspace files: digests, paged reads, search, write, trial and listing.
fn register_files(ctx: &HostContext<'_>) -> Result<()> {
    let HostContext { lua, host, config, workspace, effects, owner, child, .. } = *ctx;
    let evidence = effects.clone();
    crate::turn_input::register_user_text(lua, host)?;
    #[cfg(feature = "standard")]
    {
        host.set("text_sha256",lua.create_function(|_,text:String| {
            use sha2::{Digest,Sha256};
            if text.len()>524288 {return Err(external("text digest exceeds 512 KiB"));}
            Ok(format!("{:x}",Sha256::digest(text.as_bytes())))
        }).map_err(external)?).map_err(external)?;
        let w = workspace.clone();
        // A larger limit (up to 64 MiB) is for build outputs such as test executables, which
        // are hashed, never loaded: a Linux `rustc --test` binary is about 7 MB.
        host.set("file_receipt", lua.create_function(move |lua, (path, allow_missing, limit): (String, Option<bool>, Option<usize>)| {
            let limit = limit.map_or(w.file_limit, |n| n.clamp(w.file_limit, 64 * 1024 * 1024));
            match w.confined.sha256_receipt(&path, limit, w.cancelled) {
                Ok((bytes, sha256))=>lua.to_value(&json!({"path":path,"bytes":bytes,"sha256":sha256})),
                Err(error) if allow_missing==Some(true) && error.downcast_ref::<std::io::Error>()
                    .is_some_and(|error|error.kind()==std::io::ErrorKind::NotFound)=>
                    lua.to_value(&json!({"path":path,"missing":true})),
                Err(error)=>Err(external(error)),
            }
        }).map_err(external)?).map_err(external)?;
        let w = workspace.clone();
        host.set("lua_syntax",lua.create_function(move |lua,path:String| {
            let source=w.confined.read(&path,w.file_limit).map_err(external)?;
            lua.load(&source).set_name(&path).set_mode(mlua::chunk::ChunkMode::Text)
                .into_function().map_err(external)?;
            use sha2::{Digest,Sha256};
            lua.to_value(&json!({"path":path,"bytes":source.len(),
                "sha256":format!("{:x}",Sha256::digest(source.as_bytes())),"syntax":"valid"}))
        }).map_err(external)?).map_err(external)?;
    }
    let w = workspace.clone();
    let page_limit = config.tool_output_bytes.saturating_sub(128).min(65536);
    host.set(
        "read_page",
        lua.create_function(move |lua, (path, offset, limit): (String, u64, usize)| {
            if limit > page_limit { return Err(external("page exceeds output allocation")); }
            let page = w.confined.text_page(&path, offset, limit, w.file_limit, w.cancelled).map_err(external)?;
            let next = page.byte_offset + page.content.len() as u64;
            lua.to_value(&json!({"content":page.content,"byte_offset":page.byte_offset,
                "next_byte_offset":next,"file_bytes":page.file_bytes,"eof":next == page.file_bytes,
                "bytes_read":page.bytes_read}))
        }).map_err(external)?,
    ).map_err(external)?;
    let w = workspace.clone();
    let line_limit = config.tool_output_bytes.saturating_sub(128);
    host.set(
        "read_lines",
        lua.create_function(
            move |lua, (path, first, last, allocation): (String, u64, Option<u64>, Option<usize>)| {
                let allocation = allocation.unwrap_or(line_limit);
                if allocation < 128 || allocation > line_limit {
                    return Err(external("line read exceeds output allocation"));
                }
                let lines = w
                    .confined
                    .text_lines(
                        &path,
                        first,
                        last.unwrap_or(u64::MAX),
                        allocation,
                        w.file_limit,
                        w.cancelled,
                    )
                    .map_err(external)?;
                lua.to_value(
                    &json!({"content":lines.content,"page_offset":lines.page_offset,
                "next_line":lines.next_line,
                "bytes_read":lines.bytes_read}),
                )
            },
        )
        .map_err(external)?,
    )
    .map_err(external)?;
    let w = workspace.clone();
    let search_limit = config.tool_output_bytes;
    host.set(
        "search_file",
        lua.create_function(move |lua, (path, query, limit, case_sensitive): (String, String, usize, Option<bool>)| {
            if limit > search_limit { return Err(external("search exceeds output allocation")); }
            let found = w.confined.search_text(&path, &query, case_sensitive.unwrap_or(true), limit, w.file_limit, w.cancelled).map_err(external)?;
            let matches: Vec<Value> = found.matches.into_iter().map(|(line,text)| json!({"line":line,"text":text})).collect();
            lua.to_value(&json!({"matches":matches,"truncated":found.truncated,"bytes_read":found.bytes_read}))
        }).map_err(external)?,
    ).map_err(external)?;
    let w = workspace.clone();
    let write_claim = owner.clone();
    host.set(
        "write",
        lua.create_function(move |_, (path, text, expected, options):
            (String, String, Option<String>, Option<mlua::Table>)| {
            write_claim.check().map_err(external)?;
            if let Some(options)=options {
                let scope:String=options.get("scope")?;
                if scope!="workspace" {return Err(external("unsupported write scope"));}
                w.check_workspace_scope(&path).map_err(external)?;
            }
            if let Some(expected) = expected {
                #[cfg(feature = "full")]
                w.check_write_guard(&path, &expected).map_err(external)?;
                #[cfg(not(feature = "full"))]
                {
                    let _ = expected;
                    return Err(external("write guard requires Full"));
                }
            }
            if !child {
                // The earlier text is read first and recorded once the write succeeded, so `hrns undo`
                // can put it back and a failed write leaves no record.
                #[cfg(feature = "full")]
                let before = w.confined.environment().is_none().then(|| match w.confined.read(&path, w.file_limit) {
                    Ok(text) => Ok(Some(text)),
                    Err(e) if e.downcast_ref::<std::io::Error>()
                        .is_some_and(|e| e.kind() == std::io::ErrorKind::NotFound) => Ok(None),
                    Err(_) => Err(()),
                });
                w.write(&path, &text).map_err(external)?;
                #[cfg(feature = "full")]
                if let Some(before) = before
                    && let Err(error) = crate::undo::record(&w.root, &path, before, &text) {
                    // The write happened; a missing undo record is reported, not turned into a failed write.
                    eprintln!("hrns: undo record not kept for {path}: {error}");
                }
                write_claim.check().map_err(external)?;
                return Ok(());
            }
            let before = w.read(&path);
            let changed = match &before {
                Ok(before) => json!(before != &text),
                Err(e)
                    if e.downcast_ref::<std::io::Error>()
                        .is_some_and(|e| e.kind() == std::io::ErrorKind::NotFound) =>
                {
                    json!(true)
                }
                Err(_) => Value::Null,
            };
            let index = start_effect(
                &evidence,
                json!({"kind":"write", "path":path,
                "outcome":"unknown", "changed":null, "bytes":text.len()}),
            )
            .map_err(external)?;
            w.write(&path, &text).map_err(external)?;
            write_claim.check().map_err(external)?;
            let mut effects = evidence.borrow_mut();
            effects[index]["outcome"] = json!("applied");
            effects[index]["changed"] = changed;
            Ok(())
        })
        .map_err(external)?,
    )
    .map_err(external)?;
    let described = workspace.confined.environment().map(|environment| environment.description.clone());
    host.set(
        "environment",
        // Facts about where files and commands live, as the environment reported them; nil when local.
        lua.create_function(move |lua, ()| match &described { Some(value) => lua.to_value(value), None => Ok(mlua::Value::Nil) })
            .map_err(external)?,
    ).map_err(external)?;
    let w = workspace.clone();
    host.set(
        "try_extension",
        lua.create_function(
            move |lua, (path, budgets, fixture): (String, Vec<usize>, Option<Table>)| {
                let files = match fixture {
                    Some(table) => {
                        crate::lua_json::snapshot(lua,mlua::Value::Table(table.clone()),crate::lua_json::MAX_BYTES).map_err(external)?;
                        Some(table
                            .sequence_values::<Table>()
                            .map(|entry| {
                                let entry = entry?;
                                Ok((
                                    entry.get("path")?,
                                    entry.get("content")?,
                                    entry.get::<Option<usize>>("count")?,
                                ))
                            })
                            .collect::<mlua::Result<Vec<(String, String, Option<usize>)>>>()?)
                    },
                    None => None,
                };
                lua.to_value(
                    &crate::trial::trial(&w, &path, &budgets, files).map_err(external)?,
                )
            },
        )
        .map_err(external)?,
    )
    .map_err(external)?;
    let w = workspace.clone();
    host.set(
        "files",
        lua.create_function(move |lua, path: String| {
            lua.to_value(&w.files(&path).map_err(external)?)
        })
        .map_err(external)?,
    )
    .map_err(external)?;
    Ok(())
}

fn register_exec(ctx: &HostContext<'_>, #[cfg(feature = "full")] services: ExecServices) -> Result<()> {
    let HostContext { lua, host, args, workspace, effects, owner, child, .. } = *ctx;
    #[cfg(feature = "full")]
    let browser_policy = ctx.config.docker.clone();
    #[cfg(feature = "full")]
    let ExecServices { tool_image: native_tool_image, broker, journal: browser_journal } = services;
    #[cfg(feature = "full")]
    if !child && ctx.config.computer_enabled(args)
        && let (Some(broker),Some(journal))=(broker.clone(),browser_journal.clone()) {
        let config=ctx.config.clone();
        let w=workspace.clone();
        let claim=owner.clone();
        host.set("operate_browser",lua.create_function(move |lua,input:String| {
            let result=crate::browser::operate(&config,&w,&mut broker.borrow_mut(),&journal,input,&||claim.check())
                .unwrap_or_else(|e|json!({"status":"failed","reason":e.to_string(),"verified":false}));
            lua.to_value(&result)
        })?)?;
    }
    let stream_output = args.json && !child;
    let native_executor_stream = stream_output && args.preset == "full";
    let stream_session = args.session.clone();
    let parent_access = args.access;
    let w = workspace.clone();
    let evidence = effects.clone();
    let exec_claim = owner.clone();
    host.set(
        "exec",
        lua.create_function(move |lua, (argv, options): (mlua::Value, Option<mlua::Value>)| {
            exec_claim.check().map_err(external)?;
            let argv=crate::lua_json::strings(lua,argv,128,32768).map_err(external)?;
            let (timeout,access)=match options {
                None | Some(mlua::Value::Nil)=>(None,parent_access),
                Some(mlua::Value::Integer(value)) if value>=0 =>(Some(value as u64),parent_access),
                Some(mlua::Value::Table(table)) => {
                    let timeout=table.get::<Option<u64>>("timeout_secs")?;
                    let access=match table.get::<Option<String>>("access")? {
                        Some(value)=>crate::config::Access::parse(&value).map_err(external)?,
                        None=>parent_access,
                    };
                    (timeout,access)
                }
                _=>return Err(external(crate::err!("exec options must be seconds or {{timeout_secs, access}}"))),
            };
            if access>parent_access {
                return Err(external(crate::err!("requested command access is unavailable; choose the current level or hermetic")));
            }
            let index = if child {
                Some(
                    start_effect(
                        &evidence,
                        json!({"kind":"exec",
                "outcome":"unknown", "exit_code":null, "timed_out":null,
                "truncated":null, "file_effects":"not_observed"}),
                    )
                    .map_err(external)?,
                )
            } else {
                None
            };
            let mut preview_remaining=16 * 1024usize;
            let mut preview_limited=false;
            let mut stdout_pending=Vec::new();
            let mut stderr_pending=Vec::new();
            let mut on_output=|stream:&str,bytes:&[u8]| -> Result<()> {
                if !stream_output {return Ok(());}
                let pending=if stream=="stdout" {&mut stdout_pending} else {&mut stderr_pending};
                let decoded=stream_text(pending,bytes);
                let mut exceeded=false;
                let mut offset=0;
                while offset<decoded.len() {
                    if preview_remaining==0 {exceeded=true;break;}
                    let mut end=(offset+1024).min(decoded.len());
                    while !decoded.is_char_boundary(end) {end-=1;}
                    let chunk=&decoded[offset..end];
                    let mut take=chunk.len().min(preview_remaining);
                    while !chunk.is_char_boundary(take) {take-=1;}
                    if take<chunk.len() {exceeded=true;}
                    if take==0 {break;}
                    let event=json!({"session":stream_session,"event":{"type":"tool_output",
                        "stream":stream,"text":&chunk[..take]}});
                    let mut stdout=std::io::stdout().lock();
                    writeln!(stdout,"{event}")?;
                    stdout.flush()?;
                    preview_remaining-=take;
                    offset=end;
                    if exceeded {break;}
                }
                if exceeded && !preview_limited {
                    preview_limited=true;
                    let event=json!({"session":stream_session,"event":{"type":"tool_output_limit"}});
                    let mut stdout=std::io::stdout().lock();
                    writeln!(stdout,"{event}")?;
                    stdout.flush()?;
                }
                Ok(())
            };
            // A small local workspace is listed before and after, so undo can name what the command changed.
            #[cfg(feature = "full")]
            let listed = (!child && w.confined.environment().is_none()).then(|| crate::undo::snapshot(&w.root)).flatten()
                .map(|listing| { let kept = crate::undo::texts(&w.root, &listing); (listing, kept) });
            #[cfg(feature = "full")]
            if access!=w.access && (broker.is_some() || native_tool_image.is_some()) {
                return Err(external(crate::err!("narrower command access is unavailable for this executor")));
            }
            #[cfg(feature = "full")]
            let result = if let Some(broker) = &broker && argv.first().is_some_and(|s| s == "hrns-browser") {
                let check_owner=||exec_claim.check();
                crate::browser::execute(&browser_policy,&w,&mut broker.borrow_mut(),browser_journal.as_deref().context("browser executor journal missing").map_err(external)?,&argv,crate::browser::RunControl{
                    timeout:timeout.unwrap_or(w.timeout_secs),output_limit:w.output_limit.min(65536),check_owner:&check_owner})
            } else if let Some(broker) = &broker && argv.first().is_some_and(|s| s == "hrns-broker") {
                broker.borrow_mut().execute(&w, &argv, timeout.unwrap_or(w.timeout_secs), w.output_limit.min(65536),&||exec_claim.check())
            } else if let Some(image)=&native_tool_image {
                crate::docker_executor::execute_with_owner(&browser_policy,image,&w,argv,timeout.unwrap_or(w.timeout_secs),
                    w.output_limit.min(65536),browser_journal.as_deref().context("native MCP executor journal missing").map_err(external)?,&mut on_output,&||exec_claim.check())
            } else if native_executor_stream && w.executor_socket.is_some() {
                w.exec_with_external_output(argv,timeout,&mut on_output)
            } else { w.exec_with_access(argv, timeout, access, &mut on_output) }.map_err(external)?;
            #[cfg(feature = "full")]
            if let Some((before, kept)) = &listed { let _ = crate::undo::note_command(&w.root, before, kept.as_ref()); }
            #[cfg(not(feature = "full"))]
            let result = if native_executor_stream && w.executor_socket.is_some() {
                w.exec_with_external_output(argv,timeout,&mut on_output)
            } else {w.exec_with_access(argv,timeout,access,&mut on_output)}.map_err(external)?;
            // A short command may return between cancellation monitor polls.
            // Its effects remain uncertain if ownership changed in flight.
            exec_claim.check().map_err(external)?;
            if let Some(index) = index {
                let mut effects = evidence.borrow_mut();
                effects[index]["outcome"] = json!("returned");
                for key in ["exit_code", "timed_out", "truncated"] {
                    effects[index][key] = result[key].clone();
                }
            }
            lua.to_value(&result)
        })
        .map_err(external)?,
    )
    .map_err(external)?;
    Ok(())
}

/// host.exec_start(argv, options) -> id or nil, host.exec_finish(id) -> the host.exec result.
/// Lets one model response's independent commands run at once. nil means "use host.exec":
/// only the plain Full route can start several; every other route stays one at a time.
fn register_parallel_exec(ctx: &HostContext<'_>, #[cfg(feature = "full")] special_routes: bool) -> Result<()> {
    let HostContext { lua, host, args, workspace, effects, owner, child, .. } = *ctx;
    #[cfg(not(feature = "full"))]
    let special_routes = false;
    let parent_access = args.access;
    let running: std::rc::Rc<std::cell::RefCell<std::collections::HashMap<u64,(crate::workspace::PendingExec,Option<usize>)>>> =
        Default::default();
    let next = std::rc::Rc::new(std::cell::Cell::new(1u64));
    let (w, evidence, claim, table) = (workspace.clone(), effects.clone(), owner.clone(), running.clone());
    host.set("exec_start", lua.create_function(move |lua, (argv, options): (mlua::Value, Option<mlua::Value>)| {
        claim.check().map_err(external)?;
        if special_routes { return Ok(mlua::Value::Nil); }
        let argv=crate::lua_json::strings(lua,argv,128,32768).map_err(external)?;
        if argv.first().is_some_and(|s| s == "hrns-browser" || s == "hrns-broker") { return Ok(mlua::Value::Nil); }
        let (timeout,access)=match options {
            None | Some(mlua::Value::Nil)=>(None,parent_access),
            Some(mlua::Value::Integer(value)) if value>=0 =>(Some(value as u64),parent_access),
            Some(mlua::Value::Table(table)) => {
                let timeout=table.get::<Option<u64>>("timeout_secs")?;
                let access=match table.get::<Option<String>>("access")? {
                    Some(value)=>crate::config::Access::parse(&value).map_err(external)?,
                    None=>parent_access,
                };
                (timeout,access)
            }
            _=>return Err(external(crate::err!("exec options must be seconds or {{timeout_secs, access}}"))),
        };
        if access>parent_access {
            return Err(external(crate::err!("requested command access is unavailable; choose the current level or hermetic")));
        }
        let Some(started)=w.exec_start(argv,timeout,access).map_err(external)? else { return Ok(mlua::Value::Nil) };
        let index = if child {
            Some(start_effect(&evidence, json!({"kind":"exec","outcome":"unknown","exit_code":null,
                "timed_out":null,"truncated":null,"file_effects":"not_observed"})).map_err(external)?)
        } else { None };
        let id=next.get(); next.set(id+1);
        table.borrow_mut().insert(id,(started,index));
        Ok(mlua::Value::Integer(id as i64))
    }).map_err(external)?).map_err(external)?;
    let (w, evidence, claim) = (workspace.clone(), effects.clone(), owner.clone());
    host.set("exec_finish", lua.create_function(move |lua, id: u64| {
        let (started,index)=running.borrow_mut().remove(&id)
            .ok_or_else(|| external(crate::err!("unknown or finished command")))?;
        let result=w.exec_finish(started,&mut |_,_| Ok(())).map_err(external)?;
        claim.check().map_err(external)?;
        if let Some(index) = index {
            let mut effects = evidence.borrow_mut();
            effects[index]["outcome"] = json!("returned");
            for key in ["exit_code", "timed_out", "truncated"] { effects[index][key] = result[key].clone(); }
        }
        lua.to_value(&result)
    }).map_err(external)?).map_err(external)?;
    Ok(())
}

fn register_delegate(ctx: &HostContext<'_>, mut supervisor: crate::supervisor::Supervisor) -> Result<()> {
    let HostContext { lua, host, effects, owner, child, .. } = *ctx;
        let evidence = effects.clone();
        let delegate_claim = owner.clone();
        host.set("delegate", lua.create_function_mut(move |lua, (value, scope, deployment): (mlua::Value, Option<mlua::Value>, Option<mlua::Value>)| {
            delegate_claim.check().map_err(external)?;
            let envelope: Value = crate::lua_json::snapshot(lua,value,crate::lua_json::MAX_BYTES).map_err(external)?;
            let scope: Option<Value> = scope.map(|v|crate::lua_json::snapshot(lua,v,crate::lua_json::MAX_BYTES).map_err(external)).transpose()?;
            let deployment: Option<Value> = deployment.map(|v|crate::lua_json::snapshot(lua,v,crate::lua_json::MAX_BYTES).map_err(external)).transpose()?;
            let index = if child {
                Some(start_effect(&evidence, json!({"kind":"exec","outcome":"unknown",
                    "exit_code":null,"timed_out":null,"truncated":null,"file_effects":"not_observed"}))
                    .map_err(external)?)
            } else { None };
            let result = if let Some(deployment) = deployment {
                #[cfg(feature = "full")]
                { supervisor.run_deployed(envelope, scope, deployment).map_err(external)? }
                #[cfg(not(feature = "full"))]
                { let _ = (scope, deployment); return Err(mlua::Error::external("child deployment requires Full")); }
            } else if let Some(scope) = scope {
                #[cfg(feature = "full")]
                { supervisor.run_scoped(envelope, scope).map_err(external)? }
                #[cfg(not(feature = "full"))]
                { let _ = scope; return Err(mlua::Error::external("scoped delegation requires Full")); }
            } else { supervisor.run(envelope).map_err(external)? };
            delegate_claim.check().map_err(external)?;
            if let Some(index) = index {
                let mut effects = evidence.borrow_mut();
                effects[index]["outcome"] = json!("returned");
                effects[index]["exit_code"] = result["exit_code"].clone();
                effects[index]["timed_out"] = json!(false);
                effects[index]["truncated"] = json!(false);
            }
            lua.to_value(&result)
        }).map_err(external)?).map_err(external)?;
    Ok(())
}

/// Claude Code and Codex as read-only parallel children. Only a parent the user started
/// with `--access full` may use them: the CLIs read the user's HOME and network, which
/// is wider than any confined level, and a child never gets wider authority than its parent.
#[cfg(feature = "full")]
fn register_external_agents(ctx: &HostContext<'_>) -> Result<()> {
    let HostContext { lua, host, args, owner, child, .. } = *ctx;
    if child || args.access != crate::config::Access::Full || !args.selected_extensions().contains(&"external_agents") {
        return Ok(());
    }
    let root = args.root.canonicalize()?;
    let claim = owner.clone();
    host.set("external_agents", lua.create_function(move |lua, (value, timeout): (mlua::Value, Option<u64>)| {
        claim.check().map_err(external)?;
        let value: Value = crate::lua_json::snapshot(lua, value, crate::lua_json::MAX_BYTES).map_err(external)?;
        let rows = value.as_array().filter(|rows| (1..=4).contains(&rows.len()))
            .ok_or_else(|| external("external_agents takes 1 to 4 requests"))?;
        let mut requests = Vec::new();
        for row in rows {
            let harness = row["harness"].as_str().filter(|h| crate::external_agents::HARNESSES.contains(h))
                .ok_or_else(|| external("harness must be claude or codex"))?;
            let prompt = row["prompt"].as_str().filter(|p| !p.trim().is_empty() && p.len() <= crate::external_agents::MAX_PROMPT)
                .ok_or_else(|| external("prompt must be non-empty and at most 32 KiB"))?;
            let Some(program) = crate::external_agents::resolve(harness) else {
                requests.push(Err(harness.to_owned()));
                continue;
            };
            requests.push(Ok(crate::external_agents::Request { harness: harness.into(), program, prompt: prompt.into() }));
        }
        let runnable: Vec<_> = requests.iter().filter_map(|r| r.as_ref().ok())
            .map(|r| crate::external_agents::Request { harness: r.harness.clone(), program: r.program.clone(), prompt: r.prompt.clone() }).collect();
        let mut ran = crate::external_agents::run_parallel(runnable, &root, timeout.unwrap_or(300)).map_err(external)?.into_iter();
        let results: Vec<Value> = requests.iter().map(|r| match r {
            Ok(_) => ran.next().unwrap_or(Value::Null),
            Err(harness) => json!({"harness":harness,"status":"unavailable","reason":"not found on PATH"}),
        }).collect();
        claim.check().map_err(external)?;
        lua.to_value(&results)
    }).map_err(external)?).map_err(external)?;
    Ok(())
}

fn notify_finished(session: &str, event: &Value) {
    let Some(program) = std::env::var_os("HRNS_NOTIFY").filter(|p| !p.is_empty()) else { return };
    // The final answer is the done event's text; a few routes put it in summary or message.
    let summary: String = event["text"].as_str().or(event["summary"].as_str()).or(event["message"].as_str())
        .unwrap_or("").chars().take(500).collect();
    let payload = json!({"type":"run-finished","session":session,"status":event["status"],
        "reason_code":event["reason_code"],"summary":summary,
        "cwd":std::env::current_dir().ok().map(|p| p.display().to_string())});
    let spawned = std::process::Command::new(&program).arg(payload.to_string())
        .stdin(std::process::Stdio::null()).stdout(std::process::Stdio::null()).stderr(std::process::Stdio::null()).spawn();
    match spawned {
        // Reap it in the background so it never lingers as a zombie.
        Ok(mut child) => { std::thread::spawn(move || { let _ = child.wait(); }); }
        Err(error) => eprintln!("hrns: HRNS_NOTIFY not run: {error}"),
    }
}

/// `web_fetch`: one https GET as text, for a root run started with `--access full` that selected it.
#[cfg(all(feature = "full", feature = "http"))]
fn register_web_fetch(ctx: &HostContext<'_>) -> Result<()> {
    let HostContext { lua, host, args, owner, child, .. } = *ctx;
    if child || args.access != crate::config::Access::Full || !args.selected_extensions().contains(&"web_fetch") {
        return Ok(());
    }
    let claim = owner.clone();
    host.set("web_fetch", lua.create_function(move |lua, (url, offset): (String, Option<usize>)| {
        claim.check().map_err(external)?;
        let page = crate::web_fetch::fetch_from(&url, offset.unwrap_or(0), std::time::Duration::from_secs(30)).map_err(external)?;
        claim.check().map_err(external)?;
        lua.to_value(&page)
    }).map_err(external)?).map_err(external)?;
    Ok(())
}

/// `servo_browse`: bounded steps on the configured local headless Servo shell, for a root
/// run started with `--access full` that selected it and set `servo.program`.
#[cfg(all(feature = "full", feature = "http"))]
fn register_servo_browse(ctx: &HostContext<'_>) -> Result<()> {
    let HostContext { lua, host, args, config, owner, child, .. } = *ctx;
    if child || args.parent_stdio || args.read_only || !args.allow_exec
        || args.access != crate::config::Access::Full || !args.selected_extensions().contains(&"servo_browse")
        || !config.environment_command.is_empty() || config.executor_socket.is_some() || config.executor_stdio {
        return Ok(());
    }
    let Some(program) = config.servo["program"].as_str().map(str::to_owned) else { return Ok(()); };
    // Plain http stays limited to this machine, opted into as for web_fetch.
    let allow_local = std::env::var("HRNS_SERVO_LOCAL").is_ok_and(|v| v == "1");
    let timeout = config.command_timeout_secs.clamp(1, 120);
    let claim = owner.clone();
    host.set("servo_browse", lua.create_function(move |lua, input: String| {
        claim.check().map_err(external)?;
        if input.len() > 32 * 1024 { return Err(external(crate::err!("servo workflow exceeds 32 KiB"))); }
        let workflow: serde_json::Value = serde_json::from_str(&input)
            .map_err(|e| external(crate::err!("servo workflow must be JSON: {e}")))?;
        let report = crate::servo_browser::browse(&program, &workflow,
            std::time::Duration::from_secs(timeout), allow_local).map_err(external)?;
        claim.check().map_err(external)?;
        lua.to_value(&report)
    }).map_err(external)?).map_err(external)?;
    Ok(())
}

/// The tools of the external MCP servers in `.mcp.json`, for a root run started with `--access full`
/// that selected the `mcp_servers` extension. Connections belong to this runtime.
#[cfg(feature = "full")]
fn register_mcp_servers(
    ctx: &HostContext<'_>,
    servers: std::sync::Arc<crate::mcp_client::McpConnectionManager>,
) -> Result<()> {
    use crate::forms::{
        DisclosurePolicy, McpDisclosure,
        builtin::{MCP_BUDGET, MCP_DISCLOSURE, mcp_disclosure_policy},
    };
    use crate::mcp_client as client;
    use crate::mcp_security::{
        dispatcher::{Caller, Scope},
        sanitize,
    };
    let HostContext {
        lua,
        host,
        args,
        config,
        owner,
        child,
        provider,
        storage,
        ..
    } = *ctx;
    if child {
        return Ok(());
    }
    if args.read_only
        || args.access != crate::config::Access::Full
        || !args.selected_extensions().contains(&"mcp_servers")
    {
        let scope = Scope::history(args)?;
        let session = storage.load(&args.session)?;
        let reference = session.as_ref().and_then(|state| state["mcp_disclosure"].get("skills"));
        return mcp_skills_host::check_saved_search_history(&scope, reference);
    }
    let scope = Scope::session(args, Caller::Model)?;
    let root = scope.root.clone();
    let session = storage.load(&args.session)?;
    let frozen = session
        .as_ref()
        .and_then(|state| state.get("mcp_disclosure"));
    if frozen.and_then(|plan| plan.get("skills")).is_none() {
        mcp_skills_host::check_saved_search_history(&scope, None)?;
    }
    let need_inventory = frozen.is_none_or(|plan| plan["mode"] == "deferred" || plan["skills"]["mode"] == "deferred");
    let (inventory, from_kept_list, discovery_failed) = if need_inventory {
        if let Some(cached) = servers.cached_catalogue(&root) {
            (cached, true, false)
        } else {
            let (catalogue, problems) = servers.discover(&scope)?;
            for problem in &problems {
                eprintln!("hrns: MCP server not used: {problem}");
            }
            if let Ok(digest) = client::declared_digest(&root)
                && (problems.is_empty() || !catalogue.errors.is_empty())
                && catalogue
                    .servers
                    .iter()
                    .all(|server| client::verify_origin(&root, &server.origin).is_ok())
            {
                if let Err(error) = client::keep_tools(&root, &digest, &catalogue) {
                    eprintln!("hrns: MCP catalogue was not cached: {error}");
                }
            }
            (catalogue, false, !problems.is_empty())
        }
    } else {
        (client::Inventory::default(), true, false)
    };
    if inventory.limited {
        eprintln!("hrns: MCP catalogue reached its configured bounds");
    }

    let (mut plan, eager) = if let Some(plan) = frozen {
        let mode = plan["mode"]
            .as_str()
            .context("invalid saved MCP disclosure")?;
        if !matches!(mode, "inactive" | "resources_only" | "eager" | "deferred")
            || !plan["has_resources"].is_boolean()
            || !plan["prompt"].is_string()
        {
            bail!("invalid saved MCP disclosure");
        }
        let entries = plan["entries"]
            .as_array()
            .context("invalid saved MCP tool definitions")?;
        if entries.len() > MCP_BUDGET.max_eager_tools || mode != "eager" && !entries.is_empty() {
            bail!("invalid saved MCP tool definitions");
        }
        let eager = entries
            .iter()
            .map(|entry| {
                let entry = client::Entry::from_snapshot(entry)
                    .context("invalid saved MCP tool definition")?;
                Ok((entry.tool.name.clone(), entry))
            })
            .collect::<Result<client::Catalogue>>()?;
        (plan.clone(), eager)
    } else {
        let resources = inventory
            .servers
            .iter()
            .any(|server| server.offers_resources);
        let candidates = || {
            inventory
                .tools
                .values()
                .filter(|entry| entry.tool.for_model)
        };
        let bytes = candidates()
            .map(|entry| {
                json!({"type":"function","function":entry.definition()})
                    .to_string()
                    .len()
                    + 1
            })
            .sum();
        let policy = mcp_disclosure_policy(config.mcp_disclosure.as_deref());
        if config.mcp_disclosure.as_deref() == Some("eager")
            && inventory.servers.iter().any(|server| server.tools_limited)
        {
            bail!("MCP eager disclosure refused: the tool catalogue reached its safety limit");
        }
        let mode = crate::forms::resolver::evaluate_mcp_disclosure(
            policy,
            MCP_BUDGET,
            candidates().count(),
            bytes,
            resources,
        )
        .map_err(|error| err!("MCP disclosure refused: {error}"))?;
        let mut prompt = String::new();
        let mode = match mode {
            McpDisclosure::Inactive => "inactive",
            McpDisclosure::ResourcesOnly => "resources_only",
            McpDisclosure::Eager => "eager",
            McpDisclosure::Deferred => {
                let rows: Vec<_> = inventory
                    .servers
                    .iter()
                    .map(|server| {
                        (
                            server.origin.server_id.clone(),
                            server.model_tools,
                            server.offers_resources,
                        )
                    })
                    .collect();
                let DisclosurePolicy::Adaptive(threshold) = MCP_DISCLOSURE else {
                    unreachable!()
                };
                prompt = client::search::directory(&rows, threshold.max_summary_prompt_bytes - 1);
                "deferred"
            }
        };
        let tools = if mode == "eager" {
            candidates()
                .map(|entry| (entry.tool.name.clone(), entry.clone()))
                .collect::<client::Catalogue>()
        } else {
            client::Catalogue::new()
        };
        let saved: Vec<_> = tools.values().map(client::Entry::snapshot).collect();
        (
            json!({"mode":mode, "policy":config.mcp_disclosure.as_deref().unwrap_or("adaptive"),
                "has_resources":resources, "prompt":prompt, "entries":saved,
            "resource_discovery_failed":!resources && discovery_failed,
            "eager_tool_bytes":(!inventory.limited && !discovery_failed).then_some(bytes)}),
            tools,
        )
    };

    use crate::forms::McpSkillsDisclosure;
    let skill_catalog = mcp_skills_host::Catalog::resolve(ctx, &scope, &servers, &inventory, &plan, frozen.is_some())?;
    let active_skills = mcp_skills_host::ActiveSkills::register(ctx, &scope, &servers, &skill_catalog)?;
    let eager_skills: Vec<_> = skill_catalog.rows.iter()
        .filter(|row| skill_catalog.mode == McpSkillsDisclosure::Eager && row.skill.model_invocable())
        .cloned().collect();
    let deferred = plan["mode"] == "deferred";
    let skills_deferred = skill_catalog.mode == McpSkillsDisclosure::Deferred;
    if frozen.is_none() && (!skill_catalog.rows.is_empty() || !skill_catalog.warnings.is_empty()) {
        plan["skills"] = skill_catalog.keep(&scope)?;
        if skills_deferred {
            let rows: Vec<_> = inventory.servers.iter().map(|server|
                (server.origin.server_id.clone(), server.model_tools, server.offers_resources)
            ).collect();
            let exposed: Vec<_> = skill_catalog.rows.iter().filter(|row| row.skill.model_invocable()).cloned().collect();
            plan["prompt"] = json!(client::search::skill_directory(&rows, &exposed, deferred, MCP_BUDGET.max_prompt_bytes - 1));
        }
    }
    if skill_catalog.mode != McpSkillsDisclosure::None {
        let ids: Vec<_> = eager_skills.iter().map(|row| row.id.clone()).collect();
        let prompt = if eager_skills.is_empty() { String::new() }
            else { mcp_skills_host::catalog_prompt(&eager_skills) };
        let mode = skill_catalog.mode.mode();
        host.set("mcp_skill_catalog", lua.create_function(move |lua, ()| {
            lua.to_value(&json!({"mode":mode,"ids":ids,"prompt":prompt}))
        })?)?;
    }
    let eager = Rc::new(eager);
    let has_resources = plan["has_resources"] == true;
    let search_exposures = Rc::new(client::SearchExposures::default());
    let first_bytes = client::view_state::snapshot(&scope).bytes.is_none()
        .then(|| client::view_state::FirstBytes {
            eager: plan["eager_tool_bytes"].as_u64().and_then(|count| usize::try_from(count).ok()),
            prompt: plan["prompt"].as_str().unwrap_or_default().to_owned(),
            resources: has_resources,
        });
    let deferred_skills = if skills_deferred { skill_catalog.deferred_rows(&scope, &inventory) } else { Vec::new() };
    provider.borrow_mut().mcp_exposure = Some(client::ModelExposure {
        scope: scope.clone(),
        eager: eager.clone(),
        eager_skills,
        deferred_skills: Rc::new(if skills_deferred { skill_catalog.rows } else { Vec::new() }),
        search: search_exposures.clone(),
        first_bytes: std::cell::RefCell::new(first_bytes),
        pending_bytes: Default::default(),
    });
    let exposed: Vec<_> = eager.values().map(client::Entry::definition).collect();
    host.set(
        "mcp_plan",
        lua.create_function(move |lua, ()| Ok((lua.to_value(&plan)?, lua.to_value(&exposed)?)))?,
    )?;

    let index = if deferred || skills_deferred {
        let tools = inventory.tools.values().filter(|_| deferred);
        let index = Rc::new(client::search::SearchIndex::with_skills(tools, &deferred_skills));
        let (digest_index, digest_servers, digest_scope, digest_claim) =
            (index.clone(), servers.clone(), scope.clone(), owner.clone());
        host.set("mcp_compaction_digest", lua.create_function(
            move |_, (targets, budget): (Vec<String>, usize)| {
                digest_claim.check().map_err(external)?;
                digest_servers.compaction_digest(&digest_scope, &digest_index, &targets, budget.min(2048))
                    .map_err(external)
            },
        )?)?;
        let labels = index.clone();
        host.set("mcp_target_label", lua.create_function(move |_, target: String| {
            Ok(labels.entry(&target).map_or_else(|| client::view_state::unresolved_target(&target),
                |entry| format!("{}/{}", entry.origin.server_id, client::view_state::tool_name(entry, true))))
        })?)?;
        host.set("mcp_search_label", lua.create_function(move |_, (query, server): (String, Option<String>)| {
            Ok(client::view_state::search_label(&query, server.as_deref()))
        })?)?;
        let (search, claim, search_scope) = (index.clone(), owner.clone(), scope.clone());
        let cap = config.tool_output_bytes;
        host.set(
            "mcp_search",
            lua.create_function(
                move |_,
                      (query, server, cursor, limit, call_id, depth, permits): (
                    String,
                    Option<String>,
                    Option<String>,
                    Option<usize>,
                    String,
                    u32,
                    mlua::Function,
                )| {
                    if depth != 0 {
                        return Err(external("MCP search requires the root session"));
                    }
                    claim.check().map_err(external)?;
                    let bindings = crate::mcp_security::dispatcher::tool_bindings(&search_scope)
                        .map_err(external)?;
                    let query = client::search::Query {
                        text: &query,
                        server: server.as_deref(),
                        cursor: cursor.as_deref(),
                        limit: limit.unwrap_or(5),
                    };
                    let interactive = skills_deferred && client::skills::interactive(&search_scope);
                    let page = search
                        .page(
                            &query,
                            cap,
                            |target| {
                                permits
                                    .call::<bool>(mcp_skills_host::permit_key(target))
                                    .unwrap_or(false)
                                    && search.skill(target).is_none_or(|row|
                                        interactive || client::skills::approved(&search_scope, &row.skill))
                            },
                            |entry| entry.is_deferred_callable(&bindings),
                        )
                        .map_err(external)?;
                    search_exposures
                        .stage(&search_scope, &call_id, &page, &search)
                        .map_err(external)?;
                    Ok(page.text)
                },
            )?,
        )?;
        Some(index)
    } else {
        None
    };
    for read in [false, true].into_iter().filter(|_| has_resources) {
        let active = active_skills.clone();
        let cap = config.tool_output_bytes;
        let (servers, scope, claim) = (servers.clone(), scope.clone(), owner.clone());
        let name = if read {
            "mcp_resource_read"
        } else {
            "mcp_resource_list"
        };
        host.set(name, lua.create_function(move |lua, (server_name, uri): (Option<String>, Option<String>)| {
            claim.check().map_err(external)?;
            let mut scope = scope.clone();
            if let Some(mentions) = lua.app_data_ref::<Vec<crate::mcp_security::dispatcher::Mention>>() {
                scope.mentions.clone_from(&mentions);
            }
            if read {
                let server_name = server_name.ok_or_else(|| external("server required"))?;
                let uri = uri.ok_or_else(|| external("uri required"))?;
                if let Some(active) = &active
                    && let Some(content) = active.resource(&server_name, &uri, cap).map_err(external)?
                {
                    return Ok(content);
                }
                let data = servers.resource(&scope, &server_name, |server| server.read_resource(&scope, &uri))
                    .map_err(external)?;
                return Ok(client::resource_text(&server_name, &uri, &data));
            }
            let mut rows = String::from("<mcp-resource-list untrusted=\"true\">");
            for name in client::enabled_server_names(&scope.root).map_err(external)?
                .into_iter().filter(|name| server_name.as_ref().is_none_or(|filter| name == filter)) {
                let entries = servers.resource(&scope, &name, |server| server.resources(&scope));
                match entries {
                    Ok(listed) => for (uri, title, description, mime) in listed {
                        rows.push('\n');
                        rows.push_str(&sanitize::text_block("resource", &name,
                            &[("uri", &uri), ("name", &title), ("mime", &mime)], &description, 1024));
                    },
                    Err(error) => rows.push_str(&format!("\n<resource-error server=\"{}\" untrusted=\"true\">{}</resource-error>",
                        sanitize::attribute(&name, 32), sanitize::line(&error.to_string(), 1024))),
                }
            }
            rows.push_str("\n</mcp-resource-list>");
            Ok(rows)
        }).map_err(external)?).map_err(external)?;
    }
    let claim = owner.clone();
    let images_root =
        (config.parent_stdio || config.broker_stdio || config.broker_socket.is_some())
            .then(|| args.root.clone());
    let config_tool_output_bytes = config.tool_output_bytes;
    let call_name = if deferred {
        "mcp_call_deferred"
    } else {
        "mcp_call"
    };
    host.set(
        call_name,
        lua.create_function(
            move |lua, (name, arguments, depth): (String, mlua::Value, u32)| {
                if depth != 0 {
                    return Err(external("MCP tools require the root session"));
                }
                claim.check().map_err(external)?;
                let entry = if deferred {
                    index.as_ref().and_then(|index| index.entry(&name))
                } else {
                    eager.get(&name)
                }
                .filter(|entry| entry.tool.for_model)
                .ok_or_else(|| external("unknown MCP tool"))?;
                let tool = &entry.tool;
                let arguments: Value = crate::lua_json::snapshot(
                    lua,
                    arguments,
                    if deferred {
                        64 * 1024
                    } else {
                        crate::lua_json::MAX_BYTES
                    },
                )
                .map_err(external)?;
                let result = if deferred {
                    servers.call_deferred_bound(&scope, &name, entry, arguments.clone())
                } else {
                    servers.call_bound(&scope, &name, entry, arguments.clone())
                }
                .inspect_err(|_| {
                    if !deferred && from_kept_list {
                        client::forget_tools(&root)
                    }
                })
                .map_err(external)?;
                let binding = if deferred { format!("mcp:{name}") } else { name };
                client::view_state::called(&scope, &binding, entry, deferred);
                let server_name = &entry.origin.server_id;
                let (mut body, images) = crate::mcp_client::rendered(&result);
                let tag = if result["isError"] == true {
                    "mcp-tool-error"
                } else {
                    "mcp-tool-result"
                };
                let mut prefix =
                    sanitize::opening(tag, server_name, &[("tool", &tool.tool)]) + "\n";
                let suffix = format!("\n</{tag}>");
                // Leave room for the page header and body even with the smallest output budget.
                if prefix.len() + suffix.len() > config_tool_output_bytes - 144 {
                    prefix = sanitize::opening(tag, server_name, &[]) + "\n";
                }
                let mut trailer = String::new();
                // MCP Apps: a tool with a view keeps it (HTML, input, result) for the Web, which shows it to the user.
                let mut app_id = None;
                if let Some(uri) = &tool.ui {
                    let kept = servers
                        .read_app_view(&scope, &entry.origin, uri)
                        .and_then(|read| client::app_html(&read))
                        .and_then(|(html, ui)| {
                            client::keep_app(
                                &scope,
                                &entry.origin,
                                &tool.tool,
                                uri,
                                &html,
                                &ui,
                                (&arguments, &result),
                            )
                        });
                    match kept {
                        Ok(id) => {
                            app_id = Some(id);
                            trailer.push_str("\n[This tool has an interactive view in hrns Web.]");
                        }
                        Err(error) => {
                            eprintln!("hrns: MCP view of {} not shown: {error}", tool.name)
                        }
                    }
                }
                // Images come along only on routes whose tool results carry them; otherwise they are named.
                for (media, data) in images {
                    match images_root
                        .as_deref()
                        .and_then(|root| crate::prompt_images::keep_tool_image(root, &media, &data))
                    {
                        Some(marker) => {
                            trailer.push_str("\nAn image the tool returned is attached.\n");
                            trailer.push_str(&marker);
                        }
                        None => body.push_str(&format!(
                            "\n[{} image returned; not shown on this route]",
                            sanitize::line(&media, 128)
                        )),
                    }
                }
                claim.check().map_err(external)?;
                Ok((body, app_id, prefix, suffix, trailer))
            },
        )
        .map_err(external)?,
    )
    .map_err(external)?;
    Ok(())
}

/// Asks the person at this worker's TUI or Web (the same channel as command approvals); "once",
/// "session" or "deny". Only TUI and Web workers ask; elsewhere this is never called.
#[cfg(feature = "full")]
pub(crate) fn ask_person(question: &str, reason: &str) -> Result<String> {
    full::request_tui_ask_as(question, reason, false, Some("mcp"))
}

fn register_outcome_and_storage(ctx: &HostContext<'_>) -> Result<()> {
    let HostContext { lua, host, args, storage, effects, outcome, owner, .. } = *ctx;
    let evidence = effects.clone();
    let selected = outcome.clone();
    host.set(
        "task_outcome",
        lua.create_function(move |lua, value: mlua::Value| {
            let value: Value = crate::lua_json::snapshot(lua,value,crate::lua_json::MAX_BYTES).map_err(external)?;
            crate::task::validate_outcome(&value, &evidence.borrow()).map_err(external)?;
            *selected.borrow_mut() = Some(value);
            Ok(())
        })
        .map_err(external)?,
    )
    .map_err(external)?;
    #[cfg(feature = "standard")]
    if ctx.config.recoverable_compaction && !ctx.child && args.preset != "minimum" {
        let s = storage.clone();
        let session = args.session.clone();
        let claim = owner.clone();
        let cancelled = ctx.cancelled;
        host.set("history_save", lua.create_function(move |lua, text: mlua::LuaString| {
            claim.check().map_err(external)?;
            let text = text.to_str()?;
            let receipt = s.save_history(&session, &text, cancelled).map_err(external)?;
            claim.check().map_err(external)?;
            lua.to_value(&receipt)
        }).map_err(external)?).map_err(external)?;
        let s = storage.clone();
        let session = args.session.clone();
        let claim = owner.clone();
        let node_store = storage.clone();
        let node_session = args.session.clone();
        let node_claim = owner.clone();
        host.set("history_commit", lua.create_function(move |lua, (source, summary, roots): (mlua::LuaString, mlua::LuaString, mlua::Value)| {
            node_claim.check().map_err(external)?;
            let roots = crate::lua_json::snapshot(lua,roots,16384).map_err(external)?;
            let source = source.to_str()?;
            let summary = summary.to_str()?;
            let node = node_store.commit_history(&node_session,&source,&summary,&roots,cancelled).map_err(external)?;
            node_claim.check().map_err(external)?;
            lua.to_value(&node)
        }).map_err(external)?).map_err(external)?;
        let map_store = storage.clone();
        let map_session = args.session.clone();
        let map_claim = owner.clone();
        let map_limit = ctx.config.tool_output_bytes.min(65536);
        host.set("history_map", lua.create_function(move |lua, (node, offset, generation): (Option<String>, usize, Option<String>)| {
            if offset>0 && generation.is_none() {return Err(external("history map continuation requires generation"));}
            map_claim.check().map_err(external)?;
            let page = map_store.map_history(&map_session,node.as_deref(),offset,map_limit,cancelled).map_err(external)?;
            if generation.as_deref().is_some_and(|expected|page["generation"].as_str()!=Some(expected)) {
                return Err(external("history map generation changed; restart at offset 0"));
            }
            map_claim.check().map_err(external)?;
            lua.to_value(&page)
        }).map_err(external)?).map_err(external)?;
        if ctx.config.tool_output_bytes>=4096 {
            let search_store=storage.clone();let search_session=args.session.clone();let search_claim=owner.clone();
            host.set("history_search",lua.create_function(move |lua,(query,node,offset,generation):(String,Option<String>,usize,Option<String>)| {
                search_claim.check().map_err(external)?;
                let result=search_store.search_history_tree(&search_session,node.as_deref(),(offset,map_limit),&query,generation.as_deref(),cancelled).map_err(external)?;
                search_claim.check().map_err(external)?;
                lua.to_value(&result)
            }).map_err(external)?).map_err(external)?;
        }
        // JSON escaping can multiply a byte sixfold; reserve the receipt overhead.
        let limit = ((ctx.config.tool_output_bytes.saturating_sub(384)) / 6).clamp(4, 65536);
        host.set("history_read", lua.create_function(move |lua, (id, offset, kind, query): (String, u64, Option<String>, Option<String>)| {
            claim.check().map_err(external)?;
            let page = match kind.as_deref().unwrap_or("source") {
                "source" => match query.as_deref() {
                    Some(query) => s.search_history(&session,&id,offset,limit,query,cancelled),
                    None => s.read_history(&session,&id,offset,limit,cancelled),
                },
                "summary" if query.is_none() => s.read_history_summary(&session,&id,offset,limit,cancelled),
                "summary" => return Err(external("history query requires kind=source")),
                _ => return Err(external("history_read kind must be source or summary")),
            }.map_err(external)?;
            claim.check().map_err(external)?;
            lua.to_value(&page)
        }).map_err(external)?).map_err(external)?;
    }
    let s = storage.clone();
    host.set(
        "load",
        lua.create_function(
            move |lua, key: String| match s.load(&key).map_err(external)? {
                Some(v) => lua.to_value(&v),
                None => Ok(mlua::Value::Nil),
            },
        )
        .map_err(external)?,
    )
    .map_err(external)?;
    let s = storage.clone();
    let readonly = args.read_only;
    let save_claim = owner.clone();
    host.set(
        "save",
        lua.create_function(move |lua, (key, v): (String, mlua::Value)| {
            save_claim.check().map_err(external)?;
            if readonly && key == "memory" {
                return Err(external("read-only mode"));
            }
            s.save(&key, &crate::lua_json::snapshot(lua,v,crate::lua_json::MAX_BYTES).map_err(external)?).map_err(external)?;
            save_claim.check().map_err(external)?;
            Ok(())
        })
        .map_err(external)?,
    )
    .map_err(external)?;
    Ok(())
}

fn register_event(ctx: &HostContext<'_>) -> Result<()> {
    let HostContext { lua, host, args, storage, broker_budget_stop, owner, child, .. } = *ctx;
    let s = storage.clone();
    let json_output = args.json;
    let started = std::time::Instant::now();
    let budget_stop = broker_budget_stop.clone();
    let session_stop = ctx.session_stop.clone();
    let root_session = args.session.clone();
    // Written for -p only: a TUI or Web session would overwrite it after every turn.
    let last_message_file = args.output_last_message.clone().filter(|_| args.print);
    #[cfg(feature = "full")]
    let goal_finish=ctx.goal_finish.clone();
    #[cfg(feature = "full")]
    let goal_session=args.session.clone();
    #[cfg(feature = "standard")]
    let extensions = args.selected_extensions();
    #[cfg(not(feature = "standard"))]
    let extensions: Vec<&str> = Vec::new();
    let run_conditions = json!({
        "root": ctx.workspace.root,
        "writes": (!args.read_only),
        "exec": (!args.read_only && args.allow_exec),
        "approval": ctx.config.policy,
        "extensions": extensions,
        "model": ctx.config.model,
        "effort": ctx.config.model_options["reasoning_effort"],
        "command_access": args.access.as_str(),
        "command_loopback": cfg!(target_os = "macos")
            && args.access == crate::config::Access::Hermetic && ctx.config.exec_network_loopback,
        "requests": ctx.config.max_requests,
        "tokens": ctx.config.max_total_tokens,
    });
    let event_claim = owner.clone();
    #[cfg(feature = "http")]
    let tool_starts: RefCell<std::collections::HashMap<String, u64>> = RefCell::default();
    host.set(
        "event",
        lua.create_function(move |lua, (session, v): (String, mlua::Value)| {
            // Child mode retains neither a journal nor duplicate event payloads.
            // Lua hooks still observe events; parent output is the final envelope.
            if child {
                return Ok(());
            }
            event_claim.check().map_err(external)?;
            let mut event: Value = crate::lua_json::snapshot(lua,v,crate::lua_json::MAX_BYTES).map_err(external)?;
            let reuse_definition = event["type"] == "run_start"
                && event["_journal_reuse_definition"] == true;
            if let Some(fields) = event.as_object_mut() {
                fields.remove("_journal_reuse_definition");
            }
            // The live event keeps its original fields. Borrow its payload when
            // projecting the journal record, including for large tool results.
            if let Some(fields) = event.as_object() {
                let elapsed = json!(started.elapsed().as_millis() as u64);
                let mut journaled: std::collections::BTreeMap<&str, &Value> =
                    fields.iter().map(|(name, value)| (name.as_str(), value)).collect();
                journaled.insert("ms", &elapsed);
                let recorded_at = if event["type"] == "run_start" {
                    std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH)
                        .ok().map(|duration| json!(duration.as_millis()))
                } else {
                    None
                };
                if event["type"] == "run_start" {
                    journaled.insert("conditions", &run_conditions);
                    if let Some(recorded_at) = &recorded_at {
                        journaled.insert("recorded_at_ms", recorded_at);
                    }
                }
                let names = reuse_definition.then(|| {
                    // Keep the small inventory when the full schemas are reused.
                    let names: Vec<_> = event["tools"].as_array().into_iter().flatten()
                        .filter_map(|tool| tool["function"]["name"].as_str().or_else(|| tool["name"].as_str()))
                        .collect();
                    json!(names)
                });
                if let Some(names) = &names {
                    journaled.remove("system");
                    journaled.remove("tools");
                    journaled.remove("plugins");
                    journaled.remove("bundle");
                    journaled.insert("tool_names", names);
                }
                s.append(&session, &journaled).map_err(external)?;
            } else {
                s.append(&session, &event).map_err(external)?;
            }
            event_claim.check().map_err(external)?;
            if session == root_session && event["type"] == "done" && event["status"] == "partial"
                && event["source"] == "budget" {
                match event["reason_code"].as_str() {
                    Some("local_request_limit") => session_stop.set(Some("local_request_limit")),
                    Some("local_turn_limit") => session_stop.set(Some("local_turn_limit")),
                    _ => {}
                }
            }
            if session == root_session && event["type"] == "done" && event["status"] == "failed"
                && event["source"] == "provider" && event["reason_code"] == "provider_invalid_request" {
                session_stop.set(Some("provider_invalid_request"));
            }
            if session == root_session && event["type"] == "done" && event["reason_code"] == "worktree_unverified" {
                session_stop.set(Some("worktree_unverified"));
            }
            // HRNS_NOTIFY names a program to tell when the root run ends (like Codex's `notify`): it
            // gets one JSON argument and runs detached, so a slow or missing program never holds the run.
            if session == root_session && event["type"] == "done" {
                notify_finished(&session, &event);
                if let Some(path) = &last_message_file
                    && let Err(error) = std::fs::write(path, event["text"].as_str().unwrap_or("")) {
                    eprintln!("hrns: --output-last-message not written: {error}");
                }
            }
            if event["type"] == "context_boundary_stop" {
                session_stop.set(Some(match event["reason_code"].as_str() {
                    Some("native_memory_transition_required")=>"native_memory_transition_required",
                    Some("native_memory_retention_unavailable")=>"native_memory_retention_unavailable",
                    _=>"native_memory_transition_failed",
                }));
            }
            if event["type"] == "broker_budget_stop" {
                budget_stop.set(Some(match event["reason_code"].as_str() {
                    Some("admission_halted")=>"admission_halted",
                    Some("quota_exhausted")=>"quota_exhausted",
                    Some("provider_usage_limit")=>"provider_usage_limit",
                    _=>"admission_refused",
                }));
            }
            #[cfg(feature = "full")]
            if session==goal_session && event["type"]=="done" {goal_finish.borrow_mut().record(&event);}
            #[cfg(feature = "http")]
            if crate::otel::enabled() && let Some(id) = event["call_id"].as_str() {
                let mut starts = tool_starts.borrow_mut();
                if event["type"] == "tool_start" && starts.len() < 256 { starts.insert(id.to_owned(), crate::otel::now_ns()); }
                if event["type"] == "tool_end" && let Some(start) = starts.remove(id) {
                    crate::otel::tool_call(event["name"].as_str().unwrap_or("tool"), id, start, crate::otel::now_ns(), event["is_error"] == true);
                }
            }
            if json_output {
                let mut envelope = json!({"session": session});
                envelope["event"] = event;
                println!("{envelope}");
            } else if event["type"] == "tool_start"
                || event["type"] == "compaction"
                || event["type"] == "subagent_start"
            {
                // Stderr is unbuffered: displaying JSON directly writes each
                // serialization fragment separately. Keep one complete line.
                let line = format!("[{session}] {event}");
                eprintln!("{line}");
            }
            Ok(())
        })
        .map_err(external)?,
    )
    .map_err(external)?;
    Ok(())
}

/// `hrns: 3 calls · in 1200 · out 340 tokens · 41.2 tok/s`, or none before a call.
pub(crate) fn usage_line(usage: &Value) -> Option<String> {
    let requests = usage["requests"].as_u64().filter(|n| *n > 0)?;
    let telemetry = &usage["telemetry"];
    let mut parts = vec![format!("hrns: {requests} calls")];
    if let Some(n) = telemetry["input_tokens"].as_u64() { parts.push(format!("in {n}")); }
    match telemetry["output_tokens"].as_u64() {
        Some(n) => parts.push(format!("out {n} tokens")),
        None => parts.push(format!("{} tokens{}", usage["tokens"], if usage["estimated"] == true { " (estimated)" } else { "" })),
    }
    if let Some(tps) = telemetry["output_tps"].as_f64() { parts.push(format!("{tps} tok/s")); }
    Some(parts.join(" · "))
}

/// Budget status and the model calls.
fn register_model(ctx: &HostContext<'_>) -> Result<()> {
    let HostContext { lua, host, args, config, workspace, provider, owner, cancelled, child, storage, .. } = *ctx;
    let stream_output = args.json && !child;
    let metric_storage = (config.metrics_file && !child).then(|| storage.clone());
    let metric_session = args.session.clone();
    #[cfg(feature = "full")]
    let deployed_tools = ctx.deployed_tools;
    let refusal_provider = provider.clone();
    host.set("token_budget_refused", lua.create_function(move |_, ()| {
        Ok(refusal_provider.borrow().token_budget_refused())
    }).map_err(external)?).map_err(external)?;
    let budget_provider = provider.clone();
    let budget_workspace = workspace.clone();
    host.set(
        "budget_status",
        lua.create_function(move |lua, ()| {
            let mut budget = budget_provider.borrow().budget_status();
            budget["commands_remaining"] =
                json!(crate::task::MAX_EFFECTS.saturating_sub(budget_workspace.commands.get()));
            lua.to_value(&budget)
        })
        .map_err(external)?,
    )
    .map_err(external)?;
    let p = provider.clone();
    let cancel = cancelled;
    let activity_session = args.session.clone();
    let activity_output = stream_output && args.preset == "full";
    let tui_preview = args.tui_ask_worker;
    let request_limit=config.context_bytes+65536+8192;
    let complete_claim = owner.clone();
            #[cfg(feature="full")]
    let complete_tools=deployed_tools.clone();
    host.set(
        "complete",
        lua.create_function(move |lua, v: mlua::Value| {
            if cancel.load(Ordering::Relaxed) {
                return Err(external("cancelled"));
            }
            complete_claim.check().map_err(external)?;
            complete_claim.check_ready().map_err(external)?;
            let request=crate::lua_json::snapshot(lua,v,request_limit).map_err(external)?;
            #[cfg(feature="full")]
            if let Some(tools)=&complete_tools {tools.current(lua,Some(&request)).map_err(external)?;}
            complete_claim.check().map_err(external)?;
            let started = std::time::Instant::now();
            let started_ns = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |d| d.as_nanos() as u64);
            if activity_output {
                println!("{}", json!({"session":activity_session,"event":{
                    "type":"model_activity","phase":"started"}}));
            }
            let (result, telemetry) = if tui_preview {
                p.borrow_mut().complete_observed_with_preview(request,&mut |delta| {
                    println!("{}",json!({"session":activity_session,"event":{
                        "type":"model_preview","delta":delta}}));
                    let _=std::io::stdout().flush();
                })
            } else {p.borrow_mut().complete_observed(request)};
            if activity_output {
                println!("{}", json!({"session":activity_session,"event":{
                    "type":"model_activity","phase":"finished",
                    "elapsed_ms":started.elapsed().as_millis(),"ok":result.is_ok()}}));
            }
            if let Some(row) = telemetry.as_ref() {
                let ended_ns = started_ns.saturating_add(started.elapsed().as_nanos() as u64);
                #[cfg(feature = "http")]
                crate::otel::model_call(started_ns, ended_ns, row);
                if let Some(storage) = &metric_storage {
                    let mut record = row.clone();
                    record["ts_ms"] = json!(ended_ns / 1_000_000);
                    record["session"] = json!(metric_session);
                    record["wall_ms"] = json!(started.elapsed().as_millis() as u64);
                    // A metrics file problem must not fail the model call it describes.
                    if let Err(error) = storage.append_metric(&record) {
                        static NOTICE: std::sync::Once = std::sync::Once::new();
                        NOTICE.call_once(|| eprintln!("hrns: metrics.jsonl not written: {error}"));
                    }
                }
            }
            let result = result.map_err(external)?;
            if cancel.load(Ordering::Relaxed) {
                return Err(external("cancelled"));
            }
            complete_claim.check().map_err(external)?;
            lua.to_value(&result)
        })
        .map_err(external)?,
    )
    .map_err(external)?;
    let decider = provider.clone();
    let decide_claim = owner.clone();
            #[cfg(feature="full")]
    let decide_tools=deployed_tools.clone();
    host.set(
        "decide",
        lua.create_function(move |lua, v: mlua::Value| {
            decide_claim.check().map_err(external)?;
            decide_claim.check_ready().map_err(external)?;
            #[cfg(feature="full")]
            if let Some(tools)=&decide_tools {tools.current(lua,None).map_err(external)?;}
            decide_claim.check().map_err(external)?;
            // Leave room for four base64 images independently of the chat context.
            let limit = if cfg!(feature = "full") { 768 * 1024 } else { request_limit };
            let request=crate::lua_json::snapshot(lua,v,limit).map_err(external)?;
            let result = decider.borrow_mut().decide(request).map_err(external)?;
            decide_claim.check().map_err(external)?;
            lua.to_value(&result)
        })
        .map_err(external)?,
    )
    .map_err(external)?;
    Ok(())
}

fn register_control(ctx: &HostContext<'_>) -> Result<()> {
    let HostContext { lua, host, args, config, owner, cancelled, child, .. } = *ctx;
    let cancel = cancelled;
    let check_claim = owner.clone();
    host.set(
        "check",
        lua.create_function(move |_, ()| {
            check_claim.check().map_err(external)?;
            if cancel.load(Ordering::Relaxed) {
                Err(external("cancelled"))
            } else {
                Ok(())
            }
        })
        .map_err(external)?,
    )
    .map_err(external)?;
    let (child_root, child_preset) = (args.root.clone(), args.preset.clone());
    // Derive child settings from the loaded native config, including FD-based
    // parents, rather than re-reading an editable pathname or losing its route.
    #[cfg(feature = "full")]
    let mut child_config = {
        let mut child = config.clone();
        child.clear_desktop_authority();
        child.to_json()
    };
    #[cfg(not(feature = "full"))]
    let mut child_config=config.to_json();
    child_config.as_object_mut().unwrap().remove("docker");
    child_config["elastic"]=config.elastic.clone();
    child_config["model"]=json!(config.model);
    child_config["base_url"]=json!(config.base_url);
    child_config["model_options"]=config.model_options.clone();
    child_config["max_tokens_parameter"]=json!(config.max_tokens_parameter);
    if let Some(socket)=&config.broker_socket {child_config["broker_socket"]=json!(socket);}
    let child_limit=config.max_subagents;
    let child_access=args.access;
    let children_permitted=!args.read_only && args.allow_exec && !child && child_limit>0
        && !config.parent_stdio && !config.broker_stdio && !config.executor_stdio && config.executor_socket.is_none() && config.environment_command.is_empty() && config.secret_broker.is_none();
    host.set("process_children_available",children_permitted).map_err(external)?;
    let children_owner=owner.clone();
    let cancel = cancelled;
    host.set(
        "run_children",
        lua.create_function(move |lua, tasks: mlua::Value| {
            children_owner.check().map_err(external)?;
            children_owner.check_ready().map_err(external)?;
            if cancel.load(Ordering::Relaxed) {return Err(external("cancelled"));}
            if !children_permitted {return Err(external("process children unavailable in this invocation"));}
            let tasks: Value = lua.from_value(tasks)?;
            if tasks.as_array().is_none_or(|tasks|tasks.is_empty() || tasks.len()>child_limit) {
                return Err(external("child request exceeds original delegation limit"));
            }
            let results = children::run(&child_root, &child_config, &child_preset, &tasks, cancel,child_access).map_err(external)?;
            lua.to_value(&results)
        })
        .map_err(external)?,
    )
    .map_err(external)?;
    #[cfg(feature = "full")]
    {
        let (fan_root, model, base_url) = (args.root.clone(), config.model.clone(), config.base_url.clone());
        let fan_broker = config.broker_socket.clone();
        let fan_broker_options=json!({"max_output_tokens":config.max_output_tokens,"model_options":config.model_options});
        let fan_write = !args.read_only && !child;
        let fan_agents = args.allow_exec && config.max_subagents > 0
            && config.executor_socket.is_none() && !config.executor_stdio
            && config.environment_command.is_empty() && config.secret_broker.is_none();
        host.set("fan_agents_available",fan_agents).map_err(external)?;
        let fan_agent_limit = config.max_subagents as u64;
        let fan_provider = ctx.provider.clone();
        let fan_claim = owner.clone();
        let cancel = cancelled;
        host.set(
            "run_fan",
            lua.create_function(move |lua, request: mlua::Value| {
                fan_claim.check().map_err(external)?;
                fan_claim.check_ready().map_err(external)?;
                if cancel.load(Ordering::Relaxed) { return Err(external("cancelled")); }
                let mut request: Value = lua.from_value(request)?;
                if !request.is_object() { return Err(external("fan request must be an object")); }
                if !fan_write { return Err(external("fan requires a writable root parent")); }
                fan_provider.borrow().check_fan_inference().map_err(external)?;
                if request["allow_agents"] == true {
                    if !fan_agents { return Err(external("fan agents unavailable in this invocation")); }
                    request["agent_parallel"] = json!(request["agent_parallel"].as_u64().unwrap_or(4).clamp(1,128).min(fan_agent_limit));
                }
                let budget = fan_provider.borrow().budget_status();
                for (key, budget_key) in [("max_tokens", "token_threshold_remaining"), ("max_model_calls", "requests_remaining")] {
                    let remaining = budget[budget_key].as_u64().unwrap_or(0);
                    if remaining == 0 { return Err(external("fan model budget exhausted")); }
                    let limit = request[key].as_u64().unwrap_or(remaining).min(remaining);
                    request[key] = json!(limit);
                }
                let scope=if request["scoped_broker"]==true {
                    let upstream=fan_broker.as_deref().context("scoped fan requires a parent broker").map_err(external)?;
                    let stamp=std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_err(external)?;
                    let seconds=request["deadline_s"].as_u64().unwrap_or(600).clamp(1,3600);
                    let directory=std::env::temp_dir().join(format!("hs-{}-{:x}",std::process::id(),stamp.subsec_nanos()));
                    Some(crate::fan::scoped_broker::ScopedBroker::open(upstream,&directory,&fan_root,crate::fan::scoped_broker::Bounds{
                        requests:request["max_model_calls"].as_u64().unwrap(),tokens:request["max_tokens"].as_u64().unwrap(),deadline:stamp.as_secs()+seconds,
                        timeout:120,parallel:request["agent_parallel"].as_u64().unwrap_or(4).clamp(1,128) as usize}).map_err(external)?)
                } else {None};
                let mut started = false;
                let endpoint=scope.as_ref().map(|s|s.endpoint()).or(fan_broker.as_deref());
                let mut outcome = crate::fan::tool::run(&fan_root, &model, &base_url, &request, endpoint.map(|socket| (socket, &fan_broker_options)), cancel, &mut started);
                let mut receipt = outcome.as_ref().map(|(_, usage)| usage.clone()).unwrap_or(Value::Null);
                if let Some(scope)=scope {
                    let reference=scope.reference(); // Parent-private recovery reference precedes fan dispatch.
                    let drained=receipt["native_run_drained"]==true;
                    receipt["complete"]=json!(false);
                    if drained {
                        if let Ok(known)=scope.finish() {receipt=known.accounting();}
                    } else {drop(scope);}
                    if let Ok((result,_))=&mut outcome {
                        result["scoped_inference"]=if receipt["complete"]==true {
                            json!({"usage_complete":true,"requests":receipt["requests"],"tokens":receipt["tokens"],"source":"parent_broker_scope","task_acceptance":"not_assessed"})
                        } else {json!({"usage_complete":false,"recovery_file":reference["recovery_file"],"task_acceptance":"not_assessed"})};
                    }
                }
                if started { fan_provider.borrow_mut().account_fan(&receipt, &request); }
                let (result, _) = outcome.map_err(external)?;
                lua.to_value(&result)
            })
            .map_err(external)?,
        )
        .map_err(external)?;
    }
    let cancel = cancelled;
    host.set(
        "sleep",
        lua.create_function(move |_, milliseconds: u64| {
            if milliseconds > 20_000 {
                return Err(external("sleep exceeds 20 seconds"));
            }
            let end =
                std::time::Instant::now() + std::time::Duration::from_millis(milliseconds);
            while std::time::Instant::now() < end {
                if cancel.load(Ordering::Relaxed) {
                    return Err(external("cancelled"));
                }
                std::thread::sleep(std::time::Duration::from_millis(10));
            }
            Ok(())
        })
        .map_err(external)?,
    )
    .map_err(external)?;
    if config.artifact_stdio && child {
        let timeout = config.http_timeout_secs;
        host.set(
            "artifact_read",
            lua.create_function(move |lua, (id, offset, limit): (String, u64, usize)| {
                let page = crate::stdio_broker::read_artifact(&id, offset, limit, timeout)
                    .map_err(external)?;
                lua.to_value(&page)
            })
            .map_err(external)?,
        )
        .map_err(external)?;
    }
    Ok(())
}

fn register_candidate(ctx: &HostContext<'_>) -> Result<Option<Rc<RefCell<crate::candidate::CandidateGate>>>> {
    let HostContext { lua, host, args, workspace, effects, owner, child, .. } = *ctx;
    let mut candidate_gate = None;
    if let Some(path) = &args.candidate_validator {
        let gate = Rc::new(RefCell::new(crate::candidate::CandidateGate::new(
            path,
            workspace.clone(),
        )?));
        candidate_gate = Some(gate.clone());
        let checker = gate.clone();
        let evidence = effects.clone();
        let candidate_claim = owner.clone();
                    host.set("check_candidate", lua.create_function_mut(move |lua, path: String| {
            candidate_claim.check().map_err(external)?;
            candidate_claim.check_ready().map_err(external)?;
            let index = Cell::new(None);
            let result = checker.borrow_mut().check(path, || {
                candidate_claim.check()?;
                if child {
                    index.set(Some(start_effect(&evidence, json!({"kind":"exec","outcome":"unknown",
                        "exit_code":null,"timed_out":null,"truncated":null,"file_effects":"not_observed"}))?));
                }
                Ok(())
            }, |execution| {
                candidate_claim.check()?;
                if let Some(index) = index.get() {
                    let mut effects = evidence.borrow_mut();
                    effects[index]["outcome"] = json!("returned");
                    for key in ["exit_code","timed_out","truncated"] { effects[index][key] = execution[key].clone(); }
                }
                Ok(())
            }).map_err(external)?;
            candidate_claim.check().map_err(external)?;
            lua.to_value(&result)
        }).map_err(external)?).map_err(external)?;
        let status = gate.clone();
        host.set(
            "candidate_status",
            lua.create_function(move |lua, ()| lua.to_value(&status.borrow().status()))
                .map_err(external)?,
        )
        .map_err(external)?;
        host.set(
            "candidate_source",
            lua.create_function(move |_, id: String| {
                gate.borrow()
                    .source(&id)
                    .map(str::to_owned)
                    .map_err(external)
            })
            .map_err(external)?,
        )
        .map_err(external)?;
    }
    Ok(candidate_gate)
}

fn record_load(lua: &Lua, name: &str) {
    // Observing a load must not change its result, including for custom Lua harnesses.
    let _ = lua.globals().raw_get::<Table>("hrns")
        .and_then(|hrns| hrns.raw_get::<Table>("_load_record"))
        .and_then(|record| record.raw_push(name));
}

fn load_builtin(lua: &Lua, args: &Args, revision: u64, name: &str, embedded: &str) -> Result<u64> {
    let custom_source;
    let source = if let Some(dir) = &args.lua_dir {
        custom_source = read_bounded(&dir.join(format!("{name}.lua")), 256 * 1024)?;
        custom_source.as_str()
    } else {
        embedded
    };
    let revision = fingerprint(revision, name, source);
    // Core creates the hrns table. Prepare the array before core runs, then attach it.
    let load_record = if name == "core" { lua.create_table().ok() } else { None };
    lua.load(source).set_name(name).set_mode(mlua::chunk::ChunkMode::Text).exec().map_err(external)?;
    if let Some(record) = load_record {
        let _ = lua.globals().raw_get::<Table>("hrns")
            .and_then(|hrns| hrns.raw_set("_load_record", record));
    }
    record_load(lua, name);
    Ok(revision)
}

fn load_condition_matches(lua: &Lua, condition: LoadCondition) -> Result<bool> {
    let globals = lua.globals();
    match condition {
        LoadCondition::GuidanceEnabled => {
            use mlua::ObjectLike;
            let policy: mlua::Value = globals.get::<Table>("hrns")?.get("policy")?;
            match policy {
                mlua::Value::UserData(policy) => Ok(policy.get("guidance")?),
                mlua::Value::Table(policy) => Ok(policy.get("guidance")?),
                _ => bail!("missing harness policy"),
            }
        }
        LoadCondition::TakeNotesRegistered => Ok(globals.get::<Table>("host")
            .and_then(|host| host.get::<mlua::Value>("take_notes"))
            .map(|notes| notes.is_function()).map_err(external)?),
        LoadCondition::BrowserToolAbsent => {
            let hrns: Table = globals.get("hrns")?;
            let tools: Table = hrns.get("tools")?;
            Ok(tools.get::<mlua::Value>("browser_run")?.is_nil())
        }
        // The daemon can attach a validated envelope after building the Runtime.
        LoadCondition::NativeGoalEnvelope => Ok(false),
    }
}

fn embedded_source(module: &ModuleRef) -> Result<&'static str> {
    match module.source {
        ModuleSource::Builtin(source) => Ok(source),
        _ => bail!("expected embedded harness module: {}", module.name),
    }
}

fn attach_operator_flow(lua: &Lua, text: &str) -> Result<bool> {
    let hrns: Table = lua.globals().get("hrns")?;
    let flow: Table = hrns.get("flow")
        .map_err(|_| crate::err!("--flow requires the flow extension"))?;
    let plugin_defined = !flow.get::<mlua::Value>("definition")?.is_nil();
    #[cfg(feature = "full")]
    if plugin_defined && serde_json::from_str::<Value>(text).ok() == Some(crate::web::initial_flow()) {
        return Ok(false);
    }
    #[cfg(not(feature = "full"))]
    let _ = plugin_defined;
    let load: mlua::Function = flow.get("load")?;
    load.call::<()>(text).map_err(external)?;
    Ok(true)
}

fn load_recipe(lua: &Lua, revision: u64, module: &ModuleRef, label: &str) -> Result<u64> {
    let source = embedded_source(module)?;
    lua.load(source).set_name(label).set_mode(mlua::chunk::ChunkMode::Text)
        .exec().map_err(external)?;
    record_load(lua, &module.name);
    Ok(fingerprint(revision, label, source))
}

fn load_declared_step(lua: &Lua, revision: u64, module: &ModuleRef) -> Result<u64> {
    use std::borrow::Cow;

    let (label, text): (Cow<'_, str>, Cow<'_, str>) = match &module.source {
        ModuleSource::Verified { label, code } => (label.as_str().into(), code.as_ref().into()),
        ModuleSource::File(path) => (path.to_string_lossy(), read_bounded(path, 256 * 1024)?.into()),
        ModuleSource::Builtin(_) => bail!("expected external harness module: {}", module.name),
    };
    let result = load_declared_plugin(lua, &text, &label);
    if let Some(name) = module.name.strip_prefix("locked:") {
        result.map_err(|error| crate::err!("locked plugin '{name}' failed to load: {error}; `hrns plugin rollback` or `hrns plugin remove` repairs this"))?;
    } else {
        result?;
    }
    record_load(lua, &module.name);
    Ok(fingerprint(revision, &label, &text))
}

pub(crate) struct TurnPolicyView {
    resolved: Table,
    settings: Option<Table>,
}

impl mlua::UserData for TurnPolicyView {
    fn add_methods<M: mlua::UserDataMethods<Self>>(methods: &mut M) {
        use mlua::{MetaMethod, Value};
        methods.add_meta_method(MetaMethod::Index, |_, this, key: Value| {
            if let Some(settings) = &this.settings {
                let value: Value = settings.raw_get(key.clone())?;
                if !value.is_nil() {
                    return Ok(value);
                }
            }
            this.resolved.raw_get(key)
        });
        methods.add_meta_method(MetaMethod::NewIndex, |_, this, (key, value): (Value, Value)| {
            if let Some(settings) = &this.settings
                && this.resolved.raw_get::<Value>(key.clone())?.is_nil()
            {
                return settings.raw_set(key, value);
            }
            Err(mlua::Error::RuntimeError("resolved policy is read-only".into()))
        });
        methods.add_meta_method(MetaMethod::Pairs, |lua, this, ()| {
            let snapshot = lua.create_table()?;
            for source in std::iter::once(&this.resolved).chain(this.settings.iter()) {
                for pair in source.pairs::<Value, Value>() {
                    let (key, value) = pair?;
                    snapshot.raw_set(key, value)?;
                }
            }
            Ok((lua.globals().get::<mlua::Function>("next")?, snapshot, Value::Nil))
        });
    }
}

impl TurnPolicyView {
    pub(crate) fn live_copy(
        &self,
        lua: &Lua,
        copy: &mlua::Function,
    ) -> mlua::Result<mlua::AnyUserData> {
        let settings = self.settings.as_ref()
            .map(|settings| copy.call((settings.clone(), 65_536)))
            .transpose()?;
        lua.create_userdata(Self { resolved: self.resolved.clone(), settings })
    }
}

fn install_turn_policy(lua: &Lua, policies: forms::TurnPolicies) -> Result<()> {
    let policy = lua.create_table()?;
    policy.set("plain_reply_status", match policies.plain_reply_status {
        forms::PlainReplyStatus::Completed => "completed",
        forms::PlainReplyStatus::Answered => "answered",
    })?;
    policy.set("pace_context", policies.pace_context.as_str())?;
    policy.set("rich_compaction", policies.rich_compaction.as_str())?;
    policy.set("exec_middle_clip", policies.exec_middle_clip)?;
    policy.set("iteration_yield", policies.iteration_yield)?;
    policy.set("coding_budget_guidance", policies.coding_budget_guidance)?;
    policy.set("coding_search", policies.coding_search)?;
    policy.set("final_response_reserve", policies.final_response_reserve)?;
    policy.set("partial_nudge", policies.partial_nudge)?;
    policy.set("work_progress", policies.work_progress)?;
    policy.set("workflow_parent_tools", policies.workflow_parent_tools)?;
    policy.set("tool_routing", policies.tool_routing)?;
    policy.set("full_delegation", policies.full_delegation)?;
    policy.set("live_model_tools", policies.live_model_tools)?;
    policy.set("patch_tools", policies.patch_tools)?;
    policy.set("task_sleep_limit", policies.task_sleep_limit)?;
    let host: Table = lua.globals().get("host")?;
    host.set("policy", lua.create_userdata(TurnPolicyView {
        resolved: policy.clone(),
        settings: None,
    })?)?;
    host.set("_policy_view", lua.create_function(move |lua, settings: Table| {
        // Keep the overlay private and accept only the legacy initialization flags.
        let private = lua.create_table()?;
        for key in ["core", "verify", "guidance"] {
            private.raw_set(key, settings.raw_get::<Option<bool>>(key)?)?;
        }
        lua.create_userdata(TurnPolicyView {
            resolved: policy.clone(),
            settings: Some(private),
        })
    })?)?;
    Ok(())
}

/// Execute the resolved order and fingerprint only the steps that actually run.
fn load_harness(lua: &Lua, args: &Args, config: &Config, flow: Option<&str>,
    plan: &SessionPlan) -> Result<u64> {
    install_turn_policy(lua, plan.policies)?;
    let modes=lua.create_table()?;
    for (name,mode) in &plan.tool_modes {
        modes.set(name.as_str(),if *mode==forms::DisclosureMode::Deferred {"deferred"} else {"eager"})?;
    }
    lua.globals().get::<Table>("host")?.set("disclosure",modes)?;
    let mut revision = 0xcbf29ce484222325_u64;
    for step in &plan.execution_steps {
        if let Some(condition) = step.condition
            && !(condition==LoadCondition::TakeNotesRegistered && args.compact && args.ui_skills)
            && !load_condition_matches(lua, condition)? {
            continue;
        }
        match &step.action {
            LoadAction::Builtin(module) => {
                revision = load_builtin(lua, args, revision, &module.name, embedded_source(module)?)?;
            }
            LoadAction::UnknownBuiltinExtension => bail!("unknown built-in extension"),
            LoadAction::SkillHistory(module) => lua.load(embedded_source(module)?)
                .set_name(&module.name).exec().map_err(external)?,
            LoadAction::AppendSystemPrompt => {
                let text = args.append_system_prompt.as_deref().context("missing append system prompt")?;
                let hrns: Table = lua.globals().get("hrns").map_err(external)?;
                let prompt: mlua::Function = hrns.get("prompt").map_err(external)?;
                let spec = lua.create_table().map_err(external)?;
                spec.set("id", "~append_system_prompt").map_err(external)?;
                spec.set("text", text).map_err(external)?;
                prompt.call::<()>(spec).map_err(external)?;
                revision = fingerprint(revision, "append_system_prompt", text);
                record_load(lua, "append_system_prompt");
            }
            LoadAction::AskPolicy(module) => {
                if config.policy.as_deref() != Some("ask_when_needed") {
                    bail!("unknown policy");
                }
                if args.access != crate::config::Access::Full {
                    bail!("ask_when_needed requires --access full");
                }
                revision = load_recipe(lua, revision, module, "policy:ask_when_needed")?;
            }
            LoadAction::Declared(module) => revision = load_declared_step(lua, revision, module)?,
            LoadAction::BrowserRecipe(module) => revision = load_recipe(lua, revision, module, "browser")?,
            LoadAction::OperatorFlow => {
                let text = flow.context("missing operator flow")?;
                if attach_operator_flow(lua, text)? {
                    revision = fingerprint(revision, "operator-flow", text);
                    record_load(lua, "operator-flow");
                }
            }
            LoadAction::Live(_) | LoadAction::NativeGoal(_) => {}
        }
    }
    Ok(revision)
}

fn resolve_harness(input: &forms::ResolutionInput, registry: &[forms::Plugin]) -> Result<SessionPlan> {
    match forms::resolver::resolve(input, registry, &forms::builtin::builtin_profiles()) {
        Ok((plan, _)) => Ok(plan),
        Err(ResolutionError::UnknownPlugin(_) | ResolutionError::FeaturesUnavailable { .. }) => {
            bail!("unknown built-in extension");
        }
        Err(error) => Err(error.into()),
    }
}

#[allow(clippy::too_many_arguments)]
/// What a plugin says it does, from a `-- hrns-plugin: adds|policy` line among its first lines.
#[derive(Debug, PartialEq)]
pub(crate) enum PluginKind { Adds, Policy, Undeclared }

pub(crate) fn plugin_kind(text: &str) -> PluginKind {
    for line in text.lines().take(8) {
        if let Some(kind) = line.trim().strip_prefix("-- hrns-plugin:") {
            return match kind.trim() { "adds" => PluginKind::Adds, "policy" => PluginKind::Policy, _ => PluginKind::Undeclared };
        }
    }
    PluginKind::Undeclared
}

/// Every replaceable entry a plugin could overwrite: the host API, the agent API, its tools and config.
fn policy_surface(lua: &Lua) -> mlua::Result<Vec<(String, mlua::Value)>> {
    let mut entries = Vec::new();
    let globals = lua.globals();
    let tables: [(&str, Option<Table>); 4] = [
        ("host", globals.get("host").ok()),
        ("hrns", globals.get("hrns").ok()),
        ("hrns.tools", globals.get::<Table>("hrns").and_then(|h| h.get("tools")).ok()),
        ("hrns.config", globals.get::<Table>("hrns").and_then(|h| h.get("config")).ok()),
    ];
    for (prefix, table) in tables {
        let Some(table) = table else { continue };
        for pair in table.pairs::<mlua::Value, mlua::Value>() {
            let (key, value) = pair?;
            let key = match key { mlua::Value::String(s) => s.to_string_lossy().to_string(), other => format!("{other:?}") };
            if prefix == "hrns" && key == "_load_record" { continue; }
            entries.push((format!("{prefix}.{key}"), value));
        }
    }
    Ok(entries)
}

/// An `adds` plugin may register new tools, hooks, skills and config keys, but may not replace an
/// existing host function, agent function, tool or config value; that is a `policy` plugin's
/// explicit job. Undeclared plugins keep the old behaviour with a warning.
fn load_declared_plugin(lua: &Lua, text: &str, name: &str) -> Result<()> {
    let kind = plugin_kind(text);
    let before = if kind == PluginKind::Adds { Some(policy_surface(lua).map_err(external)?) } else { None };
    lua.load(text).set_name(name).set_mode(mlua::chunk::ChunkMode::Text).exec().map_err(external)?;
    if let Some(before) = before {
        let after: std::collections::HashMap<String, mlua::Value> = policy_surface(lua).map_err(external)?.into_iter().collect();
        for (key, value) in before {
            if after.get(&key).is_none_or(|now| *now != value) {
                bail!("plugin {name} declares `hrns-plugin: adds` but replaced {key}; declare `hrns-plugin: policy` to replace behaviour");
            }
        }
    } else if kind == PluginKind::Undeclared {
        eprintln!("hrns: plugin {name} does not declare `-- hrns-plugin: adds` or `-- hrns-plugin: policy`; it may replace any behaviour");
    }
    Ok(())
}

fn install_live_plugin(ctx: &HostContext<'_>, path: &str, controller: &str, mut revision: u64, candidate_gate: Option<Rc<RefCell<crate::candidate::CandidateGate>>>,
    instructions: Rc<Cell<u64>>, initialization_ceiling: Rc<Cell<Option<u64>>>) -> Result<()> {
    let HostContext { lua, config, workspace, effects, provider, .. } = *ctx;
    let host: Table = lua.globals().get("host")?;
    if path.is_empty() || path.len() > 4096 {
        bail!("live plugin path must be 1–4096 bytes");
    }
    let source = workspace
        .confined
        .read(path, config.file_bytes.min(crate::candidate::SOURCE_LIMIT))?;
    revision = fingerprint(revision, "live-controller", controller);
    revision = fingerprint(revision, path, &source);
    host.set("harness_revision", format!("{revision:016x}"))?;
    let evidence = effects.clone();
    let accounting = provider.clone();
    let work = workspace.clone();
    let stamp = lua.create_function(move |lua, ()| {
        lua.to_value(&json!([
            evidence.borrow().len(),
            accounting.borrow().usage()["requests"],
            work.commands.get(),
            work.mutations.get()
        ]))
    })?;
    crate::live::install(
        lua,
        controller,
        candidate_gate.unwrap(),
        &source,
        stamp,
        instructions,
        initialization_ceiling,
    )?;
    record_load(lua, "live");
    Ok(())
}

impl Runtime {




    #[cfg(any(not(feature = "full"), test))]
    pub fn new(args: &Args, config: Config, cancelled: &'static AtomicBool) -> Result<Self> {
        Self::build(args,config,cancelled,false,None,RuntimeStartup::default())
    }




    #[cfg(feature = "full")]
    pub(crate) fn with_mcp(args: &Args, config: Config, cancelled: &'static AtomicBool,
        mcp: std::sync::Arc<crate::mcp_client::McpConnectionManager>) -> Result<Self> {
        Self::build(args, config, cancelled, false, None, RuntimeStartup { mcp, ..RuntimeStartup::default() })
    }

    fn build(args: &Args, config: Config, cancelled: &'static AtomicBool, tool_only: bool, tool_image:Option<String>, mut startup:RuntimeStartup) -> Result<Self> {
        #[cfg(feature = "standard")]
        let parent_tool_runtime = tool_only || tool_image.is_some();
        #[cfg(not(feature = "full"))]
        debug_assert!(!tool_only && tool_image.is_none());
        #[cfg(feature="full")]
        let dispatch_claim=Rc::new(DispatchContext{claim:RefCell::new(startup.claim.take()),deployment:RefCell::new(None),invalid:Cell::new(false)});
        #[cfg(feature="full")]
        check_dispatch_context(&dispatch_claim)?;
        let root = args.root.canonicalize()?;
        crate::task_roots::check(&root)?;
        #[cfg(feature="full")]
        let parent_deployments=if config.parent_deployments.is_null() {None} else {
            if tool_only || tool_image.is_some() || args.task.is_some() || args.parent_stdio {bail!("deployment observation requires a root parent");}
            Some(crate::deployment_parent::Observer::load(&config.parent_deployments,&root)?)
        };
        #[cfg(feature="full")]
        let (mut enrollment,enrollment_sources)=if args.deployment_snapshot.is_some() {
            if tool_only || tool_image.is_some() {bail!("deployment snapshot requires a root Runtime");}
            let (prepared,sources)=crate::deployment_snapshot::Prepared::load(args,&config,&root)?;
            (Some(prepared),Some(sources))
        } else {(None,None)};
        #[cfg(feature = "full")]
        let deployment=if config.deployment_client.is_null() {None} else {
            if !config.plugin_bindings.is_null() || args.lua_dir.is_some() || args.live_plugin.is_some() {
                bail!("deployment client cannot be combined with other code bindings or Lua overrides");
            }
            let deployment=crate::coordinator_rpc::RuntimeDeployment::load(&root,&config.deployment_client,!config.deployment_lease.is_null())?;
            deployment.validate_native(args,&config,tool_only,tool_image.as_deref())?;
            if !config.deployment_lease.is_null() {
                if args.read_only || !args.allow_exec || tool_only || args.list_tools {bail!("runtime lease acquisition unavailable in this invocation");}
                check_dispatch_context(&dispatch_claim)?;
                deployment.start_lease(&config.deployment_lease,&||check_dispatch_claim(&dispatch_claim.claim))?;
                check_dispatch_context(&dispatch_claim)?;
            }
            Some(Rc::new(deployment))
        };
        #[cfg(feature="full")]
        if !config.deployment_lease.is_null() && deployment.is_none() && enrollment.is_none() {bail!("runtime lease requires adopted deployment");}
        #[cfg(feature="full")]
        { *dispatch_claim.deployment.borrow_mut()=deployment.clone(); }
        #[cfg(feature = "full")]
        let deployment_ready=Rc::new(Cell::new(deployment.is_none() && enrollment.is_none()));
        #[cfg(feature="full")]
        let deployed_tools=deployment.as_ref().map(|deployment|deployment.tools().map(Rc::new)).transpose()?;
        #[cfg(feature="full")]
        let mut verified_plugins=match &deployment {
            Some(deployment)=>Some(deployment.plugin_sources(&args.plugin,cancelled)?),
            None=>match enrollment_sources {
                Some(sources)=>Some(sources),
                None=>crate::plugin_binding::load(&args.plugin,&config.plugin_bindings,cancelled)?,
            },
        }.map(Vec::into_iter);
        #[cfg(feature="full")]
        check_dispatch_context(&dispatch_claim)?;
        let flow = args.flow.as_ref().map(|path| -> Result<String> {
            let path = path.canonicalize()?;
            if path.starts_with(&root) {
                bail!("--flow must live outside the workspace");
            }
            let text=read_bounded(&path,32768)?;
            #[cfg(feature="full")]
            if deployment.is_some() && crate::controller::json::parse(text.as_bytes())?!=crate::web::initial_flow() {
                bail!("deployment client requires verified custom workflow adoption");
            }
            Ok(text)
        }).transpose()?;
        check_controller_sockets(&config, &root)?;
        let child = args.task.is_some();
        let pinned_mcp = startup.pinned_mcp_root.is_some();
        #[cfg(feature = "full")]
        let mcp_storage = pinned_mcp.then(|| Storage::workspace_mcp(&args.session));
        #[cfg(not(feature = "full"))]
        let mcp_storage = None;
        let storage = if let Some(storage) = mcp_storage {
            storage
        } else if child {
            Storage::ephemeral(&root, &args.session, args.workspace_lock_fd)?
        } else {
            match startup.workspace_lock.take() {
                Some(lock) => Storage::open_with_workspace_lock(&root, lock)?,
                None => Storage::open(&root)?,
            }
        };
        #[cfg(feature = "full")]
        let storage = {
            let mut storage = storage;
            if args.checkpoint_slots && !child {
                storage.use_checkpoint_slots(&args.session);
            }
            storage
        };
        // Validate prior goal bytes before Lua can decode and normalize duplicate keys.
        #[cfg(feature="full")]
        if let Some((_,job,_))=dispatch_claim.borrow().as_ref()
            && job.get("goal").is_some() {
            match storage.load_goal(&args.session) {
                Ok(_) => {},
                Err(error) if job["goal_progress"]["iterations"].as_u64()==Some(1)
                    && error.downcast_ref::<std::io::Error>().is_some_and(|e|e.kind()==std::io::ErrorKind::NotFound) => {},
                Err(error) => return Err(error),
            }
        }
        let storage = Rc::new(storage);
        let effects = Rc::new(RefCell::new(Vec::<Value>::new()));
        let outcome = Rc::new(RefCell::new(None));
        let broker_budget_stop = Rc::new(Cell::new(None));
        let session_stop = Rc::new(Cell::new(None));
        #[cfg(feature = "full")]
        let goal_finish=Rc::new(RefCell::new(crate::goal::FinishReceipt::default()));
        let root_for_witness = root.clone();
        let workspace = Rc::new(Workspace {
            access: args.access,
            full_groups: Default::default(),
            commands: Cell::new(0),
            max_commands: if child {config.max_commands.min(crate::task::MAX_EFFECTS)} else {config.max_commands},
            mutations: Cell::new(0),
            confined: if let Some(confined) = startup.pinned_mcp_root.take() {
                confined
            } else if config.environment_command.is_empty() || child {
                let confined=crate::confined::Confined::open(&root)?;
                if args.access==crate::config::Access::Full && args.allow_exec && !args.read_only
                    && config.executor_socket.is_none() && !config.executor_stdio
                    && config.environment_command.is_empty() {
                    confined.with_full_files()?
                } else { confined }
            } else {
                crate::confined::Confined::open(&root)?.with_environment(std::sync::Arc::new(
                    crate::environment::Client::start(&config.environment_command)?))
            },
            executor_socket: config.executor_socket.clone(),
            executor_stdio: config.executor_stdio,
            root,
            file_limit: config.file_bytes,
            output_limit: config.file_bytes.min(1024 * 1024) / 2,
            timeout_secs: config.command_timeout_secs,
            allow_exec: args.allow_exec,
            read_only: args.read_only,
            cancelled,
            // Root sessions keep a host-written witness; a child's effects travel in its task_result.
            witness: (!pinned_mcp && !child && !args.read_only).then(|| crate::confined::Confined::private_state(&root_for_witness)
                .and_then(|state| Ok(state.private_file("witness.jsonl", libc::O_WRONLY | libc::O_CREAT | libc::O_APPEND)?))
                .map(std::cell::RefCell::new)).transpose()?,
        });
        #[cfg(feature = "full")]
        let execution_journal = if pinned_mcp || config.parent_stdio { None } else {
            crate::execution_journal::Journal::open_if_needed(&workspace.root, !config.docker.is_null())?.map(Rc::new)
        };
        #[cfg(feature = "full")]
        let execution_recovery = execution_journal.as_ref().map(|journal| {
            crate::docker_executor::recover(journal, &config.docker, &workspace.root)
        }).transpose()?.flatten();
        #[cfg(feature = "full")]
        let ssh_journal = if pinned_mcp || config.parent_stdio { None } else {
            crate::ssh_journal::Journal::open_if_needed(&workspace.root, !config.ssh.is_null())?.map(Rc::new)
        };
        #[cfg(feature = "full")]
        let ssh_recovery = ssh_journal.as_ref().map(|journal| {
            crate::supervisor::ssh_deployment::recover(journal, &config.ssh, &workspace.root)
        }).transpose()?.flatten();
        #[cfg(feature = "full")]
        let scratch = if pinned_mcp || config.parent_stdio { None } else {
            crate::scratch::Journal::open_if_needed(&workspace.root, !child)?.map(Rc::new)
        };
        #[cfg(feature = "full")]
        let scratch_recovery = scratch.as_ref().map(|journal| journal.recover()).transpose()?.flatten();
        #[cfg(feature = "full")]
        let secret_broker = if config.parent_stdio {
            None
        } else {
            config.secret_broker.as_ref().map(|path| -> Result<_> {
                let broker = crate::secret_broker::Broker::load(path, &workspace.root)?;
                let broker = match startup.command_cache.take() {
                    Some(cache) => broker.with_command_cache(cache)?,
                    None => broker,
                };
                Ok(Rc::new(RefCell::new(broker)))
            }).transpose()?
        };
        #[cfg(feature="full")]
        if deployment.is_some() || enrollment.is_some() {
            let identity=match &secret_broker {
                Some(broker)=>broker.borrow().deployment_identity()?,
                None=>json!({"version":1,"policy_sha256":null,"catalog":{"actions":[]}}),
            };
            if let Some(deployment)=&deployment {deployment.validate_actions(&identity)?;}
            if let Some(prepared)=&mut enrollment {prepared.actions=identity;}
        }
        #[cfg(feature = "full")]
        let has_secret_broker = secret_broker.is_some() && args.allow_exec && !args.read_only;
        let provider = Rc::new(RefCell::new(Provider::new(
            config.clone(),
            args.fixture.as_deref(),
            #[cfg(feature = "http")]
            &workspace.root,
        )?));
        #[cfg(feature = "full")]
        if tool_only { provider.borrow_mut().disable_model_calls(); }
        #[cfg(feature = "full")]
        let (lua, instructions, initialization_ceiling) = new_lua(&config, cancelled, &dispatch_claim)?;
        #[cfg(not(feature = "full"))]
        let (lua, instructions, initialization_ceiling) = new_lua(&config, cancelled)?;
        let host = lua.create_table().map_err(external)?;
        #[cfg(feature = "full")]
        let (full_secret_broker,full_execution_journal)=(secret_broker.clone(),execution_journal.clone());
        #[cfg(feature = "full")]
        let full_host=full::FullHost {lua:&lua,host:&host,args,config:&config,workspace:&workspace,storage:&storage,
            effects:&effects,dispatch_claim:&dispatch_claim,deployment_ready:&deployment_ready,deployed_tools:&deployed_tools,
            secret_broker:&full_secret_broker,execution_journal:&full_execution_journal,has_secret_broker,cancelled,child};
        #[cfg(feature = "full")]
        full::register_parent_services(&full_host,parent_deployments)?;
        #[cfg(feature = "full")]
        full::set_recoveries(&full_host,scratch_recovery,ssh_recovery,execution_recovery)?;
        let owner = Owner {
            #[cfg(feature = "full")]
            claim: dispatch_claim.clone(),
            #[cfg(feature = "full")]
            ready: deployment_ready.clone(),
        };
        let ctx = HostContext { lua: &lua, host: &host, args, config: &config, workspace: &workspace, storage: &storage,
            effects: &effects, outcome: &outcome, broker_budget_stop: &broker_budget_stop, session_stop: &session_stop, provider: &provider,
            owner: &owner, cancelled, child,
            #[cfg(feature = "full")]
            goal_finish: &goal_finish,
            #[cfg(feature = "full")]
            deployed_tools: &deployed_tools };
        // Order matters only where a later registration could replace an earlier key; it is unchanged.
        register_config_values(&ctx)?;
        #[cfg(feature = "full")]
        full::register_startup_values(&full_host,tool_image.clone())?;
        register_mode_values(&ctx, tool_image.is_some())?;
        #[cfg(feature = "standard")]
        worktree_guard::register(&ctx, tool_image.is_some())?;
        register_json(&ctx)?;
        register_read(&ctx)?;
        #[cfg(feature = "full")]
        if !pinned_mcp { full::register_workspace_identity(&full_host)?; }
        register_files(&ctx)?;
        crate::task_sandbox::allow_loopback(config.exec_network_loopback);
        register_parallel_exec(&ctx,
            #[cfg(feature = "full")]
            tool_image.is_some())?;
        #[cfg(feature = "full")]
        if !parent_tool_runtime && crate::desktop::enabled(args, &config) {
            let claim = owner.clone();
            let model = provider.clone();
            let broker = secret_broker.clone();
            let config = config.clone();
            let root = workspace.root.clone();
            let session = args.tui_ask_worker.then(|| args.session.clone());
            let web = args.web_worker;
            if web { host.set("desktop_web", true)?; }
            #[cfg(target_os="macos")]
            let grant = args.desktop_grant;
            #[cfg(target_os="macos")]
            let direct = {
                let target = if args.voice_turn && session.is_some() {
                    config.voice_target_apps.as_deref().unwrap_or(config.voice_target_app.as_slice())
                } else { args.desktop_text.as_slice() };
                args.prompt.as_deref().zip((!target.is_empty()).then_some(target))
                    .map(|(text,app)| crate::desktop::direct_request(text,app,config.desktop_allow_drive))
            };
            #[cfg(target_os="macos")]
            if let Some(request) = &direct {
                let binding = if !args.desktop_text.is_empty() { "desktop_text_request" } else { "desktop_voice_request" };
                host.set(binding, lua.to_value(request)?)?;
                if let Some(times) = args.voice_times { host.set("desktop_voice_times", lua.to_value(&times)?)?; }
            }
            host.set("operate_desktop", lua.create_function(move |lua, (input, prompt): (String, String)| {
                let secrets = broker.as_ref().map(|b| b.borrow());
                #[cfg(target_os="macos")]
                if !web && session.is_some() { println!("{}", json!({"type":"tui_desktop","active":true})); }
                #[cfg(target_os="macos")]
                let is_direct = direct.as_ref().is_some_and(|request| serde_json::from_str::<Value>(&input).as_ref().ok() == Some(request));
                #[cfg(not(target_os="macos"))]
                let is_direct = false;
                let result = crate::desktop::operate(&root, &config, &mut model.borrow_mut(),
                    &input, crate::desktop::Interaction { web, direct: is_direct, session: session.as_deref(), prompt: &prompt }, secrets.as_deref(), &|| {
                        #[cfg(target_os="macos")]
                        if web && (!grant.is_some_and(|g| g.valid()) || crate::desktop::locked()) {
                            return false;
                        }
                        !cancelled.load(Ordering::Relaxed) && claim.check().is_ok() && claim.check_ready().is_ok()
                    });
                #[cfg(target_os="macos")]
                if web {
                    let id = result["log_path"].as_str().and_then(|p| p.split('/').nth(2));
                    println!("{}", json!({"type":"tui_desktop","active":false,"id":id,
                        "status":result["status"],"stop_reason":result["stop_reason"]}));
                } else if session.is_some() { println!("{}", json!({"type":"tui_desktop","active":false})); }
                lua.to_value(&result)
            })?)?;
        }
        register_exec(&ctx,
            #[cfg(feature = "full")]
            ExecServices { tool_image, broker: secret_broker.clone(), journal: execution_journal.clone() })?;
        if !pinned_mcp && !config.parent_stdio && config.max_subagents > 0 {
            #[cfg_attr(not(feature = "full"), allow(unused_mut))]
            let mut supervisor = crate::supervisor::Supervisor::new(
                args,
                config.clone(),
                storage.clone(),
                provider.clone(),
                workspace.clone(),
                cancelled,
                #[cfg(feature = "full")]
                crate::supervisor::ParentServices { execution_journal, ssh_journal, scratch, secret_broker },
            )?;
            #[cfg(feature = "full")]
            {
                let claim = dispatch_claim.clone();
                let ready=deployment_ready.clone();
                supervisor.set_owner_check(Rc::new(move || {check_dispatch_context(&claim)?;check_deployment_ready(&ready)}));
            }
            register_delegate(&ctx, supervisor)?;
        }
        register_outcome_and_storage(&ctx)?;
        #[cfg(feature = "full")]
        register_external_agents(&ctx)?;
        #[cfg(feature = "full")]
        register_mcp_servers(&ctx, startup.mcp.clone())?;
        #[cfg(all(feature = "full", feature = "http"))]
        register_web_fetch(&ctx)?;
        #[cfg(all(feature = "full", feature = "http"))]
        register_servo_browse(&ctx)?;
        #[cfg(feature = "full")]
        if !parent_tool_runtime && !args.parent_stdio { orchestrate::register(&ctx)?; }
        register_event(&ctx)?;
        register_model(&ctx)?;
        register_control(&ctx)?;
        let candidate_gate = register_candidate(&ctx)?;
        #[cfg(feature = "full")]
        full::register_tools(&full_host)?;
        #[cfg(feature = "full")]
        full::register_queue_tools(&full_host)?;
        lua.globals().set("host", host.clone()).map_err(external)?;
        #[cfg(feature="full")]
        {
            check_dispatch_context(&dispatch_claim)?;
            let initial=dispatch_claim.borrow().clone();
            if let Some((queue,job,fence))=initial {Self::bind_pipeline_host(&lua,&queue,&workspace.root,&job,fence)?;}
        }

        // Children, stdio workers and pinned deployments run only what their parent selected.
        #[cfg(feature = "standard")]
        let locked_plugins = if crate::plugin_lock::applies(args, &config) && !parent_tool_runtime {
            #[cfg(feature = "full")]
            let pinned = deployment.is_some() || enrollment.is_some() || !config.plugin_bindings.is_null();
            #[cfg(not(feature = "full"))]
            let pinned = false;
            if pinned { vec![] } else { crate::plugin_lock::load_verified(cancelled)? }
        } else { vec![] };
        let mut services = HostServices::new();
        if flow.is_some() {
            services.insert("operator-flow".into());
        }
        #[cfg(feature = "full")]
        if has_secret_broker {
            services.insert("secret".into());
        }
        if args.tui_ask_worker || (args.compact && args.ui_skills){services.insert("steer".into());}
        let mut input = forms::legacy::resolution_input(args, &config, &services);
        #[cfg(feature = "standard")]
        for (entry, text) in locked_plugins {
            let record = format!("locked:{}", entry.name);
            input.verified_external_plugins.push(forms::legacy::external_plugin(
                record.clone(),
                Origin::LockedGitPlugin { repo: entry.repository.clone(), commit: entry.commit.clone() },
                ModuleRef {
                    name: record,
                    source: ModuleSource::Verified {
                        label: format!("plugin:{}", entry.name),
                        code: text.into(),
                    },
                },
            ));
        }
        for (index, path) in args.plugin.iter().enumerate() {
            let source = ModuleSource::File(path.clone());
            #[cfg(feature = "full")]
            let source = match &mut verified_plugins {
                Some(sources) => ModuleSource::Verified {
                    label: path.to_string_lossy().into_owned(),
                    code: sources.next().context("verified plugin inventory exhausted")?.into(),
                },
                None => source,
            };
            input.verified_external_plugins.push(forms::legacy::external_plugin(
                format!("explicit-plugin:{index}"),
                Origin::ExplicitCliPlugin { path: path.display().to_string() },
                ModuleRef { name: format!("plugin:{}", path.display()), source },
            ));
        }
        let registry=forms::builtin::runtime_plugins();
        let plan=if args.bundle.layers.is_empty(){resolve_harness(&input,&registry)?}else{
            forms::resolver::resolve(&input,&registry,&args.bundle.profiles()?)?.0
        };
        let revision = load_harness(&lua, args, &config, flow.as_deref(), &plan)?;
        let host: Table = lua.globals().get("host")?;
        host.set("harness_revision", format!("{revision:016x}"))?;
        #[cfg(feature = "full")]
        let mut goal_modules = Vec::new();
        for step in &plan.execution_steps {
            match &step.action {
                LoadAction::Live(module) => {
                    let path = args.live_plugin.as_deref().context("missing live plugin path")?;
                    install_live_plugin(&ctx, path, embedded_source(&module)?, revision,
                        candidate_gate.clone(), instructions.clone(), initialization_ceiling.clone())?;
                }
                #[cfg(feature = "full")]
                LoadAction::NativeGoal(module) => goal_modules.push(module.clone()),
                _ => {}
            }
        }
        #[cfg(feature="standard")]
        if let Some(finalize)=lua.globals().get::<Table>("hrns")?.get::<Option<mlua::Function>>("finalize_discovery")? {
            if !plan.plugins.iter().any(|p|p=="tool_routing") {
                lua.load(include_str!("../lua/tool_routing.lua")).set_name("tool_routing").exec()?;
            }
            finalize.call::<()>(())?;
        }
        let mut snapshot=forms::bundle_store::snapshot(&plan);
        let hrns:Table=lua.globals().get("hrns")?;
        if let Ok(record)=hrns.get::<Vec<String>>("_load_record"){snapshot["ordered_modules"]=json!(record);}
        let schemas=hrns.get::<mlua::Function>("schemas")?.call::<Table>(())?;
        let names=schemas.sequence_values::<Table>().map(|s|s?.get::<Table>("function")?.get::<String>("name")).collect::<mlua::Result<Vec<_>>>()?;
        snapshot["preserve_exec_schema"]=json!(names.iter().any(|name|name=="exec"));
        snapshot["eager_tools"]=json!(names);
        if let Some(mcp)=hrns.get::<Option<Table>>("mcp_disclosure")? {
            snapshot["mcp_disclosure"]=json!({"mode":mcp.get::<Option<String>>("mode")?});
        }
        if args.bundle.layers.iter().any(|v|v.get("ceilings").is_some()){
            let c=plan.budget.ceilings;
            let limits=json!({"tools":c.max_eager_tools,"bytes":c.max_eager_tool_bytes,"system":c.max_system_prompt_bytes});
            host.set("bundle_limits",lua.to_value(&limits)?)?;
        }
        host.set("session_plan",lua.to_value(&snapshot)?)?;
        drop(ctx);
        let runtime=Self {
            #[cfg(feature = "full")]
            mcp:startup.mcp,
            #[cfg(feature = "full")]
            goal_storage:storage,
            #[cfg(feature = "full")]
            goal_modules,
            #[cfg(feature = "full")]
            goal_session:args.session.clone(),
            #[cfg(feature = "full")]
            goal_finish,
            #[cfg(feature = "full")]
            goal_run_complete:Cell::new(false),
            lua,
            effects,
            outcome,
            broker_budget_stop,
            session_stop,
            provider,
            cancelled,
            #[cfg(feature = "full")]
            dispatch_claim,
            #[cfg(feature="full")]
            deployed_tools,
            #[cfg(feature="full")]
            deployment_ready:deployment_ready.clone(),
            #[cfg(feature="full")]
            deployment_snapshot:enrollment,
        };
        #[cfg(feature="full")]
        check_dispatch_context(&runtime.dispatch_claim)?;
        #[cfg(feature="full")]
        if let Some(deployment)=deployment {deployment.validate_tools(&runtime.tools()?,&crate::deployment_tools::Tools::registry(&runtime.lua)?)?;deployment.check()?;}
        #[cfg(feature="full")]
        check_dispatch_context(&runtime.dispatch_claim)?;
        #[cfg(feature="full")]
        deployment_ready.set(runtime.deployment_snapshot.is_none());
        Ok(runtime)
    }








    pub(crate) fn broker_budget_stop_reason(&self) -> Option<&'static str> {self.broker_budget_stop.get()}

    pub(crate) fn session_stop_reason(&self) -> Option<&'static str> {self.session_stop.get()}
    pub(crate) fn policy_approval_required(&self)->bool {
        self.lua.globals().get::<mlua::Table>("hrns").ok()
            .and_then(|hrns|hrns.get::<bool>("policy_approval_required").ok())
            .unwrap_or(false)
    }

    pub fn run_task(&self, task: &crate::task::Task) -> Value {
        let run = task.prompt().and_then(|prompt| self.run_external(&prompt));
        let outcome = match run {
            Ok(_) => self.outcome.borrow().clone().unwrap_or_else(|| json!({
                "status":"failed", "reason_code":"missing_outcome", "summary":"No structured outcome was produced.",
                "handoff":stopped_handoff(&self.effects.borrow()), "changed_paths":[]})),
            Err(error) => json!({"status":if self.cancelled.load(Ordering::Relaxed) {"cancelled"} else {"failed"},
                "reason_code":"worker_stopped", "summary":bounded_error(&error.to_string()),
                "handoff":stopped_handoff(&self.effects.borrow()),
                "changed_paths":[]}),
        };
        task.result(
            &outcome,
            &self.effects.borrow(),
            self.provider.borrow().usage(),
        )
    }


    /// One short line on an interactive stderr after a headless run: calls,
    /// tokens and output rate. Pipes and `--json` stay clean.
    pub fn print_usage_line(&self) {
        if unsafe { libc::isatty(2) } != 1 { return; }
        if let Some(line) = usage_line(&self.provider.borrow().usage()) { eprintln!("{line}"); }
    }

    #[cfg(all(feature="full",target_os="macos"))]
    pub(crate) fn voice_addressed(&self,config:&Config,text:&str)->Result<bool> {
        check_dispatch_context(&self.dispatch_claim)?;
        check_deployment_ready(&self.deployment_ready)?;
        crate::desktop::voice::accept(config,&mut self.provider.borrow_mut(),text)
    }

    pub fn usage_snapshot(&self)->Value {self.provider.borrow().usage()}

    #[cfg(feature = "full")]
    pub(crate) fn run_rpc_turn(&self, args: &Args, prompt: &str) -> Result<String> {
        use crate::mcp_security::dispatcher::Mention;
        let mut input = crate::turn_input::TurnInput::typed(prompt.to_owned());
        let mentions = crate::expand_turn_mentions(&self.mcp, args, &mut input)?;
        self.lua.set_app_data(mentions);
        let result = self.run_input(&input);
        self.lua.remove_app_data::<Vec<Mention>>();
        result
    }

    pub fn run(&self, prompt: &str) -> Result<String> {
        self.run_prompt(prompt, Some(prompt), prompt.len())
    }

    pub(crate) fn run_input(&self, input: &crate::turn_input::TurnInput) -> Result<String> {
        self.run_prompt(&input.render(), input.original.as_deref(), input.user.len())
    }

    pub(crate) fn run_external(&self, prompt: &str) -> Result<String> {
        self.run_prompt(prompt, None, 0)
    }

    fn run_prompt(&self, prompt: &str, original: Option<&str>, user_bytes: usize) -> Result<String> {
        self.broker_budget_stop.set(None);
        self.session_stop.set(None);
        #[cfg(feature = "full")]
        { *self.goal_finish.borrow_mut()=crate::goal::FinishReceipt::default(); self.goal_run_complete.set(false); }
        let api: Table = self.lua.globals().get("hrns").map_err(external)?;
        let f: mlua::Function = api.get("run").map_err(external)?;
        #[cfg(feature="full")]
        check_dispatch_context(&self.dispatch_claim)?;
        #[cfg(feature = "http")]
        let turn = crate::otel::turn();
        let result = f.call((prompt, original, user_bytes)).map_err(|error| {
            #[cfg(feature = "full")]
            if let Some(unavailable) = error.downcast_ref::<crate::approvals::Unavailable>() {
                return Box::new(unavailable.clone()) as Box<dyn std::error::Error + Send + Sync>;
            }
            crate::err!("{error}")
        });
        #[cfg(feature = "http")]
        turn.end(result.is_err());
        #[cfg(feature="full")]
        check_dispatch_context(&self.dispatch_claim)?;
        #[cfg(feature = "full")]
        self.goal_run_complete.set(result.is_ok());
        result
    }

    #[cfg(feature = "full")]
    pub(crate) fn enable_goal_policy(&self,deadline:std::time::Instant,goal_deadline:std::time::Instant,
        iteration:u64,max_iterations:u64)->Result<()> {
        use std::hash::{Hash,Hasher};
        if iteration==0 || iteration>max_iterations || max_iterations>4096 || deadline>goal_deadline {
            crate::bail!("invalid native goal envelope");
        }
        let host:Table=self.lua.globals().get("host")?;
        let revision:String=host.get("harness_revision")?;
        let mut hash=std::collections::hash_map::DefaultHasher::new();
        revision.hash(&mut hash);
        self.lua.load("assert(hrns.tools.goal==nil,'native goal mode cannot duplicate a supplied goal tool')").exec()?;
        for module in &self.goal_modules {
            let source = embedded_source(module)?;
            source.hash(&mut hash);
            self.lua.load(source).set_name(format!("@builtin/{}.lua", module.name)).exec()?;
            record_load(&self.lua, &module.name);
        }
        host.set("harness_revision",format!("{:016x}",hash.finish()))?;
        host.set("native_goal_budget",self.lua.create_function(move |lua,()| {
            let now=std::time::Instant::now();
            let millis=|end:std::time::Instant|end.saturating_duration_since(now).as_millis().min(i64::MAX as u128) as u64;
            lua.to_value(&json!({"goal_iteration":iteration,"goal_iterations_remaining":max_iterations-iteration,
                "goal_wall_time_remaining_ms":millis(goal_deadline),"wall_time_remaining_ms":millis(deadline)}))
        })?)?;
        self.lua.load("local previous=host.budget_status; local native=host.native_goal_budget; host.budget_status=function() local value=previous(); local own=native(); if type(value.wall_time_remaining_ms)=='number' then own.wall_time_remaining_ms=math.min(own.wall_time_remaining_ms,value.wall_time_remaining_ms) end; for key,item in pairs(own) do value[key]=item end; return value end").exec()?;
        Ok(())
    }

    /// Valid only after a successful synchronous native invocation; no new authority is granted.
    #[cfg(feature = "full")]
    pub(crate) fn goal_claim(&self, objective:&str, after:u64) -> Result<crate::goal::Claim> {
        check_dispatch_context(&self.dispatch_claim)?;
        if !self.goal_run_complete.get() {bail!("native goal invocation did not return successfully");}
        let state=self.goal_storage.load_goal(&self.goal_session)?;
        check_dispatch_context(&self.dispatch_claim)?;
        crate::goal::validate(&state,&self.goal_session,objective,after,&self.goal_finish.borrow())
    }

    pub fn compact(&self) -> Result<String> {
        let api: Table = self.lua.globals().get("hrns").map_err(external)?;
        let f: mlua::Function = api.get("compact_session").map_err(external)?;
        f.call(()).map_err(|e| crate::err!("{e}"))
    }

    pub fn resume(&self) -> Result<String> {
        self.broker_budget_stop.set(None);
        self.session_stop.set(None);
        #[cfg(feature = "full")]
        { *self.goal_finish.borrow_mut()=crate::goal::FinishReceipt::default(); self.goal_run_complete.set(false); }
        let api: Table = self.lua.globals().get("hrns")?;
        let f: mlua::Function = api.get("resume")?;
        let result=f.call(()).map_err(|e| crate::err!("{e}"));
        #[cfg(feature = "full")]
        { check_dispatch_context(&self.dispatch_claim)?; self.goal_run_complete.set(result.is_ok()); }
        result
    }


    pub fn commands(&self) -> Result<Value> {
        let api: Table = self.lua.globals().get("hrns").map_err(external)?;
        let f: mlua::Function = api.get("command_catalog").map_err(external)?;
        let v = f.call::<mlua::Value>(()).map_err(external)?;
        crate::lua_json::snapshot(&self.lua,v,256*1024)
    }
    pub fn tools(&self) -> Result<Value> {
        #[cfg(feature="full")]
        if self.deployment_ready.get() && let Some(tools)=&self.deployed_tools {return tools.current(&self.lua,None);}
        let api: Table = self.lua.globals().get("hrns").map_err(external)?;
        let f: mlua::Function = api.get("catalog").map_err(external)?;
        let v = f.call::<mlua::Value>(()).map_err(external)?;
        crate::lua_json::snapshot(&self.lua,v,1024*1024)
    }
}

fn bounded_error(text: &str) -> &str {
    let mut end = text.len().min(4096);
    while !text.is_char_boundary(end) {
        end -= 1;
    }
    &text[..end]
}

fn stopped_handoff(effects: &[Value]) -> String {
    let paths: std::collections::BTreeSet<&str> = effects
        .iter()
        .filter(|e| e["kind"] == "write" && e["outcome"] == "applied" && e["changed"] == true)
        .filter_map(|e| e["path"].as_str())
        .collect();
    let unknown = effects.iter().filter(|e| e["outcome"] == "unknown").count();
    let unconfirmed_changes = effects
        .iter()
        .filter(|e| e["kind"] == "write" && e["outcome"] == "applied" && e["changed"].is_null())
        .count();
    let returned = effects
        .iter()
        .filter(|e| e["kind"] == "exec" && e["outcome"] == "returned")
        .count();
    let last_exec = effects
        .iter()
        .rposition(|e| e["kind"] == "exec" && e["outcome"] == "returned");
    let last_write = effects
        .iter()
        .rposition(|e| e["kind"] == "write" && e["outcome"] == "applied" && e["changed"] == true);
    let mut text = format!(
        "Worker stopped without returning a normal finish result. Unknown-outcome records: {unknown}; inspect authoritative state and never blindly replay them. Applied writes with unconfirmed content change: {unconfirmed_changes}. Returned commands: {returned}. Command file effects and behavioral acceptance are not certified. "
    );
    if let Some(index) = last_exec {
        let effect = &effects[index];
        let code = effect["exit_code"]
            .as_i64()
            .map(|n| n.to_string())
            .unwrap_or_else(|| "unknown".to_owned());
        let timeout = effect["timed_out"]
            .as_bool()
            .map(|v| v.to_string())
            .unwrap_or_else(|| "unknown".to_owned());
        text.push_str(&format!(
            "Last returned command: exit_code={code}, timed_out={timeout}. "
        ));
    }
    if last_write.is_some_and(|write| last_exec.is_none_or(|exec| write > exec)) {
        text.push_str("No returned command followed the last confirmed direct content change. ");
    }
    text.push_str("Confirmed direct-change paths (operation evidence, not a final diff): ");
    if paths.is_empty() {
        text.push_str("none. ");
    }
    let mut omitted = 0;
    for path in paths {
        // Quote path data; never copy stdout, stderr or argv into this fallback.
        let quoted = serde_json::to_string(path).expect("string serialization");
        if text.len() + quoted.len() + 2 > 4096 - 256 {
            omitted += 1;
        } else {
            text.push_str(&quoted);
            text.push_str("; ");
        }
    }
    if omitted > 0 {
        text.push_str(&format!(
            "{omitted} additional paths omitted; parent should retain effect records. "
        ));
    }
    text.push_str(
        "Inspect current workspace and verify relevant checks before accepting or continuing.",
    );
    text
}

// Change detection only: not a signature, security check, or package identity.
fn fingerprint(mut hash: u64, name: &str, text: &str) -> u64 {
    for byte in name.bytes().chain([0]).chain(text.bytes()).chain([0]) {
        hash ^= byte as u64;
        hash = hash.wrapping_mul(0x100000001b3);
    }
    hash
}

#[cfg(test)]
mod tests;
