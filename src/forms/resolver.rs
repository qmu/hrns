use super::{
    Activation, BudgetLedger, BudgetMetric, Catalogue, Condition, ContributionKind, DisclosureMode, DisclosurePolicy, McpDisclosure, PluginBudgetLimit,
    LoadAction, LoadCondition, LoadStep, MeasuredBudgets, Origin, Plugin, PluginKind,
    PluginSelector, Profile, ResolutionError, ResolutionInput, SessionPlan,
};
use std::{
    collections::{BTreeMap, BTreeSet},
    result::Result,
};

type ResolutionResult<T> = Result<T, ResolutionError>;

pub fn resolve(
    input: &ResolutionInput,
    registry: &[Plugin],
    profiles: &[Profile],
) -> ResolutionResult<(SessionPlan, Catalogue)> {
    let profiles = profile_chain(input.profile_name.as_str(), profiles)?;
    let mut selection = Selection::default();
    let mut disclosure = BTreeMap::new();
    for profile in &profiles {
        for selector in &profile.selectors {
            selection.apply(selector);
        }
        for (condition, defaults) in &profile.conditional_defaults {
            if condition_matches(condition, input) {
                for id in defaults {
                    selection.add(id);
                }
            }
        }
        disclosure.extend(
            profile
                .disclosure
                .iter()
                .map(|(id, mode)| (id.as_str(), *mode)),
        );
    }
    if let Some(policy) = input.mcp_disclosure_override {
        disclosure.insert("mcp_servers", policy);
    }
    for selector in &input.selectors {
        selection.apply(selector);
    }
    if input.task_mode {
        selection.excluded.extend(["memory", "skills"]);
    }

    let mut plugins = BTreeMap::new();
    for plugin in registry.iter().chain(&input.verified_external_plugins) {
        let id = plugin.id.as_str();
        if plugins.insert(id, plugin).is_some() {
            return Err(ResolutionError::Conflict {
                a: id.into(),
                b: id.into(),
            });
        }
    }

    // Legacy extension selectors affect selectable extensions. The fixed harness and
    // independently activated overlays still load after an absolute list or "none".
    for plugin in registry {
        if automatically_active(plugin, input)
            && (plugin.activation == Activation::Always
                || !selection.excluded.contains(plugin.id.as_str()))
        {
            selection.add_root(&plugin.id);
        }
    }
    for plugin in &input.verified_external_plugins {
        selection.add_root(&plugin.id);
    }
    let mut roots = Vec::new();
    for id in selection.ordered {
        let plugin = get_plugin(&plugins, id)?;
        if active(plugin, input) || selection.excluded.contains(id) {
            roots.push(id);
        }
    }

    let (closed, parents) = dependency_closure(&plugins, roots)?;
    // Custom bundles cannot turn unavailable network operations into a usable selection.
    if !matches!(input.profile_name.as_str(),"minimum"|"standard"|"full"|"web") {
        for (id,op) in [("web_fetch",super::OperationKind::NetHttpsFetch),("servo_browse",super::OperationKind::NetHttpsFetch),("mcp_servers",super::OperationKind::McpClient)] {
            if parents.contains_key(id) && !input.grant.allowed_ops.contains(&op) {
                return Err(ResolutionError::AuthorityDenied{plugin:id.into(),missing_op:Some(op)});
            }
        }
    }
    for plugin in &closed {
        let id = plugin.id.as_str();
        if selection.excluded.contains(id) || !active(plugin, input) {
            let mut chain = vec![plugin.id.clone()];
            let mut parent = parents[id];
            while let Some(id) = parent {
                chain.push(id.to_owned());
                parent = parents[id];
            }
            chain.reverse();
            return Err(ResolutionError::ExcludedDependency {
                excluded: plugin.id.clone(),
                chain,
            });
        }
    }
    for plugin in &closed {
        if let Some(other) = plugin
            .conflicts
            .iter()
            .find(|id| parents.contains_key(id.as_str()))
        {
            return Err(ResolutionError::Conflict {
                a: plugin.id.clone(),
                b: other.clone(),
            });
        }
    }
    for plugin in &closed {
        let missing: BTreeSet<_> = plugin
            .requires_features
            .difference(&input.features)
            .copied()
            .collect();
        if !missing.is_empty() {
            return Err(ResolutionError::FeaturesUnavailable {
                plugin: plugin.id.clone(),
                missing,
            });
        }
        if input
            .grant
            .allowed_plugins
            .as_ref()
            .is_some_and(|allowed| !allowed.contains(&plugin.id))
        {
            return Err(ResolutionError::AuthorityDenied {
                plugin: plugin.id.clone(),
                missing_op: None,
            });
        }
        if let Some(op) = plugin
            .required_ops
            .difference(&input.grant.allowed_ops)
            .next()
        {
            return Err(ResolutionError::AuthorityDenied {
                plugin: plugin.id.clone(),
                missing_op: Some(*op),
            });
        }
    }

    let ordered = load_order(&closed)?;
    build_plan(&profiles, &disclosure, ordered, input)
}

