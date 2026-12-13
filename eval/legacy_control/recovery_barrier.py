"""Opt-in evaluator barrier before upstream inference; single-threaded gateway only."""
import hashlib
import time

from auth import AuthError
from gateway_processor import api_error, REQUEST_FAILURE


def mutation_result(request):
    """Identify a paired mutation/result; success is verified separately in native state."""
    calls = {}
    candidate = None
    for item in request.get("input", []):
        if not isinstance(item, dict):
            continue
        identifier = item.get("call_id")
        if not isinstance(identifier, str) or not identifier.isascii() or not 1 <= len(identifier) <= 256:
            continue
        if item.get("type") == "function_call" and item.get("name") in ("hrns_eval_write", "hrns_eval_edit"):
            arguments = item.get("arguments")
            if isinstance(arguments, str):
                calls[identifier] = hashlib.sha256(arguments.encode()).hexdigest()
        elif (item.get("type") == "function_call_output" and identifier in calls
              and isinstance(item.get("output"), str)):
            candidate = {"call_id": identifier, "arguments_sha256": calls[identifier]}
    return candidate


class RecoveryBarrier:
    def __init__(self, processor, validate, store, timeout):
        if type(timeout) is not int or not 1 <= timeout <= 900:
            raise ValueError("invalid recovery barrier timeout")
        for name in ("recovery-barrier.json", "recovery-release.json"):
            if store.load(name) is not None:
                raise ValueError("recovery barrier requires a fresh run directory")
        self.processor, self.validate, self.store, self.timeout = processor, validate, store, timeout
        self.phase = "armed"

    def __call__(self, request):
        try:
            self.validate(request)
        except (AuthError, ValueError, TypeError, KeyError):
            return 400, api_error(REQUEST_FAILURE), "application/json"
        candidate = mutation_result(request)
        if self.phase == "armed" and candidate is not None:
            self.phase = "waiting"
            self.store.save("recovery-barrier.json", candidate | {"status": self.phase})
            deadline = time.monotonic() + self.timeout
            while time.monotonic() < deadline:
                release = self.store.load("recovery-release.json")
                if release is not None:
                    if release != {"action": "discard"}:
                        raise ValueError("invalid recovery barrier release")
                    self.phase = "discarded"
                    break
                time.sleep(.01)
            else:
                self.phase = "expired"
            self.store.save("recovery-barrier.json", candidate | {"status": self.phase})
            # Never dispatch this parked request, even after the client dies. The
            # restarted client must issue its own request under the same budget.
            return self.failure()
        if self.phase not in ("armed", "discarded"):
            return self.failure()
        return self.processor(request)

    @staticmethod
    def failure():
        return 409, {"error": {"type": "hrns_gateway_error", "code": "hrns_evaluation_interrupted",
                               "message": "evaluation request discarded before inference", "retryable": False}}, "application/json"
