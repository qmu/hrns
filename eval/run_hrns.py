"""Bounded single development run; not a controlled three-agent campaign."""
import argparse
import hashlib
import json
import os
import re
import secrets
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from development import TASKS, materialize
from grader import grade
from scenarios import budget_evidence, compaction_evidence, run_stages, terminal_outcome, journal_events
from model_evidence import model_completion_evidence
from route_evidence import attempted_route_evidence
from recovery import hook, run_recovery
from recovery_capture import RecoveryCapture
from baseline_probe import capture, CaptureCleanupError, CaptureLimitExceeded
from vm_backend import execution_command as vm_execution_command, grade as vm_grade
from macos_client_sandbox import WorkerSandbox

from private_records import PrivateRecords


def ready(process, socket):
    deadline = time.monotonic() + 10
    while not socket.exists():
        if process.poll() is not None or time.monotonic() >= deadline:
            raise RuntimeError("controller did not become ready")
        time.sleep(0.05)


def stop(process, timeout=35):
    if process.poll() is None:
        process.terminate()
    try:
        process.wait(timeout=timeout)
        return True
    except subprocess.TimeoutExpired:
        process.kill()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            return False
        return False


def fingerprint(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def worker_boundary_observed(root):
    # A budget stop is still an isolated execution. Require the fresh trusted
    # worker journal rather than conflating isolation with task completion.
    try:
        return next(journal_events(root), {}).get("type") == "run_start"
    except (OSError, ValueError, TypeError, RecursionError):
        return False


def broker_command(args, inference, control):
    if not args.native_controller:
        raise ValueError('explicit native controller required; Python inference was retired')
    command = [str(args.native_controller), "serve", "--run-dir", str(inference),
               "--model", args.model, "--effort", "low", "--max-requests", str(args.max_requests),
               "--max-tokens", str(args.max_tokens)]
    if args.text_verbosity:
        command += ["--verbosity", args.text_verbosity]
    if args.auth_dir:
        command += ["--auth-dir", str(args.auth_dir)]
    return command


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", choices=[task["id"] for task in TASKS], required=True)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--image")
    parser.add_argument("--executor-backend", choices=["docker", "docker-external", "arm64-vm"], default="docker")
    parser.add_argument("--native-executor", type=Path, help="Full hrns binary for native Unix Docker execution")
    parser.add_argument("--vm-bundle", type=Path)
    parser.add_argument("--vm-zig", type=Path)
    parser.add_argument("--vm-node-runtime", type=Path)
    parser.add_argument("--client-boundary", choices=["none", "macos-seatbelt"], default="none")
    parser.add_argument("--docker", type=Path, default=Path("/usr/local/bin/docker"))
    parser.add_argument("--max-requests", type=int, default=8)
    parser.add_argument("--max-tokens", type=int, default=8000)
    parser.add_argument("--wall", type=int, default=120)
    parser.add_argument("--text-verbosity", choices=["low", "medium", "high"])
    parser.add_argument("--native-controller", type=Path, required=True,
                        help="explicit native OAuth/Unix controller; Python inference is retired")
    parser.add_argument("--auth-dir", type=Path, help="protected external credential directory")
    args = parser.parse_args()
    if not (1 <= args.max_requests <= 60 and 1 <= args.max_tokens <= 100000 and 1 <= args.wall <= 900):
        parser.error("run limits exceed development campaign bounds")
    task = next(task for task in TASKS if task["id"] == args.task)
    is_recovery = task.get("scenario", {}).get("kind") == "kill_and_resume"
    use_vm = args.executor_backend == "arm64-vm"
    native_docker = args.executor_backend == "docker"
    if native_docker and not args.native_executor:
        parser.error('native Docker requires --native-executor')
    if use_vm:
        if args.image or not all((args.vm_bundle, args.vm_zig, args.vm_node_runtime)):
            parser.error("arm64-vm requires vm-bundle, vm-zig and vm-node-runtime, and excludes image")
        for name in ("vm_bundle", "vm_zig", "vm_node_runtime"):
            setattr(args, name, getattr(args, name).resolve(strict=True))
    elif not args.image or any((args.vm_bundle, args.vm_zig, args.vm_node_runtime)):
        parser.error("docker requires image and excludes VM options")
    if native_docker and re.fullmatch(r'sha256:[0-9a-f]{64}',args.image) is None:
        parser.error('native Docker requires an installed local sha256 image ID')
    binary = args.binary.resolve(strict=True)
    binary_digest = fingerprint(binary)
    if args.native_controller:
        args.native_controller = args.native_controller.resolve(strict=True)
    if native_docker:
        args.native_executor = args.native_executor.resolve(strict=True)
        args.docker = args.docker.resolve(strict=True)
    if args.auth_dir:
        args.auth_dir = args.auth_dir.resolve(strict=True)
    directory = Path(tempfile.mkdtemp(prefix="hrns-dev-", dir="/tmp")).resolve()
    run = PrivateRecords(directory)
    root = directory / "workspace"
    materialize(task, root, stage=0 if task.get("stages") else None)
    inference, execution = directory / "inference", directory / "execution"
    inference.mkdir(mode=0o700)
    execution.mkdir(mode=0o700)
    broker_socket, executor_socket = inference / "inference.sock", execution / "exec.sock"
    nonce = secrets.token_hex(32) if is_recovery else None
    plugin = directory / "recovery.lua"
    if nonce:
        with os.fdopen(os.open(plugin, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as stream:
            stream.write(hook(nonce))
    run.save("worker.json", {
        "broker_socket": str(broker_socket), "executor_socket": str(executor_socket),
        "model": args.model, "model_options": {"reasoning_effort": "low", **(
            {"verbosity": args.text_verbosity} if args.text_verbosity else {})},
        "max_requests": args.max_requests, "max_total_tokens": args.max_tokens, "max_retries": 0,
        "command_timeout_secs": 10 if use_vm else 20,
    })
    control = Path(__file__).resolve().parent / "legacy_control"
    children = []
    started = time.monotonic()
    report = {"kind": "single_development_run", "agent": "hrns-standard", "task": task["id"],
              "model": args.model, "reasoning_effort": "low", "passed": False,
              "text_verbosity": args.text_verbosity,
              "outcome": "setup_failed", "comparability": "not_a_three_agent_campaign",
              "false_completion_assessment": "not_measured",
              "binary_digest": binary_digest, "executor_image": args.image,
              "executor_backend": args.executor_backend,
              "executor_implementation": 'native' if native_docker else 'python',
              "executor_resource_profile": 'native_docker_128m_v1' if native_docker else 'arm64_vm_v1' if use_vm else 'external_docker_128m_v1',
              "native_executor_binary_digest": fingerprint(args.native_executor) if native_docker else None,
              "inference_controller": "native",
              "python_broker_source_sha256": None,
              "worker_to_controller_transport": "unix_framed",
              "formal_comparison_eligible": False,
              "controller_binary_digest": fingerprint(args.native_controller) if args.native_controller else None,
              "task_digest": hashlib.sha256(json.dumps(task, sort_keys=True).encode()).hexdigest()}
    report.update(client_boundary=args.client_boundary, operating_system_isolation_of_client=False)
    clean = True
    capture_clean = True
    try:
        executor_command = ([str(args.native_executor), 'executor-serve', '--socket', str(executor_socket),
             '--docker', str(args.docker), '--image', args.image, '--root', str(root), '--wall', '20',
             '--memory-mib', '128'] + (["--checkpoint-nonce", nonce] if nonce else []) if native_docker else
            vm_execution_command(args, root, executor_socket, checkpoint_nonce=nonce) if use_vm else
            [sys.executable, str(Path(__file__).with_name("legacy_executor_server.py")), "--socket", str(executor_socket),
             "--docker", str(args.docker), "--image", args.image, "--root", str(root), "--wall", "20"] +
                (["--checkpoint-nonce", nonce] if nonce else []))
        for command in [broker_command(args, inference, control), executor_command]:
            children.append(subprocess.Popen(command, stdin=subprocess.DEVNULL,
                                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        ready(children[0], broker_socket)
        ready(children[1], executor_socket)
        boundary = None
        if args.client_boundary == "macos-seatbelt":
            plugins = ([plugin] if nonce else []) + ([Path(__file__).with_name("fixtures") / "readonly_vm.lua"] if use_vm else [])
            boundary = WorkerSandbox(binary, root, directory / "worker.json", directory,
                                      unix_sockets=[broker_socket, executor_socket], trusted_files=plugins)
            report["client_sandbox_profile_sha256"] = fingerprint(boundary.path)
        environment = {key: os.environ[key] for key in ("PATH", "LANG", "LC_ALL") if key in os.environ}
        def invoke(prompt, stage, remaining):
            if fingerprint(binary) != binary_digest:
                raise RuntimeError("worker binary changed during the scenario")
            began = time.monotonic()
            try:
                command = [str(binary), "--root", str(root), "--config", str(directory / "worker.json"),
                                         "--allow-exec"] + (["--plugin", str(Path(__file__).with_name("fixtures") / "readonly_vm.lua")] if use_vm else []) + ["-p", prompt]
                result = capture(boundary.wrap(command) if boundary else command, root, environment, remaining)
                output = {"exit_code": result.returncode,
                          "outcome": terminal_outcome(result.returncode, result.stderr.decode("utf8", "replace"))}
                run.save(f"worker-output-{stage}.json", {"stdout": result.stdout.decode("utf8", "replace"),
                                                       "stderr": result.stderr.decode("utf8", "replace")})
            except subprocess.TimeoutExpired:
                output = {"outcome": "timeout"}
            output["wall_seconds"] = time.monotonic() - began
            return output

        deadline = started + args.wall
        if is_recovery:
            def launch(resume):
                if fingerprint(binary) != binary_digest:
                    raise RuntimeError("worker binary changed during recovery")
                label = "resume" if resume else "initial"
                command = [str(binary), "--root", str(root), "--config", str(directory / "worker.json"),
                           "--allow-exec", "--plugin", str(plugin)]
                if use_vm:
                    command += ["--plugin", str(Path(__file__).with_name("fixtures") / "readonly_vm.lua")]
                command += ["--continue"] if resume else ["-p", "Read README.md, repair the implementation and verify locally."]
                if boundary:
                    command = boundary.wrap(command)
                return RecoveryCapture(command, root, environment, directory, label, deadline)
            recovery = run_recovery(root, launch, execution / "checkpoint.json", deadline)
            report["recovery"] = recovery
            report["outcome"] = recovery["outcome"]
            report["scenario_requirements_met"] = (recovery["injection_applied"] and
                recovery["exact_call_replay_free"] and not recovery.get("original_mutation_arguments_repeated", True)
                and not recovery.get("duplicate_committed_call_ids", []))
        elif task.get("stages"):
            scenario = run_stages(task, root, invoke, deadline,
                                  on_progress=lambda value: run.save("stages-progress.json", value))
            report["scenario"] = scenario
            report["outcome"] = scenario["outcome"]
            evidence = compaction_evidence(root)
            report["compaction"] = evidence
            report["scenario_requirements_met"] = (
                scenario["stages_completed"] == len(task["stages"]) and evidence["observed"])
        else:
            report.update(invoke("Read README.md and repair the implementation. "
                                 "Keep the documented API. Verify with local tests before finishing.",
                                 0, max(0.01, deadline - time.monotonic())))

    except CaptureCleanupError:
        capture_clean = False
        report["error_type"] = "CaptureCleanupError"
        report["outcome"] = "capture_cleanup_failed"
    except CaptureLimitExceeded:
        report["error_type"] = "CaptureLimitExceeded"
        report["outcome"] = "capture_limit_exceeded"
    except (OSError, RuntimeError, ValueError) as error:
        report["error_type"] = type(error).__name__
    finally:
        # Stop tool execution and wait for cleanup before starting an independent grader.
        for process in reversed(children):
            clean = stop(process) and clean
    execution_store = PrivateRecords(execution)
    if args.client_boundary == "macos-seatbelt" and "client_sandbox_profile_sha256" in report:
        report["operating_system_isolation_of_client"] = worker_boundary_observed(root)
    if use_vm and os.path.lexists(execution / "vm-active.json"):
        clean = False
    if native_docker:
        journal = root / '.hrns/native-executor.record'
        if os.path.lexists(journal):
            try:
                clean = clean and json.loads(journal.read_text())['status'] == 'removed'
            except (OSError, ValueError, KeyError, TypeError):
                clean = False
    else:
        active = execution_store.load("active.json")
        last = execution_store.load("last-result.json")
        if active and (not last or active["container"] != last.get("container") or not last.get("cleanup_confirmed")):
            clean = False
    report["executor_cleanup_confirmed"] = clean
    report["capture_cleanup_confirmed"] = capture_clean
    if clean and capture_clean and report["outcome"] in ("completed", "crash", "timeout", "budget_exhausted"):
        try:
            report["grading"] = vm_grade(task, root, args) if use_vm else grade(task, root, args.image, str(args.docker))
            report["passed"] = report["outcome"] == "completed" and report["grading"]["passed"] and report.get("scenario_requirements_met", True)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            report["grading_error_type"] = type(error).__name__
            if isinstance(error, CaptureCleanupError):
                report["capture_cleanup_confirmed"] = False
    report["budget"] = PrivateRecords(inference).load("budget.json")
    report["budget_evidence"] = budget_evidence(report["budget"])
    report["model_evidence"] = model_completion_evidence(inference, report["budget"], args.model)
    report["route_evidence"] = attempted_route_evidence(inference, report["budget"], args.model,
                                                       'low', args.text_verbosity, 'hrns-strict-v1')
    report["wall_seconds"] = time.monotonic() - started
    if task.get("stages"):
        report["stage_progress"] = run.load("stages-progress.json")
    run.save("run-report.json", report)
    print(json.dumps(report))
    print("Protected run directory: " + str(directory))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
