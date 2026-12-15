use super::{
    Activation, Feature, GrantSummary, HostServices, ModuleRef, OperationKind, Origin, Plugin,
    PluginKind, PluginSelector, ResolutionInput,
};
use crate::config::{Access, Args, Config};
use std::collections::BTreeSet;

/// Translate effective arguments after entrypoint overrides and task narrowing.
/// Host facts include `secret` for a loaded broker, `steer` for an installed
/// `take_notes` callback, and `browser_run_unregistered` for shadow projections
/// of the tool table after external plugins. `operator-flow` and `goal` denote
/// an applied flow and an attached native goal envelope.
pub fn resolution_input(args: &Args, config: &Config, services: &HostServices) -> ResolutionInput {
    let features = [
        (Feature::Http, cfg!(feature = "http")),
        (Feature::Standard, cfg!(feature = "standard")),
        (Feature::Fan, cfg!(feature = "fan")),
        (Feature::NativeControl, cfg!(feature = "native-control")),
        (Feature::NativeOauth, cfg!(feature = "native-oauth")),
        (Feature::Full, cfg!(feature = "full")),
    ]
    .into_iter()
    .filter_map(|(feature, compiled)| compiled.then_some(feature))
    .collect();

    #[cfg(feature = "standard")]
    let selected = args.selected_extensions();
    #[cfg(not(feature = "standard"))]
    let selected: Vec<&str> = Vec::new();
    #[cfg(feature = "standard")]
    let skills = args.skills_enabled(config);
    #[cfg(not(feature = "standard"))]
    let skills = false;

    let selectors = if args.extensions.is_some() {
        // The parser has already applied signed changes in user order. Replaying them against
        // the current profile defaults could change the result if a task narrowed permissions.
        let modules: Vec<_> = selected
            .iter()
            .filter(|&&name| match name {
                "skills" => skills,
                _ => true,
            })
            .map(|name| (*name).to_owned())
            .collect();
        vec![if modules.is_empty() {
            PluginSelector::ResetNone
        } else {
            PluginSelector::Absolute(modules)
        }]
    } else if skills {
        vec![PluginSelector::Add("skills".into())]
    } else {
        Vec::new()
    };

    let task_mode = args.task.is_some();
    let allow_exec = args.allow_exec && !args.read_only;
    let allowed_ops = allowed_operations(args, config, services, allow_exec, skills);

    let mut active_policies = BTreeSet::from(["core".to_owned()]);
    // Core sets verify and guidance in order from the host extension list.
    let verify = selected.contains(&"verify");
    if verify {
        active_policies.insert("verify".into());
    }
    if task_mode || verify {
        active_policies.insert("guidance".into());
    }
    if args.web && args.flow.is_some(){active_policies.insert("web_custom_flow".into());}
    if config.policy.is_some() {
        active_policies.insert("ask_when_needed".into());
    }

    let mut services = services.clone();
    if services.contains("secret") {
        services.insert("broker".into());
        if args.preset == "full"
            && !task_mode
            && config.docker.get("browser").is_some_and(serde_json::Value::is_object)
        {
            services.insert("browser".into());
        }
    }
    if args.append_system_prompt.is_some() {
        services.insert("append_system_prompt".into());
    }
    if args.live_plugin.is_some() {
        services.insert("live".into());
    }

    ResolutionInput {
        #[cfg(not(feature = "full"))]
        mcp_disclosure_override: None,
        #[cfg(feature = "full")]
        mcp_disclosure_override: config.mcp_disclosure.as_deref()
            .map(|mode| super::builtin::mcp_disclosure_policy(Some(mode))),
        profile_name: args.bundle_name().into(),
        selectors,
        features,
        grant: GrantSummary {
            access: args.access,
            allowed_ops,
            allowed_plugins: None,
            read_only: args.read_only,
            allow_exec,
            core_preserve_exec_schema: args.core_preserve_exec_schema,
        },
        task_mode,
        standard_tools_explicit: args.standard_tools_explicit(),
        services,
        effective_level: config.effective_level(),
        active_policies,
        // Args contains requested paths. Verification results belong to runtime startup.
        verified_external_plugins: Vec::new(),
        approvals: Vec::new(),
    }
}

