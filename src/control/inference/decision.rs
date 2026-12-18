//! Decision models have a separate call allowance on the same durable token ledger.
//! No request, provider diagnostic, URL or credential is written to the run store.
use super::{Ledger, Provider, Store, contains_secret, failure};
use crate::controller::{cloudflare_credentials, openrouter_key};
use crate::error::{Context, Result};
use crate::token_usage::decision_usage;
use serde_json::{Value, json};
use std::{io::Read, path::Path, sync::Mutex};

const JEV_PATH: &str = "/api/v1/decisions";

fn workers_path(id: &str, model: &str) -> String {
    format!("/client/v4/accounts/{id}/ai/run/%40cf/cloudflare/{model}")
}

pub(crate) fn grant(policy: &mut Value, grant: Value) -> Result<()> {
    let models = grant["models"].as_array().context("decision models must be an array")?;
    if grant.as_object().is_none_or(|o| o.len() != 2)
        || !grant["max_calls"].as_u64().is_some_and(|n| n <= 256)
        || models.len() > 8
        || !models.iter().all(|v| v.as_str().and_then(crate::decision::backend).is_some())
    {
        bail!("invalid decision grant");
    }
    policy["decision"] = grant;
    Ok(())
}

enum Credentials {
    Cloudflare { id: String, token: String },
    OpenRouter(String),
}

fn credentials(auth: &Path, jev: bool) -> Result<Credentials> {
    // A selected connection has its own directory beside the shared login store.
    let shared = auth.parent().filter(|p| p.file_name().is_some_and(|n| n == "connections"))
        .and_then(Path::parent).map(|p| p.join("auth"));
    for path in std::iter::once(auth).chain(shared.as_deref()) {
        if !path.is_dir() { continue; }
        let store = Store::open(path)?;
        if jev {
            if let Some(value) = store.load("openrouter.json")? {
                return Ok(Credentials::OpenRouter(openrouter_key(&value)?.to_owned()));
            }
        } else if let Some(value) = store.load("cloudflare.json")? {
            let (id, token) = cloudflare_credentials(&value)?;
            return Ok(Credentials::Cloudflare { id: id.to_owned(), token: token.to_owned() });
        }
    }
    bail!("decision credentials unavailable")
}

fn jev_body(mut body: Value, session: &str) -> Value {
    body["model"] = json!("typesafe/jev-1.14");
    body["session_id"] = json!(session);
    if let Some(Value::Array(images)) = body.as_object_mut().unwrap().remove("images")
        && !images.is_empty()
    {
        let mut parts = match body["state"].take() {
            Value::Array(items) => items,
            state => vec![state],
        };
        parts.extend(images.into_iter().map(|url| json!({"type":"image_url","image_url":{"url":url}})));
        body["state"] = Value::Array(parts);
    }
    body
}

pub(super) fn post(request: ureq::RequestBuilder<ureq::typestate::WithBody>, token: &str, session: Option<&str>, body: &Value) -> Result<Value> {
    let mut request = request.header("Authorization", format!("Bearer {token}"));
    if let Some(session) = session { request = request.header("x-session-affinity", session); }
    send(request, body)
}

fn send(request: ureq::RequestBuilder<ureq::typestate::WithBody>, body: &Value) -> Result<Value> {
    let mut response = request.header("Content-Type", "application/json").send(serde_json::to_vec(body)?)?;
    if !response.status().is_success() {
        return Ok(failure("http", &format!("decision HTTP {}", response.status().as_u16())));
    }
    const LIMIT: usize = 256 * 1024;
    let mut bytes = Vec::new();
    response.body_mut().as_reader().take(LIMIT as u64 + 1).read_to_end(&mut bytes)?;
    crate::controller::json::parse_bounded(&bytes, LIMIT)
}

fn image_secrets(body: &Value) -> Vec<String> {
    body["images"].as_array().into_iter().flatten().filter_map(Value::as_str)
        .map(|i| i.split_once(";base64,").map_or(i, |(_, data)| data).to_owned()).collect()
}

