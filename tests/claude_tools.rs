#![cfg(feature = "full")]
//! The MCP bridge that shows hrns tools to `claude` as native tools.
use serde_json::{Value, json};
use std::io::{BufRead, BufReader, Write};
use std::os::unix::net::UnixListener;
use std::process::{Command, Stdio};

#[test]
fn the_bridge_lists_hrns_tools_and_hands_a_call_to_the_broker() {
    // Claude via hrns spent about 114 output tokens per tool call wrapping it in a JSON answer and
    // wrote its final answer twice; native tool calls cost about 24 and answer once.
    let dir = std::env::temp_dir().join(format!("hrns-claude-tools-{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let socket = dir.join("bridge.sock");
    let listener = UnixListener::bind(&socket).unwrap();
    std::fs::write(dir.join("tools.json"), json!([{"name":"exec","description":"Run","inputSchema":{"type":"object"}}]).to_string()).unwrap();
    let broker = std::thread::spawn(move || {
        let (stream, _) = listener.accept().unwrap();
        let mut line = String::new();
        BufReader::new(stream.try_clone().unwrap()).read_line(&mut line).unwrap();
        let request: Value = serde_json::from_str(&line).unwrap();
        writeln!(&stream, "{}", json!({"text": format!("ran {}", request["arguments"]["command"].as_str().unwrap()), "is_error": false})).unwrap();
        request
    });
    let mut bridge = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .args(["control", "mcp-bridge"]).arg(&socket).arg(dir.join("tools.json"))
        .stdin(Stdio::piped()).stdout(Stdio::piped()).spawn().unwrap();
    let mut stdin = bridge.stdin.take().unwrap();
    let mut out = BufReader::new(bridge.stdout.take().unwrap());
    let mut ask = |message: Value| -> Value {
        writeln!(stdin, "{message}").unwrap();
        let mut line = String::new();
        out.read_line(&mut line).unwrap();
        serde_json::from_str(&line).unwrap()
    };
    let init = ask(json!({"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18"}}));
    assert_eq!(init["result"]["protocolVersion"], "2025-06-18");
    let listed = ask(json!({"jsonrpc":"2.0","id":2,"method":"tools/list"}));
    assert_eq!(listed["result"]["tools"][0]["name"], "exec");
    let called = ask(json!({"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"exec",
        "arguments":{"command":"ls"},"_meta":{"claudecode/toolUseId":"toolu_1"}}}));
    assert_eq!(called["result"]["content"][0]["text"], "ran ls");
    assert_eq!(called["result"]["isError"], false);
    let request = broker.join().unwrap();
    assert_eq!(request["id"], "toolu_1");
    assert_eq!(request["name"], "exec");
    drop(stdin);
    bridge.wait().unwrap();
    std::fs::remove_dir_all(&dir).unwrap();
}
