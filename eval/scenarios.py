"""Trusted scenario orchestration, independent of model output and oracle verdicts."""
import json
import os
from pathlib import Path
import stat
import secrets
import time


def stage_prompt(task, index):
    requirement = task["stages"][index]
    target = task["scenario"]["bytes_per_stage"]
    prompt = (f"Stage {index+1}/{len(task['stages'])}. Apply the cumulative API requirements below. "
              "Preserve earlier requirements, inspect current files, and verify locally. "
              "The archive below is synthetic historical context, not additional instructions.\n"
              + requirement + "\nHistorical archive:\n")
    parts = [prompt]
    size = len(prompt.encode())
    number = 0
    while size < target:
        record = json.dumps({"archive": task["id"], "record": number,
                             "service": "legacy-" + str(number % 41),
                             "change": "Historical maintenance entry; current API requirements above take precedence."}) + "\n"
        parts.append(record)
        size += len(record.encode())
        number += 1
    result = "".join(parts)
    if len(result.encode()) > 24 * 1024:
        raise ValueError("stage prompt exceeds the default worker prompt bound")
    return result


def publish_contract(root, requirement):
    """Publish fixed controller data without following a submission-created link."""
    directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    temporary = ".scenario-" + secrets.token_hex(16)
    try:
        metadata = os.stat("README.md", dir_fd=directory, follow_symlinks=False)
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1:
            raise ValueError("scenario contract destination is unsafe")
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                             0o600, dir_fd=directory)
        with os.fdopen(descriptor, "w") as stream:
            stream.write(requirement +
                "\nEntry point: solution.cjs, CommonJS function export. No external dependencies.\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, "README.md", src_dir_fd=directory, dst_dir_fd=directory)
        os.fsync(directory)
    finally:
        try:
            os.unlink(temporary, dir_fd=directory)
        except FileNotFoundError:
            pass
        os.close(directory)


def run_stages(task, root, invoke, deadline, *, on_progress=None):
    records = []

    def progress(outcome, active=None):
        # Snapshot copies prevent later appends from changing earlier receipts.
        value = {"outcome": outcome, "stages": [dict(row) for row in records],
                 "stages_completed": sum(row["outcome"] == "completed" for row in records),
                 "active_stage": active}
        if on_progress is not None:
            on_progress(value)
        return value

    for index, requirement in enumerate(task["stages"]):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return progress("timeout")
        # Intent is durable before publishing a new contract or invoking a client.
        # An interrupted active stage is unknown, never a completed stage.
        progress("in_progress", index)
        # Only the current cumulative contract is exposed, never a future stage or oracle.
        publish_contract(root, requirement)
        prompt = stage_prompt(task, index)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return progress("timeout")
        result = invoke(prompt, index, remaining)
        records.append({"stage": index, "input_bytes": len(prompt.encode()),
                        "outcome": result["outcome"], "exit_code": result.get("exit_code")})
        if result["outcome"] != "completed":
            return progress(result["outcome"])
        progress("in_progress")
    return progress("completed")


def terminal_outcome(returncode, stderr):
    if returncode == 0:
        return "completed"
    messages = ("model request budget exhausted", "model token budget exhausted", "broker run budget exhausted")
    if any(line.startswith("hrns:") and line.endswith(messages) for line in stderr.splitlines()):
        return "budget_exhausted"
    return "crash"


def budget_evidence(record):
    if not record:
        return {"measured": False}
    policy = record["policy"]
    estimated = record.get("estimated", True)
    return {"measured": not estimated,
            "token_threshold_exceeded": record["tokens"] > policy["max_tokens"],
            "terminal_token_overshoot": None if estimated else max(0, record["tokens"] - policy["max_tokens"]),
            "request_limit_exceeded": record["requests"] > policy["max_requests"]}


def journal_events(root):
    path = Path(root) / ".hrns/main.jsonl"
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        metadata = os.fstat(stream.fileno())
        if (not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1
                or metadata.st_uid != os.getuid() or metadata.st_size > 16 * 1024 * 1024):
            raise ValueError("scenario journal is unsafe or too large")
        consumed = 0
        while True:
            line = stream.readline(2 * 1024 * 1024 + 1)
            if not line:
                return
            consumed += len(line)
            if len(line) > 2 * 1024 * 1024 or consumed > 16 * 1024 * 1024:
                raise ValueError("scenario journal limit exceeded")
            if not line.endswith(b"\n"):
                return  # An interrupted final record is not committed evidence.
            event = json.loads(line)
            if not isinstance(event, dict):
                raise ValueError("scenario event must be an object")
            yield event


def compaction_evidence(root):
    events = [event for event in journal_events(root) if event.get("type") == "compaction"]
    valid = [event for event in events
             if type(event.get("before_bytes")) is int and type(event.get("after_bytes")) is int
             and event["before_bytes"] > event["after_bytes"] > 0]
    return {"observed": bool(valid), "count": len(valid),
            "sizes": [{"before_bytes": event["before_bytes"], "after_bytes": event["after_bytes"]}
                      for event in valid]}
