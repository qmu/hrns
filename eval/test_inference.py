import copy
import unittest

from inference import compare
from observations import InvalidObservations


def campaign(families):
    """Each tuple is (stratum, family, list of paired binary outcomes per task)."""
    manifest = {"agents": ["hrns-standard", "opencode", "codex"], "repetitions": 1, "tasks": []}
    rows = []
    for stratum, family, tasks in families:
        for index, (candidate, reference) in enumerate(tasks):
            name = f"{family}-{index}"
            manifest["tasks"].append({"id": name, "family": family, "stratum": stratum})
            for agent, passed in [("hrns-standard", candidate), ("opencode", reference), ("codex", reference)]:
                rows.append({"task": name, "agent": agent, "repetition": 0, "outcome": "completed",
                             "passed": bool(passed), "claimed_complete": False, "wall_seconds": 1})
    return manifest, rows


class InferenceTests(unittest.TestCase):
    def compare(self, manifest, rows):
        return compare(manifest, rows, "hrns-standard", "opencode", draws=1000, seed=17)

    def test_matches_exact_two_cluster_distribution_extremes(self):
        manifest, rows = campaign([("bugfix", "a", [(1, 0)]), ("bugfix", "b", [(0, 1)])])
        result = self.compare(manifest, rows)
        self.assertEqual(result["estimate"], 0)
        self.assertEqual(result["lower_bound"], -1)
        self.assertEqual(result["upper_bound"], 1)
        self.assertEqual(result["decision"], "inconclusive")

    def test_equal_strata_and_task_weighting_with_unequal_families(self):
        manifest, rows = campaign([
            ("bugfix", "a", [(1, 0)] * 3), ("bugfix", "b", [(0, 1)]),
            ("recovery", "c", [(0, 1)]), ("recovery", "d", [(0, 1)]),
        ])
        # bugfix: (3-1)/4 = .5; recovery: -1. Equal stratum mean: -.25.
        self.assertEqual(self.compare(manifest, rows)["estimate"], -0.25)

    def test_repetitions_do_not_increase_family_count_or_shrink_interval(self):
        manifest, rows = campaign([("bugfix", "a", [(1, 0)]), ("bugfix", "b", [(0, 1)])])
        first = self.compare(manifest, rows)
        repeated = copy.deepcopy(manifest)
        repeated["repetitions"] = 100
        data = [row | {"repetition": i} for row in rows for i in range(100)]
        second = self.compare(repeated, data)
        self.assertEqual(second["families_per_stratum"], {"bugfix": 2})
        for key in ("estimate", "lower_bound", "upper_bound"):
            self.assertEqual(first[key], second[key])

    def test_single_family_and_perfect_agreement_do_not_certify_noninferiority(self):
        for data in [[("bugfix", "a", [(1, 0)] * 100)],
                     [("bugfix", "a", [(1, 1)]), ("bugfix", "b", [(1, 1)])]]:
            manifest, rows = campaign(data)
            result = self.compare(manifest, rows)
            self.assertIsNone(result["lower_bound"])
            self.assertEqual(result["interval_status"], "inconclusive")

    def test_row_and_manifest_order_do_not_change_seeded_results(self):
        manifest, rows = campaign([("bugfix", "b", [(0, 1)]), ("bugfix", "a", [(1, 0)])])
        expected = self.compare(manifest, rows)
        manifest["tasks"].reverse()
        self.assertEqual(expected, self.compare(manifest, list(reversed(rows))))

    def test_missing_pair_or_unknown_reference_is_rejected(self):
        manifest, rows = campaign([("bugfix", "a", [(1, 0)]), ("bugfix", "b", [(0, 1)])])
        with self.assertRaises(InvalidObservations):
            self.compare(manifest, rows[:-1])
        with self.assertRaises(InvalidObservations):
            compare(manifest, rows, "hrns-standard", "unknown")


if __name__ == "__main__":
    unittest.main()
