//! MCP display data crosses this boundary before reaching a model or the host UI.
use crate::error::{Context, Result};
use serde_json::{Map, Value};

pub(crate) const BODY_BYTES: usize = 100_000;
const SCHEMA_BYTES: usize = 16 * 1024;
const MAX_DEPTH: usize = 16;
pub(crate) const MAX_NODES: usize = 1024;

fn strip_terminal_and_controls(raw: &str, multiline: bool) -> String {
    let mut chars = raw.chars().peekable();
    let mut clean = String::with_capacity(raw.len());
    while let Some(ch) = chars.next() {
        let control = if ch == '\x1b' {
            match chars.peek() {
                Some('[' | ']' | 'P' | 'X' | '^' | '_') => chars.next().unwrap(),
                _ => {
                    while matches!(chars.peek(), Some(' '..='/')) {
                        chars.next();
                    }
                    if matches!(chars.peek(), Some('0'..='~')) {
                        chars.next();
                    }
                    continue;
                }
            }
        } else {
            match ch {
                '\u{009b}' => '[',
                '\u{009d}' => ']',
                '\u{0090}' => 'P',
                '\u{0098}' => 'X',
                '\u{009e}' => '^',
                '\u{009f}' => '_',
                '\r' => {
                    if chars.peek() == Some(&'\n') {
                        chars.next();
                    }
                    clean.push(if multiline { '\n' } else { ' ' });
                    continue;
                }
                '\n' | '\t' => {
                    clean.push(if multiline { ch } else { ' ' });
                    continue;
                }
                '\u{061c}' | '\u{200e}' | '\u{200f}' | '\u{202a}'..='\u{202e}'
                | '\u{2066}'..='\u{2069}' | '\u{feff}' => continue,
                c if c.is_control() => continue,
                c => {
                    clean.push(c);
                    continue;
                }
            }
        };
        if control == '[' {
            while matches!(chars.peek(), Some(' '..='?')) {
                chars.next();
            }
            if matches!(chars.peek(), Some('@'..='~')) {
                chars.next();
            }
        } else {
            while let Some(c) = chars.next() {
                if matches!(c, '\x07' | '\u{009c}') {
                    break;
                }
                if c == '\x1b' && chars.peek() == Some(&'\\') {
                    chars.next();
                    break;
                }
            }
        }
    }
    clean
}

fn escape_clean(clean: &str, max_bytes: usize, attr: bool) -> (String, bool) {
    let mut out = String::new();
    let mut rest = clean;
    while !rest.is_empty() {
        let ch = rest.chars().next().unwrap();
        let (consumed, escaped) = if rest.starts_with("[[hrns-") {
            (7, "[ [hrns-")
        } else if rest.starts_with("mcp-app:") {
            (8, "mcp-app&#58;")
        } else {
            let len = ch.len_utf8();
            (
                len,
                match ch {
                    '&' => "&amp;",
                    '<' => "&lt;",
                    '>' => "&gt;",
                    '"' if attr => "&quot;",
                    '\'' if attr => "&apos;",
                    _ => &rest[..len],
                },
            )
        };
        if out.len() + escaped.len() > max_bytes {
            break;
        }
        out.push_str(escaped);
        rest = &rest[consumed..];
    }
    (out, !rest.is_empty())
}

fn escape(raw: &str, max_bytes: usize, multiline: bool, attr: bool) -> String {
    let clean = strip_terminal_and_controls(raw, multiline);
    let (out, truncated) = escape_clean(&clean, max_bytes, attr);
    const SUFFIX: &str = "\n[truncated]";
    if multiline && truncated && max_bytes >= SUFFIX.len() {
        return escape_clean(&clean, max_bytes - SUFFIX.len(), attr).0 + SUFFIX;
    }
    out
}

pub(crate) fn body(raw: &str, max_bytes: usize) -> String {
    escape(raw, max_bytes, true, false)
}

pub(crate) fn attribute(raw: &str, max_bytes: usize) -> String {
    escape(raw, max_bytes, false, true)
}

pub(crate) fn line(raw: &str, max_bytes: usize) -> String {
    escape(raw, max_bytes, false, false)
}

/// For UI text rendered without markup interpretation.
pub(crate) fn plain_line(raw: &str, max_bytes: usize) -> String {
    let mut clean = strip_terminal_and_controls(raw, false);
    clean.truncate(clean.floor_char_boundary(max_bytes));
    clean
}

pub(crate) fn complete_line(raw: &str, max_bytes: usize) -> Option<String> {
    if raw.len() > max_bytes || strip_terminal_and_controls(raw, false) != raw {
        return None;
    }
    let (escaped, truncated) = escape_clean(raw, max_bytes, false);
    (!truncated).then_some(escaped)
}

pub(crate) fn text_block(
    tag: &str,
    server: &str,
    attrs: &[(&str, &str)],
    raw: &str,
    limit: usize,
) -> String {
    let open = opening(tag, server, attrs);
    format!("{open}\n{}\n</{tag}>", body(raw, limit))
}

pub(crate) fn opening(tag: &str, server: &str, attrs: &[(&str, &str)]) -> String {
    let mut opening = format!("<{tag} server=\"{}\"", attribute(server, 32));
    for (key, value) in attrs {
        opening.push_str(&format!(" {key}=\"{}\"", attribute(value, 1024)));
    }
    opening.push_str(" untrusted=\"true\">");
    opening
}

pub(crate) fn label(server: &str, raw: &str, limit: usize) -> String {
    format!(
        "[MCP:{}; untrusted] {}",
        attribute(server, 32),
        line(raw, limit)
    )
}

