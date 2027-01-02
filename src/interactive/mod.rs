//! Conversation actions shared by Full front ends.
use crate::{
    config::{Args, Config},
    error::{Context, Result},
    skills::{self, Discovery, Roots, Skill},
    terminal::{self, Process, TurnMode, WorkerStart},
};
pub(crate) mod connections;
pub(crate) mod live;
pub(crate) mod models;
pub(crate) mod queue;
pub(crate) mod shell;
pub(crate) mod views;
use crate::mcp_security::turn_handoff::DeferredTurn;
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{collections::BTreeMap, io::Write, path::{Path, PathBuf}};

fn resolve(
    args: &mut Args,
    config: &mut Config,
) -> Result<(String, Vec<String>, BTreeMap<String, String>)> {
    use models::{
        bundled_model_names, preferred_route_model, read_model_history, read_ui_preferences,
        same_connection_model,
    };
    if args.config.is_none() && args.config_fd.is_none() {
        let saved = read_ui_preferences()?;
        if config.model.is_empty() && args.model_source == crate::config::ModelSource::None
            && let Some(model) = saved.model {
                config.model = model;
            }
        if args.effort.is_none() && config.model_options.get("reasoning_effort").is_none()
            && let Some(effort) = saved.effort {
                config.model_options["reasoning_effort"] = json!(effort);
                args.effort = Some(effort);
            }
        if args.extensions.is_none() && !args.bundle.explicit
            && let Some(extensions) = saved.extensions
        {
            let names = extensions.join(",");
            let parsed = Args::parse_from(
                [
                    "--preset".to_owned(),
                    args.preset.clone(),
                    "--extensions".to_owned(),
                    if names.is_empty() {
                        "none".to_owned()
                    } else {
                        names
                    },
                ]
                .into_iter(),
            )?
            .context("UI extension selection missing")?;
            args.explicit_standard = parsed.explicit_standard;
            args.extensions = parsed.extensions;
            args.excluded_extensions = parsed.excluded_extensions;
        }
    }
    let mut provider_model: Option<String> = None;
    let mut connection_models = BTreeMap::new();
    for model in std::iter::once(config.model.as_str()).chain(
        config.elastic["models"]
            .as_array()
            .into_iter()
            .flatten()
            .filter_map(Value::as_str),
    ) {
        let provider = if model.starts_with("claude-") {
            Some("anthropic")
        } else if !model.is_empty() {
            Some("chatgpt")
        } else {
            None
        };
        if let Some(provider) = provider {
            connection_models
                .entry(provider.into())
                .or_insert_with(|| model.to_owned());
        }
    }
    if config.broker_socket.is_none()
        && !config.base_url_explicit
        && !config.fixed_native_broker_policy()
    {
        let home = PathBuf::from(std::env::var_os("HOME").context("HOME is required")?);
        let (mut id, mut directory, mut saved_model) =
            crate::controller::connections::selection(&home)?;
        if let Some(requested) = args
            .connection
            .as_ref()
            .filter(|requested| **requested != id)
        {
            directory = crate::controller::connections::for_id(&home, requested)?;
            id = requested.clone();
            saved_model = None;
        }
        // Recover older preferences written for a different connection. Never change the account
        // to make an incompatible preference work. Explicit command-line/config models stay explicit.
        let chatgpt = directory.join("account.json").try_exists()?;
        let anthropic = directory.join("anthropic.json").try_exists()?;
        provider_model = if id == "claude-code" {
            Some("claude-default".into())
        } else if chatgpt && !anthropic {
            Some(crate::config::DEFAULT_MODEL.into())
        } else if anthropic && !chatgpt {
            bundled_model_names("anthropic").into_iter().next()
        } else {
            None
        };
        if config.model.is_empty() {
            config.model = saved_model.clone().unwrap_or_default();
        }
        if let Some(default) = &provider_model
            && args.model_source == crate::config::ModelSource::None
            && args.config.is_none()
        {
            let provider = if default.starts_with("claude-") {
                "anthropic"
            } else {
                "chatgpt"
            };
            config.model =
                preferred_route_model(provider, &id, &config.model, saved_model.as_deref())
                    .unwrap_or(default)
                    .to_owned();
        }
        config.interactive_connection = Some(id);
    }
    if config.model.is_empty() {
        config.model = crate::config::DEFAULT_MODEL.into();
    }
    if args.model.is_none() {
        args.model = Some(config.model.clone());
    }
    let broker_model = if config.model.is_empty() {
        crate::config::DEFAULT_MODEL.to_owned()
    } else {
        config.model.clone()
    };
    let mut allowed_models = vec![broker_model.clone()];
    for model in read_model_history()? {
        if !allowed_models.contains(&model) {
            allowed_models.push(model);
        }
    }
    if !config.fixed_native_broker_policy() {
        for model in config.elastic["models"]
            .as_array()
            .into_iter()
            .flatten()
            .filter_map(Value::as_str)
            .map(str::to_owned)
        {
            if !allowed_models.contains(&model) && allowed_models.len() < 17 {
                allowed_models.push(model);
            }
        }
    }
    if let Some(default) = provider_model {
        allowed_models
            .retain(|name| name == &broker_model || same_connection_model(&default, name));
    }
    // A model switch starts a new broker and a new budget; old names are UI history only.
    config.session_models = None;
    Ok((broker_model, allowed_models, connection_models))
}

pub(crate) const IDLE_COMMANDS: &[&str] = &[
    "/help",
    "/status",
    "/plan",
    "/model",
    "/effort",
    "/tools",
    "/jobs",
    "/job",
    "/queue-note",
    "/queue",
    "/pipeline",
    "/harness",
    "/new",
    "/clear",
    "/resume",
    "/sessions",
    "/session",
    "/approve",
    "/deny",
    "/accounts",
    "/login",
    "/logout",
    "/quit",
    "/exit",
    "/exec",
    "/compact",
    "/undo",
    "/rewind",
    "/mcp",
    "/approvals",
    "/doctor",
    "/memory",
    "/skills",
    "/skill",
    "/copy",
    "/export",
    "/usage",
    "/cost",
];
pub(crate) const RUNNING_COMMANDS: &[&str] = &[
    "/mcp",
    "/help",
    "/status",
    "/plan",
    "/tools",
    "/skills",
    "/jobs",
    "/job",
    "/queue-note",
    "/queue",
];

#[derive(Default)]
pub(crate) struct CommandCatalogue {
    commands: Vec<(String, String, String)>,
    base_command_count: Option<usize>,
    skills: Option<Discovery>,
}

impl CommandCatalogue {
    fn set_skills(&mut self, skills: Option<Discovery>) {
        if let Some(base_command_count) = self.base_command_count {
            self.commands.truncate(base_command_count);
            if let Some(discovery) = &skills {
                let shorthand = discovery.commands(&|name| {
                    web_builtin(name) || self.commands.iter().any(|item| item.0 == name)
                });
                self.commands.extend(shorthand);
            }
        }
        self.skills = skills;
    }
}

fn discover_skills(args: &Args, config: &Config) -> Result<Option<Discovery>> {
    if !args.skills_ui_wanted() {
        return Ok(None);
    }
    // Apply the same gate to UI discovery as to the worker that will use the skill.
    let mut worker = args.clone();
    worker.ui_skills = true;
    if let Some(names) = &mut worker.extensions
        && !names.iter().any(|name| name == "skills")
    {
        names.push("skills".into());
    }
    if !worker.skills_enabled(config) {
        return Ok(None);
    }
    let roots = Roots::for_args(args)?;
    Ok(Some(skills::discover(&roots, &crate::CANCELLED)))
}

pub(crate) fn command_mcp_servers(args: &Args) -> Vec<String> {
    if args.access == crate::config::Access::Full && args.selected_extensions().contains(&"mcp_servers") {
        crate::mcp_client::enabled_server_names(&args.root).unwrap_or_default()
    } else {
        Vec::new()
    }
}

pub(crate) fn load_lua_commands(
    args: &Args, config: &Config, mcp_servers: &[String],
) -> Result<CommandCatalogue> {
    let list=crate::runtime::command_catalog::inspect(args,config)?;
    let mut commands = list
        .as_array()
        .into_iter()
        .flatten()
        .filter(|item| {
            item["name"] != "orchestrate"
                || (args.access == crate::config::Access::Full
                    && !args.read_only
                    && args.allow_exec)
        })
        .filter_map(|item| {
            Some((
                format!("/{}", item["name"].as_str()?),
                item["description"].as_str()?.to_owned(),
                item["prompt"].as_str()?.to_owned(),
            ))
        })
        .collect::<Vec<_>>();
    // MCP servers' prompts, when this conversation uses the servers.
    for command in crate::mcp_client::prompt_commands(&args.root, mcp_servers) {
        if !commands.iter().any(|c| c.0 == command.0) {
            commands.push(command);
        }
    }
    // Claude Code's markdown commands work here too; a built-in or Lua command keeps its name.
    for command in markdown_commands(&args.root) {
        if !web_builtin(&command.0) && !commands.iter().any(|c| c.0 == command.0) {
            commands.push(command);
        }
    }
    let mut catalogue = CommandCatalogue {
        base_command_count: Some(commands.len()),
        commands,
        skills: None,
    };
    catalogue.set_skills(discover_skills(args, config).unwrap_or_else(|error| {
        eprintln!("スキルを検索できませんでした: {error}");
        None
    }));
    Ok(catalogue)
}

