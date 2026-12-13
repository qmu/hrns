"""Actual ARM64 Standard, synthetic inference/executor metadata only."""
import json
import os
from pathlib import Path
import tempfile
import time
import unittest

from container_worker import Docker, Workspace, run_child
from probe_workflow_dogfood import reply
from run_child_development import action_metadata
from execution_observation import ExecutionObservation


@unittest.skipUnless(os.environ.get('HRNS_CONTAINER_WORKER_IMAGE') and os.environ.get('HRNS_CONTAINER_HELPER_IMAGE'),
                     'explicit immutable worker/helper images required')
class StaticFeedbackTests(unittest.TestCase):
    def test_compile_advice_is_observed_then_cleared_without_changing_task_protocol(self):
        with tempfile.TemporaryDirectory(prefix='hrns-static-feedback-') as temporary:
            directory=Path(temporary);seed=directory/'source';seed.mkdir()
            (seed/'src').mkdir();(seed/'src/lib.rs').write_text('pub fn value()->u8 { 1 }\n')
            workspace=Workspace(Docker(),os.environ['HRNS_CONTAINER_HELPER_IMAGE'],directory)
            calls=[];commands=[];execution_observation=ExecutionObservation()
            try:
                workspace.seed(seed)
                def complete(body):
                    calls.append(body)
                    note='The last command compiled or statically checked'
                    visible=note in json.dumps(body)
                    self.assertEqual(action_metadata(body,{})['static_check_feedback_text_visible'],visible)
                    if len(calls)==1:
                        self.assertFalse(visible)
                        return reply('exec',dict(argv=['rustc','--crate-type','lib','src/lib.rs']))
                    if len(calls)==2:
                        self.assertTrue(visible)
                        return reply('exec',dict(argv=['/build/probe']))
                    self.assertEqual(len(calls),3);self.assertFalse(visible)
                    return reply('finish',dict(status='partial',reason_code='synthetic_execution_only',
                        summary='Observed controlled execution metadata; no real behavior claim.',
                        handoff='Parent work remains.',changed_paths=[]))
                def execute(body):
                    commands.append(body['argv'])
                    record=execution_observation.begin(body)
                    receipt=dict(exit_code=0,stdout='controlled receipt',stderr='',timed_out=False,
                                 truncated=False,cleanup_confirmed=True)
                    execution_observation.returned(record,receipt)
                    return receipt
                result=run_child(workspace,os.environ['HRNS_CONTAINER_WORKER_IMAGE'],
                    dict(version=1,id='static-check',invocation_id='one',objective='Controlled compile advice probe.',
                         memory=['STATIC_PARENT_CONTEXT'],capabilities=dict(write=True,exec=True)),complete,
                    deadline=time.monotonic()+30,execute_callback=execute,
                    config_overrides=dict(max_requests=4,max_total_tokens=1000,max_subagents=0))
                task=result['transport']['task_result']
                self.assertTrue(result['cleanup_confirmed']);self.assertEqual(result['transport']['exit_code'],0)
                self.assertEqual(task['status'],'partial');self.assertEqual(task['usage']['requests'],3)
                self.assertTrue(task['usage']['usage_complete']);self.assertFalse(task['usage']['estimated'])
                self.assertEqual(len(commands),2)
                self.assertTrue(execution_observation.report['complete'])
                self.assertEqual([r['command_family'] for r in execution_observation.report['executions']],
                                 ['rustc','other'])
                self.assertTrue(all(r['receipt']=='returned' for r in execution_observation.report['executions']))
                if os.environ.get('HRNS_STATIC_FEEDBACK_OUTPUT'):
                    with Path(os.environ['HRNS_STATIC_FEEDBACK_OUTPUT']).open('x') as f:
                        json.dump(dict(result=result,model_requests=len(calls),executor_requests=len(commands),
                                       real_model_requests=0,compile_notice_seen=True,notice_cleared=True),f,indent=2)
            finally:workspace.close()
            self.assertTrue(workspace.closed)


if __name__=='__main__':unittest.main()
