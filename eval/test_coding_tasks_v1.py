import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from coding_tasks_v1 import intervals,ledger,task
from qualify_coding_tasks_v1 import decode_output,grade

class TaskSemantics(unittest.TestCase):
    def test_union_touching_empty_extremes_and_late_error(self):
        for text,expected in [('3,5\n1,3','1,5'),('1,1',''),('-9223372036854775808,9223372036854775807','-9223372036854775808,9223372036854775807'),('1,3\nBAD','ERR')]:
            self.assertEqual(intervals(text),expected)

    def test_ledger_replay_is_numeric_and_conflict_invalidates_everything(self):
        self.assertEqual(ledger('x a +01\nx a 1\ny a -1'),'a=0')
        self.assertEqual(ledger('x a 1\nx b 1'),'ERR')
        self.assertEqual(ledger('x a 9223372036854775807\ny a 1\nz a -1'),'ERR')

    def test_ascii_contract_and_frozen_deterministic_cases(self):
        for fn,text in [(intervals,'１,2'),(intervals,'\u00a01,2'),(ledger,'x a １'),(ledger,'x\u00a0a 1')]:self.assertEqual(fn(text),'ERR')
        for name,count in [('intervals',32),('ledger',33)]:
            self.assertEqual(task(name),task(name));self.assertEqual(len(task(name)['cases']),count)

class GraderClosure(unittest.TestCase):
    def test_invalid_utf8_hex_whitespace_and_odd_digits_refused(self):
        for value in ['ff\n','4f4b \n','4F4B\n','f\n','hello\n']:self.assertIsNone(decode_output(value))
        self.assertEqual(decode_output('4f4b\n\n'),['OK',''])

    def test_exit_quality_completeness_and_cleanup_are_independent_gates(self):
        good=dict(exit_code=0,stdout='4f4b\n',stderr='',cleanup_confirmed=True,timed_out=False,truncated=False)
        cases=[({},True),({'cleanup_confirmed':False},False),({'timed_out':True},False),({'truncated':True},False),
               ({'exit_code':65},False),({'stdout':''},False),({'stdout':'4f4b\n4f4b\n'},False),({'stdout':'4f4b \n'},False)]
        for change,accepted in cases:
            with tempfile.TemporaryDirectory() as directory:
                root=Path(directory);result=dict(good,**change)
                with patch('qualify_coding_tasks_v1.execute',return_value=result) as execute:
                    observed=grade(dict(cases=[('input','OK')]),root,root/'record','pinned','/docker')
                    self.assertEqual(observed['accepted'],accepted)
                    self.assertTrue(execute.call_args.kwargs['workspace_read_only'])
                    self.assertEqual(execute.call_args.kwargs['build_mib'],32)
                    self.assertNotIn('OK',execute.call_args.args[3])

class SubmissionContract(unittest.TestCase):
    def test_manifest_is_an_acceptance_gate(self):
        from coding_tasks_v1 import seed
        from qualify_coding_tasks_v1 import grade_submission,RUST_DRIVER
        self.assertIn('let entry: fn(&str) -> String = subject::run;',RUST_DRIVER)
        for manifest,accepted in [(seed('intervals')['Cargo.toml'],True),('changed',False),(None,False)]:
            with tempfile.TemporaryDirectory() as directory:
                root=Path(directory)
                if manifest is not None:(root/'Cargo.toml').write_text(manifest)
                with patch('qualify_coding_tasks_v1.grade',return_value=dict(measured=True,accepted=True)):
                    record=root/'record';record.mkdir()
                    result=grade_submission('intervals',root,record,'image','docker')
                self.assertEqual(result['accepted'],accepted)
                self.assertTrue(result['functional_accepted'])
