import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import platform
from run_coding_comparison_v1 import Script,finished,validate,run,ROOT

class ComparisonContract(unittest.TestCase):
    def test_codex_completion_and_synthetic_envelopes_are_valid(self):
        from probe_codex_coding_cell import CodexScript,OPAQUE
        self.assertTrue(finished('codex',[dict(type='turn.completed')]))
        self.assertFalse(finished('codex',[dict(type='turn.completed'),dict(type='turn.failed')]))
        script=CodexScript('codex','intervals','fixture')
        for n in range(4):
            body={'input':[] if n==0 else [{'type':'reasoning','encrypted_content':OPAQUE}]}
            response=script.complete(body)
            self.assertIsInstance(response['id'],str)
            self.assertEqual(response['model'],'fixture')
            self.assertEqual(response['status'],'completed')
        self.assertEqual(response['output'][0]['type'],'message')

    def test_script_provides_meaningful_tests_and_direct_hrns_check(self):
        for task in ['intervals','ledger']:
            script=Script('hrns',task,'fixture')
            script.complete({})
            source=json.loads(script.complete({})['output'][0]['arguments'])['content']
            self.assertEqual(source.count('#[test]'),2)
            command=json.loads(script.complete({})['output'][0]['arguments'])
            self.assertEqual(command['argv'],['cargo','test','--offline'])
            self.assertEqual(script.complete({})['output'][0]['name'],'plan')
            with self.assertRaises(ValueError):script.complete({})

    def test_native_final_states_are_not_interchangeable(self):
        self.assertTrue(finished('hrns',[dict(event=dict(type='done',status='answered'))]))
        self.assertFalse(finished('hrns',[dict(event=dict(type='done',status='partial'))]))
        self.assertFalse(finished('pi',[dict(type='agent_end'),dict(type='message_end',message=dict(role='assistant',stopReason='length'))]))
        self.assertFalse(finished('opencode',[dict(type='step_finish',part=dict(reason='tool-calls'))]))
        self.assertFalse(finished('opencode',[dict(type='step_finish',part=dict(reason='stop')),dict(type='error')]))

    def test_mismatched_caps_refuse_before_run_directory_or_inference(self):
        plan=dict(kind='linux_coding_microcomparison_v1',model='gpt-6-luna',per_run=dict(requests=25,tokens=2000000,micro_usd=5000000))
        with tempfile.TemporaryDirectory() as directory:
            output=Path(directory)/'run'
            with self.assertRaises(AssertionError):run(plan,ROOT/'unused-plan.json',output,False)
            self.assertFalse(output.exists())


class EvidenceContract(unittest.TestCase):
    def test_missing_command_cleanup_and_abnormal_broker_are_inconclusive(self):
        from run_coding_comparison_v1 import uncertain
        valid=dict(unresolved=0,drained=True,candidate_cleanup_confirmed=True,workspace_cleanup_confirmed=True,bridge_stopped=True)
        self.assertFalse(uncertain(valid))
        self.assertTrue(uncertain(dict(valid,commands=[dict(request={})])))
        self.assertTrue(uncertain(dict(valid,broker_exit=1)))
        self.assertTrue(uncertain(dict(valid,unresolved=1)))
        self.assertTrue(uncertain(dict(valid,native_outcome_unknown=True)))
        self.assertFalse(uncertain(dict(valid,native_outcome_unknown=False)))

    def test_zero_tests_shell_chains_and_failed_checks_do_not_complete_testing(self):
        from run_coding_comparison_v1 import observed_tests
        result=dict(exit_code=0,cleanup_confirmed=True,timed_out=False,truncated=False,stdout='test result: ok. 2 passed; 0 failed; 0 ignored;\n')
        command=dict(request=dict(argv=['cargo','test','--offline']),result=result)
        self.assertEqual(observed_tests([command]),[2])
        self.assertEqual(observed_tests([dict(command,result=dict(result,stdout='test result: ok. 0 passed; 0 failed;'))]),[])
        self.assertEqual(observed_tests([dict(command,result=dict(result,exit_code=1))]),[])
        self.assertEqual(observed_tests([dict(command,request=dict(argv=['/bin/busybox','sh','-c','cargo test --offline; echo forged']))]),[])
