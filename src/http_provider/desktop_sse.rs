//! Bounded, tool-free Chat Completions SSE for the desktop planner only.
use super::*;
use std::io::{BufRead, BufReader};
use std::time::Instant;

pub(super) fn collect(
    reader: impl Read,
    delta: &mut dyn FnMut(&str),
    start: Instant,
    headers: u64,
    key: Option<&str>,
) -> Result<Value> {
    let mut reader = BufReader::new(reader.take(1024 * 1024 + 1));
    let mut text = String::new();
    let mut usage = json!({});
    let mut finish = None;
    let mut first = None;
    let mut emitted = 0;
    loop {
        let mut line = String::new();
        if reader.read_line(&mut line)? == 0 || reader.get_ref().limit() == 0 {
            bail!("incomplete or oversized desktop stream")
        }
        let Some(data) = line.strip_prefix("data:").map(str::trim) else {
            continue;
        };
        if data == "[DONE]" {
            break;
        }
        let chunk = crate::json_bounds::parse(data.as_bytes())?;
        if !chunk["error"].is_null() {
            bail!("desktop stream error")
        }
        if chunk["usage"].is_object() {
            usage = chunk["usage"].clone();
        }
        let choices = chunk["choices"]
            .as_array()
            .context("invalid desktop choices")?;
        if choices.is_empty() && chunk["usage"].is_object() {
            continue;
        }
        let [choice] = choices.as_slice() else {
            bail!("invalid desktop choice")
        };
        let part = &choice["delta"];
        // Some routes repeat the finish in empty chunks that carry only usage.
        // Text after it, or another reason, is still refused.
        let reason = &choice["finish_reason"];
        if finish.is_some()
            && (!part["content"].is_null() && part["content"] != ""
                || !reason.is_null() && reason.as_str() != finish)
            || choice["index"] != 0
            || !part.is_object()
            || !part["role"].is_null() && part["role"] != "assistant"
            || ["refusal", "tool_calls", "function_call"]
                .iter()
                .any(|k| !part[*k].is_null())
            || !reason.is_null() && !matches!(reason.as_str(), Some("stop" | "length"))
        {
            bail!("invalid desktop response")
        }
        match reason.as_str() {
            Some("stop") => finish = Some("stop"),
            Some("length") => finish = Some("length"),
            _ => {}
        }
        if !part["content"].is_null() {
            let piece = part["content"].as_str().context("invalid desktop text")?;
            if !piece.is_empty() {
                first.get_or_insert(start.elapsed().as_millis() as u64);
            }
            if text.len() + piece.len() > 18 * 1024 {
                bail!("desktop stream exceeds bound")
            }
            text.push_str(piece);
            if key.is_some_and(|k| !k.is_empty() && text.contains(k)) {
                bail!("protected data")
            }
            // Credentials cannot contain newlines. Only release complete lines.
            if let Some(i) = text[emitted..].rfind('\n') {
                let end = emitted + i + 1;
                delta(&text[emitted..end]);
                emitted = end;
            }
        }
    }
    let finish = finish.context("missing desktop stop")?;
    usage["latency_ms"] = with_first_byte(
        json!({"headers":headers,"first_token":first,"total":start.elapsed().as_millis()}),
        start,
    );
    Ok(
        json!({"choices":[{"message":{"role":"assistant","content":text},"finish_reason":finish}],"usage":usage}),
    )
}

#[test]
fn split_stream_checks_credentials_before_releasing_a_line() {
    let mut input = String::new();
    for (text, finish) in [("first", false), (" line\nnext", false), (" line", true)] {
        let chunk = json!({"choices":[{"index":0,"delta":{"content":text},"finish_reason":finish.then_some("stop")}]});
        input.push_str(&format!("data: {chunk}\n\n"));
    }
    input.push_str("data: [DONE]\n\n");
    let mut shown = String::new();
    let r = collect(
        input.as_bytes(),
        &mut |s| shown.push_str(s),
        Instant::now(),
        0,
        None,
    )
    .unwrap();
    assert_eq!(shown, "first line\n");
    assert_eq!(
        r["choices"][0]["message"]["content"],
        "first line\nnext line"
    );
    assert!(
        collect(
            input.as_bytes(),
            &mut |_| panic!(),
            Instant::now(),
            0,
            Some("first line")
        )
        .is_err()
    );
}

#[test]
fn empty_chunks_after_stop_carry_usage_but_never_text() {
    // Workers AI repeats the stop twice after the last text, with the totals.
    let run = |tail: Value| {
        let mut input = String::new();
        for chunk in [
            json!({"choices":[{"index":0,"delta":{"role":"assistant","content":""},"finish_reason":null}],"usage":{"total_tokens":9}}),
            json!({"choices":[{"index":0,"delta":{"content":"wait"},"finish_reason":"stop"}],"usage":{"total_tokens":5}}),
            json!({"choices":[{"index":0,"delta":{},"finish_reason":"stop"}],"usage":{"total_tokens":0}}),
            tail,
        ] {
            input.push_str(&format!("data: {chunk}\n\n"));
        }
        input.push_str("data: [DONE]\n\n");
        collect(input.as_bytes(), &mut |_| {}, Instant::now(), 0, None)
    };
    let tail = |delta: Value, finish: Value| json!({"choices":[{"index":0,"delta":delta,"finish_reason":finish}],"usage":{"total_tokens":14}});
    let r = run(tail(json!({}), json!("stop"))).unwrap();
    assert_eq!(r["choices"][0]["message"]["content"], "wait");
    assert_eq!(r["usage"]["total_tokens"], 14);
    for bad in [
        tail(json!({"content":"\npress #1"}), json!("stop")),
        tail(json!({"tool_calls":[]}), json!("stop")),
        tail(json!({}), json!("length")),
    ] {
        assert!(run(bad).is_err());
    }
}

#[test]
fn desktop_sse_preserves_length_and_usage() {
    let input = b"data: {\"choices\":[{\"index\":0,\"delta\":{\"content\":\"cut\"},\"finish_reason\":\"length\"}],\"usage\":{\"total_tokens\":2048}}\n\ndata: [DONE]\n\n";
    let reply = collect(&input[..], &mut |_| {}, Instant::now(), 0, None).unwrap();
    assert_eq!(reply["choices"][0]["finish_reason"], "length");
    assert_eq!(reply["usage"]["total_tokens"], 2048);
    // Workers AI repeats a cut the same way as a stop.
    let again = |reason: &str| {
        let end = format!("data: {{\"choices\":[{{\"index\":0,\"delta\":{{}},\"finish_reason\":\"{reason}\"}}],\"usage\":{{\"total_tokens\":9}}}}\n\ndata: [DONE]\n\n");
        let input = String::from_utf8_lossy(input).replace("data: [DONE]\n\n", &end);
        collect(input.as_bytes(), &mut |_| {}, Instant::now(), 0, None)
    };
    assert_eq!(again("length").unwrap()["choices"][0]["finish_reason"], "length");
    assert!(again("stop").is_err());
}
