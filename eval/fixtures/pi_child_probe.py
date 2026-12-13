"""Explicit offline child-protocol probe; no model quality or deployment-memory claim."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import time


def call(name, arguments):
    return {"role": "assistant", "tool_calls": [{"id": name, "type": "function",
            "function": {"name": name, "arguments": json.dumps(arguments)}}]}


def finish(status, paths, handoff):
    return call("finish", dict(status=status, reason_code="offline_fixture",
                summary="Offline protocol observation only.", handoff=handoff, changed_paths=paths))


def invoke(worker, root, task, fixture, plugin, directory, *, config=None):
    task_path, fixture_path = directory / "task.json", directory / "fixture.json"
    task_path.write_text(json.dumps(task))
    fixture_path.write_text(json.dumps(fixture))
    command = [str(worker), "--root", str(root), "--task", str(task_path),
               "--fixture", str(fixture_path), "--plugin", str(plugin), "-p"]
    if config is not None: command += ["--config", str(config)]
    started = time.monotonic()
    process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, env={"PATH": os.defpath, "LANG": "C"})
    peak, swap, samples = 0, 0, 0
    timed_out = False
    try:
        while process.poll() is None:
            if time.monotonic() - started > 10:
                timed_out = True
                process.kill()
                break
            try:
                fields = dict(line.split(":", 1) for line in Path(f"/proc/{process.pid}/status").read_text().splitlines())
                # Ignore Python's post-fork/pre-exec address space.
                if fields.get("Name", "").strip() == "hrns":
                    peak = max(peak, int(fields.get("VmHWM", "0 kB").split()[0]) * 1024)
                    swap = max(swap, int(fields.get("VmSwap", "0 kB").split()[0]) * 1024)
                    samples += 1
            except FileNotFoundError:
                pass
            time.sleep(.005)
        stdout, stderr = process.communicate(timeout=3)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=3)
    elapsed = time.monotonic() - started
    (directory / "stdout.json").write_bytes(stdout)
    (directory / "stderr.txt").write_bytes(stderr)
    if len(stdout) > 65536 or len(stderr) > 65536:
        raise ValueError("unexpected probe output size")
    result = json.loads(stdout)
    return dict(exit_code=process.returncode, timed_out=timed_out, result=result,
                elapsed_seconds_including_hold=elapsed, worker_hwm_bytes=peak or None,
                observed_worker_swap_bytes=swap if samples else None, samples=samples)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", type=Path, required=True)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--repetitions", type=int, default=5)
    args = parser.parse_args()
    directory, worker = args.run_dir.resolve(strict=True), args.worker.resolve(strict=True)
    info = directory.stat()
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise ValueError("private owned trial directory required")
    if not 1 <= args.repetitions <= 5 or hashlib.sha256(worker.read_bytes()).hexdigest() != args.sha256:
        raise ValueError("invalid repetition count or worker digest")
    os.umask(0o077)
    hold = directory / "hold.lua"
    # Trusted completion barrier only; it adds 500 ms to every measured invocation.
    hold.write_text('hrns.on("done", function() host.sleep(500) end)\n'
                    'hrns.on("before_request", function(request)\n'
                    ' local input=hrns.decode(request.messages[2].content)\n'
                    ' if #input.parent_memory>0 then\n'
                    '  assert(input.parent_memory[1]=="Verify handshake.txt contains hello.")\n'
                    ' end\nend)\n')
    report = dict(kind="physical_pi_offline_child_handoff_probe", worker_sha256=args.sha256,
                  probe_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  physical_pi_tested=True, real_model_requests=0, passed=False, trials=[],
                  scope="Per-worker /proc VmHWM after exec, with a trusted 500 ms completion hold.",
                  excludes=["SSH", "Python probe", "parent/controller", "tools", "OS"],
                  caveats=["No live quality or full deployment accounting.",
                           "System swap configuration unchanged; sampled worker swap is separate.",
                           "Five pairs do not establish population p95."])
    try:
        for index in range(args.repetitions):
            trial = directory / f"trial-{index}"
            trial.mkdir()
            root = trial / "workspace"
            root.mkdir()
            attempts = []
            report["trials"].append(dict(attempts=attempts, passed=False))
            handoff = "Verify handshake.txt contains hello."
            for sequence in (1, 2):
                path = trial / str(sequence)
                path.mkdir()
                task = dict(version=1, id=f"probe-{index}", invocation_id=f"attempt-{sequence}",
                            objective="Offline write followed by fresh-process verification.",
                            memory=[] if sequence == 1 else [attempts[0]["result"]["handoff"]],
                            capabilities=dict(write=True, exec=False),
                            limits=dict(max_requests=4, max_total_tokens=30000))
                fixture = ([call("write", dict(path="handshake.txt", content="hello\n")),
                            finish("partial", ["handshake.txt"], handoff)] if sequence == 1 else
                           [call("read", dict(path="handshake.txt")), finish("completed", [], "")])
                measured = invoke(worker, root, task, fixture, hold, path)
                attempts.append(measured)
                result = measured["result"]
                expected = "partial" if sequence == 1 else "completed"
                if (measured["exit_code"] != 0 or measured["timed_out"] or not measured["samples"]
                        or result["type"] != "task_result" or result["id"] != task["id"]
                        or result["invocation_id"] != task["invocation_id"] or result["status"] != expected
                        or result["usage"]["requests"] != 2 or (root / ".hrns").exists()
                        or (root / "handshake.txt").read_bytes() != b"hello\n"):
                    raise ValueError("child protocol probe failed")
                if sequence == 1 and (len(result["effects"]) != 1
                        or result["effects"][0]["changed"] is not True):
                    raise ValueError("missing observed write")
                if sequence == 2 and result["effects"] != []:
                    raise ValueError("effects leaked across invocations")
            report["trials"][-1]["passed"] = True
        report["passed"] = True
    except Exception as error:
        report["error_type"] = type(error).__name__
        raise
    finally:
        (directory / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps(report))


if __name__ == "__main__":
    main()
