pub(crate) mod input;
use crate::{error::{Context, Result}, storage::read_bounded};
use serde_json::{Value, json};
use std::path::PathBuf;

pub(crate) const MAX_DOCKER_MEMORY_MIB: u64 = 2048;
pub(crate) const MAX_DOCKER_WORKSPACE_MIB: u64 = 1024;
pub(crate) const DEFAULT_MODEL: &str = "gpt-6.1-sol";

#[cfg(feature = "full")]
const DEFAULT_DESKTOP_CALL_TIMEOUT_MS: u64 = 15_000;

const DEFAULT_PRESET: &str = if cfg!(feature = "standard") {
    "standard"
} else {
    "minimum"
};

#[derive(Clone, Debug)]
pub enum TaskInput {
    Path(PathBuf),
    Pipe(i32),
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum ModelSource { None, Environment, Option }

/// The only request profile. `--profile core` is still accepted for old callers.
pub const PROFILE: &str = "core";

#[derive(Clone, Copy, Debug, Eq, PartialEq, Ord, PartialOrd)]
pub enum Access { Hermetic, Workspace, Full }

impl Access {
    pub fn parse(value:&str)->Result<Self> {
        match value {
            "hermetic"=>Ok(Self::Hermetic),
            "workspace"=>Ok(Self::Workspace),
            "full"=>Ok(Self::Full),
            _=>bail!("invalid access; choose hermetic, workspace or full"),
        }
    }
    pub fn as_str(self)->&'static str {
        match self {Self::Hermetic=>"hermetic",Self::Workspace=>"workspace",Self::Full=>"full"}
    }
}

#[derive(Clone, Debug)]
pub struct Args {
    pub root: PathBuf,
    pub preset: String,
    pub(crate) bundle:crate::forms::bundle_store::Bundle,
    config_input:Option<Value>,
    pub(crate) followup_ids:Vec<String>,
    pub(crate) explicit_standard:Option<bool>,
    pub core_preserve_exec_schema: bool,
    pub task_preserve_git_edits: bool,
    pub session: String,
    #[cfg(feature = "full")]
    pub(crate) mcp_mentions: Vec<crate::mcp_security::dispatcher::Mention>,
    #[cfg(feature = "full")]
    pub(crate) mcp_disclosure: Option<String>,
    pub checkpoint_slots: bool,
    pub config: Option<PathBuf>,
    pub config_fd: Option<i32>,
    pub parent_stdio: bool,
    pub candidate_validator: Option<PathBuf>,
    pub live_plugin: Option<String>,
    pub plugin: Vec<PathBuf>,
    pub policy: Option<String>,
    pub flow: Option<PathBuf>,
    #[cfg(feature = "full")]
    pub voice: bool,
    #[cfg(all(feature = "full", target_os = "macos"))]
    pub desktop_text: Vec<String>,
    #[cfg(all(feature = "full", target_os = "macos"))]
    pub voice_file: Option<PathBuf>,
    #[cfg(all(feature = "full", target_os = "macos"))]
    pub voice_times: Option<[u64; 2]>,
    #[cfg(all(feature = "full", target_os = "macos"))]
    pub voice_turn: bool,
    #[cfg(all(feature = "full", target_os = "macos"))]
    pub voice_frame: Option<std::sync::Arc<Vec<u8>>>,
    pub web: bool,
    pub web_port: u16,
    /// One HTTPS origin a reverse proxy presents for the loopback Web UI.
    pub web_origin: Option<String>,
    /// Reuse the Web capability stored in the workspace's private state, so the URL survives a restart.
    pub web_keep_url: bool,
    pub web_link_fd: Option<i32>,
    /// HTTPS port on the tailnet for `--tailnet` (0: 443 if free, else the next free one); None when off.
    pub tailnet: Option<u16>,
    pub web_queue: Option<PathBuf>,
    pub queue_workspace_id: Option<String>,
    pub queue_node_id: Option<String>,
    pub tui_queue_worker: Option<PathBuf>,
    pub tui_queue_policy: Option<String>,
    pub tui_ask_worker: bool,
    pub(crate) web_worker: bool,
    #[cfg(all(feature = "full", target_os = "macos"))]
    pub(crate) desktop_grant: Option<crate::desktop::WebGrant>,
    pub tui_approval_session: Option<String>,
    pub tui_mcp_refresh: bool,
    pub(crate) turn_handoff: Option<String>,
    #[allow(dead_code)]
    pub ui_skills: bool,
    pub queue_autostart: bool,
    pub daemon: Option<PathBuf>,
    pub daemon_policy: Option<PathBuf>,
    pub daemon_wakes: usize,
    pub extensions: Option<Vec<String>>,
    #[allow(dead_code)]
    pub excluded_extensions:std::collections::BTreeSet<String>,
    #[cfg(feature = "full")]
    pub extensions_selection: Option<String>,
    pub lua_dir: Option<PathBuf>,
    pub model: Option<String>,
    pub model_source: ModelSource,
    pub effort: Option<String>,
    pub connection: Option<String>,
    pub base_url: Option<String>,
    pub allow_exec: bool,
    pub read_only: bool,
    pub access: Access,
    pub access_explicit: bool,
    pub launched_by_hrns: bool,
    #[allow(dead_code)]
    pub(crate) parent_pid_marker: bool,
    pub json: bool,
    /// Long-lived JSON-lines request loop on stdio (Full).
    pub rpc: bool,
    pub list_tools: bool,
    /// `--stdin`: standard input is appended to the prompt argument (as `git diff | hrns -p "review" --stdin`).
    pub stdin_append: bool,
    /// `--output-last-message FILE`: the run's final answer is also written to FILE (as Codex exec does).
    pub output_last_message: Option<PathBuf>,
    /// `--append-system-prompt TEXT`: added to the system prompt for this invocation (as in Claude Code).
    pub append_system_prompt: Option<String>,
    /// `--max-turns`, `--max-requests`, `--max-tokens`: this invocation's limits, never above the configured ones.
    pub limit_turns: Option<usize>,
    pub limit_requests: Option<usize>,
    pub limit_tokens: Option<usize>,
    pub list_commands: bool,
    pub deployment_snapshot: Option<PathBuf>,
    pub deployment_output: Option<PathBuf>,
    pub compact: bool,
    pub fixture: Option<PathBuf>,
    pub prompt: Option<String>,
    pub print: bool,
    pub resume: bool,
    pub task: Option<TaskInput>,
    pub workspace_lock_fd: Option<i32>,
}

impl Args {
    pub fn parse() -> Result<Option<Self>> {
        Self::parse_inner(true,with_env_extensions(std::env::args().skip(1).collect(),
            std::env::var("HRNS_EXTENSIONS").ok()).into_iter())
    }

