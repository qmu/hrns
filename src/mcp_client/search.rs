mod pattern;
#[cfg(test)]
mod tests;

use super::{Entry, dispatcher, sanitize, valid_name};
use crate::{error::{Context, Result}, skills::mcp::CatalogSkill};
use serde_json::{Map, Value, json};
use std::collections::{BTreeMap, BTreeSet};

const QUERY_BYTES: usize = 200;
const MAX_RESULT: usize = 12 * 1024;
const NO_ROOM: &str = "MCP search result cannot fit the configured output limit.";

pub(crate) struct Query<'a> {
    pub(crate) text: &'a str,
    pub(crate) server: Option<&'a str>,
    pub(crate) cursor: Option<&'a str>,
    pub(crate) limit: usize,
}

#[derive(Debug)]
pub(crate) struct Page {
    pub(crate) text: String,
    pub(crate) targets: Vec<String>,
    pub(crate) displayed: Vec<String>,
}

pub(crate) fn target_id(entry: &Entry) -> String {
    dispatcher::digest(
        json!([
            "hrns.mcp.target.v1",
            entry.origin.server_id,
            entry.tool.tool
        ])
        .to_string()
        .as_bytes(),
    )
}

enum Item {
    Tool(Entry),
    Skill(CatalogSkill),
}

impl Item {
    fn server(&self) -> &str {
        match self {
            Self::Tool(entry) => &entry.origin.server_id,
            Self::Skill(row) => &row.skill.origin.server_id,
        }
    }

    fn digest(&self) -> String {
        match self {
            Self::Tool(entry) => entry.digest(),
            Self::Skill(row) => row.skill.exposure_digest(),
        }
    }
}

struct Document {
    item: Item,
    target: String,
    qualified: String,
    fields: [String; 5],
    terms: [Vec<String>; 5],
}

pub(crate) struct SearchIndex {
    documents: Vec<Document>,
    sizes: [f64; 5],
    frequencies: BTreeMap<String, usize>,
    digest: String,
}

fn words(text: &str) -> Vec<String> {
    fn flush(token: &mut String, out: &mut Vec<String>) {
        if !token.is_empty() {
            out.push(std::mem::take(token));
        }
    }
    let mut terms = Vec::new();
    let mut token = String::new();
    let mut previous_ascii = None;
    let mut previous_unicode = None;
    for ch in text.chars() {
        if ch.is_ascii_alphanumeric() {
            if ch.is_ascii_uppercase()
                && previous_ascii.is_some_and(|c: char| c.is_ascii_lowercase())
            {
                flush(&mut token, &mut terms);
            }
            token.push(ch.to_ascii_lowercase());
            previous_ascii = Some(ch);
            previous_unicode = None;
        } else {
            flush(&mut token, &mut terms);
            previous_ascii = None;
            if !ch.is_ascii() && ch.is_alphanumeric() {
                let ch = ch.to_lowercase().next().unwrap_or(ch);
                terms.push(ch.to_string());
                if let Some(previous) = previous_unicode {
                    terms.push(format!("{previous}{ch}"));
                }
                previous_unicode = Some(ch);
            } else {
                previous_unicode = None;
            }
        }
    }
    flush(&mut token, &mut terms);
    terms
}

fn schema_fields(value: &Value, names: &mut Vec<String>, detail: &mut String) {
    match value {
        Value::Object(fields) => {
            for (key, value) in fields {
                if matches!(key.as_str(), "properties" | "$defs" | "definitions")
                    && let Some(object) = value.as_object()
                {
                    names.extend(
                        object
                            .keys()
                            .take(64usize.saturating_sub(names.len()))
                            .cloned(),
                    );
                }
                if matches!(key.as_str(), "description" | "title" | "enum") {
                    if let Some(text) = value.as_str() {
                        add_detail(detail, text);
                    }
                    for text in value
                        .as_array()
                        .into_iter()
                        .flatten()
                        .filter_map(Value::as_str)
                    {
                        add_detail(detail, text);
                    }
                }
                schema_fields(value, names, detail);
            }
        }
        Value::Array(values) => {
            for value in values {
                schema_fields(value, names, detail);
            }
        }
        _ => {}
    }
}

