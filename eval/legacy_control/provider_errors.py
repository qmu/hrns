"""Bounded upstream diagnostics; only fixed recovery messages reach workers."""
import json
import time

LIMIT = 64 * 1024
USAGE_URL = "https://chatgpt.com/#settings/Usage"
LIMIT_CODE = "subscription_sharing_usage_limit_exceeded"
TRANSIENT = {"subscription_sharing_usage_unavailable", "subscription_sharing_user_unavailable"}
TERMINAL = {
    "subscription_sharing_user_not_eligible", "subscription_sharing_unsupported_capability",
    "subscription_sharing_route_not_supported", "subscription_sharing_invalid_user",
    "chatpass_v2_scope_not_authorized", "chatpass_v2_invalid_authorization_context",
}


def usage_paused_error():
    return {"kind": "usage_limit", "code": LIMIT_CODE, "retryable": False,
            "message": "ChatGPT plan usage paused; review " + USAGE_URL + " before resuming"}


def bounded_string(value, limit):
    return value if isinstance(value, str) and len(value) <= limit else None


def classify_failure(status, body):
    diagnostic = {"http_status": status, "body_shape": type(body).__name__}
    error = body.get("error") if isinstance(body, dict) else None
    diagnostic["error_shape"] = type(error).__name__
    code = error.get("code") if isinstance(error, dict) else None
    diagnostic["error_code"] = bounded_string(code, 128)
    diagnostic["error_param"] = bounded_string(error.get("param"), 256) if isinstance(error, dict) else None
    if code == LIMIT_CODE:
        return usage_paused_error(), diagnostic, True
    known = isinstance(code, str) and code in TRANSIENT | TERMINAL
    retryable = code in TRANSIENT if known else status in (429, 500, 502, 503, 504)
    failure = {"kind": "context" if status == 413 and not known else "transient" if retryable else "http",
               "message": "provider stream failed" if status == 200 else f"provider HTTP {status}",
               "retryable": retryable}
    if known:
        failure["code"] = code
        failure["message"] += " (" + code + ")"
    return failure, diagnostic, False


def read_failure(response, deadline):
    body, parsed, state = bytearray(), None, "non_json"
    try:
        for chunk in response.iter_content(4096):
            if time.monotonic() > deadline or len(body) + len(chunk) > LIMIT:
                state = "bounded_out"
                break
            body.extend(chunk)
        else:
            try:
                parsed = json.loads(body)
                state = "json"
            except (ValueError, RecursionError):
                pass
    except OSError:
        state = "read_failed"
    failure, diagnostic, pause = classify_failure(response.status_code, parsed)
    if state != "json":
        failure["retryable"] = False  # An unreadable error cannot justify repeating inference.
        failure["kind"] = "http"
    diagnostic["body_parse"] = state
    diagnostic["request_id"] = bounded_string(response.headers.get("x-request-id"), 256)
    return failure, diagnostic, pause
