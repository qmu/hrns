"""Focused parser and tree-accounting controls for the offline TUI sampler."""
import unittest

from measure_full_tui_tree import process_table, tree_sample


class FullTuiTreeTests(unittest.TestCase):
    def test_tree_sums_only_descendants_and_reports_missing_root(self):
        rows = process_table('10 1 100 /bin/hrns\n11 10 40 /bin/hrns\n'
                             '12 11 30 /bin/sleep\n13 1 500 /bin/unrelated\ninvalid\n')
        self.assertEqual(tree_sample(rows, 10), {
            'rss_sum_kib': 170, 'processes': 3, 'names': ['hrns', 'sleep']})
        self.assertIsNone(tree_sample(rows, 99))


if __name__ == '__main__':
    unittest.main()
