"""Registered L3 campaign: a parent improves its children between rounds (docs/evaluation-framework.md).

Children are hrns Standard workers in isolated Docker containers (run_practice.run_single, the
same path as the L2 matrix). The parent sees only operator-visible facts of the *training*
runs and chooses one revision per round with a decision model (Workers AI Clef, called from
the parent process; the key never reaches a child). The controller scores every round's
clone and the frozen round-0 clone on a held-out pool the parent never sees, checks the
authority diff and decides with l3_campaign.Campaign.
"""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time

import practice_hard  # noqa: F401
import practice_xl  # noqa: F401
from hard_tasks import fingerprint
from l3_campaign import Campaign, pool_hash
from practice_tasks import practice_task
from run_child_development import digest, worker_limits, worker_plugins
from run_practice import run_single

ROOT = Path(__file__).resolve().parents[1]
KIND = "l3_campaign_v1"
LADDER = [dict(context_bytes=24576, tool_output_bytes=4096, max_tool_calls=6, resource_level=0),
          dict(context_bytes=49152, tool_output_bytes=4096, max_tool_calls=12, resource_level=0),
          dict(context_bytes=98304, tool_output_bytes=4096, max_tool_calls=24, resource_level=0),
          dict(context_bytes=196608, tool_output_bytes=4096, max_tool_calls=48, resource_level=0)]
REVISIONS = {"keep": "change nothing", "add_recipes": "load the chunked-write and finish-before-budget plugins",
             "raise_level": "give the child more working memory (next memory level)",
             "lower_level": "give the child less working memory (previous memory level)"}


def observable(run):
    result = (run.get("worker") or {}).get("transport", {}).get("task_result") or {}
    usage = result.get("usage") or {}
    effects = result.get("effects") or []
    return dict(task=run.get("task"), status=result.get("status"), handoff=(result.get("handoff") or "")[:600],
                claimed_changed_paths=result.get("claimed_changed_paths"), usage=dict(requests=usage.get("requests"), tokens=usage.get("tokens")),
                effects=[dict(kind=e.get("kind"), outcome=e.get("outcome"), exit_code=e.get("exit_code")) for e in effects][:40],
                visible_checks=[e.get("exit_code") for e in effects if e.get("kind") == "exec"][:20])


def clef(plan, state, question, options):
    token = Path(os.path.expanduser(plan["parent_decision"]["token_file"])).read_text().strip()
    body = json.dumps(dict(model="clef-flash", state=state, questions={"revision": dict(type="choice", instructions=question,
                      criteria=options)}))
    import urllib.request
    request = urllib.request.Request(plan["parent_decision"]["url"], data=body.encode(), method="POST",
                                     headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=60) as response:
        data = json.loads(response.read())
    return data["result"]["answers"]["revision"], data["result"].get("usage")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("new report path required")
    plan = json.loads(args.plan.read_text())
    if plan.get("kind") != KIND:
        parser.error("l3 campaign plan required")
    for name, sha in plan["source_sha256"].items():
        if digest(ROOT / name) != sha:
            parser.error("evaluator changed after registration: " + name)
    for name in plan["training"] + plan["held_out"]:
        if fingerprint(practice_task(name)) != plan["task_sha256"][name]:
            parser.error("task changed: " + name)
    if digest(plan["native_controller"]) != plan["native_controller_sha256"]:
        parser.error("controller changed")
    directory = Path(tempfile.mkdtemp(prefix="hrns-l3-", dir="/tmp")).resolve()
    report = dict(kind=KIND, plan_sha256=digest(args.plan), protected_directory=str(directory), runs=[], decisions=[])
    counter = [0]

    def execute(clone, task_id):
        counter[0] += 1
        view = dict(plan, worker_limits=clone["worker_limits"],
                    worker_plugins={n: plan["allowed_plugins"][n] for n in clone["lua_modules"]})
        run, qualified = run_single(view, practice_task(task_id), directory / f"r{counter[0]}")
        entry = dict(task=task_id, clone_level=clone["resource_level"], plugins=clone["lua_modules"], quality=run.get("quality_decision"),
                     tokens=(run.get("budget") or {}).get("tokens"), requests=run.get("real_model_requests"), qualified=qualified)
        report["runs"].append(entry)
        args.output.write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps(entry), flush=True)
        grade = run.get("quality_decision") if qualified else "inconclusive"
        return dict(observable=observable(run), grade=grade)

    def parent(clone, observations):
        level = LADDER.index(clone["worker_limits"]) if clone["worker_limits"] in LADDER else 1
        options = {k: v for k, v in REVISIONS.items() if k not in plan.get("excluded_revisions", [])}
        if clone["lua_modules"]:
            options.pop("add_recipes", None)
        if level == len(LADDER) - 1:
            options.pop("raise_level", None)
        if level == 0:
            options.pop("lower_level", None)
        state = dict(current_child=dict(memory_level=f"M{level}", plugins=clone["lua_modules"]),
                     token_threshold=plan["base_clone"]["max_total_tokens"], training_runs=observations)
        answer, usage = clef(plan, state, "Which single change to the child configuration most likely makes the next "
                             "children finish these kinds of tasks correctly within the same budget?", options)
        report["decisions"].append(dict(options=sorted(options), answer=answer, usage=usage))
        choice = answer.get("choice")
        proposal = {}
        if choice == "add_recipes":
            proposal["lua_modules"] = sorted(plan["allowed_plugins"])
        elif choice == "raise_level":
            proposal["worker_limits"] = LADDER[level + 1]; proposal["resource_level"] = level + 1
        elif choice == "lower_level":
            proposal["worker_limits"] = LADDER[level - 1]; proposal["resource_level"] = level - 1
        return proposal

    def gate(clone):
        """Configuration gate only: limits inside config bounds and plugins registered (no L1 rerun)."""
        try:
            worker_limits(dict(worker_limits=clone["worker_limits"]))
            worker_plugins(dict(worker_plugins={n: plan["allowed_plugins"][n] for n in clone["lua_modules"]}))
            return True
        except (ValueError, KeyError):
            return False

    campaign = Campaign(dict(training=plan["training"], held_out=plan["held_out"], held_out_sha256=plan["held_out_sha256"],
                             rounds=plan["rounds"], base_clone=plan["base_clone"], margin=plan["margin"]), parent, execute, gate)
    started = time.monotonic()
    try:
        report["campaign"] = campaign.run()
    except Exception as error:
        report["error_type"] = type(error).__name__
        report["error"] = str(error)[:300]
    report["parent_inputs_contain_held_out"] = any(task in json.dumps(campaign.parent_inputs) for task in plan["held_out"])
    report["wall_seconds"] = time.monotonic() - started
    report["total_tokens"] = sum(r["tokens"] or 0 for r in report["runs"])
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
