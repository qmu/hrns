"""Bounded public development task via common MCP tools; not product-quality parity."""
from contextlib import contextmanager
import argparse
import hashlib
import json
import os
import re
import signal
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit

from opencode_turns import Turns
from opencode_recovery import run as run_native_recovery, budget_remaining
from development import TASKS, materialize
from grader import grade, qualify
from opencode_server import private_server
from run_hrns import fingerprint, ready, stop
from scenarios import budget_evidence, run_stages
from model_evidence import model_completion_evidence
from route_evidence import attempted_route_evidence
from private_records import PrivateRecords as Store
from receipt_io import read_receipt
from native_client_config import setup, environment_for, NativeGatewayRecords, native_executor_cleanup
from vm_backend import execution_command as vm_execution_command, grade as vm_grade
from macos_client_sandbox import OpenCodeSandbox

OPENCODE_PROFILE='opencode-mcp-v2'




def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", choices=[task["id"] for task in TASKS], required=True)
    parser.add_argument("--opencode", type=Path, required=True)
    parser.add_argument("--binary", type=Path, required=True, help="trusted Rust tool runner")
    parser.add_argument("--model", required=True)
    parser.add_argument("--image")
    parser.add_argument("--executor-backend", choices=["docker", "docker-external", "arm64-vm"], default="docker")
    parser.add_argument("--vm-bundle", type=Path)
    parser.add_argument("--vm-zig", type=Path)
    parser.add_argument("--vm-node-runtime", type=Path)
    parser.add_argument("--client-boundary", choices=["none", "macos-seatbelt"], default="none")
    parser.add_argument("--docker", type=Path, default=Path("/usr/local/bin/docker"))
    parser.add_argument("--max-requests", type=int, default=8)
    parser.add_argument("--max-tokens", type=int, default=8000)
    parser.add_argument("--wall", type=int, default=120)
    parser.add_argument("--native-mcp",action="store_true",default=True,help="native Full MCP tool server (required/default; retained flag)")
    args = parser.parse_args()
    task = next(task for task in TASKS if task["id"] == args.task)
    is_recovery = task.get("scenario", {}).get("kind") == "kill_and_resume"
    if task.get("scenario") and not task.get("stages") and not is_recovery:
        parser.error("unsupported native scenario")
    if not (1 <= args.max_requests <= 60 and 1 <= args.max_tokens <= 100000 and 1 <= args.wall <= 900):
        parser.error("run limits exceed development bounds")
    use_vm = args.executor_backend == "arm64-vm"
    native_docker=args.executor_backend=='docker'
    native_service = native_docker and args.client_boundary == 'macos-seatbelt'
    if native_service and is_recovery:
        parser.error('native socket executor has no evaluation checkpoint for recovery; use docker-external or arm64-vm')
    if use_vm:
        if args.image or not all((args.vm_bundle, args.vm_zig, args.vm_node_runtime)):
            parser.error("arm64-vm requires vm-bundle, vm-zig and vm-node-runtime, and excludes image")
        for name in ("vm_bundle", "vm_zig", "vm_node_runtime"):
            setattr(args, name, getattr(args, name).resolve(strict=True))
    elif not args.image or any((args.vm_bundle, args.vm_zig, args.vm_node_runtime)):
        parser.error("docker requires image and excludes VM options")
    if native_docker and re.fullmatch(r'sha256:[0-9a-f]{64}',args.image) is None:
        parser.error('native Docker requires an installed local sha256 image ID')
    opencode, binary = args.opencode.resolve(strict=True), args.binary.resolve(strict=True)
    digests = {"opencode": fingerprint(opencode), "tool_runner": fingerprint(binary)}
    directory = Path(tempfile.mkdtemp(prefix="hrns-oc-dev-", dir="/tmp")).resolve()
    run = Store(directory)
    root, client = directory / "workspace", directory / "client"
    materialize(task, root, stage=0 if task.get("stages") else None)
    client.mkdir(mode=0o700)
    gateway, execution = NativeGatewayRecords(directory / "gateway"), Store(directory / "execution")
    policy = directory / "tools.json"
    run.save("tools.json", dict(docker=dict(program=str(args.docker.resolve(strict=True)),images=[args.image]),command_timeout_secs=20) if native_docker and not native_service else
        {"executor_socket": str(execution.directory / "exec.sock"), "command_timeout_secs": 10 if use_vm else 20})
    control = Path(__file__).resolve().parent / "legacy_control"
    report = {"kind": "single_public_development_run", "agent": "opencode", "task": task["id"],
              "track": "restricted_common_mcp_development_only", "comparability": "not_established",
              "formal_comparison_eligible": False, "model": args.model, "reasoning_effort": "low",
              "text_verbosity": "low",
              "outcome": "setup_failed", "passed": False, "binary_digests": digests,
              "task_digest": hashlib.sha256(json.dumps(task, sort_keys=True).encode()).hexdigest(),
              "executor_image": args.image, "false_completion_assessment": "not_measured",
              "executor_backend": args.executor_backend,
              "executor_implementation": 'native' if native_docker else 'python',
              "executor_transport": 'native_unix_service' if native_service else 'native_direct' if native_docker else 'vm_unix_service' if use_vm else 'external_unix_service',
              "executor_resource_profile": 'native_docker_128m_v1' if native_service else 'native_docker_512m_v1' if native_docker else 'arm64_vm_v1' if use_vm else 'external_docker_128m_v1',
              "inference_controller": "native",
              "mcp_implementation": "native",
              "native_controller_sha256": digests["tool_runner"],
              "worker_to_controller_transport": "http_sse_loopback",
              "capture_cleanup_confirmed": None, "native_server_cleanup_confirmed": False,
              "operating_system_isolation_of_client": False, "independent_egress_audit": False}
    report["client_boundary"] = args.client_boundary
    children, clean = [], True
    started = time.monotonic()
    try:
        report['grading_preflight']=qualify(task,lambda submission:vm_grade(task,submission,args) if use_vm else grade(task,submission,args.image,str(args.docker)))
        if report['grading_preflight']['passed'] is not True:
            raise ValueError('independent grader qualification failed before inference')
        commands = [
            [str(binary), "control", "gateway", "--run-dir", str(gateway.directory),
             "--model", args.model, "--effort", "low", "--max-requests", str(args.max_requests),
             "--max-tokens", str(args.max_tokens), "--request-profile", OPENCODE_PROFILE, "--verbosity", "low"] +
                (["--evaluation-recovery-barrier", "--evaluation-barrier-timeout", str(args.wall)] if is_recovery else []),
        ]
        if native_service:commands.append([str(binary), 'executor-serve', '--socket', str(execution.directory / 'exec.sock'),
            '--root', str(root), '--docker', str(args.docker.resolve(strict=True)), '--image', args.image,
            '--wall', '20', '--memory-mib', '128'])
        elif not native_docker:commands.append(vm_execution_command(args, root, execution.directory / "exec.sock") if use_vm else
            [sys.executable, str(Path(__file__).with_name("legacy_executor_server.py")), "--socket", str(execution.directory / "exec.sock"),
             "--docker", str(args.docker), "--image", args.image, "--root", str(root), "--wall", "20"])
        for command in commands:
            children.append(subprocess.Popen(command, stdin=subprocess.DEVNULL,
                                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        ready(children[0], gateway.directory / "http-access.json")
        if not native_docker or native_service:ready(children[1], execution.directory / "exec.sock")
        access = gateway.load("http-access.json")
        if access.get('delivery')!='buffered_client_events' or access.get('request_profile')!=OPENCODE_PROFILE:
            raise ValueError('native gateway profile/delivery receipt required')
        environment = environment_for(client, access["token"])
        boundary = None
        if args.client_boundary == "macos-seatbelt":
            temporary = client / "tmp"
            temporary.mkdir(mode=0o700)
            environment.update(TMPDIR=str(temporary), PYTHONDONTWRITEBYTECODE="1")
            address = urlsplit(access["base_url"])
            if address.scheme != "http" or address.hostname != "127.0.0.1" or not address.port:
                raise ValueError("sandbox requires a fixed loopback gateway")
            boundary = OpenCodeSandbox(opencode, binary, root, client, directory, policy,
                                       execution.directory / "exec.sock", address.port)
        command, config = setup(opencode, binary, root, directory, environment, access["base_url"],
                                policy, args.model, args.max_requests,
                                tool_plugin=Path(__file__).with_name("fixtures") / "readonly_vm.lua" if use_vm else None,
                                native_mcp=args.native_mcp,exec_image=args.image if native_docker and not native_service else None)
        run.save("client-policy.json", config)
        deadline = started + args.wall
        if is_recovery:
            @contextmanager
            def lifetime(label):
                if fingerprint(opencode) != digests["opencode"] or fingerprint(binary) != digests["tool_runner"]:
                    raise RuntimeError("trusted binary changed during recovery")
                lifetime_dir = directory / label
                lifetime_dir.mkdir(mode=0o700)
                local_env = dict(environment)
                remaining = budget_remaining(gateway)
                steps = args.max_requests if remaining is None else min(args.max_requests, remaining['requests'])
                if steps < 1:
                    raise ValueError("no model requests remain before native lifetime")
                local_command, local_config = setup(opencode, binary, root, lifetime_dir, local_env,
                    access["base_url"], policy, args.model, steps,
                    tool_plugin=Path(__file__).with_name("fixtures") / "readonly_vm.lua" if use_vm else None,
                                native_mcp=args.native_mcp,exec_image=args.image if native_docker and not native_service else None)
                Store(lifetime_dir).save("client-policy.json", local_config)
                local_boundary = OpenCodeSandbox(opencode, binary, root, client, lifetime_dir, policy,
                    execution.directory / "exec.sock", address.port) if boundary else None
                owned = []
                with private_server(opencode, root, local_env, lifetime_dir, process_started=owned.append, **(
                        {"command_wrapper": local_boundary.server_command} if local_boundary else {})) as (url, child_env):
                    if local_boundary:
                        report["operating_system_isolation_of_client"] = True
                        report.setdefault("client_sandbox_profile_sha256_by_lifetime", {})[label] = fingerprint(local_boundary.path)
                    local_command[2:2] = ["--server", url]
                    local_turns = Turns(local_command, opencode, root, child_env, lifetime_dir, url, deadline, **(
                        {"command_wrapper": local_boundary.wrap} if local_boundary else {}))
                    yield local_turns, url, child_env, owned[0]
            recovery, turns = run_native_recovery(root, lifetime, gateway, deadline)
            report["recovery"] = recovery
            report["outcome"] = recovery["outcome"]
            report["scenario_requirements_met"] = (recovery["injection_applied"]
                and recovery["exact_call_replay_free"]
                and recovery.get("original_mutation_arguments_repeated") is False)
            report["capture_cleanup_confirmed"] = recovery["capture_cleanup_confirmed"] and turns.cleanup_confirmed
            report["completion_record_verified"] = turns.last.get("completion_record_verified", False)
            report["session_id"] = turns.session
            report["saved_reported_usage"] = turns.last.get("saved_reported_usage", [])
        else:
            with private_server(opencode, root, environment, directory, **(
                    {"command_wrapper": boundary.server_command} if boundary else {})) as (server, environment):
                if boundary:
                    report["operating_system_isolation_of_client"] = True
                    report["client_sandbox_profile_sha256"] = fingerprint(boundary.path)
                command[2:2] = ["--server", server]
                if fingerprint(opencode) != digests["opencode"] or fingerprint(binary) != digests["tool_runner"]:
                    raise RuntimeError("trusted binary changed before run")
                turns = Turns(command, opencode, root, environment, directory, server, deadline, **(
                    {"command_wrapper": boundary.wrap} if boundary else {}))
                report["outcome"] = "crash"
                def invoke(prompt, index, remaining):
                    if fingerprint(opencode) != digests["opencode"] or fingerprint(binary) != digests["tool_runner"]:
                        raise RuntimeError("trusted binary changed between turns")
                    return turns.invoke(prompt, index, remaining)
                if task.get("stages"):
                    scenario = run_stages(task, root, invoke, deadline,
                                          on_progress=lambda value: run.save("stages-progress.json", value))
                    report["scenario"] = scenario
                    report["outcome"] = scenario["outcome"]
                    report["native_compaction"] = {"completed_ids": sorted(turns.compactions),
                                                    "count": len(turns.compactions),
                                                    "size_reduction_measured": False}
                    report["scenario_requirements_met"] = (scenario["stages_completed"] == len(task["stages"])
                                                            and bool(turns.compactions))
                    report["scenario_assessment"] = ("exposure_verified" if report["scenario_requirements_met"]
                                                       else "inconclusive_no_completed_compaction"
                                                       if scenario["outcome"] == "completed" else "failed")
                else:
                    report.update(invoke(command[-1], 0, max(.01, deadline - time.monotonic())))
                report["capture_cleanup_confirmed"] = turns.cleanup_confirmed
                report["completion_record_verified"] = turns.last.get("completion_record_verified", False)
                report["session_id"] = turns.session
                report["saved_reported_usage"] = turns.last.get("saved_reported_usage", [])
                if "error_type" in turns.last_result:
                    report["error_type"] = turns.last_result["error_type"]
        report["native_server_cleanup_confirmed"] = True
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        report["error_type"] = type(error).__name__
    finally:
        for process in reversed(children):
            clean = stop(process) and clean
    active, last = (None, None) if native_service else (execution.load("active.json"), execution.load("last-result.json"))
    if use_vm and os.path.lexists(execution.directory / "vm-active.json"):
        clean = False
    if active and (not last or active["container"] != last.get("container") or not last.get("cleanup_confirmed")):
        clean = False
    if native_service:
        record=root/'.hrns/native-executor.record'
        try:
            receipt=read_receipt(record) if os.path.lexists(record) else None
            report['native_executor_cleanup']=dict(cleanup_confirmed=receipt is None or receipt.get('status')=='removed',
                status=receipt.get('status') if receipt else 'no_command_intent',
                recovery=receipt.get('last_recovery') if receipt else None)
            clean=clean and report['native_executor_cleanup']['cleanup_confirmed']
        except (OSError,RuntimeError,ValueError) as error:
            clean=False;report['executor_cleanup_error_type']=type(error).__name__
    elif native_docker:
        try:
            if report['native_server_cleanup_confirmed'] or not children:
                report['native_executor_cleanup']=native_executor_cleanup(binary,root,policy,args.image)
                clean=report['native_executor_cleanup']['cleanup_confirmed'] and clean
            else:clean=False
        except (OSError,RuntimeError,ValueError,subprocess.SubprocessError) as error:
            clean=False;report['executor_cleanup_error_type']=type(error).__name__
    report["executor_cleanup_confirmed"] = clean
    report["gateway_capability_removed"] = not (gateway.directory / "http-access.json").exists()
    report["binary_digests_unchanged"] = fingerprint(opencode) == digests["opencode"] and fingerprint(binary) == digests["tool_runner"]
    if (clean and report["capture_cleanup_confirmed"] is True and report["native_server_cleanup_confirmed"] is True
            and report["outcome"] in ("completed", "crash", "timeout", "budget_exhausted")):
        try:
            report["grading"] = vm_grade(task, root, args) if use_vm else grade(task, root, args.image, str(args.docker))
            report["passed"] = (report["outcome"] == "completed" and report["grading"]["passed"]
                                and report["binary_digests_unchanged"] and report["gateway_capability_removed"]
                                and report.get("scenario_requirements_met", True))
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            report["grading_error_type"] = type(error).__name__
    report["gateway_policy_rejection"] = gateway.load("last-policy-rejection.json")
    report["budget"] = gateway.load("budget.json")
    report["budget_evidence"] = budget_evidence(report["budget"])
    report["model_evidence"] = model_completion_evidence(gateway.inference.directory, report["budget"], args.model)
    report["route_evidence"] = attempted_route_evidence(gateway.inference.directory, report["budget"], args.model,
                                                       'low', 'low', OPENCODE_PROFILE)
    report["wall_seconds"] = time.monotonic() - started
    if task.get("stages"):
        report["stage_progress"] = run.load("stages-progress.json")
    run.save("run-report.json", report)
    print(json.dumps(report))
    print("Protected run directory: " + str(directory))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    def interrupted(_signal,_frame):
        raise RuntimeError('evaluation parent stopped; cleanup required')
    signal.signal(signal.SIGTERM,interrupted)
    raise SystemExit(main())
