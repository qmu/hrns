//! Reconstruct client events only after the native broker validates completion.
use crate::{
    controller::stream::LIMIT,
    error::{Context, Result},
};
use serde_json::{Value, json};
struct Events {
    data: Vec<u8>,
    sequence: u64,
}
impl Events {
    fn emit(&mut self, mut event: Value) -> Result<()> {
        event["sequence_number"] = json!(self.sequence);
        self.sequence += 1;
        let encoded = serde_json::to_vec(&event)?;
        if self.data.len() + encoded.len() + 8 > 8 * LIMIT {
            bail!("buffered event delivery exceeds bound")
        }
        self.data.extend(b"data: ");
        self.data.extend(encoded);
        self.data.extend(b"\n\n");
        Ok(())
    }
}
#[cfg(test)]
pub fn completed(value: &Value) -> Result<Vec<u8>> {
    completed_profile(value, false)
}

pub fn completed_profile(value: &Value, allow_custom: bool) -> Result<Vec<u8>> {
    if value["status"] != "completed"
        || value.get("error").is_some_and(|v| !v.is_null())
        || serde_json::to_vec(value)?.len() > LIMIT
    {
        bail!("validated completion required")
    }
    let output = value["output"]
        .as_array()
        .context("completion output required")?;
    if output.len() > 128 {
        bail!("completion item bound")
    }
    let mut stream = Events {
        data: Vec::new(),
        sequence: 0,
    };
    let mut created = value.clone();
    created["status"] = json!("in_progress");
    created["output"] = json!([]);
    stream.emit(json!({"type":"response.created","response":created}))?;
    for (index, item) in output.iter().enumerate() {
        let id = item["id"]
            .as_str()
            .filter(|v| !v.is_empty())
            .context("completion item id required")?;
        let mut added = item.clone();
        added["status"] = json!("in_progress");
        match item["type"].as_str() {
            Some("function_call") => {
                let arguments = item["arguments"]
                    .as_str()
                    .context("function arguments required")?;
                added["arguments"] = json!("");
                stream.emit(
                    json!({"type":"response.output_item.added","output_index":index,"item":added}),
                )?;
                stream.emit(json!({"type":"response.function_call_arguments.delta","output_index":index,"item_id":id,"delta":arguments}))?;
                stream.emit(json!({"type":"response.function_call_arguments.done","output_index":index,"item_id":id,"arguments":arguments}))?;
            }
            Some("custom_tool_call") if allow_custom => {
                let input = item["input"]
                    .as_str()
                    .context("custom tool input required")?;
                added["input"] = json!("");
                stream.emit(
                    json!({"type":"response.output_item.added","output_index":index,"item":added}),
                )?;
                stream.emit(json!({"type":"response.custom_tool_call_input.delta","output_index":index,"item_id":id,"delta":input}))?;
                stream.emit(json!({"type":"response.custom_tool_call_input.done","output_index":index,"item_id":id,"input":input}))?;
            }
            Some("message") => {
                let content = item["content"]
                    .as_array()
                    .context("message content required")?;
                if content.len() > 128 {
                    bail!("message part bound")
                }
                added["content"] = json!([]);
                stream.emit(
                    json!({"type":"response.output_item.added","output_index":index,"item":added}),
                )?;
                for (content_index, part) in content.iter().enumerate() {
                    let (kind, field) = match part["type"].as_str() {
                        Some("output_text") => ("output_text", "text"),
                        Some("refusal") => ("refusal", "refusal"),
                        _ => bail!("unsupported message part"),
                    };
                    let text = part[field].as_str().context("message part text required")?;
                    let mut empty = part.clone();
                    empty[field] = json!("");
                    stream.emit(json!({"type":"response.content_part.added","output_index":index,"item_id":id,"content_index":content_index,"part":empty}))?;
                    stream.emit(json!({"type":format!("response.{kind}.delta"),"output_index":index,"item_id":id,"content_index":content_index,"delta":text}))?;
                    let mut done = json!({"type":format!("response.{kind}.done"),"output_index":index,"item_id":id,"content_index":content_index});
                    done[field] = json!(text);
                    stream.emit(done)?;
                    stream.emit(json!({"type":"response.content_part.done","output_index":index,"item_id":id,"content_index":content_index,"part":part}))?;
                }
            }
            Some("reasoning") => {
                added["summary"] = json!([]);
                stream.emit(
                    json!({"type":"response.output_item.added","output_index":index,"item":added}),
                )?;
            }
            _ => bail!("unsupported finalized output item"),
        }
        stream
            .emit(json!({"type":"response.output_item.done","output_index":index,"item":item}))?;
    }
    stream.emit(json!({"type":"response.completed","response":value}))?;
    Ok(stream.data)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn custom_delivery_requires_profile_and_preserves_exact_input() {
        let input = "*** Begin Patch\n*** End Patch";
        let value = json!({"id":"response","status":"completed","error":null,"output":[{"id":"patch","type":"custom_tool_call","call_id":"one","name":"apply_patch","input":input}]});
        assert!(completed(&value).is_err());
        let bytes = completed_profile(&value, true).unwrap();
        let text = String::from_utf8(bytes).unwrap();
        let events: Vec<Value> = text
            .lines()
            .filter_map(|line| line.strip_prefix("data: "))
            .map(|line| serde_json::from_str(line).unwrap())
            .collect();
        assert!(events.iter().any(
            |event| event["type"] == "response.custom_tool_call_input.done"
                && event["input"] == input
        ));
        assert_eq!(events.last().unwrap()["response"], value);
    }
    #[test]
    fn pinned_client_fixture_events_match_native_serialization() {
        for (value, expected) in [
            (
                include_str!("../../tests/fixtures/mcp-delivery/native_mcp_delivery_call.json"),
                include_bytes!("../../tests/fixtures/mcp-delivery/native_mcp_delivery_call.sse").as_slice(),
            ),
            (
                include_str!("../../tests/fixtures/mcp-delivery/native_mcp_delivery_message.json"),
                include_bytes!("../../tests/fixtures/mcp-delivery/native_mcp_delivery_message.sse").as_slice(),
            ),
        ] {
            let value = crate::controller::json::parse(value.as_bytes()).unwrap();
            assert_eq!(completed(&value).unwrap(), expected);
        }
    }
    #[test]
    fn final_reasoning_and_refusal_are_preserved_and_invalid_parts_fail_closed() {
        let mut value = json!({"id":"response","status":"completed","error":null,"output":[{"type":"reasoning","id":"reason","summary":[],"encrypted_content":"opaque"},{"type":"message","id":"message","content":[{"type":"refusal","refusal":"declined"}]}]});
        let bytes = completed(&value).unwrap();
        let text = String::from_utf8(bytes).unwrap();
        assert!(text.contains("response.refusal.done"));
        assert!(text.contains("opaque"));
        value["output"][1]["content"][0]["type"] = json!("unknown");
        assert!(completed(&value).is_err());
        value["status"] = json!("incomplete");
        assert!(completed(&value).is_err());
    }
}
