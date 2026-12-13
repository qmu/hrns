"""Trusted ARM64 bundle smoke test in a fresh offline macOS HVF/QEMU guest.

No Docker daemon, user workspaces, real credentials or network devices. The only
host export is a dedicated read-only synthetic root. Not a hostile-code supervisor.
"""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tempfile
import time

from baseline_probe import capture, CaptureCleanupError, CaptureLimitExceeded
from legacy_executor_server import receipt
from vm_runtime_copies import copy_runtime, remove_runtime_copies

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.package import bounded_read


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def memory_measurements(lines):
    if any(line.startswith(("HRNS_VM_MEMORY_FAILED", "HRNS_VM_MEMORY_SETUP_FAILED")) for line in lines):
        return {"measured": False, "reason": "guest_memory_measurement_failed"}
    peaks = {}
    for line in lines:
        if not line.startswith("HRNS_VM_MEMORY "):
            continue
        fields = line.split()
        if (len(fields) != 3 or fields[1] not in ("worker", "controller") or fields[1] in peaks
                or len(fields[2]) > 8 or not fields[2].isascii() or not fields[2].isdigit()
                or not 0 < int(fields[2]) <= 64 * 1024 * 1024):
            return {"measured": False, "reason": "invalid_or_duplicate_memory_record"}
        peaks[fields[1]] = int(fields[2])
    if set(peaks) != {"worker", "controller"}:
        return {"measured": False, "reason": "missing_memory_record"}
    return {"measured": True, "metric": "guest_cgroup_v2_memory_peak_bytes", "peaks": peaks,
            "component_limit_bytes": 64 * 1024 * 1024,
            "pressure_limit_enforced": lines.count("HRNS_VM_LIMIT true") == 1 and "HRNS_VM_LIMIT false" not in lines,
            "pressure_case_limit_bytes": 8 * 1024 * 1024,
            "scope": "offline fixture worker; controller empty status and auth-failing broker, sequential",
            "excludes": ["trusted init", "guest kernel", "QEMU", "external infrastructure"]}


def native_test_measurements(lines, stdout):
    summaries = re.findall(rb"(?m)^test result: ok\. ([0-9]{1,4}) passed; 0 failed; 0 ignored; 0 measured; 0 filtered out;", stdout)
    peaks = [line.removeprefix("HRNS_VM_NATIVE_TEST_MEMORY ") for line in lines if line.startswith("HRNS_VM_NATIVE_TEST_MEMORY ")]
    valid = (lines.count("HRNS_VM_NATIVE_TESTS true") == 1 and "HRNS_VM_NATIVE_TESTS false" not in lines
             and len(summaries) == 1 and 0 < int(summaries[0]) < 10000 and len(peaks) == 1
             and re.fullmatch(r"[0-9]{1,8}", peaks[0]) is not None and 0 < int(peaks[0]) <= 67108864)
    return {"passed": valid, "test_count": int(summaries[0]) if valid else None,
            "cgroup_peak_bytes": int(peaks[0]) if valid else None}


def grade_result(lines, expected, probe_passed):
    from grader import equal, pairs, reject_constant
    exits = [line.removeprefix("HRNS_VM_GRADE_EXIT ") for line in lines if line.startswith("HRNS_VM_GRADE_EXIT ")]
    outputs = [line.removeprefix("HRNS_VM_GRADE_STDOUT ") for line in lines if line.startswith("HRNS_VM_GRADE_STDOUT ")]
    match = re.fullmatch(r"(-?[0-9]{1,3}) ([01]) ([01]) ([01])", exits[0]) if len(exits) == 1 else None
    measured = (probe_passed and match is not None and -1 <= int(match.group(1)) <= 255 and len(outputs) == 1
                and len(outputs[0]) % 2 == 0 and re.fullmatch(r"[0-9a-f]{0,131072}", outputs[0]) is not None)
    complete = bool(measured and match.groups()[1:] == ("0", "0", "1"))
    correct, parsed = False, False
    if complete and match.group(1) == "0":
        try:
            actual = json.loads(bytes.fromhex(outputs[0]), object_pairs_hook=pairs, parse_constant=reject_constant)
            parsed = True
            correct = equal(actual, expected)
        except (ValueError, TypeError, RecursionError):
            pass
    return {"measured": bool(measured), "passed": correct if measured else None,
            "complete_output": complete, "output_json_valid": parsed,
            "exit_code": int(match.group(1)) if measured else None,
            "truncated": match.group(2) == "1" if measured else None,
            "timed_out": match.group(3) == "1" if measured else None,
            "pipes_eof": match.group(4) == "1" if measured else None}


