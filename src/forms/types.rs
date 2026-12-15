//! Contracts shared by the resolver, registry and runtime loader.

use crate::config::Access;
use std::{
    collections::{BTreeMap, BTreeSet},
    fmt,
    path::PathBuf,
    sync::Arc,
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
    Verified { label: String, code: Arc<str> },
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Activation {
    Always,
    WhenSelected,
    WhenPolicy(String),
    WhenHostService(String),
    WhenLevelAtLeast(u8),
    AfterHarness,
    WhenRegistered(LoadCondition),
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum LoadCondition {
    GuidanceEnabled,
    TakeNotesRegistered,
    BrowserToolAbsent,
    NativeGoalEnvelope,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum LoadAction {
    Builtin(ModuleRef),
    UnknownBuiltinExtension,
    SkillHistory(ModuleRef),
    AppendSystemPrompt,
    AskPolicy(ModuleRef),
    Declared(ModuleRef),
    BrowserRecipe(ModuleRef),
    OperatorFlow,
    Live(ModuleRef),
    NativeGoal(ModuleRef),
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct LoadStep {
    pub condition: Option<LoadCondition>,
    pub action: LoadAction,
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

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum PolicyScope {
    #[default]
    None,
    Root,
    All,
}

impl PolicyScope {
    pub fn as_str(self) -> &'static str {
        match self {
            Self::None => "none",
            Self::Root => "root",
            Self::All => "all",
        }
    }
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum PlainReplyStatus {
    #[default]
    Completed,
    Answered,
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct TurnPolicies {
    pub plain_reply_status: PlainReplyStatus,
    pub pace_context: PolicyScope,
    pub rich_compaction: PolicyScope,
    pub exec_middle_clip: bool,
    pub iteration_yield: bool,
    pub coding_budget_guidance: bool,
    pub coding_search: bool,
    pub final_response_reserve: bool,
    pub partial_nudge: bool,
    pub work_progress: bool,
    pub workflow_parent_tools: bool,
    pub tool_routing: bool,
    pub full_delegation: bool,
    pub live_model_tools: bool,
    pub patch_tools: bool,
    pub task_sleep_limit: bool,
}

#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct CeilingOverrides {
    pub tools: Option<usize>,
    pub bytes: Option<usize>,
    pub system: Option<usize>,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Profile {
    /// Native surface plugins are declarations only. The entrypoint starts the UI.
    pub surfaces: Vec<String>,
    pub extension_tier: Option<Feature>,
    pub name: String,
    pub extends: Option<String>,
    pub selectors: Vec<PluginSelector>,
    pub conditional_defaults: Vec<(Condition, Vec<PluginId>)>,
    pub disclosure: BTreeMap<PluginId, DisclosurePolicy>,
    pub overrides: CeilingOverrides,
    pub ceilings: RequestCeiling,
    pub module_selectors: Vec<super::policy_modules::ModuleSelector>,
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
    subject_kind: ApprovalSubjectKind,
    approval_generation: u64,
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
        Self::with_subject(ApprovalSubjectKind::McpSkill, id, binding_sha256, scope, expires_unix, 0)
    }

    pub fn with_subject(subject_kind: ApprovalSubjectKind, id: CanonicalId, binding_sha256: String,
        scope: ApprovalScope, expires_unix: Option<u64>, approval_generation: u64) -> Self {
        Self { subject_kind, approval_generation, id, binding_sha256, scope, expires_unix }
    }

    pub fn subject_kind(&self) -> ApprovalSubjectKind {
        self.subject_kind
    }

    pub fn approval_generation(&self) -> u64 {
        self.approval_generation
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
    SessionContentBound,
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
    /// Whether the legacy Standard catalogue is explicitly exposed.
    pub standard_tools_explicit: bool,
    pub services: HostServices,
    pub effective_level: u8,
    pub active_policies: BTreeSet<String>,
    pub verified_external_plugins: Vec<Plugin>,
    pub approvals: Vec<Approval>,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct SessionPlan {
    pub profile_name: String,
    pub execution_steps: Vec<LoadStep>,
    pub policies: TurnPolicies,
    pub enabled_modules: Vec<&'static str>,
    /// Projection using the registration facts supplied to the resolver.
    pub ordered_modules: Vec<String>,
    pub plugins: Vec<PluginId>,
    pub tool_modes: BTreeMap<String,DisclosureMode>,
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
    /// Usage of the complete request, including selected extensions.
    pub request: BudgetUsage,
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

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
#[cfg_attr(feature = "full", derive(serde::Serialize, serde::Deserialize), serde(rename_all = "snake_case"))]
pub enum ApprovalSubjectKind {
    WorkspaceMcpServer,
    McpOauth,
    McpSkill,
}

impl ApprovalSubjectKind {
    pub fn as_str(self) -> &'static str {
        match self {
            Self::WorkspaceMcpServer => "workspace_mcp_server",
            Self::McpOauth => "mcp_oauth",
            Self::McpSkill => "mcp_skill",
        }
    }

    pub fn parse(value: &str) -> Option<Self> {
        match value {
            "workspace_mcp_server" => Some(Self::WorkspaceMcpServer),
            "mcp_oauth" => Some(Self::McpOauth),
            "mcp_skill" => Some(Self::McpSkill),
            _ => None,
        }
    }
}

pub(crate) fn valid_approval_digest(digest: &str) -> bool {
    digest.len() == 64 && digest.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct SkillFileBinding {
    uri: String,
    sha256: String,
    bytes: u64,
}

impl SkillFileBinding {
    pub fn new(uri: String, sha256: String, bytes: u64) -> Result<Self, SkillRefVerifyError> {
        if !valid_approval_digest(&sha256) { return Err(SkillRefVerifyError::InvalidDigest); }
        if uri.is_empty() || uri.len() > 512 || uri.chars().any(char::is_control) {
            return Err(SkillRefVerifyError::InvalidUri);
        }
        Ok(Self { uri, sha256, bytes })
    }

    pub fn uri(&self) -> &str { &self.uri }
    pub fn sha256(&self) -> &str { &self.sha256 }
    pub fn bytes(&self) -> u64 { self.bytes }
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum SkillRefVerifyError {
    InvalidCanonicalId,
    InvalidDigest,
    InvalidUri,
    EmptyOrUnsortedFiles,
    DuplicateFileUri(String),
    TooManyFiles,
    EntryUriNotDeclared,
    MissingParentSelectedBody,
    BodyDigestMismatch,
    UndeclaredResourceUri,
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub(crate) enum McpSkillsDisclosure {
    None,
    Eager,
    Deferred,
}

impl McpSkillsDisclosure {
    pub(crate) fn mode(self) -> &'static str {
        match self {
            Self::None => "none",
            Self::Eager => "eager",
            Self::Deferred => "deferred",
        }
    }
}

pub const MAX_MCP_SKILL_FILES: usize = 512;

/// Structural validation alone does not grant permission to activate a skill.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct McpSkillManifest {
    skill_id: CanonicalId,
    server_id: String,
    connection_digest: String,
    skill_name: String,
    entry_uri: String,
    metadata_sha256: String,
    files: Box<[SkillFileBinding]>,
}

impl McpSkillManifest {
    pub fn try_new(server_id: String, connection_digest: String, skill_name: String,
        entry_uri: String, metadata_sha256: String, files: Vec<SkillFileBinding>,
    ) -> Result<Self, SkillRefVerifyError> {
        if server_id.is_empty() || server_id.len() > 32
            || !server_id.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-')
            || skill_name.is_empty() || skill_name.len() > 512
            || skill_name.contains(':') || skill_name.chars().any(char::is_control) {
            return Err(SkillRefVerifyError::InvalidCanonicalId);
        }
        if !valid_approval_digest(&connection_digest) || !valid_approval_digest(&metadata_sha256) {
            return Err(SkillRefVerifyError::InvalidDigest);
        }
        if files.len() > MAX_MCP_SKILL_FILES { return Err(SkillRefVerifyError::TooManyFiles); }
        if files.is_empty() { return Err(SkillRefVerifyError::EmptyOrUnsortedFiles); }
        for pair in files.windows(2) {
            match pair[0].uri.cmp(&pair[1].uri) {
                std::cmp::Ordering::Equal => return Err(SkillRefVerifyError::DuplicateFileUri(pair[0].uri.clone())),
                std::cmp::Ordering::Greater => return Err(SkillRefVerifyError::EmptyOrUnsortedFiles),
                std::cmp::Ordering::Less => {}
            }
        }
        if !files.iter().any(|file| file.uri == entry_uri) { return Err(SkillRefVerifyError::EntryUriNotDeclared); }
        let skill_id = CanonicalId(format!("mcp-skill:{server_id}:{skill_name}"));
        Ok(Self { skill_id, server_id, connection_digest, skill_name, entry_uri, metadata_sha256, files: files.into_boxed_slice() })
    }

    pub fn skill_id(&self) -> &CanonicalId { &self.skill_id }
    pub fn server_id(&self) -> &str { &self.server_id }
    pub fn skill_name(&self) -> &str { &self.skill_name }
    pub fn connection_digest(&self) -> &str { &self.connection_digest }
    pub fn entry_uri(&self) -> &str { &self.entry_uri }
    pub fn metadata_sha256(&self) -> &str { &self.metadata_sha256 }
    pub fn files(&self) -> &[SkillFileBinding] { &self.files }

    pub fn verify_file(&self, uri: &str, sha256: &str, bytes: u64) -> Result<(), SkillRefVerifyError> {
        let index = self.files.binary_search_by(|file| file.uri().cmp(uri))
            .map_err(|_| SkillRefVerifyError::UndeclaredResourceUri)?;
        let file = &self.files[index];
        if file.sha256 != sha256 || file.bytes != bytes { return Err(SkillRefVerifyError::BodyDigestMismatch); }
        Ok(())
    }

    pub fn verify_selected_body(&self, sha256: &str) -> Result<(), SkillRefVerifyError> {
        if !self.files.iter().any(|file| file.uri == self.entry_uri && file.sha256 == sha256) {
            return Err(SkillRefVerifyError::BodyDigestMismatch);
        }
        Ok(())
    }
}

#[cfg(test)]
mod approval_manifest_tests {
    use super::*;

    #[test]
    fn approval_manifest_checks_declared_files_in_every_feature_tier() {
        let sha = "a".repeat(64);
        let file = |uri: &str| SkillFileBinding::new(uri.into(), sha.clone(), 10).unwrap();
        let manifest = |files| McpSkillManifest::try_new("test".into(), sha.clone(),
            "fixture".into(), "a".into(), sha.clone(), files);
        assert_eq!(manifest(vec![file("b"), file("a")]), Err(SkillRefVerifyError::EmptyOrUnsortedFiles));
        assert_eq!(manifest(vec![file("a"), file("a")]), Err(SkillRefVerifyError::DuplicateFileUri("a".into())));
        assert_eq!(manifest(vec![file("b")]), Err(SkillRefVerifyError::EntryUriNotDeclared));
        let manifest = manifest(vec![file("a"), file("b")]).unwrap();
        assert!(manifest.verify_file("b", &sha, 10).is_ok());
        assert_eq!(manifest.verify_file("b", &sha, 9), Err(SkillRefVerifyError::BodyDigestMismatch));
        assert_eq!(manifest.verify_file("c", &sha, 10), Err(SkillRefVerifyError::UndeclaredResourceUri));
    }
}
