use crate::{error::Result, forms::ApprovalSubjectKind};
use serde::{Deserialize, Serialize};
use std::{
    path::Path,
    time::{SystemTime, UNIX_EPOCH},
};

pub(crate) mod cli;
pub(crate) mod interactive;
#[allow(dead_code)] // The activation and handoff callers arrive with MCP skills.
pub(crate) mod skill_ref;
mod store;
#[cfg(test)]
mod tests;
mod workspace;
pub(crate) use workspace::{
    Launch, Unavailable, is_unavailable, proposal, require, require_in, snapshot as workspace_snapshot,
    status_in as workspace_status, unavailable,
};

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case")]
enum Scope {
    Persistent {
        workspace_sha256: Option<String>,
    },
    Session {
        workspace_sha256: String,
        session_name: String,
        session_nonce: String,
    },
}

impl Scope {
    fn max_ttl(&self) -> u64 {
        match self {
            Self::Persistent { .. } => 31_536_000,
            Self::Session { .. } => 43_200,
        }
    }

    fn kind(&self) -> &'static str {
        match self {
            Self::Persistent { .. } => "persistent",
            Self::Session { .. } => "session",
        }
    }

    fn workspace(&self) -> Option<&str> {
        match self {
            Self::Persistent { workspace_sha256 } => workspace_sha256.as_deref(),
            Self::Session {
                workspace_sha256, ..
            } => Some(workspace_sha256),
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
struct Summary {
    title: String,
    fields: Vec<(String, String)>,
}

#[derive(Clone, Debug, Serialize)]
pub(crate) struct Proposal {
    subject_kind: ApprovalSubjectKind,
    canonical_id: String,
    binding_sha256: String,
    workspace_sha256: Option<String>,
    summary: Summary,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
struct Record {
    record_id: String,
    approval_generation: u64,
    subject_kind: ApprovalSubjectKind,
    canonical_id: String,
    binding_sha256: String,
    scope: Scope,
    created_unix: u64,
    expires_unix: u64,
    revoked_unix: Option<u64>,
    revoked_reason: Option<String>,
    summary: Summary,
}

impl Record {
    fn active(&self, now: u64) -> bool {
        self.revoked_unix.is_none() && self.created_unix <= now && now < self.expires_unix
    }

    fn valid(&self, next: u64) -> bool {
        self.approval_generation > 0
            && self.approval_generation < next
            && crate::forms::valid_approval_digest(&self.binding_sha256)
            && self.expires_unix > self.created_unix
            && self.expires_unix - self.created_unix <= self.scope.max_ttl()
            && match &self.scope {
                Scope::Session {
                    session_name,
                    session_nonce,
                    ..
                } => crate::storage::valid_session(session_name) && valid_nonce(session_nonce),
                Scope::Persistent { .. } => true,
            }
            && self
                .scope
                .workspace()
                .is_none_or(crate::forms::valid_approval_digest)
    }

    fn matches(&self, proposal: &Proposal, now: u64) -> bool {
        matches!(self.scope, Scope::Persistent { .. }) && self.binding_matches(proposal, now)
    }

    fn binding_matches(&self, proposal: &Proposal, now: u64) -> bool {
        self.active(now) && self.same_binding(proposal)
    }

    fn same_binding(&self, proposal: &Proposal) -> bool {
        self.scope.workspace() == proposal.workspace_sha256.as_deref()
            && self.subject_kind == proposal.subject_kind
            && self.canonical_id == proposal.canonical_id
            && self.binding_sha256 == proposal.binding_sha256
    }
}

enum PersistentApproval {
    Active(Record),
    Expired,
    Missing,
}

trait ApprovalReader: Send + Sync {
    fn persistent(&self, proposal: &Proposal, now: u64) -> Result<PersistentApproval>;
}

fn valid_nonce(value: &str) -> bool {
    value.len() == 32
        && value
            .bytes()
            .all(|byte| byte.is_ascii_digit() || (b'a'..=b'f').contains(&byte))
}

fn now() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs()
}

fn digest(bytes: &[u8]) -> String {
    use sha2::{Digest, Sha256};
    format!("{:x}", Sha256::digest(bytes))
}

fn json_digest(value: &serde_json::Value) -> Result<String> {
    Ok(digest(&serde_json::to_vec(value)?))
}

fn workspace_digest(root: &Path) -> Result<String> {
    Ok(digest(root.canonicalize()?.as_os_str().as_encoded_bytes()))
}

fn records() -> Result<Vec<Record>> {
    Ok(match store::Store::open(false)? {
        Some(store) => store.records()?.records,
        None => Vec::new(),
    })
}