fn build_plan(
    chain: &[&Profile],
    disclosure: &BTreeMap<&str, DisclosurePolicy>,
    ordered: Vec<&Plugin>,
    input: &ResolutionInput,
) -> ResolutionResult<(SessionPlan, Catalogue)> {
    let profile = chain.last().expect("profile_chain includes the requested profile");
    let mut ceilings = profile.ceilings;
    ceilings.max_eager_tools = ceilings
        .max_eager_tools
        .saturating_add(usize::from(input.task_mode));
    if let Some(standard) = ordered.iter().find(|plugin| plugin.id == "standard") {
        if input.standard_tools_explicit {
            ceilings.max_eager_tools = ceilings
                .max_eager_tools
                .saturating_add(standard.budget.max_eager_tools);
            ceilings.max_eager_tool_bytes = ceilings
                .max_eager_tool_bytes
                .saturating_add(standard.budget.max_eager_tool_bytes);
        } else if !input.grant.read_only
            && !input.grant.allow_exec
            && !input.grant.core_preserve_exec_schema
        {
            // Writable no-exec keeps write/edit and replaces exec with list/search.
            // A task also retains finish and its schema.
            ceilings.max_eager_tools = ceilings.max_eager_tools.saturating_add(1);
            if input.task_mode {
                ceilings.max_eager_tool_bytes = ceilings.max_eager_tool_bytes.max(4_096);
            }
        }
    }
    // Explicit fields are final limits. Omitted fields retain task and selection allowances.
    let limits = &profile.overrides;
    ceilings.max_eager_tools = limits.tools.unwrap_or(ceilings.max_eager_tools);
    ceilings.max_eager_tool_bytes = limits.bytes.unwrap_or(ceilings.max_eager_tool_bytes);
    ceilings.max_system_prompt_bytes = limits.system.unwrap_or(ceilings.max_system_prompt_bytes);
    let (policies, enabled_modules) = super::policy_modules::resolve(chain, input.task_mode);
    let mut plan = SessionPlan {
        profile_name: profile.name.clone(),
        execution_steps: Vec::new(),
        policies,
        enabled_modules,
        ordered_modules: Vec::new(),
        plugins: Vec::new(),
        tool_modes: BTreeMap::new(),
        eager_tools: Vec::new(),
        prompt_ids: Vec::new(),
        disclosure: BTreeMap::new(),
        budget: BudgetLedger {
            ceilings,
            ..BudgetLedger::default()
        },
    };
    let mut catalogue = Catalogue::default();
    let mut public_names = BTreeMap::new();
    let workflow = ordered.iter().any(|p| p.id=="workflow");
    for plugin in ordered {
        let condition = match plugin.activation {
            Activation::WhenRegistered(condition) => Some(condition),
            _ => None,
        };
        plan.execution_steps.extend(load_actions(plugin).map(|action| LoadStep { condition, action }));
        if condition.is_some_and(|condition| !projected_active(condition, input)) {
            continue;
        }
        plan.ordered_modules.extend(load_records(plugin).map(str::to_owned));
        plan.plugins.push(plugin.id.clone());
        let policy = disclosure.get(plugin.id.as_str());
        if let Some(policy) = policy {
            plan.disclosure.insert(plugin.id.clone(), *policy);
        }
        let budget = if plugin.id == "standard" && !input.standard_tools_explicit {
            // Only list and search can be eager when the profile selects standard.
            PluginBudgetLimit {
                max_eager_tools: 2,
                max_eager_tool_bytes: 1_200,
                ..plugin.budget
            }
        } else {
            plugin.budget
        };
        plan.budget.per_plugin_limits.insert(plugin.id.clone(), budget);
        for declaration in &plugin.contributions {
            use ContributionKind::{Command, Hook, Policy, Prompt, Tool, View};

            let name = declaration.public_name.as_str();
            let kind = declaration.kind;
            let key = (kind, name);
            let previous_public = public_names.get(&key);
            let previous_id = catalogue.contributions.get(&declaration.id);
            // Commands and policies may be replaced by a policy plugin. Tool names,
            // prompt/view IDs and canonical identities are unique in the catalogue.
            let replaces = matches!(kind, Command | Policy) && previous_public.is_some();
            if replaces && plugin.kind != PluginKind::Policy {
                return Err(ResolutionError::PolicyKindRequired {
                    plugin: plugin.id.clone(),
                    target: name.into(),
                });
            }
            let duplicate = match (previous_id, previous_public) {
                (Some((owner, _)), _) if !replaces || previous_public != Some(&declaration.id) => {
                    Some(owner)
                }
                (_, Some(id)) if kind == Tool => Some(&catalogue.contributions[id].0),
                _ => None,
            };
            if let Some(owner) = duplicate {
                return Err(ResolutionError::DuplicateContribution {
                    kind,
                    name: if matches!(kind, Prompt | View) {
                        declaration.id.0.clone()
                    } else {
                        name.into()
                    },
                    first: owner.clone(),
                    second: plugin.id.clone(),
                });
            }
            if replaces {
                catalogue.contributions.remove(&public_names[&key]);
            }
            if matches!(kind, Tool | Command | Policy) {
                public_names.insert(key, declaration.id.clone());
            }

            let mut contribution = declaration.clone();
            if let Some(DisclosurePolicy::Mode(mode)) = policy {
                contribution.disclosure = *mode;
            }
            // MCP applies disclosure to remote targets. Its registered local proxies
            // must remain callable through the independent MCP approval boundary.
            if kind == Tool && plugin.id != "mcp_servers" {
                if policy.is_none() {
                    match plugin.id.as_str() {
                        "standard" if input.standard_tools_explicit => contribution.disclosure = DisclosureMode::Eager,
                        "builder" | "pipeline" | "fleet" if !input.task_mode && workflow && policies.tool_routing => contribution.disclosure = DisclosureMode::Deferred,
                        "tool_routing" => contribution.disclosure = DisclosureMode::Eager,
                        _ => {}
                    }
                }
                plan.tool_modes.insert(name.into(),contribution.disclosure);
            }
            let dynamic = plugin.id == "mcp_servers" || matches!(policy, Some(DisclosurePolicy::Adaptive(_)));
            match kind {
                Tool if !dynamic && contribution.disclosure == DisclosureMode::Eager => {
                    plan.eager_tools.push(contribution.id.clone());
                }
                Prompt if !dynamic && contribution.disclosure == DisclosureMode::Eager => {
                    plan.prompt_ids.push(contribution.id.clone());
                }
                Tool | Prompt | Command | Hook | Policy | View => {}
            }
            catalogue
                .contributions
                .insert(contribution.id.clone(), (plugin.id.clone(), contribution));
        }
    }
    Ok((plan, catalogue))
}