    pub fn parse_from(args: impl Iterator<Item=String>) -> Result<Option<Self>> {Self::parse_inner(false,args)}
    pub fn bundle_name(&self)->&str{if self.bundle.name.is_empty(){&self.preset}else{&self.bundle.name}}
    fn parse_inner(real:bool,mut args: impl Iterator<Item=String>) -> Result<Option<Self>> {
        let mut preset=false;
        let mut bundle=None;
        let env_model=std::env::var("HRNS_MODEL").ok();
        let mut a = Self {
            root: PathBuf::from("."),
            preset: DEFAULT_PRESET.into(),
            bundle:Default::default(),config_input:None,followup_ids:vec![],explicit_standard:None,
            core_preserve_exec_schema: false,
            task_preserve_git_edits: false,
            session: "main".into(),
            #[cfg(feature = "full")]
            mcp_mentions: Vec::new(),
            #[cfg(feature = "full")]
            mcp_disclosure: None,
            checkpoint_slots: false,
            config: None,
            config_fd: None,
            parent_stdio: false,
            candidate_validator: None,
            live_plugin: None,
            plugin: vec![],
            policy: None,
            flow: None,
            #[cfg(feature = "full")]
            voice: false,
            #[cfg(all(feature = "full", target_os = "macos"))]
            desktop_text: vec![],
            #[cfg(all(feature = "full", target_os = "macos"))]
            voice_file: None,
            #[cfg(all(feature = "full", target_os = "macos"))]
            voice_times: None,
            #[cfg(all(feature = "full", target_os = "macos"))]
            voice_turn: false,
            #[cfg(all(feature = "full", target_os = "macos"))]
            voice_frame: None,
            web: false,
            web_port: 0,
            web_origin: None,
            web_keep_url: false,
            web_link_fd: None,
            tailnet: None,
            web_queue: None,
            queue_workspace_id: None,
            queue_node_id: None,
            tui_queue_worker: None,
            tui_queue_policy: None,
            tui_ask_worker: false,
            web_worker:false,
            #[cfg(all(feature = "full", target_os = "macos"))]
            desktop_grant: None,
            tui_approval_session: None,
            tui_mcp_refresh: false,
            turn_handoff: None,
            ui_skills: false,
            queue_autostart: true,
            daemon: None,
            daemon_policy: None,
            daemon_wakes: 0,
            extensions: None,
            excluded_extensions:Default::default(),
            #[cfg(feature = "full")]
            extensions_selection: None,
            lua_dir: None,
            model_source: if env_model.is_some() {ModelSource::Environment} else {ModelSource::None},
            model: env_model,
            effort: std::env::var("HRNS_EFFORT").ok(),
            connection: None,
            base_url: std::env::var("HRNS_BASE_URL").ok(),
            allow_exec: true,
            read_only: false,
            access: Access::Hermetic,
            access_explicit: false,
            launched_by_hrns: std::env::var_os(crate::spawn::LAUNCHED).is_some(),
            parent_pid_marker: std::env::var_os("HRNS_PARENT_PID").is_some()
                || crate::PARENT_PID_MARKER.load(std::sync::atomic::Ordering::Relaxed),
            json: false,
            rpc: false,
            list_tools: false,
            stdin_append: false,
            output_last_message: None,
            append_system_prompt: None,
            limit_turns: None,
            limit_requests: None,
            limit_tokens: None,
            list_commands: false,
            deployment_snapshot: None,
            deployment_output: None,
            compact: false,
            fixture: None,
            prompt: None,
            print: false,
            resume: false,
            task: None,
            workspace_lock_fd: None,
        };
        while let Some(flag) = args.next() {
            let mut value = || {
                args.next()
                    .ok_or_else(|| crate::err!("{flag} requires a value"))
            };
            match flag.as_str() {
                "--root" => a.root = value()?.into(),
                "--output-last-message" => a.output_last_message = Some(value()?.into()),
                flag @ ("--max-turns" | "--max-requests" | "--max-tokens") => {
                    let n: usize = value()?.parse().map_err(|_| err!("{flag} takes a positive number"))?;
                    if n == 0 { bail!("{flag} takes a positive number"); }
                    match flag { "--max-turns" => a.limit_turns = Some(n), "--max-requests" => a.limit_requests = Some(n), _ => a.limit_tokens = Some(n) }
                }
                "--append-system-prompt" => {
                    let text: String = value()?;
                    if text.len() > 16 * 1024 { bail!("--append-system-prompt is limited to 16 KiB"); }
                    a.append_system_prompt = Some(text);
                }
                #[cfg(all(feature = "full", target_os = "macos"))]
                "--desktop-text" => {
                    if a.desktop_text.len() >= 4 { bail!("at most four --desktop-text apps"); }
                    a.desktop_text.push(value()?);
                }
                #[cfg(all(feature = "full", target_os = "macos"))]
                "--voice-file" => {
                    a.voice_file = Some(value()?.into());
                    a.voice = true;
                }
                #[cfg(all(feature = "full", target_os = "macos"))]
                "--voice" => a.voice = true,
                #[cfg(not(all(feature = "full", target_os = "macos")))]
                "--voice" => bail!("--voice requires the macOS Full parent TUI"),
                "--web" => a.web = true,
                "--web-queue" | "--queue" => a.web_queue = Some(value()?.into()),
                "--queue-workspace-id" => {
                    if a.queue_workspace_id.is_some() { bail!("--queue-workspace-id may be specified only once"); }
                    a.queue_workspace_id = Some(value()?);
                }
                "--queue-node-id" => {
                    if a.queue_node_id.is_some() { bail!("--queue-node-id may be specified only once"); }
                    a.queue_node_id = Some(value()?);
                }
                "--tui-queue-worker" => a.tui_queue_worker = Some(value()?.into()),
                "--tui-queue-policy" => a.tui_queue_policy = Some(value()?),
                "--tui-approval-session" => a.tui_approval_session = Some(value()?),
                "--tui-mcp-refresh" => a.tui_mcp_refresh = true,
                #[cfg(feature = "full")]
                "--mcp-disclosure" => {
                    let mode = value()?;
                    if !matches!(mode.as_str(), "adaptive" | "eager" | "deferred") {
                        bail!("MCP disclosure must be adaptive, eager, or deferred");
                    }
                    a.mcp_disclosure = Some(mode);
                }
                "--mcp-turn-input" => a.turn_handoff = Some(value()?),
                "--no-queue-autostart" => a.queue_autostart = false,
                "--web-port" => a.web_port = value()?.parse().context("invalid Web port")?,
                "--web-origin" => a.web_origin = Some(web_origin(&value()?)?),
                "--web-link-fd" => {
                    if a.web_link_fd.is_some() {
                        bail!("select one Web link descriptor");
                    }
                    let input = value()?;
                    a.web_link_fd = Some(input.parse::<i32>().ok()
                        .filter(|fd| *fd >= 3 && input.bytes().all(|b| b.is_ascii_digit()))
                        .ok_or_else(|| crate::err!("--web-link-fd requires a pipe descriptor of at least 3"))?);
                }
                "--web-keep-url" => a.web_keep_url = true,
                "--tailnet" => a.tailnet = Some(a.tailnet.unwrap_or(0)),
                "--tailnet-port" => a.tailnet = Some(match value()?.parse::<u16>() {
                    Ok(port) if port != 0 => port,
                    _ => bail!("invalid --tailnet-port"),
                }),
                "--daemon" => a.daemon = Some(value()?.into()),
                "--daemon-policy" => a.daemon_policy = Some(value()?.into()),
                "--daemon-wakes" => a.daemon_wakes = value()?.parse().context("invalid wake count")?,
                "--preset" => {preset=true;a.preset=value()?;}
                "--bundle"|"--bundle-file"=>{if bundle.replace(value()?).is_some(){bail!("duplicate --bundle")}}
                "--profile" => if value()? != PROFILE {
                    bail!("the classic profile was removed; core is the only profile");
                },
                "--session" => a.session = value()?,
                "--checkpoint-slots" => {
                    if !cfg!(feature = "full") { bail!("--checkpoint-slots requires Full"); }
                    a.checkpoint_slots = true;
                }
                "--config" => {
                    if a.config.is_some() || a.config_fd.is_some() {
                        bail!("select one config source");
                    }
                    a.config = Some(value()?.into());
                }
                "--config-fd" => {
                    if a.config.is_some() || a.config_fd.is_some() {
                        bail!("select one config source");
                    }
                    let input = value()?;
                    a.config_fd = Some(
                        input
                            .parse::<i32>()
                            .ok()
                            .filter(|fd| *fd >= 3 && input.bytes().all(|b| b.is_ascii_digit()))
                            .ok_or_else(|| {
                                crate::err!("--config-fd requires a pipe descriptor of at least 3")
                            })?,
                    );
                }
                "--parent-stdio" => a.parent_stdio = true,
                "--candidate-validator" => {
                    if a.candidate_validator.is_some() {
                        bail!("--candidate-validator may be specified only once");
                    }
                    a.candidate_validator = Some(value()?.into());
                }
                "--live-plugin" => {
                    if a.live_plugin.is_some() {
                        bail!("--live-plugin may be specified only once");
                    }
                    a.live_plugin = Some(value()?);
                }
                "--plugin" => a.plugin.push(value()?.into()),
                "--policy" => {
                    if a.policy.is_some() {bail!("--policy may be specified only once");}
                    a.policy=Some(value()?);
                }
                "--flow" => {
                    if a.flow.is_some() {
                        bail!("--flow may be specified only once");
                    }
                    a.flow = Some(value()?.into());
                }
                "--extensions" => {
                    if a.extensions.is_some() {
                        bail!("--extensions may be specified only once");
                    }
                    let names = value()?;
                    if names=="none"{a.excluded_extensions.insert("skills".into());}
                    #[cfg(feature = "full")]
                    {
                        a.extensions_selection = Some(names.clone());
                    }
                    let names: Vec<String> = if names == "none" {
                        vec![]
                    } else {
                        names.split(',').map(str::to_owned).collect()
                    };
                    a.extensions = Some(names);
                }
                "--lua-dir" => a.lua_dir = Some(value()?.into()),
                "--model" | "-m" => {a.model = Some(value()?);a.model_source=ModelSource::Option;},
                "--effort" => a.effort = Some(value()?),
                "--connection" => {
                    if a.connection.is_some() { bail!("--connection may be specified only once"); }
                    a.connection = Some(value()?);
                }
                "--base-url" => a.base_url = Some(value()?),
                "--fixture" => a.fixture = Some(value()?.into()),
                "--workspace-lock-fd" => {
                    if a.workspace_lock_fd.is_some() {
                        bail!("--workspace-lock-fd may be specified only once");
                    }
                    let input = value()?;
                    a.workspace_lock_fd = Some(
                        input
                            .parse::<i32>()
                            .ok()
                            .filter(|fd| *fd >= 3 && input.bytes().all(|b| b.is_ascii_digit()))
                            .ok_or_else(|| {
                                crate::err!(
                                    "--workspace-lock-fd requires a descriptor of at least 3"
                                )
                            })?,
                    );
                }
                "--task" | "--task-fd" => {
                    if a.task.is_some() {
                        bail!("specify exactly one --task or --task-fd input");
                    }
                    let input = value()?;
                    a.task = Some(if flag == "--task" {
                        TaskInput::Path(input.into())
                    } else {
                        let fd = input
                            .parse::<i32>()
                            .ok()
                            .filter(|fd| {
                                *fd >= 3
                                    && !input.is_empty()
                                    && input.bytes().all(|b| b.is_ascii_digit())
                            })
                            .ok_or_else(|| {
                                crate::err!("--task-fd requires a pipe descriptor of at least 3")
                            })?;
                        TaskInput::Pipe(fd)
                    });
                }
                "--allow-exec" => a.allow_exec = true,
                "--no-exec" => a.allow_exec = false,
                "--read-only" => a.read_only = true,
                "--access" => {
                    if a.access_explicit {bail!("--access may be specified only once");}
                    a.access = Access::parse(&value()?)?;
                    a.access_explicit = true;
                },
                "--json" => a.json = true,
                "--rpc" => {
                    if !cfg!(feature = "full") { bail!("--rpc requires Full"); }
                    a.rpc = true;
                    a.json = true;
                }
                "--list-tools" => a.list_tools = true,
                "--stdin" => a.stdin_append = true,
                "--list-commands" => {a.list_tools = true; a.list_commands = true;},
                "--deployment-snapshot" => {
                    if !cfg!(feature="full") || a.deployment_snapshot.is_some() {
                        bail!("--deployment-snapshot requires Full and may be specified once");
                    }
                    a.deployment_snapshot=Some(value()?.into());a.list_tools=true;
                },
                "--deployment-output" => {
                    if !cfg!(feature="full") || a.deployment_output.is_some() {
                        bail!("--deployment-output requires Full and may be specified once");
                    }
                    a.deployment_output=Some(value()?.into());
                },
                "--compact" => a.compact = true,
                "--print" | "-p" => a.print = true,
                "--continue" => a.resume = true,
                "--version" | "-V" => {
                    println!("hrns {} ({})", env!("CARGO_PKG_VERSION"), env!("HRNS_COMMIT"));
                    return Ok(None);
                }
                "--help" | "-h" => {
                    println!("{}", help_text());
                    return Ok(None);
                }
                "--" => {
                    let text = args.collect::<Vec<_>>().join(" ");
                    if a.prompt.is_some() || text.is_empty() {
                        bail!("expected one prompt");
                    }
                    a.prompt = Some(text);
                    break;
                }
                s if s.starts_with('-') => bail!("unknown option {s}; use --help"),
                _ => {
                    if a.prompt.is_some() {
                        bail!("quote the prompt as one argument");
                    }
                    a.prompt = Some(flag);
                }
            }
        }
        if real && let Some(path)=&a.config {
            a.config_input=Some(crate::json_bounds::parse(read_bounded(path,16384)?.as_bytes())?);
        }
        if real && !a.launched_by_hrns && a.task.is_none() && bundle.is_none() && !preset {
            bundle=std::env::var("HRNS_BUNDLE").ok().or_else(||a.config_input.as_ref()?.get("bundle")?.as_str().map(str::to_owned));
        }
        if let Some(spec)=bundle{
            if preset {bail!("cannot combine --bundle and --preset")}
            (a.bundle,a.preset)=crate::forms::bundle_store::Bundle::load(&spec)?;
        }
        if !["minimum", "standard", "full"].contains(&a.preset.as_str()) {
            bail!("unknown preset");
        }
        if real && !a.allow_exec && !a.read_only && a.task.is_none() && !a.list_tools
            && crate::storage::valid_session(&a.session) && a.root.join(".hrns").is_dir(){
            a.core_preserve_exec_schema=crate::storage::Storage::load_snapshot(&a.root,&a.session)?
                .is_some_and(|s|s["session_plan"]["schema_version"]==1 && s["session_plan"]["preserve_exec_schema"]==true);
        }
        if !a.bundle.layers.is_empty(){
            a.bundle.profiles()?;
            let cli=a.extensions.take();
            let mut selected:Vec<String>=a.default_extensions().into_iter().map(str::to_owned).collect();
            a.explicit_standard=Some(false);
            for layer in a.bundle.layers.clone(){
                if let Some(items)=layer.get("plugins"){
                    let names=items.as_array().context("expected plugin array")?.iter().map(|s|s.as_str().map(str::to_owned).context("invalid plugin")).collect::<Result<Vec<_>>>()?;
                    if !names.is_empty(){a.apply_selection(&mut selected,names)?;}
                }
            }
            #[cfg(feature="full")]
            if a.mcp_disclosure.is_none(){
                a.mcp_disclosure=a.bundle.layers.iter().rev().find_map(|layer|layer["disclosure"]["mcp_servers"].as_str().map(str::to_owned));
            }
            if let Some(names)=cli{a.apply_selection(&mut selected,names)?;}
            a.extensions=Some(selected);
        }else if let Some(names)=a.extensions.take(){
            let mut selected=a.default_extensions().into_iter().map(str::to_owned).collect();
            a.apply_selection(&mut selected,names)?;
            a.extensions=Some(selected);
        }
        if let Some(names)=&a.extensions{
            if names.iter().any(|name| ["resources","decide","flow","fleet","broker","builder","pipeline","external_agents","orchestrate","computer_use","desktop_use","mcp_servers","web_fetch","servo_browse"].contains(&name.as_str())) && !cfg!(feature="full") {
                bail!("resources, decide, flow, fleet, broker, builder, pipeline, external_agents, orchestrate, computer_use, desktop_use, mcp_servers, web_fetch and servo_browse extensions require the full build feature");
            }
            if !names.is_empty() && !cfg!(feature="standard") {
                bail!("built-in extensions require the standard build feature; use --plugin for external Lua");
            }
        }
        if a.task.is_some() && a.extensions.as_ref()
            .is_some_and(|names| names.iter().any(|name| name == "skills")) {
            bail!("child tasks cannot load the skills extension");
        }
        #[cfg(feature="full")]
        if real && std::env::var_os("HRNS_WORKER_PIPE").is_some(){
            unsafe{std::env::remove_var("HRNS_WORKER_PIPE");}
            crate::mcp_security::turn_handoff::WorkerContext::receive(&mut a)?;
        }
        // The marker is captured before parent setup clears inherited environment.
        // An old caller that omits --access can only receive the narrowest level.
        if a.launched_by_hrns && !a.access_explicit {a.access=Access::Hermetic;}
        // The owner allowed the Web UI the same command access as the terminal UI (2026-11-27).
        if a.access>=Access::Workspace && (a.task.is_some() || a.daemon.is_some()
            || a.parent_stdio) {
            bail!("this child or service requires --access hermetic");
        }
        if let Some(effort)=&a.effort && !crate::effort::valid(effort) {
            bail!("invalid effort; choose one of {}",crate::effort::CHOICES);
        }
        if a.preset == "full" && !cfg!(feature = "full") {
            bail!("this binary does not contain Full; rebuild with the full feature");
        }
        if a.connection.is_some() && (!cfg!(feature = "full") || !a.print || a.task.is_some()
            || a.web || a.daemon.is_some()) {
            bail!("--connection requires a Full -p invocation");
        }
        if a.flow.is_some() && !cfg!(feature = "full") {
            bail!("--flow requires the full build feature");
        }
        if a.web && !cfg!(feature = "full") {
            bail!("--web requires the full build feature");
        }
        if a.daemon.is_some() && !cfg!(feature = "full") {
            bail!("--daemon requires the full build feature");
        }
        if a.daemon_wakes != 0 && a.daemon.is_none() {
            bail!("--daemon-wakes requires --daemon");
        }
        if a.daemon_policy.is_some() && a.daemon.is_none() && a.web_queue.is_none() {
            bail!("--daemon-policy requires --daemon, Full TUI --queue or Web --web-queue");
        }
        if a.web_queue.is_some() && (a.daemon.is_some() || a.print || a.json || a.task.is_some()
            || a.list_tools || a.compact || a.parent_stdio || !cfg!(feature = "full")) {
            bail!("--queue requires Full TUI or Web mode");
        }
        if let Some(id)=&a.queue_workspace_id
            && ((a.web_queue.is_none() && a.daemon.is_none() && a.tui_queue_worker.is_none())
                || id.is_empty() || id.len()>64
                || !id.bytes().all(|byte| byte.is_ascii_alphanumeric() || byte==b'-' || byte==b'_')) {
            bail!("--queue-workspace-id requires a queue and 1-64 letters, digits, - or _");
        }
        if let Some(id)=&a.queue_node_id
            && ((a.web_queue.is_none() && a.daemon.is_none()) || id.is_empty() || id.len()>64
                || !id.bytes().all(|byte| byte.is_ascii_alphanumeric() || byte==b'-' || byte==b'_')) {
            bail!("--queue-node-id requires a queue and 1-64 letters, digits, - or _");
        }
        if a.tui_queue_worker.is_some() != a.tui_queue_policy.is_some()
            || a.tui_queue_worker.is_some() && (!cfg!(feature = "full") || !a.print || !a.json
                || a.task.is_some() || a.web || a.daemon.is_some() || a.web_queue.is_some()
                || a.list_tools || a.compact)
            || a.tui_queue_policy.as_ref().is_some_and(|value| {
                value.len() != 64 || !value.bytes().all(|byte| byte.is_ascii_digit() || (b'a'..=b'f').contains(&byte))
            }) {
            bail!("invalid Full TUI queue worker context");
        }
        if a.tui_ask_worker && (!cfg!(feature="full") || !a.launched_by_hrns || !a.print || !a.json || a.task.is_some()
            || a.web || a.daemon.is_some() || a.web_queue.is_some() || a.rpc) {
            bail!("invalid Full TUI ask worker context");
        }
        if a.tui_approval_session.as_ref().is_some_and(|nonce| {
            nonce.len() != 32
                || !nonce.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
        }) || (a.tui_mcp_refresh && a.tui_approval_session.is_none()) {
            bail!("invalid internal approval worker options");
        }
        if a.tui_approval_session.is_some() {
            // A session lease and a live launch channel are independently required.
            // Recheck the lease at dispatch, since the parent can die during startup.
            #[cfg(feature = "full")]
            if real && let Some(key) = a.approval_context() && !key.live(&a.root)? {
                bail!("approval session ended");
            }
            if !a.tui_ask_worker {
                bail!("invalid worker channel");
            }
        }
        if a.turn_handoff.is_some() && (!a.tui_ask_worker || a.prompt.is_some() || a.stdin_append
            || a.resume || a.compact || a.list_tools || a.list_commands) {
            bail!("interactive turn handoff cannot be combined with other input");
        }
        if a.ui_skills && (!cfg!(feature = "full") || !a.launched_by_hrns
            || !(a.print || a.compact) || !a.json || a.task.is_some()
            || a.web || a.daemon.is_some() || a.web_queue.is_some() || a.rpc) {
            bail!("invalid Full UI skills worker context");
        }
        if !a.queue_autostart && a.web_queue.is_none() && !a.web {
            bail!("--no-queue-autostart requires a Full TUI queue or Web mode");
        }
        if a.web_port != 0 && !a.web {
            bail!("--web-port requires --web");
        }
        if a.web_origin.is_some() && !a.web {
            bail!("--web-origin requires --web");
        }
        if let Some(fd) = a.web_link_fd {
            if !a.web || !cfg!(feature = "full") || a.daemon.is_some() || a.rpc {
                bail!("--web-link-fd requires a Full Web server");
            }
            if a.config_fd == Some(fd) || a.workspace_lock_fd == Some(fd)
                || matches!(a.task.as_ref(), Some(TaskInput::Pipe(task_fd)) if *task_fd == fd)
            {
                bail!("--web-link-fd conflicts with another descriptor");
            }
        }
        if a.web_keep_url && !a.web {
            bail!("--web-keep-url requires --web");
        }
        if a.tailnet.is_some() && (!a.web || !cfg!(feature = "full")) {
            bail!("--tailnet requires --web");
        }
        if a.tailnet.is_some() && a.web_origin.is_some() {
            bail!("--tailnet sets the Web origin itself; drop --web-origin");
        }
        if a.preset == "standard" && !cfg!(feature = "standard") {
            bail!("this binary contains Minimum only; rebuild with the standard feature");
        }
        if a.workspace_lock_fd.is_some() && a.task.is_none() {
            bail!("--workspace-lock-fd requires a child task");
        }
        if a.parent_stdio && a.candidate_validator.is_some() {
            bail!("candidate validation is owned by the root supervisor");
        }
        if a.deployment_output.is_some() && a.deployment_snapshot.is_none() {
            bail!("--deployment-output requires --deployment-snapshot");
        }
        if a.deployment_snapshot.is_some() && (a.task.is_some() || a.web || a.daemon.is_some()
            || a.web_queue.is_some() || a.tui_queue_worker.is_some() || a.print || a.json
            || a.resume || a.compact || a.prompt.is_some() || a.fixture.is_some()
            || a.lua_dir.is_some() || a.live_plugin.is_some() || a.flow.is_some()) {
            bail!("deployment snapshot cannot combine with execution, fixture or Lua/workflow overrides");
        }
        if a.live_plugin.is_some() && a.candidate_validator.is_none() {
            bail!("--live-plugin requires --candidate-validator");
        }
        if a.parent_stdio && a.task.is_none() {
            bail!("supervised stdio requires a child task");
        }
        let headless_config_pipe = cfg!(feature="full") && a.print && !a.rpc && !a.web
            && a.daemon.is_none() && !a.compact && !a.list_tools && !a.list_commands;
        if a.config_fd.is_some() && a.task.is_none() && !headless_config_pipe {
            bail!("config pipe requires a child task or a Full headless invocation");
        }
        if let Some(config_fd) = a.config_fd
            && (a.workspace_lock_fd == Some(config_fd)
                || matches!(&a.task, Some(TaskInput::Pipe(fd)) if *fd == config_fd))
        {
            bail!("config, task and workspace lock descriptors must differ");
        }
        if let (Some(fd), Some(TaskInput::Pipe(task_fd))) = (a.workspace_lock_fd, &a.task)
            && fd == *task_fd
        {
            bail!("task and workspace lock descriptors must differ");
        }
        if a.task.is_some()
            && (a.resume || a.compact || a.list_tools || a.prompt.is_some() || a.json)
        {
            bail!(
                "--task accepts its own prompt and result protocol; cannot combine with --continue, --compact, --list-tools, --json or PROMPT"
            );
        }
        if a.task.is_some()
            && a.extensions
                .as_ref()
                .is_some_and(|names| names.iter().any(|name| name == "memory"))
        {
            bail!("child tasks cannot load the persistent memory extension");
        }
        Ok(Some(a))
    }

    #[cfg(feature = "standard")]
    pub fn selected_extensions(&self) -> Vec<&str> {
        if let Some(names) = &self.extensions {
            let mut names: Vec<_> = names.iter().map(String::as_str).collect();
            if self.ui_skills && self.skills_ui_wanted() && !names.contains(&"skills") {
                names.push("skills");
            }
            return names;
        }
        self.default_extensions()
    }

    #[cfg_attr(not(feature = "full"), allow(dead_code))]
    pub(crate) fn skills_ui_wanted(&self) -> bool {
        self.preset != "minimum" && !self.excluded_extensions.contains("skills")
    }

    #[cfg(feature = "standard")]
    pub(crate) fn skills_enabled(&self, config: &Config) -> bool {
        self.preset != "minimum"
            && !self.list_commands
            && self.daemon.is_none()
            && self.task.is_none()
            && !self.parent_pid_marker
            && (!self.launched_by_hrns || self.ui_skills)
            && config.environment_command.is_empty()
            && config.executor_socket.is_none()
            && !config.executor_stdio
            && !config.parent_stdio
            && self.selected_extensions().contains(&"skills")
    }

    pub(crate) fn extensions_explicit(&self) -> bool {
        self.extensions_differ_from_defaults(|name| name != "skills")
    }

    pub(crate) fn standard_tools_explicit(&self) -> bool {
        if let Some(value)=self.explicit_standard{return value;}
        // The source/verification split affects module activation, not the
        // legacy Standard tool disclosure decision.
        self.extensions_differ_from_defaults(|name| {
            !matches!(name, "skills" | "source_gate" | "coding_tools")
        })
    }

    fn extensions_differ_from_defaults(&self, include: impl Fn(&str) -> bool) -> bool {
        self.extensions.as_ref().is_some_and(|names| {
            // A skills-only opt-in or opt-out must not expose other modules' tools.
            !self.excluded_extensions.contains("skills") && !names.iter().any(|name| name == "skills")
                || !names.iter().map(String::as_str).filter(|name| include(name))
                    .eq(self.default_extensions().into_iter().filter(|name| include(name)))
        })
    }

    fn apply_selection(&mut self,selected:&mut Vec<String>,mut names:Vec<String>)->Result<()>{
        let reset=names.first().is_some_and(|s|s=="none");
        if reset{
            names.remove(0);
            if names.iter().any(|s|!s.starts_with('+')){bail!("invalid reset selector")}
            selected.clear(); self.excluded_extensions.insert("skills".into());
        }
        let signed=names.iter().any(|s|s.starts_with(['+','-']));
        if !signed{selected.clear();}
        if signed && self.explicit_standard.is_none(){self.explicit_standard=Some(false);}
        for entry in names{
            let remove=entry.starts_with('-');
            if signed!=entry.starts_with(['+','-']){bail!("use either signed or absolute extension names")}
            let name=if signed{&entry[1..]}else{&entry};
            if !Self::known_extension(name){bail!("unknown built-in extension")}
            if remove{self.excluded_extensions.insert(name.into());}else{self.excluded_extensions.remove(name);}
            if name=="standard" && (signed || !self.bundle.layers.is_empty()){self.explicit_standard=Some(!remove);}
            if remove{selected.retain(|n|n!=name)}
            else if !selected.iter().any(|n|n==name){selected.push(name.into())}
            else if !signed{bail!("unknown or duplicate built-in extension")}
        }
        Ok(())
    }
    pub(crate) fn known_extension(name:&str)->bool {
        ["source_gate","coding_tools","memory","compaction","subagent","standard","workflow","parent_artifacts",
            "project","patch","tool_routing","resources","decide","flow","fleet",
            "broker","builder","pipeline","verify","external_agents","orchestrate","computer_use","desktop_use","mcp_servers","web_fetch","servo_browse","todo","skills"].contains(&name)
    }

    fn default_extensions(&self)->Vec<&str> {
        if !cfg!(feature = "standard") || self.preset == "minimum" {return vec![];}
        let mut names = if self.read_only || (!self.allow_exec && !self.core_preserve_exec_schema) {
            vec!["source_gate", "coding_tools", "compaction", "standard"]
        } else {vec!["source_gate", "coding_tools", "compaction"]};
        if self.ui_skills && self.skills_ui_wanted() {
            names.push("skills");
        }
        names
    }
}

#[cfg(feature = "full")]
#[derive(Clone, Debug, serde::Serialize, serde::Deserialize, PartialEq)]
#[serde(untagged)]
pub enum AxTargets {
    Flat(Vec<[String; 2]>),
    PerApp(std::collections::BTreeMap<String, Vec<[String; 2]>>),
}

#[cfg(feature = "full")]
impl Config {
    fn validate_app_names(requested: &[String]) -> Result<()> {
        if !(1..=4).contains(&requested.len()) { bail!("invalid_request") }
        for (i, app) in requested.iter().enumerate() {
            if app.trim().is_empty() || app.len() > 256 || app.chars().any(char::is_control) {
                bail!("invalid_request")
            }
            if requested[..i].contains(app) { bail!("duplicate_target_app") }
        }
        Ok(())
    }

    pub fn narrow_desktop_apps(&self, requested: &[String]) -> Result<Vec<String>> {
        Self::validate_app_names(requested)?;
        for app in requested {
            if self.desktop_target_apps.as_ref().is_some_and(|allowed| !allowed.contains(app))
                || matches!(&self.desktop_ax_targets, Some(AxTargets::PerApp(map)) if !map.contains_key(app)) {
                bail!("app_not_bound")
            }
        }
        Ok(requested.to_vec())
    }

    #[cfg(any(test, target_os = "macos"))]
    pub fn ax_pairs(&self, app: &str) -> Option<&[[String; 2]]> {
        match self.desktop_ax_targets.as_ref()? {
            AxTargets::Flat(pairs) => Some(pairs),
            AxTargets::PerApp(map) => Some(map.get(app).map(Vec::as_slice).unwrap_or_default()),
        }
    }

