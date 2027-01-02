
use super::*;

#[test]
fn rejects_embedded_credentials_and_invalid_urls() {
    for url in [
        "http://[::1]@example.test/",
        "https://user@example.test/",
        "https://",
        "https://example.test/{{key}}",
    ] {
        assert!(
            validate_steps(&json!({"steps":[{"op":"navigate","url":url}]}), true).is_err(),
            "{url}"
        );
    }
}

#[cfg(unix)]
#[test]
fn shell_has_a_fresh_home_and_no_parent_environment() {
    use std::os::unix::fs::PermissionsExt;
    let path = std::env::temp_dir().join(format!("hrns-servo-probe-{}", std::process::id()));
    let mut file = std::fs::File::create_new(&path).unwrap();
    std::io::Write::write_all(
        &mut file,
        br#"#!/bin/sh
test -z "$CARGO_MANIFEST_DIR" && test "$HOME" = "$PWD" && test -d "$HOME" || exit 42
exit 0
"#,
    )
    .unwrap();
    file.set_permissions(std::fs::Permissions::from_mode(0o700))
        .unwrap();
    drop(file);
    let err = browse(
        path.to_str().unwrap(),
        &json!({"steps":[{"op":"snapshot"}]}),
        Duration::from_secs(3),
        false,
    )
    .unwrap_err()
    .to_string();
    std::fs::remove_file(path).unwrap();
    assert!(err.contains("exit status: 0"), "{err}");
}

#[test]
fn steps_are_validated_before_any_process_starts() {
    let valid = json!({"steps":[
            {"op":"navigate","url":"https://example.test/"},
            {"op":"wait","selector":"#main","value":"ready","timeout_ms":100},
            {"op":"fill","selector":"#q","value":"term"},
            {"op":"click","selector":"#go"},
            {"op":"snapshot","selector":"#results","max_text_chars":1200,"timeout_ms":1000}]});
    assert!(validate_steps(&valid, false).is_ok());
    assert!(
        validate_steps(
            &json!({"steps":[{"op":"navigate","url":"http://127.0.0.1:8000/"}]}),
            true
        )
        .is_ok()
    );
    for (workflow, local) in [
        (json!({}), false),
        (json!({"steps":[]}), false),
        (
            json!({"steps":[{"op":"download","selector":"a","save_as":"x"}]}),
            false,
        ),
        (
            json!({"steps":[{"op":"navigate","url":"http://example.test/"}]}),
            false,
        ),
        (
            json!({"steps":[{"op":"navigate","url":"http://127.0.0.1:8000/"}]}),
            false,
        ),
        (
            json!({"steps":[{"op":"navigate","url":"http://localhost.evil.test/"}]}),
            true,
        ),
        (
            json!({"steps":[{"op":"fill","selector":"#p","value":"{{password}}"}]}),
            false,
        ),
        (json!({"steps":[{"op":"fill","selector":"#p"}]}), false),
        (json!({"steps":[{"op":"click"}]}), false),
        (json!({"steps":[{"op":"snapshot","timeout_ms":5}]}), false),
        (
            json!({"steps":[{"op":"snapshot","max_text_chars":16001}]}),
            false,
        ),
        (
            json!({"steps":[{"op":"wait","selector":"#x","timeout_ms":0}]}),
            false,
        ),
        (json!({"steps":[{"op":"wait","selector":""}]}), false),
        (
            json!({"steps":[{"op":"click","selector":"#x","url":"https://a.test/"}]}),
            false,
        ),
        (
            json!({"action":"portal","steps":[{"op":"click","selector":"#x"}]}),
            false,
        ),
    ] {
        assert!(validate_steps(&workflow, local).is_err(), "{workflow}");
    }
    let many: Vec<Value> = (0..33).map(|_| json!({"op":"snapshot"})).collect();
    assert!(validate_steps(&json!({"steps": many}), false).is_err());
}

