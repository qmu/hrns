//! Contracts for resolving the Lua harness independently of the runtime loader.

pub mod builtin;
pub mod bundle_store;
pub mod legacy;
pub mod resolver;
pub(crate) mod policy_modules;
mod types;

pub use types::*;

#[cfg(test)]
mod parity {
    use super::*;
    use crate::config::{Args, Config, TaskInput};
    use serde_json::Value;

    fn strings(value: &Value) -> Vec<&str> {
        value
            .as_array()
            .unwrap()
            .iter()
            .map(|item| item.as_str().unwrap())
            .collect()
    }

    fn feature_enabled(name: &str) -> bool {
        match name {
            "http" => cfg!(feature = "http"),
            "standard" => cfg!(feature = "standard"),
            "fan" => cfg!(feature = "fan"),
            "native-control" => cfg!(feature = "native-control"),
            "native-oauth" => cfg!(feature = "native-oauth"),
            "full" => cfg!(feature = "full"),
            _ => panic!("unknown golden feature {name}"),
        }
    }

    fn parse(argv: &[&str]) -> Args {
        Args::parse_from(argv.iter().copied().map(str::to_owned))
            .unwrap()
            .unwrap()
    }

    fn capture_input(argv: &[&str]) -> ResolutionInput {
        let mut args = parse(argv);
        args.core_preserve_exec_schema=args.resume && !args.allow_exec;
        let mut config = Config {
            policy: args.policy.clone(),
            ..Config::default()
        };
        // The CLI loads these capabilities after parsing signed extension selections.
        if let Some(TaskInput::Path(path)) = &args.task {
            let (write, exec) = match path.to_str().unwrap() {
                "task-writable.json" => (true, true),
                "task-readonly.json" => (false, false),
                "task-no-exec.json" => (true, false),
                other => panic!("unknown golden task {other}"),
            };
            let task = crate::task::Task::parse(
                serde_json::json!({"version": 1, "id": "load-record", "invocation_id": "first",
                    "objective": "Report.", "capabilities": {"write": write, "exec": exec}}),
                &mut config,
            )
            .unwrap();
            args.read_only |= !task.write;
            args.allow_exec &= task.exec;
        } else {
            assert!(args.task.is_none(), "unexpected golden task input");
        }
        // The captures use an empty home and headless fixtures. No broker, notes
        // callback, browser configuration, applied workflow or native goal is present.
        with_capture_plugin(&args, &config, &HostServices::new())
    }

    fn with_capture_plugin(
        args: &Args,
        config: &Config,
        services: &HostServices,
    ) -> ResolutionInput {
        let mut input = legacy::resolution_input(args, config, services);
        for path in &args.plugin {
            assert_eq!(path.to_str(), Some("capture.lua"), "unknown golden plugin");
            let label = format!("plugin:{}", path.display());
            input.verified_external_plugins.push(Plugin {
                id: label.clone(),
                version: String::new(),
                kind: PluginKind::Adds,
                origin: Origin::ExplicitCliPlugin {
                    path: path.display().to_string(),
                },
                modules: vec![ModuleRef {
                    name: label,
                    source: ModuleSource::File(path.clone()),
                }],
                requires_features: Default::default(),
                required_ops: Default::default(),
                dependencies: Vec::new(),
                after: Vec::new(),
                conflicts: Vec::new(),
                // capture.lua observes request_ready without adding request contributions.
                contributions: Vec::new(),
                budget: PluginBudgetLimit::default(),
                activation: Activation::WhenSelected,
            });
        }
        input
    }

