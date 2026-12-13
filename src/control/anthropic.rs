//! Anthropic Messages route for the broker. The child keeps speaking the
//! Responses shape; the parent translates a validated request into a Messages
//! request and the Messages SSE stream back into a completed Responses value,
//! so Minimum, Standard and Full need no provider-specific code.

use super::stream::Outcome;
use crate::error::{Context, Result};

use serde_json::{Map, Value, json};
use std::io::BufRead;

pub const ENDPOINT: &str = "https://api.anthropic.com/v1/messages";
pub const VERSION: &str = "2023-06-01";
const LIMIT: usize = 8 * 1024 * 1024;
pub(crate) mod history;

pub fn is_model(model: &str) -> bool { model.starts_with("claude-") }

pub(super) fn text_of(content: &Value) -> String {
    match content {
        Value::String(text) => text.clone(),
        Value::Array(parts) => parts.iter()
            .filter_map(|part| part.get("text").and_then(Value::as_str))
            .collect::<Vec<_>>().join("\n"),
        _ => String::new(),
    }
}

/// Responses `input_image` blocks with a base64 data URL, as Anthropic image blocks.
fn images_of(content: &Value) -> Vec<Value> {
    content.as_array().into_iter().flatten().filter(|part| part["type"] == "input_image").filter_map(|part| {
        let (head, data) = part["image_url"].as_str()?.strip_prefix("data:")?.split_once(";base64,")?;
        Some(json!({"type":"image","source":{"type":"base64","media_type":head,"data":data}}))
    }).collect()
}

/// Cache counts in Responses terms; a count the provider did not report stays absent.
fn cache_details(usage: &Value) -> Value {
    let mut details = Map::new();
    for (from, to) in [("cache_read_input_tokens", "cached_tokens"), ("cache_creation_input_tokens", "cache_write_tokens")] {
        if let Some(count) = usage[from].as_u64() { details.insert(to.into(), json!(count)); }
    }
    Value::Object(details)
}

/// Missing provider counts stay unknown. In particular, absent cache counters
/// cannot establish a complete input or total and must not release a reservation.
fn response_usage(usage: &Value) -> Result<Value> {
    let empty = Map::new();
    let fields = if usage.is_null() { &empty } else { usage.as_object().context("provider usage object required")? };
    let count = |key: &str| -> Result<Option<u64>> {
        fields.get(key).map(|v| v.as_u64().context("invalid provider usage count")).transpose()
    };
    let (input, read, written, output) = (count("input_tokens")?, count("cache_read_input_tokens")?,
        count("cache_creation_input_tokens")?, count("output_tokens")?);
    let mut result = json!({"input_tokens_details":cache_details(usage)});
    if let Some(output) = output { result["output_tokens"] = json!(output); }
    if let (Some(input), Some(read), Some(written)) = (input, read, written) {
        let input = input.checked_add(read).and_then(|n| n.checked_add(written)).context("provider usage overflow")?;
        result["input_tokens"] = json!(input);
        if let Some(output) = output {
            result["total_tokens"] = json!(input.checked_add(output).context("provider usage overflow")?);
        }
    }
    // These are native 5m/1h counts, never Responses 30m/12h cache prices.
    if let Some(split) = fields.get("cache_creation").filter(|value| !value.is_null()) {
        let split = split.as_object().context("invalid native cache lifetime")?;
        if split.len() != 2 { bail!("invalid native cache lifetime"); }
        let short = split.get("ephemeral_5m_input_tokens").and_then(Value::as_u64).context("invalid native cache lifetime")?;
        let long = split.get("ephemeral_1h_input_tokens").and_then(Value::as_u64).context("invalid native cache lifetime")?;
        if Some(short.checked_add(long).context("provider usage overflow")?) != written {
            bail!("native cache lifetime counts disagree");
        }
        result["input_tokens_details"]["cache_write_5m_tokens"] = json!(short);
        result["input_tokens_details"]["cache_write_1h_tokens"] = json!(long);
    }
    Ok(result)
}

fn merge_usage(usage: &mut Value, update: &Value, partial: bool) -> Result<()> {
    let fields = update.as_object().context("provider usage object required")?;
    for key in ["input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens"] {
        if let Some(value) = fields.get(key) {
            if partial && value.is_null() && key != "output_tokens" { continue; }
            let count = value.as_u64().context("invalid provider usage count")?;
            if usage.get(key).and_then(Value::as_u64).is_some_and(|before| count < before) {
                bail!("provider usage regressed");
            }
            usage[key] = value.clone();
        }
    }
    if let Some(value) = fields.get("cache_creation")
        && (!partial || !value.is_null()) { usage["cache_creation"] = value.clone(); }
    Ok(())
}

// Parent-injected only; strict client admission rejects this field.
pub const THINKING_KEY: &str = "_hrns_anthropic_thinking";
pub const TOOL_CHOICE_KEY: &str = "_hrns_anthropic_tool_choice";
fn thinking(body: &Value) -> Result<Option<Value>> {
    body.get(THINKING_KEY).map(|mode| {
        if !matches!(mode.as_str(), Some("adaptive" | "disabled")) {
            bail!("unsupported parent Anthropic thinking mode");
        }
        Ok(json!({"type":mode}))
    }).transpose()
}

pub fn request_effort(body: &Value) -> Result<Option<&str>> {
    let Some(reasoning) = body.get("reasoning") else { return Ok(None) };
    let reasoning = reasoning.as_object().context("Anthropic reasoning object required")?;
    if reasoning.len() != 1 {
        bail!("Anthropic route supports effort only; reasoning summary is unsupported");
    }
    let effort = reasoning.get("effort").and_then(Value::as_str).context("Anthropic effort required")?;
    if !crate::effort::valid(effort) || effort=="default" {
        bail!("unsupported Anthropic effort; not downgraded");
    }
    Ok(Some(effort))
}

