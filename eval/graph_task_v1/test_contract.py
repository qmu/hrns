import copy,unittest
from frame_task_v1.comparison import classify,design,stable_hash,validate_design
from frame_task_v1.frontends import prompt_for
from frame_task_v1.test_comparison import accepted
from .oracle import task,seed,REPORT_POLICY
from .contract import assess


def record():
    value=accepted('hrns');value.update(task_name='graph-build',task_sha256=stable_hash(task()),report_policy=REPORT_POLICY,
        final_source_test_counts=[2],final_text='Implemented dependency rounds and checked strict parsing. Two local tests passed.')
    return value


class GraphContract(unittest.TestCase):
    def test_new_identity_and_explanatory_report_with_all_operational_gates(self):
        value=record();self.assertEqual(classify(value,None),'accepted')
        self.assertEqual(assess(value)['exact_text_format'],'not_requested')
        self.assertEqual(assess(value)['report_semantic_truth'],'not_assessed')
        for key in ['independent_grade_accepted','public_inputs_preserved','native_completed']:
            bad=record();bad[key]=False;self.assertEqual(classify(bad,None),'rejected')
        for key,value in [('final_source_test_counts',[]),('final_source_test_counts',[True]),('final_text',''),
            ('final_text','x'*16385),('final_text','  '),('final_text','\ud800'),('candidate_exit_code',False),('timed_out',True)]:
            bad=record();bad[key]=value;self.assertEqual(classify(bad,None),'rejected')

    def test_closed_family_cannot_silently_take_new_acceptance_rule(self):
        old=accepted();old['final_text']='Explanation before the required marker.'
        self.assertEqual(classify(old),'rejected');self.assertEqual(classify(old,None),'inconclusive')
        for key in ['task_name','task_sha256','report_policy']:
            bad=record();bad.pop(key);self.assertEqual(classify(bad,None),'inconclusive')
        for key in ['cleanup_confirmed','runtime_unchanged','client_usage_reconciles']:
            bad=record();bad[key]=False;self.assertEqual(classify(bad,None),'inconclusive')
        bad=record();bad['budget']['estimated']=True;self.assertEqual(classify(bad,None),'inconclusive')

    def test_fixed_design_seed_and_prompt_match_the_new_task(self):
        plan=design('graph-build');self.assertTrue(validate_design(plan))
        self.assertEqual(plan['kind'],'native_graph_comparison_v1');self.assertEqual(plan['minimum_final_source_tests'],1)
        self.assertEqual(len(task()['cases']),118);self.assertEqual(set(seed()),{'README.md','Cargo.toml','src/lib.rs'})
        self.assertIn('No exact final-text marker',prompt_for('graph-build'))
        self.assertNotIn('tests/public.rs',prompt_for('graph-build'))
        for mutate in [lambda p:p.pop('completion_marker'),lambda p:p.update(minimum_final_source_tests=0),lambda p:p.update(report_policy='ignore_report')]:
            bad=copy.deepcopy(plan);mutate(bad)
            with self.assertRaises(ValueError):validate_design(bad)


class GraphFixtures(unittest.TestCase):
    def test_scripted_reference_includes_behavioral_tests(self):
        from .qualify import reference
        source=reference()
        self.assertEqual(source.count('#[test]'),2)
        self.assertIn('rounds_and_cycle_refusal',source)
        self.assertIn('strict_boundaries_and_idempotent_edges',source)

    def test_protected_readme_and_manifest(self):
        import tempfile,json
        from pathlib import Path
        from unittest.mock import patch
        from .oracle import grade_submission
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'README.md').write_text(seed()['README.md'])
            for manifest,readme,expected in [(True,True,True),(True,False,False),(False,True,False)]:
                (root/'README.md').write_text(seed()['README.md'] if readme else 'changed')
                with patch('graph_task_v1.oracle.grade_graph',return_value=dict(accepted=True,manifest_unchanged=manifest)):
                    result=grade_submission('graph-build',root,root,'unused','unused')
                self.assertIs(result['accepted'],expected)
                self.assertEqual(json.loads((root/'workflow-grade.json').read_text()),result)
