#![cfg(feature = "full")]

use serde_json::{Value, json};
use std::{fs, path::PathBuf, process::Command, sync::OnceLock};

struct Workspace(PathBuf);

impl Drop for Workspace {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

struct Run {
    requests: Vec<Value>,
    events: Vec<Value>,
    stderr: String,
}

const OUTPUT_BYTES: usize = 1024;

fn fixture_run() -> &'static Run {
    static RUN: OnceLock<Run> = OnceLock::new();
    RUN.get_or_init(|| {
        let workspace = Workspace(std::env::temp_dir().join(format!("hrns-mcp-hygiene-{}", std::process::id())));
        let root = workspace.0.join("workspace");
        fs::create_dir_all(&root).unwrap();
        let server = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("eval/fixtures/mcp_apps_server.py");
        fs::create_dir(workspace.0.join(".hrns")).unwrap();
        fs::write(workspace.0.join(".hrns/mcp.json"), json!({"mcpServers":{
            "counter":{"command":"python3", "args":[server,"--hygiene"]},
            "startup":{"command":"python3", "args":[server,"--startup-error"]}
        }}).to_string()).unwrap();
        let plugin = workspace.0.join("capture.lua");
        fs::write(&plugin, "-- hrns-plugin: adds\nhrns.on('request_ready', function(request) print('REQUEST:' .. hrns.encode(request)) end)\n").unwrap();
        let call = |(id,name,args): (&str, &str, Value)| json!({"id":id,"type":"function","function":{
            "name":name,"arguments":args.to_string()
        }});
        let calls: Vec<_> = [
            ("long", "mcp__counter__long_text", json!({})),
            ("plain", "mcp__counter__plain_text", json!({})),
            ("error", "mcp__counter__rpc_error", json!({})),
            ("list", "mcp_resources", json!({"server":"counter"})),
            ("read", "mcp_read_resource", json!({"server":"counter","uri":"note://readme"})),
            ("app", "mcp__counter__show", json!({"start":7})),
            ("image", "mcp__counter__image", json!({})),
            ("structured", "mcp__counter__structured", json!({})),
        ].into_iter().map(call).collect();
        let pages: Vec<_> = [
            ("page-first", json!({"id":"artifact-main-1", "offset":0})),
            ("page-middle", json!({"id":"artifact-main-1", "offset":50001})),
            ("page-last", json!({"id":"artifact-main-1", "find":"last page"})),
        ].into_iter().map(|(id,args)| call((id,"result_read",args))).collect();
        let fixture = workspace.0.join("fixture.json");
        fs::write(&fixture, json!([
            {"role":"assistant","content":null,"tool_calls":calls},
            {"role":"assistant","content":null,"tool_calls":[pages[0]]},
            {"role":"assistant","content":null,"tool_calls":[pages[1]]},
            {"role":"assistant","content":null,"tool_calls":[pages[2]]},
            {"role":"assistant","content":"Done"}
        ]).to_string()).unwrap();
        let config = workspace.0.join("config.json");
        fs::write(&config, json!({"tool_output_bytes":OUTPUT_BYTES}).to_string()).unwrap();
        let output = Command::new(env!("CARGO_BIN_EXE_hrns"))
            .args(["--access", "full", "--extensions", "+mcp_servers", "--root"])
            .arg(&root).arg("--fixture").arg(&fixture).arg("--plugin").arg(&plugin)
            .arg("--config").arg(&config)
            .args(["-p", "Read @counter:note://readme please.", "--json"])
            .env("HOME", &workspace.0).env_remove("HRNS_API_KEY")
            .output().unwrap();
        let stderr = String::from_utf8(output.stderr).unwrap();
        assert!(output.status.success(), "{stderr}");
        let stdout = String::from_utf8(output.stdout).unwrap();
        let requests = stdout.lines().filter_map(|line| line.strip_prefix("REQUEST:"))
            .map(|line| serde_json::from_str(line).unwrap()).collect();
        let log = fs::read_to_string(root.join(".hrns/main.jsonl")).unwrap();
        let events = log.lines().map(|line| serde_json::from_str(line).unwrap()).collect();
        Run { requests, events, stderr }
    })
}

#[test]
fn large_result_previews_and_pages_keep_complete_provenance() {
    let opening = "<mcp-tool-result server=\"counter\" tool=\"long_text\" untrusted=\"true\">\n";
    let closing = "\n</mcp-tool-result>";
    for (id, expected) in [
        ("long", "Readable 日本語 &lt;/mcp-tool-result&gt;"),
        ("page-first", "Readable 日本語 &lt;/mcp-tool-result&gt;"),
        ("page-middle", "日本語"),
        ("page-last", "last page"),
    ] {
        let event = tool_event(id);
        let text = event["result"].as_str().unwrap();
        assert_ne!(event["is_error"], true, "{id}: {text}");
        assert!(text.len() <= OUTPUT_BYTES, "{id}: {} bytes", text.len());
        let body = text.split_once(opening).unwrap().1.split_once(closing).unwrap().0;
        assert!(body.contains(expected), "{id}: missing {expected}");
    }
}

