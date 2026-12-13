"""Legacy inference implementation imported by remaining Python dependencies.

The Unix server and command entry points were removed. Current hrns product uses
the Rust native broker; remaining imported implementations are migration debt.
"""
import contextlib
import hashlib
import json
import time
import threading

import requests

from auth import AuthError, IdentityHTTPError, RESOURCE, Store, current_account
from provider_errors import bounded_string, classify_failure, read_failure, usage_paused_error
from wire_json import unique_keys, reject_constant
from native_requests import OPENCODE_PROFILE, OPENCODE_NATIVE_PROFILE, CODEX_NATIVE_PROFILE, validate_opencode, validate_native_opencode, validate_native_codex, validate_message_only_event
from credential_guard import credential_values, reflected, StreamGuard

LIMIT = 1024 * 1024
STREAM_LIMIT = 8 * LIMIT


class BudgetExhausted(AuthError):
    pass


class InferenceBusy(AuthError):
    pass


def completion_model_observation(requested, result):
    value = result.get('model')
    if value is None:
        state, match = 'missing', None
    elif not isinstance(value, str) or not 1 <= len(value) <= 256:
        state, match = 'unusable', None
    else:
        match = value == requested
        state = 'match' if match else 'different'
    # Never copy an arbitrary provider string into audit receipts. Exact matches
    # can only repeat the already-recorded, operator-selected public model ID.
    return dict(requested_model=requested, reported_model=requested if match else None,
                matches_requested_model=match, reported_model_state=state)


class CredentialUnavailable(AuthError):
    def __init__(self, status=401):
        self.status = status
        super().__init__("provider credentials unavailable; check controller sign-in")


class ProviderStreamError(AuthError):
    def __init__(self, body):
        self.failure, self.diagnostic, self.pause = classify_failure(200, body)
        super().__init__(self.failure["message"])


class BrokerFailure(AuthError):
    """Controlled error shape plus original transport status; no upstream text."""
    def __init__(self, status, failure):
        self.status, self.failure = status, failure
        super().__init__(failure["message"])


FINALIZED_ITEM_TYPES = ("message", "reasoning", "function_call")


