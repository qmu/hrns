//! Common boundary for reports backed by a single in-memory worksheet.
//!
//! The report supplies only domain-specific accounting and its display labels.
//! Keeping framing and pagination here gives every report the same behavior on
//! malformed rows and on requests that select an empty page.

use crate::report::{self, Amounts, Row};
use crate::wire::{self, Entry, Result};

pub(crate) fn run(
    payload: &str,
    fallback_group: &'static str,
    metric_name: &str,
    calculate: fn(&Entry<'_>) -> Result<Amounts>,
) -> Result<String> {
    let (query, entries) = wire::parse(payload)?;
    let rows = entries
        .iter()
        .map(|entry| {
            let group = if entry.group.is_empty() {
                fallback_group
            } else {
                entry.group
            };
            Ok(Row {
                id: entry.id,
                group,
                amounts: calculate(entry)?,
            })
        })
        .collect::<Result<Vec<_>>>()?;
    Ok(report::render(query, rows, metric_name))
}
