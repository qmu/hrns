//! Explicit profiles for pinned OpenCode clients; never inferred from request tools.
use crate::error::{Context, Result};
use serde_json::{Value, json};
use std::collections::BTreeSet;
pub const CODEX: &str = "codex-native-v1";
pub const CODEX_MCP: &str = "codex-common-mcp-v1";
const CODEX_MCP_FUNCTIONS: &[&str] = &["list_mcp_resources", "list_mcp_resource_templates", "read_mcp_resource", "request_user_input", "request_user_input_async"];
fn common_mcp_tool(space: &str, name: &str) -> bool {
    match space {
        "mcp__hrns_eval" => matches!(name, "read" | "write" | "exec"),
        "clock" => matches!(name, "sleep" | "curr_time"),
        _ => false,
    }
}
const CODEX_FUNCTIONS: &[&str] = &[
    "exec_command",
    "write_stdin",
    "request_user_input",
    "request_user_input_async",
];
const CODEX_NAMESPACES: &[&str] = &["clock", "multi_agent_v1"];
const CODEX_CODE_FUNCTIONS: &[&str] = &["wait", "request_user_input", "request_user_input_async"];
const CODEX_CODE_COLLABORATION: &[&str] = &["followup_task", "interrupt_agent", "list_agents", "send_message", "spawn_agent", "wait_agent"];
pub const MCP: &str = "opencode-mcp-v2";
pub const NATIVE: &str = "opencode-native-v1";
const MCP_NAMES: &[&str] = &[
    "hrns_eval_read",
    "hrns_eval_list",
    "hrns_eval_search",
    "hrns_eval_write",
    "hrns_eval_edit",
    "hrns_eval_exec",
    "hrns_eval_result_read",
];
const NATIVE_NAMES: &[&str] = &[
    "glob",
    "grep",
    "patch",
    "read",
    "shell",
    "skill",
    "subagent",
    "webfetch",
    "websearch",
    "execute",
];

