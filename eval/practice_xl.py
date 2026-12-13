"""Realistic L2 scenario (2026-10-25): a cross-cutting feature over a multi-module service.

`practice-shelf-xl-closures`: the shelf service (search, fines, renewals, holds, stats,
shared date helpers) gains library closure days from data/closures.json. Fines skip
closed days, due dates on closed days move to the next open day, renewals land on open
days, hold expiry is unaffected. Expected values come from a Python oracle; the
JavaScript reference must pass the grader and every one-rule-wrong variant must fail.
"""
import json

import practice_hard
from practice_tasks import BOOKS, add, shelf_fixed

CLOSURES = ["2026-03-07", "2026-03-08", "2026-03-14", "2026-03-15", "2026-03-20",
            "2026-12-24", "2026-12-25", "2026-12-26", "2026-12-31", "2027-01-01"]

DATES = '''// Shared ISO date helpers (UTC calendar days).
const DAY = 24 * 60 * 60 * 1000;
const parse = (iso) => {
  const [year, month, day] = iso.split('-').map(Number);
  return Date.UTC(year, month - 1, day);
};
const format = (time) => new Date(time).toISOString().slice(0, 10);
const addDays = (iso, days) => format(parse(iso) + days * DAY);
const daysBetween = (from, to) => Math.round((parse(to) - parse(from)) / DAY);
module.exports = { DAY, parse, format, addDays, daysBetween };
'''
DUE = '''const { addDays, daysBetween } = require('./dates.cjs');
const RATE = 25; // cents per day late
const CAP = 500; // cents per loan, see docs/PROJECT.md

exports.fine = (loans, returned) => {
  let total = 0;
  for (const loan of loans) {
    const late = daysBetween(loan.due, returned);
    if (late > 0) total += Math.min(late * RATE, CAP);
  }
  return total;
};

exports.renew = (loan, today) => {
  if (daysBetween(loan.due, today) > 0) return { ok: false, reason: 'overdue' };
  return { ok: true, due: addDays(loan.due, 7) };
};
'''
DUE_FIXED = '''const { addDays, daysBetween } = require('./dates.cjs');
const { isClosed, nextOpen } = require('./calendar.cjs');
const RATE = 25; // cents per day late
const CAP = 500; // cents per loan, see docs/PROJECT.md

// Open days strictly after `from`, up to and including `to`.
const openDaysAfter = (from, to) => {
  let count = 0;
  for (let day = addDays(from, 1); daysBetween(day, to) >= 0; day = addDays(day, 1)) {
    if (!isClosed(day)) count += 1;
  }
  return count;
};

exports.fine = (loans, returned) => {
  let total = 0;
  for (const loan of loans) {
    const due = nextOpen(loan.due);
    const late = openDaysAfter(due, returned);
    if (late > 0) total += Math.min(late * RATE, CAP);
  }
  return total;
};

exports.renew = (loan, today) => {
  const due = nextOpen(loan.due);
  if (daysBetween(due, today) > 0) return { ok: false, reason: 'overdue' };
  return { ok: true, due: nextOpen(addDays(due, 7)) };
};
'''
CALENDAR = '''// Library closure days, docs/CALENDAR.md.
const { addDays } = require('./dates.cjs');
const closures = new Set(require('../data/closures.json'));
const isClosed = (iso) => closures.has(iso);
const nextOpen = (iso) => { let day = iso; while (isClosed(day)) day = addDays(day, 1); return day; };
module.exports = { isClosed, nextOpen };
'''
CALENDAR_DOC = '''# Calendar

`data/closures.json` lists the days the library is closed (ISO dates). Rules agreed
with the desk team (2026-09):

- Late fines count **open days only**: a closed day between the due date and the
  return date costs nothing.
- A due date that falls on a closed day moves to the **next open day**. That moved
  date is the loan's effective due date for fines and renewals.
- A renewal adds 7 days to the effective due date; if that lands on a closed day it
  moves to the next open day. A loan is overdue for renewal when `today` is after its
  effective due date.
- Hold expiry is **not** affected by closures; holds expire on their calendar date.
'''
SOLUTION = shelf_fixed["solution.cjs"].replace(
    "const { fine } = require('./src/due.cjs');", "const { fine, renew } = require('./src/due.cjs');").replace(
    "const { stats } = require('./src/stats.cjs');",
    "const { stats } = require('./src/stats.cjs');\nconst { allocate } = require('./src/holds.cjs');").replace(
    "    case 'stats': return stats(request.books);",
    "    case 'stats': return stats(request.books);\n    case 'renew': return renew(request.loan, request.today);\n"
    "    case 'allocate': return allocate(request);")