/// `.claude/commands/NAME.md` (workspace, then home) and Codex's `~/.codex/prompts/NAME.md`, as
/// (/NAME, description, prompt). The description is the front matter's `description:` or the first
/// line; `$ARGUMENTS` in the body takes what follows the command and `$1`..`$9` its words.
pub(crate) fn markdown_commands(root: &std::path::Path) -> Vec<(String, String, String)> {
    let mut found = Vec::new();
    let home = std::env::var_os("HOME").map(std::path::PathBuf::from);
    // The user's own commands come first, so a cloned workspace cannot replace one of the same name.
    let dirs = [home.as_ref().map(|h| h.join(".claude/commands")), home.as_ref().map(|h| h.join(".codex/prompts")),
        Some(root.join(".claude/commands"))];
    for dir in dirs.into_iter().flatten() {
        let Ok(entries) = std::fs::read_dir(&dir) else { continue };
        let mut entries: Vec<_> = entries.flatten().collect();
        entries.sort_by_key(|e| e.file_name());
        for entry in entries.into_iter().take(64) {
            let name = entry.file_name().to_string_lossy().into_owned();
            let Some(stem) = name.strip_suffix(".md") else { continue };
            if stem.is_empty() || !stem.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-' || b == b'_') { continue; }
            let Ok(text) = std::fs::read_to_string(entry.path()) else { continue };
            if text.len() > 64 * 1024 { continue; }
            let (front, body) = match text.strip_prefix("---\n").and_then(|rest| rest.split_once("\n---\n")) {
                Some((front, body)) => (front, body),
                None => ("", text.as_str()),
            };
            let description = front.lines().find_map(|line| line.strip_prefix("description:")).map(|d| d.trim().trim_matches('"').to_owned())
                .or_else(|| body.lines().map(str::trim).find(|l| !l.is_empty()).map(|l| l.trim_start_matches('#').trim().chars().take(60).collect()))
                .unwrap_or_else(|| stem.to_owned());
            let command = format!("/{stem}");
            if !found.iter().any(|c: &(String, String, String)| c.0 == command) {
                found.push((command, description, body.trim().to_owned()));
            }
        }
    }
    found
}
pub(crate) struct Conversation {
    pub(crate) plugin_count:usize,
    pub args: Args,
    pub config: Config,
    pub queue: Option<crate::daemon::WebQueue>,
    pub controller: Option<Process>,
    pub worker_config: Option<PathBuf>,
    pub broker_model: String,
    pub allowed_models: Vec<String>,
    pub connection_models: BTreeMap<String, String>,
    pub model_explicit: bool,
    command_catalogue: CommandCatalogue,
    pub pending_submission: Option<String>,
    pub approval_session: Option<crate::approvals::interactive::Session>,
}

pub(crate) enum Effect {
    Notice(String),
    View(View),
    SessionChanged(String),
    TurnStarted { prompt: String, resume: bool },
    Compact,
    RefreshMcp,
    SkillApproval(Question),
    PreparedPrompt(DeferredTurn),
    Stopping,
    Deferred,
    /// A note for the running worker; the count of notes now waiting.
    Noted(usize),
    Shell(String),
    Queued(String),
}

pub(crate) enum View {
    Help,
    Sessions,
    Models(Value),
    Efforts(Value),
    Status(Value),
    Plan(Vec<Value>),
    Diff(Value),
    Tools(Vec<Value>),
    Report(String),
    Export(Value),
    Jobs(Value),
    Job(Value),
    Connections(Value),
    Login(Option<String>),
    Leave,
    Memory(views::MemoryPage),
    Mcp(Value),
    Approvals(Value),
    Skills(Value),
    PipelineReport(Value),
}

impl Conversation {
    pub fn open(mut args: Args, mut config: Config) -> Result<Self> {
        let model_explicit = args.model.is_some();
        let (broker_model, allowed_models, connection_models) = resolve(&mut args, &mut config)?;
        Ok(Self {
            plugin_count:crate::forms::bundle_store::interactive_plan(&args,&config)?.plugins.len(),
            worker_config: args.config.clone(),
            args,
            config,
            queue: None,
            controller: None,
            broker_model,
            allowed_models,
            connection_models,
            model_explicit,
            command_catalogue: CommandCatalogue::default(),
            pending_submission: None, approval_session: None,
        })
    }

    #[cfg(test)]
    pub(crate) fn for_test(args: Args) -> Self {
        Self {
            plugin_count:0,args, config: Config::default(), queue: None, controller: None, worker_config: None,
            broker_model: String::new(), model_explicit: false, allowed_models: Vec::new(),
            connection_models: BTreeMap::new(), command_catalogue: CommandCatalogue::default(), pending_submission: None, approval_session: None,
        }
    }

    #[cfg(test)]
    pub(crate) fn add_test_skills(&mut self, skills: &[(&str, bool)]) {
        for &(name, manual) in skills {
            let dir = self.args.root.join(".agents/skills").join(name);
            std::fs::create_dir_all(&dir).unwrap();
            std::fs::write(dir.join("SKILL.md"), format!(
                "---\nname: {name}\ndescription: Fixture skill\ndisable-model-invocation: {manual}\n---\nBody\n",
            )).unwrap();
        }
        let mut roots = Roots::for_args(&self.args).unwrap();
        roots.home = None;
        self.command_catalogue.base_command_count.get_or_insert(0);
        self.command_catalogue.set_skills(Some(crate::skills::discover(&roots, &crate::CANCELLED)));
    }

    pub fn adopt_catalogue(&mut self, mut catalogue: CommandCatalogue) {
        if self.command_catalogue.skills.is_some() {
            catalogue.set_skills(self.command_catalogue.skills.take());
        }
        self.command_catalogue = catalogue;
    }

    pub fn lua_commands(&self) -> &[(String, String, String)] {
        &self.command_catalogue.commands
    }

    pub fn skills(&self) -> &[Skill] {
        self.command_catalogue.skills.as_ref().map_or(&[], |discovery| discovery.skills.as_slice())
    }

    pub fn skill_shorthand(&self, name: &str) -> bool {
        if let Some(name) = name.strip_prefix('/') && self.mcp_skill_name(name) {
            return true;
        }
        self.command_catalogue.base_command_count.is_some_and(|count| {
            self.lua_commands()[count..].iter().any(|item| item.0 == name)
        })
    }

    fn mcp_skill_name(&self, name: &str) -> bool {
        views::mcp_enabled(&self.args) && self.command_catalogue.skills.is_some()
            && name.split_once(':').is_some_and(|(server, selector)| {
                crate::mcp_client::valid_name(server) && !selector.is_empty() && selector.len() <= 512
            })
    }

    fn refresh_skills(&mut self) -> Result<()> {
        let discovery = discover_skills(&self.args, &self.config)?;
        self.command_catalogue.set_skills(discovery);
        Ok(())
    }

    pub(crate) fn refresh_skills_on_session_change(&mut self) {
        if let Err(error) = self.refresh_skills() {
            self.command_catalogue.set_skills(None);
            eprintln!("スキルを検索できませんでした: {error}");
        }
    }

    fn skills_view(&mut self, page: usize) -> Result<View> {
        self.refresh_skills()?;
        Ok(View::Skills(views::skills(
            self.command_catalogue.skills.as_ref(), &self.args, page,
        )?))
    }

