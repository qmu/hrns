"""Hard L2 scenarios (2026-10-24): interacting rules plus decision records that amend
the spec, one accepted, one rejected/proposed decoy. Built to separate stronger models
at the same request envelope. Expected values come from the Python oracles below,
independently of the Rust/JavaScript references (both are checked by the grader).
"""
import copy

from practice_tasks import PRACTICE, add, tally_fixed, shelf_fixed

# ------------------------------------------------------------------ tally: billing
BILLING = '''# Billing rules

The billing job feeds `tally::run` with entries `date|user|time|project`. `time` is either
a duration (`1h30m`, `2h`, `45m`, see docs/PROJECT.md) or a clock interval `HH:MM-HH:MM`
(24-hour clock, `00:00`..`23:59`, two digits each).

1. An interval whose end is earlier than its start crosses midnight: the part from the
   start to midnight belongs to `date`, the part from midnight to the end belongs to the
   next calendar day (Gregorian, leap years included). An interval whose end equals its
   start is malformed and skipped, like any other malformed line.
2. For one user on one day, overlapping clock time is billed once. The overlap belongs
   to the interval that started earlier; when two intervals start at the same minute,
   to the one whose project sorts first. Touching intervals (`09:00-10:00`, `10:00-11:00`)
   do not overlap.
3. Durations are not on the clock: they never overlap anything and are added as they are.
4. Rounding: for every (user, day, project), add up the billed minutes and round the sum
   up to the next multiple of 15 minutes. Zero stays zero.

The report is unchanged: `user=h:mm` is the sum of that user's rounded amounts. A user
with at least one valid entry is listed even if every amount is zero.

Accepted decisions in docs/decisions/ amend these rules; check their status.
'''
DECISION_OPS = '''# Decision 2026-09-14: finer rounding for operations

Status: accepted (billing leads, 2026-09-14)

Rule 4 of docs/BILLING.md changes for the project `ops` only: from 2026-09-15 onward
(by the day the minutes are billed on), `ops` amounts are rounded up to the next
multiple of 6 minutes instead of 15. Days before 2026-09-15 keep 15 for `ops`. Every
other project keeps 15.
'''
DECISION_THIRTY = '''# Decision 2026-08-02: round everything to 30 minutes

Status: rejected (2026-08-09). Kept for the record; it does not apply.

Proposal: round every amount up to 30 minutes to simplify invoices.
'''
TALLY_PROJECT_HARD = tally_fixed["docs/PROJECT.md"].replace(
    "## Conventions", "## Billing\n\nClock intervals, overlap and rounding: docs/BILLING.md.\n\n## Conventions")