#[cfg(feature = "http")]
fn proxy_request(base: &str, body: Value, session: &str) -> Result<(String, Value)> {
    let model = body["model"].as_str().context("missing decision model")?;
    let (path, body) = match crate::decision::backend(model) {
        Some("openrouter") => (JEV_PATH.to_owned(), jev_body(body, session)),
        Some("cloudflare") => (workers_path("dummy", model), body),
        _ => bail!("unsupported decision backend"),
    };
    Ok((format!("{}{path}", base.trim_end_matches('/')), body))
}

// Direct Full worker only. The proxy authenticates upstream. Never consult
// either the worker's chat key or a controller store for an override.
#[cfg(feature = "http")]
#[allow(dead_code)] // shared module in the standalone controller
pub(crate) fn proxy(base: &str, body: Value, session: &str, timeout: u64,
    deadline: Option<std::time::Instant>) -> Result<Value> {
    let protected = image_secrets(&body);
    let jev = body["model"] == "jev";
    let (url, body) = proxy_request(base, body, session)?;
    let agent = crate::controller::idle_transport::agent_with_total(timeout, timeout);
    let mut request = agent.post(&url);
    if let Some(end) = deadline {
        let left = end.checked_duration_since(std::time::Instant::now()).context("decision timeout")?;
        request = request.config().timeout_global(Some(left.min(std::time::Duration::from_secs(timeout)))).build();
    }
    let response = send(request, &body)
        .map_err(|_| crate::err!("decision proxy request failed"))?;
    Ok(project(response, &protected, jev))
}

fn project(mut response: Value, secrets: &[String], jev: bool) -> Value {
    let failed = response.get("success").is_some_and(|v| v != true)
        || response.get("error").is_some_and(|e| !e.is_null());
    let mut result = if jev { response } else {
        response.get_mut("result").map(Value::take).unwrap_or(response)
    };
    let mut reply = if failed || !result["error"].is_null() || !result["answers"].is_object() {
        failure("provider", if jev { "OpenRouter decision failed" } else { "Workers AI decision failed" })
    } else {
        json!({"answers":result["answers"].take()})
    };
    if let Some(usage) = result.get_mut("usage") {
        reply["usage"] = usage.take();
    }
    if contains_secret(&reply["usage"], secrets) {
        return failure("transport", "protected data in decision response");
    }
    if contains_secret(&reply["answers"], secrets) {
        let mut error = failure("transport", "protected data in decision response");
        error["usage"] = reply["usage"].take();
        return error;
    }
    reply
}

fn refused(kind: &str, message: &str) -> Value {
    let mut reply = failure(kind, message);
    reply["error"]["admitted"] = json!(false);
    reply
}