/// Responses request → Messages request. Foreign provider-private reasoning is
/// dropped; native blocks retain their model/prefix binding. The newest
/// message carry cache breakpoints so the append-only prompt is reused. When the
/// newest blocks are harness notes, which may be dropped from the next request,
/// the newest other block carries a breakpoint too. That is at most four, the
/// API's limit. Top-level automatic caching would mark only the last block.
pub fn request(body: &Value) -> Result<Value> {
    let input = body["input"].as_array().context("input must be an array")?;
    let system = input.iter().filter(|item|matches!(item["role"].as_str(),Some("system"|"developer")))
        .map(|item|text_of(&item["content"])).collect::<Vec<_>>().join("\n\n");
    let system = if system.is_empty() { Value::Null } else { json!([{"type":"text","text":system,"cache_control":{"type":"ephemeral"}}]) };
    let mut tools: Vec<Value> = cli_tools(body).into_iter().filter_map(|(_, tool)| {
        Some(json!({"name":tool["name"].as_str()?,"description":tool["description"].as_str().unwrap_or(""),
            "input_schema":tool.get("parameters").cloned().unwrap_or_else(|| json!({"type":"object"}))}))
    }).collect();
    if let Some(last) = tools.last_mut() { last["cache_control"] = json!({"type":"ephemeral"}); }
    let tools = if tools.is_empty() { Value::Null } else { json!(tools) };
    let thinking = thinking(body)?;
    let mut prefix = history::Prefix::with_thinking(&system,&tools,thinking.as_ref())?;
    let mut messages: Vec<(String, Vec<Value>)> = Vec::new();
    let mut push = |role: &str, block: Value, expected: Option<&str>| -> Result<()> {
        if messages.is_empty() && role != "user" {
            let initial=json!({"type":"text","text":"Continue."});
            prefix.add("user",&initial)?; messages.push(("user".into(),vec![initial]));
        }
        if expected.is_some_and(|expected|expected!=prefix.digest()) {
            bail!("署名付きセッションの送信内容が変わったため、/new で新しいセッションを始めてください。");
        }
        prefix.add(role,&block)?;
        match messages.last_mut() {
            Some((last, blocks)) if last == role => blocks.push(block),
            _ => messages.push((role.to_owned(), vec![block])),
        }
        Ok(())
    };
    for item in input {
        if let Some((block,digest)) = history::block(item,&body["model"])? {
            push("assistant",block.clone(),Some(digest))?; continue;
        }
        match (item["type"].as_str(), item["role"].as_str()) {
            (Some("reasoning"), _) => {}
            (Some("function_call"), _) => {
                let arguments = item["arguments"].as_str().unwrap_or("{}");
                let input = serde_json::from_str::<Value>(arguments).ok().filter(Value::is_object)
                    .unwrap_or_else(|| json!({}));
                push("assistant", json!({"type":"tool_use","id":item["call_id"],"name":item["name"],"input":input}),None)?;
            }
            (Some("function_call_output"), _) => {
                let output = match &item["output"] { Value::String(text) => text.clone(), other => text_of(other) };
                let images = images_of(&item["output"]);
                let content = if images.is_empty() { json!(output) } else {
                    let mut blocks = vec![json!({"type":"text","text":output})];
                    blocks.extend(images);
                    Value::Array(blocks)
                };
                push("user", json!({"type":"tool_result","tool_use_id":item["call_id"],"content":content}),None)?;
            }
            (_, Some("system" | "developer")) => {},
            (_, Some(role @ ("user" | "assistant"))) => {
                let text = text_of(&item["content"]);
                if !text.is_empty() { push(role, json!({"type":"text","text":text}),None)?; }
                for image in images_of(&item["content"]) { push(role, image, None)?; }
            }
            _ => bail!("unsupported input item for the Anthropic route"),
        }
    }
    if messages.is_empty() {
        messages.insert(0, ("user".into(), vec![json!({"type":"text","text":"Continue."})]));
    }
    let eligible = |block:&Value| !matches!(block["type"].as_str(),Some("thinking"|"redacted_thinking"));
    if let Some(last) = messages.iter_mut().rev().flat_map(|(_,blocks)|blocks.iter_mut().rev()).find(|block|eligible(block)) {
        last["cache_control"] = json!({"type":"ephemeral"});
    }
    let note = |block: &Value| block["text"].as_str().is_some_and(|text| text.starts_with("<harness_note>"));
    if messages.last().and_then(|(_, blocks)| blocks.last()).is_some_and(note)
        && let Some(stable) = messages.iter_mut().rev().flat_map(|(_, blocks)| blocks.iter_mut().rev()).find(|block| !note(block) && eligible(block)) {
        stable["cache_control"] = json!({"type":"ephemeral"});
    }
    let mut out = Map::new();
    out.insert("model".into(), body["model"].clone());
    out.insert("max_tokens".into(), json!(body["max_output_tokens"].as_u64().unwrap_or(8192)));
    out.insert("stream".into(), json!(true));
    if let Some(effort) = request_effort(body)? {
        out.insert("output_config".into(), json!({"effort":effort}));
    }
    if let Some(thinking) = thinking { out.insert("thinking".into(), thinking); }
    if let Some(choice)=body.get(TOOL_CHOICE_KEY) {
        if choice!="none" {bail!("unsupported parent Anthropic tool choice");}
        out.insert("tool_choice".into(),json!({"type":"none"}));
    }
    if !system.is_null() { out.insert("system".into(), system); }
    out.insert("messages".into(), Value::Array(messages.into_iter()
        .map(|(role, content)| json!({"role":role,"content":content})).collect()));
    if !tools.is_null() { out.insert("tools".into(), tools); }
    Ok(Value::Object(out))
}

/// Messages SSE → the completed Responses value the broker already checks.
pub fn collect<R: BufRead>(reader: R) -> Result<Outcome> {
    collect_with_preview(reader,&mut |_| {})
}

