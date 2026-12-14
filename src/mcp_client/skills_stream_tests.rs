use super::*;
use crate::mcp_security::dispatcher;

#[test]
fn mcp_skill_stream_accepts_escaped_text_and_checks_wire_and_decoded_limits() {
    let bytes = vec![0; 5 * 1024 * 1024];
    let wire = format!(
        r#"{{"id":7,"jsonrpc":"2.0","result":{{"contents":[{{"text":"{}","uri":"skill://ops/a.txt"}}]}}}}"#,
        "\\u0000".repeat(bytes.len())
    );
    let binding = SkillFileBinding::new(
        "skill://ops/a.txt".into(),
        dispatcher::digest(&bytes),
        bytes.len() as u64,
    )
    .unwrap();
    let mut output = Vec::new();
    let response = decode(wire.as_bytes(), 7, &binding, &mut output).unwrap();
    assert!(response.verified);
    assert_eq!(output, bytes);
    let short = SkillFileBinding::new(binding.uri().into(), binding.sha256().into(), 32).unwrap();
    assert!(decode(wire.as_bytes(), 7, &short, &mut std::io::sink()).is_err());
}

#[test]
fn mcp_skill_stream_never_verifies_wrong_id_uri_digest_or_extra_content() {
    let wire = r#"{"jsonrpc":"2.0","id":7,"result":{"contents":[{"uri":"skill://ops/a.txt","blob":"aGVsbG8="}]}}"#;
    let binding =
        SkillFileBinding::new("skill://ops/a.txt".into(), dispatcher::digest(b"hello"), 5).unwrap();
    assert!(
        decode(wire.as_bytes(), 7, &binding, &mut std::io::sink())
            .unwrap()
            .verified
    );
    for bad in [
        wire.replace("skill://ops/a.txt", "skill://ops/b.txt"),
        wire.replace("aGVsbG8=", "d29ybGQ="),
        wire.replace("aGVsbG8=", "aGk="),
        wire.replace("aGVsbG8=", "aGVsbG8h"),
        wire.replace("}]}", "},{\"uri\":\"x\",\"text\":\"y\"}]}"),
        wire.replace("\"id\":7", "\"id\":7,\"id\":8"),
    ] {
        assert!(decode(bad.as_bytes(), 7, &binding, &mut std::io::sink()).is_err());
    }
    assert!(
        !decode(wire.as_bytes(), 8, &binding, &mut std::io::sink())
            .unwrap()
            .verified
    );
}

#[test]
fn mcp_skill_stream_http_receiver_accepts_large_json_and_sse_with_callbacks() {
    use std::{io::Cursor, time::Duration};
    let bytes = vec![0; 5 * 1024 * 1024];
    let binding = SkillFileBinding::new(
        "skill://ops/text.txt".into(),
        dispatcher::digest(&bytes),
        bytes.len() as u64,
    )
    .unwrap();
    let root = crate::supervisor::scoped::Directory::new().unwrap();
    let dir = crate::confined::Confined::private_state(&root.0).unwrap();
    let response = format!(
        r#"{{"id":7,"jsonrpc":"2.0","result":{{"contents":[{{"text":"{}","uri":"{}"}}]}}}}"#,
        "\\u0000".repeat(bytes.len()),
        binding.uri()
    );
    let callback = r#"{"jsonrpc":"2.0","method":"ping","id":"server-ping"}"#;
    for mode in ["application/json", "text/event-stream"] {
        let output = Arc::new(dir.private_scratch().unwrap());
        let expected = Expected {
            id: 7,
            binding: binding.clone(),
            deadline: Instant::now() + Duration::from_secs(20),
            output: output.clone(),
            offset: 0,
        };
        let input = if mode == "text/event-stream" {
            format!(
                ":keepalive\r\n\r\ndata: {callback}\r\n\r\nevent: message\ndata: {response}\n\n"
            )
            .into_bytes()
        } else {
            response.as_bytes().to_vec()
        };
        let response = ureq::http::Response::builder()
            .header("Content-Type", mode)
            .body(ureq::Body::builder().reader(Cursor::new(input)))
            .unwrap();
        let mut callbacks = 0;
        let mut success = false;
        super::super::receive_http_inner(
            response,
            expected.deadline,
            &super::super::frame::Budget::connection(),
            Some(&expected),
            |value, verified| {
                if value["method"] == "ping" {
                    callbacks += 1;
                    assert!(!verified);
                    return Ok(true);
                }
                assert!(verified);
                assert_eq!(value["id"], 7);
                success = true;
                Ok(false)
            },
        )
        .unwrap();
        assert_eq!(callbacks, usize::from(mode == "text/event-stream"));
        assert!(success);
        let mut file = output.as_ref();
        use std::io::Seek;
        file.rewind().unwrap();
        verify_bytes(file, std::io::sink(), &binding).unwrap();
    }
}
