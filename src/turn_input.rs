//! Host-only provenance for text that shares a model message with external data.
use serde_json::Value;

pub(crate) struct TurnInput {
    pub(crate) user: String,
    pub(crate) original: Option<String>,
    pub(crate) attachments: Vec<String>,
}

impl TurnInput {
    pub(crate) fn typed(text: String) -> Self {
        Self {
            original: Some(text.clone()),
            user: text,
            attachments: Vec::new(),
        }
    }

    pub(crate) fn external(original: Option<String>, attachments: Vec<String>) -> Self {
        Self {
            user: String::new(),
            original,
            attachments,
        }
    }

    pub(crate) fn render(&self) -> String {
        let mut text = self.user.clone();
        for attachment in &self.attachments {
            if !text.is_empty() {
                text.push_str("\n\n");
            }
            text.push_str(attachment);
        }
        text
    }
}

pub(crate) fn user_slice(text: &str, span: Option<(usize, usize)>) -> &str {
    match span {
        Some((start, end)) => text.get(start..end).unwrap_or_default(),
        // Old messages may contain indistinguishable expanded commands or file bodies.
        None => "",
    }
}

pub(crate) fn register_user_text(lua: &mlua::Lua, host: &mlua::Table) -> crate::error::Result<()> {
    host.set(
        "user_text",
        lua.create_function(
            |_, (text, start, end): (String, Option<usize>, Option<usize>)| {
                Ok(user_slice(&text, start.zip(end)).to_owned())
            },
        )?,
    )?;
    host.set(
        "is_user_request",
        lua.create_function(|_, (role, original): (Option<String>, mlua::Value)| {
            Ok(is_request(role.as_deref(), matches!(original,
                mlua::Value::String(_) | mlua::Value::Boolean(true))))
        })?,
    )?;
    Ok(())
}

fn is_request(role: Option<&str>, has_original: bool) -> bool {
    role == Some("user") && has_original
}

pub(crate) fn is_user_request(message: &Value) -> bool {
    let original = &message["_hrns_original_input"];
    is_request(message["role"].as_str(), original.is_string() || original == true)
}

pub(crate) fn message_user_text(message: &Value) -> &str {
    let text = message["content"].as_str().unwrap_or_default();
    let Some(span) = message.get("_hrns_user_text_span") else {
        return "";
    };
    let range = (|| {
        Some((
            usize::try_from(span[0].as_u64()?).ok()?,
            usize::try_from(span[1].as_u64()?).ok()?,
        ))
    })();
    range.map_or("", |range| user_slice(text, Some(range)))
}

pub(crate) fn original_message(message: &Value) -> &str {
    let original = &message["_hrns_original_input"];
    if original == true {
        message["content"].as_str().unwrap_or_default()
    } else {
        original.as_str().unwrap_or_default()
    }
}

#[cfg(feature = "full")]
pub(crate) fn original_event(event: &Value) -> &str {
    event["original_input"].as_str().unwrap_or_default()
}

pub(crate) fn strip_metadata(body: &mut Value) {
    if let Some(messages) = body.get_mut("messages").and_then(Value::as_array_mut) {
        for message in messages.iter_mut().filter_map(Value::as_object_mut) {
            message.remove("_hrns_user_text_span");
            message.remove("_hrns_original_input");
        }
    }
}
