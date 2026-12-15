use super::MAX_FRONTMATTER;
use std::collections::BTreeSet;

type ParseError = (&'static str, String);
type ParseResult<T> = std::result::Result<T, ParseError>;

#[derive(Default)]
pub(crate) struct Parsed {
    pub name: Option<String>,
    pub description: Option<String>,
    pub license: Option<String>,
    pub compatibility: Option<String>,
    pub metadata: Vec<(String, String)>,
    pub allowed_tools: Vec<String>,
    pub disable_model_invocation: bool,
    #[cfg(feature = "full")]
    pub fields: serde_json::Map<String, serde_json::Value>,
    pub body_offset: usize,
    pub warnings: Vec<(&'static str, String)>,
}

pub(crate) fn parse(raw: &str) -> ParseResult<Parsed> {
    let limit = raw.len().min(MAX_FRONTMATTER);
    parse_prefix(&raw.as_bytes()[..limit], limit < raw.len())
}

pub(super) fn parse_prefix(prefix: &[u8], clipped: bool) -> ParseResult<Parsed> {
    parse_fields_prefix(prefix, clipped, false)
}

#[cfg(feature = "full")]
pub(super) fn parse_strict(raw: &str) -> ParseResult<serde_json::Value> {
    let limit = raw.len().min(MAX_FRONTMATTER);
    let parsed = parse_fields_prefix(&raw.as_bytes()[..limit], limit < raw.len(), true)?;
    if let Some(problem) = parsed
        .warnings
        .into_iter()
        .find(|(code, _)| *code != "yaml_colon_fallback")
    {
        return Err(problem);
    }
    Ok(serde_json::Value::Object(parsed.fields))
}

fn parse_fields_prefix(prefix: &[u8], clipped: bool, capture_fields: bool) -> ParseResult<Parsed> {
    let mut lines = prefix.split_inclusive(|&byte| byte == b'\n');
    let opening = lines.next().unwrap_or_default();
    if marker(opening.strip_prefix(b"\xef\xbb\xbf").unwrap_or(opening)) != b"---" {
        return Err((
            "missing_frontmatter",
            "Expected frontmatter starting with ---".into(),
        ));
    }
    let mut offset = opening.len();
    for line in lines {
        let start = offset;
        offset += line.len();
        if marker(line) == b"---" && (!clipped || line.ends_with(b"\n")) {
            let header = std::str::from_utf8(&prefix[opening.len()..start])
                .map_err(|_| ("unreadable_skill", "Frontmatter is not UTF-8".into()))?;
            let mut parsed = Parsed {
                body_offset: offset,
                ..Parsed::default()
            };
            parse_fields(header, &mut parsed, capture_fields)?;
            return Ok(parsed);
        }
    }
    if clipped {
        return Err(("file_too_large", "Frontmatter exceeds 16 KiB".into()));
    }
    Err(("unclosed_frontmatter", "Expected closing ---".into()))
}

fn marker(mut line: &[u8]) -> &[u8] {
    while let Some((b'\n' | b'\r' | b' ' | b'\t', prefix)) = line.split_last() {
        line = prefix;
    }
    line
}

fn unsupported() -> ParseError {
    (
        "unsupported_yaml",
        "Unsupported YAML in skill frontmatter".into(),
    )
}

fn parse_fields(header: &str, parsed: &mut Parsed, capture_fields: bool) -> ParseResult<()> {
    #[cfg(not(feature = "full"))]
    let _ = capture_fields;
    let mut lines = header.lines().peekable();
    let mut keys = BTreeSet::new();
    while let Some(line) = lines.next() {
        let trimmed = line.trim();
        if trimmed.is_empty() || trimmed.starts_with('#') {
            continue;
        }
        if line.starts_with(char::is_whitespace) {
            return Err(unsupported());
        }
        let (key, value) = field(line)?;
        if !keys.insert(key) {
            return Err(("duplicate_key", format!("Duplicate key {key}")));
        }
        let mut following = Vec::new();
        while let Some(line) = lines.next_if(|line| {
            line.trim().is_empty() || line.trim_start().starts_with('#') || line.starts_with(' ')
        }) {
            following.push(line);
        }
        let has_separator = value.starts_with(char::is_whitespace);
        let value = without_comment(value);
        let children: Vec<_> = following
            .iter()
            .copied()
            .filter(|line| !line.trim().is_empty() && !line.trim_start().starts_with('#'))
            .collect();
        match key {
            "metadata" if value.is_empty() => {
                parsed.metadata = metadata(&children)?;
                #[cfg(feature = "full")]
                if capture_fields {
                    parsed.fields.insert(
                        key.into(),
                        serde_json::json!(
                            parsed
                                .metadata
                                .iter()
                                .cloned()
                                .collect::<std::collections::BTreeMap<_, _>>()
                        ),
                    );
                }
                if parsed.metadata.len() > 32 {
                    parsed.metadata.truncate(32);
                    parsed
                        .warnings
                        .push(("metadata_clipped", "Metadata clipped to 32 entries".into()));
                }
            }
            "metadata" => return Err(unsupported()),
            "allowed-tools" if value.is_empty() && !children.is_empty() => {
                let indent = indentation(children[0]);
                for line in children {
                    if indentation(line) != indent {
                        return Err(unsupported());
                    }
                    let item = line[indent..].strip_prefix("- ").ok_or_else(unsupported)?;
                    let item = scalar(without_comment(item), &[], &[], None)?;
                    if item.is_empty() {
                        return Err(unsupported());
                    }
                    parsed.allowed_tools.push(item);
                }
                #[cfg(feature = "full")]
                if capture_fields {
                    parsed
                        .fields
                        .insert(key.into(), serde_json::json!(parsed.allowed_tools));
                }
            }
            #[cfg(feature = "full")]
            _ if capture_fields
                && value.is_empty()
                && !children.is_empty()
                && !matches!(
                    key,
                    "name"
                        | "description"
                        | "license"
                        | "compatibility"
                        | "disable-model-invocation"
                ) =>
            {
                let map: std::collections::BTreeMap<_, _> =
                    metadata(&children)?.into_iter().collect();
                parsed.fields.insert(key.into(), serde_json::json!(map));
            }
            _ => {
                let colon_fallback =
                    (has_separator && children.is_empty()).then_some((key, &mut parsed.warnings));
                let scalar = scalar(value, &following, &children, colon_fallback)?;
                #[cfg(feature = "full")]
                if capture_fields {
                    let original = match (key, value) {
                        ("disable-model-invocation", "true" | "false") => {
                            serde_json::json!(value == "true")
                        }
                        _ => serde_json::json!(scalar),
                    };
                    parsed.fields.insert(key.into(), original);
                }
                match key {
                    "name" => {
                        validate_name(&scalar, &mut parsed.warnings)?;
                        parsed.name = Some(scalar);
                    }
                    "description" => {
                        let clean = scalar.replace(char::is_control, " ");
                        let mut description =
                            clean.split_whitespace().collect::<Vec<_>>().join(" ");
                        clip(
                            &mut description,
                            1024,
                            "description_clipped",
                            &mut parsed.warnings,
                        );
                        parsed.description = Some(description);
                    }
                    "license" => parsed.license = Some(scalar),
                    "compatibility" => {
                        let mut scalar = scalar;
                        clip(
                            &mut scalar,
                            500,
                            "compatibility_clipped",
                            &mut parsed.warnings,
                        );
                        parsed.compatibility = Some(scalar);
                    }
                    "allowed-tools" => {
                        parsed.allowed_tools =
                            scalar.split_whitespace().map(str::to_owned).collect();
                    }
                    "disable-model-invocation" => match scalar.as_str() {
                        "true" => parsed.disable_model_invocation = true,
                        "false" => (),
                        _ => parsed
                            .warnings
                            .push(("ambiguous_bool", "Expected true or false".into())),
                    },
                    _ => (),
                }
            }
        }
    }
    if parsed.description.as_ref().is_none_or(String::is_empty) {
        return Err(("missing_description", "Expected a description".into()));
    }
    Ok(())
}

fn field(line: &str) -> ParseResult<(&str, &str)> {
    let (key, value) = line.split_once(':').ok_or_else(unsupported)?;
    let key = key.trim_end();
    if key.is_empty()
        || key == "<<"
        || key.starts_with(['&', '*', '!', '[', '{', '?', '#', '%'])
        || key.chars().any(char::is_control)
    {
        return Err(unsupported());
    }
    Ok((key, value))
}

fn metadata(lines: &[&str]) -> ParseResult<Vec<(String, String)>> {
    let mut entries = Vec::new();
    let mut keys = BTreeSet::new();
    let indent = lines.first().map_or(0, |line| indentation(line));
    for line in lines {
        if indentation(line) != indent {
            return Err(unsupported());
        }
        let (key, value) = field(&line[indent..])?;
        let key = scalar(key, &[], &[], None)?;
        if !keys.insert(key.clone()) {
            return Err(("duplicate_key", format!("Duplicate metadata key {key}")));
        }
        let value = scalar(without_comment(value), &[], &[], None)?;
        entries.push((key, value));
    }
    Ok(entries)
}

fn clip(text: &mut String, limit: usize, code: &'static str, warnings: &mut Vec<ParseError>) {
    if let Some((offset, _)) = text.char_indices().nth(limit) {
        text.truncate(offset);
        warnings.push((code, format!("Value clipped to {limit} characters")));
    }
}

pub(super) fn validate_name(name: &str, warnings: &mut Vec<ParseError>) -> ParseResult<()> {
    if name.is_empty()
        || name.len() > 128
        || name.starts_with(['.', '-'])
        || !name
            .bytes()
            .all(|byte| byte.is_ascii_alphanumeric() || b"._-".contains(&byte))
    {
        return Err(("invalid_name", "Invalid skill name".into()));
    }
    if name.len() > 64 {
        warnings.push(("name_too_long", "Skill name exceeds 64 characters".into()));
    }
    if name.ends_with('-')
        || name.contains("--")
        || !name
            .bytes()
            .all(|byte| byte.is_ascii_lowercase() || byte.is_ascii_digit() || byte == b'-')
    {
        warnings.push((
            "name_format",
            "Skill name differs from the Agent Skills naming format".into(),
        ));
    }
    Ok(())
}

fn indentation(line: &str) -> usize {
    line.len() - line.trim_start_matches(' ').len()
}

// A quoted scalar consumes its own quotes, including any internal #.
fn without_comment(value: &str) -> &str {
    let value = value.trim();
    if value.starts_with(['\'', '"']) {
        return value;
    }
    for (i, ch) in value.char_indices() {
        if ch == '#' && (i == 0 || value[..i].ends_with(char::is_whitespace)) {
            return value[..i].trim_end();
        }
    }
    value
}

fn scalar(
    value: &str,
    following: &[&str],
    children: &[&str],
    colon_fallback: Option<(&str, &mut Vec<ParseError>)>,
) -> ParseResult<String> {
    if matches!(value, "|" | "|-" | "|+" | ">" | ">-" | ">+") {
        return block(value, following);
    }
    if value.starts_with(['\'', '"']) {
        if !children.is_empty() {
            return Err(unsupported());
        }
        return quoted(value);
    }
    plain(value, colon_fallback)?;
    let mut out = value.to_owned();
    for line in children {
        let line = without_comment(line);
        plain(line, None)?;
        if !out.is_empty() {
            out.push(' ');
        }
        out.push_str(line);
    }
    Ok(out)
}

fn plain(value: &str, colon_fallback: Option<(&str, &mut Vec<ParseError>)>) -> ParseResult<()> {
    if value.starts_with(['&', '*', '!', '[', ']', '{', '}', '|', '>', '@', '`', '%'])
        || value == "-"
        || value.starts_with("- ")
        || value.starts_with("? ")
    {
        return Err(unsupported());
    }
    let mut needs_fallback = false;
    for (i, _) in value.match_indices(':') {
        match value[i + 1..].chars().next() {
            None | Some(' ') => needs_fallback = true,
            Some(ch) if ch.is_whitespace() => return Err(unsupported()),
            _ => (),
        }
    }
    if needs_fallback {
        let (key, warnings) = colon_fallback.ok_or_else(unsupported)?;
        warnings.push((
            "yaml_colon_fallback",
            format!("Read unquoted value for {key} as text because it contains a colon"),
        ));
    }
    Ok(())
}

fn quoted(value: &str) -> ParseResult<String> {
    let mut chars = value.chars();
    let quote = chars.next().ok_or_else(unsupported)?;
    let mut out = String::new();
    while let Some(ch) = chars.next() {
        match ch {
            ch if ch == quote => {
                if quote == '\'' && chars.as_str().starts_with('\'') {
                    chars.next();
                    out.push(quote);
                    continue;
                }
                let tail = chars.as_str();
                if tail.is_empty()
                    || (tail.starts_with(char::is_whitespace) && tail.trim_start().starts_with('#'))
                {
                    return Ok(out);
                }
                return Err(unsupported());
            }
            '\\' if quote == '"' => {
                let escaped = match chars.next() {
                    Some('\\') => '\\',
                    Some('"') => '"',
                    Some('n') => '\n',
                    Some('t') => '\t',
                    Some('u') => {
                        let digits: String = chars.by_ref().take(4).collect();
                        if digits.len() != 4 || !digits.bytes().all(|byte| byte.is_ascii_hexdigit())
                        {
                            return Err(unsupported());
                        }
                        u32::from_str_radix(&digits, 16)
                            .ok()
                            .and_then(char::from_u32)
                            .ok_or_else(unsupported)?
                    }
                    _ => return Err(unsupported()),
                };
                out.push(escaped);
            }
            _ => out.push(ch),
        }
    }
    Err(unsupported())
}

fn block(style: &str, lines: &[&str]) -> ParseResult<String> {
    // Unindented comments end the scalar. Subsequent text belongs at column zero.
    let stop = lines
        .iter()
        .position(|line| line.starts_with('#'))
        .unwrap_or(lines.len());
    if lines[stop..]
        .iter()
        .any(|line| !line.trim().is_empty() && !line.trim_start().starts_with('#'))
    {
        return Err(unsupported());
    }
    let lines = &lines[..stop];
    let indent = lines
        .iter()
        .find(|line| !line.trim().is_empty())
        .map_or(0, |line| indentation(line));
    let mut values = Vec::new();
    for line in lines {
        if line.trim().is_empty() {
            values.push("");
        } else {
            if indentation(line) < indent {
                return Err(unsupported());
            }
            values.push(&line[indent..]);
        }
    }
    let last_text = values.iter().rposition(|line| !line.is_empty());
    let folded = style.starts_with('>');
    let mut out = String::new();
    for (i, line) in values.iter().enumerate() {
        out.push_str(line);
        let next = values.get(i + 1).copied().unwrap_or("");
        let ordinary = |text: &str| !text.is_empty() && !text.starts_with(char::is_whitespace);
        if folded && ordinary(line) && ordinary(next) {
            out.push(' ');
        } else if !(folded
            && ordinary(line)
            && next.is_empty()
            && last_text.is_some_and(|end| i < end)
            && values[i + 1..]
                .iter()
                .find(|s| !s.is_empty())
                .is_some_and(|s| ordinary(s)))
        {
            out.push('\n');
        }
    }
    if !style.ends_with('+') {
        out.truncate(out.trim_end_matches('\n').len());
        if !style.ends_with('-') && last_text.is_some() {
            out.push('\n');
        }
    }
    Ok(out)
}
