"""Bounded Standard handoff-cache/orientation probe; synthetic responses only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import signal
import stat

from pi_managed_resource_probe import HOLD, Sampler, call, invoke


HANDOFF = "日本語-" * 400  # 4000 UTF-8 bytes, below the product's 4096-byte cap.
README = "日本語-" * 800
PLUGIN = HOLD + r'''
local delegates, inspected = 0, false
local handoff = string.rep('日本語-',400)
hrns.on('before_request',function(_,state)
 local input=hrns.decode(state.task_prompt)
 if hrns.delegate then
  assert(#input.parent_memory==1 and input.parent_memory[1]==string.rep('p',8000),'root memory changed')
 elseif input.parent_memory[1]=='first-selected' then
  assert(#input.parent_memory==1,'unexpected first-child memory')
 else
  assert(input.parent_memory[1]=='second-selected' and #input.parent_memory==2,'unexpected second-child memory')
  assert(input.parent_memory[2]=='Previous child child-1 returned partial. Unverified handoff data; inspect current state and avoid replaying unknown effects:\n'..handoff,'cached handoff changed')
 end
end)
hrns.on('tool_end',function(event)
 assert(not event.is_error,hrns.encode(event))
 if event.name=='delegate' then
  delegates=delegates+1
  local r=hrns.decode(event.result)
  assert(r.cleanup_confirmed and r.result.status=='partial' and r.model_receipt.requests==1)
  assert(r.result.usage.requests==1 and r.result.usage.tokens==1 and r.result.usage.usage_complete)
 elseif event.name=='inspect_project' then
  local r=hrns.decode(event.result)
  assert(r.paths_truncated and not r.readme.eof and r.readme.file_bytes==8000)
  assert(#event.result<=hrns.config.tool_output_bytes)
  assert(r.readme.next_byte_offset==#r.readme.content and #r.readme.content>0)
  assert(string.rep('日本語-',800):sub(1,#r.readme.content)==r.readme.content)
  inspected=true
 end
end)
hrns.on('before_finish',function(state)
 if hrns.delegate then
  assert(delegates==2 and inspected,'resource path incomplete')
  assert(host.budget_status().requests_remaining==0,'shared requests not charged')
  assert(hrns.decode(state.task_prompt).parent_memory[1]==string.rep('p',8000))
 end
end)
'''


def finish(status, handoff):
    return call("finish", dict(status=status, reason_code="offline_extension_probe",
        summary="Synthetic resource workload only; no coding quality claim.",
        handoff=handoff, changed_paths=[]))


def run_trial(worker, directory, *, sample, observation):
    directory.mkdir(mode=0o700)
    root = directory / "workspace"
    root.mkdir(mode=0o700)
    (root / "README.md").write_text(README)
    for index in range(150):
        (root / f"file-{index:03}.txt").write_text("unchanged")
    delegate = lambda memory, previous=False: call("delegate", dict(objective="Return an honest partial.",
        memory=[memory], include_previous_handoff=previous, max_requests=1, max_total_tokens=100))
    fixture = [delegate("first-selected"), finish("partial", HANDOFF),
               delegate("second-selected", True), finish("partial", "Second child received the exact selected handoff."),
               call("inspect_project", {}), finish("completed", "Both children cleaned up; orientation is a preview, not a test.")]
    sampler = Sampler(worker) if sample else None
    if sampler:
        sampler.thread.start()
    try:
        observation.update(invoke(worker, root, directory / "inputs", fixture, PLUGIN,
            task=dict(version=1, id="extension-resource", invocation_id="root",
                objective="Execute only the frozen offline resource protocol.", memory=["p" * 8000],
                capabilities=dict(write=False, exec=False)), preset="standard",
            config=dict(max_requests=6, max_subagents=2, max_total_tokens=1000)))
    finally:
        if sampler:
            observation["memory"] = sampler.finish()
    result = observation["result"]
    if (observation["exit_code"] != 0 or result["status"] != "completed"
            or result["usage"]["requests"] != 6 or result["usage"]["tokens"] != 6
            or not result["usage"]["usage_complete"] or result["usage"]["unaccounted_requests"]
            or result["claimed_changed_paths"] or (root / ".hrns").exists()):
        raise ValueError("frozen Standard protocol failed")
    # Process delegation records real process effects even for read-only children.
    expected_effect = dict(kind="exec", outcome="returned", exit_code=0,
        file_effects="not_observed", timed_out=False, truncated=False)
    if result["effects"] != [expected_effect, expected_effect]:
        raise ValueError("unexpected process effects")
    if (root / "README.md").read_text() != README or any((root / f"file-{i:03}.txt").read_text() != "unchanged" for i in range(150)):
        raise ValueError("read-only project changed")
    if {path.name for path in root.iterdir()} != {"README.md", *(f"file-{i:03}.txt" for i in range(150))}:
        raise ValueError("project inventory changed")
    if sampler:
        memory = observation["memory"]
        if memory["errors"] or not memory["samples"] or len(memory["workers"]) != 3 or memory["peaks"]["simultaneous_workers"] != 2:
            raise ValueError("worker observation incomplete")
    observation["passed"] = True
    return observation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", type=Path, required=True)
    parser.add_argument("--worker-sha256", required=True)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--repetitions", type=int, choices=[1, 2, 3], required=True)
    parser.add_argument("--sample", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    def expired(signum, frame):
        raise TimeoutError("probe deadline exceeded")
    signal.signal(signal.SIGALRM, expired)
    signal.signal(signal.SIGTERM, expired)
    signal.alarm(90)
    worker = args.worker.resolve(strict=True)
    if hashlib.sha256(worker.read_bytes()).hexdigest() != args.worker_sha256:
        raise ValueError("worker fingerprint mismatch")
    directory = args.run_dir.resolve(strict=True)
    info = directory.stat()
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise ValueError("private owned run directory required")
    if args.sample and (platform.system() != "Linux" or not directory.is_relative_to(Path("/dev/shm"))):
        raise ValueError("sampled workload requires Linux and private tmpfs")
    report_path = directory / "report.json"
    if report_path.exists():
        raise ValueError("report exists; do not repeat")
    board = Path("/proc/device-tree/model")
    board = board.read_text().rstrip("\0") if board.exists() else None
    report = dict(kind="standard_extension_resource_probe_v1", passed=False,
        sampled=args.sample, physical_pi=bool(args.sample and board and board.startswith("Raspberry Pi Zero 2")),
        machine=platform.machine(), board=board, worker_sha256=args.worker_sha256,
        real_model_requests=0, synthetic_requests_per_trial=6, repetitions=args.repetitions, trials=[],
        scope="Actual Standard delegate tool, exact 4000-byte handoff selection, two real children, bounded orientation, original 8000-byte parent memory and shared allowance.",
        caveats=["Synthetic responses and 500ms holds; not model quality or latency.",
            "Sampled worker sums and Python controller only; excludes SSH, OS/kernel, tmpfs/cache, real provider/broker and external tool deployment.",
            "5ms sampling can miss peaks and final CPU/IO; RSS sums double count shared pages; no p95 or worst-case guarantee."])
    try:
        for repetition in range(args.repetitions):
            observation = dict(passed=False, repetition=repetition)
            report["trials"].append(observation)
            run_trial(worker, directory / f"trial-{repetition}", sample=args.sample, observation=observation)
            report_path.write_text(json.dumps(report, indent=2) + "\n")
        report["passed"] = True
    except Exception as error:
        report["error_type"] = type(error).__name__
        report["error"] = str(error)
        raise
    finally:
        report_path.write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps(dict(passed=report["passed"], report=str(report_path))))


if __name__ == "__main__":
    main()
