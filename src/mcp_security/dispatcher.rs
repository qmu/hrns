//! Authorization and durable audit at the MCP client wire boundary.
use crate::confined::Confined;
use crate::error::{Context, Result};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet};
use std::fs::File;
use std::io::{ErrorKind, Read, Seek, SeekFrom, Write};
use std::path::{Path, PathBuf};
use std::sync::atomic::Ordering;
use std::time::Instant;

const AUDIT_LIMIT: u64 = 4 * 1024 * 1024;
const STATE_LIMIT: u64 = 512 * 1024;

#[derive(Clone, Debug, Deserialize, Eq, Ord, PartialEq, PartialOrd, Serialize)]
pub(crate) struct Origin {
    pub(crate) server_id: String,
    pub(crate) connection_digest: String,
}

impl Origin {
    pub(crate) fn bind(server_id: &str, binding: &Value) -> Result<Self> {
        Ok(Self {
            server_id: server_id.to_owned(),
            connection_digest: digest(&serde_json::to_vec(binding)?),
        })
    }

    fn valid(&self) -> bool {
        !self.server_id.is_empty()
            && self.server_id.len() <= 32
            && crate::storage::valid_name(&self.server_id)
            && valid_digest(&self.connection_digest)
    }
}

#[derive(Clone, Debug)]
pub(crate) struct Mention {
    pub(crate) origin: Origin,
    pub(crate) uri: String,
}

#[derive(Clone, Copy)]
pub(crate) enum Caller {
    Catalogue,
    Model,
    Mention,
    Prompt,
    App,
    AppView,
}

impl Caller {
    fn name(self) -> &'static str {
        match self {
            Self::Catalogue => "catalogue",
            Self::Model => "model",
            Self::Mention => "user_mention",
            Self::Prompt => "user_prompt",
            Self::App | Self::AppView => "app",
        }
    }
}

#[derive(Clone)]
pub(crate) struct Scope {
    pub(crate) root: PathBuf,
    pub(crate) session: Option<String>,
    pub(crate) caller: Caller,
    pub(crate) mentions: Vec<Mention>,
    pub(crate) ask: Option<Vec<String>>,
    pub(crate) approval: Option<crate::approvals::interactive::ContextKey>,
    pub(crate) approval_prompt: bool,
}

impl Scope {
    pub(crate) fn catalogue(root: &Path) -> Result<Self> {
        Ok(Self {
            root: root.canonicalize()?,
            session: None,
            caller: Caller::Catalogue,
            mentions: Vec::new(),
            ask: None,
            approval: None,
            approval_prompt: false,
        })
    }

    pub(crate) fn session(args: &crate::config::Args, caller: Caller) -> Result<Self> {
        if args.access != crate::config::Access::Full
            || !args.selected_extensions().contains(&"mcp_servers")
            || matches!(caller, Caller::App) && args.read_only
        {
            bail!("MCP operation is unavailable for this invocation");
        }
        if !crate::storage::valid_session(&args.session) {
            bail!("invalid MCP session");
        }
        let ask = (args.tui_ask_worker
            && matches!(caller, Caller::Model | Caller::Prompt | Caller::Mention))
        .then(|| {
            let mut flags = Vec::new();
            for (flag, value) in [
                ("--model", args.model.clone()),
                ("--base-url", args.base_url.clone()),
                (
                    "--config",
                    args.config.as_ref().map(|p| p.display().to_string()),
                ),
                (
                    "--fixture",
                    args.fixture.as_ref().map(|p| p.display().to_string()),
                ),
            ] {
                if let Some(value) = value {
                    flags.push(flag.into());
                    flags.push(value);
                }
            }
            flags
        });
        Ok(Self {
            root: args.root.canonicalize()?,
            session: Some(args.session.clone()),
            caller,
            mentions: args.mcp_mentions.clone(),
            ask,
            approval: args.approval_context(),
            approval_prompt: args.tui_ask_worker && matches!(caller, Caller::Model | Caller::Prompt | Caller::Mention | Caller::Catalogue),
        })
    }

    pub(crate) fn history(args: &crate::config::Args) -> Result<Self> {
        if !crate::storage::valid_session(&args.session) {
            bail!("invalid MCP session");
        }
        let mut scope = Self::catalogue(&args.root)?;
        scope.session = Some(args.session.clone());
        scope.approval = args.approval_context();
        Ok(scope)
    }

