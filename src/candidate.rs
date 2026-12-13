//! Operator-fixed independent validation of exact candidate bytes. No activation.
use crate::{
    error::{Context, Result},
    storage::read_bounded,
    workspace::Workspace,
};
use serde_json::{Value, json};
use std::{io::Read, path::Path, rc::Rc};

// Must admit the bundled Standard workflow so Minimum can hot-swap the actual
// policy; matches the 32 KiB bound used for other bundled Lua candidates.
pub(crate) const SOURCE_LIMIT: usize = 32 * 1024;
const _: () = assert!(include_str!("../lua/workflow.lua").len() < SOURCE_LIMIT);
const ATTEMPTS: usize = 8;

struct Approved {
    id: String,
    path: String,
    source: String,
    checks: Value,
}

impl Approved {
    fn metadata(&self) -> Value {
        json!({"id":self.id,"path":self.path,"source_bytes":self.source.len(),"checks":self.checks})
    }
}

pub struct CandidateGate {
    validator: Vec<String>,
    workspace: Rc<Workspace>,
    prefix: String,
    attempts: usize,
    approved: Vec<Approved>,
}

impl CandidateGate {
    pub fn new(path: &Path, workspace: Rc<Workspace>) -> Result<Self> {
        if workspace.read_only
            || !workspace.allow_exec
            || (!workspace.executor_stdio && workspace.executor_socket.is_none())
        {
            bail!("candidate validation requires write/exec authority and an isolated executor");
        }
        let path = path.canonicalize()?;
        if path.starts_with(&workspace.root) {
            bail!("candidate validator configuration must be outside the workspace");
        }
        let validator: Vec<String> = serde_json::from_str(&read_bounded(&path, 16 * 1024)?)?;
        if validator.len() != 1
            || validator[0].len() > 4096
            || validator[0].contains('\0')
            || !Path::new(&validator[0]).starts_with("/hrns-validator")
            || Path::new(&validator[0]).components().count() < 3
            || Path::new(&validator[0]).components().any(|c| {
                !matches!(
                    c,
                    std::path::Component::RootDir | std::path::Component::Normal(_)
                )
            })
        {
            bail!(
                "candidate validator requires one executable under the immutable /hrns-validator mount"
            );
        }
        let mut random = [0_u8; 16];
        std::fs::File::open("/dev/urandom")?.read_exact(&mut random)?;
        let prefix = random.iter().map(|b| format!("{b:02x}")).collect();
        Ok(Self {
            validator,
            workspace,
            prefix,
            attempts: 0,
            approved: Vec::new(),
        })
    }

    pub fn check(
        &mut self,
        path: String,
        before: impl FnOnce() -> Result<()>,
        after: impl FnOnce(&Value) -> Result<()>,
    ) -> Result<Value> {
        if path.is_empty() || path.len() > 4096 {
            bail!("candidate path must be 1–4096 bytes");
        }
        if self.attempts >= ATTEMPTS {
            bail!("candidate validation attempt budget exhausted");
        }
        let source = self
            .workspace
            .confined
            .read(&path, SOURCE_LIMIT.min(self.workspace.file_limit))?;
        if source.trim().is_empty() {
            bail!("empty candidate source");
        }
        self.attempts += 1;
        let id = format!("{}-{}", self.prefix, self.attempts);
        let mut argv = self.validator.clone();
        argv.push(serde_json::to_string(
            &json!({"version":1,"id":id,"source":source}),
        )?);
        if argv.iter().map(String::len).sum::<usize>() > 32768 {
            bail!("encoded candidate exceeds validator argument envelope");
        }
        before()?;
        let execution = self.workspace.exec(argv, None)?;
        after(&execution)?;
        let report = if execution["exit_code"] == 0
            && execution["timed_out"] == false
            && execution["truncated"] == false
            && execution["cleanup_confirmed"] == true
        {
            execution["stdout"]
                .as_str()
                .and_then(|s| serde_json::from_str::<Value>(s).ok())
        } else {
            None
        };
        let Some(report) = report.filter(|report| valid_report(report, &id, &source)) else {
            return Ok(
                json!({"accepted":false,"reason":"invalid_or_incomplete_validation","attempts_remaining":ATTEMPTS-self.attempts}),
            );
        };
        if report["accepted"] != true
            || report["checks"]
                .as_array()
                .unwrap()
                .iter()
                .any(|c| c["passed"] != true)
        {
            return Ok(
                json!({"accepted":false,"reason":"validator_rejected","checks":report["checks"],
                "attempts_remaining":ATTEMPTS-self.attempts}),
            );
        }
        let approved = Approved {
            id,
            path,
            source,
            checks: report["checks"].clone(),
        };
        let result = json!({"accepted":true,"activation":"not_activated","candidate":approved.metadata(),
            "attempts_remaining":ATTEMPTS-self.attempts});
        self.approved.push(approved);
        Ok(result)
    }

    pub fn status(&self) -> Value {
        json!({"scope":"current_process","activation":"separate_live_controller",
            "attempts_remaining":ATTEMPTS-self.attempts,"validated_candidates":self.approved.iter().map(Approved::metadata).collect::<Vec<_>>()})
    }

    pub fn source(&self, id: &str) -> Result<&str> {
        self.approved
            .iter()
            .find(|c| c.id == id)
            .map(|c| c.source.as_str())
            .context("candidate is not independently validated in this process")
    }
}

fn valid_report(report: &Value, id: &str, source: &str) -> bool {
    if report.as_object().is_none_or(|o| o.len() != 5)
        || report["version"] != 1
        || report["id"] != id
        || report["source"] != source
        || !report["accepted"].is_boolean()
    {
        return false;
    }
    let Some(checks) = report["checks"].as_array() else {
        return false;
    };
    if checks.is_empty() || checks.len() > 32 {
        return false;
    }
    let mut names = std::collections::BTreeSet::new();
    checks.iter().all(|c| {
        c.as_object().is_some_and(|o| o.len() == 2)
            && c["passed"].is_boolean()
            && c["name"].as_str().is_some_and(|name| {
                !name.is_empty()
                    && name.len() <= 64
                    && name
                        .bytes()
                        .all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-')
                    && names.insert(name)
            })
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn validation_requires_exact_source_identity_and_bounded_independent_checks() {
        let good = json!({"version":1,"id":"opaque","source":"return 1","accepted":true,
            "checks":[{"name":"behavior","passed":true}]});
        assert!(valid_report(&good, "opaque", "return 1"));
        for (field, value) in [
            ("id", json!("other")),
            ("source", json!("return 2")),
            ("accepted", json!("true")),
            ("checks", json!([])),
            (
                "checks",
                json!([{"name":"behavior","passed":true},{"name":"behavior","passed":true}]),
            ),
            ("checks", json!([{"name":"behavior","passed":"true"}])),
        ] {
            let mut bad = good.clone();
            bad[field] = value;
            assert!(!valid_report(&bad, "opaque", "return 1"), "{bad}");
        }
        let mut extra = good;
        extra["extra"] = json!(true);
        assert!(!valid_report(&extra, "opaque", "return 1"));
    }
}
