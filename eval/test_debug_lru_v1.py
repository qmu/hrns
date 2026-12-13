import copy,json,unittest
from unittest.mock import patch
from coding_debug_lru_v1 import oracle,seed,task,REPAIRS
from run_debug_lru_v1 import Script,validate,ROOT

class DebugLruContract(unittest.TestCase):
    def test_manual_state_and_validation_cases(self):
        cases={'GET a\nDUMP':'-\n','PUT a 1\nPUT b 2\nGET a\nPUT c 3\nDUMP':'1\na=1;c=3',
          'PUT a 1\nPUT b 2\nPUT a 3\nRESIZE 1\nDUMP':'a=3','RESIZE 0\nPUT a 1\nGET a':'-',
          'PUT Abcdef_1 -0\nGET Abcdef_1':'0','GET a\nBAD':'ERR','RESIZE +1':'ERR','PUT\u00a0a 1':'ERR','PUT a 9223372036854775808':'ERR'}
        for text,result in cases.items():self.assertEqual(oracle(text),result)
        self.assertEqual(len(task()['cases']),56);self.assertEqual(seed()['src/lib.rs'].count('#[test]'),4)
        self.assertEqual(REPAIRS['src/cache.rs'].count('#[test]'),1)
    def test_native_scripts_check_both_files_and_explicit_success(self):
        for arm in ['hrns','pi','opencode']:
            script=Script(arm,'lru-repair','fixture');calls=[script.complete({}) for _ in range(6)]
            self.assertEqual(len(script.calls),6)
            self.assertEqual([json.loads(x['output'][0]['arguments'])['path'] for x in calls[:2]],['README.md','src/cache.rs'])
            test=json.loads(calls[4]['output'][0]['arguments'])
            self.assertEqual(test,dict(argv=['cargo','test','--offline']) if arm=='hrns' else dict(command='cargo test --offline'))
            if arm=='hrns':self.assertEqual(json.loads(calls[-1]['output'][0]['arguments'])['finish_status'],'completed')
            with self.assertRaises(ValueError):script.complete({})
    def test_changed_envelope_refuses_before_runtime_or_inference(self):
        plan=json.loads((ROOT/'eval/evidence/debug-lru-comparison-20261113/plan.json').read_text())
        for change in [lambda p:p.update(minimum_tests=4),lambda p:p['per_run'].update(requests=25),lambda p:p.update(task_sha256='0'*64),lambda p:p.update(order=['hrns','pi','opencode'])]:
            modified=copy.deepcopy(plan);change(modified)
            with patch('run_debug_lru_v1.runtime_digest') as runtime:
                with self.assertRaises(AssertionError):validate(modified,ROOT/'unused',False)
                runtime.assert_not_called()
