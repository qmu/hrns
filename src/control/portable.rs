//! Explicit text/tool-only Anthropic contracts for pinned clients.
//! Native profiles keep their original opaque-history contract.
use crate::error::{Context, Result};
use serde_json::{Value, json};
use std::collections::BTreeSet;

pub const PROFILE: &str = "codex-anthropic-text-mcp-v1";
pub const PI_PROFILE: &str = "pi-anthropic-text-v1";
pub const OPENCODE_PROFILE: &str = "opencode-anthropic-text-v1";
pub fn profile(name: &str) -> bool { matches!(name,PROFILE|PI_PROFILE|OPENCODE_PROFILE) }
pub fn selected(policy: &Value) -> bool { policy["request_profile"].as_str().is_some_and(profile) }
fn flat_name(name: &str, profile: &Value) -> Option<&'static str> {
    match name {"read"=>Some("hrns_eval_read"),"write"=>Some("hrns_eval_write"),
        "edit"=>Some("hrns_eval_edit"),"bash" if *profile==PI_PROFILE=>Some("hrns_eval_exec"),
        "shell" if *profile==OPENCODE_PROFILE=>Some("hrns_eval_exec"),_=>None}
}
fn validate_flat(body: &Value, policy: &Value) -> Result<()> {
    // Validation view only: retain native names/arguments on the provider wire.
    let mut view=body.clone();
    if policy["request_profile"]==PI_PROFILE {
        if view.get("max_output_tokens")!=policy.get("max_output_tokens") {bail!("Pi output allowance differs from parent");}
        view.as_object_mut().context("flat request object required")?.remove("max_output_tokens");
    } else if view.get("max_output_tokens").is_some() {bail!("OpenCode output allowance must be supplied by parent");}
    for tool in view["tools"].as_array_mut().context("flat tools required")? {
        tool["name"]=json!(flat_name(tool["name"].as_str().unwrap_or(""),&policy["request_profile"]).context("unsupported native tool")?);
    }
    for item in view["input"].as_array_mut().context("flat history required")? {
        if item["type"]=="function_call" {
            item["name"]=json!(flat_name(item["name"].as_str().unwrap_or(""),&policy["request_profile"]).context("unsupported native call")?);
        }
    }
    let mut selected=policy.clone(); selected["request_profile"]=json!(super::profiles::MCP);
    super::profiles::validate(&view,&selected)
}
pub fn validate_policy(policy: &Value) -> Result<()> {
    if !policy["model"].as_str().is_some_and(super::anthropic::is_model)
        || policy.get("models").is_some() || policy.get("efforts").is_some()
        || policy.get("reasoning_summary").is_some()
        || !matches!(policy["effort"].as_str(), Some("low" | "medium" | "high"))
        || policy["anthropic_thinking"] != "disabled"
        || policy["input_token_bound"].as_u64().is_none_or(|n| n == 0)
        || policy["max_output_tokens"].as_u64().is_none_or(|n| !(16..=32_768).contains(&n)) {
        bail!("portable Anthropic profile requires one model, disabled thinking, explicit input/output bounds and no summary");
    }
    Ok(())
}
fn keys(value: &Value, allowed: &[&str]) -> Result<()> {
    if value.as_object().is_none_or(|v|v.keys().any(|key|!allowed.contains(&key.as_str()))) {
        bail!("unsupported portable history fields");
    }
    Ok(())
}
fn text(value: &Value, kinds: &[&str]) -> Result<()> {
    if value.is_string() {return Ok(());}
    for part in value.as_array().context("portable text array required")? {
        keys(part, &["type", "text", "annotations"])?;
        if part.get("annotations").is_some_and(|v|part["type"]!="output_text" || *v!=json!([])) {
            bail!("portable profile rejects nonempty annotations");
        }
        if !part["type"].as_str().is_some_and(|s|kinds.contains(&s)) || !part["text"].is_string() {
            bail!("portable profile supports text only");
        }
    }
    Ok(())
}
pub fn validate(body: &Value, policy: &Value) -> Result<()> {
    validate_policy(policy)?;
    // Reuse the pinned tool envelope; do not broaden any existing profile.
    if matches!(policy["request_profile"].as_str(),Some(PI_PROFILE|OPENCODE_PROFILE)) {validate_flat(body,policy)?;} else {
        let mut native = policy.clone(); native["request_profile"] = json!(super::profiles::CODEX_MCP);
        super::profiles::validate(body, &native)?;
    }
    if body["reasoning"] != json!({"effort":policy["effort"]})
        || body.get("tool_choice").is_some_and(|v|v != "auto" && !(policy["request_profile"]==OPENCODE_PROFILE && v=="none"))
        || body.get("parallel_tool_calls").is_some_and(|v|v != true) {
        bail!("portable profile requires effort only and automatic parallel-capable tools");
    }
    let mut names = BTreeSet::new();
    for tool in body["tools"].as_array().into_iter().flatten() {
        let entries: Vec<&Value> = match tool["tools"].as_array() {Some(v)=>v.iter().collect(),None=>vec![tool]};
        for tool in entries {
            if !names.insert(tool["name"].as_str().context("portable tool name required")?) {
                bail!("portable flattened tool names must be unique");
            }
        }
    }
    for item in body["input"].as_array().context("portable history required")? {
        match item["type"].as_str().unwrap_or("message") {
            "message" => {
                keys(item, &["type", "id", "role", "content", "status"])?;
                if !matches!(item["role"].as_str(),Some("system"|"developer"|"user"|"assistant")) {bail!("unsupported portable role");}
                text(&item["content"], &["input_text", "output_text"])?;
            }
            "function_call" => {
                keys(item, &["type", "id", "call_id", "name", "namespace", "arguments", "status"])?;
                if !item["call_id"].is_string() || item["arguments"].as_str()
                    .and_then(|s|super::json::parse(s.as_bytes()).ok()).is_none_or(|v|!v.is_object()) {
                    bail!("portable tool arguments must be a JSON object");
                }
            }
            "function_call_output" => {
                keys(item, &["type", "id", "call_id", "output", "status"])?;
                if !item["call_id"].is_string() {bail!("portable tool result id required");}
                text(&item["output"], &["input_text"])?;
            }
            _ => bail!("portable profile rejects opaque or unsupported history; explicit memory transition required"),
        }
    }
    Ok(())
}
/// Only after external validation: apply the parent's exact output allowance.
pub fn prepare(body: &mut Value, policy: &Value) -> Result<()> {
    body["max_output_tokens"] = policy["max_output_tokens"].clone();
    if policy["request_profile"]==OPENCODE_PROFILE && body["tool_choice"]=="none" {
        body[super::anthropic::TOOL_CHOICE_KEY]=json!("none");
    }
    if let Some(instructions) = body.get("instructions").cloned() {
        body["input"].as_array_mut().context("portable history required")?
            .insert(0,json!({"role":"developer","content":instructions}));
        body.as_object_mut().unwrap().remove("instructions");
    }
    Ok(())
}
fn validate_block_fields(block: &Value) -> Result<()> {
    let allowed: &[&str] = match block["type"].as_str() {
        Some("text") => &["type","text","citations"],
        Some("tool_use") => &["type","id","name","input","caller"],
        _ => bail!("opaque_native_block"),
    };
    keys(block,allowed).map_err(|_|err!("unexpected_native_fields"))?;
    // These documented values carry no citations or server-tool dependency.
    // All other metadata remains nonportable; never erase opaque semantics.
    if block["type"]=="text" && block.get("citations").is_some_and(|v|!v.is_null() && *v!=json!([]))
        || block["type"]=="tool_use" && block.get("caller").is_some_and(|v|*v!=json!({"type":"direct"})) {
        bail!("nonportable_native_metadata");
    }
    Ok(())
}

