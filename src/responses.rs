//! Responses wire adapter; OAuth credentials live only in the external controller.
use crate::{
    config::Config,
    error::{Context, Result},
};
use serde_json::{Value, json};
use std::{
    path::Path,
    time::{Duration, Instant},
};

const LIMIT: usize = 1024 * 1024;
/// Request frames to the broker; matches the control side's REQUEST_LIMIT.
const REQUEST_LIMIT: usize = 4 * 1024 * 1024;
const HISTORY: &str = "_hrns_responses_output";
pub(crate) fn validate_native_history_route(body: &Value, config: &Config) -> Result<()> {
    for message in body["messages"].as_array().into_iter().flatten() {
        for item in message[HISTORY].as_array().into_iter().flatten() {
            if let Some(meta) = item.get("_hrns_anthropic_block")
                && (!(config.parent_stdio || config.broker_stdio || config.broker_socket.is_some())
                    || meta["model"].as_str() != Some(config.model.as_str())) {
                    bail!("native Anthropic history requires its original model and parent broker route");
                }
        }
    }
    Ok(())
}
mod cache;
pub(crate) use cache::has_hint;

pub(crate) fn cache_key() -> &'static str {
    static KEY: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    KEY.get_or_init(|| {
        let nanos = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_nanos()).unwrap_or(0);
        format!("hrns-{:x}-{:x}", std::process::id(), nanos)
    })
}

pub fn request(body: &Value, config: &Config) -> Result<Value> {
    validate_native_history_route(body,config)?;
    if config.model.is_empty() {
        bail!("set a model for Responses");
    }
    if config.max_output_tokens < 16 || config.max_output_tokens > 32_768 {
        bail!("Responses output token limit must be 16..32768");
    }
    let mut input = Vec::new();
    for message in body["messages"]
        .as_array()
        .context("missing message array")?
    {
        match message["role"].as_str().context("missing message role")? {
            "system" | "developer" => {
                let content = message["content"].as_str().context("invalid instructions")?;
                if input.is_empty() {
                    input.push(json!({"role":"developer", "content":content}));
                } else {
                    // Later harness notes (budget line, check reminders, saved
                    // notices) change every request. Sent as developer items,
                    // the provider folds them into the instructions block ahead
                    // of the tools and the whole conversation, so the prompt
                    // cache covered only the first system message (a constant
                    // 3200 tokens in good-problem round 15). As tagged user
                    // items they stay in order at the tail. A moving transient
                    // tail still needs an eligible stable-history cache boundary;
                    // the opt-in cache recipe supplies that transport hint.
                    input.push(json!({"role":"user",
                        "content":format!("<harness_note>\n{content}\n</harness_note>")}));
                }
            }
            "user" => input.push(json!({"role":"user","content":message["content"]})),
            "tool" => input.push(json!({
                "type":"function_call_output", "call_id":message["tool_call_id"],
                "output":message["content"]
            })),
            "assistant" => {
                if let Some(items) = message.get(HISTORY) {
                    input.extend(items.as_array().context("invalid Responses history")?.iter().cloned());
                } else {
                    // A summary or a pre-migration text-only assistant message.
                    if let Some(text) = message["content"].as_str() {
                        input.push(json!({"role":"assistant","content":text}));
                    }
                    if let Some(calls) = message["tool_calls"].as_array() {
                        for call in calls {
                            input.push(json!({"type":"function_call","call_id":call["id"],
                                "name":call["function"]["name"], "namespace":"hrns",
                                "arguments":call["function"]["arguments"]}));
                        }
                    }
                }
            }
            _ => bail!("unsupported message role"),
        }
        cache::apply_hint(message, &mut input)?;
    }
    let mut tools = Vec::new();
    if let Some(definitions) = body["tools"].as_array() {
        for definition in definitions {
            let f = &definition["function"];
            if definition["type"] != "function" || !f["name"].is_string() {
                bail!("only function tools are supported");
            }
            tools.push(json!({"type":"function","name":f["name"],
                "description":f["description"],"parameters":f["parameters"],"strict":false}));
        }
    }
    let mut result = json!({"model":config.model, "input":input, "store":false, "stream":true,
        "include":["reasoning.encrypted_content"],
        "max_output_tokens":config.max_output_tokens});
    if !tools.is_empty() {
        result["tools"] = json!([{"type":"namespace","name":"hrns",
            "description":"Bounded local coding tools", "tools":tools}]);
        // Let the model batch independent calls in one response (fewer round trips).
        result["parallel_tool_calls"] = json!(true);
    }
    // Per-process fallback accounting key. It resets on restart, is not a
    // conversation-memory identity, and does not guarantee cache placement/hits.
    result["prompt_cache_key"] = json!(config.prompt_cache_key.as_deref().unwrap_or(cache_key()));
    let mut reasoning_summary = None;
    // Do not pass arbitrary Chat Completions parameters into the OAuth contract.
    for (key, value) in config
        .model_options
        .as_object()
        .context("invalid model options")?
    {
        match key.as_str() {
            "reasoning_effort" => {
                if value!="default" {result["reasoning"] = json!({"effort":value});}
            },
            "reasoning_summary" => {
                if value != "auto" { bail!("unsupported Responses reasoning summary"); }
                reasoning_summary = Some(value.clone());
            }
            "verbosity" => {
                if !value
                    .as_str()
                    .is_some_and(|v| matches!(v, "low" | "medium" | "high"))
                {
                    bail!("unsupported Responses verbosity");
                }
                result["text"] = json!({"verbosity":value});
            }
            _ => bail!("unsupported Responses model option: {key}"),
        }
    }
    if let Some(summary) = reasoning_summary {
        result["reasoning"].as_object_mut().context("reasoning_summary requires reasoning_effort")?
            .insert("summary".into(), summary);
    }
    if has_hint(body) { result["prompt_cache_options"] = json!({"mode":"implicit"}); }
    crate::prompt_cache::validate(&result)?;
    if serde_json::to_vec(&result)?.len() > config.context_bytes + 64 * 1024 {
        bail!("Responses request exceeds context envelope");
    }
    Ok(result)
}