fn add_detail(detail: &mut String, text: &str) {
    if detail.len() >= 2048 {
        return;
    }
    detail.push(' ');
    let mut end = text.len().min(2048 - detail.len());
    while !text.is_char_boundary(end) {
        end -= 1;
    }
    detail.push_str(&text[..end]);
}

impl SearchIndex {
    #[cfg(test)]
    pub(crate) fn new<'a>(entries: impl IntoIterator<Item = &'a Entry>) -> Self {
        Self::with_skills(entries, &[])
    }

    pub(crate) fn with_skills<'a>(
        entries: impl IntoIterator<Item = &'a Entry>, skills: &[CatalogSkill],
    ) -> Self {
        let mut documents: Vec<_> = entries
            .into_iter()
            .filter(|entry| entry.tool.for_model)
            .map(|entry| {
                let mut names = Vec::new();
                let mut detail = String::new();
                schema_fields(&entry.tool.schema, &mut names, &mut detail);
                let description = entry
                    .tool
                    .description
                    .strip_prefix(&format!("[MCP:{}; untrusted] ", entry.origin.server_id))
                    .unwrap_or(&entry.tool.description);
                let originals = [
                    entry.tool.tool.as_str(),
                    entry.origin.server_id.as_str(),
                    &names.join(" "),
                    description,
                    &detail,
                ];
                let terms = originals.map(words);
                let fields = originals.map(str::to_lowercase);
                Document {
                    item: Item::Tool(entry.clone()),
                    target: target_id(entry),
                    qualified: format!("{}/{}", entry.origin.server_id, entry.tool.tool)
                        .to_lowercase(),
                    terms,
                    fields,
                }
            })
            .collect();
        documents.extend(skills.iter().map(|row| {
            let fields = [row.id.as_str(), row.skill.origin.server_id.as_str(),
                row.skill.manifest.entry_uri(), row.skill.description(), ""];
            Document {
                item: Item::Skill(row.clone()),
                target: row.skill.manifest.skill_id().0.clone(),
                qualified: row.id.to_lowercase(),
                fields: fields.map(str::to_lowercase),
                terms: fields.map(words),
            }
        }));
        documents.sort_by(|a, b| order(a).cmp(&order(b)));
        let mut sizes = [0.; 5];
        let mut frequencies = BTreeMap::new();
        let mut digests = String::new();
        for document in &documents {
            digests.push_str(&document.item.digest());
            let mut unique = BTreeSet::new();
            for (size, tokens) in sizes.iter_mut().zip(&document.terms) {
                *size += tokens.len() as f64;
                unique.extend(tokens);
            }
            for term in unique {
                *frequencies.entry(term.clone()).or_insert(0) += 1;
            }
        }
        for size in &mut sizes {
            *size /= documents.len().max(1) as f64;
        }
        Self {
            documents,
            sizes,
            frequencies,
            digest: dispatcher::digest(digests.as_bytes()),
        }
    }

    pub(crate) fn entry(&self, target: &str) -> Option<&Entry> {
        self.documents
            .iter()
            .find(|document| document.target == target)
            .and_then(|document| match &document.item {
                Item::Tool(entry) => Some(entry),
                Item::Skill(_) => None,
            })
    }

    pub(crate) fn skill(&self, target: &str) -> Option<&CatalogSkill> {
        self.documents.iter().find(|document| document.target == target)
            .and_then(|document| match &document.item {
                Item::Skill(row) => Some(row),
                Item::Tool(_) => None,
            })
    }

    fn hits(&self, query: &Query<'_>, permitted: impl Fn(&str) -> bool) -> Result<Vec<&Document>> {
        if query.text.is_empty()
            || query.text.len() > QUERY_BYTES
            || query.server.is_some_and(|name| !valid_name(name))
        {
            bail!("invalid MCP search query or server filter");
        }
        let lower = query.text.to_lowercase();
        let expression = if let Some(body) = query.text.strip_prefix('/') {
            let pattern = body
                .strip_suffix("/i")
                .or_else(|| body.strip_suffix('/'))
                .context("MCP regular expression must end with / or /i")?;
            Some(pattern::Pattern::new(pattern)?)
        } else {
            None
        };
        let mut distinct = BTreeSet::new();
        let terms: Vec<_> = words(&lower)
            .into_iter()
            .filter(|term| distinct.insert(term.clone()))
            .take(16)
            .collect();
        let mut hits = Vec::new();
        for document in &self.documents {
            if query
                .server
                .is_some_and(|id| id != document.item.server())
                || !permitted(&document.target)
            {
                continue;
            }
            let score = if let Some(pattern) = &expression {
                [
                    &document.fields[0],
                    &document.qualified,
                    &document.fields[2],
                    &document.fields[3],
                    &document.fields[4],
                ]
                .into_iter()
                .zip([400, 350, 200, 100, 50])
                .find_map(|(text, weight)| pattern.matches(text).then_some(weight))
                .unwrap_or(0)
            } else if query.text == "*" {
                1
            } else {
                (self.score(document, &lower, &terms) * 1000.).round() as i64
            };
            if score > 0 {
                hits.push((score, document));
            }
        }
        hits.sort_by(|(a, left), (b, right)| b.cmp(a).then(order(left).cmp(&order(right))));
        Ok(hits.into_iter().map(|(_, document)| document).collect())
    }

    fn score(&self, document: &Document, query: &str, terms: &[String]) -> f64 {
        let mut score = if query == document.qualified || query == document.target {
            10_000.
        } else if query == document.fields[0] {
            5_000.
        } else {
            0.
        };
        let mut matched = 0usize;
        for term in terms {
            let df = *self.frequencies.get(term).unwrap_or(&0) as f64;
            let idf = (1. + (self.documents.len() as f64 - df + 0.5) / (df + 0.5)).ln();
            let mut weight = 0.;
            for (i, tokens) in document.terms.iter().enumerate() {
                let count = tokens.iter().filter(|token| token.as_str() == term).count() as f64;
                weight += match i {
                    0 if document.fields[0].starts_with(term) || count > 0. => 8.,
                    1 if count > 0. => 5.,
                    2 if document.fields[2].contains(term) => 4.,
                    3 | 4 if count > 0. => {
                        let norm = 0.25 + 0.75 * tokens.len() as f64 / self.sizes[i];
                        (if i == 3 { 2. } else { 1. }) * count * 2.2 / (count + 1.2 * norm)
                    }
                    _ => 0.,
                };
            }
            if weight > 0. {
                matched += 1;
            }
            score += weight * idf;
        }
        score * (1. + 0.5 * matched.saturating_sub(1) as f64)
    }

    pub(crate) fn page(
        &self,
        query: &Query<'_>,
        output_bytes: usize,
        permitted: impl Fn(&str) -> bool,
        callable: impl Fn(&Entry) -> bool,
    ) -> Result<Page> {
        let cap = if output_bytes >= 1024 {
            output_bytes - 256
        } else {
            output_bytes
        }
        .min(MAX_RESULT);
        let hits = self.hits(query, &permitted)?;
        let selection: Vec<_> = hits.iter().map(|hit| &hit.target).collect();
        let digest = dispatcher::digest(
            json!([self.digest, query.text, query.server, selection])
                .to_string()
                .as_bytes(),
        );
        let token = &digest[..16];
        let offset = match query.cursor {
            None => 0,
            Some(cursor) => cursor
                .strip_prefix("v1:")
                .and_then(|value| value.split_once(':'))
                .filter(|(_, hash)| *hash == token)
                .and_then(|(offset, _)| offset.parse::<usize>().ok())
                .filter(|offset| *offset < hits.len())
                .context("MCP search cursor expired; restart without a cursor")?,
        };
        // Identical results (even for a reused model call ID) are separate
        // observations. The ID travels with the result through provider conversions.
        let mut nonce = [0u8; 16];
        getrandom::getrandom(&mut nonce).context("cannot allocate MCP search page ID")?;
        let page_id = u128::from_be_bytes(nonce);
        let header = |count| {
            let mut text = format!(
                "<mcp-search-results total=\"{}\" returned=\"{count}\"",
                hits.len()
            );
            if count > 0 {
                text.push_str(&format!(" page_id=\"{page_id:032x}\""));
            }
            if offset + count < hits.len() {
                text.push_str(&format!(" next_cursor=\"v1:{}:{token}\"", offset + count));
            }
            text.push_str(" untrusted=\"true\">");
            text
        };
        const CLOSE: &str = "\n</mcp-search-results>";
        let mut rows = String::new();
        let mut targets = Vec::new();
        let mut displayed = Vec::new();
        let mut count = 0;
        for hit in hits.iter().skip(offset).take(query.limit.clamp(1, 8)) {
            let available = cap.saturating_sub(header(count + 1).len() + CLOSE.len() + rows.len());
            let can_call = match &hit.item {
                Item::Tool(entry) => callable(entry),
                Item::Skill(_) => true,
            };
            let row = item(hit, can_call);
            if row.len() <= available {
                rows.push_str(&row);
            } else if count == 0 {
                let Some(row) = skeleton(hit, can_call, available) else {
                    return Ok(no_room(cap));
                };
                rows.push_str(&row);
            } else {
                break;
            }
            count += 1;
            displayed.push(hit.target.clone());
            if can_call {
                targets.push(hit.target.clone());
            }
        }
        if count == 0 && query.server.is_some() {
            let mut servers = BTreeSet::new();
            for document in &self.documents {
                if permitted(&document.target) {
                    servers.insert(document.item.server());
                }
            }
            const AVAILABLE: &str = "\nAvailable MCP servers:";
            if !servers.is_empty() && header(0).len() + CLOSE.len() + AVAILABLE.len() + 33 <= cap {
                rows.push_str(AVAILABLE);
                for name in servers {
                    if header(0).len() + CLOSE.len() + rows.len() + 1 + name.len() > cap {
                        break;
                    }
                    rows.push(' ');
                    rows.push_str(name);
                }
            }
        }
        let text = header(count) + &rows + CLOSE;
        if text.len() > cap {
            return Ok(no_room(cap));
        }
        Ok(Page {
            text,
            targets,
            displayed,
        })
    }
}

