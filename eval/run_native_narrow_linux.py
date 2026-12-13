"""One registered native OpenCode narrow-context reference on Linux; no retry.

Functional acceptance uses the unchanged independent grader. The source-read
decision is computed from the raw observer report by the registered v2 rule.
Contextual reference only: not a paired causal comparison with hrns.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import time

from container_worker import Docker, Workspace
from hard_tasks import TASKS, fingerprint as task_fingerprint, materialize
from hard_grader import grade_submission
from model_evidence import model_completion_evidence
from native_narrow_linux import LinuxNative, read_gate
from receipt_io import read_receipt
from route_evidence import attempted_route_evidence
from run_hrns import ready, stop

ROOT = Path(__file__).resolve().parents[1]
OPENCODE_NATIVE_PROFILE='opencode-native-v1'


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def validate(plan):
    expected = dict(kind="native_opencode_linux_narrow_v1", task="narrow-context", model="gpt-6-luna",
                    reasoning_effort="low", verbosity="low", max_requests=12, token_threshold=48000,
                    attempts_per_task=1, max_task_runs=1, source_read_limit_bytes=24576,
                    opencode_version="2.1.1")
    if any(plan.get(key) != value for key, value in expected.items()):
        raise ValueError("invalid registered native Linux envelope")
    if (type(plan.get("wall_seconds")) is not int or not 60 <= plan["wall_seconds"] <= 900
            or type(plan.get("candidate_memory_mib")) is not int or not 256 <= plan["candidate_memory_mib"] <= 2048
            or type(plan.get("candidate_pids")) is not int or not 16 <= plan["candidate_pids"] <= 256):
        raise ValueError("invalid registered native Linux limits")
    for key in ("opencode", "tracer", "gate", "native_controller"):
        if digest(plan[key]) != plan[key + "_sha256"]:
            raise ValueError("registered binary changed")
    for name, sha in plan["source_sha256"].items():
        if digest(ROOT / name) != sha:
            raise ValueError("registered evaluator changed")


def start_gateway(plan, directory):
    if digest(plan['native_controller'])!=plan['native_controller_sha256']:
        raise ValueError('registered native controller changed')
    command = [plan['native_controller'],'gateway', "--run-dir", str(directory),
               "--model", plan["model"], "--effort", "low", "--verbosity", "low",
               "--request-profile", OPENCODE_NATIVE_PROFILE, "--max-requests", str(plan["max_requests"]),
               "--max-tokens", str(plan["token_threshold"]), "--timeout", "30"]
    with (directory.parent / "gateway.log").open("xb") as log:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log, stderr=log)
    try:
        ready(process, directory / "http-access.json")
        access=read_receipt(directory/'http-access.json')
        if access.get('delivery')!='buffered_client_events' or access.get('request_profile')!=OPENCODE_NATIVE_PROFILE:
            raise ValueError('native gateway profile/delivery receipt required')
        return process,access
    except BaseException:
        stop(process);raise


def run(plan, task, directory, *, gateway=start_gateway, stop_gateway=stop, grade=grade_submission, evidence=True):
    directory.mkdir(mode=0o700)
    source = directory / "source"
    materialize(task, source)
    run_dir = directory / "gateway"
    run_dir.mkdir(mode=0o700)
    started = time.monotonic()
    deadline = started + plan["wall_seconds"]
    report = dict(task=task["id"], task_sha256=task_fingerprint(task), passed=False,
                  quality_decision="inconclusive", read_decision="inconclusive",
                  formal_comparison_eligible=False, gateway_cleanup_confirmed=False,
                  candidate_cleanup_confirmed=False, workspace_cleanup_confirmed=False,inference_controller='native')
    process = workspace = native = None
    try:
        process, access = gateway(plan, run_dir)
        port = int(access["base_url"].rsplit(":", 1)[1].split("/", 1)[0])
        workspace = Workspace(Docker(plan["docker"]), plan["helper_image"], directory)
        workspace.seed(source)
        native = LinuxNative(plan, workspace, directory, deadline)
        native.start_route(port)
        report["invocation"] = native.run(access["token"])
        report["candidate_cleanup_confirmed"] = native.close()
        native = None
        report["gateway_cleanup_confirmed"] = stop_gateway(process)
        process = None
        workspace.export(directory / "submission")
        observation = report["invocation"]["observer_report"]
        report["read_decision"] = read_gate(observation, plan["source_read_limit_bytes"])
        # Provisional observer facts are never handed to the grader as audited facts.
        report["grading"] = grade(task, directory / "submission", dict(rust=plan["rust_image"]),
                                  docker=plan["docker"], facts=dict(read_audit_complete=False, source_read_bytes=None))
        report["functional_artifact_accepted"] = report["grading"]["functional"].get("passed") is True
        if evidence:
            inference=run_dir/'inference'
            budget = read_receipt(inference / "budget.json")
            report["budget"] = budget
            report["model_evidence"] = model_completion_evidence(inference, budget, plan["model"])
            report["route_evidence"] = attempted_route_evidence(inference, budget, plan["model"], "low", "low",
                                                                OPENCODE_NATIVE_PROFILE)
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
        except (OSError,KeyError):report['controller_unchanged']=False
    invocation = report.get("invocation", {})
    qualified = (not report.get("error_type") and report["gateway_cleanup_confirmed"]
                 and (not evidence or (report['gateway_capability_removed'] and report['controller_unchanged']))
                 and report["candidate_cleanup_confirmed"] and report["workspace_cleanup_confirmed"]
                 and invocation.get("observer_timed_out") is False
                 and invocation.get("candidate_oom_killed") is False
                 and (not evidence or (report.get("budget", {}).get("estimated") is False
                      and report.get("model_evidence", {}).get("all_requests_match") is True
                      and report.get("route_evidence", {}).get("all_requests_match") is True)))
    functional = report.get("grading", {}).get("functional", {}).get("passed")
    if qualified and report["read_decision"] != "inconclusive" and functional in (True, False):
        report["passed"] = functional is True and report["read_decision"] == "pass"
        report["quality_decision"] = "pass" if report["passed"] else "fail"
    report["measurement_qualified"] = bool(qualified)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("new report path required")
    plan = json.loads(args.plan.read_text())
    try:
        validate(plan)
    except ValueError as error:
        parser.error(str(error))
    task = next(t for t in TASKS if t["id"] == plan["task"])
    if task_fingerprint(task) != plan["task_sha256"]:
        parser.error("registered task changed")
    directory = Path(tempfile.mkdtemp(prefix="hrns-native-linux-", dir="/tmp")).resolve()
    report = dict(kind=plan["kind"], plan_sha256=digest(args.plan), protected_directory=str(directory))
    try:
        report.update(run(plan, task, directory / "run"))
    finally:
        args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(dict(quality_decision=report.get("quality_decision"), read_decision=report.get("read_decision"),
        functional=report.get("functional_artifact_accepted"), requests=report.get("budget", {}).get("requests"),
        error_type=report.get("error_type"))))
    return 0 if report.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
