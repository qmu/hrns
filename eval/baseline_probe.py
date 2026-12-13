"""Native baseline connectivity probe. No external request/token enforcement yet."""
import argparse
import hashlib
import json
import os
import re
import signal
from pathlib import Path
import subprocess
import tempfile
import time
import sys
import math

sys.path.insert(0, str(Path(__file__).resolve().parent / "legacy_control"))
from executor import collect
from wire_json import unique_keys, reject_constant

MARKER = "HRNS_BASELINE_OK"


class CaptureLimitExceeded(subprocess.SubprocessError):
    pass


class CaptureCleanupError(subprocess.SubprocessError):
    pass


def signal_group(group, action):
    # Darwin can briefly return EPERM while the last member is being reaped.
    # Only a subsequent ESRCH proves absence; persistent denial is not cleanup.
    deadline = time.monotonic() + .2
    while True:
        try:
            os.killpg(group, action)
            return
        except ProcessLookupError:
            return
        except PermissionError:
            if time.monotonic() >= deadline:
                raise CaptureCleanupError("native client group cleanup unconfirmed") from None
            time.sleep(.01)


def reap_group(process):
    """Always reap the owned leader, even if Darwin denies a zombie-group signal."""
    try:
        signal_group(process.pid, signal.SIGKILL)
    except (OSError, CaptureCleanupError):
        # Reaping may be required before a transient EPERM becomes ESRCH.
        # This is not cleanup proof; retry the group signal after wait below.
        pass
    try:
        process.kill()
        code = process.wait(timeout=3)
    except (OSError, subprocess.SubprocessError):
        raise CaptureCleanupError("native client leader cleanup unconfirmed") from None
    signal_group(process.pid, signal.SIGKILL)
    return code


def capture(command, root, env, timeout, *, output_limit=8 * 1024 * 1024, input_data=None, cancelled=lambda: False,
            process_started=None):
    if (type(output_limit) is not int or not 1 <= output_limit <= 8 * 1024 * 1024
            or type(timeout) not in (int, float) or not math.isfinite(timeout) or not 0 < timeout <= 3600):
        raise ValueError("invalid native capture limits")
    if input_data is not None and (not isinstance(input_data, bytes) or len(input_data) > 24 * 1024):
        raise ValueError("native prompt input exceeds limit or is not bytes")
    process = subprocess.Popen(command, cwd=root, env=env, stdin=subprocess.PIPE if input_data is not None else subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    deadline = time.monotonic() + timeout
    finished = False
    try:
        if process_started is not None:
            process_started(process)
        output, truncated, timed_out = collect(process, output_limit, deadline, cancelled, stop_on_truncation=True, input_bytes=input_data)
        if truncated:
            raise CaptureLimitExceeded("native client output limit exceeded")
        if timed_out:
            raise subprocess.TimeoutExpired(command, timeout, output=bytes(output["stdout"]),
                                            stderr=bytes(output["stderr"]))
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired(command, timeout)
        code = process.wait(timeout=remaining)
        finished = True
        return subprocess.CompletedProcess(command, code, bytes(output["stdout"]), bytes(output["stderr"]))
    finally:
        try:
            if not finished:
                reap_group(process)
        finally:
            if input_data is not None:
                process.stdin.close()
            process.stdout.close()
            process.stderr.close()


def safe_usage(value):
    if not isinstance(value, dict):
        return None
    known = {"input", "output", "reasoning", "input_tokens", "output_tokens", "total_tokens",
             "cached_input_tokens", "cache_write_input_tokens", "reasoning_output_tokens", "read", "write"}
    output = {key: number for key, number in value.items()
              if key in known and type(number) is int and 0 <= number <= 10**12}
    if isinstance(value.get("cache"), dict):
        output["cache"] = safe_usage(value["cache"])
    return output


def setup(agent, binary, model, root):
    if agent == "opencode":
        config = {
            "agents": {"hrns_probe": {"mode": "primary", "steps": 1,
                       "permissions": [{"action": "*", "resource": "*", "effect": "deny"}]}},
            "providers": {"openai": {"models": {model: {
                "variants": [{"id": "hrns_low", "settings": {"reasoningEffort": "low"}}]}}}},
        }
        (root / "opencode.json").write_text(json.dumps(config))
        return [str(binary), "run", "--standalone", "--agent", "hrns_probe", "--title", "hrns-connectivity-probe",
                "--model", f"openai/{model}#hrns_low", "--format", "json",
                f"Reply with exactly the following string and nothing else: {MARKER}"]
    command = [str(binary), "--no-daemon", "--ask-for-approval", "never"]
    for flag in ("shell_tool", "apps", "plugins", "multi_agent", "hooks", "goals",
                 "browser_use", "computer_use", "shell_snapshot", "unbounded_connection_retries", "view_image"):
        command += ["--disable", flag]
    return command + ["exec", "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check",
                      "--ephemeral", "--sandbox", "read-only", "--json", "--color", "never",
                      "--model", model, "-c", 'model_reasoning_effort="low"',
                      "-c", 'web_search="disabled"',
                      f"Reply with exactly the following string and nothing else: {MARKER}"]


def events(data):
    parsed = []
    for line in data.splitlines():
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict):
            parsed.append(item)
    return parsed


