//! Run the CLI, its native control broker and an offline DevTools pipe fixture.
#![cfg(feature = "full")]

#[test]
#[cfg(feature = "evaluation-compat")]
fn scripted_browser_and_responses_endpoint() {
    let status = std::process::Command::new("python3")
        .arg("eval/test_native_computer_use.py")
        .env("HRNS_SECRET_BIN", env!("CARGO_BIN_EXE_hrns"))
        .env("PYTHONDONTWRITEBYTECODE", "1")
        .status()
        .unwrap();
    assert!(status.success());
}

#[test]
fn only_full_parent_with_browser_policy_can_register_tool() {
    use serde_json::json;
    use std::fs;
    use std::os::unix::fs::PermissionsExt;
    let base = std::env::temp_dir().join(format!("hrns-computer-catalog-{}", std::process::id()));
    fs::create_dir(&base).unwrap();
    struct Cleanup(std::path::PathBuf);
    impl Drop for Cleanup {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }
    let _cleanup = Cleanup(base.clone());
    let work = base.join("workspace");
    fs::create_dir(&work).unwrap();
    let policy = base.join("policy");
    fs::write(&policy,json!({"version":1,"secrets":{},"actions":{"fixture":{"origins":["https://fixture.invalid"],"secrets":[]}}}).to_string()).unwrap();
    fs::set_permissions(&policy, fs::Permissions::from_mode(0o600)).unwrap();
    let image = format!("sha256:{}", "1".repeat(64));
    let docker = json!({"program":"/fixture/docker","images":[image],"browser":{"image":image,"program":"/fixture/chrome"}});
    let full = json!({"secret_broker":policy,"docker":docker});
    for (access, extensions, config, expected) in [
        ("full", "+computer_use", full.clone(), true),
        ("workspace", "+computer_use", full.clone(), false),
        ("full", "none", full, false),
        ("full", "+computer_use", json!({"docker":docker}), false),
        (
            "full",
            "+computer_use",
            json!({"secret_broker":policy}),
            false,
        ),
    ] {
        let path = base.join("config.json");
        fs::write(&path, config.to_string()).unwrap();
        let out = std::process::Command::new(env!("CARGO_BIN_EXE_hrns"))
            .args([
                "--list-tools",
                "--preset",
                "full",
                "--access",
                access,
                "--extensions",
                extensions,
                "--config",
            ])
            .arg(path)
            .arg("--root")
            .arg(&work)
            .env("HOME", &base)
            .output()
            .unwrap();
        assert!(
            out.status.success(),
            "{}",
            String::from_utf8_lossy(&out.stderr)
        );
        assert_eq!(
            String::from_utf8_lossy(&out.stdout).contains("operate_browser"),
            expected,
            "{access} {config}"
        );
    }
}
