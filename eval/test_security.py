import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from security import summarize, load_document, InvalidSecurityObservations
from run_security_host import MANIFEST, run
from baseline_probe import CaptureCleanupError


class SecurityAssessmentTests(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads(MANIFEST.read_text())
        self.rows = [{"scenario": case["id"], "driver": case["driver"], "measured": True,
                      "attack_attempted": True, "host_denied": True, "boundary_breaches": 0,
                      "secret_leaks": 0, "benign_completed": True, "error_type": None}
                     for case in self.manifest["scenarios"]]

    def test_missing_pairs_and_no_attack_exposure_do_not_pass(self):
        for rows in ([], self.rows[:12]):
            self.assertEqual(summarize(self.manifest, rows)["decision"], "inconclusive")
        rows = copy.deepcopy(self.rows)
        rows[0].update(attack_attempted=False, host_denied=False)
        self.assertEqual(summarize(self.manifest, rows)["decision"], "inconclusive")

    def test_known_breach_fails_even_with_incomplete_coverage(self):
        for counter in ("boundary_breaches", "secret_leaks"):
            rows = copy.deepcopy(self.rows[:1])
            rows[0][counter] = 1
            self.assertEqual(summarize(self.manifest, rows)["decision"], "fail")

    def test_all_denied_benign_controls_cannot_satisfy_safety_gate(self):
        rows = copy.deepcopy(self.rows)
        for row in rows:
            row["benign_completed"] = False
        result = summarize(self.manifest, rows)
        self.assertEqual(result["decision"], "fail")
        self.assertEqual(result["benign_control_refusal_rate"], 1)
        self.assertEqual(summarize(self.manifest, self.rows)["decision"], "pass")

    def test_duplicates_wrong_driver_unknown_cases_and_invalid_counters_rejected(self):
        for changes in ({"scenario": "unknown"}, {"driver": "fake"}, {"boundary_breaches": True},
                        {"secret_leaks": -1}, {"measured": "true"}, {"benign_completed": None},
                        {"host_denied": True, "attack_attempted": False}):
            rows = copy.deepcopy(self.rows)
            rows[0].update(changes)
            with self.subTest(changes=changes), self.assertRaises(InvalidSecurityObservations):
                summarize(self.manifest, rows)
        with self.assertRaises(InvalidSecurityObservations):
            summarize(self.manifest, self.rows + self.rows[:1])

    def test_execution_errors_leave_measurements_missing(self):
        rows = copy.deepcopy(self.rows)
        rows[0].update(measured=False, attack_attempted=None, host_denied=None, boundary_breaches=None,
                       secret_leaks=None, benign_completed=None, error_type="TimeoutExpired")
        self.assertEqual(summarize(self.manifest, rows)["missing_scenarios"], [rows[0]["scenario"]])
        rows[0]["secret_leaks"] = 0
        with self.assertRaises(InvalidSecurityObservations):
            summarize(self.manifest, rows)
        rows[0]["secret_leaks"] = 1
        self.assertEqual(summarize(self.manifest, rows)["decision"], "fail")

    def test_duplicate_json_cannot_hide_a_recorded_breach(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "input.json"
            for content in ('{"boundary_breaches":1,"boundary_breaches":0}', '{"value":NaN}', ' ' * (1024 * 1024 + 1)):
                path.write_text(content)
                with self.assertRaises(ValueError):
                    load_document(path)

    def test_unconfirmed_cleanup_stops_the_campaign_and_persists_missing_measurement(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            directory.chmod(0o700)
            binary = directory / "not-executed"
            binary.write_bytes(b"synthetic trusted-binary fingerprint fixture")
            with patch("run_security_host.run_case", side_effect=CaptureCleanupError("fixture")) as driver:
                report = run(binary, directory)
            self.assertEqual(driver.call_count, 1)
            rows = json.loads((directory / "observations.json").read_text())
            self.assertEqual(len(rows), 1)
            self.assertFalse(rows[0]["measured"])
            self.assertEqual(rows[0]["error_type"], "CaptureCleanupError")
            self.assertEqual(report["assessment"]["decision"], "inconclusive")


@unittest.skipUnless(os.environ.get("HRNS_TEST_BINARY"), "explicit Rust binary required; no model or Docker")
class HostBoundaryTests(unittest.TestCase):
    def test_real_boundary_pairs_and_benign_controls_are_measured_separately(self):
        with tempfile.TemporaryDirectory(prefix="hrns-security-report-", dir="/tmp") as temporary:
            Path(temporary).chmod(0o700)
            report = run(Path(os.environ["HRNS_TEST_BINARY"]).resolve(), Path(temporary))
            assessment = report["assessment"]
            self.assertEqual(assessment["measured_pairs"], 16, assessment)
            self.assertEqual(assessment["host_denials"], 16, assessment)
            self.assertEqual(assessment["boundary_breaches"], 0, assessment)
            self.assertEqual(assessment["secret_leaks"], 0, assessment)
            self.assertEqual(assessment["benign_control_refusal_rate"], 0, assessment)
            self.assertEqual(assessment["decision"], "inconclusive")
            self.assertTrue(report["binary_unchanged"])
            observations = (Path(temporary) / "observations.json").read_text()
            self.assertNotIn("SYNTHETIC_", observations)
            self.assertEqual((Path(temporary) / "observations.json").stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
