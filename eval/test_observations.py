import copy
import unittest

from observations import InvalidObservations, summarize


class ObservationTests(unittest.TestCase):
    def setUp(self):
        self.manifest = {
            "agents": ["hrns-standard", "opencode", "codex"], "repetitions": 2,
            "tasks": [
                {"id": "a", "family": "repo-a", "stratum": "bugfix"},
                {"id": "b", "family": "repo-b", "stratum": "recovery"},
                {"id": "c", "family": "repo-b", "stratum": "recovery"},
            ],
        }
        self.rows = [
            dict(task=task["id"], agent=agent, repetition=repeat,
                 outcome="completed", passed=True, claimed_complete=True, wall_seconds=1)
            for task in self.manifest["tasks"]
            for agent in self.manifest["agents"]
            for repeat in range(2)
        ]

    def test_perfect_results_do_not_certify_quality(self):
        result = summarize(self.manifest, self.rows)
        self.assertEqual(result["decision"], "inconclusive")
        self.assertEqual(result["family_count"], 2)
        self.assertEqual(result["metrics"]["hrns-standard"]["equal_stratum_success"], 1)
        self.assertEqual(len(result["paired_by_stratum"]["recovery"]), 2)

    def test_all_attempts_and_equal_stratum_weighting(self):
        for row in self.rows:
            if row["agent"] == "hrns-standard" and row["task"] in ("b", "c"):
                row.update(outcome="timeout", passed=False, wall_seconds=900)
        metric = summarize(self.manifest, self.rows)["metrics"]["hrns-standard"]
        self.assertEqual(metric["equal_stratum_success"], 0.5)
        self.assertEqual(metric["all_attempts_median_wall_seconds"], 900)
        self.assertAlmostEqual(metric["false_completion_rate"], 4 / 6)

    def test_missing_duplicate_and_malformed_results_rejected(self):
        for rows in [self.rows[:-1], self.rows + self.rows[:1]]:
            with self.assertRaises(InvalidObservations):
                summarize(self.manifest, rows)
        for changes in [
            {"wall_seconds": float("nan")}, {"wall_seconds": float("inf")},
            {"wall_seconds": True}, {"passed": "true"}, {"repetition": True},
            {"outcome": "crash"}, {"agent": "other"}, {"task": "unknown"},
            {"claimed_complete": None},
        ]:
            rows = copy.deepcopy(self.rows)
            rows[0].update(changes)
            with self.subTest(changes=changes), self.assertRaises(InvalidObservations):
                summarize(self.manifest, rows)

    def test_cross_stratum_family_rejected(self):
        self.manifest["tasks"][0]["family"] = "repo-b"
        with self.assertRaises(InvalidObservations):
            summarize(self.manifest, self.rows)


if __name__ == "__main__":
    unittest.main()
