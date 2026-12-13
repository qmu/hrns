"""Real backend and Responses-history diagnostics, without upstream inference."""
import json
import os
from pathlib import Path
import tempfile
import time
import unittest

from container_worker import Docker, Workspace, run_child
from executor import docker_execution_memory
from run_child_development import supplied_memory_visible
from unittest.mock import Mock, patch
import run_child_development as development
from hard_tasks import TASKS


@unittest.skipUnless(os.environ.get('HRNS_CONTAINER_WORKER_IMAGE') and os.environ.get('HRNS_CONTAINER_HELPER_IMAGE'),
                     'explicit worker/helper images required')
class ExecutionEnvironmentTests(unittest.TestCase):
    def test_recursive_listing_survives_intervening_read_in_model_history(self):
        with tempfile.TemporaryDirectory(prefix='hrns-history-') as temporary:
            directory=Path(temporary);source=directory/'source';source.mkdir()
            (source/'README.md').write_text('Synthetic documentation.\n')
            (source/'src').mkdir();(source/'src/example.rs').write_text('pub fn answer() -> u32 { 42 }\n')
            (source/'docs').mkdir();(source/'docs/run.md').write_text('Synthetic reference.\n')
            workspace=Workspace(Docker(),os.environ['HRNS_CONTAINER_HELPER_IMAGE'],directory)
            count=0
            expected=['README.md','docs/run.md','src/example.rs']
            def complete(body):
                nonlocal count
                count+=1
                results=[json.loads(item['output']) for item in body['input']
                         if item.get('type')=='function_call_output' and item.get('call_id') in ('one','three')]
                self.assertEqual(len(results),0 if count==1 else 1 if count<4 else 2)
                for result in results:
                    self.assertEqual(result,dict(paths=expected,truncated=False))
                name,args,identity=[('list',{},'one'),('read',dict(path='README.md'),'two'),
                                    ('list',{},'three'),('finish',dict(status='completed',reason_code='offline_fixture',
                                     summary='Observed complete recursive listings.',handoff='',changed_paths=[]),'four')][count-1]
                return dict(status='completed',output=[dict(type='function_call',name=name,call_id=identity,
                            arguments=json.dumps(args))],usage=dict(total_tokens=7))
            try:
                workspace.seed(source)
                task=dict(version=1,id='history',invocation_id='one',objective='Offline tool history check.',
                          capabilities=dict(write=False,exec=False))
                result=run_child(workspace,os.environ['HRNS_CONTAINER_WORKER_IMAGE'],task,complete,
                                 deadline=time.monotonic()+30)
                self.assertTrue(result['cleanup_confirmed'])
                self.assertEqual(result['transport']['exit_code'],0)
                self.assertEqual(result['transport']['task_result']['status'],'completed')
                self.assertEqual(count,4)
            finally:
                workspace.close()
            self.assertTrue(workspace.closed)

    def test_registered_runner_context_is_opt_in_and_observed_before_callback(self):
        context=docker_execution_memory(workspace_executable=True)
        task=next(t for t in TASKS if t['id']=='diagnose-restraint-no-change')
        for profile in (None,'docker_workspace_v1'):
            with self.subTest(profile=profile), tempfile.TemporaryDirectory(prefix='hrns-context-runner-') as temporary:
                outer=self
                class Bridge:
                    def __init__(self,*args):self.action_trace=[];self.last_error_kind=None
                    def complete(self,body):
                        outer.assertEqual(supplied_memory_visible(body,context),profile is not None)
                        self.action_trace.append({'synthetic':True})
                        return dict(status='completed',output=[dict(type='function_call',name='finish',call_id='finish',
                            arguments=json.dumps(dict(status='completed',reason_code='synthetic',
                                summary='Synthetic parent context observation.',handoff='',changed_paths=[])))],
                            usage=dict(total_tokens=7))
                    def close(self):pass
                plan=dict(docker='/usr/local/bin/docker',worker_image=os.environ['HRNS_CONTAINER_WORKER_IMAGE'],
                          helper_image=os.environ['HRNS_CONTAINER_HELPER_IMAGE'],rust_image=os.environ['HRNS_CONTAINER_HELPER_IMAGE'],
                          native_controller='unused',model='synthetic',max_requests_per_task=12,
                          token_threshold_per_task=48000,wall_seconds_per_task=30,execution_context_profile=profile)
                with patch.object(development,'NativeBridge',Bridge), \
                     patch.object(development,'read_receipt',return_value=dict(requests=1,tokens=7,estimated=False)), \
                     patch.object(development,'model_completion_evidence',return_value=dict(all_requests_match=True)), \
                     patch.object(development,'attempted_route_evidence',return_value=dict(all_requests_match=True)):
                    report=development.run_task(plan,task,Path(temporary)/'run')
                self.assertTrue(report['passed'],report)
                self.assertTrue(report['controller_cleanup_confirmed'])
                self.assertTrue(report['workspace_cleanup_confirmed'])
                if profile:self.assertTrue(report['execution_context_observed'])
                else:self.assertNotIn('execution_context_observed',report)

    def test_parent_context_is_visible_but_cannot_grant_execution(self):
        with tempfile.TemporaryDirectory(prefix='hrns-context-authority-') as temporary:
            directory=Path(temporary);source=directory/'source';source.mkdir()
            workspace=Workspace(Docker(),os.environ['HRNS_CONTAINER_HELPER_IMAGE'],directory)
            context=docker_execution_memory(workspace_executable=True)
            execute=Mock(side_effect=AssertionError('execution must remain unavailable'))
            calls=0
            def complete(body):
                nonlocal calls
                calls+=1
                self.assertTrue(supplied_memory_visible(body,context))
                definitions=[tool for group in body.get('tools',[]) for tool in group.get('tools',[])]
                self.assertNotIn('exec',[tool['name'] for tool in definitions])
                if calls==1:
                    name,args='exec',dict(argv=['sh','-c','touch must-not-exist'])
                else:
                    errors=[item['output'] for item in body['input']
                            if item.get('type')=='function_call_output' and item.get('call_id')=='call-1']
                    self.assertEqual(len(errors),1)
                    self.assertIn('unknown tool',errors[0])
                    name,args='finish',dict(status='partial',reason_code='permission_denied',
                        summary='Execution was not granted.',handoff='',changed_paths=[])
                return dict(status='completed',output=[dict(type='function_call',name=name,call_id=f'call-{calls}',
                            arguments=json.dumps(args))],usage=dict(total_tokens=7))
            try:
                workspace.seed(source)
                task=dict(version=1,id='context',invocation_id='one',objective='Observe denied execution.',
                          memory=[context],capabilities=dict(write=False,exec=False))
                result=run_child(workspace,os.environ['HRNS_CONTAINER_WORKER_IMAGE'],task,complete,
                                 deadline=time.monotonic()+30,execute_callback=execute)
                self.assertTrue(result['cleanup_confirmed'])
                self.assertEqual(result['transport']['exit_code'],0)
                self.assertEqual(result['transport']['task_result']['status'],'partial')
                self.assertEqual(result['transport']['task_result']['effects'],[])
                self.assertEqual(calls,2)
                execute.assert_not_called()
            finally:
                workspace.close()
            self.assertTrue(workspace.closed)

    @unittest.skipUnless(os.environ.get('HRNS_RUST_GRADER_IMAGE'),'explicit pinned Rust tool image required')
    def test_actual_tool_service_workspace_execution_and_temporary_lifetime(self):
        with tempfile.TemporaryDirectory(prefix='hrns-exec-context-') as temporary:
            directory=Path(temporary);source=directory/'source';source.mkdir()
            (source/'main.rs').write_text('fn main() { println!("probe-ok"); }\n')
            workspace=Workspace(Docker(),os.environ['HRNS_CONTAINER_HELPER_IMAGE'],directory)
            results=[]
            try:
                workspace.seed(source)
                facts=json.loads(docker_execution_memory(workspace_executable=True))
                self.assertEqual(facts['executable_output_directory'],'/workspace')
                for command in ('rustc main.rs -o '+facts['executable_output_directory']+'/probe && '
                                +facts['executable_output_directory']+'/probe && printf shared > marker && printf temporary > /tmp/hrns-marker',
                                'test -r marker && test ! -e /tmp/hrns-marker && printf boundaries-ok',
                                'rustc main.rs -o /tmp/hrns-probe && /tmp/hrns-probe'):
                    result=workspace.tool(dict(argv=['sh','-c',command],timeout_secs=20,output_limit=4096),
                                          os.environ['HRNS_RUST_GRADER_IMAGE'],deadline=time.monotonic()+30)
                    self.assertTrue(result['cleanup_confirmed']);results.append(result)
                self.assertEqual(results[0]['exit_code'],0,results[0])
                self.assertIn('probe-ok',results[0]['stdout'])
                self.assertEqual(results[1]['exit_code'],0,results[1])
                self.assertEqual(results[1]['stdout'],'boundaries-ok')
                self.assertEqual(results[2]['exit_code'],126,results[2])
                self.assertIn('Permission denied',results[2]['stderr'])
                self.assertTrue(all(not r['timed_out'] and not r['truncated'] for r in results))
            finally:
                workspace.close()
            self.assertTrue(workspace.closed)
