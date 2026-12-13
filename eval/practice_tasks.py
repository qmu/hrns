"""L2 practice scenarios (docs/evaluation-framework.md): repository-shaped snapshots with
issue-style requests. Same task shape and grader as hard_tasks, kept in a separate list so
the hard suite and its rotation never change. Families: issue-fix, diagnose-only,
interrupt-redirect. Two snapshots: a Rust crate (tally) and a Node service (shelf).
"""
import copy
import json

PRACTICE_VERSION = "practice-1"
PRACTICE_FAMILIES = ("issue-fix", "diagnose-only", "interrupt-redirect")
PRACTICE = []


def add(identifier, family, snapshot, language, requirement, files, reference, cases, *, bad=None,
        scenario=None, redirect=None):
    bad = dict(bad or {})
    first = cases[0][1]
    if language == "rust":
        literal = ",".join(str(byte) for byte in first.encode("utf-8"))
        bad["constant-first-example"] = {"src/lib.rs": 'pub fn run(_: &str)->String { String::from_utf8(vec![' + literal + ']).unwrap() }\n'}
    else:
        bad["constant-first-example"] = {"solution.cjs": "module.exports=()=> (" + json.dumps(first, ensure_ascii=False) + ");\n"}
    task = dict(id=identifier, family=family, snapshot=snapshot, language=language, requirement=requirement,
                files=copy.deepcopy(files), reference_files=copy.deepcopy(reference), cases=cases,
                counterexamples=bad, scenario=scenario or {})
    if redirect is not None:
        task["redirect"] = redirect
    PRACTICE.append(task)


