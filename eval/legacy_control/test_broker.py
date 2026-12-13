import json
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch

from auth import AuthError, Store
from broker import Broker, BudgetExhausted, LIMIT, sse_completed, validate_request, completion_model_observation
from provider_errors import LIMIT_CODE


def request():
    return dict(model="test", reasoning={"effort": "medium"}, input=[],
                store=False, stream=True, include=["reasoning.encrypted_content"])


class ModelObservationTests(unittest.TestCase):
    def test_exact_match_difference_and_unknown_metadata_are_distinct(self):
        matched = completion_model_observation('test-model', {'model':'test-model'})
        self.assertIs(matched['matches_requested_model'], True)
        self.assertEqual(matched['reported_model'], 'test-model')
        different = completion_model_observation('test-model', {'model':'SYNTHETIC_PRIVATE_VALUE'})
        self.assertIs(different['matches_requested_model'], False)
        self.assertEqual(different['reported_model_state'], 'different')
        self.assertIsNone(different['reported_model'])
        self.assertNotIn('SYNTHETIC', json.dumps(different))
        for result in [{}, {'model':None}, {'model':''}, {'model':True}, {'model':[]},
                       {'model':{}}, {'model':'x'*257}]:
            with self.subTest(result=result):
                unknown = completion_model_observation('test-model', result)
                self.assertIsNone(unknown['matches_requested_model'])
                self.assertIsNone(unknown['reported_model'])


class StreamTests(unittest.TestCase):
    def test_reconstructs_only_finalized_items_after_completed_event(self):
        item = {"type": "message", "role": "assistant", "status": "completed",
                "content": [{"type": "output_text", "text": "HRNS_OK"}]}
        done = {"type": "response.output_item.done", "output_index": 0, "item": item}
        completed = {"type": "response.completed", "response": {"status": "completed", "output": []}}

        def stream(events):
            return [b"data: " + json.dumps(event).encode() + b"\n\n" for event in events]

        result = sse_completed(stream([done, completed]), time.monotonic() + 10)
        self.assertEqual(result["output"], [item])
        for events in [
            [done], [done, done, completed],
            [done | {"output_index": 1}, completed],
            [done | {"output_index": True}, completed],
            [done | {"item": item | {"status": "in_progress"}}, completed],
            [done, {"type": "response.failed"}],
        ]:
            with self.subTest(events=events), self.assertRaises(AuthError):
                sse_completed(stream(events), time.monotonic() + 10)
        # A delta and completed envelope cannot stand in for a finalized item.
        delta = {"type": "response.output_text.delta", "delta": "HRNS_OK"}
        self.assertEqual(sse_completed(stream([delta, completed]), time.monotonic() + 10)["output"], [])

    def test_finalized_reasoning_and_calls_keep_order_without_logging_content(self):
        items = [
            {"type": "reasoning", "encrypted_content": "secret-opaque-context"},
            {"type": "function_call", "call_id": "call-one", "name": "read",
             "arguments": "secret-arguments"},
        ]
        events = [
            {"type": "secret-unrecognized-event"},
            {"type": "response.output_item.done", "output_index": 1, "item": items[1]},
            {"type": "response.output_item.done", "output_index": 0, "item": items[0]},
            {"type": "response.completed", "response": {"status": "completed", "output": []}},
        ]
        chunks = [b"data: " + json.dumps(event).encode() + b"\n\n" for event in events]
        observation = {}
        result = sse_completed(chunks, time.monotonic() + 10, observation)
        self.assertEqual(result["output"], items)
        self.assertNotIn("secret", json.dumps(observation))
        self.assertEqual(observation["events"]["other"], 1)
        self.assertTrue(observation["reconstructed_from_finalized_items"])

    def test_split_utf8_and_terminal_event(self):
        response = dict(status="completed", output=[{"text": "日本語"}])
        event = json.dumps({"type": "response.completed", "response": response},
                           ensure_ascii=False).encode()
        data = b": comment\r\nevent: response.completed\r\ndata: " + event + b"\r\n\r\n"
        self.assertEqual(sse_completed([data[i:i+1] for i in range(len(data))],
                                       time.monotonic() + 10), response)

    def test_partial_failed_incomplete_and_deadline(self):
        for data in [
            b'data: {"type":"response.output_text.delta","delta":"looks done"}\n\n',
            b'data: {"type":"response.failed"}\n\n',
            b'data: {"type":"response.incomplete"}\n\n',
            b'data: {"type":"response.completed","response":{"status":"failed"}}\n\n',
            b'data: invalid\n\n',
            b'data: null\n\n',
            b'data: []\n\n',
            b'data: {"type":"response.completed","response":null}\n\n',
            b'data: {"type":"response.completed","response":[]}\n\n',
            b'data: {"type":"response.completed","response":{"status":"completed"}}\n\n',
            b'data: {"type":"response.completed","response":{"status":"completed","output":[],"error":{"code":"failed"}}}\n\n',
            b'{"status":"completed","output":[]}\n',
        ]:
            with self.subTest(data=data), self.assertRaises(AuthError):
                sse_completed([data], time.monotonic() + 10)
        with self.assertRaises(AuthError):
            sse_completed([b"x"], time.monotonic() - 1)
        with self.assertRaises(AuthError):
            sse_completed([b"x" * (LIMIT+1)], time.monotonic() + 10)