fn order(document: &Document) -> (&str, &str) {
    (document.item.server(), match &document.item {
        Item::Tool(entry) => &entry.tool.tool,
        Item::Skill(row) => &row.id,
    })
}

fn no_room(cap: usize) -> Page {
    Page {
        text: NO_ROOM[..cap.min(NO_ROOM.len())].into(),
        targets: Vec::new(),
        displayed: Vec::new(),
    }
}

pub(super) fn retained_schema(entry: &Entry, target: &str) -> String {
    schema_item(entry, target, true)
}

fn item(document: &Document, callable: bool) -> String {
    match &document.item {
        Item::Tool(entry) => schema_item(entry, &document.target, callable),
        Item::Skill(row) => row.row("mcp-skill-entry"),
    }
}

fn schema_item(entry: &Entry, target: &str, callable: bool) -> String {
    let tool = &entry.tool;
    render_item(
        &entry.origin.server_id, target,
        &json!({
            "callable":callable, "name":sanitize::line(&tool.tool, 512),
            "description":tool.description, "input_schema":tool.schema,
        }),
    )
}

fn render_item(server: &str, target: &str, data: &Value) -> String {
    let open = sanitize::opening(
        "mcp-tool-schema",
        server,
        &[("target", target)],
    );
    format!("\n{open}\n{data}\n</mcp-tool-schema>")
}

