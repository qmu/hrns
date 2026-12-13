#![cfg(not(feature = "http"))]
use std::{fs, process::Command};

#[test]
fn missing_transport_does_not_read_credentials_or_fall_back_to_http() {
    let root = std::env::temp_dir().join(format!("hrns-broker-only-{}", std::process::id()));
    fs::create_dir(&root).unwrap();
    let output = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .arg("--root")
        .arg(&root)
        .args([
            "--model",
            "test",
            "--base-url",
            "http://127.0.0.1:1/v1",
            "-p",
            "go",
        ])
        .env("HRNS_API_KEY", "SECRET_MUST_NOT_BE_READ")
        .env("HRNS_API_KEY_FILE", root.join("must-not-open"))
        .output()
        .unwrap();
    let text = format!(
        "{}{}",
        String::from_utf8_lossy(&output.stdout),
        String::from_utf8_lossy(&output.stderr)
    );
    assert!(!output.status.success());
    assert!(text.contains("HTTP provider is not compiled in"), "{text}");
    assert!(!text.contains("SECRET_MUST_NOT_BE_READ"));
    assert!(!text.contains("set only one"));
    fs::remove_dir_all(root).unwrap();
}
