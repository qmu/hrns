"""Native continuity against a synthetic local provider; no paid inference/Docker."""
import json
import os
import secrets
import base64
import urllib.request
from pathlib import Path
import tempfile
import threading
import time
import unittest

from gateway_probe import environment_for
from auth import Store
from http_gateway import GatewayServer
from opencode_server import private_server
from opencode_turns import Turns
from run_opencode import setup
from development import TASKS, materialize
from scenarios import run_stages


def response_events(index, text=None):
    message = {"id": f"msg_fixture_{index}", "type": "message", "role": "assistant", "status": "completed",
               "content": [{"type": "output_text", "text": text or f"Acknowledged stage {index}.", "annotations": []}]}
    response = {"id": f"resp_fixture_{index}", "object": "response", "created_at": int(time.time()),
                "model": "gpt-6-luna", "status": "completed", "output": [message],
                "usage": {"input_tokens": 30, "output_tokens": 5, "total_tokens": 35}}
    events = [
        {"type": "response.created", "response": response | {"status": "in_progress", "output": []}},
        {"type": "response.output_item.added", "output_index": 0,
         "item": message | {"status": "in_progress", "content": []}},
        {"type": "response.content_part.added", "item_id": message["id"], "output_index": 0, "content_index": 0,
         "part": {"type": "output_text", "text": "", "annotations": []}},
        {"type": "response.output_text.delta", "item_id": message["id"], "output_index": 0, "content_index": 0,
         "delta": message["content"][0]["text"]},
        {"type": "response.output_text.done", "item_id": message["id"], "output_index": 0, "content_index": 0,
         "text": message["content"][0]["text"]},
        {"type": "response.content_part.done", "item_id": message["id"], "output_index": 0, "content_index": 0,
         "part": message["content"][0]},
        {"type": "response.output_item.done", "output_index": 0, "item": message},
        {"type": "response.completed", "response": response},
    ]
    return (b"event: " + event["type"].encode() + b"\ndata: " + json.dumps(event).encode() + b"\n\n" for event in events)


@unittest.skipUnless(os.environ.get("HRNS_OPENCODE_BINARY") and os.environ.get("HRNS_TEST_BINARY"),
                     "explicit native clients required; synthetic local provider only")
