//! Native block values and a linear prefix guard, not signature verification.
use crate::error::{Context, Result};
use serde_json::{Value, json};
pub const KEY: &str = "_hrns_anthropic_block";

fn hash(bytes: &[u8]) -> String {
    aws_lc_rs::digest::digest(&aws_lc_rs::digest::SHA256, bytes).as_ref()
        .iter().map(|b| format!("{b:02x}")).collect()
}
fn clean_block(value: &Value) -> Value {
    let mut value = value.clone();
    if let Some(object) = value.as_object_mut() { object.remove("cache_control"); }
    if value["type"] == "tool_result" && let Some(content) = value["content"].as_array_mut() {
        for block in content { *block = clean_block(block); }
    }
    value
}
fn clean_array(value: &Value) -> Value {
    match value.as_array() {
        Some(values) => json!(values.iter().map(clean_block).collect::<Vec<_>>()),
        None => value.clone(),
    }
}
pub struct Prefix(String);
impl Prefix {
    pub fn new(system: &Value, tools: &Value) -> Result<Self> {
        Ok(Self(hash(&serde_json::to_vec(&json!({"native_prefix_v":1,
            "system":clean_array(system),"tools":clean_array(tools)}))?)))
    }
    pub fn with_thinking(system: &Value, tools: &Value, thinking: Option<&Value>) -> Result<Self> {
        let mut prefix = Self::new(system, tools)?;
        // Preserve the existing default digest. An explicit mode has a distinct
        // binding even when the provider would use the same default today.
        if let Some(thinking) = thinking {
            prefix.0 = hash(&serde_json::to_vec(&json!({"prefix":prefix.0,"thinking":thinking}))?);
        }
        Ok(prefix)
    }
    pub fn from_request(sent: &Value) -> Result<Self> {
        let mut prefix = Self::with_thinking(&sent["system"], &sent["tools"], sent.get("thinking"))?;
        for message in sent["messages"].as_array().context("native messages required")? {
            let role = message["role"].as_str().context("native role required")?;
            for block in message["content"].as_array().context("native blocks required")? { prefix.add(role, block)?; }
        }
        Ok(prefix)
    }
    pub fn digest(&self) -> &str { &self.0 }
    pub fn add(&mut self, role: &str, block: &Value) -> Result<()> {
        // One hash per block: no quadratic serialization of the whole history.
        self.0 = hash(&serde_json::to_vec(&json!({"prefix":self.0,"role":role,"block":clean_block(block)}))?);
        Ok(())
    }
}

pub fn has_history(body: &Value) -> bool {
    body["input"].as_array().is_some_and(|items|items.iter().any(|item|item.get(KEY).is_some()))
}
fn check_block(item: &Value, block: &Value) -> Result<()> {
    let valid = match block["type"].as_str() {
        Some("thinking") => item["type"] == "reasoning" && item["summary"] == json!([])
            && block["thinking"].is_string() && block["signature"].as_str().is_some_and(|s|!s.is_empty()),
        Some("redacted_thinking") => item["type"] == "reasoning" && item["summary"] == json!([])
            && block["data"].as_str().is_some_and(|s|!s.is_empty()),
        Some("text") => item["type"] == "message" && item["role"] == "assistant" && block["text"].is_string()
            && item["content"] == json!([{"type":"output_text","text":block["text"]}]),
        Some("tool_use") => item["type"] == "function_call" && item["call_id"] == block["id"]
            && item["name"] == block["name"] && block["id"].as_str().is_some_and(|s|!s.is_empty())
            && block["name"].as_str().is_some_and(|s|!s.is_empty()) && block["input"].is_object()
            && item["arguments"].as_str().and_then(|s|crate::controller::json::parse(s.as_bytes()).ok()).as_ref() == Some(&block["input"]),
        _ => false,
    };
    if !valid { bail!("native assistant block and transcript disagree"); }
    Ok(())
}
pub fn block<'a>(item: &'a Value, model: &Value) -> Result<Option<(&'a Value, &'a str)>> {
    let Some(meta) = item.get(KEY) else { return Ok(None) };
    let fields = meta.as_object().context("native history metadata required")?;
    if fields.len() != 4 || meta["version"] != 1 || &meta["model"] != model
        || model.as_str().is_none_or(|s| s.is_empty()) { bail!("native history model or version differs"); }
    let digest = meta["prefix_sha256"].as_str().filter(|s|s.len()==64 && s.bytes().all(|b|b.is_ascii_digit() || (b'a'..=b'f').contains(&b)))
        .context("native prefix binding required")?;
    let block = &meta["block"]; check_block(item, block)?;
    Ok(Some((block, digest)))
}

pub fn bind(body: &Value, sent: &Value, outcome: &mut super::Outcome) -> Result<()> {
    if let super::Outcome::Completed(done) = outcome {
        let mut prefix = Prefix::from_request(sent)?;
        for item in done["output"].as_array_mut().context("native output required")? {
            let raw = item[KEY]["block"].clone();
            check_block(item, &raw)?;
            item[KEY] = json!({"version":1,"model":body["model"],"prefix_sha256":prefix.digest(),"block":raw});
            prefix.add("assistant", &raw)?;
        }
    }
    Ok(())
}