pub fn completion(response: Value) -> Result<Value> {
    if response["status"] != "completed" {
        bail!("Responses inference did not complete");
    }
    let output = response["output"]
        .as_array()
        .context("Responses output missing")?;
    let mut text = String::new();
    let mut calls = Vec::new();
    for item in output {
        match item["type"].as_str() {
            Some("reasoning") => {}
            Some("message") if item["role"] == "assistant" => {
                for part in item["content"]
                    .as_array()
                    .context("invalid assistant content")?
                {
                    match part["type"].as_str() {
                        Some("output_text") => {
                            text.push_str(part["text"].as_str().context("missing text")?)
                        }
                        Some("refusal") => {
                            text.push_str(part["refusal"].as_str().context("missing refusal")?)
                        }
                        _ => bail!("unsupported Responses content"),
                    }
                }
            }
            Some("function_call") => {
                if item.get("namespace").is_some_and(|n| n != "hrns") {
                    bail!("unexpected tool namespace");
                }
                calls.push(json!({"id":item["call_id"],"type":"function",
                    "function":{"name":item["name"],"arguments":item["arguments"]}}));
            }
            _ => bail!("unsupported Responses output item"),
        }
    }
    let mut message = json!({"role":"assistant","content":text, HISTORY:output});
    if !calls.is_empty() {
        message["tool_calls"] = json!(calls);
    }
    Ok(
        json!({"choices":[{"message":message,"finish_reason":if calls.is_empty() {"stop"} else {"tool_calls"}}],
        "usage":response["usage"]}),
    )
}

pub fn broker_complete(path: &Path, body: &Value, timeout_secs: u64) -> Result<Value> {
    broker_exchange(path,body,timeout_secs,&crate::CANCELLED)
}

/// The native broker owns the provider's silence timeout. A headless worker
/// must allow a response body to keep flowing up to the broker's whole-call cap.
pub fn broker_complete_long(path:&Path,body:&Value,timeout_secs:u64)->Result<Value> {
    broker_complete_until(path,body,timeout_secs,None,true)
}