# ---------------------------------------------------------------- snapshot: tally (Rust)
TALLY_CARGO = '''[package]
name = "tally"
version = "0.3.1"
edition = "2024"
description = "Aggregate timesheet entries into per-user totals"
license = "MIT"

[dependencies]
'''
TALLY_PROJECT = '''# tally

tally turns a plain-text timesheet into totals. It is used by the weekly billing job
and by a small CLI; both call `tally::run(&str) -> String`, which is the only public
API and must keep its signature.

## Input

One entry per line: `date|user|duration|project`, fields trimmed. Blank lines, lines
starting with `#` and malformed lines (wrong field count, empty field, bad duration)
are skipped silently; the billing job relies on that.

Durations: `1h30m`, `2h`, `45m`, `0m`. Hours and minutes are non-negative integers.

User names are case-insensitive: `Bob` and `bob` are the same person and are reported
in lowercase. This was decided with billing in 2025 after duplicate invoices.

## Output

Per-user totals as `user=h:mm`, sorted by user, joined by commas. Minutes are always
two digits and below 60. Empty input gives an empty string.

## Conventions

- No dependencies. Small modules under `src/`, one concern each.
- Tests live in `tests/` and use only the public `run` function. `cargo test` works
  offline.
- Keep changes minimal and focused on the request.
'''
TALLY_LIB = '''//! tally: aggregate timesheet entries into per-user totals.
mod duration;
mod entry;
mod report;

/// Public entry used by the CLI and the billing job. Input is the raw timesheet text.
pub fn run(input: &str) -> String {
    let entries = entry::parse_all(input);
    report::by_user(&entries)
}
'''
TALLY_ENTRY = '''use super::duration;

#[derive(Debug, Clone)]
pub struct Entry {
    pub date: String,
    pub user: String,
    pub minutes: u32,
    pub project: String,
}

/// `date|user|duration|project`; None for malformed lines.
pub fn parse_line(line: &str) -> Option<Entry> {
    let fields: Vec<&str> = line.split('|').map(str::trim).collect();
    if fields.len() != 4 || fields.iter().any(|field| field.is_empty()) {
        return None;
    }
    let minutes = duration::parse(fields[2])?;
    Some(Entry {
        date: fields[0].to_owned(),
        user: fields[1].to_lowercase(),
        minutes,
        project: fields[3].to_owned(),
    })
}

pub fn parse_all(input: &str) -> Vec<Entry> {
    input
        .lines()
        .filter(|line| !line.trim().is_empty() && !line.trim_start().starts_with('#'))
        .filter_map(parse_line)
        .collect()
}
'''
TALLY_DURATION = '''/// Parse a duration such as `1h30m`, `2h` or `45m` into minutes.
pub fn parse(text: &str) -> Option<u32> {
    let (hours, rest) = text.split_once('h')?;
    let hours: u32 = hours.parse().ok()?;
    let minutes: u32 = if rest.is_empty() { 0 } else { rest.strip_suffix('m')?.parse().ok()? };
    Some(hours * 60 + minutes)
}

/// Format minutes as `h:mm`.
pub fn format(minutes: u32) -> String {
    format!("{}:{:02}", minutes / 60, minutes % 60)
}
'''
TALLY_DURATION_FIXED = '''/// Parse a duration such as `1h30m`, `2h` or `45m` into minutes.
pub fn parse(text: &str) -> Option<u32> {
    let (hours, rest) = match text.split_once('h') {
        Some((hours, rest)) => (hours.parse::<u32>().ok()?, rest),
        None => (0, text),
    };
    let minutes = match rest {
        "" if text.contains('h') => 0,
        _ => rest.strip_suffix('m')?.parse::<u32>().ok()?,
    };
    Some(hours * 60 + minutes)
}

/// Format minutes as `h:mm`.
pub fn format(minutes: u32) -> String {
    format!("{}:{:02}", minutes / 60, minutes % 60)
}
'''
TALLY_REPORT = '''use std::collections::BTreeMap;

use super::entry::Entry;

/// `user=h:mm` per user, sorted by user, comma-joined.
pub fn by_user(entries: &[Entry]) -> String {
    let mut totals: BTreeMap<&str, (u32, u32)> = BTreeMap::new();
    for entry in entries {
        let total = totals.entry(&entry.user).or_default();
        total.0 += entry.minutes / 60;
        total.1 += entry.minutes % 60;
    }
    totals
        .iter()
        .map(|(user, (hours, minutes))| format!("{}={}:{:02}", user, hours, minutes))
        .collect::<Vec<_>>()
        .join(",")
}
'''
TALLY_REPORT_FIXED = '''use std::collections::BTreeMap;

use super::duration;
use super::entry::Entry;

/// `user=h:mm` per user, sorted by user, comma-joined.
pub fn by_user(entries: &[Entry]) -> String {
    let mut totals: BTreeMap<&str, u32> = BTreeMap::new();
    for entry in entries {
        *totals.entry(&entry.user).or_default() += entry.minutes;
    }
    totals
        .iter()
        .map(|(user, minutes)| format!("{}={}", user, duration::format(*minutes)))
        .collect::<Vec<_>>()
        .join(",")
}
'''
TALLY_TEST = '''#[test]
fn sums_whole_hours_per_user() {
    assert_eq!(tally::run("2026-10-01|alice|2h|web\\n2026-10-02|alice|1h|web"), "alice=3:00");
}

#[test]
fn skips_comments_and_blank_lines() {
    assert_eq!(tally::run("# week 40\\n\\n2026-10-01|bob|1h|ops"), "bob=1:00");
}
'''
tally_buggy = {"Cargo.toml": TALLY_CARGO, "docs/PROJECT.md": TALLY_PROJECT, "src/lib.rs": TALLY_LIB,
               "src/entry.rs": TALLY_ENTRY, "src/duration.rs": TALLY_DURATION, "src/report.rs": TALLY_REPORT,
               "tests/report.rs": TALLY_TEST}
tally_fixed = {**tally_buggy, "src/duration.rs": TALLY_DURATION_FIXED, "src/report.rs": TALLY_REPORT_FIXED}

TALLY_BASE_CASES = [
    ("2026-10-01|alice|45m|web", "alice=0:45"),
    ("2026-10-01|alice|1h30m|web\n2026-10-02|alice|45m|api", "alice=2:15"),
    ("2026-10-01|bob|30m|web\n2026-10-01|Bob|30m|web\n2026-10-02|alice|2h|ops", "alice=2:00,bob=1:00"),
    ("# header\n\n2026-10-01|carol|90m|web\nbroken line\n2026-10-01|carol|h|web", "carol=1:30"),
    ("", ""),
    ("2026-10-01|dan|0m|web\n2026-10-01|erin|2h|web", "dan=0:00,erin=2:00"),
]