fn skeleton(document: &Document, callable: bool, cap: usize) -> Option<String> {
    let Item::Tool(entry) = &document.item else { return None; };
    let schema = &entry.tool.schema;
    let mut data = json!({
        "callable":callable,"schema_oversized":true,"schema_bytes":schema.to_string().len()
    });
    let minimum = render_item(document.item.server(), &document.target, &data);
    if minimum.len() > cap {
        return None;
    }
    let properties = schema["properties"].as_object();
    let required = schema["required"].as_array();
    let mut displayed = Map::new();
    let mut names = Vec::new();
    for (name, value) in properties.into_iter().flatten().take(8) {
        if name.len() <= 40
            && let Some(kind) = value["type"].as_str().filter(|kind| kind.len() <= 16)
        {
            displayed.insert(name.clone(), json!({"type":kind}));
        }
    }
    for name in required.into_iter().flatten().take(8) {
        if name.as_str().is_some_and(|name| name.len() <= 40) {
            names.push(name.clone());
        }
    }
    data["omitted_properties"] = json!(properties.map_or(0, Map::len) - displayed.len());
    data["omitted_required"] = json!(required.map_or(0, Vec::len) - names.len());
    data["properties"] = Value::Object(displayed);
    data["required"] = Value::Array(names);
    let expanded = render_item(document.item.server(), &document.target, &data);
    Some(if expanded.len() <= cap {
        expanded
    } else {
        minimum
    })
}