pub fn collect_with_preview<R: BufRead>(reader:R,preview:&mut dyn FnMut(&str))->Result<Outcome> {
    let mut blocks: Vec<(String, Value, String)> = Vec::new(); // (kind, start, accumulated)
    let (mut model, mut usage, mut stop) = (Value::Null, json!({}), None::<String>);
    let (mut started, mut final_output) = (false, false);
    let mut active = None;
    let mut total = 0;
    for line in reader.lines() {
        let line = line?;
        total += line.len();
        if total > LIMIT { bail!("provider stream exceeds bound"); }
        let Some(data) = line.strip_prefix("data:") else { continue };
        let event = crate::controller::json::parse(data.trim().as_bytes()).context("invalid provider event")?;
        match event["type"].as_str().unwrap_or("") {
            "message_start" => {
                if started { bail!("duplicate message_start"); }
                started = true;
                model = event.pointer("/message/model").cloned().unwrap_or(Value::Null);
                merge_usage(&mut usage, &event["message"]["usage"], false)?;
            }
            "content_block_start" => {
                if !started || active.is_some() || event["index"].as_u64()!=Some(blocks.len() as u64) || blocks.len()>=128 {
                    bail!("invalid native block start");
                }
                let block = event["content_block"].clone();
                let kind = block["type"].as_str().unwrap_or("").to_owned();
                if !matches!(kind.as_str(),"text"|"tool_use"|"thinking"|"redacted_thinking") { bail!("unsupported native assistant block"); }
                let valid=match kind.as_str() {
                    "text"=>block["text"].is_string(),
                    "thinking"=>block["thinking"].is_string() && block.get("signature").is_none_or(Value::is_string),
                    "redacted_thinking"=>block["data"].as_str().is_some_and(|s|!s.is_empty()),
                    "tool_use"=>block["input"].is_object() && block["id"].as_str().is_some_and(|s|!s.is_empty())
                        && block["name"].as_str().is_some_and(|s|!s.is_empty()),
                    _=>false,
                };
                if !valid {bail!("malformed native assistant block");}
                let seed = if kind == "text" { block["text"].as_str().unwrap_or("").to_owned() } else { String::new() };
                if !seed.is_empty() {preview(&seed);}
                active = Some(blocks.len());
                blocks.push((kind, block, seed));
            }
            "content_block_delta" => {
                if active.is_none() || event["index"].as_u64()!=active.map(|n|n as u64) { bail!("native block delta index differs"); }
                let Some((kind, block, text)) = blocks.last_mut() else { bail!("delta before block") };
                let delta = &event["delta"];
                match (kind.as_str(),delta["type"].as_str()) {
                    ("text",Some("text_delta")) => {
                        let part=delta["text"].as_str().context("text delta required")?;
                        text.push_str(part);preview(part);
                    },
                    ("tool_use",Some("input_json_delta")) => text.push_str(delta["partial_json"].as_str().context("tool input delta required")?),
                    ("thinking",Some("thinking_delta"|"signature_delta")) => {
                        let field=if delta["type"]=="thinking_delta" {"thinking"} else {"signature"};
                        let mut value=block.get(field).and_then(Value::as_str).unwrap_or("").to_owned();
                        value.push_str(delta[field].as_str().context("thinking delta required")?); block[field]=json!(value);
                    }
                    _ => bail!("unsupported native block delta"),
                }
            }
            "content_block_stop" => {
                if active.is_none() || event["index"].as_u64()!=active.map(|n|n as u64) { bail!("native block stop index differs"); }
                active=None;
            }
            "message_delta" => {
                if !started || active.is_some() { bail!("message_delta before closed content"); }
                if let Some(reason) = event.pointer("/delta/stop_reason").and_then(Value::as_str) {
                    stop = Some(reason.to_owned());
                    final_output = false;
                }
                if let Some(update) = event.get("usage") {
                    merge_usage(&mut usage, update, true)?;
                    if update.get("output_tokens").is_some() { final_output = true; }
                }
            }
            "error" => return Ok(Outcome::Failed { status: 200, body: json!({"error":event["error"]}), parsed: true }),
            "message_stop" => {
                if !started || active.is_some() || stop.as_deref().is_none_or(str::is_empty) || !final_output {
                    bail!("incomplete Messages accounting lifecycle");
                }
                let usage = response_usage(&usage)?;
                if stop.as_deref() == Some("max_tokens") {
                    return Ok(Outcome::Incomplete { output_limit: true, total_tokens: usage["total_tokens"].as_u64() });
                }
                let mut output = Vec::new();
                static NEXT: std::sync::atomic::AtomicU64=std::sync::atomic::AtomicU64::new(0);
                let sequence=NEXT.fetch_add(1,std::sync::atomic::Ordering::Relaxed);
                for (index,(kind, mut start, text)) in blocks.into_iter().enumerate() {
                    let id=format!("anthropic_{sequence}_{index}");
                    match kind.as_str() {
                        "text" => {
                            start["text"]=json!(text);
                            output.push(json!({"id":id,"type":"message","role":"assistant","status":"completed",
                                "content":[{"type":"output_text","text":text}],(history::KEY):{"block":start}}));
                        }
                        "tool_use" => {
                            if !text.is_empty() { start["input"]=crate::controller::json::parse(text.as_bytes()).context("invalid tool input")?; }
                            if !start["input"].is_object() { bail!("native tool input object required"); }
                            let arguments=start["input"].to_string();
                            output.push(json!({"id":id,"type":"function_call","status":"completed","call_id":start["id"],
                                "name":start["name"],"arguments":arguments,(history::KEY):{"block":start}}));
                        }
                        "thinking" => {
                            if !start["thinking"].is_string() || start["signature"].as_str().is_none_or(|s| s.is_empty()) { bail!("incomplete native thinking block"); }
                            output.push(json!({"id":id,"type":"reasoning","summary":[],(history::KEY):{"block":start}}));
                        }
                        "redacted_thinking" => {
                            if start["data"].as_str().is_none_or(|s| s.is_empty()) { bail!("incomplete redacted native block"); }
                            output.push(json!({"id":id,"type":"reasoning","summary":[],(history::KEY):{"block":start}}));
                        }
                        _ => bail!("unsupported native assistant block"),
                    }
                }
                return Ok(Outcome::Completed(json!({"status":"completed","model":model,"output":output,
                    "usage":usage})));
            }
            _ => {}
        }
    }
    bail!("stream ended before message_stop")
}

/// Subscription route: one model turn through the user's own `claude` command.
/// hrns keeps the loop, tools and budget; Claude Code's built-in tools are off
/// and its credentials are never read here.
const CLI_SCHEMA: &str = r#"{"type":"object","properties":{"text":{"type":"string"},"tool_calls":{"type":"array","items":{"type":"object","properties":{"name":{"type":"string"},"arguments":{"type":"object"}},"required":["name","arguments"]}}},"required":["text","tool_calls"]}"#;

/// Tools with their namespace; hrns groups its local tools under one.
fn cli_tools(body: &Value) -> Vec<(Option<&Value>, &Value)> {
    body["tools"].as_array().into_iter().flatten().flat_map(|tool| match tool["tools"].as_array() {
        Some(inner) => inner.iter().map(|one| (Some(&tool["name"]), one)).collect::<Vec<_>>(),
        None => vec![(None, tool)],
    }).collect()
}

/// Function calls answer with the namespace their tool was declared in, as the CLI route does.
pub fn annotate_namespaces(body: &Value, outcome: &mut Outcome) {
    let tools = cli_tools(body);
    if let Outcome::Completed(done) = outcome && let Some(items) = done["output"].as_array_mut() {
        for item in items.iter_mut().filter(|item| item["type"] == "function_call") {
            if let Some((Some(space), _)) = tools.iter().find(|(_, tool)| tool["name"] == item["name"]) {
                item["namespace"] = (*space).clone();
            }
        }
    }
}

/// The fixed system text for a `claude` session: the request's system items plus the tool preamble.
pub fn cli_system(body: &Value) -> Result<String> {
    let mut system = Vec::new();
    for item in body["input"].as_array().context("input must be an array")? {
        if let Some("system" | "developer") = item["role"].as_str() { system.push(text_of(&item["content"])); }
    }
    let tools: Vec<Value> = cli_tools(body).into_iter()
        .map(|(_, tool)| json!({"name":tool["name"],"description":tool["description"],"parameters":tool["parameters"]})).collect();
    system.push(format!("You are the model for the hrns harness, working autonomously in the user's workspace through hrns's tools. \
        Your only callable function here is StructuredOutput. The tools listed below are not functions you can call: calling one directly \
        fails with \"No such tool available\", which says nothing about hrns. To use a tool, call StructuredOutput with its name and \
        arguments in `tool_calls`; hrns runs it for real and the next message holds the result, as `[tool result ...]` entries. \
        All of these tools work and stay available on every turn, so do the work rather than describing a plan. \
        An empty `tool_calls` ends the whole task, so use it only once the work is done and checked. Tools:\n{}", Value::Array(tools)));
    Ok(system.join("\n\n"))
}

/// The transcript rendering of `items`; system items were sent at session start and are skipped.
#[cfg(test)]
fn cli_transcript(items: &[Value]) -> Result<String> { Ok(cli_turn(items)?.0) }

