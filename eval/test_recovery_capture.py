"""Actual subprocess/pipe bounds, with no model, credentials or Docker."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from baseline_probe import CaptureLimitExceeded
from recovery_capture import RecoveryCapture


class RecoveryCaptureTests(unittest.TestCase):
    def launch(self, directory, script, *, limit=1024, wall=3):
        capture = RecoveryCapture([sys.executable, "-c", script], directory, {"PATH": os.defpath},
                                  directory, "initial", time.monotonic() + wall, limit=limit)
        def cleanup():
            if not capture.done.is_set():
                capture.kill()
                try:
                    capture.wait(timeout=4)
                except subprocess.SubprocessError:
                    pass
        self.addCleanup(cleanup)
        return capture

    def test_complete_output_is_private_and_never_replaces_existing_capture(self):
        with tempfile.TemporaryDirectory(prefix="hrns-capture-") as temporary:
            directory = Path(temporary)
            capture = self.launch(directory, "import sys; print('public'); print('diagnostic',file=sys.stderr)")
            self.assertEqual(capture.wait(timeout=5), 0)
            self.assertEqual((directory / "initial.stdout").read_bytes(), b"public\n")
            self.assertEqual((directory / "initial.stderr").read_bytes(), b"diagnostic\n")
            self.assertEqual((directory / "initial.stdout").stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                self.launch(directory, "raise SystemExit(99)")
            self.assertEqual((directory / "initial.stdout").read_bytes(), b"public\n")

    def test_budget_stop_is_not_classified_as_an_unexplained_crash(self):
        for message, expected in (("hrns: runtime error: broker run budget exhausted", "budget_exhausted"),
                                  ("ordinary tool output says broker run budget exhausted", "crash")):
            with tempfile.TemporaryDirectory() as temporary:
                capture = self.launch(Path(temporary),
                    "import sys; print(" + repr(message) + ",file=sys.stderr); raise SystemExit(1)")
                self.assertEqual(capture.wait(timeout=5), 1)
                self.assertEqual(capture.terminal_outcome, expected)

    def test_flood_is_killed_and_stored_stream_never_exceeds_bound(self):
        for channel in (1, 2):
            with self.subTest(channel=channel), tempfile.TemporaryDirectory(prefix="hrns-capture-") as temporary:
                directory = Path(temporary)
                capture = self.launch(directory, f"import os;\nwhile True: os.write({channel},b'x'*65536)")
                with self.assertRaises(CaptureLimitExceeded):
                    capture.wait(timeout=5)
                self.assertIsNotNone(capture.process.poll())
                self.assertTrue(capture.done.is_set())
                for label in ("stdout", "stderr"):
                    self.assertLessEqual((directory / f"initial.{label}").stat().st_size, 1024)

    def test_timeout_and_expected_injection_kill_finish_with_bounded_waits(self):
        with tempfile.TemporaryDirectory(prefix="hrns-capture-") as temporary:
            capture = self.launch(Path(temporary), "import time; time.sleep(30)", wall=0.15)
            with self.assertRaises(subprocess.TimeoutExpired):
                capture.wait(timeout=5)
            self.assertIsNotNone(capture.process.poll())
        with tempfile.TemporaryDirectory(prefix="hrns-capture-") as temporary:
            capture = self.launch(Path(temporary), "import time; time.sleep(30)")
            with self.assertRaises(ValueError):
                capture.wait()
            capture.kill()
            self.assertLess(capture.wait(timeout=4), 0)

    def test_child_retaining_pipes_after_leader_exit_is_bounded(self):
        with tempfile.TemporaryDirectory(prefix="hrns-capture-") as temporary:
            script = "import os,time;\nif os.fork()==0: time.sleep(30)"
            capture = self.launch(Path(temporary), script, wall=0.2)
            with self.assertRaises(subprocess.TimeoutExpired):
                capture.wait(timeout=5)
            self.assertTrue(capture.done.is_set())
            self.assertIsNotNone(capture.process.poll())

    def test_collector_start_failure_reaps_already_started_worker(self):
        with tempfile.TemporaryDirectory(prefix="hrns-capture-") as temporary:
            original = subprocess.Popen
            spawned = []
            def launch(*args, **kwargs):
                process = original(*args, **kwargs)
                spawned.append(process)
                return process
            with patch("recovery_capture.subprocess.Popen", side_effect=launch), \
                 patch("recovery_capture.threading.Thread.start", side_effect=RuntimeError("fixture resource limit")):
                with self.assertRaises(RuntimeError):
                    self.launch(Path(temporary), "import time; time.sleep(30)")
            self.assertEqual(len(spawned), 1)
            self.assertIsNotNone(spawned[0].poll())
            self.assertTrue(spawned[0].stdout.closed)
            self.assertTrue(spawned[0].stderr.closed)


if __name__ == "__main__":
    unittest.main()
