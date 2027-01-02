#[macro_use]
mod error;
#[cfg(feature = "full")]
mod decision;
mod token_usage;
#[cfg(feature = "fan")]
mod fan;
mod candidate;
#[cfg(feature = "full")]
#[path = "control/mod.rs"]
mod controller;
#[cfg(feature = "full")]
mod queue_continuation;
#[cfg(feature = "full")]
mod terminal;
#[cfg(feature = "full")]
mod interactive;
#[cfg(feature = "full")]
mod terminal_frame;
#[cfg(feature = "full")]
mod web;
#[cfg(feature = "full")]
mod steer;
#[cfg(feature = "full")]
mod tailnet;
#[cfg(feature = "full")]
mod computer_evidence;
#[cfg(feature = "full")]
mod desktop;
#[cfg(feature = "full")]
mod web_pipeline;
#[cfg(feature = "full")]
mod web_browser;
#[cfg(feature = "full")]
mod harness_queue;
#[cfg(feature = "full")]
mod repair_queue;
#[cfg(feature = "full")]
mod secret_broker;
#[cfg(feature = "full")]
mod s3_signing;
#[cfg(feature = "full")]
mod browser;
#[cfg(feature = "full")]
mod daemon;
#[cfg(feature = "full")]
mod external_agents;
#[cfg(feature = "full")]
mod goal;
#[cfg(feature = "full")]
mod coordinator;
#[cfg(feature = "full")]
mod coordinator_rpc;
mod config;
mod forms;
mod spawn;
mod effort;
mod confined;
#[cfg(feature = "standard")]
mod skills;
mod environment;
mod executor;
#[cfg(feature = "full")]
mod executor_server;
#[cfg(feature = "full")]
mod docker_executor;
#[cfg(feature = "full")]
mod docker_stage;
#[cfg(feature = "full")]
mod execution_journal;
#[cfg(feature = "full")]
mod ssh_journal;
#[cfg(feature = "full")]
mod scratch;
#[cfg(feature = "full")]
mod fleet;
#[cfg(feature = "http")]
mod http_provider;
#[cfg(feature = "http")]
mod otel;
mod live;
mod provider;
mod responses;
mod prompt_cache;
mod runtime;
#[cfg(feature = "full")]
mod undo;
mod rewind;
mod turn_input;
#[cfg(feature = "full")]
mod doctor;
#[cfg(feature = "full")]
mod update_check;
#[cfg(feature = "full")]
mod approvals;
#[cfg(feature = "full")]
mod mcp_client;
#[cfg(feature = "full")]
mod mcp_security;
#[cfg(feature = "full")]
mod mcp_oauth;
#[cfg(feature = "full")]
mod prompt_images;
#[cfg(all(feature = "full", feature = "http"))]
mod web_fetch;
#[cfg(all(feature = "full", feature = "http"))]
mod servo_browser;
mod lua_json;
mod json_bounds;
#[cfg(feature = "standard")]
mod plugin_binding;
#[cfg(feature = "standard")]
mod plugin_lock;
#[cfg(feature = "standard")]
mod plugin_manager;
#[cfg(feature="full")]
mod deployment_tools;
#[cfg(feature="full")]
mod deployment_snapshot;
#[cfg(feature="full")]
mod deployment_publication;
#[cfg(feature="full")]
mod deployment_parent;
#[cfg(feature = "full")]
mod lua_source;
mod remote;
mod stdio_broker;
mod storage;
mod supervisor;
#[cfg(feature = "full")]
mod parent_artifact_reader;
mod task;
mod trial;
mod unix_transport;
mod workspace;
mod task_roots;
mod task_sandbox;
#[cfg(feature = "full")]
mod mcp;

use crate::error::{Context, Result};
use config::{Args, Config, TaskInput};
use std::{
    io::{self, Read},
    sync::atomic::{AtomicBool, Ordering},
};

static CANCELLED: AtomicBool = AtomicBool::new(false);
/// Set when this process was started with `HRNS_PARENT_PID`, which `follow_parent` removes before parsing.
pub(crate) static PARENT_PID_MARKER: AtomicBool = AtomicBool::new(false);
static JSON_RESULT_EMITTED: AtomicBool = AtomicBool::new(false);
extern "C" fn on_signal(_: libc::c_int) {
    CANCELLED.store(true, Ordering::Relaxed);
}

