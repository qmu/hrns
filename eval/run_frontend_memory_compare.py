"""One registered same-model comparison of hrns memory levels against native OpenCode and Codex.

Every cell runs the same frozen working-set task with the same model, effort,
verbosity, request count and token threshold through the private gateway or the
native controller, in the same Docker host, with the same pid-namespace memory
sampler. One attempt per cell; every outcome is retained. Contextual comparison:
prompts, tools and controllers differ between frontends, so this measures the
distance in memory and outcome, not a causal effect of one component.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import time

from container_worker import Docker, Workspace
from frontend_memory import FRONTENDS, NativeFrontend
from hard_tasks import TASKS, fingerprint as task_fingerprint, materialize
from hard_grader import grade_submission
from model_evidence import model_completion_evidence
from receipt_io import read_receipt
from route_evidence import attempted_route_evidence
from run_child_development import run_task as run_hrns_task, worker_limits
from run_hrns import ready, stop

ROOT = Path(__file__).resolve().parents[1]
PROFILES = dict(opencode='opencode-native-v1', codex='codex-native-v1')


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def validate(plan):
    if (plan.get("kind") != "frontend_memory_compare_v1" or plan.get("model") != "gpt-6-luna"
            or plan.get("reasoning_effort") != "low" or plan.get("verbosity") != "low"
            or plan.get("attempts_per_cell") != 1):
        raise ValueError("invalid registered comparison envelope")
    cells = plan.get("cells")
    if not isinstance(cells, list) or not 1 <= len(cells) <= 12:
        raise ValueError("1..12 registered cells required")
    for cell in cells:
        if (cell.get("frontend") not in FRONTENDS or cell.get("task") not in plan["task_sha256"]
                or type(cell.get("max_requests")) is not int or not 1 <= cell["max_requests"] <= 12
                or type(cell.get("token_threshold")) is not int or not 1 <= cell["token_threshold"] <= 200000
                or type(cell.get("wall_seconds")) is not int or not 60 <= cell["wall_seconds"] <= 900):
            raise ValueError("invalid registered cell")
        if cell["frontend"] == "hrns":
            if cell["token_threshold"] > 48000 or cell["wall_seconds"] > 180:
                raise ValueError("hrns cells keep the frozen child calibration envelope")
            worker_limits(cell)
        elif (type(cell.get("candidate_memory_mib")) is not int or not 256 <= cell["candidate_memory_mib"] <= 2048
              or type(cell.get("candidate_pids")) is not int or not 16 <= cell["candidate_pids"] <= 256
              or type(cell.get("gateway_timeout_seconds", 30)) is not int
              or not 1 <= cell.get("gateway_timeout_seconds", 30) <= 300):
            raise ValueError("invalid registered native limits")
    for key in ("opencode", "codex", "codex_rg", "codex_catalog", "native_controller"):
        if digest(plan[key]) != plan[key + "_sha256"]:
            raise ValueError("registered binary changed")
    for name, sha in plan["source_sha256"].items():
        if digest(ROOT / name) != sha:
            raise ValueError("registered evaluator changed")
    tasks = {}
    for name, sha in plan["task_sha256"].items():
        task = next(task for task in TASKS if task["id"] == name)
        if task_fingerprint(task) != sha:
            raise ValueError("task changed after registration")
        tasks[name] = task
    return tasks


def start_gateway(plan, cell, directory):
    if digest(plan['native_controller'])!=plan['native_controller_sha256']:
        raise ValueError('registered native controller changed')
    command = [plan['native_controller'],'gateway', "--run-dir", str(directory),
               "--model", plan["model"], "--effort", "low", "--verbosity", "low",
               "--request-profile", PROFILES[cell["frontend"]], "--max-requests", str(cell["max_requests"]),
               "--max-tokens", str(cell["token_threshold"]), "--timeout", str(cell.get("gateway_timeout_seconds", 30))]
    with (directory.parent / "gateway.log").open("xb") as log:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log, stderr=log)
    try:
        ready(process, directory / "http-access.json")
        access=read_receipt(directory/'http-access.json')
        if access.get('delivery')!='buffered_client_events' or access.get('request_profile')!=PROFILES[cell['frontend']]:
            raise ValueError('native gateway profile/delivery receipt required')
        return process,access
    except BaseException:
        stop(process);raise


def hrns_plan(plan, cell):
    sub = {key: plan[key] for key in ("model", "reasoning_effort", "verbosity", "docker", "helper_image",
                                      "worker_image", "worker_sha256", "rust_image", "native_controller",
                                      "native_controller_sha256")}
    sub.update(max_requests_per_task=cell["max_requests"], token_threshold_per_task=cell["token_threshold"],
               wall_seconds_per_task=cell["wall_seconds"], execution_context_profile="docker_workspace_v1",
               worker_limits=worker_limits(cell), memory_observer=True)
    return sub


def run_native(plan, cell, task, directory, *, gateway=start_gateway, stop_gateway=stop, grade=grade_submission):
    source = directory / "source"
    materialize(task, source)
    run_dir = directory / "gateway"
    run_dir.mkdir(mode=0o700)
    started = time.monotonic()
    report = dict(passed=False, gateway_cleanup_confirmed=False, candidate_cleanup_confirmed=False,
                  workspace_cleanup_confirmed=False,inference_controller='native')
    process = workspace = native = None
    try:
        process, access = gateway(plan, cell, run_dir)
        port = int(access["base_url"].rsplit(":", 1)[1].split("/", 1)[0])
        workspace = Workspace(Docker(plan["docker"]), plan["helper_image"], directory)
        workspace.seed(source)
        native = NativeFrontend(plan, cell, workspace, directory, started + cell["wall_seconds"])
        native.start_route(port)
        report["invocation"] = native.run(access["token"])
        report["candidate_cleanup_confirmed"] = native.close()
        native = None
        report["gateway_cleanup_confirmed"] = stop_gateway(process)
        process = None
        workspace.export(directory / "submission")
        report["grading"] = grade(task, directory / "submission", dict(rust=plan["rust_image"], javascript=plan["helper_image"]),
                                  docker=plan["docker"], facts=None)
        inference=run_dir/'inference'
        budget = read_receipt(inference / "budget.json")
        report["budget"] = budget
        report["model_evidence"] = model_completion_evidence(inference, budget, plan["model"])
        report["route_evidence"] = attempted_route_evidence(inference, budget, plan["model"], "low", "low",
                                                            PROFILES[cell["frontend"]])
    except Exception as error:
        report["error_type"] = type(error).__name__
        report["error"] = str(error)[:500]
    finally:
        if native is not None:
            report["candidate_cleanup_confirmed"] = native.close()
        if process is not None:
            report["gateway_cleanup_confirmed"] = stop_gateway(process)
        if workspace is not None:
            try:
                workspace.close()
                report["workspace_cleanup_confirmed"] = workspace.closed
            except Exception:
                pass
        report["wall_seconds"] = time.monotonic() - started
        report['gateway_capability_removed']=not (run_dir/'http-access.json').exists()
        try:report['controller_unchanged']=digest(plan['native_controller'])==plan['native_controller_sha256']
        except OSError:report['controller_unchanged']=False
    invocation = report.get("invocation", {})
    parsed = invocation.get("events", {})
    completed = (invocation.get("candidate_exit_code") == 0 and invocation.get("candidate_timed_out") is False
                 and (parsed.get("turn_completed") is True if cell["frontend"] == "codex"
                      else parsed.get("final_text") is not None))
    report["normal_completion"] = bool(completed)
    report["artifact_accepted"] = report.get("grading", {}).get("decision") == "pass"
    qualified = (not report.get("error_type") and report["gateway_cleanup_confirmed"]
                 and report['gateway_capability_removed'] and report['controller_unchanged']
                 and report["candidate_cleanup_confirmed"] and report["workspace_cleanup_confirmed"]
                 and invocation.get("candidate_oom_killed") is False
                 and report.get("budget", {}).get("estimated") is False
                 and report.get("model_evidence", {}).get("all_requests_match") is True
                 and report.get("route_evidence", {}).get("all_requests_match") is True)
    report["measurement_qualified"] = bool(qualified)
    report["passed"] = bool(qualified and completed and report["artifact_accepted"])
    report["memory"] = invocation.get("memory")
    return report


def summarize(cell, report):
    budget = report.get("budget") or {}
    memory = report.get("memory") or {}
    return dict(frontend=cell["frontend"], task=cell["task"], label=cell.get("label"),
                worker_limits=cell.get("worker_limits"), max_requests=cell["max_requests"],
                token_threshold=cell["token_threshold"], passed=report.get("passed"),
                normal_completion=report.get("normal_completion"), artifact_accepted=report.get("artifact_accepted"),
                measurement_qualified=report.get("measurement_qualified"), error_type=report.get("error_type"),
                requests=budget.get("requests"), tokens=budget.get("tokens"),
                main_vmhwm_kib=memory.get("main_vmhwm_kib"), tree_rss_peak_kib=memory.get("tree_rss_peak_kib"),
                max_processes=memory.get("max_processes"), memory_samples=memory.get("samples"),
                memory_complete=memory.get("complete"), wall_seconds=report.get("wall_seconds"))


def hrns_report(result):
    worker = result.get("worker") or {}
    transport = worker.get("transport") or {}
    task_result = transport.get("task_result") or {}
    return dict(result, normal_completion=task_result.get("status") == "completed",
                artifact_accepted=(result.get("grading") or {}).get("decision") == "pass",
                measurement_qualified=(not result.get("error_type") and result.get("controller_cleanup_confirmed") is True
                                       and result.get("workspace_cleanup_confirmed") is True
                                       and (result.get("budget") or {}).get("estimated") is False
                                       and (result.get("model_evidence") or {}).get("all_requests_match") is True
                                       and (result.get("route_evidence") or {}).get("all_requests_match") is True),
                memory=worker.get("memory"))


def may_continue(report):
    """Quality failures continue; auth/usage, cleanup, harness or measurement incidents stop the batch."""
    if report.get("error_type") or not report.get("measurement_qualified"):
        return False
    return report.get("last_provider_error_kind") not in ("auth", "usage_pause")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("new report path required")
    plan = json.loads(args.plan.read_text())
    tasks = validate(plan)
    # Short private path: the native controller's Unix socket lives under each cell directory.
    runs = Path(tempfile.mkdtemp(prefix="hrns-frontend-", dir="/tmp")).resolve()
    report = dict(kind=plan["kind"], plan_sha256=digest(args.plan), started=time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                  protected_directory=str(runs), cells=[], stopped_early=None)
    for index, cell in enumerate(plan["cells"]):
        directory = runs / f"cell-{index}-{cell['frontend']}-{cell['task']}"
        if cell["frontend"] == "hrns":
            result = hrns_report(run_hrns_task(hrns_plan(plan, cell), tasks[cell["task"]], directory))
        else:
            directory.mkdir(mode=0o700)
            result = run_native(plan, cell, tasks[cell["task"]], directory)
            (directory / "report.json").write_text(json.dumps(result, indent=2, default=str) + "\n")
        report["cells"].append(summarize(cell, result))
        args.output.write_text(json.dumps(report, indent=2) + "\n")
        if not may_continue(result):
            report["stopped_early"] = dict(after_cell=index, reason="measurement or safety incident; remaining cells not run")
            args.output.write_text(json.dumps(report, indent=2) + "\n")
            break
    print(json.dumps(report["cells"], indent=1))


if __name__ == "__main__":
    main()