def workspace_quota_measurements(lines):
    flags = {}
    for key, marker in [('byte_limit_enforced', 'HRNS_VM_WORKSPACE_BYTES '),
                        ('inode_limit_enforced', 'HRNS_VM_WORKSPACE_INODES ')]:
        values = [line.removeprefix(marker) for line in lines if line.startswith(marker)]
        flags[key] = values == ['true']
    return dict(measured=all(flags.values()), **flags,
                scope='Dedicated guest tmpfs pressure and post-removal benign controls; '
                      'not worker workspace provisioning or a container-boundary certification.',
                byte_mount_limit=65536, inode_mount_limit=16)


def validate_node_argv(argv):
    if (not isinstance(argv,list) or not 1 <= len(argv) <= 128
            or any(not isinstance(value,str) or "\x00" in value for value in argv)
            or sum(len(value.encode("utf8")) for value in argv)>32768
            or argv[0] not in ("node","/usr/local/bin/node")):
        raise ValueError("readonly VM executor supports bounded Node argv only")
    return argv


def execution_result(lines, probe_passed):
    # Reuse the same trusted status/frame validator; command output need not JSON.
    result=grade_result(lines,[],probe_passed)
    for key in ["passed","output_json_valid"]:result.pop(key)
    for channel in ["STDOUT","STDERR"]:
        prefix="HRNS_VM_GRADE_"+channel+" "
        values=[line.removeprefix(prefix) for line in lines if line.startswith(prefix)]
        valid=len(values)==1 and len(values[0])%2==0 and re.fullmatch(r"[0-9a-f]{0,131072}",values[0]) is not None
        if not valid:
            result["measured"]=False
            result["complete_output"]=False
            result[channel.lower()]=None
        else:
            result[channel.lower()]=bytes.fromhex(values[0]).decode("utf8","replace")
    result["command_succeeded"] = (
        result["exit_code"] == 0 and result["complete_output"]
        if result["measured"] else None)
    return result


def density_measurements(lines):
    records = [line for line in lines if line.startswith('HRNS_VM_DENSITY ')]
    match = re.fullmatch(r'HRNS_VM_DENSITY 8 ([0-9]{1,9}) 8 true', records[0]) if len(records) == 1 else None
    peak = int(match.group(1)) if match else 0
    measured = 0 < peak <= 67108864
    return dict(measured=measured, concurrent_workers=8 if measured else None,
                aggregate_peak_bytes=peak if measured else None,
                aggregate_limit_bytes=67108864,
                scope='Eight offline workers held alive after done; shared cgroup accounting, '
                      'including shared pages once. No model, controller or container overhead.')


def task_limits(lines):
    records = [line for line in lines if line.startswith("HRNS_VM_PIDS ")]
    enforced = records == ["HRNS_VM_PIDS true"]
    return {"pids_limit_enforced": enforced, "task_limit": 64 if enforced else None,
            "scope": "Node command cgroup; separate trusted pressure-test cgroup"}