pub(crate) fn directory(servers: &[(String, usize, bool)], cap: usize) -> String {
    let total = servers.iter().map(|(_, count, _)| count).sum::<usize>();
    let header = format!(
        "MCP tools deferred ({} servers, {total} tools): ",
        servers.len()
    );
    let tail = " Use mcp_search then mcp_call.";
    let items: Vec<_> = servers
        .iter()
        .filter(|(name, _, _)| valid_name(name))
        .map(|(name, count, resources)| {
            format!("{name}({count}{})", if *resources { ",res" } else { "" })
        })
        .collect();
    for n in (0..=items.len()).rev() {
        let remaining = servers.len() - n;
        let next = if remaining == 0 {
            String::new()
        } else if n == 0 {
            format!("+{remaining} more servers")
        } else {
            format!(", +{remaining} more servers")
        };
        let text = format!("{header}{}{next}.{tail}", items[..n].join(", "));
        if text.len() <= cap {
            return text;
        }
    }
    String::new()
}

pub(crate) fn skill_directory(
    servers: &[(String, usize, bool)], skills: &[CatalogSkill], tool_deferred: bool, cap: usize,
) -> String {
    let mut counts = BTreeMap::new();
    for row in skills {
        *counts.entry(row.skill.origin.server_id.as_str()).or_insert(0usize) += 1;
    }
    let tools: usize = servers.iter().map(|(_, count, _)| count).sum();
    let header = if tool_deferred {
        format!("MCP tools/skills deferred ({} servers, {tools} tools, {} skills): ", servers.len(), skills.len())
    } else {
        format!("MCP skills deferred ({} servers, {} skills): ", counts.len(), skills.len())
    };
    let tail = if tool_deferred { " Use mcp_search to find skills or tool schemas for mcp_call." }
        else { " Use mcp_search to find skills." };
    let entries: Vec<_> = servers.iter().filter(|(name, _, _)| valid_name(name))
        .filter_map(|(name, tools, resources)| {
            let skills = counts.get(name.as_str()).copied().unwrap_or_default();
            if !tool_deferred && skills == 0 { return None; }
            let tools = if tool_deferred { *tools } else { 0 };
            let resource = if *resources && tool_deferred { ",res" } else { "" };
            let skills = if skills == 0 { String::new() } else { format!(",{skills}sk") };
            Some(format!("{name}({tools}{resource}{skills})"))
        }).collect();
    for shown in (0..=entries.len()).rev() {
        let remaining = entries.len() - shown;
        let omitted = if remaining == 0 { String::new() }
            else if shown == 0 { format!("+{remaining} more servers") }
            else { format!(", +{remaining} more servers") };
        let text = format!("{header}{}{omitted}.{tail}", entries[..shown].join(", "));
        if text.len() <= cap { return text; }
    }
    String::new()
}
