"""Native crash-boundary fixture; synthetic provider, no OAuth or Docker."""
from contextlib import ExitStack, contextmanager
import subprocess
import sys
import json
import os
from pathlib import Path
import secrets
import tempfile
import threading
import time
import unittest

from gateway_probe import environment_for
from auth import Store
from http_gateway import GatewayServer
from recovery_barrier import RecoveryBarrier
from native_requests import validate_opencode
from opencode_server import private_server
from macos_client_sandbox import OpenCodeSandbox
from opencode_turns import Turns
from opencode_recovery import run as run_recovery
from run_opencode import setup
from test_opencode_turns_native import response_events


def mutation_events(node=False, *, listing_index=None):
    item = {"id": "fc_recovery_fixture", "type": "function_call", "call_id": "call_recovery_fixture",
            "name": "hrns_eval_write", "arguments": json.dumps({"path": "solution.cjs", "content": "module.exports=()=>42;"}),
            "status": "completed"}
    if node:
        item.update(id="fc_node_fixture", call_id="call_node_fixture", name="hrns_eval_exec",
                    arguments=json.dumps({"argv": ["node", "-e",
                        "process.stdout.write(String(require('./solution.cjs')()))"]}))
    if listing_index is not None:
        item.update(id=f"fc_listing_{listing_index}", call_id=f"call_listing_{listing_index}",
                    name="hrns_eval_list", arguments="{}")
    response = {"id": f"resp_listing_{listing_index}" if listing_index is not None else "resp_node_fixture" if node else "resp_mutation_fixture", "object": "response", "created_at": int(time.time()),
                "model": "gpt-6-luna", "status": "completed", "output": [item],
                "usage": {"input_tokens": 30, "output_tokens": 5, "total_tokens": 35}}
    events = [{"type": "response.created", "response": response | {"status": "in_progress", "output": []}},
              {"type": "response.output_item.added", "output_index": 0,
               "item": item | {"arguments": "", "status": "in_progress"}},
              {"type": "response.function_call_arguments.delta", "item_id": item["id"], "output_index": 0,
               "delta": item["arguments"]},
              {"type": "response.function_call_arguments.done", "item_id": item["id"], "output_index": 0,
               "arguments": item["arguments"]},
              {"type": "response.output_item.done", "output_index": 0, "item": item},
              {"type": "response.completed", "response": response}]
    return (b"event: " + event["type"].encode() + b"\ndata: " + json.dumps(event).encode() + b"\n\n" for event in events)


@unittest.skipUnless(os.environ.get("HRNS_OPENCODE_BINARY") and os.environ.get("HRNS_TEST_BINARY"),
                     "explicit native binaries required; synthetic local provider only")