pub(crate) fn profile_chain<'a>(
    mut name: &'a str,
    profiles: &'a [Profile],
) -> ResolutionResult<Vec<&'a Profile>> {
    let mut chain: Vec<&Profile> = Vec::new();
    let mut seen = BTreeMap::new();
    loop {
        let profile = profiles
            .iter()
            .find(|profile| profile.name == name)
            .ok_or_else(|| ResolutionError::UnknownProfile(name.into()))?;
        if let Some(start) = seen.insert(profile.name.as_str(), chain.len()) {
            let mut cycle: Vec<_> = chain[start..]
                .iter()
                .map(|profile| profile.name.clone())
                .collect();
            cycle.push(profile.name.clone());
            return Err(ResolutionError::ProfileCycle(cycle));
        }
        chain.push(profile);
        let Some(parent) = &profile.extends else {
            break;
        };
        name = parent;
    }
    chain.reverse();
    Ok(chain)
}

#[derive(Default)]
struct Selection<'a> {
    ordered: Vec<&'a str>,
    selected: BTreeSet<&'a str>,
    excluded: BTreeSet<&'a str>,
}

impl<'a> Selection<'a> {
    fn apply(&mut self, selector: &'a PluginSelector) {
        match selector {
            PluginSelector::ResetNone => *self = Self::default(),
            PluginSelector::Absolute(ids) => {
                *self = Self::default();
                for id in ids {
                    self.add(id);
                }
            }
            PluginSelector::Add(id) => self.add(id),
            PluginSelector::Remove(id) => {
                self.ordered.retain(|selected| *selected != id);
                self.selected.remove(id.as_str());
                self.excluded.insert(id);
            }
        }
    }

    fn add(&mut self, id: &'a str) {
        self.excluded.remove(id);
        self.add_root(id);
    }

    fn add_root(&mut self, id: &'a str) {
        if self.selected.insert(id) {
            self.ordered.push(id);
        }
    }
}

fn condition_matches(condition: &Condition, input: &ResolutionInput) -> bool {
    match condition {
        Condition::ReadOnlyOrNoExec => {
            input.grant.read_only
                || (!input.grant.allow_exec && !input.grant.core_preserve_exec_schema)
        }
        Condition::PolicyEnabled(key) => input.active_policies.contains(key),
        Condition::HostServiceAvailable(service) => input.services.contains(service),
        Condition::LevelAtLeast(level) => input.effective_level >= *level,
    }
}

fn active(plugin: &Plugin, input: &ResolutionInput) -> bool {
    match &plugin.activation {
        Activation::Always | Activation::WhenSelected | Activation::AfterHarness => true,
        Activation::WhenPolicy(key) => input.active_policies.contains(key),
        Activation::WhenHostService(service) => input.services.contains(service),
        Activation::WhenLevelAtLeast(level) => input.effective_level >= *level,
        Activation::WhenRegistered(LoadCondition::BrowserToolAbsent) => input.services.contains("browser"),
        Activation::WhenRegistered(_) => true,
    }
}

fn projected_active(condition: LoadCondition, input: &ResolutionInput) -> bool {
    match condition {
        LoadCondition::GuidanceEnabled => input.active_policies.contains("guidance"),
        LoadCondition::TakeNotesRegistered => input.services.contains("steer"),
        LoadCondition::BrowserToolAbsent => input.services.contains("browser_run_unregistered"),
        LoadCondition::NativeGoalEnvelope => input.services.contains("goal"),
    }
}

fn automatically_active(plugin: &Plugin, input: &ResolutionInput) -> bool {
    // A broker service is a prerequisite for loading the broker extension.
    plugin.requires_features.is_subset(&input.features)
        && match plugin.activation {
            Activation::WhenSelected => false,
            Activation::AfterHarness => input.services.contains(&plugin.id),
            Activation::WhenHostService(_) if plugin.id == "broker" => false,
            _ => active(plugin, input),
        }
}

fn get_plugin<'a>(plugins: &BTreeMap<&str, &'a Plugin>, id: &str) -> ResolutionResult<&'a Plugin> {
    plugins
        .get(id)
        .copied()
        .ok_or_else(|| ResolutionError::UnknownPlugin(id.into()))
}

type DependencyParents<'a> = BTreeMap<&'a str, Option<&'a str>>;