pub fn select(policy: &mut Value, profile: &str) -> Result<()> {
    if super::portable::profile(profile) {
        if !policy["model"].as_str().is_some_and(super::anthropic::is_model)
            || policy.get("models").is_some() || policy.get("efforts").is_some()
            || policy.get("reasoning_summary").is_some() {bail!("portable profile requires a single Claude model and no summary");}
        policy["request_profile"]=json!(profile); return Ok(());
    }
    if profile == super::messages::PROFILE {
        if !policy["model"].as_str().is_some_and(super::anthropic::is_model)
            || policy.get("models").is_some() || policy.get("efforts").is_some() {bail!("native Messages requires a single Claude model");}
        policy["request_profile"]=json!(profile);return Ok(());
    }
    if profile == "hrns-strict-v1" {
        policy
            .as_object_mut()
            .context("policy object required")?
            .remove("request_profile");
        return Ok(());
    }
    if !matches!(profile, MCP | NATIVE | CODEX | CODEX_MCP)
        || policy.get("models").is_some()
        || policy.get("efforts").is_some()
        || policy.get("text_verbosity").is_some_and(|v| v != "low")
    {
        bail!("unsupported client profile or profile policy")
    }
    policy["request_profile"] = json!(profile);
    Ok(())
}
pub fn validate(body: &Value, policy: &Value) -> Result<()> {
    let names = match policy["request_profile"].as_str() {
        Some(MCP) => MCP_NAMES,
        Some(NATIVE) => NATIVE_NAMES,
        Some(CODEX) => CODEX_FUNCTIONS,
        Some(CODEX_MCP) => CODEX_MCP_FUNCTIONS,
        _ => bail!("unsupported client profile"),
    };
    let common_mcp = policy["request_profile"] == CODEX_MCP;
    let codex = policy["request_profile"] == CODEX || common_mcp;
    let fields = body.as_object().context("request object required")?;
    if fields.keys().any(|key| {
        !((codex && key == "client_metadata")
            || matches!(
                key.as_str(),
                "model"
                    | "input"
                    | "tools"
                    | "reasoning"
                    | "store"
                    | "stream"
                    | "include"
                    | "instructions"
                    | "prompt_cache_key"
                    | "prompt_cache_options"
                    | "text"
                    | "tool_choice"
                    | "parallel_tool_calls"
            ))
    }) {
        bail!("unsupported native request fields")
    }
    crate::prompt_cache::validate(body)?;
    let mut reasoning = json!({"effort":policy["effort"]});
    if let Some(summary) = policy.get("reasoning_summary") { reasoning["summary"] = summary.clone(); }
    let mut all_turns = reasoning.clone();
    all_turns["context"] = json!("all_turns");
    if body.get("model") != policy.get("model")
        || !(body["reasoning"] == reasoning || codex && body["reasoning"] == all_turns)
    {
        bail!("native model or reasoning differs from policy")
    }
    if body["store"] != false
        || body["stream"] != true
        || body["include"] != json!(["reasoning.encrypted_content"])
    {
        bail!("native request must use explicit stateless streaming")
    }
    if body.get("instructions").is_some_and(|v| !v.is_string()) {
        bail!("invalid native instructions")
    }
    if body
        .get("prompt_cache_key")
        .is_some_and(|v| v.as_str().is_none_or(|s| s.chars().count() > 128))
    {
        bail!("invalid native cache key")
    }
    if body
        .get("text")
        .is_some_and(|v| *v != json!({"verbosity":"low"}))
        || policy
            .get("text_verbosity")
            .is_some_and(|v| body.get("text") != Some(&json!({"verbosity":v})))
    {
        bail!("unsupported native text setting")
    }
    if body
        .get("tool_choice")
        .is_some_and(|v| !matches!(v.as_str(), Some("auto" | "none")))
    {
        bail!("unsupported native tool selection")
    }
    if body
        .get("parallel_tool_calls")
        .is_some_and(|v| !v.is_boolean())
    {
        bail!("invalid native parallel tool setting")
    }
    if codex && let Some(metadata) = body.get("client_metadata") {
        let metadata = metadata
            .as_object()
            .context("invalid native client metadata")?;
        if metadata.len() > 32
            || metadata.iter().any(|(key, value)| {
                key.chars().count() > 64
                    || !(value.is_boolean()
                        || value.is_i64()
                        || value.is_u64()
                        || value
                            .as_str()
                            .is_some_and(|text| text.chars().count() <= 2048))
            })
        {
            bail!("invalid native client metadata")
        }
    }
    let history = body["input"]
        .as_array()
        .context("native history array required")?;
    let empty = Vec::new();
    let tools = match body.get("tools") {
        None => &empty,
        Some(v) => v.as_array().context("native tools array required")?,
    };
    let mut seen = BTreeSet::new();
    for tool in tools {
        let object = tool.as_object().context("native tool definition")?;
        let name = tool["name"].as_str().context("native tool name")?;
        if !seen.insert(name) {
            bail!("duplicate native tool")
        }
        if codex {
            if common_mcp { validate_common_mcp_tool(tool)?; } else { validate_codex_tool(tool)?; }
        } else if object.keys().any(|key| {
            !matches!(
                key.as_str(),
                "type" | "name" | "description" | "parameters" | "strict"
            )
        }) || tool["type"] != "function"
            || !names.contains(&name)
            || !tool["parameters"].is_object()
        {
            bail!("native profile allows only named client functions")
        }
    }
    let mut additional_tools = false;
    let mut code_tools = BTreeSet::new();
    for (index, item) in history.iter().enumerate() {
        let object = item.as_object().context("native history item")?;
        let kind = match item.get("type") {
            None => "message",
            Some(v) => v.as_str().context("native history type")?,
        };
        if common_mcp && matches!(kind, "additional_tools" | "custom_tool_call" | "custom_tool_call_output") {
            bail!("common MCP profile rejects native custom/code tools");
        }
        if kind == "additional_tools" && codex {
            if additional_tools || index != 0 {
                bail!("Codex additional tools must occur once at the beginning")
            }
            code_tools = validate_codex_additional_tools(item)?;
            additional_tools = true;
            continue;
        }
        if object.contains_key("tools")
            || !(matches!(
                kind,
                "message" | "reasoning" | "function_call" | "function_call_output"
            ) || codex && matches!(kind, "custom_tool_call" | "custom_tool_call_output"))
        {
            bail!("unsupported native history item")
        }
        if kind == "function_call" {
            let name = item["name"]
                .as_str()
                .context("unsupported native history function")?;
            let namespace = item.get("namespace").filter(|value| !value.is_null());
            if namespace.is_some_and(|value| {
                !codex || value.as_str().is_none_or(|space| {
                    if common_mcp {
                        !common_mcp_tool(space, name)
                    } else if additional_tools {
                        !code_tools.contains(&format!("{space}.{name}"))
                    } else {
                        !CODEX_NAMESPACES.contains(&space)
                    }
                })
            }) || namespace.is_none() && !names.contains(&name)
            {
                bail!("unsupported native history function")
            }
        }
        if kind == "custom_tool_call" && !matches!(item["name"].as_str(), Some("apply_patch" | "exec")) {
            bail!("unsupported native custom history")
        }
        if kind == "custom_tool_call" && item["name"] == "exec" && !code_tools.contains("functions.exec") {
            bail!("Codex exec history requires pinned additional tools")
        }
    }
    Ok(())
}