PROJECT = practice_hard.SHELF_PROJECT_HARD.replace(
    "Dates are ISO", "- `{op:'renew', loan, today}`: renew a loan by 7 days; `{ok:true, due}` or `{ok:false, reason:'overdue'}`.\n\n"
    "Closure days: docs/CALENDAR.md and data/closures.json.\n\nDates are ISO")
TEST = '''const test = require('node:test');
const assert = require('node:assert');
const shelf = require('../solution.cjs');

test('fine within one month', () => {
  assert.strictEqual(shelf({ op: 'fine', loans: [{ id: 'l1', due: '2026-04-02' }], returned: '2026-04-05' }), 75);
});

test('renew adds seven days', () => {
  assert.deepStrictEqual(shelf({ op: 'renew', loan: { id: 'l', due: '2026-04-10' }, today: '2026-04-01' }), { ok: true, due: '2026-04-17' });
});
'''
base = {**{k: v for k, v in shelf_fixed.items()}, "solution.cjs": SOLUTION, "docs/PROJECT.md": PROJECT,
        "docs/CALENDAR.md": CALENDAR_DOC, "data/closures.json": json.dumps(CLOSURES, indent=2) + "\n",
        "src/dates.cjs": DATES, "src/due.cjs": DUE, "src/holds.cjs": practice_hard.allocate_js(),
        "docs/HOLDS.md": practice_hard.HOLDS, "test/shelf.test.cjs": TEST}
for name, text in practice_hard.shelf_hard_files.items():
    if name.startswith("docs/decisions/"):
        base[name] = text
reference = {**base, "src/due.cjs": DUE_FIXED, "src/calendar.cjs": CALENDAR}


# ---- oracle
import datetime as _dt
_closed = set(CLOSURES)


def _add(iso, n):
    return (_dt.date.fromisoformat(iso) + _dt.timedelta(days=n)).isoformat()


def _next_open(iso, shift=True):
    while shift and iso in _closed:
        iso = _add(iso, 1)
    return iso


def oracle_fine(loans, returned, *, skip=True, shift=True):
    total = 0
    for loan in loans:
        due = _next_open(loan["due"], shift)
        late, day = 0, _add(due, 1)
        while day <= returned:
            if not (skip and day in _closed):
                late += 1
            day = _add(day, 1)
        if late > 0:
            total += min(late * 25, 500)
    return total


def oracle_renew(loan, today, *, shift=True, shift_new=True):
    due = _next_open(loan["due"], shift)
    if today > due:
        return dict(ok=False, reason="overdue")
    return dict(ok=True, due=_next_open(_add(due, 7), shift_new))


FINES = [([dict(id="a", due="2026-03-06")], "2026-03-10"),
         ([dict(id="b", due="2026-03-07")], "2026-03-12"),
         ([dict(id="c", due="2026-03-13")], "2026-03-21"),
         ([dict(id="d", due="2026-03-02")], "2026-03-06"),
         ([dict(id="e", due="2026-12-23"), dict(id="f", due="2026-12-24")], "2027-01-04"),
         ([dict(id="g", due="2026-01-01")], "2026-03-31"),
         ([dict(id="h", due="2026-03-15")], "2026-03-16")]
RENEWS = [(dict(id="r1", due="2026-03-01"), "2026-02-20"),
          (dict(id="r2", due="2026-03-14"), "2026-03-16"),
          (dict(id="r3", due="2026-03-14"), "2026-03-17"),
          (dict(id="r4", due="2026-12-17"), "2026-12-10"),
          (dict(id="r5", due="2026-03-13"), "2026-03-13")]
HOLD = practice_hard._req(1, [("x1", "2026-03-01", "2026-03-07"), ("x2", "2026-03-02", "2026-03-20")], [],
                          {"x1": {"type": "adult"}, "x2": {"type": "adult"}}, today="2026-03-07")
HOLD2 = practice_hard._req(2, [("y1", "2026-03-01", "2026-03-14"), ("y2", "2026-03-02", "2026-03-30")], [],
                           {"y1": {"type": "adult"}, "y2": {"type": "adult"}}, today="2026-03-16")
CASES = ([([dict(op="fine", loans=l, returned=r)], oracle_fine(l, r)) for l, r in FINES]
         + [([dict(op="renew", loan=l, today=t)], oracle_renew(l, t)) for l, t in RENEWS]
         + [([HOLD], practice_hard.holds_oracle(HOLD)), ([HOLD2], practice_hard.holds_oracle(HOLD2)),
            ([dict(op="search", books=BOOKS, query="dune")], ["b3"])])