fn main() {
    #[cfg(all(feature = "full", target_os = "macos"))]
    if std::env::args_os().nth(1).as_deref() == Some(std::ffi::OsStr::new("--desktop-voice")) {
        desktop::voice::helper_main();
        return;
    }
    #[cfg(all(feature = "full", target_os = "macos"))]
    if std::env::args_os().nth(1).as_deref() == Some(std::ffi::OsStr::new("--desktop-overlay")) {
        desktop::overlay_main();
        return;
    }
    #[cfg(all(feature = "full", not(test)))]
    let result = if mcp_client::process::is_invocation() {
        mcp_client::process::supervise()
    } else { entry() };
    #[cfg(any(not(feature = "full"), test))]
    let result = entry();
    if let Err(e) = result {
        if std::env::args().any(|a| a == "--json") && !JSON_RESULT_EMITTED.load(Ordering::Relaxed) {
            println!("{}", serde_json::json!({"error":e.to_string()}));
            #[cfg(feature = "full")]
            let status = if approvals::is_unavailable(e.as_ref()) { "unavailable" } else { "failed" };
            #[cfg(not(feature = "full"))]
            let status = "failed";
            println!("{}",serde_json::json!({"type":"result","status":status,
                "usage":null,"preset":null,"profile":null,"access":null,"read_only":null,"allow_exec":null,
                "model":null,"effort":null,"connection_kind":null,"context_limit_bytes":null}));
        }
        eprintln!("hrns: {e:#}");
        std::process::exit(1);
    }
}

/// A `subagents` child stops when its parent is gone, even after SIGKILL.
fn follow_parent() {
    if std::env::var_os("HRNS_PARENT_PID").is_some() { PARENT_PID_MARKER.store(true, Ordering::Relaxed); }
    let Some(parent) = std::env::var("HRNS_PARENT_PID").ok().and_then(|pid| pid.parse::<i32>().ok()) else { return };
    // SAFETY: only this process is still single-threaded enough to care; nothing here reads the environment concurrently.
    unsafe { std::env::remove_var("HRNS_PARENT_PID") };
    std::thread::spawn(move || loop {
        std::thread::sleep(std::time::Duration::from_secs(1));
        if unsafe { libc::getppid() } != parent {
            CANCELLED.store(true, Ordering::Relaxed);
            std::thread::sleep(std::time::Duration::from_secs(5));
            std::process::exit(1);
        }
    });
}

fn entry() -> Result<()> {
    // Capture the optional controller credential before any watcher threads start.
    // Workers and ordinary commands must never inherit it, even on a direct CLI launch.
    #[cfg(feature = "full")]
    let designer_key = std::io::IsTerminal::is_terminal(&io::stdin())
        .then(|| std::env::var_os("GEMINI_API_KEY")).flatten();
    let command = std::env::args().nth(1);
    if command.as_deref()!=Some("control") {
        unsafe { std::env::remove_var("GEMINI_API_KEY"); }
    }
    follow_parent();
    if command.as_deref()==Some("bundle"){return forms::bundle_store::cli();}
    if let Some(result) = run_subcommand(command.as_deref()) {
        return result;
    }
    let Some(mut args) = Args::parse()? else {
        return Ok(());
    };
    #[cfg(feature = "full")]
    if args.voice && (!interactive_request(&args) || args.web || args.daemon.is_some() || args.rpc
        || args.parent_stdio || args.launched_by_hrns || args.parent_pid_marker
        || std::env::var_os("HRNS_IN_COMMAND").is_some()) {
        bail!("--voice requires the local macOS Full parent TUI");
    }
    crate::task_roots::check(&args.root)?;
    #[cfg(feature = "full")]
    if args.daemon.is_some() {
        args.preset = "full".into();
        let config = Config::load(&args)?;
        plugin_lock::check_startup(&args, &config)?;
        return daemon::run(args, config);
    }
    #[cfg(feature = "full")]
    choose_full_preset(&mut args);
    #[cfg(feature = "full")]
    if args.voice && args.preset != "full" { bail!("--voice requires the Full preset"); }
    if !storage::valid_session(&args.session) {
        bail!("session must be 1–48 letters, digits, hyphens or underscores and cannot use a reserved name");
    }
    let mut config = Config::load(&args)?;
    check_startup(&args, &config)?;
    #[cfg(all(feature = "full", target_os = "macos"))]
    desktop::check_text(&args, &config)?;
    #[cfg(feature = "full")]
    if args.web {
        return web::run(args, config);
    }
    #[cfg(feature = "full")]
    if args.web_queue.is_some() && (args.preset != "full" || !std::io::IsTerminal::is_terminal(&io::stdin())) {
        bail!("--queue requires an interactive Full TUI or --web");
    }
    #[cfg(feature = "full")]
    if interactive_request(&args) && !args.parent_stdio && (args.preset == "full" || !args.bundle.name.is_empty()) {
        if args.selected_extensions().contains(&"orchestrate") && let Some(key)=designer_key {
            let _=terminal::GEMINI_BROKER_KEY.set(key);
        }
        return terminal::run(args, config);
    }
    let task = load_task(&mut args, &mut config)?;
    install_signal_handlers()?;
    #[cfg(feature = "full")]
    let mcp = std::sync::Arc::new(mcp_client::McpConnectionManager::default());
    #[cfg(feature = "full")]
    if let Some(key) = args.approval_context() && !key.live(&args.root)? {
        bail!("approval session ended");
    }
    #[cfg(feature = "full")]
    if args.tui_mcp_refresh {
        let result = interactive::views::McpRefresh::discover(&args, &mcp)?;
        println!("{}", serde_json::json!({"type":"tui_mcp_refreshed","result":result}));
        return Ok(());
    }
    let input = prepare_prompt(&mut args, &config, task.is_some(),
        #[cfg(feature = "full")]
        &mcp,
    )?;
    // Full builds own their default inference route in headless mode too.
    // Task/stdio children retain the transport and authority selected by their parent.
    #[cfg(feature = "full")]
    let _automatic_broker = start_automatic_broker(&mut args, &mut config, task.is_some())?;
    #[cfg(feature = "http")]
    let otel_guard = otel::init(config.otel_endpoint.as_deref(), &args.session, &args.preset);
    let result_config=config.clone();
    #[cfg(not(feature = "full"))]
    let runtime = runtime::Runtime::new(&args, config, &CANCELLED)?;
    #[cfg(feature = "full")]
    let runtime = runtime::Runtime::with_mcp(&args, config, &CANCELLED, mcp)?;
    if let Some(task) = &task {
        let result = runtime.run_task(task);
        println!("{}", serde_json::to_string(&result)?);
        if result["status"] == "failed" || result["status"] == "cancelled" {
            #[cfg(feature = "http")]
            drop(otel_guard);
            std::process::exit(1);
        }
        return Ok(());
    }
    #[cfg(all(feature="full",target_os="macos"))]
    if args.voice_turn {
        let text=&input.as_ref().context("missing voice input")?.user;
        if !runtime.voice_addressed(&result_config,text)? {
            println!("{}",serde_json::json!({"type":"tui_desktop","ignored":true}));
            return Ok(());
        }
        println!("{}",serde_json::json!({"type":"tui_desktop","accepted":text}));
    }
    run_headless(&runtime, &args, &result_config, input.as_ref())
}

