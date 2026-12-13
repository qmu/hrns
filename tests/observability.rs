//! Per-call token and rate measurements, the private metrics file and OTLP/HTTP
//! JSON export, checked against a local mock collector.
#![cfg(feature = "http")]
use serde_json::{Value, json};
use std::{
    fs,
    io::{BufRead, BufReader, Read, Write},
    net::TcpListener,
    path::PathBuf,
    process::{Command, Output},
    sync::{Arc, Mutex, atomic::{AtomicU64, Ordering}},
};

struct Dir(PathBuf);
impl Dir {
    fn new() -> Self {
        static SEQ: AtomicU64 = AtomicU64::new(0);
        let path = std::env::temp_dir().join(format!("hrns-otel-{}-{}", std::process::id(), SEQ.fetch_add(1, Ordering::Relaxed)));
        use std::os::unix::fs::DirBuilderExt;
        fs::DirBuilder::new().mode(0o700).create(&path).unwrap();
        Self(path.canonicalize().unwrap())
    }
}
impl Drop for Dir {
    fn drop(&mut self) { let _ = fs::remove_dir_all(&self.0); }
}

/// Every request: path, lower-cased headers and the JSON body.
type Seen = Arc<Mutex<Vec<(String, Vec<(String, String)>, Value)>>>;

fn collector() -> (String, Seen) {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let url = format!("http://{}", listener.local_addr().unwrap());
    let seen: Seen = Arc::default();
    let log = seen.clone();
    std::thread::spawn(move || {
        for stream in listener.incoming() {
            let Ok(mut stream) = stream else { continue };
            let mut reader = BufReader::new(stream.try_clone().unwrap());
            let mut line = String::new();
            if reader.read_line(&mut line).is_err() { continue; }
            let path = line.split_whitespace().nth(1).unwrap_or("").to_owned();
            let mut headers = Vec::new();
            loop {
                let mut header = String::new();
                if reader.read_line(&mut header).unwrap_or(0) == 0 || header.trim().is_empty() { break; }
                if let Some((k, v)) = header.split_once(':') { headers.push((k.trim().to_lowercase(), v.trim().to_owned())); }
            }
            let length = headers.iter().find(|(k, _)| k == "content-length").and_then(|(_, v)| v.parse().ok()).unwrap_or(0);
            let mut body = vec![0; length];
            let _ = reader.read_exact(&mut body);
            log.lock().unwrap().push((path, headers, serde_json::from_slice(&body).unwrap_or(Value::Null)));
            let _ = stream.write_all(b"HTTP/1.1 200 OK\r\ncontent-type: application/json\r\ncontent-length: 2\r\nconnection: close\r\n\r\n{}");
        }
    });
    (url, seen)
}

fn reply(message: Value, usage: Value) -> Value {
    json!({"choices":[{"message":message,"finish_reason":"stop"}],"usage":usage})
}

