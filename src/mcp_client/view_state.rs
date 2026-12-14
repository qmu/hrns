//! Read-only UI evidence. The dispatcher remains the source of tool authority.
use super::Entry;
use crate::confined::Confined;
use crate::error::Result;
use crate::mcp_security::{dispatcher::{self, Scope}, sanitize};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::{collections::BTreeMap, io::Read};

const FILE: &str = "view.json";
const LIMIT: usize = 2 * 1024 * 1024;

#[derive(Default, Deserialize, Serialize)]
pub(crate) struct Snapshot {
    pub bytes: Option<Value>,
    #[serde(default)]
    bytes_confirmed: bool,
    pub tools: BTreeMap<String, (String, ToolRow)>,
}

// These labels appear in UI text nodes and the terminal. Only ordinary
// identifiers are shown verbatim: URI syntax and credential delimiters can
// occur in raw names and survive normalization of the executable alias.
fn plain_identifier(name: &str) -> bool {
    !name.is_empty() && name.chars().all(|ch| ch.is_alphanumeric() || matches!(ch, '_' | '-'))
}

pub(crate) fn tool_name(entry: &Entry, deferred: bool) -> String {
    if plain_identifier(&entry.tool.tool) {
        if deferred { entry.tool.tool.clone() } else { entry.tool.name.clone() }
    } else {
        super::search::target_id(entry)
    }
}

pub(crate) fn search_label(query: &str, server: Option<&str>) -> String {
    let query = sanitize::plain_line(query, 160);
    match server {
        Some(server) => format!("{}: {query}", sanitize::plain_line(server, 32)),
        None => query,
    }
}

pub(crate) fn unresolved_target(target: &str) -> String {
    let label = sanitize::plain_line(target, 64);
    if plain_identifier(&label) { label } else { "?".into() }
}

pub(crate) fn event_label(event: &Value) -> Option<String> {
    let name = event["name"].as_str()?;
    if !matches!(name, "mcp_search" | "mcp_call") {
        return None;
    }
    if let Some(display) = event["display"].as_str().filter(|text| !text.is_empty()) {
        let label = sanitize::plain_line(display, 194);
        if name == "mcp_search" || label.split_once('/').is_some_and(|(server, tool)|
            super::valid_name(server) && plain_identifier(tool))
        {
            return Some(label);
        }
        return Some(unresolved_target(&label));
    }
    let args = event["arguments"].as_str().and_then(|text| crate::json_bounds::parse(text.as_bytes()).ok())?;
    Some(if name == "mcp_search" {
        search_label(args["query"].as_str()?, args["server"].as_str())
    } else {
        unresolved_target(args["target"].as_str()?)
    })
}

#[derive(Clone, Deserialize, Serialize)]
pub(crate) struct ToolRow {
    pub server: String,
    // Older view files kept the value under "name", which could include
    // credentials. Keep their binding metadata without reading that label.
    #[serde(rename = "label", default)]
    pub name: String,
    pub schema_bytes: usize,
    pub called: bool,
}

impl ToolRow {
    pub(super) fn new(entry: &Entry, deferred: bool) -> Self {
        Self {
            server: entry.origin.server_id.clone(),
            name: tool_name(entry, deferred),
            schema_bytes: entry.tool.schema.to_string().len(),
            called: false,
        }
    }
}

fn read(dir: &Confined) -> Option<Snapshot> {
    let mut bytes = Vec::new();
    dir.private_file(FILE, libc::O_RDONLY | libc::O_NONBLOCK).ok()?
        .take((LIMIT + 1) as u64).read_to_end(&mut bytes).ok()?;
    if bytes.len() > LIMIT { return None; }
    let mut state: Snapshot = serde_json::from_slice(&bytes).ok()?;
    // Older snapshots recorded the count before the request was sent.
    if !state.bytes_confirmed {
        state.bytes = None;
    }
    Some(state)
}

pub(crate) fn snapshot(scope: &Scope) -> Snapshot {
    scope.existing_directory().ok().and_then(|dir| read(&dir)).unwrap_or_default()
}

