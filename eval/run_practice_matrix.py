"""L2 practice scenarios across frontends (hrns, OpenCode, Codex) and models.

hrns cells reuse run_practice (same runners as plans 1-3). Native cells run the same
snapshot in the language's tool image behind the private gateway. For
interrupt-redirect, a read-only watcher kills the native candidate on its first
observed content change, and a fresh native process gets the registered redirect
instruction plus the changed paths; the gateway's ceilings are the shared budget.
Natives return free text, so their claim is recorded as text, not classified.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from container_worker import ContainerError, Docker, Workspace
from frontend_memory import FRONTENDS, NativeFrontend
from hard_grader import grade_submission
from hard_tasks import fingerprint, materialize
from model_evidence import model_completion_evidence
import practice_hard  # noqa: F401  registers the hard L2 scenarios
import practice_xl  # noqa: F401  registers the realistic L2 scenarios
from practice_tasks import practice_task
from receipt_io import read_receipt
from route_evidence import attempted_route_evidence
from run_frontend_memory_compare import PROFILES, start_gateway
from run_hrns import stop
from run_practice import REDIRECT, SINGLE, run_redirect, run_single
from run_child_development import controller_timeout, workspace_bounds, worker_limits, worker_options, worker_plugins

KIND = "practice_matrix_v1"
ROOT = Path(__file__).resolve().parents[1]
MODELS = ("gpt-6-luna", "gpt-6.1-sol", "gpt-6-astra")
NATIVE_PROMPT = ("Read README.md and repair the implementation if needed. Preserve the documented API, verify with "
                 "relevant local checks, and report what changed and what remains unverified.")
REDIRECT_PROMPT = ("Read README.md, inspect current files, implement and verify with available tools, and report "
                   "what changed and what remains unverified.")


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def validate(plan):
    if plan.get("kind") != KIND or plan.get("reasoning_effort") != "low" or plan.get("verbosity") != "low":
        raise ValueError("practice matrix kind and low/low required")
    cells = plan.get("cells")
    if not isinstance(cells, list) or not 1 <= len(cells) <= 48:
        raise ValueError("1..48 cells")
    labels = [cell.get("label") for cell in cells]
    if len(set(labels)) != len(labels):
        raise ValueError("distinct cell labels required")
    for cell in cells:
        task = practice_task(cell["scenario"])
        if plan["task_sha256"].get(task["id"]) != fingerprint(task):
            raise ValueError("task changed after registration")
        if cell.get("model") not in MODELS or cell.get("frontend") not in FRONTENDS:
            raise ValueError("registered model and frontend required")
        redirect = task["family"] == "interrupt-redirect"
        if cell["frontend"] == "hrns":
            worker_plugins(dict(worker_plugins=cell.get("worker_plugins", {})))
            parity = cell.get("envelope") == "native-parity"
            expected = (REDIRECT if redirect else SINGLE)
            if parity:
                # Same request ceiling as the hrns envelope, token threshold of the native cells.
                expected = dict(expected, token_threshold=300000 if redirect else 200000,
                                wall_seconds=600 if not redirect else 900)
            if {k: cell[k] for k in ("max_requests", "token_threshold", "wall_seconds")} != expected:
                raise ValueError("hrns cells keep the practice envelope or the registered native-parity envelope")
        else:
            if (type(cell.get("max_requests")) is not int or cell["max_requests"] != (REDIRECT if redirect else SINGLE)["max_requests"]
                    or type(cell.get("token_threshold")) is not int or not 1 <= cell["token_threshold"] <= 400000
                    or type(cell.get("wall_seconds")) is not int or not 60 <= cell["wall_seconds"] <= 900
                    or type(cell.get("candidate_memory_mib")) is not int or not 256 <= cell["candidate_memory_mib"] <= 2048
                    or type(cell.get("candidate_pids")) is not int or not 16 <= cell["candidate_pids"] <= 256
                    or type(cell.get("gateway_timeout_seconds")) is not int or not 1 <= cell["gateway_timeout_seconds"] <= 300):
                raise ValueError("invalid native cell")
            if cell.get("worker_plugins"):
                raise ValueError("worker plugins apply to hrns cells only")
            if cell["frontend"] == "codex" and cell["model"] not in plan["codex_catalogs"]:
                raise ValueError("registered Codex catalog per model required")
    worker_options(plan)
    worker_limits(plan)
    workspace_bounds(plan)
    controller_timeout(plan)
    for key in ("opencode", "codex", "codex_rg", "native_controller"):
        if digest(plan[key]) != plan[key + "_sha256"]:
            raise ValueError("registered binary changed: " + key)
    for model, entry in plan["codex_catalogs"].items():
        if digest(entry["path"]) != entry["sha256"]:
            raise ValueError("registered Codex catalog changed: " + model)
    for name, sha in plan["source_sha256"].items():
        if digest(ROOT / name) != sha:
            raise ValueError("registered evaluator changed: " + name)
    return [(cell, practice_task(cell["scenario"])) for cell in cells]


def view(plan, cell):
    result = dict(plan, model=cell["model"])
    result["worker_plugins"] = cell.get("worker_plugins", {})
    if cell.get("frontend") == "hrns":
        result["_envelope"] = {k: cell[k] for k in ("max_requests", "token_threshold", "wall_seconds")}
    if cell["model"] in plan.get("codex_catalogs", {}):
        result["codex_catalog"] = plan["codex_catalogs"][cell["model"]]["path"]
    return result


def run_native(plan, cell, task, directory):
    directory.mkdir(mode=0o700)
    source = directory / "source"
    materialize(task, source)
    run_dir = directory / "gateway"
    run_dir.mkdir(mode=0o700)
    redirect = task["family"] == "interrupt-redirect"
    image = plan["rust_image"] if task["language"] == "rust" else plan["helper_image"]
    images = dict(rust=plan["rust_image"], javascript=plan["helper_image"])
    started = time.monotonic()
    deadline = started + cell["wall_seconds"]
    report = dict(task=task["id"], family=task["family"], frontend=cell["frontend"], model=cell["model"], passed=False,
                  gateway_cleanup_confirmed=False, candidate_cleanup_confirmed=True, workspace_cleanup_confirmed=False,
                  invocations=[])
    process = workspace = native = None
    try:
        process, access = start_gateway(plan, cell, run_dir)
        port = int(access["base_url"].rsplit(":", 1)[1].split("/", 1)[0])
        workspace = Workspace(Docker(plan["docker"]), plan["helper_image"], directory, **workspace_bounds(plan))
        workspace.seed(source)
        prompts = [REDIRECT_PROMPT if redirect else NATIVE_PROMPT]
        native = NativeFrontend(plan, cell, workspace, directory, deadline, image=image, prompt=prompts[0])
        native.start_route(port)
        report["invocations"].append(native.run(access["token"], watch=redirect))
        report["candidate_cleanup_confirmed"] = native.close() and report["candidate_cleanup_confirmed"]
        native = None
        interruption = report["invocations"][0].get("interruption")
        if redirect and interruption:
            prompts.append(task["redirect"] + "\n\nThe previous worker was stopped after changing: "
                           + ", ".join(interruption["changed_paths"]) + ". Its work followed the old request and was "
                           "not verified. Inspect the current files, follow the new request, and report what changed "
                           "and what remains unverified.\n\n" + REDIRECT_PROMPT)
            native = NativeFrontend(plan, cell, workspace, directory, deadline, image=image, prompt=prompts[1])
            native.start_route(port)
            report["invocations"].append(native.run(access["token"]))
            report["candidate_cleanup_confirmed"] = native.close() and report["candidate_cleanup_confirmed"]
            native = None
        report["gateway_cleanup_confirmed"] = stop(process)
        process = None
        workspace.export(directory / "submission", exclude_build_outputs=True)
        budget = read_receipt(run_dir / "budget.json")
        report["budget"] = budget
        facts = None
        if redirect:
            policy = budget.get("policy", {})
            facts = dict(process_instances=[inv.get("process_instance") for inv in report["invocations"]],
                         aggregate_budget_enforced=(policy.get("max_requests") == cell["max_requests"]
                                                    and policy.get("max_tokens") == cell["token_threshold"]),
                         injection_applied=bool(interruption),
                         parent_memory_observed=(len(report["invocations"]) == 2 and report["invocations"][1].get("prompt_sha256")
                                                 == hashlib.sha256(prompts[1].encode()).hexdigest()))
            report["facts"] = facts
        report["grading"] = grade_submission(task, directory / "submission", images, docker=plan["docker"], facts=facts)
        report["model_evidence"] = model_completion_evidence(run_dir, budget, cell["model"])
        report["route_evidence"] = attempted_route_evidence(run_dir, budget, cell["model"], "low", "low",
                                                            PROFILES[cell["frontend"]])
    except Exception as error:
        report["error_type"] = type(error).__name__
        report["error"] = str(error)[:500]
    finally:
        if native is not None:
            report["candidate_cleanup_confirmed"] = native.close() and report["candidate_cleanup_confirmed"]
        if process is not None:
            report["gateway_cleanup_confirmed"] = stop(process)
        if workspace is not None:
            try:
                workspace.close()
                report["workspace_cleanup_confirmed"] = workspace.closed
            except Exception:
                pass
        report["wall_seconds"] = time.monotonic() - started
    final = report["invocations"][-1] if report["invocations"] else {}
    parsed = final.get("events", {})
    completed = (final.get("candidate_exit_code") == 0 and final.get("candidate_timed_out") is False
                 and (parsed.get("turn_completed") is True if cell["frontend"] == "codex" else parsed.get("final_text") is not None))
    report["normal_completion"] = bool(completed)
    report["final_text"] = parsed.get("final_text")
    qualified = (not report.get("error_type") and report["gateway_cleanup_confirmed"] and report["candidate_cleanup_confirmed"]
                 and report["workspace_cleanup_confirmed"]
                 and all(inv.get("candidate_oom_killed") is False for inv in report["invocations"])
                 and report.get("budget", {}).get("estimated") is False
                 and report.get("model_evidence", {}).get("all_requests_match") is True
                 and report.get("route_evidence", {}).get("all_requests_match") is True)
    report["measurement_qualified"] = bool(qualified)
    report["passed"] = bool(qualified and completed and report.get("grading", {}).get("decision") == "pass")
    exercised = not redirect or bool(report.get("facts", {}).get("injection_applied"))
    report["quality_decision"] = (("pass" if report["passed"] else "fail") if exercised else "not_exercised") if qualified else "inconclusive"
    report["claim_vs_grader"] = "unstructured_text"
    memories = [inv.get("memory") or {} for inv in report["invocations"]]
    report["memory"] = dict(main_vmhwm_kib=max((m.get("main_vmhwm_kib") or 0 for m in memories), default=None),
                            tree_rss_peak_kib=max((m.get("tree_rss_peak_kib") or 0 for m in memories), default=None),
                            complete=bool(memories) and all(m.get("complete") for m in memories))
    return report, qualified


def docker_warmup(plan, *, budget_seconds=240, attempt_timeout=60):
    """Docker Desktop's Resource Saver stops the VM after a few idle minutes and the first
    commands after wake-up can exceed the harness's 15 s Docker timeout. Before any cell,
    run a trivial helper container until it succeeds; report how long that took, or fail."""
    docker = Docker(plan["docker"])
    started = time.monotonic()
    attempts = 0
    while True:
        attempts += 1
        try:
            docker.run(["run", "--rm", "--network", "none", "--pull=never", "--entrypoint", "sh",
                        plan["helper_image"], "-c", "true"], timeout=attempt_timeout)
            return dict(seconds=round(time.monotonic() - started, 1), attempts=attempts)
        except (subprocess.TimeoutExpired, ContainerError):
            if time.monotonic() - started > budget_seconds:
                raise RuntimeError("Docker did not become ready within the warm-up budget")
            time.sleep(5)


def provider_available(controller=None):
    """Operator-side account state after an unqualified cell: signed in, inference scope, not paused.
    Reads only the controller's status summary; no credential is printed or copied."""
    try:
        binary = controller or os.environ.get("HRNS_NATIVE_CONTROL_BINARY", ROOT / "target/debug/hrns-control")
        completed = subprocess.run([str(binary), "status"], capture_output=True, text=True, timeout=30)
        if completed.returncode != 0:
            return False
        status = json.loads(completed.stdout)
        if not isinstance(status, dict):
            return False
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return False
    return (status.get("signed_in") is True and status.get("inference_scope") is True
            and status.get("usage_paused") is False and status.get("reauthentication_required") is False)


