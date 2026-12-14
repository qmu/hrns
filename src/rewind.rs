//! `/rewind`: takes the last request and what followed it off a conversation. The saved messages
//! are cut back to before that request; the event journal is only appended to (a `rewound` event),
//! and readers drop the events from the last request on. Files are left alone (that is `/undo`).
use crate::error::Result;
#[cfg(feature = "standard")]
use serde_json::Value;
use serde_json::json;
#[cfg(feature = "standard")]
use sha2::{Digest, Sha256};
use std::path::Path;

/// Returns the request that was taken off.
pub(crate) fn rewind(root: &Path, session: &str) -> Result<String> {
    let storage = crate::storage::Storage::open(root)?;
    let Some(mut state) = storage.load(session)? else {
        bail!("このセッションにはまだ依頼がありません")
    };
    let messages = state["messages"]
        .as_array()
        .ok_or_else(|| err!("保存されたセッションを読めません"))?;
    #[cfg(feature = "standard")]
    let pins = state["skills"]["pins"].as_array();
    let last = messages
        .iter()
        .rposition(crate::turn_input::is_user_request)
        .ok_or_else(|| err!("このセッションにはまだ依頼がありません"))?;
    let prompt = crate::turn_input::original_message(&messages[last]);
    #[cfg(feature = "standard")]
    let retained = pins.map(|pins| {
        pins.iter()
            .filter(|pin| messages[..last].iter().any(|message| has_source(pin, message)))
            .cloned()
            .collect::<Vec<_>>()
    });
    let prompt = prompt.to_owned();
    state["messages"].as_array_mut().unwrap().truncate(last);
    #[cfg(feature = "standard")]
    if let Some(pins) = retained {
        state["skills"]["pins"] = json!(pins);
    }
    state["completed"] = json!(true);
    storage.save(session, &state)?;
    storage.append(session, &json!({"type":"rewound","text":prompt,"original_input":prompt}))?;
    Ok(prompt)
}

#[cfg(feature = "standard")]
const RESTORE_HEADER: &str = "Activated Agent Skills kept from earlier in this conversation (already active; do not activate again):\n\n";

#[cfg(feature = "standard")]
fn has_source(pin: &Value, message: &Value) -> bool {
    let Some(text) = message["content"].as_str() else {
        return false;
    };
    let Some(name) = pin["name"].as_str() else {
        return false;
    };
    let Some(bytes) = pin["bytes"]
        .as_u64()
        .and_then(|bytes| usize::try_from(bytes).ok())
    else {
        return false;
    };
    let candidate = if pin["restored"] == true {
        if message["role"] != "user" {
            return false;
        }
        text.strip_prefix(RESTORE_HEADER)
    } else if pin["origin"] == "user" && message["role"] == "user" {
        text.strip_prefix(&format!("The user activated Agent Skill \"{name}\".\n"))
    } else if pin["origin"] == "tool"
        && message["role"] == "tool"
        && pin["call_id"].is_string()
        && message["tool_call_id"] == pin["call_id"]
        && text.len() == bytes
    {
        Some(text)
    } else {
        None
    };
    let Some(candidate) = candidate else {
        return false;
    };
    if message["role"] == "user" && pin["message_sha256"].as_str() != Some(digest(text).as_str()) {
        return false;
    }
    let opening = format!("<skill_content name=\"{name}\"");
    candidate.match_indices(&opening).any(|(start, _)| {
        candidate
            .get(start..start.saturating_add(bytes))
            .is_some_and(|block| {
                block.ends_with("</skill_content>")
                    && pin["block_sha256"].as_str() == Some(digest(block).as_str())
            })
    })
}

#[cfg(feature = "standard")]
fn digest(text: &str) -> String {
    format!("{:x}", Sha256::digest(text.as_bytes()))
}

#[cfg(all(test, feature = "full"))]
mod tests {
    use super::*;
    #[test]
    fn user_boundary_recall_restores_only_proven_originals() {
        let tmp = std::env::temp_dir().join(format!("hrns-recall-boundary-{}", std::process::id()));
        std::fs::create_dir(&tmp).unwrap();
        let storage = crate::storage::Storage::open(&tmp).unwrap();
        for event in [
            json!({"type":"user","text":"old\n\n<mcp-resource server=\"test\">data</mcp-resource>"}),
            json!({"type":"user","text":"transformed","original_input":"/skill example"}),
            json!({"type":"user","text":"synthetic","original_input":""}),
        ] {
            storage.append("main", &event).unwrap();
        }
        assert_eq!(crate::interactive::views::recall(&tmp, "main", None).unwrap(), ["/skill example"]);
        drop(storage);
        std::fs::remove_dir_all(tmp).unwrap();
    }
    #[test]
    fn turn_provenance_legacy_attachments_and_commands_cannot_be_reentered() {
        let temp = std::env::temp_dir().join(format!("hrns-rewind-legacy-{}", std::process::id()));
        std::fs::create_dir_all(&temp).unwrap();
        let storage = crate::storage::Storage::open(&temp).unwrap();
        for text in ["Inspect\n\n```text\n @private.png \n```", "Expanded command @private.png"] {
            storage.append("legacy", &json!({"type":"user","text":text})).unwrap();
            storage.save("legacy", &json!({"messages":[
                {"role":"system","content":"rules"},{"role":"user","content":text}
            ]})).unwrap();
            assert!(crate::turn_input::message_user_text(&json!({"role":"user","content":text})).is_empty());
            assert!(rewind(&temp, "legacy").is_err());
        }
        assert!(crate::interactive::views::recall(&temp, "legacy", None).unwrap().is_empty());
        std::fs::remove_dir_all(temp).unwrap();
    }

