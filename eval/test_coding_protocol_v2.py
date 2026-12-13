import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import coding_protocol_v2 as v2
from frame_task_v1.task_registry import selected,comparison_profile
from four_client_acceptance import contract
from frame_task_v1.comparison import stable_hash

ROOT=Path(__file__).resolve().parents[1]
class ProtocolV2(unittest.TestCase):
    def test_old_tasks_and_seeds_match_frozen_registration_and_new_cases_are_identical(self):
        frozen=json.loads((ROOT/'eval/evidence/native-selected-v2-registration-20261117/plan.json').read_text())['task_inputs']
        import hashlib
        for alias,base in v2.ALIASES.items():
            old,_,_=selected(base);new,_,_=selected(alias)
            self.assertEqual(stable_hash(old.task()),frozen[base]['acceptance']['task_sha256'])
            self.assertEqual({p:hashlib.sha256(s.encode()).hexdigest() for p,s in old.seed().items()},frozen[base]['seed_sha256'])
            self.assertEqual(new.task()['cases'],old.task()['cases'])
            files=new.seed();protocol=files.pop('EVALUATION.md');self.assertEqual(files,old.seed())
            self.assertIn('byte-for-byte unchanged',protocol);self.assertIn('NEW tests/*.rs',protocol)
            self.assertIn('standalone foreground command',protocol)
            self.assertNotEqual(contract(alias,64,2000000)['task_sha256'],contract(base,64,2000000)['task_sha256'])
            self.assertEqual(comparison_profile(alias)['minimum_final_source_tests'],comparison_profile(base)['minimum_final_source_tests'])
            self.assertEqual(comparison_profile(alias)['required_prompt'],v2.PROMPT)
            self.assertNotIn('required_prompt',comparison_profile(base))
    def test_grader_preserves_original_failure_and_separately_checks_protocol_files(self):
        original=selected('frame-repair');base_result=dict(measured=True,accepted=True,functional_accepted=True,protected_inputs=True)
        def grade(*args):Path(args[2]).mkdir();return copy.deepcopy(base_result)
        with patch('frame_task_v1.task_registry.selected',return_value=(original[0],grade,None)):
            oracle,grader,_=v2.selected('frame-repair-protocol-v2')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'work';root.mkdir()
            for name,text in oracle.seed().items():
                p=root/name;p.parent.mkdir(exist_ok=True);p.write_text(text)
            def run(label):return grader('frame-repair-protocol-v2',root,Path(tmp)/label,'image','docker')
            self.assertTrue(run('normal')['accepted'])
            (root/'EVALUATION.md').write_text('changed')
            result=run('changed');self.assertFalse(result['accepted']);self.assertTrue(result['functional_accepted'])
            self.assertFalse(result['protocol_protected_files']['EVALUATION.md'])
            (root/'EVALUATION.md').unlink();(root/'EVALUATION.md').symlink_to(root/'README.md')
            self.assertFalse(run('symlink')['accepted'])
            (root/'EVALUATION.md').unlink();(root/'EVALUATION.md').write_text(oracle.seed()['EVALUATION.md'])
            base_result.update(accepted=False,protected_inputs=False)
            self.assertFalse(run('original-failure')['accepted'])
    def test_new_protocol_refuses_missing_common_prompt_before_any_execution(self):
        from native_coding_trial import _execute
        slot=dict(task='frame-repair-protocol-v2',client='hrns',repeat=1)
        with tempfile.TemporaryDirectory() as tmp,patch('native_coding_trial.cell') as execute:
            root=Path(tmp)
            with self.assertRaisesRegex(ValueError,'registered common prompt'):
                _execute(slot,root/'out',{},root/'wallet',contract(slot['task'],64,2000000),run_id='one',verify=lambda:True,mode='synthetic')
            execute.assert_not_called();self.assertEqual(list(root.iterdir()),[])
    def test_unknown_protocol_names_are_not_dynamic_imports(self):
        for name in ('frame-repair-protocol-v3','../frame-repair-protocol-v2'):
            with self.assertRaises(ValueError):v2.selected(name)

if __name__=='__main__':unittest.main()
