import copy,unittest
from four_client_acceptance import contract,assess,MINIMUM_TESTS,VALIDITY
from frame_task_v1.comparison import stable_hash,classify

def valid(name='frame-repair'):
    plan=contract(name,64,2000000)
    row=dict(acceptance_contract_sha256=stable_hash(plan),task_name=name,task_sha256=plan['task_sha256'],
        budget=dict(requests=2,tokens=200,estimated=False,halted=False),settlements=2,unresolved_requests=0,
        final_source_test_counts=[MINIMUM_TESTS[name]],final_text='修正し、最終ソースの検査を実行しました。',
        independent_grade_accepted=True,independent_grade_measured=True,independent_functional_accepted=True,grading_transport_verified=True,public_inputs_preserved=True,native_completed=True,candidate_exit_code=0,
        timed_out=False,oom_killed=False,output_truncated=False,**dict.fromkeys(VALIDITY,True))
    return plan,row

class Acceptance(unittest.TestCase):
    def test_every_family_accepts_native_completion_without_magic_report_words(self):
        for name in MINIMUM_TESTS:
            plan,row=valid(name);self.assertEqual(assess(row,plan)['status'],'accepted')
            row['final_text']='Implemented and checked.';self.assertEqual(assess(row,plan)['status'],'accepted')
    def test_functional_quality_is_separate_from_composite_grade_and_unknowns(self):
        plan,row=valid()
        row.update(independent_grade_accepted=False,public_inputs_preserved=False)
        result=assess(row,plan)
        self.assertEqual(result['status'],'rejected')
        self.assertTrue(result['components']['functional_correctness'])
        self.assertFalse(result['components']['independent_grade_contract'])
        self.assertFalse(result['components']['protected_inputs'])
        for value in (None,1,'true'):
            changed=copy.deepcopy(row);changed['independent_functional_accepted']=value
            result=assess(changed,plan)
            self.assertEqual(result['status'],'inconclusive')
            self.assertIsNone(result['components']['functional_correctness'])
        row.update(independent_grade_accepted=True,public_inputs_preserved=True,independent_functional_accepted=False)
        self.assertEqual(assess(row,plan)['status'],'rejected')
        row['independent_grade_measured']=False
        result=assess(row,plan)
        self.assertEqual(result['status'],'inconclusive')
        self.assertIsNone(result['components']['functional_correctness'])
        old=copy.deepcopy(plan);old['kind']='four_client_acceptance_v2'
        with self.assertRaises(ValueError):assess(row,old)

    def test_parent_usage_is_authoritative_sdk_aggregate_is_supplementary(self):
        plan,row=valid();row['client_usage_reconciles']=False
        self.assertEqual(assess(row,plan)['status'],'accepted')
        row['parent_usage_reconciles']=False
        self.assertEqual(assess(row,plan)['status'],'inconclusive')
    def test_failures_unknown_usage_and_missing_identity_cannot_pass(self):
        plan,row=valid()
        for key,value,status in [('native_completed',False,'rejected'),('final_source_test_counts',[0],'rejected'),
            ('final_text','','rejected'),('public_inputs_preserved',False,'rejected'),('unresolved_requests',1,'inconclusive'),
            ('settlements',1,'inconclusive'),('acceptance_contract_sha256','old','inconclusive')]:
            changed=copy.deepcopy(row);changed[key]=value
            self.assertEqual(assess(changed,plan)['status'],status,key)
    def test_old_contract_and_result_are_not_regraded(self):
        plan,row=valid();row['client_usage_reconciles']=True
        self.assertEqual(classify(row),'rejected')
        self.assertEqual(assess(row,plan)['status'],'accepted')
        row.pop('acceptance_contract_sha256');self.assertEqual(assess(row,plan)['status'],'inconclusive')
        changed=copy.deepcopy(plan);changed['minimum_final_source_tests']=0
        with self.assertRaises(ValueError):assess(row,changed)

if __name__=='__main__':unittest.main()
