//! Opt-in cache transport metadata, never conversation state or authority.
use crate::error::{Context, Result};
use serde_json::{Value, json};
const HINT: &str = "_hrns_cache_breakpoint";

pub(crate) fn has_hint(body: &Value) -> bool {
    body["messages"].as_array().is_some_and(|messages| messages.iter().any(|m| m.get(HINT).is_some()))
}

pub(super) fn apply_hint(message: &Value, input: &mut [Value]) -> Result<()> {
    let Some(hint) = message.get(HINT) else { return Ok(()) };
    if hint != true || !matches!(message["role"].as_str(), Some("user" | "tool")) {
        bail!("cache hint requires a user/tool text message and true marker");
    }
    let field = if message["role"] == "tool" { "output" } else { "content" };
    let item = input.last_mut().context("cache hint has no input item")?;
    let text = item[field].as_str().context("cache hint requires text content")?.to_owned();
    item[field] = json!([{"type":"input_text","text":text,
        "prompt_cache_breakpoint":{"mode":"explicit"}}]);
    Ok(())
}


#[cfg(test)]
mod tests {
    use super::*;
    use crate::{config::Config,responses::request};
    #[test]
    fn cache_hint_changes_only_text_transport_metadata() {
        let config=Config{model:"test".into(),..Config::default()};
        for role in ["user","tool"] {
            let original=json!({"messages":[{"role":"system","content":"instructions"},
                {"role":role,"tool_call_id":"c","content":"exact 日本語\n\u{1} body"},
                {"role":"system","content":"Transient status."}]});
            let baseline=request(&original,&config).unwrap();
            let mut body=original.clone();body["messages"][1][HINT]=json!(true);
            let mut marked=request(&body,&config).unwrap();
            assert_eq!(marked["prompt_cache_options"],json!({"mode":"implicit"}));
            let field=if role=="tool" {"output"} else {"content"};
            assert_eq!(marked["input"][1][field][0]["prompt_cache_breakpoint"],json!({"mode":"explicit"}));
            let text=marked["input"][1][field][0]["text"].clone();marked["input"][1][field]=text;
            marked.as_object_mut().unwrap().remove("prompt_cache_options");
            assert_eq!(marked,baseline);
            assert_eq!(original["messages"][1].get(HINT),None);
        }
    }
    #[test]
    fn invalid_cache_hints_are_not_silently_ignored() {
        let config=Config{model:"test".into(),..Config::default()};
        for role in ["system","developer","assistant"] {
            let body=json!({"messages":[{"role":role,"content":"text",HINT:true}]});
            assert!(request(&body,&config).is_err());
        }
        for hint in [json!(false),json!("true"),json!(1),json!(null)] {
            let body=json!({"messages":[{"role":"user","content":"text",HINT:hint}]});
            assert!(request(&body,&config).is_err());
        }
        let body=json!({"messages":[{"role":"user","content":[],HINT:true}]});
        assert!(request(&body,&config).is_err());
    }
}