def plan_finish_fixture(data, context=False):
    from grader import pairs, reject_constant
    values = json.loads(data, object_pairs_hook=pairs, parse_constant=reject_constant)
    if (not isinstance(values, list) or len(values) != 3 or not isinstance(values[-1], dict)
            or values[-1].get("role") != "assistant" or not isinstance(values[-1].get("content"), str)):
        raise ValueError("expected the trusted three-turn offline example")
    for value, name in zip(values[:2], ("write", "read")):
        calls = value.get("tool_calls") if isinstance(value, dict) else None
        function = calls[0].get("function") if isinstance(calls, list) and len(calls) == 1 and isinstance(calls[0], dict) else None
        if (not isinstance(value, dict) or value.get("role") != "assistant"
                or not isinstance(function, dict) or function.get("name") != name):
            raise ValueError("offline example must write then read")
    arguments = {"items": [{"id": "offline", "description": "Create and read hello.txt", "status": "done",
                            "evidence": "write and read completed in prior fixture turns"}], "finish": values[-1]["content"]}
    values[-1] = {"role": "assistant", "tool_calls": [{"id": "finish-demo", "type": "function", "function":
                   {"name": "plan", "arguments": json.dumps(arguments, ensure_ascii=False)}}]}
    if context:
        initial = {"items": [{"id": "offline", "description": "Create and read hello.txt", "status": "in_progress"}]}
        values.insert(0, {"role": "assistant", "tool_calls": [{"id": "plan-demo", "type": "function", "function":
                          {"name": "plan", "arguments": json.dumps(initial)}}]})
    return json.dumps(values, ensure_ascii=False).encode()