fn run(root: &Dir, envs: &[(&str, &str)], config: Option<Value>) -> Output {
    fs::write(root.0.join("notes.txt"), "file-content-marker\n").unwrap();
    let fixture = root.0.join("fixture.json");
    fs::write(&fixture, json!([
        reply(json!({"role":"assistant","content":null,"tool_calls":[{"id":"c1","type":"function",
            "function":{"name":"read","arguments":"{\"path\":\"notes.txt\"}"}}]}),
            json!({"input_tokens":1000,"output_tokens":40,"input_tokens_details":{"cached_tokens":600},
                "latency_ms":{"headers":100,"first_token":200,"total":1200}})),
        reply(json!({"role":"assistant","content":"Done."}),
            json!({"prompt_tokens":1100,"completion_tokens":10,"completion_tokens_details":{"reasoning_tokens":4},
                "latency_ms":{"headers":50,"total":550}})),
    ]).to_string()).unwrap();
    let mut command = Command::new(env!("CARGO_BIN_EXE_hrns"));
    command.arg("--root").arg(&root.0).arg("--fixture").arg(&fixture).args(["--model", "test-model", "--json", "-p", "prompt-text-marker"]);
    if let Some(config) = config {
        let path = root.0.join("config.json");
        fs::write(&path, config.to_string()).unwrap();
        command.arg("--config").arg(path);
    }
    for key in ["HRNS_API_KEY", "HRNS_API_KEY_FILE", "HRNS_MODEL", "HRNS_BASE_URL", "OTEL_EXPORTER_OTLP_ENDPOINT",
        "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", "OTEL_EXPORTER_OTLP_METRICS_ENDPOINT", "OTEL_SDK_DISABLED", "OTEL_EXPORTER_OTLP_PROTOCOL",
        "OTEL_TRACES_EXPORTER", "OTEL_METRICS_EXPORTER", "OTEL_EXPORTER_OTLP_HEADERS", "TRACEPARENT"] {
        command.env_remove(key);
    }
    let out = command.envs(envs.iter().copied()).output().unwrap();
    assert!(out.status.success(), "stdout: {}\nstderr: {}", String::from_utf8_lossy(&out.stdout), String::from_utf8_lossy(&out.stderr));
    out
}

fn attribute<'a>(span: &'a Value, key: &str) -> Option<&'a Value> {
    span["attributes"].as_array()?.iter().find(|a| a["key"] == key).map(|a| &a["value"])
}

