import json
import time
import unittest
from unittest.mock import Mock

from provider_errors import LIMIT, LIMIT_CODE, classify_failure, read_failure


class ErrorTests(unittest.TestCase):
    def test_limit_is_not_transient_and_arbitrary_diagnostics_do_not_cross_boundary(self):
        body = {"error": {"code": LIMIT_CODE, "message": "secret-canary", "param": "operator-only-canary"}}
        failure, diagnostic, pause = classify_failure(429, body)
        self.assertTrue(pause)
        self.assertFalse(failure["retryable"])
        self.assertEqual(failure["kind"], "usage_limit")
        self.assertNotIn("canary", json.dumps(failure))
        self.assertEqual(diagnostic["error_param"], "operator-only-canary")

    def test_exact_codes_override_status_and_detail_text_is_not_a_code(self):
        for code in ("subscription_sharing_usage_unavailable", "subscription_sharing_user_unavailable"):
            self.assertTrue(classify_failure(503, {"error": {"code": code}})[0]["retryable"])
        self.assertFalse(classify_failure(429, {"error": {"code": "subscription_sharing_unsupported_capability"}})[0]["retryable"])
        self.assertFalse(classify_failure(403, {"detail": LIMIT_CODE})[2])
        for code in ([LIMIT_CODE], {"code": LIMIT_CODE}, "unknown-secret-canary"):
            failure, _, pause = classify_failure(400, {"error": {"code": code}})
            self.assertFalse(pause)
            self.assertNotIn("canary", json.dumps(failure))

    def test_error_reader_is_bounded_and_unreadable_errors_are_not_retried(self):
        response = Mock(status_code=429, headers={"x-request-id": "request-one"})
        for body in (b"x" * (LIMIT + 1), b"not-json secret-canary"):
            response.iter_content.return_value = [body]
            failure, diagnostic, pause = read_failure(response, time.monotonic() + 10)
            self.assertFalse(failure["retryable"])
            self.assertFalse(pause)
            self.assertEqual(diagnostic["request_id"], "request-one")
            self.assertNotIn("canary", json.dumps(failure))
