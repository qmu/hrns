//! Grok as the session model: a `grok-*` Responses request goes to xAI's own Responses
//! endpoint with the user's xAI API key (xai.json, `hrns control login-xai`). xAI speaks the
//! same Responses stream, so the reply is read by the ordinary collector. Only fields xAI
//! documents are sent, and nothing is stored on xAI's side.
use serde_json::{Map, Value, json};

pub const ENDPOINT: &str = "https://api.x.ai/v1/responses";
pub const KEY_FILE: &str = "xai.json";

pub fn is_model(model: &str) -> bool { model.starts_with("grok-") }

/// An xAI API key as issued (`xai-...`), bounded and free of whitespace or control bytes.
pub fn valid_key(key: &str) -> bool {
    key.starts_with("xai-") && key.len() > 4 && key.len() <= 512 && key.bytes().all(|b| b.is_ascii_graphic())
}

/// The fields sent to xAI. OpenAI-only fields (prompt cache key, include, service tier,
/// verbosity) and the reasoning effort, which Grok reasoning models reject, are left out.
const SENT: &[&str] = &["model", "input", "instructions", "tools", "tool_choice", "parallel_tool_calls",
    "max_output_tokens", "temperature", "top_p"];

pub fn request(body: &Value) -> Value {
    let mut sent = Map::new();
    for name in SENT {
        if let Some(value) = body.get(*name) { sent.insert((*name).into(), value.clone()); }
    }
    // Reasoning items from an earlier turn refer to responses xAI never stored, and a
    // function call's namespace is an OpenAI field.
    if let Some(items) = sent.get_mut("input").and_then(Value::as_array_mut) {
        items.retain(|item| item["type"] != "reasoning");
        for item in items.iter_mut() {
            if let Some(item) = item.as_object_mut() { item.remove("namespace"); }
        }
    }
    // xAI takes plain function tools; a namespace's tools are sent on their own and the
    // reply's calls get their namespace back from the request (`annotate_namespaces`).
    if let Some(tools) = sent.get_mut("tools").and_then(Value::as_array_mut) {
        *tools = tools.iter().flat_map(|tool| match tool["tools"].as_array() {
            Some(inner) if tool["type"] == "namespace" => inner.clone(),
            _ => vec![tool.clone()],
        }).collect();
    }
    if let Some(format) = body.pointer("/text/format") { sent.insert("text".into(), json!({"format":format})); }
    sent.insert("stream".into(), json!(true));
    sent.insert("store".into(), json!(false));
    Value::Object(sent)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_grok_models_take_the_route() {
        assert!(is_model("grok-4"));
        assert!(!is_model("gpt-6-sol") && !is_model("gemini-4-neon") && !is_model("xgrok-1"));
    }

    #[test]
    fn key_shape_is_checked_before_storing() {
        assert!(valid_key("xai-synthetic0123"));
        for bad in ["", "xai-", "sk-ant-x", "xai-a b", "xai-a\u{7}"] { assert!(!valid_key(bad), "{bad:?}"); }
        assert!(!valid_key(&format!("xai-{}", "a".repeat(600))));
    }

    #[test]
    fn request_keeps_documented_fields_and_stores_nothing() {
        let body = json!({"model":"grok-4","stream":true,"instructions":"be brief","max_output_tokens":100,
            "reasoning":{"effort":"high","summary":"auto"},"prompt_cache_key":"session","include":["reasoning.encrypted_content"],
            "service_tier":"priority","text":{"verbosity":"low","format":{"type":"text"}},
            "tools":[{"type":"namespace","name":"hrns","description":"local","tools":[{"type":"function","name":"read","parameters":{"type":"object"}}]},
                {"type":"function","name":"plain","parameters":{"type":"object"}}],"tool_choice":"auto",
            "input":[{"role":"user","content":"hi"},{"type":"reasoning","id":"rs_1","summary":[]},
                {"type":"function_call","namespace":"hrns","call_id":"c1","name":"read","arguments":"{}"},
                {"type":"function_call_output","call_id":"c1","output":"ok"}]});
        let sent = request(&body);
        assert_eq!(sent, json!({"model":"grok-4","stream":true,"store":false,"instructions":"be brief","max_output_tokens":100,
            "text":{"format":{"type":"text"}},"tool_choice":"auto",
            "tools":[{"type":"function","name":"read","parameters":{"type":"object"}},{"type":"function","name":"plain","parameters":{"type":"object"}}],
            "input":[{"role":"user","content":"hi"},{"type":"function_call","call_id":"c1","name":"read","arguments":"{}"},
                {"type":"function_call_output","call_id":"c1","output":"ok"}]}));
    }
}
