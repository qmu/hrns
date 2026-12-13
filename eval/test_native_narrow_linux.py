"""Synthetic-provider control for the Linux native harness: real OpenCode, tracer, gate and grader."""
import json
import os
from pathlib import Path
import secrets
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest

from gateway_processor import BrokerProcessor
from hard_tasks import TASKS
from hard_grader import grade_submission
from http_gateway import GatewayServer
from native_requests import validate_native_opencode
import run_native_narrow_linux as runner
from test_opencode_turns_native import response_events


def call_events(index, name, arguments):
    item = {"id": f"fc_{index}", "type": "function_call", "call_id": f"call_{index}", "name": name,
            "arguments": json.dumps(arguments), "status": "completed"}
    response = {"id": f"resp_{index}", "object": "response", "created_at": int(time.time()),
                "model": "gpt-6-luna", "status": "completed", "output": [item],
                "usage": {"input_tokens": 30, "output_tokens": 5, "total_tokens": 35}}
    events = [{"type": "response.created", "response": response | {"status": "in_progress", "output": []}},
              {"type": "response.output_item.added", "output_index": 0,
               "item": item | {"arguments": "", "status": "in_progress"}},
              {"type": "response.function_call_arguments.done", "item_id": item["id"], "output_index": 0,
               "arguments": item["arguments"]},
              {"type": "response.output_item.done", "output_index": 0, "item": item},
              {"type": "response.completed", "response": response}]
    return (b"event: " + e["type"].encode() + b"\ndata: " + json.dumps(e).encode() + b"\n\n" for e in events)


def script(task):
    reference = task["reference_files"]
    write = "".join(f"cat > {path} <<'HRNS_EOF'\n{reference[path]}\nHRNS_EOF\n" for path in ("src/lib.rs", "src/parser.rs"))
    return [("read", {"path": "README.md"}), ("read", {"path": "src/parser.rs"}),
            ("shell", {"command": write}), ("shell", {"command": "rustc --edition 2021 --crate-type=lib --out-dir /tmp src/lib.rs && echo compiled"})]


@unittest.skipUnless(os.environ.get("HRNS_NATIVE_LINUX_PLAN"), "explicit registered-style plan with local binaries required")
class LinuxNativeHarnessControl(unittest.TestCase):
    def test_scripted_repair_is_graded_and_reads_are_observed(self):
        plan = json.loads(Path(os.environ["HRNS_NATIVE_LINUX_PLAN"]).read_text())
        runner.validate(plan)
        task = next(t for t in TASKS if t["id"] == "narrow-context")
        steps, requests, rejections = script(task), [], []

        def stream(body):
            requests.append(body)
            tooled = [r for r in requests if r.get("tools")]
            index = len(tooled)
            events = (call_events(len(requests), *steps[index - 1]) if body.get("tools") and index <= len(steps)
                      else response_events(len(requests), "Repaired parser; cargo test observed."))
            for chunk in events:
                yield json.loads(chunk.split(b"\ndata: ", 1)[1])

        broker = SimpleNamespace(model="gpt-6-luna", effort="low", validator=validate_native_opencode, stream=stream)
        servers = []

        def gateway(plan, directory):
            server = GatewayServer(BrokerProcessor(broker, policy_rejected=rejections.append), secrets.token_hex(32))
            thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .01}, daemon=True)
            thread.start()
            servers.append((server, thread))
            return server, dict(base_url=f"http://127.0.0.1:{server.server_port}/v1", token=server.capability[7:])

        def stop_gateway(server):
            server.shutdown(); server.server_close()
            servers[0][1].join(timeout=3)
            return not servers[0][1].is_alive()

        with tempfile.TemporaryDirectory(prefix="hrns-native-linux-control-", dir="/tmp") as temporary:
            report = runner.run(plan, task, Path(temporary).resolve() / "run", gateway=gateway,
                                stop_gateway=stop_gateway, grade=grade_submission, evidence=False)
        if os.environ.get("HRNS_NATIVE_LINUX_REPORT"):
            with open(os.environ["HRNS_NATIVE_LINUX_REPORT"], "x") as stream:
                stream.write(json.dumps(report, indent=2) + "\n")
        summary = {k: report.get(k) for k in ("error_type", "error", "read_decision", "quality_decision", "measurement_qualified")}
        invocation = report.get("invocation", {})
        self.assertEqual(rejections, [], summary)
        self.assertIsNone(report.get("error_type"), (summary, invocation.get("observer_diagnostics")))
        observed = invocation["observer_report"]
        self.assertTrue(observed["complete"], (observed, invocation["observer_diagnostics"]))
        self.assertEqual(observed["vocabulary"], "process_notify_v3")
        self.assertTrue(report["functional_artifact_accepted"], report["grading"])
        tools = [c["tool"] for c in invocation["opencode"]["tool_calls"]]
        self.assertEqual(tools, ["read", "read", "shell", "shell"], invocation["opencode"])
        self.assertIn("compiled", invocation["opencode"]["tool_calls"][-1]["output_head"])
        reference = task["reference_files"]
        # The compiler reads both rewritten initial inodes, so they are charged too.
        self.assertGreaterEqual(observed["source_read_upper_bound_bytes"],
                                len(reference["src/lib.rs"].encode()) + len(reference["src/parser.rs"].encode()))
        # The README and current parser were read; the 90 KB archive was not.
        self.assertGreater(observed["source_read_upper_bound_bytes"], 0)
        self.assertLessEqual(observed["source_read_upper_bound_bytes"], plan["source_read_limit_bytes"], observed)
        self.assertEqual(report["read_decision"], "pass")
        self.assertTrue(report["measurement_qualified"], summary)
        self.assertEqual(report["quality_decision"], "pass", summary)


if __name__ == "__main__":
    unittest.main()