    fn manage_skills(&mut self, words: &[&str]) -> Result<Effect> {
        use crate::mcp_security::dispatcher::{Caller, Scope};
        if self.command_catalogue.skills.is_none() {
            self.refresh_skills()?;
        }
        if !views::mcp_enabled(&self.args) || self.command_catalogue.skills.is_none() {
            bail!("Skills over MCP はこのセッションで無効です");
        }
        self.ensure_approval_session()?;
        let mut view = json!({"enabled":true,"session":self.args.session,"page":1,"pages":1,
            "roots":[],"skills":[],"diagnostics":[]});
        match words {
            [action @ ("inspect" | "approve"), handle] => {
                let (server, lookup) = handle.split_once(':').context("SERVER:NAME または SERVER:URI を指定してください")?;
                let pending = crate::approvals::interactive::Pending::for_skill(
                    &self.args.root, self.args.approval_context(), server, lookup,
                )?;
                if *action == "approve" {
                    static NEXT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(1 << 32);
                    let number = NEXT.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                    return Ok(Effect::SkillApproval(Question {
                        number, text: pending.text(), hash: pending.digest().to_owned(),
                        allow_session: true, approval: Some(pending),
                    }));
                }
                view["inspection"] = pending.display();
            }
            ["browse", server] | ["browse", server, _] => {
                let uri = words.get(2).copied().unwrap_or("skill://");
                let scope = Scope::session(&self.args, Caller::Catalogue)?;
                let manager = crate::mcp_client::McpConnectionManager::default();
                let entries = manager.resource(&scope, server, |connection| connection.skill_directory(&scope, uri))?;
                view["directory"] = json!({"server":server,"uri":uri,"entries":entries});
            }
            ["revoke", id] => {
                crate::approvals::interactive::revoke(&self.args, &self.args.session, id)?;
                return self.skills_view(1).map(Effect::View);
            }
            _ => bail!("使用法 /skills [inspect SERVER:NAME | approve SERVER:NAME | browse SERVER [URI] | revoke RECORD_ID]"),
        }
        Ok(Effect::View(View::Skills(view)))
    }

    /// `shorthand` keeps the typed `/NAME request` as the prompt so the journal shows what the user typed;
    /// `lua/skills.lua` accepts that form only in UI workers.
    fn skill_turn(&mut self, argument: &str, shorthand: bool) -> Result<Effect> {
        if self.command_catalogue.skills.is_none() {
            self.refresh_skills()?;
        }
        let Some(discovery) = &self.command_catalogue.skills else {
            return Ok(Effect::Notice(views::SKILLS_DISABLED.into()));
        };
        let (name, request) = argument.split_once(char::is_whitespace).unwrap_or((argument, ""));
        if self.mcp_skill_name(name) {
            let command = if shorthand { format!("/{name}") } else { format!("/skill {name}") };
            let prompt = format!("{command} {}", request.trim()).trim_end().to_owned();
            return Ok(Effect::TurnStarted { prompt, resume: false });
        }
        let Some(skill) = discovery.get(name) else {
            let name = crate::terminal_frame::clip(&crate::terminal_frame::safe(name), 128);
            return Ok(Effect::Notice(format!("スキル「{name}」が見つかりません。/skills で一覧を確認できます。")));
        };
        if let Some(state) = views::skill_snapshot(&self.args)?
            && !["catalog", "manual"].iter().any(|key| {
                state["skills"][key].as_array().is_some_and(|names| names.iter().any(|value| value == name))
            })
        {
            return Ok(Effect::Notice(format!("スキル「{name}」はこのセッションで利用できません。/new で新しいセッションを始めてください。")));
        }
        let mut prompt = if shorthand { format!("/{}", skill.name) } else { format!("/skill {}", skill.name) };
        if !request.trim().is_empty() {
            prompt.push(' ');
            prompt.push_str(request.trim());
        }
        Ok(Effect::TurnStarted { prompt, resume: false })
    }

    pub fn connection(&self) -> &str {
        terminal::route_provider(&self.args, &self.config)
    }

    pub fn select_session(&mut self, name: &str) {
        if self.args.session != name {
            self.invalidate_approval_session();
            self.reset_broker();
            self.args.session = name.into();
            self.refresh_skills_on_session_change();
        }
    }

    pub(crate) fn invalidate_approval_session(&mut self) {
        self.args.tui_approval_session = None;
        self.approval_session = None;
    }

    fn ensure_approval_session(&mut self) -> Result<()> {
        if self.args.approval_context().is_some_and(|key| !key.live(&self.args.root).unwrap_or(false)) {
            self.invalidate_approval_session();
        }
        if views::mcp_enabled(&self.args) && self.approval_session.is_none()
            && (crate::mcp_client::has_workspace_servers(&self.args.root).unwrap_or(false)
                || self.args.skills_ui_wanted()
                    && crate::mcp_client::enabled_server_names(&self.args.root).is_ok_and(|servers| !servers.is_empty()))
        {
            let session = crate::approvals::interactive::Session::start(&self.args.root, &self.args.session)?;
            self.args.tui_approval_session = session.nonce(&self.args.session).map(str::to_owned);
            self.approval_session = Some(session);
        }
        Ok(())
    }

    pub(crate) fn start_mcp_refresh(&mut self) -> Result<(Process, std::sync::mpsc::Receiver<crate::terminal::WorkerMessage>)> {
        self.ensure_approval_session()?;
        terminal::start_mcp_refresh(&self.args,&self.config)
    }

    pub fn reset_broker(&mut self) {
        drop(self.controller.take());
        self.worker_config = self.args.config.clone();
    }

