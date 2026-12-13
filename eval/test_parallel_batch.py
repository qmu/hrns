import copy,unittest
from parallel_batch import compare,summarize

def fixture(prefix,seconds,concurrency):
 rows=[]
 for name in ['a','b']:
  rows.append(dict(job_id=name,run_id=prefix+name,status='accepted',native_completed=True,drained=True,candidate_cleanup_confirmed=True,workspace_cleanup_confirmed=True,bridge_stopped=True,wallet_halted=False,unresolved=0,broker_exit=0,grade=dict(accepted=True,measured=True,cleanup_confirmed=True),observed_positive_test_runs=[4],usage_upper=dict(requests=2,tokens=100,micro_usd=165)))
  rows[-1]['commands']=[dict(request=dict(argv=['cargo','test','--offline']),result=dict(exit_code=0,cleanup_confirmed=True,timed_out=False,truncated=False,stdout='test result: ok. 4 passed; 0 failed;\n'))]
 return dict(workload={n:dict(task_sha256=n*64,minimum_tests=4) for n in ['a','b']},protocol_sha256='c'*64,inference_kind='real',concurrency=concurrency,elapsed_seconds=seconds,rows=rows)

class MatchedBatch(unittest.TestCase):
 def test_registered_source_binding_requires_receipt_matching_submission(self):
  batch=fixture('p',1,2);batch['bind_tested_source']=True
  self.assertFalse(summarize(batch)['all_accepted'])
  for row in batch['rows']:
   row['final_source']={'src/lib.rs':'a'}
   row['commands'][0]['tested_source']=dict(before={'src/lib.rs':'a'},after={'src/lib.rs':'a'})
  self.assertTrue(summarize(batch)['all_accepted'])
  batch['rows'][0]['final_source']['src/lib.rs']='b'
  self.assertFalse(summarize(batch)['all_accepted'])
 def test_whole_batch_ratio_and_failed_costs_are_separate(self):
  serial=fixture('s',20,1);parallel=fixture('p',12,2)
  self.assertAlmostEqual(compare(serial,parallel)['batch_speedup'],20/12)
  parallel['rows'][0]['status']='unaccepted';parallel['elapsed_seconds']=1
  report=compare(serial,parallel);self.assertIsNone(report['batch_speedup']);self.assertEqual(report['parallel']['known_usage']['tokens'],200)
 def test_missing_job_is_unknown_not_free_or_successful(self):
  batch=fixture('p',1,2);batch['rows'].pop();report=summarize(batch)
  self.assertFalse(report['all_accepted']);self.assertFalse(report['usage_complete']);self.assertEqual(report['usage_unknown_jobs'],['b'])
 def test_claim_without_cleanup_grader_or_required_tests_never_qualifies(self):
  for field in ['candidate_cleanup_confirmed','grade','commands']:
   batch=fixture('p',1,2);del batch['rows'][0][field]
   self.assertFalse(summarize(batch)['all_accepted'])
 def test_claimed_test_count_cannot_replace_failed_receipt(self):
  batch=fixture('p',1,2);batch['rows'][0]['commands'][0]['result']['exit_code']=101
  self.assertFalse(summarize(batch)['all_accepted'])
 def test_changed_configuration_workload_track_or_ledger_refuses_ratio(self):
  serial=fixture('s',20,1)
  for mutate in [lambda b:b.update(protocol_sha256='d'*64),lambda b:b.update(inference_kind='scripted'),lambda b:b['workload']['a'].update(minimum_tests=3),lambda b:b['rows'][0].update(run_id='sa')]:
   batch=fixture('p',1,2);mutate(batch);self.assertIsNone(compare(serial,batch)['batch_speedup'])
 def test_duplicate_jobs_or_disguised_identical_specs_refuse(self):
  batch=fixture('p',1,2);batch['rows'].append(copy.deepcopy(batch['rows'][0]))
  with self.assertRaises(ValueError):summarize(batch)
  batch=fixture('p',1,2);batch['workload']['b']['task_sha256']='a'*64
  with self.assertRaises(ValueError):summarize(batch)
 def test_nonfinite_or_zero_wall_time_refuses(self):
  for value in [0,-1,float('nan'),float('inf'),True]:
   batch=fixture('p',1,2);batch['elapsed_seconds']=value
   with self.assertRaises(ValueError):summarize(batch)