pub fn external_plugin(id: String, origin: Origin, module: ModuleRef) -> Plugin {
    Plugin {
        id,
        version: String::new(),
        kind: PluginKind::Adds,
        origin,
        modules: vec![module],
        requires_features: Default::default(),
        required_ops: Default::default(),
        dependencies: Vec::new(),
        after: Vec::new(),
        conflicts: Vec::new(),
        contributions: Vec::new(),
        budget: Default::default(),
        activation: Activation::WhenSelected,
    }
}

fn allowed_operations(
    args: &Args,
    config: &Config,
    services: &HostServices,
    allow_exec: bool,
    skills: bool,
) -> BTreeSet<OperationKind> {
    use OperationKind::*;

    let task_mode = args.task.is_some();
    let mut operations = BTreeSet::from([StateRead, FsRead]);
    if !args.read_only {
        operations.insert(FsWrite);
    }
    if allow_exec {
        operations.insert(ExecHost);
        if args.access == Access::Full
            || (cfg!(target_os = "macos")
                && args.access == Access::Hermetic
                && config.exec_network_loopback)
        {
            operations.insert(NetLoopback);
        }
    }
    if skills {
        operations.insert(SkillsLocal);
    }
    if cfg!(feature = "full") && !task_mode && args.access == Access::Full {
        operations.insert(McpClient);
        if cfg!(feature = "http") {
            operations.insert(NetHttpsFetch);
        }
    }
    if cfg!(feature = "full") && args.tui_ask_worker {
        operations.insert(UiAsk);
    }
    if cfg!(feature = "full") && !task_mode && services.contains("steer") {
        operations.insert(UiSteer);
    }
    if cfg!(feature = "full") && allow_exec && !config.parent_stdio && services.contains("secret") {
        operations.insert(SecretBroker);
    }
    operations
}

#[cfg(all(test, feature = "standard"))]
mod tests {
    use super::*;
    use crate::forms::{Feature, OperationKind, PluginSelector};

    fn parse(argv: &[&str]) -> Args {
        Args::parse_from(argv.iter().map(|arg| (*arg).to_owned()))
            .unwrap()
            .unwrap()
    }

    fn absolute(names: &[&str]) -> PluginSelector {
        PluginSelector::Absolute(names.iter().map(|name| (*name).to_owned()).collect())
    }

