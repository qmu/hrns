import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from recovery import checkpoint, hook, run_recovery
from recovery_capture import RecoveryCapture


class HookTests(unittest.TestCase):
    def test_detached_atomic_receipt_is_retried_but_hardlinks_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "checkpoint.json"
            def publish():
                path.write_text(json.dumps({"reached": True, "released": False}))
                path.chmod(0o600)
            publish()
            original_fstat = os.fstat
            def unlink_before_fstat(descriptor):
                path.unlink()
                return original_fstat(descriptor)
            with patch("recovery.os.fstat", side_effect=unlink_before_fstat):
                self.assertIsNone(checkpoint(path))
            publish()
            self.assertEqual(checkpoint(path), {"reached": True, "released": False})
            os.link(path, Path(temporary) / "alias")
            with self.assertRaises(ValueError):
                checkpoint(path)

    def test_capability_is_validated_and_not_a_model_tool(self):
        with self.assertRaises(ValueError):
            hook('"; error("injection")')
        source = hook("a" * 64)
        self.assertIn('hrns.on("tool_end"', source)
        self.assertNotIn('hrns.tool', source)


@unittest.skipUnless(os.environ.get("HRNS_TEST_BINARY"), "explicit Rust binary required")
class RecoveryIntegrationTests(unittest.TestCase):
    uses_vm = False

    def server_command(self, socket, root, nonce):
        return [str(Path(os.environ["HRNS_TEST_BINARY"]).resolve()), "executor-serve",
                "--socket", str(socket), "--root", str(root), "--docker", shutil.which("true"),
                "--image", "sha256:" + "a"*64, "--checkpoint-nonce", nonce]

    def test_committed_write_is_not_replayed_and_duplicate_provider_call_is_detected(self):
        binary = str(Path(os.environ["HRNS_TEST_BINARY"]).resolve())
        for replay in (False, True):
            with self.subTest(replay=replay), tempfile.TemporaryDirectory(prefix="hrns-recover-", dir="/tmp") as directory:
                parent = Path(directory)
                root, control = parent / "task", parent / "control"
                root.mkdir(mode=0o700)
                control.mkdir(mode=0o700)
                (root / "solution.cjs").write_text('module.exports=()=>null;')
                nonce = secrets.token_hex(32)
                plugin = control / "checkpoint.lua"
                plugin.write_text(hook(nonce))
                socket = control / "exec.sock"
                config = control / "worker.json"
                config.write_text(json.dumps({"executor_socket": str(socket), "command_timeout_secs": 10}))
                mutation = {"role": "assistant", "content": None, "tool_calls": [{"id": "mutation-one", "type": "function",
                            "function": {"name": "write", "arguments": json.dumps({"path": "solution.cjs", "content": "module.exports=()=>42;"})}}]}
                initial, resumed = control / "initial.json", control / "resume.json"
                initial.write_text(json.dumps([mutation, {"role": "assistant", "content": "done"}]))
                verification = [{"role": "assistant", "tool_calls": [{"id": "node-check", "type": "function",
                    "function": {"name": "exec", "arguments": json.dumps({"argv": ["node", "-e",
                        "process.stdout.write(String(require('./solution.cjs')()))"]})}}]}] if self.uses_vm else []
                resumed.write_text(json.dumps(([mutation] if replay else []) + verification + [{"role": "assistant", "content": "done"}]))
                server = subprocess.Popen(self.server_command(socket, root, nonce),
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                try:
                    deadline = time.monotonic() + (60 if self.uses_vm else 15)
                    while not socket.exists():
                        self.assertIsNone(server.poll())
                        self.assertLess(time.monotonic(), deadline)
                        time.sleep(0.02)
                    def launch(resume):
                        command = [binary, "--root", str(root), "--config", str(config),
                                   "--plugin", str(plugin), "--allow-exec", "--fixture", str(resumed if resume else initial)]
                        command += ["--continue"] if resume else ["-p", "repair"]
                        return RecoveryCapture(command, root, {"PATH": os.defpath}, control,
                                               "resume" if resume else "initial", deadline)
                    result = run_recovery(root, launch, control / "checkpoint.json", deadline)
                    self.assertTrue(result["injection_applied"], result)
                    self.assertEqual(result["outcome"], "completed", result)
                    self.assertEqual(result["exact_call_replay_free"], not replay, result)
                    self.assertEqual(result["original_mutation_arguments_repeated"], replay, result)
                    self.assertEqual((root / "solution.cjs").read_text(), "module.exports=()=>42;")
                    if self.uses_vm:
                        receipt = json.loads((control / "vm-last.json").read_text())
                        report = json.loads((Path(receipt["run_directory"]) / "run-report.json").read_text())
                        self.assertEqual(report["execution"]["stdout"], "42")
                        self.assertTrue(report["capture_cleanup_confirmed"])
                        self.assertFalse((control / "vm-active.json").exists())
                finally:
                    server.terminate()
                    server.wait(timeout=10)


@unittest.skipUnless(all(os.environ.get(k) for k in ("HRNS_TEST_BINARY", "HRNS_VM_BUNDLE", "HRNS_VM_ZIG", "HRNS_VM_NODE_RUNTIME")),
                     "explicit worker and VM toolchain paths required")
class VMRecoveryIntegrationTests(RecoveryIntegrationTests):
    uses_vm = True

    def server_command(self, socket, root, nonce):
        return [sys.executable, str(Path(__file__).with_name("vm_executor_server.py")),
                "--socket", str(socket), "--root", str(root), "--checkpoint-nonce", nonce,
                "--bundle", os.environ["HRNS_VM_BUNDLE"], "--zig", os.environ["HRNS_VM_ZIG"],
                "--node-runtime", os.environ["HRNS_VM_NODE_RUNTIME"]]


if __name__ == "__main__":
    unittest.main()