#[cfg(test)]
pub fn fixture() -> (Value, super::Outcome, Vec<Value>) {
    let body=json!({"model":"claude-fixture","input":[{"role":"developer","content":"rules"},{"role":"user","content":"go"}],
        "reasoning":{"effort":"low"},"max_output_tokens":32,"store":false,"stream":true,"include":["reasoning.encrypted_content"],
        "tools":[{"type":"namespace","name":"hrns","tools":[{"type":"function","name":"read","description":"read","parameters":{"type":"object"}}]}]});
    let blocks=vec![json!({"type":"thinking","thinking":"private 雪\n","signature":"OPAQUE+/=雪","future":"retained"}),
        json!({"type":"redacted_thinking","data":"OPAQUE_REDACTED"}),json!({"type":"text","text":"visible"}),
        json!({"type":"tool_use","id":"tool1","name":"read","input":{"path":"雪","cache_control":"literal input"}})];
    let mut rows=vec![json!({"type":"message_start","message":{"model":"claude-fixture-version","usage":{
        "input_tokens":10,"cache_read_input_tokens":0,"cache_creation_input_tokens":0,"output_tokens":1}}})];
    for (index,block) in blocks.iter().enumerate() {
        let mut start=block.clone();
        if index==0 {start["thinking"]=json!("");start.as_object_mut().unwrap().remove("signature");}
        rows.push(json!({"type":"content_block_start","index":index,"content_block":start}));
        if index==0 {
            for (kind,field,value) in [("thinking_delta","thinking","private 雪\n"),("signature_delta","signature","OPAQUE+"),("signature_delta","signature","/=雪")] {
                rows.push(json!({"type":"content_block_delta","index":index,"delta":{"type":kind,(field):value}}));
            }
        }
        rows.push(json!({"type":"content_block_stop","index":index}));
    }
    rows.push(json!({"type":"message_delta","delta":{"stop_reason":"tool_use"},"usage":{"output_tokens":5}}));rows.push(json!({"type":"message_stop"}));
    let wire=rows.iter().map(|row|format!("data: {row}\n\n")).collect::<String>();
    let mut outcome=super::collect(std::io::Cursor::new(wire)).unwrap();
    let sent=super::request(&body).unwrap(); bind(&body,&sent,&mut outcome).unwrap();
    super::annotate_namespaces(&body,&mut outcome);
    (body,outcome,blocks)
}
#[cfg(test)]
mod tests {
    use super::*;
    fn next() -> (Value,Vec<Value>) {
        let (mut body,outcome,blocks)=fixture();
        let super::super::Outcome::Completed(done)=outcome else {panic!()};
        body["input"].as_array_mut().unwrap().extend(done["output"].as_array().unwrap().iter().cloned());
        body["input"].as_array_mut().unwrap().push(json!({"type":"function_call_output","call_id":"tool1","output":"result"}));
        (body,blocks)
    }
    #[test]
    fn native_blocks_signatures_order_and_nonempty_initial_tool_input_are_preserved() {
        let (body,blocks)=next();let sent=super::super::request(&body).unwrap();
        assert_eq!(sent["messages"][1]["content"],json!(blocks));
        assert_eq!(sent["messages"][2]["content"][0]["tool_use_id"],"tool1");
        let (_,outcome,_)=fixture();let super::super::Outcome::Completed(done)=outcome else {panic!()};
        assert!(done["output"][0].get("encrypted_content").is_none());
        #[cfg(feature = "evaluation-compat")]
        {
            let stream=crate::controller::delivery::completed(&done).unwrap();
            let final_line=stream.split(|b|*b==b'\n').rfind(|line|line.starts_with(b"data: ")).unwrap();
            assert_eq!(crate::controller::json::parse(&final_line[6..]).unwrap()["response"],done);
        }
    }
    #[test]
    fn changed_prefix_model_block_order_or_visible_tool_arguments_are_refused() {
        let (body,_)=next();
        for change in ["system","user","tools","model","order","omit","arguments","native_text"] {
            let mut changed=body.clone();
            match change {
                "system"=>changed["input"][0]["content"]=json!("different"),
                "user"=>changed["input"][1]["content"]=json!("different"),
                "tools"=>changed["tools"][0]["tools"][0]["description"]=json!("different"),
                "model"=>changed["model"]=json!("claude-other"),
                "order"=>changed["input"].as_array_mut().unwrap().swap(2,3),
                "omit"=>{changed["input"].as_array_mut().unwrap().remove(2);},
                "arguments"=>changed["input"][5]["arguments"]=json!("{}"),
                _=>changed["input"][2][KEY]["block"]["thinking"]=json!("modified"),
            }
            assert!(super::super::request(&changed).is_err(),"{change}");
        }
        let mut allowed=body;allowed["max_output_tokens"]=json!(64);allowed["reasoning"]["effort"]=json!("high");
        assert!(super::super::request(&allowed).is_ok());
    }
    #[test]
    fn cache_markers_are_excluded_but_literal_tool_input_cache_fields_are_not() {
        let (body,_)=next();let sent=super::super::request(&body).unwrap();
        let before=Prefix::from_request(&sent).unwrap().digest().to_owned();
        let mut cache=sent.clone();cache["tools"][0]["cache_control"]=json!({"type":"ephemeral","ttl":"1h"});
        assert_eq!(before,Prefix::from_request(&cache).unwrap().digest());
        cache["messages"][1]["content"][3]["input"]["cache_control"]=json!("different literal");
        assert_ne!(before,Prefix::from_request(&cache).unwrap().digest());
    }
}