    #[test]
    fn selection_matrix() {
        let mut presets = vec!["minimum", "standard"];
        if cfg!(feature = "full") {
            presets.push("full");
        }
        let selections = [
            (None, None),
            (Some("none"), Some(&[][..])),
            (Some("workflow,patch"), Some(&["workflow", "patch"][..])),
            (Some("patch,workflow"), Some(&["patch", "workflow"][..])),
            (
                Some("-standard,-compaction,+workflow,+patch,-workflow,+workflow"),
                Some(&["patch", "workflow"][..]),
            ),
        ];
        for preset in presets {
            for read_only in [false, true] {
                for allow_exec in [false, true] {
                    for task in [false, true] {
                        for (selection, selected) in selections {
                            let mut argv = vec!["--preset", preset];
                            let access = if task { "hermetic" } else { "workspace" };
                            argv.extend(["--access", access]);
                            if read_only {
                                argv.push("--read-only");
                            }
                            if !allow_exec {
                                argv.push("--no-exec");
                            }
                            if task {
                                argv.extend(["--task", "task.json"]);
                            }
                            if let Some(selection) = selection {
                                argv.extend(["--extensions", selection]);
                            }
                            let args = parse(&argv);
                            let input =
                                resolution_input(&args, &Config::default(), &HostServices::new());
                            let expected = match selected {
                                None => vec![],
                                Some([]) => vec![PluginSelector::ResetNone],
                                Some(names) if preset != "minimum"
                                    && selection.is_some_and(|spec| spec.starts_with('-')) =>
                                {
                                    vec![absolute(&[&["source_gate", "coding_tools"], names].concat())]
                                }
                                Some(names) => vec![absolute(names)],
                            };
                            assert_eq!(input.profile_name, preset, "{argv:?}");
                            assert_eq!(input.selectors, expected, "{argv:?}");
                            assert_eq!(input.grant.access.as_str(), access, "{argv:?}");
                            assert_eq!(input.grant.read_only, read_only, "{argv:?}");
                            assert_eq!(
                                input.grant.allow_exec,
                                allow_exec && !read_only,
                                "{argv:?}"
                            );
                            assert_eq!(
                                input.grant.allowed_ops.contains(&OperationKind::FsWrite),
                                !read_only,
                                "{argv:?}",
                            );
                            assert_eq!(
                                input.grant.allowed_ops.contains(&OperationKind::ExecHost),
                                allow_exec && !read_only,
                                "{argv:?}",
                            );
                            assert_eq!(input.task_mode, task, "{argv:?}");
                            assert_eq!(
                                input.active_policies.contains("guidance"),
                                task,
                                "{argv:?}"
                            );
                        }
                    }
                }
            }
        }
    }

    #[test]
    fn task_narrowing_keeps_signed_selection_frozen_at_parse_time() {
        let config = Config::default();
        let services = HostServices::new();
        let mut implicit = parse(&["--preset", "standard", "--task", "task.json"]);
        let mut signed = parse(&[
            "--preset",
            "standard",
            "--task",
            "task.json",
            "--extensions",
            "+patch",
        ]);
        // These are the permission changes made by load_task for a read-only, no-exec task.
        for args in [&mut implicit, &mut signed] {
            args.read_only = true;
            args.allow_exec = false;
        }
        assert_eq!(implicit.selected_extensions(), ["source_gate", "coding_tools", "compaction", "standard"]);
        assert!(
            resolution_input(&implicit, &config, &services)
                .selectors
                .is_empty()
        );
        assert_eq!(signed.selected_extensions(), ["source_gate", "coding_tools", "compaction", "patch"]);
        let input = resolution_input(&signed, &config, &services);
        assert_eq!(input.selectors, [absolute(&["source_gate", "coding_tools", "compaction", "patch"])]);
        assert!(!input.grant.allow_exec);
    }

    #[cfg(feature = "full")]
    #[test]
    fn ui_skills_follow_the_loader_gate() {
        let config = Config::default();
        let services = HostServices::new();
        for (selection, expected) in [
            (None, vec![PluginSelector::Add("skills".into())]),
            (Some("none"), vec![PluginSelector::ResetNone]),
            (Some("patch"), vec![absolute(&["patch", "skills"])]),
            (Some("-skills"), vec![absolute(&["source_gate", "coding_tools", "compaction"])]),
        ] {
            let mut argv = vec!["--preset", "full", "--json", "-p", "prompt"];
            if let Some(selection) = selection {
                argv.extend(["--extensions", selection]);
            }
            let mut args = parse(&argv);
            // Reflect the Full parent worker flags without changing the test process environment.
            args.launched_by_hrns = true;
            args.ui_skills = true;
            args.parent_pid_marker = false;
            let input = resolution_input(&args, &config, &services);
            assert_eq!(input.selectors, expected, "{argv:?}");
        }
        let args = parse(&["--preset", "standard", "--task", "task.json"]);
        let input = resolution_input(&args, &config, &services);
        assert!(input.selectors.is_empty());
        assert!(
            !input
                .grant
                .allowed_ops
                .contains(&OperationKind::SkillsLocal)
        );
    }

