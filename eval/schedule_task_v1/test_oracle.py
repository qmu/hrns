import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from schedule_task_v1.oracle import job,oracle,encode,cases,MAX
class OracleTests(unittest.TestCase):
 def test_manual_priority_skip_and_next_wave_contracts(self):
  self.assertEqual(oracle([job('b',2),job('c'),job('a',2)],3),[['a','c'],['b']])
  self.assertEqual(oracle([job('b',deps=['a','a']),job('a'),job('c')],2),[['a','c'],['b']])
 def test_rejection_does_not_return_a_partial_prefix(self):
  self.assertIsNone(oracle([job('free'),job('a',deps=['b']),job('b',deps=['a'])],2))
  self.assertIsNone(oracle([],0));self.assertIsNone(oracle([job('a'),job('a')],2))
 def test_large_capacity_and_shape_encoding(self):
  self.assertEqual(oracle([job('a',1<<31),job('b',1<<31)],MAX),[['a'],['b']])
  self.assertNotEqual(encode([]),encode([[]]));self.assertNotEqual(encode([['ab','c']]),encode([['a','bc']]))
 def test_case_names_unique_and_inputs_not_modified(self):
  import copy
  rows=cases();self.assertEqual(len(rows),len({n for n,_,_ in rows}))
  for _,j,c in rows:
   old=copy.deepcopy(j);oracle(j,c);self.assertEqual(j,old)

 def test_transport_preserves_empty_dependency_and_executor_argument_bound(self):
  from schedule_task_v1.qualify import encoded_input,driver,PREFIX,RUST_COMPILE
  self.assertNotEqual(encoded_input([job('a')],1),encoded_input([job('a',deps=[''])],1))
  argv=['/bin/busybox','sh','-c',PREFIX+RUST_COMPILE,'schedule-grade',driver(),*[encoded_input(j,c) for _,j,c in cases()]]
  self.assertLessEqual(sum(len(a.encode()) for a in argv),32768)
  self.assertLessEqual(len(argv),128)