    pub(crate) fn existing_directory(&self) -> Result<Confined> {
        Ok(Confined::private_state_existing(&self.root)?
            .open_private_subdirectory("mcp-sessions")?
            .open_private_subdirectory(self.session.as_deref().unwrap_or("@catalogue"))?)
    }

    pub(crate) fn directory(&self) -> Result<Confined> {
        let state = Confined::private_state(&self.root)
            .context("cannot open MCP workspace state")?
            .private_subdirectory("mcp-sessions", false)
            .context("cannot open MCP session root")?;
        state
            .private_subdirectory(self.session.as_deref().unwrap_or("@catalogue"), false)
            .context("cannot open MCP session directory")
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub(crate) enum Operation {
    Connect,
    Initialize,
    Initialized,
    Disconnect,
    Cancel,
    ToolsList,
    ToolCall,
    ResourcesList,
    SkillsList,
    SkillGet,
    ResourcesDirectoryRead,
    SkillResourceRead,
    ResourceRead,
    MentionRead,
    PromptsList,
    PromptGet,
    AppViewFetch,
    AppToolCall,
    AppResourceRead,
    AppMetadata,
    AppHtml,
    AppContext,
    Roots,
    Sampling,
    Elicitation,
    Ping,
    Progress,
    ToolsChanged,
    UnknownCallback,
    ModelExposure,
    ConnectionError,
}

impl Operation {
    pub(crate) fn request_method(self) -> Option<&'static str> {
        Some(match self {
            Self::Initialize => "initialize",
            Self::ToolsList => "tools/list",
            Self::ToolCall | Self::AppToolCall => "tools/call",
            Self::ResourcesList => "resources/list",
            Self::SkillsList => "skills/list",
            Self::SkillGet => "skills/get",
            Self::ResourcesDirectoryRead => "resources/directory/read",
            Self::ResourceRead | Self::MentionRead | Self::AppViewFetch | Self::AppResourceRead | Self::SkillResourceRead => {
                "resources/read"
            }
            Self::PromptsList => "prompts/list",
            Self::PromptGet => "prompts/get",
            _ => return None,
        })
    }

    fn name(self) -> &'static str {
        match self {
            Self::Connect => "connect",
            Self::Initialize => "initialize",
            Self::Initialized => "initialized",
            Self::Disconnect => "disconnect",
            Self::Cancel => "cancel",
            Self::ToolsList => "tools_list",
            Self::ToolCall => "tool_call",
            Self::ResourcesList => "resources_list",
            Self::SkillsList => "skills_list",
            Self::SkillGet => "skill_get",
            Self::ResourcesDirectoryRead => "resources_directory_read",
            Self::SkillResourceRead => "skill_resource_read",
            Self::ResourceRead => "resource_read",
            Self::MentionRead => "mention_read",
            Self::PromptsList => "prompts_list",
            Self::PromptGet => "prompt_get",
            Self::AppViewFetch => "app_view_fetch",
            Self::AppToolCall => "app_tool_call",
            Self::AppResourceRead => "app_resource_read",
            Self::AppMetadata => "app_metadata",
            Self::AppHtml => "app_html",
            Self::AppContext => "app_context",
            Self::Roots => "roots_list",
            Self::Sampling => "sampling",
            Self::Elicitation => "elicitation",
            Self::Ping => "ping",
            Self::Progress => "progress",
            Self::ToolsChanged => "tools_changed",
            Self::UnknownCallback => "unknown_callback",
            Self::ModelExposure => "model_exposure",
            Self::ConnectionError => "connection_error",
        }
    }

    fn restricted(self) -> bool {
        matches!(
            self,
            Self::ResourcesList
                | Self::ResourceRead
                | Self::MentionRead
                | Self::PromptGet
                | Self::AppViewFetch
                | Self::AppResourceRead
                | Self::ResourcesDirectoryRead
                | Self::SkillResourceRead
        )
    }

    fn exposes(self) -> bool {
        self.restricted()
            || matches!(
                self,
                Self::ToolCall | Self::AppContext | Self::ConnectionError
            )
    }
}

#[derive(Clone, Copy)]
pub(crate) struct Exchange<'a> {
    pub(crate) scope: &'a Scope,
    pub(crate) origin: &'a Origin,
    pub(crate) operation: Operation,
    pub(crate) target: Option<&'a str>,
    pub(crate) deadline: Instant,
}

impl Exchange<'_> {
    pub(crate) fn check_time(&self) -> Result<()> {
        if !matches!(self.operation, Operation::Cancel | Operation::Disconnect)
            && crate::CANCELLED.load(Ordering::Relaxed)
        {
            bail!("MCP operation cancelled");
        }
        if self.operation != Operation::Cancel && Instant::now() >= self.deadline {
            bail!("MCP operation timed out");
        }
        Ok(())
    }
}

