"""Offline Pi context/artifact workload; not live quality or deployment memory."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat

from pi_child_probe import call, finish, invoke


PLUGIN = '''hrns.tool {
  name = "probe_payload", description = "Return a bounded synthetic probe file through the public extension API.",
  parameters = hrns.object({path={type="string"}}, {"path"}),
  run = function(args) return host.read(args.path) end,
}
local requests, largest, reads, references, memory_seen = 0, 0, 0, 0, false
hrns.on("before_request", function(request)
  requests = requests + 1
  largest = math.max(largest, #hrns.encode(request.messages))
  local input = hrns.decode(request.messages[2].content)
  assert(#input.parent_memory == 1 and input.parent_memory[1] == string.rep("m", 8000))
  memory_seen = true
end)
hrns.on("tool_end", function(event)
  if event.name == "probe_payload" then
    assert(not event.is_error)
    reads = reads + 1
    if event.result:find("bounded saved output", 1, true) then references = references + 1 end
  end
end)
hrns.on("before_finish", function(state)
  assert(requests == 2 and reads == 4 and references == 4 and memory_seen)
  assert(largest >= 32768 and largest <= hrns.config.context_bytes)
  state.task_outcome.handoff = hrns.encode({requests=requests, reads=reads,
    saved_output_references=references, parent_memory_bytes=8000,
    largest_messages_bytes=largest, configured_context_bytes=hrns.config.context_bytes})
  host.task_outcome(state.task_outcome)
end)
hrns.on("done", function() host.sleep(500) end)
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", type=Path, required=True)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--repetitions", type=int, default=3)
    args = parser.parse_args()
    directory, worker = args.run_dir.resolve(strict=True), args.worker.resolve(strict=True)
    info = directory.stat()
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise ValueError("private owned trial directory required")
    if not 1 <= args.repetitions <= 3 or hashlib.sha256(worker.read_bytes()).hexdigest() != args.sha256:
        raise ValueError("invalid repetitions or worker digest")
    os.umask(0o077)
    plugin = directory / "context.lua"
    plugin.write_text(PLUGIN)
    report = dict(kind="physical_pi_offline_context_artifact_probe", passed=False,
                  worker_sha256=args.sha256,
                  probe_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  invoke_helper_sha256=hashlib.sha256(Path(__file__).with_name("pi_child_probe.py").read_bytes()).hexdigest(),
                  real_model_requests=0, physical_pi_tested=True, trials=[],
                  scope="Worker VmHWM with 8000-byte parent memory and four 65536-byte public-extension results; trusted validation hooks and 500ms completion hold included.",
                  excludes=["SSH", "Python probe", "parent/controller", "external tools", "OS"],
                  caveats=["Fixture responses, not a live provider or quality comparison.",
                           "Not p95, worst-case memory, deployment accounting or a compaction workload.",
                           "Source files and probe fixtures are disk-backed in a private probe directory; not a disk-free deployment claim."])
    try:
        for index in range(args.repetitions):
            trial = directory / f"trial-{index}"
            trial.mkdir()
            root = trial / "workspace"
            root.mkdir()
            payloads = {f"payload-{i}.txt": chr(97+i) * 65536 for i in range(4)}
            for name, content in payloads.items(): (root / name).write_text(content)
            task = dict(version=1, id=f"context-{index}", invocation_id="one",
                        objective="Offline bounded context and large-result retention probe.",
                        memory=["m" * 8000], capabilities=dict(write=False, exec=False),
                        limits=dict(max_requests=8, max_total_tokens=100000))
            calls = []
            for i, name in enumerate(payloads):
                action = call("probe_payload", dict(path=name))["tool_calls"][0]
                action["id"] = f"payload-{i}"
                calls.append(action)
            fixture = [{"role":"assistant", "tool_calls":calls}, finish("completed", [], "")]
            measured = invoke(worker, root, task, fixture, plugin, trial)
            report["trials"].append(measured)
            result = measured["result"]
            if (measured["exit_code"] != 0 or measured["timed_out"] or not measured["samples"]
                    or result["status"] != "completed" or result["id"] != task["id"]
                    or result["invocation_id"] != "one" or result["usage"]["requests"] != 2
                    or result["effects"] != [] or (root / ".hrns").exists()
                    or set(p.name for p in root.iterdir()) != set(payloads)
                    or any((root / name).read_text() != content for name, content in payloads.items())):
                raise ValueError("context/artifact workload failed")
            measured["context_observation"] = json.loads(result["handoff"])
        report["passed"] = True
    except Exception as error:
        report["error_type"] = type(error).__name__
        raise
    finally:
        (directory / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps(report))


if __name__ == "__main__": main()