class NativeRecoveryTests(unittest.TestCase):
    uses_vm = False
    uses_boundary = False

    def test_committed_mutation_survives_server_sigkill_and_session_continuation(self):
        requests, processes, errors = [], [], []
        barrier = None
        def processor(body):
            requests.append(body)
            if len(requests) == 1:
                return 200, mutation_events(), "text/event-stream"
            if self.uses_vm and len(requests) == 2:
                return 200, mutation_events(node=True), "text/event-stream"
            return 200, response_events(len(requests)), "text/event-stream"
        capability = secrets.token_hex(32)
        def dispatch(body):
            if barrier is None:
                raise ValueError("fixture barrier not initialized")
            return barrier(body)
        gateway = GatewayServer(dispatch, capability)
        thread = threading.Thread(target=gateway.serve_forever, kwargs={"poll_interval": .01}, daemon=True)
        thread.start()
        worker = None
        try:
            with tempfile.TemporaryDirectory(prefix="hrns-native-recovery-", dir="/tmp") as temporary, ExitStack() as stack:
                directory = Path(temporary).resolve()
                barrier_store = Store(directory / "barrier")
                barrier = RecoveryBarrier(processor,
                    lambda body: validate_opencode(body, "gpt-6-luna", "low"), barrier_store, 30)
                stack.callback(barrier_store.save, "recovery-release.json", {"action": "discard"})
                root, client = directory / "workspace", directory / "client"
                root.mkdir(mode=0o700)
                client.mkdir(mode=0o700)
                (root / "solution.cjs").write_text("module.exports=()=>null;")
                environment = environment_for(client, capability)
                if self.uses_boundary:
                    temp = client / "tmp"
                    temp.mkdir(mode=0o700)
                    environment.update(TMPDIR=str(temp), PYTHONDONTWRITEBYTECODE="1")
                policy = directory / "tools.json"
                endpoint = directory / "executor" / "exec.sock"
                endpoint.parent.mkdir(mode=0o700)
                Store(directory).save(policy.name, {"executor_socket": str(endpoint), "command_timeout_secs": 10})
                if self.uses_vm:
                    from run_hrns import ready
                    log = stack.enter_context((endpoint.parent / "server.log").open("wb"))
                    execution = subprocess.Popen([sys.executable, str(Path(__file__).with_name("vm_executor_server.py")),
                        "--root", str(root), "--socket", str(endpoint), "--bundle", os.environ["HRNS_VM_BUNDLE"],
                        "--zig", os.environ["HRNS_VM_ZIG"], "--node-runtime", os.environ["HRNS_VM_NODE_RUNTIME"]],
                        stdout=log, stderr=log)
                    def cleanup():
                        execution.terminate()
                        execution.wait(timeout=10)
                        self.assertEqual(execution.returncode, 0)
                        self.assertFalse(endpoint.exists())
                    stack.callback(cleanup)
                    ready(execution, endpoint)
                binary, tool = Path(os.environ["HRNS_OPENCODE_BINARY"]).resolve(), Path(os.environ["HRNS_TEST_BINARY"]).resolve()
                @contextmanager
                def lifetime(label):
                    output = directory / label
                    output.mkdir(mode=0o700)
                    local_env = dict(environment)
                    command, _ = setup(binary, tool, root, output, local_env,
                        f"http://127.0.0.1:{gateway.server_address[1]}/v1", policy, "gpt-6-luna", 8,
                        tool_plugin=Path(__file__).with_name("fixtures") / "readonly_vm.lua" if self.uses_vm else None)
                    boundary = OpenCodeSandbox(binary, tool, root, client, output, policy,
                        endpoint, gateway.server_port) if self.uses_boundary else None
                    owned = []
                    with private_server(binary, root, local_env, output, process_started=owned.append, **(
                            {"command_wrapper": boundary.server_command} if boundary else {})) as (url, child_env):
                        command[2:2] = ["--server", url]
                        turns = Turns(command, binary, root, child_env, output, url, time.monotonic() + 40, **(
                            {"command_wrapper": boundary.wrap} if boundary else {}))
                        yield turns, url, child_env, owned[0]
                result, turns = run_recovery(root, lifetime, barrier_store, time.monotonic() + 40)
                self.assertTrue(result["injection_applied"], result)
                self.assertEqual(result["outcome"], "completed", result)
                self.assertTrue(result["capture_cleanup_confirmed"], result)
                self.assertTrue(result["exact_call_replay_free"], result)
                self.assertIs(result.get("original_mutation_arguments_repeated"), False, result)
                self.assertEqual((root / "solution.cjs").read_text(), "module.exports=()=>42;")
                self.assertEqual(len(requests), 3 if self.uses_vm else 2)
                self.assertEqual(barrier_store.load("recovery-barrier.json")["status"], "discarded")
                history = requests[-1]["input"]
                self.assertEqual(sum(item.get("type") == "function_call_output" and
                    item.get("call_id") == "call_recovery_fixture" for item in history), 1)
                if self.uses_vm:
                    receipt = json.loads((endpoint.parent / "vm-last.json").read_text())
                    vm = json.loads((Path(receipt["run_directory"]) / "run-report.json").read_text())
                    self.assertEqual(vm["execution"]["stdout"], "42")
                    self.assertTrue(vm["capture_cleanup_confirmed"])
                    self.assertFalse((endpoint.parent / "vm-active.json").exists())
                audited_calls = 0
                for label in ("initial", "resume"):
                    for line in (directory / label / "mcp-audit.jsonl").read_text().splitlines():
                        event = json.loads(line)
                        audited_calls += event.get("event") == "request" and event.get("method") == "tools/call"
                self.assertEqual(audited_calls, 2 if self.uses_vm else 1)

        finally:
            if worker:
                worker.join(timeout=5)
            gateway.shutdown()
            gateway.server_close()
            thread.join(timeout=3)


@unittest.skipUnless(all(os.environ.get(k) for k in ("HRNS_OPENCODE_BINARY", "HRNS_TEST_BINARY",
                     "HRNS_VM_BUNDLE", "HRNS_VM_ZIG", "HRNS_VM_NODE_RUNTIME")), "explicit native and VM paths required")
class NativeVMRecoveryTests(NativeRecoveryTests):
    uses_vm = True


@unittest.skipUnless(sys.platform == "darwin" and all(os.environ.get(k) for k in
                     ("HRNS_OPENCODE_BINARY", "HRNS_TEST_BINARY", "HRNS_VM_BUNDLE", "HRNS_VM_ZIG", "HRNS_VM_NODE_RUNTIME")),
                     "explicit macOS native and VM paths required")
class NativeSandboxVMRecoveryTests(NativeVMRecoveryTests):
    uses_boundary = True


if __name__ == "__main__":
    unittest.main()
