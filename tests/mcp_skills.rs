#![cfg(feature = "full")]

use serde_json::{Value, json};
use std::{fs, path::PathBuf, process::Command};

struct Workspace(PathBuf);

impl Workspace {
    fn new() -> Self {
        let mut nonce = [0; 8];
        getrandom::getrandom(&mut nonce).unwrap();
        let root = std::env::temp_dir().join(format!(
            "hrns-mcp-skills-{:016x}",
            u64::from_ne_bytes(nonce)
        ));
        use std::os::unix::fs::DirBuilderExt;
        fs::DirBuilder::new()
            .mode(0o700)
            .recursive(true)
            .create(root.join(".hrns"))
            .unwrap();
        Self(root)
    }
}

impl Drop for Workspace {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

#[test]
fn unapproved_skill_resource_cannot_be_read_as_a_generic_resource() {
    let workspace = Workspace::new();
    let root = &workspace.0;
    let fixture =
        PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("eval/fixtures/mcp_skills_server.py");
    let declarations = json!({"mcpServers":{
        "skills":{"command":"python3","args":[fixture,"--scratch",root]},
        "legacy":{"command":"python3","args":[fixture,"--scratch",root,"--legacy"]}
    }});
    fs::write(root.join(".hrns/mcp.json"), declarations.to_string()).unwrap();
    for (server, success) in [("skills", false), ("legacy", true)] {
        let replies = root.join("replies.json");
        let arguments = json!({"server":server,"uri":"skill://unknown/item.txt"});
        fs::write(
            &replies,
            json!([
                {"role":"assistant","content":null,"tool_calls":[{"id":"read","type":"function",
                    "function":{"name":"mcp_read_resource","arguments":arguments.to_string()}}]},
                {"role":"assistant","content":"Observed."}
            ])
            .to_string(),
        )
        .unwrap();
        let output = Command::new(env!("CARGO_BIN_EXE_hrns"))
            .args([
                "--preset",
                "full",
                "--access",
                "full",
                "--extensions",
                "+skills,+mcp_servers",
                "--root",
            ])
            .arg(root)
            .arg("--fixture")
            .arg(replies)
            .args(["--session", server, "-p", "Read the fixture resource."])
            .env("HOME", root)
            .env_remove("HRNS_API_KEY")
            .env_remove("HRNS_MODEL")
            .output()
            .unwrap();
        assert!(
            output.status.success(),
            "{}",
            String::from_utf8_lossy(&output.stderr)
        );
        let journal = fs::read_to_string(root.join(format!(".hrns/{server}.jsonl"))).unwrap();
        let result = journal
            .lines()
            .map(|line| serde_json::from_str::<Value>(line).unwrap())
            .find(|row| row["type"] == "tool_end" && row["call_id"] == "read")
            .unwrap();
        let text = result["result"].as_str().unwrap();
        if success {
            assert!(text.contains("ordinary legacy resource"));
        } else {
            assert!(text.contains("MCP skill resource is unavailable"));
            assert!(!journal.contains("Fixture body."));
            let requests = fs::read_to_string(root.join("requests.jsonl")).unwrap();
            assert!(
                !requests
                    .lines()
                    .map(|line| serde_json::from_str::<Value>(line).unwrap())
                    .any(|row| row["method"] == "resources/read")
            );
        }
    }
}