#[test]
fn measurements_reach_events_the_metrics_file_and_the_collector_without_content() {
    let root = Dir::new();
    let (url, seen) = collector();
    let out = run(&root, &[("OTEL_EXPORTER_OTLP_ENDPOINT", &url), ("OTEL_EXPORTER_OTLP_HEADERS", "x-collector-key=k%3D1"),
        ("OTEL_SERVICE_NAME", "hrns-test"), ("OTEL_RESOURCE_ATTRIBUTES", "deployment.environment=ci")], None);

    // --json: each assistant event carries the per-call row and the session totals.
    let events: Vec<Value> = String::from_utf8_lossy(&out.stdout).lines().filter_map(|l| serde_json::from_str(l).ok()).collect();
    let assistant: Vec<&Value> = events.iter().map(|e| &e["event"]).filter(|e| e["type"] == "assistant").collect();
    assert_eq!(assistant.len(), 2);
    let first = &assistant[0]["telemetry"];
    assert_eq!((&first["provider"], &first["model"]), (&json!("fixture"), &json!("test-model")));
    assert_eq!((&first["output_tps"], &first["tps_basis"], &first["generation_ms"]), (&json!(40.0), &json!("after_first_token"), &json!(1000)));
    assert_eq!(assistant[1]["telemetry"]["reasoning_tokens"], 4);
    let total = &assistant[1]["telemetry_total"];
    assert_eq!((&total["output_tokens"], &total["output_tps"]), (&json!(50), &json!(32.3)));

    // The private metrics file keeps one record per call for later comparison.
    let metrics = fs::read_to_string(root.0.join(".hrns/metrics.jsonl")).unwrap();
    let rows: Vec<Value> = metrics.lines().map(|l| serde_json::from_str(l).unwrap()).collect();
    assert_eq!(rows.len(), 2);
    assert!(rows.iter().all(|r| r["session"] == "main" && r["ts_ms"].is_u64() && r["wall_ms"].is_u64()));
    assert_eq!(rows[1]["output_tps"], 18.2);

    let seen = seen.lock().unwrap();
    assert!(!seen.is_empty());
    for (_, headers, body) in seen.iter() {
        assert!(headers.contains(&("x-collector-key".into(), "k=1".into())));
        let text = body.to_string();
        assert!(!text.contains("prompt-text-marker") && !text.contains("file-content-marker") && !text.contains("Done."), "{text}");
    }
    let spans: Vec<&Value> = seen.iter().filter(|(path, _, _)| path == "/v1/traces")
        .flat_map(|(_, _, body)| body["resourceSpans"][0]["scopeSpans"][0]["spans"].as_array().unwrap().iter()).collect();
    let resource = &seen.iter().find(|(path, _, _)| path == "/v1/traces").unwrap().2["resourceSpans"][0]["resource"];
    assert_eq!(attribute(resource, "service.name"), Some(&json!({"stringValue":"hrns-test"})));
    assert_eq!(attribute(resource, "deployment.environment"), Some(&json!({"stringValue":"ci"})));
    let names: Vec<&str> = spans.iter().map(|s| s["name"].as_str().unwrap()).collect();
    for name in ["chat test-model", "execute_tool read", "invoke_agent hrns", "hrns session"] {
        assert!(names.contains(&name), "{names:?}");
    }
    let trace = &spans[0]["traceId"];
    assert!(spans.iter().all(|s| &s["traceId"] == trace && s["spanId"].as_str().unwrap().len() == 16));
    let turn = spans.iter().find(|s| s["name"] == "invoke_agent hrns").unwrap();
    let session = spans.iter().find(|s| s["name"] == "hrns session").unwrap();
    assert_eq!(turn["parentSpanId"], session["spanId"]);
    let chat = spans.iter().find(|s| s["name"] == "chat test-model").unwrap();
    assert_eq!(chat["parentSpanId"], turn["spanId"]);
    assert_eq!(chat["kind"], 3);
    assert_eq!(attribute(chat, "gen_ai.operation.name"), Some(&json!({"stringValue":"chat"})));
    assert_eq!(attribute(chat, "gen_ai.provider.name"), Some(&json!({"stringValue":"fixture"})));
    assert_eq!(attribute(chat, "gen_ai.request.model"), Some(&json!({"stringValue":"test-model"})));
    assert_eq!(attribute(chat, "gen_ai.usage.input_tokens"), Some(&json!({"intValue":"1000"})));
    assert_eq!(attribute(chat, "gen_ai.usage.output_tokens"), Some(&json!({"intValue":"40"})));
    assert_eq!(attribute(chat, "gen_ai.usage.cache_read.input_tokens"), Some(&json!({"intValue":"600"})));
    assert_eq!(attribute(chat, "hrns.output_tokens_per_second"), Some(&json!({"doubleValue":40.0})));
    let tool = spans.iter().find(|s| s["name"] == "execute_tool read").unwrap();
    assert_eq!(attribute(tool, "gen_ai.tool.call.id"), Some(&json!({"stringValue":"c1"})));

    let metrics: Vec<&Value> = seen.iter().filter(|(path, _, _)| path == "/v1/metrics")
        .flat_map(|(_, _, body)| body["resourceMetrics"][0]["scopeMetrics"][0]["metrics"].as_array().unwrap().iter()).collect();
    let usage: Vec<&Value> = metrics.iter().filter(|m| m["name"] == "gen_ai.client.token.usage")
        .flat_map(|m| m["histogram"]["dataPoints"].as_array().unwrap().iter()).collect();
    assert_eq!(usage.len(), 4);
    assert!(usage.iter().all(|p| p["count"] == "1" && p["bucketCounts"].as_array().unwrap().len() == 15));
    assert!(metrics.iter().any(|m| m["name"] == "gen_ai.client.operation.duration" && m["unit"] == "s"
        && m["histogram"]["aggregationTemporality"] == 1));
}

#[test]
fn nothing_is_sent_unless_configured_or_when_disabled() {
    let (url, seen) = collector();
    run(&Dir::new(), &[], None);
    run(&Dir::new(), &[("OTEL_EXPORTER_OTLP_ENDPOINT", &url), ("OTEL_SDK_DISABLED", "true")], None);
    let quiet = Dir::new();
    run(&quiet, &[], Some(json!({"metrics_file": false})));
    assert!(!quiet.0.join(".hrns/metrics.jsonl").exists());
    std::thread::sleep(std::time::Duration::from_millis(300));
    assert!(seen.lock().unwrap().is_empty());
    // The config key alone turns export on.
    run(&Dir::new(), &[], Some(json!({"otel_endpoint": url})));
    assert!(seen.lock().unwrap().iter().any(|(path, _, _)| path == "/v1/traces"));
}

