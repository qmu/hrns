//! Inventory of embedded turn-harness sources and isolated Lua states.

use super::{
    Activation::{self, *},
    AdaptiveThreshold, CanonicalId, DisclosurePolicy,
    Condition::{PolicyEnabled, ReadOnlyOrNoExec},
    Contribution,
    ContributionKind::{self, *},
    DisclosureMode::{Deferred, Eager, ManualOnly},
    Feature,
    LoadCondition, ModuleRef, ModuleSource,
    Origin, Plugin, PluginBudgetLimit,
    PluginKind::{self, Adds, Policy as PolicyPlugin},
    PluginSelector, Profile, RequestCeiling,
};
#[cfg(test)]
use super::AuxiliaryVm;

const ANY_BUILD: &[Feature] = &[];
#[cfg(any(feature = "standard", test))]
const STANDARD_BUILD: &[Feature] = &[Feature::Standard];
#[cfg(any(feature = "full", test))]
const FULL_BUILD: &[Feature] = &[Feature::Standard, Feature::Full];

pub(crate) const MCP_DISCLOSURE: DisclosurePolicy = DisclosurePolicy::Adaptive(AdaptiveThreshold {
    max_eager_tools: 10,
    max_eager_tool_bytes: 3_072,
    max_summary_prompt_bytes: 1_024,
});

pub(crate) const MCP_BUDGET: PluginBudgetLimit = PluginBudgetLimit {
    max_eager_tools: 12,
    max_eager_tool_bytes: 3_645,
    max_prompt_bytes: 1_024,
    max_pin_bytes: 2_048,
};

#[cfg(feature = "full")]
pub(crate) fn mcp_disclosure_policy(mode: Option<&str>) -> DisclosurePolicy {
    match mode {
        Some("eager") => DisclosurePolicy::Mode(Eager),
        Some("deferred") => DisclosurePolicy::Mode(Deferred),
        _ => MCP_DISCLOSURE,
    }
}

macro_rules! lua {
    ($name:literal) => {
        embedded($name, include_str!(concat!("../../lua/", $name, ".lua")))
    };
}

fn embedded(name: &str, source: &'static str) -> ModuleRef {
    ModuleRef { name: name.into(), source: ModuleSource::Builtin(source) }
}

fn plugin(
    module: ModuleRef,
    features: &[Feature],
    activation: Activation,
    kind: PluginKind,
    declarations: &[(ContributionKind, &[&str])],
) -> Plugin {
    let id = module.name.strip_prefix("recipe:").unwrap_or(&module.name).to_owned();
    inventory_entry(id, vec![module], features, activation, kind, declarations)
}

fn inventory_entry(
    id: String,
    modules: Vec<ModuleRef>,
    features: &[Feature],
    activation: Activation,
    kind: PluginKind,
    declarations: &[(ContributionKind, &[&str])],
) -> Plugin {
    let owner = id.as_str();
    let contributions = declarations
        .iter()
        .flat_map(|&(kind, names)| {
            names.iter().map(move |name| {
                let kind_id = match kind {
                    Tool => "tool",
                    Prompt => "prompt",
                    Hook => "hook",
                    Command => "command",
                    View => "view",
                    Policy => "policy",
                };
                Contribution {
                    kind,
                    id: CanonicalId(format!("builtin:{owner}:{kind_id}:{name}")),
                    public_name: (*name).into(),
                    disclosure: match kind {
                        Tool | Prompt => Eager,
                        Hook | Command | View | Policy => ManualOnly,
                    },
                    schema_bytes: None,
                }
            })
        })
        .collect();
    Plugin {
        id,
        version: env!("CARGO_PKG_VERSION").into(),
        kind,
        origin: Origin::Builtin,
        modules,
        requires_features: features.iter().copied().collect(),
        // Loading a selected source does not imply that all its conditional
        // tools exist or that the caller may execute them.
        required_ops: Default::default(),
        dependencies: Vec::new(),
        after: Vec::new(),
        conflicts: Vec::new(),
        contributions,
        // Phase 1 inventories the legacy loader, which has no per-plugin byte caps.
        budget: PluginBudgetLimit {
            max_eager_tools: usize::MAX,
            max_eager_tool_bytes: usize::MAX,
            max_prompt_bytes: usize::MAX,
            max_pin_bytes: usize::MAX,
        },
        activation,
    }
}

