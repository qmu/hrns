"""Frozen offline Pi parent/live-module memory probe; no quality/parity claim."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import selectors
import stat
import subprocess
import threading
import time

HOLD_MS = 500
MEMORY_BYTES = 8000
GOOD_PATH = "workflow-good.lua"


def call(name, arguments):
    return {"role": "assistant", "content": None, "tool_calls": [{"id": name, "type": "function",
            "function": {"name": name, "arguments": json.dumps(arguments, ensure_ascii=False)}}]}


def finish(status, paths):
    return call("finish", dict(status=status, reason_code="offline_resource_probe",
                summary="Observed offline resource/protocol workload only.",
                handoff="No live-model quality or deployment-wide resource conclusion.", changed_paths=paths))


def reported(message):
    return {"choices": [{"message": message, "finish_reason": "tool_calls"}], "usage": {"total_tokens": 1}}


HOLD = '''
local complete=host.complete
host.complete=function(request)
 local ok,r=pcall(complete,request)
 host.sleep(500)
 if not ok then error(r) end
 return r
end
hrns.on('done',function()host.sleep(500)end)
'''

DELEGATION = HOLD + '''
hrns.on('before_request',function(_,state)
 local input=hrns.decode(state.task_prompt)
 assert(input.parent_memory[1]==string.rep(hrns.delegate and 'p' or 'c',8000),'selected memory mismatch')
end)
if hrns.delegate then
 hrns.tool{name='delegate_probe',description='Frozen product delegation resource workload.',parameters=hrns.object({}),run=function()
  local r=hrns.delegate({version=1,id='probe-child',invocation_id='one',objective='Write the bounded probe result and return partial.',
   memory=hrns.array({string.rep('c',8000)}),capabilities={write=true,exec=false},limits={max_requests=2,max_total_tokens=1000}})
  assert(r.cleanup_confirmed and r.result.status=='partial' and r.model_receipt.requests==2,hrns.encode(r))
  assert(r.result.usage.requests==2 and r.result.usage.tokens==2 and r.result.usage.usage_complete)
  assert(host.read('child.txt')=='child result 日本語','child result not verified')
  return r
 end}
end
'''

LIVE = HOLD + '''
local approved
hrns.on('before_request',function(_,state)
 assert(hrns.decode(state.task_prompt).parent_memory[1]==string.rep('p',8000),'task memory changed')
end)
hrns.on('tool_end',function(e)assert(not e.is_error,hrns.encode(e))end)
hrns.tool{name='activate_probe',description='Frozen live activation resource workload.',parameters=hrns.object({}),run=function()
 local r=hrns.check_candidate('candidate.lua');assert(r.accepted,hrns.encode(r));approved=r.candidate.id
 return hrns.activate_candidate(approved)
end}
hrns.tool{name='inspect_probe',description='Observe activation with pending plan.',parameters=hrns.object({}),run=function(_,ctx)
 assert(hrns.live_status().active==approved and hrns.live_status().epoch==1)
 assert(ctx.state.plan[1].status=='pending' and ctx.state.plan[1].id=='remaining')
 assert(host.budget_status().requests_remaining==1,'model allowance reset')
 return hrns.live_status()
end}
'''


def status_fields(pid):
    return dict(line.split(":", 1) for line in Path(f"/proc/{pid}/status").read_text().splitlines())


def process_sample(pid):
    fields = status_fields(pid)
    if fields.get("State", "").strip().startswith(("Z", "X")):
        raise ProcessLookupError("worker exited during sampling")
    rollup = dict(line.split(":", 1) for line in Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines()[1:])
    times = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    try:
        io = dict(line.split(":", 1) for line in Path(f"/proc/{pid}/io").read_text().splitlines())
    except PermissionError:
        # procfs can deny IO access during exit after status/smaps were read.
        # Suppress only a verified terminal/gone process, never an unexplained
        # access failure for a live process or the controller.
        try:
            current = status_fields(pid)
        except (FileNotFoundError, ProcessLookupError):
            raise ProcessLookupError("process disappeared during IO sampling") from None
        if current.get("State", "").strip().startswith(("Z", "X")):
            raise ProcessLookupError("process exited during IO sampling") from None
        raise
    kb = lambda key: int(fields[key].split()[0]) * 1024
    return dict(pid=pid, start_ticks=int(times[19]), rss_bytes=kb("VmRSS"), hwm_bytes=kb("VmHWM"),
                pss_bytes=int(rollup["Pss"].split()[0]) * 1024, swap_bytes=kb("VmSwap"),
                cpu_ticks=int(times[11]) + int(times[12]), write_bytes=int(io["write_bytes"]))


def descendants(pid):
    result, pending = [], [pid]
    while pending:
        current = pending.pop()
        try:
            children = [int(value) for value in Path(f"/proc/{current}/task/{current}/children").read_text().split()]
        except (FileNotFoundError, ProcessLookupError):
            children = []
        result.extend(children)
        pending.extend(children)
    return result


class Sampler:
    def __init__(self, worker):
        info = worker.stat()
        self.identity = (info.st_dev, info.st_ino)
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.workers, self.samples, self.errors = {}, 0, []
        self.peaks = dict(worker_rss_bytes=0, worker_pss_bytes=0, controller_plus_workers_rss_bytes=0,
                          controller_plus_workers_pss_bytes=0, simultaneous_workers=0)
        self.controller_baseline = process_sample(os.getpid())

    def run(self):
        while not self.stop.is_set():
            try:
                own = process_sample(os.getpid())
                current = []
                for pid in descendants(os.getpid()):
                    try:
                        executable = Path(f"/proc/{pid}/exe").stat()
                        if (executable.st_dev, executable.st_ino) != self.identity:
                            continue  # exclude Python's fork/pre-exec address space
                        observed = process_sample(pid)
                    except (FileNotFoundError, ProcessLookupError):
                        continue
                    current.append(observed)
                    key = f"{pid}:{observed['start_ticks']}"
                    entry = self.workers.setdefault(key, dict(pid=pid, start_ticks=observed["start_ticks"], samples=0,
                        hwm_bytes=0, max_observed_swap_bytes=0, max_observed_cpu_ticks=0, max_observed_write_bytes=0))
                    entry["samples"] += 1
                    for field, source in [("hwm_bytes", "hwm_bytes"), ("max_observed_swap_bytes", "swap_bytes"),
                                          ("max_observed_cpu_ticks", "cpu_ticks"), ("max_observed_write_bytes", "write_bytes")]:
                        entry[field] = max(entry[field], observed[source])
                if current:
                    rss, pss = sum(p["rss_bytes"] for p in current), sum(p["pss_bytes"] for p in current)
                    for key, value in dict(worker_rss_bytes=rss, worker_pss_bytes=pss,
                        controller_plus_workers_rss_bytes=rss + own["rss_bytes"],
                        controller_plus_workers_pss_bytes=pss + own["pss_bytes"], simultaneous_workers=len(current)).items():
                        self.peaks[key] = max(self.peaks[key], value)
                    self.samples += 1
            except (FileNotFoundError, ProcessLookupError):
                pass
            except Exception as error:
                self.errors.append(type(error).__name__ + ": " + str(error))
                return
            self.stop.wait(.005)

    def finish(self):
        self.stop.set()
        self.thread.join(timeout=3)
        if self.thread.is_alive():
            raise RuntimeError("sampler did not stop")
        return dict(peaks=self.peaks, workers=list(self.workers.values()), samples=self.samples,
                    errors=self.errors, controller_baseline=self.controller_baseline, clock_ticks_per_second=os.sysconf("SC_CLK_TCK"))


def put(directory, name, value):
    path = directory / name
    path.write_text(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))
    return path


def bounded_line(stream, timeout=20, limit=1024 * 1024):
    """Read without buffered read-ahead or an unbounded readline wait."""
    deadline = time.monotonic() + timeout
    data = bytearray()
    with selectors.DefaultSelector() as selector:
        selector.register(stream, selectors.EVENT_READ)
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not selector.select(remaining):
                raise TimeoutError("worker frame deadline exceeded")
            part = os.read(stream.fileno(), 1)
            if not part:
                raise ValueError("worker exited before complete frame")
            data.extend(part)
            if len(data) > limit:
                raise ValueError("oversized worker frame")
            if part == b"\n":
                return bytes(data)


def invoke(worker, root, directory, fixture, plugin, *, task, preset, config, live=False):
    directory.mkdir(mode=0o700)
    config_path = put(directory, "config.json", config)
    command = [str(worker), "--root", str(root), "--preset", preset, "--task", str(put(directory, "task.json", task)),
        "--fixture", str(put(directory, "fixture.json", [reported(m) for m in fixture])),
        "--plugin", str(put(directory, "probe.lua", plugin)), "--config", str(config_path), "-p"]
    if live:
        command += ["--allow-exec", "--live-plugin", "workflow.lua", "--candidate-validator",
                    str(put(directory, "validator.json", ["/hrns-validator/workflow-check"]))]
        if preset == "standard":
            command += ["--extensions", "compaction,subagent,standard,parent_artifacts"]
    started = time.monotonic()
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               env={"PATH": os.defpath, "LANG": "C"}, start_new_session=True)
    try:
        if not live:
            stdout, stderr = process.communicate(timeout=20)
            result = json.loads(stdout)
        else:
            line = bounded_line(process.stdout)
            frame = json.loads(line)
            if frame["type"] != "executor_request" or frame["request"]["argv"][0] != "/hrns-validator/workflow-check":
                raise ValueError("unexpected validation frame")
            request = json.loads(frame["request"]["argv"][1])
            source = (root.parent.parent / GOOD_PATH).read_text()
            if request != dict(version=1, id=request["id"], source=source):
                raise ValueError("candidate source or validation identity mismatch")
            checks = []
            for status, expected in [("partial", "partial"), ("completed", "failed")]:
                validation = directory / f"validation-{status}"
                validation.mkdir(mode=0o700)
                validation_root = validation / "workspace"
                validation_root.mkdir(mode=0o700)
                outcome = invoke(worker, validation_root, validation / "inputs",
                    [call("plan", {"items": [{"id": "remaining", "description": "Unfinished", "status": "pending"}]}), finish(status, [])],
                    source + "\n" + HOLD, task=dict(version=1, id="validation", invocation_id=status,
                        objective="Frozen workflow gate checks."), preset="minimum", config=dict(max_requests=2, max_subagents=0))
                passed = (outcome["result"]["status"] == expected and outcome["result"]["usage"]["requests"] == 2
                          and outcome["exit_code"] == (0 if expected == "partial" else 1)
                          and not (validation_root / ".hrns").exists())
                checks.append(dict(name="pending_" + status, passed=passed))
                if not passed:
                    raise ValueError("independent validator behavior failed")
            receipt = dict(version=1, id=request["id"], source=source, accepted=True, checks=checks)
            response = dict(type="executor_response", response=dict(stdout=json.dumps(receipt), stderr="", exit_code=0,
                            timed_out=False, truncated=False, cleanup_confirmed=True))
            process.stdin.write((json.dumps(response) + "\n").encode())
            process.stdin.flush()
            stdout, stderr = process.communicate(timeout=20)
            result = json.loads(stdout)
        if len(stdout) > 128 * 1024 or len(stderr) > 65536:
            raise ValueError("unexpected final output size")
        put(directory, "stdout.json", stdout.decode())
        put(directory, "stderr.txt", stderr.decode())
        return dict(result=result, exit_code=process.returncode, elapsed_seconds_including_holds=time.monotonic() - started)
    finally:
        if process.poll() is None:
            # Delegated workers establish their own process groups. Kill these
            # descendants too rather than leaving a failed probe running.
            children = descendants(process.pid)
            for pid in reversed(children):
                try:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait(timeout=3)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--minimum", type=Path, required=True)
    parser.add_argument("--standard", type=Path, required=True)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--repetitions", type=int, required=True, choices=[1, 2, 3])
    parser.add_argument("--minimum-sha256", required=True)
    parser.add_argument("--standard-sha256", required=True)
    args = parser.parse_args()
    def deadline_expired(signum, frame):
        raise TimeoutError("overall probe deadline exceeded")
    signal.signal(signal.SIGALRM, deadline_expired)
    signal.signal(signal.SIGTERM, deadline_expired)
    signal.alarm(600)
    os.umask(0o077)
    directory = args.run_dir.resolve(strict=True)
    info = directory.stat()
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077 or not directory.is_relative_to(Path("/dev/shm")):
        raise ValueError("private owned /dev/shm trial directory required")
    if (directory / "report.json").exists():
        raise ValueError("report already exists; no repeat")
    good = (directory / GOOD_PATH).read_text()
    exemption = '  if host.task_mode and (state.depth or 0) == 0 and type(outcome) == "table"\n    and (outcome.status == "partial" or outcome.status == "blocked"\n      or outcome.status == "failed" or outcome.status == "cancelled") then return end\n'
    if exemption not in good:
        raise ValueError("unexpected frozen workflow")
    report = dict(kind="physical_pi_managed_parent_resource_probe_v1", passed=False, physical_pi=True, real_model_requests=0,
        repetitions=args.repetitions, hold_ms_per_model_return=HOLD_MS, hold_ms_done=HOLD_MS, trials=[],
        scope="Sampled simultaneous worker RSS/PSS, optional Python controller RSS/PSS and observed worker HWM/CPU/IO. Inputs/workspaces are tmpfs; immutable binaries are disk-backed.",
        excludes=["SSH", "OS/kernel", "tmpfs/kernel cache from RSS/PSS sums", "real provider/broker", "external tool deployment"],
        caveats=["Synthetic responses, not live quality or latency.", "RSS sums double-count shared pages; PSS reported separately.",
                 "5ms sampling can miss aggregate peaks/final CPU/IO ticks; HWM is observed before process exit.",
                 "Completion/model holds improve observability but are included in elapsed time.",
                 "No population p95, worst-case memory or complete deployment accounting."])
    try:
        for profile in ["minimum", "standard"]:
            worker = getattr(args, profile).resolve(strict=True)
            expected = getattr(args, profile + "_sha256")
            if hashlib.sha256(worker.read_bytes()).hexdigest() != expected:
                raise ValueError("worker digest mismatch")
            for workload in ["delegation", "live"]:
                for repetition in range(args.repetitions):
                    trial = directory / f"{profile}-{workload}-{repetition}"
                    trial.mkdir(mode=0o700)
                    root = trial / "workspace"
                    root.mkdir(mode=0o700)
                    task = dict(version=1, id="resource", invocation_id="one", objective="Frozen offline resource workload.",
                                memory=["p" * MEMORY_BYTES], capabilities=dict(write=True, exec=workload == "live"))
                    config = dict(max_requests=4 if workload == "delegation" else 5, max_subagents=1 if workload == "delegation" else 0,
                                  max_total_tokens=1000, executor_stdio=workload == "live", http_timeout_secs=30)
                    if workload == "delegation":
                        fixture = [call("delegate_probe", {}), call("write", dict(path="child.txt", content="child result 日本語")),
                                   finish("partial", ["child.txt"]), finish("completed", [])]
                        plugin = DELEGATION
                    else:
                        put(root, "workflow.lua", good.replace(exemption, ""))
                        fixture = [call("plan", dict(items=[dict(id="remaining", description="Unfinished", status="pending")])),
                                   call("write", dict(path="candidate.lua", content=good)), call("activate_probe", {}),
                                   call("inspect_probe", {}), finish("partial", ["candidate.lua"])]
                        plugin = LIVE
                    sampler = Sampler(worker)
                    sampler.thread.start()
                    observation = dict(profile=profile, workload=workload, repetition=repetition, worker_sha256=expected, passed=False)
                    report["trials"].append(observation)
                    try:
                        measured = invoke(worker, root, trial / "inputs", fixture, plugin, task=task, preset=profile, config=config, live=workload == "live")
                        observation.update(measured)
                    finally:
                        observation["memory"] = sampler.finish()
                    memory = observation["memory"]
                    result = observation["result"]
                    expected_workers = 2 if workload == "delegation" else 3
                    if (observation["exit_code"] != 0 or result["status"] != ("completed" if workload == "delegation" else "partial")
                        or result["usage"]["requests"] != config["max_requests"] or not result["usage"]["usage_complete"]
                        or (root / ".hrns").exists() or memory["errors"] or not memory["samples"]
                        or len(memory["workers"]) != expected_workers or memory["peaks"]["simultaneous_workers"] != 2):
                        raise ValueError("resource workload/protocol/observation failed")
                    if workload == "delegation" and (root / "child.txt").read_text() != "child result 日本語":
                        raise ValueError("child effect missing")
                    files = [p for p in trial.rglob("*") if p.is_file()]
                    observation["tmpfs_file_logical_bytes"] = sum(p.stat().st_size for p in files)
                    observation["tmpfs_file_allocated_data_bytes"] = sum(p.stat().st_blocks * 512 for p in files)
                    observation["passed"] = True
                    (directory / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        report["passed"] = True
    except Exception as error:
        report["error_type"] = type(error).__name__
        report["error"] = str(error)
        raise
    finally:
        (directory / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps({"passed": report["passed"], "trials": len(report["trials"]), "report": str(directory / "report.json")}))


if __name__ == "__main__":
    main()