/// Runs a named subcommand. `None` means the arguments describe an ordinary run.
/// Order matters: `fan-node` and `fan` start before the plugin environment is captured.
fn run_subcommand(command: Option<&str>) -> Option<Result<()>> {
    #[cfg(feature = "fan")]
    if command == Some("fan-node") {
        return Some(fan::node::serve());
    }
    #[cfg(feature = "full")]
    if command == Some("fan") {
        return Some(fan::parent::run(std::env::args().skip(2)));
    }
    #[cfg(feature = "standard")]
    plugin_lock::capture_environment();
    let command = command?;
    Some(match command {
        #[cfg(target_os = "linux")]
        "__native-task" => task_sandbox::run_internal(std::env::args().skip(2).collect()),
        "env-serve" => environment::serve(std::env::args().skip(2)),
        #[cfg(feature = "full")]
        "executor-serve" => executor_server::run(std::env::args().skip(2)),
        "deployment-binding" => deployment_binding_command(),
        "deployment-status" => deployment_status_command(),
        "mcp" => mcp_command(),
        #[cfg(feature = "full")]
        "approvals" => approvals::cli::run(std::env::args().skip(2)),
        #[cfg(not(feature = "full"))]
        "approvals" => Err(err!("approvals requires the full build feature")),
        "plugin" => plugin_command(),
        "remote-identity" => {
            if std::env::args().len()!=2 { return Some(Err(crate::err!("usage: hrns remote-identity"))); }
            remote::identity()
        }
        "remote-file" => remote::file_command(std::env::args().skip(2).collect()),
        "remote-clean" => remote::clean(std::env::args().skip(2).collect()),
        "remote-run" => remote::run(std::env::args().skip(2).collect()),
        "queue" => queue_command(),
        "coordinator-status" => coordinator_status_command(),
        "coordinator-rpc" => coordinator_rpc_command(),
        "coordinator-client" | "coordinator-client-init" => coordinator_client_command(command),
        #[cfg(feature = "full")]
        "control" => controller::entry(std::env::args().skip(2)),
        "doctor" => doctor_command(),
        "undo" => undo_command(),
        "fleet-plan" => fleet_plan_command(),
        _ => return None,
    })
}

#[cfg(feature = "full")]
fn deployment_binding_command() -> Result<()> {
    let args:Vec<_>=std::env::args_os().skip(2).collect();
    if args.len()!=1 {bail!("usage: hrns deployment-binding PRIVATE_SPEC");}
    println!("{}",coordinator_rpc::prepare_binding(std::path::Path::new(&args[0]))?);
    Ok(())
}

