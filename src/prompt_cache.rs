//! Shared worker/controller validation of the bounded cache transport policy.
use crate::error::Result;
use serde_json::{Value, json};

// Keep the existing implicit breakpoint/default lifetime. The one additional
// user/tool boundary lies inside that prefix, with no TTL/prewarm/extra authority.
pub(crate) fn validate(body: &Value) -> Result<()> {
    let options = body.get("prompt_cache_options");
    if options.is_some_and(|value| *value != json!({"mode":"implicit"})) {
        bail!("only default-lifetime implicit prompt cache options are supported");
    }
    let mut count = 0;
    for item in body["input"].as_array().into_iter().flatten() {
        for field in ["content", "output"] {
            for block in item[field].as_array().into_iter().flatten() {
                let Some(marker) = block.get("prompt_cache_breakpoint") else { continue };
                if marker != &json!({"mode":"explicit"}) || block["type"] != "input_text"
                    || !block["text"].is_string()
                    || !(field == "content" && item["role"] == "user"
                        || field == "output" && item["type"] == "function_call_output") {
                    bail!("unsupported prompt cache breakpoint");
                }
                count += 1;
            }
        }
    }
    if count > 1 || count > 0 && options.is_none() {
        bail!("one prompt cache breakpoint requires explicit implicit-mode options");
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    fn valid() -> Value {
        json!({"prompt_cache_options":{"mode":"implicit"},"input":[
            {"role":"user","content":[{"type":"input_text","text":"retained",
                "prompt_cache_breakpoint":{"mode":"explicit"}}]},
            {"role":"user","content":"transient note"}]})
    }
    #[test]
    fn cache_policy_preserves_default_lifetime_and_rejects_extra_spend_controls() {
        assert!(validate(&json!({"input":[]})).is_ok());
        assert!(validate(&valid()).is_ok());
        for options in [json!({"mode":"explicit"}),json!({"mode":"implicit","ttl":"12h"}),
            json!({"mode":"implicit","prewarm":true}),json!(null)] {
            let mut body=valid();body["prompt_cache_options"]=options;
            assert!(validate(&body).is_err());
        }
        let mut body=valid();body.as_object_mut().unwrap().remove("prompt_cache_options");
        assert!(validate(&body).is_err());
        for marker in [json!({"mode":"explicit","ttl":"12h"}),json!(true),json!(null)] {
            let mut body=valid();body["input"][0]["content"][0]["prompt_cache_breakpoint"]=marker;
            assert!(validate(&body).is_err());
        }
    }
    #[test]
    fn cache_boundaries_cannot_mark_assistant_output_or_multiple_items() {
        let mut body=valid();body["input"][0]["role"]=json!("assistant");
        assert!(validate(&body).is_err());
        let mut body=valid();let second=body["input"][0].clone();body["input"].as_array_mut().unwrap().push(second);
        assert!(validate(&body).is_err());
        let mut body=valid();let blocks=body["input"][0]["content"].clone();
        body["input"][0]=json!({"type":"function_call_output","call_id":"c","output":blocks});
        assert!(validate(&body).is_ok());
    }
}
