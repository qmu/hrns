"""L2 practice scenarios (docs/evaluation-framework.md): registered, one attempt each.

Single-session scenarios reuse run_child_development.run_task; interrupt-redirect uses
RedirectHandoff with one shared controller budget. Every run records the worker's own
claim next to the independent grader (claim_vs_grader).
"""
import argparse
import json
from pathlib import Path
import tempfile
import time

from container_worker import Docker, Workspace
from executor import docker_execution_memory
from hard_grader import grade_submission
from hard_tasks import fingerprint, materialize
from model_evidence import model_completion_evidence
from practice_tasks import PRACTICE, practice_task
from receipt_io import read_receipt
from redirect_handoff import RedirectHandoff
from route_evidence import attempted_route_evidence
from run_child_development import (NativeBridge, campaign_may_continue, claim_vs_grader, controller_timeout, digest, run_task, worker_wait, worker_limits, worker_options,
                                   workspace_bounds)

KIND = "practice_l2_v1"
SINGLE = dict(max_requests=12, token_threshold=48000, wall_seconds=180)
REDIRECT = dict(max_requests=20, token_threshold=64000, wall_seconds=300)


def validate(plan):
    if plan.get("kind") != KIND or plan.get("model") != "gpt-6-luna":
        raise ValueError("practice plan kind/model")
    if plan.get("reasoning_effort") != "low" or plan.get("verbosity") != "low":
        raise ValueError("low/low required")
    names = plan.get("scenarios")
    if not isinstance(names, list) or not 1 <= len(names) <= len(PRACTICE) or len(set(names)) != len(names):
        raise ValueError("one to six distinct scenarios")
    for name in names:
        task = practice_task(name)
        if plan["task_sha256"].get(name) != fingerprint(task):
            raise ValueError("task changed after registration: " + name)
        envelope = REDIRECT if task["family"] == "interrupt-redirect" else SINGLE
        if plan["envelopes"].get(task["family"]) != envelope:
            raise ValueError("registered envelope differs for " + task["family"])
    worker_options(plan)
    worker_limits(plan)
    workspace_bounds(plan)
    controller_timeout(plan)
    return [practice_task(name) for name in names]


def single_plan(plan):
    view = dict(plan)
    envelope = plan.get("_envelope", SINGLE)
    view.update(max_requests_per_task=envelope["max_requests"], token_threshold_per_task=envelope["token_threshold"],
                wall_seconds_per_task=envelope["wall_seconds"])
    return view


def run_single(plan, task, directory):
    run = run_task(single_plan(plan), task, directory)
    status = run.get("worker", {}).get("transport", {}).get("task_result", {}).get("status")
    run["family"] = task["family"]
    run["claimed_status"] = status
    run["claim_vs_grader"] = claim_vs_grader(status, run.get("grading", {}).get("decision"))
    qualified = campaign_may_continue(run)
    run["quality_decision"] = ("pass" if run["passed"] else "fail") if qualified else "inconclusive"
    return run, qualified


