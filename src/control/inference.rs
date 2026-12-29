mod scopes;
#[cfg(feature = "full")]
pub(crate) mod decision;
use crate::controller::{
    error::{Context, Result},
    store::Store,
    stream::{self, Outcome},
};
use serde_json::{Value, json};
use std::{
    io::{BufReader, Read},
    path::PathBuf,
    time::Duration,
};

const LIMIT_CODE: &str = "subscription_sharing_usage_limit_exceeded";
const ENDPOINT: &str = "https://api.openai.com/v1/responses";
const CODEX_ENDPOINT: &str = "https://chatgpt.com/backend-api/codex/responses";

/// The codex backend takes the leading developer item as `instructions` and
/// has no output-token field; everything else is the validated body unchanged.
/// The Responses API route keeps a session on one cache host only when the
/// session key also travels as a header; `prompt_cache_key` in the body alone left
/// 125 of 126 measured requests uncached (docs/replan-ledger.md, 2026-11-24).
/// The key is a hash of the workspace and session, never a credential.
fn affinity_headers(body: &Value) -> Vec<(&'static str, String)> {
    let Some(key) = body["prompt_cache_key"].as_str()
        .filter(|k| !k.is_empty() && k.len() <= 64 && k.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-' || b == b'_'))
    else { return Vec::new() };
    vec![("session_id", key.to_owned()), ("x-session-affinity", key.to_owned())]
}

fn codex_body(body: &Value) -> Value {
    let mut sent = body.clone();
    if let Some(object) = sent.as_object_mut() {
        object.remove("max_output_tokens");
    }
    let first = sent["input"].as_array().and_then(|items| items.first()).cloned();
    if let Some(first) = first.filter(|item| item["role"] == "developer" && item["content"].is_string()) {
        sent["instructions"] = first["content"].clone();
        if let Some(items) = sent["input"].as_array_mut() { items.remove(0); }
    } else if sent.get("instructions").is_none() {
        sent["instructions"] = json!("");
    }
    sent
}
#[cfg(test)]
static TEST_CODEX_ENDPOINT: std::sync::Mutex<Option<String>> = std::sync::Mutex::new(None);
fn codex_endpoint() -> String {
    #[cfg(test)]
    if let Some(url) = TEST_CODEX_ENDPOINT.lock().ok().and_then(|url| url.clone()) { return url; }
    CODEX_ENDPOINT.into()
}

/// `hrns fan`'s `gpt-*` route: one Responses call through the Codex endpoint and stored ChatGPT
/// sign-in that Full uses. The access token is refreshed at most once per process, under one lock,
/// and stays in this module; the credential store is held only while loading.
#[allow(dead_code)] // used by `hrns fan`; the hrns-control binary has no fan
pub(crate) fn plan_complete(auth_dir: &std::path::Path, body: &Value, timeout: u64) -> Result<Outcome> {
    static ACCESS: std::sync::Mutex<Option<(String, Option<String>)>> = std::sync::Mutex::new(None);
    let mut provider = HttpProvider::new(timeout);
    let key = {
        let mut cached = ACCESS.lock().map_err(|_| crate::err!("access lock poisoned"))?;
        let auth = Store::open(auth_dir)?;
        if auth.load("inference-pause.json")?.is_some_and(|v| v.get("paused") != Some(&Value::Bool(false))) {
            bail!("ChatGPT plan usage paused; review https://chatgpt.com/#settings/Usage before resuming");
        }
        if cached.is_none() {
            if auth.load("account.json")?.is_none() {
                bail!("gpt-* models in hrns fan need a ChatGPT sign-in (hrns control login)");
            }
            let key = provider.access(&auth)?;
            *cached = Some((key, provider.codex_account.clone()));
        }
        let (key, account) = cached.clone().context("access missing")?;
        provider.codex_account = account;
        key
    };
    let mut sent = body.clone();
    sent["stream"] = json!(true);
    sent["store"] = json!(false);
    provider.complete(&key, &sent)
}

pub fn failure(kind: &str, message: &str) -> Value {
    json!({"error":{"kind":kind,"message":message,"retryable":false}})
}
fn paused() -> Value {
    json!({"error":{"kind":"usage_limit","code":LIMIT_CODE,"message":"ChatGPT plan usage paused; review https://chatgpt.com/#settings/Usage before resuming","retryable":false}})
}

fn completion_model_observation(requested: &str, result: &Value) -> Value {
    let (state, matches) = match result.get("model") {
        None | Some(Value::Null) => ("missing", None),
        Some(Value::String(value)) if !value.is_empty() && value.chars().count() <= 256 => (
            if value == requested {
                "match"
            } else {
                "different"
            },
            Some(value == requested),
        ),
        _ => ("unusable", None),
    };
    json!({"requested_model":requested,
        "reported_model":if matches == Some(true) { Some(requested) } else { None },
        "matches_requested_model":matches,"reported_model_state":state})
}

/// Only bounded canonical counters survive, even when delivery is refused later.
/// A settlement observation is not a completion or evidence of client delivery.
fn settlement_observation(request_number:u64, usage:&Value, ledger:&Value) -> Value {
    let bounded=|value:&Value|value.as_u64().filter(|n|*n<=1_000_000_000);
    let mut counts=json!({});
    for key in ["input_tokens", "output_tokens", "total_tokens"] {
        if let Some(n)=bounded(&usage[key]) {counts[key]=json!(n);}
    }
    for key in ["cached_tokens", "cache_write_tokens", "cache_write_5m_tokens", "cache_write_1h_tokens"] {
        if let Some(n)=bounded(&usage["input_tokens_details"][key]) {
            counts["input_tokens_details"][key]=json!(n);
        }
    }
    json!({"kind":"provider_usage_observation_v1","request_number":request_number,
        "usage":counts,"request_total_known":bounded(&usage["total_tokens"]).is_some(),
        "ledger_tokens":ledger["tokens"],"ledger_estimated":ledger["estimated"],
        "delivery":"not_established_by_this_receipt"})
}

fn contains_secret(value: &Value, secrets: &[String]) -> bool {
    match value {
        Value::String(value) => secrets.iter().any(|secret| value.contains(secret)),
        Value::Array(values) => values.iter().any(|value| contains_secret(value, secrets)),
        Value::Object(values) => values.iter().any(|(key, value)| {
            secrets.iter().any(|secret| key.contains(secret)) || contains_secret(value, secrets)
        }),
        _ => false,
    }
}

/// A per-provider API key file (gemini.json, xai.json). `hrns control login-*` stores it in the
/// root store, shared by every connection; a connection's own store takes precedence.
fn direct_key(auth: &Store, file: &str) -> Result<Option<Value>> {
    if let Some(value) = auth.load(file)? { return Ok(Some(value)); }
    let root = std::env::var_os("HOME").map(|home| super::connections::root(std::path::Path::new(&home)));
    Ok(root.filter(|root| root.is_dir()).map(|root| Store::open(&root)).transpose()?
        .and_then(|store| store.load(file).transpose()).transpose()?)
}

fn remember_credentials(auth: &Store, secrets: &mut Vec<String>) -> Result<()> {
    for file in ["anthropic.json", super::xai_route::KEY_FILE] {
        if let Some(key) = auth.load(file)?.and_then(|v| v.get("api_key").and_then(Value::as_str).map(str::to_owned))
            && !secrets.contains(&key) {
            secrets.push(key);
        }
    }
    if let Some(account) = auth.load("account.json")? {
        for field in ["access_token", "refresh_token", "id_token"] {
            let Some(value) = account.get(field).filter(|value| !value.is_null()) else {
                continue;
            };
            let value = value.as_str().context("invalid protected credential")?;
            if value.is_empty() || value.len() > 16384 {
                bail!("invalid protected credential");
            }
            if !secrets.iter().any(|secret| secret == value) {
                secrets.push(value.to_owned());
            }
        }
    }
    Ok(())
}

fn reflected_credential(response: &Value, secrets: &[String]) -> bool {
    if contains_secret(response, secrets) {
        return true;
    }
    let mut rendered = String::new();
    let (mut native_text,mut native_opaque)=(String::new(),String::new());
    if let Some(output) = response.get("output").and_then(Value::as_array) {
        for item in output {
            if let Some(block)=item.pointer("/_hrns_anthropic_block/block") {
                for field in ["thinking","text"] {
                    if let Some(text)=block[field].as_str() {native_text.push_str(text);}
                }
                for field in ["signature","data"] {
                    if let Some(text)=block[field].as_str() {native_opaque.push_str(text);}
                }
            }
            if item.get("type").and_then(Value::as_str) == Some("function_call")
                && let Some(arguments) = item.get("arguments").and_then(Value::as_str)
                && let Ok(decoded) = crate::controller::json::parse(arguments.as_bytes())
                && contains_secret(&decoded, secrets)
            {
                return true;
            }
            if item.get("type").and_then(Value::as_str) == Some("message")
                && item.get("role").and_then(Value::as_str) == Some("assistant")
                && let Some(parts) = item.get("content").and_then(Value::as_array)
            {
                for part in parts {
                    let text = match part.get("type").and_then(Value::as_str) {
                        Some("output_text") => part.get("text"),
                        Some("refusal") => part.get("refusal"),
                        _ => None,
                    };
                    if let Some(text) = text.and_then(Value::as_str) {
                        rendered.push_str(text);
                    }
                }
            }
        }
    }
    secrets.iter().any(|secret| rendered.contains(secret) || native_text.contains(secret) || native_opaque.contains(secret))
}

/// Operator receipt only (never returned to a worker): the provider's own error
/// identifiers when they are identifier-shaped, so an unlisted refusal can be named.
/// Free text such as `error.message` is never recorded.
fn reported_identifiers(body: &Value) -> Value {
    let pick = |pointer: &str| body.pointer(pointer).and_then(Value::as_str)
        .filter(|v| !v.is_empty() && v.len() <= 64
            && v.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b"_.[]".contains(&b)))
        .map(str::to_owned);
    json!({"code":pick("/error/code"),"type":pick("/error/type"),"param":pick("/error/param")})
}

// Export only literal protocol vocabulary, never provider text or arbitrary paths.
// Unknown/missing fields remain null and cannot change failure classification.
fn http_error_labels(body: &Value) -> Value {
    let recognized = |pointer: &str, allowed: &[&str]| {
        body.pointer(pointer).and_then(Value::as_str)
            .filter(|value| allowed.contains(value)).map(str::to_owned)
    };
    json!({
        "recognized_type": recognized("/error/type", &[
            "invalid_request_error", "authentication_error", "permission_error",
            "rate_limit_error", "server_error", "api_error",
        ]),
        "recognized_parameter": recognized("/error/param", &[
            "input", "instructions", "model", "tools", "tool_choice",
            "max_output_tokens", "reasoning", "reasoning.effort", "text",
            "store", "stream", "include", "prompt_cache_key",
            "prompt_cache_retention", "prompt_cache_options", "prompt_cache_breakpoint",
        ]),
    })
}

fn classify(status: u16, body: &Value) -> Value {
    let code = body.pointer("/error/code").and_then(Value::as_str);
    if code == Some(LIMIT_CODE) {
        return paused();
    }
    let transient = code.is_some_and(|v| {
        [
            "subscription_sharing_usage_unavailable",
            "subscription_sharing_user_unavailable",
        ]
        .contains(&v)
    });
    let terminal = code.is_some_and(|v| {
        [
            "subscription_sharing_user_not_eligible",
            "subscription_sharing_unsupported_capability",
            "subscription_sharing_route_not_supported",
            "subscription_sharing_invalid_user",
            "chatpass_v2_scope_not_authorized",
            "chatpass_v2_invalid_authorization_context",
        ]
        .contains(&v)
    });
    // A failed SSE response can carry HTTP 200 even when the request is invalid.
    // Keep explicit subscription routing decisions first; do not retry an
    // unchanged invalid request just because its transport status was successful.
    let invalid_request = code == Some("invalid_request_error")
        || body.pointer("/error/type").and_then(Value::as_str) == Some("invalid_request_error");
    // A window overflow is recoverable by compaction, whatever status carries it;
    // resending the same request cannot succeed.
    let overflow = code == Some("context_length_exceeded") || (status == 413 && !transient && !terminal);
    let retryable = !overflow && (transient || (!terminal && !invalid_request && [200, 429, 500, 502, 503, 504].contains(&status)));
    let message = if invalid_request && !transient && !terminal {
        let labels = http_error_labels(body);
        match labels["recognized_parameter"].as_str() {
            Some(field) => format!("provider rejected the request as invalid (parameter: {field}); correct the request before retrying"),
            None => "provider rejected the request as invalid; correct the request before retrying".to_owned(),
        }
    } else {
        format!("provider HTTP {status}")
    };
    let mut result = json!({"error":{"kind":if overflow{"context"}else if retryable{"transient"}else{"http"},
        "message":message,"retryable":retryable}});
    if transient || terminal {
        result["error"]["code"] = json!(code);
    } else if invalid_request && !overflow {
        result["error"]["reason_code"] = json!("provider_invalid_request");
    }
    result
}

/// The ChatGPT route reports allowance windows in response headers. Only a window of
/// exactly one week counts, so a shorter one is never shown as the weekly figure.
fn weekly_used_percent(headers: &ureq::http::HeaderMap) -> Option<f64> {
    let read = |name: String| headers.get(name.as_str())?.to_str().ok()?.parse::<f64>().ok();
    ["primary", "secondary"].iter().find_map(|window| {
        (read(format!("x-codex-{window}-window-minutes"))? == 10080.0)
            .then(|| read(format!("x-codex-{window}-used-percent"))).flatten()
    })
}

pub trait Provider {
    #[cfg(feature = "full")]
    fn desktop_deadline(&mut self, _end: std::time::Instant) {}
    #[cfg(feature = "full")]
    fn workers_ai(&self, _url: &str, _token: &str, _session: &str, _body: &Value) -> Result<Value> {
        bail!("Workers AI unavailable")
    }
    #[cfg(all(feature = "full", target_os = "macos"))]
    fn warm(&self, _endpoint: &'static str) {}
    fn computer_mode(&mut self) {}
    /// A stored OpenAI API key that carries this computer request instead of the sign-in.
    fn computer_key(&mut self, _key: String) {}
    fn set_profile(&mut self, _profile: &str) {}
    /// True when this model runs through a local command and needs no parent credential.
    fn local_route(&self, _auth: &Store, _model: &str) -> bool { false }
    /// The stored Anthropic key when this model goes to Anthropic directly. The
    /// ChatGPT plan, its credential and its pause do not apply on that route.
    fn anthropic_key(&mut self, _auth: &Store, _model: &str) -> Result<Option<String>> { Ok(None) }
    fn access(&mut self, auth: &Store) -> Result<String>;
    fn complete(&mut self, key: &str, body: &Value) -> Result<Outcome>;
    fn complete_with_preview(&mut self, key: &str, body: &Value, _preview: &mut dyn FnMut(&str)) -> Result<Outcome> {
        self.complete(key, body)
    }
    /// Milliseconds to response headers and to the end of the last request.
    fn timing(&self) -> Option<(u64, u64)> { None }
    /// Content-free size receipt for the last actual HTTP body; absent on other routes.
    fn request_layout(&self) -> Option<super::input_layout::Layout> { None }
    fn first_byte_ms(&self) -> Option<u64> { None }
    /// Milliseconds to the first streamed output delta of the last request.
    fn first_token_ms(&self) -> Option<u64> { None }
    /// Weekly allowance used, in percent, as the last response reported it.
    fn weekly_used_percent(&self) -> Option<f64> { None }
}
pub struct HttpProvider {
    computer: bool,
    computer_key: Option<String>,
    allow_custom_output: bool,
    request_layout: Option<super::input_layout::Layout>,
    /// Set by `access`: the ChatGPT account id when signed in with the
    /// Codex-route client, which selects the chatgpt.com codex backend.
    codex_account: Option<String>,
    /// Set by `access` when an Anthropic API key is stored (anthropic.json);
    /// requests for `claude-*` models then use the Messages route.
    anthropic_key: Option<String>,
    /// Set by the same admission step when a `gemini-*` model runs on a stored Gemini key.
    gemini_key: Option<String>,
    /// Set by the same admission step when a `grok-*` model runs on a stored xAI key.
    xai_key: Option<String>,
    agent: ureq::Agent,
    timing: Option<(u64, u64)>,
    first_byte: Option<u64>,
    first_token: std::rc::Rc<std::cell::Cell<Option<u64>>>,
    weekly_used: Option<f64>,
    timeout: u64,
    total_timeout: u64,
    desktop_deadline: Option<std::time::Instant>,
}
impl HttpProvider {
    pub fn new(timeout: u64) -> Self {
        Self::with_agent(timeout, 1800, super::idle_transport::agent(timeout))
    }
    pub(crate) fn with_agent(timeout: u64, total_timeout: u64, agent: ureq::Agent) -> Self {
        Self {
            computer: false,
            computer_key: None,
            allow_custom_output: false,
            request_layout: None,
            codex_account: None,
            anthropic_key: None,
            gemini_key: None,
            xai_key: None,
            timing: None,
            first_byte: None,
            first_token: Default::default(),
            weekly_used: None,
            timeout,
            total_timeout,
            desktop_deadline: None,
            agent,
        }
    }

    fn remaining(&self) -> Result<Duration> {
        let total = Duration::from_secs(self.total_timeout);
        match self.desktop_deadline {
            Some(end) => end.checked_duration_since(std::time::Instant::now())
                .map(|left| left.min(total)).context("desktop deadline exceeded"),
            None => Ok(total),
        }
    }

