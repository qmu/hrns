#!/usr/bin/env python3
"""Plain statistics over the same-model benchmark runs (docs/subagent-benchmark.md): every run of the final
hrns build on the direct API route against every Claude Code run on the same tasks and model (Sonnet 5.5),
for the short set and the hard set.

Reports medians, a two-sided Mann-Whitney U test on wall time (exact permutation p-value by Monte Carlo), and a
bootstrap 95% interval for the difference in median wall time, which says what size of difference the sample
could and could not have shown. No run is dropped. `--json PATH` also writes every run and every summary as
one JSON document, the form a later build is compared against. `--hrns DIR` and `--claude DIR` (repeatable,
relative to eval/evidence) replace the baseline run directories with another build's.
"""
import argparse, glob, json, os, random, statistics

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "evidence")
BASELINE = {
    "short": {
        "hrns-sub": ["fan-20261106/" + d for d in ("same-23", "same-24", "same-25", "api-after-sessions-1", "samples-short-1", "samples-short-2")],
        "claude": ["fan-20261106/" + d for d in ("same-1", "same-claude-2", "same-claude-3", "same-claude-4", "samples-short-1", "samples-short-2")],
    },
    "hard": {
        "hrns-sub": ["fan-20261106/" + d for d in ("long-same-4", "long-same-5", "long-same-6", "samples-hard-1", "samples-hard-2")],
        "claude": ["fan-20261106/" + d for d in ("long-same-1", "long-same-claude-2", "long-same-claude-3", "samples-hard-1", "samples-hard-2")],
    },
}
TASKS = 5


def runs(dirs, arm):
    rows = []
    for d in dirs:
        for f in sorted(glob.glob(os.path.join(ROOT, d, f"{arm}-*", "result.json"))):
            r = json.load(open(f))
            rows.append(dict(run=os.path.relpath(os.path.dirname(f), ROOT), wall=r["wall_s"], passed=r["passed"],
                             mem=r["peak_tree_rss_mib"], cpu=r["cpu_s"], timed_out=r.get("timed_out", False)))
    return rows


def mann_whitney(a, b, draws=20000, seed=1):
    def u(x, y):
        return sum((xi > yi) + 0.5 * (xi == yi) for xi in x for yi in y)
    observed = u(a, b)
    centre = len(a) * len(b) / 2
    pooled = a + b
    rng = random.Random(seed)
    extreme = 0
    for _ in range(draws):
        rng.shuffle(pooled)
        if abs(u(pooled[:len(a)], pooled[len(a):]) - centre) >= abs(observed - centre) - 1e-9:
            extreme += 1
    return observed, extreme / draws


def bootstrap_median_difference(a, b, draws=20000, seed=2):
    rng = random.Random(seed)
    diffs = sorted(statistics.median(rng.choices(a, k=len(a))) - statistics.median(rng.choices(b, k=len(b))) for _ in range(draws))
    return diffs[int(0.025 * draws)], diffs[int(0.975 * draws)]


def summary(rows):
    walls = [r["wall"] for r in rows]
    return dict(runs=len(rows), full_passes=sum(r["passed"] == TASKS for r in rows), tasks_passed=sum(r["passed"] for r in rows),
                tasks=TASKS * len(rows), wall_min=min(walls), wall_max=max(walls), wall_median=round(statistics.median(walls), 1),
                mem_min=min(r["mem"] for r in rows), mem_max=max(r["mem"] for r in rows),
                cpu_min=min(r["cpu"] for r in rows), cpu_max=max(r["cpu"] for r in rows), timed_out=sum(r["timed_out"] for r in rows))


def describe(name, s):
    print(f"  {name}: {s['runs']} runs, {s['full_passes']} at {TASKS}/{TASKS}, {s['tasks_passed']}/{s['tasks']} tasks, "
          f"wall {s['wall_min']}-{s['wall_max']} s median {s['wall_median']} s, memory {s['mem_min']:.0f}-{s['mem_max']:.0f} MiB, "
          f"cpu {s['cpu_min']:.1f}-{s['cpu_max']:.1f} s" + (f", {s['timed_out']} timed out" if s["timed_out"] else ""))


def compare(name, hrns, claude, slow):
    print(f"{name} set")
    out = {"hrns": dict(runs=hrns, summary=summary(hrns)), "claude": dict(runs=claude, summary=summary(claude))}
    describe("hrns final build, API route", out["hrns"]["summary"])
    describe("Claude Code", out["claude"]["summary"])
    a, b = [r["wall"] for r in hrns], [r["wall"] for r in claude]
    observed, p = mann_whitney(a, b)
    low, high = bootstrap_median_difference(a, b)
    print(f"  Mann-Whitney U={observed:.1f} (hrns > Claude Code pairs), two-sided p={p:.3f}")
    print(f"  difference in median wall time, hrns minus Claude Code: 95% bootstrap interval {low:+.1f} to {high:+.1f} s")
    print(f"  Claude Code runs over {slow} s: {sum(w > slow for w in b)} of {len(b)}; hrns runs over {slow} s: {sum(w > slow for w in a)} of {len(a)}")
    out["wall_time"] = dict(mann_whitney_u=observed, two_sided_p=p, median_difference_95=[low, high], slow_threshold_s=slow,
                            hrns_slow=sum(w > slow for w in a), claude_slow=sum(w > slow for w in b))
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", help="write every run and summary to this file")
    parser.add_argument("--set", choices=("short", "hard"), help="only this set; needed with --hrns/--claude")
    parser.add_argument("--hrns", action="append", help="run directory under eval/evidence replacing the baseline hrns-sub runs")
    parser.add_argument("--claude", action="append", help="run directory under eval/evidence replacing the baseline claude runs")
    args = parser.parse_args()
    if (args.hrns or args.claude) and not args.set:
        parser.error("--hrns/--claude need --set")
    report = {"benchmark": "fan-same-model-1", "model": "claude-sonnet-5-5", "tasks_per_run": TASKS, "sets": {}}
    for name, slow in (("short", 100), ("hard", 900)):
        if args.set and args.set != name:
            continue
        dirs = BASELINE[name]
        hrns = runs(args.hrns or dirs["hrns-sub"], "hrns-sub")
        claude = runs(args.claude or dirs["claude"], "claude")
        report["sets"][name] = compare(name, hrns, claude, slow)
    if args.json:
        with open(args.json, "x") as f:
            json.dump(report, f, indent=1)
        print(f"written {args.json}")


if __name__ == "__main__":
    main()
