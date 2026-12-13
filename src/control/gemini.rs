use super::store::Store;
use crate::error::{Context, Result};
use serde_json::{Value, json};
use std::path::Path;

pub(super) fn body(request: &Value) -> Result<Value> {
    let prompt = request["prompt"]
        .as_str()
        .filter(|s| !s.trim().is_empty() && s.len() <= 32768)
        .context("invalid designer prompt")?;
    let files = request["files"]
        .as_array()
        .filter(|v| v.len() <= 16)
        .context("invalid designer files")?;
    let mut parts = vec![json!({"text":prompt})];
    let mut total = 0;
    for file in files {
        let path = file["path"]
            .as_str()
            .filter(|s| s.len() <= 4096)
            .context("invalid file name")?;
        let text = file["text"]
            .as_str()
            .filter(|s| s.len() <= 65536)
            .context("invalid file content")?;
        total += text.len();
        if total > 262144 {
            bail!("designer context exceeds 256 KiB");
        }
        parts.push(json!({"text":format!("Workspace file {path}\n{text}")}));
    }
    Ok(json!({"contents":[{"role":"user","parts":parts}]}))
}

fn parse(v: &Value, model: &str, day: u64) -> Result<Value> {
    let candidate = &v["candidates"][0];
    let reason = candidate["finishReason"]
        .as_str()
        .or_else(|| v["promptFeedback"]["blockReason"].as_str())
        .context("missing Gemini completion reason")?;
    if reason != "STOP" {
        return Ok(json!({"status":"incomplete","reason":reason}));
    }
    let text: String = candidate["content"]["parts"]
        .as_array()
        .context("missing designer parts")?
        .iter()
        .filter(|p| p["thought"] != true)
        .filter_map(|p| p["text"].as_str())
        .collect();
    if text.trim().is_empty() {
        bail!("designer returned no text");
    }
    let usage = &v["usageMetadata"];
    let input = usage["promptTokenCount"]
        .as_u64()
        .context("missing input usage")?;
    let cached = usage
        .get("cachedContentTokenCount")
        .map(|n| n.as_u64().context("invalid cache usage"))
        .transpose()?
        .unwrap_or(0);
    let output = usage["candidatesTokenCount"]
        .as_u64()
        .context("missing output usage")?
        .checked_add(
            usage
                .get("thoughtsTokenCount")
                .map(|n| n.as_u64().context("invalid thought usage"))
                .transpose()?
                .unwrap_or(0),
        )
        .context("invalid output usage")?;
    let uncached = input.checked_sub(cached).context("invalid cache usage")?;
    let rate = if day < 20788 { 1.0 } else { 2.0 }; // 2026-12-01 UTC
    let cost = (model == "gemini-4-carbon").then(|| {
        rate * (uncached as f64 * 2.0 + cached as f64 * 0.10 + output as f64 * 10.0) / 1e6
    });
    Ok(
        json!({"status":"completed","text":text,"usage":{"input":input,"cached":cached,"output":output},"estimated_cost_usd":cost}),
    )
}

