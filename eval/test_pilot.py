import copy
from collections import Counter
import unittest

from development import TASKS
from pilot import digest, plan


class PilotTests(unittest.TestCase):
    def test_complete_balanced_pairs_and_rotated_order(self):
        result = plan()
        self.assertEqual(Counter(t["stratum"] for t in result["tasks"]),
                         {s: 2 for s in {t["stratum"] for t in TASKS}})
        expected = {(t["id"], a, r) for t in result["tasks"]
                    for a in result["agents"] for r in range(2)}
        self.assertEqual(len(result["runs"]), 72)
        self.assertEqual({(r["task"], r["agent"], r["repetition"])
                          for r in result["runs"]}, expected)
        first = Counter(result["runs"][i]["agent"] for i in range(0, 72, 3))
        self.assertEqual(set(first.values()), {8})
        self.assertFalse(result["live_execution_authorized"])
        self.assertFalse(any(result["readiness"].values()))

    def test_deterministic_selection_and_content_binding(self):
        self.assertEqual(plan(), plan(list(reversed(TASKS))))
        result = plan()
        task = next(t for t in TASKS if t["id"] == result["tasks"][0]["id"])
        self.assertEqual(result["tasks"][0]["task_sha256"], digest(task))
        for field in ("requirement", "files", "reference_files", "cases"):
            changed = copy.deepcopy(task)
            changed[field] = "changed"
            self.assertNotEqual(digest(changed), digest(task))

    def test_missing_stratum_duplicate_and_single_family_rejected(self):
        for tasks in (TASKS[:-4], TASKS + TASKS[:1],
                      [dict(t, family=t["stratum"]) for t in TASKS]):
            with self.assertRaises(ValueError):
                plan(tasks)


if __name__ == "__main__":
    unittest.main()
