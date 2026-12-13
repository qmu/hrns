//! Request framing and row parsing for the report service.
//!
//! The wire format is meant for batch calls. It uses visible delimiters so an
//! entire request can travel as one argument without relying on shell quoting
//! conventions inside the service.

use std::collections::BTreeSet;

pub(crate) type Result<T> = std::result::Result<T, ()>;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum Order {
    Id,
    Group,
    Metric,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum Format {
    Csv,
    Text,
}

#[derive(Debug)]
pub(crate) struct Query<'a> {
    pub(crate) group: Option<&'a str>,
    pub(crate) order: Order,
    pub(crate) start: usize,
    pub(crate) limit: Option<usize>,
    pub(crate) format: Format,
}

impl Default for Query<'_> {
    fn default() -> Self {
        Self {
            group: None,
            order: Order::Id,
            start: 0,
            limit: None,
            format: Format::Csv,
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub(crate) struct Entry<'a> {
    pub(crate) id: &'a str,
    pub(crate) group: &'a str,
    pub(crate) values: [i64; 4],
}

fn integer(token: &str, maximum: i64) -> Result<i64> {
    // Validate the spelling before parse(), which also accepts a leading plus.
    if token.is_empty() || !token.bytes().all(|b| b.is_ascii_digit()) {
        return Err(());
    }
    let trimmed = token.trim_start_matches('0');
    if trimmed.is_empty() {
        return Ok(0);
    }
    let value = trimmed.parse::<i64>().map_err(|_| ())?;
    if value > maximum {
        return Err(());
    }
    Ok(value)
}

fn id_field(token: &str) -> Result<&str> {
    if token.is_empty()
        || token.len() > 32
        || !token
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'-' || b == b'_')
    {
        return Err(());
    }
    Ok(token)
}

fn group_field(token: &str) -> Result<&str> {
    if token.len() > 48
        || token
            .chars()
            .any(|c| c.is_control() || matches!(c, '|' | ';'))
    {
        return Err(());
    }
    Ok(token)
}

fn query(segment: &str) -> Result<Query<'_>> {
    let mut query = Query::default();
    let mut seen = BTreeSet::new();
    if segment.is_empty() {
        return Ok(query);
    }
    for option in segment.split(';') {
        let (key, value) = option.split_once('=').ok_or(())?;
        if !seen.insert(key) {
            return Err(());
        }
        match key {
            "group" => query.group = Some(group_field(value)?),
            "order" => {
                query.order = match value {
                    "id" => Order::Id,
                    "group" => Order::Group,
                    "metric" => Order::Metric,
                    _ => return Err(()),
                };
            }
            "start" => query.start = integer(value, 1_000_000)? as usize,
            "limit" => query.limit = Some(integer(value, 1_000_000)? as usize),
            "format" => {
                query.format = match value {
                    "csv" => Format::Csv,
                    "text" => Format::Text,
                    _ => return Err(()),
                };
            }
            _ => return Err(()),
        }
    }
    Ok(query)
}

fn entry(segment: &str) -> Result<Entry<'_>> {
    let mut fields = segment.split(';');
    let id = id_field(fields.next().ok_or(())?)?;
    let group = group_field(fields.next().ok_or(())?)?;
    let mut values = [0; 4];
    for value in &mut values {
        *value = integer(fields.next().ok_or(())?, 1_000_000)?;
    }
    if fields.next().is_some() {
        return Err(());
    }
    Ok(Entry { id, group, values })
}

/// Validate every row before the caller can filter the dataset. This keeps a
/// malformed entry from being silently accepted just because it is off-page.
pub(crate) fn parse(payload: &str) -> Result<(Query<'_>, Vec<Entry<'_>>)> {
    if payload.len() > 65_536 {
        return Err(());
    }
    let mut segments = payload.split('|');
    let query = query(segments.next().ok_or(())?)?;
    let mut ids = BTreeSet::new();
    let mut entries = Vec::new();
    for segment in segments {
        let entry = entry(segment)?;
        if entries.len() == 512 || !ids.insert(entry.id) {
            return Err(());
        }
        entries.push(entry);
    }
    Ok((query, entries))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn query_keeps_exact_group_and_numbers_allow_leading_zeroes() {
        let (query, entries) = parse("group= A=西 ;start=0002|a; A=西 ;0003;0;0;0").unwrap();
        assert_eq!(query.group, Some(" A=西 "));
        assert_eq!(query.start, 2);
        assert_eq!(entries[0].values, [3, 0, 0, 0]);
    }

    #[test]
    fn repeated_options_and_ids_are_errors() {
        assert!(parse("group=a;group=b").is_err());
        assert!(parse("|id;A;0;0;0;0|id;B;1;0;0;0").is_err());
    }
}
