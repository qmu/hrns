import unittest
from process_tree_resources import descendants,summarize
class ProcessResources(unittest.TestCase):
 def test_nested_tree_excludes_unrelated_and_handles_absent_root(self):
  rows={1:dict(ppid=0,rss_kib=2),2:dict(ppid=1,rss_kib=3),3:dict(ppid=2,rss_kib=5),4:dict(ppid=0,rss_kib=1000)}
  self.assertEqual(descendants(rows,1),{1,2,3});self.assertEqual(descendants(rows,2),{2,3});self.assertEqual(descendants(rows,99),set())
 def test_cycles_cannot_double_count_and_missing_samples_are_not_zero_success(self):
  rows={1:dict(ppid=2,rss_kib=1),2:dict(ppid=1,rss_kib=1)}
  self.assertEqual(descendants(rows,1),{1,2})
  empty=summarize([]);self.assertFalse(empty['valid']);self.assertIsNone(empty['product_peak_rss_kib'])
  row=dict(product_root_present=True,product_pids=[1,2],topology={'1':{},'2':{},'3':{}},product_rss_kib=10,topology_rss_kib=20)
  result=summarize([row]);self.assertTrue(result['valid']);self.assertEqual(result['product_peak_processes'],2);self.assertEqual(result['topology_peak_rss_kib'],20)

 def test_snapshot_arithmetic_and_parent_membership(self):
  from unittest.mock import patch
  from process_tree_resources import snapshot
  wire='1 0 2\n2 1 3\n3 2 5\n4 0 1000\n'
  with patch('process_tree_resources.subprocess.check_output',return_value=wire):
   row=snapshot(2,1)
   self.assertEqual(row['product_pids'],[2,3]);self.assertEqual(row['product_rss_kib'],8)
   self.assertEqual(row['topology_rss_kib'],10);self.assertNotIn('4',row['topology'])
   with self.assertRaises(ValueError):snapshot(4,1)
  with patch('process_tree_resources.subprocess.check_output',return_value=wire+'2 1 3\n'):
   with self.assertRaises(ValueError):snapshot(2,1)
