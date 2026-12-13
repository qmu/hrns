import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from run_parallel_pilot import run,capacity,ORDER,validate
from test_parallel_batch import fixture
from budget import Budget


def plan():
 return dict(order=ORDER,tasks=['a','b','c','d'],workload={n:dict(task_sha256=n*64,minimum_tests=4) for n in 'abcd'},
             prices=dict.fromkeys(['input','cached','cache_write','cache_write_12h','output'],1650000),
             per_run=dict(requests=24,tokens=2000000,micro_usd=5000000),
             campaign=dict(requests=432,tokens=12000000,micro_usd=30000000),input_bound=1050000,max_output=4096)


class Campaign(unittest.TestCase):
 def test_scripted_registration_refuses_live_before_runtime_or_inference(self):
  with self.assertRaisesRegex(ValueError,'scripted registration'):
   validate(dict(inference_registration='scripted qualification only'),Path('/unused'),True)
 def exercise(self,mutate=None):
  temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
  root=Path(temporary.name);path=root/'plan.json';path.write_text(json.dumps(plan()))
  calls=[]
  def execute(p,out,wallet,name,arm,scripted,**kw):
   calls.append((kw['run_id'],name,arm))
   row=copy.deepcopy(fixture('x',1,1)['rows'][0]);row.update(run_id=kw['run_id'],job_id=name)
   row['final_source']={'src/lib.rs':'a'}
   row['commands'][0]['tested_source']=dict(before={'src/lib.rs':'a'},after={'src/lib.rs':'a'})
   if mutate:mutate(row,name,arm)
   return row
  with patch('builtins.print'):
   report=run(plan(),path,root/'run',True,execute=execute,verify=lambda *args:None)
  return report,calls,root,path,execute

 def test_all_twenty_four_cells_unique_and_synthetic_never_gets_speedup(self):
  report,calls,*_=self.exercise()
  self.assertEqual(len(calls),24);self.assertEqual(len(set(c[0] for c in calls)),24)
  self.assertFalse(report['unexercised'])
  self.assertEqual([g['concurrency'] for g in report['groups']],[1,4,1,4,1,4])
  self.assertTrue(all(c['batch_speedup'] is None for c in report['comparisons'].values()))

 def test_known_quality_failure_keeps_remaining_attempts_but_unknown_stops(self):
  report,calls,*_=self.exercise(lambda row,*_:row.update(status='unaccepted'))
  self.assertEqual(len(calls),24);self.assertFalse(report['unexercised'])
  report,calls,*_=self.exercise(lambda row,*_:row.update(status='inconclusive'))
  self.assertEqual(len(calls),1);self.assertEqual(len(report['unexercised']),23)

 def test_closed_output_is_never_reused(self):
  _,_,root,path,execute=self.exercise()
  with self.assertRaises(FileExistsError):run(plan(),path,root/'run',True,execute=execute,verify=lambda *args:None)

 def test_maximum_wave_headroom_and_unknown_are_checked_before_admission(self):
  with tempfile.TemporaryDirectory() as temporary:
   p=plan();wallet=Budget(Path(temporary)/'wallet',p['prices'],p['campaign'],p['per_run'])
   self.addCleanup(wallet.close)
   self.assertIsNone(capacity(wallet,p,4))
   p['campaign']=dict(p['campaign'],tokens=4216383)
   self.assertIsNotNone(capacity(wallet,p,4))
   wallet.reserve('unknown','old',10,1)
   self.assertEqual(capacity(wallet,plan(),1),'unresolved prior usage')