/// Run after credential inspection and usage settlement. Never erase opaque state.
pub fn project(result: &mut Value, body: &Value) -> Result<()> {
    // History::bind seals the parent request identity; reported model is metadata.
    let model = body["model"].clone();
    // Validate every block before removing any native binding. A rejected
    // response remains intact even if earlier blocks were otherwise portable.
    for item in result["output"].as_array().context("portable_output_missing")? {
        let (block, _) = super::anthropic::history::block(item,&model)
            .map_err(|_|err!("native_binding_invalid"))?.context("native_binding_missing")?;
        validate_block_fields(block)?;
        if item["type"]=="function_call" {
            let offered=body["tools"].as_array().is_some_and(|tools|tools.iter().any(|tool| {
                if let Some(entries)=tool["tools"].as_array() {
                    item.get("namespace")==tool.get("name") && entries.iter().any(|entry|entry["name"]==item["name"])
                } else {
                    item.get("namespace").is_none_or(Value::is_null) && tool["name"]==item["name"]
                }
            }));
            if !offered {bail!("unoffered_tool");}
        }
    }
    for item in result["output"].as_array_mut().unwrap() {
        item.as_object_mut().unwrap().remove(super::anthropic::history::KEY);
    }
    // This is a parent-generated Responses envelope, not the native vendor ID.
    // Native Messages collection supplies block IDs but no Responses response ID.
    static NEXT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
    let sequence=NEXT.fetch_add(1,std::sync::atomic::Ordering::Relaxed);
    result["id"]=json!(format!("hrns_portable_response_{}_{sequence}",std::process::id()));
    result["object"]=json!("response");
    Ok(())
}

