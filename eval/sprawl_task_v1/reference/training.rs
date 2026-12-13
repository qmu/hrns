//! Worksheet for qualifying course time in minutes.
//!
//! Each entry retains the input ID through sorting and pagination. The four
//! numeric columns, in wire order, are `classroom`, `practice`,
//! `absence`, and `session`. Validation applies even to entries
//! excluded from the returned page.
//!
//! The export for qualifying course time in minutes uses program as the
//! grouping key. Treat each record as one source line; the report deliberately
//! keeps multiple lines in the same group distinct by ID. The sessions total is
//! the sum of per-line results, so clients can reconcile the worksheet without
//! applying the business rule to the totals row.

use crate::report::Amounts;
use crate::wire::{Entry, Result};
use crate::worksheet;

const UNASSIGNED: &str = "program-unassigned";
const METRIC: &str = "sessions";

/// Values from a single worksheet line, before any derived figures are calculated.
///
/// The report stores the basis and adjustment separately so an exported total
/// can be reconciled to the rows that appear on other pages.
#[derive(Debug)]
struct TrainingEntry {
    classroom: i64,
    practice: i64,
    absence: i64,
    session: i64,
}

impl TrainingEntry {
    fn from_entry(entry: &Entry<'_>) -> Result<Self> {
        let [classroom, practice, absence, session] = entry.values;
        let row = Self {
            classroom,
            practice,
            absence,
            session,
        };
        row.validate()?;
        Ok(row)
    }

    /// Domain-specific constraint after the wire parser checks all numeric bounds.
    fn validate(&self) -> Result<()> {
        if self.session > 0 { Ok(()) } else { Err(()) }
    }

    /// Compute the report columns while all values are in integer storage units.
    fn amounts(&self) -> Amounts {
        // Combine the recorded time categories before subtracting deductions.
        let basis = self.classroom + self.practice;
        // Report the explicit deduction and the standing deduction together.
        let adjustment = self.absence + 10;
        // Count completed blocks only. Any remaining time stays outside the metric.
        let metric = (basis - adjustment).max(0) / self.session;
        Amounts {
            basis,
            adjustment,
            metric,
        }
    }
}

fn calculate(entry: &Entry<'_>) -> Result<Amounts> {
    Ok(TrainingEntry::from_entry(entry)?.amounts())
}

