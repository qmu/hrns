//! Gemini as the session model: a Responses request becomes one `generateContent` call
//! with the user's own Gemini API key (gemini.json), and the reply becomes the completed
//! Responses value the broker already checks. Only `gemini-*` models take this route.
use super::stream::Outcome;
use crate::error::{Context, Result};
use serde_json::{Map, Value, json};

pub const ENDPOINT: &str = "https://generativelanguage.googleapis.com/v1beta/models";

pub fn is_model(model: &str) -> bool { model.starts_with("gemini-") }

/// Gemini 3 checks the thought signature of each function call it gets back. A call whose
/// signature was not kept (an older session, another model's turn) carries the value the
/// API documents for that case.
const NO_SIGNATURE: &str = "skip_thought_signature_validator";
pub const SIGNATURE_KEY: &str = "_hrns_gemini_signature";

pub fn url(model: &str) -> Result<String> {
    if model.is_empty() || !model.chars().all(|c| c.is_ascii_alphanumeric() || matches!(c, '-' | '.' | '_')) {
        bail!("invalid Gemini model name");
    }
    Ok(format!("{ENDPOINT}/{model}:streamGenerateContent?alt=sse"))
}

/// Read the `streamGenerateContent` SSE: text goes to the preview as it arrives; the parts,
/// the finish reason and the last usage are merged into one reply for [`outcome`].
pub fn collect<R: std::io::BufRead>(mut reader: R, preview: &mut dyn FnMut(&str)) -> Result<Value> {
    let mut parts: Vec<Value> = Vec::new();
    let (mut finish, mut usage) = (Value::Null, Value::Null);
    let mut total = 0;
    while let Some(line) = super::stream::line(&mut reader, &mut total)? {
        let Some(data) = line.strip_prefix(b"data:") else { continue };
        let chunk = crate::controller::json::parse(data.trim_ascii()).context("invalid Gemini stream chunk")?;
        if chunk.get("error").is_some() { bail!("Gemini stream error: {}", chunk["error"]["message"].as_str().unwrap_or("unknown")); }
        if chunk["usageMetadata"].is_object() { usage = chunk["usageMetadata"].clone(); }
        let Some(candidate) = chunk["candidates"].get(0) else { continue };
        if candidate["finishReason"].is_string() { finish = candidate["finishReason"].clone(); }
        for part in candidate.pointer("/content/parts").and_then(Value::as_array).into_iter().flatten() {
            if part["thought"] != true && let Some(text) = part["text"].as_str() {
                preview(text);
                // Text pieces join into the last text part; every other part stays whole.
                if let Some(last) = parts.last_mut().filter(|p| p["text"].is_string() && p["thought"] != true) {
                    last["text"] = json!(format!("{}{text}", last["text"].as_str().unwrap_or("")));
                    continue;
                }
            }
            parts.push(part.clone());
        }
    }
    Ok(json!({"candidates":[{"finishReason":finish,"content":{"parts":parts}}],"usageMetadata":usage}))
}

