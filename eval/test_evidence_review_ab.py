import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import run_evidence_review_ab as review
from coding_workload import REGISTRY,seed

class ReviewRegistration(unittest.TestCase):
 def test_effort_protocol_rejects_high_main_low_review_and_missing_review(self):
  from run_evidence_review_ab import effort_protocol
  main=dict(tools=[{}],input=[],reasoning={'effort':'low'})
  review=dict(input=[{'content':'You are a decision model inside a coding agent. Reply with exactly one option id and nothing else.'},{'content':'Independently review the parent-selected original/current files against the requirements.'}],reasoning={'effort':'high'})
  self.assertTrue(effort_protocol([main,review,main],True,True)['valid'])
  self.assertFalse(effort_protocol([dict(main,reasoning={'effort':'high'})],False,True)['valid'])
  self.assertFalse(effort_protocol([main,dict(review,reasoning={'effort':'low'})],True,True)['valid'])
  self.assertFalse(effort_protocol([main],True,True)['valid'])
  self.assertFalse(effort_protocol([review],False,True)['valid'])
  self.assertFalse(effort_protocol([],False,True)['valid'])
 def test_feedback_requires_exact_registered_frame_and_parent_byte_allowance(self):
  from run_evidence_review_ab import effort_protocol,parent_configuration
  rows=json.loads((Path(__file__).parent/'evidence/review-feedback-calibration-20261113/cases.json').read_text())
  frame=rows[0]['request']
  self.assertTrue(effort_protocol([frame],True,True,1024)['valid'])
  self.assertFalse(effort_protocol([frame],True,True)['valid'])
  self.assertFalse(effort_protocol([frame],False,True,1024)['valid'])
  changed=json.loads(json.dumps(frame));changed['input'][0]['content']+=' extra'
  self.assertFalse(effort_protocol([changed],True,True,1024)['valid'])
  self.assertIn('"feedback_bytes": 1024',parent_configuration('lru-repair','high',1024))
  self.assertNotIn('feedback_bytes',parent_configuration('lru-repair','high'))
  with self.assertRaises(ValueError):parent_configuration('lru-repair','high',2048)
 def test_selective_parent_keeps_requirements_and_only_adds_explicit_high(self):
  from run_evidence_review_ab import parent_configuration
  self.assertIn('"effort": "high"',parent_configuration('lru-repair','high'))
  self.assertNotIn('"effort"',parent_configuration('lru-repair'))
  with self.assertRaises(ValueError):parent_configuration('lru-repair','medium')
 def test_parent_config_is_public_seed_requirements_and_explicit_bounded_selection(self):
  for name in REGISTRY:
   text=review.parent_configuration(name);value=json.loads(text.split('[==[',1)[1].split(']==]',1)[0])
   self.assertEqual(value['requirements'],seed(name)['README.md']);self.assertLessEqual(len(value['paths']),4)
   self.assertEqual(value['max_output_tokens'],4096);self.assertIn('Cargo.toml',value['paths'])
 def test_review_selects_task_config_and_baseline_loads_no_review_plugin(self):
  for enabled in [False,True]:
   p=dict(coding_plugins=['recipe'] if enabled else [],task_plugins={'ledger':['parent-ledger','recipe']})
   with patch.object(review,'cell',return_value={'marker':1}) as call:
    review.selected_cell(p,Path('/out'),Path('/wallet'),'ledger','hrns',True,run_id='registered',minimum_tests=1)
    self.assertEqual(call.call_args.args[0]['coding_plugins'],['parent-ledger','recipe'] if enabled else [])
    self.assertEqual(call.call_args.kwargs['run_id'],'registered')
   self.assertEqual(p['coding_plugins'],['recipe'] if enabled else [])
 def test_shared_controller_receives_registered_review_labels_and_order(self):
  with patch.object(review,'paired_run',return_value='result') as run:
   self.assertEqual(review.run({},Path('/plan'),Path('/out'),False),'result')
   self.assertEqual(run.call_args.kwargs['order'],review.ORDER)
   self.assertEqual(run.call_args.kwargs['variant'],'review')
