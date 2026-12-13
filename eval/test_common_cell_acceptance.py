import copy,json,shutil,tempfile,types,unittest
from pathlib import Path
from unittest.mock import patch
from common_cell_acceptance import project
from four_client_acceptance import contract
from qualify_four_client_openai_cell import configuration

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'eval/evidence/common-openai-frozen-launch-20261116'
class CommonAcceptance(unittest.TestCase):
    def inputs(self):
        directory=BASE/'campaign/cell-000/native';raw=json.loads((directory/'result.json').read_text())
        plan,_=configuration();return directory,raw,plan,contract('graph-build',64,2000000)
    def assess(self,directory,raw,plan,registered,**options):
        return project(raw,directory,registered,plan,BASE/'wallet.sqlite',run_id=raw['run_id'],runtime_verified=options.pop('runtime_verified',True),allow_synthetic=options.pop('allow_synthetic',True),**options)[1]
    def test_complete_retained_synthetic_evidence_accepts_without_sdk_aggregate(self):
        d,r,p,c=self.inputs();r['candidate']['events'].pop('reported_usage',None)
        self.assertEqual(self.assess(d,r,p,c)['status'],'accepted')
    def test_projection_does_not_substitute_composite_acceptance_for_functional_evidence(self):
        d,r,p,c=self.inputs()
        r['grade'].update(accepted=False,functional_accepted=True,measured=True)
        result=self.assess(d,r,p,c)
        self.assertEqual(result['status'],'rejected')
        self.assertTrue(result['components']['functional_correctness'])
        self.assertFalse(result['components']['independent_grade_contract'])
        r['grade'].pop('functional_accepted')
        result=self.assess(d,r,p,c)
        self.assertEqual(result['status'],'inconclusive')
        self.assertIsNone(result['components']['functional_correctness'])

    def test_missing_launch_runtime_or_real_policy_cannot_pass(self):
        d,r,p,c=self.inputs()
        for options in [dict(runtime_verified=False),dict(allow_synthetic=False)]:
            self.assertEqual(self.assess(d,r,p,c,**options)['status'],'inconclusive')
        r['candidate'].pop('frontend_bundle_matches');self.assertEqual(self.assess(d,r,p,c)['status'],'inconclusive')
    def test_changed_protected_input_rejects_even_with_accepted_grade(self):
        d,r,p,c=self.inputs()
        with tempfile.TemporaryDirectory() as tmp:
            copied=Path(tmp)/'native';shutil.copytree(d,copied)
            (copied/'exported/README.md').write_text('changed task')
            result=self.assess(copied,r,p,c)
            self.assertEqual(result['status'],'rejected');self.assertFalse(result['components']['protected_inputs'])
    def test_missing_parent_response_does_not_claim_full_parent_policy_match(self):
        d,r,p,c=self.inputs()
        with tempfile.TemporaryDirectory() as tmp:
            copied=Path(tmp)/'native';shutil.copytree(d,copied)
            next((copied/'gateway').glob('*/response.json')).unlink()
            result=self.assess(copied,r,p,c)
            self.assertEqual(result['status'],'inconclusive')
            self.assertFalse(result['validity']['parent_policy_matches'])

    def test_parent_ledger_disagreement_refuses_despite_matching_sdk_and_responses(self):
        import common_cell_acceptance as module
        d,r,p,c=self.inputs();connect=module.sqlite3.connect
        def altered(*args,**kwargs):
            connection=connect(*args,**kwargs)
            def execute(sql,parameters=()):
                cursor=connection.execute(sql,parameters)
                if 'actual_tokens' not in sql:return cursor
                rows=cursor.fetchall();bad=[(a,b+1,cost,usage) for a,b,cost,usage in rows]
                return types.SimpleNamespace(fetchall=lambda:bad)
            return types.SimpleNamespace(execute=execute,close=connection.close)
        with patch.object(module.sqlite3,'connect',side_effect=altered):
            self.assertEqual(self.assess(d,r,p,c)['status'],'inconclusive')

if __name__=='__main__':unittest.main()