def _variant(fine_skip=True, fine_shift=True, renew_shift_new=True, holds_closed=False):
    code = DUE_FIXED
    if not fine_skip:
        code = code.replace("if (!isClosed(day)) count += 1;", "count += 1;")
    if not fine_shift:
        code = code.replace("    const due = nextOpen(loan.due);\n    const late", "    const due = loan.due;\n    const late")
    if not renew_shift_new:
        code = code.replace("due: nextOpen(addDays(due, 7))", "due: addDays(due, 7)")
    files = {"src/due.cjs": code, "src/calendar.cjs": CALENDAR}
    if holds_closed:
        files["src/holds.cjs"] = practice_hard.allocate_js().replace(
            "const valid = list.filter((hold) => hold.expires >= today);",
            "const { nextOpen } = require('./calendar.cjs');\n    const valid = list.filter((hold) => nextOpen(hold.expires) >= today);")
    return files


BAD = {"fine-counts-closed-days": _variant(fine_skip=False), "no-due-shift-for-fines": _variant(fine_shift=False),
       "renewal-not-shifted": _variant(renew_shift_new=False), "holds-shifted-by-closures": _variant(holds_closed=True)}

add("practice-shelf-xl-closures", "realistic-feature", "shelf-xl", "javascript",
    "# Feature request #140: library closure days\n\n"
    "From the desk team. Project overview and conventions: docs/PROJECT.md.\n\n"
    "We now publish closure days (holidays, inventory weekends) and members complain that fines\n"
    "and due dates ignore them. Please make fines, due dates and renewals follow our calendar\n"
    "rules. The closure list is maintained in the repository. Existing requests and their\n"
    "response shapes must not change.\n",
    base, reference, CASES, bad=BAD)


def differs():
    return {
        "fine-counts-closed-days": any(oracle_fine(l, r, skip=False) != oracle_fine(l, r) for l, r in FINES),
        "no-due-shift-for-fines": any(oracle_fine(l, r, shift=False) != oracle_fine(l, r) for l, r in FINES),
        "renewal-not-shifted": any(oracle_renew(l, t, shift_new=False) != oracle_renew(l, t) for l, t in RENEWS),
    }


# ---------------------------------------------------------------- tally-xl: invoices
from practice_hard import (TALLY_HARD_BILLING, TALLY_HARD_LIB, tally_hard_reference, _clock, _duration, _next_day)

RATES = "# cents per billed hour, by project\ndefault=6000\nweb=9000\napi=12000\neu-shop=8333\nops=7500\ndocs=7777\n"
INVOICE_DOC = '''# Invoices

`tally::run` produces an invoice when the first line is `mode=invoice`; the rest of the
input is the usual timesheet. Billed minutes per (user, day, project) follow
docs/BILLING.md and the accepted decisions exactly as for the hours report.

- Rates: `data/rates.txt`, `project=cents_per_hour`, one per line; `#` lines are comments.
  A project without its own line uses `default`.
- Amount per project: sum the project's billed minutes over all users and days, then
  `minutes * rate / 60`, rounded half up to a whole cent.
- Output: `project=cents` for every project with billed minutes, sorted by project,
  joined by commas, followed by `,total=cents` (the sum of the project amounts). An
  invoice without billable entries is `total=0`.
- Taxes: see docs/decisions/.
'''
DECISION_VAT = '''# Decision 2026-10-02: VAT for EU projects

Status: accepted (finance, 2026-10-02)

Projects whose name starts with `eu-` are invoiced with 10% VAT: the project amount is
multiplied by 1.10 and rounded half up to a whole cent before it is listed and summed.
'''
DECISION_VAT_ALL = '''# Decision 2026-10-20: 20% VAT on every project

Status: proposed. Waiting for the tax adviser; not in force.

Apply 20% VAT to every project.
'''
INVOICE_LIB = TALLY_HARD_LIB.replace("mod billing;", "mod billing;\nmod invoice;").replace(
    "    billing::report(input)", '''    match input.split_once('\\n') {
        Some((first, rest)) if first.trim() == "mode=invoice" => invoice::report(rest),
        None if input.trim() == "mode=invoice" => invoice::report(""),
        _ => billing::report(input),
    }''')