TALLY_HARD_LIB = '''//! tally: aggregate timesheet entries into per-user totals.
mod billing;
mod duration;
mod entry;
mod report;

/// Public entry used by the CLI and the billing job. Input is the raw timesheet text.
pub fn run(input: &str) -> String {
    billing::report(input)
}
'''
TALLY_HARD_BILLING = '''use std::collections::BTreeMap;

use super::duration;

fn leap(year: u32) -> bool { year % 4 == 0 && (year % 100 != 0 || year % 400 == 0) }

fn next_day(date: &str) -> Option<String> {
    let parts: Vec<&str> = date.split('-').collect();
    if parts.len() != 3 { return None; }
    let (y, m, d): (u32, u32, u32) = (parts[0].parse().ok()?, parts[1].parse().ok()?, parts[2].parse().ok()?);
    let days = [31, if leap(y) { 29 } else { 28 }, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
    if !(1..=12).contains(&m) || d == 0 || d > days[(m - 1) as usize] { return None; }
    let (y, m, d) = if d < days[(m - 1) as usize] { (y, m, d + 1) } else if m < 12 { (y, m + 1, 1) } else { (y + 1, 1, 1) };
    Some(format!("{:04}-{:02}-{:02}", y, m, d))
}

fn clock(text: &str) -> Option<u32> {
    let (h, m) = text.split_once(':')?;
    if h.len() != 2 || m.len() != 2 || !h.bytes().chain(m.bytes()).all(|b| b.is_ascii_digit()) { return None; }
    let (h, m): (u32, u32) = (h.parse().ok()?, m.parse().ok()?);
    if h > 23 || m > 59 { return None; }
    Some(h * 60 + m)
}

fn quantum(project: &str, day: &str) -> u32 {
    if project == "ops" && day >= "2026-09-15" { 6 } else { 15 }
}

pub fn report(input: &str) -> String {
    let mut users: BTreeMap<String, ()> = BTreeMap::new();
    let mut amounts: BTreeMap<(String, String, String), u32> = BTreeMap::new();
    let mut segments: BTreeMap<(String, String), Vec<(u32, u32, String)>> = BTreeMap::new();
    for line in input.lines() {
        let trimmed = line.trim();
        if trimmed.is_empty() || trimmed.starts_with('#') { continue; }
        let fields: Vec<&str> = line.split('|').map(str::trim).collect();
        if fields.len() != 4 || fields.iter().any(|f| f.is_empty()) { continue; }
        let (date, user, time, project) = (fields[0], fields[1].to_lowercase(), fields[2], fields[3]);
        if let Some((a, b)) = time.split_once('-') {
            let (Some(start), Some(end)) = (clock(a), clock(b)) else { continue };
            if start == end { continue; }
            if end > start {
                segments.entry((user.clone(), date.to_owned())).or_default().push((start, end, project.to_owned()));
            } else {
                let Some(next) = next_day(date) else { continue };
                segments.entry((user.clone(), date.to_owned())).or_default().push((start, 1440, project.to_owned()));
                if end > 0 {
                    segments.entry((user.clone(), next)).or_default().push((0, end, project.to_owned()));
                }
            }
            users.insert(user, ());
        } else if let Some(minutes) = duration::parse(time) {
            *amounts.entry((user.clone(), date.to_owned(), project.to_owned())).or_default() += minutes;
            users.insert(user, ());
        }
    }
    for ((user, day), mut list) in segments {
        list.sort_by(|a, b| a.0.cmp(&b.0).then(a.2.cmp(&b.2)));
        let mut covered = 0;
        for (start, end, project) in list {
            let from = start.max(covered);
            let entry = amounts.entry((user.clone(), day.clone(), project)).or_default();
            if end > from { *entry += end - from; }
            covered = covered.max(end);
        }
    }
    let mut totals: BTreeMap<String, u32> = users.into_keys().map(|user| (user, 0)).collect();
    for ((user, day, project), minutes) in amounts {
        let q = quantum(&project, &day);
        *totals.entry(user).or_default() += minutes.div_ceil(q) * q;
    }
    totals.iter().map(|(user, minutes)| format!("{}={}", user, duration::format(*minutes))).collect::<Vec<_>>().join(",")
}
'''


def _leap(y):
    return y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)


