//! Skips tests that need the native Linux task boundary on hosts that cannot build it.
//!
//! The probe runs the real `hrns` once with one `exec` call. A test is skipped only when that
//! command failed while creating the boundary's namespaces or mounts and the kernel refused it
//! (for example a container whose /proc cannot be mounted again, or restricted user namespaces).
//! Any other probe failure is not treated as unavailability, so the tests still run and report it.
//! On a host where the boundary works, the guarded tests run unchanged.

/// Error phrases written by `src/task_sandbox_linux.rs` while it builds the boundary.
#[cfg(target_os = "linux")]
const BUILDING: [&str; 3] = [
    "creating rootless task namespaces",
    "writing task user namespace map",
    "installing task filesystem boundary",
];
/// Kernel refusals that mean the host does not permit the boundary.
#[cfg(target_os = "linux")]
const REFUSED: [&str; 3] = ["Operation not permitted", "Permission denied", "No space left on device"];

/// Why this host cannot build the task boundary, or `None` when it can.
#[allow(dead_code)]
pub fn unavailable() -> Option<&'static str> {
    #[cfg(target_os = "linux")]
    {
        static REASON: std::sync::OnceLock<Option<String>> = std::sync::OnceLock::new();
        REASON.get_or_init(probe).as_deref()
    }
    #[cfg(not(target_os = "linux"))]
    {
        None
    }
}

#[cfg(target_os = "linux")]
fn probe() -> Option<String> {
    use std::{fs, os::unix::fs::DirBuilderExt};
    let base = std::env::temp_dir().join(format!("hrns-boundary-probe-{}", std::process::id()));
    let root = base.join("workspace");
    fs::DirBuilder::new().recursive(true).mode(0o700).create(&root).unwrap();
    let fixture = base.join("fixture.json");
    fs::write(&fixture, serde_json::json!([
        {"role":"assistant","content":null,"tool_calls":[{"id":"probe","type":"function",
            "function":{"name":"exec","arguments":"{\"command\":\"printf ok > probe.txt\"}"}}]},
        {"role":"assistant","content":"Done."}
    ]).to_string()).unwrap();
    let output = std::process::Command::new(env!("CARGO_BIN_EXE_hrns"))
        .arg("--root").arg(&root).args(["--access", "hermetic", "--fixture"]).arg(&fixture)
        .args(["-p", "probe the task boundary"])
        .env_remove("HRNS_API_KEY").env_remove("HRNS_API_KEY_FILE")
        .env_remove("HRNS_MODEL").env_remove("HRNS_BASE_URL")
        .output().unwrap();
    let ran = fs::read_to_string(root.join("probe.txt")).is_ok_and(|text| text == "ok");
    let mut text = String::from_utf8_lossy(&output.stdout).into_owned();
    text.push_str(&String::from_utf8_lossy(&output.stderr));
    collect(&root.join(".hrns"), &mut text);
    let _ = fs::remove_dir_all(&base);
    if ran { return None; }
    reason(&text)
}

#[cfg(target_os = "linux")]
fn collect(dir: &std::path::Path, text: &mut String) {
    let Ok(entries) = std::fs::read_dir(dir) else { return };
    for entry in entries.flatten() {
        let path = entry.path();
        if path.is_dir() { collect(&path, text); }
        else if let Ok(bytes) = std::fs::read(&path) { text.push_str(&String::from_utf8_lossy(&bytes)); }
    }
}

/// The boundary-building error in `text`, if the kernel refused it.
#[cfg(target_os = "linux")]
fn reason(text: &str) -> Option<String> {
    let start = BUILDING.iter().filter_map(|phrase| text.find(phrase)).min()?;
    let rest = &text[start..];
    let end = [rest.find('"'), rest.find('\n'), rest.find("\\n")].into_iter().flatten()
        .min().unwrap_or(rest.len());
    let line: String = rest[..end].chars().take(400).collect();
    // A plain bind over a locked child mount can fail with EINVAL in a container.
    let locked_bind = line.starts_with("installing task filesystem boundary (flags=0x1000, fs=bind/remount): Invalid argument");
    (locked_bind || REFUSED.iter().any(|refusal| line.contains(refusal))).then_some(line)
}

/// Return from the current test, printing why, when the task boundary cannot be built here.
/// The note is written to stderr directly so that libtest's output capture does not hide it.
#[allow(unused_macros)]
macro_rules! skip_without_task_boundary {
    () => {
        if let Some(reason) = task_boundary::unavailable() {
            use std::io::Write as _;
            let test = std::thread::current().name().unwrap_or("test").to_owned();
            let _ = writeln!(std::io::stderr(),
                "skipped {test}: this host cannot build the native task boundary ({reason})");
            return;
        }
    };
}
