//! Freeze MCP skill identities before building a session's request prefix.
use crate::{
    error::{Context, Result},
    forms::McpSkillsDisclosure,
    mcp_client::{
        self, Inventory, McpConnectionManager,
        skills::{approved, interactive, require_eager_approvals, require_search_history_approvals},
    },
    mcp_security::dispatcher::Scope,
    skills::mcp::{self, CatalogSkill},
};
use serde_json::{Value, json};

pub(super) struct Catalog {
    pub(super) rows: Vec<CatalogSkill>,
    pub(super) mode: McpSkillsDisclosure,
    pub(super) warnings: Vec<String>,
}

impl Catalog {
    pub(super) fn resolve(
        ctx: &super::HostContext<'_>,
        scope: &Scope,
        manager: &McpConnectionManager,
        inventory: &Inventory,
        plan: &Value,
        frozen: bool,
    ) -> Result<Self> {
        use McpSkillsDisclosure::{Deferred, Eager, None};
        let mut catalog = Self {
            rows: Vec::new(),
            mode: None,
            warnings: Vec::new(),
        };
        if frozen {
            let Some(saved) = plan.get("skills") else {
                return Ok(catalog);
            };
            catalog.mode = match saved["mode"].as_str() {
                Some("none") => None,
                Some("eager") => Eager,
                Some("deferred") => Deferred,
                _ => bail!("invalid saved MCP skill disclosure"),
            };
            let saved = mcp::load_session_catalog(scope, saved)?;
            let rows = saved["rows"]
                .as_array()
                .context("invalid saved MCP skill catalogue")?;
            if rows.len() > mcp::MAX_TOTAL {
                bail!("saved MCP skill catalogue exceeds limit");
            }
            catalog.rows = rows
                .iter()
                .map(CatalogSkill::from_snapshot)
                .collect::<Result<_>>()?;
            catalog.warnings = serde_json::from_value(saved["warnings"].clone())?;
            if catalog.mode == Eager {
                require_eager_approvals(scope, &catalog.rows)?;
            }
            if catalog.mode == Deferred {
                require_search_history_approvals(scope, true, || Ok(&catalog.rows))?;
            }
            if !ctx.args.skills_enabled(ctx.config) {
                catalog.mode = None;
            }
            return Ok(catalog);
        }
        if !ctx.args.skills_enabled(ctx.config) {
            return Ok(catalog);
        }

        mcp_client::skills::prune_verified_cache(&scope.root);
        let (skills, notes) = manager.skill_catalogue(scope, &inventory.servers)?;
        if skills.is_empty() && notes.is_empty() {
            return Ok(catalog);
        }
        let local =
            crate::skills::discover(&crate::skills::Roots::for_args(ctx.args)?, ctx.cancelled);
        let interactive = interactive(scope);
        let approved = skills.into_iter().map(|skill| {
            let approved = approved(scope, &skill);
            (skill, approved)
        });
        let (mut rows, mut warnings) =
            mcp::namespace(approved, local.skills.iter().map(|row| row.name.as_str()));
        warnings.extend(notes);
        rows.retain(|row| interactive || row.approved);
        let exposed: Vec<_> = rows
            .iter()
            .filter(|row| row.skill.model_invocable())
            .collect();
        let description_bytes: usize = exposed
            .iter()
            .map(|row| {
                json!(row.row("skill")).to_string().len() - 2 + json!(row.id).to_string().len() + 1
            })
            .sum();
        let tool_count: usize = inventory
            .servers
            .iter()
            .map(|server| server.model_tools)
            .sum();
        let tool_bytes = plan["eager_tool_bytes"].as_u64().unwrap_or(u64::MAX);
        catalog.mode = if exposed.is_empty() {
            None
        } else if exposed.len() <= 8
            && description_bytes + 63 <= 2048
            && tool_count + exposed.len() <= 10
            && tool_bytes.saturating_add(description_bytes as u64 + 63) <= 3072
            && plan["policy"] != "deferred"
            && plan["mode"] != "deferred"
        {
            Eager
        } else {
            Deferred
        };
        catalog.rows = rows;
        catalog.warnings = warnings;
        Ok(catalog)
    }

    pub(super) fn keep(&self, scope: &Scope) -> Result<Value> {
        mcp::keep_session_catalog(scope, self.mode.mode(), &self.rows, &self.warnings)
    }

    pub(super) fn deferred_rows(&self, scope: &Scope, inventory: &Inventory) -> Vec<CatalogSkill> {
        if self.mode != McpSkillsDisclosure::Deferred {
            return Vec::new();
        }
        let interactive = interactive(scope);
        self.rows
            .iter()
            .filter(|row| row.skill.model_invocable())
            .filter(|row| {
                inventory
                    .servers
                    .iter()
                    .any(|server| server.origin == row.skill.origin)
            })
            .filter_map(|row| {
                let approved = approved(scope, &row.skill);
                let mut row = row.clone();
                row.approved = approved;
                (interactive || approved).then_some(row)
            })
            .collect()
    }
}

pub(super) fn check_saved_search_history(
    scope: &Scope, reference: Option<&Value>,
) -> Result<()> {
    let deferred = reference.is_some_and(|reference| reference["mode"] == "deferred");
    require_search_history_approvals(scope, deferred, || {
        let saved = if let Some(reference) = reference {
            mcp::load_session_catalog(scope, reference)?
        } else {
            // Each receipt still authenticates its row when MCP was disabled
            // on an earlier resume and the snapshot no longer carries a reference.
            mcp::read_session_catalog(scope, None)?
        };
        let rows = saved["rows"].as_array().context("invalid saved MCP skill catalogue")?;
        if rows.len() > mcp::MAX_TOTAL {
            bail!("saved MCP skill catalogue exceeds limit");
        }
        rows.iter().map(CatalogSkill::from_snapshot).collect::<Result<Vec<_>>>()
    })
}

pub(super) fn catalog_prompt(rows: &[CatalogSkill]) -> String {
    let mut text = String::from("\n<mcp_available_skills untrusted=\"true\">");
    for row in rows {
        text.push_str(&row.row("skill"));
    }
    text.push_str("\n</mcp_available_skills>");
    text
}

pub(super) fn permit_key(target: &str) -> String {
    if target.starts_with("mcp-skill:") {
        target.to_owned()
    } else {
        format!("mcp:{target}")
    }
}
