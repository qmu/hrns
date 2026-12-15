use super::{
    Proposal, Scope, now,
    store::{Lease, Store},
    workspace_digest,
};
use crate::error::{Context, Result};
use serde_json::{Value, json};
use std::{
    cell::RefCell, collections::BTreeSet, path::Path,
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};

const MAX_PROMPTED_BINDINGS: usize = 64;
pub(crate) const ASK_LIFETIME: Duration = Duration::from_secs(300);

pub(crate) struct Session {
    root: String,
    name: String,
    lease: Lease,
    declined: RefCell<BTreeSet<String>>,
}

impl Session {
    pub(crate) fn start(root: &Path, name: &str) -> Result<Self> {
        let root = workspace_digest(root)?;
        let store = Store::open(true)?.context("approval store missing")?;
        Self::start_in(&store, root, name)
    }

    pub(super) fn start_in(store: &Store, root: String, name: &str) -> Result<Self> {
        let lease = store.start_session(&root, name)?;
        Ok(Self {
            root,
            name: name.to_owned(),
            lease,
            declined: RefCell::default(),
        })
    }

    pub(crate) fn can_prompt(&self, digest: &str) -> bool {
        let declined = self.declined.borrow();
        declined.len() < MAX_PROMPTED_BINDINGS && !declined.contains(digest)
    }

    pub(crate) fn nonce(&self, name: &str) -> Option<&str> {
        (self.name == name).then(|| self.lease.nonce())
    }
}

#[derive(Clone)]
pub(crate) struct ContextKey {
    pub(crate) session: String,
    pub(crate) nonce: String,
}

impl std::fmt::Debug for ContextKey {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        formatter
            .debug_struct("ContextKey")
            .field("session", &self.session)
            .finish_non_exhaustive()
    }
}

impl ContextKey {
    pub(crate) fn live(&self, root: &Path) -> Result<bool> {
        let Some(store) = Store::open(false)? else {
            return Ok(false);
        };
        store.live_session(&workspace_digest(root)?, &self.session, &self.nonce, now())
    }
}

pub(crate) struct Pending {
    target: String,
    skill_uri: Option<String>,
    context: Option<ContextKey>,
    proposal: Proposal,
    checked_at: Instant,
    skill_deadline: Option<Instant>,
}

impl Pending {
    pub(crate) fn verify(root: &Path, message: &Value, context: Option<ContextKey>) -> Result<Self> {
        let target = message["target_name"]
            .as_str()
            .context("MCP approval target required")?;
        let checked_at = Instant::now();
        let (proposal, skill_uri, skill_deadline) = if message["subject_kind"] == "mcp_skill" {
            let uri = message["skill_uri"].as_str().context("MCP skill entry URI required")?;
            crate::skills::mcp::entry_path(uri)?;
            let expires = Duration::from_millis(message["expires_unix_ms"].as_u64()
                .context("MCP skill approval deadline required")?);
            let remaining = expires.saturating_sub(SystemTime::now().duration_since(UNIX_EPOCH)?);
            if remaining.is_zero() { bail!("MCP skill approval expired"); }
            let deadline = checked_at + remaining.min(ASK_LIFETIME);
            let proposal = super::skill_ref::inspect(root, context.clone(), target, uri)?;
            (proposal, Some(uri.to_owned()), Some(deadline))
        } else {
            (super::cli::workspace_proposal(root, target)?, None, None)
        };
        if message["subject_kind"] != serde_json::to_value(proposal.subject_kind)?
            || message["expected_sha256"] != proposal.binding_sha256
        {
            bail!("workspace MCP configuration changed while approving");
        }
        Ok(Self {
            target: target.into(),
            skill_uri,
            context,
            proposal,
            checked_at,
            skill_deadline,
        })
    }

    pub(crate) fn for_skill(
        root: &Path, context: Option<ContextKey>, target: &str, selector: &str,
    ) -> Result<Self> {
        let proposal = super::skill_ref::inspect(root, context.clone(), target, selector)?;
        let prefix = format!("mcp-skill:{target}:");
        let path = proposal.canonical_id.strip_prefix(&prefix).context("invalid MCP skill identifier")?;
        let skill_uri = Some(format!("skill://{path}/SKILL.md"));
        Ok(Self { target: target.into(), skill_uri, context, proposal,
            checked_at: Instant::now(), skill_deadline: Some(Instant::now() + ASK_LIFETIME) })
    }