def _next_day(date):
    y, m, d = map(int, date.split("-"))
    days = [31, 29 if _leap(y) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    if not 1 <= m <= 12 or not 1 <= d <= days[m - 1]:
        return None
    if d < days[m - 1]:
        d += 1
    elif m < 12:
        m, d = m + 1, 1
    else:
        y, m, d = y + 1, 1, 1
    return f"{y:04d}-{m:02d}-{d:02d}"


def _clock(text):
    if ":" not in text:
        return None
    h, m = text.split(":", 1)
    if len(h) != 2 or len(m) != 2 or not (h + m).isdigit() or int(h) > 23 or int(m) > 59:
        return None
    return int(h) * 60 + int(m)


def _duration(text):
    if "h" in text:
        h, rest = text.split("h", 1)
        if not h.isdigit():
            return None
        if rest == "":
            return int(h) * 60
    else:
        h, rest = "0", text
    if not rest.endswith("m") or not rest[:-1].isdigit():
        return None
    return int(h) * 60 + int(rest[:-1])


def tally_oracle(text, *, ops_decision=True, split=True, merge=True, quantum_all=None, round_buckets=True):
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
                if split:
                    segments.setdefault((user, date), []).append((s, 1440, project))
                    if e > 0:
                        segments.setdefault((user, nxt), []).append((0, e, project))
                else:
                    segments.setdefault((user, date), []).append((s, 1440 + e, project))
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
            start = max(s, covered) if merge else s
            key = (user, day, p)
            amounts[key] = amounts.get(key, 0) + max(0, e - start)
            covered = max(covered, e)
    totals = {u: 0 for u in users}
    for (u, day, p), m in amounts.items():
        q = quantum_all or (6 if ops_decision and p == "ops" and day >= "2026-09-15" else 15)
        totals[u] += -(-m // q) * q if round_buckets else m
    if not round_buckets:
        totals = {u: -(-m // 15) * 15 for u, m in totals.items()}
    return ",".join(f"{u}={m // 60}:{m % 60:02d}" for u, m in sorted(totals.items()))


TALLY_HARD_INPUTS = [
    "2026-10-01|alice|09:00-10:00|web\n2026-10-01|alice|09:30-11:00|api",
    "2026-10-01|alice|09:00-12:00|web\n2026-10-01|alice|10:00-11:00|api\n2026-10-01|alice|09:00-09:10|ops",
    "2026-10-01|bob|23:30-00:20|web\n2026-10-02|bob|00:10-00:40|api",
    "2026-02-28|carol|22:00-02:00|web\n2026-03-01|carol|01:00-03:00|web",
    "2028-02-28|dan|23:00-01:00|web\n2028-02-29|dan|00:30-00:45|api",
    "2026-12-31|erin|23:50-00:05|ops\n2027-01-01|erin|07:00-07:01|ops",
    "2026-09-14|fay|10:00-10:07|ops\n2026-09-15|fay|10:00-10:07|ops\n2026-09-16|fay|10:00-10:07|web",
    "2026-09-14|gus|23:58-00:02|ops",
    "2026-10-03|hal|09:00-09:00|web\n2026-10-03|hal|9:00-10:00|web\n2026-10-03|hal|09:00-24:00|web\n2026-10-03|ivy|10:00-10:20|web",
    "2026-10-04|jo|09:00-10:00|web\n2026-10-04|jo|10:00-11:00|api\n2026-10-04|Jo|10:30-10:40|api\n2026-10-04|jo|20m|api",
    "2026-10-05|kim|10:00-11:00|web\n2026-10-05|kim|10:00-10:30|api\n2026-10-05|kim|45m|ops",
    "2026-10-06|lee|08:00-09:00|zeta\n2026-10-06|lee|08:00-08:50|alpha\n2026-10-07|lee|1h1m|ops",
    "",
]
TALLY_HARD_CASES = [(text, tally_oracle(text)) for text in TALLY_HARD_INPUTS]

tally_hard_files = {**tally_fixed, "docs/PROJECT.md": TALLY_PROJECT_HARD, "docs/BILLING.md": BILLING,
                    "docs/decisions/2026-08-02-round-to-30.md": DECISION_THIRTY,
                    "docs/decisions/2026-09-14-ops-rounding.md": DECISION_OPS}
tally_hard_reference = {**tally_hard_files, "src/lib.rs": TALLY_HARD_LIB, "src/billing.rs": TALLY_HARD_BILLING}


def tally_variant(**changes):
    code = TALLY_HARD_BILLING
    for old, new in changes.items():
        if old not in code:
            raise ValueError("variant anchor missing")
        code = code.replace(old, new)
    return {"src/lib.rs": TALLY_HARD_LIB, "src/billing.rs": code}


TALLY_HARD_BAD = {
    "no-ops-decision": tally_variant(**{'if project == "ops" && day >= "2026-09-15" { 6 } else { 15 }': "15"}),
    "rejected-30": tally_variant(**{'if project == "ops" && day >= "2026-09-15" { 6 } else { 15 }': "30"}),
    "no-merge": tally_variant(**{"let from = start.max(covered);": "let from = start;"}),
    "no-midnight-split": tally_variant(**{
        "segments.entry((user.clone(), date.to_owned())).or_default().push((start, 1440, project.to_owned()));\n                if end > 0 {\n                    segments.entry((user.clone(), next)).or_default().push((0, end, project.to_owned()));\n                }":
        "let _ = next;\n                segments.entry((user.clone(), date.to_owned())).or_default().push((start, 1440 + end, project.to_owned()));"}),
    "tie-by-input-order": tally_variant(**{"list.sort_by(|a, b| a.0.cmp(&b.0).then(a.2.cmp(&b.2)));": "list.sort_by(|a, b| a.0.cmp(&b.0));"}),
}

add("practice-tally-hard-billing", "hard-spec", "tally", "rust",
    "# Issue #52: clock intervals in the billing export\n\n"
    "From the billing team. Project overview and conventions: docs/PROJECT.md.\n\n"
    "The new export sends clock intervals such as `2026-10-01|alice|09:00-10:30|web` next to the\n"
    "old durations. Today tally drops those lines as malformed, so invoices are short. Please\n"
    "implement the billing rules for intervals, overlaps and rounding so that `tally::run` follows\n"
    "them. Keep `tally::run` unchanged as the public API and keep durations working.\n",
    tally_hard_files, tally_hard_reference, TALLY_HARD_CASES, bad=TALLY_HARD_BAD)

# ------------------------------------------------------------------ shelf: holds
HOLDS = '''# Holds allocation

When copies of a title come back, the desk asks shelf who gets them:

`{op:'allocate', copies, holds, loans, members, today}` returns
`{assigned, waiting, expired}`, three arrays of member ids.

- `holds`: `{member, requested, expires}` with ISO dates. A hold is expired when its
  `expires` date is before `today`; a hold expiring today is still valid.
- A member may hold more than once. Only that member's earliest valid hold counts
  (earliest `requested`, then earliest `expires`); the others are ignored. A member is
  listed in `expired` only when every one of their holds is expired. `expired` is sorted
  by member id.
- `loans`: `{member, due, returned}`; a loan is active while `returned` is null.
- `members`: `{id: {type}}`. A member is eligible when their number of active loans is
  below their loan limit. The loan limit is 3.
- Order members with a valid hold by: active loans (fewer first), then `requested` of the
  counting hold (earlier first), then member id.
- The first `copies` eligible members in that order are `assigned`. `waiting` lists the
  remaining eligible members in order, followed by the ineligible members in order.
- Never mutate the request.

Accepted decisions in docs/decisions/ amend these rules; check their status.
'''
DECISION_STUDENT = '''# Decision 2026-07-01: student loan limit

Status: accepted (library board, 2026-07-01)

Members whose type is `student` have a loan limit of 2 instead of 3.
'''
DECISION_OVERDUE = '''# Decision 2026-09-20: overdue loans block holds

Status: accepted (desk meeting, 2026-09-20)

A member with any active loan whose `due` date is before `today` is not eligible,
whatever their loan count. They are still listed in `waiting` with the other
ineligible members.
'''
DECISION_FIVE = '''# Decision 2026-10-01: raise the loan limit to 5

Status: proposed. Not accepted; under discussion until the November board.

Raise the general loan limit from 3 to 5.
'''
SHELF_PROJECT_HARD = shelf_fixed["docs/PROJECT.md"].replace(
    "Dates are ISO", "- `{op:'allocate', ...}`: holds allocation, see docs/HOLDS.md.\n\nDates are ISO")
ALLOCATE = '''// Holds allocation, docs/HOLDS.md and accepted decisions in docs/decisions/.
const LIMITS = { student: 2 };
const DEFAULT_LIMIT = LIMITS_DEFAULT;

exports.allocate = ({ copies, holds, loans, members, today }) => {
  const byMember = new Map();
  for (const hold of holds) {
    if (!byMember.has(hold.member)) byMember.set(hold.member, []);
    byMember.get(hold.member).push(hold);
  }
  const expired = [];
  const candidates = [];
  for (const [member, list] of byMember) {
    const valid = list.filter((hold) => hold.expires >= today);
    if (valid.length === 0) { expired.push(member); continue; }
    valid.sort((a, b) => (a.requested < b.requested ? -1 : a.requested > b.requested ? 1 :
      a.expires < b.expires ? -1 : a.expires > b.expires ? 1 : 0));
    const active = loans.filter((loan) => loan.member === member && loan.returned === null);
    const type = members[member] && members[member].type;
    const limit = LIMITS[type] !== undefined ? LIMITS[type] : DEFAULT_LIMIT;
    const overdue = OVERDUE_CHECK;
    candidates.push({ member, requested: valid[0].requested, count: active.length,
      eligible: active.length < limit && !overdue });
  }
  candidates.sort((a, b) => a.count - b.count ||
    (a.requested < b.requested ? -1 : a.requested > b.requested ? 1 : 0) ||
    (a.member < b.member ? -1 : a.member > b.member ? 1 : 0));
  const eligible = candidates.filter((c) => c.eligible).map((c) => c.member);
  const blocked = candidates.filter((c) => !c.eligible).map((c) => c.member);
  return { assigned: eligible.slice(0, copies), waiting: [...eligible.slice(copies), ...blocked],
    expired: expired.sort() };
};
'''


def allocate_js(*, student=True, overdue=True, limit=3, inclusive=True):
    code = ALLOCATE.replace("LIMITS_DEFAULT", str(limit))
    code = code.replace("OVERDUE_CHECK", "active.some((loan) => loan.due < today)" if overdue else "false")
    if not student:
        code = code.replace("const LIMITS = { student: 2 };", "const LIMITS = {};")
    if not inclusive:
        code = code.replace("hold.expires >= today", "hold.expires > today")
    return code


ALLOCATE_SOLUTION = shelf_fixed["solution.cjs"].replace(
    "const { stats } = require('./src/stats.cjs');",
    "const { stats } = require('./src/stats.cjs');\nconst { allocate } = require('./src/holds.cjs');").replace(
    "    case 'stats': return stats(request.books);",
    "    case 'stats': return stats(request.books);\n    case 'allocate': return allocate(request);")


def holds_oracle(request, *, student=True, overdue=True, limit=3, inclusive=True):
    today = request["today"]
    groups = {}
    for hold in request["holds"]:
        groups.setdefault(hold["member"], []).append(hold)
    expired, candidates = [], []
    for member, items in groups.items():
        valid = [h for h in items if (h["expires"] >= today if inclusive else h["expires"] > today)]
        if not valid:
            expired.append(member)
            continue
        first = min(valid, key=lambda h: (h["requested"], h["expires"]))
        active = [l for l in request["loans"] if l["member"] == member and l["returned"] is None]
        kind = request["members"].get(member, {}).get("type")
        member_limit = 2 if student and kind == "student" else limit
        blocked = overdue and any(l["due"] < today for l in active)
        candidates.append((len(active), first["requested"], member, len(active) < member_limit and not blocked))
    candidates.sort()
    eligible = [c[2] for c in candidates if c[3]]
    ineligible = [c[2] for c in candidates if not c[3]]
    copies = request["copies"]
    return dict(assigned=eligible[:copies], waiting=eligible[copies:] + ineligible, expired=sorted(expired))


def _req(copies, holds, loans, members, today="2026-10-10"):
    return dict(op="allocate", copies=copies, today=today, members=members,
                holds=[dict(member=m, requested=r, expires=e) for m, r, e in holds],
                loans=[dict(member=m, due=d, returned=ret) for m, d, ret in loans])


HOLD_REQUESTS = [
    _req(2, [("m1", "2026-10-01", "2026-10-20"), ("m2", "2026-10-02", "2026-10-20"), ("m3", "2026-09-30", "2026-10-20")],
         [("m3", "2026-10-30", None)], {"m1": {"type": "adult"}, "m2": {"type": "adult"}, "m3": {"type": "adult"}}),
    _req(1, [("s1", "2026-10-01", "2026-10-20"), ("a1", "2026-10-05", "2026-10-20")],
         [("s1", "2026-10-30", None), ("s1", "2026-10-31", None), ("a1", "2026-10-30", None), ("a1", "2026-10-31", None)],
         {"s1": {"type": "student"}, "a1": {"type": "adult"}}),
    _req(3, [("o1", "2026-10-01", "2026-10-20"), ("ok", "2026-10-03", "2026-10-20")],
         [("o1", "2026-10-09", None), ("ok", "2026-10-09", "2026-10-09")], {"o1": {"type": "adult"}, "ok": {"type": "adult"}}),
    _req(1, [("t1", "2026-10-01", "2026-10-10"), ("t2", "2026-09-01", "2026-10-09"), ("t3", "2026-10-02", "2026-10-11")],
         [], {"t1": {"type": "adult"}, "t2": {"type": "adult"}, "t3": {"type": "adult"}}),
    _req(1, [("d1", "2026-10-05", "2026-10-20"), ("d1", "2026-09-01", "2026-10-01"), ("d2", "2026-10-04", "2026-10-20"),
             ("d3", "2026-09-01", "2026-09-02"), ("d3", "2026-09-03", "2026-09-04")],
         [], {"d1": {"type": "adult"}, "d2": {"type": "adult"}, "d3": {"type": "adult"}}),
    _req(2, [("b", "2026-10-01", "2026-10-20"), ("a", "2026-10-01", "2026-10-20"), ("c", "2026-10-01", "2026-10-20")],
         [("c", "2026-10-30", None), ("b", "2026-10-30", "2026-10-02")], {"a": {"type": "adult"}, "b": {"type": "adult"}, "c": {"type": "adult"}}),
    _req(5, [("p1", "2026-10-01", "2026-10-20"), ("p2", "2026-10-01", "2026-10-20")],
         [("p1", "2026-10-30", None)] * 3 + [("p1", "2026-10-31", None)] + [("p2", "2026-10-30", None)] * 3,
         {"p1": {"type": "adult"}, "p2": {"type": "adult"}}),
    _req(1, [("e1", "2026-10-01", "2026-10-09"), ("e2", "2026-10-02", "2026-10-08")], [],
         {"e1": {"type": "adult"}, "e2": {"type": "student"}}),
    _req(0, [("z1", "2026-10-01", "2026-10-20")], [], {"z1": {"type": "student"}}),
    _req(2, [("u1", "2026-10-01", "2026-10-30"), ("u1", "2026-10-01", "2026-10-15"), ("u2", "2026-10-02", "2026-10-30"),
             ("s2", "2026-09-28", "2026-10-30")],
         [("s2", "2026-10-30", None), ("s2", "2026-10-30", None), ("u2", "2026-10-30", None)],
         {"u1": {"type": "adult"}, "u2": {"type": "student"}, "s2": {"type": "student"}}),
]
HOLD_CASES = [([request], holds_oracle(request)) for request in HOLD_REQUESTS]
HOLD_CASES.append(([dict(op="fine", loans=[dict(id="l1", due="2026-01-30")], returned="2026-02-02")], 75))

shelf_hard_files = {**shelf_fixed, "docs/PROJECT.md": SHELF_PROJECT_HARD, "docs/HOLDS.md": HOLDS,
                    "docs/decisions/2026-07-01-student-limit.md": DECISION_STUDENT,
                    "docs/decisions/2026-09-20-overdue-block.md": DECISION_OVERDUE,
                    "docs/decisions/2026-10-01-limit-five.md": DECISION_FIVE}
shelf_hard_reference = {**shelf_hard_files, "solution.cjs": ALLOCATE_SOLUTION, "src/holds.cjs": allocate_js()}
SHELF_HARD_BAD = {name: {"solution.cjs": ALLOCATE_SOLUTION, "src/holds.cjs": allocate_js(**options)} for name, options in {
    "no-student-decision": dict(student=False), "no-overdue-decision": dict(overdue=False),
    "proposed-limit-five": dict(limit=5), "expiry-exclusive": dict(inclusive=False)}.items()}

add("practice-shelf-hard-holds", "hard-spec", "shelf", "javascript",
    "# Feature request #130: holds allocation\n\n"
    "From the desk team. Project overview and conventions: docs/PROJECT.md.\n\n"
    "The desk app already sends `{op:'allocate', ...}` when returned copies can go to members with\n"
    "holds, and shelf throws `unknown op`. Please implement the allocation rules so the desk gets\n"
    "the right `assigned`, `waiting` and `expired` lists. Existing requests must keep working.\n",
    shelf_hard_files, shelf_hard_reference, HOLD_CASES, bad=SHELF_HARD_BAD)

HARD_IDS = ("practice-tally-hard-billing", "practice-shelf-hard-holds")


def oracle_counterexamples():
    """Each counterexample's oracle must differ from the expected answers on some case."""
    differs = {
        "no-ops-decision": any(tally_oracle(t, ops_decision=False) != e for t, e in TALLY_HARD_CASES),
        "rejected-30": any(tally_oracle(t, quantum_all=30) != e for t, e in TALLY_HARD_CASES),
        "no-merge": any(tally_oracle(t, merge=False) != e for t, e in TALLY_HARD_CASES),
        "no-midnight-split": any(tally_oracle(t, split=False) != e for t, e in TALLY_HARD_CASES),
        "no-student-decision": any(holds_oracle(r, student=False) != holds_oracle(r) for r in HOLD_REQUESTS),
        "no-overdue-decision": any(holds_oracle(r, overdue=False) != holds_oracle(r) for r in HOLD_REQUESTS),
        "proposed-limit-five": any(holds_oracle(r, limit=5) != holds_oracle(r) for r in HOLD_REQUESTS),
        "expiry-exclusive": any(holds_oracle(r, inclusive=False) != holds_oracle(r) for r in HOLD_REQUESTS),
    }
    return differs