pub(crate) fn dispatch(ledger: &Mutex<Ledger>, provider: &impl Provider, mut body: Value) -> Result<Value> {
    body.as_object_mut().context("invalid decision frame")?.remove("hrns_control");
    let size = match crate::decision::validate(&mut body, true) {
        Ok(size) => size,
        Err(_) => return Ok(refused("policy", "invalid decision request or image")),
    };
    let model = body["model"].as_str().context("missing decision model")?;
    let estimate = decision_usage(&Value::Null, size).0 as u64;
    let lock = || ledger.lock().unwrap_or_else(|p| p.into_inner());
    let jev = model == "jev";
    let (credentials, session) = {
        let mut ledger = lock();
        let grant = &ledger.policy["decision"];
        if crate::decision::backend(model).is_none()
            || !grant["models"].as_array().is_some_and(|models| models.contains(&body["model"]))
        {
            return Ok(refused("policy", "decision model not granted"));
        }
        let calls = ledger.usage.get("decision_calls").map_or(Some(0), Value::as_u64)
            .context("invalid decision count")?;
        if calls >= grant["max_calls"].as_u64().unwrap_or(0) {
            return Ok(refused("budget", "decision allowance exhausted"));
        }
        let tokens = ledger.usage["tokens"].as_u64().context("invalid broker budget")?;
        if ledger.usage["halted"] == true || tokens >= ledger.policy["max_tokens"].as_u64().unwrap_or(0) {
            let mut reply = refused("budget", "broker token budget exhausted or halted");
            reply["error"]["code"] = json!("tokens");
            return Ok(reply);
        }
        let Ok(credentials) = credentials(&ledger.auth, jev) else {
            return Ok(refused("auth", if jev { "OpenRouter credentials unavailable" } else { "Cloudflare credentials unavailable" }));
        };
        let prior = ledger.usage.get("decision_tokens").map_or(Some(0), Value::as_u64)
            .context("invalid decision token accounting")?;
        let mut next = ledger.usage.clone();
        next["decision_calls"] = json!(calls + 1);
        next["decision_tokens"] = json!(prior.checked_add(estimate).context("decision budget overflow")?);
        next["tokens"] = json!(tokens.checked_add(estimate).context("token budget overflow")?);
        next["estimated"] = json!(true);
        ledger.run.save("budget.json", &next)?;
        ledger.usage = next;
        ledger.outstanding += 1;
        ledger.estimates += 1;
        (credentials, ledger.ledger_id.clone())
    };

    // Protect bare payloads before moving the images into OpenRouter state.
    let mut protected = image_secrets(&body);
    let started = std::time::Instant::now();
    let response = match credentials {
        Credentials::Cloudflare { id, token } => {
            let url = format!("https://api.cloudflare.com{}", workers_path(&id, model));
            let response = provider.workers_ai(&url, &token, &session, &body);
            protected.extend([id, token]);
            response
        }
        Credentials::OpenRouter(key) => {
            let body = jev_body(body, &session);
            let response = provider.openrouter_decision(&format!("https://openrouter.ai{JEV_PATH}"), &key, &body);
            protected.push(key);
            response
        }
    };
    let mut reply = match response {
        Ok(response) => project(response, &protected, jev),
        Err(_) => failure("transport", if jev { "OpenRouter decision failed; not retried" }
            else { "Workers AI decision failed; not retried" }),
    };
    if let Some(first) = crate::controller::idle_transport::first_byte(started) {
        if reply["usage"].is_null() {reply["usage"] = json!({});}
        if reply["usage"].is_object() {
            reply["usage"]["latency_ms"] = json!({"first_byte":first, "total":started.elapsed().as_millis()});
        }
    }
    let (used, estimated) = decision_usage(&reply, size);
    let mut ledger = lock();
    ledger.outstanding -= 1;
    for field in ["tokens", "decision_tokens"] {
        let current = ledger.usage[field].as_u64().context("invalid token accounting")?;
        ledger.usage[field] = json!(current.saturating_sub(estimate).saturating_add(used as u64));
    }
    if !estimated {
        ledger.settle_estimate();
    } else if ledger.policy.get("input_token_bound").is_some() {
        ledger.usage["halted"] = json!(true);
    }
    ledger.run.save("budget.json", &ledger.usage)?;
    Ok(reply)
}

#[cfg(test)]
#[cfg(feature = "http")]
#[test]
fn decision_proxy_preserves_paths_and_native_image_envelopes() {
    let base = "http://127.0.0.1:3456/run/";
    let image = "data:image/png;base64,AAAA";
    let mut body = json!({"model":"clef-2","state":"pick","questions":{},"images":[image]});
    let (url, sent) = proxy_request(base, body.clone(), "test").unwrap();
    assert_eq!(url, format!("{base}client/v4/accounts/dummy/ai/run/%40cf/cloudflare/clef-2"));
    assert_eq!(sent, body);
    body["model"] = json!("jev");
    let (url, sent) = proxy_request(base, body, "test").unwrap();
    assert_eq!(url, format!("{base}api/v1/decisions"));
    assert_eq!(sent, json!({"model":"typesafe/jev-1.14","session_id":"test","questions":{},
        "state":["pick",{"type":"image_url","image_url":{"url":image}}]}));
    assert!(proxy_request(base, json!({"model":"../other"}), "test").is_err());
}

#[cfg(test)]
#[test]
fn jev_text_only_keeps_the_original_state_and_omits_empty_images() {
    for state in [json!("stop"), json!({"note":"stop"}), json!(["stop", {"step":1}])] {
        let mut request = json!({"model":"jev","state":state,"questions":{},"images":[]});
        crate::decision::validate(&mut request, true).unwrap();
        assert_eq!(jev_body(request, "session"), json!({
            "model":"typesafe/jev-1.14","state":state,"session_id":"session","questions":{}
        }));
    }
}
