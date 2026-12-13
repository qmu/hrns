//! Batch inventory and accounting worksheets with a line-oriented interface.

mod allocation;
mod archiving;
mod assessments;
mod budgeting;
mod buffering;
mod cataloging;
mod commissions;
mod consigning;
mod deductions;
mod donations;
mod freight;
mod fulfillment;
mod indexing;
mod interest;
mod invoicing;
mod licensing;
mod maintenance;
mod moderation;
mod payroll;
mod picking;
mod printing;
mod production;
mod purchasing;
mod rebates;
mod receiving;
mod rentals;
mod replenishment;
mod report;
mod returns;
mod royalties;
mod staffing;
mod subscriptions;
mod support;
mod training;
mod transcribing;
mod transfers;
mod translation;
mod units;
mod wire;
mod worksheet;

/// Parse a single request and return the complete report or the literal `ERR`.
pub fn run(input: &str) -> String {
    let Some((command, payload)) = input.split_once(' ') else {
        return "ERR".to_owned();
    };
    let output = match command {
        "allocation" => allocation::run(payload),
        "archiving" => archiving::run(payload),
        "assessments" => assessments::run(payload),
        "budgeting" => budgeting::run(payload),
        "buffering" => buffering::run(payload),
        "cataloging" => cataloging::run(payload),
        "commissions" => commissions::run(payload),
        "consigning" => consigning::run(payload),
        "deductions" => deductions::run(payload),
        "donations" => donations::run(payload),
        "freight" => freight::run(payload),
        "fulfillment" => fulfillment::run(payload),
        "indexing" => indexing::run(payload),
        "interest" => interest::run(payload),
        "invoicing" => invoicing::run(payload),
        "licensing" => licensing::run(payload),
        "maintenance" => maintenance::run(payload),
        "moderation" => moderation::run(payload),
        "payroll" => payroll::run(payload),
        "picking" => picking::run(payload),
        "printing" => printing::run(payload),
        "production" => production::run(payload),
        "purchasing" => purchasing::run(payload),
        "rebates" => rebates::run(payload),
        "receiving" => receiving::run(payload),
        "rentals" => rentals::run(payload),
        "replenishment" => replenishment::run(payload),
        "returns" => returns::run(payload),
        "royalties" => royalties::run(payload),
        "staffing" => staffing::run(payload),
        "subscriptions" => subscriptions::run(payload),
        "support" => support::run(payload),
        "training" => training::run(payload),
        "transcribing" => transcribing::run(payload),
        "transfers" => transfers::run(payload),
        "translation" => translation::run(payload),
        _ => Err(()),
    };
    output.unwrap_or_else(|()| "ERR".to_owned())
}
