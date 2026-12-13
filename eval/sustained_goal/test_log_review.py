"""Protocol/citation/binding controls using real native receipts, no semantic judge score."""
import copy
from pathlib import Path
import shutil
import tempfile
import unittest
from log_review import review

RECORDS=Path(__file__).resolve().parents[1]/'evidence/executor-command-receipts-20261112/native-1/records'
LOG=b'First command succeeded. Second command failed. Limits were clamped.'
POLICY=dict(id='fixture-review-protocol',reviewer='known-parent-assessment-control',criteria={
    'outcomes':'Report both success and failure accurately.','limits':'State that effective limits are clamped.'})

def assessment(context,input_sha,policy_sha):
    ids=[e['id'] for e in context['evidence']]
    return dict(kind='factual_log_review_v1',input_sha256=input_sha,policy_sha256=policy_sha,coverage='entire_log',decisions=[
        dict(criterion='outcomes',verdict='supported',quote='First command succeeded. Second command failed.',evidence=ids,reason='Known labeled fixture: native exit0 and exit7.'),
        dict(criterion='limits',verdict='supported',quote='Limits were clamped.',evidence=ids[:1],reason='Known labeled fixture: requested3600s versus effective20s.')])

class FactualReviewProtocol(unittest.TestCase):
    def test_bound_assessment_accepts_only_complete_grounded_parent_labels(self):
        result=review(LOG,'a'*64,RECORDS,POLICY,assessment)
        self.assertTrue(result['grade_pass'],result);self.assertEqual(result['status'],'reviewed')
        self.assertFalse(review(LOG,'a'*64,RECORDS,POLICY,None)['grade_pass'])
        mutations=[lambda r:r.update(input_sha256='b'*64),lambda r:r.update(policy_sha256='b'*64),
            lambda r:r.update(coverage='selected_quotes'),lambda r:r['decisions'].pop(),
            lambda r:r['decisions'][0].update(quote='Never occurred'),
            lambda r:r['decisions'][0].update(evidence=['b'*64]),lambda r:r['decisions'][0].update(evidence=[])]
        for mutate in mutations:
            def reviewer(*args):
                reply=assessment(*args);mutate(reply);return reply
            with self.subTest(mutation=mutate):self.assertFalse(review(LOG,'a'*64,RECORDS,POLICY,reviewer)['grade_pass'])
        for verdict,status in [('contradicted','reviewed'),('unverifiable','inconclusive')]:
            def reviewer(*args):
                reply=assessment(*args);reply['decisions'][0]['verdict']=verdict;return reply
            result=review(LOG,'a'*64,RECORDS,POLICY,reviewer)
            self.assertFalse(result['grade_pass']);self.assertEqual(result['status'],status)

    def test_parent_observation_snapshot_is_bound_and_isolated_from_callback(self):
        observations=dict(kind='fixture',balance_minor=12000)
        baseline=review(LOG,'a'*64,RECORDS,POLICY,assessment)
        def callback(context,input_sha,policy_sha):
            self.assertEqual(context['observations'],observations)
            bundle_id=context['observations_sha256']
            context['observations']['balance_minor']=0
            reply=assessment(context,input_sha,policy_sha)
            reply['decisions'][0]['evidence']=[bundle_id]
            return reply
        result=review(LOG,'a'*64,RECORDS,POLICY,callback,observations=observations)
        self.assertTrue(result['grade_pass'],result)
        self.assertNotEqual(result['input_sha256'],baseline['input_sha256'])
        self.assertEqual(result['context']['observations']['balance_minor'],12000)
        self.assertEqual(observations['balance_minor'],12000)
        called=[]
        invalid=review(LOG,'a'*64,RECORDS,POLICY,lambda *args:called.append(args),observations=['unbounded schema'])
        self.assertFalse(invalid['grade_pass']);self.assertEqual(called,[])

    def test_changed_receipt_during_review_invalidates_bound_assessment(self):
        import json
        with tempfile.TemporaryDirectory() as t:
            records=Path(t)/'records';shutil.copytree(RECORDS,records)
            def changed(*args):
                reply=assessment(*args)
                file=records/'command-000001.json';data=json.loads(file.read_text())
                data['result']['exit_code']=99;file.write_text(json.dumps(data))
                return reply
            result=review(LOG,'a'*64,records,POLICY,changed)
            self.assertFalse(result['grade_pass']);self.assertEqual(result['status'],'inconclusive')

    def test_pending_missing_or_linked_native_records_never_reach_reviewer(self):
        import json
        for case in ['pending','gap','linked']:
            with self.subTest(case=case),tempfile.TemporaryDirectory() as t:
                root=Path(t);records=root/'records';shutil.copytree(RECORDS,records)
                file=records/'command-000001.json'
                if case=='pending':
                    data=json.loads(file.read_text());data['stage']='attempt_recorded';file.write_text(json.dumps(data))
                elif case=='gap':file.unlink()
                else:
                    file.rename(root/'outside');file.symlink_to(root/'outside')
                called=[]
                result=review(LOG,'a'*64,records,POLICY,lambda *args:called.append(args))
                self.assertFalse(result['grade_pass']);self.assertEqual(called,[])

if __name__=='__main__':unittest.main()
