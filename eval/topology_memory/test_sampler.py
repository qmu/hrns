import unittest
from sampler import Process,Topology,parse

def p(pid,parent,group,rss=10,birth='original'):return Process(pid,parent,group,rss,birth)
class TopologyTests(unittest.TestCase):
 def test_descendants_groups_reparented_and_unrelated(self):
  t=Topology([10],{10:p(10,1,10)})
  row=t.sample({10:p(10,1,10),11:p(11,10,10,30),12:p(12,11,12,20),99:p(99,1,99,999)})
  self.assertEqual(row['rss_kib'],60)
  row=t.sample({11:p(11,1,10,30),12:p(12,1,12,20),99:p(99,1,99,999)})
  self.assertEqual(row['rss_kib'],50);self.assertEqual(row['registered_roots_alive'],0)
 def test_reused_pid_group_is_not_attributed(self):
  t=Topology([10],{10:p(10,1,10)})
  row=t.sample({10:p(10,1,10,999,'replacement')})
  self.assertEqual(row['rss_kib'],0);self.assertEqual(row['unanchored_groups'],[10])
 def test_required_service_roots_are_summed_once(self):
  initial={10:p(10,1,10),20:p(20,1,20,50)};t=Topology([10,20],initial)
  row=t.sample(initial);self.assertEqual(row['rss_kib'],60);self.assertEqual(len(row['processes']),2)
 def test_absent_shared_or_duplicate_roots_refused(self):
  for roots,rows in [([1],{}),([1],{1:p(1,0,2)}),([1,1],{1:p(1,0,1)})]:
   with self.assertRaises(ValueError):Topology(roots,rows)
 def test_parser_never_collects_command_arguments(self):
  rows=parse(' 10 1 10 2048 S Fri Nov 13 12:00:00 2026\n')
  self.assertEqual(rows[10].rss_kib,2048);self.assertEqual(rows[10].birth,'Fri Nov 13 12:00:00 2026')
  for raw in ['10 1 2','10 1 10 -1 S date','10 1 10 2 S date\n10 1 10 2 S date']:
   with self.assertRaises(ValueError):parse(raw)

 def test_terminal_zombie_is_not_live_memory_or_group_anchor(self):
  t=Topology([10],{10:p(10,1,10)})
  row=t.sample({10:Process(10,1,10,0,'original','Z')})
  self.assertEqual(row['rss_kib'],0);self.assertEqual(row['processes'],[])
  self.assertEqual(row['unanchored_groups'],[])

 def test_later_client_root_preserves_server_and_observed_children(self):
  t=Topology([10],{10:p(10,1,10)})
  t.sample({10:p(10,1,10),11:p(11,10,10)})
  t.add_root(20,{20:p(20,1,20,50)})
  row=t.sample({10:p(10,1,10),11:p(11,1,10),20:p(20,1,20,50)})
  self.assertEqual(row['rss_kib'],70);self.assertEqual(row['registered_roots_alive'],2)
  with self.assertRaises(ValueError):t.add_root(20,{20:p(20,1,20)})
