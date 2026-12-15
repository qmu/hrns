use super::{Proposal, Record, Scope, Summary, json_digest, now, store::Store, workspace_digest};
use crate::{
    error::Result,
    forms::{Approval, ApprovalScope, ApprovalSubjectKind, McpSkillManifest, SkillRefVerifyError},
};
use serde_json::json;
use std::path::Path;

/// Direct headless and delegated calls use PersistentOnly. A UI parent may
/// supply its current session lease. This value does not create or retain it.
#[derive(Clone, Copy)]
pub(crate) enum ApprovalContext<'a> {
    PersistentOnly,
    Interactive {
        session_name: &'a str,
        session_nonce: &'a str,
    },
}

impl ApprovalContext<'_> {
    fn permits(self, store: &Store, row: &Record, proposal: &Proposal, now: u64) -> Result<bool> {
        if !row.binding_matches(proposal, now) {
            return Ok(false);
        }
        match (&row.scope, self) {
            (Scope::Persistent { .. }, _) => Ok(true),
            (
                Scope::Session {
                    workspace_sha256,
                    session_name,
                    session_nonce,
                },
                Self::Interactive {
                    session_name: name,
                    session_nonce: nonce,
                },
            ) if session_name == name && session_nonce == nonce => {
                store.live_session(workspace_sha256, name, nonce, now)
            }
            _ => Ok(false),
        }
    }
}

fn approval_scope(scope: &Scope) -> ApprovalScope {
    match scope {
        Scope::Persistent { .. } => ApprovalScope::PersistedContentBound,
        Scope::Session { .. } => ApprovalScope::SessionContentBound,
    }
}

/// Issued after a live store match. Revalidate it at activation, handoff and receipt.
#[derive(Clone, Debug, PartialEq, Eq)]
pub(crate) struct ApprovedMcpSkill {
    manifest: McpSkillManifest,
    approval: Approval,
    selected_body_sha256: Option<String>,
}

impl ApprovedMcpSkill {
    pub(crate) fn manifest(&self) -> &McpSkillManifest {
        &self.manifest
    }
    pub(crate) fn approval(&self) -> &Approval {
        &self.approval
    }

    pub(crate) fn verify_selected_body(
        &self,
        actual: &str,
    ) -> std::result::Result<(), SkillRefVerifyError> {
        let selected = self
            .selected_body_sha256
            .as_deref()
            .ok_or(SkillRefVerifyError::MissingParentSelectedBody)?;
        if selected != actual {
            return Err(SkillRefVerifyError::BodyDigestMismatch);
        }
        self.manifest.verify_selected_body(actual)
    }

    pub(crate) fn revalidate(
        &self,
        root: &Path,
        context: ApprovalContext<'_>,
        delegated: bool,
    ) -> Result<()> {
        if delegated {
            let selected = self
                .selected_body_sha256
                .as_deref()
                .ok_or_else(|| err!("MCP skill has no parent-selected body"))?;
            self.verify_selected_body(selected)
                .map_err(|_| err!("MCP skill selected body changed"))?;
        }
        let proposal = skill_proposal(root, &self.manifest)?;
        let Some(store) = Store::open(false)? else {
            bail!("MCP skill approval unavailable");
        };
        let context = if delegated {
            ApprovalContext::PersistentOnly
        } else {
            context
        };
        self.verify_store(&proposal, &store, context)
    }

    fn verify_store(
        &self,
        proposal: &Proposal,
        store: &Store,
        context: ApprovalContext<'_>,
    ) -> Result<()> {
        if self.approval.binding_sha256() == proposal.binding_sha256
            && let Some(record) = store.records()?.records.into_iter().find(|row| {
                row.approval_generation == self.approval.approval_generation()
                    && approval_scope(&row.scope) == self.approval.scope()
                    && Some(row.expires_unix) == self.approval.expires_unix()
            })
            && context.permits(store, &record, proposal, now())?
        {
            return Ok(());
        }
        bail!("MCP skill approval unavailable");
    }
}