/// The transcript text of `items` and the images their user messages carry.
fn cli_turn(items: &[Value]) -> Result<(String, Vec<Value>)> {
    let mut images = Vec::new();
    let mut transcript = Vec::new();
    for item in items {
        match (item["type"].as_str(), item["role"].as_str()) {
            (Some("reasoning"), _) | (_, Some("system" | "developer")) => {}
            (Some("function_call"), _) => transcript.push(format!("[tool call {} {}]\n{}",
                item["call_id"].as_str().unwrap_or(""), item["name"].as_str().unwrap_or(""), item["arguments"].as_str().unwrap_or("{}"))),
            (Some("function_call_output"), _) => {
                let output = match &item["output"] { Value::String(text) => text.clone(), other => text_of(other) };
                transcript.push(format!("[tool result {}]\n{output}", item["call_id"].as_str().unwrap_or("")));
                images.extend(images_of(&item["output"]));
            }
            (_, Some(role @ ("user" | "assistant"))) => {
                let text = text_of(&item["content"]);
                if !text.is_empty() { transcript.push(format!("[{role}]\n{text}")); }
                if role == "user" { images.extend(images_of(&item["content"])); }
            }
            _ => bail!("unsupported input item for the Claude command route"),
        }
    }
    Ok((transcript.join("\n\n"), images))
}

#[cfg(test)]
fn cli_prompt(body: &Value) -> Result<(String, String)> {
    Ok((cli_system(body)?, cli_transcript(body["input"].as_array().context("input must be an array")?)?))
}

/// One `result` event (or the whole `--output-format json` reply) as a completed Responses value.
/// `calls` prefixes the call ids, which must stay unique across a session's turns.
pub fn cli_outcome(reply: &Value, body: &Value, calls: &str) -> Result<Outcome> {
    if reply["is_error"].as_bool() != Some(false) {
        let Some(status) = reply["api_error_status"].as_u64().filter(|v| (400..=599).contains(v)) else {
            return Ok(Outcome::ClaudeCommandFailed);
        };
        let status = status as u16;
        let message: String = reply["result"].as_str().unwrap_or("claude command failed").chars().take(300).collect();
        return Ok(Outcome::Failed { status, body: json!({"error":{"message":message}}), parsed: true });
    }
    let parsed;
    let answer = match reply.get("structured_output").filter(|v| v.is_object()) {
        Some(value) => value,
        None => { parsed = serde_json::from_str::<Value>(reply["result"].as_str().unwrap_or("")).context("no structured reply")?; &parsed }
    };
    let mut output = Vec::new();
    if let Some(text) = answer["text"].as_str().filter(|text| !text.is_empty()) {
        output.push(json!({"type":"message","role":"assistant","status":"completed","content":[{"type":"output_text","text":text}]}));
    }
    let tools = cli_tools(body);
    for (index, call) in answer["tool_calls"].as_array().into_iter().flatten().enumerate() {
        let mut item = json!({"type":"function_call","status":"completed","call_id":format!("{calls}_{index}"),
            "name":call["name"],"arguments":call["arguments"].to_string()});
        if let Some((Some(space), _)) = tools.iter().find(|(_, tool)| tool["name"] == call["name"]) {
            item["namespace"] = (*space).clone();
        }
        output.push(item);
    }
    let usage = response_usage(&reply["usage"])?;
    let model = reply["modelUsage"].as_object().and_then(|m| m.keys().next().cloned()).map_or_else(|| body["model"].clone(), Value::String);
    Ok(Outcome::Completed(json!({"status":"completed","model":model,"output":output,
        "usage":usage})))
}

/// A `claude` process kept between turns. Starting one costs about a second and the whole transcript
/// again, so a conversation keeps its process: the next request extends the items this session has
/// seen (its own replies included, which hrns stores verbatim) with results and user notes only, and
/// only that tail is sent. Anything else, such as a compacted transcript, starts a new session.
struct Session {
    child: std::process::Child,
    stdin: std::process::ChildStdin,
    lines: std::sync::mpsc::Receiver<std::io::Result<String>>,
    system: String,
    model: String,
    effort: Option<String>,
    seen: Vec<String>,
    number: u64,
    turns: u64,
    idle_since: std::time::Instant,
}
static SESSIONS: std::sync::Mutex<Vec<Session>> = std::sync::Mutex::new(Vec::new());
static SESSION_COUNT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
/// Memory, not time, bounds idle sessions: each holds a few hundred MB.
const SESSION_IDLE: std::time::Duration = std::time::Duration::from_secs(120);
const SESSIONS_MAX: usize = 16;

/// What identifies an item from one request to the next. A tool result is its call id, because hrns
/// shortens old outputs in place; a harness note is transient and identifies nothing; the system text
/// is fixed per session.
fn anchor(item: &Value) -> Option<String> {
    match item["type"].as_str() {
        Some("reasoning") => None,
        Some("function_call") => Some(format!("call {}", item["call_id"])),
        Some("function_call_output") => Some(format!("result {}", item["call_id"])),
        Some("message") => Some(format!("assistant {}", text_of(&item["content"]))),
        _ => match item["role"].as_str() {
            Some("system" | "developer") => None,
            Some("user") => { let text = text_of(&item["content"]); (!text.starts_with("<harness_note>")).then(|| format!("user {text}")) }
            Some(role) => Some(format!("{role} {}", text_of(&item["content"]))),
            None => Some(item.to_string()),
        },
    }
}

/// Where the unsent tail of `input` starts when it continues a conversation that has consumed `seen`:
/// the same anchors in order, then only tool results and user items. Anything else, such as a
/// compacted transcript, is a different conversation.
fn continuation(seen: &[String], input: &[Value]) -> Option<usize> {
    let (mut matched, mut start) = (0, 0);
    for (index, item) in input.iter().enumerate() {
        let Some(anchor) = anchor(item) else { continue };
        if matched < seen.len() {
            if seen[matched] != anchor { return None; }
            matched += 1;
            start = index + 1;
        } else if !(anchor.starts_with("result ") || anchor.starts_with("user ")) {
            return None;
        }
    }
    (matched == seen.len() && start < input.len()).then_some(start)
}

impl Drop for Session {
    fn drop(&mut self) { let _ = self.child.kill(); let _ = self.child.wait(); }
}

/// The reader can hold a single bounded event while the controller is idle.
fn read_cli_lines(mut reader: impl BufRead, sender: std::sync::mpsc::SyncSender<std::io::Result<String>>, limit: usize) {
    use std::io::Read;
    loop {
        let mut line = String::new();
        let result = match (&mut reader).take(limit as u64 + 1).read_line(&mut line) {
            Ok(0) => break,
            Ok(n) if n <= limit => Ok(line),
            Ok(_) => Err(std::io::Error::other("claude event exceeds bound")),
            Err(error) => Err(error),
        };
        let failed = result.is_err();
        if sender.send(result).is_err() || failed { break; }
    }
}

