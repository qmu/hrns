import copy,json,unittest
from pathlib import Path
from run_evidence_review_calibration import verdict
ROOT=Path(__file__).resolve().parents[1]
class ReviewCalibration(unittest.TestCase):
 def test_exact_decision_matches_lua_without_accept_substring_or_unicode_trim(self):
  for text,expected in [('accept','accept'),(' \nrevise\t','revise'),('not accept; revise',None),('accept.',None),('\u00a0accept\u00a0',None)]:
   with self.subTest(text=text):self.assertEqual(verdict(dict(output=[dict(type='message',role='assistant',content=[dict(type='output_text',text=text)])])),expected)
 def test_feedback_is_exact_bounded_utf8_and_never_inferred_from_prose(self):
  from run_evidence_review_calibration import feedback_verdict
  def response(text):return dict(output=[dict(type='message',role='assistant',content=[dict(type='output_text',text=text)])])
  self.assertEqual(feedback_verdict(response('revise\nsrc/cache.rs: eviction is reversed')),('revise','src/cache.rs: eviction is reversed'))
  self.assertEqual(feedback_verdict(response('accept\n雪'),3),('accept','雪'))
  for text in ['accept','revise\n','accept revise\nreason','accept.\nreason','accept\n'+'x'*1025]:
   self.assertEqual(feedback_verdict(response(text)),(None,None))
  self.assertEqual(feedback_verdict(response('accept\n雪'),2),(None,None))
 def test_only_explicit_registered_effort_conditions_are_allowed(self):
  from run_evidence_review_calibration import registered_effort
  self.assertEqual(registered_effort('evidence_review_calibration_v1'),'low')
  self.assertEqual(registered_effort('evidence_review_effort_calibration_v1'),'high')
  self.assertEqual(registered_effort('evidence_review_feedback_calibration_v1'),'high')
  with self.assertRaises(ValueError):registered_effort('try_another_setting')
 def test_frozen_cases_have_complete_hash_bound_evidence_and_no_label_fields(self):
  import hashlib
  rows=json.loads((ROOT/'eval/evidence/evidence-review-calibration-20261113/cases.json').read_text())
  self.assertEqual([r['expected'] for r in rows],['revise','accept','revise','accept'])
  for r in rows:
   b=r['request'];self.assertNotIn('expected',b);self.assertNotIn(r['id'],json.dumps(b))
   evidence=json.loads(b['input'][1]['content'].split('\n\nEvidence:\n',1)[1].rsplit('\n\nOptions:\n',1)[0])
   self.assertLessEqual(len(json.dumps(evidence,ensure_ascii=False,separators=(',',':')).encode()),16384)
   for kind in ['original','current']:
    self.assertLessEqual(sum(len(x['content'].encode()) for x in evidence[kind]),8192)
    for x in evidence[kind]:self.assertEqual(x['sha256'],hashlib.sha256(x['content'].encode()).hexdigest())
 def test_unknown_native_usage_halts_without_a_second_submission(self):
  import tempfile
  from unittest.mock import Mock,patch
  import run_evidence_review_calibration as runner
  from native_upstream import NativeError
  original=json.loads((ROOT/'eval/evidence/evidence-review-calibration-20261113/plan.json').read_text())
  cases=json.loads((ROOT/original['cases']).read_text())
  with tempfile.TemporaryDirectory() as d:
   base=Path(d);home=base/'home';auth=home/'.local/share/hrns-control/auth';auth.mkdir(parents=True);(auth/'account.json').write_text('{}')
   plan=dict(original,output=str(base/'run-1'));broker=Mock(returncode=0,pid=123456789);broker.poll.return_value=None
   def start(argv,**kwargs):
    directory=Path(argv[argv.index('--run-dir')+1]);directory.mkdir();(directory/'inference.sock').touch();return broker
   error=NativeError('transient');error.args=('SYNTHETIC_SECRET',);socket=Mock();socket.complete.side_effect=error
   with patch.object(runner,'validate',return_value=cases),patch.object(runner.Path,'home',return_value=home),patch.object(runner.subprocess,'Popen',side_effect=start),patch.object(runner,'NativeSocket',return_value=socket):
    (base/'plan.json').write_text('{}');result=runner.run(base/'plan.json',plan)
   socket.complete.assert_called_once();broker.terminate.assert_called_once()
   self.assertEqual([r['status'] for r in result['cases']],['inconclusive','unexercised','unexercised','unexercised'])
   self.assertEqual(result['unresolved'],1);self.assertTrue(result['wallet_halted'])
   self.assertEqual(result['usage_upper']['requests'],1);self.assertEqual(result['usage_upper']['tokens'],1054096)
   for path in (base/'run-1').rglob('*.json'):self.assertNotIn('SYNTHETIC_SECRET',path.read_text())
if __name__=='__main__':unittest.main()