    fn validate_desktop_apps(&self) -> Result<()> {
        // The AX map and the parent list can each restrict the other.
        if let Some(apps) = &self.desktop_target_apps {
            Self::validate_app_names(apps)?;
        }
        if let Some(targets) = &self.desktop_ax_targets {
            let valid = |pairs: &Vec<[String; 2]>| pairs.len() <= 96 && pairs.iter().all(|[role,label]| {
                role.starts_with("AX") && role.len() <= 48 && label.chars().count() < 48
                    && !role.chars().chain(label.chars()).any(char::is_control)
            });
            let ok = match targets {
                AxTargets::Flat(pairs) => valid(pairs),
                AxTargets::PerApp(map) => {
                    Self::validate_app_names(&map.keys().cloned().collect::<Vec<_>>())?;
                    map.values().all(valid)
                }
            };
            if !ok { bail!("invalid desktop_ax_targets") }
        }
        if let Some(apps) = &self.voice_target_apps {
            if self.voice_target_app.is_some() { bail!("choose one voice target setting") }
            self.narrow_desktop_apps(apps)?;
        } else if let Some(app) = &self.voice_target_app {
            self.narrow_desktop_apps(std::slice::from_ref(app))?;
        }
        Ok(())
    }

    pub(crate) fn clear_desktop_authority(&mut self) {
        self.desktop_target_apps = None;
        self.desktop_ax_targets = None;
        self.desktop_allow_drive = false;
        #[cfg(all(feature = "full", target_os = "macos"))]
        {
            self.desktop_live_view = false;
            self.desktop_live_view_tailnet = false;
            self.desktop_live_view_screen = false;
            self.desktop_web_use = false;
            self.desktop_web_use_tailnet = false;
        }
        self.voice_target_app = None;
        self.voice_target_apps = None;
    }
}

#[derive(Clone, Debug)]
pub struct Config {
    pub bundle:Option<String>,
    pub parent_stdio: bool,
    pub executor_socket: Option<PathBuf>,
    pub executor_stdio: bool,
    /// argv that starts an execution environment (`hrns env-serve`), local or over SSH.
    pub environment_command: Vec<String>,
    pub extension_trial: bool,
    pub partial_reminder: bool,
    pub completion_review: bool,
    /// Append each model call's measurements to the private `metrics.jsonl`.
    pub metrics_file: bool,
    /// OTLP/HTTP base endpoint when `OTEL_EXPORTER_OTLP_ENDPOINT` is unset.
    pub otel_endpoint: Option<String>,
    pub boost: bool,
    pub resource_level: u8,
    pub broker_socket: Option<PathBuf>,
    pub broker_stdio: bool,
    pub artifact_stdio: bool,
    /// Parent-only immutable artifact grant. Never serialized to a child.
    pub parent_artifacts: Value,
    /// Parent-only aliases for read-only deployment observation; never sent to children.
    pub parent_deployments: Value,
    /// Explicit optional Lua interaction recipe; absent from the default projection.
    pub policy: Option<String>,
    pub model: String,
    /// Stable per-workspace conversation key for the opt-in core profile.
    pub(crate) prompt_cache_key: Option<String>,
    /// Frontend-only authority pin; excluded from Lua/candidate configuration.
    pub(crate) interactive_connection: Option<String>,
    /// Non-secret result label from a trusted local broker worker document.
    pub(crate) connection_kind: Option<String>,
    pub base_url: String,
    /// Distinguishes an explicit local endpoint from the fallback value in Full TUI.
    pub base_url_explicit: bool,
    pub max_turns: usize,
    pub max_requests: usize,
    /// Queue-lifetime provider-call grants; zero leaves this optional ceiling unset.
    pub daemon_max_requests: usize,
    /// Queue-lifetime token-threshold grants; zero leaves this optional ceiling unset.
    pub daemon_max_tokens: usize,
    pub max_output_tokens: usize,
    pub max_total_tokens: usize,
    /// Parent-owned automatic native broker policy; absent from Lua/child configuration.
    pub broker_anthropic_thinking: Option<String>,
    pub broker_input_token_bound: Option<usize>,
    /// Parent-selected durable source retention before compaction; disabled by default.
    pub recoverable_compaction: bool,
    /// Parent opt-in: retain originals and start a new native chain automatically.
    pub automatic_native_compaction: bool,
    pub memory_decay: bool,
    pub context_bytes: usize,
    pub tool_output_bytes: usize,
    #[cfg(feature = "full")]
    pub mcp_disclosure: Option<String>,
    pub file_bytes: usize,
    pub lua_memory_bytes: usize,
    pub lua_instructions: u64,
    #[cfg(feature = "full")]
    pub desktop_allow_drive: bool,
    #[cfg(all(feature = "full", target_os = "macos"))]
    pub desktop_live_view: bool,
    #[cfg(all(feature = "full", target_os = "macos"))]
    pub desktop_live_view_tailnet: bool,
    #[cfg(all(feature = "full", target_os = "macos"))]
    pub desktop_live_view_screen: bool,
    #[cfg(all(feature = "full", target_os = "macos"))]
    pub desktop_web_use: bool,
    #[cfg(all(feature = "full", target_os = "macos"))]
    pub desktop_web_use_tailnet: bool,
    /// Never show the approval panel: doubt is settled by the actor_gate review, risk stops the run.
    #[cfg(feature = "full")]
    pub desktop_unattended: bool,
    /// Limit background input to these AX role/label pairs. Empty means answer only.
    #[cfg(feature = "full")]
    pub desktop_ax_targets: Option<AxTargets>,
    #[cfg(feature = "full")]
    pub desktop_target_apps: Option<Vec<String>>,
    #[cfg(feature = "full")]
    pub voice_target_apps: Option<Vec<String>>,
    #[cfg(feature = "full")]
    pub desktop_pointer_speed: crate::desktop::pointer::PointerSpeed,
    #[cfg(feature = "full")]
    pub desktop_call_timeout_ms: u64,
    #[cfg(feature = "full")]
    pub desktop_feedback_ms: u64,
    #[cfg(feature = "full")]
    pub desktop_planner: Option<String>,
    #[cfg(feature = "full")]
    pub desktop_decider: Option<String>,
    #[cfg(all(feature = "full", feature = "http"))]
    pub decision_base_url: Option<String>,
    #[cfg(feature = "full")]
    pub desktop_decider_effort: Option<String>,
    #[cfg(feature = "full")]
    pub desktop_decider_model: Option<String>,
    #[cfg(feature = "full")]
    pub voice_target_app: Option<String>,
    #[cfg(feature = "full")]
    pub voice_locale: Option<String>,
    #[cfg(feature = "full")]
    pub voice_open: bool,
    pub computer_model: String,
    pub computer_max_steps: u64,
    pub computer_timeout_secs: u64,
    pub computer_max_requests: u64,
    pub computer_viewport: String,
    pub designer_model: String,
    /// Orchestrate team members (validated by [`team_members`]); empty means the built-in team.
    pub team: Value,
    pub designer_max_requests: u64,
    pub implementer_timeout_secs: u64,
    pub implementer_model: String,
    pub implementer_effort: String,
    pub implementer_service_tier: String,
    pub verifier_harness: String,
    pub verifier_model: String,
    pub verifier_effort: String,
    pub verifier_timeout_secs: u64,
    pub command_timeout_secs: u64,
    pub max_commands: usize,
    pub(crate) default_max_commands: usize,
    pub http_timeout_secs: u64,
    pub max_subagents: usize,
    /// `exec_network: "loopback"`: commands in the native macOS task sandbox may connect to
    /// localhost (TCP and UDP), nothing else. Off by default.
    pub exec_network_loopback: bool,
    /// `fan_http`: where workers of the `fan` tool may connect: "none" (default), "loopback" or "any".
    pub fan_http: String,
    pub max_tool_calls: usize,
    pub subagent_turns: usize,
    pub max_retries: usize,
    pub retry_delay_ms: u64,
    pub max_tokens_parameter: String,
    /// `x-session-affinity` on the Chat Completions route; unset means Workers AI hosts only.
    pub session_affinity: Option<bool>,
    pub model_options: Value,
    /// Parent-granted ceilings Lua may move within per request (Full API `h.resources`).
    pub elastic: Value,
    /// Models this TUI's own broker grants for /model. Never part of a parent's policy.
    pub session_models: Option<Value>,
    /// Parent-owned native Docker executor configuration; never passed to children.
    pub docker: Value,
    /// Parent-owned local Servo shell for the opt-in `servo_browse` extension.
    pub servo: Value,
    /// Parent-only ordered code receipts, omitted from model/child configuration.
    pub(crate) plugin_bindings: Value,
    /// Initialized private v3 client whose indexed plugin bytes this parent adopts.
    pub(crate) deployment_client: Value,
    /// Parent-only authenticated runtime lease policy, bound in deployment execution.
    pub(crate) deployment_lease: Value,
    /// Operator policy path, intentionally absent from model-visible configuration.
    pub secret_broker: Option<PathBuf>,
    /// Parent-only named SSH deployment targets.
    pub ssh: Value,
}

impl Default for Config {
    fn default() -> Self {
        Self {
            bundle:None,
            interactive_connection: None,
            connection_kind: None,
            parent_stdio: false,
            executor_socket: None,
            executor_stdio: false,
            environment_command: Vec::new(),
            extension_trial: false,
            partial_reminder: false,
            completion_review: false,
            metrics_file: true,
            otel_endpoint: None,
            boost: false,
            resource_level: 0,
            broker_socket: None,
            broker_stdio: false,
            artifact_stdio: false,
            parent_artifacts: Value::Null,
            parent_deployments: Value::Null,
            policy: None,
            model: String::new(),
            prompt_cache_key: None,
            base_url: "http://127.0.0.1:8080/v1".into(),
            base_url_explicit: false,
            max_turns: 24,
            max_requests: 40,
            daemon_max_requests: 0,
            daemon_max_tokens: 0,
            max_output_tokens: 2048,
            max_total_tokens: 100_000,
            broker_anthropic_thinking: None,
            broker_input_token_bound: None,
            recoverable_compaction: false,
            automatic_native_compaction: false,
            memory_decay: false,
            context_bytes: 48 * 1024,
            tool_output_bytes: 8 * 1024,
            #[cfg(feature = "full")]
            mcp_disclosure: None,
            file_bytes: 1024 * 1024,
            lua_memory_bytes: 32 * 1024 * 1024,
            lua_instructions: 100_000_000,
            computer_model: "gpt-6.2-sol".into(),
            #[cfg(feature = "full")]
            desktop_allow_drive: false,
            #[cfg(all(feature = "full", target_os = "macos"))]
            desktop_live_view: false,
            #[cfg(all(feature = "full", target_os = "macos"))]
            desktop_live_view_tailnet: false,
            #[cfg(all(feature = "full", target_os = "macos"))]
            desktop_live_view_screen: false,
            #[cfg(all(feature = "full", target_os = "macos"))]
            desktop_web_use: false,
            #[cfg(all(feature = "full", target_os = "macos"))]
            desktop_web_use_tailnet: false,
            #[cfg(feature = "full")]
            desktop_unattended: false,
            #[cfg(feature = "full")]
            desktop_ax_targets: None,
            #[cfg(feature = "full")]
            desktop_target_apps: None,
            #[cfg(feature = "full")]
            voice_target_apps: None,
            #[cfg(feature = "full")]
            desktop_pointer_speed: Default::default(),
            #[cfg(feature = "full")]
            desktop_call_timeout_ms: DEFAULT_DESKTOP_CALL_TIMEOUT_MS,
            #[cfg(feature = "full")]
            desktop_feedback_ms: crate::desktop::pointer::DEFAULT_FEEDBACK_MS,
            #[cfg(feature = "full")]
            desktop_planner: None,
            #[cfg(feature = "full")]
            desktop_decider: None,
            #[cfg(all(feature = "full", feature = "http"))]
            decision_base_url: None,
            #[cfg(feature = "full")]
            desktop_decider_effort: None,
            #[cfg(feature = "full")]
            desktop_decider_model: None,
            #[cfg(feature = "full")]
            voice_target_app: None,
            #[cfg(feature = "full")]
            voice_locale: None,
            #[cfg(feature = "full")]
            voice_open: false,
            computer_max_steps: 30,
            computer_timeout_secs: 300,
            computer_max_requests: 120,
            computer_viewport: "1024x768".into(),
            designer_model: "gemini-4-carbon".into(),
            team: json!([]),
            designer_max_requests: 8,
            implementer_timeout_secs: 1800,
            implementer_model: "".into(),
            implementer_effort: "".into(),
            implementer_service_tier: "".into(),
            verifier_harness: "codex".into(),
            verifier_model: "".into(),
            verifier_effort: "".into(),
            verifier_timeout_secs: 900,
            command_timeout_secs: 60,
            max_commands: 128,
            default_max_commands: 128,
            http_timeout_secs: 60,
            max_subagents: 4,
            exec_network_loopback: false,
            fan_http: "none".into(),
            max_tool_calls: 16,
            subagent_turns: 8,
            max_retries: 2,
            retry_delay_ms: 250,
            max_tokens_parameter: "max_tokens".into(),
            session_affinity: None,
            model_options: json!({}),
            elastic: Value::Null,
            session_models: None,
            docker: Value::Null,
            servo: Value::Null,
            plugin_bindings: Value::Null,
            deployment_client: Value::Null,
            deployment_lease: Value::Null,
            secret_broker: None,
            ssh: Value::Null,
        }
    }
}

/// Full's default context for a machine with `memory` usable bytes (None when
/// unknown). Small boards keep the edge allocation; larger machines get room
/// for multi-file work up to the validated 512 KiB ceiling.
pub(crate) fn full_context_bytes(memory: Option<u64>) -> usize {
    const GIB: u64 = 1024 * 1024 * 1024;
    match memory {
        Some(bytes) if bytes <= GIB => 48 * 1024,
        Some(bytes) if bytes <= 4 * GIB => 128 * 1024,
        Some(bytes) if bytes <= 16 * GIB => 256 * 1024,
        Some(_) => 512 * 1024,
        None => 128 * 1024,
    }
}

/// Upper bound for any context budget, elastic or configured.
pub(crate) const MAX_CONTEXT_BYTES: usize = 3 * 1024 * 1024;

/// Context budget that follows the model's window, bounded by machine memory.
/// Unknown windows keep the memory default. hrns sessions measure 3.9-5 bytes per
/// token; 3 bytes and 85% of the usable window leave room for denser text, and a
/// provider overflow still compacts once and retries (lua/model.lua).
pub(crate) fn elastic_context_bytes(memory: Option<u64>, window_tokens: Option<u64>) -> usize {
    const GIB: u64 = 1024 * 1024 * 1024;
    let base = full_context_bytes(memory);
    let Some(window) = window_tokens else { return base };
    let ceiling = match memory {
        Some(bytes) if bytes <= GIB => 48 * 1024,
        Some(bytes) if bytes <= 4 * GIB => 256 * 1024,
        Some(bytes) if bytes <= 16 * GIB => 1024 * 1024,
        // Request frames are bounded at 4 MiB (responses.rs, control/stream.rs).
        Some(_) => 3 * 1024 * 1024,
        None => 128 * 1024,
    };
    let wanted = window.saturating_mul(3) * 85 / 100;
    usize::try_from(wanted).unwrap_or(usize::MAX).min(ceiling).max(base)
}

/// Usable input window of `model` in tokens, from the local Codex model catalog
/// (`context_window` x `effective_context_window_percent`). None when unknown.
pub(crate) fn model_context_tokens(model: &str) -> Option<u64> {
    use std::io::Read;
    let dir = std::env::var_os("CODEX_HOME").map(std::path::PathBuf::from)
        .or_else(|| std::env::var_os("HOME").map(|home| std::path::PathBuf::from(home).join(".codex")))?;
    let file = std::fs::File::open(dir.join("models_cache.json")).ok()?;
    if !file.metadata().is_ok_and(|m| m.is_file() && m.len() <= 4 << 20) { return None; }
    let mut text = String::new();
    file.take(4 << 20).read_to_string(&mut text).ok()?;
    let catalog: Value = serde_json::from_str(&text).ok()?;
    catalog_window(&catalog, model)
}

fn catalog_window(catalog: &Value, model: &str) -> Option<u64> {
    let row = catalog["models"].as_array()?.iter().find(|row| row["slug"] == model)?;
    let window = row["context_window"].as_u64().filter(|&w| w > 0 && w <= 100_000_000)?;
    let percent = row["effective_context_window_percent"].as_u64().filter(|&p| p > 0 && p <= 100).unwrap_or(100);
    Some(window * percent / 100)
}

/// `help.txt` for this build: a line tagged `@tag ` appears only in matching builds.
fn help_text() -> String {
    let (full, standard) = (cfg!(feature = "full"), cfg!(feature = "standard"));
    let mut text = String::new();
    for line in include_str!("../help.txt").split('\n') {
        let line = match line.split_once(' ') {
            Some(("@full", rest)) if full => rest,
            Some(("@nonfull", rest)) if !full => rest,
            Some(("@standard", rest)) if standard => rest,
            Some(("@standardonly", rest)) if standard && !full => rest,
            Some(("@minimumonly", rest)) if !standard => rest,
            Some((tag, _)) if tag.starts_with('@') => continue,
            _ => line,
        };
        // A removed block must not leave two blank lines behind.
        if line.is_empty() && text.ends_with("\n\n") { continue; }
        text.push_str(line);
        text.push('\n');
    }
    text.pop();
    text.replace("@PRESET@", DEFAULT_PRESET)
}

pub(crate) fn full_tool_output_bytes(context_bytes: usize) -> usize {
    (context_bytes / 8).clamp(16 * 1024, 48 * 1024)
}

/// Physical memory, lowered by a numeric Linux cgroup v2 limit when present.
pub(crate) fn machine_memory_bytes() -> Option<u64> {
    let pages = unsafe { libc::sysconf(libc::_SC_PHYS_PAGES) };
    let size = unsafe { libc::sysconf(libc::_SC_PAGESIZE) };
    let physical = (pages > 0 && size > 0).then(|| (pages as u64).saturating_mul(size as u64));
    let limit = std::fs::read_to_string("/sys/fs/cgroup/memory.max").ok()
        .and_then(|text| text.trim().parse::<u64>().ok());
    match (physical, limit) {
        (Some(a), Some(b)) => Some(a.min(b)),
        (a, b) => a.or(b),
    }
}

impl Config {
    #[cfg(feature="full")]
    pub(crate) fn use_full_auto_broker_budgets(&mut self,args:&Args)->Result<()> {
        if !args.bundle.name.is_empty() || args.preset!="standard" || args.config.is_some() || args.config_fd.is_some() {return Ok(());}
        let mut full_args=args.clone();full_args.preset="full".into();
        let full=Self::load(&full_args)?;
        self.max_requests=full.max_requests;
        self.max_turns=full.max_turns;
        self.max_total_tokens=full.max_total_tokens;
        self.max_output_tokens=full.max_output_tokens;
        Ok(())
    }