fn skill_proposal(root: &Path, manifest: &McpSkillManifest) -> Result<Proposal> {
    let files: Vec<_> = manifest
        .files()
        .iter()
        .map(|f| (f.uri(), f.bytes(), f.sha256()))
        .collect();
    let binding_sha256 = json_digest(&json!([
        "hrns.approval.mcp-skill.v1",
        manifest.server_id(),
        manifest.connection_digest(),
        manifest.skill_name(),
        manifest.entry_uri(),
        manifest.metadata_sha256(),
        files
    ]))?;
    Ok(Proposal {
        subject_kind: ApprovalSubjectKind::McpSkill,
        canonical_id: manifest.skill_id().0.clone(),
        binding_sha256,
        workspace_sha256: Some(workspace_digest(root)?),
        summary: Summary {
            title: "MCP skill".into(),
            fields: vec![],
        },
    })
}

pub(crate) fn inspect(
    root: &Path,
    context: Option<super::interactive::ContextKey>,
    server: &str,
    selector: &str,
) -> Result<Proposal> {
    let mut scope = crate::mcp_security::dispatcher::Scope::catalogue(root)?;
    scope.approval = context;
    let manager = crate::mcp_client::McpConnectionManager::default();
    let skill = manager.resource(&scope, server, |connection| connection.select_skill(&scope, selector))?;
    proposal_for_skill(root, &skill)
}

pub(crate) fn proposal_for_skill(root: &Path, skill: &crate::skills::mcp::RemoteSkill) -> Result<Proposal> {
    let mut proposal = skill_proposal(root, &skill.manifest)?;
    let entry = skill.manifest.entry_uri();
    let prefix = entry.strip_suffix("SKILL.md").unwrap();
    proposal.summary = Summary {
        title: "MCP スキルの承認".into(),
        fields: vec![
            ("サーバー".into(), skill.origin.server_id.clone()),
            ("スキル".into(), entry.escape_default().to_string()),
            ("権限".into(), "未信頼のスキル。allowed-tools は権限を付与しません。入れ子のスキルは個別に承認します。".into()),
        ],
    };
    proposal.summary.fields.extend(skill.manifest.files().iter().map(|file| (
        file.uri().strip_prefix(prefix).unwrap().escape_default().to_string(),
        format!("{} bytes · SHA-256 {}", file.bytes(), file.sha256()),
    )));
    Ok(proposal)
}

pub(crate) fn verify_mcp_skill(
    root: &Path,
    manifest: McpSkillManifest,
    selected_body_sha256: Option<String>,
    context: ApprovalContext<'_>,
) -> Result<Option<ApprovedMcpSkill>> {
    verify_generation(root, manifest, selected_body_sha256, context, None)
}

pub(crate) fn verify_generation(
    root: &Path,
    manifest: McpSkillManifest,
    selected_body_sha256: Option<String>,
    context: ApprovalContext<'_>,
    generation: Option<u64>,
) -> Result<Option<ApprovedMcpSkill>> {
    let proposal = skill_proposal(root, &manifest)?;
    let Some(store) = Store::open(false)? else {
        return Ok(None);
    };
    let rows = store.records()?;
    match_record(
        &store,
        context,
        rows.records.iter().filter(|row| generation.is_none_or(|generation| generation == row.approval_generation)),
        &proposal,
        manifest,
        selected_body_sha256,
    )
}

