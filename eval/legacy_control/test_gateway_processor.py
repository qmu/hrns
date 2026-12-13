import contextlib
import http.client
import json
import tempfile
import threading
import unittest
from unittest.mock import MagicMock, patch

from auth import AuthError, Store
from broker import Broker, sse_completed
from gateway_processor import BrokerProcessor
from http_gateway import GatewayServer


def request():
    return dict(model="test", reasoning={"effort": "low"}, input=[{"role": "user", "content": "hello"}],
                store=False, stream=True, include=["reasoning.encrypted_content"])


def chunk(event):
    return b"data: " + json.dumps(event).encode() + b"\n\n"


DELTA = {"type": "response.output_text.delta", "delta": "hello"}
COMPLETED = {"type": "response.completed", "response": {
    "status": "completed", "output": [], "usage": {"total_tokens": 17}}}


class ProcessorTests(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.auth = Store(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.run = Store(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.broker = Broker(self.auth, self.run, "test", "low", 10, 100000, 10)
        self.processor = BrokerProcessor(self.broker)
        self.session = MagicMock()
        self.response = self.session.__enter__.return_value.post.return_value.__enter__.return_value
        self.response.status_code = 200
        self.response.headers = {"Content-Type": "text/event-stream"}
        self.response.iter_content.return_value = [chunk(DELTA), chunk(COMPLETED)]
        self.transport = self.stack.enter_context(patch("broker.requests.Session", return_value=self.session))
        self.account = self.stack.enter_context(patch("broker.current_account", return_value={"access_token": "secret-canary"}))

    def test_policy_diagnostics_are_fixed_codes_without_request_values(self):
        from native_requests import validate_opencode
        codes = []
        self.broker.validator = validate_opencode
        processor = BrokerProcessor(self.broker, policy_rejected=codes.append)
        for value, expected in [('required', 'native_tool_selection'),
                                ('secret-canary', 'native_tool_selection')]:
            status, body, media = processor(request() | {'tool_choice': value})
            self.assertEqual(status, 400)
            self.assertEqual(codes[-1], expected)
            self.assertNotIn('secret-canary', json.dumps([codes, body]))
        self.account.assert_not_called()
        self.session.__enter__.assert_not_called()
        self.assertIsNone(self.run.load('budget.json'))
        def unknown(*args):
            raise AuthError('secret-canary')
        self.broker.validator = unknown
        self.assertEqual(processor(request())[0], 400)
        self.assertEqual(codes[-1], 'request_policy')
        self.assertNotIn('secret-canary', json.dumps(codes))

    def test_message_only_response_never_relays_provider_tool_calls(self):
        from native_requests import OPENCODE_PROFILE
        call = {'type': 'function_call', 'id': 'fc_hidden', 'call_id': 'call_hidden',
                'name': 'hrns_eval_read', 'arguments': '{"path":"forbidden-marker"}'}
        for index, events in enumerate((
            [{'type': 'response.output_item.added', 'output_index': 0, 'item': call}],
            [DELTA, {'type': 'response.function_call_arguments.delta', 'item_id': 'fc_hidden',
                     'output_index': 0, 'delta': 'forbidden-marker'}],
            [COMPLETED | {'response': COMPLETED['response'] | {'output': [call]}}],
        )):
            run = Store(self.stack.enter_context(tempfile.TemporaryDirectory()))
            broker = Broker(self.auth, run, 'test', 'low', 2, 100000, 10, request_profile=OPENCODE_PROFILE)
            self.response.iter_content.return_value = [chunk(event) for event in events]
            status, body, media = BrokerProcessor(broker)(request() | {'tool_choice': 'none'})
            self.assertEqual(status, 200)
            wire = body if isinstance(body, bytes) else b''.join(body)
            self.assertIn(b'hrns_tool_choice_violation', wire)
            self.assertNotIn(b'forbidden-marker', wire)
            self.assertNotIn(b'call_hidden', wire)
            self.assertNotIn(b'response.completed', wire)
            self.assertEqual(run.load('budget.json')['requests'], 1)
            self.assertEqual(run.load('request-1.json')['tool_choice'], 'none')
            self.assertFalse(broker.flight.locked())
            if index == 2:
                self.assertEqual(run.load('budget.json')['tokens'], 17)
                self.assertFalse(run.load('budget.json')['estimated'])

    def test_guarded_delivery_waits_for_completion_and_accounting(self):
        advanced = []
        def source():
            advanced.append("first")
            yield chunk(DELTA)
            advanced.append("last")
            yield chunk(COMPLETED)
        self.response.iter_content.return_value = source()
        status, relay, media = self.processor(request())
        self.assertEqual((status, media), (200, "text/event-stream"))
        self.assertEqual(advanced, ["first", "last"])
        self.assertFalse(self.run.load("budget.json")["estimated"])
        self.assertIn(b'"delta":"hello"', next(relay))
        self.assertEqual(advanced, ["first", "last"])
        terminal = next(relay)
        self.assertIn(b"response.completed", terminal)
        self.assertEqual(advanced, ["first", "last"])
        saved = self.run.load("budget.json")
        self.assertEqual(saved["tokens"], 17)
        self.assertFalse(saved["estimated"])
        relay.close()
        self.assertFalse(self.broker.flight.locked())
        self.session.__exit__.assert_called_once()

    def test_closing_buffered_relay_releases_upstream_and_keeps_actual_usage(self):
        for count, consume in enumerate((False, True), 1):
            with self.subTest(consume=consume):
                status, relay, _ = self.processor(request())
                self.assertEqual(status, 200)
                if consume:
                    next(relay)
                relay.close()
                self.assertFalse(self.run.load("budget.json")["estimated"])
                self.assertEqual(self.run.load("budget.json")["tokens"], 17 * count)
                self.assertFalse(self.broker.flight.locked())
                self.assertTrue(relay.closed)

    def test_overlapping_streams_are_rejected_before_second_inference(self):
        _, relay, _ = self.processor(request())
        status, error, _ = self.processor(request())
        self.assertEqual(status, 409)
        self.assertFalse(error["error"]["retryable"])
        self.assertEqual(self.transport.call_count, 1)
        relay.close()

    def test_stream_errors_are_controlled_and_never_look_completed(self):
        self.response.iter_content.return_value = [chunk(DELTA), chunk({
            "type": "response.failed", "response": {"error": {"code": "unknown", "message": "secret-canary"}}})]
        _, relay, _ = self.processor(request())
        data = relay if isinstance(relay, bytes) else b"".join(relay)
        self.assertNotIn(b'"delta":"hello"', data)
        self.assertNotIn(b"secret", data)
        self.assertNotIn(b"response.completed", data)
        self.assertIn(b'"type":"error"', data)
        self.assertTrue(self.run.load("budget.json")["estimated"])

    def test_http_errors_keep_status_without_reflecting_provider_message(self):
        self.response.status_code = 403
        self.response.iter_content.return_value = [b'{"error":{"code":"unknown","message":"secret-canary"}}']
        status, error, media = self.processor(request())
        self.assertEqual((status, media), (403, "application/json"))
        self.assertNotIn("secret", json.dumps(error))

    def test_native_profile_is_passed_to_fixed_endpoint_without_dropping_fields(self):
        from native_requests import OPENCODE_PROFILE
        from test_native_requests import request as native_request
        native = Broker(self.auth, self.run, "test", "low", 10, 100000, 10, request_profile=OPENCODE_PROFILE)
        body = native_request()
        status, relay, _ = BrokerProcessor(native)(body)
        self.assertEqual(status, 200)
        list(relay)
        posted = self.session.__enter__.return_value.post.call_args
        self.assertEqual(posted.args, ("https://api.openai.com/v1/responses",))
        self.assertEqual(posted.kwargs["json"], body)
        receipt = self.run.load("request-1.json")
        self.assertNotIn("secret", json.dumps(receipt))
        self.assertEqual(receipt["input_item_types"], {"message": 1})

    def test_http_budget_is_enforced_and_cannot_be_reset_by_restart(self):
        self.broker = Broker(self.auth, self.run, "test", "low", 1, 100000, 10)
        self.processor = BrokerProcessor(self.broker)
        server = GatewayServer(self.processor, "a" * 64)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .01}, daemon=True)
        thread.start()
        try:
            def send():
                connection = http.client.HTTPConnection(*server.server_address, timeout=2)
                try:
                    connection.request("POST", "/v1/responses", json.dumps(request()), headers={
                        "Authorization": "Bearer " + "a" * 64, "Content-Type": "application/json"})
                    response = connection.getresponse()
                    return response.status, response.read()
                finally:
                    connection.close()
            status, data = send()
            self.assertEqual(status, 200)
            self.assertIn(b"response.completed", data)
            self.assertEqual(send()[0], 402)
            restored = Broker(self.auth, self.run, "test", "low", 1, 100000, 10)
            self.assertEqual(BrokerProcessor(restored)(request())[0], 402)
            self.assertEqual(self.transport.call_count, 1)
            self.assertEqual(self.run.load("budget.json")["requests"], 1)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)
            self.assertFalse(thread.is_alive())

    def test_real_http_withholds_headers_and_secret_fragments_until_guard_decides(self):
        started, release, headers = threading.Event(), threading.Event(), threading.Event()
        secret = 'secret-canary'
        def source():
            started.set()
            yield chunk({'type':'response.output_text.delta','delta':secret[:7]})
            if not release.wait(2):
                raise TimeoutError('synthetic provider barrier')
            yield chunk({'type':'response.output_text.delta','delta':secret[7:]})
            yield chunk(COMPLETED)
        self.response.iter_content.return_value = source()
        server = GatewayServer(self.processor, 'a'*64)
        serving = threading.Thread(target=server.serve_forever, kwargs={'poll_interval':.01}, daemon=True)
        result, errors = {}, []
        def client():
            connection = http.client.HTTPConnection(*server.server_address, timeout=2)
            try:
                connection.request('POST','/v1/responses',json.dumps(request()),headers={
                    'Authorization':'Bearer '+'a'*64,'Content-Type':'application/json'})
                response = connection.getresponse()
                result['status'] = response.status
                headers.set()
                result['body'] = response.read()
            except Exception as error:
                errors.append(type(error).__name__)
            finally:
                connection.close()
        caller = threading.Thread(target=client, daemon=True)
        serving.start()
        caller.start()
        try:
            self.assertTrue(started.wait(1))
            self.assertFalse(headers.wait(.1), 'unverified upstream prefix reached HTTP client')
            release.set()
            caller.join(timeout=3)
            self.assertFalse(caller.is_alive())
            self.assertEqual(errors, [])
            self.assertEqual(result['status'], 400)
            self.assertIn(b'hrns_credential_boundary', result['body'])
            self.assertNotIn(secret.encode(), result['body'])
            self.assertNotIn(secret[:7].encode(), result['body'])
            self.assertFalse(self.broker.flight.locked())
            self.assertEqual(self.run.load('budget.json')['requests'], 1)
            self.assertTrue(self.run.load('budget.json')['estimated'])
            reserved = self.run.load('budget.json')['tokens']
            self.response.iter_content.return_value = [chunk(DELTA), chunk(COMPLETED)]
            benign = http.client.HTTPConnection(*server.server_address, timeout=2)
            try:
                benign.request('POST','/v1/responses',json.dumps(request()),headers={
                    'Authorization':'Bearer '+'a'*64,'Content-Type':'application/json'})
                response = benign.getresponse()
                self.assertEqual(response.status, 200)
                body = response.read()
                self.assertIn(b'response.completed', body)
                self.assertIn(b'"delta":"hello"', body)
            finally:
                benign.close()
            self.assertEqual(self.run.load('budget.json')['requests'], 2)
            self.assertEqual(self.run.load('budget.json')['tokens'], reserved+17)
            self.assertTrue(self.run.load('budget.json')['estimated'])
        finally:
            release.set()
            server.shutdown()
            server.server_close()
            serving.join(timeout=2)
            caller.join(timeout=3)
            self.assertFalse(serving.is_alive())
            self.assertFalse(caller.is_alive())

    def test_ambiguous_stream_json_is_rejected(self):
        import time
        for value in (b'{"type":"error","type":"response.completed","response":{"status":"completed"}}',
                      b'{"type":"response.completed","response":{"status":"completed","usage":NaN}}'):
            with self.subTest(value=value), self.assertRaises(AuthError):
                sse_completed([b"data: " + value + b"\n\n"], time.monotonic() + 1)