#[cfg(not(feature = "full"))]
fn deployment_binding_command() -> Result<()> {
    bail!("deployment-binding requires the full build feature");
}

#[cfg(feature = "full")]
fn deployment_status_command() -> Result<()> {
    let args:Vec<_>=std::env::args_os().skip(2).collect();
    if args.len()!=1 {bail!("usage: hrns deployment-status GENERATION");}
    println!("{}",deployment_publication::status(std::path::Path::new(&args[0]))?);
    Ok(())
}

#[cfg(not(feature = "full"))]
fn deployment_status_command() -> Result<()> {
    bail!("deployment-status requires the full build feature");
}

#[cfg(feature = "full")]
fn mcp_command() -> Result<()> {
    if matches!(std::env::args().nth(2).as_deref(), Some("login" | "logout")) {
        return mcp_login(std::env::args().skip(2).collect());
    }
    mcp::run(std::env::args().skip(2).collect())
}

#[cfg(not(feature = "full"))]
fn mcp_command() -> Result<()> {
    bail!("mcp requires the full build feature");
}

#[cfg(feature = "standard")]
fn plugin_command() -> Result<()> {
    plugin_manager::run(std::env::args().skip(2).collect())
}

#[cfg(not(feature = "standard"))]
fn plugin_command() -> Result<()> {
    bail!("hrns plugin requires the standard build feature; Minimum takes explicit --plugin files");
}

#[cfg(feature = "full")]
fn queue_command() -> Result<()> {
    daemon::queue_command(std::env::args().skip(2).collect())
}

#[cfg(not(feature = "full"))]
fn queue_command() -> Result<()> {
    bail!("queue requires the full build feature");
}

#[cfg(feature = "full")]
fn coordinator_status_command() -> Result<()> {
    let args: Vec<_> = std::env::args_os().skip(2).collect();
    if args.len() != 2 { bail!("usage: hrns coordinator-status ROOT WORKSPACE"); }
    let workspace = args[1].to_str().ok_or_else(|| crate::err!("workspace identity is not UTF-8"))?;
    let status = coordinator::Coordinator::open_existing(std::path::Path::new(&args[0]))?
        .observe(workspace)?;
    println!("{status}");
    Ok(())
}

#[cfg(not(feature = "full"))]
fn coordinator_status_command() -> Result<()> {
    bail!("coordinator-status requires the full build feature");
}

#[cfg(feature = "full")]
fn coordinator_rpc_command() -> Result<()> {
    coordinator_rpc::run(std::env::args_os().skip(2).collect())
}

#[cfg(not(feature = "full"))]
fn coordinator_rpc_command() -> Result<()> {
    bail!("coordinator-rpc requires the full build feature");
}

#[cfg(feature = "full")]
fn coordinator_client_command(command: &str) -> Result<()> {
    coordinator_rpc::run_client(std::env::args_os().skip(2).collect(), command=="coordinator-client-init")
}

#[cfg(not(feature = "full"))]
fn coordinator_client_command(_command: &str) -> Result<()> {
    bail!("coordinator client requires the full build feature");
}

#[cfg(feature = "full")]
fn doctor_command() -> Result<()> {
    let args: Vec<String> = std::env::args().skip(2).collect();
    let root = match args.as_slice() {
        [] => std::env::current_dir()?,
        [flag, dir] if flag == "--root" => std::path::PathBuf::from(dir),
        _ => bail!("usage: hrns doctor [--root DIR]"),
    };
    for line in doctor::report(&root) { println!("{line}"); }
    Ok(())
}

#[cfg(not(feature = "full"))]
fn doctor_command() -> Result<()> {
    bail!("doctor requires the full build feature");
}

#[cfg(feature = "full")]
fn undo_command() -> Result<()> {
    let args: Vec<String> = std::env::args().skip(2).collect();
    let listing = args.iter().any(|a| a == "--list");
    let rest: Vec<&String> = args.iter().filter(|a| *a != "--list").collect();
    let root = match rest.as_slice() {
        [] => std::env::current_dir()?,
        [flag, dir] if *flag == "--root" => std::path::PathBuf::from(dir),
        _ => bail!("usage: hrns undo [--list] [--root DIR]"),
    };
    if listing {
        let lines = undo::list(&root)?;
        if lines.is_empty() { println!("nothing to undo"); }
        else { println!("recorded runs, newest first (hrns undo puts back run 1):"); }
        for line in lines { println!("  {line}"); }
        return Ok(());
    }
    // A run in progress holds the workspace lock; putting files back under it would race its writes.
    let Some(_held) = crate::confined::Confined::open(&root)?.try_workspace_lock()? else {
        bail!("a run is in progress in this workspace; undo after it ends");
    };
    let lines = undo::restore(&root)?;
    if lines.is_empty() { println!("nothing to undo"); }
    for line in lines { println!("{line}"); }
    println!("command changes are put back only in a small workspace (otherwise listed); the conversation is not rewound");
    Ok(())
}