    pub fn load(args: &Args) -> Result<Self> {
        let mut c = Self::default();
        let default_bundle=if args.web || args.web_worker {"web"}
            else if args.tui_ask_worker || (args.compact && args.ui_skills) {"full"}
            else {DEFAULT_PRESET};
        if !args.bundle.name.is_empty() && args.bundle.name!=default_bundle {
            c.bundle=Some(args.bundle.name.clone());
        }
        let (mut context_explicit, mut lua_memory_explicit) = (false, false);
        if args.preset == "standard" {
            c.max_commands = 200;
            c.default_max_commands = 200;
            // Verification guidance and batched tools enlarge each request; the
            // Minimum default ended ordinary Standard work partway. Round 37 stopped
            // c2 at the 24-turn default with 0.96M tokens used. Config still wins.
            c.max_total_tokens = 2_000_000;
            c.max_requests = 200;
            c.max_turns = 200;
        }
        if args.preset == "full" {
            c.max_commands = 1000;
            c.default_max_commands = 1000;
            // Sequential children share model/command budgets; allow generation,
            // evaluation and deployment in one Full parent invocation.
            c.max_subagents = 16;
            // Ordinary coding sessions need room for inspected source and tool
            // results before compaction. Scale with the machine so an edge board
            // stays small while a workstation keeps far more context. An
            // explicit config still takes priority.
            c.context_bytes = full_context_bytes(machine_memory_bytes());
            // Four source ranges need room for useful excerpts in one result.
            // Round 14 (c2) clipped 199 of 60 read_many results at 16 KiB and
            // reread the same files up to 27 times; a workstation context has
            // room for larger pages. Edge boards keep 16 KiB.
            c.tool_output_bytes = full_tool_output_bytes(c.context_bytes);
            // Responses counts hidden reasoning in generated output. Give Full
            // enough room for coding while bounding each brokered response.
            c.max_output_tokens = 32_768;
            // Full's interactive work can include inspection, edits, checks and
            // a final report in one run. Parent-supplied limits still override it.
            // Measured coding tasks use 0.4-1.6M tokens and up to 60 requests
            // (good-problems rounds 25-30), so the old 200k/40 stopped real work.
            c.max_total_tokens = 5_000_000;
            c.max_requests = 1000;
            c.max_turns = 1000;
            // A large inspected coding context can take more than a minute to
            // answer. Keep the parent and native broker deadlines aligned.
            c.http_timeout_secs = 180;
            // Full coding sessions run project builds and focused checks inside
            // exec. Keep a longer parent ceiling without changing smaller tiers.
            c.command_timeout_secs = 900;
        }
        #[cfg(feature="standard")]
        {
            c.recoverable_compaction = true;
            c.automatic_native_compaction = true;
        }
        let input = match (&args.config, args.config_fd) {
            _ if args.config_input.is_some()=>args.config_input.clone(),
            (Some(path), _) => Some(crate::json_bounds::parse(read_bounded(path,16*1024)?.as_bytes())?),
            (_, Some(fd)) => Some(input::read(fd)?),
            _ => None,
        };
        if let Some(v) = input {
            let obj = v
                .as_object()
                .ok_or_else(|| crate::err!("config must be a JSON object"))?;
            for (key, value) in obj {
                macro_rules! number {
                    ($field:ident) => {{
                        c.$field = value
                            .as_u64()
                            .and_then(|n| n.try_into().ok())
                            .ok_or_else(|| crate::err!("{key} must be an unsigned integer"))?;
                    }};
                }
                match key.as_str() {
                    "bundle" if value.is_string()=>{},
                    "artifact_stdio" => {
                        c.artifact_stdio = value
                            .as_bool()
                            .ok_or_else(|| crate::err!("artifact_stdio must be boolean"))?;
                    }
                    "parent_deployments" => {
                        if !cfg!(feature="full") || args.parent_stdio || args.task.is_some() {
                            bail!("parent_deployments requires a Full parent");
                        }
                        c.parent_deployments=value.clone();
                    }
                    "parent_artifacts" => {
                        if !cfg!(feature = "full") || args.parent_stdio {
                            bail!("parent_artifacts requires a Full parent");
                        }
                        c.parent_artifacts = value.clone();
                    }
                    "extension_trial" => {
                        c.extension_trial = value
                            .as_bool()
                            .ok_or_else(|| crate::err!("extension_trial must be boolean"))?;
                    }
                    "partial_reminder" => {
                        c.partial_reminder = value
                            .as_bool()
                            .ok_or_else(|| crate::err!("partial_reminder must be boolean"))?;
                    }
                    "metrics_file" => {
                        c.metrics_file = value.as_bool().ok_or_else(|| crate::err!("metrics_file must be boolean"))?;
                    }
                    "otel_endpoint" => {
                        let url = value.as_str().filter(|u| u.starts_with("http://") || u.starts_with("https://"))
                            .ok_or_else(|| crate::err!("otel_endpoint must be an http:// or https:// URL"))?;
                        c.otel_endpoint = Some(url.to_owned());
                    }
                    "completion_review" => {
                        c.completion_review = value
                            .as_bool()
                            .ok_or_else(|| crate::err!("completion_review must be boolean"))?;
                    }
                    "boost" => {
                        c.boost = value
                            .as_bool()
                            .ok_or_else(|| crate::err!("boost must be boolean"))?;
                    }
                    "resource_level" => {
                        let level = value
                            .as_u64()
                            .filter(|level| *level <= 3)
                            .ok_or_else(|| crate::err!("resource_level must be an integer 0..=3"))?;
                        c.resource_level = level as u8;
                    }
                    "environment_command" => {
                        let argv: Vec<String> = value.as_array().filter(|a| !a.is_empty() && a.len() <= 64)
                            .and_then(|a| a.iter().map(|v| v.as_str().map(str::to_owned)).collect())
                            .ok_or_else(|| crate::err!("environment_command must be a nonempty array of strings"))?;
                        c.environment_command = argv;
                    }
                    "connection_kind" => {
                        let kind=value.as_str().filter(|kind| matches!(*kind,"chatgpt"|"anthropic_api"|"claude_code"))
                            .context("invalid connection_kind")?;
                        c.connection_kind=Some(kind.into());
                    }
                    "executor_stdio" => {
                        c.executor_stdio = value
                            .as_bool()
                            .ok_or_else(|| crate::err!("executor_stdio must be boolean"))?;
                    }
                    "executor_socket" => {
                        let path = value
                            .as_str()
                            .ok_or_else(|| crate::err!("executor_socket must be string"))?;
                        if !std::path::Path::new(path).is_absolute() {
                            bail!("executor_socket must be absolute");
                        }
                        c.executor_socket = Some(path.into());
                    }
                    "broker_stdio" => {
                        c.broker_stdio = value
                            .as_bool()
                            .ok_or_else(|| crate::err!("broker_stdio must be boolean"))?;
                    }
                    "broker_socket" => {
                        let path = value
                            .as_str()
                            .ok_or_else(|| crate::err!("broker_socket must be string"))?;
                        if !std::path::Path::new(path).is_absolute() {
                            bail!("broker_socket must be absolute");
                        }
                        c.broker_socket = Some(path.into());
                    }
                    "model" => {
                        c.model = value
                            .as_str()
                            .ok_or_else(|| crate::err!("model must be string"))?
                            .into()
                    }
                    "policy" => c.policy=Some(value.as_str().context("policy must be string")?.to_owned()),
                    "base_url" => {
                        c.base_url_explicit = true;
                        c.base_url = value
                            .as_str()
                            .ok_or_else(|| crate::err!("base_url must be string"))?
                            .into()
                    }
                    "max_turns" => number!(max_turns),
                    "max_requests" => number!(max_requests),
                    "daemon_max_requests" => number!(daemon_max_requests),
                    "daemon_max_tokens" => number!(daemon_max_tokens),
                    "max_output_tokens" => number!(max_output_tokens),
                    "max_total_tokens" => number!(max_total_tokens),
                    "broker_anthropic_thinking" | "broker_input_token_bound" => {
                        if !cfg!(feature="full") || args.parent_stdio || args.task.is_some() {
                            bail!("native broker policy requires a Full parent");
                        }
                        if key=="broker_anthropic_thinking" {
                            c.broker_anthropic_thinking=Some(value.as_str().ok_or_else(|| crate::err!("broker_anthropic_thinking must be a string"))?.to_owned());
                        } else {
                            c.broker_input_token_bound=Some(value.as_u64().and_then(|v|v.try_into().ok())
                                .ok_or_else(|| crate::err!("broker_input_token_bound must be an unsigned integer"))?);
                        }
                    }
                    "memory_decay" => { c.memory_decay = value.as_bool()
                        .ok_or_else(|| crate::err!("memory_decay must be boolean"))?; }
                    "recoverable_compaction" => { c.recoverable_compaction = value.as_bool()
                        .ok_or_else(|| crate::err!("recoverable_compaction must be boolean"))?; }
                    "automatic_native_compaction" => { c.automatic_native_compaction = value.as_bool()
                        .ok_or_else(|| crate::err!("automatic_native_compaction must be boolean"))?; }
                    "context_bytes" => number!(context_bytes),
                    "tool_output_bytes" => number!(tool_output_bytes),
                    #[cfg(feature = "full")]
                    "mcp_disclosure" => match value.as_str() {
                        Some(mode @ ("adaptive" | "eager" | "deferred")) => c.mcp_disclosure = Some(mode.into()),
                        _ => bail!("mcp_disclosure must be adaptive, eager, or deferred"),
                    },
                    "file_bytes" => number!(file_bytes),
                    "lua_memory_bytes" => number!(lua_memory_bytes),
                    "lua_instructions" => number!(lua_instructions),
                    "computer_model" => c.computer_model = value.as_str().context("computer_model must be a string")?.into(),
                    #[cfg(feature = "full")]
                    "desktop_allow_drive" => c.desktop_allow_drive = value.as_bool().context("desktop_allow_drive must be boolean")?,
                    #[cfg(all(feature = "full", target_os = "macos"))]
                    "desktop_live_view" => c.desktop_live_view = value.as_bool().context("desktop_live_view must be boolean")?,
                    #[cfg(all(feature = "full", target_os = "macos"))]
                    "desktop_live_view_tailnet" => c.desktop_live_view_tailnet = value.as_bool().context("desktop_live_view_tailnet must be boolean")?,
                    #[cfg(all(feature = "full", target_os = "macos"))]
                    "desktop_live_view_screen" => c.desktop_live_view_screen = value.as_bool().context("desktop_live_view_screen must be boolean")?,
                    #[cfg(all(feature = "full", target_os = "macos"))]
                    "desktop_web_use" => c.desktop_web_use = value.as_bool().context("desktop_web_use must be boolean")?,
                    #[cfg(all(feature = "full", target_os = "macos"))]
                    "desktop_web_use_tailnet" => c.desktop_web_use_tailnet = value.as_bool().context("desktop_web_use_tailnet must be boolean")?,
                    #[cfg(feature = "full")]
                    "desktop_unattended" => c.desktop_unattended = value.as_bool().context("desktop_unattended must be boolean")?,
                    #[cfg(feature = "full")]
                    "desktop_ax_targets" => c.desktop_ax_targets = Some(serde_json::from_value(value.clone())
                        .context("desktop_ax_targets requires AX role and label pairs or an app map")?),
                    #[cfg(feature = "full")]
                    "desktop_target_apps" => c.desktop_target_apps = Some(serde_json::from_value(value.clone())?),
                    #[cfg(feature = "full")]
                    "voice_target_apps" => c.voice_target_apps = Some(serde_json::from_value(value.clone())?),
                    #[cfg(feature = "full")]
                    "desktop_pointer_speed" => c.desktop_pointer_speed = serde_json::from_value(value.clone())
                        .context("desktop_pointer_speed must be slow, normal, fast or instant")?,
                    #[cfg(feature = "full")]
                    "desktop_call_timeout_ms" => c.desktop_call_timeout_ms = value.as_u64()
                        .filter(|n| (1..=1_800_000).contains(n)).context("desktop_call_timeout_ms must be 1..1800000")?,
                    #[cfg(feature = "full")]
                    "desktop_feedback_ms" => c.desktop_feedback_ms = value.as_u64()
                        .filter(|n| *n <= 5000).context("desktop_feedback_ms must be 0..5000")?,
                    #[cfg(feature = "full")]
                    "desktop_planner" => c.desktop_planner = Some(value.as_str()
                        .filter(|s| matches!(*s, "joint" | "screen"))
                        .context("desktop_planner must be joint or screen")?.into()),
                    #[cfg(feature = "full")]
                    "desktop_decider" if value == "jev" => bail!("jev is no longer supported. Choose chat, clef-2, clef or clef-flash"),
                    #[cfg(feature = "full")]
                    "desktop_decider" => c.desktop_decider = Some(value.as_str()
                        .filter(|s| *s == "chat" || crate::decision::backend(s).is_some())
                        .context("desktop_decider must be clef-2, clef, clef-flash or chat")?.into()),
                    #[cfg(all(feature = "full", feature = "http"))]
                    "decision_base_url" => c.decision_base_url = Some(value.as_str()
                        .context("decision_base_url must be a string")?.into()),
                    #[cfg(feature = "full")]
                    "desktop_decider_effort" => c.desktop_decider_effort = Some(value.as_str()
                        .filter(|s| crate::effort::valid(s)).context("invalid desktop_decider_effort")?.into()),
                    #[cfg(feature = "full")]
                    "desktop_decider_model" => c.desktop_decider_model = Some(value.as_str()
                        .filter(|s| !s.trim().is_empty() && s.len() <= 128 && !s.chars().any(char::is_control))
                        .context("invalid desktop_decider_model")?.into()),
                    #[cfg(feature = "full")]
                    "voice_target_app" => c.voice_target_app = Some(value.as_str()
                        .filter(|s| !s.trim().is_empty() && s.len() <= 256 && !s.chars().any(char::is_control))
                        .context("invalid voice_target_app")?.into()),
                    #[cfg(feature = "full")]
                    "voice_locale" => c.voice_locale = Some(value.as_str()
                        .filter(|s| s.len() <= 64 && s.split(['-', '_']).all(|part| !part.is_empty() && part.bytes().all(|c| c.is_ascii_alphanumeric())))
                        .context("voice_locale must be a locale such as ja-JP")?.into()),
                    #[cfg(feature = "full")]
                    "voice_mode" => c.voice_open = match value.as_str() {
                        Some("push-to-talk") => false,
                        Some("open") => true,
                        _ => bail!("voice_mode must be push-to-talk or open"),
                    },
                    "computer_max_steps" => number!(computer_max_steps),
                    "computer_timeout_secs" => number!(computer_timeout_secs),
                    "computer_max_requests" => number!(computer_max_requests),
                    "computer_viewport" => c.computer_viewport = value.as_str().context("computer_viewport must be a string")?.into(),
                    "designer_model" => c.designer_model = value.as_str().context("designer_model must be a string")?.into(),
                    "designer_max_requests" => number!(designer_max_requests),
                    "team" => { team_members(value)?; c.team = value.clone(); }
                    "implementer_timeout_secs" => number!(implementer_timeout_secs),
                    "implementer_model" => c.implementer_model = value.as_str().context("implementer_model must be a string")?.into(),
                    "implementer_effort" => c.implementer_effort = value.as_str().context("implementer_effort must be a string")?.into(),
                    "implementer_service_tier" => c.implementer_service_tier = value.as_str().context("implementer_service_tier must be a string")?.into(),
                    "verifier_harness" => c.verifier_harness = value.as_str().context("verifier_harness must be a string")?.into(),
                    "verifier_model" => c.verifier_model = value.as_str().context("verifier_model must be a string")?.into(),
                    "verifier_effort" => c.verifier_effort = value.as_str().context("verifier_effort must be a string")?.into(),
                    "verifier_timeout_secs" => number!(verifier_timeout_secs),
                    "command_timeout_secs" => number!(command_timeout_secs),
                    "max_commands" => number!(max_commands),
                    "http_timeout_secs" => number!(http_timeout_secs),
                    "max_subagents" => number!(max_subagents),
                    "exec_network" => {
                        c.exec_network_loopback = match value.as_str() {
                            Some("loopback") => true,
                            Some("none") => false,
                            _ => bail!("exec_network must be \"none\" or \"loopback\""),
                        }
                    }
                    "fan_http" => {
                        c.fan_http = match value.as_str() {
                            Some(scope @ ("none" | "loopback" | "any")) => scope.into(),
                            _ => bail!("fan_http must be \"none\", \"loopback\" or \"any\""),
                        }
                    }
                    "max_tool_calls" => number!(max_tool_calls),
                    "subagent_turns" => number!(subagent_turns),
                    "max_retries" => number!(max_retries),
                    "retry_delay_ms" => number!(retry_delay_ms),
                    "max_tokens_parameter" => {
                        c.max_tokens_parameter = value
                            .as_str()
                            .ok_or_else(|| crate::err!("max_tokens_parameter must be string"))?
                            .into()
                    }
                    "session_affinity" => {
                        c.session_affinity = Some(value.as_bool()
                            .ok_or_else(|| crate::err!("session_affinity must be boolean"))?)
                    }
                    "model_options" => c.model_options = value.clone(),
                    "elastic" => c.elastic = value.clone(),
                    "docker" => c.docker = value.clone(),
                    "servo" => {
                        if !cfg!(feature = "full") { bail!("servo requires the full build feature"); }
                        c.servo = value.clone();
                    }
                    "deployment_lease" => {
                        if !cfg!(feature="full") || args.parent_stdio || args.task.is_some() {bail!("deployment_lease requires a Full parent");}
                        c.deployment_lease=value.clone();
                    },
                    "deployment_client" => {
                        if !cfg!(feature = "full") {bail!("deployment_client requires Full");}
                        c.deployment_client=value.clone();
                    },
                    "plugin_bindings" => {
                        if !cfg!(feature = "full") {bail!("plugin_bindings requires Full");}
                        c.plugin_bindings = value.clone();
                    },
                    "ssh" => {
                        if !cfg!(feature = "full") { bail!("ssh requires Full"); }
                        c.ssh = value.clone();
                    }
                    "secret_broker" => {
                        if !cfg!(feature = "full") {
                            bail!("secret_broker requires the full build feature");
                        }
                        c.secret_broker = Some(value.as_str().context("secret_broker must be a path")?.into());
                    }
                    _ => bail!("unknown config field: {key}"),
                }
            }
            context_explicit = obj.contains_key("context_bytes");
            lua_memory_explicit = obj.contains_key("lua_memory_bytes");
            if args.preset == "full" && !obj.contains_key("tool_output_bytes") {
                c.tool_output_bytes = c.tool_output_bytes.min(c.context_bytes / 2);
            }
        }
        if let Some(m) = &args.model {
            c.model.clone_from(m);
        }
        if args.preset == "full" && !context_explicit {
            // Elastic: grow toward the model's window when the machine has room for it.
            let elastic = elastic_context_bytes(machine_memory_bytes(), model_context_tokens(&c.model));
            if elastic > c.context_bytes {
                c.context_bytes = elastic;
                // The Lua heap holds the conversation and its encoded copies.
                if !lua_memory_explicit { c.lua_memory_bytes = c.lua_memory_bytes.max((elastic * 16).min(128 * 1024 * 1024)); }
            }
        }
        if let Some(policy)=&args.policy {c.policy=Some(policy.clone());}
        if c.policy.as_deref().is_some_and(|name|name!="ask_when_needed") {
            bail!("unknown policy; choose ask_when_needed");
        }
        if args.task.is_some() || args.daemon.is_some() || args.web || args.web_worker || args.rpc || args.parent_stdio {
            if args.policy.is_some() {bail!("interaction policy requires a local TUI or -p session");}
            c.policy=None;
        }
        if let Some(effort)=&args.effort {
            c.model_options.as_object_mut().context("model_options must be object")?
                .insert("reasoning_effort".into(),json!(effort));
        }
        if let Some(u) = &args.base_url {
            c.base_url_explicit = true;
            c.base_url.clone_from(u);
        }
        c.parent_stdio = args.parent_stdio;
        #[cfg(feature="standard")]
        {
            use sha2::{Digest,Sha256};
            let root=args.root.canonicalize()?;
            let digest=format!("{:x}",Sha256::digest(serde_json::to_vec(&json!([root,args.session]))?));
            c.prompt_cache_key=Some(digest[..32].to_owned());
        }
        // Command-line limits only lower what the configuration allows.
        if let Some(n) = args.limit_turns { c.max_turns = c.max_turns.min(n); }
        if let Some(n) = args.limit_requests { c.max_requests = c.max_requests.min(n); }
        if let Some(n) = args.limit_tokens { c.max_total_tokens = c.max_total_tokens.min(n); }
        c.validate()?;
        #[cfg(feature = "full")]
        if let Some(mode) = &args.mcp_disclosure { c.mcp_disclosure = Some(mode.clone()); }
        Ok(c)
    }

