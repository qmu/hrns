import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from executor import ExecutorError
from executor_recovery import recover
from eval.legacy_executor_server import receipt


class RecoveryTests(unittest.TestCase):
    def record(self, parent):
        record = {"container": "hrns-exec-" + "a" * 32,
                  "owner": "b" * 64, "status": "pending"}
        receipt(parent, "active.json", record)
        return record

    def test_only_exact_recorded_and_owned_container_is_removed(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory)
            record = self.record(parent)
            responses = [subprocess.CompletedProcess([], 0, (record["owner"] + "\n").encode()),
                         subprocess.CompletedProcess([], 0)]
            with patch("executor_recovery.subprocess.run", side_effect=responses) as run:
                recover(parent, "/docker", receipt)
            self.assertEqual(run.call_args_list[1].args[0],
                             ["/docker", "rm", "--force", record["container"]])
            self.assertEqual(json.loads((parent / "active.json").read_text())["status"], "removed")
            with patch("executor_recovery.subprocess.run") as run:
                recover(parent, "/docker", receipt)
                run.assert_not_called()

    def test_absence_wrong_owner_or_daemon_failure_never_removes_or_clears(self):
        for response in [subprocess.CompletedProcess([], 1, b""),
                         subprocess.CompletedProcess([], 0, b"other\n"),
                         subprocess.TimeoutExpired([], 10)]:
            with self.subTest(response=response), tempfile.TemporaryDirectory() as directory:
                parent = Path(directory)
                record = self.record(parent)
                kwargs = {"side_effect": response} if isinstance(response, Exception) else {"return_value": response}
                with patch("executor_recovery.subprocess.run", **kwargs) as run:
                    with self.assertRaises(ExecutorError):
                        recover(parent, "/docker", receipt)
                    self.assertEqual(run.call_count, 1)
                self.assertEqual(json.loads((parent / "active.json").read_text()), record)

    def test_unsafe_or_legacy_receipts_fail_without_docker_access(self):
        for kind in ["legacy", "symlink", "hardlink", "public"]:
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as directory:
                parent = Path(directory)
                self.record(parent)
                path = parent / "active.json"
                if kind == "legacy":
                    receipt(parent, "active.json", {"container": "hrns-exec-" + "a" * 32})
                elif kind == "symlink":
                    path.rename(parent / "other")
                    path.symlink_to(parent / "other")
                elif kind == "hardlink":
                    os.link(path, parent / "other")
                else:
                    path.chmod(0o644)
                with patch("executor_recovery.subprocess.run") as run:
                    with self.assertRaises((ExecutorError, OSError)):
                        recover(parent, "/docker", receipt)
                    run.assert_not_called()

    def test_removal_failure_keeps_pending_record_for_next_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory)
            record = self.record(parent)
            responses = [subprocess.CompletedProcess([], 0, (record["owner"] + "\n").encode()),
                         subprocess.CompletedProcess([], 1)]
            with patch("executor_recovery.subprocess.run", side_effect=responses):
                with self.assertRaises(ExecutorError):
                    recover(parent, "/docker", receipt)
            self.assertEqual(json.loads((parent / "active.json").read_text()), record)


if __name__ == "__main__":
    unittest.main()