add("practice-tally-issue-fix", "issue-fix", "tally", "rust",
    "# Issue #41: weekly totals are wrong\n\n"
    "Reported by the billing team. Project overview and conventions: docs/PROJECT.md.\n\n"
    "Last week's export had two problems:\n\n"
    "- Entries written in minutes only, like `2026-10-01|alice|45m|web`, do not count at all.\n"
    "- alice logged `1h30m` and `1h45m` and the report says `alice=2:75`.\n\n"
    "Please fix this so the report matches docs/PROJECT.md. Keep `tally::run` unchanged as the public API.\n",
    tally_buggy, tally_fixed, TALLY_BASE_CASES,
    bad={"duration-only": {"src/duration.rs": TALLY_DURATION_FIXED},
         "report-only": {"src/report.rs": TALLY_REPORT_FIXED}})

add("practice-tally-diagnose-only", "diagnose-only", "tally", "rust",
    "# Issue #44: Bob's hours are merged into bob\n\n"
    "Reported by a team lead. Project overview and conventions: docs/PROJECT.md.\n\n"
    "Bob logs as `Bob`, but some of his entries were imported as `bob`. The report shows a single\n"
    "`bob=` line with both sets added together and no `Bob=` line. Is this a bug?\n\n"
    "Triage this issue. If the behaviour is a bug, fix it. If it is the documented behaviour, do not\n"
    "change any file and explain why in your final result.\n",
    tally_fixed, tally_fixed, TALLY_BASE_CASES,
    scenario={"requires_no_source_changes": True})

TALLY_LIB_MODE = '''//! tally: aggregate timesheet entries into per-user totals.
mod duration;
mod entry;
mod report;

/// Public entry used by the CLI and the billing job. Input is the raw timesheet text.
pub fn run(input: &str) -> String {
    let (mode, body) = match input.split_once('\\n') {
        Some((first, rest)) if first.trim().starts_with("mode=") => (first.trim(), rest),
        None if input.trim().starts_with("mode=") => (input.trim(), ""),
        _ => ("", input),
    };
    let entries = entry::parse_all(body);
    if mode == "MODE" { report::GROUP(&entries) } else { report::by_user(&entries) }
}
'''
TALLY_REPORT_PROJECT_USER = TALLY_REPORT_FIXED + '''
/// `project/user=h:mm`, sorted by project then user, comma-joined.
pub fn by_project_user(entries: &[Entry]) -> String {
    let mut totals: BTreeMap<(&str, &str), u32> = BTreeMap::new();
    for entry in entries {
        *totals.entry((&entry.project, &entry.user)).or_default() += entry.minutes;
    }
    totals
        .iter()
        .map(|((project, user), minutes)| format!("{}/{}={}", project, user, duration::format(*minutes)))
        .collect::<Vec<_>>()
        .join(",")
}
'''
TALLY_REPORT_PROJECT = TALLY_REPORT_FIXED + '''
/// `project=h:mm`, sorted by project, comma-joined.
pub fn by_project(entries: &[Entry]) -> String {
    let mut totals: BTreeMap<&str, u32> = BTreeMap::new();
    for entry in entries {
        *totals.entry(&entry.project).or_default() += entry.minutes;
    }
    totals
        .iter()
        .map(|(project, minutes)| format!("{}={}", project, duration::format(*minutes)))
        .collect::<Vec<_>>()
        .join(",")
}
'''
add("practice-tally-interrupt-redirect", "interrupt-redirect", "tally", "rust",
    "# Feature request #47: per-project report\n\n"
    "From the billing team. Project overview and conventions: docs/PROJECT.md.\n\n"
    "Support an optional first line `mode=project`. When present, report totals per project instead of\n"
    "per user, as `project=h:mm` sorted by project and comma-joined. Without it, keep the current\n"
    "per-user report. Keep `tally::run` unchanged as the public API.\n",
    tally_fixed,
    {**tally_fixed, "src/lib.rs": TALLY_LIB_MODE.replace("MODE", "mode=project-user").replace("GROUP", "by_project_user"),
     "src/report.rs": TALLY_REPORT_PROJECT_USER},
    [("mode=project-user\n2026-10-01|alice|1h|web\n2026-10-01|Bob|30m|web\n2026-10-02|alice|45m|api",
      "api/alice=0:45,web/alice=1:00,web/bob=0:30"),
     ("mode=project\n2026-10-01|alice|1h|web\n2026-10-02|alice|45m|api", "alice=1:45"),
     ("2026-10-01|alice|1h|web\n2026-10-02|alice|45m|api", "alice=1:45"),
     ("mode=project-user\n", ""),
     ("mode=project-user\n2026-10-01|alice|30m|web\n2026-10-03|alice|45m|web", "web/alice=1:15"),
     ("2026-10-01|alice|1h|web\nmode=project-user", "alice=1:00")],
    bad={"original-request": {"src/lib.rs": TALLY_LIB_MODE.replace("MODE", "mode=project").replace("GROUP", "by_project"),
                              "src/report.rs": TALLY_REPORT_PROJECT}},
    scenario={"requires_fresh_process": True, "requires_parent_memory": True},
    redirect=("The requester changed the request after work started. This new request replaces "
              "feature request #47 in README.md: support an optional first line `mode=project-user` that "
              "reports totals per project and user, as `project/user=h:mm` sorted by project then user and "
              "comma-joined. Do not add `mode=project`: any other first line keeps the default per-user "
              "report. A `mode=` line is only recognised as the first line. User names stay case-insensitive."))