    /// Resource level: `boost` is level 1 for compatibility; higher levels add bounded local work.
    pub fn effective_level(&self) -> u8 {
        self.resource_level.max(if self.boost { 1 } else { 0 })
    }

    #[cfg(feature="full")]
    /// Whether this parent may ask the control broker for the orchestrate designer.
    /// The TUI and headless `-p` both start the broker with this grant.
    pub(crate) fn designer_enabled(&self,args:&Args)->bool {
        args.access==Access::Full && args.task.is_none() && !args.read_only && args.allow_exec
            && self.environment_command.is_empty() && self.executor_socket.is_none() && !self.executor_stdio
            && args.selected_extensions().contains(&"orchestrate")
    }

    #[cfg(feature="full")]
    pub(crate) fn computer_enabled(&self,args:&Args)->bool {
        args.preset=="full" && args.access==Access::Full && args.task.is_none() && !args.read_only && args.allow_exec
            && self.secret_broker.is_some() && self.docker["browser"]["image"].is_string()
            && args.selected_extensions().contains(&"computer_use")
    }

    pub fn to_json(&self) -> Value {
        let mut value=json!({"max_turns":self.max_turns, "max_requests":self.max_requests,
            "max_output_tokens":self.max_output_tokens, "max_total_tokens":self.max_total_tokens,
            "recoverable_compaction":self.recoverable_compaction, "memory_decay":self.memory_decay,
            "automatic_native_compaction":self.automatic_native_compaction,
            "context_bytes":self.context_bytes, "tool_output_bytes":self.tool_output_bytes,
            "file_bytes":self.file_bytes, "lua_memory_bytes":self.lua_memory_bytes,
            "lua_instructions":self.lua_instructions, "command_timeout_secs":self.command_timeout_secs,
            "http_timeout_secs":self.http_timeout_secs, "max_subagents":self.max_subagents,
            "exec_network":if self.exec_network_loopback { "loopback" } else { "none" }, "fan_http":self.fan_http, "max_tool_calls":self.max_tool_calls,
            "subagent_turns":self.subagent_turns, "max_retries":self.max_retries,
            "retry_delay_ms":self.retry_delay_ms, "extension_trial":self.extension_trial, "partial_reminder":self.partial_reminder, "completion_review":self.completion_review, "boost":self.boost, "resource_level":self.effective_level(),
            "elastic":self.ceilings(), "docker":self.docker});
        if self.max_commands!=self.default_max_commands {value["max_commands"]=json!(self.max_commands);}
        if !self.environment_command.is_empty() {value["environment_command"]=json!(self.environment_command);}
        if self.computer_model != "gpt-6.2-sol" {value["computer_model"]=json!(self.computer_model);}
        if self.computer_timeout_secs != 300 {value["computer_timeout_secs"]=json!(self.computer_timeout_secs);}
        if !self.servo.is_null() {value["servo"]=self.servo.clone();}
        #[cfg(feature = "full")]
        if self.desktop_allow_drive { value["desktop_allow_drive"] = json!(true); }
        #[cfg(all(feature = "full", target_os = "macos"))]
        if self.desktop_live_view { value["desktop_live_view"] = json!(true); }
        #[cfg(all(feature = "full", target_os = "macos"))]
        if self.desktop_live_view_tailnet { value["desktop_live_view_tailnet"] = json!(true); }
        #[cfg(all(feature = "full", target_os = "macos"))]
        if self.desktop_live_view_screen { value["desktop_live_view_screen"] = json!(true); }
        #[cfg(all(feature = "full", target_os = "macos"))]
        if self.desktop_web_use { value["desktop_web_use"] = json!(true); }
        #[cfg(all(feature = "full", target_os = "macos"))]
        if self.desktop_web_use_tailnet { value["desktop_web_use_tailnet"] = json!(true); }
        #[cfg(feature = "full")]
        if self.desktop_unattended { value["desktop_unattended"] = json!(true); }
        #[cfg(feature = "full")]
        if let Some(apps) = &self.desktop_target_apps { value["desktop_target_apps"] = json!(apps); }
        #[cfg(feature = "full")]
        if let Some(apps) = &self.voice_target_apps { value["voice_target_apps"] = json!(apps); }
        #[cfg(feature = "full")]
        if let Some(targets) = &self.desktop_ax_targets { value["desktop_ax_targets"] = json!(targets); }
        #[cfg(feature = "full")]
        {
            if self.desktop_pointer_speed != Default::default() {
                value["desktop_pointer_speed"] = json!(self.desktop_pointer_speed);
            }
            if self.desktop_call_timeout_ms != DEFAULT_DESKTOP_CALL_TIMEOUT_MS {
                value["desktop_call_timeout_ms"] = json!(self.desktop_call_timeout_ms);
            }
            if self.desktop_feedback_ms != crate::desktop::pointer::DEFAULT_FEEDBACK_MS {
                value["desktop_feedback_ms"] = json!(self.desktop_feedback_ms);
            }
            // The decider is left out when it matches its own default, so a child
            // could not tell that it was chosen. Name the planner that follows.
            if !self.joint_planner() {
                value["desktop_planner"] = json!("screen");
            } else if self.desktop_decider.as_deref().is_some_and(|d| d != "chat") {
                value["desktop_planner"] = json!("joint");
            }
            if let Some(name) = &self.desktop_decider && name != self.default_desktop_decider() {
                value["desktop_decider"] = json!(name);
            }
            #[cfg(feature = "http")]
            if let Some(base) = &self.decision_base_url {
                value["decision_base_url"] = json!(base);
            }
            if let Some(effort) = &self.desktop_decider_effort {
                value["desktop_decider_effort"] = json!(effort);
            }
            if let Some(model) = &self.desktop_decider_model && model != &self.model {
                value["desktop_decider_model"] = json!(model);
            }
            if let Some(app) = &self.voice_target_app { value["voice_target_app"] = json!(app); }
            if let Some(locale) = &self.voice_locale { value["voice_locale"] = json!(locale); }
            if self.voice_open { value["voice_mode"] = json!("open"); }
        }
        if self.computer_max_steps != 30 {value["computer_max_steps"]=json!(self.computer_max_steps);}
        if self.computer_max_requests != 120 {value["computer_max_requests"]=json!(self.computer_max_requests);}
        if self.computer_viewport != "1024x768" {value["computer_viewport"]=json!(self.computer_viewport);}
        if self.designer_model != "gemini-4-carbon" {value["designer_model"]=json!(self.designer_model);}
        if self.designer_max_requests != 8 {value["designer_max_requests"]=json!(self.designer_max_requests);}
        if self.team.as_array().is_some_and(|team| !team.is_empty()) {value["team"]=self.team.clone();}
        if self.implementer_timeout_secs != 1800 {value["implementer_timeout_secs"]=json!(self.implementer_timeout_secs);}
        if !self.implementer_model.is_empty() {
            value["implementer_model"] = json!(self.implementer_model);
        }
        if !self.implementer_effort.is_empty() {
            value["implementer_effort"] = json!(self.implementer_effort);
        }
        if !self.implementer_service_tier.is_empty() {
            value["implementer_service_tier"] = json!(self.implementer_service_tier);
        }
        if self.verifier_harness != "codex" {
            value["verifier_harness"] = json!(self.verifier_harness);
        }
        if !self.verifier_model.is_empty() {
            value["verifier_model"] = json!(self.verifier_model);
        }
        if !self.verifier_effort.is_empty() {
            value["verifier_effort"] = json!(self.verifier_effort);
        }
        if self.verifier_timeout_secs != 900 {
            value["verifier_timeout_secs"] = json!(self.verifier_timeout_secs);
        }
        #[cfg(feature = "full")]
        if let Some(mode) = &self.mcp_disclosure { value["mcp_disclosure"] = json!(mode); }
        if let Some(name)=&self.bundle {value["bundle"]=json!(name);}
        if let Some(policy)=&self.policy {value["policy"]=json!(policy);}
        value
    }

    #[cfg(feature="full")]
    pub(crate) fn deployment_native(&self,args:&Args,tool_only:bool,image:Option<&str>)->Value {
        json!({"preset":args.preset,"extensions":args.selected_extensions(),
            "read_only":args.read_only,"allow_exec":args.allow_exec,
            "executor_stdio":self.executor_stdio,"executor_socket":self.executor_socket,
            "broker_stdio":self.broker_stdio,"broker_socket":self.broker_socket,
            "parent_stdio":self.parent_stdio,"artifact_stdio":self.artifact_stdio,
            "docker":self.docker,"ssh":self.ssh,"candidate_validator":args.candidate_validator,
            "tool_only":tool_only,"tool_image":image})
    }

    /// Non-secret immutable startup policy for a version3 deployment document.
    /// Transport switches/endpoints are bound separately by the native projection.
    #[cfg(feature="full")]
    pub(crate) fn deployment_execution(&self)->Value {
        use sha2::{Digest,Sha256};
        let mut value=json!({"config":self.to_json(),
            "inference":{"model":self.model,"base_url":self.base_url,
                "max_tokens_parameter":self.max_tokens_parameter,
                "model_options":self.model_options,"elastic":self.elastic},
            "daemon":{"max_requests":self.daemon_max_requests,"max_tokens":self.daemon_max_tokens},
            "parent_artifacts_sha256":if self.parent_artifacts.is_null() {Value::Null} else {
                json!(format!("{:x}",Sha256::digest(serde_json::to_vec(&self.parent_artifacts).unwrap())))
            }});
        if !self.deployment_lease.is_null() {value["deployment_lease"]=self.deployment_lease.clone();}
        if !self.parent_deployments.is_null() {
            value["parent_deployments_sha256"]=json!(format!("{:x}",Sha256::digest(serde_json::to_vec(&self.parent_deployments).unwrap())));
        }
        value
    }

    #[cfg(feature="full")]
    pub(crate) fn broker_worker_json(&self)->Value {
        // Same trusted parent/worker policy, not model or delegated-child config.
        let mut value=self.to_json();value["elastic"]=self.elastic.clone();
        if let Some(models) = value.pointer_mut("/elastic/decision/models").and_then(Value::as_object_mut) {
            models.retain(|name, endpoint| {
                let Some(backend) = crate::decision::backend(name) else { return false };
                *endpoint = json!(backend);
                true
            });
        }
        if !self.ssh.is_null() {value["ssh"]=self.ssh.clone();}
        if let Some(path)=&self.secret_broker {value["secret_broker"]=json!(path);}
        if !self.plugin_bindings.is_null() {value["plugin_bindings"]=self.plugin_bindings.clone();}
        if !self.deployment_client.is_null() {value["deployment_client"]=self.deployment_client.clone();}
        if !self.deployment_lease.is_null() {value["deployment_lease"]=self.deployment_lease.clone();}
        if !self.parent_deployments.is_null() {value["parent_deployments"]=self.parent_deployments.clone();}
        if let Some(id)=self.interactive_connection.as_deref() {
            value["connection_kind"]=json!(if id=="claude-code" {"claude_code"}
                else if self.model.starts_with("claude-") {"anthropic_api"} else {"chatgpt"});
        }
        self.add_native_broker_policy(&mut value);
        value
    }

    pub(crate) fn fixed_native_broker_policy(&self)->bool {
        self.broker_anthropic_thinking.is_some() || self.broker_input_token_bound.is_some()
    }

    #[cfg(feature="full")]
    pub(crate) fn add_native_broker_policy(&self,value:&mut Value) {
        if let Some(mode)=&self.broker_anthropic_thinking {value["broker_anthropic_thinking"]=json!(mode);}
        if let Some(bound)=self.broker_input_token_bound {value["broker_input_token_bound"]=json!(bound);}
    }

    fn brokered(&self) -> bool {
        self.broker_stdio || self.broker_socket.is_some() || self.parent_stdio
    }

