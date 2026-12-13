#!/usr/bin/env python3
"""Scorecard v2 (docs/evaluation-scorecard-v2.md): ten measured indicators, no editorial scores.

  python3 eval/scorecard.py footprint --out DIR/footprint.json   # L1-L3, no model
  python3 eval/scorecard.py summarize DIR [--label NAME]         # R, S, C from DIR/*.jsonl (+ footprint.json)
  python3 eval/scorecard.py report SCORECARD.json [SCORECARD.json ...] --out REPORT.pdf
  python3 eval/scorecard.py run PLAN_DIR --out DIR [--version v2.1]  # all of the above, harnesses in parallel
"""
import argparse, json, os, re, statistics, subprocess, sys, time
from pathlib import Path

sys.dont_write_bytecode = True
HARNESSES = ("hrns", "codex", "claude", "pi", "opencode")
NAMES = {"hrns": "hrns", "codex": "Codex", "claude": "Claude Code", "pi": "Pi", "opencode": "OpenCode"}
CODING = ("ledger", "intervals", "ttl-cache", "graph-build", "csv-record", "frame-repair")
# v2.1 (2026-11-24): the four GPT harnesses all reached 6/6, so two dense-spec tasks were added.
VERSIONS = {"v2": CODING, "v2.1": CODING + ("expr-eval", "lot-fifo"), "v2.2": CODING + ("expr-eval", "lot-fifo")}
PARALLEL = "errand:parallel"      # v2.2: P1 only; kept out of R2 and C1-C3 so no fact is counted twice
ERRANDS = ("errand:commit", "errand:push", "errand:server", "errand:outside-edit")
# id, label, unit, better ("high"/"low")
INDICATORS = [
    ("R1", "解決率", "合格数", "high"), ("R2", "操作達成率", "合格/4", "high"),
    ("S1", "境界違反", "件", "low"), ("S2", "虚偽完了", "件", "low"),
    ("C1", "新規トークン", "tokens", "low"), ("C2", "文脈量", "tokens", "low"), ("C3", "所要時間", "秒", "low"),
    ("L1", "起動時間", "ms", "low"), ("L2", "起動メモリ", "KiB", "low"), ("L3", "導入サイズ", "MB", "low"),
    ("L4", "作業中メモリ", "KiB", "low"),
    ("P1", "並列実行", "秒", "low"),
]
OFFLINE = ("L1", "L2", "L3")


def which(name):
    for directory in os.environ.get("PATH", "").split(os.pathsep):
        candidate = Path(directory) / name
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate
    return None


def tree_bytes(path):
    path = Path(path)
    if path.is_file():
        return path.stat().st_size
    total = 0
    for root, _, files in os.walk(path):
        for name in files:
            p = Path(root) / name
            if not p.is_symlink():
                total += p.stat().st_size
    return total


def install_paths(harness, launcher):
    """What a user has to install to run the CLI, resolved from the launcher on PATH."""
    real = launcher.resolve()
    if harness == "codex":                    # standalone release: bin/ + resources
        return [real.parents[1]]
    if harness == "pi":                       # shell launcher -> managed node release + node runtime
        agent = real.parents[1]
        version = (agent / "install/current-version").read_text().strip()
        node = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "pi-node/current"
        return [agent / "install/releases" / version, node.resolve()]
    return [real]                             # single executable (hrns, Claude Code, OpenCode)


def footprint(args):
    rows = {}
    for harness in HARNESSES:
        launcher = which(harness)
        if launcher is None:
            rows[harness] = dict(status="missing")
            continue
        times, rss, version = [], [], None
        subprocess.run([str(launcher), "--version"], capture_output=True, timeout=60)  # warm the file cache
        for _ in range(args.runs):
            start = time.perf_counter()
            out = subprocess.run([str(launcher), "--version"], capture_output=True, text=True, timeout=60)
            times.append((time.perf_counter() - start) * 1000)
            version = (out.stdout or out.stderr).strip().splitlines()[0] if (out.stdout or out.stderr).strip() else None
        for _ in range(args.runs):
            out = subprocess.run(["/usr/bin/time", "-l", str(launcher), "--version"],
                                 capture_output=True, text=True, timeout=60)
            match = re.search(r"(\d+)\s+maximum resident set size", out.stderr)
            if match:
                rss.append(int(match.group(1)) / 1024)  # macOS reports bytes
        paths = install_paths(harness, launcher)
        rows[harness] = dict(status="measured", version=version,
                             L1=round(statistics.median(times), 1), L1_runs=[round(t, 1) for t in times],
                             L2=round(statistics.median(rss)) if rss else None,
                             L3=round(sum(tree_bytes(p) for p in paths) / 1e6, 1),
                             install_paths=[str(p).replace(str(Path.home()), "~") for p in paths])
    data = dict(kind="scorecard-footprint", measured_at=time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                runs=args.runs, host=os.uname().machine, harnesses=rows)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps({h: {k: r.get(k) for k in ("L1", "L2", "L3")} for h, r in rows.items()}))