fn is_explicit_input(exchange: &Exchange<'_>) -> bool {
    matches!(
        (exchange.scope.caller, exchange.operation),
        (Caller::Mention, Operation::MentionRead)
            | (Caller::Prompt, Operation::PromptGet)
    ) || exchange.scope.ask.is_some() && matches!(
        (exchange.scope.caller, exchange.operation),
        (Caller::Model, Operation::SkillGet | Operation::SkillResourceRead)
    )
}

fn approval_target(exchange: &Exchange<'_>) -> Option<String> {
    let name = &exchange.origin.server_id;
    let target = exchange.target.unwrap_or_default();
    // Reversible ASCII escaping makes Unicode format characters and whitespace
    // visible in both the terminal and the Web dialog.
    let displayed = format!("{name} · {} · \"{}\"", exchange.operation.name(),
        target.escape_default());
    (displayed.len() <= crate::interactive::ASK_COMMAND_BYTES).then_some(displayed)
}

pub(crate) fn approve_input(
    exchange: &Exchange<'_>,
    verify_binding: impl Fn() -> Result<()>,
) -> Result<Option<BTreeSet<Origin>>> {
    if !is_explicit_input(exchange) {
        return Ok(None);
    }
    let dir = exchange.scope.directory()?;
    let guard = lock(&dir)?;
    exchange.check_time()?;
    verify_binding()?;
    let seen = session_state(&dir)?.origins;
    if seen.iter().any(|origin| origin != exchange.origin) {
        if exchange.scope.ask.is_none() {
            audit(&dir, exchange, "refused")?;
            bail!("MCP cross-origin request requires interactive approval");
        }
        let Some(displayed) = approval_target(exchange) else {
            audit(&dir, exchange, "refused")?;
            bail!("MCP approval target cannot be displayed in full");
        };
        drop(guard);
        if !crate::runtime::ask_person(
            &displayed,
            "Allow this cross-origin MCP request for the current turn?",
        )
        .is_ok_and(|choice| choice == "once")
        {
            let _lock = lock(&dir)?;
            audit(&dir, exchange, "refused")?;
            bail!("MCP cross-origin request was declined");
        }
    }
    Ok(Some(seen))
}

pub(crate) fn dispatch<T>(
    exchange: &Exchange<'_>,
    verify_binding: impl Fn() -> Result<()>,
    send: impl FnOnce(File) -> Result<T>,
    outcome: impl FnOnce(&T) -> &'static str,
) -> Result<T> {
    dispatch_with_input(exchange, None, verify_binding, send, outcome)
}

pub(crate) fn dispatch_with_input<T>(
    exchange: &Exchange<'_>,
    approved_origins: Option<&BTreeSet<Origin>>,
    verify_binding: impl Fn() -> Result<()>,
    send: impl FnOnce(File) -> Result<T>,
    outcome: impl FnOnce(&T) -> &'static str,
) -> Result<T> {
    if exchange.operation == Operation::SkillResourceRead {
        return refuse(exchange.scope, exchange.origin, exchange.operation, exchange.target.unwrap_or_default(),
            err!("MCP skill resource read requires a content-bound approval"));
    }
    dispatch_checked(exchange, approved_origins, verify_binding, send, outcome)
}

pub(crate) fn dispatch_skill_read<T>(
    exchange: &Exchange<'_>,
    approved_origins: Option<&BTreeSet<Origin>>,
    approval: &crate::approvals::skill_ref::ApprovedMcpSkill,
    verify_binding: impl Fn() -> Result<()>,
    send: impl FnOnce(File) -> Result<T>,
    outcome: impl FnOnce(&T) -> &'static str,
) -> Result<T> {
    let manifest = approval.manifest();
    let verify = || {
        if exchange.operation != Operation::SkillResourceRead
            || manifest.server_id() != exchange.origin.server_id
            || manifest.connection_digest() != exchange.origin.connection_digest
            || !manifest.files().iter().any(|file| Some(file.uri()) == exchange.target)
        {
            bail!("MCP skill resource is outside the approved manifest");
        }
        verify_binding()?;
        approval.revalidate(&exchange.scope.root, crate::mcp_client::skills::approval_context(exchange.scope), false)
    };
    dispatch_checked(exchange, approved_origins, verify, send, outcome)
}