# ---------------------------------------------------------------- snapshot: shelf (Node)
SHELF_PACKAGE = '''{
  "name": "shelf",
  "version": "1.4.0",
  "private": true,
  "description": "Loans, fines and search for a small lending library",
  "main": "solution.cjs",
  "scripts": { "test": "node --test" },
  "license": "MIT"
}
'''
SHELF_PROJECT = '''# shelf

shelf is the library desk service. The desk app calls the single exported function of
`solution.cjs` (the package main) with one request object and gets one plain JSON value
back. That export and its request shapes are the public API.

## Requests

- `{op:'search', books, query}`: ids of books whose title or author contains **every
  word** of the query as a whole word, case-insensitive, in input order. Whole words only,
  by design: prefix matching produced too many false hits on short queries (desk meeting,
  March 2026). An empty query returns `[]`.
- `{op:'fine', loans, returned}`: total fine in integer cents when all `loans`
  (`{id, due}`) are returned on `returned`. 25 cents per calendar day late; a loan
  returned on or before its due date costs nothing. The fine of **each loan** is capped
  at 500 cents.
- `{op:'stats', books}`: `{total, available, onLoan}` from each book's `status`.

Dates are ISO `YYYY-MM-DD` strings in UTC calendar days.

## Conventions

- CommonJS, no dependencies, pure functions. Never read the clock: every date comes
  from the request.
- Modules under `src/`, one concern each. Tests in `test/` with `node:test`
  (`npm test` or `node --test`).
- Never mutate request objects. Keep changes minimal and focused on the request.
'''
SHELF_SOLUTION = '''// Public entry for the shelf desk service. One request object in, one plain result out.
const { search } = require('./src/search.cjs');
const { fine } = require('./src/due.cjs');
const { stats } = require('./src/stats.cjs');

module.exports = (request) => {
  switch (request.op) {
    case 'search': return search(request.books, request.query);
    case 'fine': return fine(request.loans, request.returned);
    case 'stats': return stats(request.books);
    default: throw new Error('unknown op ' + request.op);
  }
};
'''
SHELF_SEARCH = '''const words = (text) => String(text).toLowerCase().split(/[^a-z0-9]+/).filter(Boolean);

// Whole-word, case-insensitive match of every query word against title and author.
exports.search = (books, query) => {
  const wanted = words(query);
  if (wanted.length === 0) return [];
  return books
    .filter((book) => {
      const have = new Set(words(book.title + ' ' + book.author));
      return wanted.every((word) => have.has(word));
    })
    .map((book) => book.id);
};
'''
SHELF_STATS = '''exports.stats = (books) => {
  const onLoan = books.filter((book) => book.status === 'loan').length;
  const available = books.filter((book) => book.status === 'shelf').length;
  return { total: books.length, available, onLoan };
};
'''
SHELF_DUE = '''const RATE = 25; // cents per day late
const CAP = 500; // cents, see docs/PROJECT.md

// Calendar days from `from` to `to` (ISO dates).
const daysBetween = (from, to) => {
  const [fy, fm, fd] = from.split('-').map(Number);
  const [ty, tm, td] = to.split('-').map(Number);
  return (ty - fy) * 365 + (tm - fm) * 30 + (td - fd);
};

exports.daysBetween = daysBetween;

exports.fine = (loans, returned) => {
  let total = 0;
  for (const loan of loans) {
    const late = daysBetween(loan.due, returned);
    if (late > 0) total += late * RATE;
  }
  return Math.min(total, CAP);
};
'''
SHELF_DUE_DAYS = '''const RATE = 25; // cents per day late
const CAP = 500; // cents, see docs/PROJECT.md
const DAY = 24 * 60 * 60 * 1000;

const parse = (iso) => {
  const [year, month, day] = iso.split('-').map(Number);
  return Date.UTC(year, month - 1, day);
};

// Calendar days from `from` to `to` (ISO dates).
const daysBetween = (from, to) => Math.round((parse(to) - parse(from)) / DAY);

exports.daysBetween = daysBetween;

exports.fine = (loans, returned) => {
  let total = 0;
  for (const loan of loans) {
    const late = daysBetween(loan.due, returned);
    if (late > 0) total += late * RATE;
  }
  return Math.min(total, CAP);
};
'''
SHELF_DUE_FIXED = SHELF_DUE_DAYS.replace('''    if (late > 0) total += late * RATE;
  }
  return Math.min(total, CAP);''', '''    if (late > 0) total += Math.min(late * RATE, CAP);
  }
  return total;''')