/// A minimal scripted WebDriver endpoint; each response closes its connection.
fn fake_webdriver(fail_execute: bool) -> u16 {
    let server = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
    let port = server.local_addr().unwrap().port();
    std::thread::spawn(move || {
        for socket in server.incoming() {
            let Ok(mut socket) = socket else { break };
            let mut bytes = Vec::new();
            let mut chunk = [0u8; 4096];
            let (mut head_end, mut body_len) = (None, 0usize);
            loop {
                let Ok(n) = std::io::Read::read(&mut socket, &mut chunk) else {
                    break;
                };
                if n == 0 {
                    break;
                }
                bytes.extend_from_slice(&chunk[..n]);
                if head_end.is_none()
                    && let Some(end) = bytes.windows(4).position(|w| w == b"\r\n\r\n")
                {
                    head_end = Some(end + 4);
                    let head = String::from_utf8_lossy(&bytes[..end]).to_ascii_lowercase();
                    body_len = head
                        .split("content-length:")
                        .nth(1)
                        .and_then(|v| v.split_whitespace().next())
                        .and_then(|v| v.parse().ok())
                        .unwrap_or(0);
                }
                if head_end.is_some_and(|end| bytes.len() >= end + body_len) {
                    break;
                }
            }
            let request = String::from_utf8_lossy(&bytes).into_owned();
            let (status, value) = if request.starts_with("POST /session/fixture/execute/sync") {
                if fail_execute {
                    (
                        "500 Internal Server Error",
                        json!({"error":"javascript error","message":"boom"}),
                    )
                } else if request.contains("#slow") {
                    std::thread::sleep(Duration::from_millis(150));
                    ("200 OK", json!(true))
                } else if request.contains("#oversize") && request.contains("querySelectorAll") {
                    (
                        "200 OK",
                        json!({"url":"about:blank","text":"x", "title":"x".repeat(MAX_REPORT), "links":[], "inputs":[], "buttons":[]}),
                    )
                } else if request.contains("#invalid") && request.contains("querySelectorAll") {
                    ("200 OK", Value::Null)
                } else if request.contains("querySelectorAll") {
                    (
                        "200 OK",
                        json!({"url":"https://example.test/","title":"Fixture","scope":Value::Null,
                                "text":"fixture page","text_truncated":false,
                                "links":[],"links_truncated":false,"inputs":[],"inputs_truncated":false,
                                "buttons":[],"buttons_truncated":false}),
                    )
                } else {
                    ("200 OK", json!(true))
                }
            } else if request.starts_with("POST /session") && !request.contains("/url") {
                ("200 OK", json!({"sessionId":"fixture","capabilities":{}}))
            } else {
                ("200 OK", Value::Null)
            };
            let body = json!({"value": value}).to_string();
            let reply = format!(
                "HTTP/1.1 {status}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
                body.len()
            );
            let _ = std::io::Write::write_all(&mut socket, reply.as_bytes());
            if request.starts_with("DELETE ") {
                break;
            }
        }
    });
    port
}

#[test]
fn failed_step_never_enters_completed_report() {
    let step = json!({"op":"snapshot","selector":"#oversize"});
    let port = fake_webdriver(false);
    let report = browse_at(
        format!("http://127.0.0.1:{port}"),
        Instant::now() + Duration::from_secs(2),
        &[step],
    );
    assert_eq!(report["status"], "failed");
    assert_eq!(report["stopped_at"], 0);
    assert!(report.to_string().len() <= MAX_REPORT);
}

#[test]
fn late_observation_cannot_complete_a_step() {
    let port = fake_webdriver(false);
    let step = json!({"op":"wait","selector":"#slow","timeout_ms":10});
    let report = browse_at(
        format!("http://127.0.0.1:{port}"),
        Instant::now() + Duration::from_secs(2),
        &[step],
    );
    assert_eq!(report["status"], "failed");
}

#[test]
fn invalid_snapshot_does_not_count_as_a_completed_step() {
    let port = fake_webdriver(false);
    let steps = json!([{"op":"snapshot","selector":"#invalid","timeout_ms":50}]);
    let report = browse_at(
        format!("http://127.0.0.1:{port}"),
        Instant::now() + Duration::from_secs(1),
        steps.as_array().unwrap(),
    );
    assert_eq!(report["stopped_at"], 0, "{report}");
}

