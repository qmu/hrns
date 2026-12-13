//! Bounded SSE completion collector. Deltas never authorize a tool action.
use crate::error::{Context, Result};
use serde_json::{Value, json};
use std::{collections::BTreeMap, io::BufRead};

pub const LIMIT: usize = 1024 * 1024;
/// Model request frames carry the whole conversation; Full's elastic context
/// reaches 3 MiB, so requests get more room than responses and stream lines.
pub const REQUEST_LIMIT: usize = 4 * 1024 * 1024;
pub enum Outcome {
    Completed(Value),
    ClaudeCommandFailed,
    Incomplete {
        output_limit: bool,
        total_tokens: Option<u64>,
    },
    Failed {
        status: u16,
        body: Value,
        parsed: bool,
    },
}

pub(super) fn line<R: BufRead>(reader: &mut R, total: &mut usize) -> Result<Option<Vec<u8>>> {
    let mut result = Vec::new();
    loop {
        if crate::controller::stopped() {
            bail!("inference cancelled");
        }
        let chunk = reader.fill_buf()?;
        if chunk.is_empty() {
            return if result.is_empty() {
                Ok(None)
            } else {
                bail!("unterminated SSE line")
            };
        }
        let size = chunk
            .iter()
            .position(|&b| b == b'\n')
            .map_or(chunk.len(), |n| n + 1);
        *total += size;
        if *total > 8 * LIMIT || result.len() + size > LIMIT + 2 {
            bail!("SSE byte bound exceeded");
        }
        let ended = chunk[size - 1] == b'\n';
        result.extend_from_slice(&chunk[..size]);
        reader.consume(size);
        if ended {
            result.pop();
            if result.last() == Some(&b'\r') {
                result.pop();
            }
            return Ok(Some(result));
        }
    }
}

fn allowed_item(item: &Value, allow_custom: bool, computer:bool) -> bool {
    item.is_object()
        && (matches!(
            item["type"].as_str(),
            Some("message" | "reasoning" | "function_call")
        ) || computer && item["type"]=="computer_call" || allow_custom && item["type"] == "custom_tool_call")
        && item.get("status").is_none_or(|value| value == "completed")
}

/// Stamps the first stream chunk holding an output delta, for the latency receipt.
pub struct FirstDelta<R> {
    inner: R,
    started: std::time::Instant,
    seen: std::rc::Rc<std::cell::Cell<Option<u64>>>,
}
impl<R> FirstDelta<R> {
    pub fn new(inner: R, started: std::time::Instant, seen: std::rc::Rc<std::cell::Cell<Option<u64>>>) -> Self {
        Self { inner, started, seen }
    }
}
impl<R: std::io::Read> std::io::Read for FirstDelta<R> {
    fn read(&mut self, out: &mut [u8]) -> std::io::Result<usize> { self.inner.read(out) }
}
impl<R: std::io::BufRead> std::io::BufRead for FirstDelta<R> {
    fn fill_buf(&mut self) -> std::io::Result<&[u8]> {
        let buffer = self.inner.fill_buf()?;
        if self.seen.get().is_none() && buffer.windows(6).any(|part| part == b"_delta" || part == b".delta") {
            self.seen.set(Some(self.started.elapsed().as_millis() as u64));
        }
        Ok(buffer)
    }
    fn consume(&mut self, amount: usize) { self.inner.consume(amount) }
}

#[cfg(test)]
pub fn collect<R: BufRead>(reader: R) -> Result<Outcome> {
    collect_profile(reader, false)
}

#[cfg(test)]
pub fn collect_profile<R: BufRead>(reader: R, allow_custom: bool) -> Result<Outcome> {
    collect_profile_with_preview(reader, allow_custom, |_| {})
}

/// Sends provisional assistant text as it arrives. Callers must not treat a
/// preview as a completed response or use it to authorize a tool action.
pub fn collect_profile_with_preview<R: BufRead>(
    reader:R, allow_custom:bool, preview:impl FnMut(&str),
) -> Result<Outcome> {collect_with_tools(reader,allow_custom,false,preview)}

