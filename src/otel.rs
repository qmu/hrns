//! OpenTelemetry export over OTLP/HTTP with JSON encoding, written with the
//! existing HTTP client and no OpenTelemetry crates. Off unless an endpoint is
//! configured. Spans and metrics go to a bounded queue drained by one background
//! thread, so a slow or absent collector never stalls the agent loop: a full queue
//! drops records, and the first failed export prints one notice on stderr.
//!
//! Only measurements and names leave the process: no prompt, reply, tool
//! argument, file content, header value or credential is ever exported.
use serde_json::{Value, json};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::mpsc::{Receiver, RecvTimeoutError, SyncSender, TrySendError, sync_channel};
use std::sync::{Mutex, OnceLock};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

const QUEUE: usize = 512;
const BATCH: usize = 128;
const TOKEN_BOUNDS: [f64; 14] = [1.0, 4.0, 16.0, 64.0, 256.0, 1024.0, 4096.0, 16384.0, 65536.0, 262144.0,
    1048576.0, 4194304.0, 16777216.0, 67108864.0];
const DURATION_BOUNDS: [f64; 14] = [0.01, 0.02, 0.04, 0.08, 0.16, 0.32, 0.64, 1.28, 2.56, 5.12, 10.24, 20.48,
    40.96, 81.92];

enum Item { Span(Value), Point(&'static str, &'static str, Value), Flush(SyncSender<()>) }

struct Exporter {
    tx: SyncSender<Item>,
    trace_id: String,
    session_span: String,
    session_start: u64,
    session_attrs: Vec<Value>,
    /// The parent of the spans that follow: the session or the current turn.
    turn: Mutex<Option<(String, u64)>>,
    parent: Option<String>,
    dropped: AtomicU64,
}

static EXPORTER: OnceLock<Option<Exporter>> = OnceLock::new();
static NOTICE: AtomicBool = AtomicBool::new(false);

/// Where to send, from the standard variables or the `otel_endpoint` config key.
#[derive(Debug, PartialEq)]
pub(crate) struct Settings {
    pub traces: Option<String>,
    pub metrics: Option<String>,
    pub headers: Vec<(String, String)>,
    pub service: String,
    pub resource: Vec<(String, String)>,
}

pub(crate) fn settings(env: &dyn Fn(&str) -> Option<String>, config_endpoint: Option<&str>) -> Option<Settings> {
    let get = |key: &str| env(key).map(|v| v.trim().to_owned()).filter(|v| !v.is_empty());
    if get("OTEL_SDK_DISABLED").is_some_and(|v| v.eq_ignore_ascii_case("true")) { return None; }
    if let Some(protocol) = get("OTEL_EXPORTER_OTLP_PROTOCOL").filter(|p| p != "http/json") {
        eprintln!("hrns: OpenTelemetry export supports only OTEL_EXPORTER_OTLP_PROTOCOL=http/json (got {protocol}); export is off");
        return None;
    }
    let base = get("OTEL_EXPORTER_OTLP_ENDPOINT").or_else(|| config_endpoint.map(str::to_owned).filter(|v| !v.is_empty()));
    let signal = |specific: &str, exporter: &str, path: &str| {
        if get(exporter).is_some_and(|v| v == "none") { return None; }
        get(specific).or_else(|| base.as_ref().map(|b| format!("{}/{path}", b.trim_end_matches('/'))))
            .filter(|url| url.starts_with("http://") || url.starts_with("https://"))
    };
    let traces = signal("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", "OTEL_TRACES_EXPORTER", "v1/traces");
    let metrics = signal("OTEL_EXPORTER_OTLP_METRICS_ENDPOINT", "OTEL_METRICS_EXPORTER", "v1/metrics");
    if traces.is_none() && metrics.is_none() { return None; }
    let pairs = |value: Option<String>| -> Vec<(String, String)> {
        value.unwrap_or_default().split(',').filter_map(|pair| {
            let (key, value) = pair.split_once('=')?;
            let key = decode(key.trim());
            (!key.is_empty()).then(|| (key, decode(value.trim())))
        }).collect()
    };
    let mut headers = pairs(get("OTEL_EXPORTER_OTLP_HEADERS"));
    let signal_headers = |key| pairs(get(key));
    if traces.is_some() { headers.extend(signal_headers("OTEL_EXPORTER_OTLP_TRACES_HEADERS")); }
    let resource = pairs(get("OTEL_RESOURCE_ATTRIBUTES"));
    let service = get("OTEL_SERVICE_NAME")
        .or_else(|| resource.iter().find(|(k, _)| k == "service.name").map(|(_, v)| v.clone()))
        .unwrap_or_else(|| "hrns".into());
    Some(Settings { traces, metrics, headers, service, resource })
}