pub fn request(body: &Value) -> Result<Value> {
    let input = body["input"].as_array().context("input must be an array")?;
    let system = input.iter().filter(|item| matches!(item["role"].as_str(), Some("system" | "developer")))
        .map(|item| super::anthropic::text_of(&item["content"])).collect::<Vec<_>>().join("\n\n");
    let mut contents: Vec<(String, Vec<Value>)> = Vec::new();
    let mut names = std::collections::HashMap::new();
    let mut push = |role: &str, part: Value| match contents.last_mut() {
        Some((last, parts)) if last == role => parts.push(part),
        _ => contents.push((role.to_owned(), vec![part])),
    };
    for item in input {
        match (item["type"].as_str(), item["role"].as_str()) {
            (Some("reasoning"), _) | (_, Some("system" | "developer")) => {}
            (Some("function_call"), _) => {
                let arguments = item["arguments"].as_str().unwrap_or("{}");
                let args = serde_json::from_str::<Value>(arguments).ok().filter(Value::is_object).unwrap_or_else(|| json!({}));
                if let Some(id) = item["call_id"].as_str() { names.insert(id.to_owned(), item["name"].clone()); }
                let signature = item[SIGNATURE_KEY].as_str().unwrap_or(NO_SIGNATURE);
                push("model", json!({"functionCall":{"name":item["name"],"args":args},"thoughtSignature":signature}));
            }
            (Some("function_call_output"), _) => {
                let output = match &item["output"] { Value::String(text) => text.clone(), other => super::anthropic::text_of(other) };
                let name = item["call_id"].as_str().and_then(|id| names.get(id)).cloned().unwrap_or(json!("tool"));
                push("user", json!({"functionResponse":{"name":name,"response":{"output":output}}}));
            }
            (_, Some("user")) if item["content"].is_array() => {
                for part in item["content"].as_array().unwrap() {
                    if part["type"] == "input_image" {
                        let (mime, data) = part["image_url"].as_str()
                            .and_then(|s| s.strip_prefix("data:"))
                            .and_then(|s| s.split_once(";base64,"))
                            .filter(|(mime, data)| matches!(*mime, "image/jpeg" | "image/png" | "image/webp") && !data.is_empty())
                            .context("invalid Gemini image")?;
                        push("user", json!({"inlineData":{"mimeType":mime,"data":data}}));
                    } else if let Some(text) = part["text"].as_str() {
                        push("user", json!({"text":text}));
                    }
                }
            }
            (_, Some(role @ ("user" | "assistant"))) => {
                let text = super::anthropic::text_of(&item["content"]);
                if !text.is_empty() { push(if role == "user" { "user" } else { "model" }, json!({"text":text})); }
            }
            _ => bail!("unsupported input item for the Gemini route"),
        }
    }
    if contents.first().is_none_or(|(role, _)| role != "user") {
        contents.insert(0, ("user".into(), vec![json!({"text":"Continue."})]));
    }
    let tools: Vec<Value> = super::anthropic::tool_list(body).into_iter().filter_map(|tool| {
        Some(json!({"name":tool["name"].as_str()?,"description":tool["description"].as_str().unwrap_or(""),
            "parametersJsonSchema":tool.get("parameters").cloned().unwrap_or_else(|| json!({"type":"object"}))}))
    }).collect();
    let mut generation = json!({"maxOutputTokens":body["max_output_tokens"].as_u64().unwrap_or(8192)});
    if let Some(effort) = body.pointer("/reasoning/effort").and_then(Value::as_str) {
        let level = if matches!(effort, "none" | "minimal" | "low") { "low" } else { "high" };
        generation["thinkingConfig"] = json!({"thinkingLevel":level});
    }
    let mut out = Map::new();
    if !system.is_empty() { out.insert("systemInstruction".into(), json!({"parts":[{"text":system}]})); }
    out.insert("contents".into(), Value::Array(contents.into_iter()
        .map(|(role, parts)| json!({"role":role,"parts":parts})).collect()));
    if !tools.is_empty() { out.insert("tools".into(), json!([{"functionDeclarations":tools}])); }
    out.insert("generationConfig".into(), generation);
    Ok(Value::Object(out))
}

fn usage(metadata: &Value) -> Value {
    let input = metadata["promptTokenCount"].as_u64().unwrap_or(0);
    let output = metadata["candidatesTokenCount"].as_u64().unwrap_or(0) + metadata["thoughtsTokenCount"].as_u64().unwrap_or(0);
    json!({"input_tokens":input,"output_tokens":output,
        "total_tokens":metadata["totalTokenCount"].as_u64().unwrap_or(input + output),
        "input_tokens_details":{"cached_tokens":metadata["cachedContentTokenCount"].as_u64().unwrap_or(0)},
        "output_tokens_details":{"reasoning_tokens":metadata["thoughtsTokenCount"].as_u64().unwrap_or(0)}})
}