    #[cfg(feature = "full")]
    fn default_desktop_decider(&self) -> &'static str {
        if self.elastic["decision"]["models"]["clef-2"].is_string()
            && self.elastic["decision"]["max_calls"].as_u64().unwrap_or(0) > 0
            && self.decision_route("clef-2") { "clef-2" } else { "chat" }
    }

    #[cfg(feature = "full")]
    pub(crate) fn desktop_decider(&self) -> &str {
        self.desktop_decider.as_deref().unwrap_or_else(|| self.default_desktop_decider())
    }

    /// All pinned windows at once, unless the user chose the other planner or a
    /// decision model for desktop use.
    #[cfg(feature = "full")]
    pub(crate) fn joint_planner(&self) -> bool {
        match self.desktop_planner.as_deref() {
            Some(name) => name == "joint",
            None => self.desktop_decider.as_deref().is_none_or(|d| d == "chat"),
        }
    }

    pub(crate) fn decision_route(&self, model: &str) -> bool {
        if self.parent_stdio { return false; }
        if model == "jev" { return false; }
        if !self.brokered() { return true; }
        #[cfg(feature = "full")]
        { crate::decision::backend(model).is_some() }
        #[cfg(not(feature = "full"))]
        { let _ = model; false }
    }

    /// Socket brokers can grant models and efforts explicitly. Stdio stays pinned;
    /// output elasticity remains limited to direct transports.
    pub fn ceilings(&self) -> Value {
        let effort = self.model_options.get("reasoning_effort").cloned().unwrap_or(Value::Null);
        let mut efforts: Vec<Value> = if effort.is_null() { vec![] } else { vec![effort.clone()] };
        let mut models = vec![json!(self.model)];
        let mut output = self.max_output_tokens;
        if !self.brokered() && self.elastic.is_object()
            && let Some(n) = self.elastic["max_output_tokens"].as_u64() {
                output = output.max(n as usize);
            }
        if !self.parent_stdio && !self.broker_stdio {
            for e in self.elastic["efforts"].as_array().into_iter().flatten() {
                if !efforts.contains(e) { efforts.push(e.clone()); }
            }
            for m in self.elastic["models"].as_array().into_iter().flatten() {
                if !models.contains(m) { models.push(m.clone()); }
            }
        }
        let decision_models: Vec<Value> = self.elastic.pointer("/decision/models")
            .and_then(Value::as_object).into_iter().flat_map(|m| m.keys())
            .filter(|name| self.decision_route(name)).map(|name| json!(name)).collect();
        json!({"max_output_tokens":output, "efforts":efforts, "models":models, "decision_models":decision_models,
            "default_effort":effort, "default_model":self.model, "brokered":self.brokered()})
    }

    /// Validated copy of this configuration for one request with Lua-chosen options.
    pub fn with_options(&self, options: &Value) -> Result<Config> {
        let object = options.as_object().ok_or_else(|| crate::err!("request options must be an object"))?;
        let ceilings = self.ceilings();
        let mut config = self.clone();
        for (key, value) in object {
            match key.as_str() {
                "max_output_tokens" => {
                    let n = value.as_u64().filter(|n| *n >= 1 && *n as usize <= ceilings["max_output_tokens"].as_u64().unwrap() as usize)
                        .ok_or_else(|| crate::err!("max_output_tokens outside the granted ceiling"))?;
                    config.max_output_tokens = n as usize;
                }
                "reasoning_effort" => {
                    if !ceilings["efforts"].as_array().unwrap().contains(value) {
                        bail!("reasoning_effort not granted");
                    }
                    config.model_options["reasoning_effort"] = value.clone();
                }
                "model" => {
                    if !ceilings["models"].as_array().unwrap().contains(value) {
                        bail!("model not granted");
                    }
                    config.model = value.as_str().unwrap_or_default().to_owned();
                }
                _ => bail!("unknown request option: {key}"),
            }
        }
        Ok(config)
    }

    pub fn validate(&self) -> Result<()> {
        #[cfg(feature = "full")]
        self.validate_desktop_apps()?;
        #[cfg(all(feature = "full", feature = "http"))]
        if let Some(base) = &self.decision_base_url {
            let valid = base.len() <= 512 && !base.contains(['@', '?', '#', '\\'])
                && base.parse::<ureq::http::Uri>().is_ok_and(|uri| {
                    let Some(host) = uri.host().filter(|h| !h.is_empty()) else { return false };
                    let authority = uri.authority().unwrap().as_str();
                    (authority == host || uri.port_u16().is_some_and(|port| port != 0))
                        && (base.starts_with("https://")
                            || (base.starts_with("http://") && matches!(host, "127.0.0.1" | "localhost")))
                });
            if !valid { bail!("decision_base_url requires HTTPS or HTTP on 127.0.0.1 or localhost"); }
        }
        if !(1..=60).contains(&self.computer_max_steps) || self.computer_max_requests == 0
            || !(30..=1800).contains(&self.computer_timeout_secs)
            || !matches!(self.computer_viewport.as_str(),"1024x768"|"1440x900")
            || self.computer_model.is_empty() || self.computer_model.len()>128
            || !self.computer_model.bytes().all(|b| b.is_ascii_alphanumeric() || b"-_.".contains(&b)) {
            bail!("invalid computer use configuration");
        }
        let valid_model = |model: &str| {
            model.len() <= 128
                && model.bytes().all(|b| b.is_ascii_alphanumeric() || b"-_.".contains(&b))
        };
        for (key, model) in [
            ("designer_model", self.designer_model.as_str()),
            ("implementer_model", self.implementer_model.as_str()),
            ("verifier_model", self.verifier_model.as_str()),
        ] {
            if !valid_model(model) || (key == "designer_model" && model.is_empty()) {
                bail!("invalid {key}");
            }
        }
        for (key, effort) in [
            ("implementer_effort", self.implementer_effort.as_str()),
            ("verifier_effort", self.verifier_effort.as_str()),
        ] {
            if !matches!(effort, "" | "low" | "medium" | "high" | "xhigh" | "max") {
                bail!("invalid {key}");
            }
        }
        if !matches!(self.implementer_service_tier.as_str(), "" | "default" | "priority" | "fast" | "ultrafast") {
            bail!("invalid implementer_service_tier");
        }
        if !matches!(self.verifier_harness.as_str(), "codex" | "claude" | "antigravity") {
            bail!("invalid verifier_harness");
        }
        if !(1..=3600).contains(&self.implementer_timeout_secs) {
            bail!("invalid implementer_timeout_secs");
        }
        if !(10..=3600).contains(&self.verifier_timeout_secs) {
            bail!("invalid verifier_timeout_secs");
        }
        if self.fixed_native_broker_policy()
            && (!cfg!(feature="full") || !self.model.starts_with("claude-") || self.base_url_explicit
                || self.broker_anthropic_thinking.as_ref().is_some_and(|v|!matches!(v.as_str(),"adaptive"|"disabled"))
                || self.broker_input_token_bound.is_some_and(|v|v==0 || v>self.max_total_tokens)
                || self.session_models.as_ref().is_some_and(|v|!v.as_array().is_some_and(Vec::is_empty))
                || self.elastic.get("models").is_some_and(|v|!v.as_array().is_some_and(Vec::is_empty))) {
                bail!("native broker policy requires one named Anthropic model, adaptive/disabled thinking and a positive bounded input allowance");
            }
        if !self.deployment_lease.is_null() {
            #[cfg(not(feature="full"))]
            bail!("deployment_lease requires Full");
            #[cfg(feature="full")]
            crate::coordinator_rpc::validate_lease_policy(&self.deployment_lease)?;
        }
        if !self.deployment_client.is_null() && (!cfg!(feature="full")
            || self.deployment_client.as_object().is_none_or(|v|!((v.len()==2 && v.contains_key("root") && v.contains_key("config"))
                || (v.len()==3 && ["generation","client","authority"].iter().all(|key|v.contains_key(*key)))
                || (v.len()==2 && v.contains_key("generation") && v.contains_key("client") && !self.deployment_lease.is_null())))) {bail!("invalid Full deployment_client reference");}
        if !self.plugin_bindings.is_null() && (!cfg!(feature="full")
            || self.plugin_bindings.as_array().is_none_or(|v|v.len()>256)) {bail!("plugin_bindings requires a bounded Full parent array");}
        if !self.ssh.is_null() {
            let targets = self.ssh.as_object().context("ssh must be named target objects")?;
            if targets.is_empty() || targets.len()>16 || targets.keys().any(|name| name.is_empty() || name.len()>128
                || !name.bytes().all(|b| b.is_ascii_alphanumeric() || b"_-".contains(&b))) {
                bail!("ssh requires one to sixteen simple target names");
            }
        }

        if !self.docker.is_null() {
            let object = self.docker.as_object().context("docker must be an object")?;
            if object.keys().any(|k| !matches!(k.as_str(), "program"|"images"|"browser"|"workspace_quota"|"memory_mib")) || !object.contains_key("program") || !object.contains_key("images") {
                bail!("docker requires program and images");
            }
            if object.get("memory_mib").is_some_and(|value| !value.as_u64().is_some_and(|n| (16..=MAX_DOCKER_MEMORY_MIB).contains(&n))) {
                bail!("docker.memory_mib requires 16..2048");
            }
            if let Some(quota) = object.get("workspace_quota") {
                let quota = quota.as_object().context("docker.workspace_quota must be an object")?;
                if quota.len() != 2 || !quota.contains_key("mib") || !quota.contains_key("inodes")
                    || !quota["mib"].as_u64().is_some_and(|n| (1..=MAX_DOCKER_WORKSPACE_MIB).contains(&n))
                    || !quota["inodes"].as_u64().is_some_and(|n| (16..=1_048_576).contains(&n)) {
                    bail!("docker.workspace_quota requires bounded mib and inodes");
                }
            }
            let program = self.docker["program"].as_str().context("docker program must be a path")?;
            if !std::path::Path::new(program).is_absolute() || program.len()>1024 || program.contains('\0') {
                bail!("docker program must be an absolute path");
            }
            let images = self.docker["images"].as_array().context("docker images must be an array")?;
            if images.is_empty() || images.len()>8 || images.iter().any(|image| {
                image.as_str().is_none_or(|image| !image.starts_with("sha256:") || image.len()!=71
                    || !image[7..].bytes().all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c)))
            }) {
                bail!("docker images must contain one to eight pinned local sha256 image IDs");
            }
            if let Some(browser) = object.get("browser")
                && (!cfg!(feature="full") || browser.as_object().is_none_or(|o| o.len()!=2 || !o.contains_key("image") || !o.contains_key("program"))
                    || !images.contains(&browser["image"])
                    || !browser["program"].as_str().is_some_and(|p| std::path::Path::new(p).is_absolute() && p.len()<=1024 && !p.contains('\0'))) {
                    bail!("docker.browser requires Full, a granted image and absolute in-image program");
            }
        }
        if !self.servo.is_null() {
            let object = self.servo.as_object().context("servo must be an object")?;
            if !cfg!(feature = "full") || object.len() != 1
                || !self.servo["program"].as_str().is_some_and(|p| std::path::Path::new(p).is_absolute() && p.len() <= 1024 && !p.contains('\0')) {
                bail!("servo requires Full and an absolute program path");
            }
        }

        if self.executor_stdio && self.executor_socket.is_some() {
            bail!("select only one executor transport");
        }
        if self.broker_stdio && self.broker_socket.is_some() {
            bail!("select only one broker transport");
        }
        if self.connection_kind.is_some() && !self.brokered() {
            bail!("connection_kind requires a broker transport");
        }
        if self.automatic_native_compaction && !self.recoverable_compaction {
            bail!("automatic_native_compaction requires recoverable_compaction");
        }
        if self.memory_decay && !self.recoverable_compaction {
            bail!("memory_decay requires recoverable_compaction");
        }
        if self.context_bytes < 4096
            || self.context_bytes > MAX_CONTEXT_BYTES
            || self.tool_output_bytes < 256
            || self.tool_output_bytes > self.context_bytes / 2
            || self.file_bytes < self.tool_output_bytes
            || self.file_bytes > 4 * 1024 * 1024
            || self.lua_memory_bytes < 4 * 1024 * 1024
            || self.lua_memory_bytes > 128 * 1024 * 1024
            || self.max_turns == 0
            || self.max_turns > 1000
            || self.max_requests == 0
            || self.max_requests > 1000
            || self.daemon_max_requests > 1_000_000_000
            || self.daemon_max_tokens > 1_000_000_000_000
            || self.max_output_tokens == 0
            || self.max_output_tokens > 32768
            || self.max_total_tokens == 0
            || self.lua_instructions < 10_000
            || self.command_timeout_secs == 0
            || self.command_timeout_secs > 3600
            || self.max_commands == 0
            || self.max_commands > 10_000
            || self.http_timeout_secs == 0
            || self.http_timeout_secs > 1800
            || self.max_subagents > if cfg!(feature = "full") { 128 } else { 16 }
            || self.max_tool_calls < 1
            || self.max_tool_calls > 64
            || self.subagent_turns == 0
            || self.subagent_turns > 100
            || self.max_retries > 3
            || self.retry_delay_ms > 5000
        {
            bail!("configuration limits outside supported edge envelope");
        }
        if !self.elastic.is_null() {
            let object = self.elastic.as_object().ok_or_else(|| crate::err!("elastic must be an object"))?;
            for (key, value) in object {
                let valid = match key.as_str() {
                    "max_output_tokens" => value.as_u64().is_some_and(|n| (1..=32768).contains(&n)),
                    "decision" if value["models"].get("jev").is_some() => bail!("jev is no longer supported. Remove the decision grant"),
                    "decision" => value.get("models").and_then(Value::as_object).is_some_and(|models| {
                        value.as_object().is_some_and(|o| o.keys().all(|k| k == "models" || k == "max_calls"))
                            && value.get("max_calls").is_none_or(|n| n.as_u64().is_some_and(|n| n <= 256))
                            && models.len() <= 8
                            && models.iter().all(|(name, url)| !name.is_empty() && name.len() <= 64
                                && url.as_str().is_some_and(|u| (u.starts_with("https://") && u.len() <= 512)
                                    || (cfg!(feature = "full") && u == "cloudflare")))
                    }),
                    "efforts" => value.as_array().is_some_and(|items| {
                        items.len() <= 8 && items.iter().all(|i| i.as_str().is_some_and(|t| !t.is_empty() && t.len() <= 128))
                    }),
                    "models" => value.as_array().is_some_and(|items| {
                        items.len() <= 8 && items.iter().all(|i| i.as_str().is_some_and(|name|
                            !name.is_empty() && name.len() <= 128
                            && !name.chars().any(|c| c.is_control() || c.is_whitespace())))
                    }),
                    _ => false,
                };
                if !valid {
                    bail!("invalid elastic ceiling: {key}");
                }
            }
        }
        if !["max_tokens", "max_completion_tokens"].contains(&self.max_tokens_parameter.as_str()) {
            bail!("unsupported max_tokens_parameter");
        }
        let options = self
            .model_options
            .as_object()
            .ok_or_else(|| crate::err!("model_options must be object"))?;
        for key in options.keys() {
            if [
                "model",
                "messages",
                "tools",
                "tool_choice",
                "functions",
                "function_call",
                "stream",
                "max_tokens",
                "max_completion_tokens",
                "max_output_tokens",
                "n",
                "best_of",
            ]
            .contains(&key.as_str())
            {
                bail!("model_options cannot override {key}");
            }
        }
        Ok(())
    }
}

/// `HRNS_EXTENSIONS` stands for `--extensions` when the command line names none (same syntax,
/// e.g. `+mcp_servers,+web_fetch`). A child task never takes it: its parent chooses for it.
fn with_env_extensions(mut args: Vec<String>, env: Option<String>) -> Vec<String> {
    if let Some(names) = env.filter(|names| !names.trim().is_empty())
        && !args.iter().any(|arg| arg == "--extensions" || arg == "--task" || arg.starts_with("--task=")) {
        args.splice(0..0, ["--extensions".to_owned(), names.trim().to_owned()]);
    }
    args
}

#[cfg(test)]
#[test]
fn env_extensions_apply_only_when_the_command_line_names_none() {
    let env = Some("+web_fetch".to_owned());
    assert_eq!(with_env_extensions(vec!["-p".into(),"go".into()], env.clone()), ["--extensions","+web_fetch","-p","go"]);
    assert_eq!(with_env_extensions(vec!["--extensions".into(),"none".into()], env.clone()), ["--extensions","none"]);
    assert_eq!(with_env_extensions(vec!["--task".into(),"t.json".into()], env.clone()), ["--task","t.json"]);
    assert_eq!(with_env_extensions(vec!["-p".into()], None), ["-p"]);
}

#[cfg(test)]
mod elastic_tests {
    #[cfg(feature = "full")]
    #[test]
    fn desktop_multi_app_config_omits_defaults_and_narrows_downward() {
        use serde_json::json;
        let dir = crate::supervisor::scoped::Directory::new().unwrap();
        let path = dir.0.join("config.json");
        let args = Args::parse_from(["--preset", "full", "--config", path.to_str().unwrap()]
            .into_iter().map(str::to_owned)).unwrap().unwrap();
        let load = |v: serde_json::Value| {
            std::fs::write(&path, v.to_string()).unwrap();
            Config::load(&args)
        };
        let settings = json!({"desktop_target_apps":["TextEdit","Safari"],
            "voice_target_apps":["Safari"], "desktop_ax_targets":{"TextEdit":[],"Safari":[["AXButton","Save Draft"]]}});
        let default = load(json!({})).unwrap().to_json();
        #[cfg(target_os = "macos")]
        {
            for key in ["desktop_web_use", "desktop_web_use_tailnet", "desktop_live_view_screen"] {
                assert!(default.get(key).is_none());
                assert!(load(json!({key:1})).is_err());
                assert!(load(json!({key:false})).unwrap().to_json().get(key).is_none());
                let mut enabled = load(json!({key:true})).unwrap();
                assert_eq!(enabled.broker_worker_json()[key], true);
                enabled.clear_desktop_authority();
                assert!(enabled.to_json().get(key).is_none());
            }
            assert!(default.get("desktop_live_view").is_none());
            assert!(default.get("desktop_live_view_tailnet").is_none());
            assert!(load(json!({"desktop_live_view":1})).is_err());
            assert!(load(json!({"desktop_live_view_tailnet":1})).is_err());
            let mut enabled = load(json!({"desktop_live_view":true,"desktop_live_view_tailnet":true})).unwrap();
            assert_eq!(enabled.to_json()["desktop_live_view"], true);
            assert_eq!(enabled.to_json()["desktop_live_view_tailnet"], true);
            enabled.clear_desktop_authority();
            assert_eq!(enabled.to_json(), default);
        }
        let cfg = load(settings.clone()).unwrap();
        assert_eq!(cfg.narrow_desktop_apps(&["Safari".into()]).unwrap(), ["Safari"]);
        assert!(cfg.narrow_desktop_apps(&["Safari".into(), "Finder".into()]).is_err());
        assert!(cfg.narrow_desktop_apps(&[]).is_err());
        let mut child = cfg.clone();
        child.clear_desktop_authority();
        assert!(settings.as_object().unwrap().keys().all(|key| child.to_json().get(key).is_none()));
        for (key, value) in settings.as_object().unwrap() {
            assert!(default.get(key).is_none());
            assert_eq!(&cfg.to_json()[key], value);
            assert_eq!(&cfg.broker_worker_json()[key], value);
        }
        for bad in [json!([]),json!(["x","x"]),json!([" "]),json!(["a","b","c","d","e"]),json!(["x".repeat(257)])] {
            assert!(load(json!({"desktop_target_apps":bad})).is_err());
        }
        assert!(load(json!({"voice_target_app":"A","voice_target_apps":["A"]})).is_err());
        assert!(load(json!({"desktop_target_apps":["A"],"voice_target_apps":["B"]})).is_err());
    }

    use super::{Access, Args, Config, full_context_bytes, machine_memory_bytes};
    #[cfg(all(feature = "full", feature = "http"))]
    #[test]
    fn decision_base_url_is_opt_in_and_limits_plain_http_to_two_hosts() {
        let tmp = crate::supervisor::scoped::Directory::new().unwrap();
        let path = tmp.0.join("config.json");
        let args = Args::parse_from(["--config", path.to_str().unwrap()].into_iter().map(str::to_owned))
            .unwrap().unwrap();
        assert!(Config::default().to_json().get("decision_base_url").is_none());
        let load = |url: &str| {
            std::fs::write(&path, serde_json::json!({"decision_base_url":url}).to_string()).unwrap();
            Config::load(&args)
        };
        for url in ["http://127.0.0.1:3456/dummy", "http://localhost", "https://proxy.example:443/api/"] {
            assert_eq!(load(url).unwrap().to_json()["decision_base_url"], url);
        }
        for url in ["", "ftp://localhost", "http://localhost.example", "http://127.0.0.2",
            "http://[::1]", "http://127.0.0.1@evil.test", "http://localhost:0", "http://localhost:65536",
            "http://localhost:abc", "https:///missing", "https://", "https://user@host",
            "https://host/a?b", "https://host/#x", "https://host\\x", "https://ho st", "https://host:"] {
            assert!(load(url).is_err(), "{url}");
        }
    }

    #[test]
    fn orchestrate_role_config_loads_and_serializes_only_non_defaults() {
        let path = std::env::temp_dir().join(format!("hrns-role-config-{}.json", std::process::id()));
        let args = super::Args::parse_from([
            "--config".to_owned(), path.to_string_lossy().into_owned(),
        ].into_iter()).unwrap().unwrap();
        struct Cleanup(std::path::PathBuf);
        impl Drop for Cleanup {
            fn drop(&mut self) { let _ = std::fs::remove_file(&self.0); }
        }
        let _cleanup = Cleanup(path.clone());
        let load = |input: serde_json::Value| {
            std::fs::write(&path, input.to_string()).unwrap();
            super::Config::load(&args)
        };
        let defaults = serde_json::json!({
            "designer_model":"gemini-4-carbon", "implementer_model":"", "implementer_effort":"",
            "implementer_service_tier":"", "verifier_harness":"codex", "verifier_model":"",
            "verifier_effort":"", "verifier_timeout_secs":900
        });
        let empty = load(serde_json::json!({})).unwrap().to_json();
        assert_eq!(load(defaults.clone()).unwrap().to_json(), empty);
        for key in defaults.as_object().unwrap().keys() {
            assert!(empty.get(key).is_none(), "{key}");
        }

        let configured = serde_json::json!({
            "designer_model":"designer_1.2", "implementer_model":"gpt-6.2-sol",
            "implementer_effort":"low", "implementer_service_tier":"ultrafast",
            "verifier_harness":"claude", "verifier_model":"gpt-6.2-astra",
            "verifier_effort":"high", "verifier_timeout_secs":10
        });
        let emitted = load(configured.clone()).unwrap().to_json();
        for (key, value) in configured.as_object().unwrap() {
            assert_eq!(emitted[key], *value, "{key}");
        }

        let with = |key: &str, value: serde_json::Value| {
            let mut config = serde_json::json!({});
            config[key] = value;
            load(config)
        };
        for key in ["designer_model", "implementer_model", "verifier_model"] {
            assert!(with(key, serde_json::json!("x".repeat(128))).is_ok());
            for bad in ["x".repeat(129), "two words".into(), "日本語".into(), "a/b".into()] {
                assert!(with(key, serde_json::json!(bad)).unwrap_err().to_string().contains(key));
            }
        }
        assert!(with("designer_model", serde_json::json!("")).is_err());
        for key in ["implementer_effort", "verifier_effort"] {
            for effort in ["low", "medium", "high", "xhigh", "max"] {
                assert!(with(key, serde_json::json!(effort)).is_ok());
            }
            assert!(with(key, serde_json::json!("extra")).is_err());
        }
        for tier in ["default", "priority", "fast", "ultrafast"] {
            assert!(with("implementer_service_tier", serde_json::json!(tier)).is_ok());
        }
        for (key, bad) in [
            ("implementer_service_tier", serde_json::json!("slow")),
            ("verifier_harness", serde_json::json!("gemini")),
            ("verifier_timeout_secs", serde_json::json!(9)),
            ("verifier_timeout_secs", serde_json::json!(3601)),
            ("verifier_timeout_secs", serde_json::json!("900")),
        ] {
            assert!(with(key, bad).unwrap_err().to_string().contains(key));
        }
        assert!(with("verifier_timeout_secs", serde_json::json!(3600)).is_ok());
    }

    #[cfg(feature = "full")]
    use super::full_tool_output_bytes;
    use serde_json::json;

    /// The first real-model orchestrate run (2026-11-25) was refused with "designer not
    /// granted": headless `-p` started its broker without the grant the TUI gave.
    #[cfg(feature = "full")]
    #[test]
    fn designer_grant_depends_on_the_parent_not_on_tui_or_headless() {
        let parse=|extra:&[&str]| Args::parse_from(["--preset","full","--access","full","--allow-exec"].into_iter()
            .chain(extra.iter().copied()).map(str::to_owned)).unwrap().unwrap();
        let config=Config::default();
        assert!(config.designer_enabled(&parse(&["--extensions","+orchestrate"])));
        assert!(config.designer_enabled(&parse(&["--extensions","+orchestrate","-p","go"])));
        assert!(!config.designer_enabled(&parse(&["-p","go"])));
        assert!(!config.designer_enabled(&parse(&["--extensions","+orchestrate","--read-only"])));
        let mut executor=Config::default();
        executor.executor_stdio=true;
        assert!(!executor.designer_enabled(&parse(&["--extensions","+orchestrate"])));
    }

    #[test]
    fn computer_defaults_are_omitted_and_overrides_are_bounded() {
        let mut config=Config::default();
        for key in ["computer_model","computer_max_steps","computer_max_requests","computer_viewport"] {
            assert!(config.to_json().get(key).is_none());
        }
        config.computer_model="gpt-fixture".into();
        config.computer_max_steps=60;
        config.computer_max_requests=5;
        config.computer_viewport="1440x900".into();
        assert!(config.validate().is_ok());
        let serialized=config.to_json();
        assert_eq!(serialized["computer_model"],"gpt-fixture");
        assert_eq!(serialized["computer_max_steps"],60);
        assert_eq!(serialized["computer_max_requests"],5);
        assert_eq!(serialized["computer_viewport"],"1440x900");
        config.computer_max_steps=61;
        assert!(config.validate().is_err());
    }