/// `%XX` decoding for header and resource values, as the specification allows.
fn decode(text: &str) -> String {
    let bytes = text.as_bytes();
    let mut out = Vec::with_capacity(bytes.len());
    let mut i = 0;
    while i < bytes.len() {
        if bytes[i] == b'%' && i + 2 < bytes.len()
            && bytes[i + 1].is_ascii_hexdigit() && bytes[i + 2].is_ascii_hexdigit()
            && let Ok(byte) = u8::from_str_radix(&text[i + 1..i + 3], 16) {
            out.push(byte);
            i += 3;
        } else { out.push(bytes[i]); i += 1; }
    }
    String::from_utf8_lossy(&out).into_owned()
}

pub(crate) fn now_ns() -> u64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |d| d.as_nanos() as u64)
}

fn random_hex(bytes: usize) -> String {
    use std::hash::{BuildHasher, RandomState};
    static COUNTER: AtomicU64 = AtomicU64::new(0);
    let mut out = String::new();
    while out.len() < bytes * 2 {
        let n = RandomState::new().hash_one((now_ns(), std::process::id(), COUNTER.fetch_add(1, Ordering::Relaxed)));
        out.push_str(&format!("{n:016x}"));
    }
    out.truncate(bytes * 2);
    out
}

pub(crate) fn attr(key: &str, value: impl Into<Value>) -> Value {
    let value = match value.into() {
        Value::Bool(b) => json!({"boolValue": b}),
        Value::Number(n) if n.is_u64() || n.is_i64() => json!({"intValue": n.to_string()}),
        Value::Number(n) => json!({"doubleValue": n}),
        Value::String(s) => json!({"stringValue": s}),
        other => json!({"stringValue": other.to_string()}),
    };
    json!({"key": key, "value": value})
}

/// Starts the exporter when configured. The guard flushes on drop, bounded by a
/// few seconds, so a process that ends normally does not lose its last spans.
pub fn init(config_endpoint: Option<&str>, session: &str, preset: &str) -> Guard {
    let settings = settings(&|key| std::env::var(key).ok(), config_endpoint);
    EXPORTER.get_or_init(|| settings.map(|settings| start(settings, session, preset)));
    Guard
}

fn start(settings: Settings, session: &str, preset: &str) -> Exporter {
    let (tx, rx) = sync_channel(QUEUE);
    let mut resource = vec![attr("service.name", settings.service.clone()), attr("service.version", env!("CARGO_PKG_VERSION")),
        attr("telemetry.sdk.name", "hrns"), attr("telemetry.sdk.language", "rust")];
    for (key, value) in &settings.resource {
        if key != "service.name" { resource.push(attr(key, value.clone())); }
    }
    // W3C `TRACEPARENT` from a parent process joins its trace.
    let parent = std::env::var("TRACEPARENT").ok().and_then(|tp| {
        let parts: Vec<&str> = tp.trim().split('-').collect();
        (parts.len() == 4 && parts[1].len() == 32 && parts[2].len() == 16).then(|| (parts[1].to_owned(), parts[2].to_owned()))
    });
    let trace_id = parent.as_ref().map_or_else(|| random_hex(16), |p| p.0.clone());
    let worker = Worker { settings, resource: json!({"attributes": resource}), agent: None };
    let _ = std::thread::Builder::new().name("hrns-otel".into()).spawn(move || worker.run(rx));
    Exporter { tx, trace_id, session_span: random_hex(8), session_start: now_ns(),
        session_attrs: vec![attr("hrns.session", session), attr("hrns.preset", preset)],
        turn: Mutex::new(None), parent: parent.map(|p| p.1), dropped: AtomicU64::new(0) }
}

fn exporter() -> Option<&'static Exporter> { EXPORTER.get().and_then(Option::as_ref) }

pub fn enabled() -> bool { exporter().is_some() }

