//! Explicit bounded native Messages ingress; raw JSON is never reconstructed.
use crate::error::{Context,Result};
use serde_json::{Value,json};
pub const PROFILE:&str="claude-messages-v1";
pub const RESPONSE_LIMIT:usize=256*1024;

pub fn selected(policy:&Value)->bool {policy["request_profile"]==PROFILE}
pub fn validate_policy(policy:&Value)->Result<()> {
    if !policy["model"].as_str().is_some_and(super::anthropic::is_model)
        || policy.get("models").is_some() || policy.get("efforts").is_some()
        || policy.get("reasoning_summary").is_some() || policy.get("text_verbosity").is_some()
        || !matches!(policy["effort"].as_str(),Some("low"|"medium"|"high"))
        || !matches!(policy["anthropic_thinking"].as_str(),Some("adaptive"|"disabled"))
        || !policy["input_token_bound"].as_u64().is_some_and(|n|n>0 && Some(n)<=policy["max_tokens"].as_u64()) {
        bail!("native Messages requires one direct Claude model, fixed thinking and registered input bound");
    }
    if policy.get("messages_beta").is_some_and(|v|!v.is_string()) {bail!("invalid native Messages beta grant");}
    if policy.get("messages_browser_access").is_some_and(|v|v!=true) {bail!("invalid native browser header grant");}
    let beta=policy.get("messages_beta").and_then(Value::as_str).unwrap_or("");
    if beta.len()>4096 || !beta.bytes().all(|b|b.is_ascii_alphanumeric() || matches!(b,b'-'|b'_'|b',')) {
        bail!("invalid native Messages beta grant");
    }
    Ok(())
}
pub fn validate(body:&Value,policy:&Value)->Result<()> {
    validate_policy(policy)?;
    let fields=body.as_object().context("native Messages object required")?;
    if fields.keys().any(|k|!matches!(k.as_str(),"model"|"messages"|"system"|"tools"|"metadata"|"max_tokens"|"thinking"|"context_management"|"output_config"|"stream"|"temperature"))
        || body["model"]!=policy["model"] || body["max_tokens"]!=policy["max_output_tokens"] || body["stream"]!=true
        || body["output_config"]!=json!({"effort":policy["effort"]}) {
        bail!("native Messages request differs from parent policy");
    }
    let thinking=body["thinking"].as_object().context("native Messages thinking required")?;
    if body["thinking"]["type"]!=policy["anthropic_thinking"]
        || thinking.keys().any(|k|k!="type" && k!="display")
        || thinking.get("display").is_some_and(|v|v!="updates" || policy["anthropic_thinking"]!="adaptive") {
        bail!("native Messages thinking differs");
    }
    if body.get("temperature").is_some_and(|v|v.as_f64()!=Some(1.0))
        || body.get("context_management").is_some_and(|v|v!=&json!({"edits":[{"type":"clear_thinking_20251015","keep":"all"}]})) {
        bail!("unsupported native Messages context or sampling policy");
    }
    if let Some(metadata)=body.get("metadata") {
        let fields=metadata.as_object().context("invalid native metadata")?;
        if fields.keys().any(|k|k!="user_id") || fields.get("user_id").is_some_and(|v|v.as_str().is_none_or(|s| s.len() > 16384)) {bail!("unsupported native metadata");}
    }
    if let Some(system)=body.get("system") {
        match system {
            Value::String(_)=>(),
            Value::Array(blocks) if blocks.iter().all(|b|b["type"]=="text" && b["text"].is_string())=>(),
            _=>bail!("unsupported native system content"),
        }
    }
    let tools=body["tools"].as_array().context("native tools required")?;
    if tools.len()>7 {bail!("native tool count");}
    let mut names=std::collections::BTreeSet::new();
    for tool in tools {
        let fields=tool.as_object().context("native tool object required")?;
        let name=tool["name"].as_str().context("native tool name required")?;
        if !matches!(name,"mcp__hrns_eval__read"|"mcp__hrns_eval__list"|"mcp__hrns_eval__search"|"mcp__hrns_eval__write"|"mcp__hrns_eval__edit"|"mcp__hrns_eval__exec"|"mcp__hrns_eval__result_read")
            || !names.insert(name) || fields.keys().any(|k|!matches!(k.as_str(),"name"|"description"|"input_schema"))
            || !tool["description"].is_string() || tool["input_schema"]["type"]!="object" {bail!("unsupported native tool");}
    }
    let messages=body["messages"].as_array().context("native messages required")?;
    if messages.is_empty() || messages.len()>4096 {bail!("native message count");}
    for message in messages {
        let fields=message.as_object().context("native message object required")?;
        if !matches!(message["role"].as_str(),Some("user"|"assistant"))
            || fields.keys().any(|k|!matches!(k.as_str(),"role"|"content"|"output_config"))
            || message.get("output_config").is_some_and(|v|v!=&body["output_config"]) {bail!("unsupported native message policy");}
        match &message["content"] {
            Value::String(_)=>(),
            Value::Array(blocks) if !blocks.is_empty()=>for block in blocks {
                if !matches!(block["type"].as_str(),Some("text"|"thinking"|"redacted_thinking"|"tool_use"|"tool_result")) {bail!("unsupported native content block");}
                if block["type"]=="tool_result" && block.get("content").is_some_and(|v| match v {
                    Value::String(_)=>false,Value::Array(rows)=>rows.iter().any(|r|r["type"]!="text" || !r["text"].is_string()),_=>true,
                }) {bail!("unsupported native tool-result content");}
            },
            _=>bail!("native message content required"),
        }
    }
    Ok(())
}
pub struct Wire {
    pub body:Vec<u8>, pub value:Value, pub path:String, pub beta:Option<String>, pub browser:Option<String>,
}
impl Wire {
    pub fn new(body:Vec<u8>,path:String,version:Option<String>,beta:Option<String>,browser:Option<String>,policy:&Value)->Result<Self> {
        if !selected(policy) || !matches!(path.as_str(),"/v1/messages"|"/v1/messages?beta=true")
            || version.as_deref()!=Some(super::anthropic::VERSION)
            || beta.as_deref()!=policy.get("messages_beta").and_then(Value::as_str)
            || browser.as_deref()!=policy.get("messages_browser_access").map(|_|"true")
            || body.len()>super::stream::REQUEST_LIMIT {bail!("native Messages route or headers differ");}
        let value=super::json::parse(&body)?;validate(&value,policy)?;
        Ok(Self{body,value,path,beta,browser})
    }
    pub fn receipt(&self)->Value {
        let hash=aws_lc_rs::digest::digest(&aws_lc_rs::digest::SHA256,&self.body);
        let digest:String=hash.as_ref().iter().map(|b|format!("{b:02x}")).collect();
        json!({"raw_body_sha256":digest,"body_bytes":self.body.len(),"path":self.path,
            "anthropic_version":super::anthropic::VERSION,"anthropic_beta":self.beta,"anthropic_dangerous_direct_browser_access":self.browser,"payload_encoding":"original_native_json_bytes"})
    }
}
/// Include every event (including unknown attributes) in credential reflection checks.
/// The raw bytes remain separate and are released only after ledger settlement.
pub fn reflection_view(bytes:&[u8])->Result<Value> {
    let text=std::str::from_utf8(bytes)?;
    let mut events=Vec::new();let mut data=String::new();
    for line in text.lines().chain(std::iter::once("")) {
        if line.is_empty() {
            if !data.is_empty(){events.push(super::json::parse(data.trim_end().as_bytes())?);data.clear();}
        } else if let Some(part)=line.strip_prefix("data:") {data.push_str(part.trim_start());data.push('\n');}
    }
    Ok(json!({"raw":text,"events":events}))
}