    #[test]
    fn computer_timeout_is_bounded_and_only_emitted_when_overridden() {
        let mut config = Config::default();
        assert_eq!(config.computer_timeout_secs, 300);
        assert!(config.to_json().get("computer_timeout_secs").is_none());
        for (seconds, valid) in [(29, false), (30, true), (1800, true), (1801, false)] {
            config.computer_timeout_secs = seconds;
            assert_eq!(config.validate().is_ok(), valid);
            assert_eq!(config.to_json()["computer_timeout_secs"], seconds);
        }
    }

    #[test]
    fn access_option_has_a_conservative_default_and_rejects_unknown_levels() {
        let parse=|items:&[&str]| Args::parse_from(items.iter().map(|s|(*s).to_owned()));
        assert_eq!(parse(&["-p","go"]).unwrap().unwrap().access,Access::Hermetic);
        for (name,expected) in [("hermetic",Access::Hermetic),("workspace",Access::Workspace),("full",Access::Full)] {
            assert_eq!(parse(&["-p","go","--access",name]).unwrap().unwrap().access,expected);
        }
        assert_eq!(Access::parse("workspace").unwrap(),Access::Workspace);
        assert!(parse(&["-p","go","--access","unrestricted"]).unwrap_err().to_string().contains("choose hermetic, workspace or full"));
    }

    #[cfg(feature="standard")]
    #[test]
    fn core_is_the_only_profile_and_extensions_resolve_after_all_options() {
        let parse=|items:&[&str]| Args::parse_from(items.iter().map(|s|(*s).to_owned())).unwrap().unwrap();
        let args=parse(&["--extensions","+workflow,+memory,-memory","--profile","core",
            "--preset","standard","-p","go"]);
        assert_eq!(args.selected_extensions(),vec!["source_gate","coding_tools","compaction","workflow"]);
        let first=Config::load(&args).unwrap().prompt_cache_key.unwrap();
        assert_eq!(first.len(),32);
        assert_eq!(first,Config::load(&args).unwrap().prompt_cache_key.unwrap());
        let other=parse(&["--profile","core","--session","other","-p","go"]);
        assert_ne!(first,Config::load(&other).unwrap().prompt_cache_key.unwrap());
        assert!(Config::load(&args).unwrap().automatic_native_compaction);
        assert!(Config::load(&parse(&["-p","go"])).unwrap().automatic_native_compaction);
        let classic=Args::parse_from(["--profile","classic"].into_iter().map(str::to_owned)).unwrap_err();
        assert!(classic.to_string().contains("classic profile was removed"));
    }

    #[cfg(feature = "standard")]
    #[test]
    fn skills_selection_preserves_default_tool_visibility_and_ui_opt_out() {
        for (selection, declined, explicit) in [
            ("+skills", false, false),
            ("-skills", true, false),
            ("-skills,+skills", false, false),
            ("+skills,-skills", true, false),
            ("none", true, true),
            ("+skills,+workflow", false, true),
            ("compaction,standard", false, true),
        ] {
            let mut args = Args::parse_from(
                ["--preset", "standard", "--read-only", "--extensions", selection]
                    .map(str::to_owned).into_iter(),
            ).unwrap().unwrap();
            assert_eq!(args.excluded_extensions.contains("skills"), declined, "{selection}");
            assert_eq!(args.extensions_explicit(), explicit, "{selection}");
            args.ui_skills = true;
            assert_eq!(args.skills_ui_wanted(), !declined, "{selection}");
            assert_eq!(args.selected_extensions().contains(&"skills"), !declined, "{selection}");
            assert_eq!(args.extensions_explicit(), explicit, "{selection}");
        }
    }

    #[cfg(feature = "standard")]
    #[test]
    fn skills_gate_refuses_indirect_execution_routes_command_listing_and_queue_jobs() {
        let mut args = Args::parse_from(
            ["--preset", "standard", "--extensions", "+skills"].map(str::to_owned).into_iter(),
        ).unwrap().unwrap();
        args.launched_by_hrns = false;
        args.parent_pid_marker = false;
        let local = Config::default();
        assert!(args.skills_enabled(&local));
        for remote in [
            Config { environment_command: vec!["env".into()], ..Config::default() },
            Config { executor_socket: Some("/executor.sock".into()), ..Config::default() },
            Config { executor_stdio: true, ..Config::default() },
            Config { parent_stdio: true, ..Config::default() },
        ] {
            assert!(!args.skills_enabled(&remote));
        }
        args.list_commands = true;
        assert!(!args.skills_enabled(&local));
        args.list_commands = false;
        args.daemon = Some("/queue".into());
        assert!(!args.skills_enabled(&local));
    }

    #[test]
    fn command_limits_follow_preset_without_changing_default_json() {
        let parse=|preset:&str| Args::parse_from(["--preset",preset,"-p","go"].into_iter().map(str::to_owned)).unwrap().unwrap();
        for (preset,limit) in [("minimum",128),("standard",200),("full",1000)] {
            if preset=="standard" && !cfg!(feature="standard") {continue;}
            if preset=="full" && !cfg!(feature="full") {continue;}
            let config=Config::load(&parse(preset)).unwrap();
            assert_eq!(config.max_commands,limit);
            assert!(config.to_json().get("max_commands").is_none());
        }
    }

    #[cfg(feature = "full")]
    #[test]
    fn connection_option_is_for_full_headless_print_only() {
        let parse=|items:&[&str]| Args::parse_from(items.iter().map(|s|(*s).to_owned()));
        let args=parse(&["-p","go","--connection","legacy"]).unwrap().unwrap();
        assert_eq!(args.connection.as_deref(),Some("legacy"));
        assert!(parse(&["--connection","legacy"]).is_err());
        assert!(parse(&["-p","go","--connection","legacy","--connection","legacy"]).is_err());
    }

    #[cfg(feature = "full")]
    #[test]
    fn effort_option_sets_or_clears_the_provider_effort_and_rejects_unknown_values() {
        let parse=|items:&[&str]| Args::parse_from(items.iter().map(|s|(*s).to_owned()));
        for value in ["default","low","medium","high","xhigh","max"] {
            let args=parse(&["-p","go","--effort",value]).unwrap().unwrap();
            assert_eq!(Config::load(&args).unwrap().model_options["reasoning_effort"],value);
        }
        assert_eq!(parse(&["-p","go","--effort","fast"]).unwrap().unwrap().effort.as_deref(),Some("fast"));
        let error=parse(&["-p","go","--effort","HIGH!"]).unwrap_err().to_string();
        assert!(error.contains("default, low, medium, high, xhigh, max"));
    }
    #[cfg(feature = "full")]
    #[test]
    fn worker_connection_kind_follows_the_selected_account_and_model() {
        let mut config=Config::default();
        config.model="gpt-6.1-sol".into();
        config.interactive_connection=Some("legacy".into());
        assert_eq!(config.broker_worker_json()["connection_kind"],"chatgpt");
        config.model="claude-sonnet-5-5".into();
        assert_eq!(config.broker_worker_json()["connection_kind"],"anthropic_api");
        config.interactive_connection=Some("claude-code".into());
        assert_eq!(config.broker_worker_json()["connection_kind"],"claude_code");
        assert!(Config::default().to_json().get("connection_kind").is_none());
    }
    #[cfg(feature = "full")]
    #[test]
    fn full_headless_automatic_broker_uses_full_budgets_with_standard_preset() {
        let args=Args::parse_from(["-p".to_owned(),"go".to_owned()].into_iter()).unwrap().unwrap();
        assert_eq!(args.preset,"standard");
        let mut config=Config::load(&args).unwrap();
        let standard=config.max_total_tokens;
        config.use_full_auto_broker_budgets(&args).unwrap();
        let mut full_args=args.clone();full_args.preset="full".into();
        let full=Config::load(&full_args).unwrap();
        assert!(config.max_total_tokens>standard);
        assert_eq!((config.max_requests,config.max_turns,config.max_total_tokens,config.max_output_tokens),
            (full.max_requests,full.max_turns,full.max_total_tokens,full.max_output_tokens));
        assert_eq!(config.http_timeout_secs,Config::load(&args).unwrap().http_timeout_secs);
    }

    #[test]
    fn native_broker_policy_is_explicit_single_model_and_bounded() {
        let valid=Config{model:"claude-sonnet-4-6".into(),broker_anthropic_thinking:Some("adaptive".into()),
            broker_input_token_bound:Some(64),..Config::default()};
        assert_eq!(valid.validate().is_ok(),cfg!(feature="full"));
        assert!(valid.to_json().get("broker_anthropic_thinking").is_none());
        assert!(valid.to_json().get("broker_input_token_bound").is_none());
        let mut invalid=valid.clone();invalid.model="gpt-fixture".into();assert!(invalid.validate().is_err());
        invalid=valid.clone();invalid.broker_anthropic_thinking=Some("enabled".into());assert!(invalid.validate().is_err());
        invalid=valid.clone();invalid.broker_input_token_bound=Some(0);assert!(invalid.validate().is_err());
        invalid=valid.clone();invalid.broker_input_token_bound=Some(valid.max_total_tokens+1);assert!(invalid.validate().is_err());
        invalid=valid.clone();invalid.elastic=json!({"models":["claude-other"]});assert!(invalid.validate().is_err());
        invalid=valid;invalid.base_url_explicit=true;assert!(invalid.validate().is_err());
    }

    #[cfg(feature="full")]
    #[test]
    fn native_broker_policy_survives_trusted_reload_but_not_task_or_lua_export() {
        let directory=crate::supervisor::scoped::Directory::new().unwrap();
        let config=Config{model:"claude-sonnet-4-6".into(),broker_anthropic_thinking:Some("adaptive".into()),
            broker_input_token_bound:Some(64),..Config::default()};
        let mut snapshot=config.broker_worker_json();snapshot["model"]=json!(config.model);
        let path=directory.0.join("worker.json");std::fs::write(&path,serde_json::to_vec(&snapshot).unwrap()).unwrap();
        let args=Args::parse_from(["--root".to_owned(),directory.0.to_string_lossy().into_owned(),
            "--config".to_owned(),path.to_string_lossy().into_owned()].into_iter()).unwrap().unwrap();
        let loaded=Config::load(&args).unwrap();
        assert_eq!(loaded.broker_anthropic_thinking,config.broker_anthropic_thinking);
        assert_eq!(loaded.broker_input_token_bound,config.broker_input_token_bound);
        assert!(loaded.to_json().get("broker_anthropic_thinking").is_none());
        assert!(loaded.to_json().get("broker_input_token_bound").is_none());
        let mut child=args;child.parent_stdio=true;
        assert!(Config::load(&child).unwrap_err().to_string().contains("native broker policy requires a Full parent"));
        let mut policy=json!({"existing":1});config.add_native_broker_policy(&mut policy);
        let mut changed=config;changed.broker_input_token_bound=Some(65);
        let mut other=json!({"existing":1});changed.add_native_broker_policy(&mut other);
        assert_ne!(policy,other);
        let mut unchanged=json!({"existing":1});Config::default().add_native_broker_policy(&mut unchanged);
        assert_eq!(unchanged,json!({"existing":1}));
    }

    #[cfg(feature="full")]
    #[test]
    fn broker_worker_reload_retains_plugin_policy_without_lua_disclosure() {
        let directory=crate::supervisor::scoped::Directory::new().unwrap();
        let config=Config{plugin_bindings:json!([{"path":"/parent/plugin.lua","bytes":9,"sha256":"a".repeat(64)}]),
            deployment_client:json!({"root":"/parent/client","config":"/parent/client.json"}),
            deployment_lease:json!({"lease_ms":30000,"minimum_generation":2}),
            parent_deployments:json!({"worker":"/parent/generations/worker"}),..Config::default()};
        assert!(config.to_json().get("plugin_bindings").is_none());
        let path=directory.0.join("worker.json");
        std::fs::write(&path,serde_json::to_vec(&config.broker_worker_json()).unwrap()).unwrap();
        let args=Args::parse_from(["--root".to_owned(),directory.0.to_string_lossy().into_owned(),
            "--config".to_owned(),path.to_string_lossy().into_owned()].into_iter()).unwrap().unwrap();
        let reloaded=Config::load(&args).unwrap();
        assert_eq!(reloaded.plugin_bindings,config.plugin_bindings);
        assert_eq!(reloaded.deployment_client,config.deployment_client);
        assert_eq!(reloaded.deployment_lease,config.deployment_lease);
        assert!(reloaded.to_json().get("deployment_lease").is_none());
        let mut unleased=config.clone();unleased.deployment_lease=serde_json::Value::Null;
        assert_ne!(config.deployment_execution(),unleased.deployment_execution());
        assert_eq!(reloaded.parent_deployments,config.parent_deployments);
        assert!(reloaded.to_json().get("parent_deployments").is_none());
        assert!(config.deployment_execution().get("parent_deployments_sha256").is_some());
        let mut changed=config.clone();changed.parent_deployments=json!({"worker":"/parent/other/generation"});
        assert_ne!(config.deployment_execution(),changed.deployment_execution());
        assert_eq!(config.to_json(),changed.to_json());
        let mut child=args.clone();child.parent_stdio=true;child.task=Some(super::TaskInput::Path(directory.0.join("task.json")));
        assert!(Config::load(&child).unwrap_err().to_string().contains("deployment_lease requires a Full parent"));
        let mut legacy=config.broker_worker_json();legacy.as_object_mut().unwrap().remove("deployment_lease");
        std::fs::write(&path,serde_json::to_vec(&legacy).unwrap()).unwrap();
        assert!(Config::load(&child).unwrap_err().to_string().contains("parent_deployments requires a Full parent"));
        assert!(reloaded.to_json().get("deployment_client").is_none());
        assert!(reloaded.to_json().get("plugin_bindings").is_none());
    }

    #[test]
    fn full_context_scales_with_machine_memory() {
        const GIB: u64 = 1024 * 1024 * 1024;
        assert_eq!(full_context_bytes(Some(512 * 1024 * 1024)), 48 * 1024);
        assert_eq!(full_context_bytes(Some(GIB)), 48 * 1024);
        assert_eq!(full_context_bytes(Some(2 * GIB)), 128 * 1024);
        assert_eq!(full_context_bytes(Some(8 * GIB)), 256 * 1024);
        assert_eq!(full_context_bytes(Some(64 * GIB)), 512 * 1024);
        assert_eq!(full_context_bytes(None), 128 * 1024);
        assert!(machine_memory_bytes().is_some_and(|bytes| bytes > 0));
    }

    #[test]
    fn config_pipe_is_limited_to_tasks_or_full_headless_execution() {
        let parse = |args: Vec<&str>| super::Args::parse_from(args.into_iter().map(str::to_owned));
        assert_eq!(parse(vec!["--config-fd","3","-p","go"]).is_ok(),cfg!(feature="full"));
        for args in [vec!["--config-fd","3"],vec!["--config-fd","3","-p","go","--rpc"],
            vec!["--config-fd","3","-p","go","--list-tools"],
            vec!["--config-fd","3","-p","go","--parent-stdio"]] {
            assert!(parse(args).is_err());
        }
    }

    #[test]
    fn context_follows_the_model_window_within_machine_memory() {
        use super::{elastic_context_bytes, catalog_window, full_context_bytes};
        const GIB: u64 = 1024 * 1024 * 1024;
        // Unknown window: the memory default, unchanged.
        assert_eq!(elastic_context_bytes(Some(64 * GIB), None), full_context_bytes(Some(64 * GIB)));
        // On a workstation: 3 bytes/token x 85% of the window, below the request frame bound.
        assert_eq!(elastic_context_bytes(Some(64 * GIB), Some(475_000)), 1_211_250);
        assert_eq!(elastic_context_bytes(Some(64 * GIB), Some(2_000_000)), 3 * 1024 * 1024);
        assert_eq!(elastic_context_bytes(Some(8 * GIB), Some(475_000)), 1024 * 1024);
        // Edge boards stay small whatever the model offers.
        assert_eq!(elastic_context_bytes(Some(GIB / 2), Some(475_000)), 48 * 1024);
        assert_eq!(elastic_context_bytes(Some(2 * GIB), Some(475_000)), 256 * 1024);
        // A small window never shrinks below the memory default.
        assert_eq!(elastic_context_bytes(Some(64 * GIB), Some(8_000)), full_context_bytes(Some(64 * GIB)));
        let catalog = serde_json::json!({"models":[{"slug":"m","context_window":500000,"effective_context_window_percent":95},
            {"slug":"bad","context_window":0}]});
        assert_eq!(catalog_window(&catalog, "m"), Some(475_000));
        assert_eq!(catalog_window(&catalog, "bad"), None);
        assert_eq!(catalog_window(&catalog, "other"), None);
    }

