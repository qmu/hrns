import contextlib
import json
import os
from pathlib import Path
import subprocess
import sys
import socket
import select
import struct
import tempfile
import time
import unittest

from executor import ExecutorError
from eval.legacy_executor_server import validate_request


class RequestTests(unittest.TestCase):
    def test_model_cannot_choose_workspace_image_or_expand_protocol(self):
        request = {"argv": ["true"], "timeout_secs": 30, "output_limit": 65536}
        validate_request(request)
        for change in [{"root": "/"}, {"image": "other"}, {"workspace_mib": 999}, {"workspace_inodes": 999}, {"timeout_secs": True},
                       {"argv": "sh"}, {"output_limit": -1}, {"argv": ["\x00"]}]:
            with self.subTest(change=change), self.assertRaises(ExecutorError):
                validate_request(request | change)


@unittest.skipUnless(os.environ.get("HRNS_DOCKER_TEST_IMAGE") and os.environ.get("HRNS_TEST_BINARY"),
                     "explicit Docker image and Rust binary required")
class LiveWorkerExecutorTests(unittest.TestCase):
    def test_killed_supervisor_recovers_owned_container_before_accepting_work(self):
        with tempfile.TemporaryDirectory(prefix="hrns-restart-", dir="/tmp") as directory:
            parent = Path(directory)
            root, control = parent / "workspace", parent / "control"
            root.mkdir(mode=0o700)
            control.mkdir(mode=0o700)
            endpoint = control / "exec.sock"
            command = [sys.executable, str(Path(__file__).resolve().parents[1] / "legacy_executor_server.py"),
                       "--socket", str(endpoint), "--root", str(root), "--wall", "30",
                       "--docker", os.environ.get("HRNS_DOCKER_TEST_BINARY", "/usr/local/bin/docker"),
                       "--image", os.environ["HRNS_DOCKER_TEST_IMAGE"]]
            processes = []
            client = socket.socket(socket.AF_UNIX)
            try:
                service = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                processes.append(service)
                deadline = time.monotonic() + 15
                while not endpoint.exists():
                    self.assertIsNone(service.poll())
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(.05)
                client.connect(str(endpoint))
                body = json.dumps({"argv": ["sh", "-c", "echo started > /workspace/started; sleep 120"],
                                   "timeout_secs": 30, "output_limit": 1024}).encode()
                client.sendall(struct.pack("!I", len(body)) + body)
                while not (root / "started").exists():
                    self.assertIsNone(service.poll())
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(.05)
                active = json.loads((control / "active.json").read_text())
                self.assertEqual(active["status"], "pending")
                service.kill()
                service.wait(timeout=5)
                client.close()
                replacement = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
                processes.append(replacement)
                deadline = time.monotonic() + 20
                while json.loads((control / "active.json").read_text())["status"] != "removed":
                    self.assertIsNone(replacement.poll())
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(.05)
                readable, _, _ = select.select([replacement.stdout], [], [], 10)
                self.assertTrue(readable, "restarted executor did not become ready")
                self.assertEqual(replacement.stdout.readline(), b"Executor ready\n")
                # A normal Rust call proves that the stale socket was replaced and
                # the recovered service accepts work only after cleanup.
                config = control / "worker.json"
                config.write_text(json.dumps({"executor_socket": str(endpoint)}))
                process = self.worker(root, config, ["true"])
                stdout, stderr = process.communicate(timeout=40)
                self.assertEqual(process.returncode, 0, (stdout, stderr))
                inspected = subprocess.run([command[command.index("--docker") + 1],
                                            "container", "inspect", active["container"]],
                                           capture_output=True, timeout=5)
                self.assertNotEqual(inspected.returncode, 0)
                self.assertIn(b"No such", inspected.stderr)
            finally:
                client.close()
                for process in processes:
                    if process.poll() is None:
                        process.terminate()
                        process.wait(timeout=20)
                    if process.stdout is not None:
                        process.stdout.close()
                from executor_recovery import recover
                from eval.legacy_executor_server import receipt
                recover(control, command[command.index("--docker") + 1], receipt)

    @contextlib.contextmanager
    def service(self):
        with tempfile.TemporaryDirectory(prefix="hrns-service-", dir="/tmp") as directory:
            parent = Path(directory)
            root, control = parent / "workspace", parent / "control"
            root.mkdir(mode=0o700)
            control.mkdir(mode=0o700)
            socket = control / "exec.sock"
            service = subprocess.Popen([
                sys.executable, str(Path(__file__).resolve().parents[1] / "legacy_executor_server.py"),
                "--socket", str(socket), "--root", str(root), "--wall", "30",
                "--docker", os.environ.get("HRNS_DOCKER_TEST_BINARY", "/usr/local/bin/docker"),
                "--image", os.environ["HRNS_DOCKER_TEST_IMAGE"]],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                deadline = time.monotonic() + 10
                while not socket.exists():
                    self.assertIsNone(service.poll(), "executor server stopped")
                    self.assertLess(time.monotonic(), deadline, "executor server did not start")
                    time.sleep(0.05)
                config = control / "worker.json"
                config.write_text(json.dumps({"executor_socket": str(socket), "command_timeout_secs": 30}))
                yield root, control, config
            finally:
                service.terminate()
                service.wait(timeout=20)

    def worker(self, root, config, argv):
        fixture = root / "fixture.json"
        fixture.write_text(json.dumps([
            {"role": "assistant", "content": None, "tool_calls": [{"id": "exec-one", "type": "function",
             "function": {"name": "exec", "arguments": json.dumps({"argv": argv})}}]},
            {"role": "assistant", "content": "done"},
        ]))
        return subprocess.Popen([
            str(Path(os.environ["HRNS_TEST_BINARY"]).resolve()), "--root", str(root),
            "--config", str(config), "--fixture", str(fixture), "--allow-exec", "-p", "go"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env={"PATH": os.defpath, "HRNS_API_KEY": "worker-only-canary"})

    def test_rust_tool_runs_inside_container(self):
        with self.service() as (root, control, config):
            process = self.worker(root, config, ["sh", "-c",
                'test ! -e /workspace/.hrns/main.json && test -z "$HRNS_API_KEY" && printf EXECUTOR_OK'])
            stdout, stderr = process.communicate(timeout=40)
            self.assertEqual(process.returncode, 0, (stdout, stderr))
            state = json.loads((root / ".hrns/main.json").read_text())
            self.assertIn("EXECUTOR_OK", json.dumps(state))
            result = json.loads((control / "last-result.json").read_text())
            self.assertTrue(result["cleanup_confirmed"])

    def test_killed_worker_disconnect_stops_and_removes_command(self):
        with self.service() as (root, control, config):
            process = self.worker(root, config, ["sh", "-c", "printf started > /workspace/started; sleep 120"])
            try:
                deadline = time.monotonic() + 15
                while not (root / "started").exists():
                    self.assertIsNone(process.poll(), "worker stopped before command started")
                    self.assertLess(time.monotonic(), deadline, "command did not start")
                    time.sleep(0.05)
                process.kill()  # SIGKILL: cleanup cannot depend on Rust's signal handler.
                process.communicate(timeout=5)
                deadline = time.monotonic() + 15
                while not (control / "last-result.json").exists():
                    self.assertLess(time.monotonic(), deadline, "disconnect cleanup not recorded")
                    time.sleep(0.05)
                result = json.loads((control / "last-result.json").read_text())
                self.assertTrue(result["cleanup_confirmed"], result)
                inspected = subprocess.run([
                    os.environ.get("HRNS_DOCKER_TEST_BINARY", "/usr/local/bin/docker"),
                    "container", "inspect", result["container"]], capture_output=True, timeout=5)
                self.assertNotEqual(inspected.returncode, 0)
                self.assertIn(b"No such", inspected.stderr)
            finally:
                if process.poll() is None:
                    process.kill()
                process.communicate(timeout=5)


if __name__ == "__main__":
    unittest.main()