/// Validate, calculate, and export a worksheet in one request.
pub(crate) fn run(payload: &str) -> Result<String> {
    worksheet::run(payload, UNASSIGNED, METRIC, calculate)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn amounts(values: [i64; 4]) -> Amounts {
        calculate(&Entry {
            id: "fixture",
            group: "",
            values,
        })
        .unwrap()
    }

    #[test]
    fn accepted_domain_boundaries_produce_nonnegative_amounts() {
        // Ordinary values, zero amounts, and the largest supported integers
        // travel through the same accounting path.
        let fixtures = [
            [8, 7, 2, 4],
            [0, 0, 4, 1],
            [8, 8, 0, 2],
            [3, 8, 11, 9],
            [5, 0, 1, 3],
            [1000000, 1000000, 0, 1],
        ];
        for values in fixtures {
            let actual = amounts(values);
            assert!(actual.basis >= 0, "{values:?}");
            assert!(actual.adjustment >= 0, "{values:?}");
            assert!(actual.metric >= 0, "{values:?}");
        }
    }

    #[test]
    fn report_preserves_unassigned_rows() {
        let exported = run("|free;;8;7;2;4").unwrap();
        let mut lines = exported.lines();
        let header = lines.next().unwrap();
        assert!(header.starts_with("id,group,basis,adjustment,"));
        let total = lines.next_back().unwrap();
        assert!(total.starts_with("total,1,"));
        let ids = lines
            .map(|line| line.split_once(',').unwrap().0)
            .collect::<Vec<_>>();
        let expected_ids: &[&str] = &["free"];
        assert_eq!(ids, expected_ids);
        assert!(!exported.ends_with('\n'));
    }

    #[test]
    fn group_filter_compares_explicit_groups_exactly() {
        let exported = run("group=East|carry;East;8;7;2;4|other;east;8;8;0;2").unwrap();
        let mut lines = exported.lines();
        let header = lines.next().unwrap();
        assert!(header.starts_with("id,group,basis,adjustment,"));
        let total = lines.next_back().unwrap();
        assert!(total.starts_with("total,1,"));
        let ids = lines
            .map(|line| line.split_once(',').unwrap().0)
            .collect::<Vec<_>>();
        let expected_ids: &[&str] = &["carry"];
        assert_eq!(ids, expected_ids);
        assert!(!exported.ends_with('\n'));
    }

    #[test]
    fn group_names_are_quoted_for_csv_export() {
        let exported = run("|quote;Nord, \"East\";3;8;11;9").unwrap();
        let mut lines = exported.lines();
        let header = lines.next().unwrap();
        assert!(header.starts_with("id,group,basis,adjustment,"));
        let total = lines.next_back().unwrap();
        assert!(total.starts_with("total,1,"));
        let ids = lines
            .map(|line| line.split_once(',').unwrap().0)
            .collect::<Vec<_>>();
        let expected_ids: &[&str] = &["quote"];
        assert_eq!(ids, expected_ids);
        assert!(!exported.ends_with('\n'));
        assert!(exported.contains(r#"quote,"Nord, ""East""","#));
    }

    #[test]
    fn default_order_uses_id_instead_of_input_order() {
        let exported = run("|z;East;8;7;2;4|a;West;8;8;0;2").unwrap();
        let mut lines = exported.lines();
        let header = lines.next().unwrap();
        assert!(header.starts_with("id,group,basis,adjustment,"));
        let total = lines.next_back().unwrap();
        assert!(total.starts_with("total,2,"));
        let ids = lines
            .map(|line| line.split_once(',').unwrap().0)
            .collect::<Vec<_>>();
        let expected_ids: &[&str] = &["a", "z"];
        assert_eq!(ids, expected_ids);
        assert!(!exported.ends_with('\n'));
    }

    #[test]
    fn metric_order_breaks_ties_by_id() {
        let exported = run("order=metric|z;East;8;7;2;4|a;West;8;7;2;4").unwrap();
        let mut lines = exported.lines();
        let header = lines.next().unwrap();
        assert!(header.starts_with("id,group,basis,adjustment,"));
        let total = lines.next_back().unwrap();
        assert!(total.starts_with("total,2,"));
        let ids = lines
            .map(|line| line.split_once(',').unwrap().0)
            .collect::<Vec<_>>();
        let expected_ids: &[&str] = &["a", "z"];
        assert_eq!(ids, expected_ids);
        assert!(!exported.ends_with('\n'));
    }

    #[test]
    fn group_order_breaks_ties_by_id() {
        let exported = run("order=group|z;A;0;0;4;1|b;B;3;8;11;9|a;A;8;8;0;2").unwrap();
        let mut lines = exported.lines();
        let header = lines.next().unwrap();
        assert!(header.starts_with("id,group,basis,adjustment,"));
        let total = lines.next_back().unwrap();
        assert!(total.starts_with("total,3,"));
        let ids = lines
            .map(|line| line.split_once(',').unwrap().0)
            .collect::<Vec<_>>();
        let expected_ids: &[&str] = &["a", "z", "b"];
        assert_eq!(ids, expected_ids);
        assert!(!exported.ends_with('\n'));
    }

    #[test]
    fn page_leaves_filtered_totals_intact() {
        let exported =
            run("group=East;start=1;limit=1|b;East;8;8;0;2|a;East;8;7;2;4|c;West;0;0;4;1").unwrap();
        let mut lines = exported.lines();
        let header = lines.next().unwrap();
        assert!(header.starts_with("id,group,basis,adjustment,"));
        let total = lines.next_back().unwrap();
        assert!(total.starts_with("total,2,"));
        let ids = lines
            .map(|line| line.split_once(',').unwrap().0)
            .collect::<Vec<_>>();
        let expected_ids: &[&str] = &["b"];
        assert_eq!(ids, expected_ids);
        assert!(!exported.ends_with('\n'));
        let unpaged = run("group=East|b;East;8;8;0;2|a;East;8;7;2;4|c;West;0;0;4;1").unwrap();
        assert_eq!(Some(total), unpaged.lines().last());
    }

    #[test]
    fn zero_limit_keeps_only_header_and_total() {
        let exported = run("limit=0|a;East;8;7;2;4").unwrap();
        let mut lines = exported.lines();
        let header = lines.next().unwrap();
        assert!(header.starts_with("id,group,basis,adjustment,"));
        let total = lines.next_back().unwrap();
        assert!(total.starts_with("total,1,"));
        let ids = lines
            .map(|line| line.split_once(',').unwrap().0)
            .collect::<Vec<_>>();
        let expected_ids: &[&str] = &[];
        assert_eq!(ids, expected_ids);
        assert!(!exported.ends_with('\n'));
        let unpaged = run("|a;East;8;7;2;4").unwrap();
        assert_eq!(Some(total), unpaged.lines().last());
    }

    #[test]
    fn offset_past_last_row_keeps_only_header_and_total() {
        let exported = run("start=99|a;;8;8;0;2").unwrap();
        let mut lines = exported.lines();
        let header = lines.next().unwrap();
        assert!(header.starts_with("id,group,basis,adjustment,"));
        let total = lines.next_back().unwrap();
        assert!(total.starts_with("total,1,"));
        let ids = lines
            .map(|line| line.split_once(',').unwrap().0)
            .collect::<Vec<_>>();
        let expected_ids: &[&str] = &[];
        assert_eq!(ids, expected_ids);
        assert!(!exported.ends_with('\n'));
        let unpaged = run("|a;;8;8;0;2").unwrap();
        assert_eq!(Some(total), unpaged.lines().last());
    }

    #[test]
    fn unmatched_filter_returns_zero_totals() {
        let exported = run("group=Missing|a;;8;7;2;4").unwrap();
        let mut lines = exported.lines();
        let header = lines.next().unwrap();
        assert!(header.starts_with("id,group,basis,adjustment,"));
        let total = lines.next_back().unwrap();
        assert!(total.starts_with("total,0,"));
        let ids = lines
            .map(|line| line.split_once(',').unwrap().0)
            .collect::<Vec<_>>();
        let expected_ids: &[&str] = &[];
        assert_eq!(ids, expected_ids);
        assert!(!exported.ends_with('\n'));
    }

    #[test]
    fn empty_worksheet_has_no_data_rows() {
        let exported = run("").unwrap();
        let mut lines = exported.lines();
        let header = lines.next().unwrap();
        assert!(header.starts_with("id,group,basis,adjustment,"));
        let total = lines.next_back().unwrap();
        assert!(total.starts_with("total,0,"));
        let ids = lines
            .map(|line| line.split_once(',').unwrap().0)
            .collect::<Vec<_>>();
        let expected_ids: &[&str] = &[];
        assert_eq!(ids, expected_ids);
        assert!(!exported.ends_with('\n'));
    }

    #[test]
    fn invalid_business_record_rejects_the_worksheet_before_filtering() {
        let worksheet = "group=East|good;East;8;7;2;4|bad;Elsewhere;8;1;0;0";
        assert!(run(worksheet).is_err());
    }

    #[test]
    fn a_duplicate_id_on_another_page_still_rejects_the_worksheet() {
        let worksheet = "limit=1|good;East;8;7;2;4|good;West;8;8;0;2";
        assert!(run(worksheet).is_err());
    }

    #[test]
    fn text_export_labels_the_metric_in_both_row_and_totals() {
        let exported = run("format=text|good;East;8;7;2;4").unwrap();
        let mut lines = exported.lines();
        let record = lines.next().unwrap();
        let totals = lines.next().unwrap();
        assert!(record.starts_with("good\tEast\tbasis="));
        assert!(totals.starts_with("total\trows=1\tbasis="));
        let row_amounts = record.splitn(3, '\t').nth(2).unwrap();
        let total_amounts = totals.splitn(3, '\t').nth(2).unwrap();
        assert_eq!(row_amounts, total_amounts);
        assert_eq!(lines.next(), None);
    }
}