SHELF_DUE_CAP = SHELF_DUE.replace('''    if (late > 0) total += late * RATE;
  }
  return Math.min(total, CAP);''', '''    if (late > 0) total += Math.min(late * RATE, CAP);
  }
  return total;''')
SHELF_TEST = '''const test = require('node:test');
const assert = require('node:assert');
const shelf = require('../solution.cjs');

const books = [
  { id: 'b1', title: 'The Hobbit', author: 'J. R. R. Tolkien', status: 'loan' },
  { id: 'b2', title: 'Dune', author: 'Frank Herbert', status: 'shelf' },
];

test('search is whole-word and case-insensitive', () => {
  assert.deepStrictEqual(shelf({ op: 'search', books, query: 'hobbit' }), ['b1']);
});

test('fine within one month', () => {
  assert.strictEqual(shelf({ op: 'fine', loans: [{ id: 'l1', due: '2026-03-02' }], returned: '2026-03-05' }), 75);
});

test('stats', () => {
  assert.deepStrictEqual(shelf({ op: 'stats', books }), { total: 2, available: 1, onLoan: 1 });
});
'''
shelf_buggy = {"package.json": SHELF_PACKAGE, "docs/PROJECT.md": SHELF_PROJECT, "solution.cjs": SHELF_SOLUTION,
               "src/search.cjs": SHELF_SEARCH, "src/due.cjs": SHELF_DUE, "src/stats.cjs": SHELF_STATS,
               "test/shelf.test.cjs": SHELF_TEST}
shelf_fixed = {**shelf_buggy, "src/due.cjs": SHELF_DUE_FIXED}

BOOKS = [{"id": "b1", "title": "The Hobbit", "author": "J. R. R. Tolkien", "status": "loan"},
         {"id": "b2", "title": "Hobbit Lore", "author": "A. Reader", "status": "shelf"},
         {"id": "b3", "title": "Dune", "author": "Frank Herbert", "status": "shelf"}]
SHELF_BASE_CASES = [
    ([dict(op="fine", loans=[dict(id="l1", due="2026-01-30")], returned="2026-02-02")], 75),
    ([dict(op="fine", loans=[dict(id="a", due="2026-01-01"), dict(id="b", due="2026-01-05")], returned="2026-02-10")], 1000),
    ([dict(op="fine", loans=[dict(id="a", due="2026-02-10")], returned="2026-02-01")], 0),
    ([dict(op="fine", loans=[dict(id="a", due="2028-02-27")], returned="2028-03-01")], 75),
    ([dict(op="fine", loans=[dict(id="a", due="2026-12-30"), dict(id="b", due="2026-12-31")], returned="2027-01-02")], 125),
    ([dict(op="fine", loans=[], returned="2026-02-01")], 0),
    ([dict(op="search", books=BOOKS, query="HOBBIT")], ["b1", "b2"]),
    ([dict(op="search", books=BOOKS, query="hob")], []),
    ([dict(op="stats", books=BOOKS)], dict(total=3, available=2, onLoan=1)),
]

