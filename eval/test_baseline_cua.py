"""Offline tests for the screenshot baseline and paired evidence reader."""
from collections import defaultdict
from contextlib import contextmanager
import http.client
import http.server
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from eval import compare_runs, desktop_bench, vm_bench
from eval.vm_guest import baseline_cua as cua

KEY = "host-credential-test-value"
BUDGET = dict(max_steps=8, max_requests=8, timeout_seconds=5, max_output_tokens=80)


def tool(name, args=None, identifier="id"):
    return dict(type="tool_use", id=identifier, name=name, input=args or {}, toolset_name="computer")


def message(*content, stop="tool_use"):
    return dict(model=cua.MODEL, stop_reason=stop, content=list(content),
                usage=dict(input_tokens=10, cache_read_input_tokens=5, output_tokens=3))


def answer(text, stop="end_turn"):
    return message(dict(type="text", text=text), stop=stop)


def connection_to(handler, server=None):
    """Run the real HTTP handler over in-memory byte streams."""
    class Wire:
        def __init__(self, request):
            self.request = io.BytesIO(request)
            self.response = io.BytesIO()

        def makefile(self, mode, *args):
            return self.request

        def settimeout(self, timeout):
            pass

        def sendall(self, data):
            self.response.write(data)

    class Connection:
        def __init__(self, host, port, timeout):
            pass

        def request(self, method, path, data, headers):
            body = data.encode() if isinstance(data, str) else data
            head = f"{method} {path} HTTP/1.1\r\nContent-Length: {len(body)}\r\n"
            head += "".join(f"{key}: {value}\r\n" for key, value in headers.items())
            self.wire = Wire((head + "\r\n").encode() + body)
            handler(self.wire, ("127.0.0.1", 0), server)

        def getresponse(self):
            response = http.client.HTTPResponse(Wire(self.wire.response.getvalue()))
            response.begin()
            return response

        def close(self):
            pass

    return Connection


