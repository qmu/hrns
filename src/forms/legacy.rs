use super::{GrantSummary, HostServices, ResolutionInput};
use crate::config::{Access, Args, Config};

#[allow(dead_code)]
pub fn resolution_input(
    _args: &Args,
    _config: &Config,
    _services: &HostServices,
) -> ResolutionInput {
    ResolutionInput {
        profile_name: String::new(),
        selectors: Vec::new(),
        features: Default::default(),
        grant: GrantSummary {
            access: Access::Hermetic,
            allowed_ops: Default::default(),
            allowed_plugins: Some(Default::default()),
            read_only: true,
            allow_exec: false,
            core_preserve_exec_schema: false,
        },
        task_mode: false,
        services: Default::default(),
        effective_level: 0,
        active_policies: Default::default(),
        verified_external_plugins: Vec::new(),
        approvals: Vec::new(),
    }
}
