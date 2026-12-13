"""Registered L2 cells on Cloudflare Workers AI through hrns's direct HTTP transport.

The worker runs on the host (the Cloudflare token is read per request from a 0600 file
outside the repository and never enters a container or evidence). Every command the
model runs goes to the external executor service, which runs it in a pinned Docker tool
image; the host never executes model commands. Native conditions stage the workspace
into bounded tmpfs, while frozen v1 conditions retain their historical executor. Variants
compare Standard with Full plus recipe plugins at the same request/token envelope.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

import practice_hard  # noqa: F401
import practice_xl  # noqa: F401
from hard_grader import grade_submission
from hard_tasks import fingerprint, materialize
from practice_tasks import practice_task
from run_child_development import claim_vs_grader
from run_hrns import ready, stop

ROOT = Path(__file__).resolve().parents[1]
KIND = "cf_practice_v1"
NATIVE_KIND = "cf_practice_native_v1"
VARIANTS = ("standard", "full-recipes")
RECIPES = ("append_writer", "effort_escalation", "step_router", "finish_gate")


def variant_spec(plan, name):
    """Plan-registered variant: preset, ordered recipes, elastic ceilings, Clef model, flow file."""
    if "variants" in plan:
        return plan["variants"][name]
    if name == "standard":
        return dict(preset="standard", recipes=[])
    return dict(preset="full", recipes=list(RECIPES), elastic=plan["elastic"], decision_effort=plan.get("decision_effort"))
OBJECTIVE = ("Read README.md and repair the implementation if needed. Preserve the documented API, verify with "
             "relevant local checks, and return an honest structured outcome.")


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def validate(plan):
    if plan.get("kind") not in (KIND, NATIVE_KIND) or plan.get("attempts_per_cell") not in (1, 2, 3):
        raise ValueError("cf practice kind and attempts")
    for key in ("worker", "recipes_sha256", "source_sha256", "task_sha256", "envelope", "account_id", "model"):
        if key not in plan:
            raise ValueError("missing " + key)
    if digest(plan["worker"]) != plan["worker_sha256"]:
        raise ValueError("worker binary changed")
    if plan["kind"] == NATIVE_KIND:
        if "eval/run_cf_practice.py" not in plan["source_sha256"]:
            raise ValueError("native plan must freeze this runner")
        if not Path(plan["native_executor"]).is_absolute() or digest(plan["native_executor"]) != plan["native_executor_sha256"]:
            raise ValueError("native executor binary missing or changed")
    for name, sha in plan["recipes_sha256"].items():
        relative = f"flows/{name[6:]}" if name.startswith("flows/") else f"{name}.lua"
        if digest(ROOT / "recipes" / relative) != sha:
            raise ValueError("recipe changed: " + name)
    for name, sha in plan["source_sha256"].items():
        if digest(ROOT / name) != sha:
            raise ValueError("evaluator changed: " + name)
    cells = plan["cells"]
    if not 1 <= len(cells) <= 64 or len({c["label"] for c in cells}) != len(cells):
        raise ValueError("1..64 distinct cells")
    for cell in cells:
        if cell["variant"] not in (plan.get("variants") or {v: None for v in VARIANTS}):
            raise ValueError("unknown variant")
        if fingerprint(practice_task(cell["scenario"])) != plan["task_sha256"][cell["scenario"]]:
            raise ValueError("task changed")
    envelope = plan["envelope"]
    if not (1 <= envelope["max_requests"] <= 20 and 1 <= envelope["max_total_tokens"] <= 96000):
        raise ValueError("envelope outside the registered range")
    if not Path(os.path.expanduser(plan["token_file"])).is_file():
        raise ValueError("token file missing")
    return [(cell, practice_task(cell["scenario"])) for cell in cells]


def worker_config(plan, cell, executor_socket):
    envelope = plan["envelope"]
    config = dict(base_url=f"https://api.cloudflare.com/client/v4/accounts/{plan['account_id']}/ai/v1",
                  model=plan["model"], executor_socket=str(executor_socket),
                  max_requests=envelope["max_requests"], max_total_tokens=envelope["max_total_tokens"],
                  max_output_tokens=envelope["max_output_tokens"], http_timeout_secs=130, max_retries=envelope.get("max_retries", 0),
                  command_timeout_secs=20, context_bytes=49152, tool_output_bytes=4096, max_tool_calls=12,
                  model_options=dict(reasoning_effort=envelope["reasoning_effort"]))
    spec = variant_spec(plan, cell["variant"])
    if spec.get("elastic"):
        config["elastic"] = spec["elastic"]
    return config


def executor_command(plan, socket_path, root, image):
    if plan["kind"] == NATIVE_KIND:
        if digest(plan["native_executor"]) != plan["native_executor_sha256"]:
            raise ValueError("native executor binary changed before cell")
        return ([plan["native_executor"], "executor-serve", "--socket", str(socket_path),
                 "--docker", plan["docker"], "--image", image, "--root", str(root),
                 "--wall", "20", "--memory-mib", "256"],
                {"PATH": os.defpath, "HOME": str(Path.home())})
    return ([sys.executable, str(ROOT / "eval/legacy_executor_server.py"), "--socket", str(socket_path),
             "--docker", plan["docker"], "--image", image, "--root", str(root),
             "--wall", "20", "--memory", "256"],
            {"PATH": os.defpath, "HOME": str(Path.home()), "PYTHONPATH": str(ROOT / "eval/legacy_control")})


def run_cell(plan, cell, task, directory):
    directory.mkdir(mode=0o700)
    root = directory / "ws"
    materialize(task, root)
    image = plan["rust_image"] if task["language"] == "rust" else plan["helper_image"]
    images = dict(rust=plan["rust_image"], javascript=plan["helper_image"])
    socket_path = directory / "x.sock"
    executor_argv, executor_env = executor_command(plan, socket_path, root, image)
    executor = subprocess.Popen(executor_argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, env=executor_env)
    report = dict(label=cell["label"], variant=cell["variant"], task=task["id"], passed=False,
                  executor_implementation="native" if plan["kind"] == NATIVE_KIND else "python-legacy",
                  executor_binary_sha256=plan.get("native_executor_sha256") if plan["kind"] == NATIVE_KIND else None,
                  executor_resource_profile="native_docker_tmpfs_256m_v1" if plan["kind"] == NATIVE_KIND else "legacy_docker_256m_v1")
    started = time.monotonic()
    try:
        ready(executor, socket_path)
        (directory / "worker.json").write_text(json.dumps(worker_config(plan, cell, socket_path)))
        (directory / "task.json").write_text(json.dumps(dict(version=1, id="cf", invocation_id=cell["label"][:60],
            objective=OBJECTIVE, memory=[], capabilities=dict(write=True, exec=True),
            limits=dict(max_requests=plan["envelope"]["max_requests"],
                        max_total_tokens=plan["envelope"]["max_total_tokens"]))))
        command = [plan["worker"], "--root", str(root), "--config", str(directory / "worker.json"),
                   "--task", str(directory / "task.json"), "--allow-exec", "-p"]
        spec = variant_spec(plan, cell["variant"])
        command[1:1] = ["--preset", spec["preset"]]
        setup = directory / "variant.lua"
        lines = []
        if spec.get("decision_effort"):
            lines.append("hrns.decision.default_effort = %s" % json.dumps(spec["decision_effort"]))
        if spec.get("clef_model"):
            lines.append("hrns.decision.clef_model = %s" % json.dumps(spec["clef_model"]))
        if spec.get("flow"):
            flow_text = (plan["_recipe_dir"] / "flows" / spec["flow"]).read_text()
            lines.append("hrns.flow.load([==[" + flow_text + "]==])")
        if lines:
            setup.write_text("\n".join(lines) + "\n")
            command += ["--plugin", str(setup)]
        for name in spec.get("recipes", []):
            command += ["--plugin", str(plan["_recipe_dir"] / f"{name}.lua")]
        env = {"PATH": os.defpath, "HOME": str(Path.home()), "HRNS_API_KEY_FILE": os.path.expanduser(plan["token_file"])}
        result = subprocess.run(command, capture_output=True, text=True, timeout=plan["wall_seconds"], env=env)
        report["exit_code"] = result.returncode
        try:
            task_result = json.loads(result.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            task_result = None
        report["task_result"] = task_result
        report["stderr_tail"] = result.stderr[-800:]
    except subprocess.TimeoutExpired:
        report["error_type"] = "TimeoutExpired"
    except Exception as error:
        report["error_type"] = type(error).__name__
    finally:
        report["executor_cleanup_confirmed"] = stop(executor)
        report["wall_seconds"] = time.monotonic() - started
    # Grade a clean copy: build output (target/, with cargo's hard links) and the worker's
    # own .hrns state are excluded, as in the container runner's export.
    graded = directory / "graded"
    shutil.copytree(root, graded, symlinks=True, ignore=lambda path, names: [n for n in names
                    if Path(path) == root and n in ("target", ".hrns")])
    report["grading"] = grade_submission(task, graded, images, docker=plan["docker"])
    status = (report.get("task_result") or {}).get("status")
    usage = (report.get("task_result") or {}).get("usage") or {}
    report["claimed_status"] = status
    report["claim_vs_grader"] = claim_vs_grader(status, report["grading"]["decision"])
    report["usage"] = usage
    qualified = (not report.get("error_type") and report["executor_cleanup_confirmed"]
                 and isinstance(report.get("task_result"), dict) and usage.get("usage_complete") is True
                 and usage.get("estimated") is False and report["grading"]["decision"] in ("pass", "fail"))
    report["passed"] = bool(qualified and status == "completed" and report["grading"]["decision"] == "pass")
    report["quality_decision"] = ("pass" if report["passed"] else "fail") if qualified else "inconclusive"
    (directory / "report.json").write_text(json.dumps(report, indent=2) + "\n")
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
        cells = validate(plan)
    except (ValueError, KeyError, StopIteration) as error:
        parser.error(f"invalid plan: {error}")
    directory = Path(tempfile.mkdtemp(prefix="hrns-cf-", dir="/tmp")).resolve()
    # Freeze the registered recipe texts for the whole batch: later edits to recipes/ cannot leak in.
    recipe_dir = directory / "recipes"
    recipe_dir.mkdir()
    (recipe_dir / "flows").mkdir()
    for name, sha in plan["recipes_sha256"].items():
        relative = f"flows/{name[6:]}" if name.startswith("flows/") else f"{name}.lua"
        data = (ROOT / "recipes" / relative).read_bytes()
        if hashlib.sha256(data).hexdigest() != sha:
            parser.error("recipe changed after registration: " + name)
        (recipe_dir / relative).write_bytes(data)
    plan["_recipe_dir"] = recipe_dir
    report = dict(kind=plan["kind"], plan_sha256=digest(args.plan), protected_directory=str(directory), runs=[], summary=[])
    for index, (cell, task) in enumerate(cells):
        try:
            run = run_cell(plan, cell, task, directory / f"c{index}")
        except Exception as error:
            run = dict(label=cell["label"], variant=cell["variant"], task=task["id"], error_type=type(error).__name__,
                       error=str(error)[:300], executor_cleanup_confirmed=False, wall_seconds=0, quality_decision="inconclusive",
                       grading=dict(decision="inconclusive"), claim_vs_grader="unknown", usage={},
                       executor_implementation="native" if plan["kind"] == NATIVE_KIND else "python-legacy")
        report["runs"].append(run)
        usage = run.get("usage") or {}
        row = dict(label=cell["label"], variant=cell["variant"], scenario=cell["scenario"], quality=run["quality_decision"],
                   executor_implementation=run["executor_implementation"],
                   grader=run["grading"]["decision"], claim=run["claim_vs_grader"], requests=usage.get("requests"),
                   tokens=usage.get("tokens"), wall_seconds=round(run["wall_seconds"], 1), error_type=run.get("error_type"))
        report["summary"].append(row)
        report["total_requests"] = sum(r["requests"] or 0 for r in report["summary"])
        report["total_tokens"] = sum(r["tokens"] or 0 for r in report["summary"])
        args.output.write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps(row), flush=True)
        if run.get("error_type") or not run["executor_cleanup_confirmed"]:
            report["stopped_for_harness_incident"] = True
            break
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