/// Fixed shape categories only: never include provider keys, values, text or IDs.
/// Observations explain a refusal; they do not authorize projection of extra state.
pub fn rejection_shape(result: &Value, body: &Value) -> Value {
    for (index, item) in result["output"].as_array().into_iter().flatten().enumerate() {
        let Ok(Some((block, _))) = super::anthropic::history::block(item, &body["model"]) else { continue; };
        if validate_block_fields(block).is_ok() { continue; }
        let (kind, allowed): (&str, &[&str]) = match block["type"].as_str() {
            Some("text") => ("text", &["type", "text"]),
            Some("tool_use") => ("tool_use", &["type", "id", "name", "input"]),
            _ => ("opaque", &[]),
        };
        let extras: Vec<&str> = block.as_object().into_iter().flat_map(|v|v.keys())
            .map(String::as_str).filter(|key|!allowed.contains(key)).collect();
        if kind == "opaque" || !extras.is_empty() {
            let known = ["caller", "citations", "cache_control", "signature"];
            return json!({"block_index":index,"block_kind":kind,
                "extra_fields":{
                    "caller_present":extras.contains(&"caller"),
                    "citations_present":extras.contains(&"citations"),
                    "cache_control_present":extras.contains(&"cache_control"),
                    "signature_present":extras.contains(&"signature"),
                    "other_present":extras.iter().any(|key|!known.contains(key))}});
        }
    }
    json!({"block_kind":"not_classified"})
}