#[test]
fn an_unreachable_collector_never_fails_the_run() {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let url = format!("http://{}", listener.local_addr().unwrap());
    drop(listener);
    let started = std::time::Instant::now();
    let out = run(&Dir::new(), &[("OTEL_EXPORTER_OTLP_ENDPOINT", &url)], None);
    assert!(started.elapsed() < std::time::Duration::from_secs(10));
    let stderr = String::from_utf8_lossy(&out.stderr);
    assert_eq!(stderr.matches("OpenTelemetry export").count(), 1, "{stderr}");
}

#[test]
fn failed_completion_keeps_its_own_metric_and_error_span_without_reusing_success() {
    let root=Dir::new();
    let (url,seen)=collector();
    fs::write(root.0.join("notes.txt"),"private-file-marker\n").unwrap();
    let fixture=root.0.join("fixture.json");
    fs::write(&fixture,json!([
        reply(json!({"role":"assistant","tool_calls":[{"id":"r1","type":"function",
            "function":{"name":"read","arguments":"{\"path\":\"notes.txt\"}"}}]}),
            json!({"prompt_tokens":10,"completion_tokens":2,"total_tokens":12})),
        json!({"choices":[],"private_error_payload":"private-error-marker"})
    ]).to_string()).unwrap();
    let mut command=Command::new(env!("CARGO_BIN_EXE_hrns"));
    command.args(["--root",root.0.to_str().unwrap(),"--fixture",fixture.to_str().unwrap(),
        "--no-exec","--json","-p","private-prompt-marker"]);
    for key in ["HRNS_API_KEY","HRNS_API_KEY_FILE","HRNS_MODEL","HRNS_BASE_URL",
        "OTEL_EXPORTER_OTLP_HEADERS","OTEL_EXPORTER_OTLP_TRACES_ENDPOINT","OTEL_EXPORTER_OTLP_METRICS_ENDPOINT",
        "OTEL_SDK_DISABLED","OTEL_TRACES_EXPORTER","OTEL_METRICS_EXPORTER","TRACEPARENT"] {command.env_remove(key);}
    let out=command.env("OTEL_EXPORTER_OTLP_ENDPOINT",&url).env("OTEL_EXPORTER_OTLP_PROTOCOL","http/json").output().unwrap();
    assert!(!out.status.success());
    let metrics=root.0.join(".hrns/metrics.jsonl");
    assert!(metrics.exists(),"failed calls must survive outside in-memory telemetry");
    let rows:Vec<Value>=fs::read_to_string(metrics).unwrap().lines().map(|l|serde_json::from_str(l).unwrap()).collect();
    assert_eq!(rows.len(),2,"success and failed request need distinct metrics: {rows:?}");
    assert_eq!(rows[0]["input_tokens"],10);
    assert_eq!(rows[1]["failed"],true);
    assert_eq!(rows[1]["output_tokens_reported"],false);
    for key in ["input_tokens","output_tokens","output_tps","worker_input_bytes"] {assert!(rows[1].get(key).is_none(),"{key}");}
    let seen=seen.lock().unwrap();
    let spans:Vec<&Value>=seen.iter().filter(|(path,_,_)|path=="/v1/traces")
        .flat_map(|(_,_,body)|body["resourceSpans"][0]["scopeSpans"][0]["spans"].as_array().unwrap().iter())
        .filter(|span|span["name"].as_str().is_some_and(|n|n.starts_with("chat "))).collect();
    assert_eq!(spans.len(),2);
    assert_eq!(spans.iter().filter(|s|attribute(s,"error.type").is_some()).count(),1);
    let retained=format!("{rows:?}{seen:?}");
    for marker in ["private-file-marker","private-prompt-marker","private-error-marker"] {assert!(!retained.contains(marker));}
}
