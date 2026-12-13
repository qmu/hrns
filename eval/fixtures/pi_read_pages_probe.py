"""Physical Pi regression of bounded UTF-8 read continuation; offline only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat

from pi_child_probe import call, finish, invoke

PLUGIN = '''local reads, content = 0, ""
hrns.on("tool_end", function(event)
  if event.name ~= "read" then return end
  assert(not event.is_error and #event.result <= 256)
  reads = reads + 1
  local header, chunk = event.result:match("^([^\\n]*)\\n(.*)$")
  assert(header and chunk)
  local expected = ({126, 252, 303})[reads]
  assert(header:find("next_byte_offset=" .. expected .. " ", 1, true))
  content = content .. chunk
end)
hrns.on("before_finish", function(state)
  assert(reads == 3 and content == string.rep("日", 100) .. "END")
  state.task_outcome.handoff = hrns.encode({reads=reads, reconstructed_bytes=#content})
  host.task_outcome(state.task_outcome)
end)
hrns.on("done", function() host.sleep(500) end)
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", type=Path, required=True)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    directory, worker = args.run_dir.resolve(strict=True), args.worker.resolve(strict=True)
    info = directory.stat()
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise ValueError("private owned trial directory required")
    if hashlib.sha256(worker.read_bytes()).hexdigest() != args.sha256:
        raise ValueError("worker hash mismatch")
    os.umask(0o077)
    plugin = directory / "pages.lua"
    plugin.write_text(PLUGIN)
    config = directory / "config.json"
    config.write_text('{"tool_output_bytes":256}')
    report = dict(kind="physical_pi_read_pages_offline", worker_sha256=args.sha256,
                  probe_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  real_model_requests=0, passed=False, trials=[])
    try:
        for index in range(3):
            trial = directory / f"trial-{index}"
            trial.mkdir()
            root = trial / "workspace"
            root.mkdir()
            source = "日" * 100 + "END"
            (root / "long.txt").write_text(source)
            task = dict(version=1, id=f"pages-{index}", invocation_id="one",
                        objective="Offline UTF-8 continuation validation.", memory=[],
                        capabilities=dict(write=False, exec=False),
                        limits=dict(max_requests=8, max_total_tokens=100000))
            fixture = [call("read", dict(path="long.txt")),
                       call("read", dict(path="long.txt", byte_offset=126)),
                       call("read", dict(path="long.txt", byte_offset=252)),
                       finish("completed", [], "")]
            measured = invoke(worker, root, task, fixture, plugin, trial, config=config)
            report["trials"].append(measured)
            result = measured["result"]
            if (measured["exit_code"] != 0 or measured["timed_out"] or not measured["samples"]
                    or result["status"] != "completed" or result["usage"]["requests"] != 4
                    or result["effects"] != [] or set(p.name for p in root.iterdir()) != {"long.txt"}
                    or (root / "long.txt").read_text() != source):
                raise ValueError("read continuation failed")
        report["passed"] = True
    except Exception as error:
        report["error_type"] = type(error).__name__
        raise
    finally:
        (directory / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps(report))


if __name__ == "__main__": main()