#[cfg(not(feature = "full"))]
fn undo_command() -> Result<()> {
    bail!("undo requires the full build feature");
}

#[cfg(feature = "full")]
fn fleet_plan_command() -> Result<()> {
    let args: Vec<_> = std::env::args_os().skip(2).collect();
    if args.len() != 1 {
        bail!("usage: hrns fleet-plan FILE");
    }
    fleet::plan_file(std::path::Path::new(&args[0]))
}

#[cfg(not(feature = "full"))]
fn fleet_plan_command() -> Result<()> {
    bail!("fleet-plan requires the full build feature");
}

/// True when nothing asks for headless output and stdin is a terminal.
#[cfg(feature = "full")]
fn interactive_request(args: &Args) -> bool {
    !args.print && !args.json && !args.list_tools && !args.compact && args.task.is_none()
        && std::io::IsTerminal::is_terminal(&io::stdin())
}

/// `--web` and an interactive terminal default to the Full preset unless `--preset` was given.
#[cfg(feature = "full")]
fn choose_full_preset(args: &mut Args) {
    if !args.bundle.name.is_empty(){return;}
    if args.web && !std::env::args().any(|a| a == "--preset") {
        args.bundle.name="web".into();
        args.preset = "full".into();
    }
    if interactive_request(args) && !std::env::args().any(|a| a == "--preset") {
        args.preset = "full".into();
    }
}

/// Checks that need both the arguments and the loaded configuration.
fn check_startup(args: &Args, config: &Config) -> Result<()> {
    if args.access==crate::config::Access::Full && config.exec_network_loopback
        && (args.print || args.rpc) {
        eprintln!("hrns: full 権限では exec_network の制限は適用されません。");
    }
    #[cfg(feature = "full")]
    if args.connection.is_some() && (args.fixture.is_some() || config.base_url_explicit
        || config.broker_socket.is_some() || config.broker_stdio || config.parent_stdio
        || config.executor_stdio) {
        bail!("--connection requires native automatic inference");
    }
    #[cfg(feature = "standard")]
    plugin_lock::check_startup(args, config)?;
    Ok(())
}

/// Loads `--task` and narrows the run's authority to what the task allows.
fn load_task(args: &mut Args, config: &mut Config) -> Result<Option<task::Task>> {
    let task = args
        .task
        .as_ref()
        .map(|input| match input {
            TaskInput::Path(path) => task::Task::load(path, config),
            TaskInput::Pipe(fd) => task::Task::load_pipe(*fd, config),
        })
        .transpose()?;
    if let Some(task) = &task {
        args.read_only |= !task.write;
        args.allow_exec &= task.exec;
        args.task_preserve_git_edits = task.preserve_git_edits;
        if task.preserve_git_edits && (!cfg!(feature="standard") || args.read_only || !args.allow_exec) {
            bail!("preserve_git_edits requires Standard and a writable task with command permission");
        }
    }
    Ok(task)
}

