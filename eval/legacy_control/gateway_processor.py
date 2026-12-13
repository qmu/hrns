"""HTTP SSE adapter for the strict, budgeted broker request contract.

Native client normalization is deliberately separate and is not inferred here.
The broker guards a bounded completed stream before any event is relayed.
"""
import json

import requests

from auth import AuthError
from native_requests import policy_rejection_code
from broker import BrokerFailure, BudgetExhausted, CredentialUnavailable, InferenceBusy


def event_bytes(event):
    return b"data: " + json.dumps(event, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode() + b"\n\n"


def api_error(failure):
    return {"error": {"type": "hrns_gateway_error", "code": failure.get("code", "hrns_" + failure["kind"]),
                      "message": failure["message"], "retryable": failure["retryable"]}}


def stream_error(failure):
    error = api_error(failure)["error"]
    return event_bytes({**error, "type": "error"})


CONNECTION_FAILURE = {"kind": "transport", "message": "gateway upstream failed; not retried", "retryable": False}
REQUEST_FAILURE = {"kind": "policy", "message": "gateway rejected request policy; not retried", "retryable": False}
BUDGET_FAILURE = {"kind": "budget", "message": "broker run budget exhausted", "retryable": False}
AUTH_FAILURE = {"kind": "auth", "message": "provider credentials unavailable; check controller sign-in", "retryable": False}
BUSY_FAILURE = {"kind": "busy", "message": "another inference request is already in flight", "retryable": False}


class Relay:
    """Closeable even before iteration, so failed headers cannot orphan upstream."""
    def __init__(self, upstream, first):
        self.upstream, self.first = upstream, first
        self.pending, self.closed = True, False

    def __iter__(self):
        return self

    def __next__(self):
        if self.closed:
            raise StopIteration
        try:
            if self.pending:
                self.pending = False
                return event_bytes(self.first)
            return event_bytes(next(self.upstream))
        except StopIteration:
            self.close()
            raise
        except BrokerFailure as error:
            self.close()
            return stream_error(error.failure)
        except (AuthError, OSError, ValueError, TypeError, KeyError, requests.RequestException):
            self.close()
            return stream_error(CONNECTION_FAILURE)

    def close(self):
        if not self.closed:
            self.closed = True
            self.upstream.close()


class BrokerProcessor:
    def __init__(self, broker, policy_rejected=None):
        self.broker, self.policy_rejected = broker, policy_rejected

    def validate(self, request):
        try:
            self.broker.validator(request, self.broker.model, self.broker.effort)
        except (AuthError, ValueError, TypeError, KeyError) as error:
            if self.policy_rejected:
                self.policy_rejected(policy_rejection_code(error, request))
            raise

    def __call__(self, request):
        try:
            self.validate(request)
        except (AuthError, ValueError, TypeError, KeyError):
            return 400, api_error(REQUEST_FAILURE), "application/json"
        upstream = self.broker.stream(request)
        try:
            first = next(upstream)
            return 200, Relay(upstream, first), "text/event-stream"
        except BrokerFailure as error:
            upstream.close()
            if error.status == 200:
                return 200, stream_error(error.failure), "text/event-stream"
            return error.status, api_error(error.failure), "application/json"
        except BudgetExhausted:
            upstream.close()
            return 402, api_error(BUDGET_FAILURE), "application/json"
        except CredentialUnavailable as error:
            upstream.close()
            return error.status, api_error(AUTH_FAILURE), "application/json"
        except InferenceBusy:
            upstream.close()
            return 409, api_error(BUSY_FAILURE), "application/json"
        except (AuthError, OSError, ValueError, TypeError, KeyError, StopIteration, requests.RequestException):
            upstream.close()
            return 502, api_error(CONNECTION_FAILURE), "application/json"
