"""Offline checks for the opt-in core profile."""
import json
import http.server
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest


BIN = Path(os.environ.get("HRNS_TEST_NATIVE_EXECUTABLE", Path(__file__).resolve().parents[1] / "target/debug/hrns"))


def call(number, name, arguments):
    return {"id": str(number), "type": "function", "function": {
        "name": name, "arguments": json.dumps(arguments)}}


class CoreProfileTests(unittest.TestCase):
    def catalog(self, root, *options):
        result = subprocess.run([str(BIN), "--preset", "full", "--profile", "core",
                                 "--root", str(root), *options, "--list-tools"],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def run_fixture(self, root, fixture, *options):
        path = root.parent / "fixture.json"
        path.write_text(json.dumps(fixture))
        result = subprocess.run([str(BIN), "--preset", "full", "--profile", "core",
                                 "--root", str(root), "--fixture", str(path), *options,
                                 "-p", "--json", "go"], capture_output=True, text=True, timeout=20)
        events = [json.loads(line).get("event", {}) for line in result.stdout.splitlines()]
        return result, events

    def test_catalog_budget_and_read_only_catalog(self):
        with tempfile.TemporaryDirectory(prefix="hrns-core-") as temporary:
            root = Path(temporary)
            catalog = self.catalog(root)
            self.assertEqual([tool["function"]["name"] for tool in catalog],
                             ["edit", "exec", "read", "result_read", "write"])
            self.assertLessEqual(len(json.dumps(catalog, separators=(",", ":"))), 3000)
            self.assertEqual([tool["function"]["name"] for tool in self.catalog(root, "--read-only")],
                             ["list", "read", "result_read", "search"])
            names = [tool["function"]["name"] for tool in self.catalog(root, "--extensions", "+workflow")]
            self.assertIn("plan", names)
            self.assertNotIn("list", names)

    def test_edits_and_commands_return_plain_results(self):
        with tempfile.TemporaryDirectory(prefix="hrns-core-") as temporary:
            root = Path(temporary) / "root"
            root.mkdir()
            fixture = [{"role": "assistant", "tool_calls": [
                call(1, "write", {"path": "a.txt", "content": "hello", "ignored": 1}),
                call(2, "edit", {"path": "a.txt", "edits": [
                    {"old": "hello", "new": "hello"}, {"old": "hello", "new": "world"}]}),
                call(3, "exec", {"command": "cat a.txt"}),
            ]}, {"role": "assistant", "content": "done"}]
            result, events = self.run_fixture(root, fixture)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((root / "a.txt").read_text(), "world")
            replies = [event["result"] for event in events if event.get("type") == "tool_end"]
            self.assertEqual(replies[0], "wrote a.txt (5 bytes)")
            self.assertEqual(replies[1], "edited a.txt (1 replacements)")
            self.assertIn("exit_code=0", replies[2])
            self.assertEqual([(event["status"], event["text"]) for event in events
                              if event.get("type") == "done"], [("answered", "done")])

    def test_narrowed_exec_keeps_schema_and_refuses_one_sentence(self):
        with tempfile.TemporaryDirectory(prefix="hrns-core-") as temporary:
            root = Path(temporary) / "root"
            root.mkdir()
            options = ("--no-exec", "--core-exec-schema")
            names = [tool["function"]["name"] for tool in self.catalog(root, *options)]
            self.assertIn("exec", names)
            fixture = [{"role": "assistant", "tool_calls": [
                call(1, "exec", {"command": "touch refused.txt"})]},
                {"role": "assistant", "content": "done"}]
            result, events = self.run_fixture(root, fixture, *options)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse((root / "refused.txt").exists())
            error = next(event["result"] for event in events if event.get("type") == "tool_end")
            self.assertIn("exec is disabled", error)
            self.assertNotIn("stack traceback", error)

    def test_named_modules_and_verify_change_only_requested_behavior(self):
        for module, name, arguments in [
            ("standard", "list", {}),
            ("workflow", "plan", {}),
            ("memory", "memory_get", {}),
        ]:
            with self.subTest(module=module), tempfile.TemporaryDirectory(prefix="hrns-core-") as temporary:
                root = Path(temporary) / "root"
                root.mkdir()
                fixture = [{"role": "assistant", "tool_calls": [call(1, name, arguments)]},
                           {"role": "assistant", "content": "done"}]
                result, events = self.run_fixture(root, fixture, "--extensions", "+" + module)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(any(event.get("type") == "tool_end" and event.get("name") == name
                                    and not event.get("is_error") for event in events))
        with tempfile.TemporaryDirectory(prefix="hrns-core-") as temporary:
            root = Path(temporary) / "root"
            root.mkdir()
            fixture = [{"role": "assistant", "tool_calls": [
                call(1, "subagent", {"task": "Read available files and report one fact."})]},
                {"role": "assistant", "content": "One fact."},
                {"role": "assistant", "content": "done"}]
            result, events = self.run_fixture(root, fixture, "--extensions", "+subagent")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(any(event.get("type") == "subagent_end" for event in events))
        with tempfile.TemporaryDirectory(prefix="hrns-core-") as temporary:
            root = Path(temporary) / "root"
            root.mkdir()
            fixture = [{"role": "assistant", "tool_calls": [
                call(1, "write", {"path": "a.py", "content": "print(1)\n"})]},
                *[{"role": "assistant", "content": "done"} for _ in range(4)]]
            result, events = self.run_fixture(root, fixture, "--extensions", "+verify")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual([event["status"] for event in events if event.get("type") == "done"],
                             ["partial"])

    def test_core_terminal_does_not_create_default_queue(self):
        from eval.test_native_terminal import Terminal
        with tempfile.TemporaryDirectory(prefix="hrns-core-tui-", dir="/tmp") as temporary:
            root = Path(temporary) / "root"
            root.mkdir()
            fixture = Path(temporary) / "fixture.json"
            fixture.write_text(json.dumps([{"role": "assistant", "tool_calls": [
                call(1, "exec", {"command": "touch refused.txt"})]},
                {"role": "assistant", "content": "CORE_EXEC_OFF_DONE"}]))
            terminal = Terminal(root, fixture, extra_args=("--profile", "core"), home=Path(temporary))
            try:
                terminal.wait("core")
                self.assertFalse(terminal.default_queue.exists())
                self.assertFalse((root / ".hrns" / "flow.json").exists())
                terminal.send("/exec off\r")
                terminal.wait("コマンド実行を無効にしました。")
                terminal.send("Try the command.\r")
                terminal.wait("CORE_EXEC_OFF_DONE", seconds=15)
                self.assertFalse((root / "refused.txt").exists())
                events = [json.loads(line) for line in (root / ".hrns/main.jsonl").read_text().splitlines()]
                self.assertTrue(any(event.get("type") == "tool_end" and
                                    "exec is disabled" in event.get("result", "") for event in events))
            finally:
                terminal.close()

    def test_large_results_keep_request_history_as_a_prefix(self):
        with tempfile.TemporaryDirectory(prefix="hrns-core-") as temporary:
            root = Path(temporary) / "root"
            root.mkdir()
            for number in range(3):
                (root / f"{number}.txt").write_text("large line\n" * 700)
            seen = []
            affinity = []
            config = Path(temporary) / "config.json"
            config.write_text(json.dumps({"session_affinity": True}))

            class Handler(http.server.BaseHTTPRequestHandler):
                def do_POST(self):
                    body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                    seen.append(body)
                    affinity.append(self.headers.get("x-session-affinity"))
                    if len(seen) == 1:
                        message = {"role": "assistant", "content": None, "tool_calls": [
                            call(number, "read", {"path": f"{number}.txt"}) for number in range(3)]}
                    else:
                        message = {"role": "assistant", "content": "done"}
                    data = json.dumps({"choices": [{"message": message,
                        "finish_reason": "tool_calls" if len(seen) == 1 else "stop"}],
                        "usage": {"prompt_tokens": 10, "completion_tokens": 10,
                                  "total_tokens": 20}}).encode()
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)

                def log_message(self, *_):
                    pass

            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                env = {key: value for key, value in os.environ.items()
                       if key not in ("HRNS_API_KEY", "HRNS_API_KEY_FILE", "HRNS_BASE_URL")}
                result = subprocess.run([str(BIN), "--preset", "full", "--profile", "core",
                                         "--root", str(root), "--base-url",
                                         f"http://127.0.0.1:{server.server_port}/v1",
                                         "--config", str(config), "--model", "offline-test",
                                         "-p", "--json", "go"],
                                        env=env, capture_output=True, text=True, timeout=20)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(len(seen), 2)
                self.assertTrue(affinity[0])
                self.assertEqual(affinity[0], affinity[1])
                before, after = seen[0]["messages"], seen[1]["messages"]
                self.assertEqual(after[:len(before)], before)
                self.assertEqual(len([message for message in before if message["role"] == "system"]), 1)
                self.assertLessEqual(len(before[0]["content"].encode()), 1600)
                self.assertEqual([message["role"] for message in after[len(before):]],
                                 ["assistant", "tool", "tool", "tool"])
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