/// Settles the headless prompt from arguments, stdin and MCP mentions, or refuses a run without one.
fn prepare_prompt(args: &mut Args, config: &Config, has_task: bool,
    #[cfg(feature = "full")] mcp: &mcp_client::McpConnectionManager,
) -> Result<Option<turn_input::TurnInput>> {
    #[cfg(feature = "full")]
    if args.rpc && (args.prompt.is_some() || args.stdin_append || args.print) {
        bail!("--rpc takes prompts from turn requests");
    }
    if config.artifact_stdio && !has_task {
        bail!("artifact_stdio requires --task");
    }
    if (config.broker_stdio || config.executor_stdio || config.parent_stdio)
        && args.prompt.is_none()
        && args.turn_handoff.is_none()
        && !args.resume
        && !args.list_tools
        && !args.compact
        && !has_task
    {
        bail!("stdio transports require an explicit prompt argument, --task or --continue");
    }
    #[cfg(feature = "full")]
    if let Some(nonce) = &args.turn_handoff {
        use mcp_security::turn_handoff::{DeferredInput, Handoff};
        let deferred = Handoff::consume(&args.root, &args.session, nonce)?;
        let mut input = match deferred.input {
            DeferredInput::Text { user, attachments } => turn_input::TurnInput {
                user, original: deferred.original, attachments,
            },
            DeferredInput::Prompt(request) => {
                use mcp_security::dispatcher::{Caller, Scope};
                let scope = Scope::session(args, Caller::Prompt)?;
                turn_input::TurnInput::external(deferred.original, vec![request.execute(mcp, &scope)?])
            }
        };
        args.mcp_mentions = expand_turn_mentions(mcp, args, &mut input)?;
        return Ok(Some(input));
    }
    let mut stdin_attachment = None;
    if args.stdin_append {
        if args.prompt.is_none() { bail!("--stdin adds standard input to a prompt argument; give one"); }
        let mut input = String::new();
        io::stdin().take(config.context_bytes as u64 / 2 + 1).read_to_string(&mut input)?;
        if input.len() > config.context_bytes / 2 { bail!("stdin input exceeds context limit"); }
        let input = input.replace("</stdin>", "&lt;/stdin&gt;");
        stdin_attachment = Some(format!("<stdin>\n{input}\n</stdin>"));
    }
    if args.print && args.prompt.is_none() && !args.list_tools && !args.resume && !has_task {
        let mut input = String::new();
        io::stdin()
            .take(config.context_bytes as u64 / 2 + 1)
            .read_to_string(&mut input)?;
        if input.len() > config.context_bytes / 2 {
            bail!("stdin prompt exceeds context limit");
        }
        if input.trim().is_empty() {
            bail!("-p requires a prompt argument or nonempty stdin");
        }
        args.prompt = Some(input);
    }
    if args.prompt.is_none() && !args.compact && !args.list_tools && !args.resume && !has_task && !args.rpc
    {
        bail!("headless only: use hrns -p 'task', pipe input to hrns -p, or use --help");
    }
    let Some(prompt) = args.prompt.as_ref() else { return Ok(None) };
    let mut input = if !args.followup_ids.is_empty() && args.tui_ask_worker {
        turn_input::TurnInput::external(None, vec![prompt.clone()])
    } else {
        turn_input::TurnInput::typed(prompt.clone())
    };
    input.attachments.extend(stdin_attachment);
    #[cfg(feature = "full")]
    #[cfg(target_os = "macos")]
    if args.voice_turn || !args.desktop_text.is_empty() { return Ok(Some(input)); }
    #[cfg(feature = "full")]
    if !has_task { args.mcp_mentions = expand_turn_mentions(mcp, args, &mut input)?; }
    Ok(Some(input))
}

#[cfg(feature = "full")]
fn expand_turn_mentions(mcp: &mcp_client::McpConnectionManager, args: &Args, input: &mut turn_input::TurnInput)
    -> Result<Vec<mcp_security::dispatcher::Mention>>
{
    use mcp_security::dispatcher::{Caller, Scope};
    if args.access != config::Access::Full || !args.selected_extensions().contains(&"mcp_servers") {
        return Ok(Vec::new());
    }
    mcp_client::check_prompt_approval(&args.root, &input.user)?;
    if !input.user.contains('@') { return Ok(Vec::new()); }
    let scope = Scope::session(args, Caller::Mention)?;
    let (attachment, mentions) = mcp_client::add_resource_mentions(mcp, &scope, &input.user)?;
    if let Some(attachment) = attachment.strip_prefix("\n\n") {
        input.attachments.push(attachment.to_owned());
    }
    Ok(mentions)
}

/// The handler performs only an atomic store; cleanup happens in normal execution.
fn install_signal_handlers() -> Result<()> {
    unsafe {
        let mut action: libc::sigaction = std::mem::zeroed();
        action.sa_sigaction = on_signal as *const () as usize;
        libc::sigemptyset(&mut action.sa_mask);
        for signal in [libc::SIGINT, libc::SIGTERM, libc::SIGHUP] {
            if libc::sigaction(signal, &action, std::ptr::null_mut()) != 0 {
                return Err(io::Error::last_os_error().into());
            }
        }
    }
    Ok(())
}

/// Starts the saved connection's broker when no fixture, task or explicit transport chose a route.
/// The returned process must live until the run ends.
#[cfg(feature = "full")]
fn start_automatic_broker(args: &mut Args, config: &mut Config, has_task: bool) -> Result<Option<terminal::Process>> {
    if !(args.fixture.is_none() && !has_task && !args.list_tools
        && !config.base_url_explicit && config.broker_socket.is_none()
        && !config.broker_stdio && !config.parent_stdio && !config.executor_stdio) {
        return Ok(None);
    }
    config.use_full_auto_broker_budgets(args)?;
    let home=std::path::PathBuf::from(std::env::var_os("HOME").context("HOME is required for connections")?);
    let (id,saved_model)=match args.connection.as_deref() {
        Some(id)=>(id.to_owned(),None),
        None=>{let (id,_,model)=crate::controller::connections::selection(&home)?;(id,model)},
    };
    if args.model.is_none() && config.model.is_empty() && let Some(model)=saved_model {
        config.model=model.clone();args.model=Some(model);
    }
    let model = if config.model.is_empty() { config::DEFAULT_MODEL } else { &config.model };
    crate::controller::connections::validate_model(&home,&id,model)?;
    config.interactive_connection=Some(id);
    let (process, path) = terminal::broker_with_budget(config,model,None,config.designer_enabled(args),config.computer_enabled(args))?;
    args.config = Some(path);
    *config = Config::load(args)?;
    Ok(Some(process))
}