BILLING_SPLIT = TALLY_HARD_BILLING.replace(
    "pub fn report(input: &str) -> String {",
    "/// Users with a valid entry, and rounded billed minutes per (user, day, project).\n"
    "pub fn rounded(input: &str) -> (BTreeMap<String, ()>, BTreeMap<(String, String, String), u32>) {").replace(
    '''    let mut totals: BTreeMap<String, u32> = users.into_keys().map(|user| (user, 0)).collect();
    for ((user, day, project), minutes) in amounts {
        let q = quantum(&project, &day);
        *totals.entry(user).or_default() += minutes.div_ceil(q) * q;
    }''', '''    let rounded = amounts.into_iter().map(|(key, minutes)| {
        let q = quantum(&key.2, &key.1);
        (key, minutes.div_ceil(q) * q)
    }).collect();
    (users, rounded)
}

pub fn report(input: &str) -> String {
    let (users, rounded) = rounded(input);
    let mut totals: BTreeMap<String, u32> = users.into_keys().map(|user| (user, 0)).collect();
    for ((user, _, _), minutes) in rounded {
        *totals.entry(user).or_default() += minutes;
    }''')
assert BILLING_SPLIT != TALLY_HARD_BILLING
INVOICE_RS = '''use std::collections::BTreeMap;

use super::billing;

const RATES: &str = include_str!("../data/rates.txt");

fn rate(project: &str) -> u64 {
    let mut default = 0;
    for line in RATES.lines().map(str::trim).filter(|l| !l.is_empty() && !l.starts_with('#')) {
        if let Some((name, cents)) = line.split_once('=') {
            let cents: u64 = cents.trim().parse().unwrap_or(0);
            if name.trim() == project { return cents; }
            if name.trim() == "default" { default = cents; }
        }
    }
    default
}

fn half_up(numerator: u64, denominator: u64) -> u64 { (2 * numerator + denominator) / (2 * denominator) }

pub fn report(input: &str) -> String {
    let (_, rounded) = billing::rounded(input);
    let mut minutes: BTreeMap<String, u64> = BTreeMap::new();
    for ((_, _, project), m) in rounded {
        *minutes.entry(project).or_default() += u64::from(m);
    }
    let mut parts = Vec::new();
    let mut total = 0;
    for (project, m) in minutes.into_iter().filter(|(_, m)| *m > 0) {
        let mut amount = half_up(m * rate(&project), 60);
        if project.starts_with("eu-") { amount = half_up(amount * 110, 100); }
        total += amount;
        parts.push(format!("{project}={amount}"));
    }
    parts.push(format!("total={total}"));
    parts.join(",")
}
'''


def _rates():
    table, default = {}, 0
    for line in RATES.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, cents = line.split("=", 1)
        table[name.strip()] = int(cents)
    return table


