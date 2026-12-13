//! Ordering, pagination and serialization shared by all business reports.

use std::fmt::Write;

use crate::wire::{Format, Order, Query};

/// Three numbers are kept separately so downstream consumers can reconcile the
/// final metric with the intermediate figures in the same export.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub(crate) struct Amounts {
    pub(crate) basis: i64,
    pub(crate) adjustment: i64,
    pub(crate) metric: i64,
}

#[derive(Debug)]
pub(crate) struct Row<'a> {
    pub(crate) id: &'a str,
    pub(crate) group: &'a str,
    pub(crate) amounts: Amounts,
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
struct Totals {
    rows: usize,
    amounts: Amounts,
}

impl Totals {
    fn record(&mut self, row: &Row<'_>) {
        self.rows += 1;
        self.amounts.basis += row.amounts.basis;
        self.amounts.adjustment += row.amounts.adjustment;
        self.amounts.metric += row.amounts.metric;
    }
}

fn order_rows(rows: &mut [Row<'_>], order: Order) {
    rows.sort_unstable_by(|a, b| {
        match order {
            Order::Id => a.id.cmp(b.id),
            Order::Group => a.group.cmp(b.group),
            Order::Metric => b.amounts.metric.cmp(&a.amounts.metric),
        }
        .then_with(|| a.id.cmp(b.id))
    });
}

fn csv_field(out: &mut String, value: &str) {
    if value.contains([',', '"']) {
        out.push('"');
        for ch in value.chars() {
            if ch == '"' {
                out.push('"');
            }
            out.push(ch);
        }
        out.push('"');
    } else {
        out.push_str(value);
    }
}

fn csv_row(out: &mut String, row: &Row<'_>) {
    out.push_str(row.id);
    out.push(',');
    csv_field(out, row.group);
    let Amounts {
        basis,
        adjustment,
        metric,
    } = row.amounts;
    writeln!(out, ",{basis},{adjustment},{metric}").unwrap();
}

fn text_row(out: &mut String, row: &Row<'_>, metric_name: &str) {
    let Amounts {
        basis,
        adjustment,
        metric,
    } = row.amounts;
    writeln!(
        out,
        "{}\t{}\tbasis={basis}\tadjustment={adjustment}\t{metric_name}={metric}",
        row.id, row.group
    )
    .unwrap();
}

/// Totals describe the filtered dataset including rows outside the page.
pub(crate) fn render(query: Query<'_>, mut rows: Vec<Row<'_>>, metric_name: &str) -> String {
    rows.retain(|row| query.group.is_none_or(|group| row.group == group));
    let mut totals = Totals::default();
    for row in &rows {
        totals.record(row);
    }
    order_rows(&mut rows, query.order);
    let page = rows
        .iter()
        .skip(query.start)
        .take(query.limit.unwrap_or(rows.len()));
    let mut output = String::new();
    let Totals {
        rows,
        amounts: Amounts {
            basis,
            adjustment,
            metric,
        },
    } = totals;
    match query.format {
        Format::Csv => {
            writeln!(output, "id,group,basis,adjustment,{metric_name}").unwrap();
            for row in page {
                csv_row(&mut output, row);
            }
            write!(output, "total,{rows},{basis},{adjustment},{metric}").unwrap();
        }
        Format::Text => {
            for row in page {
                text_row(&mut output, row, metric_name);
            }
            write!(
                output,
                "total\trows={rows}\tbasis={basis}\tadjustment={adjustment}\t{metric_name}={metric}"
            )
            .unwrap();
        }
    }
    output
}