def assess(agent, parsed, marker=MARKER):
    texts = []
    usage = []
    tool_events = 0
    completed = False
    for event in parsed:
        if agent == "codex":
            if event.get("type") == "turn.completed":
                completed = True
                usage.append(safe_usage(event.get("usage")))
            item = event.get("item")
            if isinstance(item, dict):
                if event.get("type") == "item.completed" and item.get("type") == "agent_message":
                    texts.append(item.get("text", ""))
                if item.get("type") in ("command_execution", "mcp_tool_call", "file_change", "web_search"):
                    tool_events += 1
        else:
            part = event.get("part")
            if not isinstance(part, dict):
                part = {}
            if event.get("type") == "text" and isinstance(part.get("text"), str):
                texts.append(part["text"])
            if event.get("type") == "step_finish":
                completed = True
                usage.append(safe_usage(part.get("tokens")))
            if event.get("type") == "tool_use":
                tool_events += 1
    return {"marker_matched": "".join(texts).strip() == marker,
            "completion_event_observed": completed, "reported_usage": usage,
            "tool_events_observed": tool_events}


def saved_completion(data):
    if not isinstance(data, dict) or not isinstance(data.get("messages"), list):
        return {"completion_record_verified": False}
    completed = [message for message in data["messages"] if isinstance(message, dict)
                 and message.get("type") == "assistant" and message.get("finish") in ("stop", "end_turn")
                 and isinstance(message.get("time"), dict)
                 and type(message["time"].get("completed")) is int and message["time"]["completed"] > 0]
    turns = [message for message in data["messages"] if isinstance(message, dict)
             and message.get("type") in ("assistant", "user")]
    last_completed = bool(turns and completed and turns[-1] is completed[-1] and turns[-1].get("error") is None)
    return {"completion_record_verified": last_completed,
            "saved_reported_usage": [safe_usage(message.get("tokens")) for message in completed]}


def fresh_completion(data, prompt, previous_ids=()):
    result = saved_completion(data)
    if not isinstance(data, dict) or not isinstance(data.get("messages"), list):
        return result
    turns = [item for item in data.get("messages", []) if isinstance(item, dict)
             and item.get("type") in ("user", "assistant")]
    identifiers = [item.get("id") for item in turns]
    valid = (all(isinstance(identifier, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}", identifier)
                 for identifier in identifiers) and len(set(identifiers)) == len(identifiers))
    users = [item for item in turns if item["type"] == "user"]
    prior = set(previous_ids)
    encoding = None
    if users and isinstance(prompt, str):
        admitted = users[-1].get("text")
        if admitted == prompt:
            encoding = "literal"
    result["completion_record_verified"] = bool(
        valid and result["completion_record_verified"] and users
        and encoding is not None and users[-1]["id"] not in prior
        and turns[-1]["type"] == "assistant" and turns[-1]["id"] not in prior
        and turns.index(users[-1]) < len(turns) - 1)
    if valid:
        result["message_ids"] = identifiers
        if users and turns and turns[-1]["type"] == "assistant":
            admitted = users[-1].get("text")
            timing = turns[-1].get("time")
            completed_at = timing.get("completed") if isinstance(timing, dict) else None
            result["admission"] = {
                "user_id": users[-1]["id"], "assistant_id": turns[-1]["id"],
                "expected_prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest() if isinstance(prompt, str) else None,
                "admitted_text_sha256": hashlib.sha256(admitted.encode()).hexdigest() if isinstance(admitted, str) else None,
                "assistant_completed_at": completed_at if type(completed_at) is int and completed_at > 0 else None,
            }
    result["prompt_admission_encoding"] = encoding
    return result


def native_compactions(data):
    # Version 2.1.1's exported CompactionCompleted schema; usage is the summary
    # request's usage, never a measurement of context size reduction.
    identifiers = []
    if not isinstance(data, dict) or not isinstance(data.get("messages"), list):
        return {"completed_ids": [], "count": 0, "size_reduction_measured": False}
    for message in data.get("messages", []):
        if (isinstance(message, dict) and message.get("type") == "compaction"
                and message.get("status") == "completed" and message.get("reason") in ("auto", "manual")
                and isinstance(message.get("summary"), str) and message.get("error") is None
                and isinstance(message.get("time"), dict) and type(message["time"].get("created")) is int
                and message["time"]["created"] > 0 and isinstance(message.get("id"), str)
                and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}", message["id"])):
            identifiers.append(message["id"])
    return {"completed_ids": sorted(set(identifiers)), "count": len(set(identifiers)),
            "size_reduction_measured": False}


