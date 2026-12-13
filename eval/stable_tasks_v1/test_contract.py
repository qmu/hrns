import copy
import unittest
from frame_task_v1.test_comparison import accepted
from frame_task_v1.comparison import classify,design,validate_design,stable_hash
from frame_task_v1.frontends import prompt_for
from .tasks import task
from .contract import assess


def record(name):
    value=accepted('hrns');value.update(task_name=name,task_sha256=stable_hash(task(name)),
        report_policy='native_end_and_brief_report_v1',final_source_test_counts=[2],
        final_text='Implemented the specified boundaries and observed two passing tests.')
    return value


class StableTaskContractTests(unittest.TestCase):
    def test_task_identity_report_and_final_source_checks(self):
        for name in ['csv-record','ttl-cache']:
            self.assertEqual(classify(record(name),None),'accepted')
            for key,value in [('final_source_test_counts',[1]),('final_source_test_counts',[True]),
                ('final_text',''),('final_text','\ud800'),('candidate_exit_code',False),
                ('independent_grade_accepted',False),('public_inputs_preserved',False),('native_completed',False)]:
                bad=record(name);bad[key]=value;self.assertEqual(classify(bad,None),'rejected',(name,key))
            for key in ['cleanup_confirmed','runtime_unchanged','frontend_bundle_matches','model_identity_matches',
                'relay_parent_counts_match','parent_policy_matches','client_usage_reconciles']:
                bad=record(name);bad[key]=False;self.assertEqual(classify(bad,None),'inconclusive',(name,key))
            for key in ['task_sha256','report_policy']:
                bad=record(name);bad.pop(key);self.assertEqual(classify(bad,None),'inconclusive')
            bad=record(name);bad['budget']['estimated']=True;self.assertEqual(assess(bad)['status'],'inconclusive')

    def test_design_and_closed_family_contracts_stay_distinct(self):
        for name in ['csv-record','ttl-cache']:
            plan=design(name);self.assertTrue(validate_design(plan));self.assertEqual(plan['minimum_final_source_tests'],2)
            self.assertIn('Preserve README.md, Cargo.toml and tests/public.rs',prompt_for(name))
            bad=copy.deepcopy(plan);bad['minimum_final_source_tests']=1
            with self.assertRaises(ValueError):validate_design(bad)
        old=accepted();old['final_text']='An explanation without the required old marker.'
        self.assertEqual(classify(old),'rejected')
        self.assertEqual(classify(old,None),'inconclusive')
