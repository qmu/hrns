import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch, MagicMock

from baseline_probe import capture, CaptureLimitExceeded, CaptureCleanupError, reap_group


class CaptureTests(unittest.TestCase):
    def test_process_observer_failure_still_reaps_the_owned_client(self):
        observed=[]
        def fail(process):
            observed.append(process)
            raise RuntimeError('controlled observer failure')
        with self.assertRaisesRegex(RuntimeError,'controlled observer failure'):
            capture([sys.executable,'-c','import time;time.sleep(20)'],Path.cwd(),
                    {'PATH':os.defpath},3,process_started=fail)
        self.assertEqual(len(observed),1)
        self.assertIsNotNone(observed[0].poll())
        self.assertTrue(observed[0].stdout.closed and observed[0].stderr.closed)

    def test_group_signal_denial_does_not_skip_reaping_owned_leader(self):
        process = MagicMock()
        process.wait.return_value = -9
        with patch('baseline_probe.signal_group', side_effect=[CaptureCleanupError('transient'), None]) as send:
            self.assertEqual(reap_group(process), -9)
        process.kill.assert_called_once()
        process.wait.assert_called_once_with(timeout=3)
        self.assertEqual(send.call_count, 2)

    def test_prompt_stdin_is_bounded_and_does_not_deadlock_with_early_output(self):
        prompt = b"p" * (24 * 1024)
        source = ("import sys;sys.stdout.buffer.write(b'x'*131072);sys.stdout.flush();"
                  "data=sys.stdin.buffer.read();sys.stdout.buffer.write(b'|'+data)")
        result = capture([sys.executable, "-c", source], Path.cwd(), {"PATH": os.defpath}, 3,
                         output_limit=256*1024, input_data=prompt)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, b"x"*131072 + b"|" + prompt)
        with self.assertRaises(ValueError):
            capture(["/must-not-start"], Path.cwd(), {}, 3, input_data=prompt + b"x")

    def test_persistent_signal_denial_is_not_cleanup_and_pipes_still_close(self):
        process = MagicMock()
        with patch("baseline_probe.subprocess.Popen", return_value=process), patch(
                "baseline_probe.collect", return_value=({"stdout": b"", "stderr": b""}, False, True)), patch(
                "baseline_probe.os.killpg", side_effect=PermissionError):
            with self.assertRaises(CaptureCleanupError):
                capture(["/trusted/client"], Path.cwd(), {}, .1)
        process.stdout.close.assert_called_once()
        process.stderr.close.assert_called_once()

    def test_complete_stdout_stderr_and_exit_code_are_preserved(self):
        result = capture([sys.executable, "-c", "import sys; print('out'); print('err',file=sys.stderr);sys.exit(7)"],
                         Path.cwd(), {"PATH": os.defpath}, 3, output_limit=1024)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (7, b"out\n", b"err\n"))

    def test_each_output_channel_is_bounded_and_overflow_never_returns_success(self):
        for channel in ("stdout", "stderr"):
            source = f"import sys; sys.{channel}.buffer.write(b'x'*1048576); sys.{channel}.flush()"
            started = time.monotonic()
            with self.subTest(channel=channel), self.assertRaises(CaptureLimitExceeded) as error:
                capture([sys.executable, "-c", source], Path.cwd(), {"PATH": os.defpath}, 10, output_limit=4096)
            self.assertLess(time.monotonic() - started, 5)
            self.assertEqual(str(error.exception), "native client output limit exceeded")

    def test_exact_limit_is_not_truncation(self):
        result = capture([sys.executable, "-c", "import sys;sys.stdout.buffer.write(b'x'*4096)"],
                         Path.cwd(), {"PATH": os.defpath}, 3, output_limit=4096)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(len(result.stdout), 4096)

    def test_timeout_stops_same_group_child_even_when_leader_has_exited(self):
        with tempfile.TemporaryDirectory(prefix="hrns-capture-", dir="/tmp") as directory:
            marker = Path(directory) / "child-survived"
            child = ("import time;from pathlib import Path;time.sleep(1.5);Path("
                     + repr(str(marker)) + ").write_text('unexpected')")
            parent = "import subprocess,sys; subprocess.Popen([sys.executable,'-c'," + repr(child) + "])"
            with self.assertRaises(subprocess.TimeoutExpired):
                capture([sys.executable, "-c", parent], Path.cwd(), {"PATH": os.defpath}, .2)
            # Waiting via a bounded subprocess also catches orphaned pipe behavior;
            # the child would produce the marker by this point if it escaped.
            subprocess.run([sys.executable, "-c", "import time;time.sleep(1.6)"], timeout=3, check=True)
            self.assertFalse(marker.exists())

    def test_nonfinite_boolean_and_invalid_limits_are_rejected_before_spawn(self):
        for timeout in (float("nan"), float("inf"), -1, True, 3601):
            with self.subTest(timeout=timeout), self.assertRaises(ValueError):
                capture(["/must-not-start"], Path.cwd(), {}, timeout)


if __name__ == "__main__":
    unittest.main()
