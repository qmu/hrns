import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from run_deferred_catalog_ab import ORDER,run,summarize
from test_parallel_batch import fixture


def rows():
 result=[]
 for name,profile in ORDER:
  row=copy.deepcopy(fixture('x',1,1)['rows'][0]);row.update(task=name,profile=profile,run_id=name+'-'+profile)
  row['usage_upper']['tokens']=100 if profile=='baseline' else 80
  row['final_source']={'src/lib.rs':'a'}
  row['commands'][0]['tested_source']=dict(before={'src/lib.rs':'a'},after={'src/lib.rs':'a'})
  result.append(row)
 return result
WORKLOAD={name:dict(minimum_tests=4) for name in {n for n,p in ORDER}}

class Comparison(unittest.TestCase):
 def test_review_variant_uses_same_acceptance_rules_without_deferred_labels(self):
  data=rows()
  for row in data:
   if row['profile']=='deferred':row['profile']='review'
  result=summarize(data,WORKLOAD,True,'review')
  self.assertAlmostEqual(result['aggregate_relative_token_change'],-.2)
  self.assertEqual(set(result['pairs']['ledger']['tokens']),{'baseline','review'})
  data[0]['native_outcome_unknown']=True
  self.assertIsNone(summarize(data,WORKLOAD,True,'review')['aggregate_relative_token_change'])
 def test_complete_accepted_pairs_only_and_synthetic_withholds_ratios(self):
  report=summarize(rows(),WORKLOAD)
  self.assertAlmostEqual(report['aggregate_relative_token_change'],-.2)
  self.assertTrue(report['all_pairs_accepted'])
  report=summarize(rows(),WORKLOAD,False)
  self.assertIsNone(report['aggregate_relative_token_change'])
  self.assertTrue(all(p['relative_token_change'] is None for p in report['pairs'].values()))
 def test_failed_missing_broker_or_stale_test_is_not_efficiency(self):
  for change in [lambda r:r.update(status='unaccepted'),lambda r:r.pop('broker_exit'),lambda r:r['final_source'].update({'src/lib.rs':'b'}),lambda r:r.update(unresolved=1)]:
   r=rows();change(r[0]);report=summarize(r,WORKLOAD)
   self.assertIsNone(report['aggregate_relative_token_change']);self.assertIsNone(report['pairs']['intervals']['relative_token_change'])
  r=rows();r.pop();self.assertIsNone(summarize(r,WORKLOAD)['aggregate_relative_token_change'])
 def test_duplicate_cell_refuses(self):
  r=rows();r.append(r[0])
  with self.assertRaises(ValueError):summarize(r,WORKLOAD)
 def test_known_quality_failure_continues_unknown_stops_and_never_reuses_output(self):
  from test_parallel_pilot import plan
  for unknown in [False,True,'native']:
   with self.subTest(unknown=unknown),tempfile.TemporaryDirectory() as temporary:
    root=Path(temporary);p=plan();p['workload']=WORKLOAD;p['coding_plugins']=['candidate'];path=root/'plan';path.write_text(json.dumps(p));calls=[]
    def execute(*args,**kwargs):
     calls.append(kwargs['run_id']);row=copy.deepcopy(rows()[len(calls)-1]);row['status']='inconclusive' if unknown is True else 'unaccepted'
     if unknown=='native':row['native_outcome_unknown']=True
     return row
    with patch('builtins.print'):report=run(p,path,root/'run',False,execute,lambda *args:None)
    self.assertEqual(len(calls),1 if unknown else 8)
    self.assertEqual(len(report['rows']),8)
    if unknown:self.assertEqual(sum(r['status']=='unexercised' for r in report['rows']),7)
    with self.assertRaises(FileExistsError):run(p,path,root/'run',False,execute,lambda *args:None)