fn dispatch_checked<T>(
    exchange: &Exchange<'_>,
    approved_origins: Option<&BTreeSet<Origin>>,
    verify_binding: impl Fn() -> Result<()>,
    send: impl FnOnce(File) -> Result<T>,
    outcome: impl FnOnce(&T) -> &'static str,
) -> Result<T> {
    let dir = exchange.scope.directory()?;
    let guard = lock(&dir)?;
    let authorize = || -> Result<_> {
        exchange.check_time()?;
        if !exchange.origin.valid() {
            bail!("invalid MCP origin");
        }
        verify_binding()?;
        if exchange.scope.session.is_none() {
            if exchange.operation.exposes() {
                bail!("MCP data operation requires a session");
            }
            return Ok(None);
        }
        let mut state = session_state(&dir)?;
        if approved_origins.is_some_and(|seen| seen != &state.origins) {
            bail!("MCP session origins changed while awaiting approval");
        }
        let explicit = is_explicit_input(exchange) && approved_origins.is_some()
            || exchange.scope.mentions.iter().any(|mention| {
                mention.origin == *exchange.origin
                    && exchange.target.is_some_and(|target| target == mention.uri)
            });
        if (exchange.operation.restricted()
            || exchange.operation == Operation::SkillGet && matches!(exchange.scope.caller, Caller::Model))
            && !explicit
            && state.origins.iter().any(|origin| origin != exchange.origin)
        {
            bail!("MCP cross-origin access requires an explicit user mention in this turn");
        }
        if exchange.operation.exposes() && state.origins.insert(exchange.origin.clone()) {
            return Ok(Some(state));
        }
        Ok(None)
    };
    let update = match authorize() {
        Ok(update) => update,
        Err(error) => {
            audit(&dir, exchange, "refused")?;
            return Err(error);
        }
    };
    audit(&dir, exchange, "sending")?;
    if let Some(state) = update {
        save_state(&dir, &state)?;
    }
    if let Err(error) = exchange.check_time().and_then(|()| verify_binding()) {
        audit(&dir, exchange, "refused")?;
        return Err(error);
    }
    // The transport owns the lock until it writes the authorized request.
    // Waiting for its result or asking a person must release it first.
    let result = send(guard);
    let _lock = lock(&dir)?;
    audit(&dir, exchange, result.as_ref().map_or_else(|error| {
        if exchange.operation == Operation::SkillResourceRead
            && crate::mcp_client::skill_verification_failed(error.as_ref()) { "verify_failed" } else { "error" }
    }, outcome))?;
    result
}

pub(crate) fn refuse<T>(
    scope: &Scope,
    origin: &Origin,
    operation: Operation,
    target: &str,
    error: Box<dyn std::error::Error + Send + Sync>,
) -> Result<T> {
    let dir = scope.directory()?;
    let _lock = lock(&dir)?;
    audit(
        &dir,
        &Exchange {
            scope,
            origin,
            operation,
            target: Some(target),
            deadline: Instant::now(),
        },
        "refused",
    )?;
    Err(error)
}

pub(crate) fn view_bindings(scope: &Scope) -> Result<(BTreeSet<Origin>, BTreeMap<String, String>)> {
    let dir = match scope.existing_directory() {
        Ok(dir) => dir,
        Err(error) if error.downcast_ref::<std::io::Error>()
            .is_some_and(|io| io.kind() == std::io::ErrorKind::NotFound) => return Ok(Default::default()),
        Err(error) => return Err(error),
    };
    let state = session_state(&dir)?;
    Ok((state.origins, state.tools))
}

pub(crate) fn session_origins(scope: &Scope) -> Result<BTreeSet<Origin>> {
    let dir = scope.directory()?;
    let _lock = lock(&dir)?;
    Ok(session_state(&dir)?.origins)
}

pub(crate) fn tool_bindings(scope: &Scope) -> Result<BTreeMap<String, String>> {
    let dir = scope.directory()?;
    let _lock = lock(&dir)?;
    Ok(session_state(&dir)?.tools)
}

