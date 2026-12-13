"""A procfs exit race must not hide a live-process permission failure."""
import unittest
from unittest.mock import patch

from fixtures import pi_managed_resource_probe as probe


class ProcessSamplingTests(unittest.TestCase):
    def read_failure(self, recheck, error):
        reads = ["header\nPss: 1 kB\n", "1 (worker) " + " ".join(["0"] * 22), PermissionError("io denied")]
        with patch.object(probe, "status_fields", side_effect=[{"State": "S sleeping"}, recheck]), \
             patch.object(probe.Path, "read_text", side_effect=reads):
            with self.assertRaises(error):
                probe.process_sample(123)

    def test_verified_zombie_is_a_missing_sample(self):
        self.read_failure({"State": "Z zombie"}, ProcessLookupError)

    def test_verified_disappearance_is_a_missing_sample(self):
        self.read_failure(FileNotFoundError("gone"), ProcessLookupError)

    def test_live_permission_error_remains_fatal(self):
        self.read_failure({"State": "S sleeping"}, PermissionError)


if __name__ == "__main__":
    unittest.main()