def main(argv=None, *, cancelled=lambda: False, report_sink=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--zig", type=Path, required=True)
    parser.add_argument("--native-tests", type=Path, help="trusted ARM64 unit-test executable")
    parser.add_argument("--native-test-role", choices=('controller', 'worker'), default='controller',
                        help="identify the explicitly supplied unit-test artifact")
    parser.add_argument("--controller-binary", type=Path,
                        help="trusted external ARM64 controller for a worker-only bundle")
    parser.add_argument("--node-runtime", type=Path, help="allowlisted ARM64 Node runtime directory for smoke testing")
    parser.add_argument("--retain-node-runtime-copies", action="store_true",
                        help="keep the four generated runtime copies after confirmed VM cleanup")
    parser.add_argument("--worker-plan-finish", action="store_true", help="exercise explicit Standard plan completion in the offline worker")
    parser.add_argument("--worker-plan-context", action="store_true", help="exercise retained plan context and explicit completion without redundant injections")
    parser.add_argument("--worker-density", action="store_true", help="hold eight offline workers alive and measure their aggregate cgroup peak")
    parser.add_argument("--exec-spec", type=Path, help="readonly Node execution: JSON containing argv and files only")
    parser.add_argument("--grade-task", help="public development task ID to grade after guest shutdown")
    parser.add_argument("--grade-variant", choices=["reference", "broken"], default="broken")
    parser.add_argument("--submission", type=Path, help="JSON object with only a files mapping; never run on host")
    parser.add_argument("--cpu-profile", choices=["host", "cortex-a53"], default="host",
                        help="host uses HVF; cortex-a53 uses TCG emulation, not Pi board emulation")
    parser.add_argument("--qemu", type=Path, default=Path("/Applications/Docker.app/Contents/MacOS/qemu-system-aarch64"))
    parser.add_argument("--kernel", type=Path, default=Path("/Applications/Docker.app/Contents/Resources/linuxkit/kernel"))
    args = parser.parse_args(argv)
    if args.worker_plan_context:
        args.worker_plan_finish = True
    task = None
    executing = None
    if args.exec_spec:
        if args.grade_task or args.submission or args.node_runtime is None:
            parser.error("exec-spec requires node-runtime and excludes grading/submission options")
        from grader import pairs,reject_constant
        executing=json.loads(bounded_read(args.exec_spec,8*1024*1024),object_pairs_hook=pairs,parse_constant=reject_constant)
        if not isinstance(executing,dict) or set(executing)!={"argv","files"}:
            raise ValueError("execution specification must contain argv and files only")
        validate_node_argv(executing["argv"])
    if args.grade_task:
        from development import TASKS
        task = next((value for value in TASKS if value["id"] == args.grade_task), None)
        if task is None or args.node_runtime is None:
            parser.error("known grade task and --node-runtime required")
    elif args.submission:
        parser.error("submission requires --grade-task")
    bundle, zig, qemu, kernel = [p.resolve(strict=True) for p in (args.bundle, args.zig, args.qemu, args.kernel)]
    directory = Path(tempfile.mkdtemp(prefix="hrns-arm64-vm-", dir="/tmp")).resolve()
    root = directory / "root"
    root.mkdir(mode=0o700)
    if args.worker_density:
        (root / 'density-enable').write_bytes(b'8')
    for name in ("dev", "workspace", "auth", "tmp", "sys/fs/cgroup"):
        (root / name).mkdir(parents=True, exist_ok=True)
    if task or executing:
        from grader import RUNNER, pairs, reject_constant
        files = executing["files"] if executing else task["reference_files"] if args.grade_variant == "reference" else task["files"]
        if args.submission:
            submitted = json.loads(bounded_read(args.submission, 8 * 1024 * 1024), object_pairs_hook=pairs, parse_constant=reject_constant)
            if not isinstance(submitted, dict) or set(submitted) != {"files"}:
                raise ValueError("submission must contain only files")
            files = submitted["files"]
        if not isinstance(files, dict) or not 0 <= len(files) <= 128:
            raise ValueError("invalid submission inventory")
        root.chmod(0o755)  # Parent run directory stays 0700 on the host.
        workspace = root / "grading/workspace"
        workspace.mkdir(parents=True, mode=0o755)
        total = 0
        for name, text in files.items():
            path = PurePosixPath(name)
            if (not isinstance(name, str) or path.is_absolute() or not path.parts or ".." in path.parts
                    or len(name) > 4096 or not isinstance(text, str)):
                raise ValueError("unsafe submission path/content")
            data = text.encode("utf8")
            total += len(data)
            if len(data) > 1024 * 1024 or total > 8 * 1024 * 1024:
                raise ValueError("submission exceeds bound")
            destination = workspace / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
            destination.chmod(0o644)
        if executing:
            arguments=executing["argv"][1:]
            (root/"grading/argv").write_bytes(("\0".join(arguments)+("\0" if arguments else "")).encode("utf8"))
        else:
            (root / "grading/runner.js").write_text(RUNNER)
            inputs = json.dumps([arguments for arguments, _ in task["cases"]], ensure_ascii=False)
            if len(inputs.encode()) > 65536:
                raise ValueError("grading inputs exceed bound")
            (root / "grading/inputs.json").write_text(inputs)
    environment = os.environ.copy()
    environment.update(HRNS_ZIG=str(zig), ZIG_GLOBAL_CACHE_DIR=str(ROOT / "target/zig-global-cache"))
    source = ROOT / "eval/fixtures/arm64_vm_init.rs"
    command = ["rustc", "--edition=2024", "--target", "aarch64-unknown-linux-musl", "-C", "opt-level=s",
               "-C", "panic=abort", "-C", "strip=symbols", "-C", "link-self-contained=no", "-C",
               "linker=" + str(ROOT / "scripts/zig-cc-aarch64-musl"), str(source), "-o", str(root / "init")]
    harness_command = command
    built = capture(command, ROOT, environment, 120, output_limit=1024 * 1024, cancelled=cancelled)
    built.check_returncode()
    # Only these known bundle files enter the export. Guest data lives on tmpfs.
    controller = args.controller_binary.resolve(strict=True) if args.controller_binary else bundle / "bin/hrns-control"
    payload = [("hrns", bundle / "bin/hrns"), ("hrns-control", controller),
               ("offline.json", bundle / "examples/offline.json")]
    if args.native_tests:
        payload.append(("native-tests", args.native_tests.resolve(strict=True)))
    for name, path in payload:
        data = bounded_read(path)
        if name == "offline.json" and args.worker_plan_finish:
            data = plan_finish_fixture(data, context=args.worker_plan_context)
        if name != "offline.json" and (data[:6] != b"\x7fELF\x02\x01" or data[18:20] != b"\xb7\0"):
            raise ValueError("expected trusted Linux ARM64 ELF bundle")
        (root / name).write_bytes(data)
        (root / name).chmod(0o644 if name.endswith(".json") else 0o755)
    runtime_inventory = copy_runtime(args.node_runtime, root) if args.node_runtime else None
    if runtime_inventory is not None:
        receipt(directory, "runtime-copy-inventory.json", {"status": "copied_vm_state_unknown",
                                                       "inventory": runtime_inventory})
    accelerator, cpu = ("hvf", "host") if args.cpu_profile == "host" else ("tcg,tb-size=64", "cortex-a53")
    vm_memory = 256 if task or executing else 128
    command = [str(qemu), "-machine", "virt", "-accel", accelerator, "-cpu", cpu, "-smp", "1", "-m", str(vm_memory),
               "-nodefaults", "-display", "none", "-monitor", "none", "-serial", "stdio", "-nic", "none",
               "-no-reboot", "-kernel", str(kernel), "-fsdev",
               f"local,id=hrnsroot,path={root},security_model=none,readonly=on", "-device",
               "virtio-9p-device,fsdev=hrnsroot,mount_tag=hrnsroot", "-append",
               "console=ttyAMA0 panic=-1 root=hrnsroot rootfstype=9p rootflags=trans=virtio,version=9p2000.L ro init=/init random.trust_bootloader=on"]
    started = time.monotonic()
    error_kind = None
    cleanup_confirmed = True
    try:
        result = capture(command, directory, {"PATH": os.defpath}, 45, cancelled=cancelled)
        stdout, stderr, code = result.stdout, result.stderr, result.returncode
    except subprocess.TimeoutExpired as error:
        stdout, stderr, code = error.output or b"", error.stderr or b"", None
        error_kind = "timeout"
        cleanup_confirmed = not isinstance(error, CaptureCleanupError)
    except (CaptureCleanupError, CaptureLimitExceeded) as error:
        stdout, stderr, code = b"", b"", None
        error_kind = type(error).__name__
        cleanup_confirmed = not isinstance(error, CaptureCleanupError)
    events = []
    for line in stdout.splitlines():
        try:
            value = json.loads(line)
            if isinstance(value, dict) and isinstance(value.get("event"), dict):
                events.append(value["event"])
        except ValueError:
            pass
    tools = [event.get("name") for event in events if event.get("type") == "tool_end" and not event.get("is_error")]
    done = any(event.get("type") == "done" and (not args.worker_plan_finish or event.get("source") == "tool") for event in events)
    lines = [line.decode("utf8", "replace") for line in stdout.splitlines() if line.startswith(b"HRNS_VM_")]
    memory = memory_measurements(lines)
    workspace_quotas = workspace_quota_measurements(lines)
    density = density_measurements(lines) if args.worker_density else None
    expected_tools = ["write", "read", "plan"] if args.worker_plan_finish else ["write", "read"]
    if args.worker_plan_context:
        expected_tools.insert(0, "plan")
    plan_injections = sum(event.get("type") == "context_injection" and
                          isinstance(event.get("content"), str) and event["content"].startswith("Current work plan:\n") for event in events)
    passed = (code == 0 and "HRNS_VM_RESULT pass" in lines and tools == expected_tools and done
              and memory["measured"] and memory["pressure_limit_enforced"] and workspace_quotas['measured'])
    if args.worker_plan_context:
        passed = passed and plan_injections == 0
    if density is not None:
        passed = passed and density['measured']
    native_tests = None
    if args.native_tests:
        native_tests = native_test_measurements(lines, stdout)
        native_tests["binary_sha256"] = digest(root / "native-tests")
        native_tests["role"] = args.native_test_role
        passed = passed and native_tests["passed"]
    node_runtime = None
    if args.node_runtime:
        versions = [line.removeprefix("HRNS_VM_NODE_VERSION ") for line in lines if line.startswith("HRNS_VM_NODE_VERSION ")]
        valid = lines.count("HRNS_VM_NODE true") == 1 and len(versions) == 1 and re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", versions[0]) is not None
        node_runtime = {"passed": valid, "version": versions[0] if valid else None, "node_sha256": digest(root / "usr/local/bin/node")}
        passed = passed and valid
    guest_started = "HRNS_VM_BEGIN" in lines
    if not guest_started and error_kind is None:
        error_kind = "emulator_or_boot_failure"
    probe_passed = passed
    limits = task_limits(lines) if task or executing else None
    if limits is not None:
        passed = passed and limits["pids_limit_enforced"]
        probe_passed = passed
    execution = execution_result(lines,probe_passed) if executing else None
    if execution is not None:
        passed=probe_passed and execution["measured"]
    grading = None
    if task:
        grading = grade_result(lines, [value for _, value in task["cases"]], probe_passed)
        grading.update(task=task["id"], case_count=len(task["cases"]), expected_values_entered_guest=False,
                       execution_uid=65532, memory_limit_bytes=134217728)
        passed = probe_passed and grading["passed"] is True
    passed_scope = "execution_measurement" if executing else "independent_grading" if task else "offline_probe"
    report = {"kind": "linux_arm64_vm_offline_development", "passed": passed, "passed_scope": passed_scope, "probe_passed": probe_passed,
              "report_phase": "runtime_copy_cleanup_pending" if runtime_inventory else "complete",
              "grading": grading, "execution": execution, "node_task_limits": limits, "qemu_exit_code": code,
              "workspace_quotas": workspace_quotas,
              "worker_density": density,
              "worker_plan_finish": args.worker_plan_finish,
              "worker_plan_context": args.worker_plan_context, "worker_plan_reinjections": plan_injections,
              "error_kind": error_kind, "guest_started": guest_started,
              "observation": "completed" if passed else "grading_inconclusive" if grading and not grading["measured"] else "graded_failure" if probe_passed else "guest_failed" if guest_started else "guest_not_started",
              "capture_cleanup_confirmed": cleanup_confirmed, "wall_seconds": time.monotonic() - started, "vm_memory_mib": vm_memory,
              "vm_cpus": 1, "cpu_profile": args.cpu_profile, "accelerator": accelerator,
              "network_devices": 0, "host_export": "dedicated read-only synthetic root",
              "guest_workspace_and_auth": "tmpfs", "result_lines": lines, "successful_tools": tools,
              "done_observed": done, "memory": memory, "native_tests": native_tests, "node_runtime": node_runtime,
              "runtime_copy_inventory": runtime_inventory, "runtime_copy_cleanup": {"status": "pending" if runtime_inventory else "not_applicable"},
              "runtime_copy_helper_sha256": digest(Path(__file__).with_name("vm_runtime_copies.py")),
              "probe_source_sha256": digest(Path(__file__)),
              "physical_pi_tested": False, "real_model_requests": 0,
              "formal_resource_gate": "inconclusive", "command": command, "harness_build_command": harness_command,
              "source_sha256": digest(source), "kernel_sha256": digest(kernel), "qemu_sha256": digest(qemu),
              "guest_module_sha256": digest(ROOT / "eval/fixtures/vm_node_grade.rs"),
              "worker_sha256": digest(root / "hrns"), "controller_sha256": digest(root / "hrns-control"),
              "init_sha256": digest(root / "init"), "stdout_sha256": hashlib.sha256(stdout).hexdigest(),
              "limitations": ["not physical Pi hardware or real-model workload memory validation",
                              "no live OAuth, model quality or hostile-code isolation validation"]}
    for name, data in [("vm.stdout", stdout), ("vm.stderr", stderr)]:
        with os.fdopen(os.open(directory / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    if os.path.lexists(directory / 'run-report.json'):
        raise ValueError('existing VM report must not be replaced')
    # Persist hashes and the pending inventory before any file removal. If the
    # process crashes during housekeeping, pending remains explicitly unresolved.
    receipt(directory, 'run-report.json', report)
    if runtime_inventory is not None:
        cleanup_started = time.monotonic()
        report['runtime_copy_cleanup'] = remove_runtime_copies(root, runtime_inventory,
            cleanup_confirmed=report['capture_cleanup_confirmed'], retain=args.retain_node_runtime_copies)
        report['runtime_copy_cleanup_wall_seconds'] = time.monotonic() - cleanup_started
        report['wall_seconds'] = time.monotonic() - started
        report['report_phase'] = 'complete'
        receipt(directory, 'run-report.json', report)
    if report_sink is not None:
        report_sink(report, directory)
    else:
        print(json.dumps({"passed": passed, "passed_scope": passed_scope,
                          "command_succeeded": execution["command_succeeded"] if execution else None,
                          "run_directory": str(directory), "result_lines": lines}))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