#[test]
fn scripted_webdriver_run_reports_completed_steps() {
    let port = fake_webdriver(false);
    let steps = json!([
            {"op":"navigate","url":"https://example.test/"},
            {"op":"fill","selector":"#q","value":"test"},
            {"op":"click","selector":"#go"},
            {"op":"wait","selector":"#main"},
            {"op":"snapshot"}]);
    let report = browse_at(
        format!("http://127.0.0.1:{port}"),
        Instant::now() + Duration::from_secs(10),
        steps.as_array().unwrap(),
    );
    assert_eq!(report["status"], "completed", "{report}");
    assert_eq!(report["stopped_at"], Value::Null);
    assert_eq!(report["steps"].as_array().unwrap().len(), 5);
    assert_eq!(report["steps"][4]["result"]["text"], "fixture page");
}

#[test]
fn scripted_webdriver_failure_reports_bounded_kind_and_stop_index() {
    let port = fake_webdriver(true);
    let steps = json!([{"op":"navigate","url":"https://example.test/"}]);
    let report = browse_at(
        format!("http://127.0.0.1:{port}"),
        Instant::now() + Duration::from_secs(10),
        steps.as_array().unwrap(),
    );
    assert_eq!(report["status"], "failed");
    assert_eq!(report["stopped_at"], 0);
    assert_eq!(
        report["error"],
        "servo webdriver step failed: javascript error"
    );
}

#[test]
fn missing_or_exiting_shell_fails_without_hanging() {
    let workflow = json!({"steps":[{"op":"snapshot"}]});
    let missing = browse(
        "/nonexistent/hrns-servo-shell",
        &workflow,
        Duration::from_secs(5),
        false,
    )
    .unwrap_err()
    .to_string();
    assert!(missing.contains("servo shell did not start"), "{missing}");
    // /bin/sh rejects the browser flags and exits before the endpoint opens.
    let exited = browse("/bin/sh", &workflow, Duration::from_secs(5), false)
        .unwrap_err()
        .to_string();
    assert!(
        exited.contains("servo shell exited during startup"),
        "{exited}"
    );
}

/// A real shell, no model and no external site. Report timings only after checking the DOM.
#[test]
#[ignore = "requires an installed headless Servo shell in HRNS_TEST_SERVO"]
fn real_servo_local_page() {
    use std::io::Write;
    let program = std::env::var("HRNS_TEST_SERVO").expect("absolute Servo executable path");
    assert!(std::path::Path::new(&program).is_absolute());
    let bytes = std::fs::metadata(&program).unwrap().len();
    let server = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
    let url = format!("http://{}/", server.local_addr().unwrap());
    let page = std::thread::spawn(move || {
        const HTML: &str = r#"<!doctype html><input id="q"><button id="go"
            onclick="document.querySelector('main').textContent=document.querySelector('input').value">Go</button><main></main>"#;
        let (mut stream, _) = server.accept().unwrap();
        stream
            .set_read_timeout(Some(Duration::from_secs(2)))
            .unwrap();
        let mut request = [0; 4096];
        assert!(stream.read(&mut request).unwrap() > 0);
        write!(stream, "HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{HTML}",HTML.len()).unwrap();
    });
    let workflow = json!({"steps":[
        {"op":"navigate","url":url},
        {"op":"fill","selector":"#q","value":"Servo check"},
        {"op":"click","selector":"#go"},
        {"op":"wait","selector":"main","value":"Servo check"},
        {"op":"snapshot","selector":"main"}
    ]});
    let start = Instant::now();
    let report = browse(&program, &workflow, Duration::from_secs(30), true).unwrap();
    let elapsed = start.elapsed();
    assert_eq!(report["status"], "completed", "{report}");
    assert_eq!(report["steps"][4]["result"]["text"], "Servo check");
    page.join().unwrap();
    eprintln!(
        "servo_executable_bytes={bytes} workflow_ms={}",
        elapsed.as_millis()
    );
}