impl Exporter {
    fn send(&self, item: Item) {
        if let Err(TrySendError::Full(_)) = self.tx.try_send(item) { self.dropped.fetch_add(1, Ordering::Relaxed); }
    }
    /// `time` is the span's start and end in Unix nanoseconds.
    fn span(&self, name: String, kind: u8, time: (u64, u64), attributes: Vec<Value>, error: Option<&str>, own: Option<String>) {
        let (start, end) = time;
        let parent = own.as_ref().map_or_else(|| self.turn.lock().ok().and_then(|t| t.as_ref().map(|t| t.0.clone()))
            .unwrap_or_else(|| self.session_span.clone()), |_| self.session_span.clone());
        let mut span = json!({"traceId": self.trace_id, "spanId": own.unwrap_or_else(|| random_hex(8)), "parentSpanId": parent,
            "name": name, "kind": kind, "startTimeUnixNano": start.to_string(), "endTimeUnixNano": end.max(start).to_string(),
            "attributes": attributes});
        if let Some(error) = error { span["status"] = json!({"code": 2, "message": error}); }
        self.send(Item::Span(span));
    }
}

/// One model call from the host's per-request telemetry row.
pub fn model_call(start: u64, end: u64, row: &Value) {
    let Some(exporter) = exporter() else { return };
    let provider = row["provider"].as_str().unwrap_or("unknown");
    let model = row["model"].as_str().unwrap_or("");
    let common = vec![attr("gen_ai.operation.name", "chat"), attr("gen_ai.provider.name", provider),
        attr("gen_ai.request.model", model)];
    let mut attributes = common.clone();
    attributes.push(attr("gen_ai.system", provider));
    for (key, field) in [("gen_ai.usage.input_tokens", "input_tokens"), ("gen_ai.usage.output_tokens", "output_tokens"),
        ("gen_ai.usage.cache_read.input_tokens", "cached_tokens"), ("gen_ai.usage.cache_creation.input_tokens", "cache_write_tokens"),
        ("hrns.usage.reasoning_tokens", "reasoning_tokens"), ("hrns.time_to_first_token_ms", "first_token_ms"),
        ("hrns.generation_ms", "generation_ms"), ("hrns.output_tokens_per_second", "output_tps"), ("hrns.tps_basis", "tps_basis")] {
        if !row[field].is_null() { attributes.push(attr(key, row[field].clone())); }
    }
    let failed = row["failed"] == true;
    if failed { attributes.push(attr("error.type", "provider_error")); }
    exporter.span(format!("chat {model}"), 3, (start, end), attributes, failed.then_some("model call failed"), None);
    let point = |value: f64, extra: Option<Value>, bounds: &[f64]| {
        let mut attributes = common.clone();
        if let Some(extra) = extra { attributes.push(extra); }
        let mut buckets = vec![0u64; bounds.len() + 1];
        buckets[bounds.iter().position(|b| value <= *b).unwrap_or(bounds.len())] = 1;
        json!({"attributes": attributes, "startTimeUnixNano": start.to_string(), "timeUnixNano": end.to_string(),
            "count": "1", "sum": value, "min": value, "max": value, "bucketCounts": buckets.iter().map(u64::to_string).collect::<Vec<_>>(),
            "explicitBounds": bounds})
    };
    let mut duration = point((end.saturating_sub(start)) as f64 / 1e9, None, &DURATION_BOUNDS);
    if failed && let Some(a) = duration["attributes"].as_array_mut() { a.push(attr("error.type", "provider_error")) }
    exporter.send(Item::Point("gen_ai.client.operation.duration", "s", duration));
    for (kind, field) in [("input", "input_tokens"), ("output", "output_tokens")] {
        if let Some(tokens) = row[field].as_u64() {
            exporter.send(Item::Point("gen_ai.client.token.usage", "{token}",
                point(tokens as f64, Some(attr("gen_ai.token.type", kind)), &TOKEN_BOUNDS)));
        }
    }
}

/// One tool call: only its name, id, duration and whether it failed.
pub fn tool_call(name: &str, call_id: &str, start: u64, end: u64, failed: bool) {
    let Some(exporter) = exporter() else { return };
    let mut attributes = vec![attr("gen_ai.operation.name", "execute_tool"), attr("gen_ai.tool.name", name)];
    if !call_id.is_empty() { attributes.push(attr("gen_ai.tool.call.id", call_id)); }
    if failed { attributes.push(attr("error.type", "tool_error")); }
    exporter.span(format!("execute_tool {name}"), 1, (start, end), attributes, failed.then_some("tool reported an error"), None);
}