#[cfg(any(feature = "standard", test))]
fn selected(
    module: ModuleRef,
    features: &[Feature],
    kind: PluginKind,
    declarations: &[(ContributionKind, &[&str])],
) -> Plugin {
    plugin(module, features, WhenSelected, kind, declarations)
}

pub fn builtin_plugins() -> Vec<Plugin> {
    let mut plugins = vec![
        // Fixed harness prefix before the selected extensions.
        plugin(
            lua!("core"),
            ANY_BUILD,
            Always,
            PolicyPlugin,
            &[(Prompt, &["system_prompt"]), (Policy, &["core"])],
        ),
        plugin(
            lua!("model"),
            ANY_BUILD,
            Always,
            PolicyPlugin,
            &[(Hook, &["run_start"]), (Policy, &["model"])],
        ),
        plugin(
            lua!("budget_guidance"),
            ANY_BUILD,
            WhenRegistered(LoadCondition::GuidanceEnabled),
            PolicyPlugin,
            &[(Policy, &["with_budget"])],
        ),
        #[cfg(any(feature = "standard", test))]
        selected(
            lua!("verify"),
            STANDARD_BUILD,
            PolicyPlugin,
            &[(Hook, &["run_start", "tool_end", "before_finish", "before_request"])],
        ),
        plugin(
            lua!("tools"),
            ANY_BUILD,
            Always,
            Adds,
            &[
                (
                    Tool,
                    &[
                        "read",
                        "write",
                        "edit",
                        "exec",
                        "result_read",
                        "finish",
                        "try_extension",
                    ],
                ),
                (Hook, &["before_finish", "before_request"]),
            ],
        ),
        #[cfg(any(feature = "standard", test))]
        selected(
            lua!("source_gate"),
            STANDARD_BUILD,
            PolicyPlugin,
            &[(Hook, &["tool_end", "before_finish"])],
        ),
        #[cfg(any(feature = "standard", test))]
        selected(
            lua!("coding_tools"),
            STANDARD_BUILD,
            Adds,
            &[(Tool, &["source_receipt", "lua_syntax", "lua_syntax_many", "edit_many"])],
        ),
        plugin(lua!("mcp_skill_history"), ANY_BUILD, Always, PolicyPlugin, &[]),
        #[cfg(any(feature = "standard", test))]
        selected(
            lua!("memory"),
            STANDARD_BUILD,
            Adds,
            &[
                (Tool, &["memory_get", "memory_put", "history_read", "history_map", "history_search"]),
                (Prompt, &["memory"]),
                (Hook, &["before_request"]),
                (View, &["memory"]),
            ],
        ),
        #[cfg(any(feature = "standard", test))]
        selected(lua!("compaction"), STANDARD_BUILD, PolicyPlugin, &[(Policy, &["auto_compact", "compact"])]),
        #[cfg(any(feature = "standard", test))]
        selected(
            lua!("subagent"),
            STANDARD_BUILD,
            Adds,
            &[
                (Tool, &["delegate", "subagents", "fan", "delegate_docker", "subagent"]),
                (Prompt, &["subagent"]),
            ],
        ),
        #[cfg(any(feature = "standard", test))]
        selected(
            lua!("standard"),
            STANDARD_BUILD,
            Adds,
            &[
                (
                    Tool,
                    &[
                        "check_candidate",
                        "list",
                        "inspect_project",
                        "find_paths",
                        "search",
                        "search_many",
                        "skill_load",
                        "git_diff",
                    ],
                ),
                (Prompt, &["standard"]),
            ],
        ),
        // Selection here is effective selection: runtime additionally screens
        // skills via Args::skills_enabled before it loads the source.
        #[cfg(any(feature = "standard", test))]
        selected(
            lua!("skills"),
            STANDARD_BUILD,
            PolicyPlugin,
            &[
                (Tool, &["activate_skill"]),
                (Prompt, &["skills"]),
                (Hook, &["turn_start", "user"]),
                (View, &["skills"]),
                (Policy, &["skills"]),
            ],
        ),
        #[cfg(any(feature = "standard", test))]
        selected(
            lua!("workflow"),
            STANDARD_BUILD,
            PolicyPlugin,
            &[
                (Tool, &["plan", "tool_discover"]),
                (Prompt, &["workflow"]),
                (
                    Hook,
                    &["tool_end", "before_request", "before_finish", "before_save", "run_start", "assistant"],
                ),
                (View, &["plan"]),
                (Policy, &["return_tools", "work_progress_feedback", "inspection_feedback"]),
            ],
        ),
        #[cfg(any(feature = "standard", test))]
        selected(lua!("parent_artifacts"), STANDARD_BUILD, Adds, &[(Tool, &["artifact_read"])]),
        #[cfg(any(feature = "standard", test))]
        selected(
            lua!("project"),
            STANDARD_BUILD,
            PolicyPlugin,
            &[
                (Command, &["init", "review"]),
                (Hook, &["before_request"]),
                (Policy, &["project_instructions"]),
            ],
        ),
        #[cfg(any(feature = "standard", test))]
        selected(lua!("patch"), STANDARD_BUILD, Adds, &[(Tool, &["apply_patch"]), (Prompt, &["patch"])]),
        #[cfg(any(feature = "standard", test))]
        selected(
            lua!("tool_routing"),
            STANDARD_BUILD,
            Adds,
            &[(Tool, &["tool_lookup", "tool_call"]), (Policy, &["register_tool_router"])],
        ),
        #[cfg(any(feature = "full", test))]
        selected(
            lua!("resources"),
            FULL_BUILD,
            PolicyPlugin,
            &[(Hook, &["before_request", "after_response", "on_length"]), (Policy, &["resources"])],
        ),
        #[cfg(any(feature = "full", test))]
        selected(lua!("decide"), FULL_BUILD, Adds, &[(Policy, &["decide", "clef"])]),
        #[cfg(any(feature = "full", test))]
        selected(
            lua!("flow"),
            FULL_BUILD,
            PolicyPlugin,
            &[
                (Hook, &["before_request", "before_tool", "assistant", "tool_end"]),
                (View, &["flow"]),
                (Policy, &["flow"]),
            ],
        ),
        #[cfg(any(feature = "full", test))]
        selected(lua!("fleet"), FULL_BUILD, Adds, &[(Tool, &["deploy_harness"])]),
        // A service gate on a selected extension, unlike automatic steer/browser.
        #[cfg(any(feature = "full", test))]
        plugin(
            embedded("broker", include_str!("../../recipes/broker_http.lua")),
            FULL_BUILD,
            WhenHostService("broker".into()),
            Adds,
            &[(Tool, &["broker_authenticate", "broker_actions", "broker_http"])],
        ),
        #[cfg(any(feature = "full", test))]
        selected(
            lua!("builder"),
            FULL_BUILD,
            Adds,
            &[
                (
                    Tool,
                    &[
                        "deployment_status",
                        "initialize_deployment_client",
                        "deployment_client_status",
                        "initialize_deployment_authority",
                        "deployment_authority_status",
                        "reconcile_harness",
                        "resume_harness",
                        "build_harness",
                        "revise_harness",
                        "repair_pipeline_step",
                        "prepare_repaired_pipeline",
                        "run_pipeline_with_repair",
                        "queue_repair_chain",
                        "queue_harness",
                    ],
                ),
                (Hook, &["before_request"]),
                (View, &["harness_round", "harness_deployment"]),
            ],
        ),
        #[cfg(any(feature = "full", test))]
        selected(
            lua!("pipeline"),
            FULL_BUILD,
            Adds,
            &[
                (
                    Tool,
                    &[
                        "resume_pipeline",
                        "reconcile_pipeline",
                        "verify_remote_sha256",
                        "run_pipeline",
                        "queue_pipeline",
                        "queue_pipeline_resume",
                        "queue_repaired_pipeline",
                        "queue_job",
                        "queue_job_result",
                    ],
                ),
                (View, &["pipeline_report"]),
            ],
        ),
        #[cfg(any(feature = "full", test))]
        selected(
            lua!("computer_use"),
            FULL_BUILD,
            Adds,
            &[(Tool, &["operate_browser"]), (Hook, &["before_request"])],
        ),
        #[cfg(any(feature = "full", test))]
        selected(
            lua!("desktop_use"),
            FULL_BUILD,
            Adds,
            &[(Tool, &["operate_desktop"]), (Hook, &["before_request"])],
        ),
        #[cfg(any(feature = "full", test))]
        selected(lua!("todo"), FULL_BUILD, Adds, &[(Tool, &["todo"]), (View, &["todo"])]),
        #[cfg(any(feature = "full", test))]
        selected(
            lua!("orchestrate"),
            FULL_BUILD,
            Adds,
            &[
                (Tool, &["ask_designer", "delegate_implementation", "verify_implementation", "team"]),
                (Command, &["orchestrate", "team"]),
            ],
        ),
        #[cfg(any(feature = "full", test))]
        selected(
            lua!("external_agents"),
            FULL_BUILD,
            Adds,
            &[(Tool, &["consult_agents"]), (Command, &["consult"])],
        ),
        // host.mcp_tools supplies per-server names and schemas at runtime.
        #[cfg(any(feature = "full", test))]
        selected(lua!("mcp_servers"), FULL_BUILD, Adds, &[
            (Tool, &["mcp_search", "mcp_call", "mcp_resources", "mcp_read_resource"]),
            (Prompt, &["mcp_servers"]),
            (View, &["mcp"]),
        ]),
        #[cfg(any(feature = "full", test))]
        selected(lua!("web_fetch"), FULL_BUILD, Adds, &[(Tool, &["web_fetch"])]),
        #[cfg(any(feature = "full", test))]
        selected(lua!("servo_browse"), FULL_BUILD, Adds, &[(Tool, &["servo_browse"])]),
        plugin(
            lua!("boost"),
            ANY_BUILD,
            WhenLevelAtLeast(1),
            PolicyPlugin,
            &[(Hook, &["tool_end", "assistant", "before_request"]), (Policy, &["completion_review"])],
        ),
        #[cfg(any(feature = "full", test))]
        plugin(
            lua!("steer"),
            FULL_BUILD,
            WhenRegistered(LoadCondition::TakeNotesRegistered),
            Adds,
            &[(Hook, &["before_request"]), (View, &["user_note"])],
        ),
        inventory_entry(
            "append_system_prompt".into(),
            Vec::new(),
            ANY_BUILD,
            WhenHostService("append_system_prompt".into()),
            PolicyPlugin,
            &[(Prompt, &["~append_system_prompt"])],
        ),
        plugin(
            embedded("recipe:ask_when_needed", include_str!("../../recipes/ask_when_needed.lua")),
            ANY_BUILD,
            WhenPolicy("ask_when_needed".into()),
            PolicyPlugin,
            &[(Hook, &["before_tool"]), (Policy, &["exec_access", "write_scope"])],
        ),
        #[cfg(any(feature = "full", test))]
        plugin(
            embedded("recipe:browser", include_str!("../../recipes/browser.lua")),
            FULL_BUILD,
            WhenRegistered(LoadCondition::BrowserToolAbsent),
            Adds,
            &[(Tool, &["browser_run"])],
        ),
        inventory_entry(
            "operator-flow".into(),
            Vec::new(),
            ANY_BUILD,
            WhenHostService("operator-flow".into()),
            PolicyPlugin,
            &[],
        ),
        plugin(
            lua!("live"),
            ANY_BUILD,
            AfterHarness,
            PolicyPlugin,
            &[
                (Tool, &["activate_candidate", "rollback_candidate", "live_status"]),
                (Policy, &["live_module"]),
            ],
        ),
        #[cfg(any(feature = "full", test))]
        native_goal(),
    ];

    for plugin in &mut plugins {
        match plugin.id.as_str() {
            "core" => plugin.budget = PluginBudgetLimit {
                max_prompt_bytes: 1_600,
                ..PluginBudgetLimit::default()
            },
            "mcp_servers" => plugin.budget = MCP_BUDGET,
            "tools" => plugin.budget = PluginBudgetLimit {
                // Includes task finish and the opt-in extension trial.
                max_eager_tools: 7,
                max_eager_tool_bytes: 4_096,
                ..PluginBudgetLimit::default()
            },
            "source_gate" | "coding_tools" => {
                plugin.dependencies = vec!["core".into(), "tools".into()];
                plugin.required_ops.insert(super::OperationKind::FsRead);
                plugin.budget = PluginBudgetLimit::default();
            }
            "standard" => plugin.budget = PluginBudgetLimit {
                max_eager_tools: 8,
                max_eager_tool_bytes: 8_192,
                max_prompt_bytes: 256,
                ..PluginBudgetLimit::default()
            },
            _ => {}
        }
        if plugin.id == "coding_tools" {
            plugin.after.push("source_gate".into());
        }
        for item in &mut plugin.contributions {
            item.disclosure = match (plugin.id.as_str(), item.kind, item.public_name.as_str()) {
                ("standard", Tool, "list" | "search") => Eager,
                ("standard", Tool, _) => Deferred,
                ("coding_tools", Tool, _) => Deferred,
                ("tool_routing", Tool, _) => Deferred,
                _ => item.disclosure,
            };
        }
    }
    plugins
}