impl Session {
    fn spawn(model: &str, effort: Option<&str>, system: &str) -> Result<Session> {
        use std::process::{Command, Stdio};
        let mut command=Command::new("claude");
        if model!="claude-default" {command.args(["--model",model]);}
        let mut child = command
            .args(["-p", "--tools", "", "--strict-mcp-config", "--setting-sources", "", "--disable-slash-commands",
                "--no-session-persistence", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
                "--json-schema", CLI_SCHEMA, "--system-prompt", system])
            .args(effort.map(|effort| ["--effort", effort]).into_iter().flatten())
            .current_dir(std::env::temp_dir()).env_remove("CLAUDECODE").env_remove("GEMINI_API_KEY")
            .stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null())
            .spawn().context("cannot start the claude command; install Claude Code and sign in")?;
        let stdin = child.stdin.take().context("claude stdin")?;
        let stdout = child.stdout.take().context("claude stdout")?;
        let (sender, lines) = std::sync::mpsc::sync_channel(0);
        std::thread::spawn(move || read_cli_lines(std::io::BufReader::new(stdout), sender, LIMIT));
        Ok(Session { child, stdin, lines, system: system.to_string(), model: model.to_string(), effort: effort.map(str::to_string),
            seen: Vec::new(), number: SESSION_COUNT.fetch_add(1, std::sync::atomic::Ordering::Relaxed), turns: 0,
            idle_since: std::time::Instant::now() })
    }
    /// Sends one user message and returns the `result` event.
    fn turn(&mut self, (text, images): (String, Vec<Value>), timeout: std::time::Duration) -> Result<Value> {
        use std::io::Write;
        let mut content = vec![json!({"type":"text","text":text})];
        content.extend(images);
        let event = json!({"type":"user","message":{"role":"user","content":content}});
        writeln!(self.stdin, "{event}").context("claude command stdin closed")?;
        self.turns += 1;
        receive_cli_result(&self.lines, timeout, LIMIT)
    }
}

fn receive_cli_result(lines: &std::sync::mpsc::Receiver<std::io::Result<String>>, timeout: std::time::Duration, limit: usize) -> Result<Value> {
    let mut remaining = limit;
    let deadline = std::time::Instant::now() + timeout;
    loop {
        if crate::controller::stopped() { bail!("claude command stopped"); }
        if std::time::Instant::now() >= deadline { bail!("timeout expired"); }
        match lines.recv_timeout(std::time::Duration::from_millis(50)) {
            Ok(line) => {
                let line = line.context("claude command output")?;
                remaining = remaining.checked_sub(line.len()).context("claude turn exceeds bound")?;
                if let Ok(event) = serde_json::from_str::<Value>(&line) && event["type"] == "result" { return Ok(event); }
            }
            Err(std::sync::mpsc::RecvTimeoutError::Timeout) => {}
            Err(std::sync::mpsc::RecvTimeoutError::Disconnected) => bail!("claude command ended"),
        }
    }
}

fn take_session(system: &str, model: &str, effort: Option<&str>, input: &[Value]) -> Option<(Session, usize)> {
    let mut pool = SESSIONS.lock().ok()?;
    pool.retain_mut(|session| session.idle_since.elapsed() < SESSION_IDLE
        && matches!(session.child.try_wait(), Ok(None)));
    let (found, start) = pool.iter().enumerate().find_map(|(index, session)| {
        (session.system == system && session.model == model && session.effort.as_deref() == effort)
            .then(|| continuation(&session.seen, input)).flatten().map(|start| (index, start))
    })?;
    Some((pool.swap_remove(found), start))
}

/// Ends every kept session; the broker calls this when it stops.
pub fn end_sessions() {
    super::claude_mcp::end_sessions();
    if let Ok(mut pool) = SESSIONS.lock() { pool.clear(); }
}

fn keep_session(session: Session) {
    if let Ok(mut pool) = SESSIONS.lock() {
        if pool.len() >= SESSIONS_MAX && let Some(oldest) = pool.iter().enumerate()
            .min_by_key(|(_, session)| std::cmp::Reverse(session.idle_since.elapsed())).map(|(index, _)| index) {
            pool.swap_remove(oldest);
        }
        pool.push(session);
    }
}

/// The Claude subscription route: hrns tools are native tools of `claude` through the MCP bridge.
pub fn cli_complete(body: &Value, timeout: std::time::Duration) -> Result<Outcome> {
    super::claude_mcp::complete(body, timeout)
}

// Helpers the native route shares with the structured one.
pub(super) fn cli_turn_text(items: &[Value]) -> Result<(String, Vec<Value>)> { cli_turn(items) }
pub(super) fn continuation_start(seen: &[String], input: &[Value]) -> Option<usize> { continuation(seen, input) }
pub(super) fn item_anchor(item: &Value) -> Option<String> { anchor(item) }
pub(super) fn response_usage_value(usage: &Value) -> Value { response_usage(usage).unwrap_or_else(|_| json!({})) }
pub(super) fn tool_list(body: &Value) -> Vec<&Value> { cli_tools(body).into_iter().map(|(_, tool)| tool).collect() }
pub(super) fn tool_spaces(body: &Value) -> std::collections::HashMap<String, Value> {
    cli_tools(body).into_iter().filter_map(|(space, tool)| Some((tool["name"].as_str()?.to_string(), space?.clone()))).collect()
}
pub(super) fn read_lines(reader: impl BufRead, sender: std::sync::mpsc::SyncSender<std::io::Result<String>>, limit: usize) {
    read_cli_lines(reader, sender, limit)
}

