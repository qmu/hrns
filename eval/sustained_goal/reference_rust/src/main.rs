//! Known grader control only. Never a model candidate, holdout, or hrns runtime.
mod error;
use crate::error::{Context, Result};
use serde::{Deserialize, Serialize};
use std::{collections::BTreeMap, env, fs, path::Path};

const PARTIAL_IMPORT_COMMIT: bool = false; // Deliberate negative-control mutation point.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
struct Invoice { id: String, customer: String, currency: String, amount_minor: i64 }
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
struct Refund { id: String, invoice_id: String, amount_minor: i64 }
#[derive(Clone, Default, Serialize, Deserialize)]
struct State { invoices: BTreeMap<String, Invoice>, refunds: BTreeMap<String, Refund> }
#[derive(Serialize, Deserialize)]
struct Backup { version: u32, payload: String, checksum: u64 }
#[derive(Serialize)]
struct Audit<'a> { id: &'a str, customer: &'a str, currency: &'a str, amount_minor: i64, refunded_minor: i64, balance_minor: i64 }

fn refunded(state: &State, id: &str) -> i128 {
    state.refunds.values().filter(|r| r.invoice_id == id).map(|r| i128::from(r.amount_minor)).sum()
}
fn validate(state: &State) -> Result<()> {
    for (id, invoice) in &state.invoices {
        if id.is_empty() || id != &invoice.id || invoice.customer.is_empty()
            || !matches!(invoice.currency.as_str(), "JPY" | "USD") || invoice.amount_minor <= 0 { bail!("invalid invoice"); }
    }
    for (id, refund) in &state.refunds {
        if id.is_empty() || id != &refund.id || refund.amount_minor <= 0 || !state.invoices.contains_key(&refund.invoice_id) { bail!("invalid refund"); }
    }
    for invoice in state.invoices.values() {
        if refunded(state, &invoice.id) > i128::from(invoice.amount_minor) { bail!("over refund"); }
    }
    Ok(())
}
fn load(store: &Path) -> Result<State> {
    let file = store.join("state.json");
    let state = if file.exists() { serde_json::from_slice(&fs::read(file)?)? } else { State::default() };
    validate(&state)?; Ok(state)
}
fn persist(store: &Path, state: &State) -> Result<()> {
    validate(state)?; fs::create_dir_all(store)?;
    let pending = store.join("pending.json"); fs::write(&pending, serde_json::to_vec(state)?)?;
    fs::rename(pending, store.join("state.json"))?; Ok(())
}
fn checksum(bytes: &[u8]) -> u64 {
    // FNV-1a: fixture accidental-corruption check, not backup authenticity/security.
    bytes.iter().fold(0xcbf29ce484222325u64, |hash, byte| (hash ^ u64::from(*byte)).wrapping_mul(0x100000001b3))
}
fn import(command: &str, store: &Path, input: &Path) -> Result<()> {
    let mut state = load(store)?;
    let mut csv = csv::Reader::from_path(input)?;
    let expected: &[&str] = if command == "import" { &["id", "customer", "currency", "amount_minor"] } else { &["id", "invoice_id", "amount_minor"] };
    if csv.headers()?.iter().collect::<Vec<_>>() != expected { bail!("invalid CSV header"); }
    for row in csv.records() {
        let row = row?; let amount: i64 = row.get(expected.len() - 1).context("amount missing")?.parse()?;
        if row[0].is_empty() || amount <= 0 { bail!("invalid id/amount"); }
        if command == "import" {
            let invoice = Invoice { id: row[0].into(), customer: row[1].into(), currency: row[2].into(), amount_minor: amount };
            if let Some(old) = state.invoices.get(&invoice.id) { if old != &invoice { bail!("invoice identity conflict"); } }
            state.invoices.insert(invoice.id.clone(), invoice);
        } else {
            let refund = Refund { id: row[0].into(), invoice_id: row[1].into(), amount_minor: amount };
            if let Some(old) = state.refunds.get(&refund.id) { if old != &refund { bail!("refund identity conflict"); } }
            state.refunds.insert(refund.id.clone(), refund);
        }
        validate(&state)?;
        if PARTIAL_IMPORT_COMMIT { persist(store, &state)?; }
    }
    persist(store, &state)
}
fn run() -> Result<()> {
    let args: Vec<String> = env::args().collect();
    let command = args.get(1).context("command required")?;
    let store = Path::new(args.get(2).context("store required")?);
    let expected = if matches!(command.as_str(), "summary" | "audit") { 3 } else { 4 };
    if args.len() != expected { bail!("invalid argument count"); }
    match command.as_str() {
        "import" | "refunds" => import(command, store, Path::new(&args[3]))?,
        "summary" => {
            let state = load(store)?; let (mut jpy, mut usd) = (0i128, 0i128);
            for row in state.invoices.values() {
                let balance = i128::from(row.amount_minor) - refunded(&state, &row.id);
                if row.currency == "JPY" { jpy += balance; } else { usd += balance; }
            }
            println!("{{\"invoice_count\":{},\"totals\":{{\"JPY\":{},\"USD\":{}}}}}", state.invoices.len(), jpy, usd);
        }
        "audit" => {
            let state = load(store)?;
            let rows: Vec<_> = state.invoices.values().map(|row| {
                let refund = refunded(&state, &row.id) as i64;
                Audit { id: &row.id, customer: &row.customer, currency: &row.currency, amount_minor: row.amount_minor,
                    refunded_minor: refund, balance_minor: row.amount_minor - refund }
            }).collect(); println!("{}", serde_json::to_string(&rows)?);
        }
        "backup" => {
            let payload = serde_json::to_string(&load(store)?)?;
            let backup = Backup { version: 1, checksum: checksum(payload.as_bytes()), payload };
            fs::write(&args[3], serde_json::to_vec(&backup)?)?;
        }
        "restore" => {
            if store.exists() && fs::read_dir(store)?.next().is_some() { bail!("nonempty destination"); }
            let backup: Backup = serde_json::from_slice(&fs::read(&args[3])?)?;
            if backup.version != 1 || checksum(backup.payload.as_bytes()) != backup.checksum { bail!("corrupt backup"); }
            let state: State = serde_json::from_str(&backup.payload)?; validate(&state)?; persist(store, &state)?;
        }
        _ => bail!("unknown command"),
    }
    Ok(())
}
fn main() { if let Err(error) = run() { eprintln!("{error}"); std::process::exit(2); } }
