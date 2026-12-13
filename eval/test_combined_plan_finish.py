"""Actual ARM64 Standard protocol, synthetic inference, no command executor."""
import json
import os
from pathlib import Path
import tempfile
import time
import unittest

from container_worker import Docker, Workspace, run_child
from probe_workflow_dogfood import reply


@unittest.skipUnless(os.environ.get('HRNS_CONTAINER_WORKER_IMAGE') and os.environ.get('HRNS_CONTAINER_HELPER_IMAGE'),
                     'explicit immutable worker/helper images required')
class CombinedPlanFinishTests(unittest.TestCase):
    def test_final_plan_and_partial_handoff_use_one_call_and_preserve_memory(self):
        with tempfile.TemporaryDirectory(prefix='hrns-combined-finish-') as temporary:
            directory=Path(temporary);seed=directory/'source';seed.mkdir()
            (seed/'README.md').write_text('Synthetic task.\n')
            workspace=Workspace(Docker(),os.environ['HRNS_CONTAINER_HELPER_IMAGE'],directory)
            calls=0
            try:
                workspace.seed(seed)
                def complete(body):
                    nonlocal calls
                    calls+=1
                    self.assertIn('SELECTED_PARENT_MEMORY',json.dumps(body))
                    tools={tool['name']:tool for group in body.get('tools',[]) for tool in group.get('tools',[])}
                    self.assertEqual(tools['plan']['parameters']['properties']['finish'],tools['finish']['parameters'])
                    if calls==1:
                        return reply('plan',dict(items=[dict(id='external',description='Parent work',status='in_progress')]))
                    self.assertEqual(calls,2)
                    self.assertEqual(set(tools),{'plan','finish'})
                    return reply('plan',dict(items=[dict(id='external',description='Parent work',status='blocked',
                        evidence='External authority remains with parent.')],finish=dict(status='partial',
                        reason_code='parent_work_remains',summary='No behavioral acceptance claimed.',
                        handoff='Continue the external work with the selected memory.',changed_paths=[])))
                result=run_child(workspace,os.environ['HRNS_CONTAINER_WORKER_IMAGE'],
                    dict(version=1,id='combined',invocation_id='one',objective='Return a bounded honest handoff.',
                         memory=['SELECTED_PARENT_MEMORY'],capabilities=dict(write=False,exec=False)),complete,
                    deadline=time.monotonic()+30,config_overrides=dict(max_requests=2,max_total_tokens=1000,max_subagents=0))
                self.assertTrue(result['cleanup_confirmed']);self.assertEqual(result['transport']['exit_code'],0)
                task=result['transport']['task_result']
                self.assertEqual(task['status'],'partial');self.assertEqual(task['reason_code'],'parent_work_remains')
                self.assertEqual(task['usage']['requests'],2);self.assertTrue(task['usage']['usage_complete'])
                self.assertFalse(task['usage']['estimated']);self.assertEqual(task['effects'],[])
                self.assertEqual(task['handoff'],'Continue the external work with the selected memory.')
            finally:workspace.close()
            self.assertTrue(workspace.closed)


if __name__=='__main__':unittest.main()
