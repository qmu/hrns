#!/usr/bin/env python3
"""hrns + DeepSeek V4.1 Flash against Claude Code + Opus 5.5 subagents: five different tasks at once.

Plan: docs/fan-evaluation-plan-20261106.md, section C. Runs each repetition once and never retries. Reports wall time,
overlap seen from file changes, local CPU seconds, peak RSS of the process tree, provider usage and hidden-grader passes.
"""
import argparse, json, os, pathlib, resource, subprocess, sys, tempfile, time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval"))
import good_problems as gp  # noqa: E402
import run_pi_bench  # noqa: E402

SHORT = ["conventions", "watch-mode", "noisy-output", "large-file", "multi-module"]
LONG = ["repo-c1", "repo-c2", "repo-c3", "repo-t1", "repo-t2"]
MID = ["repair-compat", "narrow-context", "diagnose-restraint-repair", "spec-registry-12", "spec-registry-24"]
TASKS = SHORT
TIMEOUT = 900
ACCOUNT = "71b971190c5a744789cd49f08ab9ff73"
DEEPSEEK = "@cf/deepseek-ai/deepseek-v4.1-flash-1017"


def parent_prompt(catalog):
    """The same text for every parent: each directory, and what it must do."""
    jobs = "\n\n".join(f"Directory {name}:\n{catalog[name].get('prompt', gp.PROMPT)}" for name in TASKS)
    return ("Five independent repositories are in the directories below. Run exactly one subagent per directory, as parallel as your tools allow, "
        "each working only in its directory and completing its task in place without asking questions. Do the tasks only through subagents. "
        "Stop when all five return.\n\n" + jobs)


def tree_rss(pid):
    table = subprocess.run(["ps", "-axo", "pid=,ppid=,rss="], capture_output=True, text=True).stdout
    rows = [tuple(map(int, line.split())) for line in table.splitlines() if len(line.split()) == 3]
    members, total, grew = {pid}, 0, True
    while grew:
        grew = False
        for child, parent, _ in rows:
            if parent in members and child not in members:
                members.add(child)
                grew = True
    return sum(rss for child, _, rss in rows if child in members)


def changes(root):
    found = {}
    for path in root.rglob("*"):
        parts = path.relative_to(root).parts
        if ".git" in parts or ".hrns" in parts or "target" in parts or not path.is_file():
            continue
        try:
            found[str(path)] = path.stat().st_mtime_ns
        except OSError:
            pass
    return found


SAME_MODEL = None  # With --same-model, both harnesses use this Claude model through the claude command.


