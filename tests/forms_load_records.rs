//! Golden load order from the existing CLI loader, observed at request_ready.
use serde_json::{Value, json};
use std::{
    fs,
    os::unix::fs::{DirBuilderExt, PermissionsExt},
    path::PathBuf,
    process::Command,
    sync::atomic::{AtomicU64, Ordering},
};

const CAPTURE_PLUGIN: &str = r#"-- hrns-plugin: adds
hrns.on('request_ready', function()
    print('LOAD_RECORD:' .. hrns.encode(hrns._load_record))
end)
"#;

struct Temp(PathBuf);

impl Temp {
    fn new() -> Self {
        static NEXT: AtomicU64 = AtomicU64::new(0);
        loop {
            let path = std::env::temp_dir().join(format!(
                "hrns-forms-load-records-{}-{}",
                std::process::id(),
                NEXT.fetch_add(1, Ordering::Relaxed),
            ));
            match fs::DirBuilder::new().mode(0o700).create(&path) {
                Ok(()) => return Self(path),
                Err(error) if error.kind() == std::io::ErrorKind::AlreadyExists => continue,
                Err(error) => panic!("create {}: {error}", path.display()),
            }
        }
    }
}

impl Drop for Temp {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

// Feature predicates let the same snapshots serve default Standard, Standard-only,
// and Full. For example, Full's headless default is still the Standard preset.
fn feature_enabled(name: &str) -> bool {
    match name {
        "standard" => cfg!(feature = "standard"),
        "full" => cfg!(feature = "full"),
        _ => panic!("unknown load record feature {name}"),
    }
}

fn applies(case: &Value) -> bool {
    let features = &case["features"];
    strings(&features["required"])
        .into_iter()
        .all(feature_enabled)
        && !strings(&features["excluded"])
            .into_iter()
            .any(feature_enabled)
}

fn strings(value: &Value) -> Vec<&str> {
    value
        .as_array()
        .unwrap()
        .iter()
        .map(|item| item.as_str().unwrap())
        .collect()
}

fn cases() -> Vec<Value> {
    serde_json::from_str(include_str!("fixtures/forms/load_records.json")).unwrap()
}

fn captured_load_record(name: &str, argv: &[&str]) -> Vec<String> {
    let temp = Temp::new();
    let home = temp.0.join("home");
    fs::create_dir(&home).unwrap();
    let workspace = temp.0.join("workspace");
    fs::create_dir(&workspace).unwrap();
    fs::write(temp.0.join("capture.lua"), CAPTURE_PLUGIN).unwrap();
    let response = if let Some(task_flag) = argv.iter().position(|arg| *arg == "--task") {
        let task_file = argv[task_flag + 1];
        let (write, exec) = match task_file {
            "task-writable.json" => (true, true),
            "task-readonly.json" => (false, false),
            "task-no-exec.json" => (true, false),
            _ => panic!("{name}: unknown task input {task_file}"),
        };
        let state = workspace.join(".hrns");
        fs::create_dir(&state).unwrap();
        fs::set_permissions(&state, fs::Permissions::from_mode(0o700)).unwrap();
        fs::write(
            temp.0.join(task_file),
            json!({"version": 1, "id": "load-record", "invocation_id": "first",
                "objective": "Report.", "capabilities": {"write": write, "exec": exec}})
            .to_string(),
        )
        .unwrap();
        let finish = json!({"status": "completed", "reason_code": "reported",
            "summary": "Done.", "handoff": "None.", "changed_paths": []});
        json!([{"role": "assistant", "tool_calls": [{"id": "finish", "type": "function",
            "function": {"name": "finish", "arguments": finish.to_string()}}]}])
    } else {
        json!([{"role": "assistant", "content": "ok"}])
    };
    fs::write(temp.0.join("response.json"), response.to_string()).unwrap();

    if argv.contains(&"--continue"){
        let setup=Command::new(env!("CARGO_BIN_EXE_hrns")).current_dir(&temp.0)
            .env_clear().env("HOME",&home).env("PATH","/usr/bin:/bin")
            .args(&argv[..argv.len()-2]).args(["-p","x"]).output().unwrap();
        assert!(setup.status.success(),"{setup:?}");
    }
    let output = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .current_dir(&temp.0)
        .args(argv)
        .env_clear()
        .env("HOME", &home)
        .env("PATH", "/usr/bin:/bin")
        .output()
        .unwrap();
    let stdout = String::from_utf8(output.stdout).unwrap();
    let stderr = String::from_utf8_lossy(&output.stderr);
    assert!(
        output.status.success(),
        "{name}: {}\nstdout: {stdout}\nstderr: {stderr}",
        output.status
    );
    let mut records = stdout
        .lines()
        .filter_map(|line| line.strip_prefix("LOAD_RECORD:"));
    let record = records.next().unwrap_or_else(|| {
        panic!("{name}: missing load record\nstdout: {stdout}\nstderr: {stderr}")
    });
    assert!(records.next().is_none(), "{name}: multiple load records");
    serde_json::from_str(record).unwrap_or_else(|error| panic!("{name}: {error}: {record}"))
}

#[test]
fn current_loader_matches_golden_records() {
    let cases = cases();
    assert!(cases.len() >= 20);
    let mut applicable = 0;
    let mut differences = Vec::new();
    for case in cases.iter().filter(|case| applies(case)) {
        applicable += 1;
        let name = case["name"].as_str().unwrap();
        let actual = captured_load_record(name, &strings(&case["argv"]));
        let expected = strings(&case["expected"]);
        if actual != expected {
            differences.push(format!(
                "{name}: expected {expected:?}, recorded {actual:?}"
            ));
        }
    }
    assert!(applicable > 0, "no golden records for this build");
    assert!(differences.is_empty(), "{}", differences.join("\n"));
}

#[test]
fn only_profile_default_tools_expand_to_the_split_modules() {
    for case in cases() {
        let argv = strings(&case["argv"]);
        let value_of = |flag| argv.windows(2).find(|pair| pair[0] == flag).map(|pair| pair[1]);
        let default_profile = case["name"] == "implicit-standard";
        let standard_or_full = default_profile || matches!(value_of("--preset"), Some("standard" | "full"));
        let uses_defaults = value_of("--extensions")
            .is_none_or(|value| value.starts_with(['+', '-']));
        let modules = strings(&case["expected"]);
        let start = modules.iter().position(|name| *name == "tools").unwrap();
        let split = if standard_or_full && uses_defaults {
            &["tools", "source_gate", "coding_tools"][..]
        } else {
            &["tools"][..]
        };
        assert_eq!(&modules[start..start + split.len()], split, "{}", case["name"]);
        for (index, name) in modules.iter().enumerate() {
            if matches!(*name, "source_gate" | "coding_tools") {
                assert!((start + 1..start + split.len()).contains(&index), "{}", case["name"]);
            }
        }
    }
}

#[cfg(feature = "standard")]
#[test]
fn captures_extension_order_and_removal() {
    let cases = cases();
    let baseline = cases
        .iter()
        .find(|case| case["name"] == "standard-absolute-memory-workflow")
        .unwrap();
    assert!(applies(baseline));
    let mut argv = strings(&baseline["argv"]);
    let extension_value = argv.iter().position(|arg| *arg == "--extensions").unwrap() + 1;
    let original = captured_load_record("original order", &argv);
    argv[extension_value] = "workflow,memory";
    let reversed = captured_load_record("reversed order", &argv);
    assert_eq!(reversed.len(), original.len());
    assert_ne!(reversed, original);

    argv[extension_value] = "memory";
    let shortened = captured_load_record("removed workflow", &argv);
    assert_eq!(shortened.len() + 1, original.len());
}