def sse_events(chunks, deadline, observation=None, item_types=FINALIZED_ITEM_TYPES):
    """Yield validated events incrementally, including a verified terminal event."""
    pending = bytearray()
    fields = []
    total = 0
    finalized = {}
    finalized_bytes = 0

    def event(lines):
        nonlocal finalized_bytes
        if not lines:
            return None
        try:
            data = json.loads(b"\n".join(lines), object_pairs_hook=unique_keys, parse_constant=reject_constant)
        except ValueError:
            raise AuthError("provider stream contained invalid JSON") from None
        if not isinstance(data, dict):
            raise AuthError("provider event must be an object")
        kind = data.get("type")
        if not isinstance(kind, str):
            raise AuthError("provider event type missing or invalid")
        if observation is not None:
            known = {"response.created", "response.in_progress", "response.output_item.added",
                     "response.output_item.done", "response.content_part.added",
                     "response.content_part.done", "response.output_text.delta",
                     "response.output_text.done", "response.completed", "response.failed",
                     "response.incomplete", "error"}
            label = kind if isinstance(kind, str) and kind in known else "other"
            events = observation.setdefault("events", {})
            events[label] = events.get(label, 0) + 1
            if kind == "response.output_text.delta" and isinstance(data.get("delta"), str):
                observation["text_delta_characters"] = observation.get("text_delta_characters", 0) + len(data["delta"])
        if kind in ("response.failed", "error"):
            response = data.get("response")
            if kind == "response.failed" and isinstance(response, dict):
                raise ProviderStreamError({"error": response.get("error")})
            if kind == "error":
                raise ProviderStreamError({"error": data.get("error", data)})
            raise AuthError("provider stream did not complete")
        if kind == "response.incomplete":
            raise AuthError("provider stream did not complete")
        if kind == "response.output_item.done":
            index, item = data.get("output_index"), data.get("item")
            if (type(index) is not int or not 0 <= index < 128 or index in finalized
                    or not isinstance(item, dict)
                    or item.get("type") not in item_types
                    or item.get("status", "completed") != "completed"):
                raise AuthError("invalid finalized output item")
            finalized_bytes += len(json.dumps(item).encode())
            if finalized_bytes > LIMIT:
                raise AuthError("finalized output exceeds limit")
            finalized[index] = item
        if kind == "response.completed":
            response = data.get("response", {})
            if not isinstance(response, dict) or response.get("status") != "completed":
                raise AuthError("provider terminal status mismatch")
            if response.get("error") is not None or not isinstance(response.get("output"), list):
                raise AuthError("provider terminal payload is inconsistent or incomplete")
            # Some transports omit the accumulated items from the terminal envelope.
            # Only completed item snapshots can reconstruct it; deltas alone cannot.
            if response.get("output") == [] and finalized:
                if sorted(finalized) != list(range(len(finalized))):
                    raise AuthError("finalized output indices are incomplete")
                response = dict(response, output=[finalized[i] for i in range(len(finalized))])
                if observation is not None:
                    observation["reconstructed_from_finalized_items"] = True
            if observation is not None:
                output = response.get("output")
                observation["completed_output_array"] = isinstance(output, list)
                observation["completed_output_items"] = len(output) if isinstance(output, list) else 0
                kinds = {}
                parts = {}
                for item in output if isinstance(output, list) else []:
                    label = item.get("type") if isinstance(item, dict) else None
                    label = label if label in ("message", "reasoning", "function_call") else "other"
                    kinds[label] = kinds.get(label, 0) + 1
                    content = item.get("content") if isinstance(item, dict) else None
                    for part in content if isinstance(content, list) else []:
                        label = part.get("type") if isinstance(part, dict) else None
                        label = label if label in ("output_text", "text", "refusal") else "other"
                        parts[label] = parts.get(label, 0) + 1
                observation["output_item_types"] = kinds
                observation["content_part_types"] = parts
            if len(json.dumps(response).encode()) > LIMIT:
                raise AuthError("provider completion exceeds limit")
            return dict(data, response=response)
        return data

    for chunk in chunks:
        if time.monotonic() > deadline:
            raise AuthError("provider stream deadline exceeded")
        total += len(chunk)
        if total > STREAM_LIMIT:
            raise AuthError("provider stream exceeds limit")
        pending.extend(chunk)
        while b"\n" in pending:
            line, _, remainder = pending.partition(b"\n")
            pending = bytearray(remainder)
            line = line.rstrip(b"\r")
            if not line:
                result = event(fields)
                fields = []
                if result is not None:
                    yield result
                    if result.get("type") == "response.completed":
                        return
            elif line.startswith(b"data:"):
                fields.append(line[5:].removeprefix(b" "))
            if sum(map(len, fields)) > LIMIT:
                raise AuthError("provider event exceeds limit")
        if len(pending) > LIMIT:
            raise AuthError("provider event line exceeds limit")
    raise AuthError("provider stream interrupted before completion")


def sse_completed(chunks, deadline, observation=None):
    for event in sse_events(chunks, deadline, observation):
        if event.get("type") == "response.completed":
            return event["response"]
    raise AuthError("provider stream interrupted before completion")


def validate_request(body, model, effort, text_verbosity=None):
    allowed = {"model", "input", "tools", "reasoning", "store", "stream", "include"}
    if text_verbosity is not None:
        allowed.add("text")
    if not isinstance(body, dict) or set(body) - allowed:
        raise AuthError("unsupported broker request fields")
    if body.get("model") != model or body.get("reasoning", {}) != {"effort": effort}:
        raise AuthError("model or reasoning setting differs from broker policy")
    if body.get("store") is not False or body.get("stream") is not True:
        raise AuthError("broker requires stateless streaming")
    if body.get("include") != ["reasoning.encrypted_content"]:
        raise AuthError("broker requires preserved reasoning context")
    if not isinstance(body.get("input"), list):
        raise AuthError("broker requires explicit input history")
    # Tool declarations can also occur inside Responses input. Do not let that
    # alternate path bypass the namespace/function-only top-level policy.
    for item in body["input"]:
        if (not isinstance(item, dict) or "tools" in item
                or item.get("type", "message") not in
                ("message", "reasoning", "function_call", "function_call_output")):
            raise AuthError("broker rejects unsupported input items or embedded tool declarations")
    groups = body.get("tools", [])
    if not isinstance(groups, list):
        raise AuthError("broker tools must be an array")
    for group in groups:
        if (not isinstance(group, dict) or group.get("type") != "namespace"
                or group.get("name") != "hrns"):
            raise AuthError("broker permits only hrns client tools")
        functions = group.get("tools")
        if not isinstance(functions, list):
            raise AuthError("broker namespace tools must be an array")
        if any(not isinstance(tool, dict) or tool.get("type") != "function"
               for tool in functions):
            raise AuthError("broker rejects hosted tools")