pub(crate) fn broker_complete_until(path: &Path, body: &Value, timeout_secs: u64,
    deadline: Option<Instant>, long_response: bool) -> Result<Value> {
    broker_exchange_inner(path,body,timeout_secs,&crate::CANCELLED,None,long_response,deadline)
}

pub fn broker_complete_with_preview(path:&Path,body:&Value,timeout_secs:u64,preview:&mut dyn FnMut(&str))->Result<Value> {
    broker_exchange_inner(path,&json!({"hrns_control":"preview","request":body}),timeout_secs,&crate::CANCELLED,Some(preview),false,None)
}

// Desktop commands use their own tool-free stream. Ordinary UI preview
// frames cannot supply commands. The broker owns the fixed prefix.
#[cfg(all(feature = "full", any(target_os = "macos", test)))]
pub(crate) fn broker_desktop_plan(path:&Path,mut request:Value,timeout:u64,deadline:Option<Instant>,delta:&mut dyn FnMut(&str))->Result<Value> {
    let instructions = &mut request["input"][0]["content"];
    let suffix = instructions.as_str().and_then(|s|s.strip_prefix(include_str!("../lua/desktop_plan.txt")))
        .context("missing desktop plan prefix")?;
    *instructions = json!(suffix);
    broker_exchange_inner(path,&json!({"hrns_control":"desktop_plan","request":request}),
        timeout,&crate::CANCELLED,Some(delta),false,deadline)
}

/// Computer use shares one absolute deadline across all model turns, and
/// keeps checking the browser owner while the broker is waiting for a model.
#[cfg(feature = "full")]
pub(crate) fn broker_complete_computer(
    path: &Path, body: &Value, check: &dyn Fn() -> Result<()>,
) -> Result<Value> {
    let mut socket = send_broker_request(path, body, check)?;
    read_broker_frame(&mut socket, check)
}

/// Cleanup fences only: cancellation must not suppress closing the original scope.
/// This cannot issue inference or open a replacement scope, and is never retried.
#[cfg(feature = "full")]
pub(crate) fn broker_close_scope(path:&Path,ledger:&Value,scope:&Value)->Result<Value> {
    let cleanup=std::sync::atomic::AtomicBool::new(false);
    broker_exchange(path,&json!({"hrns_control":"scope_close","ledger_id":ledger,"scope_id":scope}),2,&cleanup)
}

fn broker_exchange(path:&Path,body:&Value,timeout_secs:u64,cancelled:&std::sync::atomic::AtomicBool)->Result<Value> {
    broker_exchange_inner(path,body,timeout_secs,cancelled,None,false,None)
}

fn broker_exchange_inner(path:&Path,body:&Value,timeout_secs:u64,cancelled:&std::sync::atomic::AtomicBool,
    mut preview:Option<&mut dyn FnMut(&str)>,long_response:bool,call_deadline:Option<Instant>)->Result<Value> {
    let started=Instant::now();
    let total_deadline=started + Duration::from_secs(1800);
    // A desktop deadline bounds the whole exchange, even on a flowing stream.
    let total_deadline=call_deadline.map_or(total_deadline, |cap| cap.min(total_deadline));
    let mut deadline = (started + Duration::from_secs(timeout_secs)).min(total_deadline);
    // The native broker settles even after a worker disconnects. Narrow
    // its upstream timeout too, without changing the model request.
    let mut frame;
    let body = if let Some(end) = call_deadline {
        let ms = end.saturating_duration_since(Instant::now()).as_nanos().div_ceil(1_000_000);
        frame = body.clone();
        frame["_hrns_desktop_timeout_ms"] = json!(ms);
        &frame
    } else { body };
    let check = |end| -> Result<()> {
        #[cfg(feature = "full")]
        if crate::controller::idle_transport::interrupted() { bail!("cancelled") }
        Ok(crate::unix_transport::check(cancelled, end)?)
    };
    let mut socket = send_broker_request(path, body, &|| check(deadline))?;
    if long_response {deadline=total_deadline;}
    let mut preview_bytes=0usize;
    loop {
        let response = read_broker_frame(&mut socket, &|| check(deadline))?;
        if matches!(response["hrns_control"].as_str(),Some("preview"|"desktop_delta")) {
            if (body["hrns_control"]=="desktop_plan") != (response["hrns_control"]=="desktop_delta") {
                bail!("incorrect broker stream")
            }
            let Some(callback)=preview.as_deref_mut() else {bail!("unexpected broker preview frame")};
            let delta=response["delta"].as_str().filter(|delta|delta.len()<=4096)
                .context("invalid broker preview frame")?;
            preview_bytes=preview_bytes.checked_add(delta.len()).filter(|n|*n<=8*LIMIT)
                .context("broker preview exceeds bound")?;
            callback(delta);
            deadline=(Instant::now()+Duration::from_secs(timeout_secs)).min(total_deadline);
        } else {return Ok(response);}
    }
}