/// A turn (`invoke_agent`) span around one prompt; model and tool spans inside it become its children.
pub struct Turn(Option<(String, u64)>);

pub fn turn() -> Turn {
    let Some(exporter) = exporter() else { return Turn(None) };
    let turn = (random_hex(8), now_ns());
    if let Ok(mut slot) = exporter.turn.lock() { *slot = Some(turn.clone()); }
    Turn(Some(turn))
}

impl Turn {
    pub fn end(self, failed: bool) {
        let (Some(exporter), Some((id, start))) = (exporter(), self.0) else { return };
        if let Ok(mut slot) = exporter.turn.lock() { *slot = None; }
        exporter.span("invoke_agent hrns".into(), 1, (start, now_ns()),
            vec![attr("gen_ai.operation.name", "invoke_agent"), attr("gen_ai.agent.name", "hrns")],
            failed.then_some("turn failed"), Some(id));
    }
}

pub struct Guard;

impl Drop for Guard {
    fn drop(&mut self) { shutdown(); }
}

/// Sends the session span and waits at most three seconds for the queue to drain.
pub fn shutdown() {
    static DONE: AtomicBool = AtomicBool::new(false);
    let Some(exporter) = exporter() else { return };
    if DONE.swap(true, Ordering::Relaxed) { return; }
    let mut span = json!({"traceId": exporter.trace_id, "spanId": exporter.session_span, "name": "hrns session", "kind": 1,
        "startTimeUnixNano": exporter.session_start.to_string(), "endTimeUnixNano": now_ns().to_string(),
        "attributes": exporter.session_attrs});
    if let Some(parent) = &exporter.parent { span["parentSpanId"] = json!(parent); }
    exporter.send(Item::Span(span));
    let dropped = exporter.dropped.load(Ordering::Relaxed);
    if dropped > 0 { eprintln!("hrns: OpenTelemetry queue was full; {dropped} records were dropped"); }
    let (done_tx, done_rx) = sync_channel(1);
    if exporter.tx.offer(Item::Flush(done_tx)) { let _ = done_rx.recv_timeout(Duration::from_secs(3)); }
}

trait SendTimeout { fn offer(&self, item: Item) -> bool; }
impl SendTimeout for SyncSender<Item> {
    fn offer(&self, mut item: Item) -> bool {
        for _ in 0..30 {
            match self.try_send(item) {
                Ok(()) => return true,
                Err(TrySendError::Full(back)) => { item = back; std::thread::sleep(Duration::from_millis(100)); }
                Err(TrySendError::Disconnected(_)) => return false,
            }
        }
        false
    }
}

struct Worker { settings: Settings, resource: Value, agent: Option<ureq::Agent> }

impl Worker {
    fn run(mut self, rx: Receiver<Item>) {
        let (mut spans, mut points) = (Vec::new(), Vec::new());
        loop {
            let item = rx.recv_timeout(Duration::from_secs(2));
            let (mut flushed, mut idle) = (None, false);
            match item {
                Ok(Item::Span(span)) => spans.push(span),
                Ok(Item::Point(name, unit, point)) => points.push((name, unit, point)),
                Ok(Item::Flush(done)) => flushed = Some(done),
                Err(RecvTimeoutError::Timeout) => idle = true,
                Err(RecvTimeoutError::Disconnected) => { self.export(&mut spans, &mut points); return; }
            }
            let due = flushed.is_some() || idle || spans.len() + points.len() >= BATCH;
            if due { self.export(&mut spans, &mut points); }
            if let Some(done) = flushed { let _ = done.send(()); }
        }
    }

    fn export(&mut self, spans: &mut Vec<Value>, points: &mut Vec<(&'static str, &'static str, Value)>) {
        let scope = json!({"name": "hrns", "version": env!("CARGO_PKG_VERSION")});
        if !spans.is_empty() && let Some(url) = self.settings.traces.clone() {
            let body = json!({"resourceSpans": [{"resource": self.resource, "scopeSpans": [{"scope": scope, "spans": spans}]}]});
            self.post(&url, &body);
        }
        spans.clear();
        if !points.is_empty() && let Some(url) = self.settings.metrics.clone() {
            let body = json!({"resourceMetrics": [{"resource": self.resource, "scopeMetrics": [{"scope": scope, "metrics": metrics(points)}]}]});
            self.post(&url, &body);
        }
        points.clear();
    }