pub(super) fn complete(model: &str, auth: &Path, timeout: u64, body: Value) -> Result<Value> {
    #[cfg(feature = "evaluation-compat")]
    if let Some(port) = std::env::var_os("HRNS_EVAL_GEMINI_LOOPBACK_PORT") {
        let port = port
            .to_str()
            .context("invalid fixture port")?
            .parse::<u16>()?;
        return send(
            &format!("http://127.0.0.1:{port}/v1beta/models/{model}:generateContent"),
            model,
            "synthetic-fixture-key",
            timeout,
            body,
        );
    }
    fn stored(path: &Path) -> Result<Option<String>> {
        Ok(Store::open(path)?
            .load("gemini.json")?
            .and_then(|v| v["api_key"].as_str().map(String::from)))
    }
    let mut key = stored(auth)?;
    if key.is_none()
        && let Some(home) = std::env::var_os("HOME")
    {
        let root = super::connections::root(Path::new(&home));
        if auth.parent() == root.parent().map(|p| p.join("connections")).as_deref() && root.is_dir()
        {
            key = stored(&root)?;
        }
    }
    let Some(key) = key
        .or_else(|| std::env::var("GEMINI_API_KEY").ok())
        .filter(|s| !s.is_empty())
    else {
        return Ok(json!({"status":"unavailable","reason":"Gemini key missing"}));
    };
    let url =
        format!("https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent");
    send(&url, model, &key, timeout, body)
}
fn send(url: &str, model: &str, key: &str, timeout: u64, body: Value) -> Result<Value> {
    let agent = super::idle_transport::agent_with_total(timeout, timeout);
    let mut response = match agent
        .post(url)
        .header("x-goog-api-key", key)
        .header("Content-Type", "application/json")
        .send(serde_json::to_vec(&body)?)
    {
        Ok(r) => r,
        Err(ureq::Error::StatusCode(code)) => {
            return Ok(json!({"status":"http_error","code":code}));
        }
        Err(ureq::Error::Timeout(_)) => return Ok(json!({"status":"timed_out"})),
        Err(_) => return Ok(json!({"status":"failed","reason":"Gemini transport error"})),
    };
    if !response.status().is_success() {
        return Ok(json!({"status":"http_error","code":response.status().as_u16()}));
    }
    let bytes = response
        .body_mut()
        .with_config()
        .limit(524288)
        .read_to_vec()?;
    let day = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)?
        .as_secs()
        / 86400;
    let result = parse(&super::json::parse(&bytes)?, model, day)?;
    if ["text", "reason"]
        .iter()
        .any(|field| result[*field].as_str().is_some_and(|s| s.contains(key)))
    {
        bail!("designer response contained protected data");
    }
    Ok(result)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn request_accepts_exact_limits_and_drops_unrecognized_fields() {
        let file = json!({"path":"spec","text":"x".repeat(65536)});
        let mut req =
            json!({"prompt":"design","files":vec![file.clone();4],"api_key":"never-copy"});
        let encoded = body(&req).unwrap().to_string();
        assert!(!encoded.contains("never-copy"));
        assert!(encoded.contains("Workspace file spec"));
        req["files"].as_array_mut().unwrap().push(file.clone());
        assert!(body(&req).is_err());
        req["files"] = json!([{"path":"x","text":"x".repeat(65537)}]);
        assert!(body(&req).is_err());
        req["files"] = json!(vec![json!({"path":"x","text":""}); 17]);
        assert!(body(&req).is_err());
    }

    #[test]
    fn usage_prices_and_incomplete_responses() {
        let mut response = json!({"candidates":[{"finishReason":"STOP","content":{"parts":[{"text":"a"},{"thought":true,"text":"internal"},{"text":"b"}]}}],
            "usageMetadata":{"promptTokenCount":100,"cachedContentTokenCount":20,"candidatesTokenCount":10,"thoughtsTokenCount":2}});
        let early = parse(&response, "gemini-4-carbon", 20787).unwrap();
        assert_eq!(early["text"], "ab");
        assert_eq!(early["usage"], json!({"input":100,"cached":20,"output":12}));
        assert_eq!(early["estimated_cost_usd"], 282.0 / 1e6);
        assert_eq!(
            parse(&response, "gemini-4-carbon", 20788).unwrap()["estimated_cost_usd"],
            564.0 / 1e6
        );
        assert!(parse(&response, "another", 20788).unwrap()["estimated_cost_usd"].is_null());
        response["usageMetadata"]["cachedContentTokenCount"] = json!(101);
        assert!(parse(&response, "another", 20788).is_err());
        response["candidates"][0]["finishReason"] = json!("SAFETY");
        assert_eq!(
            parse(&response, "another", 20788).unwrap()["status"],
            "incomplete"
        );
    }
}