pub(crate) fn note_exposure(scope: &Scope, entries: &[(&Origin, &str, Option<String>)]) -> Result<()> {
    if entries.is_empty() {
        return Ok(());
    }
    if crate::CANCELLED.load(Ordering::Relaxed) {
        bail!("MCP model exposure cancelled");
    }
    let dir = scope.directory()?;
    let _lock = lock(&dir)?;
    let mut state = session_state(&dir)?;
    let mut changed = false;
    for &(origin, name, ref entry_digest) in entries {
        if !origin.valid() {
            bail!("invalid MCP origin");
        }
        let exchange = Exchange {
            scope,
            origin,
            operation: Operation::ModelExposure,
            target: Some(name),
            deadline: Instant::now(),
        };
        let previous = state.tools.get(name);
        if state.origins.contains(origin) && (entry_digest.is_none() || previous == entry_digest.as_ref()) {
            continue;
        }
        let conflict = entry_digest.as_ref().is_some_and(|digest| previous.is_some_and(|old| old != digest));
        audit(&dir, &exchange, if conflict { "refused" } else { "recorded" })?;
        changed |= state.origins.insert(origin.clone());
        if previous.is_none() && let Some(digest) = entry_digest {
            state.tools.insert(name.to_owned(), digest.clone());
            changed = true;
        }
    }
    if changed {
        save_state(&dir, &state)?;
    }
    Ok(())
}

pub(crate) fn lock(dir: &Confined) -> Result<File> {
    let lock = open_lock(dir, "lock").context("cannot open MCP session lock")?;
    lock.lock().context("cannot lock MCP session")?;
    Ok(lock)
}

pub(crate) fn open_lock(dir: &Confined, name: &str) -> std::io::Result<File> {
    let flags = libc::O_RDWR | libc::O_NONBLOCK;
    let open = || dir.private_file(name, flags);
    match open() {
        Ok(file) => Ok(file),
        Err(error) if error.kind() == ErrorKind::NotFound => {
            match dir.private_file(name, flags | libc::O_CREAT | libc::O_EXCL) {
                Err(error)
                    if matches!(error.kind(), ErrorKind::AlreadyExists | ErrorKind::NotFound) =>
                {
                    open()
                }
                created => created,
            }
        }
        Err(error) => Err(error),
    }
}

pub(crate) fn prepare_scope(scope: &Scope) -> Result<()> {
    let dir = scope.directory()?;
    // Publish the permanent lock before parallel server starts.
    drop(lock(&dir)?);
    Ok(())
}

#[derive(Default, Deserialize, Serialize)]
struct SessionState {
    origins: BTreeSet<Origin>,
    tools: BTreeMap<String, String>,
}

#[derive(Deserialize)]
#[serde(untagged)]
enum StoredState {
    Current(SessionState),
    OriginsOnly(BTreeSet<Origin>),
}

fn session_state(dir: &Confined) -> Result<SessionState> {
    let file = match dir.private_file("origins.json", libc::O_RDONLY | libc::O_NONBLOCK) {
        Ok(file) => file,
        Err(error) if error.kind() == ErrorKind::NotFound => return Ok(SessionState::default()),
        Err(error) => return Err(error.into()),
    };
    let mut bytes = Vec::new();
    file.take(STATE_LIMIT + 1).read_to_end(&mut bytes)?;
    if bytes.len() as u64 > STATE_LIMIT {
        bail!("MCP session origin state exceeds its limit");
    }
    let state = match serde_json::from_slice(&bytes).context("invalid MCP origin state")? {
        StoredState::Current(state) => state,
        StoredState::OriginsOnly(origins) => SessionState {
            origins,
            ..SessionState::default()
        },
    };
    if state.origins.iter().any(|origin| !origin.valid())
        || state.tools.values().any(|value| !valid_digest(value))
    {
        bail!("invalid MCP origin state");
    }
    Ok(state)
}

fn save_state(dir: &Confined, state: &SessionState) -> Result<()> {
    let bytes = serde_json::to_vec(state)?;
    if bytes.len() as u64 > STATE_LIMIT {
        bail!("MCP session origin state exceeds its limit");
    }
    dir.write_private("origins.json", &bytes)
}

fn valid_digest(value: &str) -> bool {
    value.len() == 64
        && value
            .bytes()
            .all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f'))
}

pub(crate) fn digest(bytes: &[u8]) -> String {
    format!("{:x}", Sha256::digest(bytes))
}