fn match_record<'a>(
    store: &Store,
    context: ApprovalContext<'_>,
    rows: impl Iterator<Item = &'a Record>,
    proposal: &Proposal,
    manifest: McpSkillManifest,
    selected_body_sha256: Option<String>,
) -> Result<Option<ApprovedMcpSkill>> {
    let mut matched: Option<&Record> = None;
    let now = now();
    for record in rows {
        if matched.is_none_or(|old| old.approval_generation < record.approval_generation)
            && context.permits(store, record, proposal, now)?
        {
            matched = Some(record);
        }
    }
    let Some(record) = matched else {
        return Ok(None);
    };
    if let Some(selected) = selected_body_sha256.as_deref() {
        manifest
            .verify_selected_body(selected)
            .map_err(|_| err!("MCP skill selected body changed"))?;
    }
    let approval = Approval::with_subject(
        record.subject_kind,
        manifest.skill_id().clone(),
        record.binding_sha256.clone(),
        approval_scope(&record.scope),
        Some(record.expires_unix),
        record.approval_generation,
    );
    Ok(Some(ApprovedMcpSkill {
        manifest,
        approval,
        selected_body_sha256,
    }))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{
        approvals::{Scope, store::Store, tests::Home},
        forms::SkillFileBinding,
    };

    #[test]
    fn approval_skill_reference_binds_auxiliary_uri_and_digest() {
        let home = Home::new();
        let store = Store::at(&home.0, true).unwrap().unwrap();
        let sha = "a".repeat(64);
        let auxiliary = "b".repeat(64);
        let manifest = |uri: &str, digest: &str| {
            McpSkillManifest::try_new(
                "alpha".into(),
                sha.clone(),
                "read".into(),
                "note://main".into(),
                sha.clone(),
                vec![
                    SkillFileBinding::new(uri.into(), digest.into(), 8).unwrap(),
                    SkillFileBinding::new("note://main".into(), sha.clone(), 10).unwrap(),
                ],
            )
            .unwrap()
        };
        let baseline = manifest("note://aux", &auxiliary);
        let proposal = skill_proposal(&home.0, &baseline).unwrap();
        store
            .grant(
                proposal.clone(),
                Scope::Persistent {
                    workspace_sha256: proposal.workspace_sha256.clone(),
                },
                60,
            )
            .unwrap();
        let rows = store.records().unwrap().records;
        let context = ApprovalContext::PersistentOnly;
        let approved = match_record(&store, context, rows.iter(), &proposal, baseline, None)
            .unwrap()
            .unwrap();
        assert!(approved.verify_store(&proposal, &store, context).is_ok());
        for changed in [
            manifest("note://extra", &auxiliary),
            manifest("note://aux", &"c".repeat(64)),
        ] {
            let changed_proposal = skill_proposal(&home.0, &changed).unwrap();
            assert!(
                match_record(
                    &store,
                    context,
                    rows.iter(),
                    &changed_proposal,
                    changed,
                    None
                )
                .unwrap()
                .is_none()
            );
            assert!(
                approved
                    .verify_store(&changed_proposal, &store, context)
                    .is_err()
            );
        }
    }

    #[test]
    fn approval_skill_reference_fails_after_revocation_and_regrant() {
        let home = Home::new();
        let store = Store::at(&home.0, true).unwrap().unwrap();
        let sha = "a".repeat(64);
        let manifest = McpSkillManifest::try_new(
            "alpha".into(),
            sha.clone(),
            "read".into(),
            "note://main".into(),
            sha.clone(),
            vec![SkillFileBinding::new("note://main".into(), sha.clone(), 10).unwrap()],
        )
        .unwrap();
        let proposal = skill_proposal(&home.0, &manifest).unwrap();
        let scope = Scope::Persistent {
            workspace_sha256: proposal.workspace_sha256.clone(),
        };
        let record = store.grant(proposal.clone(), scope.clone(), 60).unwrap();
        let rows = store.records().unwrap().records;
        let direct = match_record(
            &store,
            ApprovalContext::PersistentOnly,
            rows.iter(),
            &proposal,
            manifest.clone(),
            None,
        )
        .unwrap()
        .unwrap();
        assert!(
            direct
                .verify_store(&proposal, &store, ApprovalContext::PersistentOnly)
                .is_ok()
        );
        assert_eq!(
            direct.verify_selected_body(&sha),
            Err(SkillRefVerifyError::MissingParentSelectedBody)
        );
        let delegated = match_record(
            &store,
            ApprovalContext::PersistentOnly,
            rows.iter(),
            &proposal,
            manifest,
            Some(sha.clone()),
        )
        .unwrap()
        .unwrap();
        assert!(delegated.verify_selected_body(&sha).is_ok());
        store
            .revoke(|row| row.record_id == record.record_id)
            .unwrap();
        assert!(
            delegated
                .verify_store(&proposal, &store, ApprovalContext::PersistentOnly)
                .is_err()
        );
        store.grant(proposal.clone(), scope, 60).unwrap();
        assert!(
            delegated
                .verify_store(&proposal, &store, ApprovalContext::PersistentOnly)
                .is_err()
        );
    }
}

#[cfg(test)]
pub(crate) fn grant_fixture_skill(root: &Path, manifest: &McpSkillManifest) -> Result<()> {
    let store = Store::open(true)?.ok_or_else(|| err!("fixture approval store missing"))?;
    let proposal = skill_proposal(root, manifest)?;
    let scope = Scope::Persistent { workspace_sha256: proposal.workspace_sha256.clone() };
    store.grant(proposal, scope, 120)?;
    Ok(())
}
