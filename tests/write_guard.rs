#![cfg(feature = "full")]
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{fs, io::Read, os::unix::fs::symlink, process::Command};

#[test]
fn full_write_guard_checks_complete_bytes_before_atomic_replacement() {
    let nonce = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH).unwrap().as_nanos();
    let root = std::env::temp_dir().join(format!("hrns-write-guard-{}-{nonce}", std::process::id()));
    fs::create_dir_all(root.join("ws")).unwrap();
    let original = b"before\0\xff\n";
    let digest = format!("{:x}", Sha256::digest(original));
    let cases = [
        ("matching binary bytes", Some(original.as_slice()), Some(digest.clone()), true),
        ("mismatch", Some(original.as_slice()), Some("0".repeat(64)), false),
        ("uppercase", Some(original.as_slice()), Some(digest.to_uppercase()), false),
        ("short", Some(original.as_slice()), Some("a".repeat(63)), false),
        ("long", Some(original.as_slice()), Some("a".repeat(65)), false),
        ("nonhex", Some(original.as_slice()), Some("g".repeat(64)), false),
        ("empty guard", Some(original.as_slice()), Some(String::new()), false),
        ("missing", None, Some(digest.clone()), false),
        ("unguarded create", None, None, true),
        ("unguarded replace", Some(original.as_slice()), None, true),
    ];
    for (name, initial, guard, accepted) in cases {
        let target = root.join("ws/target");
        let _ = fs::remove_file(&target);
        if let Some(bytes) = initial {
            fs::write(&target, bytes).unwrap();
        }
        let mut old_file = initial.map(|_| fs::File::open(&target).unwrap());
        let mut args = json!({"path":"target", "content":"after\n"});
        if let Some(guard) = guard { args["expected_sha256"] = json!(guard); }
        let fixture = json!([
            {"choices":[{"message":{"role":"assistant","tool_calls":[{"id":"guard","type":"function","function":{"name":"write","arguments":args.to_string()}}]},"finish_reason":"tool_calls"}]},
            {"choices":[{"message":{"role":"assistant","content":"done"},"finish_reason":"stop"}]}
        ]);
        fs::write(root.join("fixture.json"), fixture.to_string()).unwrap();
        let output = Command::new(env!("CARGO_BIN_EXE_hrns"))
            .args(["-p", "--json", "--preset", "full", "--root"])
            .arg(root.join("ws")).arg("--fixture").arg(root.join("fixture.json"))
            .arg("write guarded file").env("HOME", &root).env("PATH", "").output().unwrap();
        assert!(output.status.success(), "{name}: {}", String::from_utf8_lossy(&output.stderr));
        let events: Vec<Value> = String::from_utf8_lossy(&output.stdout).lines()
            .filter_map(|line| serde_json::from_str(line).ok()).collect();
        let result = events.iter().find(|v| v["event"]["type"] == "tool_end")
            .unwrap_or_else(|| panic!("{name}: missing tool_end"));
        // Core write reports success as text and a refusal as a JSON error.
        let body = result["event"]["result"].as_str().unwrap();
        assert_eq!(!body.starts_with("{\"error\""), accepted, "{name}: {body}");
        if accepted {
            assert_eq!(fs::read(&target).unwrap(), b"after\n", "{name}");
        } else {
            assert_eq!(fs::read(&target).ok().as_deref(), initial, "{name}");
        }
        if let Some(bytes) = initial {
            let mut old_bytes = Vec::new();
            old_file.as_mut().unwrap().read_to_end(&mut old_bytes).unwrap();
            assert_eq!(old_bytes, bytes, "{name}: replacement must not modify old inode");
        }
    }
    // A matching digest must not allow following a symlink out of the root.
    fs::write(root.join("outside"), original).unwrap();
    fs::remove_file(root.join("ws/target")).unwrap();
    symlink(root.join("outside"), root.join("ws/target")).unwrap();
    let fixture = json!([
        {"choices":[{"message":{"role":"assistant","tool_calls":[{"id":"guard","type":"function","function":{"name":"write","arguments":json!({"path":"target","content":"escaped","expected_sha256":digest}).to_string()}}]},"finish_reason":"tool_calls"}]},
        {"choices":[{"message":{"role":"assistant","content":"done"},"finish_reason":"stop"}]}
    ]);
    fs::write(root.join("fixture.json"), fixture.to_string()).unwrap();
    let output = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .args(["-p", "--json", "--preset", "full", "--root"]).arg(root.join("ws"))
        .arg("--fixture").arg(root.join("fixture.json")).arg("go")
        .env("HOME", &root).env("PATH", "").output().unwrap();
    assert!(output.status.success(), "{}", String::from_utf8_lossy(&output.stderr));
    assert_eq!(fs::read(root.join("outside")).unwrap(), original);
    assert!(fs::symlink_metadata(root.join("ws/target")).unwrap().file_type().is_symlink());
    fs::remove_dir_all(root).unwrap();
}