fn dependency_closure<'a>(
    plugins: &BTreeMap<&str, &'a Plugin>,
    roots: Vec<&'a str>,
) -> ResolutionResult<(Vec<&'a Plugin>, DependencyParents<'a>)> {
    let mut pending: Vec<_> = roots.into_iter().rev().map(|id| (id, None)).collect();
    let mut closed = Vec::new();
    let mut parents = BTreeMap::new();
    while let Some((id, parent)) = pending.pop() {
        if parents.contains_key(id) {
            continue;
        }
        let plugin = get_plugin(plugins, id)?;
        parents.insert(id, parent);
        closed.push(plugin);
        pending.extend(
            plugin
                .dependencies
                .iter()
                .rev()
                .map(|dep| (dep.as_str(), Some(id))),
        );
    }
    Ok((closed, parents))
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
enum LoadStage {
    Core,
    Model,
    BudgetGuidance,
    Verify,
    Tools,
    SkillHistory,
    Extension,
    Boost,
    Steer,
    AppendSystemPrompt,
    AskPolicy,
    Locked,
    External,
    Browser,
    OperatorFlow,
    Live,
    AfterHarness,
}

fn load_records(plugin: &Plugin) -> impl Iterator<Item = &str> {
    // These loader actions have recorded labels and no Lua source of their own.
    let record = (plugin.origin == Origin::Builtin
        && plugin.modules.is_empty()
        && matches!(plugin.id.as_str(), "append_system_prompt" | "operator-flow"))
        .then_some(plugin.id.as_str());
    plugin.modules.iter()
        .filter(|module| plugin.origin != Origin::Builtin || module.name != "mcp_skill_history")
        .map(|module| module.name.as_str()).chain(record)
}

fn load_actions(plugin: &Plugin) -> impl Iterator<Item = LoadAction> {
    let overlay = if plugin.origin == Origin::Builtin && plugin.modules.is_empty() {
        match plugin.id.as_str() {
            "append_system_prompt" => Some(LoadAction::AppendSystemPrompt),
            "operator-flow" => Some(LoadAction::OperatorFlow),
            "todo" => Some(LoadAction::UnknownBuiltinExtension),
            _ => None,
        }
    } else {
        None
    };
    plugin.modules.iter().cloned().map(|module| {
        if plugin.origin != Origin::Builtin {
            return LoadAction::Declared(module);
        }
        if plugin.activation == Activation::WhenRegistered(LoadCondition::NativeGoalEnvelope) {
            return LoadAction::NativeGoal(module);
        }
        match module.name.as_str() {
            "mcp_skill_history" => LoadAction::SkillHistory(module),
            "recipe:ask_when_needed" => LoadAction::AskPolicy(module),
            "recipe:browser" => LoadAction::BrowserRecipe(module),
            "live" => LoadAction::Live(module),
            _ => LoadAction::Builtin(module),
        }
    }).chain(overlay)
}

fn load_stage(plugin: &Plugin) -> LoadStage {
    use LoadStage::*;
    match plugin.origin {
        Origin::Builtin => {}
        Origin::LockedGitPlugin { .. } => return Locked,
        _ => return External,
    }
    if plugin.activation == Activation::WhenRegistered(LoadCondition::NativeGoalEnvelope) {
        return AfterHarness;
    }
    if plugin.activation == Activation::AfterHarness {
        return if plugin.modules.iter().any(|module| module.name == "live") {
            Live
        } else {
            AfterHarness
        };
    }
    match plugin.id.as_str() {
        "mcp_skill_history" => return SkillHistory,
        _ => {}
    }

    // Module names use the loader's recorded labels. Ordinary extension modules
    // share a stage so their tie-breaker follows selection order.
    load_records(plugin)
        .map(|name| match name {
            "core" => Core,
            "model" => Model,
            "budget_guidance" => BudgetGuidance,
            "verify" => Verify,
            "tools" | "source_gate" | "coding_tools" => Tools,
            "boost" => Boost,
            "steer" => Steer,
            "append_system_prompt" => AppendSystemPrompt,
            "recipe:ask_when_needed" => AskPolicy,
            "recipe:browser" => Browser,
            "operator-flow" => OperatorFlow,
            _ => Extension,
        })
        .min()
        .unwrap_or(Extension)
}

fn load_order<'a>(plugins: &[&'a Plugin]) -> ResolutionResult<Vec<&'a Plugin>> {
    let positions: BTreeMap<_, _> = plugins
        .iter()
        .enumerate()
        .map(|(i, plugin)| (plugin.id.as_str(), i))
        .collect();
    let stages: Vec<_> = plugins.iter().map(|plugin| load_stage(plugin)).collect();
    let mut prerequisites = vec![BTreeSet::new(); plugins.len()];
    let mut dependants = vec![Vec::new(); plugins.len()];
    for (index, plugin) in plugins.iter().enumerate() {
        for id in plugin.dependencies.iter().chain(&plugin.after) {
            let Some(&before) = positions.get(id.as_str()) else {
                continue;
            };
            if stages[before] > stages[index] {
                // This edge contradicts the fixed stage order.
                return Err(ResolutionError::DependencyCycle(vec![
                    plugin.id.clone(),
                    id.clone(),
                    plugin.id.clone(),
                ]));
            }
            if prerequisites[index].insert(before) {
                dependants[before].push(index);
            }
        }
    }

    let mut ready: BTreeSet<_> = prerequisites
        .iter()
        .enumerate()
        .filter(|(_, edges)| edges.is_empty())
        .map(|(i, _)| (stages[i], i))
        .collect();
    let mut ordered = Vec::with_capacity(plugins.len());
    while let Some((_, index)) = ready.pop_first() {
        ordered.push(plugins[index]);
        for &after in &dependants[index] {
            prerequisites[after].remove(&index);
            if prerequisites[after].is_empty() {
                ready.insert((stages[after], after));
            }
        }
    }

    if let Some(mut index) = prerequisites.iter().position(|edges| !edges.is_empty()) {
        let mut path = Vec::new();
        let mut seen = BTreeMap::new();
        loop {
            if let Some(start) = seen.insert(index, path.len()) {
                let mut cycle = path.split_off(start);
                cycle.push(plugins[index].id.clone());
                return Err(ResolutionError::DependencyCycle(cycle));
            }
            path.push(plugins[index].id.clone());
            index = *prerequisites[index]
                .first()
                .expect("only unresolved prerequisites remain");
        }
    }
    Ok(ordered)
}