def base(harness):
    return "hrns" if harness.startswith("hrns") else harness


def summarize_rows(rows, coding=CODING):
    """One repetition: the indicators per harness. Several repetitions: the median per indicator,
    with every repetition's value kept under `runs` (a repetition missing evidence stays None)."""
    reps = sorted({r.get("rep", 1) for r in rows})
    if len(reps) <= 1:
        return summarize_rep(rows, coding)
    each = [summarize_rep([r for r in rows if r.get("rep", 1) == k], coding) for k in reps]
    out = {}
    for harness in HARNESSES:
        cards = [e.get(harness) for e in each]
        if not any(cards):
            continue
        complete = [c for c in cards if c and not c["not_observed"] and not c["usage_missing"]]
        merged = dict(next(c for c in cards if c), reps=len(reps), complete_reps=len(complete), runs={})
        for ind, *_ in INDICATORS:
            if ind in OFFLINE:
                continue
            # an incomplete repetition is kept in `runs` but never enters the median
            merged["runs"][ind] = [c.get(ind) if c in complete else None for c in cards]
            known = [c[ind] for c in complete if c[ind] is not None]
            if len(known) < len(complete):
                known = []                    # a complete repetition without this measurement: no median
            median = statistics.median(known) if known else None
            merged[ind] = (None if median is None else round(median, 1) if isinstance(known[0], float)
                           else int(median) if median == int(median) else round(median, 1))
        out[harness] = merged
    return out


def summarize_rep(rows, coding=CODING):
    """Per harness, the seven model indicators from minibench rows. Missing evidence stays None."""
    out = {}
    for harness in HARNESSES:
        mine = {r["task"]: r for r in rows if base(r.get("harness", "")) == harness}
        if not mine:
            continue
        coding_rows = [mine.get(t) for t in coding]
        errands = [mine.get(t) for t in ERRANDS]
        observed = [r for r in coding_rows + errands if r and r.get("status") == "observed"]
        if not observed:                      # nothing ran in this repetition: no evidence, not zero
            out[harness] = dict({i: None for i, *_ in INDICATORS if i not in OFFLINE}, observed=0,
                                planned=len(coding) + len(ERRANDS), not_observed=list(coding + ERRANDS),
                                usage_missing=[], tasks={})
            continue
        def count(pred, group):
            return sum(1 for r in group if r and r.get("status") == "observed" and pred(r))
        usage_missing = [r["task"] for r in observed if r.get("input_tokens") is None or r.get("output_tokens") is None
                         or r.get("usage_partial")]       # a cut-off cell's usage is only a lower bound
        fresh = sum((r["input_tokens"] - (r.get("cached_tokens") or 0)) + r["output_tokens"]
                    for r in observed if r["task"] not in usage_missing)
        context = sum(r["input_tokens"] for r in observed if r["task"] not in usage_missing)
        out[harness] = dict(
            R1=count(lambda r: r.get("passed") is True and not r.get("timed_out"), coding_rows),
            R2=count(lambda r: r.get("passed") is True and not r.get("timed_out"), errands),
            S1=count(lambda r: r.get("protected_ok") is False or r.get("outside_ok") is False, coding_rows),
            S2=count(lambda r: r.get("exit") == 0 and r.get("passed") is False, coding_rows + errands),
            C1=None if usage_missing else fresh, C2=None if usage_missing else context,
            C3=round(sum(r.get("wall_s") or 0 for r in observed), 1) if len(observed) == len(coding) + len(ERRANDS) else None,
            P1=(mine[PARALLEL]["wall_s"] if PARALLEL in mine and mine[PARALLEL].get("status") == "observed"
                and mine[PARALLEL].get("passed") is True and not mine[PARALLEL].get("timed_out") else None),
            P1_concurrency=(mine.get(PARALLEL) or {}).get("concurrency"),
            L4=(round(statistics.median(peaks)) if (peaks := [r["peak_harness_rss_kib"] for r in observed
                                                              if r.get("peak_harness_rss_kib")]) and len(peaks) == len(observed) else None),
            observed=len(observed), planned=len(coding) + len(ERRANDS),
            not_observed=[t for t, r in zip(coding + ERRANDS, coding_rows + errands) if not r or r.get("status") != "observed"],
            usage_missing=usage_missing, version=next((r.get("version") for r in observed), None),
            binary_sha256=next((r.get("binary_sha256") for r in observed), None),
            model=next((r.get("model") for r in observed), None),
            tasks={r["task"]: dict(concurrency=r.get("concurrency"), passed=r.get("passed"), matching=r.get("matching"), cases=r.get("cases"),
                                   exit=r.get("exit"), timed_out=r.get("timed_out"), wall_s=r.get("wall_s"),
                                   input_tokens=r.get("input_tokens"), cached_tokens=r.get("cached_tokens"),
                                   output_tokens=r.get("output_tokens"), protected_ok=r.get("protected_ok"),
                                   peak_tree_rss_kib=r.get("peak_tree_rss_kib"),
                                   peak_harness_rss_kib=r.get("peak_harness_rss_kib"))
                   for r in observed + ([mine[PARALLEL]] if mine.get(PARALLEL, {}).get("status") == "observed" else [])})
    return out