/// The earlier route: hrns tools described in the system text and called through a JSON answer.
#[allow(dead_code)]
fn structured_complete(body: &Value, timeout: std::time::Duration) -> Result<Outcome> {
    let input = body["input"].as_array().context("input must be an array")?;
    let system = cli_system(body)?;
    let model = body["model"].as_str().context("model missing")?;
    let effort = body.pointer("/reasoning/effort").and_then(Value::as_str);
    let (mut session, reply) = match take_session(&system, model, effort, input) {
        // An error after sending may represent a charged request. Never replay it.
        Some((mut session, start)) => {
            let reply = session.turn(cli_turn(&input[start..])?, timeout);
            (session, reply)
        },
        None => { let mut fresh = Session::spawn(model, effort, &system)?; let reply = fresh.turn(cli_turn(input)?, timeout); (fresh, reply) }
    };
    let outcome = cli_outcome(&reply?, body, &format!("call_s{}_t{}", session.number, session.turns))?;
    if let Outcome::Completed(done) = &outcome {
        session.seen = input.iter().chain(done["output"].as_array().into_iter().flatten()).filter_map(anchor).collect();
        session.idle_since = std::time::Instant::now();
        keep_session(session);
    }
    Ok(outcome)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Cursor;
    #[test]
    fn cli_stream_budget_restarts_after_each_result() {
        let turn = "{\"type\":\"progress\",\"message\":\"working\"}\n{\"type\":\"result\",\"is_error\":false}\n";
        let limit = turn.len();
        let (sender, lines) = std::sync::mpsc::sync_channel(0);
        let input = Cursor::new(turn.repeat(2));
        let reader = std::thread::spawn(move || read_cli_lines(input, sender, limit));
        for _ in 0..2 {
            let result = receive_cli_result(&lines, std::time::Duration::from_secs(5), limit).unwrap();
            assert_eq!(result["type"], "result");
        }
        reader.join().unwrap();
    }

    #[test]
    fn cli_stream_enforces_line_and_turn_limits() {
        let (sender, lines) = std::sync::mpsc::sync_channel(2);
        read_cli_lines(Cursor::new("123456"), sender, 5);
        assert!(lines.recv().unwrap().is_err());
        let (sender, lines) = std::sync::mpsc::sync_channel(2);
        read_cli_lines(Cursor::new("abc\ndef\n"), sender, 7);
        let error = receive_cli_result(&lines, std::time::Duration::from_secs(5), 7).unwrap_err();
        assert!(error.to_string().contains("claude turn exceeds bound"));
    }

    #[test]
    fn dead_cli_session_is_discarded_before_any_continuation_is_sent() {
        use std::process::{Command, Stdio};
        let mut child = Command::new("/usr/bin/true").stdin(Stdio::piped())
            .stdout(Stdio::piped()).spawn().unwrap();
        let stdin = child.stdin.take().unwrap();
        child.wait().unwrap();
        let (_, lines) = std::sync::mpsc::channel();
        let number = SESSION_COUNT.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        let system = format!("dead-session-test-{number}");
        SESSIONS.lock().unwrap().push(Session { child, stdin, lines, system: system.clone(),
            model: "claude-test".into(), effort: None, seen: Vec::new(), number,
            turns: 0, idle_since: std::time::Instant::now() });
        let input = vec![json!({"role":"user","content":"continue"})];
        assert!(take_session(&system, "claude-test", None, &input).is_none());
    }
    #[test]
    fn cli_route_renders_transcript_and_returns_tool_calls() {
        let body = json!({"model":"claude-haiku-5-5","input":[
            {"role":"developer","content":"rules"},
            {"role":"user","content":[{"type":"input_text","text":"fix it"}]},
            {"type":"function_call","call_id":"c1","name":"read","arguments":"{}"},
            {"type":"function_call_output","call_id":"c1","output":"body"}],
            "tools":[{"type":"namespace","name":"hrns","tools":[{"type":"function","name":"read","description":"d","parameters":{"type":"object"}}]}]});
        let (system, prompt) = cli_prompt(&body).unwrap();
        assert!(system.starts_with("rules") && system.contains("\"read\""));
        assert!(prompt.contains("[user]\nfix it") && prompt.contains("[tool result c1]\nbody"));
        let reply = json!({"is_error":false,"session_id":"s","structured_output":{"text":"ok","tool_calls":[{"name":"read","arguments":{"path":"a"}}]},
            "usage":{"input_tokens":1,"cache_read_input_tokens":9,"output_tokens":2},"modelUsage":{"claude-haiku-5-5":{}}});
        let Outcome::Completed(done) = cli_outcome(&reply, &body, "call_s1_t2").unwrap() else { panic!() };
        assert_eq!(done["output"][1]["arguments"], "{\"path\":\"a\"}");
        assert_eq!(done["output"][1]["call_id"], "call_s1_t2_0");
        assert_eq!(done["output"][1]["namespace"], "hrns");
        assert!(done["usage"].get("total_tokens").is_none(), "unreported cache writes are unknown");
        assert_eq!(done["usage"]["input_tokens_details"]["cached_tokens"], 9);
        let failed = json!({"is_error":true,"api_error_status":429,"result":"limit"});
        assert!(matches!(cli_outcome(&failed, &body, "c").unwrap(), Outcome::Failed { status: 429, .. }));
    }
    #[test]
    fn cli_failures_without_a_valid_http_status_do_not_invent_a_gateway_error() {
        for status in [Value::Null, json!(200), json!(66038)] {
            let reply = json!({"is_error":true,"api_error_status":status,"result":"private client detail"});
            let outcome = cli_outcome(&reply, &json!({}), "c").unwrap();
            assert!(matches!(outcome, Outcome::ClaudeCommandFailed), "unexpected HTTP failure for {status}");
        }
    }

    #[test]
    fn a_session_continues_a_transcript_that_appends_results_or_user_items() {
        let items = vec![json!({"role":"developer","content":"r"}), json!({"role":"user","content":"go"}),
            json!({"type":"function_call","status":"completed","call_id":"call_s0_t1_0","name":"read","arguments":"{}","namespace":"hrns"})];
        let seen: Vec<String> = items.iter().filter_map(anchor).collect();
        assert_eq!(seen.len(), 2, "the system item is fixed per session");
        let mut next = items.clone();
        next.push(json!({"role":"user","content":"<harness_note>\nBudget\n</harness_note>"}));
        next.push(json!({"type":"function_call_output","call_id":"call_s0_t1_0","output":"body"}));
        assert_eq!(continuation(&seen, &next), Some(3));
        assert_eq!(cli_transcript(&next[3..]).unwrap(), "[user]\n<harness_note>\nBudget\n</harness_note>\n\n[tool result call_s0_t1_0]\nbody");
        assert_eq!(continuation(&seen, &items), None, "nothing new to send");
        let mut later: Vec<Value> = next.iter().filter_map(|item| (item["role"] != "user" || !text_of(&item["content"]).starts_with("<harness_note>")).then(|| item.clone())).collect();
        later.push(json!({"type":"function_call","status":"completed","call_id":"call_s0_t2_0","name":"exec","arguments":"{}","namespace":"hrns"}));
        let seen: Vec<String> = later.iter().filter_map(anchor).collect();
        later[3]["output"] = json!("body\n[older tool output omitted]");
        later.push(json!({"type":"function_call_output","call_id":"call_s0_t2_0","output":"ok"}));
        assert_eq!(continuation(&seen, &later), Some(5), "a dropped note and a shortened old result keep the conversation");
        let mut compacted = items[..2].to_vec();
        compacted.push(json!({"role":"assistant","content":"summary"}));
        compacted.push(json!({"role":"user","content":"more"}));
        assert_eq!(continuation(&seen, &compacted), None, "a rewritten transcript needs a new session");
        let mut foreign = next.clone();
        foreign.push(json!({"type":"function_call","call_id":"x","name":"read","arguments":"{}"}));
        assert_eq!(continuation(&seen, &foreign), None, "an assistant item the session did not produce needs a new session");
    }
    #[test]
    fn namespaced_tools_flatten_and_calls_carry_the_namespace() {
        let body = json!({"model":"claude-sonnet-5-5","input":[{"role":"user","content":"x"}],
            "tools":[{"type":"namespace","name":"hrns","tools":[{"type":"function","name":"read","description":"d","parameters":{"type":"object"}}]}]});
        let sent = request(&body).unwrap();
        assert_eq!(sent["tools"][0]["name"], "read");
        assert_eq!(sent["tools"].as_array().unwrap().len(), 1);
        let mut outcome = Outcome::Completed(json!({"status":"completed","output":[
            {"type":"function_call","name":"read","call_id":"c","arguments":"{}"},{"type":"function_call","name":"other","call_id":"d","arguments":"{}"}]}));
        annotate_namespaces(&body, &mut outcome);
        let Outcome::Completed(done) = outcome else { panic!() };
        assert_eq!(done["output"][0]["namespace"], "hrns");
        assert!(done["output"][1].get("namespace").is_none());
    }
    #[test]
    fn request_maps_roles_tools_and_cache_breakpoints() {
        let body = json!({"model":"claude-sonnet-5-5","max_output_tokens":4096,"input":[
            {"role":"developer","content":"rules"},
            {"role":"user","content":[{"type":"input_text","text":"fix it"}]},
            {"type":"reasoning","encrypted_content":"x"},
            {"type":"function_call","call_id":"toolu_1","name":"read","arguments":"{\"path\":\"a\"}"},
            {"type":"function_call_output","call_id":"toolu_1","output":"body"}],
            "tools":[{"type":"function","name":"read","description":"d","parameters":{"type":"object"}}]});
        let sent = request(&body).unwrap();
        assert_eq!(sent["system"][0]["text"], "rules");
        assert_eq!(sent["messages"][0]["role"], "user");
        assert_eq!(sent["messages"][1]["content"][0]["type"], "tool_use");
        assert_eq!(sent["messages"][1]["content"][0]["input"]["path"], "a");
        assert_eq!(sent["messages"][2]["content"][0]["tool_use_id"], "toolu_1");
        assert_eq!(sent["messages"][2]["content"][0]["cache_control"]["type"], "ephemeral");
        assert_eq!(sent["tools"][0]["input_schema"]["type"], "object");
        assert_eq!(sent["max_tokens"], 4096);
    }
    #[test]
    fn a_tail_note_never_holds_the_only_message_breakpoint() {
        let body = json!({"model":"m","input":[{"role":"developer","content":"rules"},
            {"role":"user","content":"go"},
            {"type":"function_call","call_id":"c","name":"read","arguments":"{}"},
            {"type":"function_call_output","call_id":"c","output":"body"},
            {"role":"user","content":"<harness_note>\nBudget\n</harness_note>"}],
            "tools":[{"type":"function","name":"read","parameters":{"type":"object"}}]});
        let sent = request(&body).unwrap();
        let blocks = sent["messages"][2]["content"].as_array().unwrap();
        assert_eq!(blocks[0]["type"], "tool_result");
        assert_eq!(blocks[0]["cache_control"]["type"], "ephemeral");
        assert_eq!(blocks[1]["cache_control"]["type"], "ephemeral");
        let marks = sent.to_string().matches("cache_control").count();
        assert_eq!(marks, 4, "the API allows four breakpoints");
        let plain = json!({"model":"m","input":[{"role":"user","content":"go"},{"role":"assistant","content":"ok"},{"role":"user","content":"more"}]});
        assert_eq!(request(&plain).unwrap().to_string().matches("cache_control").count(), 1);
    }
    #[test]
    fn unreported_cache_counts_stay_absent_and_first_delta_is_stamped() {
        let seen = std::rc::Rc::new(std::cell::Cell::new(None));
        let events = [json!({"type":"message_start","message":{"model":"m","usage":{"input_tokens":3}}}),
            json!({"type":"content_block_start","index":0,"content_block":{"type":"text","text":""}}),
            json!({"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"hi"}}),
            json!({"type":"content_block_stop","index":0}),
            json!({"type":"message_delta","delta":{"stop_reason":"end_turn"},"usage":{"output_tokens":2}}),
            json!({"type":"message_stop"})];
        let text: String = events.iter().map(|e| format!("data: {e}\n\n")).collect();
        let reader = super::super::stream::FirstDelta::new(Cursor::new(text), std::time::Instant::now(), seen.clone());
        let mut preview=String::new();
        let Outcome::Completed(done) = collect_with_preview(reader,&mut |part|preview.push_str(part)).unwrap() else { panic!() };
        assert_eq!(preview,"hi");
        assert_eq!(done["usage"]["input_tokens_details"], json!({}));
        assert!(done["usage"].get("total_tokens").is_none());
        assert!(done["usage"].get("input_tokens").is_none());
        assert_eq!(done["usage"]["output_tokens"], 2);
        assert!(seen.get().is_some());
    }
    #[test]
    fn stream_becomes_completed_responses_value() {
        let events = [
            json!({"type":"message_start","message":{"model":"claude-sonnet-5-5","usage":{"input_tokens":10,"cache_read_input_tokens":90,"cache_creation_input_tokens":0,"output_tokens":1}}}),
            json!({"type":"content_block_start","index":0,"content_block":{"type":"text","text":""}}),
            json!({"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"hi"}}),
            json!({"type":"content_block_stop","index":0}),
            json!({"type":"content_block_start","index":1,"content_block":{"type":"tool_use","id":"toolu_2","name":"exec","input":{}}}),
            json!({"type":"content_block_delta","index":1,"delta":{"type":"input_json_delta","partial_json":"{\"argv\":"}}),
            json!({"type":"content_block_delta","index":1,"delta":{"type":"input_json_delta","partial_json":"[\"ls\"]}"}}),
            json!({"type":"content_block_stop","index":1}),
            json!({"type":"message_delta","delta":{"stop_reason":"tool_use"},"usage":{"output_tokens":20}}),
            json!({"type":"message_stop"})];
        let text: String = events.iter().map(|e| format!("event: x\ndata: {e}\n\n")).collect();
        let Outcome::Completed(done) = collect(Cursor::new(text)).unwrap() else { panic!() };
        assert_eq!(done["output"][0]["content"][0]["text"], "hi");
        assert_eq!(done["output"][1]["call_id"], "toolu_2");
        assert_eq!(done["output"][1]["arguments"], "{\"argv\":[\"ls\"]}");
        assert_eq!(done["usage"]["total_tokens"], 120);
        assert_eq!(done["usage"]["input_tokens_details"]["cached_tokens"], 90);
        assert_eq!(done["usage"]["input_tokens_details"]["cache_write_tokens"], 0);
    }
    #[test]
    fn native_usage_never_invents_zero_and_preserves_distinct_cache_lifetimes() {
        let complete = json!({"input_tokens":100,"cache_read_input_tokens":200,"cache_creation_input_tokens":300,
            "cache_creation":{"ephemeral_5m_input_tokens":180,"ephemeral_1h_input_tokens":120},
            "output_tokens":50,"output_tokens_details":{"thinking_tokens":30}});
        let result = response_usage(&complete).unwrap();
        assert_eq!(result["input_tokens"], 600);
        assert_eq!(result["output_tokens"], 50);
        assert_eq!(result["total_tokens"], 650, "thinking is already included in output");
        assert_eq!(result["input_tokens_details"]["cache_write_5m_tokens"], 180);
        assert_eq!(result["input_tokens_details"]["cache_write_1h_tokens"], 120);
        for key in ["input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens"] {
            let mut missing = complete.clone(); missing.as_object_mut().unwrap().remove(key);
            // A split without its total is contradictory rather than complete.
            if key == "cache_creation_input_tokens" { missing.as_object_mut().unwrap().remove("cache_creation"); }
            assert!(response_usage(&missing).unwrap().get("total_tokens").is_none());
            for invalid in [Value::Null, json!(-1), json!(true), json!(1.5)] {
                let mut malformed = complete.clone(); malformed[key] = invalid;
                assert!(response_usage(&malformed).is_err());
            }
        }
        assert!(response_usage(&Value::Null).unwrap().get("total_tokens").is_none());
        let mut mismatch = complete.clone(); mismatch["cache_creation"]["ephemeral_1h_input_tokens"] = json!(119);
        assert!(response_usage(&mismatch).is_err());
        let overflow = json!({"input_tokens":u64::MAX,"cache_read_input_tokens":1,"cache_creation_input_tokens":0,"output_tokens":1});
        assert!(response_usage(&overflow).is_err());
    }
    #[test]
    fn explicit_thinking_binds_history_and_never_invents_a_manual_budget() {
        let (mut body, mut outcome, _) = history::fixture();
        body[THINKING_KEY] = json!("adaptive");
        let sent = request(&body).unwrap();
        assert_eq!(sent["thinking"], json!({"type":"adaptive"}));
        history::bind(&body, &sent, &mut outcome).unwrap();
        let Outcome::Completed(done) = outcome else { panic!("completed") };
        body["input"].as_array_mut().unwrap().extend(done["output"].as_array().unwrap().iter().cloned());
        assert!(request(&body).is_ok());
        body[THINKING_KEY] = json!("disabled");
        assert!(request(&body).is_err(), "mode changes cannot replay retained history");
        body.as_object_mut().unwrap().remove(THINKING_KEY);
        assert!(request(&body).is_err(), "removing explicit mode also changes the binding");
        for mode in [json!("enabled"), json!(false), json!({"type":"adaptive"})] {
            body[THINKING_KEY] = mode;
            assert!(request(&body).is_err());
        }
    }

    #[test]
    fn changed_tool_list_after_signed_history_gives_new_session_guidance() {
        let (mut body, outcome, _) = history::fixture();
        let Outcome::Completed(done) = outcome else { panic!("completed") };
        body["input"].as_array_mut().unwrap().extend(done["output"].as_array().unwrap().iter().cloned());
        body["tools"][0]["tools"][0]["description"] = json!("changed tool list");
        let error = request(&body).unwrap_err().to_string();
        assert!(error.contains("/new") && !error.contains("native thinking prefix changed"), "{error}");
    }

    #[test]
    fn parent_effort_maps_exactly_without_changing_model_or_output_cap() {
        let base = json!({"model":"claude-fixture","input":[{"role":"user","content":"go"}],"max_output_tokens":64});
        for effort in ["low", "medium", "high", "xhigh", "max", "none", "fast"] {
            let mut body = base.clone(); body["reasoning"] = json!({"effort":effort});
            let sent = request(&body).unwrap();
            assert_eq!(sent["output_config"], json!({"effort":effort}));
            assert_eq!(sent["model"], "claude-fixture");
            assert_eq!(sent["max_tokens"], 64);
            assert!(sent.get("reasoning").is_none());
            assert!(sent.get("thinking").is_none(), "do not invent a model-specific thinking mode");
        }
        for reasoning in [Value::Null, json!({}), json!({"effort":"HIGH!"}), json!({"effort":3}),
            json!({"effort":"high","summary":"auto"}), json!({"effort":"high","unknown":true})] {
            let mut body = base.clone(); body["reasoning"] = reasoning;
            assert!(request(&body).is_err());
        }
        assert!(request(&base).unwrap().get("output_config").is_none(), "low-level unspecified effort is not a matched-effort assertion");
    }
    #[test]
    fn incomplete_signatures_wrong_indexes_and_open_blocks_are_not_delivered() {
        let rows=vec![json!({"type":"message_start","message":{"model":"m","usage":{"input_tokens":1,"output_tokens":1}}}),
            json!({"type":"content_block_start","index":0,"content_block":{"type":"thinking","thinking":""}}),
            json!({"type":"content_block_delta","index":0,"delta":{"type":"signature_delta","signature":"opaque"}}),
            json!({"type":"content_block_stop","index":0}),
            json!({"type":"message_delta","delta":{"stop_reason":"end_turn"},"usage":{"output_tokens":2}}),json!({"type":"message_stop"})];
        for change in ["missing_signature","index","open","wrong_delta","unknown_block","empty_signature","malformed_start"] {
            let mut bad=rows.clone();
            match change {
                "missing_signature"=>{bad.remove(2);},"index"=>bad[2]["index"]=json!(1),
                "open"=>{bad.remove(3);},"wrong_delta"=>bad[2]["delta"]["type"]=json!("text_delta"),
                "unknown_block"=>bad[1]["content_block"]["type"]=json!("fallback"),
                "malformed_start"=>bad[1]["content_block"]["thinking"]=json!(false),
                _=>bad[2]["delta"]["signature"]=json!(""),
            }
            let wire=bad.iter().map(|row|format!("data: {row}\n\n")).collect::<String>();
            assert!(collect(Cursor::new(wire)).is_err(),"{change}");
        }
    }
    #[test]
    fn stream_usage_merges_cumulative_counts_and_rejects_regression_or_missing_final_output() {
        let rows = vec![
            json!({"type":"message_start","message":{"model":"m","usage":{"input_tokens":10,"cache_read_input_tokens":20,"cache_creation_input_tokens":0,"output_tokens":1}}}),
            json!({"type":"message_delta","delta":{"stop_reason":null},"usage":{"input_tokens":12,"cache_read_input_tokens":21,"output_tokens":5}}),
            json!({"type":"message_delta","delta":{"stop_reason":"end_turn"},"usage":{"input_tokens":null,"cache_read_input_tokens":null,"output_tokens":8}}),
            json!({"type":"message_stop"})];
        let collect_rows = |rows: &[Value]| collect(Cursor::new(rows.iter().map(|row|format!("data: {row}\n\n")).collect::<String>()));
        let Outcome::Completed(done) = collect_rows(&rows).unwrap() else { panic!() };
        assert_eq!(done["usage"]["total_tokens"], 41);
        let mut bad = rows.clone(); bad[2]["usage"]["output_tokens"] = json!(4);
        assert!(collect_rows(&bad).is_err());
        let mut bad = rows.clone(); bad[2]["usage"].as_object_mut().unwrap().remove("output_tokens");
        assert!(collect_rows(&bad).is_err());
        let mut bad = rows.clone(); bad.insert(1, rows[0].clone());
        assert!(collect_rows(&bad).is_err());
        let mut bad = rows.clone(); bad.remove(0);
        assert!(collect_rows(&bad).is_err());
        let mut bad = rows; bad[2]["usage"]["input_tokens"] = json!(11);
        assert!(collect_rows(&bad).is_err());
    }

    #[test]
    fn images_in_user_input_become_anthropic_image_blocks_on_both_routes() {
        let input = json!([{"role":"user","content":[{"type":"input_text","text":"what is this?"},
            {"type":"input_image","image_url":"data:image/png;base64,iVBORw=="}]}]);
        let image = json!({"type":"image","source":{"type":"base64","media_type":"image/png","data":"iVBORw=="}});
        let wire = request(&json!({"model":"claude-x","input":input,"max_output_tokens":64})).unwrap();
        let blocks = wire["messages"][0]["content"].as_array().unwrap();
        assert_eq!(blocks[0]["text"], "what is this?");
        assert_eq!(blocks[1]["type"], image["type"]);
        assert_eq!(blocks[1]["source"], image["source"]);
        let (text, images) = cli_turn(input.as_array().unwrap()).unwrap();
        assert_eq!(text, "[user]\nwhat is this?");
        assert_eq!(images, [image]);
    }

}