    #[test]
    fn resolver_input_carries_features_services_and_policy() {
        let mut args = parse(&[
            "--preset",
            "minimum",
            "--access",
            "full",
            "--no-exec",
            "--extensions",
            "verify,patch",
            "--policy",
            "ask_when_needed",
        ]);
        args.core_preserve_exec_schema=true;
        let config = Config {
            boost: true,
            policy: args.policy.clone(),
            ..Default::default()
        };
        let services = HostServices::from(["test-service".into()]);
        let input = resolution_input(&args, &config, &services);
        assert_eq!(input.services, services);
        assert!(input.features.contains(&Feature::Standard));
        assert_eq!(
            input.features.contains(&Feature::Http),
            cfg!(feature = "http")
        );
        assert_eq!(
            input.features.contains(&Feature::Full),
            cfg!(feature = "full")
        );
        assert_eq!(
            input.features.contains(&Feature::Fan),
            cfg!(feature = "fan")
        );
        assert_eq!(
            input.features.contains(&Feature::NativeControl),
            cfg!(feature = "native-control")
        );
        assert_eq!(
            input.features.contains(&Feature::NativeOauth),
            cfg!(feature = "native-oauth")
        );
        assert_eq!(input.effective_level, 1);
        assert!(input.active_policies.contains("guidance"));
        assert!(input.active_policies.contains("ask_when_needed"));
        assert_eq!(input.selectors, [absolute(&["verify", "patch"])]);
        assert!(input.grant.core_preserve_exec_schema);
        assert!(!input.grant.allowed_ops.contains(&OperationKind::ExecHost));
    }

    #[cfg(not(feature = "full"))]
    #[test]
    fn standard_todo_parses_then_fails_during_load() {
        assert_eq!(standard_todo_load_error(None), "unknown built-in extension");
    }

    #[cfg(all(feature = "standard", not(feature = "full")))]
    #[test]
    fn standard_todo_reports_earlier_custom_core_error() {
        let error = standard_todo_load_error(Some("local ="));
        assert!(
            error.contains("syntax error") && error.contains("[string \"core\"]"),
            "{error}"
        );
    }

    #[cfg(not(feature = "full"))]
    fn standard_todo_load_error(core_source: Option<&str>) -> String {
        use std::{
            fs, os::unix::fs::DirBuilderExt, path::PathBuf, sync::atomic::AtomicBool,
            time::SystemTime,
        };

        struct Workspace(PathBuf);
        impl Drop for Workspace {
            fn drop(&mut self) {
                let _ = fs::remove_dir_all(&self.0);
            }
        }
        static CANCELLED: AtomicBool = AtomicBool::new(false);
        let stamp = SystemTime::now()
            .duration_since(SystemTime::UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root =
            std::env::temp_dir().join(format!("hrns-legacy-todo-{}-{stamp}", std::process::id()));
        fs::create_dir(&root).unwrap();
        let workspace = Workspace(root);
        fs::DirBuilder::new()
            .mode(0o700)
            .create(workspace.0.join(".hrns"))
            .unwrap();

        // Task mode prevents Runtime::new from consulting the user's locked-plugin inventory.
        let mut argv = vec![
            "--root",
            workspace.0.to_str().unwrap(),
            "--preset",
            "standard",
            "--task",
            "task.json",
            "--extensions",
            "+todo",
        ];
        if let Some(source) = core_source {
            fs::write(workspace.0.join("core.lua"), source).unwrap();
            argv.extend(["--lua-dir", workspace.0.to_str().unwrap()]);
        }
        let args = parse(&argv);
        assert_eq!(args.selected_extensions(), ["source_gate", "coding_tools", "compaction", "todo"]);
        match crate::runtime::Runtime::new(&args, Config::default(), &CANCELLED) {
            Ok(_) => panic!("Standard unexpectedly loaded +todo"),
            Err(error) => error.to_string(),
        }
    }
}
