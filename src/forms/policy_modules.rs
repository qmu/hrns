//! Policy modules select behaviour in existing chunks. They never load Lua or grant operations.
use super::{PlainReplyStatus, PolicyScope, Profile, TurnPolicies};
use crate::error::{Context, Result};
use serde_json::Value;
use std::collections::BTreeMap;

// Keep each public selector, its mutually exclusive policy slot and its effect together.
macro_rules! modules {
    ($($variant:ident: $id:literal => $field:ident = $value:expr),+ $(,)?) => {
        #[derive(Clone, Copy, Debug, PartialEq, Eq)]
        pub enum PolicyModule { $($variant),+ }

        impl PolicyModule {
            const ALL: &'static [Self] = &[$(Self::$variant),+];
            fn id(self) -> &'static str {
                match self { $(Self::$variant => $id),+ }
            }
            fn slot(self) -> &'static str {
                match self { $(Self::$variant => stringify!($field)),+ }
            }
            fn apply(self, policies: &mut TurnPolicies) {
                match self { $(Self::$variant => policies.$field = $value),+ }
            }
        }
    };
}

modules! {
    Answered: "core.answered" => plain_reply_status = PlainReplyStatus::Answered,
    PaceRoot: "compaction.pace_root" => pace_context = PolicyScope::Root,
    PaceAll: "compaction.pace_all" => pace_context = PolicyScope::All,
    RichRoot: "compaction.rich_root" => rich_compaction = PolicyScope::Root,
    RichAll: "compaction.rich_all" => rich_compaction = PolicyScope::All,
    ExecMiddleClip: "core.exec_middle_clip" => exec_middle_clip = true,
    IterationYield: "core.iteration_yield" => iteration_yield = true,
    CodingBudget: "budget_guidance.coding" => coding_budget_guidance = true,
    CodingSearch: "standard.coding_search" => coding_search = true,
    FinalReserve: "workflow.final_response_reserve" => final_response_reserve = true,
    PartialNudge: "workflow.partial_nudge" => partial_nudge = true,
    WorkProgress: "workflow.work_progress" => work_progress = true,
    ParentTools: "workflow.parent_tools" => workflow_parent_tools = true,
    ToolRouting: "workflow.tool_routing" => tool_routing = true,
    FullDelegation: "subagent.full" => full_delegation = true,
    LiveTools: "live.model_tools" => live_model_tools = true,
    PatchTools: "patch.tools" => patch_tools = true,
    TaskSleepLimit: "tools.task_sleep_limit" => task_sleep_limit = true,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ModuleSelector {
    Add(PolicyModule),
    Remove(PolicyModule),
}

use ModuleSelector::*;
use PolicyModule::*;

impl ModuleSelector {
    fn checked(module: PolicyModule, add: bool) -> Result<Self> {
        if !add && module == TaskSleepLimit {
            bail!("bundle cannot disable task_sleep_limit");
        }
        Ok(if add { Add(module) } else { Remove(module) })
    }

    pub fn parse(raw: &str) -> Result<Self> {
        let (add, id) = match raw.as_bytes().first() {
            Some(b'+') => (true, &raw[1..]),
            Some(b'-') => (false, &raw[1..]),
            _ => bail!("expected signed module selector"),
        };
        let module = PolicyModule::ALL
            .iter()
            .find(|m| m.id() == id)
            .context("unknown bundle module")?;
        Self::checked(*module, add)
    }
}

// Translate the original schema at the boundary. Explicit selectors apply last.
pub fn legacy(key: &str, value: &Value, out: &mut Vec<ModuleSelector>) -> Result<()> {
    match key {
        "plain_reply_status" => out.push(match value.as_str() {
            Some("answered") => Add(Answered),
            Some("completed") => Remove(Answered),
            _ => bail!("invalid reply status"),
        }),
        "pace_context" | "rich_compaction" => {
            let (root, all) = if key == "pace_context" {
                (PaceRoot, PaceAll)
            } else {
                (RichRoot, RichAll)
            };
            match value.as_str() {
                Some("none") => out.extend([Remove(root), Remove(all)]),
                Some("root") => out.push(Add(root)),
                Some("all") => out.push(Add(all)),
                _ => bail!("invalid policy scope"),
            }
        }
        _ => {
            let module = PolicyModule::ALL
                .iter()
                .find(|m| m.slot() == key)
                .context("unknown bundle policy")?;
            out.push(ModuleSelector::checked(
                *module,
                value.as_bool().context("expected boolean")?,
            )?);
        }
    }
    Ok(())
}

pub fn resolve(chain: &[&Profile], task: bool) -> (TurnPolicies, Vec<&'static str>) {
    let mut enabled = BTreeMap::new();
    for selector in chain.iter().flat_map(|profile| &profile.module_selectors) {
        match *selector {
            Add(module) => {
                enabled.insert(module.slot(), module);
            }
            Remove(module)
                if module != TaskSleepLimit && enabled.get(module.slot()) == Some(&module) =>
            {
                enabled.remove(module.slot());
            }
            Remove(_) => {}
        }
    }
    if task {
        enabled.insert(TaskSleepLimit.slot(), TaskSleepLimit);
    }
    let mut policies = TurnPolicies::default();
    let mut names = Vec::with_capacity(enabled.len());
    for module in enabled.into_values() {
        module.apply(&mut policies);
        names.push(module.id());
    }
    names.sort_unstable();
    (policies, names)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::forms::builtin;
    use std::collections::BTreeSet;

    #[test]
    fn selectors_have_unique_names_and_known_owners() {
        let plugins = builtin::builtin_plugins();
        let mut names = BTreeSet::new();
        for module in PolicyModule::ALL {
            let id = module.id();
            assert!(names.insert(id), "{id}");
            let (owner, _) = id.split_once('.').unwrap();
            assert!(plugins.iter().any(|plugin| plugin.id == owner), "{id}");
            assert_eq!(
                ModuleSelector::parse(&format!("+{id}")).unwrap(),
                Add(*module)
            );
        }
    }

    #[test]
    fn legacy_settings_and_module_edits_share_inherited_slots() {
        let profiles = builtin::builtin_profiles();
        let mut child = profiles[1].clone();
        child.module_selectors.clear();
        let edits = &mut child.module_selectors;
        legacy("plain_reply_status", &Value::from("completed"), edits).unwrap();
        legacy("pace_context", &Value::from("none"), edits).unwrap();
        legacy("rich_compaction", &Value::from("all"), edits).unwrap();
        legacy("iteration_yield", &Value::from(false), edits).unwrap();
        edits.extend([Add(IterationYield), Remove(RichRoot)]);
        let (policies, _) = resolve(&[&profiles[1], &child], false);
        assert_eq!(policies.plain_reply_status, PlainReplyStatus::Completed);
        assert_eq!(policies.pace_context, PolicyScope::None);
        assert_eq!(policies.rich_compaction, PolicyScope::All);
        assert!(policies.iteration_yield);
    }
}