    pub fn start(
        &mut self,
        prompt: &str,
        resume: bool,
        delivery: Option<&[String]>,
    ) -> Result<WorkerStart> {
        self.start_worker(prompt, if resume { TurnMode::Resume } else { TurnMode::Prompt }, delivery, None, #[cfg(target_os="macos")] None)
    }

    pub(crate) fn start_compaction(&mut self) -> Result<WorkerStart> {
        self.start_worker("", TurnMode::Compact, None, None, #[cfg(target_os="macos")] None)
    }

    pub(crate) fn start_deferred(&mut self, turn: crate::mcp_security::turn_handoff::DeferredTurn) -> Result<WorkerStart> {
        self.start_worker("", TurnMode::Prompt, None, Some(turn), #[cfg(target_os="macos")] None)
    }

    pub(crate) fn start_worker(&mut self, prompt: &str, mode: TurnMode, delivery: Option<&[String]>,
        deferred: Option<crate::mcp_security::turn_handoff::DeferredTurn>,
        #[cfg(target_os="macos")] desktop: Option<crate::desktop::WebGrant>) -> Result<WorkerStart>
    {
        self.ensure_approval_session()?;
        terminal::start_tui_worker(
            &mut self.args,
            &self.config,
            &self.broker_model,
            &mut self.controller,
            &mut self.worker_config,
            (prompt, mode, delivery, deferred),
            #[cfg(target_os="macos")] desktop,
        )
    }

    pub fn catalogue(&self, running: bool) -> Value {
        let builtins = IDLE_COMMANDS
            .iter()
            .copied()
            .chain(["/continue", "/diff"])
            .map(|name| {
                let description = match name {
                    "/help" => "コマンド一覧",
                    "/new" | "/clear" => "新しいセッション",
                    "/session" => "名前でセッションを開く",
                    "/sessions" | "/resume" => "セッションを選ぶ",
                    "/continue" => "保存した仕事を続ける",
                    "/compact" => "セッションを圧縮",
                    "/undo" => "直近の実行のファイル変更を1回分戻す（/undo list で一覧）",
                    "/rewind" => "最後の依頼とその後をセッションから取り除く（ファイルは /undo）",
                    "/mcp" => "MCP サーバーとセッションの開示状況",
                    "/approvals" => "このワークスペースの承認を確認・取り消し",
                    "/doctor" => "この作業場所の設定を確かめる",
                    "/approve" => "承認コードを送る",
                    "/deny" => "拒否コードを送る",
                    "/status" => "実行状況",
                    "/diff" => "変更",
                    "/plan" => "保存した計画",
                    "/model" => "モデル選択",
                    "/effort" => "推論の強さ",
                    "/tools" => "操作履歴",
                    "/jobs" => "ジョブ一覧",
                    "/job" => "ジョブの詳細",
                    "/queue-note" => "ジョブに追記",
                    "/queue" => "ジョブを投入",
                    "/pipeline" => "パイプライン",
                    "/harness" => "エージェントの生成",
                    "/accounts" => "接続先を切り替え",
                    "/login" => "ChatGPT・端末での認証",
                    "/logout" => "ログアウト",
                    "/quit" | "/exit" => "ブラウザのタブを閉じる",
                    "/exec" => "コマンド実行の設定",
                    "/memory" => "記憶の地図",
                    "/skills" => "スキル一覧",
                    "/skill" => "スキルを有効にして依頼を送る",
                    "/copy" => "最後の応答をコピー",
                    "/export" => "セッションを保存・ダウンロード",
                    "/usage" | "/cost" => "使用量",
                    _ => "",
                };
                let reason = (running && !RUNNING_COMMANDS.contains(&name)
                    && !matches!(name, "/compact" | "/usage" | "/cost" | "/diff"))
                    .then_some("実行中は使用できません");
                let hint = match name {
                    "/session" => "名前", "/approve" | "/deny" => "コード", "/job" => "ID",
                    "/queue-note" => "JOB 追加情報", "/queue" => "[--in 10m] 依頼",
                    "/pipeline" => "[--id NAME] PATH | --repair ID | --resume PATH | --report PATH",
                    "/harness" => "[--id NAME] PATH", "/model" => "[N | NAME[:effort]]",
                    "/effort" => "[VALUE]", "/exec" => "on | off", "/memory" => "[NODE_ID|-] [OFFSET] [GENERATION]",
                    "/skill" => "名前 [依頼]", "/skills" => "[ページ]",
                    "/approvals" => "[revoke RECORD_ID]",
                    "/mcp" => "[status | tools [SERVER] | refresh | mode [adaptive|eager|deferred]]",
                    "/export" => "[パス]", "/accounts" => "[ID]", _ => "",
                };
                json!({"name":name,"description":description,"hint":hint,"takes_argument":!hint.is_empty(),
                    "available":reason.is_none(),"reason":reason})
            });
        let lua = self.lua_commands()
            .iter()
            .filter(|(name, _, _)| !IDLE_COMMANDS.contains(&name.as_str()))
            .map(|(name, description, _)| {
                json!({"name":name,"description":description,
                "takes_argument":!matches!(name.as_str(), "/init" | "/review"),"available":!running,
                "reason":running.then_some("実行中は使用できません")})
            });
        let skills = self.skills().iter().map(|skill| {
            json!({"name":format!("/skill {}", skill.name),"description":skill.description,
                "skill_argument":true,"takes_argument":true,"available":!running,
                "reason":running.then_some("実行中は使用できません")})
        });
        Value::Array(builtins.chain(lua).chain(skills).collect())
    }

    pub(crate) fn mcp_command(&mut self, argument: &str, running: bool) -> Result<Vec<Effect>> {
        let mut effects = Vec::new();
        let mut refreshed = None;
        let mut focus = None;
        match argument.split_whitespace().collect::<Vec<_>>().as_slice() {
            [] | ["status"] | ["mode"] => {}
            ["tools"] => focus = Some(None),
            ["tools", server] if crate::mcp_client::valid_name(server) => focus = Some(Some(*server)),
            ["refresh" | "mode", ..] if running => {
                bail!("実行中は MCP を再取得したりモードを変更したりできません");
            }
            ["refresh"] if views::mcp_enabled(&self.args)
                && crate::mcp_client::has_workspace_servers(&self.args.root)? =>
            {
                return Ok(vec![Effect::RefreshMcp]);
            }
            ["refresh"] if views::mcp_enabled(&self.args) => {
                refreshed = Some(crate::mcp_client::McpConnectionManager::default()
                    .refresh_catalogue(&self.args.root).map_err(|_| err!("MCP カタログを再取得できませんでした"))?);
            }
            ["mode", mode @ ("adaptive" | "eager" | "deferred")] if views::mcp_enabled(&self.args) => {
                let previous = self.args.mcp_disclosure.as_deref().or(self.config.mcp_disclosure.as_deref())
                    .unwrap_or("adaptive");
                let state = views::mcp_session(&self.args)?.unwrap_or_default();
                let disclosure = &state["mcp_disclosure"];
                let active = state["messages"].as_array().is_some_and(|messages| !messages.is_empty());
                let frozen_differs = disclosure["policy"].as_str().map_or_else(
                    || matches!(*mode, "eager" | "deferred")
                        && disclosure["mode"].as_str().is_some_and(|actual| actual != *mode),
                    |policy| policy != *mode,
                );
                if *mode != previous || frozen_differs {
                    if active {
                        let name = terminal::fresh_session_name()?;
                        self.select_session(&name);
                        effects.push(Effect::SessionChanged(name));
                        effects.push(Effect::Notice("MCP のモードを変更し、新しいセッションを始めました。".into()));
                    }
                    self.args.mcp_disclosure = Some((*mode).into());
                }
            }
            ["refresh" | "mode", ..] if !views::mcp_enabled(&self.args) => {
                bail!("MCP の操作には --access full と --extensions +mcp_servers が必要です");
            }
            _ => bail!("使用法 /mcp [status | tools [SERVER] | refresh | mode [adaptive|eager|deferred]]"),
        }
        effects.push(Effect::View(View::Mcp(views::mcp(&self.args, &self.config, running, focus, refreshed)?)));
        Ok(effects)
    }

    pub(crate) fn set_exec(&mut self, enabled: bool) -> Result<Vec<Effect>> {
        let mut effects = Vec::new();
        if enabled && !self.args.allow_exec {
            let name = terminal::fresh_session_name()?;
            drop(self.controller.take());
            self.worker_config = None;
            self.invalidate_approval_session();
            self.args.session = name.clone();
            self.refresh_skills_on_session_change();
            effects.push(Effect::SessionChanged(name));
            effects.push(Effect::Notice("◆ hrns  実行権限を広げるため新しいセッションを始めました。前のセッションは /resume で開けます。".into()));
        }
        if !enabled && self.args.allow_exec {
            self.args.core_preserve_exec_schema = true;
        }
        if enabled {
            self.args.core_preserve_exec_schema = false;
        }
        self.args.allow_exec = enabled;
        self.plugin_count=crate::forms::bundle_store::interactive_plan(&self.args,&self.config)?.plugins.len();
        effects.push(Effect::Notice(
            if enabled {
                if self.args.access == crate::config::Access::Full {
                    "full 権限でローカルコマンド実行を許可しました。"
                } else {
                    "hermetic 権限でローカルコマンド実行を許可しました。"
                }
            } else {
                "コマンド実行を無効にしました。"
            }
            .into(),
        ));
        Ok(effects)
    }

    pub fn shell_effect(&self, command: &str) -> Effect {
        if self.args.read_only
            || !self.args.allow_exec
            || self.args.access != crate::config::Access::Full
        {
            Effect::Notice("シェル実行には --access full とコマンド実行の許可が必要です。".into())
        } else if command.trim().is_empty() || command.len() > 16384 || command.contains('\0') {
            Effect::Notice("無効なシェルコマンド".into())
        } else {
            Effect::Shell(command.to_owned())
        }
    }

    /// Text sent while a turn runs joins the work at its next model request without stopping it.
    /// If the note cannot be queued, the old behaviour stays: stop and send it as the next request.
    pub fn steer(&mut self, text: &str) -> Effect {
        if let Err(reason) = crate::steer::check(&self.args.root, &self.args.session, text) {
            return Effect::Notice(reason);
        }
        match crate::steer::append(&self.args.root, &self.args.session, text) {
            Ok(waiting) => Effect::Noted(waiting),
            Err(_) => {
                self.pending_submission = Some(text.to_owned());
                Effect::Stopping
            }
        }
    }

    /// Notes the worker never took: they become the next request in the same session.
    pub fn take_leftover_notes(&self) -> Option<String> {
        crate::steer::take(&self.args.root, &self.args.session).ok()
            .and_then(|notes| crate::steer::as_request(&notes))
    }

    fn submit_pipeline(&self, name: &str, argument: &str) -> Result<Vec<Effect>> {
        if name == "/pipeline"
            && let Some(report) = argument.strip_prefix("--report ")
        {
            return Ok(vec![Effect::View(View::PipelineReport(
                queue::pipeline_report_view(&self.args.root, report.trim())?,
            ))]);
        }
        let queue = self
            .queue
            .as_ref()
            .context("ジョブキューは未接続です。--queue DIR で起動してください。")?;
        let resume = name == "/pipeline" && argument.starts_with("--resume ");
        let kind = if name == "/harness" {
            "build"
        } else if resume {
            "resume"
        } else {
            "pipe"
        };
        let (id, path) = queue::job_path(argument, kind)?;
        if id.is_empty() || path.is_empty() {
            bail!(
                "{}",
                if name == "/harness" {
                    "使用法: /harness [--id NAME] PATH"
                } else {
                    "使用法: /pipeline [--id NAME] PATH、/pipeline --repair JOB_ID、/pipeline --report REPORT_PATH、/pipeline --resume REPORT_PATH"
                }
            );
        }
        let (code, result, label) = if name == "/harness" {
            (
                200,
                queue::enqueue_harness(&self.args, &self.config, queue, &id, path)?,
                "ハーネス生成",
            )
        } else if resume {
            let report = path.strip_prefix("--resume ").unwrap_or_default().trim();
            if report.split_whitespace().count() != 1 {
                bail!("使用法: /pipeline --resume REPORT_PATH");
            }
            let (code, result) =
                queue::resume_pipeline(&self.args, &self.config, queue, report, &id, None)?;
            (code, result, "保存済みパイプラインの読み戻しと後続")
        } else {
            let (code, result) =
                queue::enqueue_pipeline(&self.args, &self.config, queue, &id, path)?;
            (code, result, "パイプライン")
        };
        if code != 200 {
            bail!(
                "{label}を投入できませんでした: {}",
                result["error"].as_str().unwrap_or("競合")
            );
        }
        let snapshot = result["snapshot"]
            .as_str()
            .map_or(String::new(), |path| format!("固定仕様: {path}。"));
        Ok(vec![
            Effect::Notice(format!(
                "{label} {id} を投入しました。{snapshot}/jobs で状態を確認できます。"
            )),
            Effect::Queued(id),
        ])
    }

    pub(crate) fn deferred_mcp_prompt(&self, text: &str) -> Result<Option<crate::mcp_security::turn_handoff::DeferredTurn>> {
        use crate::mcp_security::turn_handoff::{DeferredInput, DeferredTurn};
        let command = text.trim();
        let (name, argument) = command.split_once(char::is_whitespace).unwrap_or((command, ""));
        let workspace = if views::mcp_enabled(&self.args) {
            crate::mcp_client::PromptRequest::from_workspace(&self.args.root, name, argument.trim_start())?
        } else {
            None
        };
        let request = workspace.or_else(|| self.lua_commands().iter().find_map(|(catalogue_name, _, marker)| {
            let request = crate::mcp_client::PromptRequest::from_marker(marker, argument.trim_start())?;
            (name == catalogue_name || request.is_alias(name)).then_some(request)
        }));
        Ok(request.map(|request| DeferredTurn {
            original: Some(text.to_owned()), input: DeferredInput::Prompt(request),
        }))
    }

    pub fn submit(&mut self, text: &str, running: bool) -> Result<Vec<Effect>> {
        let command = text.trim();
        if command.is_empty() {
            return Ok(Vec::new());
        }
        let (name, argument) = command.split_once(char::is_whitespace).unwrap_or((command, ""));
        let argument = argument.trim();
        let effect = match name {
            "/help" => Effect::View(View::Help),
            "/mcp" => return self.mcp_command(argument, running),
            "/approvals" if !running => {
                match argument.split_whitespace().collect::<Vec<_>>().as_slice() {
                    [] => {}
                    ["revoke", id] => crate::approvals::interactive::revoke(&self.args, &self.args.session, id)?,
                    _ => bail!("使用法 /approvals [revoke RECORD_ID]"),
                }
                Effect::View(View::Approvals(crate::approvals::interactive::list(
                    &self.args, &self.args.session)?))
            }
            "/approvals" => Effect::Notice("実行中は使用できません".into()),
            "/skill" if running => Effect::Notice("実行中はスキルを有効にできません。".into()),
            "/skills" if matches!(argument.split_whitespace().next(), Some("inspect" | "approve" | "browse" | "revoke")) => {
                if running {
                    Effect::Notice("実行中はスキルの承認や探索を操作できません。".into())
                } else {
                    self.manage_skills(&argument.split_whitespace().collect::<Vec<_>>())
                        .unwrap_or_else(|error| Effect::Notice(format!("MCP スキルを確認できませんでした: {error}")))
                }
            }
            "/skills" | "/skill" if name == "/skills" || argument.is_empty() => {
                let page = if argument.is_empty() { Ok(1) } else { argument.parse::<usize>() };
                match page {
                    Ok(page) if page > 0 => match self.skills_view(page) {
                        Ok(view) => Effect::View(view),
                        Err(error) => Effect::Notice(format!("スキル一覧を取得できませんでした: {error}")),
                    },
                    _ => Effect::Notice("使用法: /skills [ページ番号]".into()),
                }
            }
            "/skill" => self.skill_turn(argument, false)
                .unwrap_or_else(|error| Effect::Notice(format!("スキルを確認できませんでした: {error}"))),
            "/status" | "/usage" | "/cost" => {
                let events = views::journal_tail(&self.args.root, &self.args.session)?.unwrap_or_default();
                let usage = views::usage(&events).map(|(requests,tokens,estimated)| {
                    json!({"requests":requests,"tokens":tokens,"estimated":estimated})
                });
                Effect::View(View::Status(json!({"bundle":self.args.bundle_name(),"profile":"core","resolved_plugins":crate::forms::bundle_store::interactive_plan(&self.args,&self.config)?.plugins,"connection":self.connection(),"model":self.config.model,
                    "effort":self.current_effort(),"access":self.args.access.as_str(),"policy":self.config.policy,
                    "session":self.args.session,"usage":usage,"running":running,
                    "context_remaining":views::context_remaining(&events),"queue":self.queue.is_some(),
                    "limits":{"requests":self.config.max_requests,"tokens":self.config.max_total_tokens}})))
            }
            "/plan" => Effect::View(View::Plan(views::plan(&self.args.root, &self.args.session)?)),
            "/queue" => {
                match queue::enqueue(command, &self.args, &self.config, self.queue.as_ref()) {
                    Ok((id, message)) => return Ok(vec![Effect::Notice(message), Effect::Queued(id)]),
                    Err(error) => Effect::Notice(error.to_string()),
                }
            }
            "/queue-note" if self.args.read_only || !self.args.allow_exec => {
                Effect::Notice("キューへの追記には書き込みとコマンド実行の許可が必要です。".into())
            }
            "/queue-note" => Effect::Notice(queue::note(command, self.queue.as_ref())
                .unwrap_or_else(|error| format!("追加情報を保存できませんでした: {error}"))),
            "/jobs" | "/job" => match self.queue.as_ref() {
                None => Effect::Notice("ジョブキューは未接続です。--queue DIR で起動してください。".into()),
                Some(queue) if name == "/jobs" => Effect::View(View::Jobs(queue.status()?)),
                Some(_) if argument.is_empty() => Effect::Notice("使用法: /job ID".into()),
                Some(queue) => Effect::View(View::Job(queue.result(argument)?)),
            },
            "/pipeline" | "/harness" if !running => return Ok(self.submit_pipeline(name, argument)
                .unwrap_or_else(|error| vec![Effect::Notice(error.to_string())])),
            "/memory" if !running && !self.config.recoverable_compaction =>
                Effect::Notice("記憶の地図は recoverable_compaction=true で有効になります。".into()),
            "/memory" if !running => match views::memory(&self.args.root, &self.args.session, command) {
                Ok(page) => Effect::View(View::Memory(page)),
                Err(error) => Effect::Notice(format!("記憶を取得できませんでした: {error}")),
            },
            "/tools" => Effect::View(View::Tools(views::tools(&self.args.root, &self.args.session)?)),
            "/copy" if !running => match views::report(&self.args.root, &self.args.session)? {
                Some(text) => Effect::View(View::Report(text)),
                None => Effect::Notice("コピーする応答がありません。".into()),
            },
            "/export" if !running && self.args.read_only => Effect::Notice("読み取り専用で起動しています。".into()),
            "/export" if !running => {
                let body = terminal::saved_transcript_text(&self.args)?;
                let path = views::export(&self.args.root, &self.args.session, argument, &body)?;
                Effect::View(View::Export(json!({"path":path,"text":body})))
            }
            "/exec" if !running && self.args.read_only => Effect::Notice("読み取り専用で起動しています。".into()),
            "/exec" if !running => match argument {
                "on" => return self.set_exec(true),
                "off" => return self.set_exec(false),
                _ => Effect::Notice("使用法: /exec on|off".into()),
            },
            "/diff" => Effect::View(View::Diff(views::diff(&self.args.root)?)),
            "/accounts" | "/login" | "/logout" if !running && self.connection_fixed() => {
                Effect::Notice("この実行の接続は親または設定で固定されています。接続元の認証を変更してください。".into())
            }
            "/accounts" if !running && argument.is_empty() => Effect::View(View::Connections(self.connection_list()?)),
            "/login" if !running => Effect::View(View::Login(None)),
            "/accounts" | "/logout" if !running && self.args.read_only => Effect::Notice("読み取り専用で起動しています。".into()),
            "/accounts" if !running && self.chatgpt_needs_login(argument)? =>
                Effect::View(View::Login(Some(argument.to_owned()))),
            "/accounts" if !running => return Ok(self.use_connection(argument)?.into_iter().map(Effect::Notice).collect()),
            "/logout" if !running => Effect::Notice(self.logout()?),
            "/quit" | "/exit" if !running => Effect::View(View::Leave),
            "/model" if !running && argument.is_empty() => {
                let mut data = self.model_info();
                data["connections"] = json!(self.web_model_routes()?.iter().map(connections::ModelRoute::view).collect::<Vec<_>>());
                Effect::View(View::Models(data))
            }
            "/effort" if !running && argument.is_empty() => {
                let (names, verified) = self.efforts(&self.config.model);
                Effect::View(View::Efforts(json!({"names":names,"verified":verified,"current":self.current_effort()})))
            }
            "/effort" if !running => return Ok(self.set_effort(argument).into_iter().map(Effect::Notice).collect()),
            "/model" if !running => {
                self.model_names(false);
                let selection = self.resolve_model_selection(argument).to_owned();
                return Ok(match self.choose_model(&selection, &mut None) {
                    Ok(notices) => notices.into_iter().map(Effect::Notice).collect(),
                    Err(error) => vec![Effect::Notice(error.to_string())],
                });
            }
            _ if !name.starts_with('/') && !name.starts_with('!') && running => {
                self.steer(text)
            }
            "/compact" if running && self.pending_submission.is_none() => {
                self.pending_submission = Some("/compact".into());
                Effect::Deferred
            }
            _ if name.starts_with('!') => self.shell_effect(command.strip_prefix('!').unwrap_or_default()),
            _ if running && (web_builtin(name) || lua_prompt(self.lua_commands(), command).is_some()) =>
                Effect::Notice("この TUI コマンドは実行中に使えません。".into()),
            _ if running => Effect::Notice(unknown(command)),
            "/undo" if argument == "list" => Effect::Notice(match crate::undo::list(&self.args.root) {
                Ok(runs) if runs.is_empty() => "戻せる変更の記録はありません。".into(),
                Ok(runs) => format!("記録された実行（新しい順。/undo で 1 を戻します）:\n  {}", runs.join("\n  ")),
                Err(error) => format!("記録を読めませんでした: {error}"),
            }),
            "/undo" => Effect::Notice(undo_notice(&self.args.root)),
            "/rewind" => match crate::rewind::rewind(&self.args.root, &self.args.session) {
                Ok(prompt) => Effect::Notice(format!("セッションから取り除きました: {}\nファイルの変更も戻すには /undo を使ってください。",
                    prompt.chars().take(80).collect::<String>())),
                Err(error) => Effect::Notice(format!("巻き戻せませんでした: {error}")),
            },
            "/doctor" => Effect::Notice(crate::doctor::report(&self.args.root).join("\n")),
            "/new" | "/clear" => Effect::SessionChanged(terminal::fresh_session_name()?),
            "/session" if valid_session(argument) => Effect::SessionChanged(argument.to_owned()),
            "/session" => Effect::Notice("無効なセッション名".into()),
            "/init" | "/review" if !self.args.selected_extensions().contains(&"project")
                && !self.lua_commands().iter().any(|(name, _, _)| name == command) =>
                Effect::Notice("/init と /review は --extensions +project を指定して新しいセッションを始めると使えます。".into()),
            "/sessions" | "/resume" => Effect::View(View::Sessions),
            "/continue" => Effect::TurnStarted { prompt: String::new(), resume: true },
            "/compact" => Effect::Compact,
            "/approve" | "/deny" if argument.is_empty() => Effect::Notice(format!("{name} コード")),
            "/approve" | "/deny" => Effect::PreparedPrompt(DeferredTurn::external(
                Some(text.to_owned()), approval_prompt(command).unwrap_or_default())),

            _ => {
                if let Some(turn) = self.deferred_mcp_prompt(text)? {
                    if running { Effect::Notice("実行中は MCP プロンプトを取得できません。".into()) }
                    else { Effect::PreparedPrompt(turn) }
                } else if !running && self.skill_shorthand(name) {
                    let argument = format!("{} {argument}", &name[1..]);
                    self.skill_turn(argument.trim_end(), true)
                        .unwrap_or_else(|error| Effect::Notice(format!("スキルを確認できませんでした: {error}")))
                } else {
                    match lua_prompt(self.lua_commands(), command) {
                        Some(prompt) => Effect::PreparedPrompt(DeferredTurn::external(Some(text.to_owned()), prompt)),
                        None if name.starts_with('/') => Effect::Notice(unknown(command)),
                        None => Effect::TurnStarted { prompt: text.to_owned(), resume: false },
                    }
                }
            }
        };
        Ok(vec![effect])
    }
}

/// One line when the workspace has instructions this conversation does not read. The core reads a
/// root AGENTS.md always; a CLAUDE.md alone (Claude Code's file) is read only with the project extension.
pub(crate) fn unread_instructions_note(args: &crate::config::Args) -> Option<String> {
    if args.selected_extensions().contains(&"project") || args.root.join("AGENTS.md").is_file() { return None; }
    args.root.join("CLAUDE.md").is_file().then(||
        "CLAUDE.md があります。このセッションでは読みません（読ませるには --extensions +project か HRNS_EXTENSIONS=+project）。".to_owned())
}

#[cfg(test)]
#[test]
fn claude_code_markdown_commands_load_with_description_and_arguments() {
    let dir = std::env::temp_dir().join(format!("hrns-md-commands-{}", std::process::id()));
    std::fs::create_dir_all(dir.join(".claude/commands")).unwrap();
    std::fs::write(dir.join(".claude/commands/review-pr.md"), "---\ndescription: Review a pull request\n---\nReview PR $ARGUMENTS carefully.\n").unwrap();
    std::fs::write(dir.join(".claude/commands/plain.md"), "# Say hello\nSay hello.\n").unwrap();
    std::fs::write(dir.join(".claude/commands/bad name.md"), "x").unwrap();
    let commands = markdown_commands(&dir);
    let names: Vec<&str> = commands.iter().map(|c| c.0.as_str()).collect();
    assert!(names.contains(&"/review-pr") && names.contains(&"/plain") && !names.iter().any(|n| n.contains(' ')));
    let review = commands.iter().find(|c| c.0 == "/review-pr").unwrap();
    assert_eq!(review.1, "Review a pull request");
    assert_eq!(lua_prompt(&commands, "/review-pr 42").unwrap(), "Review PR 42 carefully.");
    assert_eq!(commands.iter().find(|c| c.0 == "/plain").unwrap().1, "Say hello");
    let words = vec![("/pair".to_owned(), String::new(), "Compare $1 with $2 ($ARGUMENTS).".to_owned())];
    assert_eq!(lua_prompt(&words, "/pair a.rs b.rs").unwrap(), "Compare a.rs with b.rs (a.rs b.rs).");
    assert_eq!(lua_prompt(&words, "/pair $2 x").unwrap(), "Compare $2 with x ($2 x).", "arguments are not substituted again");
    std::fs::remove_dir_all(&dir).unwrap();
}

#[cfg(test)]
#[test]
fn unread_agents_md_is_noted_only_when_the_project_extension_is_off() {
    let dir = std::env::temp_dir().join(format!("hrns-agents-note-{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let args = |extra: &[&str]| crate::config::Args::parse_from(
        ["--root", dir.to_str().unwrap()].iter().chain(extra).map(|s| s.to_string())).unwrap().unwrap();
    assert!(unread_instructions_note(&args(&[])).is_none(), "nothing to read, no note");
    std::fs::write(dir.join("CLAUDE.md"), "rules").unwrap();
    assert!(unread_instructions_note(&args(&[])).unwrap().contains("CLAUDE.md"), "CLAUDE.md alone is read only with project");
    assert!(unread_instructions_note(&args(&["--extensions", "+project"])).is_none());
    std::fs::write(dir.join("AGENTS.md"), "rules").unwrap();
    assert!(unread_instructions_note(&args(&[])).is_none(), "the core reads a root AGENTS.md always");
    std::fs::remove_dir_all(&dir).unwrap();
}

/// `/undo`: put back what the last run changed through write/edit, as one notice.
fn undo_notice(root: &std::path::Path) -> String {
    match crate::undo::restore(root) {
        Ok(lines) if lines.is_empty() => "戻す変更はありません（記録された write・edit の変更がありません）。".into(),
        Ok(lines) => {
            let mut text = String::from("直近の実行1回分のファイル変更を戻しました（もう一度 /undo でさらに前の実行）。");
            for line in lines {
                let line = line.replacen("restored: ", "元に戻した: ", 1).replacen("removed: ", "削除した（実行が作ったファイル）: ", 1)
                    .replacen("not restored: ", "戻さなかった: ", 1).replace("(changed after the run)", "（実行のあとに変更されています）")
                    .replace("(too large to keep)", "（大きすぎて保存していません）").replace("(not readable as text)", "（文字として読めません）").replace("(changed by a command)", "（コマンドが変更したため戻せません）").replace("(a command's later change is undone too)", "（あとからコマンドが加えた変更も消えます）").replace("(earlier text missing)", "（元の中身の記録が見つかりません）").replace("(deleted by a command)", "（コマンドが消したファイル）");
                text.push_str("\n  ");
                text.push_str(&line);
            }
            text.push_str("\nコマンドによる変更は作業場所が小さい時だけ戻します。セッションは巻き戻していません。");
            text
        }
        Err(error) => format!("戻せませんでした: {error}"),
    }
}

fn web_builtin(name: &str) -> bool {
    IDLE_COMMANDS.contains(&name) || matches!(name, "/continue" | "/diff")
}

pub(crate) use crate::storage::valid_session;

pub(crate) fn unknown(command: &str) -> String {
    use crate::terminal_frame::{clip, safe};
    format!(
        "{} というコマンドはありません。/help で一覧を確認できます。",
        clip(&safe(command), 40)
    )
}

pub(crate) fn lua_prompt(commands: &[(String, String, String)], command: &str) -> Option<String> {
    let (name, rest) = command.split_once(' ').unwrap_or((command, ""));
    let (_, _, prompt) = commands.iter().find(|item| item.0 == name)?;
    let rest = rest.trim();
    let positional = (1..=9).any(|n| prompt.contains(&format!("${n}")));
    if prompt.contains("$ARGUMENTS") || positional {
        // One pass over the body, so a `$1` inside the user's own arguments is not substituted again.
        let words: Vec<&str> = rest.split_whitespace().collect();
        let mut text = String::new();
        let mut body = prompt.as_str();
        while let Some(at) = body.find('$') {
            text.push_str(&body[..at]);
            let after = &body[at + 1..];
            if let Some(tail) = after.strip_prefix("ARGUMENTS") { text.push_str(rest); body = tail; }
            else if let Some(digit) = after.chars().next().and_then(|c| c.to_digit(10)).filter(|d| (1..=9).contains(d)) {
                text.push_str(words.get(digit as usize - 1).copied().unwrap_or("")); body = &after[1..];
            } else { text.push('$'); body = after; }
        }
        text.push_str(body);
        return Some(text);
    }
    Some(if rest.is_empty() {
        prompt.clone()
    } else {
        format!("{prompt}\n\nArguments: {rest}")
    })
}

pub(crate) fn approval_prompt(command: &str) -> Option<String> {
    command
        .strip_prefix("/approve ")
        .map(|code| format!("APPROVE {code} — continue the task."))
        .or_else(|| {
            command
                .strip_prefix("/deny ")
                .map(|code| format!("DENY {code} — continue the task."))
        })
}

pub(crate) const ASK_COMMAND_BYTES: usize = 8192;

pub(crate) struct Question {
    pub number: u64,
    pub text: String,
    pub hash: String,
    pub allow_session: bool,
    pub approval: Option<crate::approvals::interactive::Pending>,
}

impl Question {
    pub fn parse(root: &Path, value: &Value, context: Option<crate::approvals::interactive::ContextKey>) -> Result<Self> {
        let number = value["number"]
            .as_u64()
            .filter(|n| *n > 0)
            .context("invalid ask number")?;
        if value["kind"] == "approval" {
            let approval = crate::approvals::interactive::Pending::verify(root, value, context)?;
            return Ok(Self { number, text: approval.text(), hash: approval.digest().to_owned(),
                allow_session: true, approval: Some(approval) });
        }
        let command = value["command"]
            .as_str()
            .filter(|s| !s.is_empty() && s.len() <= ASK_COMMAND_BYTES)
            .context("invalid ask command")?;
        let reason = value["reason"]
            .as_str()
            .filter(|s| s.len() <= 4096)
            .context("invalid ask reason")?;
        let mcp = value["kind"] == "mcp";
        let visible = |text: &str| {
            text.chars()
                .map(|c| {
                    // A command shows every control character; an MCP server's message keeps its line breaks.
                    if c.is_control() && !(mcp && c == '\n') {
                        format!("{c:?}")
                    } else {
                        c.to_string()
                    }
                })
                .collect::<String>()
        };
        let text = if mcp {
            format!("MCP サーバーの依頼:\n{}\n説明:\n{}", visible(command), visible(reason))
        } else {
            format!("実行コマンド:\n{}\nモデルの説明:\n{}", visible(command), visible(reason))
        };
        let hash = format!("{:x}", Sha256::digest(text.as_bytes()));
        Ok(Self {
            number,
            text,
            hash,
            allow_session: value["allow_session"] == true,
            approval: None,
        })
    }
}

pub(crate) fn approval_question_allowed(question: &Question, session: Option<&crate::approvals::interactive::Session>) -> bool {
    question.approval.as_ref().is_none_or(|approval| session.is_some_and(|session| session.can_prompt(approval.digest())))
}

pub(crate) fn answer_ask(
    args: &Args,
    process: Option<&mut Process>,
    number: u64,
    hash: &str,
    choice: &str,
    approval: Option<(&crate::approvals::interactive::Pending, Option<&crate::approvals::interactive::Session>, &str)>,
) -> Result<Option<Box<dyn std::error::Error + Send + Sync>>> {
    let event = json!({"type":"tui_ask_answer","number":number,
        "display_sha256":hash,"choice":choice,"session":args.session});
    let recorded = (|| -> Result<()> {
        let state = crate::confined::Confined::private_state(&args.root)?;
        let mut file = state.private_file(
            "witness.jsonl",
            libc::O_WRONLY | libc::O_CREAT | libc::O_APPEND,
        )?;
        let mut encoded = serde_json::to_vec(&event)?;
        encoded.push(b'\n');
        file.write_all(&encoded)?;
        file.sync_all()?;
        if let Some((pending, session, caller)) = approval {
            pending.decide(&args.root, &args.session, session.context("approval session ended")?, choice, caller)?;
        }
        Ok(())
    })();
    let reply = if recorded.is_ok() { choice } else { "deny" };
    let mut message = json!({"number":number,"choice":reply});
    if let Some((pending, _, _)) = approval { message["binding_sha256"] = json!(pending.digest()); }
    send_ask_reply(process.and_then(|process| process.ask_input.as_ref()), &message)?;
    Ok(recorded.err())
}

pub(crate) fn deny_worker_approval(process: &Process, request: &Value) -> Result<()> {
    send_ask_reply(process.ask_input.as_ref(), &json!({"number":request["number"],
        "choice":"deny", "binding_sha256":request["expected_sha256"]}))
}

fn send_ask_reply(input: Option<&std::sync::Arc<std::sync::Mutex<std::process::ChildStdin>>>, message: &Value) -> Result<()> {
    if let Some(input) = input {
        let mut input = input
            .lock()
            .map_err(|_| crate::err!("TUI worker input poisoned"))?;
        serde_json::to_writer(&mut *input, message)?;
        input.write_all(b"\n")?;
        input.flush()?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn turn_provenance_only_the_direct_compact_command_selects_compaction() {
        let root = crate::supervisor::scoped::Directory::new().unwrap();
        let args = Args::parse_from(["--preset", "full", "--root", root.0.to_str().unwrap()]
            .map(str::to_owned).into_iter()).unwrap().unwrap();
        let mut conversation = Conversation::for_test(args);
        conversation.command_catalogue.commands.push(("/example".into(), String::new(), "/compact".into()));
        assert!(matches!(conversation.submit("/example", false).unwrap().as_slice(),
            [Effect::PreparedPrompt(turn)] if turn.original.as_deref() == Some("/example")
                && matches!(&turn.input, crate::mcp_security::turn_handoff::DeferredInput::Text
                    { user, attachments } if user.is_empty() && attachments == &["/compact"])));
        assert!(matches!(conversation.submit("/compact", false).unwrap().as_slice(), [Effect::Compact]));
    }

    /// Text sent while a turn runs is a note: the work is not stopped, nothing waits as a
    /// replacement request, and what the worker never took comes back as one next request.
    #[test]
    fn text_sent_while_running_is_a_note_not_a_stop() {
        let root = crate::supervisor::scoped::Directory::new().unwrap();
        let args = Args::parse_from(["--preset", "full", "--root", &root.0.to_string_lossy(), "--read-only",
            "--session", "s"].map(str::to_owned).into_iter()).unwrap().unwrap();
        let mut conversation = Conversation::for_test(args);
        assert!(matches!(conversation.submit("use tabs", true).unwrap()[..], [Effect::Noted(1)]));
        assert!(matches!(conversation.submit("and keep tests", true).unwrap()[..], [Effect::Noted(2)]));
        assert!(conversation.pending_submission.is_none());
        assert!(matches!(&conversation.submit(&"x".repeat(crate::steer::NOTE_BYTES + 1), true).unwrap()[..],
            [Effect::Notice(_)]));
        assert_eq!(conversation.take_leftover_notes().as_deref(), Some("use tabs\n\nand keep tests"));
        assert_eq!(conversation.take_leftover_notes(), None);
    }

    #[test]
    fn every_terminal_command_has_a_web_disposition() {
        let root = crate::supervisor::scoped::Directory::new().unwrap();
        let args = Args::parse_from(
            [
                "--preset".to_owned(),
                "full".to_owned(),
                "--root".to_owned(),
                root.0.to_string_lossy().into_owned(),
                "--read-only".to_owned(),
                "--fixture".to_owned(),
                "offline.json".to_owned(),
            ]
            .into_iter(),
        )
        .unwrap()
        .unwrap();
        let mut conversation = Conversation::for_test(args);
        for (running, names) in [(false, IDLE_COMMANDS), (true, RUNNING_COMMANDS)] {
            let catalogue = conversation.catalogue(running);
            for &name in names {
                let entry = catalogue
                    .as_array()
                    .unwrap()
                    .iter()
                    .find(|entry| entry["name"] == name)
                    .unwrap();
                let effects = conversation.submit(name, running).unwrap();
                assert_eq!(effects.len(), 1, "{name}");
                assert_ne!(entry["reason"], "Web では未対応", "{name}");
                assert!(
                    !matches!(&effects[0], Effect::Notice(text) if text.contains("コマンドはありません")),
                    "{name}"
                );
            }
        }
    }

    #[test]
    fn skill_shorthand_respects_collisions_and_validates_the_frozen_session() {
        let root = crate::supervisor::scoped::Directory::new().unwrap();
        let args = Args::parse_from([
            "--root", &root.0.to_string_lossy(), "--session", "skills-test",
        ].map(str::to_owned).into_iter()).unwrap().unwrap();
        let mut conversation = Conversation::for_test(args);
        let commands_dir = root.0.join(".claude/commands");
        std::fs::create_dir_all(&commands_dir).unwrap();
        std::fs::write(commands_dir.join("overlap-t4.md"), "Markdown command $ARGUMENTS").unwrap();
        let commands = markdown_commands(&root.0);
        conversation.command_catalogue = CommandCatalogue {
            base_command_count: Some(commands.len()), commands, skills: None,
        };
        conversation.add_test_skills(&[
            ("help", false), ("memory", false), ("continue", false), ("diff", false),
            ("overlap-t4", false), ("skill-t4", true),
        ]);

        for reserved in ["/help", "/memory", "/continue", "/diff", "/overlap-t4"] {
            assert!(!conversation.skill_shorthand(reserved), "{reserved}");
        }
        assert!(conversation.skill_shorthand("/skill-t4"));
        assert!(matches!(&conversation.submit("/overlap-t4 input", false).unwrap()[..],
            [Effect::PreparedPrompt(turn)] if turn.original.as_deref() == Some("/overlap-t4 input")
                && matches!(&turn.input, crate::mcp_security::turn_handoff::DeferredInput::Text
                    { user, attachments } if user.is_empty() && attachments == &["Markdown command input"])));
        let catalogue = conversation.catalogue(false);
        assert!(catalogue.as_array().unwrap().iter().any(|row| {
            row["name"] == "/skill overlap-t4" && row["skill_argument"] == true
                && row["takes_argument"] == true
        }));
        assert!(matches!(&conversation.submit("/skill-t4 input", false).unwrap()[..],
            [Effect::TurnStarted { prompt, resume: false }] if prompt == "/skill-t4 input"));

        let storage = crate::storage::Storage::open(&root.0).unwrap();
        storage.save("skills-test", &json!({"skills":{"manual":["skill-t4"]}})).unwrap();
        assert!(matches!(&conversation.submit("/skill overlap-t4", false).unwrap()[..],
            [Effect::Notice(text)] if text.contains("/new")));
        assert!(matches!(&conversation.submit("/skill skill-t4", false).unwrap()[..],
            [Effect::TurnStarted { prompt, .. }] if prompt == "/skill skill-t4"));
        for command in ["/skill", "/skill skill-t4", "/skill-t4 input"] {
            assert!(matches!(&conversation.submit(command, true).unwrap()[..],
                [Effect::Notice(text)] if text.contains("実行中")));
        }
        assert!(matches!(&conversation.submit("/skills", true).unwrap()[..], [Effect::View(View::Skills(_))]));
    }

    #[test]
    fn skills_view_pages_forty_rows_and_marks_pinned_and_new_skills() {
        let root = crate::supervisor::scoped::Directory::new().unwrap();
        let args = Args::parse_from([
            "--root", &root.0.to_string_lossy(), "--session", "skills-page",
        ].map(str::to_owned).into_iter()).unwrap().unwrap();
        let mut conversation = Conversation::for_test(args);
        let names: Vec<_> = (0..43).map(|n| format!("skill-{n:02}")).collect();
        let skills: Vec<_> = names.iter().map(|name| (name.as_str(), false)).collect();
        conversation.add_test_skills(&skills);
        let storage = crate::storage::Storage::open(&root.0).unwrap();
        storage.save("skills-page", &json!({
            "skills":{"catalog":["skill-00"],"pins":[{"name":"skill-00"}]}
        })).unwrap();
        let discovery = conversation.command_catalogue.skills.as_ref();
        let first = views::skills(discovery, &conversation.args, 1).unwrap();
        assert_eq!(first["session"], "skills-page");
        assert_eq!(first["pages"], 2);
        let rows = first["skills"].as_array().unwrap();
        assert_eq!(rows.len(), 40);
        let last = views::skills(discovery, &conversation.args, usize::MAX).unwrap();
        assert_eq!(last["page"], 2);
        let last_rows = last["skills"].as_array().unwrap();
        assert_eq!(last_rows.len(), 3);
        assert!(last_rows.iter().all(|row| !rows.contains(row)));
        let pinned = rows.iter().chain(last_rows).find(|row| row["name"] == "skill-00").unwrap();
        assert_eq!(pinned["active"], true);
        assert_eq!(pinned["in_session"], true);
        assert!(rows.iter().any(|row| row["in_session"] == false && row["active"] == false));
    }

}

#[cfg(test)]
#[test]
fn mcp_view_is_zero_spawn_secret_free_and_mode_change_starts_fresh_session_when_active() {
    let root = std::env::temp_dir().join(crate::execution_journal::owner().unwrap());
    std::fs::create_dir(&root).unwrap();
    let mut args = Args::parse_from(["--root", root.to_str().unwrap(), "--access", "full",
        "--extensions", "+mcp_servers", "--session", "main"].into_iter().map(str::to_owned))
        .unwrap().unwrap();
    args.session = "main".into();
    std::fs::write(root.join(".mcp.json"), json!({"mcpServers":{
        "probe":{"type":"http","url":"https://example.test/SECRET?token=SECRET"},
        "cold":{"command":"/bin/sh","args":["-c", "touch must-not-start"]}
    }}).to_string()).unwrap();
    let mut conversation = Conversation::for_test(args);
    let effects = conversation.submit("/mcp", true).unwrap();
    let [Effect::View(View::Mcp(view))] = effects.as_slice() else { panic!("missing MCP view") };
    assert!(!view.to_string().contains("SECRET"));
    assert!(!root.join("must-not-start").exists());
    assert!(view["servers"].as_array().unwrap().iter().any(|row|
        row["name"] == "cold" && row["state"] == "undiscovered" && row["model_tools"].is_null()));
    let state = crate::confined::Confined::private_state(&root).unwrap();
    state.write_private("main.json", br#"{"messages":[{"role":"user","content":"example"}]}"#).unwrap();
    let effects = conversation.submit("/mcp mode deferred", false).unwrap();
    assert!(matches!(effects.first(), Some(Effect::SessionChanged(name)) if name != "main"));
    assert_eq!(conversation.args.mcp_disclosure.as_deref(), Some("deferred"));
    std::fs::remove_dir_all(root).unwrap();
}

#[test]
fn explicit_bundle_overrides_saved_ui_extensions() {
    if std::env::var_os("HRNS_TEST_UI_BUNDLE").is_some() {
        let mut args = Args::parse_from(["--bundle", "minimum"].map(String::from).into_iter())
            .unwrap()
            .unwrap();
        let mut config = Config::load(&args).unwrap();
        resolve(&mut args, &mut config).unwrap();
        assert!(!args.selected_extensions().contains(&"decide"));
        return;
    }
    let home = std::env::temp_dir().join(format!("hrns-ui-bundle-{}", std::process::id()));
    std::fs::create_dir(&home).unwrap();
    std::fs::create_dir_all(home.join(".config/hrns")).unwrap();
    std::fs::write(
        home.join(".config/hrns/config.json"),
        r#"{"extensions":["decide"]}"#,
    )
    .unwrap();
    let status = std::process::Command::new(std::env::current_exe().unwrap())
        .args([
            "--exact",
            "interactive::explicit_bundle_overrides_saved_ui_extensions",
        ])
        .env("HOME", &home)
        .env("HRNS_TEST_UI_BUNDLE", "1")
        .status()
        .unwrap();
    std::fs::remove_dir_all(home).unwrap();
    assert!(status.success());
}