fn update(scope: &Scope, change: impl FnOnce(&mut Snapshot) -> bool) -> Result<()> {
    let dir = scope.directory()?;
    let _lock = dispatcher::lock(&dir)?;
    let mut state = read(&dir).unwrap_or_default();
    if change(&mut state) {
        let data = serde_json::to_vec(&state)?;
        if data.len() <= LIMIT { dir.write_private(FILE, &data)?; }
    }
    Ok(())
}

pub(super) fn loaded(scope: &Scope, rows: impl Iterator<Item = (String, String, ToolRow)>) {
    let mut rows = rows.peekable();
    if rows.peek().is_none() { return; }
    let _ = update(scope, |state| {
        let mut changed = false;
        for (key, digest, row) in rows {
            let room = state.tools.len() < super::MAX_TOTAL_TOOLS;
            use std::collections::btree_map::Entry;
            match state.tools.entry(key) {
                Entry::Vacant(slot) if room => {
                    slot.insert((digest, row));
                    changed = true;
                }
                Entry::Occupied(mut slot) if slot.get().0 == digest && slot.get().1.name.is_empty() => {
                    slot.get_mut().1.name = row.name;
                    changed = true;
                }
                _ => {}
            }
        }
        changed
    });
}

pub(crate) fn called(scope: &Scope, key: &str, entry: &Entry, deferred: bool) {
    let digest = if deferred { entry.deferred_digest() } else { entry.digest() };
    loaded(scope, std::iter::once((key.to_owned(), digest.clone(), ToolRow::new(entry, deferred))));
    let _ = update(scope, |state| {
        if let Some((bound, row)) = state.tools.get_mut(key) && *bound == digest && !row.called {
            row.called = true;
            return true;
        }
        false
    });
}

pub(crate) struct FirstBytes {
    pub eager: Option<usize>,
    pub prompt: String,
    pub resources: bool,
}

impl FirstBytes {
    pub(super) fn measure(&self, body: &Value, eager: &super::Catalogue) -> Option<Value> {
        let tools = body["tools"].as_array().filter(|tools| !tools.is_empty())?;
        let mut sent_tools = 0;
        let mut resources = 0;
        let mut resource_count = 0;
        for tool in tools {
            let name = tool["function"]["name"].as_str().unwrap_or("");
            let bytes = tool.to_string().len() + 1;
            if matches!(name, "mcp_resources" | "mcp_read_resource") {
                resources += bytes;
                resource_count += 1;
            } else if matches!(name, "mcp_search" | "mcp_call") || eager.contains_key(name) {
                sent_tools += bytes;
            }
        }
        sent_tools += resources;
        let sent_prompt = if self.prompt.is_empty() { 0 } else {
            body["messages"].as_array().into_iter().flatten()
                .find(|message| message["role"] == "system")
                .and_then(|message| message["content"].as_str())
                .filter(|system| system.contains(&self.prompt))
                .map_or(0, |_| json!(self.prompt).to_string().len() - 2)
        };
        let raw = self.eager.filter(|_| !self.resources || resource_count == 2)
            .and_then(|n| n.checked_add(resources));
        let total = sent_tools + sent_prompt;
        let saved = raw.map(|n| n.saturating_sub(total));
        Some(json!({
            "raw_eager_tool_bytes":raw, "sent_tool_bytes":sent_tools, "sent_prompt_bytes":sent_prompt,
            "sent_total_bytes":total, "saved_bytes":saved,
            "saved_percent":raw.zip(saved).filter(|(raw, _)| *raw > 0)
                .map(|(raw, saved)| ((saved as u128 * 100) / raw as u128) as usize),
        }))
    }
}

pub(super) fn confirm_bytes(scope: &Scope, bytes: Value) {
    let _ = update(scope, |state| {
        if state.bytes.is_some() { return false; }
        state.bytes = Some(bytes);
        state.bytes_confirmed = true;
        true
    });
}