    fn post(&self, url: &str) -> Result<ureq::RequestBuilder<ureq::typestate::WithBody>> {
        let request = self.agent.post(url);
        if self.desktop_deadline.is_none() { return Ok(request); }
        let left = self.remaining()?;
        let cap = self.agent.config().timeouts().global.map_or(left, |limit| limit.min(left));
        Ok(request.config().timeout_global(Some(cap)).build())
    }
}
impl Provider for HttpProvider {
    #[cfg(feature = "full")]
    fn desktop_deadline(&mut self, end: std::time::Instant) { self.desktop_deadline = Some(end); }
    #[cfg(feature = "full")]
    fn workers_ai(&self, url: &str, token: &str, session: &str, body: &Value) -> Result<Value> {
        decision::post(self.post(url)?, token, session, body)
    }
    #[cfg(all(feature = "full", target_os = "macos"))]
    fn warm(&self, endpoint: &'static str) {
        // Same pool as the actual POST. No authentication, body, redirects,
        // model admission or speculative generation.
        let _ = self.agent.head(endpoint).config()
            .timeout_global(Some(Duration::from_secs(2))).build().call();
    }
    fn computer_mode(&mut self) { self.computer=true; }
    fn computer_key(&mut self, key: String) { self.computer_key=Some(key); }
    fn set_profile(&mut self, profile: &str) {
        self.allow_custom_output = matches!(profile, crate::controller::profiles::CODEX | crate::controller::profiles::CODEX_MCP);
    }
    fn local_route(&self, auth: &Store, model: &str) -> bool {
        super::anthropic::is_model(model) && auth.load("anthropic.json").is_ok_and(|key| key.is_none())
    }
    fn anthropic_key(&mut self, auth: &Store, model: &str) -> Result<Option<String>> {
        self.anthropic_key=None;
        self.gemini_key=None;
        self.xai_key=None;
        // Grok uses the user's own xAI key, stored like the Gemini key; never another account's.
        if super::xai_route::is_model(model) {
            let key=direct_key(auth,super::xai_route::KEY_FILE)?
                .context("no xAI API key is stored; run hrns control login-xai")?;
            let key=key["api_key"].as_str().filter(|v|super::xai_route::valid_key(v))
                .context("invalid xAI API credentials; no other account was tried")?;
            self.xai_key=Some(key.to_owned());
            return Ok(self.xai_key.clone());
        }
        // Gemini is a direct-key route too: its own key, never another account's.
        if super::gemini_route::is_model(model) {
            let value=direct_key(auth,"gemini.json")?
                .context("no Gemini API key is stored; run hrns control login-gemini")?;
            let key=value["api_key"].as_str().filter(|v|!v.is_empty() && v.len()<=512 && !v.chars().any(char::is_control)).context("invalid Gemini API credentials; no other account was tried")?;
            self.gemini_key=Some(key.to_owned());
            return Ok(self.gemini_key.clone());
        }
        if !super::anthropic::is_model(model) {return Ok(None);}
        if let Some(value)=auth.load("anthropic.json")? {
            if value["reauthentication_required"]==true {bail!("Anthropic API connection requires sign-in; no other account was tried");}
            let key=value["api_key"].as_str().filter(|v|!v.is_empty() && v.len()<=512 && !v.chars().any(char::is_control)).context("invalid Anthropic API credentials; no other account was tried")?;
            self.anthropic_key=Some(key.to_owned());
        }
        Ok(self.anthropic_key.clone())
    }
    fn access(&mut self, auth: &Store) -> Result<String> {
        // This is the OpenAI access path. Anthropic keys are selected only by
        // the model-specific anthropic_key admission path, never as fallback.
        #[cfg(feature="evaluation-compat")]
        if self.computer && std::env::var_os("HRNS_EVAL_COMPUTER_LOOPBACK_PORT").is_some() {return Ok("synthetic-fixture-key".into());}
        // A stored OpenAI API key carries computer requests (pay-as-you-go); the
        // ChatGPT sign-in is then neither read nor refreshed for them.
        if self.computer && let Some(key)=self.computer_key.clone() {self.codex_account=None;return Ok(key);}
        if self.computer && auth.load("account.json")?.as_ref().is_some_and(|v|v["client_id"]==crate::controller::oauth::CODEX_CLIENT) {bail!("computer requires the Responses connection");}
        crate::controller::oauth::refresh(auth, &mut crate::controller::oauth::Http::new())?;
        let account = auth.load("account.json")?.context("account missing")?;
        self.codex_account = (account.get("client_id").and_then(Value::as_str)
            == Some(crate::controller::oauth::CODEX_CLIENT))
            .then(|| account.get("chatgpt_account_id").and_then(Value::as_str).map(str::to_owned))
            .flatten();
        Ok(account
            .get("access_token")
            .and_then(Value::as_str)
            .context("access token missing")?
            .to_owned())
    }
    fn complete(&mut self, key: &str, body: &Value) -> Result<Outcome> {
        self.complete_with_preview(key, body, &mut |_| {})
    }
    fn complete_with_preview(&mut self, key: &str, body: &Value, preview: &mut dyn FnMut(&str)) -> Result<Outcome> {
        self.request_layout=None;
        self.first_byte=None;
        if !self.computer && body["model"].as_str().is_some_and(super::anthropic::is_model) {
            return self.complete_anthropic_with_preview(body,preview);
        }
        if !self.computer && body["model"].as_str().is_some_and(super::gemini_route::is_model) {
            return self.complete_gemini(body,preview);
        }
        if !self.computer && body["model"].as_str().is_some_and(super::xai_route::is_model) {
            return self.complete_xai(body,super::xai_route::ENDPOINT,preview);
        }
        let endpoint=if self.codex_account.is_some() { codex_endpoint() } else { ENDPOINT.into() };
        #[cfg(feature="evaluation-compat")]
        let endpoint=if self.computer && key=="synthetic-fixture-key" {
            let port=std::env::var("HRNS_EVAL_COMPUTER_LOOPBACK_PORT")?.parse::<u16>()?;
            format!("http://127.0.0.1:{port}/v1/responses")
        } else {endpoint};
        let mut request = self.post(&endpoint)?
            .header("Authorization", &format!("Bearer {key}"))
            .header("Accept", "text/event-stream")
            .header("Content-Type", "application/json");
        if self.codex_account.is_none() {
            for (name, value) in affinity_headers(body) { request = request.header(name, value); }
        }
        let sent = match &self.codex_account {
            Some(account) => {
                let session = body["prompt_cache_key"].as_str().unwrap_or("hrns");
                request = request.header("chatgpt-account-id", account)
                    .header("OpenAI-Beta", "responses=experimental")
                    .header("originator", "hrns")
                    .header("User-Agent", concat!("hrns/", env!("CARGO_PKG_VERSION")))
                    .header("session_id", session)
                    .header("x-client-request-id", session);
                codex_body(body)
            }
            None => body.clone(),
        };
        let sent_at = std::time::Instant::now();
        self.timing = None;
        let encoded=serde_json::to_vec(&sent)?;
        self.request_layout=Some(super::input_layout::measure(&sent,&encoded,if self.codex_account.is_some() {"codex_responses"} else {"responses"},false)?);
        let mut response = request.send(encoded)?;
        self.first_byte=super::idle_transport::first_byte(sent_at);
        let headers_ms = sent_at.elapsed().as_millis() as u64;
        let status = response.status().as_u16();
        if status != 200 {
            let mut bytes = Vec::new();
            response
                .body_mut()
                .as_reader()
                .take(65537)
                .read_to_end(&mut bytes)?;
            let body = if bytes.len() <= 65536 {
                crate::controller::json::parse(&bytes).ok()
            } else {
                None
            };
            let parsed = body.is_some();
            return Ok(Outcome::Failed {
                status,
                body: body.unwrap_or(Value::Null),
                parsed,
            });
        }
        self.weekly_used = weekly_used_percent(response.headers());
        let media = response
            .headers()
            .get("Content-Type")
            .and_then(|v| v.to_str().ok())
            .unwrap_or("")
            .split(';')
            .next()
            .unwrap_or("")
            .trim();
        if !matches!(media, "text/event-stream" | "application/octet-stream" | "") {
            bail!("unexpected provider media type");
        }
        self.first_token.set(None);
        let outcome = stream::collect_with_tools(
            stream::FirstDelta::new(BufReader::new(response.body_mut().as_reader()), sent_at, self.first_token.clone()),
            self.allow_custom_output, self.computer,
            preview,
        );
        self.timing = Some((headers_ms, sent_at.elapsed().as_millis() as u64));
        outcome
    }
    fn timing(&self) -> Option<(u64, u64)> { self.timing }
    fn request_layout(&self) -> Option<super::input_layout::Layout> { self.request_layout.clone() }
    fn first_byte_ms(&self) -> Option<u64> { self.first_byte }
    fn first_token_ms(&self) -> Option<u64> { self.first_token.get() }
    fn weekly_used_percent(&self) -> Option<f64> { self.weekly_used }
}
impl HttpProvider {
    fn complete_anthropic_with_preview(&mut self, body:&Value, preview:&mut dyn FnMut(&str))->Result<Outcome> {
        if self.anthropic_key.is_none() && body.get(super::anthropic::THINKING_KEY).is_some() {
            bail!("explicit Anthropic thinking requires direct API credentials; no fallback");
        }
        if self.anthropic_key.is_none() {
            self.first_token.set(None);
            let sent_at = std::time::Instant::now();
            let outcome = super::anthropic::cli_complete(body, self.remaining()?);
            let total = sent_at.elapsed().as_millis() as u64;
            self.timing = Some((total, total));
            return outcome;
        }
        self.complete_anthropic_api_with_preview(body, super::anthropic::ENDPOINT,preview)
    }
    fn complete_gemini(&mut self, body:&Value, preview:&mut dyn FnMut(&str))->Result<Outcome> {
        let key=self.gemini_key.clone().context("Gemini direct key required")?;
        let model=body["model"].as_str().unwrap_or("");
        let sent=super::gemini_route::request(body)?;
        let encoded=serde_json::to_vec(&sent)?;
        let sent_at=std::time::Instant::now();
        self.timing=None;
        self.first_token.set(None);
        let mut response=self.post(&super::gemini_route::url(model)?)?
            .header("x-goog-api-key",&key).header("Content-Type","application/json").send(encoded)?;
        let status=response.status().as_u16();
        self.first_byte=super::idle_transport::first_byte(sent_at);
        let headers_ms=sent_at.elapsed().as_millis() as u64;
        if status!=200 {
            let mut bytes=Vec::new();
            response.body_mut().as_reader().take(65537).read_to_end(&mut bytes)?;
            let parsed=(bytes.len()<=65536).then(||crate::controller::json::parse(&bytes).ok()).flatten();
            let ok=parsed.is_some();
            return Ok(Outcome::Failed{status,body:parsed.unwrap_or(Value::Null),parsed:ok});
        }
        let first=self.first_token.clone();
        let mut shown=|text:&str|{if first.get().is_none() {first.set(Some(sent_at.elapsed().as_millis() as u64));} preview(text)};
        let reply=super::gemini_route::collect(BufReader::new(response.body_mut().as_reader()),&mut shown)?;
        self.timing=Some((headers_ms,sent_at.elapsed().as_millis() as u64));
        let mut outcome=super::gemini_route::outcome(model,&reply)?;
        super::anthropic::annotate_namespaces(body,&mut outcome);
        Ok(outcome)
    }
    fn complete_xai(&mut self, body:&Value, endpoint:&str, preview:&mut dyn FnMut(&str))->Result<Outcome> {
        let key=self.xai_key.clone().context("xAI direct key required")?;
        let sent=super::xai_route::request(body);
        let encoded=serde_json::to_vec(&sent)?;
        self.request_layout=Some(super::input_layout::measure(&sent,&encoded,"xai_responses",false)?);
        let sent_at=std::time::Instant::now();
        self.timing=None;
        let mut response=self.post(endpoint)?
            .header("Authorization",&format!("Bearer {key}"))
            .header("Accept","text/event-stream").header("Content-Type","application/json").send(encoded)?;
        self.first_byte=super::idle_transport::first_byte(sent_at);
        let headers_ms=sent_at.elapsed().as_millis() as u64;
        let status=response.status().as_u16();
        if status!=200 {
            let mut bytes=Vec::new();
            response.body_mut().as_reader().take(65537).read_to_end(&mut bytes)?;
            let parsed=(bytes.len()<=65536).then(||crate::controller::json::parse(&bytes).ok()).flatten();
            let ok=parsed.is_some();
            return Ok(Outcome::Failed{status,body:parsed.unwrap_or(Value::Null),parsed:ok});
        }
        self.first_token.set(None);
        let outcome=stream::collect_with_tools(
            stream::FirstDelta::new(BufReader::new(response.body_mut().as_reader()),sent_at,self.first_token.clone()),
            false,false,preview);
        self.timing=Some((headers_ms,sent_at.elapsed().as_millis() as u64));
        let mut outcome=outcome?;
        super::anthropic::annotate_namespaces(body,&mut outcome);
        Ok(outcome)
    }
    #[cfg(test)]
    pub(super) fn synthetic_anthropic_http(&mut self, body: &Value, endpoint: &str) -> Result<Outcome> {
        let port=endpoint.strip_prefix("http://127.0.0.1:").and_then(|v|v.strip_suffix("/v1/messages"))
            .and_then(|v|v.parse::<u16>().ok()).filter(|v|*v!=0).context("synthetic loopback endpoint required")?;
        self.anthropic_key=Some("synthetic-portable-fixture-key".into());
        self.complete_anthropic_api(body,&format!("http://127.0.0.1:{port}/v1/messages"))
    }
    // The caller fixes the production endpoint. Tests use an isolated loopback
    // listener with a synthetic key; no endpoint override is exposed to clients.
    #[cfg(test)]
    fn complete_anthropic_api(&mut self, body: &Value, endpoint: &str) -> Result<Outcome> {
        self.complete_anthropic_api_with_preview(body,endpoint,&mut |_| {})
    }
    fn complete_anthropic_api_with_preview(&mut self, body:&Value,endpoint:&str,preview:&mut dyn FnMut(&str))->Result<Outcome> {
        self.request_layout=None;
        let key = self.anthropic_key.clone().context("Anthropic direct key required")?;
        let sent = super::anthropic::request(body)?;
        let encoded=serde_json::to_vec(&sent)?;
        self.request_layout=Some(super::input_layout::measure(&sent,&encoded,"anthropic_messages",false)?);
        let sent_at = std::time::Instant::now();
        self.timing = None;
        let mut response = self.post(endpoint)?
            .header("x-api-key", &key)
            .header("anthropic-version", super::anthropic::VERSION)
            .header("Accept", "text/event-stream")
            .header("Content-Type", "application/json")
            .send(encoded)?;
        self.first_byte=super::idle_transport::first_byte(sent_at);
        let headers_ms = sent_at.elapsed().as_millis() as u64;
        let status = response.status().as_u16();
        if status != 200 {
            let mut bytes = Vec::new();
            response.body_mut().as_reader().take(65537).read_to_end(&mut bytes)?;
            let body = (bytes.len() <= 65536).then(|| crate::controller::json::parse(&bytes).ok()).flatten();
            let parsed = body.is_some();
            return Ok(Outcome::Failed { status, body: body.unwrap_or(Value::Null), parsed });
        }
        self.first_token.set(None);
        let outcome = super::anthropic::collect_with_preview(stream::FirstDelta::new(
            BufReader::new(response.body_mut().as_reader()), sent_at, self.first_token.clone()),preview);
        self.timing = Some((headers_ms, sent_at.elapsed().as_millis() as u64));
        outcome.and_then(|mut outcome| {
            super::anthropic::history::bind(body,&sent,&mut outcome)?;
            super::anthropic::annotate_namespaces(body, &mut outcome); Ok(outcome)
        })
    }
}

/// The budget, receipts and policy of one broker run. Admission and settlement
/// hold it briefly; the provider call in between does not, so requests overlap.
pub struct Ledger {
    run: Store,
    auth: PathBuf,
    policy: Value,
    usage: Value,
    /// Admitted requests not yet settled. Their reservations are estimates.
    outstanding: u64,
    // A reservation stays estimated until its own receipt settles it. Another
    // call finishing later must never clear a missing receipt.
    estimates: u64,
    ledger_id: String,
    scopes: scopes::Scopes,
    usage_probe_available: bool,
}
impl<P: Provider> std::ops::Deref for Broker<P> {
    type Target = Ledger;
    fn deref(&self) -> &Ledger { &self.ledger }
}
impl<P: Provider> std::ops::DerefMut for Broker<P> {
    fn deref_mut(&mut self) -> &mut Ledger { &mut self.ledger }
}
/// One admitted request, between its budget reservation and its settlement.
pub struct Ticket {
    pub body: Value,
    pub key: String,
    pub(super) secrets: Vec<String>,
    auth_dir: PathBuf,
    computer: bool,
    requests: u64,
    estimate: u64,
    scope: Option<String>,
    usage_probe: Option<super::store::PauseStamp>,
}
pub enum Admission {
    Go(Ticket),
    Reply(Value),
}
pub struct Broker<P: Provider> {
    ledger: Ledger,
    provider: P,
}
impl<P: Provider> Broker<P> {
    pub fn new(run: Store, auth: PathBuf, policy: Value, mut provider: P) -> Result<Self> {
        run.validate_receipts()?;
        total_timeout(&policy)?;
        if let Some(bound) = policy.get("input_token_bound") {
            validate_input_bound(&policy, bound.as_u64().context("invalid input token bound")?)?;
        }
        if let Some(mode) = policy.get("anthropic_thinking") {
            validate_thinking(&policy, mode.as_str().context("invalid parent thinking mode")?)?;
        }
        if super::messages::selected(&policy) {super::messages::validate_policy(&policy)?;}
        if super::portable::selected(&policy) {super::portable::validate_policy(&policy)?;}
        if policy.get("usage_probe_once").is_some_and(|v|!v.is_boolean()) {bail!("invalid usage probe grant");}
        let probe=run.load("usage-probe.json")?;
        if probe.as_ref().is_some_and(|v|v!=&json!({"attempted":true})) {bail!("invalid usage probe record");}
        let usage_probe_available=policy["usage_probe_once"]==true && probe.is_none();
        let saved = run.load("budget.json")?;
        if let Some(saved) = &saved
            && (saved.get("policy") != Some(&policy)
                || saved.get("requests").and_then(Value::as_u64).is_none()
                || saved.get("tokens").and_then(Value::as_u64).is_none()
                || saved.get("estimated").and_then(Value::as_bool).is_none())
        {
            bail!("saved broker policy or budget differs");
        }
        // Non-secret durable identity, distinct from socket location and credentials.
        let policy_sha256: String = aws_lc_rs::digest::digest(&aws_lc_rs::digest::SHA256,
            &serde_json::to_vec(&policy)?).as_ref().iter().map(|b| format!("{b:02x}")).collect();
        let identity = match run.load("ledger-identity.json")? {
            Some(value) => value,
            None => {
                let mut random = [0u8; 32];
                aws_lc_rs::rand::fill(&mut random)?;
                let id: String = random.iter().map(|b| format!("{b:02x}")).collect();
                let value = json!({"kind":"hrns_broker_ledger_identity_v1",
                    "ledger_id":id,"policy_sha256":policy_sha256});
                run.save("ledger-identity.json", &value)?;
                value
            }
        };
        let valid_id = identity["ledger_id"].as_str().filter(|id| id.len()==64
            && id.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)));
        if identity.as_object().is_none_or(|v|v.len()!=3)
            || identity["kind"]!="hrns_broker_ledger_identity_v1"
            || identity["policy_sha256"]!=policy_sha256 || valid_id.is_none() {
            bail!("saved broker ledger identity differs or is invalid");
        }
        let ledger_id = valid_id.unwrap().to_owned();
        provider.set_profile(
            policy["request_profile"]
                .as_str()
                .unwrap_or("hrns-strict-v1"),
        );
        let initialize = saved.is_none();
        let mut usage = saved
            .unwrap_or_else(|| json!({"policy":policy,"requests":0,"tokens":0,"estimated":false,"halted":false}));
        // There is no live owner of a reservation after restart. Never replay
        // or reinterpret its exposure as an unused grant.
        if policy.get("input_token_bound").is_some() && usage["estimated"] == true {
            usage["halted"] = json!(true);
            run.save("budget.json", &usage)?;
        } else if initialize {
            // Publish the original zero-use grant before exposing a gateway/socket.
            // Authentication and admission have not happened; this is not a charge.
            run.save("budget.json", &usage)?;
        }
        let scopes=scopes::Scopes::load(&run,&ledger_id)?;
        if scopes.uncertain() {usage["halted"]=json!(true);usage["estimated"]=json!(true);run.save("budget.json",&usage)?;}
        let estimates = u64::from(usage["estimated"] == true);
        Ok(Self { ledger: Ledger { run, auth, policy, usage, estimates, outstanding: 0, ledger_id, scopes, usage_probe_available }, provider })
    }
    pub fn complete(&mut self, body: Value) -> Result<Value> {
        if super::messages::selected(&self.ledger.policy) {return Ok(failure("policy","native Messages requires original wire transport"));}
        let ticket = match self.ledger.admit(&mut self.provider, body)? {
            Admission::Reply(reply) => return Ok(reply),
            Admission::Go(ticket) => ticket,
        };
        let result = self.provider.complete(&ticket.key, &ticket.body);
        self.ledger.settle(&self.provider, ticket, result)
    }
    pub fn into_parts(self) -> (Ledger, P) { (self.ledger, self.provider) }
}
impl Broker<HttpProvider> {
    pub fn complete_messages(&mut self, body:Vec<u8>, path:String, version:Option<String>, beta:Option<String>, browser:Option<String>) -> Result<(Value,Option<Vec<u8>>)> {
        let wire=super::messages::Wire::new(body,path,version,beta,browser,&self.ledger.policy)?;
        self.deliver_messages(wire,super::anthropic::ENDPOINT)
    }
    #[cfg(test)]
    pub(super) fn synthetic_messages(&mut self,wire:super::messages::Wire,endpoint:&str)->Result<(Value,Option<Vec<u8>>)> {
        self.deliver_messages(wire,endpoint)
    }
    fn deliver_messages(&mut self,wire:super::messages::Wire,endpoint:&str)->Result<(Value,Option<Vec<u8>>)> {
        let ticket=match self.ledger.admit(&mut self.provider,wire.value.clone())? {
            Admission::Reply(reply)=>return Ok((reply,None)),Admission::Go(ticket)=>ticket,
        };
        let mut raw=None;
        let result=(|| {
            let receipt=wire.receipt();
            if contains_secret(&receipt,&ticket.secrets) {bail!("native wire metadata contains protected credential");}
            self.ledger.run.append_receipt(&format!("wire-request-{}.json",ticket.requests+1),&receipt)?;
            let (outcome,bytes)=self.provider.complete_native_messages(&ticket.key,&wire,endpoint)?;
            raw=Some(bytes);Ok(outcome)
        })();
        let value=self.ledger.settle(&self.provider,ticket,result)?;
        if value["status"]!="completed" || value.get("error").is_some_and(|v|!v.is_null()) {raw=None;}
        Ok((value,raw))
    }
}
impl HttpProvider {
    fn complete_native_messages(&mut self,key:&str,wire:&super::messages::Wire,endpoint:&str)->Result<(Outcome,Vec<u8>)> {
        self.timing=None;self.first_token.set(None);
        self.request_layout=None;
        self.request_layout=Some(super::input_layout::measure(&wire.value,&wire.body,"native_messages_passthrough",true)?);
        let sent_at=std::time::Instant::now();
        let url=if wire.path.ends_with("?beta=true") {format!("{endpoint}?beta=true")} else {endpoint.into()};
        let mut request=self.agent.post(url).header("x-api-key",key)
            .header("anthropic-version",super::anthropic::VERSION)
            .header("Accept","text/event-stream").header("Content-Type","application/json");
        if let Some(beta)=&wire.beta {request=request.header("anthropic-beta",beta);}
        if let Some(browser)=&wire.browser {request=request.header("anthropic-dangerous-direct-browser-access",browser);}
        let mut response=request.send(&wire.body)?;
        let headers=sent_at.elapsed().as_millis() as u64;
        let status=response.status().as_u16();
        let mut bytes=Vec::new();
        response.body_mut().as_reader().take((super::messages::RESPONSE_LIMIT+1) as u64).read_to_end(&mut bytes)?;
        self.timing=Some((headers,sent_at.elapsed().as_millis() as u64));
        if bytes.len()>super::messages::RESPONSE_LIMIT {bail!("native Messages response exceeds bound");}
        if status!=200 {
            let parsed=super::json::parse(&bytes).ok();
            return Ok((Outcome::Failed{status,parsed:parsed.is_some(),body:parsed.unwrap_or(Value::Null)},Vec::new()));
        }
        let mut outcome=super::anthropic::collect(std::io::Cursor::new(&bytes))?;
        if let Outcome::Completed(value)=&mut outcome {
            value["_hrns_native_wire_reflection"]=super::messages::reflection_view(&bytes)?;
        }
        Ok((outcome,bytes))
    }
}
impl Ledger {
    pub(super) fn reserve_designer(&self) -> Result<(String,PathBuf,u64)> {
        let model=self.policy["designer_model"].as_str().context("designer not granted")?;
        let limit=self.policy["designer_max_requests"].as_u64().context("missing designer budget")?;
        let used=match self.run.load("designer-requests.json")? {
            Some(v)=>v.as_u64().context("invalid designer request count")?, None=>0,
        };
        if used>=limit {bail!("designer request budget exhausted");}
        self.run.save("designer-requests.json",&json!(used+1))?;
        Ok((model.into(),self.auth.clone(),self.policy["timeout"].as_u64().context("missing timeout")?))
    }