fn validate_codex_additional_tools(item: &Value) -> Result<BTreeSet<String>> {
    let object = item.as_object().context("invalid Codex additional tools")?;
    if object.keys().any(|key| !matches!(key.as_str(), "type" | "id" | "role" | "tools"))
        || item["role"] != "developer"
        || item["id"].as_str().is_none_or(|id| id.is_empty() || id.len() > 128)
    {
        bail!("invalid Codex additional tools envelope")
    }
    let groups = item["tools"].as_array().context("Codex additional tool groups required")?;
    if groups.len() > 3 { bail!("too many Codex additional tool groups") }
    let mut seen_groups = BTreeSet::new();
    let mut catalog = BTreeSet::new();
    for group in groups {
        let object = group.as_object().context("invalid Codex additional tool group")?;
        let name = group["name"].as_str().context("Codex additional tool group name")?;
        if object.keys().any(|key| !matches!(key.as_str(), "type" | "name" | "description" | "tools"))
            || group["type"] != "namespace" || !seen_groups.insert(name)
        {
            bail!("invalid Codex additional tool group")
        }
        let allowed: &[&str] = match name {
            "functions" => CODEX_CODE_FUNCTIONS,
            "clock" => &["sleep"],
            "collaboration" => CODEX_CODE_COLLABORATION,
            _ => bail!("unsupported Codex additional tool group"),
        };
        let tools = group["tools"].as_array().context("Codex additional tools required")?;
        if tools.len() > 6 { bail!("too many Codex additional tools") }
        let mut seen = BTreeSet::new();
        for tool in tools {
            let tool_name = tool["name"].as_str().context("Codex additional tool name")?;
            if !seen.insert(tool_name) { bail!("duplicate Codex additional tool") }
            if name == "functions" && tool_name == "exec" {
                if tool["type"] != "custom"
                    || tool.as_object().is_none_or(|object| object.keys().any(|key| !matches!(key.as_str(), "type" | "name" | "description" | "format")))
                    || tool["format"]["type"] != "grammar"
                    || tool["format"]["syntax"] != "lark"
                    || !tool["format"]["definition"].is_string()
                {
                    bail!("invalid Codex exec tool")
                }
            } else if !allowed.contains(&tool_name)
                || tool["type"] != "function"
                || tool.as_object().is_none_or(|object| object.keys().any(|key| !matches!(key.as_str(), "type" | "name" | "description" | "parameters" | "strict")))
                || !tool["parameters"].is_object()
            {
                bail!("unsupported Codex additional tool")
            }
            catalog.insert(format!("{name}.{tool_name}"));
        }
    }
    Ok(catalog)
}