    #[cfg(feature = "full")]
    #[test]
    fn full_context_default_does_not_change_other_presets_or_explicit_config() {
        for (preset, expected_context, expected_tool_output, expected_tokens, expected_output_tokens, expected_http_timeout, expected_command_timeout) in [("minimum", 48 * 1024, 8 * 1024, 100_000, 2048, 60, 60), ("standard", 48 * 1024, 8 * 1024, 2_000_000, 2048, 60, 60), ("full", 0, full_tool_output_bytes(full_context_bytes(machine_memory_bytes())), 5_000_000, 32_768, 180, 900)] {
            let args = Args::parse_from(["--preset", preset].into_iter().map(str::to_owned)).unwrap().unwrap();
            let config = Config::load(&args).unwrap();
            let expected_context = if preset == "full" {
                super::elastic_context_bytes(machine_memory_bytes(), super::model_context_tokens(&config.model))
                    .max(full_context_bytes(machine_memory_bytes()))
            } else { expected_context };
            assert_eq!(config.context_bytes, expected_context);
            assert_eq!(config.tool_output_bytes, expected_tool_output);
            assert_eq!(config.max_total_tokens, expected_tokens);
            assert_eq!(config.max_output_tokens, expected_output_tokens);
            assert_eq!(config.http_timeout_secs, expected_http_timeout);
            assert_eq!(config.command_timeout_secs, expected_command_timeout);
        }
        let path = std::env::temp_dir().join(format!("hrns-full-context-{}-{}.json", std::process::id(), std::thread::current().name().unwrap_or("test")));
        std::fs::write(&path, r#"{"context_bytes":8192,"tool_output_bytes":512,"max_total_tokens":7000,"max_output_tokens":4096,"http_timeout_secs":30,"command_timeout_secs":25}"#).unwrap();
        let args = Args::parse_from(["--preset".to_owned(), "full".to_owned(), "--config".to_owned(), path.to_string_lossy().into_owned()].into_iter()).unwrap().unwrap();
        let loaded = Config::load(&args);
        std::fs::remove_file(&path).unwrap();
        let loaded = loaded.unwrap();
        assert_eq!(loaded.context_bytes, 8192);
        assert_eq!(loaded.max_total_tokens, 7000);
        assert_eq!(loaded.max_output_tokens, 4096);
        assert_eq!(loaded.http_timeout_secs, 30);
        assert_eq!(loaded.command_timeout_secs, 25);
        std::fs::write(&path, r#"{"context_bytes":16384}"#).unwrap();
        let args = Args::parse_from(["--preset".to_owned(), "full".to_owned(), "--config".to_owned(), path.to_string_lossy().into_owned()].into_iter()).unwrap().unwrap();
        let narrowed = Config::load(&args).unwrap();
        assert_eq!(narrowed.tool_output_bytes, 8192);
        std::fs::write(&path, r#"{"context_bytes":16384,"tool_output_bytes":16384}"#).unwrap();
        assert!(Config::load(&args).is_err(), "explicit oversized output must fail");
        std::fs::remove_file(path).unwrap();
    }

    #[cfg(feature = "full")]
    #[test]
    fn mcp_disclosure_override_round_trips_and_rejects_invalid_values() {
        assert!(Config::default().to_json().get("mcp_disclosure").is_none());
        let path = std::env::temp_dir().join(format!("hrns-mcp-disclosure-{}.json", std::process::id()));
        let args = Args::parse_from(["--config".to_owned(), path.to_string_lossy().into_owned()].into_iter())
            .unwrap().unwrap();
        for mode in ["adaptive", "eager", "deferred", "unexpected"] {
            std::fs::write(&path, json!({"mcp_disclosure":mode}).to_string()).unwrap();
            let loaded = Config::load(&args);
            if mode == "unexpected" {
                assert!(loaded.err().unwrap().to_string().contains("mcp_disclosure"));
            } else {
                assert_eq!(loaded.unwrap().to_json()["mcp_disclosure"], mode);
            }
        }
        std::fs::remove_file(path).unwrap();
    }

    #[test]
    fn model_options_cannot_replace_tool_authority_or_multiply_completions() {
        for key in ["tool_choice","functions","function_call","max_output_tokens","n","best_of"] {
            let config=Config{model_options:json!({key:null}),..Config::default()};
            assert!(config.validate().unwrap_err().to_string()
                .contains(&format!("model_options cannot override {key}")));
        }
        let config=Config{model_options:json!({"temperature":0,"reasoning_effort":"low"}),
            ..Config::default()};
        config.validate().unwrap();
    }

    fn direct() -> Config {
        let mut c = Config { model: "small".into(), ..Config::default() };
        c.model_options = json!({"reasoning_effort":"low"});
        c.elastic = json!({"max_output_tokens":8192, "efforts":["none","high"], "models":["decider"]});
        c.validate().unwrap();
        c
    }

    #[test]
    fn options_stay_inside_granted_ceilings() {
        let c = direct();
        let ceilings = c.ceilings();
        assert_eq!(ceilings["max_output_tokens"], 8192);
        assert_eq!(ceilings["efforts"], json!(["low","none","high"]));
        assert_eq!(ceilings["models"], json!(["small","decider"]));
        let chosen = c.with_options(&json!({"max_output_tokens":6000,"reasoning_effort":"high","model":"decider"})).unwrap();
        assert_eq!((chosen.max_output_tokens, chosen.model.as_str()), (6000, "decider"));
        assert_eq!(chosen.model_options["reasoning_effort"], "high");
        for bad in [json!({"max_output_tokens":9000}), json!({"reasoning_effort":"max"}),
                    json!({"model":"other"}), json!({"temperature":0}), json!({"max_output_tokens":0})] {
            assert!(c.with_options(&bad).is_err(), "{bad}");
        }
    }

    #[test]
    fn socket_effort_grants_preserve_stdio_and_output_limits() {
        let mut c = direct();
        for invalid in ["with space", "with\nline", "\tbad"] {
            let mut bad = c.clone();
            bad.elastic["models"] = json!([invalid]);
            assert!(bad.validate().is_err(), "{invalid:?} must not be a selectable model");
        }
        c.broker_stdio = true;
        assert_eq!(c.ceilings()["models"], json!(["small"]));
        assert!(c.with_options(&json!({"model":"decider"})).is_err());
        assert!(c.with_options(&json!({"reasoning_effort":"low"})).is_ok());
        assert!(c.with_options(&json!({"reasoning_effort":"high"})).is_err());
        c.broker_stdio = false;
        c.broker_socket = Some("/tmp/unused-model-test.sock".into());
        assert_eq!(c.with_options(&json!({"model":"decider"})).unwrap().model, "decider");
        assert_eq!(c.with_options(&json!({"reasoning_effort":"high"})).unwrap().model_options["reasoning_effort"],"high");
        assert!(c.with_options(&json!({"max_output_tokens":6000})).is_err());
        let mut ungranted=c.clone();ungranted.elastic["efforts"]=json!([]);
        assert!(ungranted.with_options(&json!({"reasoning_effort":"high"})).is_err());
        c.parent_stdio = true;
        assert!(c.with_options(&json!({"reasoning_effort":"high"})).is_err());
        assert!(c.with_options(&json!({"model":"decider"})).is_err());
        let mut bad = Config { elastic: json!({"max_output_tokens":100000}), ..Config::default() };
        assert!(bad.validate().is_err());
        bad.elastic = json!({"cpus":4});
        assert!(bad.validate().is_err());
    }

    #[test]
    fn docker_workspace_limit_is_parent_bounded() {
        let image = format!("sha256:{}", "a".repeat(64));
        let mut config = Config {docker:json!({"program":"/usr/bin/docker","images":[image],
            "workspace_quota":{"mib":crate::config::MAX_DOCKER_WORKSPACE_MIB,"inodes":32768}}),
            ..Config::default()};
        assert!(config.validate().is_ok());
        for invalid in [json!(0),json!(crate::config::MAX_DOCKER_WORKSPACE_MIB+1),json!(1024.0),json!("1024")] {
            config.docker["workspace_quota"]["mib"]=invalid;
            assert!(config.validate().is_err());
        }
    }

    #[test]
    fn docker_memory_limit_is_parent_bounded() {
        let image = format!("sha256:{}", "a".repeat(64));
        let mut config = Config { docker: json!({"program":"/usr/bin/docker","images":[image],
            "memory_mib":128}), ..Config::default() };
        assert!(config.validate().is_ok());
        config.docker["memory_mib"]=json!(crate::config::MAX_DOCKER_MEMORY_MIB);
        assert!(config.validate().is_ok());
        for invalid in [json!(0),json!(15),json!(2049),json!(128.0),json!("128"),json!(null)] {
            config.docker["memory_mib"] = invalid;
            assert!(config.validate().is_err());
        }
    }
}

/// Accept `https://HOST[:PORT]` only: the access token travels in the address, and a path, query or
/// user part would not be an origin.
pub(crate) fn web_origin(value: &str) -> Result<String> {
    let authority = value.strip_prefix("https://").context("--web-origin must be https://HOST[:PORT]")?;
    let (host, port) = match authority.rsplit_once(':') {
        Some((host, port)) => (host, Some(port)),
        None => (authority, None),
    };
    let label = |label: &str| !label.is_empty() && label.len() <= 63 && !label.starts_with('-') && !label.ends_with('-')
        && label.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-');
    if host.len() > 253 || !host.split('.').all(label) {
        bail!("--web-origin must be https://HOST[:PORT] with a lowercase host name");
    }
    match port.map(|port| (port, port.parse::<u16>())) {
        None => Ok(value.to_owned()),
        Some((text, Ok(port))) if port != 0 && text == port.to_string() =>
            Ok(if port == 443 { format!("https://{host}") } else { value.to_owned() }),
        _ => bail!("--web-origin has an invalid port"),
    }
}

#[cfg(test)]
mod web_origin_tests {
    use super::web_origin;

    #[test]
    fn accepts_only_an_https_origin() {
        assert_eq!(web_origin("https://box.example.ts.net").unwrap(), "https://box.example.ts.net");
        assert_eq!(web_origin("https://box.example.ts.net:8443").unwrap(), "https://box.example.ts.net:8443");
        assert_eq!(web_origin("https://box.example.ts.net:443").unwrap(), "https://box.example.ts.net");
        for bad in ["http://box.example", "https://", "https://box.example/", "https://box.example/x",
            "https://user@box.example", "https://box.example:0", "https://box.example:08443", "https://box.example:99999",
            "https://Box.example", "https://box..example", "https://-box.example", "https://box.example?x=1",
            "https://[::1]:8443", "box.example"] {
            assert!(web_origin(bad).is_err(), "{bad}");
        }
    }
}

/// One orchestrate team member: who it is, what it does and which harness and model run it.
#[derive(Clone, Debug, PartialEq)]
pub struct TeamMember {
    pub name: String,
    /// `plan`, `review` or `implement`.
    pub role: String,
    /// `gemini` (through the control broker), `claude`, `codex` or `antigravity`.
    pub harness: String,
    pub model: String,
    pub effort: String,
    pub service_tier: String,
    pub timeout_secs: u64,
}

/// The team when none is configured: Gemini plans, Claude (Fable) reviews, Codex (Sol, low, fast)
/// implements. The orchestrator is the session's own model.
pub fn default_team() -> Value {
    json!([
        {"name":"planner","role":"plan","harness":"gemini","model":"gemini-4-carbon"},
        {"name":"reviewer","role":"review","harness":"claude","model":"claude-fable-5-2"},
        {"name":"implementer","role":"implement","harness":"codex","model":"gpt-6.2-sol","effort":"low","service_tier":"fast"},
    ])
}

/// Validate a `team` value: at most 8 members with distinct names, known roles and harnesses,
/// and a harness that can do the role (Claude Code and Gemini never write).
pub fn team_members(value: &Value) -> Result<Vec<TeamMember>> {
    let list = value.as_array().context("team must be an array")?;
    if list.len() > 8 { bail!("team has at most 8 members"); }
    let mut members: Vec<TeamMember> = Vec::new();
    for item in list {
        let object = item.as_object().context("team member must be an object")?;
        for key in object.keys() {
            if !["name","role","harness","model","effort","service_tier","timeout_secs"].contains(&key.as_str()) {
                bail!("unknown team member key {key}");
            }
        }
        let text = |key: &str| -> Result<String> {
            match object.get(key) {
                None => Ok(String::new()),
                Some(v) => {
                    let s = v.as_str().ok_or_else(|| crate::err!("team member {key} must be a string"))?;
                    if s.len() > 128 || s.chars().any(|c| c.is_control() || c.is_whitespace()) { bail!("invalid team member {key}"); }
                    Ok(s.to_owned())
                }
            }
        };
        let member = TeamMember {
            name: text("name")?, role: text("role")?, harness: text("harness")?, model: text("model")?,
            effort: text("effort")?, service_tier: text("service_tier")?,
            timeout_secs: match object.get("timeout_secs") {
                None => 1800,
                Some(v) => v.as_u64().filter(|n| (30..=3600).contains(n)).context("team member timeout_secs must be 30..3600")?,
            },
        };
        if member.name.is_empty() || member.name.len() > 24
            || !member.name.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b"-_".contains(&b)) {
            bail!("team member name must be 1..24 of a-z, 0-9, - and _");
        }
        if members.iter().any(|m| m.name == member.name) { bail!("duplicate team member {}", member.name); }
        if !["plan","review","implement"].contains(&member.role.as_str()) { bail!("team member role must be plan, review or implement"); }
        if !["gemini","claude","codex","antigravity"].contains(&member.harness.as_str()) {
            bail!("team member harness must be gemini, claude, codex or antigravity");
        }
        if member.role == "implement" && !["codex","antigravity"].contains(&member.harness.as_str()) {
            bail!("only codex and antigravity members can implement");
        }
        if member.harness == "gemini" && member.model.is_empty() { bail!("a gemini member names its model"); }
        if !["","fast","flex","priority"].contains(&member.service_tier.as_str()) { bail!("service_tier must be fast, flex or priority"); }
        members.push(member);
    }
    Ok(members)
}

#[cfg(test)]
mod team_tests {
    use super::*;
    #[test]
    fn the_default_team_is_valid_and_bad_members_are_refused() {
        let team = team_members(&default_team()).unwrap();
        assert_eq!(team.iter().map(|m| m.role.as_str()).collect::<Vec<_>>(), ["plan","review","implement"]);
        for bad in [
            json!([{"name":"a","role":"implement","harness":"claude"}]),
            json!([{"name":"a","role":"plan","harness":"gemini"}]),
            json!([{"name":"a","role":"plan","harness":"codex"},{"name":"a","role":"plan","harness":"codex"}]),
            json!([{"name":"A","role":"plan","harness":"codex"}]),
            json!([{"name":"a","role":"guess","harness":"codex"}]),
            json!([{"name":"a","role":"plan","harness":"codex","extra":1}]),
        ] {
            assert!(team_members(&bad).is_err(), "{bad}");
        }
    }
}

#[cfg(all(test, feature = "full"))]
#[test]
fn worker_pipe_binds_parent_and_consumes_once() {
    use crate::mcp_security::turn_handoff::{DeferredTurn, Handoff};
    use std::{
        io::Write,
        process::{Command, Stdio},
    };
    if let Ok(nonce) = std::env::var("HRNS_TEST_HANDOFF") {
        let args = Args::parse_inner(
            true,
            [
                "--access",
                "hermetic",
                "--preset",
                "full",
                "-p",
                "--json",
                "--no-exec",
                "--mcp-turn-input",
                &nonce,
            ]
            .map(String::from)
            .into_iter(),
        );
        let result = args.and_then(|a| {
            let a = a.unwrap();
            assert!(a.tui_ask_worker);
            Handoff::consume(&a.root, &a.session, &nonce)
        });
        match std::env::var("HRNS_EXPECT_HANDOFF").unwrap().as_str() {
            "accept" => {
                result.unwrap();
            }
            "replay" => assert!(result.is_err()),
            reason => assert!(result.err().unwrap().to_string().contains(reason)),
        }
        return;
    }
    let root = std::env::temp_dir().join(format!("hrns-worker-{}", std::process::id()));
    std::fs::create_dir(&root).unwrap();
    let handoff =
        Handoff::create(&root, "main", DeferredTurn::external(None, "hello".into())).unwrap();
    let launch = |change: serde_json::Value, expected: &str| {
        let mut frame = serde_json::json!({
            "session":"main","operation":"prompt","surface":"web","nonce":handoff.nonce,
            "preset":"full","bundle":"web","layers":[],"extensions":[],"standard_explicit":false,
            "skills":false,"access":"hermetic","read_only":false,"allow_exec":false,"followup_ids":[]
        });
        frame
            .as_object_mut()
            .unwrap()
            .extend(change.as_object().unwrap().clone());
        let bytes = serde_json::to_vec(&frame).unwrap();
        let mut child = Command::new(std::env::current_exe().unwrap())
            .args([
                "--exact",
                "config::worker_pipe_binds_parent_and_consumes_once",
            ])
            .current_dir(&root)
            .env("HOME", &root)
            .env(crate::spawn::LAUNCHED, "1")
            .env("HRNS_WORKER_PIPE", "1")
            .env("HRNS_TEST_HANDOFF", &handoff.nonce)
            .env("HRNS_EXPECT_HANDOFF", expected)
            .stdin(Stdio::piped())
            .spawn()
            .unwrap();
        let mut stdin = child.stdin.take().unwrap();
        stdin
            .write_all(&(bytes.len() as u32).to_be_bytes())
            .unwrap();
        stdin.write_all(&bytes).unwrap();
        drop(stdin);
        assert!(child.wait().unwrap().success());
    };
    for change in [
        serde_json::json!({"session":"other"}),
        serde_json::json!({"operation":"compact"}),
        serde_json::json!({"allow_exec":true}),
        serde_json::json!({"access":"full"}),
        serde_json::json!({"read_only":true}),
        serde_json::json!({"nonce":"forged"}),
    ] {
        launch(change, "worker plan mismatch");
    }
    launch(
        serde_json::json!({"approval_session":"forged"}),
        "worker plan mismatch",
    );
    launch(serde_json::json!({"skills":true}), "worker plan mismatch");
    launch(serde_json::json!({}), "accept");
    launch(serde_json::json!({}), "replay");
    drop(handoff);
    std::fs::remove_dir_all(root).unwrap();
}

#[cfg(all(test, feature = "full"))]
#[test]
fn worker_pipe_checks_lease_after_owner_kill() {
    use std::io::{BufRead, BufReader, Write};
    use std::process::{Command, Stdio};

    match std::env::var("HRNS_TEST_REFRESH").as_deref() {
        Ok("owner") => {
            let lease =
                crate::approvals::interactive::Session::start(std::path::Path::new("."), "main")
                    .unwrap();
            writeln!(std::io::stdout(), "lease={}", lease.nonce("main").unwrap()).unwrap();
            let mut line = String::new();
            std::io::stdin().read_line(&mut line).unwrap();
            return;
        }
        Ok("worker") => {
            let nonce = std::env::var("HRNS_TEST_LEASE").unwrap();
            let result = Args::parse_inner(
                true,
                [
                    "--access",
                    "hermetic",
                    "--preset",
                    "full",
                    "-p",
                    "--json",
                    "--no-exec",
                    "--tui-mcp-refresh",
                    "--tui-approval-session",
                    &nonce,
                ]
                .map(String::from)
                .into_iter(),
            );
            match result {
                Ok(Some(a)) if a.tui_ask_worker && a.tui_mcp_refresh => {
                    println!("refresh accepted")
                }
                Err(error) => println!("refresh refused {error}"),
                _ => panic!("missing refresh worker"),
            }
            return;
        }
        _ => {}
    }
    let root = std::env::temp_dir().join(format!("hrns-refresh-{}", std::process::id()));
    std::fs::create_dir(&root).unwrap();
    let process = |role| {
        let mut cmd = Command::new(std::env::current_exe().unwrap());
        cmd.args([
            "--exact",
            "config::worker_pipe_checks_lease_after_owner_kill",
            "--nocapture",
        ])
        .current_dir(&root)
        .env("HOME", &root)
        .env("HRNS_TEST_REFRESH", role)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped());
        cmd
    };
    let mut owner = process("owner").spawn().unwrap();
    let nonce = BufReader::new(owner.stdout.take().unwrap())
        .lines()
        .find_map(|line| {
            line.unwrap()
                .split_once("lease=")
                .map(|(_, nonce)| nonce.to_owned())
        })
        .unwrap();
    let refresh = || {
        let bytes = serde_json::to_vec(&serde_json::json!({
            "session":"main","operation":"refresh","surface":"web","approval_session":nonce,
            "preset":"full","bundle":"web","layers":[],"extensions":["mcp_servers"],
            "standard_explicit":false,"skills":false,"access":"hermetic","read_only":false,
            "allow_exec":false,"followup_ids":[]
        }))
        .unwrap();
        let mut worker = process("worker")
            .env(crate::spawn::LAUNCHED, "1")
            .env("HRNS_WORKER_PIPE", "1")
            .env("HRNS_TEST_LEASE", &nonce)
            .spawn()
            .unwrap();
        let mut input = worker.stdin.take().unwrap();
        input
            .write_all(&(bytes.len() as u32).to_be_bytes())
            .unwrap();
        input.write_all(&bytes).unwrap();
        drop(input);
        let output = worker.wait_with_output().unwrap();
        assert!(output.status.success(), "{output:?}");
        String::from_utf8(output.stdout).unwrap()
    };
    let live = refresh();
    owner.kill().unwrap();
    owner.wait().unwrap();
    let expired = refresh();
    std::fs::remove_dir_all(root).unwrap();
    assert!(live.contains("refresh accepted"), "{live}");
    assert!(
        expired.contains("refresh refused approval session ended"),
        "{expired}"
    );
}