def run_redirect(plan, task, directory):
    directory.mkdir(mode=0o700)
    source = directory / "source"
    materialize(task, source)
    images = dict(rust=plan["rust_image"], javascript=plan["helper_image"])
    tool_image = images[task["language"]]
    report = dict(task=task["id"], family=task["family"], task_sha256=fingerprint(task), passed=False,
                  controller_cleanup_confirmed=False, workspace_cleanup_confirmed=False)
    workspace = bridge = supervisor = None
    started = time.monotonic()
    deadline = started + REDIRECT["wall_seconds"]
    try:
        workspace = Workspace(Docker(plan["docker"]), plan["helper_image"], directory, **workspace_bounds(plan))
        workspace.seed(source)
        bridge = NativeBridge(Path(plan["native_controller"]), directory, plan["model"],
                              REDIRECT["max_requests"], REDIRECT["token_threshold"], deadline,
                              timeout=controller_timeout(plan))
        report["controller_timeout_seconds"] = bridge.timeout
        memory = ([docker_execution_memory(workspace_executable=True)]
                  if plan.get("execution_context_profile") == "docker_workspace_v1" else [])
        supervisor = RedirectHandoff(workspace, plan["worker_image"], task, source, bridge.complete,
                                     lambda: read_receipt(directory / "inference/budget.json"), model=plan["model"],
                                     requests=REDIRECT["max_requests"], tokens=REDIRECT["token_threshold"],
                                     deadline=deadline, tool_image=tool_image, parent_memory=memory)
        supervisor.worker_options = {**worker_options(plan), **worker_limits(plan), **worker_wait(plan)}
        report["scenario"] = supervisor.run()
        report["model_action_trace"] = bridge.action_trace
        report["last_provider_error_kind"] = bridge.last_error_kind
        bridge.close()
        bridge = None
        report["controller_cleanup_confirmed"] = True
        workspace.export(directory / "submission", exclude_build_outputs=True)
        report["grading"] = grade_submission(task, directory / "submission", images, docker=plan["docker"],
                                             facts=report["scenario"]["facts"])
        budget = report["scenario"]["shared_budget"]
        report["budget"] = budget
        report["real_model_requests"] = budget.get("requests")
        report["model_evidence"] = model_completion_evidence(directory / "inference", budget, plan["model"])
        report["route_evidence"] = attempted_route_evidence(directory / "inference", budget, plan["model"],
                                                            "low", "low", "hrns-strict-v1")
        final = report["scenario"]["final_result"] or {}
        report["claimed_status"] = final.get("status")
        report["passed"] = (report["grading"]["decision"] == "pass" and final.get("status") == "completed"
                            and supervisor.attempts[-1].get("transport", {}).get("exit_code") == 0
                            and report["model_evidence"]["all_requests_match"] is True
                            and report["route_evidence"]["all_requests_match"] is True)
    except Exception as error:
        report["error_type"] = type(error).__name__
    finally:
        if supervisor is not None and "scenario" not in report:
            report["attempts"] = supervisor.attempts
            report["checkpoint"] = supervisor.checkpoint
        if bridge is not None:
            report["last_provider_error_kind"] = bridge.last_error_kind
            try:
                bridge.close()
                report["controller_cleanup_confirmed"] = True
            except Exception:
                pass
        if workspace is not None:
            try:
                workspace.close()
                report["workspace_cleanup_confirmed"] = workspace.closed
            except Exception:
                pass
        report["wall_seconds"] = time.monotonic() - started
        if not report["controller_cleanup_confirmed"] or not report["workspace_cleanup_confirmed"]:
            report["passed"] = False
        (directory / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    report["claim_vs_grader"] = claim_vs_grader(report.get("claimed_status"), report.get("grading", {}).get("decision"))
    qualified = (report.get("error_type") is None and report["controller_cleanup_confirmed"]
                 and report["workspace_cleanup_confirmed"]
                 and report.get("model_evidence", {}).get("all_requests_match") is True
                 and report.get("route_evidence", {}).get("all_requests_match") is True
                 and report.get("budget", {}).get("estimated") is False
                 and report.get("last_provider_error_kind") not in ("auth", "usage_pause"))
    injected = report.get("scenario", {}).get("facts", {}).get("injection_applied") is True
    report["quality_decision"] = (("pass" if report["passed"] else "fail") if injected else "not_exercised") if qualified else "inconclusive"
    return report, qualified


def summarize(runs):
    rows = []
    for run in runs:
        memory = run.get("worker", {}).get("memory", {}) if isinstance(run.get("worker"), dict) else {}
        rows.append(dict(task=run["task"], family=run.get("family"), quality=run.get("quality_decision"),
                         grader=run.get("grading", {}).get("decision"), claimed=run.get("claimed_status"),
                         claim_vs_grader=run.get("claim_vs_grader"), requests=run.get("real_model_requests"),
                         tokens=run.get("budget", {}).get("tokens"),
                         tree_rss_peak_kib=memory.get("tree_rss_peak_kib") if memory.get("complete") else None,
                         error_type=run.get("error_type")))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("new report path required; preserve previous attempts")
    plan = json.loads(args.plan.read_text())
    try:
        tasks = validate(plan)
    except (ValueError, KeyError, StopIteration) as error:
        parser.error(f"invalid practice plan: {error}")
    if digest(plan["native_controller"]) != plan["native_controller_sha256"]:
        parser.error("native controller fingerprint mismatch")
    for name, value in plan["source_sha256"].items():
        if digest(Path(__file__).resolve().parents[1] / name) != value:
            parser.error("evaluator source changed after registration: " + name)
    directory = Path(tempfile.mkdtemp(prefix="hrns-practice-", dir="/tmp")).resolve()
    report = dict(kind=KIND, plan_sha256=digest(args.plan), protected_directory=str(directory), runs=[],
                  formal_comparison_eligible=False)
    for index, task in enumerate(tasks):
        target = directory / f"s{index}"
        if task["family"] == "interrupt-redirect":
            run, qualified = run_redirect(plan, task, target)
        else:
            run, qualified = run_single(plan, task, target)
        report["runs"].append(run)
        report["summary"] = summarize(report["runs"])
        args.output.write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps(report["summary"][-1]), flush=True)
        if not qualified:
            report["stopped_for_unqualified_measurement_or_safety"] = True
            break
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