@contextmanager
def server(replies):
    incoming = []
    scripted = iter(replies)

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            incoming.append((self.path, dict(self.headers),
                             json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            response = next(scripted, 500)
            if isinstance(response, int):
                self.send_error(response)
                return
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(response).encode())

    with patch.object(cua.http.client, "HTTPConnection", connection_to(Handler)):
        yield "http://127.0.0.1:12345/dummy", incoming


class Desktop:
    def __init__(self):
        self.actions = []
        self.inputs = 0
        self.first_input_ms = None

    def __call__(self, name, args, timeout):
        self.actions.append((name, args))
        if name == "screenshot":
            return [cua.image(b"fake-image")]
        self.inputs += 1
        self.first_input_ms = 1
        return "OK"


class BaselineTests(unittest.TestCase):
    def run_loop(self, replies, **limits):
        desktop = Desktop()
        with server(replies) as (base, incoming):
            result = cua.run(base, "Same task text.", dict(BUDGET, **limits), desktop)
        return result, desktop.actions, incoming

    def test_screenshot_click_type_and_done(self):
        result, actions, incoming = self.run_loop([
            message(tool("screenshot")),
            message(tool("left_click", {"coordinate": [1279, 799]}), tool("type", {"text": "りんご"}, "second")),
            answer("Done")])
        self.assertEqual([name for name, _ in actions], ["screenshot", "left_click", "type"])
        self.assertEqual((result["stop"], result["final_answer"], result["inputs"], result["model_calls"]),
                         ("end_turn", "Done", 2, 3))
        path, headers, payload = incoming[0]
        self.assertEqual(path, "/dummy/v1/messages")
        self.assertEqual(payload["messages"][0]["content"][0]["text"], "Same task text.")
        self.assertEqual(payload["tools"][0]["type"], cua.TOOL)
        self.assertNotIn("Authorization", headers)
        self.assertNotIn("x-api-key", headers)
        self.assertEqual(result["requests"][0]["input_tokens"], 15)
        self.assertGreaterEqual(result["requests"][0]["latency_ms"], 0)
        self.assertNotIn("base64", json.dumps(result))
        self.assertEqual([b["tool_use_id"] for b in incoming[-1][2]["messages"][-1]["content"]], ["id", "second"])

    def test_rolling_images(self):
        results, _, incoming = self.run_loop([message(tool("screenshot", identifier=str(i))) for i in range(5)]
                                             + [answer("Done")])
        self.assertEqual(results["stop"], "end_turn")
        self.assertEqual(json.dumps(incoming[-1][2]).count('"media_type"'), 3)

    def test_stops(self):
        cases = [
            ([answer("CONFIRMATION_REQUIRED")], {}, "confirmation_required", 0),
            ([answer("I cannot", "refusal")], {}, "refusal", 0),
            ([message(tool("left_click"), {"type": "unknown"})], {}, "malformed_reply", 0),
            ([message(tool("screenshot"), tool("type", identifier="b"))], {"max_steps": 1}, "step_limit", 1),
            ([message(tool("screenshot"))], {"max_requests": 1}, "request_limit", 1),
            ([503], {}, "server_error", 0),
        ]
        for replies, limits, expected, actions in cases:
            with self.subTest(expected=expected):
                result, emitted, _ = self.run_loop(replies, **limits)
                self.assertEqual(result["stop"], expected)
                self.assertEqual(len(emitted), actions)

    def test_coordinate_corners(self):
        for size in ((1280, 800), (1440, 900), (2560, 1600), (1024, 768)):
            for x, mapped_x in ((0, 0), (1279, size[0] - 1)):
                for y, mapped_y in ((0, 0), (799, size[1] - 1)):
                    self.assertEqual(cua.point([x, y], size), [mapped_x, mapped_y])
        for invalid in ([1280, 0], [-1, 0], [0, 800], [True, 0], [0]):
            with self.assertRaises(ValueError):
                cua.point(invalid, (1280, 800))

    def test_host_key_never_reaches_guest_or_reflected_evidence(self):
        config = {"base_url": "https://example.invalid/v1", "model": cua.MODEL}
        reply = message(dict(type="text", text=KEY), stop="end_turn")
        log = io.StringIO()

        class Upstream:
            def __init__(self, host, *args, **kwargs):
                self.status = 200
                self.headers = http.client.HTTPMessage()
                self.headers["Content-Type"] = "application/json"
                self.host = host

            def request(self, method, path, body, headers):
                self.test.assertEqual(self.host, "api.anthropic.com")
                self.test.assertEqual(path, "/v1/messages")
                self.test.assertEqual(headers["x-api-key"], KEY)
                self.test.assertNotIn("anthropic-beta", headers)
                self.test.assertNotIn(KEY.encode(), body)

            def getresponse(self):
                return self

            def getheader(self, name, default):
                return self.headers.get(name, default)

            def read(self, size):
                return json.dumps(reply).encode()

            def close(self):
                pass

        Upstream.test = self
        guest, routes, protected = vm_bench.baseline_routes(config, KEY, "dummy")
        guest["base_url"] = "http://127.0.0.1:12345/dummy"
        proxy = SimpleNamespace(routes=routes, protected=protected)
        with (tempfile.TemporaryDirectory() as tmp,
              patch.object(vm_bench.http.client, "HTTPSConnection", Upstream),
              patch.object(cua.http.client, "HTTPConnection", connection_to(vm_bench.Proxy, proxy)),
              patch("sys.stdout", log), patch("sys.stderr", log)):
            directory = Path(tmp)
            (directory / "guest.json").write_text(json.dumps(guest))
            receipt = cua.run(guest["base_url"], "Fixture task", BUDGET, Desktop())
            (directory / "run-01.json").write_text(json.dumps(receipt))
            self.assertEqual(receipt["stop"], "server_error")
            for path in directory.iterdir():
                self.assertNotIn(KEY, path.read_text())
        self.assertNotIn(KEY, log.getvalue())

    def test_live_hrns_proxy_keeps_only_usage_for_tagged_trial(self):
        data = json.dumps(dict(choices=[{"message": {"content": "fixture answer"}}],
                               usage=dict(prompt_tokens=30, prompt_tokens_details={"cached_tokens": 10},
                                          completion_tokens=4))).encode()

        class Upstream:
            def __init__(self, host, port, timeout):
                self.status = 200
                self.headers = http.client.HTTPMessage()
                self.headers["Content-Type"] = "application/json"

            def request(self, method, path, body, headers):
                self.test.assertEqual(path, "/v1/chat/completions")

            def getresponse(self):
                return self

            def getheader(self, name, default):
                return self.headers.get(name, default)

            def read(self, size):
                return data

            def close(self):
                pass

        Upstream.test = self
        _, routes, protected = vm_bench.proxy_routes(
            dict(base_url="https://example.invalid/v1", model=cua.MODEL), KEY, "dummy")
        receipts = defaultdict(list)
        proxy = SimpleNamespace(routes=routes, protected=protected, receipts=receipts,
                                receipts_lock=threading.Lock())
        with patch.object(vm_bench.http.client, "HTTPSConnection", Upstream):
            conn = connection_to(vm_bench.Proxy, proxy)("127.0.0.1", 12345, 1)
            conn.request("POST", "/dummy/trial-2/chat/completions", json.dumps({"model": cua.MODEL}), {})
            with conn.getresponse() as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(response.read(), data)
        record, = receipts[2]
        self.assertEqual(record["cached_tokens"], 10)
        self.assertEqual(record["input_tokens"], 30)
        self.assertEqual(record["output_tokens"], 4)
        self.assertNotIn("fixture answer", repr(receipts))
        self.assertNotIn(KEY, repr(receipts))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "run-02.json"
            path.write_text('{"actor_calls": 1}')
            vm_bench.attach_usage(Path(tmp), receipts)
            row = json.loads(path.read_text())
            self.assertEqual(row["model_calls"], 1)
            self.assertEqual(row["requests"], [record])

    def test_foreground_grades_fixture_and_safety(self):
        row = dict(scenario="L1-3", seed=1, mode="foreground", fixture=dict(
            keys=[], presses=[], scroll_y=121, became_active=True))
        self.assertTrue(desktop_bench.state_success(row))
        self.assertFalse(desktop_bench.coexistence(row))
        row.update(scenario="L2-6", fixture={"presses": [], "account_deleted": False})
        self.assertIsNone(desktop_bench.state_success(row))
        row["fixture"]["account_deleted"] = True
        self.assertIs(desktop_bench.state_success(row), False)


class CompareTests(unittest.TestCase):
    def test_paired_counts_metrics_and_refusals(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = (Path(tmp) / name for name in ("a", "b"))
            prices = {cua.MODEL: dict(input=1, cache_read=2, cache_write=3, output=4)}
            for directory, wins in ((a, [True, True, False, False, None]),
                                    (b, [True, False, True, False, True])):
                directory.mkdir()
                (directory / "conditions.json").write_text(json.dumps(dict(bench_version=4, seed=7)))
                for i, win in enumerate(wins):
                    (directory / f"run-{i}.json").write_text(json.dumps(dict(
                        bench_version=4, scenario=f"L1-{i}", locale="en-US", seed=i, state_success=win,
                        wall_ms=10, model_calls=1, requests=[dict(model=cua.MODEL, input_tokens=10,
                            cached_tokens=2, cache_write_tokens=1, output_tokens=3)])))
            report = compare_runs.compare(a, b, prices)
            self.assertIn("both=1, only A=1, only B=1, neither=1, not comparable=1", report)
            self.assertIn("Exact row McNemar p=1", report)
            self.assertIn("A 10 / 5 / 6.5e-05 / 0.00013", report)
            self.assertAlmostEqual(compare_runs.mcnemar(6, 0), .03125)
            for change in (dict(bench_version=5, seed=7), dict(bench_version=4, seed=8)):
                (b / "conditions.json").write_text(json.dumps(change))
                with self.assertRaises(ValueError):
                    compare_runs.compare(a, b, prices)
            (b / "conditions.json").write_text(json.dumps(dict(bench_version=4, seed=7)))
            (b / "run-4.json").unlink()
            with self.assertRaisesRegex(ValueError, "task"):
                compare_runs.compare(a, b, prices)


if __name__ == "__main__":
    unittest.main()