// Tests can supply one end of an anonymous socket per request, without a listener.
#[cfg(test)]
thread_local! {
    pub(crate) static TEST_BROKER: std::cell::RefCell<Option<std::sync::mpsc::Sender<std::os::unix::net::UnixStream>>> =
        const { std::cell::RefCell::new(None) };
}

fn send_broker_request(
    path: &Path, body: &Value, check: &dyn Fn() -> Result<()>,
) -> Result<std::os::unix::net::UnixStream> {
    check()?;
    let connect = || -> Result<std::os::unix::net::UnixStream> {
        #[cfg(test)]
        if let Some(sender) = TEST_BROKER.with_borrow(Clone::clone) {
            let (client, peer) = std::os::unix::net::UnixStream::pair()?;
            client.set_nonblocking(true)?;
            sender.send(peer).context("test broker closed")?;
            return Ok(client);
        }
        crate::unix_transport::connect(path).context("cannot connect to credential broker")
    };
    let mut socket = connect()?;
    let bytes = serde_json::to_vec(body)?;
    if bytes.len() > REQUEST_LIMIT {
        bail!("broker request too large");
    }
    crate::unix_transport::write_all_checked(&mut socket, &(bytes.len() as u32).to_be_bytes(), check)?;
    crate::unix_transport::write_all_checked(&mut socket, &bytes, check)?;
    Ok(socket)
}

fn read_broker_frame(
    socket: &mut std::os::unix::net::UnixStream, check: &dyn Fn() -> Result<()>,
) -> Result<Value> {
    let mut prefix = [0; 4];
    crate::unix_transport::read_exact_checked(socket, &mut prefix, check)
        .context("broker interrupted; request not retried")?;
    let len = u32::from_be_bytes(prefix) as usize;
    if len > LIMIT {bail!("broker response too large");}
    let mut data = vec![0; len];
    crate::unix_transport::read_exact_checked(socket, &mut data, check)
        .context("broker interrupted; request not retried")?;
    crate::json_bounds::parse(&data)
}

pub fn broker_budget_status(path:&Path) -> Result<Value> {
    let response=broker_complete(path,&json!({"hrns_control":"budget_status"}),2)?;
    checked_budget_status(response)
}

