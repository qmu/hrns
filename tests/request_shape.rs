//! Frozen first-request evidence. Update a snapshot only when the corresponding
//! planned stage deliberately changes that request and its acceptance is met.
use serde_json::{json, Value};
use std::{
    fs,
    path::PathBuf,
    process::Command,
    sync::atomic::{AtomicU64, Ordering},
};

struct Temp(PathBuf);

/// Core names the workspace and OS in its first instruction; keep fixtures portable.
fn portable(mut value: Value, workspace: &std::path::Path) -> Value {
    // The hook observes Lua state before the provider removes host-only provenance.
    for message in value["messages"].as_array_mut().into_iter().flatten() {
        if let Some(fields) = message.as_object_mut() {
            fields.remove("_hrns_user_text_span");
            fields.remove("_hrns_original_input");
        }
    }
    let root = workspace.canonicalize().unwrap().to_string_lossy().into_owned();
    let text = serde_json::to_string(&value).unwrap()
        .replace(&root, "<workspace>")
        .replace(&format!("OS: {};", std::env::consts::OS), "OS: <os>;");
    serde_json::from_str(&text).unwrap()
}
const CAPTURE_PLUGIN: &str = "-- hrns-plugin: adds\nhrns.on('request_ready',function(request,state) print('SHAPE:'..hrns.encode({tools=request.tools,messages=request.messages}));print('CONFIG:'..hrns.encode(host.config)) end)\n";
impl Temp {
    fn new() -> Self {
        static NEXT: AtomicU64 = AtomicU64::new(0);
        let path = std::env::temp_dir().join(format!(
            "hrns-request-shape-{}-{}",
            std::process::id(),
            NEXT.fetch_add(1, Ordering::Relaxed)
        ));
        fs::create_dir_all(path.join("empty-workspace")).unwrap();
        Self(path)
    }
}
impl Drop for Temp {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn captured_request(preset: &str, flags: &[&str]) -> (Value, Value, Value) {
    let temp = Temp::new();
    let fixture = temp.0.join("fixture.json");
    let plugin = temp.0.join("capture.lua");
    fs::write(&fixture, r#"[{"role":"assistant","content":"ok"}]"#).unwrap();
    fs::write(&plugin, CAPTURE_PLUGIN).unwrap();
    let binary = env!("CARGO_BIN_EXE_hrns");
    let output = Command::new(binary)
        .arg("--root")
        .arg(temp.0.join("empty-workspace"))
        .args(["--preset", preset, "--fixture"])
        .arg(&fixture)
        .args(flags)
        .arg("--plugin")
        .arg(&plugin)
        .args(["-p", "x"])
        .env("HOME", &temp.0)
        .env_remove("HRNS_MODEL")
        .env_remove("HRNS_API_KEY")
        .output()
        .unwrap();
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    let text = String::from_utf8(output.stdout).unwrap();
    let line = text
        .lines()
        .find_map(|line| line.strip_prefix("SHAPE:"))
        .expect("request_ready capture");
    let request = portable(serde_json::from_str(line).unwrap(), &temp.0.join("empty-workspace"));
    let line = text
        .lines()
        .find_map(|line| line.strip_prefix("CONFIG:"))
        .expect("config capture");
    let mut config: Value = serde_json::from_str(line).unwrap();
    if preset == "full" {
        for key in ["context_bytes", "tool_output_bytes"] {
            config[key] = Value::String("<machine-dependent>".into());
        }
    }
    let listed = Command::new(binary)
        .arg("--root")
        .arg(temp.0.join("empty-workspace"))
        .args(["--preset", preset, "--list-tools"])
        .env("HOME", &temp.0)
        .output()
        .unwrap();
    assert!(
        listed.status.success(),
        "{}",
        String::from_utf8_lossy(&listed.stderr)
    );
    (
        request,
        serde_json::from_slice(&listed.stdout).unwrap(),
        config,
    )
}

#[cfg(feature = "standard")]
fn captured_task(preset: &str, writable: bool, partial_ceiling: bool) -> Value {
    use std::os::unix::fs::PermissionsExt;
    let temp = Temp::new();
    let workspace = temp.0.join("empty-workspace");
    let state = workspace.join(".hrns");
    fs::create_dir(&state).unwrap();
    fs::set_permissions(&state, fs::Permissions::from_mode(0o700)).unwrap();
    let task = temp.0.join("task.json");
    let fixture = temp.0.join("fixture.json");
    let plugin = temp.0.join("capture.lua");
    fs::write(
        &task,
        json!({"version":1,"id":"shape","invocation_id":"first",
        "objective":"Report.","capabilities":{"write":writable,"exec":writable}})
        .to_string(),
    )
    .unwrap();
    let finish = json!({"role":"assistant","tool_calls":[{"id":"f","type":"function",
        "function":{"name":"finish","arguments":json!({"status":"completed",
        "reason_code":"reported","summary":"Done.","handoff":"None.","changed_paths":[]}).to_string()}}]});
    fs::write(&fixture, json!([finish]).to_string()).unwrap();
    fs::write(&plugin, CAPTURE_PLUGIN).unwrap();
    let mut cmd = Command::new(env!("CARGO_BIN_EXE_hrns"));
    if partial_ceiling {
        let path = temp.0.canonicalize().unwrap().join("limited.json");
        fs::write(&path, json!({"schema_version":1,"name":"limited","extends":preset,
            "ceilings":{"max_system_prompt_bytes":1600}}).to_string()).unwrap();
        cmd.arg("--bundle").arg(path);
    } else {
        cmd.args(["--preset", preset]);
    }
    let output = cmd.arg("--root")
        .arg(&workspace)
        .arg("--task")
        .arg(&task)
        .arg("--fixture")
        .arg(&fixture)
        .arg("--plugin")
        .arg(&plugin)
        .arg("-p")
        .env("HOME", &temp.0)
        .env_remove("HRNS_API_KEY")
        .env_remove("HRNS_API_KEY_FILE")
        .env_remove("HRNS_MODEL")
        .output()
        .unwrap();
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    let text = String::from_utf8(output.stdout).unwrap();
    portable(serde_json::from_str(
        text.lines()
            .find_map(|line| line.strip_prefix("SHAPE:"))
            .expect("task request_ready capture"),
    )
    .unwrap(), &workspace)
}

#[test]
fn first_requests_and_tool_catalogs_are_frozen() {
    #[cfg(not(feature = "standard"))]
    let presets = vec![(
        "minimum",
        include_str!("fixtures/request_shape/minimum.json"),
        include_str!("fixtures/request_shape/minimum-tools.json"),
        include_str!("fixtures/request_shape/minimum-config.json"),
    )];
    #[cfg(all(feature = "standard", not(feature = "full")))]
    let presets = vec![(
        "standard",
        include_str!("fixtures/request_shape/standard.json"),
        include_str!("fixtures/request_shape/standard-tools.json"),
        include_str!("fixtures/request_shape/standard-config.json"),
    )];
    #[cfg(feature = "full")]
    let presets = vec![(
        "full",
        include_str!("fixtures/request_shape/full.json"),
        include_str!("fixtures/request_shape/full-tools.json"),
        include_str!("fixtures/request_shape/full-config.json"),
    )];
    for (preset, request_fixture, tools_fixture, config_fixture) in presets {
        let (request, listed, config) = captured_request(preset, &[]);
        // Invariant 1: the core request budget, for every tier.
        let tools = request["tools"].as_array().unwrap();
        assert!(tools.len() <= 5, "{preset}: {} tools", tools.len());
        assert!(serde_json::to_string(tools).unwrap().len() <= 3000, "{preset} tool definitions too large");
        let messages = request["messages"].as_array().unwrap();
        assert_eq!(messages.len(), 2, "{preset}: harness-written extra messages");
        let system = messages[0]["content"].as_str().unwrap().replace("<workspace>", "").replace("<os>", "");
        assert!(system.len() <= 1600, "{preset} first instruction is {} bytes", system.len());
        assert_eq!(
            request,
            serde_json::from_str::<Value>(request_fixture).unwrap(),
            "{preset} first request changed"
        );
        assert_eq!(
            listed,
            serde_json::from_str::<Value>(tools_fixture).unwrap(),
            "{preset} tool list changed"
        );
        assert_eq!(
            config,
            serde_json::from_str::<Value>(config_fixture).unwrap(),
            "{preset} default config changed"
        );
    }
}

#[cfg(feature = "standard")]
#[test]
fn legacy_skills_selection_keeps_the_same_bounded_standard_request() {
    for (flag, tool_count) in [("--read-only", 4), ("--no-exec", 6)] {
        let (implicit, _, _) = captured_request("standard", &[flag]);
        let (legacy, _, _) = captured_request(
            "standard",
            &[flag, "--extensions", "compaction,standard,skills"],
        );
        assert_eq!(legacy, implicit, "{flag}");
        let tools = legacy["tools"].as_array().unwrap();
        assert_eq!(tools.len(), tool_count, "{flag}");
        assert!(serde_json::to_vec(tools).unwrap().len() <= 3_000, "{flag}");
    }
}

#[cfg(feature = "standard")]
#[test]
fn task_requests_are_frozen_for_both_authority_shapes() {
    let preset = if cfg!(feature = "full") {
        "full"
    } else {
        "standard"
    };
    let fixtures = if cfg!(feature = "full") {
        (
            include_str!("fixtures/request_shape/full-task.json"),
            include_str!("fixtures/request_shape/full-task-readonly.json"),
        )
    } else {
        (
            include_str!("fixtures/request_shape/standard-task.json"),
            include_str!("fixtures/request_shape/standard-task-readonly.json"),
        )
    };
    assert_eq!(captured_task(preset, true, true), serde_json::from_str::<Value>(fixtures.0).unwrap());
    for (writable, expected) in [(true, fixtures.0), (false, fixtures.1)] {
        assert_eq!(
            captured_task(preset, writable, false),
            serde_json::from_str::<Value>(expected).unwrap(),
            "{preset} task shape changed (writable={writable})"
        );
    }
}

#[cfg(feature = "full")]
#[test]
fn ordinary_tui_worker_request_is_frozen() {
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let output = Command::new("python3")
        .args(["-m", "unittest", "test_native_replan_request_shape"])
        .current_dir(&root)
        .env("PYTHONPATH", root.join("eval"))
        .env("HRNS_TUI_BIN", env!("CARGO_BIN_EXE_hrns"))
        .output()
        .unwrap();
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
}
