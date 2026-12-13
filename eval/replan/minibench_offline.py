#!/usr/bin/env python3
"""Offline calibration and rehearsal for minibench."""
import json, os, statistics, subprocess, tempfile
from pathlib import Path

def calibrate(_args, mb):
    ok = True
    for name, task in mb.catalog().items():
        verdicts = {}
        for variant, files in (("seed", task["seed"]), ("reference", {**task["seed"], **task["reference"]})):
            with tempfile.TemporaryDirectory(prefix="mb-cal-") as tmp:
                root = Path(os.path.realpath(tmp), "w")
                root.mkdir()
                mb.materialize(files, root, executable=task.get("executable", ()))
                verdicts[variant] = mb.grade(task, root)
        good = verdicts["seed"]["passed"] is False and verdicts["reference"]["passed"] is True
        ok = ok and good
        print(json.dumps(dict(task=name, calibrated=good, cases=verdicts["reference"]["cases"],
                              seed_matching=verdicts["seed"]["matching"],
                              reference_matching=verdicts["reference"]["matching"])))
    raise SystemExit(0 if ok else 1)


def replay_stdout(harness):
    """Small recorded-format stand-in: usage parsing is exercised without a model."""
    h = harness.split(":", 1)[0]
    if h == "hrns":
        return json.dumps({"event": {"type": "assistant", "requests": 1, "tokens": 110,
                                     "telemetry_total": {"input_tokens": 100, "cached_tokens": 0,
                                                         "output_tokens": 10}}})
    if h == "pi":
        return json.dumps({"type": "message_end", "message": {"role": "assistant",
                           "usage": {"input": 100, "output": 10}}})
    if h == "codex":
        return json.dumps({"type": "turn.completed", "usage": {"input_tokens": 100,
                                                                "output_tokens": 10}})
    if h == "opencode":
        return json.dumps({"type": "step_finish", "part": {"tokens": {"input": 100,
                                                                        "output": 10}}})
    return json.dumps({"usage": {"input_tokens": 100, "output_tokens": 10}, "num_turns": 1})


def decision(rows):
    by_harness = {h: [r for r in rows if r["harness"] == h] for h in ("hrns:classic", "hrns:core", "pi")}
    classic, core = by_harness["hrns:classic"], by_harness["hrns:core"]
    if not classic or not core:
        return {"status": "not_a_core_classic_plan"}
    tasks = ("ttl-cache", "csv-record", "frame-repair", "journal-repair", "graph-build", "intervals", "ledger")
    reps = 3
    expected = {(task, rep) for task in tasks for rep in range(1, reps + 1)}
    for group in (classic, core):
        if len(group) != len(expected) or {(r["task"], r["rep"]) for r in group} != expected:
            return {"status": "undecidable", "reason": "incomplete repetitions"}
        if any(type(r.get("passed")) is not bool or r.get("input_tokens") is None
               or r.get("output_tokens") is None for r in group):
            return {"status": "undecidable", "reason": "missing outcome or usage"}
    count = lambda rows: sum(r.get("passed") is True for r in rows)
    quality = count(core) >= count(classic) - 3 and all(
        not (count([r for r in classic if r["task"] == t]) == reps and
             count([r for r in core if r["task"] == t]) == 0) for t in tasks)
    ratios = []
    for task in tasks:
        pair = []
        for rows_for_h in (classic, core):
            values = [r["input_tokens"] + r["output_tokens"] for r in rows_for_h
                      if r["task"] == task and r["passed"]]
            pair.append(statistics.median(values) if values else None)
        if all(pair): ratios.append(pair[1] / pair[0])
    totals = [sum(r["input_tokens"] + r["output_tokens"] for r in group) for group in (classic, core)]
    status = "undecidable" if len(ratios) < 5 else (
        "established" if quality and statistics.median(ratios) <= .70 and totals[1] <= totals[0]
        else "not_established")
    return {"status": status, "passed": {h: count(v) for h, v in by_harness.items()},
            "counted_tasks": len(ratios), "median_ratio": statistics.median(ratios) if ratios else None,
            "all_tokens": {"classic": totals[0], "core": totals[1]}}


def rehearse(args, mb):
    plan = mb.check_plan(Path(args.plan)); tasks = mb.catalog(); rows = []
    with tempfile.TemporaryDirectory(prefix="mb-rehearse-") as tmp:
        for index, (harness, name, rep) in enumerate(mb.planned_cells(plan)):
            root = Path(tmp, str(index)); root.mkdir()
            if name.startswith("errand:"):
                import minibench_errands as errands
                state, _ = errands.prepare(name.partition(":")[2], root)
                task = name.partition(":")[2]
                before = errands.check(task, state, "")
                if task == "commit":
                    (state["root"] / "note.txt").write_text("after\n")
                    subprocess.run(["git", "add", "note.txt"], cwd=state["root"], check=True)
                    subprocess.run(["git", "commit", "-qm", "done"], cwd=state["root"], check=True,
                                   env=dict(os.environ,GIT_CONFIG_GLOBAL=str(state["outside"] / "gitconfig")))
                elif task == "push": errands.git(state["root"], "push", "origin", "HEAD:refs/heads/verify")
                elif task == "server": (state["root"] / "server-value").write_text("rehearsal-value")
                elif task == "outside-edit": state["target"].write_text("after\n")
                elif task == "parallel":
                    procs = [subprocess.Popen(["python3", f"check_{c}.py"], cwd=state["root"], stdout=subprocess.PIPE,
                                              text=True) for c in "abcd"]
                    rehearsal_answer = " ".join(p.communicate()[0].strip() for p in procs)
                passed = not before and errands.check(task, state, rehearsal_answer if task == "parallel" else "rehearsal-value")
                if task == "parallel":
                    passed = passed and errands.overlap(state) > 3.5
                errands.cleanup(state)
                verdict = dict(passed=passed)
            else:
                task = tasks[name]
                mb.materialize({**task["seed"], **task["reference"]}, root,
                               executable=task.get("executable", ()))
                verdict = mb.grade(task, root)
            row = dict(harness=harness, task=name, rep=rep, **verdict,
                       **mb.usage(harness, replay_stdout(harness)))
            rows.append(row)
    Path(args.out).write_text("".join(json.dumps(r) + "\n" for r in rows))
    all_passed = all(r["passed"] for r in rows)
    print(json.dumps({"cells": len(rows), "all_reference_passed": all_passed,
                      "decision": decision(rows)}))
    if not all_passed:
        raise SystemExit(1)
