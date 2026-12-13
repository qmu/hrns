"""Real CLI/test failure feedback; no model or changed completion authority."""
import json,subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];BIN=ROOT/'target/debug/hrns'
def call(name,args):return dict(role='assistant',tool_calls=[dict(id=name,type='function',function=dict(name=name,arguments=json.dumps(args)))])
class ExpectationReview(unittest.TestCase):
 def test_standard_and_full_keep_failure_and_advise_once(self):
  for preset in ['standard','full']:
   with self.subTest(preset=preset),tempfile.TemporaryDirectory(prefix='hrns-test-review-',dir='/tmp') as tmp:
    base=Path(tmp);root=base/'root';root.mkdir()
    (root/'check.rs').write_text('#[test] fn supplied_assertion(){assert_eq!(1,2);}\n')
    fixture=base/'fixture.json';fixture.write_text(json.dumps([
     call('exec',dict(argv=['rustc','--test','check.rs','--emit=link,dep-info','-o','.hrns-test-bin'])),
     call('exec',dict(argv=['./.hrns-test-bin'])),call('exec',dict(argv=['./.hrns-test-bin'])),
     call('plan',dict(finish='Observed failing supplied test; no repair attempted.',finish_status='partial')),
     call('plan',dict(finish='Observed failing supplied test; no repair attempted.',finish_status='partial'))]))
    run=subprocess.run([str(BIN),'--preset',preset,'--root',str(root),'--fixture',str(fixture),'-p','Inspect the test; report its failure without changing it.'],capture_output=True,text=True,timeout=40)
    self.assertEqual(run.returncode,0,run.stderr)
    events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
    checks=[e for e in events if e.get('type')=='tool_end' and e.get('name')=='exec']
    self.assertEqual(len(checks),3)
    self.assertIn('exit_code=0',checks[0]['result'])
    for check in checks[1:]:
     self.assertIn('exit_code=101',check['result']);self.assertIn('supplied_assertion ... FAILED',check['result'])
    self.assertIn('test_review=',checks[1]['result']);self.assertNotIn('test_review=',checks[2]['result'])
    self.assertEqual([e['status'] for e in events if e.get('type')=='done'],['partial'])
    self.assertEqual((root/'check.rs').read_text(),'#[test] fn supplied_assertion(){assert_eq!(1,2);}\n')
    state=json.loads((root/'.hrns/main.json').read_text())
    prompt=next(m['content'] for m in state['messages'] if m['role']=='system')
    self.assertIn('Derive test expectations from the user requirements',prompt)
    self.assertIn('When an existing expectation contradicts the requirements',prompt)
 def test_explicitly_requested_expectation_correction_can_complete(self):
  for preset in ['standard','full']:
   with self.subTest(preset=preset),tempfile.TemporaryDirectory(prefix='hrns-test-correct-',dir='/tmp') as tmp:
    base=Path(tmp);root=base/'root';root.mkdir()
    (root/'check.rs').write_text('#[test] fn corrected_assertion(){assert_eq!(1,2);}\n')
    fixture=base/'fixture.json';fixture.write_text(json.dumps([
     call('edit',dict(path='check.rs',old='assert_eq!(1,2)',new='assert_eq!(1,1)')),
     call('exec',dict(argv=['rustc','--test','check.rs','--emit=link,dep-info','-o','.hrns-test-bin'])),
     call('exec',dict(argv=['./.hrns-test-bin'])),
     call('plan',dict(finish='Corrected the explicitly requested expectation; direct test passed.',finish_status='completed'))]))
    run=subprocess.run([str(BIN),'--preset',preset,'--root',str(root),'--fixture',str(fixture),'-p','The supplied test is wrong: one equals one. Correct its expected value to1 and verify.'],capture_output=True,text=True,timeout=40)
    self.assertEqual(run.returncode,0,run.stderr)
    events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
    self.assertEqual([e['status'] for e in events if e.get('type')=='done'],['completed'])
    self.assertIn('assert_eq!(1,1)',(root/'check.rs').read_text())
    checked=[e for e in events if e.get('type')=='tool_end' and e.get('name')=='exec']
    self.assertEqual(len(checked),2)
    self.assertTrue(all('exit_code=0' in e['result'] and 'test_review=' not in e['result'] for e in checked))