    pub(crate) fn display(&self) -> Value {
        let mut value = json!(self.proposal);
        value["kind"] = json!("approval");
        if self.skill_uri.is_some() {
            value["canonical_id"] = json!(self.proposal.canonical_id.escape_default().to_string());
        }

        value
    }

    pub(crate) fn digest(&self) -> &str {
        &self.proposal.binding_sha256
    }

    pub(crate) fn text(&self) -> String {
        let summary = &self.proposal.summary;
        let mut text = format!(
            "{}\n{}\nSHA-256 {}\n",
            summary.title,
            crate::mcp_security::sanitize::plain_line(&self.proposal.canonical_id, 1024),
            self.digest()
        );
        for (label, value) in &summary.fields {
            text.push_str(&format!("{label}  {value}\n"));
        }
        text
    }

    #[cfg(test)]
    pub(crate) fn expire_for_test(&mut self) {
        assert!(self.skill_deadline.is_some());
        self.skill_deadline = Some(Instant::now());
    }

    pub(crate) fn invalidated(&mut self, root: &Path) -> bool {
        if let Some(deadline) = self.skill_deadline {
            return Instant::now() >= deadline;
        }
        if self.checked_at.elapsed() < Duration::from_millis(750) {
            return false;
        }
        self.checked_at = Instant::now();
        self.current(root).is_err()
    }

    pub(crate) fn current(&self, root: &Path) -> Result<()> {
        let proposal = match &self.skill_uri {
            Some(uri) => super::skill_ref::inspect(root, self.context.clone(), &self.target, uri)?,
            None => super::cli::workspace_proposal(root, &self.target)?,
        };
        if proposal.binding_sha256 != self.digest() {
            bail!("MCP approval target changed while approving");
        }
        Ok(())
    }

    pub(crate) fn decide(
        &self,
        root: &Path,
        name: &str,
        session: &Session,
        choice: &str,
        caller: &str,
    ) -> Result<()> {
        let store = Store::open(true)?.context("approval store missing")?;
        self.decide_in(&store, root, name, session, choice, caller)
    }

    pub(super) fn decide_in(
        &self,
        store: &Store,
        root: &Path,
        name: &str,
        session: &Session,
        choice: &str,
        caller: &str,
    ) -> Result<()> {
        if self.skill_deadline.is_some_and(|deadline| Instant::now() >= deadline) {
            bail!("MCP skill approval expired");
        }
        if self.proposal.workspace_sha256.as_deref() != Some(&session.root)
            || session.name != name
            || self.skill_uri.is_some() && !self.context.as_ref().is_some_and(|key|
                key.session == name && session.nonce(name) == Some(key.nonce.as_str()))
        {
            bail!("approval session changed");
        }
        self.current(root)?;
        if self.skill_deadline.is_some_and(|deadline| Instant::now() >= deadline) {
            bail!("MCP skill approval expired");
        }
        let (scope, ttl) = match choice {
            "deny" => {
                session
                    .declined
                    .borrow_mut()
                    .insert(self.digest().to_owned());
                return store.note_as(&self.proposal, "declined", caller, "session", None);
            }
            "session" => (
                Scope::Session {
                    workspace_sha256: session.root.clone(),
                    session_name: name.to_owned(),
                    session_nonce: session.lease.nonce().to_owned(),
                },
                43_200,
            ),
            "persistent" => (
                Scope::Persistent {
                    workspace_sha256: Some(session.root.clone()),
                },
                2_592_000,
            ),
            _ => bail!("invalid approval choice"),
        };
        store.grant_as(self.proposal.clone(), scope, ttl, caller)?;
        Ok(())
    }
}

fn live_context(args: &crate::config::Args, session: &str, store: &Store, workspace: &str)
    -> Result<Option<ContextKey>>
{
    let Some(key) = args.approval_context().filter(|key| key.session == session) else {
        return Ok(None);
    };
    Ok(store.live_session(workspace, session, &key.nonce, now())?.then_some(key))
}

