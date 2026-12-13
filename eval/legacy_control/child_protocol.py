"""Validate an untrusted child's result shape/identity, never its factual truth."""
import json
import re

FIELDS = {"type", "version", "id", "invocation_id", "status", "reason_code", "summary", "handoff",
          "claimed_changed_paths", "effects", "usage", "acceptance"}


def validate_result(result, expected_task):
    if (not isinstance(result, dict) or set(result) != FIELDS or type(result["version"]) is not int
            or result["type"] != "task_result" or result["version"] != 1
            or (result["id"], result["invocation_id"]) != expected_task):
        raise ValueError("unexpected child result fields/version/identity")
    if any(not isinstance(result[key], str) or re.fullmatch(r"[A-Za-z0-9_-]{1,64}", result[key]) is None
           for key in ("id", "invocation_id", "reason_code")):
        raise ValueError("invalid child identifier")
    if result["status"] not in ("completed", "partial", "blocked", "failed", "cancelled"):
        raise ValueError("invalid child status")
    for key in ("summary", "handoff"):
        if not isinstance(result[key], str) or len(result[key].encode("utf-8")) > 4096:
            raise ValueError("child report exceeds bounds")
    if not result["summary"].strip() or result["acceptance"] != "not_independently_evaluated":
        raise ValueError("invalid child completion claim")
    paths, effects, usage = result["claimed_changed_paths"], result["effects"], result["usage"]
    if (not isinstance(paths, list) or len(paths) > 64
            or any(not isinstance(path, str) or not path or len(path.encode("utf-8")) > 4096 for path in paths)
            or len(set(paths)) != len(paths) or not isinstance(effects, list) or len(effects) > 128
            or any(not isinstance(effect, dict) for effect in effects) or not isinstance(usage, dict)):
        raise ValueError("invalid child observations")
    for key in ("requests", "tokens", "unaccounted_requests", "terminal_token_overshoot"):
        if type(usage.get(key)) is not int or not 0 <= usage[key] <= 2**64-1:
            raise ValueError("invalid child usage counter")
    if (type(usage.get("estimated")) is not bool or type(usage.get("usage_complete")) is not bool
            or usage["unaccounted_requests"] > usage["requests"]
            or usage["usage_complete"] != (usage["unaccounted_requests"] == 0)
            or usage.get("scope") != "worker_process"
            or usage.get("token_limit_semantics") != "pre_request_threshold"):
        raise ValueError("invalid child usage metadata")
    if len(json.dumps(result, separators=(",", ":"), ensure_ascii=False).encode("utf-8")) > 128 * 1024:
        raise ValueError("child result exceeds 128 KiB")
    return result