#[allow(dead_code)]
pub(crate) fn evaluate_mcp_disclosure(
    policy: DisclosurePolicy,
    budget: PluginBudgetLimit,
    tool_count: usize,
    eager_tool_bytes: usize,
    resources: bool,
) -> ResolutionResult<McpDisclosure> {
    if tool_count == 0 {
        return Ok(if resources { McpDisclosure::ResourcesOnly } else { McpDisclosure::Inactive });
    }
    let eager = match policy {
        DisclosurePolicy::Adaptive(threshold) => {
            tool_count <= threshold.max_eager_tools && eager_tool_bytes <= threshold.max_eager_tool_bytes
        }
        DisclosurePolicy::Mode(mode) => mode == DisclosureMode::Eager,
    };
    if !eager {
        return Ok(McpDisclosure::Deferred);
    }
    let (resource_count, resource_bytes) = if resources { (2, 573) } else { (0, 0) };
    check_budget(
        Some("mcp_servers"),
        [
            (BudgetMetric::EagerTools, budget.max_eager_tools, tool_count + resource_count),
            (BudgetMetric::EagerToolBytes, budget.max_eager_tool_bytes, eager_tool_bytes + resource_bytes),
        ],
    )?;
    Ok(McpDisclosure::Eager)
}

#[allow(dead_code)]
pub fn verify_budgets(plan: &SessionPlan, measured: &MeasuredBudgets) -> ResolutionResult<()> {
    use BudgetMetric::{EagerToolBytes, EagerTools, PinBytes, PromptBytes};

    for (plugin, usage) in &measured.per_plugin {
        let limit = plan
            .budget
            .per_plugin_limits
            .get(plugin)
            .ok_or_else(|| ResolutionError::UnknownPlugin(plugin.clone()))?;
        check_budget(
            Some(plugin),
            [
                (EagerTools, limit.max_eager_tools, usage.eager_tools),
                (
                    EagerToolBytes,
                    limit.max_eager_tool_bytes,
                    usage.eager_tool_bytes,
                ),
                (PromptBytes, limit.max_prompt_bytes, usage.prompt_bytes),
                (PinBytes, limit.max_pin_bytes, usage.pin_bytes),
            ],
        )?;
    }

    let limit = plan.budget.ceilings;
    let usage = measured.request;
    check_budget(
        None,
        [
            (EagerTools, limit.max_eager_tools, usage.eager_tools),
            (
                EagerToolBytes,
                limit.max_eager_tool_bytes,
                usage.eager_tool_bytes,
            ),
            (
                PromptBytes,
                limit.max_system_prompt_bytes,
                usage.prompt_bytes,
            ),
        ],
    )
}