    #[test]
    fn ordered_modules_match_golden_load_records() {
        let cases: Vec<Value> =
            serde_json::from_str(include_str!("../../tests/fixtures/forms/load_records.json"))
                .unwrap();
        let registry = builtin::builtin_plugins();
        let profiles = builtin::builtin_profiles();
        let mut applicable = 0;
        let mut differences = Vec::new();
        for case in cases {
            let predicates = &case["features"];
            if !strings(&predicates["required"])
                .into_iter()
                .all(feature_enabled)
                || strings(&predicates["excluded"])
                    .into_iter()
                    .any(feature_enabled)
            {
                continue;
            }
            applicable += 1;
            let name = case["name"].as_str().unwrap();
            let input = capture_input(&strings(&case["argv"]));
            let expected = strings(&case["expected"]);
            match resolver::resolve(&input, &registry, &profiles) {
                Ok((plan, _)) if plan.ordered_modules == expected => {}
                Ok((plan, _)) => differences.push(format!(
                    "{name}: expected {expected:?}, resolved {:?}",
                    plan.ordered_modules
                )),
                Err(error) => differences.push(format!("{name}: {error}")),
            }
        }
        assert!(applicable > 0, "no golden records for this build");
        assert!(differences.is_empty(), "{}", differences.join("\n"));
    }

    #[cfg(feature = "full")]
    #[test]
    fn full_build_resolves_mcp_policy_for_headless_presets() {
        for preset in ["minimum", "standard", "full"] {
            for selected in [false, true] {
                let mut argv = vec!["--preset", preset, "--access", "full", "-p", "x"];
                if selected {
                    argv.extend(["--extensions", "+mcp_servers"]);
                }
                let args = parse(&argv);
                let input = legacy::resolution_input(&args, &Config::default(), &HostServices::new());
                let (plan, _) = resolver::resolve(&input, &builtin::builtin_plugins(), &builtin::builtin_profiles()).unwrap();
                assert_eq!(plan.disclosure.get("mcp_servers").copied(),
                    selected.then_some(builtin::MCP_DISCLOSURE));
            }
        }
    }

    #[cfg(feature = "full")]
    #[test]
    fn host_results_control_full_loader_overlays() {
        let argv = [
            "--preset",
            "full",
            "--plugin",
            "capture.lua",
            "--append-system-prompt",
            "Capture.",
            "--flow",
            "flow.json",
            "--live-plugin",
            "live.lua",
            "--candidate-validator",
            "validator",
            "-p",
            "x",
        ];
        let mut config = Config::default();
        config.docker = serde_json::json!({"browser": {}});
        let services = HostServices::from([
            "secret".into(),
            "steer".into(),
            "operator-flow".into(),
            "goal".into(),
        ]);
        let registry = builtin::builtin_plugins();
        let profiles = builtin::builtin_profiles();
        let modules = |extensions, services: &HostServices| {
            let args = parse(&[&["--extensions", extensions][..], &argv].concat());
            let input = with_capture_plugin(&args, &config, services);
            resolver::resolve(&input, &registry, &profiles)
                .unwrap()
                .0
                .ordered_modules
        };

        let mut absent_after_plugins = services.clone();
        absent_after_plugins.insert("browser_run_unregistered".into());
        assert_eq!(
            modules("flow,broker", &absent_after_plugins),
            [
                "core",
                "model",
                "tools",
                "flow",
                "broker",
                "steer",
                "append_system_prompt",
                "plugin:capture.lua",
                "recipe:browser",
                "operator-flow",
                "live",
                "goal",
                "goal_quantum",
            ]
        );
        assert_eq!(
            modules("flow", &absent_after_plugins),
            [
                "core",
                "model",
                "tools",
                "flow",
                "steer",
                "append_system_prompt",
                "plugin:capture.lua",
                "recipe:browser",
                "operator-flow",
                "live",
                "goal",
                "goal_quantum",
            ]
        );
        assert_eq!(
            modules("flow,broker", &services),
            [
                "core",
                "model",
                "tools",
                "flow",
                "broker",
                "steer",
                "append_system_prompt",
                "plugin:capture.lua",
                "operator-flow",
                "live",
                "goal",
                "goal_quantum",
            ]
        );
        absent_after_plugins.remove("secret");
        assert_eq!(
            modules("flow,broker", &absent_after_plugins),
            [
                "core",
                "model",
                "tools",
                "flow",
                "steer",
                "append_system_prompt",
                "plugin:capture.lua",
                "operator-flow",
                "live",
                "goal",
                "goal_quantum",
            ]
        );
    }
}