    fn post(&mut self, url: &str, body: &Value) {
        let agent = self.agent.get_or_insert_with(|| ureq::Agent::config_builder()
            .timeout_global(Some(Duration::from_secs(5))).max_redirects(0).http_status_as_error(false).build().into());
        let mut request = agent.post(url).header("content-type", "application/json");
        for (key, value) in &self.settings.headers { request = request.header(key.as_str(), value.as_str()); }
        let ok = request.send(body.to_string()).is_ok_and(|response| response.status().is_success());
        if !ok && !NOTICE.swap(true, Ordering::Relaxed) {
            // The URL may carry a token in its query, so print only scheme and host.
            let host = url.split('/').take(3).collect::<Vec<_>>().join("/");
            eprintln!("hrns: OpenTelemetry export to {host} failed; that batch was dropped (later failures are silent)");
        }
    }
}

/// Points of the same instrument share one metric entry.
fn metrics(points: &[(&'static str, &'static str, Value)]) -> Vec<Value> {
    let mut out: Vec<Value> = Vec::new();
    for (name, unit, point) in points {
        match out.iter_mut().find(|m| m["name"] == *name) {
            Some(metric) => { if let Some(a) = metric["histogram"]["dataPoints"].as_array_mut() { a.push(point.clone()) } }
            None => out.push(json!({"name": name, "unit": unit,
                "histogram": {"aggregationTemporality": 1, "dataPoints": [point]}})),
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn env(pairs: &'static [(&'static str, &'static str)]) -> impl Fn(&str) -> Option<String> {
        move |key| pairs.iter().find(|(k, _)| *k == key).map(|(_, v)| (*v).to_owned())
    }

    #[test]
    fn export_is_off_unless_an_endpoint_is_configured() {
        assert_eq!(settings(&env(&[]), None), None);
        assert_eq!(settings(&env(&[("OTEL_SERVICE_NAME", "x")]), None), None);
        assert_eq!(settings(&env(&[("OTEL_EXPORTER_OTLP_ENDPOINT", "http://c:4318"), ("OTEL_SDK_DISABLED", "true")]), None), None);
        assert_eq!(settings(&env(&[("OTEL_EXPORTER_OTLP_PROTOCOL", "grpc")]), Some("http://c:4318")), None);
        assert_eq!(settings(&env(&[]), Some("ftp://c")), None);
    }

    #[test]
    fn standard_variables_resolve_signal_endpoints_headers_and_resource() {
        let s = settings(&env(&[("OTEL_EXPORTER_OTLP_ENDPOINT", "http://c:4318/"),
            ("OTEL_EXPORTER_OTLP_METRICS_ENDPOINT", "https://m.example/custom"),
            ("OTEL_EXPORTER_OTLP_HEADERS", "authorization=Bearer%20t, x-a = b"),
            ("OTEL_RESOURCE_ATTRIBUTES", "service.name=svc,deployment.environment=lab")]), None).unwrap();
        assert_eq!(s.traces.as_deref(), Some("http://c:4318/v1/traces"));
        assert_eq!(s.metrics.as_deref(), Some("https://m.example/custom"));
        assert_eq!(s.headers, vec![("authorization".into(), "Bearer t".into()), ("x-a".into(), "b".into())]);
        assert_eq!(s.service, "svc");
        let config = settings(&env(&[("OTEL_METRICS_EXPORTER", "none")]), Some("http://local:4318")).unwrap();
        assert_eq!((config.traces.as_deref(), config.metrics), (Some("http://local:4318/v1/traces"), None));
        assert_eq!(decode("a%2Cb%"), "a,b%");
    }

    #[test]
    fn attributes_and_histograms_use_otlp_json_shapes() {
        assert_eq!(attr("n", 5)["value"], json!({"intValue":"5"}));
        assert_eq!(attr("r", 1.5)["value"], json!({"doubleValue":1.5}));
        assert_eq!(attr("s", "x")["value"], json!({"stringValue":"x"}));
        let points = vec![("m", "s", json!({"sum":1})), ("m", "s", json!({"sum":2})), ("t", "{token}", json!({"sum":3}))];
        let out = metrics(&points);
        assert_eq!(out.len(), 2);
        assert_eq!(out[0]["histogram"]["dataPoints"].as_array().unwrap().len(), 2);
        assert_eq!(random_hex(16).len(), 32);
        assert_ne!(random_hex(8), random_hex(8));
    }
}
