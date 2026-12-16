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
    let mut stop = false;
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
        if stop
            || choice["index"] != 0
            || !part.is_object()
            || !part["role"].is_null() && part["role"] != "assistant"
            || ["refusal", "tool_calls", "function_call"]
                .iter()
                .any(|k| !part[*k].is_null())
            || !choice["finish_reason"].is_null() && choice["finish_reason"] != "stop"
        {
            bail!("invalid desktop response")
        }
        stop = choice["finish_reason"] == "stop";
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
    if !stop {
        bail!("missing desktop stop")
    }
    usage["latency_ms"] = with_first_byte(
        json!({"headers":headers,"first_token":first,"total":start.elapsed().as_millis()}),
        start,
    );
    Ok(
        json!({"choices":[{"message":{"role":"assistant","content":text},"finish_reason":"stop"}],"usage":usage}),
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
