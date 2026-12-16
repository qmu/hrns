//! Optional direct HTTP backend; absent from broker-only builds.
use crate::{
    config::Config,
    error::{Context, Result},
};
use serde_json::{Value, json};
use std::{
    ffi::CString,
    fs::{File, OpenOptions},
    io::{ErrorKind, Read},
    os::{
        fd::{AsRawFd, FromRawFd},
        unix::{
            ffi::OsStrExt,
            fs::{MetadataExt, OpenOptionsExt},
        },
    },
    path::Path,
    time::{Duration, Instant},
};

#[cfg(all(feature = "full", any(target_os = "macos", test)))]
mod desktop_sse;

pub fn complete(
    agent: &mut Option<ureq::Agent>,
    config: &Config,
    workspace_root: &Path,
    body: Value,
    deadline: Option<Instant>,
    #[cfg(feature = "full")]
    exposure: Option<&crate::mcp_client::ModelExposure>,
    #[cfg(all(feature = "full", any(target_os = "macos", test)))]
    desktop: Option<&mut dyn FnMut(&str)>,
) -> Result<Value> {
    if config.model.is_empty() {
        bail!("set HRNS_MODEL or --model (or use --fixture)");
    }
    let key = credential(workspace_root)?;
    validate_endpoint(&config.base_url, key.is_some())?;
    complete_with_key(agent, config, key, body, deadline, #[cfg(feature = "full")] exposure,
        #[cfg(all(feature = "full", any(target_os = "macos", test)))] desktop)
}

fn complete_with_key(
    agent: &mut Option<ureq::Agent>,
    config: &Config,
    key: Option<String>,
    mut body: Value,
    deadline: Option<Instant>,
    #[cfg(feature = "full")]
    exposure: Option<&crate::mcp_client::ModelExposure>,
    #[cfg(all(feature = "full", any(target_os = "macos", test)))]
    desktop: Option<&mut dyn FnMut(&str)>,
) -> Result<Value> {
    body=with_model_options(config,body);
    #[cfg(all(feature = "full", any(target_os = "macos", test)))]
    if desktop.is_some() {body["stream"]=json!(true);}
    let endpoint = format!("{}/chat/completions", config.base_url.trim_end_matches('/'));
    let encoded = serde_json::to_string(&body)?;
    #[cfg(feature = "full")]
    if let Some(exposure) = exposure { exposure.record(&body)?; }
    let sent_at = std::time::Instant::now();
    let mut response = send_with_reconnect(agent, config, "provider", deadline, |agent| {
        let mut req = json_post(agent, &endpoint, key.as_deref(), config, deadline)?;
        // The process cache key: a process id and a start time, never a credential.
        if wants_affinity(config) {
            req = req.header(
                "x-session-affinity",
                config.prompt_cache_key.as_deref().unwrap_or(crate::responses::cache_key()),
            );
        }
        req.send(encoded.as_str())
    })?;
    let headers_ms = sent_at.elapsed().as_millis() as u64;
    let status = response.status().as_u16();
    // Bounded server hint for rate limiting; never trusted beyond 60 s.
    let retry_after_ms = response
        .headers()
        .get("retry-after")
        .and_then(|value| value.to_str().ok())
        .and_then(|value| value.trim().parse::<u64>().ok())
        .map(|seconds| seconds.saturating_mul(1000).min(60_000));
    #[cfg(all(feature = "full", any(target_os = "macos", test)))]
    if (200..300).contains(&status) && let Some(delta) = desktop
        && response.headers().get("content-type").and_then(|v|v.to_str().ok())
            .is_some_and(|s| s.starts_with("text/event-stream")) {
        return desktop_sse::collect(response.body_mut().as_reader(),delta,sent_at,headers_ms,key.as_deref());
    }
    let mut bytes = Vec::new();
    response
        .body_mut()
        .as_reader()
        .take(1024 * 1024 + 1)
        .read_to_end(&mut bytes)?;
    if bytes.len() > 1024 * 1024 {
        bail!("provider response exceeds 1 MiB");
    }
    if !(200..300).contains(&status) {
        let data: Value = crate::json_bounds::parse(&bytes).unwrap_or(Value::Null);
        return Ok(http_failure(status, &data, retry_after_ms));
    }
    let mut value: Value = crate::json_bounds::parse(&bytes).context("invalid provider JSON")?;
    if usage_limited(&value) { return Ok(http_failure(status, &value, None)); }
    // This route does not stream, so no first-token time exists to report.
    let latency = json!({"headers":headers_ms, "total":sent_at.elapsed().as_millis() as u64});
    #[cfg(all(feature = "full", any(target_os = "macos", test)))]
    let latency = with_first_byte(latency, sent_at);
    if value.is_object() && value.get("usage").is_none_or(Value::is_null) { value["usage"] = json!({}); }
    if let Some(usage) = value.get_mut("usage").and_then(Value::as_object_mut) { usage.insert("latency_ms".into(), latency); }
    Ok(value)
}

#[cfg(all(feature = "full", any(target_os = "macos", test)))]
fn with_first_byte(mut latency: Value, start: std::time::Instant) -> Value {
    if let Some(ms) = crate::controller::idle_transport::first_byte(start) {
        latency["first_byte"] = json!(ms);
    }
    latency
}

pub(crate) fn with_model_options(config:&Config,mut body:Value)->Value {
    body["model"] = json!(config.model);
    body[&config.max_tokens_parameter] = json!(config.max_output_tokens);
    body["stream"] = json!(false);
    for (key,value) in config.model_options.as_object().unwrap() {
        if key!="reasoning_effort" || value!="default" {body[key]=value.clone();}
    }
    body
}

// Permanent usage stops take precedence over HTTP retry hints. Never echo bodies.
fn usage_limited(data: &Value) -> bool {
    data.pointer("/error/kind").and_then(Value::as_str) == Some("usage_limit")
        || data.pointer("/error/code").and_then(Value::as_str)
            == Some("subscription_sharing_usage_limit_exceeded")
}
fn http_failure(status: u16, data: &Value, retry_after_ms: Option<u64>) -> Value {
    if usage_limited(data) {
        return json!({"error":{"kind":"usage_limit",
            "message":"Provider usage limit reached; automatic retries stopped.",
            "retryable":false,"rate_limited":false}});
    }
    let code = data
        .pointer("/error/code")
        .and_then(Value::as_str)
        .unwrap_or("");
    let message = data
        .pointer("/error/message")
        .and_then(Value::as_str)
        .unwrap_or("")
        .to_lowercase();
    let context = status == 413
        || code == "context_length_exceeded"
        || (status == 400
            && (message.contains("maximum context")
            || message.contains("context length")
            || message.contains("context window")));
    let retryable = [429, 500, 502, 503, 504].contains(&status);
    // Never expose arbitrary server bodies (which may echo credentials/prompts).
    json!({"error":{
        "kind": if context {"context"} else if retryable {"transient"} else {"http"},
        "message":format!("provider HTTP {status}"), "retryable":retryable,
        "rate_limited": status == 429, "retry_after_ms": retry_after_ms
    }})
}

/// One decision-model call (for example Workers AI Clef): POST `body` to a parent-granted
/// HTTPS endpoint with the worker's key. The server body is never echoed on errors.
pub fn decide(agent: &mut Option<ureq::Agent>, config: &Config, workspace_root: &Path, url: &str, body: &Value, deadline: Option<Instant>) -> Result<Value> {
    let key = credential(workspace_root)?;
    if !url.starts_with("https://") {
        bail!("decision endpoint must be HTTPS");
    }
    validate_endpoint(url, key.is_some())?;
    let body = serde_json::to_string(body)?;
    #[cfg(all(feature = "full", any(target_os = "macos", test)))]
    let start = std::time::Instant::now();
    let mut response = send_with_reconnect(agent, config, "decision", deadline, |agent| {
        json_post(agent, url, key.as_deref(), config, deadline)?.send(body.as_str())
    })?;
    let status = response.status().as_u16();
    let mut bytes = Vec::new();
    response.body_mut().as_reader().take(256 * 1024 + 1).read_to_end(&mut bytes)?;
    if bytes.len() > 256 * 1024 {
        bail!("decision response exceeds 256 KiB");
    }
    if !(200..300).contains(&status) {
        return Ok(json!({"error":{"kind":"http","message":format!("decision HTTP {status}")}}));
    }
    let mut value: Value = crate::json_bounds::parse(&bytes).context("invalid decision JSON")?;
    let result = value.get_mut("result").map(Value::take).unwrap_or(value);
    #[cfg(all(feature = "full", any(target_os = "macos", test)))]
    let result = {
        let mut result = result;
        if result.is_object() && (result["usage"].is_null() || result["usage"].is_object()) {
            result["usage"]["latency_ms"] = with_first_byte(json!({"total":start.elapsed().as_millis()}),start);
        }
        result
    };
    Ok(result)
}

fn json_post(
    agent: &ureq::Agent,
    url: &str,
    key: Option<&str>,
    config: &Config,
    deadline: Option<Instant>,
) -> std::result::Result<ureq::RequestBuilder<ureq::typestate::WithBody>, ureq::Error> {
    let request = agent.post(url).header("Content-Type", "application/json");
    // Override this request only. The pooled agent can also serve core turns.
    let request = if let Some(end) = deadline {
        let remaining = end.checked_duration_since(Instant::now())
            .ok_or(ureq::Error::Timeout(ureq::Timeout::Global))?;
        request.config().timeout_global(Some(remaining.min(Duration::from_secs(config.http_timeout_secs)))).build()
    } else { request };
    Ok(match key {
        Some(key) => request.header("Authorization", format!("Bearer {key}")),
        None => request,
    })
}

fn send_with_reconnect(
    agent: &mut Option<ureq::Agent>,
    config: &Config,
    route: &str,
    deadline: Option<Instant>,
    send: impl Fn(&ureq::Agent) -> std::result::Result<ureq::http::Response<ureq::Body>, ureq::Error>,
) -> Result<ureq::http::Response<ureq::Body>> {
    let new_agent = || {
        let policy = ureq::Agent::config_builder()
            .timeout_global(Some(Duration::from_secs(config.http_timeout_secs)))
            .max_redirects(0)
            .http_status_as_error(false)
            .build();
        #[cfg(all(feature = "full", any(target_os = "macos", test)))]
        { crate::controller::idle_transport::metered(policy, config.http_timeout_secs) }
        #[cfg(not(all(feature = "full", any(target_os = "macos", test))))]
        { policy.new_agent() }
    };
    let first = send(agent.get_or_insert_with(new_agent));
    // Only a send failure can trigger a replay. The callers read bodies separately.
    let (result, retry_note) = match first {
        Err(ureq::Error::Io(ref io))
            if deadline.is_none() && matches!(
                io.kind(),
                ErrorKind::ConnectionReset | ErrorKind::BrokenPipe
                    | ErrorKind::ConnectionAborted | ErrorKind::UnexpectedEof
            ) =>
        {
            *agent = None;
            (send(agent.insert(new_agent())), "request was retried once")
        }
        _ => (first, "request was not retried"),
    };
    result.map_err(|error| match error {
        ureq::Error::StatusCode(code) => crate::err!("{route} HTTP {code}; {retry_note}"),
        other => crate::err!(
            "{route} transport failure or timeout ({}); {retry_note}",
            transport_kind(&other)
        ),
    })
}

/// Workers AI routes equal values to one model instance. Other providers get the
/// header only when the configuration asks, because it identifies the session.
fn wants_affinity(config: &Config) -> bool {
    config.session_affinity.unwrap_or_else(|| {
        let rest = config.base_url.strip_prefix("https://").unwrap_or("");
        let (host, path) = rest.split_once('/').unwrap_or((rest, ""));
        host.eq_ignore_ascii_case("api.cloudflare.com") && path.split('/').any(|part| part == "ai")
    })
}

fn read_credential(path: &Path, workspace_root: &Path) -> Result<String> {
    let parent = path
        .parent()
        .filter(|p| !p.as_os_str().is_empty())
        .unwrap_or(Path::new("."));
    let parent = parent.canonicalize()?;
    let owner = unsafe { libc::geteuid() };
    let directory = OpenOptions::new()
        .read(true)
        .custom_flags(libc::O_DIRECTORY | libc::O_NOFOLLOW)
        .open(&parent)?;
    let directory_metadata = directory.metadata()?;
    if parent.starts_with(workspace_root)
        || (directory_metadata.uid() != owner && directory_metadata.uid() != 0)
        || directory_metadata.mode() & 0o022 != 0
    {
        bail!("credential directory policy rejected");
    }
    let filename = CString::new(
        path.file_name()
            .context("credential filename missing")?
            .as_bytes(),
    )?;
    let descriptor = unsafe {
        libc::openat(
            directory.as_raw_fd(),
            filename.as_ptr(),
            libc::O_RDONLY | libc::O_NOFOLLOW | libc::O_NONBLOCK | libc::O_CLOEXEC,
        )
    };
    if descriptor < 0 {
        return Err(std::io::Error::last_os_error().into());
    }
    let file = unsafe { File::from_raw_fd(descriptor) };
    let metadata = file.metadata()?;
    if !metadata.is_file()
        || metadata.nlink() != 1
        || (metadata.uid() != owner && metadata.uid() != 0)
        || metadata.mode() & 0o077 != 0
        || metadata.len() > 8192
    {
        bail!("credential file policy rejected");
    }
    let mut key = String::new();
    file.take(8193).read_to_string(&mut key)?;
    if key.len() > 8192 {
        bail!("credential exceeds size limit");
    }
    Ok(key)
}

fn credential(workspace_root: &Path) -> Result<Option<String>> {
    let env_key = std::env::var("HRNS_API_KEY").ok().filter(|s| !s.is_empty());
    let file = std::env::var_os("HRNS_API_KEY_FILE");
    if env_key.is_some() && file.is_some() {
        bail!("set only one of HRNS_API_KEY and HRNS_API_KEY_FILE");
    }
    let key = match file {
        Some(path) => Some(
            read_credential(Path::new(&path), workspace_root)
                .map_err(|_| {
                    crate::err!("cannot read credential file (require private regular single-link UTF-8 file outside workspace, at most 8192 bytes)")
                })?
                .trim_end_matches(['\r', '\n'])
                .to_owned(),
        ),
        None => env_key,
    };
    if key
        .as_ref()
        .is_some_and(|key| key.is_empty() || key.len() > 8192 || key.chars().any(char::is_control))
    {
        bail!("invalid credential value");
    }
    Ok(key)
}

fn validate_endpoint(base: &str, authenticated: bool) -> Result<()> {
    if !(base.starts_with("http://") || base.starts_with("https://"))
        || base.contains(['@', '?', '#', '\\'])
        || base.chars().any(|c| c.is_whitespace() || c.is_control())
    {
        bail!("base URL must be http(s), without credentials, query, or fragment");
    }
    if let Some(rest) = base.strip_prefix("http://") {
        if authenticated {
            bail!("credentials require HTTPS");
        }
        // A literal loopback address only: no DNS or ambiguous numeric host forms.
        let authority = rest.split('/').next().unwrap_or("");
        let loopback = authority == "127.0.0.1"
            || authority == "[::1]"
            || authority
                .parse::<std::net::SocketAddr>()
                .is_ok_and(|addr| addr.ip().is_loopback());
        if !loopback {
            bail!("HTTP is allowed only for unauthenticated literal loopback endpoints");
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::{validate_endpoint, wants_affinity};
    use crate::config::Config;

    #[test]
    fn reconnect_retries_only_selected_io_errors_and_only_once() {
        use std::{cell::Cell, io::ErrorKind};

        let config = Config::default();
        let io_error = |kind| ureq::Error::Io(std::io::Error::from(kind));
        for (error, attempts, detail) in [
            (io_error(ErrorKind::ConnectionReset), 2, "io: ConnectionReset"),
            (io_error(ErrorKind::BrokenPipe), 2, "io: BrokenPipe"),
            (io_error(ErrorKind::ConnectionAborted), 2, "io: ConnectionAborted"),
            (io_error(ErrorKind::UnexpectedEof), 2, "io: UnexpectedEof"),
            (io_error(ErrorKind::PermissionDenied), 1, "io: PermissionDenied"),
            (io_error(ErrorKind::TimedOut), 1, "io: TimedOut"),
            (ureq::Error::Timeout(ureq::Timeout::Global), 1, "timeout: Global"),
            (ureq::Error::StatusCode(503), 1, "provider HTTP 503"),
        ] {
            let mut agent = Some(ureq::Agent::config_builder().max_redirects(1).build().new_agent());
            let error = Cell::new(Some(error));
            let calls = Cell::new(0);
            let result = super::send_with_reconnect(&mut agent, &config, "provider", None, |agent| {
                let call = calls.get();
                calls.set(call + 1);
                assert_eq!(agent.config().max_redirects(), if call == 0 { 1 } else { 0 });
                Err(error.take().unwrap_or_else(|| io_error(ErrorKind::ConnectionReset)))
            });
            assert_eq!(calls.get(), attempts, "{detail}");
            let message = result.err().unwrap().to_string();
            if attempts == 2 {
                assert!(message.contains("io: ConnectionReset"), "{message}");
                assert!(message.contains("request was retried once"), "{message}");
            } else {
                assert!(message.contains(detail), "{message}");
                assert!(message.contains("request was not retried"), "{message}");
            }
        }
    }

    #[test]
    fn chat_completions_recovers_after_reused_connection_closes() {
        use serde_json::json;
        use std::{
            io::{BufRead, BufReader, Read, Write},
            net::{TcpListener, TcpStream},
            thread,
            time::{Duration, Instant},
        };

        fn read_request(stream: &mut BufReader<TcpStream>) {
            let mut line = String::new();
            stream.read_line(&mut line).unwrap();
            assert_eq!(line, "POST /v1/chat/completions HTTP/1.1\r\n");
            let mut content_length = None;
            loop {
                line.clear();
                assert_ne!(stream.read_line(&mut line).unwrap(), 0);
                if line == "\r\n" {
                    break;
                }
                let (name, value) = line.split_once(':').unwrap();
                if name.eq_ignore_ascii_case("content-length") {
                    content_length = Some(value.trim().parse().unwrap());
                }
            }
            stream.read_exact(&mut vec![0; content_length.unwrap()]).unwrap();
        }

        fn respond(stream: &mut TcpStream, connection: &str) {
            let body = r#"{"choices":[{"message":{"role":"assistant","content":"ok"}}]}"#;
            write!(
                stream,
                "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: {connection}\r\n\r\n{body}",
                body.len()
            )
            .unwrap();
        }

        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let address = listener.local_addr().unwrap();
        listener.set_nonblocking(true).unwrap();
        let server = thread::spawn(move || {
            let accept = || {
                let deadline = Instant::now() + Duration::from_secs(5);
                loop {
                    match listener.accept() {
                        Ok((stream, _)) => {
                            stream.set_nonblocking(false).unwrap();
                            stream.set_read_timeout(Some(Duration::from_secs(5))).unwrap();
                            return Some(BufReader::new(stream));
                        }
                        Err(error) if error.kind() == std::io::ErrorKind::WouldBlock => {
                            if Instant::now() >= deadline {
                                return None;
                            }
                            thread::sleep(Duration::from_millis(5));
                        }
                        Err(error) => panic!("accept failed: {error}"),
                    }
                }
            };
            let mut original = accept().unwrap();
            read_request(&mut original);
            respond(original.get_mut(), "keep-alive");
            read_request(&mut original);
            drop(original);
            let Some(mut fresh) = accept() else { return false };
            read_request(&mut fresh);
            respond(fresh.get_mut(), "close");
            true
        });
        let config = Config {
            base_url: format!("http://{address}/v1"),
            model: "fixture".into(),
            http_timeout_secs: 5,
            ..Config::default()
        };
        let mut agent = None;
        let mut complete =
            || super::complete_with_key(&mut agent, &config, None, json!({"messages":[]}), None, #[cfg(feature = "full")] None,
                #[cfg(all(feature = "full", any(target_os = "macos", test)))] None);
        let first = complete();
        let second = complete();
        let used_fresh_connection = server.join().unwrap();
        for result in [first, second] {
            assert_eq!(result.unwrap()["choices"][0]["message"]["content"], "ok");
        }
        assert!(used_fresh_connection);
    }

    #[test]
    fn chat_completions_sends_only_an_explicit_provider_effort() {
        use serde_json::json;
        let mut config=Config::default();
        config.model="fixture".into();
        let base=json!({"messages":[]});
        assert!(super::with_model_options(&config,base.clone()).get("reasoning_effort").is_none());
        config.model_options=json!({"reasoning_effort":"default"});
        assert!(super::with_model_options(&config,base.clone()).get("reasoning_effort").is_none());
        config.model_options=json!({"reasoning_effort":"high"});
        assert_eq!(super::with_model_options(&config,base)["reasoning_effort"],"high");
    }

    #[test]
    fn permanent_usage_limit_overrides_http_retry_hints_without_echoing_payloads() {
        use serde_json::json;
        for error in [json!({"code":"subscription_sharing_usage_limit_exceeded"}),
            json!({"kind":"usage_limit"})] {
            let mut data=json!({"error":error});
            data["error"]["message"]=json!("synthetic-secret-canary context length");
            data["error"]["retryable"]=json!(true);
            for status in [200,400,402,429,503] {
                let result=super::http_failure(status,&data,Some(60000));
                assert_eq!(result["error"]["kind"],"usage_limit");
                assert_eq!(result["error"]["retryable"],false);
                assert_eq!(result["error"]["rate_limited"],false);
                assert!(!result.to_string().contains("canary"));
                assert!(!result.to_string().contains("60000"));
            }
        }
        let unknown=json!({"error":{"code":"other","message":"synthetic-secret-canary"}});
        assert!(!super::usage_limited(&unknown));
        let transient=super::http_failure(429,&unknown,Some(1000));
        assert_eq!(transient["error"]["rate_limited"],true);
        assert_eq!(transient["error"]["retry_after_ms"],1000);
        assert!(!transient.to_string().contains("canary"));
        assert_eq!(super::http_failure(400,&json!({"error":{"code":"context_length_exceeded"}}),None)["error"]["kind"],"context");
    }

    #[test]
    fn affinity_goes_only_to_workers_ai_or_an_explicit_option() {
        let config = |base_url: &str, session_affinity| Config { base_url: base_url.into(), session_affinity, ..Config::default() };
        let workers = "https://api.cloudflare.com/client/v4/accounts/a/ai/v1";
        assert!(wants_affinity(&config(workers, None)));
        assert!(!wants_affinity(&config(workers, Some(false))));
        assert!(wants_affinity(&config("https://example.test/v1", Some(true))));
        for other in ["https://example.test/v1", "https://api.cloudflare.com.evil.test/client/v4/ai/v1",
            "https://api.cloudflare.com/client/v4/accounts/a/d1", "http://127.0.0.1:8080/v1"] {
            assert!(!wants_affinity(&config(other, None)), "{other}");
        }
    }

    #[test]
    fn endpoint_policy_rejects_plaintext_secrets_and_remote_http() {
        assert!(validate_endpoint("https://api.example.test/v1", true).is_ok());
        assert!(validate_endpoint("http://127.0.0.1:8080/v1", false).is_ok());
        assert!(validate_endpoint("http://[::1]:8080/v1", false).is_ok());
        for url in [
            "http://127.0.0.1:8080/v1",
            "http://api.example.test/v1",
            "https://user:secret@example.test/v1",
            "https://example.test/v1?key=secret",
            "https://example.test\\@other.test",
        ] {
            assert!(validate_endpoint(url, true).is_err(), "{url}");
        }
        for url in [
            "http://localhost:8080/v1",
            "http://127.0.0.1.evil.test/v1",
            "http://169.254.169.254/v1",
            "http://2130706433/v1",
        ] {
            assert!(validate_endpoint(url, false).is_err(), "{url}");
        }
    }
}

/// The kind of a transport failure, without the endpoint, headers or body.
fn transport_kind(error: &ureq::Error) -> String {
    match error {
        ureq::Error::Timeout(which) => format!("timeout: {which:?}"),
        ureq::Error::Io(io) => format!("io: {:?}", io.kind()),
        ureq::Error::ConnectionFailed => "connection failed".into(),
        ureq::Error::HostNotFound => "host not found".into(),
        _ => "other".into(),
    }
}