#[cfg(test)]
pub fn fixture(mode:&str)->(Value,Vec<u8>) {
    let extra=if mode=="adaptive" {",thinking-display-updates-2026-08-18"} else {""};
    let beta=format!("claude-code-20250219,interleaved-thinking-2025-05-14,context-management-2025-06-27,thinking-token-count-2026-05-13,effort-2025-11-24{extra}");
    let policy=json!({"request_profile":PROFILE,"model":"claude-sonnet-4-6","effort":"high","max_requests":4,
        "max_tokens":1000000,"max_output_tokens":4096,"input_token_bound":200000,"anthropic_thinking":mode,"messages_beta":beta,"timeout":5});
    let raw=if mode=="adaptive" {include_bytes!("../../tests/fixtures/provider-recordings/claude-native-model-policy-20261114/adaptive/wire-1.json").as_slice()}
        else {include_bytes!("../../tests/fixtures/provider-recordings/claude-native-model-policy-20261114/disabled/wire-1.json").as_slice()};
    (policy,raw.to_vec())
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn actual_pinned_native_requests_are_accepted_without_reencoding_or_losing_opaque_history() {
        for mode in ["disabled","adaptive"] {
            let (policy,raw)=fixture(mode);
            let wire=Wire::new(raw.clone(),"/v1/messages?beta=true".into(),Some(super::super::anthropic::VERSION.into()),Some(policy["messages_beta"].as_str().unwrap().into()),None,&policy).unwrap();
            assert_eq!(wire.body,raw);assert_eq!(wire.value,super::super::json::parse(&raw).unwrap());
            let mut body=wire.value;
            body["messages"].as_array_mut().unwrap().push(json!({"role":"assistant","content":[
                {"type":"thinking","thinking":"private 雪","signature":"OPAQUE+/=雪","future":"retained"},
                {"type":"redacted_thinking","data":"opaque+/="}]}));
            let raw=format!(" \n{}\n ",body).into_bytes();
            let wire=Wire::new(raw.clone(),"/v1/messages".into(),Some(super::super::anthropic::VERSION.into()),Some(policy["messages_beta"].as_str().unwrap().into()),None,&policy).unwrap();
            assert_eq!(wire.body,raw);assert_eq!(wire.value["messages"].as_array().unwrap().last().unwrap()["content"][0]["future"],"retained");
        }
    }
    #[test]
    fn native_policy_and_wire_semantics_fail_closed_without_mutating_input() {
        let (policy,raw)=fixture("disabled");let original=super::super::json::parse(&raw).unwrap();
        for key in ["model","max_tokens","output_config","thinking","tools","context_management","unknown"] {
            let mut body=original.clone();body[key]=match key {
                "model"=>json!("gpt-fixture"),"max_tokens"=>json!(2048),"output_config"=>json!({"effort":"low"}),
                "thinking"=>json!({"type":"adaptive"}),"tools"=>json!([{"type":"web_search_20250305","name":"web_search"}]),
                "context_management"=>json!({"edits":[{"type":"clear_thinking_20251015","keep":0}]}),_=>json!(true),};
            assert!(validate(&body,&policy).is_err(),"{key}");
        }
        let beta=Some(policy["messages_beta"].as_str().unwrap().to_owned());
        assert!(Wire::new(raw.clone(),"/v1/messages".into(),Some(super::super::anthropic::VERSION.into()),beta.clone(),Some("true".into()),&policy).is_err());
        let mut browser=policy.clone();browser["messages_browser_access"]=json!(true);
        assert!(Wire::new(raw.clone(),"/v1/messages".into(),Some(super::super::anthropic::VERSION.into()),beta.clone(),None,&browser).is_err());
        assert!(Wire::new(raw.clone(),"/v1/messages".into(),Some(super::super::anthropic::VERSION.into()),beta,Some("true".into()),&browser).is_ok());
        let mut no_beta=policy.clone();no_beta.as_object_mut().unwrap().remove("messages_beta");
        assert!(Wire::new(raw.clone(),"/v1/messages".into(),Some(super::super::anthropic::VERSION.into()),Some(String::new()),None,&no_beta).is_err());
        assert!(Wire::new(raw.clone(),"/v1/messages?beta=false".into(),Some(super::super::anthropic::VERSION.into()),None,None,&policy).is_err());
        assert!(Wire::new(raw.clone(),"/v1/messages".into(),Some(super::super::anthropic::VERSION.into()),None,None,&policy).is_err());
        assert!(Wire::new(raw,"/v1/messages".into(),None,Some(policy["messages_beta"].as_str().unwrap().into()),None,&policy).is_err());
    }
    #[test]
    fn reflection_view_keeps_unknown_events_and_decodes_json_escapes() {
        let view=reflection_view(b": comment\n\nevent: ping\ndata: {\"future\":\"secret\\u002dkey\"}\n\n").unwrap();
        assert_eq!(view["events"][0]["future"],"secret-key");
        assert!(view["raw"].as_str().unwrap().contains(": comment"));
        assert!(reflection_view(b"data: {broken}\n\n").is_err());
    }
}