/// The headless actions after the runtime exists: listings, compaction, a prompt or `--continue`.
fn run_headless(runtime: &runtime::Runtime, args: &Args, result_config: &Config,
    input: Option<&turn_input::TurnInput>) -> Result<()> {
    #[cfg(feature="full")]
    if args.deployment_snapshot.is_some() {
        println!("{}",serde_json::to_string(&runtime.deployment_snapshot()?)?);
        return Ok(());
    }
    #[cfg(feature = "full")]
    if args.rpc {
        return rpc_loop(runtime, args);
    }
    if args.list_commands {
        println!("{}", serde_json::to_string(&runtime.commands()?)?);
        return Ok(());
    }
    if args.list_tools {
        println!("{}", serde_json::to_string_pretty(&runtime.tools()?)?);
        return Ok(());
    }
    if args.compact {
        let result = runtime.compact()?;
        if !args.json {
            println!("{result}");
        }
        if args.prompt.is_none() && !args.resume {
            return Ok(());
        }
    }
    if let Some(input) = input {
        let result = match runtime.run_input(input) {
            Ok(result) => result,
            Err(error) => {
                if args.json {
                    print_failed_run(runtime, args, result_config);
                }
                return Err(error);
            }
        };
        if !args.json {
            println!("{result}");
            runtime.print_usage_line();
        }
        return finish_turn(runtime, args, result_config, &result);
    }
    if args.resume {
        let result = match runtime.resume() {
            Ok(result) => result,
            Err(error) => {
                if args.json {
                    print_failed_run(runtime, args, result_config);
                }
                return Err(error);
            }
        };
        if !args.json {
            println!("{result}");
        }
        return finish_turn(runtime, args, result_config, &result);
    }
    Ok(())
}

/// Why a finished turn stopped short, as `(status, reason)`; `None` when it completed.
fn turn_stop(runtime: &runtime::Runtime) -> Option<(&'static str, &'static str)> {
    if runtime.policy_approval_required() {
        return Some(("blocked", "approval_required"));
    }
    if let Some(reason)=runtime.session_stop_reason() {
        return Some(("partial", reason));
    }
    #[cfg(feature = "full")]
    if runtime.token_budget_stopped() {
        return Some(("partial", "local_token_threshold"));
    }
    runtime.broker_budget_stop_reason()
        .filter(|reason| cfg!(feature="full") || *reason=="provider_usage_limit")
        .map(|reason| ("partial", reason))
}

/// Reports a finished turn: a stopped turn prints its outcome under `--json` and fails with the response.
fn finish_turn(runtime: &runtime::Runtime, args: &Args, result_config: &Config, result: &str) -> Result<()> {
    if let Some((status, reason)) = turn_stop(runtime) {
        if args.json {
            println!("{}", serde_json::json!({"type":"agent_outcome","status":status,
                "reason":reason,"response":result}));
            print_json_result(runtime,args,result_config,status);
        }
        bail!("{result}");
    }
    if args.json {print_json_result(runtime,args,result_config,"completed");}
    Ok(())
}

fn print_failed_run(runtime: &runtime::Runtime, args: &Args, config: &Config) {
    let (status, reason, result) = if CANCELLED.load(Ordering::Relaxed) {
        ("unknown", "interrupted", "failed")
    } else if runtime.session_stop_reason() == Some("provider_invalid_request") {
        ("failed", "provider_invalid_request", "failed")
    } else if let Some(reason @ ("local_request_limit" | "local_turn_limit")) = runtime.session_stop_reason() {
        ("partial", reason, "partial")
    } else {
        ("unknown", "runtime_error", "failed")
    };
    println!("{}", serde_json::json!({"type":"agent_outcome","status":status,"reason":reason}));
    print_json_result(runtime, args, config, result);
}