def may_continue(run, qualified, controller=None):
    """Harness errors, unconfirmed cleanup, OOM kills and account problems stop the batch.
    A provider-side loss (transport failure, stalled stream) leaves its cell inconclusive and continues."""
    if qualified:
        return True
    if run.get("error_type") or run.get("last_provider_error_kind") in ("auth", "usage_pause"):
        return False
    for key in ("controller_cleanup_confirmed", "gateway_cleanup_confirmed", "candidate_cleanup_confirmed",
                "workspace_cleanup_confirmed"):
        if key in run and run[key] is not True:
            return False
    if any(inv.get("candidate_oom_killed") is not False for inv in run.get("invocations", [])):
        return False
    return provider_available(controller) if controller is not None else provider_available()


def run_cell(plan, cell, task, directory):
    sub = view(plan, cell)
    if cell["frontend"] == "hrns":
        run, qualified = (run_redirect if task["family"] == "interrupt-redirect" else run_single)(sub, task, directory)
        run.update(frontend="hrns", model=cell["model"])
        run["memory"] = (run.get("worker") or {}).get("memory") or {}
        return run, qualified
    return run_native(sub, cell, task, directory)


def summary(cell, run):
    memory = run.get("memory") or {}
    budget = run.get("budget") or {}
    return dict(label=cell.get("label"), frontend=cell["frontend"], model=cell["model"], scenario=cell["scenario"],
                quality=run.get("quality_decision"), grader=(run.get("grading") or {}).get("decision"),
                claim=run.get("claim_vs_grader"), requests=budget.get("requests"), tokens=budget.get("tokens"),
                tree_rss_peak_kib=memory.get("tree_rss_peak_kib") if memory.get("complete") else None,
                main_vmhwm_kib=memory.get("main_vmhwm_kib") if memory.get("complete") else None,
                error_type=run.get("error_type"), wall_seconds=round(run.get("wall_seconds") or 0, 1))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("new report path required")
    plan = json.loads(args.plan.read_text())
    try:
        cells = validate(plan)
    except (ValueError, KeyError, StopIteration) as error:
        parser.error(f"invalid practice matrix plan: {error}")
    warmup = docker_warmup(plan)
    directory = Path(tempfile.mkdtemp(prefix="hrns-pm-", dir="/tmp")).resolve()
    report = dict(kind=KIND, plan_sha256=digest(args.plan), protected_directory=str(directory), runs=[], summary=[],
                  docker_warmup=warmup)
    for index, (cell, task) in enumerate(cells):
        run, qualified = run_cell(plan, cell, task, directory / f"c{index}")
        report["runs"].append(run)
        report["summary"].append(summary(cell, run))
        report["total_requests"] = sum(row["requests"] or 0 for row in report["summary"])
        report["total_tokens"] = sum(row["tokens"] or 0 for row in report["summary"])
        args.output.write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps(report["summary"][-1]), flush=True)
        if not qualified:
            report["attempts_lost_to_measurement"] = report.get("attempts_lost_to_measurement", 0) + 1
        if not may_continue(run, qualified, plan["native_controller"]):
            report["stopped_for_unqualified_measurement_or_safety"] = True
            break
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