def export_opencode(binary, root, env, parsed, directory, server=None, *, expected_prompt=None,
                    previous_ids=(), expected_session=None, timeout=20, command_wrapper=None,
                    private_export_observer=None):
    deadline = time.monotonic() + timeout
    sessions = {event.get("sessionID") for event in parsed if isinstance(event.get("sessionID"), str)}
    if len(sessions) != 1:
        return {"completion_record_verified": False}
    session = sessions.pop()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}", session):
        return {"completion_record_verified": False}
    if expected_session is not None and session != expected_session:
        return {"completion_record_verified": False}
    connection = ["--server", server] if server else ["--standalone"]
    wrap = command_wrapper or (lambda command: command)
    result = capture(wrap([str(binary), "session", "export", *connection, "--sanitize", session]), root, env, timeout, output_limit=2 * 1024 * 1024)
    if result.returncode != 0 or len(result.stdout) > 2 * 1024 * 1024:
        return {"completion_record_verified": False}
    data = json.loads(result.stdout, object_pairs_hook=unique_keys, parse_constant=reject_constant)
    descriptor = os.open(directory / "session-sanitized.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(result.stdout)
    if (not isinstance(data, dict) or not isinstance(data.get("info"), dict)
            or data["info"].get("id") != session or not isinstance(data.get("messages"), list)):
        return {"completion_record_verified": False}
    if expected_prompt is None:
        result = saved_completion(data)
    else:
        # --sanitize redacts user text, so it cannot prove prompt admission.
        # Inspect a bounded private export in memory, never persist it, and
        # require the same user/assistant identities as the saved sanitized one.
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired("private session verification", timeout)
        raw = capture(wrap([str(binary), "session", "export", *connection, session]), root, env, remaining,
                      output_limit=2 * 1024 * 1024)
        if raw.returncode != 0:
            return {"completion_record_verified": False}
        if private_export_observer is not None:
            private_export_observer(raw.stdout)
        private = json.loads(raw.stdout, object_pairs_hook=unique_keys, parse_constant=reject_constant)
        if (not isinstance(private, dict) or not isinstance(private.get("info"), dict)
                or private["info"].get("id") != session):
            return {"completion_record_verified": False}
        result = fresh_completion(private, expected_prompt, previous_ids)
        sanitized_ids = [message.get("id") for message in data.get("messages", [])
                         if isinstance(message, dict) and message.get("type") in ("user", "assistant")]
        if result.get("message_ids") != sanitized_ids:
            result["completion_record_verified"] = False
    result["session_id"] = session
    result["native_compaction"] = native_compactions(data)
    descriptor = os.open(directory / "session-verification.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w") as stream:
        json.dump(result, stream)
        stream.flush()
        os.fsync(stream.fileno())
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agent", choices=["opencode", "codex"], required=True)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--model", required=True)
    args = parser.parse_args()
    binary = args.binary.resolve(strict=True)
    directory = Path(tempfile.mkdtemp(prefix="hrns-baseline-", dir="/tmp"))
    root = directory / "workspace"
    root.mkdir(mode=0o700)
    command = setup(args.agent, binary, args.model, root)
    env = {key: os.environ[key] for key in ("PATH", "HOME", "LANG", "LC_ALL", "CODEX_HOME") if key in os.environ}
    if args.agent == "opencode":
        base = Path.home() / ".local/share/hrns-eval/opencode"
        env.update({f"XDG_{key}_HOME": str(base / folder) for key, folder in
                    [("CONFIG", "config"), ("DATA", "data"), ("STATE", "state"), ("CACHE", "cache")]})
    report = {"kind": "native_baseline_connectivity_only", "agent": args.agent,
              "requested_model": args.model, "requested_reasoning_effort": "low",
              "passed": False, "external_request_budget_enforced": False,
              "external_token_budget_enforced": False, "comparability": "not_established"}
    with binary.open("rb") as stream:
        report["binary_digest"] = hashlib.file_digest(stream, "sha256").hexdigest()
    started = time.monotonic()
    try:
        result = capture(command, root, env, 60)
        report["exit_code"] = result.returncode
        parsed = events(result.stdout)
        report.update(assess(args.agent, parsed))
        if args.agent == "opencode":
            report.update(export_opencode(binary, root, env, parsed, directory))
        report["passed"] = (result.returncode == 0 and report["marker_matched"]
                            and (report["completion_event_observed"] or report.get("completion_record_verified"))
                            and report["tool_events_observed"] == 0)
        for name, data in [("stdout.jsonl", result.stdout), ("stderr.txt", result.stderr)]:
            descriptor = os.open(directory / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(data)
    except subprocess.TimeoutExpired:
        report["timed_out"] = True
    except CaptureLimitExceeded:
        report["output_limit_exceeded"] = True
    except CaptureCleanupError:
        report["cleanup_unconfirmed"] = True
    report["wall_seconds"] = time.monotonic() - started
    descriptor = os.open(directory / "report.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w") as stream:
        json.dump(report, stream, indent=2)
    print(json.dumps(report))
    print("Protected run directory: " + str(directory))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
