import math
import unittest

from eval.vm_guest import r1


class ReactionProbeTests(unittest.TestCase):
    def test_untouched_and_early(self):
        self.assertEqual(r1.grade(dict(target=1)), ("miss", None))
        self.assertEqual(r1.grade(dict(target=1, clicked=1, t_receipt_ns=9)), ("early_or_wrong_click", None))
        self.assertEqual(r1.grade(dict(target=1, clicked=1, t_receipt_ns=9, t_change_ns=10)),
                         ("early_or_wrong_click", None))

    def test_wrong_and_right(self):
        state = dict(target=1, t_receipt_ns=12_500_000, t_change_ns=10_000_000)
        self.assertEqual(r1.grade(dict(state, clicked=0)), ("early_or_wrong_click", None))
        self.assertEqual(r1.grade(dict(state, clicked=1)), ("pass", 2.5))

    def test_misses_are_infinite(self):
        rows = [{"reaction_ms": ms} for ms in (1, 2, 3, 4, 5, None, None, None, None, None)]
        self.assertEqual(r1.percentile(rows, .5), 5)
        self.assertEqual(r1.percentile(rows, .9), math.inf)

    def test_seeded_twenty_trial_plan(self):
        rows = list(r1.plan(42))
        self.assertEqual(rows, list(r1.plan(42)))
        self.assertNotEqual(rows, list(r1.plan(43)))
        for variant in r1.VARIANTS:
            trials = [r for r in rows if r["variant"] == variant]
            self.assertEqual(len(trials), 10)
            self.assertTrue(all(2.5 <= r["hold_seconds"] <= 6.5 for r in trials))


if __name__ == "__main__":
    unittest.main()
