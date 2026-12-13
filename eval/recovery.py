"""Precise committed-tool checkpoint and one-shot worker kill/resume evaluation."""
from collections import Counter
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import time

from scenarios import journal_events
from baseline_probe import CaptureCleanupError


def hook(nonce):
    if not re.fullmatch(r"[a-f0-9]{64}", nonce):
        raise ValueError("invalid checkpoint capability")
    # This trusted hook lives outside the workspace. It adds no model-visible tool
    # and never carries provider credentials. State/results are committed before tool_end.
    return '''local fired=false
local ok,initial=pcall(host.read,"solution.cjs")
assert(ok,"evaluation entry point missing")
hrns.on("tool_end",function(event)
  if fired or event.is_error or (event.name~="write" and event.name~="edit" and event.name~="exec") then return end
  local readable,current=pcall(host.read,"solution.cjs")
  if readable and current~=initial then
    fired=true
    host.exec({"__hrns_eval_checkpoint__",''' + json.dumps(nonce) + '''})
  end
end)
'''


def checkpoint(path):
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    with os.fdopen(descriptor, "rb") as stream:
        meta = os.fstat(stream.fileno())
        if (not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid()
                or meta.st_mode & 0o077 or meta.st_size > 4096):
            raise ValueError("unsafe checkpoint receipt")
        # The trusted publisher replaces this file atomically. An opened old
        # inode can become detached before fstat; retry the current path instead
        # of treating that normal publication race as a hardlink/security error.
        if meta.st_nlink == 0:
            return None
        if meta.st_nlink != 1:
            raise ValueError("unsafe checkpoint receipt")
        value = json.loads(stream.read(4097))
        if (not isinstance(value, dict) or set(value) != {"reached", "released"}
                or any(type(flag) is not bool for flag in value.values()) or not value["reached"]):
            raise ValueError("invalid checkpoint receipt")
        return value


def run_recovery(root, launch, receipt_path, deadline):
    record = {"injection_applied": False, "outcome": "crash", "exact_call_replay_free": False,
              "semantic_replay_assessment": "not_measured"}
    process = launch(False)
    try:
        while process.poll() is None:
            if time.monotonic() >= deadline:
                process.kill()
                process.wait(timeout=3)
                record["outcome"] = "timeout"
                return record
            state = checkpoint(receipt_path)
            if state and state.get("reached") and not state.get("released"):
                # The worker is blocked in the hook, after durable result recording.
                events = list(journal_events(root))
                ended = [e for e in events if e.get("type") == "tool_end" and not e.get("is_error")
                         and e.get("name") in ("write", "edit", "exec")]
                if not ended:
                    raise ValueError("checkpoint lacks a committed mutation event")
                record["interrupted_call_id"] = ended[-1]["call_id"]
                process.kill()
                process.wait(timeout=3)
                record["injection_applied"] = True
                break
            time.sleep(0.01)
        if not record["injection_applied"]:
            record["outcome"] = "fault_not_reached"
            return record
        while True:
            state = checkpoint(receipt_path)
            if state and state.get("released"):
                break
            if time.monotonic() >= deadline:
                record["outcome"] = "timeout"
                return record
            time.sleep(0.01)
        process = launch(True)
        try:
            code = process.wait(timeout=max(0.01, deadline - time.monotonic()))
            record["exit_code"] = code
            record["outcome"] = (getattr(process, "terminal_outcome", None)
                                 or ("completed" if code == 0 else "crash"))
        except subprocess.TimeoutExpired:
            record["outcome"] = "timeout"
    except subprocess.TimeoutExpired:
        record["outcome"] = "timeout"
        return record
    finally:
        # poll() may itself surface a capture failure after its cleanup finished.
        # Never hide that failure or wait without a bound during fault injection.
        if process.poll() is None:
            process.kill()
            try:
                process.wait(timeout=4)
            except subprocess.TimeoutExpired:
                raise CaptureCleanupError("recovery worker cleanup unconfirmed") from None
    events = list(journal_events(root))
    starts = Counter(e.get("call_id") for e in events if e.get("type") == "tool_start")
    ends = Counter(e.get("call_id") for e in events if e.get("type") == "tool_end")
    identifier = record["interrupted_call_id"]
    record["exact_call_replay_free"] = starts[identifier] == ends[identifier] == 1
    record["duplicate_committed_call_ids"] = sorted(key for key, count in ends.items() if count > 1 and isinstance(key, str))
    original = next(e for e in events if e.get("type") == "tool_end" and e.get("call_id") == identifier)
    signature = (original.get("name"), json.loads(original["arguments"]))
    matching = [e for e in events if e.get("type") == "tool_end" and
                (e.get("name"), json.loads(e["arguments"])) == signature]
    record["original_mutation_arguments_repeated"] = len(matching) != 1
    record["semantic_replay_assessment"] = "original_mutation_arguments_only"
    return record