pub(crate) fn runtime_plugins() -> Vec<Plugin> {
    let plugins = builtin_plugins();
    #[cfg(all(feature = "standard", not(feature = "full")))]
    let plugins = plugins
        .into_iter()
        .filter(|plugin| plugin.id != "todo")
        // Standard accepts the selector, then rejects it at its position in the load order.
        .chain([inventory_entry(
            "todo".into(),
            Vec::new(),
            STANDARD_BUILD,
            WhenSelected,
            Adds,
            &[],
        )])
        .collect();
    plugins
}

#[cfg(any(feature = "full", test))]
fn native_goal() -> Plugin {
    let mut goal = plugin(
        embedded("goal", include_str!("../../examples/goal.lua")),
        FULL_BUILD,
        WhenRegistered(LoadCondition::NativeGoalEnvelope),
        PolicyPlugin,
        &[
            (Tool, &["goal"]),
            (
                Hook,
                &[
                    "before_turn",
                    "before_tool_call",
                    "run_start",
                    "finish_commit",
                    "before_request",
                    "before_inference",
                    "turn_limit",
                ],
            ),
            (Policy, &["goal_budget"]),
        ],
    );
    // The native goal envelope loads its policy and quantum as separate chunks.
    goal.modules.push(lua!("goal_quantum"));
    goal
}

