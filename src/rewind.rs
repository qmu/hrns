//! `/rewind`: takes the last request and what followed it off a conversation. The saved messages
//! are cut back to before that request; the event journal is only appended to (a `rewound` event),
//! and readers drop the events from the last request on. Files are left alone (that is `/undo`).
use crate::error::Result;
use serde_json::json;
use std::path::Path;

/// Returns the request that was taken off.
pub(crate) fn rewind(root: &Path, session: &str) -> Result<String> {
    let storage = crate::storage::Storage::open(root)?;
    let Some(mut state) = storage.load(session)? else { bail!("このセッションにはまだ依頼がありません") };
    let messages = state["messages"].as_array_mut().ok_or_else(|| err!("保存されたセッションを読めません"))?;
    let last = messages.iter().rposition(|m| m["role"] == "user" && m["content"].is_string())
        .ok_or_else(|| err!("このセッションにはまだ依頼がありません"))?;
    let prompt = messages[last]["content"].as_str().unwrap_or("").to_owned();
    messages.truncate(last);
    state["completed"] = json!(true);
    storage.save(session, &state)?;
    storage.append(session, &json!({"type":"rewound","text":prompt}))?;
    Ok(prompt)
}

#[cfg(all(test, feature = "full"))]
mod tests {
    use super::*;
    #[test]
    fn rewind_cuts_messages_before_the_last_request_and_readers_drop_its_events() {
        let tmp = std::env::temp_dir().join(format!("hrns-rewind-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&tmp);
        std::fs::create_dir_all(&tmp).unwrap();
        let tree = (tmp.clone(),);
        let storage = crate::storage::Storage::open(&tree.0).unwrap();
        storage.save("main", &json!({"messages":[
            {"role":"system","content":"s"},{"role":"user","content":"first"},{"role":"assistant","content":"one"},
            {"role":"user","content":"second"},{"role":"assistant","content":null,"tool_calls":[]},
            {"role":"tool","content":"out"},{"role":"assistant","content":"two"}]})).unwrap();
        for event in [json!({"type":"user","text":"first"}), json!({"type":"assistant","text":"one"}),
                      json!({"type":"user","text":"second"}), json!({"type":"assistant","text":"two"})] {
            storage.append("main", &event).unwrap();
        }
        drop(storage);
        assert_eq!(rewind(&tree.0, "main").unwrap(), "second");
        let state = crate::storage::Storage::load_snapshot(&tree.0, "main").unwrap().unwrap();
        let _unused = ();
        assert_eq!(state["messages"].as_array().unwrap().len(), 3);
        let events = crate::interactive::views::journal_tail(&tree.0, "main").unwrap().unwrap();
        assert_eq!(events.iter().map(|e| e["text"].as_str().unwrap()).collect::<Vec<_>>(), ["first", "one"]);
        assert_eq!(rewind(&tree.0, "main").unwrap(), "first");
        assert!(rewind(&tree.0, "main").is_err());
        let _ = std::fs::remove_dir_all(&tmp);
    }
}
