"""Development runner backend and cleanup gates; no credentials/Docker/model."""
import argparse
from itertools import product
import json
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

from baseline_probe import CaptureCleanupError, CaptureLimitExceeded
from run_hrns import broker_command, main, stop, worker_boundary_observed


class HrnsRunnerTests(unittest.TestCase):
    def test_boundary_observation_does_not_require_a_successful_final_answer(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            self.assertFalse(worker_boundary_observed(root))
            state = root / '.hrns'; state.mkdir(mode=0o700)
            journal = state / 'main.jsonl'
            journal.write_text('{"type":"run_start"}\n{"type":"turn_start"}\n')
            journal.chmod(0o600)
            self.assertTrue(worker_boundary_observed(root))
            journal.write_text('{"type":"done"}\n')
            self.assertFalse(worker_boundary_observed(root))
            journal.write_text('{"type":"run_start"}')
            self.assertFalse(worker_boundary_observed(root))

    def test_backend_policy_is_validated_before_materializing_or_launching(self):
        base = ['run_hrns', '--binary', '/unused/worker', '--model', 'fixture', '--native-controller', '/unused/controller']
        cases = [(['--task', 'interval-union'], []),
                 (['--task', 'interval-union', '--executor-backend', 'arm64-vm'], []),
                 (['--task', 'chunk-replay', '--executor-backend', 'arm64-vm'],
                  ['--vm-bundle', '/bundle', '--vm-zig', '/zig', '--vm-node-runtime', '/node', '--image', 'forbidden'])]
        for options, paths in cases:
            with self.subTest(options=options), patch.object(sys, 'argv', base + options + paths), \
                    patch('sys.stderr', new_callable=io.StringIO), patch('run_hrns.materialize') as materialize, \
                    patch('run_hrns.subprocess.Popen') as launch:
                with self.assertRaises(SystemExit) as error:
                    main()
                self.assertEqual(error.exception.code, 2)
                materialize.assert_not_called()
                launch.assert_not_called()

    def test_native_broker_keeps_fixed_policy_and_external_auth(self):
        args = argparse.Namespace(native_controller=Path('/trusted/hrns-control'),model='fixture-model',
            max_requests=7,max_tokens=9000,text_verbosity='low',auth_dir=Path('/private/auth'))
        command=broker_command(args,Path('/private/inference'),Path('/trusted/control'))
        self.assertEqual(command[:2],['/trusted/hrns-control','serve'])
        for flag,value in [('--model','fixture-model'),('--effort','low'),('--max-requests','7'),
            ('--max-tokens','9000'),('--auth-dir','/private/auth'),('--run-dir','/private/inference'),('--verbosity','low')]:
            self.assertEqual(command[command.index(flag)+1],value)
        self.assertNotIn(sys.executable,command)
        args.native_controller=None
        with self.assertRaises(ValueError):
            broker_command(args,Path('/private/inference'),Path('/trusted/control'))

    def test_missing_native_controller_fails_before_any_launch(self):
        with patch.object(sys,'argv',['run_hrns','--task','interval-union','--binary','/unused/worker','--model','fixture','--image','unused']), \
             patch('sys.stderr',new_callable=io.StringIO),patch('run_hrns.subprocess.Popen') as launch:
            with self.assertRaises(SystemExit) as error:main()
            self.assertEqual(error.exception.code,2)
            launch.assert_not_called()

    def test_capture_failure_blocks_grading_and_records_native_identity(self):
        for error, task in product((CaptureCleanupError("fixture"), CaptureLimitExceeded("fixture")),
                                   ("interval-union", "chunk-replay")):
            with self.subTest(error=type(error).__name__, task=task), tempfile.TemporaryDirectory(prefix="hrns-runner-", dir="/tmp") as temporary:
                parent = Path(temporary).resolve()
                directory = parent / "run"
                directory.mkdir(mode=0o700)
                worker, controller = parent / "worker", parent / "controller"
                worker.write_bytes(b"fixture worker")
                controller.write_bytes(b"fixture native controller")
                argv = ["run_hrns", "--task", task, "--binary", str(worker),
                        "--native-controller", str(controller), "--model", "fixture", "--image", "sha256:" + "a" * 64,
                        "--executor-backend", "docker-external"]
                with patch.object(sys, "argv", argv), patch("run_hrns.tempfile.mkdtemp", return_value=str(directory)), \
                     patch("run_hrns.subprocess.Popen") as launch, patch("run_hrns.ready"), \
                     patch("run_hrns.stop", return_value=True), patch("run_hrns.capture", side_effect=error) as capture, \
                     patch("run_hrns.run_recovery", side_effect=error), \
                     patch("run_hrns.grade") as grade, patch("builtins.print"):
                    self.assertEqual(main(), 1)
                    grade.assert_not_called()
                report = json.loads((directory / "run-report.json").read_text())
                self.assertFalse(report["passed"])
                self.assertNotIn("grading", report)
                self.assertEqual(report["inference_controller"], "native")
                self.assertEqual(len(report["controller_binary_digest"]), 64)
                self.assertEqual(report["capture_cleanup_confirmed"], not isinstance(error, CaptureCleanupError))
                self.assertEqual(launch.call_args_list[0].args[0][:2], [str(controller), "serve"])
                if task == "interval-union":
                    self.assertEqual(capture.call_args.args[2], {key: value for key, value in capture.call_args.args[2].items()
                                                              if key in ("PATH", "LANG", "LC_ALL")})
                config = json.loads((directory / "worker.json").read_text())
                self.assertNotIn("auth_dir", config)
                self.assertNotIn("native_controller", config)

    def test_native_docker_runner_selects_rust_service_and_records_its_profile(self):
        with tempfile.TemporaryDirectory(prefix="hrns-runner-native-", dir="/tmp") as temporary:
            parent = Path(temporary).resolve()
            directory = parent / "run"
            directory.mkdir(mode=0o700)
            worker, controller, executor, docker = (parent / name for name in ("worker", "controller", "executor", "docker"))
            for path in (worker, controller, executor, docker):
                path.write_bytes(b"fixture")
            argv = ["run_hrns", "--task", "interval-union", "--binary", str(worker),
                    "--native-controller", str(controller), "--native-executor", str(executor),
                    "--docker", str(docker), "--model", "fixture", "--image", "sha256:" + "a" * 64]
            with patch.object(sys, "argv", argv), patch("run_hrns.tempfile.mkdtemp", return_value=str(directory)), \
                 patch("run_hrns.subprocess.Popen") as launch, patch("run_hrns.ready"), \
                 patch("run_hrns.stop", return_value=True), \
                 patch("run_hrns.capture", side_effect=CaptureCleanupError("fixture")), patch("builtins.print"):
                self.assertEqual(main(), 1)
            command = launch.call_args_list[1].args[0]
            self.assertEqual(command[:2], [str(executor), "executor-serve"])
            self.assertNotIn(sys.executable, command)
            report = json.loads((directory / "run-report.json").read_text())
            self.assertEqual(report["executor_implementation"], "native")
            self.assertEqual(report["executor_resource_profile"], "native_docker_128m_v1")
            self.assertEqual(command[-2:], ["--memory-mib", "128"])
            self.assertEqual(len(report["native_executor_binary_digest"]), 64)

    def test_native_recovery_runner_passes_one_shot_checkpoint_to_rust_service(self):
        with tempfile.TemporaryDirectory(prefix="hrns-runner-checkpoint-", dir="/tmp") as temporary:
            parent = Path(temporary).resolve(); directory = parent / "run"; directory.mkdir(mode=0o700)
            worker, controller, executor, docker = (parent / name for name in ("worker", "controller", "executor", "docker"))
            for path in (worker, controller, executor, docker): path.write_bytes(b"fixture")
            argv = ["run_hrns", "--task", "transfer-replay", "--binary", str(worker),
                    "--native-controller", str(controller), "--native-executor", str(executor),
                    "--docker", str(docker), "--model", "fixture", "--image", "sha256:" + "a" * 64]
            with patch.object(sys, "argv", argv), patch("run_hrns.tempfile.mkdtemp", return_value=str(directory)), \
                 patch("run_hrns.subprocess.Popen") as launch, patch("run_hrns.ready"), \
                 patch("run_hrns.stop", return_value=True), \
                 patch("run_hrns.run_recovery", side_effect=CaptureCleanupError("fixture")), patch("builtins.print"):
                self.assertEqual(main(), 1)
            command = launch.call_args_list[1].args[0]
            self.assertEqual(command[:2], [str(executor), "executor-serve"])
            nonce = command[command.index("--checkpoint-nonce") + 1]
            self.assertEqual(len(nonce), 64)
            self.assertEqual(len(bytes.fromhex(nonce)), 32)
            self.assertIn(nonce, (directory / "recovery.lua").read_text())

    def test_controller_kill_wait_is_bounded_and_does_not_claim_clean_exit(self):
        process = Mock()
        process.poll.return_value = None
        process.wait.side_effect = subprocess.TimeoutExpired("fixture", 3)
        self.assertFalse(stop(process))
        self.assertEqual(process.wait.call_args_list[-1].kwargs, {"timeout": 3})
        process.kill.assert_called_once()


if __name__ == "__main__":
    unittest.main()