pub fn builtin_profiles() -> Vec<Profile> {
    [("minimum", None), ("standard", Some("minimum")), ("full", Some("standard")),("web",Some("full"))]
        .into_iter()
        .map(|(name, parent)| {
            let (selectors, conditional_defaults) = if name=="web" {
                (Vec::new(),vec![(PolicyEnabled("web_custom_flow".into()),vec!["flow".into()])])
            } else if name != "standard" {
                (Vec::new(), Vec::new())
            } else {
                (
                    ["source_gate", "coding_tools", "compaction"]
                        .map(|name| PluginSelector::Add(name.into())).to_vec(),
                    vec![
                        (ReadOnlyOrNoExec, vec!["standard".into()]),
                        (PolicyEnabled("ui_skills".into()), vec!["skills".into()]),
                    ],
                )
            };
            use super::policy_modules::{ModuleSelector::{Add, Remove}, PolicyModule::*};
            let module_selectors = match name {
                "standard" => vec![
                    Add(Answered), Add(PaceRoot), Add(RichRoot), Add(ExecMiddleClip),
                    Add(IterationYield), Add(CodingBudget), Add(CodingSearch),
                    Add(FinalReserve), Add(PartialNudge), Add(WorkProgress), Add(ParentTools),
                    Add(ToolRouting), Add(LiveTools), Add(PatchTools), Add(TaskSleepLimit),
                ],
                "full" => vec![Add(PaceAll), Add(RichAll), Add(FullDelegation), Remove(LiveTools)],
                _ => Vec::new(),
            };
            Profile {
                surfaces: match name {
                    "full" => vec!["tui".into()],
                    "web" => vec!["web".into()],
                    _ => Vec::new(),
                },
                extension_tier: match name {
                    "minimum" => None,
                    "standard" => Some(Feature::Standard),
                    _ => Some(Feature::Full),
                },
                module_selectors,
                name: name.into(),
                extends: parent.map(str::to_owned),
                selectors,
                conditional_defaults,
                disclosure: if cfg!(feature = "full") {
                    [("mcp_servers".into(), MCP_DISCLOSURE)].into()
                } else {
                    Default::default()
                },
                // Core contract from docs/engineering-rules.md. Legacy opt-ins
                // and task bookkeeping are characterised independently.
                overrides: Default::default(),
                ceilings: RequestCeiling {
                    max_eager_tools: 5,
                    max_eager_tool_bytes: 3_000,
                    max_system_prompt_bytes: 1_600,
                },
            }
        })
        .collect()
}