fn validate_common_mcp_tool(tool: &Value) -> Result<()> {
    let fields = tool.as_object().context("common MCP tool object required")?;
    let name = tool["name"].as_str().context("common MCP tool name required")?;
    let valid = match tool["type"].as_str() {
        Some("function") => CODEX_MCP_FUNCTIONS.contains(&name)
            && fields.keys().all(|k| matches!(k.as_str(), "type" | "name" | "description" | "parameters" | "strict"))
            && tool["parameters"].is_object(),
        Some("namespace") => {
            let mut seen = BTreeSet::new();
            fields.keys().all(|k| matches!(k.as_str(), "type" | "name" | "description" | "tools"))
                && tool["tools"].as_array().is_some_and(|tools| !tools.is_empty() && tools.len() <= 3 && tools.iter().all(|entry| {
                    let Some(entry_name) = entry["name"].as_str() else { return false };
                    common_mcp_tool(name, entry_name) && seen.insert(entry_name)
                        && entry["type"] == "function" && entry["parameters"].is_object()
                        && entry.as_object().is_some_and(|fields| fields.keys().all(|k| matches!(k.as_str(), "type" | "name" | "description" | "parameters" | "strict")))
                }))
        }
        _ => false,
    };
    if !valid { bail!("common MCP profile allows only pinned read/write/exec and local helper tools"); }
    Ok(())
}

fn validate_codex_tool(tool: &Value) -> Result<()> {
    let object = tool.as_object().context("invalid Codex tool")?;
    let name = tool["name"].as_str().context("invalid Codex tool name")?;
    let valid = match tool["type"].as_str() {
        Some("function") => {
            object.keys().all(|key| {
                matches!(
                    key.as_str(),
                    "type" | "name" | "description" | "parameters" | "strict"
                )
            }) && CODEX_FUNCTIONS.contains(&name)
                && tool["parameters"].is_object()
        }
        Some("custom") => {
            object
                .keys()
                .all(|key| matches!(key.as_str(), "type" | "name" | "description" | "format"))
                && name == "apply_patch"
        }
        Some("namespace") => {
            object
                .keys()
                .all(|key| matches!(key.as_str(), "type" | "name" | "description" | "tools"))
                && CODEX_NAMESPACES.contains(&name)
                && tool["tools"].as_array().is_some_and(|tools| {
                    tools.iter().all(|entry| {
                        entry.as_object().is_some_and(|object| {
                            object.keys().all(|key| {
                                matches!(
                                    key.as_str(),
                                    "type" | "name" | "description" | "parameters" | "strict"
                                )
                            })
                        }) && entry["type"] == "function"
                            && entry["name"]
                                .as_str()
                                .is_some_and(|name| (1..=64).contains(&name.chars().count()))
                    })
                })
        }
        _ => false,
    };
    if !valid {
        bail!("native profile allows only pinned Codex client tools")
    }
    Ok(())
}

pub fn message_only(body: &Value, response: &Value) -> bool {
    body["tool_choice"] != "none"
        || response["output"].as_array().is_some_and(|items| {
            items
                .iter()
                .all(|item| matches!(item["type"].as_str(), Some("message" | "reasoning")))
        })
}