struct Budget {
    nodes: usize,
    bytes: usize,
}

impl Budget {
    fn consume(&mut self, depth: usize) -> Result<()> {
        if depth > MAX_DEPTH {
            bail!("MCP data exceeds depth limit");
        }
        self.nodes = self
            .nodes
            .checked_sub(1)
            .context("MCP data exceeds node limit")?;
        Ok(())
    }

    fn text(&mut self, text: &str) -> Result<()> {
        self.bytes = self
            .bytes
            .checked_sub(text.len())
            .context("MCP data exceeds byte limit")?;
        Ok(())
    }
}

#[derive(Clone, Copy)]
enum Strings {
    Schema,
    SchemaMap,
    Dependencies,
    SchemaArray,
    Exact,
    Display,
}

pub(crate) fn schema(input: &Value) -> Result<Value> {
    if input["type"] != "object" {
        bail!("MCP tool needs an object input schema");
    }
    let mut budget = Budget {
        nodes: MAX_NODES,
        bytes: SCHEMA_BYTES,
    };
    let output = walk(input, Strings::Schema, 1, &mut budget)?;
    if serde_json::to_vec(&output)?.len() > SCHEMA_BYTES {
        bail!("MCP schema exceeds byte limit");
    }
    Ok(output)
}

/// JSON carried as display data. Protocol fields, array order and normal text are preserved.
pub(crate) fn display_json(input: &Value, max_bytes: usize) -> Result<Value> {
    let mut budget = Budget {
        nodes: MAX_NODES,
        bytes: max_bytes,
    };
    let output = walk(input, Strings::Display, 1, &mut budget)?;
    if serde_json::to_vec(&output)?.len() > max_bytes {
        bail!("MCP data exceeds byte limit");
    }
    Ok(output)
}

fn walk(input: &Value, mode: Strings, depth: usize, budget: &mut Budget) -> Result<Value> {
    budget.consume(depth)?;
    match input {
        Value::Object(fields) => {
            let mut output = Map::new();
            for (key, value) in fields {
                budget.consume(depth + 1)?;
                budget.text(key)?;
                let display = matches!(mode, Strings::Display);
                let safe_key = escape(key, key.len().saturating_mul(6), false, false);
                if !display && safe_key != *key {
                    bail!("unsafe MCP schema key");
                }
                let safe_value = if matches!(mode, Strings::Schema) {
                    schema_field(key, value, depth + 1, budget)?
                } else {
                    let child = match mode {
                        Strings::SchemaMap => Strings::Schema,
                        Strings::Dependencies if value.is_object() => Strings::Schema,
                        Strings::Display => Strings::Display,
                        _ => Strings::Exact,
                    };
                    walk(value, child, depth + 1, budget)?
                };
                if output.insert(safe_key, safe_value).is_some() {
                    bail!("duplicate MCP data key after escaping");
                }
            }
            Ok(Value::Object(output))
        }
        Value::Array(items) => {
            let child = match mode {
                Strings::SchemaArray => Strings::Schema,
                Strings::Display => Strings::Display,
                _ => Strings::Exact,
            };
            items
                .iter()
                .map(|v| walk(v, child, depth + 1, budget))
                .collect::<Result<Vec<_>>>()
                .map(Value::Array)
        }
        Value::String(text) => {
            budget.text(text)?;
            let display = matches!(mode, Strings::Display);
            let escaped = escape(text, text.len().saturating_mul(6), display, false);
            if !display && escaped != *text {
                bail!("unsafe MCP schema value");
            }
            Ok(Value::String(escaped))
        }
        other => Ok(other.clone()),
    }
}

fn schema_field(key: &str, value: &Value, depth: usize, budget: &mut Budget) -> Result<Value> {
    let mode = match key {
        "description" | "title" | "$comment" if value.is_string() => {
            budget.consume(depth)?;
            let text = value.as_str().unwrap();
            budget.text(text)?;
            return Ok(Value::String(line(text, 512)));
        }
        "$ref" | "$dynamicRef" | "$recursiveRef" => {
            if value
                .as_str()
                .is_some_and(|reference| !reference.starts_with('#'))
            {
                bail!("external MCP schema reference");
            }
            Strings::Exact
        }
        "properties" | "patternProperties" | "$defs" | "definitions" | "dependentSchemas" => {
            Strings::SchemaMap
        }
        "dependencies" => Strings::Dependencies,
        "allOf" | "anyOf" | "oneOf" | "prefixItems" => Strings::SchemaArray,
        "items" if value.is_array() => Strings::SchemaArray,
        "items"
        | "additionalItems"
        | "additionalProperties"
        | "unevaluatedProperties"
        | "unevaluatedItems"
        | "propertyNames"
        | "contains"
        | "if"
        | "then"
        | "else"
        | "not"
        | "contentSchema" => Strings::Schema,
        _ => Strings::Exact,
    };
    walk(value, mode, depth, budget)
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn legacy_dependencies_validate_schema_references_and_keep_property_names() {
        let mut input = json!({
            "type": "object",
            "definitions": {"local": {"type": "object"}},
            "dependencies": {
                "account": {"allOf": [{"$ref": "#/definitions/local"}]},
                "display": ["name", "日本語", "$ref"]
            }
        });
        assert_eq!(schema(&input).unwrap(), input);
        input["dependencies"]["account"]["allOf"][0]["$ref"] = json!("https://example.invalid/schema");
        assert!(schema(&input).unwrap_err().to_string().contains("external MCP schema reference"));
    }
}
