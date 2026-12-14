// These contracts are consumed by the resolver, registry and legacy adapter in later steps.
#![allow(dead_code)]

use crate::config::Access;
use std::{
    collections::{BTreeMap, BTreeSet},
    fmt,
    path::PathBuf,
};

pub type PluginId = String;
pub type FeatureSet = BTreeSet<Feature>;

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub enum Feature {
    Http,
    Standard,
    Fan,
    NativeControl,
    NativeOauth,
    Full,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum PluginKind {
    Adds,
    Policy,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Plugin {
    pub id: PluginId,
    pub version: String,
    pub kind: PluginKind,
    pub origin: Origin,
    pub modules: Vec<ModuleRef>,
    pub requires_features: FeatureSet,
    pub required_ops: BTreeSet<OperationKind>,
    pub dependencies: Vec<PluginId>,
    pub after: Vec<PluginId>,
    pub conflicts: Vec<PluginId>,
    pub contributions: Vec<Contribution>,
    pub budget: PluginBudgetLimit,
    pub activation: Activation,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ModuleRef {
    pub name: String,
    pub source: ModuleSource,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum ModuleSource {
    Builtin(&'static str),
    File(PathBuf),
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Activation {
    Always,
    WhenSelected,
    WhenPolicy(String),
    WhenHostService(String),
    WhenLevelAtLeast(u8),
    AfterHarness,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Contribution {
    pub kind: ContributionKind,
    pub id: CanonicalId,
    pub public_name: String,
    pub disclosure: DisclosureMode,
    pub schema_bytes: Option<usize>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub enum ContributionKind {
    Tool,
    Prompt,
    Hook,
    Command,
    View,
    Policy,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum DisclosureMode {
    Eager,
    Summary,
    Deferred,
    ManualOnly,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct AdaptiveThreshold {
    pub max_eager_tools: usize,
    pub max_eager_tool_bytes: usize,
    pub max_summary_prompt_bytes: usize,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum DisclosurePolicy {
    Mode(DisclosureMode),
    Adaptive(AdaptiveThreshold),
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum McpDisclosure {
    Inactive,
    ResourcesOnly,
    Eager,
    Deferred,
}

/// Operations and authority facts used for selection in Phase 1.
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub enum OperationKind {
    StateRead,
    FsRead,
    FsWrite,
    ExecHost,
    ExecDocker,
    NetLoopback,
    NetHttpsFetch,
    SecretBroker,
    SkillsLocal,
    McpClient,
    Children,
    DeploySsh,
    UiSteer,
    UiAsk,
    QueueGoal,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct GrantSummary {
    pub access: Access,
    pub allowed_ops: BTreeSet<OperationKind>,
    /// A parent-selected subset when the parent restricts plugin selection.
    pub allowed_plugins: Option<BTreeSet<PluginId>>,
    pub read_only: bool,
    pub allow_exec: bool,
    pub core_preserve_exec_schema: bool,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Profile {
    pub name: String,
    pub extends: Option<String>,
    pub selectors: Vec<PluginSelector>,
    pub conditional_defaults: Vec<(Condition, Vec<PluginId>)>,
    pub disclosure: BTreeMap<PluginId, DisclosurePolicy>,
    pub ceilings: RequestCeiling,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum PluginSelector {
    ResetNone,
    Absolute(Vec<PluginId>),
    Add(PluginId),
    Remove(PluginId),
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Condition {
    ReadOnlyOrNoExec,
    PolicyEnabled(String),
    HostServiceAvailable(String),
    LevelAtLeast(u8),
}

#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub struct CanonicalId(pub String);

#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub enum Origin {
    Builtin,
    HrnsUserConfig {
        path: String,
    },
    CodexUserConfig {
        path: String,
    },
    LockedGitPlugin {
        repo: String,
        commit: String,
    },
    ExplicitCliPlugin {
        path: String,
    },
    UserSkillRoot {
        root_display: String,
    },
    RepoSkillRoot {
        root_rel: String,
    },
    WorkspaceRepoConfig {
        workspace_root: String,
    },
    McpServer {
        server_id: String,
        endpoint_sha256: String,
    },
}

/// Read-only snapshot of an approval supplied by the caller.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Approval {
    id: CanonicalId,
    binding_sha256: String,
    scope: ApprovalScope,
    expires_unix: Option<u64>,
}

impl Approval {
    pub fn new(
        id: CanonicalId,
        binding_sha256: String,
        scope: ApprovalScope,
        expires_unix: Option<u64>,
    ) -> Self {
        Self {
            id,
            binding_sha256,
            scope,
            expires_unix,
        }
    }

    pub fn id(&self) -> &CanonicalId {
        &self.id
    }

    pub fn binding_sha256(&self) -> &str {
        &self.binding_sha256
    }

    pub fn scope(&self) -> ApprovalScope {
        self.scope
    }

    pub fn expires_unix(&self) -> Option<u64> {
        self.expires_unix
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ApprovalScope {
    SingleCall,
    PersistedContentBound,
}

pub type HostServices = BTreeSet<String>;

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ResolutionInput {
    pub profile_name: String,
    pub mcp_disclosure_override: Option<DisclosurePolicy>,
    /// Applied in the order supplied by the user.
    pub selectors: Vec<PluginSelector>,
    pub features: FeatureSet,
    pub grant: GrantSummary,
    pub task_mode: bool,
    pub services: HostServices,
    pub effective_level: u8,
    pub active_policies: BTreeSet<String>,
    pub verified_external_plugins: Vec<Plugin>,
    pub approvals: Vec<Approval>,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct SessionPlan {
    pub profile_name: String,
    pub ordered_modules: Vec<String>,
    pub plugins: Vec<PluginId>,
    pub eager_tools: Vec<CanonicalId>,
    pub prompt_ids: Vec<CanonicalId>,
    pub disclosure: BTreeMap<PluginId, DisclosurePolicy>,
    pub budget: BudgetLedger,
}

#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Catalogue {
    pub contributions: BTreeMap<CanonicalId, (PluginId, Contribution)>,
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct PluginBudgetLimit {
    pub max_eager_tools: usize,
    pub max_eager_tool_bytes: usize,
    pub max_prompt_bytes: usize,
    pub max_pin_bytes: usize,
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct RequestCeiling {
    pub max_eager_tools: usize,
    pub max_eager_tool_bytes: usize,
    pub max_system_prompt_bytes: usize,
}

#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct BudgetLedger {
    pub per_plugin_limits: BTreeMap<PluginId, PluginBudgetLimit>,
    pub ceilings: RequestCeiling,
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct BudgetUsage {
    pub eager_tools: usize,
    pub eager_tool_bytes: usize,
    pub prompt_bytes: usize,
    pub pin_bytes: usize,
}

#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct MeasuredBudgets {
    pub per_plugin: BTreeMap<PluginId, BudgetUsage>,
    /// Core usage excludes selected extension contributions.
    pub core: BudgetUsage,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum BudgetMetric {
    EagerTools,
    EagerToolBytes,
    PromptBytes,
    PinBytes,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct AuxiliaryVm {
    pub site: &'static str,
    pub purpose: &'static str,
    pub available_ops: BTreeSet<OperationKind>,
    pub memory_limit_bytes: Option<usize>,
    pub instruction_limit: Option<u64>,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum ResolutionError {
    UnknownProfile(String),
    ProfileCycle(Vec<String>),
    UnknownPlugin(PluginId),
    ExcludedDependency {
        excluded: PluginId,
        chain: Vec<PluginId>,
    },
    Conflict {
        a: PluginId,
        b: PluginId,
    },
    FeaturesUnavailable {
        plugin: PluginId,
        missing: FeatureSet,
    },
    AuthorityDenied {
        plugin: PluginId,
        missing_op: Option<OperationKind>,
    },
    DependencyCycle(Vec<PluginId>),
    DuplicateContribution {
        kind: ContributionKind,
        name: String,
        first: PluginId,
        second: PluginId,
    },
    PolicyKindRequired {
        plugin: PluginId,
        target: String,
    },
    BudgetExceeded {
        plugin: Option<PluginId>,
        metric: BudgetMetric,
        limit: usize,
        actual: usize,
    },
    Unimplemented,
}

impl fmt::Display for ResolutionError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::UnknownProfile(name) => write!(f, "unknown profile '{name}'"),
            Self::ProfileCycle(chain) => write!(f, "profile cycle: {}", chain.join(" -> ")),
            Self::UnknownPlugin(plugin) => write!(f, "unknown plugin '{plugin}'"),
            Self::ExcludedDependency { excluded, chain } => {
                write!(
                    f,
                    "excluded plugin '{excluded}' is required by {}",
                    chain.join(" -> ")
                )
            }
            Self::Conflict { a, b } => write!(f, "plugins '{a}' and '{b}' conflict"),
            Self::FeaturesUnavailable { plugin, missing } => {
                write!(
                    f,
                    "plugin '{plugin}' requires unavailable features {missing:?}"
                )
            }
            Self::AuthorityDenied {
                plugin,
                missing_op: Some(op),
            } => {
                write!(f, "plugin '{plugin}' requires operation {op:?}")
            }
            Self::AuthorityDenied {
                plugin,
                missing_op: None,
            } => {
                write!(f, "plugin '{plugin}' is outside the grant")
            }
            Self::DependencyCycle(chain) => write!(f, "dependency cycle: {}", chain.join(" -> ")),
            Self::DuplicateContribution {
                kind,
                name,
                first,
                second,
            } => {
                write!(
                    f,
                    "duplicate {kind:?} '{name}' from plugins '{first}' and '{second}'"
                )
            }
            Self::PolicyKindRequired { plugin, target } => {
                write!(
                    f,
                    "plugin '{plugin}' must be a policy to replace '{target}'"
                )
            }
            Self::BudgetExceeded {
                plugin,
                metric,
                limit,
                actual,
            } => {
                if let Some(plugin) = plugin {
                    write!(
                        f,
                        "plugin '{plugin}' exceeded {metric:?}: {actual} > {limit}"
                    )
                } else {
                    write!(f, "request exceeded {metric:?}: {actual} > {limit}")
                }
            }
            Self::Unimplemented => f.write_str("forms resolution is not implemented"),
        }
    }
}

impl std::error::Error for ResolutionError {}