#[cfg(test)]
fn vm(
    site: &'static str,
    purpose: &'static str,
    memory_mib: Option<usize>,
    instruction_limit: Option<u64>,
    operations: &[super::OperationKind],
) -> AuxiliaryVm {
    AuxiliaryVm {
        site,
        purpose,
        available_ops: operations.iter().copied().collect(),
        memory_limit_bytes: memory_mib.map(|mib| mib * 1024 * 1024),
        instruction_limit,
    }
}

#[cfg(test)]
pub fn auxiliary_vms() -> Vec<AuxiliaryVm> {
    use super::OperationKind::*;
    vec![
        vm("src/runtime/command_catalog.rs", "Read-only command discovery", Some(16), Some(5_000_000), &[]),
        vm(
            "src/plugin_manager.rs",
            "Plugin CLI with store primitives for lockfiles, Git, receipts and confirmations",
            Some(64),
            None,
            &[FsRead, FsWrite, ExecHost],
        ),
        vm(
            "src/plugin_manager.rs::State::read_entry",
            "Compile a retained plugin entry as text",
            None,
            None,
            &[],
        ),
        vm(
            "src/daemon/decision.rs",
            "Pure wake decision from the queue snapshot",
            Some(4),
            Some(200_000),
            &[],
        ),
        vm(
            "src/terminal/statusline.rs",
            "Render status fields with display_width (custom source up to 16 KiB)",
            Some(4),
            Some(200_000),
            &[],
        ),
        vm(
            "src/trial.rs",
            "Read-only extension trial with file listing and paged reads",
            Some(16),
            Some(20_000_000),
            &[FsRead],
        ),
        vm(
            "src/fan/node.rs",
            "Fan worker coroutines, configured memory (256 MiB fallback) and 50M instructions per resume; effects use parent RPC",
            None,
            Some(50_000_000),
            &[FsRead, FsWrite, ExecHost, NetHttpsFetch, Children],
        ),
        vm("src/fan/tool.rs", "Compile the worker before launching the fan subprocess", Some(8), None, &[]),
        vm("src/fan/parent.rs", "Evaluate the fan worker entry and run fan-in", Some(64), None, &[]),
        vm("src/web.rs", "Pure flow validation", Some(4), Some(100_000), &[]),
        vm(
            "src/harness_queue.rs",
            "Validate a queued harness specification with confined reads",
            Some(4),
            Some(100_000),
            &[FsRead],
        ),
        vm(
            "src/web_pipeline.rs",
            "Validate a pipeline with confined reads and optional broker catalogue only",
            Some(4),
            Some(100_000),
            &[FsRead],
        ),
        vm("src/fleet.rs", "Evaluate the offline fleet plan", Some(2), None, &[]),
        vm(
            "src/lua_source.rs",
            "Compile bounded candidate source and check for dynamic loaders",
            None,
            None,
            &[],
        ),
    ]
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::config::Args;
    use std::collections::BTreeSet;

    #[test]
    fn inventories_known_extensions_and_loader_features() {
        let config = include_str!("../config.rs");
        let known_extensions = config
            .split_once("fn known_extension")
            .unwrap()
            .1
            .split_once("fn default_extensions")
            .unwrap()
            .0
            .split('"')
            .skip(1)
            .step_by(2);
        let registry = builtin_plugins();
        let full = [
            "resources",
            "decide",
            "flow",
            "fleet",
            "broker",
            "builder",
            "pipeline",
            "computer_use",
            "desktop_use",
            "todo",
            "orchestrate",
            "external_agents",
            "mcp_servers",
            "web_fetch",
            "servo_browse",
        ];
        for name in known_extensions {
            let extension = registry
                .iter()
                .find(|plugin| plugin.id == name)
                .unwrap_or_else(|| panic!("missing known extension {name}"));
            assert!(extension.requires_features.contains(&super::super::Feature::Standard), "{name}");
            assert_eq!(
                extension.requires_features.contains(&super::super::Feature::Full),
                full.contains(&name),
                "{name}",
            );
        }
        assert_eq!(registry.iter().map(|plugin| &plugin.id).collect::<BTreeSet<_>>().len(), registry.len(),);
    }

    // Registrations in the embedded sources start with the name field. MCP names
    // are supplied by servers, while skills resolves a local constant.
    fn registered_tools(source: &str) -> BTreeSet<&str> {
        ["h.tool", "hrns.tool", "root.tool"]
            .into_iter()
            .flat_map(|prefix| source.split(prefix).skip(1))
            .filter_map(|tail| {
                let tail = tail.trim_start().strip_prefix('{')?.trim_start();
                let name = tail.strip_prefix("name")?.trim_start().strip_prefix('=')?.trim_start();
                if let Some(quote @ ('\'' | '"')) = name.chars().next() {
                    return name[1..].split_once(quote).map(|(name, _)| name);
                }
                if name.starts_with("tool_name,") {
                    return source
                        .split_once("local tool_name = \"")?
                        .1
                        .split_once('"')
                        .map(|(name, _)| name);
                }
                assert!(name.starts_with("tool.name,") || name.starts_with("..."), "{name}");
                None
            })
            .collect()
    }

    #[test]
    fn tool_names_match_embedded_lua_registrations() {
        use super::super::{ContributionKind, ModuleSource};
        let registry = builtin_plugins();
        assert!(!registry.is_empty());
        for plugin in registry {
            let actual: BTreeSet<_> = plugin
                .modules
                .iter()
                .flat_map(|module| match module.source {
                    ModuleSource::Builtin(source) => registered_tools(source),
                    _ => panic!("unexpected external source in {}", plugin.id),
                })
                .collect();
            let declared: BTreeSet<_> = plugin
                .contributions
                .iter()
                .filter(|item| item.kind == ContributionKind::Tool)
                .map(|item| item.public_name.as_str())
                .collect();
            assert_eq!(declared, actual, "{}", plugin.id);
        }
    }

    #[test]
    fn orchestrate_inventory_includes_both_commands() {
        use super::super::ContributionKind;
        let plugin = builtin_plugins().into_iter().find(|p| p.id == "orchestrate").unwrap();
        let commands: BTreeSet<_> = plugin
            .contributions
            .iter()
            .filter(|item| item.kind == ContributionKind::Command)
            .map(|item| item.public_name.as_str())
            .collect();
        assert_eq!(commands, BTreeSet::from(["orchestrate", "team"]));
    }

    #[test]
    fn profiles_reproduce_default_extensions() {
        use super::super::{Condition, PluginSelector};
        let profiles = builtin_profiles();
        assert_eq!(
            profiles.iter().map(|p| p.name.as_str()).collect::<Vec<_>>(),
            ["minimum", "standard", "full","web"]
        );
        for profile in &profiles {
            let available = match profile.name.as_str() {
                "minimum" => true,
                "standard" => cfg!(feature = "standard"),
                "full" => cfg!(feature = "full"),
                "web"=>cfg!(feature="full"),
                _ => unreachable!(),
            };
            if !available {
                continue;
            }
            let chain: Vec<_> = std::iter::successors(Some(profile), |child| {
                let parent = child.extends.as_deref()?;
                Some(profiles.iter().find(|p| p.name == parent).unwrap())
            })
            .take(profiles.len() + 1)
            .collect();
            assert!(chain.len() <= profiles.len(), "profile cycle");
            for flags in [
                &[][..],
                &["--read-only"],
                &["--no-exec"],
                &["--no-exec", "preserve"],
                &["ui"],
                &["ui", "--read-only"],
                &["ui", "--no-exec"],
                &["ui", "--no-exec", "preserve"],
            ] {
                // ui is accepted only from an hrns-launched worker; set the parsed field directly.
                let mut args = Args::parse_from(
                    [if profile.name=="web"{"--bundle"}else{"--preset"}, profile.name.as_str()]
                        .into_iter()
                        .chain(flags.iter().copied().filter(|flag| !matches!(*flag,"ui"|"preserve")))
                        .map(str::to_owned),
                )
                .unwrap()
                .unwrap();
                args.core_preserve_exec_schema=flags.contains(&"preserve");
                if flags.contains(&"ui") {
                    args.launched_by_hrns = true;
                    args.ui_skills = true;
                }
                let mut defaults = Vec::new();
                for ancestor in chain.iter().rev() {
                    for selector in &ancestor.selectors {
                        match selector {
                            PluginSelector::Add(name) => defaults.push(name.as_str()),
                            _ => panic!("unexpected default selector {selector:?}"),
                        }
                    }
                    for (condition, names) in &ancestor.conditional_defaults {
                        let enabled = match condition {
                            Condition::ReadOnlyOrNoExec => {
                                args.read_only || (!args.allow_exec && !args.core_preserve_exec_schema)
                            }
                            Condition::PolicyEnabled(key) if key=="web_custom_flow"=>false,
                            Condition::PolicyEnabled(key) if key == "ui_skills" => {
                                args.ui_skills && args.skills_ui_wanted()
                            }
                            _ => panic!("unexpected default condition {condition:?}"),
                        };
                        if enabled {
                            defaults.extend(names.iter().map(String::as_str));
                        }
                    }
                }
                #[cfg(feature = "standard")]
                assert_eq!(defaults, args.selected_extensions(), "{} {flags:?}", profile.name);
                #[cfg(not(feature = "standard"))]
                assert!(defaults.is_empty(), "{} {flags:?}", profile.name);
            }
        }
    }

    #[test]
    fn auxiliary_vm_limits_match_current_sites() {
        let inventory = auxiliary_vms();
        for (site, mib, instructions) in [
            ("src/plugin_manager.rs", Some(64), None),
            ("src/daemon/decision.rs", Some(4), Some(200_000)),
            ("src/terminal/statusline.rs", Some(4), Some(200_000)),
            ("src/trial.rs", Some(16), Some(20_000_000)),
            ("src/fan/node.rs", None, Some(50_000_000)),
            ("src/fan/tool.rs", Some(8), None),
            ("src/web.rs", Some(4), Some(100_000)),
            ("src/harness_queue.rs", Some(4), Some(100_000)),
            ("src/web_pipeline.rs", Some(4), Some(100_000)),
        ] {
            let vm = inventory
                .iter()
                .find(|vm| vm.site == site)
                .unwrap_or_else(|| panic!("missing auxiliary VM at {site}"));
            assert_eq!(vm.memory_limit_bytes, mib.map(|mib| mib * 1024 * 1024), "{site}");
            assert_eq!(vm.instruction_limit, instructions, "{site}");
        }
    }
}