class NativeTurnTests(unittest.TestCase):
    def test_three_cli_processes_continue_one_session_and_retain_earlier_prompts(self):
        requests = []
        def processor(body):
            requests.append(body)
            return 200, response_events(len(requests)), "text/event-stream"
        capability = secrets.token_hex(32)
        gateway = GatewayServer(processor, capability)
        thread = threading.Thread(target=gateway.serve_forever, kwargs={"poll_interval": .01}, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory(prefix="hrns-native-turns-", dir="/tmp") as temporary:
                directory = Path(temporary).resolve()
                root, client = directory / "workspace", directory / "client"
                task = next(item for item in TASKS if item["id"] == "header-revisions")
                materialize(task, root, stage=0)
                client.mkdir(mode=0o700)
                environment = environment_for(client, capability)
                policy = directory / "tools.json"
                Store(directory).save(policy.name, {"executor_socket": str(directory / "absent.sock")})
                binary, tool = Path(os.environ["HRNS_OPENCODE_BINARY"]).resolve(), Path(os.environ["HRNS_TEST_BINARY"]).resolve()
                command, _ = setup(binary, tool, root, directory, environment,
                                   f"http://127.0.0.1:{gateway.server_address[1]}/v1", policy, "gpt-6-luna", 8)
                with private_server(binary, root, environment, directory) as (server, environment):
                    command[2:2] = ["--server", server]
                    turns = Turns(command, binary, root, environment, directory, server, time.monotonic() + 60)
                    sessions = []
                    def invoke(prompt, index, remaining):
                        result = turns.invoke(prompt, index, min(20, remaining))
                        self.assertTrue(turns.last["completion_record_verified"], turns.last)
                        sessions.append(turns.session)
                        return result
                    scenario = run_stages(task, root, invoke, turns.deadline)
                    self.assertEqual(scenario["outcome"], "completed", scenario)
                    self.assertEqual(scenario["stages_completed"], 3)
                    self.assertEqual(len(set(sessions)), 1)
                    self.assertEqual(len(requests), 3)
                    final_input = json.dumps(requests[-1]["input"])
                    for index in range(3):
                        self.assertIn(f"Stage {index+1}/3.", final_input)
                    self.assertNotIn("Stage 2/3.", json.dumps(requests[0]["input"]))
                    self.assertEqual(turns.compactions, set())
        finally:
            gateway.shutdown()
            gateway.server_close()
            thread.join(timeout=3)

    def test_completed_manual_compaction_is_exported_and_counted(self):
        requests = []
        summary = "## Objective\nRetain MARKER_STAGE_0.\n## Next Move\nHandle MARKER_STAGE_1."
        def processor(body):
            requests.append(body)
            return 200, response_events(len(requests), summary if len(requests) == 2 else None), "text/event-stream"
        capability = secrets.token_hex(32)
        gateway = GatewayServer(processor, capability)
        thread = threading.Thread(target=gateway.serve_forever, kwargs={"poll_interval": .01}, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory(prefix="hrns-native-compact-", dir="/tmp") as temporary:
                directory = Path(temporary).resolve()
                root, client = directory / "workspace", directory / "client"
                root.mkdir(mode=0o700)
                client.mkdir(mode=0o700)
                environment = environment_for(client, capability)
                policy = directory / "tools.json"
                Store(directory).save(policy.name, {"executor_socket": str(directory / "absent.sock")})
                binary, tool = Path(os.environ["HRNS_OPENCODE_BINARY"]).resolve(), Path(os.environ["HRNS_TEST_BINARY"]).resolve()
                command, config = setup(binary, tool, root, directory, environment,
                                        f"http://127.0.0.1:{gateway.server_address[1]}/v1", policy, "gpt-6-luna", 8)
                config["compaction"] = {"auto": False, "keep": {"tokens": 0}}
                environment["OPENCODE_CONFIG_CONTENT"] = json.dumps(config)
                with private_server(binary, root, environment, directory) as (server, environment):
                    command[2:2] = ["--server", server]
                    turns = Turns(command, binary, root, environment, directory, server, time.monotonic() + 45)
                    self.assertEqual(turns.invoke("Remember MARKER_STAGE_0.", 0, 20)["outcome"], "completed")
                    authorization = "Basic " + base64.b64encode(("opencode:" + environment["OPENCODE_SERVER_PASSWORD"]).encode()).decode()
                    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                    request = urllib.request.Request(server + "/api/session/" + turns.session + "/compact", data=b"{}",
                                                     headers={"Authorization": authorization, "Content-Type": "application/json"})
                    with opener.open(request, timeout=2) as response:
                        response.read(65536)
                    deadline = time.monotonic() + 15
                    while True:
                        request = urllib.request.Request(server + "/api/experimental/session/" + turns.session + "/export?sanitize=true",
                                                         headers={"Authorization": authorization})
                        with opener.open(request, timeout=2) as response:
                            data = json.loads(response.read(2*1024*1024))
                        from baseline_probe import native_compactions
                        if native_compactions(data["data"])["count"]:
                            break
                        self.assertLess(time.monotonic(), deadline, "native compaction did not complete")
                        time.sleep(.05)
                    self.assertEqual(turns.invoke("Apply MARKER_STAGE_1.", 1, 20)["outcome"], "completed")
                    self.assertEqual(len(turns.compactions), 1)
                    self.assertEqual(len(requests), 3)
                    self.assertIn("Retain MARKER_STAGE_0", json.dumps(requests[-1]["input"]))
                    from native_requests import validate_opencode
                    for request in requests:
                        validate_opencode(request, "gpt-6-luna", "low")
                        self.assertEqual(request.get("text"), {"verbosity": "low"})
        finally:
            gateway.shutdown()
            gateway.server_close()
            thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