    #[cfg(all(feature = "full", target_os = "macos"))]
    pub(super) fn warm_endpoint(&self, model:&str) -> Option<&'static str> {
        if self.policy["model"] != model && !self.policy["models"].as_array()
            .is_some_and(|models|models.iter().any(|m|m==model)) {return None;}
        if self.usage["halted"] == true {return None;}
        if super::gemini_route::is_model(model) {return Some(super::gemini_route::ENDPOINT);}
        if super::xai_route::is_model(model) {return Some(super::xai_route::ENDPOINT);}
        let auth = Store::open(&self.auth).ok()?;
        if super::anthropic::is_model(model) {
            return auth.load("anthropic.json").ok()??.is_object().then_some(super::anthropic::ENDPOINT);
        }
        let account = auth.load("account.json").ok()??;
        Some(if account["client_id"] == super::oauth::CODEX_CLIENT {CODEX_ENDPOINT} else {ENDPOINT})
    }

    pub fn profile(&self) -> String {
        self.policy["request_profile"].as_str().unwrap_or("hrns-strict-v1").to_owned()
    }
    pub fn validate(&self, body: &Value) -> Result<()> {
        if super::messages::selected(&self.policy) {return super::messages::validate(body,&self.policy);}
        if super::portable::selected(&self.policy) {return super::portable::validate(body,&self.policy);}
        if super::anthropic::history::has_history(body) {
            if !body["model"].as_str().is_some_and(super::anthropic::is_model) {
                bail!("native Anthropic history cannot cross model providers");
            }
            let mut native = body.clone();
            apply_thinking(&self.policy, &mut native);
            super::anthropic::request(&native)?;
        }
        if body["model"].as_str().is_some_and(super::anthropic::is_model) {
            super::anthropic::request_effort(body)?;
        }
        if self.policy.get("request_profile").is_some() {
            return crate::controller::profiles::validate(body, &self.policy);
        }
        let fields = body.as_object().context("request must be object")?;
        // Names only: request contents and policy values stay out of the message.
        let mut differs=Vec::new();
        if fields.keys().any(|k| {
            !matches!(
                k.as_str(),
                "model" | "input" | "tools" | "reasoning" | "store" | "stream" | "include" | "text" | "max_output_tokens"
                    | "parallel_tool_calls" | "prompt_cache_key" | "prompt_cache_options"
            )
        }) {differs.push("unexpected field");}
        if crate::prompt_cache::validate(body).is_err() {differs.push("prompt cache policy");}
        if body.get("parallel_tool_calls").is_some_and(|v| !v.is_boolean()) {differs.push("parallel_tool_calls");}
        if body.get("prompt_cache_key").is_some_and(|v| !v.as_str().is_some_and(|k| !k.is_empty() && k.len() <= 64)) {differs.push("prompt_cache_key");}
        if !(body.get("model") == self.policy.get("model")
            || self
                .policy
                .get("models")
                .and_then(Value::as_array)
                .is_some_and(|models| {
                    body.get("model")
                        .is_some_and(|model| models.contains(model))
                })) {differs.push("model");}
        let effort = body.pointer("/reasoning/effort").filter(|effort|
            **effort == self.policy["effort"] || self.policy["efforts"].as_array()
                .is_some_and(|allowed| allowed.contains(effort))).unwrap_or(&self.policy["effort"]);
        let mut expected_reasoning = (effort!="default").then(||json!({"effort":effort}));
        if let Some(summary) = self.policy.get("reasoning_summary")
            && let Some(reasoning)=expected_reasoning.as_mut() {reasoning["summary"] = summary.clone();}
        if body.get("reasoning") != expected_reasoning.as_ref() {differs.push("reasoning");}
        if body.get("store") != Some(&Value::Bool(false)) {differs.push("store");}
        if body.get("stream") != Some(&Value::Bool(true)) {differs.push("stream");}
        if body.get("include") != Some(&json!(["reasoning.encrypted_content"])) {differs.push("include");}
        if !differs.is_empty() {
            bail!("{} {}",differs.join(", "),if differs.len()==1 {"differs"} else {"differ"});
        }
        if !body.get("max_output_tokens").and_then(Value::as_u64).is_some_and(|limit|
            (16..=self.policy["max_output_tokens"].as_u64().unwrap_or(32_768)).contains(&limit)) {
            bail!("request output token limit exceeds broker policy");
        }
        match self.policy.get("text_verbosity") {
            Some(value) if !value.is_null() => {
                if body.get("text") != Some(&json!({"verbosity":value})) {
                    bail!("verbosity differs");
                }
            }
            _ => {
                if body.get("text").is_some() {
                    bail!("unexpected verbosity");
                }
            }
        }
        for item in body
            .get("input")
            .and_then(Value::as_array)
            .context("input history required")?
        {
            if !item.is_object()
                || item.get("tools").is_some()
                || !matches!(
                    item.get("type")
                        .and_then(Value::as_str)
                        .unwrap_or("message"),
                    "message" | "reasoning" | "function_call" | "function_call_output"
                )
                || item.get("type").and_then(Value::as_str) == Some("function_call")
                    && item
                        .get("namespace")
                        .is_some_and(|v| v.as_str() != Some("hrns"))
            {
                bail!("unsupported input history");
            }
        }
        if let Some(groups) = body.get("tools") {
            for group in groups.as_array().context("tool groups must be array")? {
                if group.get("type").and_then(Value::as_str) != Some("namespace")
                    || group.get("name").and_then(Value::as_str) != Some("hrns")
                {
                    bail!("hosted tools rejected");
                }
                for function in group
                    .get("tools")
                    .and_then(Value::as_array)
                    .context("namespace functions required")?
                {
                    if function.get("type").and_then(Value::as_str) != Some("function") {
                        bail!("only function tools allowed");
                    }
                }
            }
        }
        Ok(())
    }
    fn record_provider_error(&self, request_number:u64, detail:&Value) -> Result<()> {
        // The latest alias is convenient for operators. Per-request receipts retain
        // earlier failures when a later fixed candidate also fails upstream.
        self.run.append_receipt(&format!("provider-error-{request_number}.json"),detail)?;
        self.run.save("provider-error.json",detail)
    }
    fn transport_failure(error: &(dyn std::error::Error + Send + Sync + 'static)) -> (&'static str, &'static str) {
        let mut current:Option<&(dyn std::error::Error+'static)>=Some(error);
        for _ in 0..16 {
            let Some(cause)=current else {break;};
            if cause.downcast_ref::<ureq::Error>().is_some_and(|e|matches!(e,ureq::Error::Timeout(_)))
                || cause.downcast_ref::<std::io::Error>().is_some_and(|e|e.kind()==std::io::ErrorKind::TimedOut)
                || matches!(cause.to_string().as_str(),"timeout expired"|"timed out") {
                return ("timeout","provider request timed out; not retried");
            }
            // io::Error::source may expose the inner error's source, skipping
            // the wrapped ureq::Error itself. Inspect its retained object first.
            current=cause.downcast_ref::<std::io::Error>()
                .and_then(|error|error.get_ref().map(|inner|inner as &(dyn std::error::Error+'static)))
                .or_else(||cause.source());
        }
        ("transport","provider stream failed")
    }
    fn transport_detail(error:&(dyn std::error::Error+Send+Sync+'static),secrets:&[String])->String {
        let text=error.to_string();
        if secrets.iter().any(|secret|text.contains(secret)) {"redacted".into()}
        else {text.chars().take(200).collect()}
    }

    /// Bounded, durable evidence for a quota rejection before any provider call.
    /// The input identity is hashed before projection; no prompt/header/key is kept.
    fn record_quota_refusal(&self, input_sha256: &str) -> Result<()> {
        let mut receipt=self.run.load("admission-refusals.json")?.unwrap_or_else(||
            json!({"kind":"pre_provider_refusals_v1","entries":[],"observed_at_least":0,"overflowed":false}));
        if receipt.as_object().is_none_or(|m|m.len()!=4)
            || receipt["kind"]!="pre_provider_refusals_v1" || !receipt["overflowed"].is_boolean() {
            bail!("invalid admission refusal record");
        }
        let observed=receipt["observed_at_least"].as_u64().context("invalid refusal count")?;
        let entries=receipt["entries"].as_array().context("invalid refusal entries")?;
        let overflowed=receipt["overflowed"].as_bool().unwrap();
        if entries.len()>64 || (!overflowed && observed!=entries.len() as u64)
            || (overflowed && (entries.len()!=64 || observed!=65)) {
            bail!("invalid admission refusal bounds");
        }
        let digest_ok=|v:&Value|v.as_str().is_some_and(|s|s.len()==64 && s.bytes().all(|b|b.is_ascii_digit() || (b'a'..=b'f').contains(&b)));
        for (i,entry) in entries.iter().enumerate() {
            let ledger=&entry["ledger"];
            if entry.as_object().is_none_or(|m|m.len()!=7) || entry["index"].as_u64()!=Some(i as u64+1)
                || entry["reason"]!="quota_exhausted" || entry["provider_attempted"]!=false
                || entry["input_encoding"]!="serde_json_compact_v1" || !digest_ok(&entry["input_sha256"])
                || !digest_ok(&entry["policy_sha256"]) || ledger.as_object().is_none_or(|m|m.len()!=4)
                || ledger["requests"].as_u64().is_none() || ledger["tokens"].as_u64().is_none()
                || !ledger["estimated"].is_boolean() || !ledger["halted"].is_boolean() {
                bail!("invalid admission refusal entry");
            }
        }
        // Saturate diagnostic storage and writes. Overflow is explicitly incomplete
        // evidence, not a claim that later denials were observed individually.
        if overflowed {return Ok(());}
        let index=observed.checked_add(1).context("refusal counter exhausted")?;
        if entries.len()<64 {
            let encoded=serde_json::to_vec(&self.policy)?;
            let policy_sha256:String=aws_lc_rs::digest::digest(&aws_lc_rs::digest::SHA256,&encoded)
                .as_ref().iter().map(|b|format!("{b:02x}")).collect();
            receipt["entries"].as_array_mut().unwrap().push(json!({"index":index,
                "reason":"quota_exhausted","provider_attempted":false,
                "input_sha256":input_sha256,"input_encoding":"serde_json_compact_v1",
                "policy_sha256":policy_sha256,"ledger":{
                    "requests":self.usage["requests"],"tokens":self.usage["tokens"],
                    "estimated":self.usage["estimated"],"halted":self.usage["halted"]}}));
        } else {receipt["overflowed"]=json!(true);}
        receipt["observed_at_least"]=json!(index);
        self.run.save("admission-refusals.json",&receipt)
    }

    pub fn scope_control(&mut self, request:&Value)->Result<Option<Value>> {
        match self.scopes.control(&self.run,&self.policy,&self.usage,request) {
            Ok(reply)=>Ok(reply),
            Err(_)=>Ok(Some(failure("policy","scope operation unsupported or rejected; not retried"))),
        }
    }
    pub(super) fn admit_computer(&mut self,provider:&mut impl Provider,request:Value)->Result<Admission>{
        let Some(model)=self.policy["computer_model"].as_str() else {return Ok(Admission::Reply(failure("policy","computer not granted")));};
        let api_key=super::computer::api_key(&self.auth)?;
        if self.policy["computer_connection_unavailable"]==true && api_key.is_none() {
            return Ok(Admission::Reply(failure("auth","a unique signed-in ChatGPT connection is required")));
        }
        let mut body=super::computer::body(model,&request)?;
        body["max_output_tokens"]=json!(4096u64.min(self.policy["max_output_tokens"].as_u64().context("missing output limit")?));
        let limit=self.policy["computer_max_requests"].as_u64().context("missing computer request limit")?;
        let used=self.run.load("computer-requests.json")?.map(|v|v.as_u64().context("invalid computer request count")).transpose()?.unwrap_or(0);
        if used>=limit {return Ok(Admission::Reply(failure("budget","computer request budget exhausted")));}
        self.run.save("computer-requests.json",&json!(used+1))?;
        provider.computer_mode();
        if let Some(key)=api_key {provider.computer_key(key);}
        self.admit_body(provider,body,true)
    }
    pub fn admit(&mut self, provider: &mut impl Provider, body: Value) -> Result<Admission> {
        self.admit_body(provider,body,false)
    }
    fn admit_body(&mut self, provider: &mut impl Provider, mut body: Value, computer:bool) -> Result<Admission> {
        if let Some(reply)=self.scope_control(&body)? {return Ok(Admission::Reply(reply));}
        let scope=if body.get("hrns_scope").is_some() {
            if body.as_object().is_none_or(|v|v.len()!=2) || !body["request"].is_object()
                || self.policy.get("input_token_bound").is_none()
                || super::messages::selected(&self.policy) || super::portable::selected(&self.policy) {
                return Ok(Admission::Reply(failure("policy","scoped request requires registered native Responses")));
            }
            let reservation=self.policy["input_token_bound"].as_u64().unwrap()
                .checked_add(body["request"][output_key(&self.policy)].as_u64().unwrap_or(self.policy["max_output_tokens"].as_u64().context("scope output ceiling missing")?).min(self.policy["max_output_tokens"].as_u64().unwrap())).context("scope reservation overflow")?;
            let id=match self.scopes.preflight(&body["hrns_scope"],reservation) {
                Ok(id)=>id,Err(_)=>return Ok(Admission::Reply(failure("policy","scope request rejected; not retried"))),
            };
            body=body["request"].take();Some(id)
        } else {None};
        let bound = self.policy.get("input_token_bound").and_then(Value::as_u64);
        if self.usage["halted"] == true || bound.is_some()
            && self.outstanding == 0 && self.usage["estimated"] == true {
            self.usage["halted"] = json!(true);
            self.run.save("budget.json", &self.usage)?;
            return Ok(Admission::Reply(failure("budget", if bound.is_some() {"registered reservation unresolved; run halted"} else {"broker run halted; not retried"})));
        }
        if !computer && let Err(error)=self.validate(&body) {
            return Ok(Admission::Reply(failure(
                "policy",
                &format!("broker rejected request: {error}; not retried"),
            )));
        }
        let requests=self.usage["requests"].as_u64().context("invalid request accounting")?;
        let tokens=self.usage["tokens"].as_u64().context("invalid token accounting")?;
        let quota_exhausted=requests>=self.policy["max_requests"].as_u64().context("request limit missing")?
            || tokens>=self.policy["max_tokens"].as_u64().context("token limit missing")?;
        let input_sha256=if quota_exhausted {
            let encoded_input=serde_json::to_vec(&body)?;
            Some(aws_lc_rs::digest::digest(&aws_lc_rs::digest::SHA256,&encoded_input)
                .as_ref().iter().map(|b|format!("{b:02x}")).collect::<String>())
        } else {None};
        if !computer && super::portable::selected(&self.policy) {super::portable::prepare(&mut body,&self.policy)?;}
        if !computer {apply_thinking(&self.policy, &mut body);}
        let auth_dir=if computer {self.policy["computer_auth_dir"].as_str().map(PathBuf::from).unwrap_or_else(||self.auth.clone())}
            else {self.auth.clone()};
        let auth = match Store::open(&auth_dir) {
            Ok(value) => value,
            Err(_) => return Ok(Admission::Reply(failure("auth", "provider credentials unavailable"))),
        };
        // The pause records the ChatGPT plan limit; it says nothing about Claude.
        let model = body["model"].as_str().unwrap_or("");
        let direct = match if computer {Ok(None)} else {provider.anthropic_key(&auth, model)} {
            Ok(key) => key,
            Err(_) if super::xai_route::is_model(model) => return Ok(Admission::Reply(failure("auth", "xAI API key unavailable; run hrns control login-xai; no fallback"))),
            Err(_) => return Ok(Admission::Reply(failure("auth", "direct Anthropic credentials unavailable; no fallback"))),
        };
        let anthropic = direct.is_some();
        if !computer && !anthropic && (super::anthropic::history::has_history(&body) || self.policy.get("anthropic_thinking").is_some()) {
            return Ok(Admission::Reply(failure("auth", "native Anthropic history or explicit thinking requires direct API credentials; no fallback")));
        }
        if bound.is_some() && !anthropic {
            return Ok(Admission::Reply(failure("auth", "registered input bound requires direct Anthropic API credentials; no fallback")));
        }
        let local = !computer && !anthropic && provider.local_route(&auth, model);
        let pause=if !local && !anthropic {auth.pause_stamp()?} else {None};
        let probe_granted=!computer && !local && !anthropic && !quota_exhausted && self.usage_probe_available;
        if pause.is_some() && !probe_granted {return Ok(Admission::Reply(paused()));}
        if probe_granted {
            // Spend the sole opportunity before auth/network work, even when currently unpaused.
            // A later limit or broker restart cannot turn it into an automatic retry.
            self.run.save("usage-probe.json",&json!({"attempted":true}))?;
            self.usage_probe_available=false;
        }
        let usage_probe=if probe_granted {pause} else {None};
        if quota_exhausted {
            self.record_quota_refusal(input_sha256.as_deref().context("quota input identity missing")?)?;
            return Ok(Admission::Reply(failure("budget", "broker run budget exhausted")));
        }
        let bytes = serde_json::to_vec(&body)?.len() as u64;
        if bytes > stream::REQUEST_LIMIT as u64 {
            return Ok(Admission::Reply(failure("policy", "broker request exceeds limit")));
        }
        // JSON bytes are not tokens. An earlier byte-for-token gate stopped a
        // Full coding task after only 17,742 of 70,000 measured tokens. Use a
        // rough text estimate for admission; observed usage remains authoritative.
        // Provider overhead can still cross this soft threshold.
        let input_estimate = bytes.div_ceil(4);
        let remaining = self.policy["max_tokens"].as_u64().unwrap_or(0).saturating_sub(tokens);
        let estimate = if let Some(bound) = bound {
            let output = body[output_key(&self.policy)].as_u64().context("validated output limit missing")?;
            let reservation = bound.checked_add(output).context("reservation overflow")?;
            if reservation > remaining {
                return Ok(Admission::Reply(failure("budget", "full registered reservation does not fit; output unchanged")));
            }
            reservation
        } else { bytes };
        if bound.is_none() && input_estimate >= remaining {
            return Ok(Admission::Reply(failure("budget", "broker request input exceeds remaining token threshold")));
        }
        if bound.is_none() && self.policy.get("request_profile").is_none() {
            let allowed_output = remaining - input_estimate;
            if allowed_output < 16 {
                return Ok(Admission::Reply(failure("budget", "broker request has no remaining output allowance")));
            }
            let requested_output = body["max_output_tokens"].as_u64().context("validated output limit missing")?;
            if requested_output > allowed_output {
                body["max_output_tokens"] = json!(allowed_output);
            }
        }
        self.estimates += 1;
        self.usage["requests"] = json!(requests + 1);
        self.usage["tokens"] = json!(tokens.checked_add(estimate).context("budget overflow")?);
        self.usage["estimated"] = json!(true);
        // Until a ticket is fully formed, every fallible credential/receipt
        // operation after the durable reservation must leave a sticky halt.
        if bound.is_some() { self.usage["halted"] = json!(true); }
        self.run.save("budget.json", &self.usage)?;
        if let Some(id)=&scope
            && let Err(error)=self.scopes.reserve(&self.run,id,estimate,requests+1) {
                self.usage["halted"]=json!(true);self.run.save("budget.json",&self.usage)?;return Err(error);
            }
        let mut secrets = Vec::new();
        remember_credentials(&auth, &mut secrets)?;
        let key = match if local { Ok("local-command".to_owned()) } else if let Some(key) = direct { Ok(key) } else { provider.access(&auth) } {
            Ok(value) => value,
            Err(_) => {
                return Ok(Admission::Reply(failure(
                    "auth",
                    "provider credentials unavailable; check sign-in",
                )));
            }
        };
        remember_credentials(&auth, &mut secrets)?;
        if key.is_empty() || key.len() > 16384 {
            return Ok(Admission::Reply(failure("auth", "invalid provider credential")));
        }
        if !secrets.contains(&key) {
            secrets.push(key.clone());
        }
        drop(auth);
        if contains_secret(&body, &secrets) {
            return Ok(Admission::Reply(failure(
                "policy",
                "request contains protected credential; not delivered",
            )));
        }
        // A durable attempted-route receipt, not proof that the provider received
        // or completed this request. Never persist input text or credentials.
        let digest: String = {
            let encoded = serde_json::to_vec(&body)?;
            let digest = aws_lc_rs::digest::digest(&aws_lc_rs::digest::SHA256, &encoded);
            digest
                .as_ref()
                .iter()
                .map(|byte| format!("{byte:02x}"))
                .collect()
        }; // Release the hashing buffer before the network request.
        self.run.append_receipt(
            &format!("request-{}.json", requests + 1),
            &json!({
                "request_number":requests+1, "request_stage":"provider_attempt", "inference_scope":scope,
                "endpoint":if local { "claude-command" } else if body["model"].as_str().is_some_and(super::gemini_route::is_model) { super::gemini_route::ENDPOINT } else if body["model"].as_str().is_some_and(super::xai_route::is_model) { super::xai_route::ENDPOINT } else if anthropic { super::anthropic::ENDPOINT } else { ENDPOINT }, "model":body["model"], "effort":if super::messages::selected(&self.policy) {body.pointer("/output_config/effort")} else {body.pointer("/reasoning/effort")},
                "text_verbosity":self.policy.get("text_verbosity"),
                "request_profile":self.policy.get("request_profile").cloned().unwrap_or(json!("hrns-strict-v1")), "payload_encoding":"serde_json_compact_v1",
                "serialized_payload_sha256":digest
                ,"input_token_bound":bound,"reservation_tokens":estimate,
                "reservation_mode":if bound.is_some() { "registered_input_plus_output" } else { "soft_estimate" }
            }),
        )?;
        self.outstanding += 1;
        if bound.is_some() {
            self.usage["halted"] = json!(false);
            if let Err(error) = self.run.save("budget.json", &self.usage) {
                self.usage["halted"] = json!(true);
                return Err(error);
            }
        }
        Ok(Admission::Go(Ticket { body, key, secrets, requests, estimate, scope, usage_probe,auth_dir,computer }))
    }
    fn settle_estimate(&mut self) {
        self.estimates -= 1;
        self.usage["estimated"] = json!(self.estimates != 0 || self.usage["halted"] == true);
    }

    /// The reservation replaced by what the provider reported. Other admitted
    /// requests may have moved the total meanwhile, so this never rewinds it.
    fn settled_tokens(&self, estimate: u64, actual: u64) -> Result<u64> {
        let current = self.usage["tokens"].as_u64().context("invalid token accounting")?;
        current.saturating_sub(estimate).checked_add(actual).context("budget overflow")
    }
    pub fn settle(&mut self, provider: &impl Provider, ticket: Ticket, result: Result<Outcome>) -> Result<Value> {
        let scope=ticket.scope.clone();let estimate=ticket.estimate;
        let mut ticket=ticket;let usage_probe=ticket.usage_probe.take().map(|stamp|(stamp,ticket.auth_dir.clone()));
        let held_before=self.usage["tokens"].as_u64().context("invalid scope exposure")?;
        let observed=match &result {
            Ok(Outcome::Completed(v))=>v.pointer("/usage/total_tokens").and_then(Value::as_u64),
            Ok(Outcome::Incomplete{total_tokens,..})=>*total_tokens,_=>None,
        }.filter(|n|*n<=1_000_000_000);
        let layout_error=provider.request_layout().and_then(|layout| {
            serde_json::to_value(layout).map_err(Into::into)
                .and_then(|value|self.run.append_receipt(&format!("input-layout-{}.json",ticket.requests+1),&value)).err()
        });
        // Layout is diagnostic, not spend. Retain normal provider observations
        // and settle known usage even if this additional record cannot be saved.
        let settled=self.settle_inner(provider,ticket,result);
        if let Some(id)=scope {
            let receipt=if layout_error.is_some() {Err(crate::err!("scope layout receipt unavailable"))} else {settled.as_ref().map(Clone::clone).map_err(|_|crate::err!("scope settlement unavailable"))};
            match self.scopes.settle(&self.run,&id,estimate,observed,&receipt) {
                Ok(false)=>(),
                Ok(true)=>{
                    self.usage["tokens"]=json!(held_before.max(self.usage["tokens"].as_u64().unwrap_or(held_before)));
                    self.usage["estimated"]=json!(true);self.usage["halted"]=json!(true);self.run.save("budget.json",&self.usage)?;
                },
                Err(error)=>{self.usage["halted"]=json!(true);self.run.save("budget.json",&self.usage)?;return Err(error);}
            }
        }
        if let Some(error)=layout_error {
            self.usage["halted"]=json!(true);
            self.run.save("budget.json",&self.usage)?;
            return Err(error);
        }
        if let Some((stamp,auth_dir))=usage_probe
            && settled.as_ref().is_ok_and(|v|v["status"]=="completed" && v.get("error").is_none_or(Value::is_null))
                && self.usage["estimated"]==false && self.usage["halted"]!=true {
                Store::open(&auth_dir)?.clear_unchanged_pause(&stamp)?;
            }
        settled
    }
    fn settle_inner(&mut self, provider: &impl Provider, ticket: Ticket, mut result: Result<Outcome>) -> Result<Value> {
        let Ticket { body, secrets, requests, estimate, auth_dir, computer, .. } = ticket;
        self.outstanding = self.outstanding.saturating_sub(1);
        let bound = self.policy.get("input_token_bound").and_then(Value::as_u64);
        if let Some(bound) = bound {
            let counted = match &result {
                Ok(Outcome::Completed(value)) if value["status"] == "completed"
                    && value["output"].is_array() && value.get("error").is_none_or(Value::is_null)
                    && serde_json::to_vec(value).is_ok_and(|bytes| bytes.len() <= stream::LIMIT) => {
                    value.pointer("/usage/input_tokens").and_then(Value::as_u64)
                        .zip(value.pointer("/usage/output_tokens").and_then(Value::as_u64))
                        .zip(value.pointer("/usage/total_tokens").and_then(Value::as_u64))
                        .filter(|((input, output), total)| input.checked_add(*output) == Some(*total) && *total <= 1_000_000_000)
                }
                _ => None,
            };
            let within = counted.is_some_and(|((input, output), _)| input <= bound
                && output <= body[output_key(&self.policy)].as_u64().unwrap_or(0));
            if !within {
                let incomplete = match &result {
                    Ok(Outcome::Incomplete { output_limit, total_tokens }) =>
                        Some(json!({"output_limit":output_limit,"observed_total_tokens":total_tokens})),
                    _ => None,
                };
                self.usage["halted"] = json!(true);
                self.usage["estimated"] = json!(true);
                // A broken registered bound can exceed the reservation. Keep
                // the larger exposure, never hide observed over-budget usage.
                let observed = counted.map(|(_, total)| total).or(match &result {
                    Ok(Outcome::Incomplete { total_tokens, .. }) => *total_tokens,
                    _ => None,
                });
                if let Some(actual) = observed {
                    self.usage["tokens"] = json!(self.settled_tokens(estimate, estimate.max(actual))?);
                }
                self.run.save("budget.json", &self.usage)?;
                let (outcome, status) = match &result {
                    Err(error) => (Self::transport_failure(error.as_ref()).0, None),
                    Ok(Outcome::ClaudeCommandFailed) => ("claude_command", None),
                    Ok(Outcome::Incomplete { .. }) => ("incomplete", None),
                    Ok(Outcome::Failed { status, .. }) => ("provider", Some(*status)),
                    _ => ("unverified_usage_or_bound", None),
                };
                let detail=result.as_ref().err().map(|error|Self::transport_detail(error.as_ref(),&secrets));
                self.record_provider_error(requests+1, &json!({"kind":"registered_reservation_halted",
                    "request_number":requests+1,"usage_complete":counted.is_some(),"bound_satisfied":false,
                    "outcome":outcome,"http_status":status,"detail":detail,"registered_input_token_bound":bound,
                    "incomplete":incomplete,
                    "requested_output_tokens":body[output_key(&self.policy)],"reservation_tokens":estimate,
                    "observed_usage":counted.map(|((input,output),total)|json!({"input_tokens":input,"output_tokens":output,"total_tokens":total}))}))?;
                return Ok(failure("budget", "registered reservation unresolved or bound exceeded; run halted; not retried"));
            }
        }
        // Credential-free latency receipt in the journaled usage: time to
        // response headers and to the end of the stream.
        if let (Ok(Outcome::Completed(value)), Some((headers_ms, total_ms))) = (&mut result, provider.timing())
            && let Some(usage) = value.get_mut("usage").and_then(Value::as_object_mut) {
            let mut latency = json!({"headers": headers_ms, "total": total_ms});
            if let Some(first) = provider.first_byte_ms() { latency["first_byte"] = json!(first); }
            if let Some(first) = provider.first_token_ms() { latency["first_token"] = json!(first); }
            usage.insert("latency_ms".into(), latency);
        }
        if let (Ok(Outcome::Completed(value)), Some(used)) = (&mut result, provider.weekly_used_percent())
            && let Some(usage) = value.get_mut("usage").and_then(Value::as_object_mut) {
            usage.insert("weekly_used_percent".into(), json!(used));
        }
        let result = match result {
            Ok(value) => value,
            Err(error) => {
                let (kind, message) = Self::transport_failure(error.as_ref());
                // Durable, credential-free detail for diagnosing provider-side failures.
                let detail=Self::transport_detail(error.as_ref(),&secrets);
                self.record_provider_error(requests+1,
                    &json!({"kind":kind,"request_number":requests+1,"detail":detail}))?;
                // A dropped stream is retried like Codex does; the request is
                // stateless (store=false). A timeout already spent its wall time.
                let mut result = failure(kind, message);
                result["error"]["retryable"] = json!(kind == "transport");
                return Ok(result);
            }
        };
        match result {
            Outcome::ClaudeCommandFailed => {
                self.record_provider_error(requests+1, &json!({"kind":"claude_command","request_number":requests+1}))?;
                Ok(failure("claude_command", "Claude Code reported a failure without an HTTP error status. Check the Claude Code connection in /accounts."))
            }
            Outcome::Incomplete { output_limit, total_tokens } => {
                if let Some(actual) = total_tokens {
                    self.usage["tokens"] = json!(self.settled_tokens(estimate, actual)?);
                    self.settle_estimate();
                    self.run.save("budget.json", &self.usage)?;
                }
                let kind = if output_limit { "output_limit" } else { "incomplete" };
                self.record_provider_error(requests+1,
                    &json!({"kind":kind,"request_number":requests+1,
                        "usage_observed":total_tokens.is_some()}))?;
                Ok(failure(kind, if output_limit {
                    "provider output token limit reached; partial output discarded"
                } else {
                    "provider response incomplete; partial output discarded"
                }))
            }
            Outcome::Failed {
                status,
                body,
                parsed,
            } => {
                // An unreadable body (an HTML gateway page, a truncated stream)
                // carries no error code, so classify by status alone: transient
                // statuses retry, everything else stays final.
                let result = classify(status, if parsed { &body } else { &Value::Null });
                let labels = http_error_labels(if parsed { &body } else { &Value::Null });
                self.record_provider_error(requests+1,&json!({"http_status":status,"body_parsed":parsed,
                    "request_number":requests+1,"recognized_code":result.pointer("/error/code"),
                    "recognized_type":labels["recognized_type"],
                    "recognized_parameter":labels["recognized_parameter"],
                    "reported":reported_identifiers(if parsed { &body } else { &Value::Null }),
                    "kind":result.pointer("/error/kind")}))?;
                if result.pointer("/error/code").and_then(Value::as_str) == Some(LIMIT_CODE) {
                    Store::open(&auth_dir)?
                        .save("inference-pause.json", &json!({"paused":true}))?;
                }
                Ok(result)
            }
            Outcome::Completed(mut result) => {
                if result.get("status").and_then(Value::as_str) != Some("completed")
                    || result.get("output").and_then(Value::as_array).is_none()
                    || result.get("error").is_some_and(|v| !v.is_null())
                    || serde_json::to_vec(&result)?.len() > stream::LIMIT
                {
                    return Ok(failure("transport", "invalid provider completion"));
                }
                if let Some(actual) = result
                    .pointer("/usage/total_tokens")
                    .and_then(Value::as_u64)
                    .filter(|v| *v <= 1_000_000_000)
                {
                    self.usage["tokens"] = json!(self.settled_tokens(estimate, actual)?);
                    self.settle_estimate();
                } else {
                    let output_estimate = serde_json::to_vec(&result)?.len() as u64;
                    let current = self.usage["tokens"].as_u64().context("invalid token accounting")?;
                    self.usage["tokens"] = json!(current.checked_add(output_estimate).context("budget overflow")?);
                }
                self.run.save("budget.json", &self.usage)?;
                self.run.append_receipt(&format!("settlement-{}.json", requests+1),
                    &settlement_observation(requests+1, &result["usage"], &self.usage))?;
                if reflected_credential(&result, &secrets) {
                    self.record_provider_error(requests+1,
                        &json!({"kind":"credential_reflection","request_number":requests+1}))?;
                    return Ok(failure(
                        "transport",
                        "provider reflected protected credential; not delivered",
                    ));
                }
                if !crate::controller::profiles::message_only(&body, &result) {
                    self.record_provider_error(requests+1,
                        &json!({"kind":"message_only_tool_violation","request_number":requests+1}))?;
                    return Ok(failure(
                        "transport",
                        "provider violated message-only tool selection; not delivered",
                    ));
                }
                if !computer && super::portable::selected(&self.policy)
                    && let Err(error)=super::portable::project(&mut result,&body) {
                        let reason=super::portable::rejection_code(&error.to_string());
                        self.record_provider_error(requests+1,&json!({"kind":"portable_output_violation",
                            "request_number":requests+1,"reason":reason,
                            "shape":super::portable::rejection_shape(&result,&body)}))?;
                        return Ok(failure("transport","provider violated portable text/tool contract; not delivered"));
                    }
                self.run.append_receipt(
                    &format!("completion-{}.json", requests + 1),
                    &json!({"request_number":requests+1,"model_observation":completion_model_observation(
                        body["model"].as_str().context("invalid request model")?, &result)}),
                )?;
                Ok(result)
            }
        }
    }
    pub fn budget(&self) -> &Value {
        &self.usage
    }
    pub fn budget_status(&self) -> Value {
        let requests=self.usage["requests"].as_u64().unwrap_or(0);
        let tokens=self.usage["tokens"].as_u64().unwrap_or(0);
        let mut status = json!({"hrns_control":"budget_status",
            "ledger_id":self.ledger_id,"in_flight_requests":self.outstanding,
            "observed_settlement_state":if self.outstanding>0 {"in_flight"}
                else if self.usage["estimated"]==true || self.usage["halted"]==true {"unknown"}
                else {"settled"},
            "requests_remaining":self.policy["max_requests"].as_u64().unwrap_or(0).saturating_sub(requests),
            "token_threshold_remaining":self.policy["max_tokens"].as_u64().unwrap_or(0).saturating_sub(tokens),
            "estimated_total_tokens":self.usage["estimated"]});
        if let Some(limit) = self.policy["decision"]["max_calls"].as_u64() {
            status["decision_calls_remaining"] = json!(limit.saturating_sub(self.usage["decision_calls"].as_u64().unwrap_or(0)));
        }
        if let Some(bound) = self.policy.get("input_token_bound") {
            status["registered_input_token_bound"] = bound.clone();
            if !super::messages::selected(&self.policy) && !super::portable::selected(&self.policy) {
                status["scope_opening_lookup"]=json!(true);
            }
            status["halted"] = json!(self.usage["halted"] == true
                || self.outstanding == 0 && self.usage["estimated"] == true);
        } else if self.usage["halted"] == true {
            status["halted"] = json!(true);
        }
        status
    }
}

fn validate_thinking(policy: &Value, mode: &str) -> Result<()> {
    if super::portable::selected(policy) && mode != "disabled" {bail!("portable profile requires disabled thinking");}
    if !matches!(mode, "adaptive" | "disabled")
        || !policy["model"].as_str().is_some_and(super::anthropic::is_model)
        || policy.get("models").is_some() || (policy.get("request_profile").is_some() && !super::messages::selected(policy) && !super::portable::selected(policy)) {
        bail!("explicit thinking requires adaptive or disabled and a single Anthropic strict model");
    }
    Ok(())
}
pub fn grant_thinking(policy: &mut Value, mode: &str) -> Result<()> {
    validate_thinking(policy, mode)?;
    policy["anthropic_thinking"] = json!(mode);
    Ok(())
}
fn output_key(policy:&Value)->&'static str {if super::messages::selected(policy) {"max_tokens"} else {"max_output_tokens"}}
fn apply_thinking(policy: &Value, body: &mut Value) {
    if super::messages::selected(policy) {return;}
    if let Some(mode) = policy.get("anthropic_thinking") {
        body[super::anthropic::THINKING_KEY] = mode.clone();
    }
}

fn validate_input_bound(policy: &Value, bound: u64) -> Result<()> {
    if bound == 0 || bound > policy["max_tokens"].as_u64().unwrap_or(0)
        || !policy["model"].as_str().is_some_and(super::anthropic::is_model)
        || (policy.get("request_profile").is_some() && !super::messages::selected(policy) && !super::portable::selected(policy)) || policy.get("models").is_some() {
        bail!("registered input bound requires a single direct Anthropic strict request profile");
    }
    Ok(())
}

/// This freezes a parent's externally established bound; it does not tokenize
/// the prompt or prove the provider's hidden overhead fits that bound.
pub fn grant_input_bound(policy: &mut Value, bound: u64) -> Result<()> {
    validate_input_bound(policy, bound)?;
    policy["input_token_bound"] = json!(bound);
    Ok(())
}

/// Extend the parent-owned policy without creating a separate per-model budget.
pub fn grant_models(policy: &mut Value, models: Value) -> Result<()> {
    grant_choices(policy, "models", models)
}

/// Explicit parent effort choices still share the original request/token ledger.
pub fn grant_efforts(policy: &mut Value, efforts: Value) -> Result<()> {
    // Preserve the default policy identity when nothing extra was granted.
    if efforts.as_array().is_some_and(Vec::is_empty) { return Ok(()); }
    grant_choices(policy, "efforts", efforts)
}

fn grant_choices(policy: &mut Value, field: &str, choices: Value) -> Result<()> {
    let values = choices.as_array().context(&format!("{field} must be an array"))?;
    if values.len() > 8
        || values.iter().any(|value| {
            value.as_str().is_none_or(|model| {
                model.is_empty()
                    || model.len() > 128
                    || model.chars().any(|c| c.is_control() || c.is_whitespace())
            })
        })
    {
        bail!("invalid broker {field}");
    }
    policy[field] = choices;
    Ok(())
}

pub(crate) fn total_timeout(policy: &Value) -> Result<u64> {
    let seconds = match policy.get("total_timeout") {
        Some(value) => value.as_u64().context("invalid broker total timeout")?,
        None => 1800,
    };
    if !(1..=1800).contains(&seconds) { bail!("broker total timeout must be 1..1800 seconds"); }
    Ok(seconds)
}

pub fn policy(
    model: &str,
    effort: &str,
    verbosity: Option<&str>,
    requests: u64,
    tokens: u64,
    timeout: u64,
) -> Result<Value> {
    if model.is_empty()
        || model.len() > 128
        || model.chars().any(|c| c.is_control() || c.is_whitespace())
        || !crate::effort::valid(effort)
        || verbosity.is_some_and(|v| !matches!(v, "low" | "medium" | "high"))
        || !(1..=1000).contains(&requests)
        || !(1..=100_000_000).contains(&tokens)
        || !(1..=1800).contains(&timeout)
    {
        bail!("invalid broker policy");
    }
    let mut policy = json!({"model":model,"effort":effort,"max_requests":requests,
        "max_tokens":tokens,"max_output_tokens":32_768,"timeout":timeout});
    if let Some(verbosity) = verbosity {
        policy["text_verbosity"] = json!(verbosity);
    }
    Ok(policy)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::{
        cell::Cell,
        collections::VecDeque,
        fs,
        io::Write,
        os::unix::fs::DirBuilderExt,
        rc::Rc,
        sync::atomic::{AtomicU64, Ordering},
    };
    struct Tree(PathBuf);
    impl Tree {
        fn new() -> Self {
            static NEXT: AtomicU64 = AtomicU64::new(0);
            let path = std::env::temp_dir().join(format!(
                "hrns-native-budget-{}-{}",
                std::process::id(),
                NEXT.fetch_add(1, Ordering::Relaxed)
            ));
            fs::DirBuilder::new().mode(0o700).create(&path).unwrap();
            fs::DirBuilder::new()
                .mode(0o700)
                .create(path.join("auth"))
                .unwrap();
            Self(path)
        }
    }
    impl Drop for Tree {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }
    struct Mock {
        calls: Rc<Cell<usize>>,
        results: VecDeque<Outcome>,
        rotate: bool,
    }
    impl Provider for Mock {
        fn access(&mut self, auth: &Store) -> Result<String> {
            if self.rotate {
                auth.save("account.json", &json!({"access_token":"synthetic-secret-canary",
                    "refresh_token":"synthetic-new-refresh-canary","id_token":"synthetic-new-id-canary"}))?;
            }
            Ok("synthetic-secret-canary".into())
        }
        fn complete(&mut self, key: &str, _: &Value) -> Result<Outcome> {
            assert_eq!(key, "synthetic-secret-canary");
            self.calls.set(self.calls.get() + 1);
            self.results
                .pop_front()
                .context("fixture transport interrupted")
        }
    }
    fn request() -> Value {
        json!({"model":"fixture","input":[{"role":"user","content":"hello"}],"reasoning":{"effort":"low"},"store":false,"stream":true,"include":["reasoning.encrypted_content"],"max_output_tokens":2048})
    }
    #[test]
    fn ledger_identity_survives_restart_but_not_replacement_and_rejects_corruption() {
        let tree=Tree::new(); let selected=policy("fixture","low",None,3,10000,10).unwrap();
        let open=|path:&std::path::Path| Broker::new(Store::open(path).unwrap(),tree.0.join("auth"),selected.clone(),HttpProvider::new(10));
        let path=tree.0.join("identity-run");
        let first=open(&path).unwrap();let id=first.budget_status()["ledger_id"].clone();
        assert_eq!(first.budget_status()["in_flight_requests"],0);
        assert_eq!(first.budget_status()["observed_settlement_state"],"settled");
        assert_eq!(first.budget()["requests"],0);drop(first);
        let restarted=open(&path).unwrap();assert_eq!(restarted.budget_status()["ledger_id"],id);drop(restarted);
        fs::rename(&path,tree.0.join("retained-old-ledger")).unwrap();
        let replacement=open(&path).unwrap();assert_ne!(replacement.budget_status()["ledger_id"],id);drop(replacement);
        let store=Store::open(&path).unwrap();let mut record=store.load("ledger-identity.json").unwrap().unwrap();
        record["ledger_id"]=json!("bad");store.save("ledger-identity.json",&record).unwrap();drop(store);
        assert!(open(&path).is_err());
    }

    #[test]
    fn reasoning_summary_must_match_the_parent_policy() {
        let tree = Tree::new();
        let mut selected = policy("fixture", "low", None, 1, 10000, 10).unwrap();
        selected["reasoning_summary"] = json!("auto");
        let broker = Broker::new(Store::open(&tree.0.join("summary-run")).unwrap(), tree.0.join("auth"),
            selected, HttpProvider::new(10)).unwrap();
        let mut body = json!({"model":"fixture","input":[{"role":"user","content":"hello"}],
            "reasoning":{"effort":"low"},"store":false,"stream":true,
            "include":["reasoning.encrypted_content"],"max_output_tokens":64});
        assert!(broker.validate(&body).is_err());
        body["reasoning"]["summary"] = json!("auto");
        broker.validate(&body).unwrap();
        body["reasoning"]["summary"] = json!("detailed");
        assert!(broker.validate(&body).is_err());
    }

    #[test]
    fn only_a_one_week_window_counts_as_weekly() {
        let headers = |pairs: &[(&'static str, &'static str)]| {
            let mut map = ureq::http::HeaderMap::new();
            for (name, value) in pairs { map.insert(*name, value.parse().unwrap()); }
            map
        };
        assert_eq!(weekly_used_percent(&headers(&[("x-codex-primary-window-minutes","300"),("x-codex-primary-used-percent","9"),
            ("x-codex-secondary-window-minutes","10080"),("x-codex-secondary-used-percent","42.5")])), Some(42.5));
        assert_eq!(weekly_used_percent(&headers(&[("x-codex-primary-window-minutes","300"),("x-codex-primary-used-percent","9")])), None);
        assert_eq!(weekly_used_percent(&headers(&[])), None);
    }

    #[test]
    fn registered_transport_diagnostics_are_bounded_redacted_and_keep_exposure() {
        #[derive(Debug)] struct Wrapped(std::io::Error);
        impl std::fmt::Display for Wrapped {fn fmt(&self,f:&mut std::fmt::Formatter<'_>)->std::fmt::Result {write!(f,"wrapped I/O")}}
        impl std::error::Error for Wrapped {fn source(&self)->Option<&(dyn std::error::Error+'static)> {Some(&self.0)}}
        let wrapped=Wrapped(std::io::Error::new(std::io::ErrorKind::TimedOut,"inner"));
        assert_eq!(Ledger::transport_failure(&wrapped).0,"timeout");
        let tree=Tree::new();let broker=registered(&tree);let (mut ledger,mut provider)=broker.into_parts();
        let mut admission=ticket(ledger.admit(&mut provider,registered_request()).unwrap());
        admission.secrets.push("synthetic-protected-key".into());
        let reserved=ledger.budget()["tokens"].clone();
        let result=ledger.settle(&provider,admission,Err(crate::err!("body read failed: synthetic-protected-key"))).unwrap();
        assert_eq!(result["error"]["kind"],"budget");
        let receipt=ledger.run.load("provider-error-1.json").unwrap().unwrap();
        assert_eq!(receipt["detail"],"redacted");assert!(!receipt.to_string().contains("synthetic-protected-key"));
        assert_eq!(ledger.budget()["tokens"],reserved);assert_eq!(ledger.budget()["estimated"],true);assert_eq!(ledger.budget()["halted"],true);
        let long=std::io::Error::other("x".repeat(500));assert_eq!(Ledger::transport_detail(&long,&[]).len(),200);
    }
    #[test]
    #[cfg(feature = "evaluation-compat")]
    fn native_messages_http_faults_keep_exposure_and_never_replay_after_restart() {
        use std::{io::{Read,Write},net::TcpListener};
        for mode in ["timeout","disconnect","malformed","oversize"] {
            let tree=Tree::new();Store::open(&tree.0.join("auth")).unwrap().save("anthropic.json",&json!({"api_key":"synthetic-fault-key"})).unwrap();
            let (mut policy,raw)=super::super::messages::fixture("disabled");policy["timeout"]=json!(1);
            let native=tree.0.join("native");
            let mut broker=Broker::new(Store::open(&native).unwrap(),tree.0.join("auth"),policy.clone(),HttpProvider::new(1)).unwrap();
            let make_wire=||super::super::messages::Wire::new(raw.clone(),"/v1/messages".into(),Some(super::super::anthropic::VERSION.into()),Some(policy["messages_beta"].as_str().unwrap().into()),None,&policy).unwrap();
            let listener=TcpListener::bind((std::net::Ipv4Addr::LOCALHOST,0)).unwrap();
            let endpoint=format!("http://{}/v1/messages",listener.local_addr().unwrap());
            let peer=std::thread::spawn(move || {
                let (mut socket,_)=listener.accept().unwrap();socket.set_read_timeout(Some(Duration::from_secs(3))).unwrap();
                let mut bytes=Vec::new();let end=loop {if let Some(end)=bytes.windows(4).position(|w|w==b"\r\n\r\n") {break end+4;}
                    let mut part=[0;4096];let n=socket.read(&mut part).unwrap();assert!(n>0);bytes.extend_from_slice(&part[..n]);};
                let header=std::str::from_utf8(&bytes[..end]).unwrap().to_ascii_lowercase();
                let length:usize=header.lines().find_map(|l|l.strip_prefix("content-length: ")).unwrap().trim().parse().unwrap();
                while bytes.len()-end<length {let mut part=[0;4096];let n=socket.read(&mut part).unwrap();assert!(n>0);bytes.extend_from_slice(&part[..n]);}
                let data=match mode {"malformed"=>b"data: {broken}\n\n".to_vec(),"oversize"=>vec![b'x';super::super::messages::RESPONSE_LIMIT+1],_=>b"data: ".to_vec()};
                let declared=if matches!(mode,"timeout"|"disconnect") {1000} else {data.len()};
                write!(socket,"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nContent-Length: {declared}\r\nConnection: close\r\n\r\n").unwrap();
                socket.write_all(&data).unwrap();socket.flush().unwrap();
                if mode=="timeout" {std::thread::sleep(Duration::from_millis(1500));}
            });
            let (result,wire)=broker.deliver_messages(make_wire(),&endpoint).unwrap();peer.join().unwrap();
            assert_eq!(result["error"]["kind"],"budget","{mode}");assert!(wire.is_none(),"{mode}");
            assert_eq!(broker.budget()["tokens"],204096);assert_eq!(broker.budget()["estimated"],true);assert_eq!(broker.budget()["halted"],true);
            let receipt=broker.run.load("provider-error-1.json").unwrap().unwrap();
            let layout=broker.run.load("input-layout-1.json").unwrap().unwrap();
            assert_eq!(layout["route"],"native_messages_passthrough");
            assert_eq!(layout["serialized_payload_bytes"],raw.len());
            assert_eq!(layout["stage"],"serialized_before_transport_not_delivery");
            assert!(!layout.to_string().contains("synthetic-fault-key"));
            assert!(receipt["detail"].as_str().is_some_and(|s|!s.is_empty() && s.chars().count()<=200),"{mode}");
            if mode=="timeout" {assert_eq!(receipt["outcome"],"timeout","{receipt}");}
            if mode=="oversize" {assert_eq!(receipt["detail"],"native Messages response exceeds bound");}
            drop(broker);
            let mut restored=Broker::new(Store::open(&native).unwrap(),tree.0.join("auth"),policy.clone(),HttpProvider::new(1)).unwrap();
            let (result,wire)=restored.deliver_messages(make_wire(),&endpoint).unwrap();
            assert_eq!(result["error"]["kind"],"budget");assert!(wire.is_none());assert_eq!(restored.budget()["requests"],1);assert_eq!(restored.budget()["tokens"],204096);
            println!("{}",json!({"control":mode,"outcome":receipt["outcome"],"detail":receipt["detail"],
                "reserved_tokens":restored.budget()["tokens"],"requests_after_restart":restored.budget()["requests"],
                "estimated":restored.budget()["estimated"],"halted":restored.budget()["halted"]}));
        }
    }
    #[test]
    #[cfg(feature = "evaluation-compat")]
    fn native_messages_full_pipeline_settles_before_releasing_raw_wire() {
        use std::{io::{Read,Write},net::TcpListener};
        for mode in ["known","unknown","reflection"] {
            let tree=Tree::new();let key="synthetic-native-provider-parent";
            Store::open(&tree.0.join("auth")).unwrap().save("anthropic.json",&json!({"api_key":key})).unwrap();
            let (policy,raw)=super::super::messages::fixture("disabled");
            let mut broker=Broker::new(Store::open(&tree.0.join("native")).unwrap(),tree.0.join("auth"),policy.clone(),HttpProvider::new(5)).unwrap();
            let wire=super::super::messages::Wire::new(raw.clone(),"/v1/messages".into(),Some(super::super::anthropic::VERSION.into()),Some(policy["messages_beta"].as_str().unwrap().into()),None,&policy).unwrap();
            let listener=TcpListener::bind((std::net::Ipv4Addr::LOCALHOST,0)).unwrap();
            let endpoint=format!("http://{}/v1/messages",listener.local_addr().unwrap());
            let mut usage=json!({"input_tokens":7,"cache_read_input_tokens":11,"cache_creation_input_tokens":13,"output_tokens":5});
            if mode=="unknown" {usage.as_object_mut().unwrap().remove("cache_read_input_tokens");}
            let mut start=json!({"type":"message_start","message":{"model":"claude-sonnet-4-6","usage":usage}});
            if mode=="reflection" {start["future"]=json!(key);}
            let rows=[start,json!({"type":"content_block_start","index":0,"content_block":{"type":"text","text":"verified"}}),
                json!({"type":"content_block_stop","index":0}),json!({"type":"message_delta","delta":{"stop_reason":"end_turn"},"usage":{"output_tokens":5}}),json!({"type":"message_stop"})];
            let returned:String=rows.iter().map(|r|format!("data: {r}\n\n")).collect();let expected=returned.as_bytes().to_vec();
            let run=tree.0.join("native");
            let peer=std::thread::spawn(move || {
                let (mut socket,_)=listener.accept().unwrap();socket.set_read_timeout(Some(Duration::from_secs(5))).unwrap();
                let mut bytes=Vec::new();let end=loop {if let Some(end)=bytes.windows(4).position(|w|w==b"\r\n\r\n") {break end+4;}
                    let mut part=[0;4096];let n=socket.read(&mut part).unwrap();assert!(n>0);bytes.extend_from_slice(&part[..n]);};
                let header=std::str::from_utf8(&bytes[..end]).unwrap().to_ascii_lowercase();
                let length:usize=header.lines().find_map(|l|l.strip_prefix("content-length: ")).unwrap().trim().parse().unwrap();
                while bytes.len()-end<length {let mut part=[0;4096];let n=socket.read(&mut part).unwrap();assert!(n>0);bytes.extend_from_slice(&part[..n]);}
                assert_eq!(&bytes[end..end+length],raw.as_slice());
                let reserved:Value=serde_json::from_slice(&fs::read(run.join("budget.json")).unwrap()).unwrap();
                assert_eq!(reserved["tokens"],204096);assert_eq!(reserved["estimated"],true);
                let journal=fs::read_to_string(run.join("receipts.jsonl")).unwrap();
                assert!(journal.contains("\"request-1.json\"") && journal.contains("\"wire-request-1.json\""));
                write!(socket,"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{returned}",returned.len()).unwrap();
            });
            let (value,delivered)=broker.deliver_messages(wire,&endpoint).unwrap();peer.join().unwrap();
            assert_eq!(broker.budget()["requests"],1);
            match mode {
                "known"=>{assert_eq!(value["status"],"completed");assert_eq!(delivered,Some(expected));assert_eq!(broker.budget()["tokens"],36);assert_eq!(broker.budget()["estimated"],false);},
                "unknown"=>{assert_eq!(value["error"]["kind"],"budget");assert!(delivered.is_none());assert_eq!(broker.budget()["tokens"],204096);assert_eq!(broker.budget()["halted"],true);},
                _=>{assert_eq!(value["error"]["kind"],"transport");assert!(delivered.is_none());assert_eq!(broker.budget()["tokens"],36);assert!(!value.to_string().contains(key));},
            }
        }
    }
    #[test]
    #[cfg(feature = "evaluation-compat")]
    fn native_messages_reserves_unchanged_output_and_halts_on_missing_usage() {
        let tree=Tree::new();let (policy,raw)=super::super::messages::fixture("disabled");
        let body=super::super::json::parse(&raw).unwrap();
        let broker=Broker::new(Store::open(&tree.0.join("native")).unwrap(),tree.0.join("auth"),policy,
            Direct(Mock{calls:Rc::new(Cell::new(0)),results:VecDeque::new(),rotate:false})).unwrap();
        let (mut ledger,mut provider)=broker.into_parts();
        let first=ticket(ledger.admit(&mut provider,body.clone()).unwrap());
        assert_eq!(first.body,body);assert_eq!(ledger.budget()["tokens"],204096);
        let result=ledger.settle(&provider,first,Ok(counted(100,20))).unwrap();
        assert_eq!(result["status"],"completed");assert_eq!(ledger.budget()["tokens"],120);
        let next=ticket(ledger.admit(&mut provider,body.clone()).unwrap());
        let result=ledger.settle(&provider,next,Ok(Outcome::Completed(json!({"status":"completed","output":[]})))).unwrap();
        assert_eq!(result["error"]["kind"],"budget");assert_eq!(ledger.budget()["halted"],true);
        assert_eq!(ledger.budget()["tokens"],204216);
        assert!(matches!(ledger.admit(&mut provider,body).unwrap(),Admission::Reply(_)));
    }
    #[test]
    #[cfg(feature = "evaluation-compat")]
    fn native_messages_http_keeps_original_body_query_beta_and_entire_vendor_stream() {
        use std::{io::{Read,Write},net::TcpListener};
        let listener=TcpListener::bind((std::net::Ipv4Addr::LOCALHOST,0)).unwrap();
        let endpoint=format!("http://{}/v1/messages",listener.local_addr().unwrap());
        let (mut policy,seed)=super::super::messages::fixture("adaptive");
        policy["messages_browser_access"]=json!(true);
        let mut history=super::super::json::parse(&seed).unwrap();
        history["messages"].as_array_mut().unwrap().push(json!({"role":"assistant","content":[
            {"type":"thinking","thinking":"private 雪","signature":"OPAQUE+/=雪","future":"retained"},
            {"type":"redacted_thinking","data":"OPAQUE_REDACTED+/="}]}));
        history["messages"].as_array_mut().unwrap().push(json!({"role":"user","content":"continue"}));
        let raw=format!(" \n{}\n ",serde_json::to_string_pretty(&history).unwrap()).into_bytes();
        let beta=policy["messages_beta"].as_str().unwrap().to_owned();
        let wire=super::super::messages::Wire::new(raw.clone(),"/v1/messages?beta=true".into(),Some(super::super::anthropic::VERSION.into()),Some(beta.clone()),Some("true".into()),&policy).unwrap();
        let rows=[json!({"type":"message_start","message":{"model":"claude-sonnet-4-6","usage":{"input_tokens":1,"cache_read_input_tokens":0,"cache_creation_input_tokens":0,"output_tokens":1}}}),
            json!({"type":"content_block_start","index":0,"content_block":{"type":"thinking","thinking":"private 雪","signature":"OPAQUE+/=雪","future":"unchanged"}}),
            json!({"type":"content_block_stop","index":0}),json!({"type":"message_delta","delta":{"stop_reason":"end_turn"},"usage":{"output_tokens":1}}),json!({"type":"message_stop"})];
        let returned:String=rows.iter().map(|row|format!("event: native\ndata: {row}\n\n")).collect();
        let expected=returned.as_bytes().to_vec();
        let peer=std::thread::spawn(move || {
            let (mut socket,_)=listener.accept().unwrap();socket.set_read_timeout(Some(Duration::from_secs(5))).unwrap();
            let mut bytes=Vec::new();let end=loop {
                if let Some(end)=bytes.windows(4).position(|w|w==b"\r\n\r\n") {break end+4;}
                let mut part=[0;4096];let n=socket.read(&mut part).unwrap();assert!(n>0);bytes.extend_from_slice(&part[..n]);
            };
            let header=std::str::from_utf8(&bytes[..end]).unwrap().to_ascii_lowercase();
            assert!(header.starts_with("post /v1/messages?beta=true http/1.1"));
            assert!(header.contains(&format!("anthropic-beta: {beta}")));assert!(header.contains("x-api-key: synthetic-wire-key"));
            assert!(header.contains("anthropic-dangerous-direct-browser-access: true"));
            let length:usize=header.lines().find_map(|l|l.strip_prefix("content-length: ")).unwrap().trim().parse().unwrap();
            while bytes.len()-end<length {let mut part=[0;4096];let n=socket.read(&mut part).unwrap();assert!(n>0);bytes.extend_from_slice(&part[..n]);}
            assert_eq!(&bytes[end..end+length],raw.as_slice());
            write!(socket,"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{returned}",returned.len()).unwrap();
        });
        let mut provider=HttpProvider::new(5);
        let (outcome,bytes)=provider.complete_native_messages("synthetic-wire-key",&wire,&endpoint).unwrap();
        assert_eq!(bytes,expected);
        let layout=serde_json::to_value(provider.request_layout().unwrap()).unwrap();
        assert_eq!(layout["route"],"native_messages_passthrough");
        assert_eq!(layout["serialized_payload_bytes"],wire.body.len());
        assert_eq!(layout["canonical_json_bytes"],serde_json::to_vec(&wire.value).unwrap().len());
        assert_ne!(layout["serialized_payload_bytes"],layout["canonical_json_bytes"]);
        assert!(!layout.to_string().contains("OPAQUE"));
        assert!(!layout.to_string().contains("synthetic-wire-key"));
        let Outcome::Completed(value)=outcome else {panic!("complete native stream expected")};
        assert_eq!(value["usage"]["total_tokens"],2);
        assert_eq!(value["_hrns_native_wire_reflection"]["events"][1]["content_block"]["future"],"unchanged");
        peer.join().unwrap();
    }
    #[test]
    #[cfg(feature = "evaluation-compat")]
    fn native_wire_unknown_fields_cannot_bypass_credential_reflection_check() {
        let view=super::super::messages::reflection_view(b"data: {\"future\":\"synthetic\\u002dprotected\"}\n\n").unwrap();
        assert!(reflected_credential(&json!({"_hrns_native_wire_reflection":view}),&["synthetic-protected".into()]));
        let (mut policy,raw)=super::super::messages::fixture("disabled");
        policy["messages_beta"]=json!("synthetic-protected");
        let wire=super::super::messages::Wire::new(raw,"/v1/messages".into(),Some(super::super::anthropic::VERSION.into()),Some("synthetic-protected".into()),None,&policy).unwrap();
        assert!(contains_secret(&wire.receipt(),&["synthetic-protected".into()]));
    }
    #[test]
    fn strict_broker_reserves_input_and_caps_output_before_provider_attempt() {
        let tree = Tree::new();
        let (mut broker, calls) = fixture(&tree, 3, vec![completed(25)]);
        broker.usage["tokens"] = json!(9_000);
        let original = request();
        let estimate = serde_json::to_vec(&original).unwrap().len() as u64;
        let allowance = 1_000 - estimate.div_ceil(4);
        assert!((16..2048).contains(&allowance));
        assert_eq!(broker.complete(original.clone()).unwrap()["status"], "completed");
        assert_eq!(calls.get(), 1);
        let mut capped = original;
        capped["max_output_tokens"] = json!(allowance);
        let digest = aws_lc_rs::digest::digest(&aws_lc_rs::digest::SHA256,
            &serde_json::to_vec(&capped).unwrap());
        let expected: String = digest.as_ref().iter().map(|byte| format!("{byte:02x}")).collect();
        assert_eq!(broker.run.load("request-1.json").unwrap().unwrap()["serialized_payload_sha256"], expected);
        assert_eq!(broker.budget()["tokens"], 9_025);
        broker.usage["tokens"] = json!(9_999);
        assert_eq!(broker.complete(request()).unwrap()["error"]["kind"], "budget");
        assert_eq!(calls.get(), 1);
        assert!(broker.run.load("request-2.json").unwrap().is_none());
    }
    #[test]
    fn cache_policy_rejections_do_not_reserve_or_call_the_provider() {
        let tree=Tree::new();let (mut broker,calls)=fixture(&tree,2,vec![completed(5)]);
        let mut body=request();body["prompt_cache_options"]=json!({"mode":"implicit"});
        body["input"][0]["content"]=json!([{"type":"input_text","text":"hello",
            "prompt_cache_breakpoint":{"mode":"explicit"}}]);
        for options in [json!({"mode":"explicit"}),json!({"mode":"implicit","ttl":"12h"})] {
            let mut invalid=body.clone();invalid["prompt_cache_options"]=options;
            assert_eq!(broker.complete(invalid).unwrap()["error"]["kind"],"policy");
            assert_eq!(calls.get(),0);assert_eq!(broker.budget()["requests"],0);
        }
        broker.validate(&body).unwrap();assert_eq!(broker.complete(body).unwrap()["status"],"completed");
        assert_eq!(calls.get(),1);assert_eq!(broker.budget()["requests"],1);
    }
    #[test]
    fn strict_broker_does_not_treat_json_bytes_as_model_tokens() {
        let tree = Tree::new();
        let (mut broker, calls) = fixture(&tree, 3, vec![completed(12_000)]);
        broker.policy["max_tokens"] = json!(70_000);
        broker.usage["policy"] = broker.policy.clone();
        broker.usage["tokens"] = json!(17_742);
        let mut body = request();
        body["input"][0]["content"] = json!("source context ".repeat(4_500));
        let bytes = serde_json::to_vec(&body).unwrap().len() as u64;
        assert!(bytes > 70_000 - 17_742);
        assert!(bytes.div_ceil(4) < 70_000 - 17_742);
        assert_eq!(broker.complete(body).unwrap()["status"], "completed");
        assert_eq!(calls.get(), 1);
        assert_eq!(broker.budget()["tokens"], 29_742);
    }
    fn completed(tokens: u64) -> Outcome {
        Outcome::Completed(
            json!({"status":"completed","output":[],"usage":{"total_tokens":tokens}}),
        )
    }
    fn fixture(
        tree: &Tree,
        requests: u64,
        results: Vec<Outcome>,
    ) -> (Broker<Mock>, Rc<Cell<usize>>) {
        let calls = Rc::new(Cell::new(0));
        let provider = Mock {
            calls: calls.clone(),
            results: results.into(),
            rotate: false,
        };
        (
            Broker::new(
                Store::open(&tree.0.join("run")).unwrap(),
                tree.0.join("auth"),
                policy("fixture", "low", None, requests, 10000, 10).unwrap(),
                provider,
            )
            .unwrap(),
            calls,
        )
    }
    #[test]
    fn computer_api_key_is_read_from_the_broker_auth_tree_only() {
        let tree=Tree::new();
        let root=tree.0.join("hrns-control/auth");
        let connection=tree.0.join("hrns-control/connections/0123456789abcdef0123456789abcdef");
        Store::open(&root).unwrap();Store::open(&connection).unwrap();
        assert_eq!(super::super::computer::api_key(&connection).unwrap(),None);
        Store::open(&root).unwrap().save("openai.json",&json!({"api_key":"sk-synthetic-0123456789abcdef"})).unwrap();
        assert_eq!(super::super::computer::api_key(&connection).unwrap().as_deref(),Some("sk-synthetic-0123456789abcdef"));
        assert_eq!(super::super::computer::api_key(&root).unwrap().as_deref(),Some("sk-synthetic-0123456789abcdef"));
        assert_eq!(super::super::computer::api_key(&tree.0.join("elsewhere")).unwrap(),None);
        Store::open(&root).unwrap().save("openai.json",&json!({"api_key":"not a key"})).unwrap();
        assert!(super::super::computer::api_key(&connection).is_err());
        let mut provider=HttpProvider::new(1);
        provider.computer_mode();provider.computer_key("sk-synthetic-0123456789abcdef".into());
        assert_eq!(provider.access(&Store::open(&connection).unwrap()).unwrap(),"sk-synthetic-0123456789abcdef");
    }

    #[test]
    fn computer_rejects_codex_credentials_before_refresh() {
        let tree=Tree::new();
        let auth=Store::open(&tree.0.join("auth")).unwrap();
        auth.save("account.json",&json!({"client_id":super::super::oauth::CODEX_CLIENT})).unwrap();
        let mut provider=HttpProvider::new(1);
        provider.computer_mode();
        assert!(provider.access(&auth).unwrap_err().to_string().contains("Responses connection"));
    }

    #[test]
    fn computer_request_budget_and_total_survive_restart() {
        let tree=Tree::new();
        let mut grant=policy("fixture","low",None,3,10000,10).unwrap();
        grant["computer_model"]=json!("gpt-fixture");
        grant["computer_max_requests"]=json!(1);
        let open=||Broker::new(Store::open(&tree.0.join("computer-run")).unwrap(),tree.0.join("auth"),grant.clone(),
            Mock{calls:Rc::new(Cell::new(0)),results:vec![].into(),rotate:false}).unwrap().into_parts();
        let request=json!({"goal":"inspect","screenshot":"iVBORw=="});
        let (mut ledger,mut provider)=open();
        let Admission::Go(ticket)=ledger.admit_computer(&mut provider,request.clone()).unwrap() else {panic!("computer admission refused")};
        ledger.settle(&provider,ticket,Ok(completed(37))).unwrap();
        drop(ledger);
        let (mut ledger,mut provider)=open();
        assert_eq!(ledger.budget()["tokens"],37);
        let Admission::Reply(reply)=ledger.admit_computer(&mut provider,request).unwrap() else {panic!("budget reused")};
        assert_eq!(reply["error"]["kind"],"budget");
    }

    #[test]
    fn designer_budget_requires_explicit_grant_and_survives_restart() {
        let tree=Tree::new();
        let (broker,_)=fixture(&tree,3,vec![]);
        assert!(broker.reserve_designer().is_err());
        drop(broker);
        let mut grant=policy("fixture","low",None,3,10000,10).unwrap();
        grant["designer_model"]=json!("gemini-fixture");
        grant["designer_max_requests"]=json!(1);
        let open=||Broker::new(Store::open(&tree.0.join("designer-run")).unwrap(),tree.0.join("auth"),grant.clone(),HttpProvider::new(10)).unwrap();
        let broker=open();
        assert_eq!(broker.reserve_designer().unwrap().0,"gemini-fixture");
        drop(broker);
        assert!(open().reserve_designer().is_err());
    }

    #[test]
    fn signed_out_api_connection_never_falls_back_to_another_account() {
        let tree=Tree::new();let auth=Store::open(&tree.0.join("auth")).unwrap();let mut provider=HttpProvider::new(1);
        auth.save("anthropic.json",&json!({"api_key":"synthetic-private-key"})).unwrap();
        assert!(provider.anthropic_key(&auth,"claude-fixture").unwrap().is_some());
        assert!(provider.anthropic_key(&auth,"gpt-fixture").unwrap().is_none());assert!(provider.anthropic_key.is_none());
        for value in [json!({"reauthentication_required":true}),json!({}),json!({"api_key":false})] {
            auth.save("anthropic.json",&value).unwrap();assert!(!provider.local_route(&auth,"claude-fixture"));
            assert!(provider.anthropic_key(&auth,"claude-fixture").is_err());assert!(provider.anthropic_key.is_none());
        }
    }
    fn probe_fixture(tree:&Tree,results:Vec<Outcome>)->(Broker<Mock>,Rc<Cell<usize>>) {
        let calls=Rc::new(Cell::new(0));let provider=Mock{calls:calls.clone(),results:results.into(),rotate:false};
        let mut selected=policy("fixture","low",None,3,10000,10).unwrap();selected["usage_probe_once"]=json!(true);
        (Broker::new(Store::open(&tree.0.join("probe-run")).unwrap(),tree.0.join("auth"),selected,provider).unwrap(),calls)
    }
    #[test]
    fn interactive_probe_recovers_on_actual_success_without_a_dummy_request() {
        let tree=Tree::new();Store::open(&tree.0.join("auth")).unwrap().save("inference-pause.json",&json!({"paused":true})).unwrap();
        let (mut broker,calls)=probe_fixture(&tree,vec![completed(20),completed(30)]);
        assert_eq!(broker.complete(request()).unwrap()["status"],"completed");
        assert_eq!(Store::open(&tree.0.join("auth")).unwrap().load("inference-pause.json").unwrap().unwrap()["paused"],false);
        assert_eq!(broker.complete(request()).unwrap()["status"],"completed");
        assert_eq!(calls.get(),2);assert_eq!(broker.budget()["requests"],2);assert_eq!(broker.budget()["tokens"],50);
    }
    #[test]
    fn interactive_probe_never_retries_a_new_limit_or_rearms_after_restart() {
        for initially_paused in [false,true] {
            let tree=Tree::new();Store::open(&tree.0.join("auth")).unwrap().save("inference-pause.json",&json!({"paused":initially_paused})).unwrap();
            let limit=Outcome::Failed{status:429,body:json!({"error":{"code":LIMIT_CODE}}),parsed:true};
            let (mut broker,calls)=probe_fixture(&tree,vec![limit]);
            assert_eq!(broker.complete(request()).unwrap()["error"]["kind"],"usage_limit");
            assert_eq!(broker.complete(request()).unwrap()["error"]["kind"],"usage_limit");
            assert_eq!(calls.get(),1);drop(broker);
            let (mut restarted,calls)=probe_fixture(&tree,vec![completed(20)]);
            assert_eq!(restarted.complete(request()).unwrap()["error"]["kind"],"usage_limit");assert_eq!(calls.get(),0);
        }
    }
    #[test]
    fn successful_probe_cannot_erase_a_newer_pause_from_another_request() {
        let tree=Tree::new();Store::open(&tree.0.join("auth")).unwrap().save("inference-pause.json",&json!({"paused":true})).unwrap();
        let (broker,_)=probe_fixture(&tree,vec![completed(20)]);let (mut ledger,mut provider)=broker.into_parts();
        let Admission::Go(ticket)=ledger.admit(&mut provider,request()).unwrap() else {panic!("probe refused")};
        Store::open(&tree.0.join("auth")).unwrap().save("inference-pause.json",&json!({"paused":true})).unwrap();
        let result=provider.complete(&ticket.key,&ticket.body);assert_eq!(ledger.settle(&provider,ticket,result).unwrap()["status"],"completed");
        assert!(Store::open(&tree.0.join("auth")).unwrap().pause_stamp().unwrap().is_some());
        assert!(matches!(ledger.admit(&mut provider,request()).unwrap(),Admission::Reply(_)));
    }
    #[test]
    fn inconclusive_probe_keeps_pause_and_is_still_charged_to_the_original_grant() {
        let tree=Tree::new();Store::open(&tree.0.join("auth")).unwrap().save("inference-pause.json",&json!({"paused":true})).unwrap();
        let (mut broker,calls)=probe_fixture(&tree,vec![Outcome::Completed(json!({"status":"completed","output":[]}))]);
        broker.complete(request()).unwrap();assert_eq!(calls.get(),1);assert_eq!(broker.budget()["estimated"],true);
        assert!(Store::open(&tree.0.join("auth")).unwrap().pause_stamp().unwrap().is_some());
        assert_eq!(broker.complete(request()).unwrap()["error"]["kind"],"usage_limit");assert_eq!(calls.get(),1);
    }

    #[test]
    fn overlapping_reservations_keep_unknown_usage_in_either_order() {
        for missing in [true, false] {
            let tree = Tree::new();
            let (broker, _) = fixture(&tree, 4, vec![]);
            let (mut ledger, mut provider) = broker.into_parts();
            let Admission::Go(first) = ledger.admit(&mut provider, request()).unwrap() else { panic!() };
            let Admission::Go(second) = ledger.admit(&mut provider, request()).unwrap() else { panic!() };
            if missing {
                ledger.settle(&provider, second, Err(crate::err!("interrupted"))).unwrap();
                ledger.settle(&provider, first, Ok(completed(7))).unwrap();
            } else {
                ledger.settle(&provider, first, Ok(completed(7))).unwrap();
                ledger.settle(&provider, second, Ok(completed(5))).unwrap();
            }
            assert_eq!(ledger.budget()["estimated"], missing);
        }
    }

    #[test]
    fn overlapping_admissions_settle_in_any_order_without_losing_usage() {
        let tree = Tree::new();
        let (broker, _) = fixture(&tree, 4, vec![]);
        let (mut ledger, mut provider) = broker.into_parts();
        let go = |admission: Admission| match admission { Admission::Go(ticket) => ticket, Admission::Reply(reply) => panic!("{reply}") };
        let first = go(ledger.admit(&mut provider, request()).unwrap());
        let second = go(ledger.admit(&mut provider, request()).unwrap());
        assert_eq!(ledger.budget_status()["in_flight_requests"],2);
        assert_eq!(ledger.budget_status()["observed_settlement_state"],"in_flight");
        assert_eq!(ledger.budget()["requests"], 2);
        assert_eq!(second.requests, 1);
        assert_eq!(ledger.settle(&provider, second, Ok(completed(5))).unwrap()["status"], "completed");
        assert_eq!(ledger.budget()["estimated"], true, "the first request is still only estimated");
        assert_eq!(ledger.budget_status()["in_flight_requests"],1);
        assert_eq!(ledger.budget_status()["observed_settlement_state"],"in_flight");
        assert_eq!(ledger.settle(&provider, first, Ok(completed(7))).unwrap()["status"], "completed");
        assert_eq!(ledger.budget()["tokens"], 12);
        assert_eq!(ledger.budget()["estimated"], false);
        assert_eq!(ledger.budget_status()["in_flight_requests"],0);
        assert_eq!(ledger.budget_status()["observed_settlement_state"],"settled");
        assert!(ledger.run.load("completion-1.json").unwrap().is_some() && ledger.run.load("completion-2.json").unwrap().is_some());
    }
    #[test]
    fn sparse_anthropic_usage_does_not_release_estimated_native_budget() {
        let tree = Tree::new();
        let rows = [
            json!({"type":"message_start","message":{"model":"fixture","usage":{"input_tokens":3}}}),
            json!({"type":"message_delta","delta":{"stop_reason":"end_turn"},"usage":{"output_tokens":2}}),
            json!({"type":"message_stop"})];
        let wire: String = rows.iter().map(|row| format!("data: {row}\n\n")).collect();
        let outcome = super::super::anthropic::collect(std::io::Cursor::new(wire)).unwrap();
        let (mut broker, calls) = fixture(&tree, 1, vec![outcome]);
        let body = request();
        let reservation = serde_json::to_vec(&body).unwrap().len() as u64;
        let done = broker.complete(body).unwrap();
        assert_eq!(done["status"], "completed");
        assert!(done["usage"].get("total_tokens").is_none());
        assert_eq!(broker.budget()["estimated"], true);
        assert!(broker.budget()["tokens"].as_u64().unwrap() >= reservation);
        assert_eq!(calls.get(), 1);
        assert_eq!(broker.complete(request()).unwrap()["error"]["kind"], "budget");
        assert_eq!(calls.get(), 1);
    }
    struct Direct(Mock);
    impl Provider for Direct {
        fn anthropic_key(&mut self, _: &Store, _: &str) -> Result<Option<String>> {
            Ok(Some("synthetic-secret-canary".into()))
        }
        fn access(&mut self, _: &Store) -> Result<String> { panic!("registered mode must not fall back") }
        fn complete(&mut self, key: &str, body: &Value) -> Result<Outcome> { self.0.complete(key, body) }
    }
    #[test]
    fn openai_access_never_reuses_anthropic_only_credentials() {
        let tree = Tree::new();
        let auth = Store::open(&tree.0.join("auth")).unwrap();
        let anthropic = json!({"api_key":"synthetic-anthropic-route-only"});
        auth.save("anthropic.json", &anthropic).unwrap();
        let mut provider = HttpProvider::new(1);
        assert!(provider.anthropic_key(&auth, "gpt-fixture").unwrap().is_none());
        assert!(provider.access(&auth).is_err(), "OpenAI access must not select another provider's key");
        assert_eq!(provider.anthropic_key(&auth, "claude-fixture").unwrap().as_deref(), Some("synthetic-anthropic-route-only"));
        assert!(provider.access(&auth).is_err(), "cached Anthropic credentials must not become OpenAI access");
        let expires = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_secs_f64() + 3600.;
        auth.save("account.json", &json!({"issuer":"https://auth.openai.com", "client_id":crate::controller::oauth::CODEX_CLIENT,
            "subject":"synthetic-user", "access_token":"synthetic-openai-route-only", "refresh_token":"synthetic-refresh",
            "chatgpt_account_id":"synthetic-account", "expires_at":expires, "scopes":["openid","offline_access"]})).unwrap();
        assert_eq!(provider.access(&auth).unwrap(), "synthetic-openai-route-only");
        assert_eq!(provider.codex_account.as_deref(), Some("synthetic-account"));
        assert_eq!(auth.load("anthropic.json").unwrap(), Some(anthropic));
    }

    fn registered(tree: &Tree) -> Broker<Direct> {
        let mut policy = policy("claude-fixture", "low", None, 8, 200, 10).unwrap();
        grant_input_bound(&mut policy, 64).unwrap();
        Broker::new(Store::open(&tree.0.join("registered")).unwrap(), tree.0.join("auth"), policy,
            Direct(Mock { calls: Rc::new(Cell::new(0)), results: VecDeque::new(), rotate: false })).unwrap()
    }
    #[test]
    fn settlement_observation_filters_unknown_malformed_and_unbounded_fields() {
        let observation=settlement_observation(1,&json!({"input_tokens":true,"output_tokens":-1,
            "total_tokens":"secret","secret-key":"secret-value",
            "input_tokens_details":{"cached_tokens":3,"cache_write_tokens":1_000_000_001_u64,
                "cache_write_5m_tokens":0,"secret-key":"secret"}}),
            &json!({"tokens":96,"estimated":true}));
        assert_eq!(observation["usage"],json!({"input_tokens_details":{"cached_tokens":3,"cache_write_5m_tokens":0}}));
        assert_eq!(observation["request_total_known"],false);
        assert_eq!(observation["ledger_tokens"],96);assert_eq!(observation["ledger_estimated"],true);
        assert!(!observation.to_string().contains("secret"));
    }

    #[test]
    #[cfg(feature = "evaluation-compat")]
    fn portable_profile_reserves_parent_output_and_settles_before_projection() {
        for mode in ["text", "reported_model", "thinking", "unknown", "credential", "not_offered"] {
            let tree=Tree::new();
            let mut p=policy("claude-fixture","high",None,3,1000,10).unwrap();
            p["max_output_tokens"]=json!(32);
            super::super::profiles::select(&mut p,super::super::portable::PROFILE).unwrap();
            grant_input_bound(&mut p,64).unwrap(); grant_thinking(&mut p,"disabled").unwrap();
            let mut broker=Broker::new(Store::open(&tree.0.join("portable")).unwrap(),tree.0.join("auth"),p,
                Direct(Mock{calls:Rc::new(Cell::new(0)),results:VecDeque::new(),rotate:false})).unwrap();
            let mut body=json!({"model":"claude-fixture","reasoning":{"effort":"high"},"store":false,"stream":true,
                "include":["reasoning.encrypted_content"],"input":[{"role":"user","content":"Task"}]});
            let ticket=ticket(broker.ledger.admit(&mut broker.provider,body.clone()).unwrap());
            assert_eq!(broker.budget()["tokens"],96); assert_eq!(ticket.body["max_output_tokens"],32);
            assert_eq!(ticket.body[super::super::anthropic::THINKING_KEY],"disabled");
            let raw=match mode {
                "thinking"=>json!({"type":"thinking","thinking":"private","signature":"signed"}),
                "not_offered"=>json!({"type":"tool_use","id":"foreign","name":"unoffered_tool","input":{}}),
                "unknown"=>json!({"type":"text","text":"done","future_attribute":"opaque"}),
                "credential"=>json!({"type":"text","text":"synthetic-secret-canary"}),
                _=>json!({"type":"text","text":"done"}),
            };
            let mut item=if mode=="thinking" {json!({"type":"reasoning","summary":[]})}
                else if mode=="not_offered" {json!({"type":"function_call","call_id":"foreign","name":"unoffered_tool","arguments":"{}"})}
                else {json!({"type":"message","role":"assistant","content":[{"type":"output_text","text":raw["text"]}]})};
            item[super::super::anthropic::history::KEY]=json!({"block":raw});
            let sent=super::super::anthropic::request(&ticket.body).unwrap();
            let mut outcome=Outcome::Completed(json!({"model":"claude-fixture","status":"completed","output":[item],
                "usage":{"input_tokens":20,"output_tokens":2,"total_tokens":22}}));
            if mode=="reported_model" {
                if let Outcome::Completed(value)=&mut outcome {value["model"]=json!("provider-reported-revision");}
            }
            super::super::anthropic::history::bind(&ticket.body,&sent,&mut outcome).unwrap();
            let result=broker.ledger.settle(&broker.provider,ticket,Ok(outcome)).unwrap();
            assert_eq!(broker.budget()["tokens"],22); assert_eq!(broker.budget()["estimated"],false);
            let settlement=broker.ledger.run.load("settlement-1.json").unwrap().unwrap();
            assert_eq!(settlement["usage"],json!({"input_tokens":20,"output_tokens":2,"total_tokens":22}));
            assert_eq!(settlement["request_total_known"],true);
            assert_eq!(settlement["delivery"],"not_established_by_this_receipt");
            assert!(!settlement.to_string().contains("synthetic-secret-canary"));
            if matches!(mode,"text"|"reported_model") {
                if mode=="reported_model" {
                    assert_eq!(result["model"],"provider-reported-revision");
                    let receipt=broker.ledger.run.load("completion-1.json").unwrap().unwrap();
                    assert_eq!(receipt["model_observation"]["reported_model_state"],"different");
                    assert!(!receipt.to_string().contains("provider-reported-revision"));
                }
                assert_eq!(result["output"][0]["content"][0]["text"],"done");
                assert!(result["output"][0].get(super::super::anthropic::history::KEY).is_none());
                body["input"].as_array_mut().unwrap().push(result["output"][0].clone()); broker.validate(&body).unwrap();
            } else {
                assert!(result.get("output").is_none()); assert_eq!(result["error"]["kind"],"transport");
                let receipt=broker.ledger.run.load("provider-error-1.json").unwrap().unwrap();
                let expected=match mode {"thinking"=>Some("opaque_native_block"),"unknown"=>Some("unexpected_native_fields"),
                    "not_offered"=>Some("unoffered_tool"),_=>None};
                if let Some(expected)=expected {assert_eq!(receipt["reason"],expected);}
                else {assert_eq!(receipt["kind"],"credential_reflection");assert!(receipt.get("reason").is_none());}
                assert!(!receipt.to_string().contains("synthetic-secret-canary"));
                assert!(broker.ledger.run.load("completion-1.json").unwrap().is_none());
            }
        }
        let mut old=policy("claude-fixture","high",None,3,1000,10).unwrap();
        super::super::profiles::select(&mut old,super::super::profiles::CODEX_MCP).unwrap();
        assert!(grant_thinking(&mut old,"disabled").is_err()); assert!(grant_input_bound(&mut old,64).is_err());
    }
    #[test]
    fn quota_refusals_are_bounded_private_and_do_not_count_as_provider_calls() {
        let tree=Tree::new();let mut broker=registered(&tree);
        for _ in 0..8 {broker.provider.0.results.push_back(counted(1,1));}
        let mut body=registered_request();body["input"][0]["content"]=json!("private-conversation-canary");
        for _ in 0..8 {assert!(broker.complete(body.clone()).unwrap().get("error").is_none());}
        let before=broker.budget().clone();assert_eq!(broker.provider.0.calls.get(),8);
        for _ in 0..70 {assert_eq!(broker.complete(body.clone()).unwrap()["error"]["kind"],"budget");}
        assert_eq!(broker.provider.0.calls.get(),8);assert_eq!(*broker.budget(),before);
        let record=broker.run.load("admission-refusals.json").unwrap().unwrap();
        assert_eq!(record["entries"].as_array().unwrap().len(),64);
        assert_eq!(record["observed_at_least"],65);assert_eq!(record["overflowed"],true);
        let encoded=serde_json::to_vec(&body).unwrap();
        let expected:String=aws_lc_rs::digest::digest(&aws_lc_rs::digest::SHA256,&encoded).as_ref().iter().map(|b|format!("{b:02x}")).collect();
        for (i,entry) in record["entries"].as_array().unwrap().iter().enumerate() {
            assert_eq!(entry["index"],i+1);assert_eq!(entry["provider_attempted"],false);
            assert_eq!(entry["input_sha256"],expected);assert_eq!(entry["ledger"]["requests"],8);
            assert_eq!(entry["ledger"]["tokens"],16);assert_eq!(entry["ledger"]["estimated"],false);
        }
        assert!(!record.to_string().contains("private-conversation-canary"));
        assert!(!record.to_string().contains("synthetic-secret-canary"));
        let policy=broker.policy.clone();drop(broker);
        let mut resumed=Broker::new(Store::open(&tree.0.join("registered")).unwrap(),tree.0.join("auth"),policy,
            Direct(Mock{calls:Rc::new(Cell::new(0)),results:VecDeque::new(),rotate:false})).unwrap();
        assert_eq!(resumed.complete(body).unwrap()["error"]["kind"],"budget");
        assert_eq!(resumed.provider.0.calls.get(),0);
        assert_eq!(resumed.run.load("admission-refusals.json").unwrap().unwrap()["observed_at_least"],65);
    }

    #[test]
    fn unresolved_last_call_never_becomes_a_clean_quota_refusal_receipt() {
        let tree=Tree::new();let mut broker=registered(&tree);
        for _ in 0..7 {broker.provider.0.results.push_back(counted(1,1));}
        for _ in 0..8 {broker.complete(registered_request()).unwrap();}
        assert_eq!(broker.provider.0.calls.get(),8);
        let before=broker.budget().clone();assert_eq!(before["estimated"],true);assert_eq!(before["halted"],true);
        assert_eq!(broker.complete(registered_request()).unwrap()["error"]["kind"],"budget");
        assert_eq!(*broker.budget(),before);assert_eq!(broker.provider.0.calls.get(),8);
        assert!(broker.run.load("admission-refusals.json").unwrap().is_none());
    }

    fn registered_request() -> Value {
        let mut body = request(); body["model"] = json!("claude-fixture"); body["max_output_tokens"] = json!(32); body
    }
    fn counted(input: u64, output: u64) -> Outcome {
        Outcome::Completed(json!({"status":"completed","output":[],
            "usage":{"input_tokens":input,"output_tokens":output,"total_tokens":input+output}}))
    }
    fn ticket(admission: Admission) -> Ticket {
        match admission { Admission::Go(ticket) => ticket, Admission::Reply(reply) => panic!("{reply}") }
    }
    #[test]
    fn explicit_thinking_is_parent_owned_durable_and_requires_direct_auth() {
        let tree = Tree::new();
        let mut broker = registered(&tree);
        grant_thinking(&mut broker.policy, "adaptive").unwrap();
        // Reject caller injection even if it happens to match the parent.
        for mode in ["adaptive", "disabled"] {
            let mut body = registered_request();
            body[super::super::anthropic::THINKING_KEY] = json!(mode);
            assert!(broker.validate(&body).is_err());
        }
        let (mut ledger, mut provider) = broker.into_parts();
        let admitted = ticket(ledger.admit(&mut provider, registered_request()).unwrap());
        assert_eq!(admitted.body[super::super::anthropic::THINKING_KEY], "adaptive");
        assert_eq!(super::super::anthropic::request(&admitted.body).unwrap()["thinking"], json!({"type":"adaptive"}));
        ledger.settle(&provider, admitted, Ok(counted(12, 8))).unwrap();
        let mut changed = ledger.policy.clone();
        changed["anthropic_thinking"] = json!("disabled");
        let run_path = tree.0.join("registered");
        drop(ledger);
        assert!(Broker::new(Store::open(&run_path).unwrap(), tree.0.join("auth"), changed, provider).is_err());

        let another = Tree::new();
        let (mut broker, calls) = fixture(&another, 2, vec![]);
        broker.policy["model"] = json!("claude-fixture");
        grant_thinking(&mut broker.policy, "disabled").unwrap();
        let reply = broker.complete(registered_request()).unwrap();
        assert_eq!(reply["error"]["kind"], "auth");
        assert_eq!(calls.get(), 0);
        assert_eq!(broker.budget()["requests"], 0);
        assert_eq!(broker.run.load("budget.json").unwrap().unwrap()["requests"],0);
        assert!(broker.run.load("request-1.json").unwrap().is_none());
    }

    fn open_scope(ledger:&mut Ledger,calls:u64,tokens:u64)->Value {
        ledger.scope_control(&json!({"hrns_control":"scope_open","max_requests":calls,"max_tokens":tokens,
            "deadline":std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_secs()+60})).unwrap().unwrap()
    }
    fn scoped(scope:&Value)->Value {json!({"hrns_scope":{"ledger_id":scope["ledger_id"],"scope_id":scope["scope"]["scope_id"]},"request":registered_request()})}
    fn scope_query(ledger:&mut Ledger,scope:&Value,command:&str)->Value {
        ledger.scope_control(&json!({"hrns_control":command,"ledger_id":scope["ledger_id"],"scope_id":scope["scope"]["scope_id"]})).unwrap().unwrap()
    }
    #[test]
    fn scope_opening_lookup_is_unique_read_only_and_survives_restart() {
        let tree=Tree::new();let (mut ledger,provider)=registered(&tree).into_parts();
        let deadline=std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_secs()+60;
        let request=|id:&str|json!({"hrns_control":"scope_open","max_requests":1,"max_tokens":96,"deadline":deadline,"opening_id":id});
        let legacy=open_scope(&mut ledger,1,96);assert!(legacy["scope"].get("opening_id").is_none());
        let a=ledger.scope_control(&request(&"d".repeat(64))).unwrap().unwrap();assert!(a.get("scope").is_some(),"{a}");
        let b=ledger.scope_control(&request(&"e".repeat(64))).unwrap().unwrap();assert_ne!(a["scope"]["scope_id"],b["scope"]["scope_id"]);
        let lookup=|id:&str|json!({"hrns_control":"scope_lookup","ledger_id":a["ledger_id"],"opening_id":id});
        let before=ledger.run.load("inference-scopes.json").unwrap();
        for (id,scope) in [("d".repeat(64),&a),("e".repeat(64),&b)] {
            let found=ledger.scope_control(&lookup(&id)).unwrap().unwrap();assert_eq!(found["found"],true);assert_eq!(found["scope"],scope["scope"]);
        }
        let missing=ledger.scope_control(&lookup(&"f".repeat(64))).unwrap().unwrap();assert_eq!(missing["found"],false);assert!(missing["scope"].is_null());assert_eq!(missing["usage_complete"],false);
        let mut wrong=lookup(&"d".repeat(64));wrong["ledger_id"]=json!("0".repeat(64));assert!(ledger.scope_control(&wrong).unwrap().unwrap().get("error").is_some());
        assert!(ledger.scope_control(&lookup("bad")).unwrap().unwrap().get("error").is_some());
        assert!(ledger.scope_control(&request(&"d".repeat(64))).unwrap().unwrap().get("error").is_some());
        assert_eq!(ledger.run.load("inference-scopes.json").unwrap(),before);assert_eq!(ledger.budget()["requests"],0);
        assert_eq!(scope_query(&mut ledger,&a,"scope_close")["scope"]["state"],"closed");
        assert!(ledger.scope_control(&request(&"d".repeat(64))).unwrap().unwrap().get("error").is_some());
        let policy=ledger.policy.clone();drop(ledger);
        let mut reopened=Broker::new(Store::open(&tree.0.join("registered")).unwrap(),tree.0.join("auth"),policy,provider).unwrap();
        let found=reopened.scope_control(&lookup(&"d".repeat(64))).unwrap().unwrap();assert_eq!(found["scope"]["scope_id"],a["scope"]["scope_id"]);assert_eq!(found["usage_complete"],true);
        assert_eq!(reopened.budget()["requests"],0);
    }
    #[test]
    fn scope_registry_refuses_duplicate_malformed_and_extra_opening_metadata() {
        let tree=Tree::new();let (mut ledger,_)=registered(&tree).into_parts();
        let deadline=std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_secs()+60;
        for id in ["d".repeat(64),"e".repeat(64)] {
            assert!(ledger.scope_control(&json!({"hrns_control":"scope_open","opening_id":id,"max_requests":1,"max_tokens":96,"deadline":deadline})).unwrap().unwrap().get("scope").is_some());
        }
        let original=ledger.run.load("inference-scopes.json").unwrap().unwrap();
        for value in [Value::Null,json!("BAD"),original["scopes"][0]["opening_id"].clone()] {
            let mut bad=original.clone();bad["scopes"][1]["opening_id"]=value;ledger.run.save("inference-scopes.json",&bad).unwrap();
            assert!(scopes::Scopes::load(&ledger.run,&ledger.ledger_id).is_err());
        }
        let mut extra=original.clone();extra["scopes"][0]["unregistered"]=json!(true);ledger.run.save("inference-scopes.json",&extra).unwrap();
        assert!(scopes::Scopes::load(&ledger.run,&ledger.ledger_id).is_err());
        ledger.run.save("inference-scopes.json",&original).unwrap();assert!(scopes::Scopes::load(&ledger.run,&ledger.ledger_id).is_ok());
        assert_eq!(ledger.budget()["requests"],0);
    }
    #[test]
    fn scoped_tickets_exclude_other_callers_and_close_fences_before_drain() {
        let tree=Tree::new();let (mut ledger,mut provider)=registered(&tree).into_parts();
        let a=open_scope(&mut ledger,2,192);let b=open_scope(&mut ledger,2,192);
        assert_eq!(ledger.budget()["requests"],0);
        let first=ticket(ledger.admit(&mut provider,scoped(&a)).unwrap());
        assert!(first.body.get("hrns_scope").is_none());
        let unrelated=ticket(ledger.admit(&mut provider,registered_request()).unwrap());
        ledger.settle(&provider,unrelated,Ok(counted(3,2))).unwrap();
        let second=ticket(ledger.admit(&mut provider,scoped(&b)).unwrap());
        let closing=scope_query(&mut ledger,&a,"scope_close");assert_eq!(closing["scope"]["state"],"closing");assert_eq!(closing["usage_complete"],false);
        assert!(matches!(ledger.admit(&mut provider,scoped(&a)).unwrap(),Admission::Reply(_)));
        ledger.settle(&provider,second,Ok(counted(7,5))).unwrap();
        ledger.settle(&provider,first,Ok(counted(5,3))).unwrap();
        let a=scope_query(&mut ledger,&a,"scope_close");let b=scope_query(&mut ledger,&b,"scope_close");
        assert_eq!(a["usage_complete"],true);assert_eq!(a["scope"]["requests"],1);assert_eq!(a["scope"]["tokens"],8);
        assert_eq!(b["usage_complete"],true);assert_eq!(b["scope"]["tokens"],12);assert_eq!(ledger.budget()["tokens"],25);
        assert_eq!(ledger.run.load("request-1.json").unwrap().unwrap()["inference_scope"],a["scope"]["scope_id"]);
        assert!(ledger.run.load("request-2.json").unwrap().unwrap()["inference_scope"].is_null());
        assert!(matches!(ledger.admit(&mut provider,scoped(&a)).unwrap(),Admission::Reply(_)));
    }
    #[test]
    fn scoped_limits_identity_and_failed_usage_cannot_be_refunded_or_reopened() {
        let tree=Tree::new();let (mut ledger,mut provider)=registered(&tree).into_parts();
        let a=open_scope(&mut ledger,1,96);
        let mut wrong=scoped(&a);wrong["hrns_scope"]["ledger_id"]=json!("0".repeat(64));
        assert!(matches!(ledger.admit(&mut provider,wrong).unwrap(),Admission::Reply(_)));assert_eq!(ledger.budget()["requests"],0);
        let first=ticket(ledger.admit(&mut provider,scoped(&a)).unwrap());
        assert!(matches!(ledger.admit(&mut provider,scoped(&a)).unwrap(),Admission::Reply(_)));
        ledger.settle(&provider,first,Err(crate::err!("synthetic transport failure"))).unwrap();
        let closed=scope_query(&mut ledger,&a,"scope_close");assert_eq!(closed["usage_complete"],false);assert_eq!(closed["scope"]["state"],"unknown");assert_eq!(closed["scope"]["tokens"],96);
        assert_eq!(ledger.budget_status()["halted"],true);assert!(matches!(ledger.admit(&mut provider,scoped(&a)).unwrap(),Admission::Reply(_)));
        let policy=ledger.policy.clone();let run_path=tree.0.join("registered");drop(ledger);
        let mut reopened=Broker::new(Store::open(&run_path).unwrap(),tree.0.join("auth"),policy,provider).unwrap();
        assert_eq!(scope_query(&mut reopened,&a,"scope_status")["usage_complete"],false);
        assert_eq!(reopened.budget_status()["halted"],true);
    }
    #[test]
    fn scoped_pending_owner_loss_is_unknown_and_unregistered_scopes_are_unsupported() {
        let tree=Tree::new();let (mut ledger,mut provider)=registered(&tree).into_parts();let a=open_scope(&mut ledger,2,192);
        let outstanding=ticket(ledger.admit(&mut provider,scoped(&a)).unwrap());drop(outstanding);
        let policy=ledger.policy.clone();drop(ledger);
        let mut reopened=Broker::new(Store::open(&tree.0.join("registered")).unwrap(),tree.0.join("auth"),policy,provider).unwrap();
        let status=scope_query(&mut reopened,&a,"scope_status");assert_eq!(status["scope"]["state"],"unknown");assert_eq!(status["scope"]["in_flight"],1);assert_eq!(status["scope"]["tokens"],96);
        let other=Tree::new();let (mut plain,_)=fixture(&other,2,vec![]);
        assert_eq!(open_scope(&mut plain,1,96)["error"]["kind"],"policy");assert_eq!(plain.budget()["requests"],0);
    }
    #[test]
    fn scoped_expiry_storage_failure_and_registry_bound_never_claim_closure() {
        let tree=Tree::new();let (mut ledger,mut provider)=registered(&tree).into_parts();let a=open_scope(&mut ledger,1,96);
        // Failed persistence must not leave an acknowledged closed state in memory.
        let path=tree.0.join("registered/inference-scopes.json");std::fs::rename(&path,path.with_extension("retained")).unwrap();std::fs::create_dir(&path).unwrap();
        assert!(scope_query(&mut ledger,&a,"scope_close").get("error").is_some());
        assert_eq!(scope_query(&mut ledger,&a,"scope_status")["scope"]["state"],"open");
        std::fs::remove_dir(&path).unwrap();std::fs::rename(path.with_extension("retained"),&path).unwrap();
        // Zero/expired grants do not create entries or spend admission.
        let expired=json!({"hrns_control":"scope_open","max_requests":1,"max_tokens":96,"deadline":1});
        assert!(ledger.scope_control(&expired).unwrap().unwrap().get("error").is_some());
        for _ in 1..128 {assert!(open_scope(&mut ledger,1,96).get("scope").is_some());}
        assert!(open_scope(&mut ledger,1,96).get("error").is_some());assert_eq!(ledger.budget()["requests"],0);
        let first=ticket(ledger.admit(&mut provider,scoped(&a)).unwrap());
        ledger.settle(&provider,first,Ok(counted(65,200))).unwrap();
        let status=scope_query(&mut ledger,&a,"scope_status");assert_eq!(status["scope"]["state"],"unknown");assert_eq!(status["scope"]["tokens"],265);assert_eq!(ledger.budget()["tokens"],265);
    }
    #[test]
    fn registered_reservations_cover_input_plus_unchanged_output_and_settle_out_of_order() {
        let tree = Tree::new();
        let (mut ledger, mut provider) = registered(&tree).into_parts();
        let first = ticket(ledger.admit(&mut provider, registered_request()).unwrap());
        let second = ticket(ledger.admit(&mut provider, registered_request()).unwrap());
        assert_eq!(first.body["max_output_tokens"], 32);
        assert_eq!(first.estimate, 96);
        assert_eq!(ledger.budget()["tokens"], 192);
        assert!(matches!(ledger.admit(&mut provider, registered_request()).unwrap(), Admission::Reply(_)));
        assert_eq!(ledger.budget()["requests"], 2);
        ledger.settle(&provider, second, Ok(counted(12, 8))).unwrap();
        assert_eq!(ledger.budget()["tokens"], 116);
        assert_eq!(ledger.budget()["estimated"], true);
        ledger.settle(&provider, first, Ok(counted(7, 3))).unwrap();
        assert_eq!(ledger.budget()["tokens"], 30);
        assert_eq!(ledger.budget()["estimated"], false);
        assert_eq!(ledger.budget_status()["halted"], false);
        let receipt = ledger.run.load("request-1.json").unwrap().unwrap();
        assert_eq!(receipt["reservation_mode"], "registered_input_plus_output");
        assert_eq!(receipt["reservation_tokens"], 96);
        assert_eq!(receipt["input_token_bound"], 64);
    }
    #[test]
    fn input_layout_write_failure_retains_known_usage_and_stops_restart() {
        let tree=Tree::new();let (mut ledger,mut direct)=registered(&tree).into_parts();
        let admitted=ticket(ledger.admit(&mut direct,registered_request()).unwrap());
        let mut provider=HttpProvider::new(1);let body=json!({"messages":[]});
        provider.request_layout=Some(super::super::input_layout::measure(&body,&serde_json::to_vec(&body).unwrap(),"responses",false).unwrap());
        fs::OpenOptions::new().append(true).open(tree.0.join("registered/receipts.jsonl")).unwrap()
            .write_all(b"incomplete").unwrap();
        assert!(ledger.settle(&provider,admitted,Ok(counted(7,3))).is_err());
        assert_eq!(ledger.budget()["tokens"],10);assert_eq!(ledger.budget()["halted"],true);
        assert_eq!(ledger.budget()["estimated"],false);
        let policy=ledger.policy.clone();drop(ledger);
        assert!(Broker::new(Store::open(&tree.0.join("registered")).unwrap(),tree.0.join("auth"),policy,direct).is_err());
        let saved:Value=serde_json::from_slice(&fs::read(tree.0.join("registered/budget.json")).unwrap()).unwrap();
        assert_eq!(saved["requests"],1);assert_eq!(saved["tokens"],10);assert_eq!(saved["halted"],true);
    }

    #[test]
    fn input_layout_write_failure_also_halts_soft_policy_without_losing_known_usage() {
        let tree=Tree::new();let (broker,_)=fixture(&tree,3,vec![]);
        let (mut ledger,mut mock)=broker.into_parts();let admitted=ticket(ledger.admit(&mut mock,request()).unwrap());
        let mut provider=HttpProvider::new(1);let body=json!({"input":[]});
        provider.request_layout=Some(super::super::input_layout::measure(&body,&serde_json::to_vec(&body).unwrap(),"responses",false).unwrap());
        fs::OpenOptions::new().append(true).open(tree.0.join("run/receipts.jsonl")).unwrap()
            .write_all(b"incomplete").unwrap();
        assert!(ledger.settle(&provider,admitted,Ok(counted(7,3))).is_err());
        assert_eq!(ledger.budget()["tokens"],10);assert_eq!(ledger.budget()["estimated"],false);
        assert_eq!(ledger.budget_status()["halted"],true);
        let policy=ledger.policy.clone();drop(ledger);
        assert!(Broker::new(Store::open(&tree.0.join("run")).unwrap(),tree.0.join("auth"),policy,mock).is_err());
        let saved:Value=serde_json::from_slice(&fs::read(tree.0.join("run/budget.json")).unwrap()).unwrap();
        assert_eq!(saved["requests"],1);assert_eq!(saved["tokens"],10);assert_eq!(saved["halted"],true);
    }

    #[test]
    fn registered_unknown_usage_halts_shared_admission_and_survives_restart_without_refund() {
        let tree = Tree::new();
        let (mut ledger, mut provider) = registered(&tree).into_parts();
        let first = ticket(ledger.admit(&mut provider, registered_request()).unwrap());
        let second = ticket(ledger.admit(&mut provider, registered_request()).unwrap());
        let refused = ledger.settle(&provider, first, Err(crate::err!("synthetic interrupted transport"))).unwrap();
        assert_eq!(refused["error"]["kind"], "budget");
        assert_eq!(refused["error"]["retryable"], false);
        assert_eq!(ledger.budget()["tokens"], 192);
        ledger.settle(&provider, second, Ok(counted(12, 8))).unwrap();
        assert_eq!(ledger.budget()["tokens"], 116);
        assert_eq!(ledger.budget()["halted"], true);
        assert_eq!(ledger.budget()["estimated"], true);
        let policy = ledger.policy.clone(); drop(ledger);
        let mut broker = Broker::new(Store::open(&tree.0.join("registered")).unwrap(), tree.0.join("auth"),
            policy.clone(), provider).unwrap();
        assert_eq!(broker.complete(registered_request()).unwrap()["error"]["kind"], "budget");
        assert_eq!(broker.budget()["tokens"], 116);
        assert_eq!(broker.provider.0.calls.get(), 0);
        drop(broker);
        let mut changed = policy; changed["input_token_bound"] = json!(65);
        assert!(Broker::new(Store::open(&tree.0.join("registered")).unwrap(), tree.0.join("auth"), changed,
            HttpProvider::new(10)).is_err());
    }
    #[test]
    fn registered_crash_bound_violation_and_sparse_usage_never_create_a_new_grant() {
        let tree = Tree::new();
        let (mut ledger, mut provider) = registered(&tree).into_parts();
        let pending = ticket(ledger.admit(&mut provider, registered_request()).unwrap());
        drop(pending); let policy = ledger.policy.clone(); drop(ledger);
        let mut broker = Broker::new(Store::open(&tree.0.join("registered")).unwrap(), tree.0.join("auth"),
            policy, provider).unwrap();
        assert_eq!(broker.budget()["halted"], true);
        assert_eq!(broker.complete(registered_request()).unwrap()["error"]["kind"], "budget");
        assert_eq!(broker.budget()["tokens"], 96);
        for result in [counted(100,100), completed(20), Outcome::Incomplete { output_limit:true,total_tokens:Some(20) }] {
            let other = Tree::new();
            let (mut ledger, mut provider) = registered(&other).into_parts();
            let pending = ticket(ledger.admit(&mut provider, registered_request()).unwrap());
            let oversized = matches!(&result, Outcome::Completed(v) if v["usage"]["total_tokens"] == 200);
            assert_eq!(ledger.settle(&provider,pending,Ok(result)).unwrap()["error"]["kind"], "budget");
            assert_eq!(ledger.budget()["tokens"], if oversized {200} else {96});
            assert_eq!(ledger.budget()["halted"], true);
        }
    }
    #[test]
    fn registered_failure_after_reservation_is_not_erased_by_another_settlement() {
        struct BadDirect;
        impl Provider for BadDirect {
            fn anthropic_key(&mut self, _: &Store, _: &str) -> Result<Option<String>> { Ok(Some(String::new())) }
            fn access(&mut self, _: &Store) -> Result<String> { panic!("no fallback") }
            fn complete(&mut self, _: &str, _: &Value) -> Result<Outcome> { panic!("no inference") }
        }
        let tree = Tree::new();
        let (mut ledger, mut provider) = registered(&tree).into_parts();
        let active = ticket(ledger.admit(&mut provider, registered_request()).unwrap());
        assert!(matches!(ledger.admit(&mut BadDirect, registered_request()).unwrap(), Admission::Reply(_)));
        assert_eq!(ledger.budget()["halted"], true);
        ledger.settle(&provider, active, Ok(counted(12, 8))).unwrap();
        assert_eq!(ledger.budget()["tokens"], 116);
        assert_eq!(ledger.budget()["estimated"], true);
        assert_eq!(ledger.budget_status()["halted"], true);
        assert!(matches!(ledger.admit(&mut provider, registered_request()).unwrap(), Admission::Reply(_)));
    }
    #[test]
    fn registered_incomplete_diagnostics_keep_observed_totals_without_refund_or_retry() {
        for (output_limit,total) in [(true,Some(39)),(true,Some(321)),(false,None)] {
            let tree=Tree::new();
            let (mut ledger,mut provider)=registered(&tree).into_parts();
            let pending=ticket(ledger.admit(&mut provider,registered_request()).unwrap());
            let outcome=if let Some(total)=total {
                let rows=[json!({"type":"message_start","message":{"model":"claude-sonnet-4-6",
                    "usage":{"input_tokens":total-32,"cache_read_input_tokens":0,"cache_creation_input_tokens":0,"output_tokens":0}}}),
                    json!({"type":"content_block_start","index":0,"content_block":{"type":"text","text":"partial-content-canary"}}),
                    json!({"type":"content_block_stop","index":0}),
                    json!({"type":"message_delta","delta":{"stop_reason":"max_tokens"},"usage":{"output_tokens":32}}),
                    json!({"type":"message_stop"})];
                let wire:String=rows.iter().map(|r|format!("data: {r}\n\n")).collect();
                super::super::anthropic::collect(std::io::Cursor::new(wire)).unwrap()
            } else {Outcome::Incomplete {output_limit,total_tokens:total}};
            let reply=ledger.settle(&provider,pending,Ok(outcome)).unwrap();
            assert_eq!(reply["error"]["kind"],"budget");
            assert_eq!(reply["error"]["retryable"],false);
            assert!(reply.get("output").is_none());
            let receipt=ledger.run.load("provider-error-1.json").unwrap().unwrap();
            assert_eq!(receipt["incomplete"],json!({"output_limit":output_limit,"observed_total_tokens":total}));
            assert_eq!(receipt["usage_complete"],false);
            assert!(receipt["observed_usage"].is_null());
            assert!(!receipt.to_string().contains("partial-content-canary"));
            assert_eq!(ledger.budget()["tokens"],total.unwrap_or(0).max(96));
            assert_eq!(ledger.budget()["estimated"],true);
            assert_eq!(ledger.budget()["halted"],true);
            assert!(ledger.run.load("completion-1.json").unwrap().is_none());
            let policy=ledger.policy.clone();let retained=ledger.budget()["tokens"].clone();drop(ledger);
            let mut broker=Broker::new(Store::open(&tree.0.join("registered")).unwrap(),
                tree.0.join("auth"),policy,provider).unwrap();
            assert_eq!(broker.complete(registered_request()).unwrap()["error"]["kind"],"budget");
            assert_eq!(broker.budget()["tokens"],retained);
            assert_eq!(broker.budget()["requests"],1);
            assert_eq!(broker.provider.0.calls.get(),0);
        }
    }
    #[test]
    fn direct_anthropic_http_serialization_keeps_effort_and_rejects_summary_before_network() {
        use std::{io::Write, net::TcpListener};
        let listener = TcpListener::bind((std::net::Ipv4Addr::LOCALHOST,0)).unwrap();
        let endpoint = format!("http://{}/v1/messages",listener.local_addr().unwrap());
        let peer = std::thread::spawn(move || {
            let mut requests=Vec::new();
            for turn in 0..2 {
            let (mut socket,_) = listener.accept().unwrap();
            socket.set_read_timeout(Some(Duration::from_secs(5))).unwrap();
            let mut raw = Vec::new();
            let end = loop {
                if let Some(n) = raw.windows(4).position(|w|w==b"\r\n\r\n") { break n+4; }
                let mut chunk = [0;4096]; let n = socket.read(&mut chunk).unwrap();
                assert!(n>0 && raw.len()+n<=65536); raw.extend_from_slice(&chunk[..n]);
            };
            let headers = std::str::from_utf8(&raw[..end]).unwrap().to_ascii_lowercase();
            assert!(headers.starts_with("post /v1/messages http/1.1\r\n"));
            assert!(headers.contains("x-api-key: synthetic-http-key\r\n"));
            assert!(headers.contains("anthropic-version: 2023-06-01\r\n"));
            let length: usize = headers.lines().find_map(|line|line.strip_prefix("content-length: ")).unwrap().trim().parse().unwrap();
            assert!(length<=65536);
            while raw.len()-end<length {
                let mut chunk=[0;4096]; let n=socket.read(&mut chunk).unwrap();
                assert!(n>0); raw.extend_from_slice(&chunk[..n]);
            }
            let sent = crate::controller::json::parse(&raw[end..end+length]).unwrap();
            let mut rows = vec![json!({"type":"message_start","message":{"model":"claude-fixture","usage":{
                "input_tokens":1,"cache_read_input_tokens":0,"cache_creation_input_tokens":0,"output_tokens":1}}})];
            if turn==0 {
                for (index,block) in [json!({"type":"thinking","thinking":"","signature":"OPAQUE+/=雪"}),
                    json!({"type":"tool_use","id":"tool1","name":"read","input":{"path":"a"}})].into_iter().enumerate() {
                    rows.push(json!({"type":"content_block_start","index":index,"content_block":block}));
                    rows.push(json!({"type":"content_block_stop","index":index}));
                }
            } else {
                assert_eq!(sent["messages"][1]["content"][0],json!({"type":"thinking","thinking":"","signature":"OPAQUE+/=雪"}));
                assert_eq!(sent["messages"][1]["content"][1]["input"],json!({"path":"a"}));
                assert_eq!(sent["messages"][2]["content"][0]["tool_use_id"],"tool1");
            }
            rows.push(json!({"type":"message_delta","delta":{"stop_reason":if turn==0 {"tool_use"}else{"end_turn"}},"usage":{"output_tokens":1}}));
            rows.push(json!({"type":"message_stop"}));
            let wire: String=rows.iter().map(|row|format!("data: {row}\n\n")).collect();
            write!(socket,"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{wire}",wire.len()).unwrap();
            requests.push(sent);
            }
            requests
        });
        let mut provider=HttpProvider::new(5); provider.anthropic_key=Some("synthetic-http-key".into());
        let mut body=registered_request(); body["reasoning"]=json!({"effort":"high"});
        body[super::super::anthropic::THINKING_KEY] = json!("adaptive");
        body["tools"]=json!([{"type":"namespace","name":"hrns","tools":[{"type":"function","name":"read","parameters":{"type":"object"}}]}]);
        let Outcome::Completed(done)=provider.complete_anthropic_api(&body,&endpoint).unwrap() else {panic!()};
        assert_eq!(done["usage"]["total_tokens"],2);
        let mut layouts=vec![serde_json::to_value(provider.request_layout().unwrap()).unwrap()];
        body["input"].as_array_mut().unwrap().extend(done["output"].as_array().unwrap().iter().cloned());
        body["input"].as_array_mut().unwrap().push(json!({"type":"function_call_output","call_id":"tool1","output":"result"}));
        assert!(matches!(provider.complete_anthropic_api(&body,&endpoint).unwrap(),Outcome::Completed(_)));
        layouts.push(serde_json::to_value(provider.request_layout().unwrap()).unwrap());
        let requests=peer.join().unwrap(); let sent=&requests[0];
        for (layout,request) in layouts.iter().zip(&requests) {
            let encoded=serde_json::to_vec(request).unwrap();
            assert_eq!(layout["serialized_payload_bytes"],encoded.len());
            assert_eq!(layout["canonical_json_bytes"],encoded.len());
            assert_eq!(layout["route"],"anthropic_messages");
            assert_eq!(layout["tools_count"],1);
            let parts=&layout["canonical_components_bytes"];
            assert_eq!(parts.as_object().unwrap().values().map(|v|v.as_u64().unwrap()).sum::<u64>(),encoded.len() as u64);
            assert_eq!(parts["messages"],serde_json::to_vec(&request["messages"]).unwrap().len());
            assert_eq!(parts["input"],0);
            assert!(!layout.to_string().contains("OPAQUE"));assert!(!layout.to_string().contains("synthetic-http-key"));
        }
        assert_eq!(sent["output_config"],json!({"effort":"high"}));
        assert!(requests.iter().all(|request| request["thinking"] == json!({"type":"adaptive"})));
        assert_eq!(sent["max_tokens"],32); assert_eq!(sent["model"],"claude-fixture");
        let untouched=TcpListener::bind((std::net::Ipv4Addr::LOCALHOST,0)).unwrap();
        untouched.set_nonblocking(true).unwrap();
        body["reasoning"]["summary"]=json!("auto");
        assert!(provider.complete_anthropic_api(&body,&format!("http://{}/v1/messages",untouched.local_addr().unwrap())).is_err());
        assert!(provider.request_layout().is_none(),"failed projection retained a stale layout");
        assert!(matches!(untouched.accept(),Err(error) if error.kind()==std::io::ErrorKind::WouldBlock));
    }
    #[test]
    fn streamed_body_uses_silence_limit_instead_of_whole_request_limit() {
        use std::{io::{Read, Write}, net::TcpListener, time::Instant};
        let rows = [
            json!({"type":"message_start","message":{"model":"claude-fixture","usage":{
                "input_tokens":1,"cache_read_input_tokens":0,"cache_creation_input_tokens":0,"output_tokens":1}}}),
            json!({"type":"content_block_start","index":0,"content_block":{"type":"text","text":"ok"}}),
            json!({"type":"content_block_stop","index":0}),
            json!({"type":"message_delta","delta":{"stop_reason":"end_turn"},"usage":{"output_tokens":1}}),
            json!({"type":"message_stop"}),
        ];
        for silent in [false, true] {
            let listener=TcpListener::bind((std::net::Ipv4Addr::LOCALHOST,0)).unwrap();
            let endpoint=format!("http://{}/v1/messages",listener.local_addr().unwrap());
            let chunks:Vec<String>=rows.iter().map(|row|format!("data: {row}\n\n")).collect();
            let peer=std::thread::spawn(move || {
                let (mut socket,_)=listener.accept().unwrap();
                socket.set_read_timeout(Some(Duration::from_secs(5))).unwrap();
                let mut bytes=Vec::new();
                let end=loop {
                    if let Some(end)=bytes.windows(4).position(|b|b==b"\r\n\r\n") {break end+4;}
                    let mut part=[0;4096];let n=socket.read(&mut part).unwrap();assert!(n>0);
                    bytes.extend_from_slice(&part[..n]);
                };
                let headers=std::str::from_utf8(&bytes[..end]).unwrap().to_ascii_lowercase();
                let length:usize=headers.lines().find_map(|line|line.strip_prefix("content-length: "))
                    .unwrap().trim().parse().unwrap();
                while bytes.len()-end<length {let mut part=[0;4096];let n=socket.read(&mut part).unwrap();assert!(n>0);bytes.extend_from_slice(&part[..n]);}
                let size:usize=chunks.iter().map(String::len).sum();
                write!(socket,"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nContent-Length: {size}\r\nConnection: close\r\n\r\n").unwrap();
                for (index,chunk) in chunks.iter().enumerate() {
                    if index>0 {std::thread::sleep(if silent {Duration::from_millis(1300)} else {Duration::from_millis(350)});}
                    if socket.write_all(chunk.as_bytes()).is_err() {break;}
                    let _=socket.flush();
                }
            });
            let mut provider=HttpProvider::new(1);provider.anthropic_key=Some("synthetic-http-key".into());
            let started=Instant::now();
            let result=provider.complete_anthropic_api(&registered_request(),&endpoint);
            let elapsed=started.elapsed();
            peer.join().unwrap();
            if silent {assert!(result.is_err(),"silent stream unexpectedly completed");}
            else {
                assert!(matches!(result,Ok(Outcome::Completed(_))),"flowing stream failed");
                assert!(elapsed>Duration::from_secs(1),"test did not exceed the old whole-call limit");
            }
        }
    }
    #[test]
    fn unsupported_anthropic_reasoning_is_rejected_before_auth_and_reservation() {
        for unsupported in [json!({"effort":"low","summary":"auto"}),json!({"effort":"HIGH!"})] {
            let tree=Tree::new();
            let mut policy=policy("claude-fixture","low",None,2,10000,10).unwrap();
            if unsupported.get("summary").is_some() { policy["reasoning_summary"]=json!("auto"); }
            else { grant_efforts(&mut policy,json!(["none"])).unwrap(); }
            let mut broker=Broker::new(Store::open(&tree.0.join("run")).unwrap(),tree.0.join("auth"),
                policy,HttpProvider::new(5)).unwrap();
            let mut body=registered_request();body["reasoning"]=unsupported;
            assert_eq!(broker.complete(body).unwrap()["error"]["kind"],"policy");
            assert_eq!(broker.budget()["requests"],0);
            assert_eq!(serde_json::from_slice::<Value>(&fs::read(tree.0.join("run/budget.json")).unwrap()).unwrap()["requests"],0);
            assert!(broker.run.load("request-1.json").unwrap().is_none());
            assert_eq!(fs::read_dir(tree.0.join("auth")).unwrap().count(),0);
        }
    }
    #[test]
    fn native_history_prefix_and_provider_guards_apply_before_auth_or_reservation() {
        let (mut body,outcome,_)=super::super::anthropic::history::fixture();
        let Outcome::Completed(done)=outcome else {panic!()};
        body["input"].as_array_mut().unwrap().extend(done["output"].as_array().unwrap().iter().cloned());
        let tree=Tree::new();
        let selected=policy("claude-fixture","low",None,2,10000,10).unwrap();
        let mut broker=Broker::new(Store::open(&tree.0.join("run")).unwrap(),tree.0.join("auth"),selected,HttpProvider::new(5)).unwrap();
        let mut changed=body.clone();changed["input"][0]["content"]=json!("edited prefix");
        assert_eq!(broker.complete(changed).unwrap()["error"]["kind"],"policy");
        assert_eq!(fs::read_dir(tree.0.join("auth")).unwrap().count(),0);
        assert_eq!(broker.complete(body).unwrap()["error"]["kind"],"auth");
        assert_eq!(broker.budget()["requests"],0,"no Claude-command fallback");
        let response=json!({"output":[
            {"type":"reasoning","_hrns_anthropic_block":{"block":{"thinking":"synthetic-"}}},
            {"type":"reasoning","_hrns_anthropic_block":{"block":{"thinking":"secret-canary"}}}]});
        assert!(reflected_credential(&response,&["synthetic-secret-canary".into()]));
    }
    #[test]
    fn default_effort_policy_accepts_a_request_without_reasoning() {
        let tree=Tree::new();
        let selected=policy("fixture","default",None,2,10000,10).unwrap();
        let broker=Broker::new(Store::open(&tree.0.join("run")).unwrap(),tree.0.join("auth"),selected,HttpProvider::new(5)).unwrap();
        let mut body=request();
        body.as_object_mut().unwrap().remove("reasoning");
        assert!(broker.validate(&body).is_ok());
        body["reasoning"]=json!({"effort":"low"});
        assert!(broker.validate(&body).is_err());
    }
    #[test]
    fn native_policy_accepts_eighteen_hundred_second_timeout_but_no_more() {
        assert!(policy("fixture","high",None,1,10000,1800).is_ok());
        assert!(policy("fixture","high",None,1,10000,1801).is_err());
    }
    #[test]
    #[cfg(feature = "evaluation-compat")]
    fn explicit_profile_receipts_and_message_only_output_keep_native_budget() {
        let tree = Tree::new();
        let normal = json!({"status":"completed","output":[{"type":"message","content":[{"type":"output_text","text":"observed"}]}],"usage":{"total_tokens":5}});
        let violation = json!({"status":"completed","output":[{"type":"function_call","name":"hrns_eval_exec","arguments":"{}"}],"usage":{"total_tokens":9}});
        let (mut broker, calls) = fixture(
            &tree,
            2,
            vec![
                Outcome::Completed(violation),
                Outcome::Completed(normal.clone()),
            ],
        );
        crate::controller::profiles::select(&mut broker.policy, crate::controller::profiles::MCP)
            .unwrap();
        broker.usage["policy"] = broker.policy.clone();
        let mut body = request();
        body.as_object_mut().unwrap().remove("max_output_tokens");
        body["tool_choice"] = json!("none");
        assert_eq!(
            broker.complete(body.clone()).unwrap()["error"]["kind"],
            "transport"
        );
        assert_eq!(broker.budget()["requests"], 1);
        assert_eq!(broker.budget()["tokens"], 9);
        assert!(broker.run.load("completion-1.json").unwrap().is_none());
        assert_eq!(
            broker.run.load("request-1.json").unwrap().unwrap()["request_profile"],
            crate::controller::profiles::MCP
        );
        assert_eq!(broker.complete(body).unwrap(), normal);
        assert_eq!(calls.get(), 2);
        assert_eq!(broker.budget()["tokens"], 14);
    }

    #[test]
    fn completion_model_metadata_matches_python_receipt_states_without_copying_unknown_values() {
        let matched = completion_model_observation("fixture", &json!({"model":"fixture"}));
        assert_eq!(matched["matches_requested_model"], true);
        assert_eq!(matched["reported_model"], "fixture");
        let different =
            completion_model_observation("fixture", &json!({"model":"private-upstream-value"}));
        assert_eq!(different["matches_requested_model"], false);
        assert_eq!(different["reported_model_state"], "different");
        assert!(different["reported_model"].is_null());
        assert!(!different.to_string().contains("private-upstream-value"));
        for result in [
            json!({}),
            json!({"model":null}),
            json!({"model":""}),
            json!({"model":true}),
            json!({"model":[]}),
            json!({"model":"x".repeat(257)}),
        ] {
            let value = completion_model_observation("fixture", &result);
            assert!(value["matches_requested_model"].is_null());
            assert!(value["reported_model"].is_null());
        }
    }

    #[test]
    fn granted_efforts_share_one_budget_and_record_the_actual_request() {
        let tree=Tree::new();
        let (mut broker,calls)=fixture(&tree,3,vec![completed(3),completed(4),completed(5)]);
        let mut body=request();body["reasoning"]["effort"]=json!("high");
        assert_eq!(broker.validate(&body).unwrap_err().to_string(),"reasoning differs");
        assert_eq!(calls.get(),0);
        grant_efforts(&mut broker.policy,json!(["high"])).unwrap();
        broker.usage["policy"]=broker.policy.clone();
        body["reasoning"]["effort"]=json!("medium");assert!(broker.validate(&body).is_err());
        for (index,effort) in ["low","high","low"].into_iter().enumerate() {
            body["reasoning"]=json!({"effort":effort,"summary":"detailed"});
            assert!(broker.validate(&body).is_err());
            body["reasoning"]=json!({"effort":effort});
            assert_eq!(broker.complete(body.clone()).unwrap()["status"],"completed");
            let receipt=broker.run.load(&format!("request-{}.json",index+1)).unwrap().unwrap();
            assert_eq!(receipt["effort"],effort);
        }
        assert_eq!(broker.budget()["tokens"],12);assert_eq!(calls.get(),3);
        assert!(broker.complete(request()).unwrap().get("error").is_some());
        assert_eq!(calls.get(),3);
    }

    #[test]
    fn effort_grants_are_bounded_atomic_and_empty_grants_preserve_default_identity() {
        let mut selected=policy("fixture","low",None,3,10000,10).unwrap();
        let original=selected.clone();grant_efforts(&mut selected,json!([])).unwrap();assert_eq!(selected,original);
        for bad in [json!(null),json!([3]),json!([""]),json!(["bad effort"]),json!(["high\n"]),json!(["x".repeat(129)]),json!(vec!["high";9])] {
            assert!(grant_efforts(&mut selected,bad).is_err());assert_eq!(selected,original);
        }
        grant_efforts(&mut selected,json!(["high"])).unwrap();
        assert!(crate::controller::profiles::select(&mut selected,crate::controller::profiles::NATIVE).is_err());
    }

    #[test]
    fn selected_models_share_budget_and_record_actual_route() {
        let tree = Tree::new();
        let (mut broker, calls) = fixture(&tree, 2, vec![completed(3), completed(4)]);
        grant_models(&mut broker.policy, json!(["cheap", "strong"])).unwrap();
        // Fixture setup precedes any durable budget. Keep its policy receipt aligned.
        broker.usage["policy"] = broker.policy.clone();
        let mut body = request();
        body["model"] = json!("ungranted");
        assert_eq!(broker.validate(&body).unwrap_err().to_string(),"model differs");
        assert_eq!(calls.get(), 0);
        for (index, model) in ["cheap", "strong"].into_iter().enumerate() {
            body["model"] = json!(model);
            assert_eq!(
                broker.complete(body.clone()).unwrap()["status"],
                "completed"
            );
            let receipt = broker
                .run
                .load(&format!("request-{}.json", index + 1))
                .unwrap()
                .unwrap();
            assert_eq!(receipt["model"], model);
            let completion = broker
                .run
                .load(&format!("completion-{}.json", index + 1))
                .unwrap()
                .unwrap();
            assert_eq!(completion["model_observation"]["requested_model"], model);
        }
        assert_eq!(broker.budget()["tokens"], 7);
        assert!(broker.complete(request()).unwrap().get("error").is_some());
        assert_eq!(calls.get(), 2);
        for bad in [
            json!(null),
            json!([3]),
            json!([""]),
            json!(["bad model"]),
            json!(vec!["m"; 9]),
        ] {
            assert!(grant_models(&mut broker.policy, bad).is_err());
        }
    }

    #[test]
    fn completed_model_receipts_are_durable_and_failures_do_not_masquerade_as_completion() {
        let tree = Tree::new();
        let (mut broker, _) = fixture(
            &tree,
            4,
            vec![
                Outcome::Completed(
                    json!({"status":"completed","model":"fixture","output":[],"usage":{"total_tokens":3}}),
                ),
                completed(4),
                Outcome::Failed {
                    status: 500,
                    body: json!({}),
                    parsed: true,
                },
                Outcome::Completed(
                    json!({"status":"completed","model":"synthetic-secret-canary","output":[],"usage":{"total_tokens":5}}),
                ),
            ],
        );
        assert_eq!(broker.complete(request()).unwrap()["status"], "completed");
        let first=broker.run.load("completion-1.json").unwrap().unwrap();
        assert_eq!(first["request_number"], 1);
        assert_eq!(first["model_observation"]["matches_requested_model"], true);
        assert_eq!(broker.complete(request()).unwrap()["status"], "completed");
        let second=broker.run.load("completion-2.json").unwrap().unwrap();
        assert_eq!(
            second["model_observation"]["reported_model_state"],
            "missing"
        );
        assert!(broker.complete(request()).unwrap().get("error").is_some());
        assert!(broker.run.load("completion-3.json").unwrap().is_none());
        assert!(broker.complete(request()).unwrap().get("error").is_some());
        assert!(broker.run.load("completion-4.json").unwrap().is_none());
        assert_eq!(broker.budget()["requests"], 4);
    }

    #[test]
    fn attempted_route_receipts_follow_secret_checks_and_do_not_claim_completion() {
        let tree = Tree::new();
        let (mut broker, calls) = fixture(
            &tree,
            3,
            vec![
                completed(3),
                Outcome::Failed {
                    status: 500,
                    body: json!({}),
                    parsed: true,
                },
            ],
        );
        let mut protected = request();
        protected["input"][0]["content"] = json!("synthetic-secret-canary");
        assert!(broker.complete(protected).unwrap().get("error").is_some());
        assert_eq!(calls.get(), 0);
        assert!(broker.run.load("request-1.json").unwrap().is_none());
        let mut body = request();
        body["input"][0]["content"] = json!("PRIVATE_INPUT_NOT_TO_PERSIST_日本語");
        assert_eq!(
            broker.complete(body.clone()).unwrap()["status"],
            "completed"
        );
        let receipt=broker.run.load("request-2.json").unwrap().unwrap();
        assert_eq!(receipt["request_number"], 2);
        assert_eq!(receipt["request_stage"], "provider_attempt");
        assert_eq!(receipt["endpoint"], ENDPOINT);
        assert_eq!(receipt["model"], "fixture");
        assert_eq!(receipt["effort"], "low");
        assert!(receipt["text_verbosity"].is_null());
        assert_eq!(receipt["request_profile"], "hrns-strict-v1");
        assert_eq!(receipt["payload_encoding"], "serde_json_compact_v1");
        let digest = aws_lc_rs::digest::digest(
            &aws_lc_rs::digest::SHA256,
            &serde_json::to_vec(&body).unwrap(),
        );
        let expected: String = digest
            .as_ref()
            .iter()
            .map(|byte| format!("{byte:02x}"))
            .collect();
        assert_eq!(receipt["serialized_payload_sha256"], expected);
        assert!(!receipt.to_string().contains("PRIVATE_INPUT"));
        assert!(broker.complete(request()).unwrap().get("error").is_some());
        assert!(broker.run.load("request-3.json").unwrap().is_some());
        assert!(broker.run.load("completion-3.json").unwrap().is_none());
        assert_eq!(calls.get(), 2);
    }

    #[test]
    fn invalid_policy_and_hosted_tools_never_spend_or_call_upstream() {
        let tree = Tree::new();
        let (mut broker, calls) = fixture(&tree, 2, vec![]);
        for change in [
            json!({"model":"other"}),
            json!({"tools":[{"type":"web_search"}]}),
            json!({"max_output_tokens":10}),
            json!({"max_output_tokens":null}),
            json!({"max_output_tokens":32769}),
            json!({"input":[{"role":"user","tools":[]}]}),
            json!({"text":{"verbosity":"low"}}),
        ] {
            let mut body = request();
            for (key, value) in change.as_object().unwrap() {
                body[key] = value.clone();
            }
            assert_eq!(
                broker
                    .complete(body)
                    .unwrap()
                    .pointer("/error/kind")
                    .unwrap(),
                "policy"
            );
        }
        let mut missing = request();
        missing.as_object_mut().unwrap().remove("max_output_tokens");
        assert_eq!(broker.complete(missing).unwrap()["error"]["kind"], "policy");
        assert_eq!(calls.get(), 0);
        let mut limited=request();
        limited["max_output_tokens"]=json!(32_768);
        assert!(broker.validate(&limited).is_ok());
        broker.policy["max_output_tokens"]=json!(8192);
        assert!(broker.validate(&limited).is_err());
        limited["max_output_tokens"]=json!(8192);
        assert!(broker.validate(&limited).is_ok());
        assert_eq!(broker.budget()["requests"], 0);
        assert_eq!(serde_json::from_slice::<Value>(&fs::read(tree.0.join("run/budget.json")).unwrap()).unwrap()["requests"],0);
        assert!(broker.run.load("request-1.json").unwrap().is_none());
    }
    #[test]
    fn original_zero_use_grant_is_durable_before_any_auth_or_admission() {
        let tree=Tree::new();let (broker,calls)=fixture(&tree,2,vec![]);
        let raw=fs::read(tree.0.join("run/budget.json")).unwrap();
        let value:Value=serde_json::from_slice(&raw).unwrap();
        assert_eq!(value,*broker.budget());assert_eq!(value["requests"],0);
        assert_eq!(value["tokens"],0);assert_eq!(value["estimated"],false);assert_eq!(calls.get(),0);
        assert!(broker.run.load("request-1.json").unwrap().is_none());drop(broker);
        let (restarted,calls)=fixture(&tree,2,vec![]);
        assert_eq!(fs::read(tree.0.join("run/budget.json")).unwrap(),raw);
        assert_eq!(restarted.budget(),&value);assert_eq!(calls.get(),0);
    }
    #[test]
    fn usage_is_committed_and_restart_cannot_reset_or_change_the_budget() {
        let tree = Tree::new();
        let (mut broker, calls) = fixture(&tree, 1, vec![completed(17)]);
        assert_eq!(broker.budget()["halted"],false,"new grants must publish explicit closure state");
        let result = broker.complete(request()).unwrap();
        assert_eq!(result["status"], "completed");
        assert_eq!(calls.get(), 1);
        let saved: Value =
            serde_json::from_slice(&fs::read(tree.0.join("run/budget.json")).unwrap()).unwrap();
        assert_eq!(saved["tokens"], 17);
        assert_eq!(saved["estimated"], false);
        assert_eq!(saved["halted"], false,"known soft settlement must retain explicit closure state");
        drop(broker);
        let (mut restarted, calls) = fixture(&tree, 1, vec![completed(1)]);
        assert_eq!(
            restarted
                .complete(request())
                .unwrap()
                .pointer("/error/kind")
                .unwrap(),
            "budget"
        );
        assert_eq!(calls.get(), 0);
        drop(restarted);
        let run = Store::open(&tree.0.join("run")).unwrap();
        let changed = policy("other", "low", None, 1, 10000, 10).unwrap();
        let mock = Mock {
            calls: Rc::new(Cell::new(0)),
            results: VecDeque::new(),
            rotate: false,
        };
        assert!(Broker::new(run, tree.0.join("auth"), changed, mock).is_err());
    }
    #[test]
    fn fan_plan_route_uses_stored_sign_in_on_the_codex_endpoint() {
        use std::io::Write;
        let tree = Tree::new();
        let auth = Store::open(&tree.0.join("auth")).unwrap();
        let far = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_secs_f64() + 3600.;
        auth.save("account.json", &json!({"issuer":crate::controller::identity::ISSUER,"subject":"s",
            "client_id":crate::controller::oauth::CODEX_CLIENT,"refresh_token":"synthetic-refresh",
            "access_token":"synthetic-access","scopes":["openid","offline_access"],"expires_at":far,
            "chatgpt_account_id":"acct"})).unwrap();
        drop(auth);
        let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        *TEST_CODEX_ENDPOINT.lock().unwrap() = Some(format!("http://{}/codex", listener.local_addr().unwrap()));
        let seen = std::thread::spawn(move || {
            let (mut stream, _) = listener.accept().unwrap();
            let mut request = Vec::new();
            let mut buffer = [0u8; 8192];
            while !String::from_utf8_lossy(&request).contains("\"max_tokens_seen\"") {
                let n = stream.read(&mut buffer).unwrap();
                if n == 0 { break; }
                request.extend_from_slice(&buffer[..n]);
                let text = String::from_utf8_lossy(&request);
                if let Some((head, body)) = text.split_once("\r\n\r\n") {
                    let length = head.lines().find_map(|l| l.to_ascii_lowercase().strip_prefix("content-length: ").map(|v| v.trim().parse::<usize>().unwrap()));
                    if length.is_some_and(|length| body.len() >= length) { break; }
                }
            }
            let events = [json!({"type":"response.output_item.done","output_index":0,"item":{"type":"message","role":"assistant","content":[{"type":"output_text","text":"summary"}]}}),
                json!({"type":"response.completed","response":{"status":"completed","output":[],"usage":{"total_tokens":9}}})];
            let body: String = events.iter().map(|e| format!("data: {e}\n\n")).collect();
            write!(stream, "HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}", body.len()).unwrap();
            String::from_utf8_lossy(&request).into_owned()
        });
        let body = json!({"model":"gpt-x","input":[{"role":"developer","content":"rule"},{"role":"user","content":"page"}],"max_output_tokens":100});
        let Outcome::Completed(done) = plan_complete(&tree.0.join("auth"), &body, 10).unwrap() else { panic!("completion expected") };
        *TEST_CODEX_ENDPOINT.lock().unwrap() = None;
        assert_eq!(done.pointer("/usage/total_tokens").and_then(Value::as_u64), Some(9));
        let request = seen.join().unwrap();
        let lower = request.to_ascii_lowercase();
        assert!(lower.contains("authorization: bearer synthetic-access") && lower.contains("chatgpt-account-id: acct"));
        assert!(request.contains("\"instructions\":\"rule\"") && request.contains("\"stream\":true") && !request.contains("max_output_tokens"));
        // A paused plan refuses before any request.
        Store::open(&tree.0.join("auth")).unwrap().save("inference-pause.json", &json!({"paused":true})).unwrap();
        assert!(plan_complete(&tree.0.join("auth"), &body, 10).is_err());
    }
    #[test]
    fn responses_route_sends_the_cache_key_as_session_affinity_headers() {
        let body = json!({"prompt_cache_key":"0f3a9c2e1b7d4a6f8e5c3b1a9d7f5e3c"});
        assert_eq!(affinity_headers(&body), vec![("session_id", "0f3a9c2e1b7d4a6f8e5c3b1a9d7f5e3c".to_owned()),
            ("x-session-affinity", "0f3a9c2e1b7d4a6f8e5c3b1a9d7f5e3c".to_owned())]);
        for bad in [json!({}), json!({"prompt_cache_key":""}), json!({"prompt_cache_key":"a b"}),
            json!({"prompt_cache_key":"x\r\nInjected: 1"}), json!({"prompt_cache_key":"k".repeat(65)})] {
            assert!(affinity_headers(&bad).is_empty(), "{bad}");
        }
    }
    #[test]
    fn codex_route_moves_leading_instructions_and_drops_output_limit() {
        let body = json!({"model":"m","max_output_tokens":10,"prompt_cache_key":"k",
            "input":[{"role":"developer","content":"rules"},{"role":"user","content":"go"}]});
        let sent = codex_body(&body);
        assert_eq!(sent["instructions"], "rules");
        assert_eq!(sent["input"], json!([{"role":"user","content":"go"}]));
        assert!(sent.get("max_output_tokens").is_none());
        assert_eq!(sent["prompt_cache_key"], "k");
    }

    #[test]
    fn streamed_provider_failure_is_transient_but_terminal_codes_stay_final() {
        let streamed = classify(200, &json!({"error":{"code":"server_error","message":"x"}}));
        assert_eq!(streamed.pointer("/error/kind").unwrap(), "transient");
        assert_eq!(streamed.pointer("/error/retryable").unwrap(), true);
        let terminal = classify(200, &json!({"error":{"code":"subscription_sharing_invalid_user"}}));
        assert_eq!(terminal.pointer("/error/retryable").unwrap(), false);
        let unreadable = classify(502, &Value::Null);
        assert_eq!(unreadable.pointer("/error/retryable").unwrap(), true);
        assert_eq!(classify(401, &Value::Null).pointer("/error/retryable").unwrap(), false);
        let bad_request = classify(400, &json!({"error":{"code":"invalid_request_error"}}));
        assert_eq!(bad_request.pointer("/error/retryable").unwrap(), false);
        // A window overflow reaches the worker as a context failure so it compacts once.
        for status in [200, 400] {
            let overflow = classify(status, &json!({"error":{"code":"context_length_exceeded","type":"invalid_request_error"}}));
            assert_eq!(overflow.pointer("/error/kind").unwrap(), "context", "{status}");
            assert_eq!(overflow.pointer("/error/retryable").unwrap(), false);
            assert!(overflow.pointer("/error/reason_code").is_none());
        }
    }

    #[test]
    fn invalid_request_names_only_known_parameters_in_the_client_error() {
        for parameter in ["prompt_cache_options", "prompt_cache_breakpoint", "model", "secret-canary"] {
            let body = json!({"error":{"type":"invalid_request_error", "param":parameter,
                "message":"private upstream text"}});
            let result = classify(400, &body);
            let message = result["error"]["message"].as_str().unwrap();
            assert_eq!(message.contains(parameter), parameter != "secret-canary");
            assert!(!message.contains("private upstream text"));
            assert_eq!(result["error"]["retryable"], false);
        }
    }

    #[test]
    fn explicit_invalid_requests_are_final_even_in_successful_http_streams() {
        for status in [200, 400, 429, 500] {
            for body in [json!({"error":{"type":"invalid_request_error","message":"private-canary"}}),
                json!({"error":{"code":"invalid_request_error","message":"private-canary"}})] {
                let result = classify(status, &body);
                assert_eq!(result["error"]["retryable"], false);
                assert_eq!(result["error"]["kind"], "http");
                assert!(result["error"]["message"].as_str().unwrap().contains("request as invalid"));
                assert!(!result.to_string().contains("private-canary"));
            }
        }
        for kind in [Value::Null, json!(7), json!("private-canary"), json!("INVALID_REQUEST_ERROR")] {
            assert_eq!(classify(200, &json!({"error":{"type":kind}}))["error"]["retryable"], true);
        }
        let transient = classify(200, &json!({"error":{"type":"invalid_request_error",
            "code":"subscription_sharing_usage_unavailable"}}));
        assert_eq!(transient["error"]["retryable"], true);
        let terminal = classify(429, &json!({"error":{"type":"invalid_request_error",
            "code":"subscription_sharing_invalid_user"}}));
        assert_eq!(terminal["error"]["retryable"], false);
        assert_eq!(classify(200, &json!({"error":{"type":"invalid_request_error","code":LIMIT_CODE}})), paused());
    }

    #[test]
    fn claude_command_error_without_status_stops_and_keeps_unknown_usage_reserved() {
        let tree = Tree::new();
        let (mut broker, calls) = fixture(&tree, 2, vec![Outcome::ClaudeCommandFailed]);
        let result = broker.complete(request()).unwrap();
        assert_eq!(result["error"]["retryable"], false);
        assert_eq!(result["error"]["kind"], "claude_command");
        assert_eq!(calls.get(), 1);
        assert_eq!(broker.budget()["estimated"], true);
        let receipt = broker.run.load("provider-error-1.json").unwrap().unwrap();
        assert_eq!(receipt["kind"], "claude_command");
        assert!(receipt.get("http_status").is_none());
    }

    #[test]
    fn streamed_invalid_request_keeps_unknown_usage_without_pausing_the_account() {
        let tree = Tree::new();
        let (mut broker, calls) = fixture(&tree, 2, vec![Outcome::Failed {
            status:200, body:json!({"error":{"type":"invalid_request_error","message":"synthetic-secret-canary"}}), parsed:true,
        }]);
        let result = broker.complete(request()).unwrap();
        assert_eq!(result["error"]["retryable"], false);
        assert_eq!(result["error"]["reason_code"], "provider_invalid_request");
        assert!(result["error"].get("code").is_none());
        assert_eq!(calls.get(), 1);
        assert_eq!(broker.budget()["estimated"], true);
        assert_eq!(broker.budget()["requests"], 1);
        assert_eq!(broker.budget()["halted"], false);
        let receipt = broker.run.load("provider-error-1.json").unwrap().unwrap();
        assert_eq!(receipt["http_status"], 200);
        assert_eq!(receipt["recognized_type"], "invalid_request_error");
        assert_eq!(receipt["kind"], "http");
        assert!(!receipt.to_string().contains("synthetic-secret-canary"));
        assert!(!result.to_string().contains("synthetic-secret-canary"));
        assert!(Store::open(&tree.0.join("auth")).unwrap().load("inference-pause.json").unwrap().is_none());
        assert!(broker.run.load("settlement-1.json").unwrap().is_none());
    }

    #[test]
    fn usage_pause_is_durable_and_error_text_is_not_reflected() {
        let tree = Tree::new();
        let failure = Outcome::Failed {
            status: 200,
            body: json!({"error":{"kind":"fake","code":LIMIT_CODE,"message":"synthetic-secret-canary"}}),
            parsed: true,
        };
        let (mut broker, calls) = fixture(&tree, 3, vec![failure]);
        let result = broker.complete(request()).unwrap();
        assert_eq!(result.pointer("/error/kind").unwrap(), "usage_limit");
        assert!(!result.to_string().contains("synthetic-secret-canary"));
        assert_eq!(
            broker
                .complete(request())
                .unwrap()
                .pointer("/error/kind")
                .unwrap(),
            "usage_limit"
        );
        assert_eq!(calls.get(), 1);
        let auth = Store::open(&tree.0.join("auth")).unwrap();
        assert_eq!(
            auth.load("inference-pause.json").unwrap().unwrap()["paused"],
            true
        );
        for path in [
            tree.0.join("run/budget.json"),
            tree.0.join("run/provider-error.json"),
        ] {
            assert!(
                !fs::read_to_string(path)
                    .unwrap()
                    .contains("synthetic-secret-canary")
            );
        }
    }
    #[test]
    fn interrupted_upstream_keeps_reservation_and_unknown_usage_is_estimated() {
        let tree = Tree::new();
        let (mut broker, _) = fixture(&tree, 2, vec![]);
        assert_eq!(
            broker
                .complete(request())
                .unwrap()
                .pointer("/error/kind")
                .unwrap(),
            "transport"
        );
        let reserved = broker.budget()["tokens"].as_u64().unwrap();
        assert!(reserved > 0);
        assert_eq!(broker.budget()["estimated"], true);
        broker.provider.results.push_back(Outcome::Completed(
            json!({"status":"completed","output":[]}),
        ));
        assert_eq!(broker.complete(request()).unwrap()["status"], "completed");
        assert!(broker.budget()["tokens"].as_u64().unwrap() > reserved);
        assert_eq!(broker.budget()["estimated"], true);
    }

    #[test]
    fn http_diagnostic_labels_are_literal_only_and_do_not_change_failure_policy() {
        let tree = Tree::new();
        let body = json!({"error":{"type":"invalid_request_error", "param":"prompt_cache_breakpoint",
            "message":"synthetic-secret-canary", "code":"synthetic-secret-canary"}});
        let expected = classify(400, &body);
        let (mut broker, calls) = fixture(&tree, 1, vec![Outcome::Failed { status:400, body, parsed:true }]);
        assert_eq!(broker.complete(request()).unwrap(), expected);
        assert_eq!(calls.get(), 1);
        let receipt=broker.run.load("provider-error-1.json").unwrap().unwrap();
        assert_eq!(receipt["recognized_type"], "invalid_request_error");
        assert_eq!(receipt["recognized_parameter"], "prompt_cache_breakpoint");
        assert!(!receipt.to_string().contains("synthetic-secret-canary"));
        assert_eq!(broker.budget()["estimated"], true);
    }

    #[test]
    fn http_diagnostic_labels_discard_untrusted_text_paths_and_non_strings() {
        for value in [json!(null),json!(7),json!({"secret":"synthetic-secret-canary"}),
            json!("synthetic-secret-canary"),json!("input[0].synthetic-secret-canary"),
            json!("prompt_cache_breakpoint synthetic-secret-canary"),json!("INPUT"),json!("x".repeat(65536))] {
            let labels=http_error_labels(&json!({"error":{"param":value,"type":value}}));
            assert_eq!(labels,json!({"recognized_type":null,"recognized_parameter":null}));
        }
        assert_eq!(http_error_labels(&Value::Null),json!({"recognized_type":null,"recognized_parameter":null}));
        assert_eq!(reported_identifiers(&json!({"error":{"code":"some_new_code","type":"invalid_request_error","param":"tools[0].type","message":"secret text"}})),
            json!({"code":"some_new_code","type":"invalid_request_error","param":"tools[0].type"}));
        assert_eq!(reported_identifiers(&json!({"error":{"code":"Has Spaces sk-abc","type":"x".repeat(65),"param":7}})),
            json!({"code":null,"type":null,"param":null}));
    }

    #[test]
    fn multiple_provider_failures_keep_distinct_credential_free_receipts() {
        let tree = Tree::new();
        let (mut broker, calls) = fixture(&tree, 3, vec![
            Outcome::Failed {status: 500, body: json!({}), parsed: true},
            Outcome::Failed {status: 429, body: json!({}), parsed: true},
        ]);
        assert!(broker.complete(request()).unwrap().get("error").is_some());
        assert!(broker.complete(request()).unwrap().get("error").is_some());
        assert_eq!(calls.get(), 2);
        let first=broker.run.load("provider-error-1.json").unwrap().unwrap();
        let second=broker.run.load("provider-error-2.json").unwrap().unwrap();
        let latest:Value=serde_json::from_slice(&fs::read(tree.0.join("run/provider-error.json")).unwrap()).unwrap();
        assert_eq!(first["request_number"],1);
        assert_eq!(first["http_status"],500);
        assert_eq!(second["request_number"],2);
        assert_eq!(second["http_status"],429);
        assert_eq!(latest,second);
        for value in [first,second,latest] {
            assert!(!value.to_string().contains("synthetic-secret-canary"));
        }
    }

    #[test]
    fn repeated_stream_failures_do_not_overwrite_prior_request_detail() {
        let tree=Tree::new();
        let (mut broker,calls)=fixture(&tree,3,vec![]);
        for number in 1..=2 {
            assert_eq!(broker.complete(request()).unwrap()["error"]["kind"],"transport");
            let receipt=broker.run.load(&format!("provider-error-{number}.json")).unwrap().unwrap();
            assert_eq!(receipt["request_number"],number);
            assert_eq!(receipt["kind"],"transport");
            assert!(!receipt.to_string().contains("synthetic-secret-canary"));
        }
        assert_eq!(calls.get(),2);
        assert!(broker.run.load("provider-error-1.json").unwrap().is_some());
        assert!(broker.run.load("provider-error-2.json").unwrap().is_some());
    }

    #[cfg(feature = "full")]
    #[test]
    fn desktop_deadline_only_shortens_one_provider_call() {
        use std::time::Instant;
        let mut provider = HttpProvider::with_agent(10, 5, super::super::idle_transport::agent(10));
        provider.desktop_deadline(Instant::now() + Duration::from_secs(30));
        assert_eq!(provider.remaining().unwrap(), Duration::from_secs(5));
        provider.desktop_deadline(Instant::now() + Duration::from_millis(500));
        assert!(provider.remaining().unwrap() <= Duration::from_millis(500));
        provider.desktop_deadline(Instant::now() - Duration::from_secs(1));
        assert!(provider.post(ENDPOINT).is_err());
    }

    #[test]
    fn provider_timeout_is_distinct_from_other_stream_failure() {
        let expired = crate::err!("timeout expired");
        assert_eq!(Ledger::transport_failure(expired.as_ref()).0,"timeout");
        let io = std::io::Error::new(std::io::ErrorKind::TimedOut,"fixture");
        assert_eq!(Ledger::transport_failure(&io).0,"timeout");
        let broken = crate::err!("stream ended before completed event");
        assert_eq!(Ledger::transport_failure(broken.as_ref()).0,"transport");
    }

    #[test]
    fn incomplete_output_is_not_delivered_and_measured_usage_is_kept() {
        let tree = Tree::new();
        let (mut broker, calls) = fixture(&tree, 2, vec![Outcome::Incomplete {
            output_limit: true, total_tokens: Some(321),
        }]);
        let result = broker.complete(request()).unwrap();
        assert_eq!(result["error"]["kind"], "output_limit");
        assert_eq!(result["error"]["retryable"], false);
        assert_eq!(calls.get(), 1);
        assert_eq!(broker.budget()["tokens"], 321);
        assert_eq!(broker.budget()["estimated"], false);
        assert!(broker.run.load("provider-error-1.json").unwrap().is_some());
        assert!(broker.run.load("completion-1.json").unwrap().is_none());
    }

    #[test]
    fn incomplete_without_usage_keeps_reservation_uncertain() {
        let tree = Tree::new();
        let (mut broker, calls) = fixture(&tree, 1, vec![Outcome::Incomplete {
            output_limit: false, total_tokens: None,
        }]);
        assert_eq!(broker.complete(request()).unwrap()["error"]["kind"], "incomplete");
        assert_eq!(calls.get(), 1);
        assert!(broker.budget()["tokens"].as_u64().unwrap() > 0);
        assert_eq!(broker.budget()["estimated"], true);
        assert!(broker.run.load("completion-1.json").unwrap().is_none());
    }

    #[test]
    fn current_credential_is_not_forwarded_in_requests_or_completed_output() {
        let tree = Tree::new();
        let mut result = match completed(17) {
            Outcome::Completed(value) => value,
            _ => unreachable!(),
        };
        result["output"] = json!([{"type":"message","role":"assistant","content":[{"type":"output_text","text":"synthetic-secret-canary"}]}]);
        let (mut broker, calls) = fixture(&tree, 3, vec![Outcome::Completed(result)]);
        let mut body = request();
        body["input"][0]["content"] = json!("synthetic-secret-canary");
        let rejected = broker.complete(body).unwrap();
        assert_eq!(rejected.pointer("/error/kind").unwrap(), "policy");
        assert_eq!(calls.get(), 0);
        let rejected = broker.complete(request()).unwrap();
        assert_eq!(rejected.pointer("/error/kind").unwrap(), "transport");
        assert!(!rejected.to_string().contains("synthetic-secret-canary"));
        assert_eq!(calls.get(), 1);
        assert!(broker.budget()["tokens"].as_u64().unwrap() >= 17);
    }

    #[test]
    fn rotated_and_retired_credentials_are_blocked_even_when_output_is_split_or_escaped() {
        for secret in [
            "synthetic-old-access-canary",
            "synthetic-old-refresh-canary",
            "synthetic-old-id-canary",
            "synthetic-secret-canary",
            "synthetic-new-refresh-canary",
            "synthetic-new-id-canary",
        ] {
            for shape in ["literal", "split", "arguments"] {
                let tree = Tree::new();
                Store::open(&tree.0.join("auth")).unwrap().save("account.json", &json!({
                    "access_token":"synthetic-old-access-canary","refresh_token":"synthetic-old-refresh-canary",
                    "id_token":"synthetic-old-id-canary"})).unwrap();
                let output = match shape {
                    "literal" => {
                        json!([{"type":"message","role":"assistant","content":[{"type":"output_text","text":secret}]}])
                    }
                    "split" => json!([
                        {"type":"message","role":"assistant","content":[{"type":"output_text","text":&secret[..10]}]},
                        {"type":"message","role":"assistant","content":[{"type":"refusal","refusal":&secret[10..]}]}
                    ]),
                    _ => {
                        let escaped = secret
                            .chars()
                            .map(|c| format!("\\u{:04x}", c as u32))
                            .collect::<String>();
                        json!([{"type":"function_call","name":"write","arguments":format!("{{\"content\":\"{escaped}\"}}") }])
                    }
                };
                let result =
                    json!({"status":"completed","output":output,"usage":{"total_tokens":17}});
                let (mut broker, calls) = fixture(&tree, 1, vec![Outcome::Completed(result)]);
                broker.provider.rotate = true;
                let response = broker.complete(request()).unwrap();
                assert_eq!(
                    response.pointer("/error/kind").unwrap(),
                    "transport",
                    "{secret} {shape}"
                );
                assert!(!response.to_string().contains(secret));
                assert_eq!(calls.get(), 1);
                assert_eq!(broker.budget()["tokens"], 17);
                for file in ["budget.json", "provider-error.json"] {
                    assert!(
                        !fs::read_to_string(tree.0.join("run").join(file))
                            .unwrap()
                            .contains(secret)
                    );
                }
            }
        }
    }

    #[test]
    fn credential_guard_preserves_benign_opaque_reasoning_and_input_rejection_spends_no_upstream_call()
     {
        let tree = Tree::new();
        Store::open(&tree.0.join("auth"))
            .unwrap()
            .save(
                "account.json",
                &json!({
            "refresh_token":"synthetic-refresh-guard","id_token":"synthetic-id-guard"}),
            )
            .unwrap();
        let normal = json!({"status":"completed","output":[{"type":"reasoning","encrypted_content":"opaque-reasoning-to-preserve"}],"usage":{"total_tokens":17}});
        let (mut broker, calls) = fixture(&tree, 3, vec![Outcome::Completed(normal.clone())]);
        for secret in ["synthetic-refresh-guard", "synthetic-id-guard"] {
            let mut body = request();
            body["input"][0]["content"] = json!(secret);
            assert_eq!(
                broker
                    .complete(body)
                    .unwrap()
                    .pointer("/error/kind")
                    .unwrap(),
                "policy"
            );
        }
        assert_eq!(calls.get(), 0);
        assert_eq!(broker.complete(request()).unwrap(), normal);
        assert_eq!(calls.get(), 1);
    }
    #[test]
    fn grok_models_use_only_the_stored_xai_key() {
        let tree = Tree::new();
        let auth = Store::open(&tree.0.join("auth")).unwrap();
        auth.save("anthropic.json", &json!({"api_key":"synthetic-anthropic-route-only"})).unwrap();
        let mut provider = HttpProvider::new(1);
        // Without xai.json here or in the root store, a grok request fails; it never borrows another key.
        let root = std::env::var_os("HOME").map(|home| super::super::connections::root(std::path::Path::new(&home)));
        if !root.is_some_and(|root| root.join(super::super::xai_route::KEY_FILE).exists()) {
            assert!(provider.anthropic_key(&auth, "grok-fixture").is_err());
            assert!(provider.xai_key.is_none() && provider.anthropic_key.is_none());
        }
        auth.save(super::super::xai_route::KEY_FILE, &json!({"api_key":"not-an-xai-key"})).unwrap();
        assert!(provider.anthropic_key(&auth, "grok-fixture").is_err());
        auth.save(super::super::xai_route::KEY_FILE, &json!({"api_key":"xai-synthetic-route-only"})).unwrap();
        assert_eq!(provider.anthropic_key(&auth, "grok-fixture").unwrap().as_deref(), Some("xai-synthetic-route-only"));
        assert!(provider.anthropic_key.is_none());
        assert!(provider.anthropic_key(&auth, "gpt-fixture").unwrap().is_none());
        assert!(provider.xai_key.is_none());
        let mut secrets = Vec::new();
        remember_credentials(&auth, &mut secrets).unwrap();
        assert!(secrets.iter().any(|s| s == "xai-synthetic-route-only"));
    }
    #[test]
    fn xai_http_sends_plain_tools_and_returns_namespaced_calls() {
        use std::{io::Write, net::TcpListener};
        let listener = TcpListener::bind((std::net::Ipv4Addr::LOCALHOST,0)).unwrap();
        let endpoint = format!("http://{}/v1/responses",listener.local_addr().unwrap());
        let peer = std::thread::spawn(move || {
            let (mut socket,_) = listener.accept().unwrap();
            socket.set_read_timeout(Some(Duration::from_secs(5))).unwrap();
            let mut raw = Vec::new();
            let end = loop {
                if let Some(n) = raw.windows(4).position(|w|w==b"\r\n\r\n") { break n+4; }
                let mut chunk = [0;4096]; let n = socket.read(&mut chunk).unwrap();
                assert!(n>0 && raw.len()+n<=65536); raw.extend_from_slice(&chunk[..n]);
            };
            let headers = std::str::from_utf8(&raw[..end]).unwrap().to_ascii_lowercase();
            assert!(headers.starts_with("post /v1/responses http/1.1\r\n"));
            assert!(headers.contains("authorization: bearer xai-synthetic-http-key\r\n"));
            let length: usize = headers.lines().find_map(|line|line.strip_prefix("content-length: ")).unwrap().trim().parse().unwrap();
            while raw.len()-end<length {
                let mut chunk=[0;4096]; let n=socket.read(&mut chunk).unwrap();
                assert!(n>0); raw.extend_from_slice(&chunk[..n]);
            }
            let sent = crate::controller::json::parse(&raw[end..end+length]).unwrap();
            let call = json!({"type":"function_call","id":"fc1","call_id":"c1","name":"read","arguments":"{\"path\":\"a\"}","status":"completed"});
            let events = [json!({"type":"response.output_item.done","output_index":0,"item":call}),
                json!({"type":"response.completed","response":{"status":"completed","output":[],"usage":{"input_tokens":5,"output_tokens":2,"total_tokens":7}}})];
            let body: String = events.iter().map(|e| format!("data: {e}\n\n")).collect();
            write!(socket, "HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}", body.len()).unwrap();
            sent
        });
        let body = json!({"model":"grok-fixture","stream":true,"store":false,"prompt_cache_key":"k","include":["reasoning.encrypted_content"],
            "reasoning":{"effort":"high"},"max_output_tokens":100,"parallel_tool_calls":true,
            "tools":[{"type":"namespace","name":"hrns","description":"local","tools":[{"type":"function","name":"read","parameters":{"type":"object"}}]}],
            "input":[{"role":"developer","content":"rules"},{"role":"user","content":"go"}]});
        let mut provider = HttpProvider::new(5);
        provider.xai_key = Some("xai-synthetic-http-key".into());
        let Outcome::Completed(done) = provider.complete_xai(&body, &endpoint, &mut |_| {}).unwrap() else { panic!("completion expected") };
        let sent = peer.join().unwrap();
        assert_eq!(sent["tools"], json!([{"type":"function","name":"read","parameters":{"type":"object"}}]));
        assert_eq!((&sent["store"], &sent["stream"], &sent["parallel_tool_calls"]), (&json!(false), &json!(true), &json!(true)));
        for absent in ["prompt_cache_key", "include", "reasoning"] { assert!(sent.get(absent).is_none(), "{absent}"); }
        assert_eq!(done["output"][0]["namespace"], "hrns");
        assert_eq!(done["output"][0]["name"], "read");
        assert_eq!(done.pointer("/usage/total_tokens").and_then(Value::as_u64), Some(7));
        assert_eq!(serde_json::to_value(provider.request_layout().unwrap()).unwrap()["route"], "xai_responses");
    }
}