pub fn collect_with_tools<R:BufRead>(
    mut reader:R, allow_custom:bool, computer:bool, mut preview:impl FnMut(&str),
) -> Result<Outcome> {
    let mut total = 0;
    let mut data = Vec::new();
    let mut has_data = false;
    let mut snapshots = BTreeMap::new();
    let mut snapshot_bytes = 0;
    while let Some(line) = line(&mut reader, &mut total)? {
        if line.is_empty() {
            if !has_data {
                continue;
            }
            let event = crate::controller::json::parse(&data)?;
            data.clear();
            has_data = false;
            match event
                .get("type")
                .and_then(Value::as_str)
                .context("SSE event type missing")?
            {
                "response.output_text.delta" => {
                    if let Some(delta) = event.get("delta").and_then(Value::as_str) {
                        preview(delta);
                    }
                }
                "response.failed" => {
                    return Ok(Outcome::Failed {
                        status: 200,
                        body: json!({"error":event.pointer("/response/error")}),
                        parsed: true,
                    });
                }
                "error" => {
                    return Ok(Outcome::Failed {
                        status: 200,
                        body: json!({"error":event.get("error").unwrap_or(&event)}),
                        parsed: true,
                    });
                }
                "response.incomplete" => {
                    let response = event.get("response").filter(|v| v.is_object())
                        .context("incomplete response missing")?;
                    if response.get("status").and_then(Value::as_str) != Some("incomplete") {
                        bail!("inconsistent incomplete response");
                    }
                    return Ok(Outcome::Incomplete {
                        output_limit: response.pointer("/incomplete_details/reason")
                            .and_then(Value::as_str) == Some("max_output_tokens"),
                        total_tokens: response.pointer("/usage/total_tokens")
                            .and_then(Value::as_u64).filter(|n| *n <= 1_000_000_000),
                    });
                }
                "response.output_item.done" => {
                    let index = event
                        .get("output_index")
                        .and_then(Value::as_u64)
                        .context("output index missing")?;
                    let item = event
                        .get("item")
                        .filter(|v| v.is_object())
                        .context("output item missing")?;
                    // Fixed diagnostic categories only: provider-controlled text,
                    // arguments and opaque reasoning must not enter error receipts.
                    if index >= 128 {
                        bail!("invalid finalized output: index exceeds bound");
                    }
                    if snapshots.contains_key(&index) {
                        bail!("invalid finalized output: duplicate index");
                    }
                    if item.get("status").is_some_and(|v| v.as_str() != Some("completed")) {
                        bail!("invalid finalized output: status not completed");
                    }
                    if !allowed_item(item, allow_custom,computer) {
                        bail!("invalid finalized output: item type not permitted");
                    }
                    snapshot_bytes += serde_json::to_vec(item)?.len();
                    if snapshot_bytes > LIMIT {
                        bail!("finalized output exceeds bound");
                    }
                    snapshots.insert(index, item.clone());
                }
                "response.completed" => {
                    let mut response = event
                        .get("response")
                        .filter(|v| v.is_object())
                        .cloned()
                        .context("completion missing")?;
                    if response.get("status").and_then(Value::as_str) != Some("completed")
                        || response.get("error").is_some_and(|v| !v.is_null())
                    {
                        bail!("inconsistent completion");
                    }
                    let output = response
                        .get("output")
                        .and_then(Value::as_array)
                        .context("completion output missing")?;
                    if output.len() > 128
                        || output.iter().any(|item| !allowed_item(item, allow_custom,computer))
                    {
                        bail!("unsupported completed output")
                    }
                    if computer && !output.is_empty() && snapshots.iter().any(|(index,item)|output.get(*index as usize)!=Some(item)) {
                        bail!("inconsistent finalized computer output");
                    }
                    if output.is_empty() && !snapshots.is_empty() {
                        if !snapshots.keys().copied().eq(0..snapshots.len() as u64) {
                            bail!("finalized output has gaps");
                        }
                        response["output"] = Value::Array(snapshots.into_values().collect());
                    }
                    if serde_json::to_vec(&response)?.len() > LIMIT {
                        bail!("completion exceeds bound");
                    }
                    return Ok(Outcome::Completed(response));
                }
                _ => (),
            }
        } else if let Some(value) = line.strip_prefix(b"data:") {
            let value = value.strip_prefix(b" ").unwrap_or(value);
            if has_data {
                data.push(b'\n');
            }
            if data.len() + value.len() > LIMIT {
                bail!("SSE event exceeds bound");
            }
            data.extend_from_slice(value);
            has_data = true;
        }
    }
    bail!("stream ended before completed event")
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Cursor;
    fn events(values: Vec<Value>) -> Vec<u8> {
        values
            .into_iter()
            .flat_map(|v| format!("data: {v}\n\n").into_bytes())
            .collect()
    }
    #[test]
    fn preview_is_provisional_even_when_completion_fails() {
        let data = events(vec![
            json!({"type":"response.output_text.delta","delta":"first"}),
            json!({"type":"response.output_text.delta","delta":" text"}),
            json!({"type":"response.failed","response":{"error":{"message":"failed"}}}),
        ]);
        let mut shown = String::new();
        let outcome = collect_profile_with_preview(Cursor::new(data), false, |delta| shown.push_str(delta)).unwrap();
        assert_eq!(shown, "first text");
        assert!(matches!(outcome, Outcome::Failed { .. }));
    }
    #[test]
    fn finalized_tool_and_encrypted_reasoning_are_preserved() {
        let reasoning =
            json!({"type":"reasoning","id":"reason","encrypted_content":"opaque","summary":[]});
        let call = json!({"type":"function_call","namespace":"hrns","call_id":"write-one","name":"write","arguments":"{}"});
        let data = events(vec![
            json!({"type":"response.output_item.done","output_index":0,"item":reasoning}),
            json!({"type":"response.output_item.done","output_index":1,"item":call}),
            json!({"type":"response.completed","response":{"status":"completed","output":[],"usage":{"total_tokens":7}}}),
        ]);
        let Outcome::Completed(result) = collect(Cursor::new(data)).unwrap() else {
            panic!("completion expected")
        };
        assert_eq!(result["output"], json!([reasoning, call]));
    }
    #[test]
    fn custom_calls_require_explicit_profile_for_snapshots_and_final_arrays() {
        let call = json!({"type":"custom_tool_call","id":"patch","call_id":"one","name":"apply_patch","input":"*** Begin Patch\n*** End Patch"});
        for snapshots in [false, true] {
            let mut values = Vec::new();
            if snapshots {
                values
                    .push(json!({"type":"response.output_item.done","output_index":0,"item":call}));
            }
            values.push(json!({"type":"response.completed","response":{"status":"completed","output":if snapshots {json!([])} else {json!([call])}}}));
            let data = events(values);
            assert!(collect(Cursor::new(&data)).is_err());
            let Outcome::Completed(result) = collect_profile(Cursor::new(data), true).unwrap()
            else {
                panic!("completion expected")
            };
            assert_eq!(result["output"], json!([call]));
        }
    }
    #[test]
    fn interrupted_incomplete_duplicate_and_oversized_streams_fail() {
        for data in [
            events(vec![
                json!({"type":"response.output_text.delta","delta":"not committed"}),
            ]),
            events(vec![json!({"type":"response.incomplete"})]),
            events(vec![
                json!({"type":"response.completed","response":{"status":"completed","output":[],"error":{"message":"bad"}}}),
            ]),
            vec![b'x'; LIMIT + 3],
            b"data: {\"type\":\"x\",\"type\":\"response.completed\"}\n\n".to_vec(),
        ] {
            assert!(collect(Cursor::new(data)).is_err());
        }
        let item = json!({"type":"reasoning"});
        let event = json!({"type":"response.output_item.done","output_index":0,"item":item});
        assert!(collect(Cursor::new(events(vec![event.clone(), event]))).is_err());
    }

    #[test]
    fn finalized_rejection_reasons_are_distinct_and_do_not_echo_provider_content() {
        let secret = "PRIVATE_PROVIDER_CONTENT";
        let reasoning = json!({"type":"reasoning","encrypted_content":secret});
        let done = |index, item| json!({"type":"response.output_item.done","output_index":index,"item":item});
        let cases = [
            (vec![done(128, reasoning.clone())], "index exceeds bound"),
            (vec![done(0, reasoning.clone()), done(0, reasoning)], "duplicate index"),
            (vec![done(0, json!({"type":"reasoning","status":secret}))], "status not completed"),
            (vec![done(0, json!({"type":secret,"arguments":secret}))], "item type not permitted"),
            (vec![done(0, json!({"type":"custom_tool_call","input":secret}))], "item type not permitted"),
        ];
        for (values, reason) in cases {
            let error = match collect(Cursor::new(events(values))) {
                Err(error) => error.to_string(),
                Ok(_) => panic!("invalid output accepted"),
            };
            assert_eq!(error, format!("invalid finalized output: {reason}"));
            assert!(!error.contains(secret));
        }
        // Malformed or nonterminal statuses remain rejected even for an allowed
        // custom-tool profile. Diagnostics must never broaden the accepted set.
        for status in [Value::Null, json!(7), json!("in_progress"), json!("incomplete")] {
            let data = events(vec![done(0, json!({"type":"custom_tool_call","status":status}))]);
            assert!(matches!(collect_profile(Cursor::new(data), true), Err(error)
                if error.to_string() == "invalid finalized output: status not completed"));
        }
    }

    #[test]
    fn incomplete_output_limit_is_terminal_without_exposing_partial_tool_items() {
        let data = events(vec![
            json!({"type":"response.output_item.done","output_index":0,
                "item":{"type":"function_call","name":"write","arguments":"{}"}}),
            json!({"type":"response.incomplete","response":{"status":"incomplete",
                "incomplete_details":{"reason":"max_output_tokens"},
                "usage":{"total_tokens":321},"output":[]}}),
        ]);
        assert!(matches!(collect(Cursor::new(data)).unwrap(), Outcome::Incomplete {
            output_limit: true, total_tokens: Some(321)
        }));
    }
}