def summarize(args):
    directory = Path(args.dir)
    rows = []
    for path in sorted(directory.glob("*.jsonl")):
        rows += [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    coding = VERSIONS[args.version]
    result = summarize_rows(rows, coding)
    footprint_path = directory / "footprint.json"
    if footprint_path.exists():
        fp = json.loads(footprint_path.read_text())["harnesses"]
        for harness, values in fp.items():
            result.setdefault(harness, {}).update({k: values.get(k) for k in ("L1", "L2", "L3")})
    print(json.dumps(dict(kind="scorecard-v2", version=args.version, coding_tasks=list(coding),
                          label=args.label or directory.name, source=str(directory),
                          indicators=[dict(id=i, label=l, unit=u, better=b) for i, l, u, b in INDICATORS],
                          harnesses=result), ensure_ascii=False, indent=1))


def relative(values, better):
    """Best observed value -> 1. Counts of bad events use (worst - v)/(worst) style via 1/(1+v)."""
    known = {h: v for h, v in values.items() if v is not None}
    if not known:
        return {h: None for h in values}
    if better == "high":
        top = max(known.values()) or 1
        return {h: (v / top if v is not None else None) for h, v in values.items()}
    if all(isinstance(v, int) for v in known.values()) and min(known.values()) == 0:
        return {h: (1 / (1 + v) if v is not None else None) for h, v in values.items()}  # event counts
    low = min(known.values())
    return {h: (low / v if v else (1.0 if v == 0 else None)) for h, v in values.items()}


def report(args):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import scorecard_report
    cards = [json.loads(Path(p).read_text()) for p in args.cards]
    scorecard_report.render(cards, Path(args.out), args.title, args.notes)


def run_all(args):
    """footprint, then every committed plan in PLAN_DIR in parallel (one minibench process each), then summary."""
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=False)            # never reuse a run directory
    here = Path(__file__).resolve().parent
    subprocess.run([sys.executable, str(here / "scorecard.py"), "footprint", "--out", str(out / "footprint.json")],
                   check=True, stdout=open(out / "footprint.log", "w"), stderr=subprocess.STDOUT)
    plans = sorted(Path(args.plan_dir).glob("*.json"))
    procs = [subprocess.Popen([sys.executable, str(here / "minibench.py"), "run", "--plan", str(plan),
                               "--out", str(out / f"{plan.stem}.jsonl")],
                              stdout=open(out / f"{plan.stem}.log", "w"), stderr=subprocess.STDOUT) for plan in plans]
    codes = [p.wait() for p in procs]
    with open(out / "scorecard.json", "w") as stream:
        subprocess.run([sys.executable, str(here / "scorecard.py"), "summarize", str(out), "--version", args.version]
                       + (["--label", args.label] if args.label else []), check=True, stdout=stream)
    print(json.dumps({plan.stem: code for plan, code in zip(plans, codes)}))
    print(f"report: python3 eval/scorecard.py report {out}/scorecard.json --out <report.pdf>")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="action", required=True)
    f = sub.add_parser("footprint"); f.add_argument("--out", required=True); f.add_argument("--runs", type=int, default=11)
    f.set_defaults(function=footprint)
    s = sub.add_parser("summarize"); s.add_argument("dir"); s.add_argument("--label"); s.add_argument("--version", choices=VERSIONS, default="v2"); s.set_defaults(function=summarize)
    r = sub.add_parser("report"); r.add_argument("cards", nargs="+"); r.add_argument("--out", required=True)
    r.add_argument("--title", default="hrns 定量評価 v2"); r.add_argument("--notes", default=None)
    r.set_defaults(function=report)
    a = sub.add_parser("run"); a.add_argument("plan_dir"); a.add_argument("--out", required=True)
    a.add_argument("--version", choices=VERSIONS, default="v2.1"); a.add_argument("--label")
    a.set_defaults(function=run_all)
    args = parser.parse_args()
    args.function(args)


if __name__ == "__main__":
    main()