fn audit(dir: &Confined, exchange: &Exchange<'_>, outcome: &'static str) -> Result<()> {
    let ts = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)?
        .as_millis();
    let mut record = serde_json::to_vec(&json!({
        "v": 1,
        "ts_ms": ts,
        "session": exchange.scope.session,
        "caller": exchange.scope.caller.name(),
        "op": exchange.operation.name(),
        "server_id": exchange.origin.server_id,
        "connection_digest": exchange.origin.connection_digest.get(..16),
        "target_sha256": exchange.target.map(|target| digest(target.as_bytes())),
        "outcome": outcome,
    }))?;
    record.push(b'\n');
    if record.len() > 2048 {
        bail!("MCP audit record exceeds its limit");
    }
    let mut file = dir
        .private_file(
            "audit.jsonl",
            libc::O_CREAT | libc::O_APPEND | libc::O_RDWR | libc::O_NONBLOCK,
        )
        .context("cannot open MCP audit")?;
    let len = file.metadata()?.len();
    if len > 0 {
        file.seek(SeekFrom::End(-1))?;
        let mut last = [0];
        file.read_exact(&mut last)?;
        if last != [b'\n'] {
            bail!("MCP audit has an incomplete record");
        }
    }
    if len.saturating_add(record.len() as u64) > AUDIT_LIMIT {
        // Keep the newest complete records under the same permanent lock.
        file.seek(SeekFrom::Start(len.saturating_sub(AUDIT_LIMIT / 2)))?;
        let mut tail = Vec::new();
        file.take(AUDIT_LIMIT / 2).read_to_end(&mut tail)?;
        let start = tail
            .iter()
            .position(|byte| *byte == b'\n')
            .map_or(tail.len(), |i| i + 1);
        tail.drain(..start);
        tail.extend_from_slice(&record);
        dir.write_private("audit.jsonl", &tail)
            .context("cannot rotate MCP audit")?;
    } else {
        file.write_all(&record).context("cannot append MCP audit")?;
        file.sync_data().context("cannot sync MCP audit")?;
        dir.sync_directory()
            .context("cannot sync MCP audit directory")?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn turn_provenance_approval_targets_are_complete_distinct_and_bounded() {
        let scope = Scope {
            approval: None, approval_prompt: false,
            root: PathBuf::new(), session: Some("main".into()), caller: Caller::Mention,
            mentions: Vec::new(), ask: None,
        };
        let origin = Origin::bind("alpha", &Value::Null).unwrap();
        let display = |target: &str| approval_target(&Exchange {
            scope: &scope, origin: &origin, operation: Operation::MentionRead,
            target: Some(target), deadline: Instant::now(),
        });
        let prefix = format!("note://{}", "x".repeat(240));
        for suffix in ["left", "right"] {
            let target = format!("{prefix}{suffix}");
            let command = display(&target).unwrap();
            let question = crate::interactive::Question::parse(&scope.root, &json!({
                "number":1,"kind":"mcp","command":command,"reason":"fixture"
            }), None).unwrap();
            assert!(question.text.contains(&target));
        }
        assert!(display("note://a\u{202e}b").unwrap().contains(r"\u{202e}"));
        assert!(display(&format!("note://{}", "x".repeat(crate::interactive::ASK_COMMAND_BYTES))).is_none());
    }

    #[test]
    fn mcp_security_audit_rotation_preserves_recent_complete_records() {
        struct Scratch(PathBuf);
        impl Drop for Scratch {
            fn drop(&mut self) {
                let _ = std::fs::remove_dir_all(&self.0);
            }
        }
        let scratch =
            Scratch(std::env::temp_dir().join(crate::execution_journal::owner().unwrap()));
        std::fs::create_dir(&scratch.0).unwrap();
        let scope = Scope::catalogue(&scratch.0).unwrap();
        let dir = scope.directory().unwrap();
        let old = b"{\"marker\":\"old\"}\n";
        let recent = b"{\"marker\":\"recent\"}\n";
        let mut log = old.repeat(AUDIT_LIMIT as usize / old.len());
        log.extend_from_slice(recent);
        dir.write_private("audit.jsonl", &log).unwrap();

        let origin = Origin::bind("fixture", &json!(["test"])).unwrap();
        let exchange = Exchange {
            scope: &scope,
            origin: &origin,
            operation: Operation::ToolsList,
            target: Some("private name"),
            deadline: Instant::now(),
        };
        audit(&dir, &exchange, "ok").unwrap();
        let kept =
            std::fs::read_to_string(scratch.0.join(".hrns/mcp-sessions/@catalogue/audit.jsonl"))
                .unwrap();
        assert!(kept.len() < AUDIT_LIMIT as usize);
        let mut rows = kept
            .lines()
            .map(|line| serde_json::from_str::<Value>(line).unwrap());
        assert_eq!(
            rows.next_back().unwrap()["target_sha256"],
            digest(b"private name")
        );
        assert_eq!(rows.next_back().unwrap()["marker"], "recent");
        assert!(rows.all(|row| row["marker"] == "old"));
        assert!(!kept.contains("private name"));
    }
}
