#[path = "support/plugin_temp.rs"]
mod plugin_temp;

use std::{fs, path::Path, process::Command};

#[test]
fn builtin_lua_uses_named_policies() {
    for directory in ["lua", "examples", "recipes"] {
        for entry in fs::read_dir(Path::new(env!("CARGO_MANIFEST_DIR")).join(directory)).unwrap() {
            let path = entry.unwrap().path();
            if path.extension().is_some_and(|ext| ext == "lua") {
                let source = fs::read_to_string(&path).unwrap();
                for field in ["host.coding_agent", "host.preset"] {
                    assert!(!source.contains(field), "{} reads {field}", path.display());
                }
            }
        }
    }
}

#[test]
fn profiles_expose_independent_policy_rows_and_preserve_core_initialization() {
    let workspace = plugin_temp::Temp::new();
    let plugin = workspace.path().join("check.lua");
    let fixture = workspace.path().join("reply.json");
    fs::write(&fixture, r#"[{"role":"assistant","content":"ok"}]"#).unwrap();
    for (preset, status, scope) in [
        ("minimum", "completed", "none"),
        #[cfg(feature = "standard")]
        ("standard", "answered", "root"),
        #[cfg(feature = "full")]
        ("full", "answered", "all"),
    ] {
        fs::write(
            &plugin,
            format!(
                r#"-- hrns-plugin: adds
local p = hrns.policy
assert(p.core and p.verify == false and p.guidance == false)
assert(p.plain_reply_status == "{status}")
assert(p.pace_context == "{scope}" and p.rich_compaction == "{scope}")
assert(p.iteration_yield == {})
local changed = pcall(function() p.pace_context = "other" end)
assert(not changed and p.pace_context == "{scope}")
assert(not pcall(function() host.policy.plain_reply_status = "other" end))
assert(not pcall(rawset, host.policy, "plain_reply_status", "other"))
assert(not pcall(rawset, p, "plain_reply_status", "other"))
assert(host.policy.plain_reply_status == "{status}" and p.plain_reply_status == "{status}")
"#,
                preset != "minimum"
            ),
        )
        .unwrap();
        fs::create_dir(workspace.path().join(preset)).unwrap();
        let output = Command::new(env!("CARGO_BIN_EXE_hrns"))
            .args(["--preset", preset, "--root"])
            .arg(workspace.path().join(preset))
            .arg("--plugin")
            .arg(&plugin)
            .arg("--fixture")
            .arg(&fixture)
            .args(["--json", "-p", "x"])
            .env("HOME", workspace.path())
            .output()
            .unwrap();
        assert!(
            output.status.success(),
            "{preset}: {}",
            String::from_utf8_lossy(&output.stderr)
        );
        let stdout = String::from_utf8(output.stdout).unwrap();
        let done = stdout
            .lines()
            .filter_map(|line| serde_json::from_str::<serde_json::Value>(line).ok())
            .find(|frame| frame["event"]["type"] == "done")
            .expect("done event");
        assert_eq!(done["event"]["status"], status, "{preset}: {stdout}");
    }
}