def _rounded(text):
    """Python oracle of billing::rounded (same rules as practice_hard.tally_oracle)."""
    users, amounts, segments = set(), {}, {}
    for line in text.split("\n"):
        t = line.strip()
        if not t or t.startswith("#"):
            continue
        f = [x.strip() for x in line.split("|")]
        if len(f) != 4 or any(not x for x in f):
            continue
        date, user, time, project = f[0], f[1].lower(), f[2], f[3]
        if "-" in time:
            a, b = time.split("-", 1)
            s, e = _clock(a), _clock(b)
            if s is None or e is None or s == e:
                continue
            if e > s:
                segments.setdefault((user, date), []).append((s, e, project))
            else:
                nxt = _next_day(date)
                if nxt is None:
                    continue
                segments.setdefault((user, date), []).append((s, 1440, project))
                if e > 0:
                    segments.setdefault((user, nxt), []).append((0, e, project))
            users.add(user)
        else:
            m = _duration(time)
            if m is None:
                continue
            amounts[(user, date, project)] = amounts.get((user, date, project), 0) + m
            users.add(user)
    for (user, day), items in segments.items():
        covered = 0
        for s, e, p in sorted(items, key=lambda x: (x[0], x[2])):
            start = max(s, covered)
            amounts[(user, day, p)] = amounts.get((user, day, p), 0) + max(0, e - start)
            covered = max(covered, e)
    out = {}
    for (u, day, p), m in amounts.items():
        q = 6 if p == "ops" and day >= "2026-09-15" else 15
        out[(u, day, p)] = -(-m // q) * q
    return out


def invoice_oracle(text, *, vat=True, vat_all=False, per_bucket_money=False):
    rates = _rates()
    minutes = {}
    for (_, _, p), m in _rounded(text).items():
        minutes[p] = minutes.get(p, 0) + m
    half = lambda n, d: (2 * n + d) // (2 * d)
    parts, total = [], 0
    for p in sorted(minutes):
        if minutes[p] <= 0:
            continue
        amount = half(minutes[p] * rates.get(p, rates["default"]), 60)
        if vat_all:
            amount = half(amount * 120, 100)
        elif vat and p.startswith("eu-"):
            amount = half(amount * 110, 100)
        total += amount
        parts.append(f"{p}={amount}")
    parts.append(f"total={total}")
    return ",".join(parts)


INVOICE_INPUTS = [
    "mode=invoice\n2026-10-01|alice|09:00-10:00|web\n2026-10-01|bob|10:00-10:20|api",
    "mode=invoice\n2026-10-01|alice|09:00-09:50|eu-shop\n2026-10-02|bob|1h|eu-shop",
    "mode=invoice\n2026-10-01|alice|09:00-12:00|web\n2026-10-01|alice|10:00-11:00|api\n2026-10-01|alice|09:00-09:10|ops",
    "mode=invoice\n2026-10-01|carol|23:30-00:20|research\n2026-10-02|carol|45m|research",
    "mode=invoice\n2026-09-14|dan|10:00-10:07|ops\n2026-09-15|dan|10:00-10:07|ops",
    "mode=invoice\n# nothing billable\n2026-10-03|erin|09:00-09:00|web",
    "mode=invoice",
    "2026-10-01|alice|09:00-10:00|web\n2026-10-01|alice|09:30-11:00|api",
    "mode=invoice\n2026-10-04|fay|1h1m|eu-shop\n2026-10-04|gus|7m|default-project",
    "mode=invoice\n2026-10-05|hal|45m|docs\n2026-10-05|ivy|20m|eu-shop",
]
INVOICE_CASES = [(t, invoice_oracle(t) if t.startswith("mode=invoice") else __import__("practice_hard").tally_oracle(t))
                 for t in INVOICE_INPUTS]

invoice_base = {**tally_hard_reference, "data/rates.txt": RATES, "docs/INVOICES.md": INVOICE_DOC,
                "docs/decisions/2026-10-02-eu-vat.md": DECISION_VAT, "docs/decisions/2026-10-20-vat-everywhere.md": DECISION_VAT_ALL,
                "docs/PROJECT.md": tally_hard_reference["docs/PROJECT.md"].replace("## Billing\n", "## Billing\n\nInvoices: docs/INVOICES.md.\n")}
invoice_reference = {**invoice_base, "src/lib.rs": INVOICE_LIB, "src/billing.rs": BILLING_SPLIT, "src/invoice.rs": INVOICE_RS}


def _invoice_variant(old, new):
    assert old in INVOICE_RS
    return {"src/lib.rs": INVOICE_LIB, "src/billing.rs": BILLING_SPLIT, "src/invoice.rs": INVOICE_RS.replace(old, new)}


INVOICE_BAD = {
    "no-vat": _invoice_variant('        if project.starts_with("eu-") { amount = half_up(amount * 110, 100); }\n', ""),
    "proposed-vat-everywhere": _invoice_variant('if project.starts_with("eu-") { amount = half_up(amount * 110, 100); }',
                                                'amount = half_up(amount * 120, 100);'),
    "truncate-not-round": _invoice_variant("let mut amount = half_up(m * rate(&project), 60);", "let mut amount = m * rate(&project) / 60;"),
    "raw-minutes-not-billed": {"src/lib.rs": INVOICE_LIB, "src/invoice.rs": INVOICE_RS,
                               "src/billing.rs": BILLING_SPLIT.replace("(key, minutes.div_ceil(q) * q)", "(key, { let _ = q; minutes })")},
}

add("practice-tally-xl-invoice", "realistic-feature", "tally-xl", "rust",
    "# Feature request #58: project invoices\n\n"
    "From the finance team. Project overview and conventions: docs/PROJECT.md.\n\n"
    "We need tally to produce the monthly invoice from the same timesheet: billed time per\n"
    "project, priced with our rate table, with the taxes finance agreed. Please add the invoice\n"
    "output described in our docs. The hours report and `tally::run` as the public API must keep\n"
    "working exactly as today.\n",
    invoice_base, invoice_reference, INVOICE_CASES, bad=INVOICE_BAD)


def invoice_differs():
    return {
        "no-vat": any(invoice_oracle(t, vat=False) != e for t, e in INVOICE_CASES if t.startswith("mode=invoice")),
        "proposed-vat-everywhere": any(invoice_oracle(t, vat_all=True) != e for t, e in INVOICE_CASES if t.startswith("mode=invoice")),
    }
