import copy
import contextlib
import io
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

import run_native_reference as runner
from hard_tasks import TASKS, fingerprint
import unittest

from run_native_reference import reference_qualified


class ReferenceQualificationTests(unittest.TestCase):
    def valid(self):
        return dict(passed=False,gateway_cleanup_confirmed=True,native_server_cleanup_confirmed=True,
                    capture_cleanup_confirmed=True,binary_unchanged=True,runtime_tools_unchanged=True,
                    budget=dict(requests=3,tokens=7000,estimated=False),grading=dict(decision='fail'),
                    model_evidence=dict(all_requests_match=True,expected_requests=3),
                    route_evidence=dict(all_requests_match=True,expected_requests=3))

    def test_scored_failure_does_not_allow_retry_but_does_not_block_control(self):
        self.assertTrue(reference_qualified(self.valid()))

    def test_missing_measurement_or_cleanup_stops_next_case(self):
        valid=self.valid()
        for key in ('gateway_cleanup_confirmed','native_server_cleanup_confirmed','capture_cleanup_confirmed',
                    'binary_unchanged','runtime_tools_unchanged'):
            changed=copy.deepcopy(valid);changed[key]=False
            self.assertFalse(reference_qualified(changed),key)
        for section,key,value in [('budget','estimated',True),('budget','requests',True),
                                  ('budget','requests',0),('budget','tokens',None),
                                  ('grading','decision','inconclusive'),
                                  ('model_evidence','all_requests_match',None),
                                  ('route_evidence','expected_requests',2)]:
            changed=copy.deepcopy(valid);changed[section][key]=value
            self.assertFalse(reference_qualified(changed),(section,key))
        valid['error_type']='TimeoutError'
        self.assertFalse(reference_qualified(valid))


class ReferencePreflightTests(unittest.TestCase):
    def test_unsupported_second_scenario_is_rejected_before_first_model_call(self):
        ordinary=next(t for t in TASKS if t['id']=='diagnose-restraint-no-change')
        narrow=next(t for t in TASKS if t['family']=='narrow-context')
        plan=dict(kind='native_opencode_hard_reference',tasks=[ordinary['id'],narrow['id']],
                  model='gpt-6-luna',max_requests_per_task=12,token_threshold_per_task=48000,
                  wall_seconds_per_task=180,opencode='unused',opencode_sha256='hash',
                  launcher='unused',launcher_sha256='hash',source_sha256={},
                  task_sha256={t['id']:fingerprint(t) for t in (ordinary,narrow)})
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);path=root/'plan.json';path.write_text(json.dumps(plan))
            errors=io.StringIO()
            with patch('sys.argv',['run_native_reference','--plan',str(path),'--output',str(root/'report.json')]), \
                 patch.object(runner,'fingerprint',return_value='hash'), \
                 patch.object(runner,'run_task') as execute, \
                 patch.object(runner.tempfile,'mkdtemp') as create, \
                 contextlib.redirect_stderr(errors), self.assertRaises(SystemExit):
                runner.main()
            execute.assert_not_called();create.assert_not_called()
            self.assertIn('native reference scenario supervisor required',errors.getvalue())