    #[test]
    fn rewind_cuts_messages_before_the_last_request_and_readers_drop_its_events() {
        let tmp = std::env::temp_dir().join(format!("hrns-rewind-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&tmp);
        std::fs::create_dir_all(&tmp).unwrap();
        let tree = (tmp.clone(),);
        let storage = crate::storage::Storage::open(&tree.0).unwrap();
        storage.save("main", &json!({"messages":[
            {"role":"system","content":"s"},{"role":"user","content":"first","_hrns_original_input":"first"},{"role":"assistant","content":"one"},
            {"role":"user","content":"second","_hrns_original_input":"second"},{"role":"assistant","content":null,"tool_calls":[]},
            {"role":"tool","content":"out"},{"role":"user","content":"note","_hrns_user_text_span":[0,4]}, {"role":"assistant","content":"two"}]})).unwrap();
        for event in [
            json!({"type":"user","text":"first","original_input":"first"}),
            json!({"type":"assistant","text":"one"}),
            json!({"type":"user","text":"second","original_input":"second"}),
            json!({"type":"user_note","text":"note"}),
            json!({"type":"user","text":"synthetic","original_input":null}),
            json!({"type":"assistant","text":"two"}),
        ] {
            storage.append("main", &event).unwrap();
        }
        drop(storage);
        assert_eq!(rewind(&tree.0, "main").unwrap(), "second");
        let state = crate::storage::Storage::load_snapshot(&tree.0, "main")
            .unwrap()
            .unwrap();
        assert_eq!(state["messages"].as_array().unwrap().len(), 3);
        let events = crate::interactive::views::journal_tail(&tree.0, "main")
            .unwrap()
            .unwrap();
        assert_eq!(
            events
                .iter()
                .map(|e| e["text"].as_str().unwrap())
                .collect::<Vec<_>>(),
            ["first", "one"]
        );
        assert_eq!(rewind(&tree.0, "main").unwrap(), "first");
        assert!(rewind(&tree.0, "main").is_err());
        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn rewind_explicit_activation_returns_input_and_drops_cut_pins() {
        let tmp = std::env::temp_dir().join(format!("hrns-rewind-skills-{}", std::process::id()));
        std::fs::create_dir(&tmp).unwrap();
        let storage = crate::storage::Storage::open(&tmp).unwrap();
        let block = "<skill_content name=\"explicit\">\nInstructions.\n</skill_content>";
        let explicit = format!(
            "The user activated Agent Skill \"explicit\".\n{block}\n\nUser request: try it"
        );
        let prior = "<skill_content name=\"prior\">\nEarlier block.\n</skill_content>";
        let receipt = format!("{RESTORE_HEADER}{prior}");
        let removed = "<skill_content name=\"removed\">\nOther block.\n</skill_content>";
        storage.save("main", &json!({"messages":[
            {"role":"system","content":"s"}, {"role":"user","content":receipt},
            {"role":"user","content":"Earlier request.","_hrns_original_input":"Earlier request."}, {"role":"assistant","content":"Done."},
            {"role":"user","content":explicit,"_hrns_original_input":"/skill explicit try it"}, {"role":"tool","content":removed,"tool_call_id":"cut"}
        ], "skills":{"pins":[
            {"name":"prior","origin":"tool","restored":true,"message_sha256":digest(&receipt),
                "block_sha256":digest(prior),"bytes":prior.len()},
            {"name":"explicit","origin":"user","input":"/skill explicit try it","message_sha256":digest(&explicit),
                "block_sha256":digest(block),"bytes":block.len()},
            {"name":"removed","origin":"tool","call_id":"cut","block_sha256":digest(removed),"bytes":removed.len()}
        ]}})).unwrap();
        drop(storage);
        assert_eq!(rewind(&tmp, "main").unwrap(), "/skill explicit try it");
        let state = crate::storage::Storage::load_snapshot(&tmp, "main")
            .unwrap()
            .unwrap();
        let pins = state["skills"]["pins"].as_array().unwrap();
        assert_eq!(pins.len(), 1);
        assert_eq!(pins[0]["name"], "prior");
        assert_eq!(rewind(&tmp, "main").unwrap(), "Earlier request.");
        assert!(rewind(&tmp, "main").is_err());
        std::fs::remove_dir_all(tmp).unwrap();
    }
}
