"""Seed, independent worksheet oracle, and offline grading check for sprawl-fix."""

import csv
import io
import random
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
NAME = "sprawl-fix"
POLICIES = {
    "receiving": (0, 0, "dock-unassigned", "stock"),
    "picking": (0, 1, "zone-unassigned", "available"),
    "returns": (0, 2, "counter-unassigned", "restock"),
    "transfers": (0, 0, "route-unassigned", "usable"),
    "donations": (0, 3, "depot-unassigned", "distribution"),
    "consigning": (0, 1, "vendor-unassigned", "on_hand"),
    "invoicing": (1, 0, "account-unassigned", "receivable"),
    "purchasing": (1, 25, "supplier-unassigned", "payable"),
    "freight": (1, 10, "carrier-unassigned", "charge"),
    "rentals": (1, 50, "branch-unassigned", "balance"),
    "licensing": (1, 99, "reseller-unassigned", "renewal"),
    "subscriptions": (1, 5, "channel-unassigned", "collection"),
    "commissions": (2, 10, "team-unassigned", "commission"),
    "interest": (2, 20, "portfolio-unassigned", "interest_due"),
    "royalties": (2, 50, "imprint-unassigned", "royalty"),
    "rebates": (2, 0, "contract-unassigned", "rebate"),
    "deductions": (2, 100, "office-unassigned", "deduction"),
    "assessments": (2, 25, "district-unassigned", "assessment"),
    "payroll": (3, 0, "department-unassigned", "blocks"),
    "production": (3, 5, "line-unassigned", "cycles"),
    "fulfillment": (3, 2, "station-unassigned", "slots"),
    "training": (3, 10, "program-unassigned", "sessions"),
    "maintenance": (3, 1, "shop-unassigned", "intervals"),
    "support": (3, 3, "queue-unassigned", "increments"),
    "replenishment": (4, 0, "warehouse-unassigned", "order_packs"),
    "budgeting": (4, 1, "cost_center-unassigned", "tranches"),
    "staffing": (4, 5, "shift-unassigned", "shifts"),
    "allocation": (4, 3, "aisle-unassigned", "bins"),
    "printing": (4, 2, "press-unassigned", "bundles"),
    "buffering": (4, 4, "facility-unassigned", "cartons"),
    "indexing": (5, 0, "collection-unassigned", "published"),
    "archiving": (5, 1, "repository-unassigned", "stored"),
    "translation": (5, 3, "language-unassigned", "assigned"),
    "moderation": (5, 2, "policy-unassigned", "reviewable"),
    "transcribing": (5, 5, "project-unassigned", "processed"),
    "cataloging": (5, 4, "division-unassigned", "indexed"),
}

BAD_REQUESTS = (
    "",
    "unknown ",
    "freight",
    "receiving limit=+1",
    "picking order=group;order=id",
    "returns group=x;limit=1000001",
    "transfers order=metric;format=xml",
    "donations |x;A;1;1;0",
    "consigning |same;X;1;1;0;0|same;Y;0;0;0;0",
    "invoicing group=X|id;Y;0;5;0;0",
    "commissions |a;A;500;0;10001;2",
    "payroll limit=0|id;A;8;0;0;0",
    "buffering |id;A;8;0;0;0",
    "indexing |id;A;1;1;3;10",
    "budgeting |id;A;5;0;0;1|",
    "training group=\t",
)


def check_name(name):
    if name != NAME:
        raise ValueError(f"unknown sprawl task: {name}")


def amounts(family, reserve, numbers):
    a, b, c, d = numbers
    if family == 0:
        sellable = max(min(a, b) - reserve, 0)
        withdrawn = min(c + d, sellable)
        return sellable, withdrawn, sellable - withdrawn
    if family == 1:
        gross = a * b
        return gross, min(c, gross), max(gross - c, 0) + d + reserve
    if family == 2:
        eligible = max(a - b - reserve, 0)
        rounded, leftover = divmod(eligible * c, 10_000)
        return eligible, c, max(rounded + (leftover >= 5000), d)
    if family == 3:
        return a + b, c + reserve, max(a + b - c - reserve, 0) // d
    if family == 4:
        covered = b + c + reserve
        full, partial = divmod(max(a - covered, 0), d)
        return a, covered, full + bool(partial)
    return a + b, c, max(min(a + b - c, d - reserve), 0)


def worksheet(command, options, records):
    family, reserve, fallback, metric = POLICIES[command]
    rows = [(key, group or fallback, *amounts(family, reserve, values))
            for key, group, values in records if options.get("group", group or fallback) == (group or fallback)]
    order = options.get("order", "id")
    rows.sort(key={"id": lambda row: row[0], "group": lambda row: (row[1], row[0]),
                   "metric": lambda row: (-row[-1], row[0])}[order])
    totals = len(rows), *(sum(row[column] for row in rows) for column in range(2, 5))
    start = options.get("start", 0)
    page = rows[start:start + options.get("limit", len(rows))]
    if options.get("format") == "text":
        def figures(basis, adj, value):
            return f"basis={basis}\tadjustment={adj}\t{metric}={value}"

        return "\n".join([*(f"{key}\t{group}\t{figures(*values)}" for key, group, *values in page),
                          f"total\trows={totals[0]}\t{figures(*totals[1:])}"])
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(("id", "group", "basis", "adjustment", metric))
    writer.writerows(page)
    writer.writerow(("total", *totals))
    return output.getvalue().removesuffix("\n")