pub(crate) fn checked_budget_status(response: Value) -> Result<Value> {
    let observation=["ledger_id","in_flight_requests","observed_settlement_state"];
    if observation.iter().any(|key|response.get(key).is_some())
        && (observation.iter().any(|key|response.get(key).is_none())
            || (response["observed_settlement_state"]=="in_flight") != response["in_flight_requests"].as_u64().is_some_and(|n|n>0)
            || response["observed_settlement_state"]=="settled" &&
                (response["estimated_total_tokens"]!=false || response["halted"]==true)) {
            bail!("broker settlement observation unavailable or inconsistent");
        }
    if response["hrns_control"]!="budget_status"
        || response["requests_remaining"].as_u64().is_none()
        || response["token_threshold_remaining"].as_u64().is_none()
        || response.get("wall_time_remaining_ms").is_some_and(|value| value.as_u64().is_none())
        || response.get("halted").is_some_and(|value| value.as_bool().is_none())
        || response.get("scope_opening_lookup").is_some_and(|value| !value.is_boolean())
        || response.get("ledger_id").is_some_and(|v|v.as_str().is_none_or(|id|id.len()!=64 || !id.bytes().all(|b|b.is_ascii_digit() || (b'a'..=b'f').contains(&b))))
        || response.get("in_flight_requests").is_some_and(|v|v.as_u64().is_none())
        || response.get("observed_settlement_state").is_some_and(|v|!matches!(v.as_str(),Some("settled"|"in_flight"|"unknown"))) {
        bail!("broker budget status unavailable");
    }
    Ok(response)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn broker_previews_arrive_before_final_response() {
        use std::{io::{Read,Write},os::unix::net::UnixListener,thread};
        let directory=std::env::temp_dir().join(format!("hrns-preview-{}-{}",std::process::id(),
            std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_nanos()));
        std::fs::create_dir(&directory).unwrap();
        let path=directory.join("socket");
        let listener=UnixListener::bind(&path).unwrap();
        let peer=thread::spawn(move || {
            let (mut socket,_)=listener.accept().unwrap();
            let mut prefix=[0u8;4];socket.read_exact(&mut prefix).unwrap();
            let mut body=vec![0;u32::from_be_bytes(prefix) as usize];socket.read_exact(&mut body).unwrap();
            let request:Value=serde_json::from_slice(&body).unwrap();
            assert_eq!(request["hrns_control"],"preview");
            assert_eq!(request["request"]["model"],"fixture");
            for value in [json!({"hrns_control":"preview","delta":"first"}),
                json!({"hrns_control":"preview","delta":" 雪"}),
                json!({"status":"completed","output":[]})] {
                let bytes=serde_json::to_vec(&value).unwrap();
                socket.write_all(&(bytes.len() as u32).to_be_bytes()).unwrap();
                socket.write_all(&bytes).unwrap();
            }
        });
        let mut shown=String::new();
        let result=broker_complete_with_preview(&path,&json!({"model":"fixture"}),2,&mut |delta|shown.push_str(delta)).unwrap();
        assert_eq!(shown,"first 雪");
        assert_eq!(result["status"],"completed");
        peer.join().unwrap();
        std::fs::remove_file(path).unwrap();std::fs::remove_dir(directory).unwrap();
    }

    #[test]
    fn broker_preview_progress_extends_silence_deadline() {
        use std::{io::{Read,Write},os::unix::net::UnixListener,thread,time::Instant};
        let directory=std::env::temp_dir().join(format!("hrns-preview-idle-{}-{}",std::process::id(),
            std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_nanos()));
        std::fs::create_dir(&directory).unwrap();
        let path=directory.join("socket");
        let listener=UnixListener::bind(&path).unwrap();
        let peer=thread::spawn(move || {
            let (mut socket,_)=listener.accept().unwrap();
            let mut prefix=[0u8;4];socket.read_exact(&mut prefix).unwrap();
            let mut body=vec![0;u32::from_be_bytes(prefix) as usize];socket.read_exact(&mut body).unwrap();
            for value in [json!({"hrns_control":"preview","delta":"a"}),
                json!({"hrns_control":"preview","delta":"b"}),
                json!({"status":"completed","output":[]})] {
                thread::sleep(Duration::from_millis(600));
                let bytes=serde_json::to_vec(&value).unwrap();
                socket.write_all(&(bytes.len() as u32).to_be_bytes()).unwrap();
                socket.write_all(&bytes).unwrap();
            }
        });
        let started=Instant::now();let mut shown=String::new();
        let result=broker_complete_with_preview(&path,&json!({"model":"fixture"}),1,&mut |delta|shown.push_str(delta)).unwrap();
        assert!(started.elapsed()>Duration::from_secs(1));
        assert_eq!(shown,"ab");assert_eq!(result["status"],"completed");
        peer.join().unwrap();
        std::fs::remove_file(path).unwrap();std::fs::remove_dir(directory).unwrap();
    }

    #[test]
    fn headless_model_wait_uses_broker_whole_call_cap() {
        use std::{io::{Read,Write},os::unix::net::UnixListener,thread,time::Instant};
        let directory=std::env::temp_dir().join(format!("hrns-headless-stream-{}-{}",std::process::id(),
            std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_nanos()));
        std::fs::create_dir(&directory).unwrap();
        let path=directory.join("socket");let listener=UnixListener::bind(&path).unwrap();
        let peer=thread::spawn(move || {
            let (mut socket,_)=listener.accept().unwrap();
            let mut prefix=[0u8;4];socket.read_exact(&mut prefix).unwrap();
            let mut body=vec![0;u32::from_be_bytes(prefix) as usize];socket.read_exact(&mut body).unwrap();
            assert_eq!(serde_json::from_slice::<Value>(&body).unwrap()["model"],"fixture");
            thread::sleep(Duration::from_millis(1300));
            let bytes=serde_json::to_vec(&json!({"status":"completed","output":[]})).unwrap();
            socket.write_all(&(bytes.len() as u32).to_be_bytes()).unwrap();socket.write_all(&bytes).unwrap();
        });
        let started=Instant::now();
        let result=broker_complete_long(&path,&json!({"model":"fixture"}),1).unwrap();
        assert!(started.elapsed()>Duration::from_secs(1));assert_eq!(result["status"],"completed");
        peer.join().unwrap();std::fs::remove_file(path).unwrap();std::fs::remove_dir(directory).unwrap();
    }

    #[test]
    fn native_ledger_observation_is_atomic_typed_and_never_assumed_for_legacy_status() {
        let legacy=json!({"hrns_control":"budget_status","requests_remaining":4,"token_threshold_remaining":100,"estimated_total_tokens":false});
        assert!(checked_budget_status(legacy.clone()).is_ok());
        let mut good=legacy.clone();good["ledger_id"]=json!("a".repeat(64));good["in_flight_requests"]=json!(0);good["observed_settlement_state"]=json!("settled");
        assert!(checked_budget_status(good.clone()).is_ok());
        for field in ["ledger_id","in_flight_requests","observed_settlement_state"] {
            let mut missing=good.clone();missing.as_object_mut().unwrap().remove(field);
            assert!(checked_budget_status(missing).is_err());
        }
        for (field,value) in [("ledger_id",json!("bad")),("in_flight_requests",json!(-1)),
            ("in_flight_requests",json!(1)),("observed_settlement_state",json!("closed")),
            ("observed_settlement_state",json!("in_flight")),("estimated_total_tokens",json!(true)),("halted",json!(true))] {
            let mut bad=good.clone();bad[field]=value;assert!(checked_budget_status(bad).is_err());
        }
        good["in_flight_requests"]=json!(1);good["observed_settlement_state"]=json!("in_flight");good["estimated_total_tokens"]=json!(true);
        assert!(checked_budget_status(good.clone()).is_ok());
        good["in_flight_requests"]=json!(0);good["observed_settlement_state"]=json!("unknown");
        assert!(checked_budget_status(good).is_ok());
    }

    #[test]
    fn scope_lookup_capability_is_optional_and_never_coerced() {
        let base=json!({"hrns_control":"budget_status","requests_remaining":3,"token_threshold_remaining":1000});
        assert!(checked_budget_status(base.clone()).is_ok());
        for flag in [false,true] {let mut value=base.clone();value["scope_opening_lookup"]=json!(flag);assert!(checked_budget_status(value).is_ok());}
        for flag in [Value::Null,json!(1),json!("true"),json!({})] {let mut value=base.clone();value["scope_opening_lookup"]=flag;assert!(checked_budget_status(value).is_err());}
    }
    #[test]
    fn parent_wall_budget_is_optional_but_never_coerced() {
        let base=json!({"hrns_control":"budget_status","requests_remaining":3,
            "token_threshold_remaining":1000});
        assert!(checked_budget_status(base.clone()).is_ok());
        for value in [json!(0),json!(15000),json!(u64::MAX)] {
            let mut reply=base.clone();reply["wall_time_remaining_ms"]=value.clone();
            assert_eq!(checked_budget_status(reply).unwrap()["wall_time_remaining_ms"],value);
        }
        for value in [Value::Null,json!(-1),json!(1.5),json!("1000"),json!(true)] {
            let mut reply=base.clone();reply["wall_time_remaining_ms"]=value;
            assert!(checked_budget_status(reply).is_err());
        }
    }

    #[test]
    fn parent_halt_flag_is_optional_and_never_coerced() {
        let base=json!({"hrns_control":"budget_status","requests_remaining":6,"token_threshold_remaining":400000});
        assert!(checked_budget_status(base.clone()).is_ok());
        for value in [json!(true),json!(false)] {
            let mut reply=base.clone();reply["halted"]=value.clone();
            assert_eq!(checked_budget_status(reply).unwrap()["halted"],value);
        }
        for value in [Value::Null,json!(0),json!("false"),json!({})] {
            let mut reply=base.clone();reply["halted"]=value;
            assert!(checked_budget_status(reply).is_err());
        }
    }

    #[test]
    fn broker_trickling_a_body_cannot_restart_the_request_timeout() {
        use std::{
            io::{Read, Write},
            os::unix::{fs::DirBuilderExt, net::UnixListener},
            thread,
        };
        let directory = Path::new("/tmp").join(format!("hrns-broker-drip-{}", std::process::id()));
        std::fs::DirBuilder::new()
            .mode(0o700)
            .create(&directory)
            .unwrap();
        let path = directory.join("socket");
        let listener = UnixListener::bind(&path).unwrap();
        let server = thread::spawn(move || {
            let (mut socket, _) = listener.accept().unwrap();
            socket
                .set_read_timeout(Some(Duration::from_secs(2)))
                .unwrap();
            socket
                .set_write_timeout(Some(Duration::from_secs(2)))
                .unwrap();
            let mut prefix = [0; 4];
            socket.read_exact(&mut prefix).unwrap();
            assert_eq!(u32::from_be_bytes(prefix), 2);
            socket.read_exact(&mut [0; 2]).unwrap();
            let response =
                serde_json::to_vec(&json!({"status":"completed","padding":"x".repeat(256)}))
                    .unwrap();
            socket
                .write_all(&(response.len() as u32).to_be_bytes())
                .unwrap();
            for byte in response {
                if socket.write_all(&[byte]).is_err() {
                    break;
                }
                thread::sleep(Duration::from_millis(20));
            }
        });
        let start = Instant::now();
        let error = broker_complete(&path, &json!({}), 1).unwrap_err();
        assert!(error.to_string().contains("deadline exceeded"));
        assert!(start.elapsed() < Duration::from_secs(3));
        server.join().unwrap();
        std::fs::remove_file(path).unwrap();
        std::fs::remove_dir(directory).unwrap();
    }

    fn config() -> Config {
        Config {
            model: "test".into(),
            ..Config::default()
        }
    }

    #[test]
    fn keeps_reasoning_and_function_items_across_tool_roundtrip() {
        let output = json!([
            {"type":"reasoning","id":"reason","summary":[],"encrypted_content":"opaque"},
            {"type":"function_call","id":"fc","call_id":"call","name":"read",
                "namespace":"hrns","arguments":"{\"path\":\"a\"}","status":"completed"}
        ]);
        let result = completion(json!({"status":"completed","output":output,
            "usage":{"total_tokens":42}}))
        .unwrap();
        let message = &result["choices"][0]["message"];
        assert_eq!(message["tool_calls"][0]["id"], "call");
        let wire = request(
            &json!({"messages":[
                {"role":"system","content":"instructions"},message,
                {"role":"tool","tool_call_id":"call","content":"result"}
            ]}),
            &config(),
        )
        .unwrap();
        assert_eq!(wire["input"][0]["role"], "developer");
        assert_eq!(wire["input"][1], output[0]);
        assert_eq!(wire["input"][2], output[1]);
        assert_eq!(wire["input"][3]["call_id"], "call");
        assert_eq!(wire["store"], false);
        assert_eq!(wire["stream"], true);
        assert_eq!(wire["max_output_tokens"],2048);
        assert_eq!(result["usage"]["total_tokens"], 42);
    }
    #[cfg(feature="full")]
    #[test]
    fn native_thinking_survives_actual_storage_reopen_and_responses_tool_roundtrip() {
        let (_,outcome,blocks)=crate::controller::anthropic::history::fixture();
        let crate::controller::stream::Outcome::Completed(done)=outcome else {panic!()};
        let reply=completion(done).unwrap();
        let message=reply["choices"][0]["message"].clone();
        assert_eq!(message["content"],"visible");
        struct Temp(std::path::PathBuf);
        impl Drop for Temp { fn drop(&mut self) {let _=std::fs::remove_dir_all(&self.0);} }
        let root=Temp(std::env::temp_dir().join(format!("hrns-native-history-{}-{}",std::process::id(),
            std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_nanos())));
        std::fs::create_dir(&root.0).unwrap();
        let store=crate::storage::Storage::open(&root.0).unwrap();
        store.save("history",&message).unwrap();drop(store);
        let store=crate::storage::tests::reopen(&root.0);
        let restored=store.load("history").unwrap().unwrap();assert_eq!(message,restored);drop(store);
        let cfg=Config{model:"claude-fixture".into(),broker_stdio:true,max_output_tokens:32,
            model_options:json!({"reasoning_effort":"low"}),..Config::default()};
        let chat=json!({"messages":[{"role":"system","content":"rules"},{"role":"user","content":"go"},
            restored,{"role":"tool","tool_call_id":"tool1","content":"result"}],
            "tools":[{"type":"function","function":{"name":"read","description":"read","parameters":{"type":"object"}}}]});
        let next=request(&chat,&cfg).unwrap();
        let native=crate::controller::anthropic::request(&next).unwrap();
        assert_eq!(native["messages"][1]["content"],json!(blocks));
        let mut foreign=cfg.clone();foreign.model="gpt-fixture".into();
        assert!(request(&chat,&foreign).is_err());
    }

    #[test]
    fn later_system_messages_become_tagged_user_notes() {
        let wire = request(
            &json!({"messages":[
                {"role":"system","content":"instructions"},
                {"role":"user","content":"go"},
                {"role":"system","content":"Budget: 9 requests remain."}
            ]}),
            &config(),
        )
        .unwrap();
        assert_eq!(wire["input"][0], json!({"role":"developer","content":"instructions"}));
        assert_eq!(wire["input"][2]["role"], "user");
        assert_eq!(wire["input"][2]["content"],
            "<harness_note>\nBudget: 9 requests remain.\n</harness_note>");
        assert!(wire["input"].as_array().unwrap().iter().skip(1).all(|i| i["role"] != "developer"));
    }

    #[test]
    fn response_output_limit_is_explicit_and_bounded() {
        let input=json!({"messages":[{"role":"user","content":"go"}]});
        let mut config=config();
        config.max_output_tokens=16;
        assert_eq!(request(&input,&config).unwrap()["max_output_tokens"],16);
        config.max_output_tokens=15;
        assert!(request(&input,&config).is_err());
    }

    #[test]
    fn rejects_partial_results_and_foreign_tools() {
        for status in ["incomplete", "failed", "in_progress"] {
            assert!(completion(json!({"status":status,"output":[]})).is_err());
        }
        assert!(completion(json!({"status":"completed","output":[
            {"type":"function_call","namespace":"foreign","name":"read","call_id":"a","arguments":"{}"}
        ]})).is_err());
    }

    #[test]
    fn namespaces_tools_and_rejects_unsupported_options() {
        let body = json!({"messages":[],"tools":[{"type":"function","function":{
            "name":"read","description":"read","parameters":{"type":"object"}
        }}]});
        let mut cfg = config();
        cfg.model_options = json!({"reasoning_effort":"medium", "reasoning_summary":"auto", "verbosity":"low"});
        let request = super::request(&body, &cfg).unwrap();
        assert_eq!(request["tools"][0]["type"], "namespace");
        assert_eq!(request["reasoning"], json!({"effort":"medium","summary":"auto"}));
        assert_eq!(request["text"], json!({"verbosity":"low"}));
        cfg.model_options=json!({"reasoning_effort":"default"});
        assert!(super::request(&body,&cfg).unwrap().get("reasoning").is_none());
        cfg.model_options = json!({"verbosity":"invalid"});
        assert!(super::request(&body, &cfg).is_err());
        cfg.model_options = json!({"temperature":0});
        assert!(super::request(&body, &cfg).is_err());
    }
}