/// A `generateContent` reply → the completed Responses value.
pub fn outcome(model: &str, reply: &Value) -> Result<Outcome> {
    let usage = usage(&reply["usageMetadata"]);
    let candidate = reply["candidates"].get(0).context("Gemini returned no candidate")?;
    if candidate["finishReason"] == "MAX_TOKENS" {
        return Ok(Outcome::Incomplete { output_limit: true, total_tokens: usage["total_tokens"].as_u64() });
    }
    static NEXT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
    let sequence = NEXT.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
    let mut output = Vec::new();
    let mut text = String::new();
    let parts = candidate.pointer("/content/parts").and_then(Value::as_array).cloned().unwrap_or_default();
    for (index, part) in parts.iter().enumerate() {
        if part["thought"] == true { continue; }
        if let Some(piece) = part["text"].as_str() { text.push_str(piece); }
        if let Some(call) = part.get("functionCall") {
            let name = call["name"].as_str().filter(|n| !n.is_empty()).context("Gemini function call without a name")?;
            let args = if call["args"].is_object() { call["args"].clone() } else { json!({}) };
            let mut item = json!({"id":format!("gemini_{sequence}_{index}"),"type":"function_call","status":"completed",
                "call_id":format!("gemini_call_{sequence}_{index}"),"name":name,"arguments":args.to_string()});
            if let Some(signature) = part["thoughtSignature"].as_str() { item[SIGNATURE_KEY] = json!(signature); }
            output.push(item);
        }
    }
    if !text.is_empty() {
        output.insert(0, json!({"id":format!("gemini_{sequence}_text"),"type":"message","role":"assistant","status":"completed",
            "content":[{"type":"output_text","text":text}]}));
    }
    if output.is_empty() { bail!("Gemini returned an empty reply ({})", candidate["finishReason"].as_str().unwrap_or("no reason")); }
    Ok(Outcome::Completed(json!({"status":"completed","model":model,"output":output,"usage":usage})))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn desktop_jpeg_reaches_gemini_after_the_text() {
        let sent = request(&json!({"input":[{"role":"user","content":[
            {"type":"input_text","text":"visual goal"},
            {"type":"input_image","image_url":"data:image/jpeg;base64,/9j/AA=="}
        ]}]})).unwrap();
        assert_eq!(sent["contents"][0]["parts"], json!([{"text":"visual goal"},
            {"inlineData":{"mimeType":"image/jpeg","data":"/9j/AA=="}}]));
    }

    #[test]
    fn a_tool_turn_round_trips_with_its_signature() {
        let body = json!({"model":"gemini-3-pro","max_output_tokens":100,"reasoning":{"effort":"low"},
            "tools":[{"type":"function","name":"read","description":"Read","parameters":{"type":"object"}}],
            "input":[{"role":"developer","content":"Be brief."},{"role":"user","content":"hi"},
                {"type":"function_call","call_id":"c1","name":"read","arguments":"{\"path\":\"a\"}",SIGNATURE_KEY:"sig"},
                {"type":"function_call_output","call_id":"c1","output":"text"}]});
        let sent = request(&body).unwrap();
        assert_eq!(sent["systemInstruction"]["parts"][0]["text"], "Be brief.");
        assert_eq!(sent["contents"][1]["parts"][0]["thoughtSignature"], "sig");
        assert_eq!(sent["contents"][2]["parts"][0]["functionResponse"]["name"], "read");
        assert_eq!(sent["generationConfig"]["thinkingConfig"]["thinkingLevel"], "low");
        let reply = json!({"candidates":[{"finishReason":"STOP","content":{"parts":[
            {"text":"thinking","thought":true},{"text":"ok"},{"functionCall":{"name":"read","args":{"path":"b"}},"thoughtSignature":"s2"}]}}],
            "usageMetadata":{"promptTokenCount":10,"candidatesTokenCount":3,"thoughtsTokenCount":2,"totalTokenCount":15}});
        let Outcome::Completed(done) = outcome("gemini-3-pro", &reply).unwrap() else { panic!() };
        assert_eq!(done["output"][0]["content"][0]["text"], "ok");
        assert_eq!(done["output"][1][SIGNATURE_KEY], "s2");
        assert_eq!(done["usage"]["output_tokens"], 5);
    }

    #[test]
    fn a_call_without_a_kept_signature_uses_the_documented_value() {
        let body = json!({"model":"gemini-3-pro","input":[{"role":"user","content":"x"},
            {"type":"function_call","call_id":"c","name":"t","arguments":"{}"}]});
        assert_eq!(request(&body).unwrap()["contents"][1]["parts"][0]["thoughtSignature"], NO_SIGNATURE);
        assert!(url("gemini-3/../x").is_err());
    }

    #[test]
    fn a_stream_merges_into_one_reply_and_previews_its_text() {
        let sse = concat!(
            "data: {\"candidates\":[{\"content\":{\"parts\":[{\"text\":\"he\"}]}}]}\n\n",
            "data: {\"candidates\":[{\"content\":{\"parts\":[{\"text\":\"llo\"},{\"functionCall\":{\"name\":\"t\",\"args\":{}},\"thoughtSignature\":\"s\"}]},\"finishReason\":\"STOP\"}],",
            "\"usageMetadata\":{\"promptTokenCount\":4,\"candidatesTokenCount\":2,\"totalTokenCount\":6}}\n\n");
        let mut seen = String::new();
        let reply = collect(std::io::Cursor::new(sse), &mut |t| seen.push_str(t)).unwrap();
        assert_eq!(seen, "hello");
        let Outcome::Completed(done) = outcome("gemini-x", &reply).unwrap() else { panic!() };
        assert_eq!(done["output"][0]["content"][0]["text"], "hello");
        assert_eq!(done["output"][1][SIGNATURE_KEY], "s");
        assert_eq!(done["usage"]["total_tokens"], 6);
    }
}