fn print_json_result(runtime:&runtime::Runtime,args:&Args,config:&Config,status:&str) {
    let connection_kind=if args.fixture.is_some(){"fixture"}
        else if let Some(kind)=config.connection_kind.as_deref(){kind}
        else if config.base_url_explicit{"chat_completions"}
        else if config.broker_socket.is_some() || config.broker_stdio{"broker"}
        else {"none"};
    println!("{}",serde_json::json!({"type":"result","status":status,
        "usage":runtime.usage_snapshot(),"bundle":args.bundle_name(),"preset":args.preset,"profile":crate::config::PROFILE,"access":args.access.as_str(),
        "read_only":args.read_only,"allow_exec":args.allow_exec,
        "model":if config.model.is_empty(){None}else{Some(config.model.as_str())},
        "effort":config.model_options["reasoning_effort"].as_str().unwrap_or("default"),
        "connection_kind":connection_kind,"context_limit_bytes":config.context_bytes}));
    JSON_RESULT_EMITTED.store(true,Ordering::Relaxed);
}

/// `hrns --rpc`: one long-lived session driven by JSON lines on stdin. Each request is
/// `{"id":…,"method":"turn"|"status"|"shutdown","params":{…}}`. A turn streams the same
/// events `--json` prints, then answers `{"id":…,"result":{"response":…}}` or `{"id":…,"error":…}`.
/// Turns run one at a time; the session is the ordinary saved session.
#[cfg(feature = "full")]
fn rpc_loop(runtime: &runtime::Runtime, args: &Args) -> Result<()> {
    use std::io::{BufRead, Write};
    let reply = |value: serde_json::Value| -> Result<()> {
        let mut out = io::stdout().lock();
        writeln!(out, "{value}")?;
        out.flush()?;
        Ok(())
    };
    reply(serde_json::json!({"type":"rpc_ready","version":1,"methods":["turn","status","shutdown"]}))?;
    for line in io::stdin().lock().lines() {
        let line = line?;
        if line.trim().is_empty() { continue; }
        if line.len() > 1024 * 1024 { reply(serde_json::json!({"id":null,"error":"request exceeds 1 MiB"}))?; continue; }
        let request: serde_json::Value = match serde_json::from_str(&line) {
            Ok(value) => value,
            Err(_) => { reply(serde_json::json!({"id":null,"error":"request is not JSON"}))?; continue; }
        };
        let id = request["id"].clone();
        match request["method"].as_str() {
            Some("turn") => {
                let Some(prompt) = request["params"]["prompt"].as_str().filter(|p| !p.trim().is_empty()) else {
                    reply(serde_json::json!({"id":id,"error":"turn needs params.prompt"}))?;
                    continue;
                };
                CANCELLED.store(false, Ordering::Relaxed);
                match runtime.run_rpc_turn(args, prompt) {
                    Ok(response) => reply(serde_json::json!({"id":id,"result":{"response":response,
                        "budget_stopped":runtime.broker_budget_stopped()}}))?,
                    #[cfg(feature = "full")]
                    Err(error) if approvals::is_unavailable(error.as_ref()) =>
                        reply(serde_json::json!({"id":id,"status":"unavailable","error":error.to_string()}))?,
                    Err(error) => reply(serde_json::json!({"id":id,"error":error.to_string()}))?,
                }
            }
            Some("status") => reply(serde_json::json!({"id":id,"result":{"tools":runtime.tools()?.as_array().map_or(0, Vec::len)}}))?,
            Some("shutdown") => { reply(serde_json::json!({"id":id,"result":{}}))?; return Ok(()); }
            _ => reply(serde_json::json!({"id":id,"error":"unknown method"}))?,
        }
    }
    Ok(())
}


/// `hrns mcp login NAME [--root DIR] [--no-browser]` and `hrns mcp logout NAME [--root DIR]`.
#[cfg(feature = "full")]
fn mcp_login(args: Vec<String>) -> error::Result<()> {
    let (mut name, mut root, mut browser) = (None, std::path::PathBuf::from("."), true);
    let mut rest = args[1..].iter();
    while let Some(arg) = rest.next() {
        match arg.as_str() {
            "--root" => root = rest.next().context("--root needs a directory")?.into(),
            "--no-browser" => browser = false,
            other if name.is_none() && !other.starts_with('-') => name = Some(other.to_owned()),
            other => bail!("unknown argument {other}"),
        }
    }
    let name = name.context("usage: hrns mcp login|logout NAME [--root DIR] [--no-browser]")?;
    let root = root.canonicalize()?;
    if args[0] == "logout" {
        let entry = mcp_client::oauth_logout_target(&root, &name)?;
        println!("{}", if mcp_oauth::logout(&entry)? { format!("Signed out of {name}.") } else { format!("{name} had no sign-in.") });
        return Ok(());
    }
    let (entry, spec) = mcp_client::oauth_target(&root, &name)?;
    mcp_oauth::login(&name, &entry, &spec, browser, || {
        let (_, current) = mcp_client::oauth_target(&root, &name)?;
        if current != spec { bail!("MCP server configuration changed during sign-in"); }
        Ok(())
    })
}