class PolicyTests(unittest.TestCase):
    def test_fixed_verbosity_is_required_and_survives_policy_restart(self):
        with tempfile.TemporaryDirectory() as auth_path, tempfile.TemporaryDirectory() as run_path:
            auth, run = Store(auth_path), Store(run_path)
            broker = Broker(auth, run, "test", "medium", 2, 10000, 10, text_verbosity="low")
            broker.validator(request() | {"text": {"verbosity": "low"}}, "test", "medium")
            for body in (request(), request() | {"text": {"verbosity": "high"}}):
                with self.assertRaises(AuthError):
                    broker.complete(body)
            self.assertIsNone(run.load("budget.json"))
            run.save("budget.json", broker.usage)
            with self.assertRaises(AuthError):
                Broker(auth, run, "test", "medium", 2, 10000, 10)
            restored = Broker(auth, run, "test", "medium", 2, 10000, 10, text_verbosity="low")
            self.assertEqual(restored.policy["text_verbosity"], "low")

    def test_usage_limit_pauses_other_runs_and_restart_without_discarding_credentials(self):
        for streaming in (False, True):
            with self.subTest(streaming=streaming), tempfile.TemporaryDirectory() as auth_path, \
                 tempfile.TemporaryDirectory() as run_path, tempfile.TemporaryDirectory() as other_path:
                auth, run = Store(auth_path), Store(run_path)
                auth.save("account.json", {"access_token": "secret-synthetic", "refresh_token": "preserved"})
                broker = Broker(auth, run, "test", "medium", 10, 100000, 60)
                session = MagicMock()
                response = session.__enter__.return_value.post.return_value.__enter__.return_value
                response.status_code = 200 if streaming else 429
                response.headers = {"Content-Type": "text/event-stream", "x-request-id": "request-one"}
                body = {"error": {"code": LIMIT_CODE, "message": "secret-upstream-canary"}}
                if streaming:
                    body = {"type": "response.failed", "response": body}
                    data = b"data: " + json.dumps(body).encode() + b"\n\n"
                else:
                    data = json.dumps(body).encode()
                response.iter_content.return_value = [data]
                with patch("broker.current_account", return_value={"access_token": "secret-synthetic"}) as account, \
                     patch("broker.requests.Session", return_value=session) as transport:
                    first = broker.complete(request())
                    self.assertFalse(first["error"]["retryable"])
                    self.assertEqual(first["error"]["code"], LIMIT_CODE)
                    self.assertNotIn("canary", json.dumps(first))
                    restored = Broker(auth, run, "test", "medium", 10, 100000, 60)
                    other = Broker(auth, Store(other_path), "test", "medium", 10, 100000, 60)
                    self.assertEqual(restored.complete(request()), first)
                    self.assertEqual(other.complete(request()), first)
                    self.assertEqual(account.call_count, 1)
                    self.assertEqual(transport.call_count, 1)
                self.assertEqual(run.load("budget.json")["requests"], 1)
                self.assertIsNone(Store(other_path).load("budget.json"))
                self.assertEqual(auth.load("account.json")["refresh_token"], "preserved")
                self.assertTrue(auth.load("inference-pause.json")["paused"])
                self.assertEqual(run.load("provider-error.json")["request_id"], "request-one")

    def test_completion_is_required_even_with_missing_or_generic_media_type(self):
        for media, stream, succeeds in [
            ("", b'data: {"type":"response.completed","response":{"status":"completed","output":[]}}\n\n', True),
            ("application/octet-stream", b'data: {"type":"response.completed","response":{"status":"completed","output":[]}}\n\n', True),
            ("", b'{"status":"completed"}\n', False),
            ("text/html", b'data: {"type":"response.completed","response":{"status":"completed"}}\n\n', False),
        ]:
            with self.subTest(media=media, succeeds=succeeds), \
                 tempfile.TemporaryDirectory() as auth_path, tempfile.TemporaryDirectory() as run_path:
                broker = Broker(Store(auth_path), Store(run_path), "test", "medium", 1, 4096, 60)
                session = MagicMock()
                response = session.__enter__.return_value.post.return_value.__enter__.return_value
                response.status_code = 200
                response.headers = {"Content-Type": media}
                response.iter_content.return_value = [stream]
                with patch("broker.current_account", return_value={"access_token": "synthetic-access-credential"}), \
                     patch("broker.requests.Session", return_value=session):
                    if succeeds:
                        self.assertEqual(broker.complete(request())["status"], "completed")
                    else:
                        with self.assertRaises(AuthError):
                            broker.complete(request())
                self.assertEqual(session.__enter__.return_value.post.call_args.kwargs["headers"]["Accept"],
                                 "text/event-stream")

    def test_fixed_model_and_no_hosted_tools(self):
        validate_request(request(), "test", "medium")
        for changes in [
            {"model": "expensive-other"}, {"reasoning": {"effort": "high"}},
            {"store": True}, {"stream": False}, {"include": []},
            {"base_url": "https://attacker.test"}, {"tools": [{"type": "web_search"}]},
            {"input": [{"type": "additional_tools", "tools": [{"type": "web_search"}]}]},
            {"input": [{"role": "user", "tools": [{"type": "web_search"}]}]},
            {"input": [{"type": "web_search_call"}]}, {"input": [None]},
            *({"tools": value} for value in (None, {}, "bad", [None], [[]])),
            *({"tools": [{"type": "namespace", "name": "hrns", "tools": value}]}
              for value in (None, {}, "bad", [None], [[]], [{"type": "web_search"}])),
        ]:
            with self.subTest(changes=changes), self.assertRaises(AuthError):
                validate_request(request() | changes, "test", "medium")

    def test_failed_requests_are_durable_and_restart_cannot_reset_budget(self):
        with tempfile.TemporaryDirectory() as auth_path, tempfile.TemporaryDirectory() as run_path:
            auth, run = Store(auth_path), Store(run_path)
            broker = Broker(auth, run, "test", "medium", 1, 10000, 60)
            with patch("broker.current_account", side_effect=AuthError("not signed in")):
                with self.assertRaises(AuthError):
                    broker.complete(request())
            self.assertEqual(run.load("budget.json")["requests"], 1)
            restored = Broker(auth, run, "test", "medium", 1, 10000, 60)
            with self.assertRaises(BudgetExhausted):
                restored.complete(request())
            with self.assertRaises(AuthError):
                Broker(auth, run, "test", "medium", 100, 10000, 60)

    def test_usage_accuracy_and_uncertain_prior_requests_survive_restart(self):
        with tempfile.TemporaryDirectory() as auth_path, tempfile.TemporaryDirectory() as run_path:
            auth, run = Store(auth_path), Store(run_path)
            broker = Broker(auth, run, "test", "medium", 10, 100000, 60)
            session = MagicMock()
            response = session.__enter__.return_value.post.return_value.__enter__.return_value
            response.status_code = 200
            response.headers = {"Content-Type": "text/event-stream"}

            def complete(usage, model=None):
                event = {"type": "response.completed", "response": {
                    "status": "completed", "output": [], "usage": usage}}
                if model is not None:
                    event['response']['model'] = model
                response.iter_content.return_value = [
                    b"data: " + json.dumps(event).encode() + b"\n\n"]
                with patch("broker.current_account", return_value={"access_token": "synthetic-access-credential"}), \
                     patch("broker.requests.Session", return_value=session):
                    broker.complete(request())

            complete({"total_tokens": 25}, 'test')
            self.assertEqual(run.load("budget.json")["tokens"], 25)
            self.assertFalse(run.load("budget.json")["estimated"])
            self.assertIs(run.load('completion-1.json')['model_observation']['matches_requested_model'], True)
            # Missing/malformed usage must retain a conservative estimate.
            complete(None)
            self.assertIsNone(run.load('completion-2.json')['model_observation']['matches_requested_model'])
            uncertain = run.load("budget.json")["tokens"]
            self.assertGreater(uncertain, 25)
            self.assertTrue(run.load("budget.json")["estimated"])
            broker = Broker(auth, run, "test", "medium", 10, 100000, 60)
            complete({"total_tokens": 7}, 'different-model')
            self.assertEqual(run.load("budget.json")["tokens"], uncertain + 7)
            self.assertTrue(run.load("budget.json")["estimated"])
            self.assertIs(run.load('completion-3.json')['model_observation']['matches_requested_model'], False)


if __name__ == "__main__":
    unittest.main()