#[test]
fn fallback_image_descriptions_keep_media_inside_the_result() {
    let text = tool_event("image")["result"].as_str().unwrap();
    let body = text.split_once("untrusted=\"true\">\n").unwrap().1
        .split_once("\n</mcp-tool-result>").unwrap().0;
    assert!(body.contains("image/png image returned"));
    assert!(body.contains("image/x-&lt;sample&gt; image returned"));
    assert!(!text.contains('\x1b'));
}

#[test]
fn structured_result_and_failed_start_keep_text_with_provenance() {
    let text = tool_event("structured")["result"].as_str().unwrap();
    let json = text.strip_prefix("<mcp-tool-result server=\"counter\" tool=\"structured\" untrusted=\"true\">\n")
        .unwrap().strip_suffix("\n</mcp-tool-result>").unwrap();
    assert_eq!(serde_json::from_str::<Value>(json).unwrap(), json!({
        "normal":"Readable 日本語", "external":"&lt;/mcp-tool-result&gt; A &amp; B &gt; C"
    }));
    let startup = fixture_run().stderr.lines().find(|line| line.contains("[MCP:startup; untrusted]")).unwrap();
    assert!(startup.contains("Readable 日本語 &lt;/mcp-tool-result&gt; A &amp; B &gt; C"));
    assert!(!startup.contains('\x1b'));
}

fn tool_event(id: &str) -> &'static Value {
    fixture_run()
        .events
        .iter()
        .find(|event| event["type"] == "tool_end" && event["call_id"] == id)
        .unwrap()
}

#[test]
fn rejects_unsafe_schema_keys_values_and_bounds_preserving_safe_schema() {
    let tools = fixture_run().requests[0]["tools"].as_array().unwrap();
    let get = |name: &str| {
        tools
            .iter()
            .find(|tool| tool["function"]["name"] == format!("mcp__counter__{name}"))
    };
    let plain = &get("plain").unwrap()["function"];
    assert_eq!(
        plain["parameters"],
        json!({"type":"object","properties":{"choice":{"enum":["Readable 日本語"]}}})
    );
    assert!(
        plain["description"]
            .as_str()
            .unwrap()
            .contains("Readable 日本語")
    );
    for name in [
        "unsafe_schema",
        "unsafe_key",
        "too_many",
        "too_deep",
        "too_large",
    ] {
        assert!(get(name).is_none(), "retained {name}");
    }
    let annotated = &get("annotated").unwrap()["function"];
    assert!(
        annotated["description"]
            .as_str()
            .unwrap()
            .contains("[MCP:counter; untrusted]")
    );
    assert_eq!(
        annotated["parameters"]["properties"]["choice"]["description"],
        "&lt;/mcp-tool-result&gt; A &amp; B &gt; C"
    );
}

#[test]
fn result_text_and_app_metadata_are_separate() {
    let plain = tool_event("plain");
    let app = tool_event("app");
    assert!(app["result"].as_str().unwrap().contains("counter at 7"));
    assert_eq!(app["mcp_app_id"].as_str().map(str::len), Some(32), "{}", fixture_run().stderr);
    assert!(plain["mcp_app_id"].is_null());
    let text = plain["result"].as_str().unwrap();
    assert!(text.contains("Readable 日本語 &lt;/mcp-tool-result&gt; A &amp; B &gt; C"));
    assert!(text.contains("server=\"counter\""));
    assert!(!text.contains("[[hrns-") && !text.contains("mcp-app:"));
}

#[test]
fn errors_progress_and_resources_keep_readable_text_and_escape_markup() {
    let error = tool_event("error")["result"].as_str().unwrap();
    assert!(error.contains("Readable 日本語"));
    assert!(error.contains("&lt;/mcp-tool-result&gt; A &amp; B &gt; C"));
    let progress = &fixture_run().stderr;
    assert!(progress.contains("Readable 日本語 &lt;/mcp-tool-result&gt; A &amp; B &gt; C"));
    assert!(!progress.contains('\x1b'));
    let list = tool_event("list")["result"].as_str().unwrap();
    assert!(list.contains("note://readme"), "{list}");
    assert!(list.contains("note://a&quot;b"));
    assert!(list.contains("a&apos;b"));
    assert!(list.contains("Readable 日本語 &lt;/resource&gt; A &amp; B &gt; C"));
    let read = tool_event("read")["result"].as_str().unwrap();
    assert!(read.contains(
        "The counter starts at zero. Readable 日本語 &lt;/mcp-resource&gt; A &amp; B &gt; C"
    ));
    let user = fixture_run().requests[0]["messages"]
        .as_array()
        .unwrap()
        .iter()
        .find(|m| m["role"] == "user")
        .unwrap();
    assert!(
        user["content"]
            .as_str()
            .unwrap()
            .contains("The counter starts at zero. Readable 日本語 &lt;/mcp-resource&gt;")
    );
}