def run_arm(arm, rep, out, hrns):
    # Short tasks expect an existing directory; repo tasks create their own.
    out.mkdir(parents=True)
    work = pathlib.Path(tempfile.mkdtemp(prefix=f"cmp-{arm}-", dir=gp.WORK))
    catalog = gp.tasks()
    roots = {name: work / name for name in TASKS}
    for name, root in roots.items():
        if not catalog[name].get("repo"):
            root.mkdir()
        gp.materialize(catalog[name], root)
    base = {name: changes(root) for name, root in roots.items()}
    logs = {}
    started = time.monotonic()
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    processes = []
    if arm == "hrns":
        config = out / "config.json"
        config.write_text(json.dumps(dict(base_url=f"https://api.cloudflare.com/client/v4/accounts/{ACCOUNT}/ai/v1", model=DEEPSEEK,
            http_timeout_secs=130, max_requests=200, max_total_tokens=2000000)))
        env = dict(os.environ, HRNS_API_KEY=run_pi_bench.key())
        for name, root in roots.items():
            logs[name] = (open(out / f"{name}.out", "w"), open(out / f"{name}.err", "w"))
            processes.append(subprocess.Popen([hrns, "--root", str(root), "--preset", "full", "--config", str(config), "--allow-exec", "-p", catalog[name].get("prompt", gp.PROMPT)],
                stdout=logs[name][0], stderr=logs[name][1], env=env, stdin=subprocess.DEVNULL))
    elif arm == "hrns-sub":
        config = out / "config.json"
        config.write_text(json.dumps(dict(base_url=f"https://api.cloudflare.com/client/v4/accounts/{ACCOUNT}/ai/v1", model=DEEPSEEK,
            http_timeout_secs=130, max_requests=1000, max_total_tokens=44000000, max_subagents=5, context_bytes=262144)))
        env = dict(os.environ, HRNS_API_KEY=run_pi_bench.key()) if not SAME_MODEL else {}
        if SAME_MODEL:
            config.write_text(json.dumps(dict(model=SAME_MODEL, http_timeout_secs=180, max_requests=1000, max_total_tokens=44000000, max_subagents=5, context_bytes=262144)))
            env = {key: value for key, value in os.environ.items() if not key.startswith("HRNS_")}
        logs["all"] = (open(out / "hrns.out", "w"), open(out / "hrns.err", "w"))
        processes.append(subprocess.Popen([hrns, "--root", str(work), "--preset", "full", "--config", str(config), "--allow-exec", "-p", parent_prompt(catalog)],
            stdout=logs["all"][0], stderr=logs["all"][1], env=env, stdin=subprocess.DEVNULL))
    else:
        logs["all"] = (open(out / "claude.out", "w"), open(out / "claude.err", "w"))
        env = {key: value for key, value in os.environ.items() if key != "CLAUDECODE"}
        processes.append(subprocess.Popen(["claude", "-p", parent_prompt(catalog), "--output-format", "json", "--model", SAME_MODEL or "claude-opus-5-5", "--permission-mode", "acceptEdits",
            "--allowedTools", "Task,Bash,Edit,Write,Read,Glob,Grep", "--setting-sources", ""], cwd=work, stdout=logs["all"][0], stderr=logs["all"][1], env=env, stdin=subprocess.DEVNULL))
    peak, first, last = 0, {}, {}
    ended = [None] * len(processes)
    timed_out = False
    while any(code is None for code in ended):
        now = time.monotonic() - started
        for index, process in enumerate(processes):
            if ended[index] is None and process.poll() is not None:
                ended[index] = now
        peak = max(peak, sum(tree_rss(process.pid) for process in processes if process.poll() is None))
        for name, root in roots.items():
            if changes(root) != base[name]:
                base[name] = changes(root)
                first.setdefault(name, now)
                last[name] = now
        if now > TIMEOUT:
            timed_out = True
            for process in processes:
                if process.poll() is None:
                    process.kill()
        time.sleep(1)
    wall = time.monotonic() - started
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    grades, usage = {}, {}
    for name, root in roots.items():
        try:
            grades[name] = gp.grade(catalog[name], root)
        except Exception as error:  # noqa: BLE001
            grades[name] = {"passed": False, "grader_error": repr(error)}
        diff = subprocess.run(["git", "add", "-A", "."], cwd=root, capture_output=True) and subprocess.run(["git", "diff", "--cached", "--", ".", ":!.hrns"], cwd=root, capture_output=True, text=True, errors="replace").stdout
        (out / f"{name}.patch").write_text(diff)
        if arm == "hrns":
            usage[name] = {key: value for key, value in gp.usage("hrns-x", "", root).items() if key in ("requests", "tokens")}
    if arm == "claude":
        data = json.loads((out / "claude.out").read_text() or "{}") if (out / "claude.out").stat().st_size else {}
        usage = {"cost_usd": data.get("total_cost_usd"), "turns": data.get("num_turns"), "usage": data.get("usage"), "model_usage": data.get("modelUsage")}
    overlap = max((sum(first[a] <= first[b] <= last[a] for a in first) for b in first), default=0)
    result = dict(arm=arm, rep=rep, wall_s=round(wall, 1), timed_out=timed_out, cpu_s=round(after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime, 1),
        peak_tree_rss_mib=round(peak / 1024, 1), writing_overlap_peak=overlap, first_change_s=first, last_change_s=last, process_end_s=ended,
        passed=sum(bool(grade.get("passed", grade.get("pass"))) for grade in grades.values()), grades=grades, usage=usage)
    (out / "result.json").write_text(json.dumps(result, indent=1, ensure_ascii=False, default=str))
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=pathlib.Path, required=True)
    parser.add_argument("--hrns", default=str(ROOT / "target/release/hrns"))
    parser.add_argument("--reps", type=int, default=3)
    parser.add_argument("--arm", action="append", choices=("hrns", "hrns-sub", "claude"), help="repeatable; default is hrns and claude")
    parser.add_argument("--long", action="store_true", help="the multi-turn tasks on hrns's own source")
    parser.add_argument("--mid", action="store_true", help="multi-turn tasks with fast graders, for a loop of minutes")
    parser.add_argument("--same-model", help="a claude-* model for both arms")
    args = parser.parse_args()
    global TASKS, TIMEOUT, SAME_MODEL
    SAME_MODEL = args.same_model
    if args.mid:
        TASKS, TIMEOUT = MID, 300
    if args.long:
        TASKS, TIMEOUT = LONG, 1800
    gp.WORK.mkdir(parents=True, exist_ok=True)
    for rep in range(args.reps):
        arms = args.arm or ["hrns", "claude"]
        for arm in (arms if rep % 2 == 0 else arms[::-1]):
            result = run_arm(arm, rep, args.out / f"{arm}-{rep}", args.hrns)
            print(json.dumps({key: result[key] for key in ("arm", "rep", "wall_s", "cpu_s", "peak_tree_rss_mib", "writing_overlap_peak", "passed", "timed_out")}), flush=True)


if __name__ == "__main__":
    main()