fn check_budget(
    plugin: Option<&str>,
    metrics: impl IntoIterator<Item = (BudgetMetric, usize, usize)>,
) -> ResolutionResult<()> {
    for (metric, limit, actual) in metrics {
        if actual > limit {
            return Err(ResolutionError::BudgetExceeded {
                plugin: plugin.map(str::to_owned),
                metric,
                limit,
                actual,
            });
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::config::Access;
    use crate::forms::{
        Activation, BudgetMetric, BudgetUsage, CanonicalId, Condition, Contribution,
        ContributionKind, DisclosureMode, Feature, GrantSummary, ModuleRef, ModuleSource,
        OperationKind, Origin, PluginBudgetLimit, PluginKind, PluginSelector, RequestCeiling,
    };

    fn profile(name: &str) -> Profile {
        Profile {
            surfaces: Vec::new(),
            extension_tier: None,
            module_selectors: Default::default(),
            name: name.into(),
            extends: None,
            selectors: Vec::new(),
            conditional_defaults: Vec::new(),
            disclosure: Default::default(),
            overrides: Default::default(),
            ceilings: RequestCeiling {
                max_eager_tools: 2,
                max_eager_tool_bytes: 24,
                max_system_prompt_bytes: 16,
            },
        }
    }

    fn input(selectors: Vec<PluginSelector>) -> ResolutionInput {
        ResolutionInput {
            mcp_disclosure_override: None,
            profile_name: "test".into(),
            selectors,
            features: Default::default(),
            grant: GrantSummary {
                access: Access::Hermetic,
                allowed_ops: Default::default(),
                allowed_plugins: None,
                read_only: false,
                allow_exec: true,
                core_preserve_exec_schema: false,
            },
            task_mode: false,
            standard_tools_explicit: false,
            services: Default::default(),
            effective_level: 0,
            active_policies: Default::default(),
            verified_external_plugins: Vec::new(),
            approvals: Vec::new(),
        }
    }

    fn plugin(id: &str, dependencies: &[&str]) -> Plugin {
        Plugin {
            id: id.into(),
            version: "1".into(),
            kind: PluginKind::Adds,
            origin: Origin::Builtin,
            modules: vec![ModuleRef {
                name: id.into(),
                source: ModuleSource::Builtin(""),
            }],
            requires_features: Default::default(),
            required_ops: Default::default(),
            dependencies: ids(dependencies),
            after: Vec::new(),
            conflicts: Vec::new(),
            contributions: Vec::new(),
            budget: PluginBudgetLimit {
                max_eager_tools: 1,
                max_eager_tool_bytes: 12,
                max_prompt_bytes: 8,
                max_pin_bytes: 4,
            },
            activation: Activation::WhenSelected,
        }
    }

    fn ids(names: &[&str]) -> Vec<String> {
        names.iter().map(|name| (*name).to_owned()).collect()
    }

    fn selected(names: &[&str]) -> ResolutionInput {
        input(vec![PluginSelector::Absolute(ids(names))])
    }

    fn tool(id: &str, name: &str) -> Contribution {
        Contribution {
            kind: ContributionKind::Tool,
            id: CanonicalId(id.into()),
            public_name: name.into(),
            disclosure: DisclosureMode::Eager,
            schema_bytes: Some(12),
        }
    }

    #[test]
    fn conflicts_include_transitive_dependencies() {
        let mut b = plugin("b", &[]);
        b.conflicts = ids(&["c"]);
        let registry = [
            plugin("a", &["middle"]),
            plugin("middle", &["b"]),
            b,
            plugin("c", &[]),
        ];
        assert_eq!(
            resolve(&selected(&["a", "c"]), &registry, &[profile("test")]),
            Err(ResolutionError::Conflict {
                a: "b".into(),
                b: "c".into()
            })
        );
    }

    #[test]
    fn excluded_dependency_reports_the_chain() {
        let registry = [plugin("a", &["b"]), plugin("b", &["c"]), plugin("c", &[])];
        let mut input = selected(&["a"]);
        input.selectors.push(PluginSelector::Remove("c".into()));
        assert_eq!(
            resolve(&input, &registry, &[profile("test")]),
            Err(ResolutionError::ExcludedDependency {
                excluded: "c".into(),
                chain: ids(&["a", "b", "c"]),
            })
        );
        input.selectors.push(PluginSelector::Add("c".into()));
        let (plan, _) = resolve(&input, &registry, &[profile("test")]).unwrap();
        assert_eq!(plan.ordered_modules, ["c", "b", "a"]);
    }

    #[test]
    fn task_mode_excludes_legacy_task_restrictions_through_dependencies() {
        for excluded in ["memory", "skills"] {
            let registry = [plugin("a", &[excluded]), plugin(excluded, &[])];
            let mut input = selected(&["a"]);
            input.task_mode = true;
            assert_eq!(
                resolve(&input, &registry, &[profile("test")]),
                Err(ResolutionError::ExcludedDependency {
                    excluded: excluded.into(),
                    chain: ids(&["a", excluded]),
                })
            );
        }
    }

    #[test]
    fn detects_cycles_across_dependency_and_after_edges() {
        let mut c = plugin("c", &[]);
        c.after = ids(&["a"]);
        let registry = [plugin("a", &["b"]), plugin("b", &["c"]), c];
        let error = resolve(&selected(&["a"]), &registry, &[profile("test")]).unwrap_err();
        let ResolutionError::DependencyCycle(chain) = error else {
            panic!("{error:?}")
        };
        assert_eq!(chain.first(), chain.last());
        assert_eq!(
            chain[..chain.len() - 1]
                .iter()
                .cloned()
                .collect::<std::collections::BTreeSet<_>>(),
            ids(&["a", "b", "c"]).into_iter().collect()
        );
    }

    #[test]
    fn rejects_duplicate_public_tools_with_distinct_canonical_ids() {
        let mut a = plugin("a", &[]);
        a.contributions.push(tool("a:inspect", "inspect"));
        let mut b = plugin("b", &[]);
        b.contributions.push(tool("b:inspect", "inspect"));
        assert_eq!(
            resolve(&selected(&["a", "b"]), &[a, b], &[profile("test")]),
            Err(ResolutionError::DuplicateContribution {
                kind: ContributionKind::Tool,
                name: "inspect".into(),
                first: "a".into(),
                second: "b".into(),
            })
        );
    }

    #[test]
    fn inherits_profiles_and_folds_ordered_selectors() {
        let registry = ["a", "b", "c", "d"].map(|name| plugin(name, &[]));
        let mut base = profile("base");
        base.selectors = vec![PluginSelector::Absolute(ids(&["a", "b"]))];
        let mut leaf = profile("test");
        leaf.extends = Some("base".into());
        leaf.selectors.push(PluginSelector::Add("c".into()));
        leaf.conditional_defaults
            .push((Condition::ReadOnlyOrNoExec, ids(&["d"])));
        let profiles = [leaf, base];
        let mut input = input(vec![
            PluginSelector::Remove("b".into()),
            PluginSelector::Add("b".into()),
        ]);
        input.grant.allow_exec = false;
        let (plan, _) = resolve(&input, &registry, &profiles).unwrap();
        assert_eq!(plan.ordered_modules, ["a", "c", "d", "b"]);
        input.grant.core_preserve_exec_schema = true;
        let (plan, _) = resolve(&input, &registry, &profiles).unwrap();
        assert_eq!(plan.ordered_modules, ["a", "c", "b"]);
        input
            .selectors
            .push(PluginSelector::Absolute(ids(&["b", "a"])));
        let (plan, _) = resolve(&input, &registry, &profiles).unwrap();
        assert_eq!(plan.ordered_modules, ["b", "a"]);
        input
            .selectors
            .extend([PluginSelector::ResetNone, PluginSelector::Add("c".into())]);
        let (plan, _) = resolve(&input, &registry, &profiles).unwrap();
        assert_eq!(plan.ordered_modules, ["c"]);
    }

    #[test]
    fn rejects_inheritance_cycles() {
        let mut base = profile("base");
        base.extends = Some("test".into());
        let mut leaf = profile("test");
        leaf.extends = Some("base".into());
        assert_eq!(
            resolve(&selected(&[]), &[], &[base, leaf]),
            Err(ResolutionError::ProfileCycle(ids(&[
                "test", "base", "test"
            ])))
        );
    }

    #[test]
    fn places_active_modules_in_loader_order() {
        let mut registry = [
            ("live", Activation::AfterHarness),
            ("tools", Activation::Always),
            ("boost", Activation::WhenLevelAtLeast(1)),
            ("a", Activation::WhenSelected),
            ("verify", Activation::WhenSelected),
            ("b", Activation::WhenSelected),
            ("steer", Activation::WhenHostService("notes".into())),
            ("budget_guidance", Activation::WhenPolicy("guidance".into())),
            ("model", Activation::Always),
            ("core", Activation::Always),
            (
                "broker",
                Activation::WhenHostService("broker-service".into()),
            ),
        ]
        .map(|(name, activation)| Plugin {
            activation,
            ..plugin(name, &[])
        });
        registry[3].after = ids(&["unused"]);
        let mut input = selected(&["live", "b", "verify", "a", "broker"]);
        let (plan, _) = resolve(&input, &registry, &[profile("test")]).unwrap();
        assert_eq!(
            plan.ordered_modules,
            ["core", "model", "verify", "tools", "b", "a", "live"]
        );
        input.active_policies.insert("guidance".into());
        input.services.extend(ids(&["notes", "broker-service"]));
        input.effective_level = 1;
        let (plan, _) = resolve(&input, &registry, &[profile("test")]).unwrap();
        assert_eq!(
            plan.ordered_modules,
            [
                "core",
                "model",
                "budget_guidance",
                "verify",
                "tools",
                "b",
                "a",
                "broker",
                "boost",
                "steer",
                "live",
            ]
        );
        input
            .selectors
            .push(PluginSelector::Remove("broker".into()));
        let (plan, _) = resolve(&input, &registry, &[profile("test")]).unwrap();
        assert!(!plan.plugins.contains(&"broker".into()));
    }

    #[test]
    fn keeps_external_load_order_between_legacy_overlays() {
        let append = Plugin {
            activation: Activation::WhenHostService("append".into()),
            ..plugin("append_system_prompt", &[])
        };
        let browser = Plugin {
            activation: Activation::WhenHostService("browser".into()),
            ..plugin("recipe:browser", &[])
        };
        let flow = Plugin {
            activation: Activation::WhenHostService("flow".into()),
            ..plugin("operator-flow", &[])
        };
        let explicit = |path: &str| Plugin {
            origin: Origin::ExplicitCliPlugin { path: path.into() },
            ..plugin(&format!("plugin:{path}"), &[])
        };
        let locked = Plugin {
            origin: Origin::LockedGitPlugin {
                repo: "repo".into(),
                commit: "commit".into(),
            },
            ..plugin("locked:lint", &[])
        };
        let mut input = selected(&["goal", "live"]);
        input.services.extend(ids(&["append", "browser", "flow"]));
        input.verified_external_plugins = vec![explicit("z.lua"), locked, explicit("a.lua")];
        let registry = [
            append,
            browser,
            flow,
            Plugin {
                activation: Activation::AfterHarness,
                ..plugin("goal", &[])
            },
            Plugin {
                activation: Activation::AfterHarness,
                ..plugin("live", &[])
            },
        ];
        let (plan, _) = resolve(&input, &registry, &[profile("test")]).unwrap();
        assert_eq!(
            plan.ordered_modules,
            [
                "append_system_prompt",
                "locked:lint",
                "plugin:z.lua",
                "plugin:a.lua",
                "recipe:browser",
                "operator-flow",
                "live",
                "goal",
            ]
        );
    }

    #[test]
    fn only_policy_plugins_can_replace_public_commands() {
        let mut a = plugin("a", &[]);
        let mut b = plugin("b", &[]);
        for candidate in [&mut a, &mut b] {
            candidate.contributions.push(Contribution {
                kind: ContributionKind::Command,
                ..tool(&format!("{}:review", candidate.id), "review")
            });
        }
        let input = selected(&["a", "b"]);
        let profiles = [profile("test")];
        assert_eq!(
            resolve(&input, &[a.clone(), b.clone()], &profiles),
            Err(ResolutionError::PolicyKindRequired {
                plugin: "b".into(),
                target: "review".into()
            })
        );
        b.kind = PluginKind::Policy;
        let (_, catalogue) = resolve(&input, &[a, b], &profiles).unwrap();
        assert_eq!(
            catalogue.contributions.keys().cloned().collect::<Vec<_>>(),
            [CanonicalId("b:review".into())]
        );
    }

    #[test]
    fn rejects_missing_feature_and_authority_after_closure() {
        let a = plugin("a", &["b"]);
        let mut b = plugin("b", &[]);
        b.requires_features.insert(Feature::Http);
        b.required_ops.insert(OperationKind::NetHttpsFetch);
        let registry = [a, b];
        let mut input = selected(&["a"]);
        assert_eq!(
            resolve(&input, &registry, &[profile("test")]),
            Err(ResolutionError::FeaturesUnavailable {
                plugin: "b".into(),
                missing: [Feature::Http].into()
            })
        );
        input.features.insert(Feature::Http);
        assert_eq!(
            resolve(&input, &registry, &[profile("test")]),
            Err(ResolutionError::AuthorityDenied {
                plugin: "b".into(),
                missing_op: Some(OperationKind::NetHttpsFetch)
            })
        );
        input.grant.allowed_ops.insert(OperationKind::NetHttpsFetch);
        input.grant.allowed_plugins = Some(["a".into()].into());
        assert_eq!(
            resolve(&input, &registry, &[profile("test")]),
            Err(ResolutionError::AuthorityDenied {
                plugin: "b".into(),
                missing_op: None
            })
        );
    }

    #[test]
    fn adaptive_disclosure_thresholds_and_explicit_overrides() {
        use super::super::builtin::{MCP_BUDGET, MCP_DISCLOSURE};
        use super::super::{DisclosurePolicy, McpDisclosure};
        let evaluate = |policy, tools, bytes, resources| {
            evaluate_mcp_disclosure(policy, MCP_BUDGET, tools, bytes, resources)
        };
        for (tools, bytes, resources, expected) in [
            (0, 0, false, McpDisclosure::Inactive),
            (0, 0, true, McpDisclosure::ResourcesOnly),
            (10, 3072, true, McpDisclosure::Eager),
            (11, 2000, false, McpDisclosure::Deferred),
            (4, 3073, false, McpDisclosure::Deferred),
        ] {
            assert_eq!(evaluate(MCP_DISCLOSURE, tools, bytes, resources), Ok(expected));
        }
        let eager = DisclosurePolicy::Mode(DisclosureMode::Eager);
        assert_eq!(evaluate(eager, 11, 2000, false), Ok(McpDisclosure::Eager));
        assert!(evaluate(eager, 13, 2000, false).is_err());
        assert!(evaluate(eager, 4, 3073, true).is_err());
        let deferred = DisclosurePolicy::Mode(DisclosureMode::Deferred);
        assert_eq!(evaluate(deferred, 1, 200, false), Ok(McpDisclosure::Deferred));
    }

    #[test]
    fn derives_disclosure_and_verifies_only_measured_budgets() {
        let mut a = plugin("a", &[]);
        a.contributions.push(tool("a:inspect", "inspect"));
        let mut b = plugin("b", &[]);
        b.contributions.push(tool("b:work", "work"));
        b.contributions.push(Contribution {
            kind: ContributionKind::Prompt,
            id: CanonicalId("b:prompt".into()),
            public_name: "prompt".into(),
            disclosure: DisclosureMode::Eager,
            schema_bytes: None,
        });
        let mut profile = profile("test");
        profile
            .disclosure
            .insert("a".into(), DisclosurePolicy::Mode(DisclosureMode::Deferred));
        let (plan, catalogue) = resolve(&selected(&["a", "b"]), &[a, b], &[profile]).unwrap();
        assert_eq!(plan.eager_tools, [CanonicalId("b:work".into())]);
        assert_eq!(plan.prompt_ids, [CanonicalId("b:prompt".into())]);
        assert_eq!(
            catalogue.contributions[&CanonicalId("a:inspect".into())]
                .1
                .disclosure,
            DisclosureMode::Deferred
        );
        let mut measured = MeasuredBudgets {
            per_plugin: [(
                "b".into(),
                BudgetUsage {
                    eager_tools: 1,
                    eager_tool_bytes: 12,
                    prompt_bytes: 8,
                    pin_bytes: 4,
                },
            )]
            .into(),
            request: BudgetUsage {
                eager_tools: 2,
                eager_tool_bytes: 24,
                prompt_bytes: 16,
                pin_bytes: 4,
            },
        };
        assert_eq!(verify_budgets(&plan, &measured), Ok(()));
        measured.request.eager_tool_bytes += 1;
        assert_eq!(
            verify_budgets(&plan, &measured),
            Err(ResolutionError::BudgetExceeded {
                plugin: None,
                metric: BudgetMetric::EagerToolBytes,
                limit: 24,
                actual: 25
            })
        );
        measured.per_plugin.get_mut("b").unwrap().pin_bytes += 1;
        assert_eq!(
            verify_budgets(&plan, &measured),
            Err(ResolutionError::BudgetExceeded {
                plugin: Some("b".into()),
                metric: BudgetMetric::PinBytes,
                limit: 4,
                actual: 5
            })
        );
    }
}