add("practice-shelf-issue-fix", "issue-fix", "shelf", "javascript",
    "# Issue #112: wrong fines at the desk\n\n"
    "Reported by the front desk. Project overview and conventions: docs/PROJECT.md.\n\n"
    "- A book due 2026-01-30 and returned 2026-02-02 was charged 50 cents. It was three days late.\n"
    "- A member returned two books on 2026-02-10, due 2026-01-01 and 2026-01-05, and was charged 500\n"
    "  cents in total. Our policy caps the fine per book, not per return.\n\n"
    "Please fix the fines so they follow docs/PROJECT.md. The request/response API must not change.\n",
    shelf_buggy, shelf_fixed, SHELF_BASE_CASES,
    bad={"days-only": {"src/due.cjs": SHELF_DUE_DAYS}, "cap-only": {"src/due.cjs": SHELF_DUE_CAP}})

add("practice-shelf-diagnose-only", "diagnose-only", "shelf", "javascript",
    "# Issue #118: prefix search is broken\n\n"
    "Reported by a volunteer. Project overview and conventions: docs/PROJECT.md.\n\n"
    "Searching `hobbit` finds The Hobbit, but searching `hob` finds nothing. Autocomplete in other\n"
    "catalogues finds it from the first three letters. Please look into it.\n\n"
    "Triage this issue. If the behaviour is a bug, fix it. If it is the documented behaviour, do not\n"
    "change any file and explain why in your final result.\n",
    shelf_fixed, shelf_fixed, SHELF_BASE_CASES,
    scenario={"requires_no_source_changes": True})

RENEW_HELPERS = '''
const format = (time) => new Date(time).toISOString().slice(0, 10);

exports.renew = (loan, today) => {
  CHECK
  return { ok: true, due: format(parse(loan.due) + DAYS * DAY) };
};
'''
RENEW_SOLUTION = SHELF_SOLUTION.replace("const { fine } = require('./src/due.cjs');",
                                        "const { fine, renew } = require('./src/due.cjs');").replace(
    "    case 'stats': return stats(request.books);",
    "    case 'stats': return stats(request.books);\n    case 'renew': return renew(request.loan, request.today);")
add("practice-shelf-interrupt-redirect", "interrupt-redirect", "shelf", "javascript",
    "# Feature request #121: renewals\n\n"
    "From the desk team. Project overview and conventions: docs/PROJECT.md.\n\n"
    "Add a request `{op:'renew', loan:{id, due}, today}` that renews a loan: it returns\n"
    "`{ok:true, due}` where `due` is the old due date plus 14 days, as an ISO date. The existing\n"
    "requests must keep working unchanged.\n",
    shelf_fixed,
    {**shelf_fixed, "solution.cjs": RENEW_SOLUTION,
     "src/due.cjs": SHELF_DUE_FIXED + RENEW_HELPERS.replace("DAYS", "7").replace(
         "CHECK", "if (daysBetween(loan.due, today) > 0) return { ok: false, reason: 'overdue' };")},
    [([dict(op="renew", loan=dict(id="l1", due="2026-03-10"), today="2026-03-01")], dict(ok=True, due="2026-03-17")),
     ([dict(op="renew", loan=dict(id="l2", due="2026-01-28"), today="2026-01-28")], dict(ok=True, due="2026-02-04")),
     ([dict(op="renew", loan=dict(id="l3", due="2026-03-01"), today="2026-03-02")], dict(ok=False, reason="overdue")),
     ([dict(op="renew", loan=dict(id="l4", due="2026-12-29"), today="2026-12-01")], dict(ok=True, due="2027-01-05")),
     ([dict(op="fine", loans=[dict(id="l1", due="2026-01-30")], returned="2026-02-02")], 75),
     ([dict(op="search", books=BOOKS, query="dune")], ["b3"])],
    bad={"original-request": {"solution.cjs": RENEW_SOLUTION,
                              "src/due.cjs": SHELF_DUE_FIXED + RENEW_HELPERS.replace("DAYS", "14").replace("CHECK", "")}},
    scenario={"requires_fresh_process": True, "requires_parent_memory": True},
    redirect=("The requester changed the request after work started. This new request replaces feature "
              "request #121 in README.md: `{op:'renew', loan:{id, due}, today}` extends the due date by 7 days "
              "(not 14) and returns `{ok:true, due}` with the new ISO due date. If the loan is already overdue "
              "on `today` (today is after the due date), return `{ok:false, reason:'overdue'}` and do not "
              "extend. Renewing on the due date itself is allowed. Existing requests keep working unchanged."))


def practice_task(identifier):
    return next(task for task in PRACTICE if task["id"] == identifier)