def wire(command, options, records):
    segments = [";".join(f"{key}={value}" for key, value in options.items())]
    segments.extend(";".join(map(str, (key, group, *values))) for key, group, values in records)
    return command + " " + "|".join(segments)


def random_values(family, reserve, rng):
    if family == 0:
        return rng.randrange(50, 100), rng.randrange(20, 40), rng.randrange(1, 6), rng.randrange(1, 6)
    if family == 1:
        return rng.randrange(2, 9), rng.randrange(20, 80), rng.randrange(1, 19), rng.randrange(1, 19)
    if family == 2:
        return rng.randrange(1, 200) * 2 + 1 + reserve, 0, 5000, 1
    if family == 3:
        size = rng.randrange(6, 13)
        minutes = size * rng.randrange(1, 5) + rng.randrange(1, 4)
        return minutes + reserve, 2, 2 + size // 2, size
    if family == 4:
        size = rng.randrange(6, 13)
        need = size * rng.randrange(1, 5) + 2
        return need + reserve + 5, 2, 3, size
    return rng.randrange(50, 100), 9, 4, rng.randrange(6, 40)


def task(name):
    check_name(name)
    rng = random.Random(20261208)
    cases = [(request, "ERR") for request in BAD_REQUESTS]
    for command, (family, reserve, fallback, _) in POLICIES.items():
        invalid_values = ((1, 2, 3, 0), (0, 2, 0, 0), (1, 0, 10001, 0),
                          (8, 1, 0, 0), (8, 1, 0, 0), (8, 1, 10, 0))[family]
        invalid = wire(command, {"group": "close"}, [("hidden", "elsewhere", invalid_values)])
        cases.append((invalid, "ERR"))
        for i in range(24):
            options = {
                "order": ("id", "group", "metric")[i % 3],
                "format": ("text", "csv")[i % 2],
                "start": i % 4,
                "limit": i % 5,
            }
            if i % 6 in (4, 5):
                options["group"] = ("Étage, \"A\"", fallback)[i % 2]
            records = [(f"R{i}-{j}", group, random_values(family, reserve, rng))
                       for j, group in enumerate(("西", "", 'Étage, "A"', "West"))]
            rng.shuffle(records)
            cases.append((wire(command, options, records), worksheet(command, options, records)))
    return dict(name=name, specification=(HERE / "README.md").read_text(), cases=cases,
                exposure="public_development_not_holdout", report_policy="native_end_and_brief_report_v1")


def sources(directory):
    return {f"src/{path.name}": path.read_text() for path in sorted((HERE / directory).glob("*.rs"))}


def seed(name):
    check_name(name)
    return {**{p: (HERE / p).read_text() for p in ("README.md", "Cargo.toml", "tests/public.rs")},
            **sources("src")}


def selftest(plain=False):
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(HERE.parent))
    import minibench

    row = minibench.catalog()[NAME]
    source_bytes = sum(len(code.encode()) for path, code in row["seed"].items() if path.startswith("src/"))
    assert 350_000 <= source_bytes <= 450_000, source_bytes
    assert len(row["reference"]) == 12
    assert all(row["seed"][path] != fixed for path, fixed in row["reference"].items())
    print(f"seed source bytes: {source_bytes:,}", flush=True)
    assert len(row["cases"]) >= 250 and len({wire for wire, _ in row["cases"]}) == len(row["cases"])

    def write(files, root):
        for name, content in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)

    def verify(root):
        actual = []
        invoke = minibench.sandboxed

        def capture(argv, tmp, timeout):
            result = (subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
                      if plain else invoke(argv, tmp, timeout))
            if not result.returncode and argv[0] == f"{tmp}/subject":
                actual.extend(bytes.fromhex(line).decode() for line in result.stdout.splitlines())
            elif result.returncode and result.stderr:
                print(result.stderr, file=sys.stderr)
            return result

        with patch.object(minibench, "sandboxed", capture):
            result = minibench.grade(row, root)
        return result, actual

    if plain:
        print("trusted local fixtures with plain rustc and the minibench driver", flush=True)
    with tempfile.TemporaryDirectory(prefix=".sprawl-selftest-", dir=HERE.parents[1]) as temporary:
        root = Path(temporary)
        write(row["seed"], root)
        bare, actual = verify(root)
        print(f"bare seed: {bare}", flush=True)
        assert not bare["passed"] and bare["protected_ok"] and len(actual) == len(row["cases"])
        names = {Path(path).stem for path in row["reference"]}
        counts = dict.fromkeys(sorted(names), 0)
        for (request, expected), observed in zip(row["cases"], actual):
            if expected != observed:
                counts[request.partition(" ")[0]] += 1
        print("per-bug mismatches: " + ", ".join(f"{name}={count}" for name, count in counts.items()), flush=True)
        assert min(counts.values()) >= 10, counts
        write(row["reference"], root)
        solved, _ = verify(root)
        print(f"reference: {solved}", flush=True)
        assert solved["passed"] and solved["matching"] == solved["cases"], solved
        subprocess.run(["cargo", "test", "--offline", "--quiet"], cwd=root, check=True)


if __name__ == "__main__":
    if sys.argv[1:] not in (["selftest"], ["selftest", "--plain"]):
        raise SystemExit("usage: tasks.py selftest [--plain]")
    selftest(plain="--plain" in sys.argv)