#[cfg(test)]
mod tests {
    #[test]
    fn common_codex_mcp_accepts_retained_frames_without_widening_native_profile() {
        let rows: serde_json::Value = serde_json::from_str(include_str!("../../tests/fixtures/provider-recordings/codex-mcp-restricted-intervals-20261113/requests.json")).unwrap();
        let mut policy = super::super::inference::policy("gpt-6-luna", "low", Some("low"), 8, 2_000_000, 10).unwrap();
        super::select(&mut policy, super::CODEX).unwrap();
        assert!(super::validate(&rows[0]["body"], &policy).is_err());
        super::select(&mut policy, super::CODEX_MCP).unwrap();
        for row in rows.as_array().unwrap() { super::validate(&row["body"], &policy).unwrap(); }
        for replacement in [serde_json::json!({"type":"function","name":"exec_command","parameters":{}}),
            serde_json::json!({"type":"custom","name":"apply_patch"}),
            serde_json::json!({"type":"namespace","name":"mcp__foreign","tools":[]})] {
            let mut body = rows[0]["body"].clone(); body["tools"].as_array_mut().unwrap().push(replacement);
            assert!(super::validate(&body, &policy).is_err());
        }
        let mut body = rows[3]["body"].clone();
        let call = body["input"].as_array_mut().unwrap().iter_mut().find(|v| v["type"] == "function_call").unwrap();
        call["name"] = serde_json::json!("delete");
        assert!(super::validate(&body, &policy).is_err());
        let mut body = rows[0]["body"].clone();
        let group = body["tools"].as_array_mut().unwrap().iter_mut().find(|v| v["name"] == "mcp__hrns_eval").unwrap();
        group["tools"][0]["parameters"] = serde_json::Value::Null;
        assert!(super::validate(&body, &policy).is_err());
    }
    use super::*;
    fn body() -> Value {
        json!({"model":"test","reasoning":{"effort":"low"},"store":false,"stream":true,"include":["reasoning.encrypted_content"],"instructions":"trusted","text":{"verbosity":"low"},"prompt_cache_key":"cache","input":[{"role":"user","content":"read"},{"type":"reasoning","encrypted_content":"opaque"},{"type":"function_call","name":"hrns_eval_read","namespace":null,"arguments":"{}"},{"type":"function_call_output","output":"observed"}],"tools":[{"type":"function","name":"hrns_eval_read","parameters":{"type":"object"},"strict":false}]})
    }
    #[test]
    fn profile_identity_is_explicit_and_values_are_preserved() {
        let mut policy = json!({"model":"test","effort":"low"});
        select(&mut policy, MCP).unwrap();
        let input = body();
        let original = input.clone();
        validate(&input, &policy).unwrap();
        assert_eq!(input, original);
        let mut native = input.clone();
        native["tools"][0]["name"] = json!("shell");
        native["input"] = json!([]);
        assert!(validate(&native, &policy).is_err());
        select(&mut policy, NATIVE).unwrap();
        validate(&native, &policy).unwrap();
        assert!(validate(&input, &policy).is_err());
        assert!(select(&mut policy, "guessed").is_err());
    }
    #[test]
    fn native_profile_accepts_only_the_bounded_cache_transport_policy() {
        let mut policy=json!({"model":"test","effort":"low"});select(&mut policy,MCP).unwrap();
        let mut input=body();input["prompt_cache_options"]=json!({"mode":"implicit"});
        input["input"][0]["content"]=json!([{"type":"input_text","text":"read",
            "prompt_cache_breakpoint":{"mode":"explicit"}}]);
        let original=input.clone();validate(&input,&policy).unwrap();assert_eq!(input,original);
        input["prompt_cache_options"]["ttl"]=json!("12h");assert!(validate(&input,&policy).is_err());
        input=original;input["input"][0]["content"][0]["prompt_cache_breakpoint"]["ttl"]=json!("12h");
        assert!(validate(&input,&policy).is_err());
    }
    #[test]
    fn profile_cannot_widen_model_tools_history_or_message_only_output() {
        let mut policy = json!({"model":"test","effort":"low"});
        select(&mut policy, MCP).unwrap();
        for changes in [
            json!({"model":"other"}),
            json!({"reasoning":{"effort":"high"}}),
            json!({"store":true}),
            json!({"stream":false}),
            json!({"previous_response_id":"hidden"}),
            json!({"instructions":null}),
            json!({"text":{"verbosity":"high"}}),
            json!({"parallel_tool_calls":1}),
            json!({"tool_choice":"required"}),
            json!({"input":[{"type":null}]}),
            json!({"input":[{"tools":[]}]}),
            json!({"input":[{"type":"function_call","name":"shell"}]}),
            json!({"tools":[{"type":"web_search"}]}),
        ] {
            let mut input = body();
            input
                .as_object_mut()
                .unwrap()
                .extend(changes.as_object().unwrap().clone());
            assert!(validate(&input, &policy).is_err());
        }
        let mut input = body();
        let duplicate = input["tools"][0].clone();
        input["tools"].as_array_mut().unwrap().push(duplicate);
        assert!(validate(&input, &policy).is_err());
        input = body();
        input["tool_choice"] = json!("none");
        validate(&input, &policy).unwrap();
        assert!(message_only(
            &input,
            &json!({"output":[{"type":"message"},{"type":"reasoning"}]})
        ));
        assert!(!message_only(
            &input,
            &json!({"output":[{"type":"function_call"}]})
        ));
    }
}