class Broker:
    def __init__(self, auth_store, run_store, model, effort, max_requests, max_tokens, timeout,
                 request_profile="hrns-strict-v1", text_verbosity=None):
        self.auth = auth_store
        self.run = run_store
        self.model, self.effort = model, effort
        self.max_requests, self.max_tokens, self.timeout = max_requests, max_tokens, timeout
        self.policy = dict(model=model, effort=effort, max_requests=max_requests,
                           max_tokens=max_tokens, timeout=timeout)
        if request_profile not in ("hrns-strict-v1", OPENCODE_PROFILE, OPENCODE_NATIVE_PROFILE, CODEX_NATIVE_PROFILE):
            raise AuthError("unknown broker request profile")
        if text_verbosity not in (None, "low", "medium", "high"):
            raise AuthError("invalid fixed verbosity policy")
        def validator(body, model, effort):
            if request_profile == OPENCODE_PROFILE:
                validate_opencode(body, model, effort)
            elif request_profile == OPENCODE_NATIVE_PROFILE:
                validate_native_opencode(body,model,effort)
            elif request_profile == CODEX_NATIVE_PROFILE:
                validate_native_codex(body, model, effort)
            else:
                validate_request(body, model, effort, text_verbosity)
            if text_verbosity is not None and body.get("text") != {"verbosity": text_verbosity}:
                raise AuthError("text verbosity differs from broker policy")
        self.validator = validator
        # The pinned Codex client streams apply_patch as a custom tool call; only that profile admits it.
        self.finalized_item_types = (FINALIZED_ITEM_TYPES + ("custom_tool_call",)
                                     if request_profile == CODEX_NATIVE_PROFILE else FINALIZED_ITEM_TYPES)
        if text_verbosity is not None:
            self.policy["text_verbosity"] = text_verbosity
        if request_profile != "hrns-strict-v1":
            self.policy["request_profile"] = request_profile
        saved = run_store.load("budget.json")
        if saved is not None and saved.get("policy") != self.policy:
            raise AuthError("existing run policy differs; cannot reset this budget")
        self.usage = saved or dict(policy=self.policy, requests=0, tokens=0, estimated=False)
        self.flight = threading.Lock()

    def record_failure(self, failure, diagnostic, pause):
        self.run.save("provider-error.json", diagnostic)
        if pause:
            with self.auth.locked():
                self.auth.save("inference-pause.json", {"paused": True})
        return {"error": failure}

    def complete(self, body):
        try:
            with contextlib.closing(self.stream(body)) as stream:
                for event in stream:
                    if event.get("type") == "response.completed":
                        return event["response"]
        except BrokerFailure as error:
            return {"error": error.failure}
        raise AuthError("provider stream interrupted before completion")

    def stream(self, body):
        if not self.flight.acquire(blocking=False):
            raise InferenceBusy("another inference request is already in flight")
        try:
            yield from self._stream(body)
        finally:
            self.flight.release()

    def _stream(self, body):
        self.validator(body, self.model, self.effort)
        with self.auth.locked():
            pause = self.auth.load("inference-pause.json")
            if pause is not None and pause.get("paused") is not False:
                raise BrokerFailure(429, usage_paused_error())
            if self.usage["requests"] >= self.max_requests or self.usage["tokens"] >= self.max_tokens:
                raise BudgetExhausted("broker run budget exhausted")
            # Reserve conservatively before sending; interrupted requests remain charged.
            estimate = len(json.dumps(body).encode())
            previously_estimated = self.usage["estimated"]
            prior_credentials = credential_values(self.auth.load('account.json'))
            self.usage["requests"] += 1
            self.usage["tokens"] += estimate
            self.usage["estimated"] = True
            self.run.save("budget.json", self.usage)
            try:
                account = current_account(self.auth)
            except IdentityHTTPError as error:
                raise CredentialUnavailable(error.status) from None
            except AuthError:
                raise CredentialUnavailable() from None
            secrets = tuple(set(prior_credentials + credential_values(account)
                                + credential_values(self.auth.load('account.json'))))
            if reflected(body, secrets):
                raise BrokerFailure(400, {"kind":"policy", "code":"hrns_credential_boundary",
                    "message":"credential boundary rejected the request; not retried", "retryable":False})
        started = time.monotonic()
        input_types = {}
        for item in body["input"]:
            kind = item.get("type", "message")
            input_types[kind] = input_types.get(kind, 0) + 1
        self.run.save(f"request-{self.usage['requests']}.json", {
            "endpoint": RESOURCE + "/responses", "model": self.model, "effort": self.effort,
            "request_profile": self.policy.get("request_profile", "hrns-strict-v1"),
            "text_verbosity": body.get("text", {}).get("verbosity"),
            "tool_choice": body.get("tool_choice") if isinstance(body.get("tool_choice"), str)
                and body["tool_choice"] in ("auto", "none") else None,
            "request_number": self.usage["requests"], "fields": sorted(body),
            "input_item_types": input_types,
            "semantic_payload_sha256": hashlib.sha256(json.dumps(body, sort_keys=True,
                separators=(",", ":"), allow_nan=False).encode()).hexdigest(),
        })
        with requests.Session() as session:
            session.trust_env = False
            with session.post(RESOURCE + "/responses",
                              headers={"Authorization": "Bearer " + account["access_token"],
                                       "Accept": "text/event-stream"},
                              json=body, timeout=(10, self.timeout), allow_redirects=False,
                              stream=True) as response:
                if response.status_code != 200:
                    failure, diagnostic, pause = read_failure(response, started + self.timeout)
                    self.record_failure(failure, diagnostic, pause)
                    raise BrokerFailure(response.status_code, failure)
                media = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
                # Some gateways omit the type or use the generic binary type. The bounded
                # SSE parser still requires a completed event; a 200 alone is never success.
                if media not in ("text/event-stream", "", "application/octet-stream"):
                    category = media if media in ("application/json", "text/html", "text/plain") else "other"
                    raise AuthError("provider did not return an event stream: " + category)
                observation = {}
                buffered = bytearray()
                guard = StreamGuard(secrets)
                try:
                    for event in sse_events(response.iter_content(4096), started + self.timeout, observation,
                                            self.finalized_item_types):
                        if event.get("type") == "response.completed":
                            # Commit accounting before clients can act on completion.
                            self.commit_usage(event["response"], estimate, previously_estimated)
                        try:
                            guard.check(event)
                        except (AuthError, RecursionError):
                            raise BrokerFailure(400, {"kind":"policy", "code":"hrns_credential_boundary",
                                "message":"credential boundary rejected provider output; not retried", "retryable":False}) from None
                        if event.get("type") == "response.completed":
                            self.run.save(f"completion-{self.usage['requests']}.json", {
                                "request_number": self.usage['requests'],
                                "model_observation": completion_model_observation(self.model, event["response"])})
                            self.run.save("stream-observation.json", observation)
                        if body.get("tool_choice") == "none":
                            try:
                                validate_message_only_event(event)
                            except AuthError:
                                raise BrokerFailure(200, {"kind": "policy", "code": "hrns_tool_choice_violation",
                                    "message": "provider violated message-only tool selection; not retried",
                                    "retryable": False}) from None
                        encoded = json.dumps(event, ensure_ascii=False, allow_nan=False).encode() + b'\n'
                        if len(buffered) + len(encoded) > STREAM_LIMIT:
                            raise AuthError('guarded stream exceeds limit')
                        buffered.extend(encoded)
                    # No partial data is released before verified completion and
                    # all known-credential checks. Keep the existing stream cap.
                    begin = 0
                    while begin < len(buffered):
                        end = buffered.index(b'\n', begin)
                        yield json.loads(buffered[begin:end])
                        begin = end + 1
                except ProviderStreamError as error:
                    error.diagnostic["request_id"] = bounded_string(response.headers.get("x-request-id"), 256)
                    self.record_failure(error.failure, error.diagnostic, error.pause)
                    raise BrokerFailure(200, error.failure) from None
                finally:
                    self.run.save("stream-observation.json", observation)

    def commit_usage(self, result, estimate, previously_estimated):
        usage_object = result.get("usage")
        usage = usage_object.get("total_tokens") if isinstance(usage_object, dict) else None
        if isinstance(usage, int) and not isinstance(usage, bool) and 0 <= usage <= 10**9:
            self.usage["tokens"] += usage - estimate
            self.usage["estimated"] = previously_estimated
        else:
            self.usage["tokens"] += len(json.dumps(result).encode())
        self.run.save("budget.json", self.usage)