fn in_scope(row: &super::Record, workspace: &str, key: Option<&ContextKey>) -> bool {
    row.scope.workspace() == Some(workspace) && match &row.scope {
        Scope::Persistent { .. } => true,
        Scope::Session { session_name, session_nonce, .. } => key.is_some_and(|key| {
            key.session == *session_name && key.nonce == *session_nonce
        }),
    }
}

pub(crate) fn list(args: &crate::config::Args, session: &str) -> Result<Value> {
    let workspace = workspace_digest(&args.root)?;
    let Some(store) = Store::open(false)? else {
        return Ok(json!({"records": []}));
    };
    let key = live_context(args, session, &store, &workspace)?;
    let checked_at = now();
    let public = store.records()?.records.iter()
        .filter(|row| row.active(checked_at) && in_scope(row, &workspace, key.as_ref()))
        .map(|record| {
            let mut row = serde_json::to_value(record)?;
            if let Some(scope) = row["scope"].as_object_mut() {
                scope.remove("session_nonce");
            }
            Ok(row)
        })
        .collect::<Result<Vec<_>>>()?;
    Ok(json!({"records": public}))
}

pub(crate) fn revoke(args: &crate::config::Args, session: &str, id: &str) -> Result<()> {
    if args.read_only {
        bail!("読み取り専用のため承認を取り消せません");
    }
    let workspace = workspace_digest(&args.root)?;
    let store = Store::open(false)?.context("no matching approval record")?;
    let key = live_context(args, session, &store, &workspace)?;
    if store
        .revoke(|row| row.record_id == id && in_scope(row, &workspace, key.as_ref()))?
        .is_empty()
    {
        bail!("no matching approval record");
    }
    Ok(())
}

impl crate::config::Args {
    pub(crate) fn approval_context(&self) -> Option<ContextKey> {
        Some(ContextKey {
            session: self.session.clone(),
            nonce: self.tui_approval_session.clone()?,
        })
    }
}

pub(super) fn ask(
    root: &Path,
    key: &ContextKey,
    target: &str,
    proposal: &Proposal,
) -> Result<bool> {
    // Concurrent discovery shares one question channel and one decision per binding.
    static ASKED: std::sync::Mutex<Vec<(String, bool)>> = std::sync::Mutex::new(Vec::new());
    let mut asked = ASKED.lock().unwrap();
    if !key.live(root)? {
        return Ok(false);
    }
    if let Some((_, approved)) = asked
        .iter()
        .find(|(digest, _)| digest == &proposal.binding_sha256)
    {
        return Ok(*approved);
    }
    if asked.len() >= MAX_PROMPTED_BINDINGS {
        return Ok(false);
    }
    let current = super::cli::workspace_proposal(root, target)?;
    if current.binding_sha256 != proposal.binding_sha256 {
        return Ok(false);
    }
    let answer = crate::runtime::request_worker_answer(json!({
        "kind": "approval", "subject_kind": proposal.subject_kind,
        "target_name": target, "expected_sha256": proposal.binding_sha256,
    }))?;
    let approved = matches!(answer.as_str(), "session" | "persistent");
    asked.push((proposal.binding_sha256.clone(), approved));
    Ok(approved)
}

pub(crate) fn ask_skill(
    scope: &crate::mcp_security::dispatcher::Scope,
    skill: &crate::skills::mcp::RemoteSkill,
) -> Result<()> {
    if !scope.approval_prompt || !crate::mcp_client::skills::interactive(scope) {
        bail!("MCP skill unavailable; approve its current content with hrns approvals");
    }
    let proposal = super::skill_ref::proposal_for_skill(&scope.root, skill)?;
    let answer = crate::runtime::request_worker_answer(json!({
        "kind": "approval", "subject_kind": proposal.subject_kind,
        "target_name": skill.origin.server_id, "skill_uri": skill.manifest.entry_uri(),
        "expected_sha256": proposal.binding_sha256,
    }))?;
    if !matches!(answer.as_str(), "session" | "persistent") {
        bail!("MCP skill unavailable; approval declined or expired");
    }
    Ok(())
}
