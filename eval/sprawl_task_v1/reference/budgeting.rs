//! Worksheet for funding requests in cents.
//!
//! Each entry retains the input ID through sorting and pagination. The four
//! numeric columns, in wire order, are `ceiling`, `pledged`,
//! `received`, and `tranche`. Validation applies even to entries
//! excluded from the returned page.
//!
//! The export for funding requests in cents uses cost center as the grouping
//! key. Treat each record as one source line; the report deliberately keeps
//! multiple lines in the same group distinct by ID. The tranches total is the
//! sum of per-line results, so clients can reconcile the worksheet without
//! applying the business rule to the totals row.

use crate::report::Amounts;
use crate::wire::{Entry, Result};
use crate::worksheet;

const UNASSIGNED: &str = "cost_center-unassigned";
const METRIC: &str = "tranches";

/// Values from a single worksheet line, before any derived figures are calculated.
///
/// The report stores the basis and adjustment separately so an exported total
/// can be reconciled to the rows that appear on other pages.
#[derive(Debug)]
struct BudgetingEntry {
    ceiling: i64,
    pledged: i64,
    received: i64,
    tranche: i64,
}

impl BudgetingEntry {
    fn from_entry(entry: &Entry<'_>) -> Result<Self> {
        let [ceiling, pledged, received, tranche] = entry.values;
        let row = Self {
            ceiling,
            pledged,
            received,
            tranche,
        };
        row.validate()?;
        Ok(row)
    }

    /// Domain-specific constraint after the wire parser checks all numeric bounds.
    fn validate(&self) -> Result<()> {
        if self.tranche > 0 { Ok(()) } else { Err(()) }
    }

    /// Compute the report columns while all values are in integer storage units.
    fn amounts(&self) -> Amounts {
        // Keep the gross requirement visible even when existing coverage is larger.
        let basis = self.ceiling;
        // Count committed and incoming coverage along with the standing reserve.
        let adjustment = self.pledged + self.received + 1;
        // Round any remaining need up to a whole package.
        let metric = crate::units::packages((basis - adjustment).max(0), self.tranche);
        Amounts {
            basis,
            adjustment,
            metric,
        }
    }
}

fn calculate(entry: &Entry<'_>) -> Result<Amounts> {
    Ok(BudgetingEntry::from_entry(entry)?.amounts())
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
            [29, 5, 4, 6],
            [1, 7, 4, 1],
            [20, 2, 0, 4],
            [8, 2, 3, 8],
            [1, 0, 0, 1000000],
            [1000000, 0, 0, 1],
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
        let exported = run("|free;;29;5;4;6").unwrap();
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
        let exported = run("group=East|carry;East;29;5;4;6|other;east;20;2;0;4").unwrap();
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
        let exported = run("|quote;Nord, \"East\";8;2;3;8").unwrap();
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
        let exported = run("|z;East;29;5;4;6|a;West;20;2;0;4").unwrap();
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
        let exported = run("order=metric|z;East;29;5;4;6|a;West;29;5;4;6").unwrap();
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
        let exported = run("order=group|z;A;1;7;4;1|b;B;8;2;3;8|a;A;20;2;0;4").unwrap();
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
            run("group=East;start=1;limit=1|b;East;20;2;0;4|a;East;29;5;4;6|c;West;1;7;4;1")
                .unwrap();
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
        let unpaged = run("group=East|b;East;20;2;0;4|a;East;29;5;4;6|c;West;1;7;4;1").unwrap();
        assert_eq!(Some(total), unpaged.lines().last());
    }

    #[test]
    fn zero_limit_keeps_only_header_and_total() {
        let exported = run("limit=0|a;East;29;5;4;6").unwrap();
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
        let unpaged = run("|a;East;29;5;4;6").unwrap();
        assert_eq!(Some(total), unpaged.lines().last());
    }

    #[test]
    fn offset_past_last_row_keeps_only_header_and_total() {
        let exported = run("start=99|a;;20;2;0;4").unwrap();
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
        let unpaged = run("|a;;20;2;0;4").unwrap();
        assert_eq!(Some(total), unpaged.lines().last());
    }

    #[test]
    fn unmatched_filter_returns_zero_totals() {
        let exported = run("group=Missing|a;;29;5;4;6").unwrap();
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
        let worksheet = "group=East|good;East;29;5;4;6|bad;Elsewhere;8;1;0;0";
        assert!(run(worksheet).is_err());
    }

    #[test]
    fn a_duplicate_id_on_another_page_still_rejects_the_worksheet() {
        let worksheet = "limit=1|good;East;29;5;4;6|good;West;20;2;0;4";
        assert!(run(worksheet).is_err());
    }

    #[test]
    fn text_export_labels_the_metric_in_both_row_and_totals() {
        let exported = run("format=text|good;East;29;5;4;6").unwrap();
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