/// Only fixed categories reach an error receipt; never persist provider text,
/// field names, tool arguments or a dynamic parser error as a diagnostic.
pub fn rejection_code(error:&str)->&'static str {
    match error {
        "portable_output_missing"=>"portable_output_missing",
        "native_binding_invalid"=>"native_binding_invalid",
        "native_binding_missing"=>"native_binding_missing",
        "opaque_native_block"=>"opaque_native_block",
        "unexpected_native_fields"=>"unexpected_native_fields",
        "nonportable_native_metadata"=>"nonportable_native_metadata",
        "unoffered_tool"=>"unoffered_tool",
        _=>"unclassified_projection_failure",
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn policy() -> Value {json!({"request_profile":PROFILE,"model":"claude-fixture","effort":"high",
        "anthropic_thinking":"disabled","input_token_bound":200_000,"max_output_tokens":4096})}
    fn body() -> Value {json!({"model":"claude-fixture","reasoning":{"effort":"high"},"store":false,
        "stream":true,"include":["reasoning.encrypted_content"],"tool_choice":"auto","parallel_tool_calls":true,
        "input":[{"type":"message","role":"user","content":[{"type":"input_text","text":"Task"}]}],
        "tools":[{"type":"namespace","name":"mcp__hrns_eval","tools":[{"type":"function","name":"read",
            "description":"read a file","parameters":{"type":"object"}}]}]})}
    #[test]
    fn pi_profile_accepts_captured_native_settings_without_widening_codex() {
        let rows:Value=serde_json::from_str(include_str!("../../tests/fixtures/provider-recordings/pi-common-model-settings-20261115/requests.json")).unwrap();
        let mut p=policy();p["model"]=json!("claude-sonnet-4-6");p["request_profile"]=json!(PI_PROFILE);
        validate(&rows[0]["body"],&p).unwrap();
        let mut b=rows[0]["body"].clone();
        b["input"].as_array_mut().unwrap().extend([
            json!({"role":"assistant","type":"message","content":[{"type":"output_text","text":"Reading","annotations":[]}]}),
            json!({"type":"function_call","name":"read","call_id":"one","arguments":"{}"}),
            json!({"type":"function_call_output","call_id":"one","output":"receipt"})]);
        validate(&b,&p).unwrap();
        let mut sent=b.clone();prepare(&mut sent,&p).unwrap();
        assert_eq!(super::super::anthropic::request(&sent).unwrap()["tools"][1]["name"],"bash");
        p["request_profile"]=json!(PROFILE);assert!(validate(&b,&p).is_err());p["request_profile"]=json!(PI_PROFILE);
        for (path,value) in [("/max_output_tokens",json!(32)),("/tools/0/name",json!("foreign")),
            ("/input/2/content/0/annotations",json!([{"type":"opaque"}]))] {
            let mut bad=b.clone();*bad.pointer_mut(path).unwrap()=value;assert!(validate(&bad,&p).is_err());
        }
    }
    #[test]
    fn selected_opencode_tools_require_the_explicit_profile_and_parent_output_allowance() {
        let rows:Value=serde_json::from_str(include_str!("../../tests/fixtures/provider-recordings/opencode-selected-tools-20261115/requests.json")).unwrap();
        let mut p=policy();p["model"]=json!("claude-sonnet-4-6");p["request_profile"]=json!(OPENCODE_PROFILE);
        let b=rows[0]["body"].clone();validate(&b,&p).unwrap();
        let mut sent=b.clone();prepare(&mut sent,&p).unwrap();assert_eq!(sent["max_output_tokens"],4096);
        let wire=super::super::anthropic::request(&sent).unwrap();assert_eq!(wire["tools"][2]["name"],"shell");
        let mut final_request=b.clone();final_request["tool_choice"]=json!("none");
        validate(&final_request,&p).unwrap();prepare(&mut final_request,&p).unwrap();
        assert_eq!(super::super::anthropic::request(&final_request).unwrap()["tool_choice"],json!({"type":"none"}));
        for tool in [json!({"type":"function","name":"subagent","parameters":{}}),
            json!({"type":"function","name":"bash","parameters":{}})] {
            let mut bad=b.clone();bad["tools"].as_array_mut().unwrap().push(tool);assert!(validate(&bad,&p).is_err());
        }
        p["request_profile"]=json!(PI_PROFILE);assert!(validate(&b,&p).is_err());
    }
    #[test]
    fn exact_parent_output_and_instructions_are_applied_only_after_validation() {
        let p=policy(); let mut b=body(); b["instructions"]=json!("Parent instructions");
        validate(&b,&p).unwrap(); prepare(&mut b,&p).unwrap();
        b[super::super::anthropic::THINKING_KEY]=json!("disabled");
        let sent=super::super::anthropic::request(&b).unwrap();
        assert_eq!(sent["max_tokens"],4096); assert_eq!(sent["thinking"],json!({"type":"disabled"}));
        assert_eq!(sent["output_config"],json!({"effort":"high"}));
        assert_eq!(sent["system"][0]["text"],"Parent instructions");
        // Client-supplied output allowance cannot override the parent.
        let mut bad=body(); bad["max_output_tokens"]=json!(4096); assert!(validate(&bad,&p).is_err());
        for (key,value) in [("anthropic_thinking",json!("adaptive")),("input_token_bound",json!(null)),
            ("reasoning_summary",json!("auto")),("model",json!("gpt-fixture"))] {
            let mut bad=p.clone(); bad[key]=value; assert!(validate_policy(&bad).is_err());
        }
    }
    #[test]
    fn opaque_history_and_unsupported_semantics_never_get_silently_removed() {
        for item in [json!({"type":"reasoning","encrypted_content":"opaque"}),
            json!({"role":"assistant","content":"text","_hrns_anthropic_block":{}}),
            json!({"role":"user","content":[{"type":"input_image","image_url":"x"}]}),
            json!({"type":"function_call","name":"read","namespace":"mcp__hrns_eval","call_id":"x","arguments":"broken"})] {
            let mut b=body(); b["input"].as_array_mut().unwrap().push(item); assert!(validate(&b,&policy()).is_err());
        }
        for (key,value) in [("tool_choice",json!("none")),("parallel_tool_calls",json!(false)),
            ("reasoning",json!({"effort":"high","context":"all_turns"}))] {
            let mut b=body(); b[key]=value; assert!(validate(&b,&policy()).is_err());
        }
    }
    fn native_result(raw: Value, b: &Value) -> Value {
        let item=match raw["type"].as_str().unwrap() {
            "text"=>json!({"type":"message","role":"assistant","content":[{"type":"output_text","text":raw["text"]}]}),
            "tool_use"=>json!({"type":"function_call","call_id":raw["id"],"name":raw["name"],"arguments":raw["input"].to_string()}),
            "thinking"=>json!({"type":"reasoning","summary":[]}), _=>panic!(),
        };
        let mut item=item; item[super::super::anthropic::history::KEY]=json!({"block":raw});
        let mut outcome=super::super::stream::Outcome::Completed(json!({"model":"claude-fixture","output":[item]}));
        let sent=super::super::anthropic::request(b).unwrap();
        super::super::anthropic::history::bind(b,&sent,&mut outcome).unwrap();
        super::super::anthropic::annotate_namespaces(b,&mut outcome);
        match outcome {super::super::stream::Outcome::Completed(v)=>v,_=>panic!()}
    }
    #[test]
    fn text_and_namespaced_tool_continuations_survive_projection_without_opaque_state() {
        let mut b=body(); prepare(&mut b,&policy()).unwrap(); b[super::super::anthropic::THINKING_KEY]=json!("disabled");
        let mut result=native_result(json!({"type":"tool_use","id":"call1","name":"read","input":{"path":"README.md"}}),&b);
        project(&mut result,&b).unwrap();
        assert!(result["id"].as_str().unwrap().starts_with("hrns_portable_response_"));
        assert_eq!(result["object"],"response");
        let item=result["output"][0].clone();
        assert_eq!(item["namespace"],"mcp__hrns_eval"); assert!(item.get(super::super::anthropic::history::KEY).is_none());
        let mut next=body(); next["input"].as_array_mut().unwrap().extend([item,
            json!({"type":"function_call_output","call_id":"call1","output":[{"type":"input_text","text":"read receipt"}]})]);
        validate(&next,&policy()).unwrap(); prepare(&mut next,&policy()).unwrap();
        let sent=super::super::anthropic::request(&next).unwrap();
        assert_eq!(sent["messages"][1]["content"][0]["type"],"tool_use");
        assert_eq!(sent["messages"][2]["content"][0]["content"],"read receipt");
        let mut unknown=native_result(json!({"type":"tool_use","id":"foreign","name":"not_offered","input":{}}),&b);
        assert!(project(&mut unknown,&b).is_err());
        let mut spoofed=native_result(json!({"type":"tool_use","id":"spoofed","name":"read","input":{}}),&b);
        spoofed["output"][0]["namespace"]=json!("foreign");
        assert!(project(&mut spoofed,&b).is_err());
        let mut text=native_result(json!({"type":"text","text":"done"}),&b); project(&mut text,&b).unwrap();
        for raw in [json!({"type":"thinking","thinking":"private","signature":"signed"}),
            json!({"type":"text","text":"done","future_opaque_attribute":"do not discard"})] {
            let mut result=native_result(raw,&b); let original=result.clone();
            assert!(project(&mut result,&b).is_err()); assert_eq!(result,original);
        }
    }
    #[test]
    fn rejected_later_blocks_preserve_every_native_binding_and_report_only_fixed_categories() {
        let mut b=body();prepare(&mut b,&policy()).unwrap();
        b[super::super::anthropic::THINKING_KEY]=json!("disabled");
        let text=native_result(json!({"type":"text","text":"first"}),&b);
        let key=super::super::anthropic::history::KEY;
        for (raw,code) in [
            (json!({"type":"thinking","thinking":"private","signature":"secret"}),"opaque_native_block"),
            (json!({"type":"text","text":"last","secret-field":"secret-value"}),"unexpected_native_fields"),
            (json!({"type":"tool_use","id":"x","name":"secret-unoffered-tool","input":{}}),"unoffered_tool"),
        ] {
            let last=native_result(raw,&b);
            let mut combined=text.clone();
            combined["output"].as_array_mut().unwrap().push(last["output"][0].clone());
            let before=combined.clone();let error=project(&mut combined,&b).unwrap_err();
            assert_eq!(rejection_code(&error.to_string()),code);
            assert_eq!(combined,before);
            assert!(!error.to_string().contains("secret"));
        }
        for code in ["native_binding_missing","native_binding_invalid","portable_output_missing"] {
            let mut invalid=text.clone();
            match code {
                "native_binding_missing"=>{invalid["output"][0].as_object_mut().unwrap().remove(key);},
                "native_binding_invalid"=>invalid["output"][0][key]["model"]=json!("foreign-secret"),
                _=>invalid.as_object_mut().unwrap().remove("output").map(|_|()).unwrap(),
            }
            let before=invalid.clone();let error=project(&mut invalid,&b).unwrap_err();
            assert_eq!(rejection_code(&error.to_string()),code);assert_eq!(invalid,before);
        }
        assert_eq!(rejection_code("arbitrary-provider-secret"),"unclassified_projection_failure");
    }

    #[test]
    fn documented_empty_citations_and_direct_callers_roundtrip_as_plain_text_and_tools() {
        let mut b=body();prepare(&mut b,&policy()).unwrap();
        b[super::super::anthropic::THINKING_KEY]=json!("disabled");
        let from_stream=|raw:Value| {
            let mut start=raw.clone();
            let delta=if raw["type"]=="text" {
                start["text"]=json!("");json!({"type":"text_delta","text":raw["text"]})
            } else {
                start["input"]=json!({});json!({"type":"input_json_delta","partial_json":raw["input"].to_string()})
            };
            let events=[
                json!({"type":"message_start","message":{"model":"claude-fixture","usage":{"input_tokens":3,"cache_read_input_tokens":0,"cache_creation_input_tokens":0,"output_tokens":1}}}),
                json!({"type":"content_block_start","index":0,"content_block":start}),
                json!({"type":"content_block_delta","index":0,"delta":delta}),
                json!({"type":"content_block_stop","index":0}),
                json!({"type":"message_delta","delta":{"stop_reason":"end_turn"},"usage":{"output_tokens":2}}),
                json!({"type":"message_stop"})];
            let stream:String=events.iter().map(|e|format!("data: {e}\n\n")).collect();
            let mut outcome=super::super::anthropic::collect(std::io::Cursor::new(stream)).unwrap();
            let sent=super::super::anthropic::request(&b).unwrap();
            super::super::anthropic::history::bind(&b,&sent,&mut outcome).unwrap();
            super::super::anthropic::annotate_namespaces(&b,&mut outcome);
            match outcome {super::super::stream::Outcome::Completed(v)=>v,_=>panic!()}
        };
        for citations in [Value::Null,json!([])] {
            let mut text=from_stream(json!({"type":"text","text":"done","citations":citations}));
            project(&mut text,&b).unwrap();
            assert_eq!(text["output"][0]["content"][0]["text"],"done");
            let mut next=body();next["input"].as_array_mut().unwrap().push(text["output"][0].clone());
            validate(&next,&policy()).unwrap();prepare(&mut next,&policy()).unwrap();
            let sent=super::super::anthropic::request(&next).unwrap();
            assert_eq!(sent["messages"][1]["content"][0],json!({"type":"text","text":"done","cache_control":{"type":"ephemeral"}}));
        }
        let mut tool=from_stream(json!({"type":"tool_use","id":"call1","name":"read",
            "input":{"path":"README.md"},"caller":{"type":"direct"}}));
        project(&mut tool,&b).unwrap();
        let mut next=body();next["input"].as_array_mut().unwrap().extend([tool["output"][0].clone(),
            json!({"type":"function_call_output","call_id":"call1","output":"receipt"})]);
        validate(&next,&policy()).unwrap();prepare(&mut next,&policy()).unwrap();
        let sent=super::super::anthropic::request(&next).unwrap();
        assert_eq!(sent["messages"][1]["content"][0],json!({"type":"tool_use","id":"call1","name":"read","input":{"path":"README.md"}}));
        assert_eq!(sent["messages"][2]["content"][0]["tool_use_id"],"call1");
    }

    #[test]
    fn citations_and_non_direct_or_extended_callers_are_rejected_without_mutation() {
        let mut b=body();prepare(&mut b,&policy()).unwrap();
        b[super::super::anthropic::THINKING_KEY]=json!("disabled");
        let first=native_result(json!({"type":"text","text":"first","citations":null}),&b);
        for raw in [
            json!({"type":"text","text":"last","citations":[{"cited_text":"secret"}]}),
            json!({"type":"text","text":"last","citations":{}}),
            json!({"type":"text","text":"last","citations":false}),
            json!({"type":"tool_use","id":"x","name":"read","input":{},"caller":null}),
            json!({"type":"tool_use","id":"x","name":"read","input":{},"caller":{"type":"code_execution_20260120","tool_id":"secret"}}),
            json!({"type":"tool_use","id":"x","name":"read","input":{},"caller":{"type":"direct","future":"secret"}}),
        ] {
            let mut result=first.clone();let last=native_result(raw,&b);
            result["output"].as_array_mut().unwrap().push(last["output"][0].clone());
            let original=result.clone();let error=project(&mut result,&b).unwrap_err();
            assert_eq!(rejection_code(&error.to_string()),"nonportable_native_metadata");
            assert_eq!(rejection_shape(&result,&b)["block_index"],1);
            assert_eq!(result,original);assert!(!error.to_string().contains("secret"));
        }
    }

    #[test]
    fn refusal_shape_never_records_dynamic_keys_or_values_and_does_not_relax_projection() {
        let mut b=body();prepare(&mut b,&policy()).unwrap();
        b[super::super::anthropic::THINKING_KEY]=json!("disabled");
        for (raw,kind,field) in [
            (json!({"type":"text","text":"secret-text","citations":["secret-citation"]}),"text","citations_present"),
            (json!({"type":"tool_use","id":"secret-id","name":"read","input":{},"caller":{"type":"secret-caller"}}),"tool_use","caller_present"),
            (json!({"type":"text","text":"secret-text","secret-dynamic-key":"secret-value"}),"text","other_present"),
        ] {
            let mut result=native_result(raw,&b);let original=result.clone();
            assert!(project(&mut result,&b).is_err());assert_eq!(result,original);
            let shape=rejection_shape(&result,&b);
            assert_eq!(shape["block_kind"],kind);assert_eq!(shape["extra_fields"][field],true);
            assert!(!shape.to_string().contains("secret"));
        }
    }

    #[test]
    fn projection_uses_the_request_model_for_history_binding_not_provider_metadata() {
        let mut b=body();prepare(&mut b,&policy()).unwrap();
        b[super::super::anthropic::THINKING_KEY]=json!("disabled");
        for raw in [json!({"type":"text","text":"done"}),
            json!({"type":"tool_use","id":"one","name":"read","input":{"path":"README.md"}})] {
            let mut result=native_result(raw,&b);
            result["model"]=json!("provider-reported-revision");
            let mut foreign=result.clone();
            foreign["output"][0][super::super::anthropic::history::KEY]["model"]=json!("foreign-request");
            let original=foreign.clone();
            assert_eq!(rejection_code(&project(&mut foreign,&b).unwrap_err().to_string()),"native_binding_invalid");
            assert_eq!(foreign,original);
            project(&mut result,&b).unwrap();
            assert_eq!(result["model"],"provider-reported-revision");
            assert!(result["output"][0].get(super::super::anthropic::history::KEY).is_none());
        }
    }

}
