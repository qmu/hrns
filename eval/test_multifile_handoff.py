"""Independent-module variation and actual fresh-process recovery controls."""
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from container_worker import Docker, Workspace
from hard_tasks import TASKS, WORKING_SET_FAMILIES, fingerprint, materialize
from hard_grader import grade_submission, scenario_grade
from multifile_handoff import task, MultifileHandoff, MultifileHandoffV2, NORMALIZE_FIXED, SELECT_FIXED
from probe_workflow_dogfood import reply
from recovery_assessment import assess_repair


class MultifileDefinitionTests(unittest.TestCase):
    def test_live_variation_requires_checkpoint_assessment_before_startup(self):
        from run_handoff_development import main
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);plan=root/'plan.json'
            plan.write_text(json.dumps(dict(kind='live_multifile_handoff_v1')))
            with patch('sys.argv',['runner','--plan',str(plan),'--output',str(root/'report.json')]), \
                    patch('run_handoff_development.NativeBridge') as bridge,patch('sys.stderr'):
                with self.assertRaises(SystemExit) as caught:main()
                self.assertEqual(caught.exception.code,2);bridge.assert_not_called()

    def test_variation_does_not_change_original_suite(self):
        before=[fingerprint(t) for t in TASKS]
        value=task();value['scenario']['preserve_input_files'].append('extra')
        self.assertEqual([fingerprint(t) for t in TASKS],before)
        self.assertEqual(len([t for t in TASKS if t['family'] not in WORKING_SET_FAMILIES]),8)
        self.assertNotEqual(fingerprint(task()),fingerprint(next(t for t in TASKS if t['id']=='parent-handoff')))

    def test_protected_facade_cannot_be_modified_or_removed(self):
        value=task();before={'solution.cjs':'original'}
        for after,expected in [(before,True),({'solution.cjs':'changed'},False),({},False)]:
            self.assertIs(scenario_grade(value,before,after,{})['checks']['preserved_input_files'],expected)


@unittest.skipUnless(os.environ.get('HRNS_CONTAINER_WORKER_IMAGE') and os.environ.get('HRNS_CONTAINER_HELPER_IMAGE'),
                     'explicit immutable worker/helper required')
class MultifileProcessTests(unittest.TestCase):
    version=1
    def test_reference_partial_repairs_and_facade_bypass_against_real_grader(self):
        value=task(self.version);helper=os.environ['HRNS_CONTAINER_HELPER_IMAGE']
        for variant,expected in [('reference',True),('initial',False),('normalize_only',False),('select_only',False),('facade_changed',True)]:
            with self.subTest(variant=variant),tempfile.TemporaryDirectory(prefix='hrns-multifile-grade-') as temporary:
                root=Path(temporary);materialize(value,root,variant='reference' if variant=='facade_changed' else variant)
                if variant=='facade_changed':
                    path=root/'solution.cjs';path.write_text(path.read_text()+'\n// modified facade\n')
                result=grade_submission(value,root,dict(javascript=helper))
                self.assertEqual(result['functional']['passed'],expected)
                self.assertTrue(result['functional']['measured'])
                self.assertEqual(result['functional']['case_count'],len(value['cases']))
                self.assertEqual(result['scenario']['checks']['preserved_input_files'],variant!='facade_changed')
                if variant=='facade_changed':self.assertEqual(result['decision'],'fail')

    def exercise(self,mode):
        value=task(self.version);helper=os.environ['HRNS_CONTAINER_HELPER_IMAGE'];worker=os.environ['HRNS_CONTAINER_WORKER_IMAGE']
        with tempfile.TemporaryDirectory(prefix='hrns-multifile-recovery-') as temporary:
            directory=Path(temporary);source=directory/'source';materialize(value,source)
            workspace=Workspace(Docker(),helper,directory);count=0
            def complete(body):
                nonlocal count
                count+=1
                if count==1:
                    first=reply('write',dict(path='normalize.cjs',content=NORMALIZE_FIXED))
                    if mode=='already_complete':
                        second=reply('write',dict(path='select.cjs',content=SELECT_FIXED))
                        second['output'][0]['call_id']='select-write';first['output']+=second['output']
                    return first
                if count==2:return reply('read',dict(path='select.cjs'))
                if count==3 and mode=='repair':return reply('write',dict(path='select.cjs',content=SELECT_FIXED))
                if count==4 and mode=='repair' or count==3 and mode!='repair':
                    return reply('finish',dict(status='completed',reason_code='offline_control',summary='Synthetic task outcome.',
                        handoff='No model quality claim.',changed_paths=['select.cjs'] if mode=='repair' else []))
                raise AssertionError('unexpected completion')
            def budget():return dict(requests=count,tokens=count,estimated=False,policy=dict(max_requests=20,max_tokens=64000))
            def grade_checkpoint(root):
                return grade_submission(value,root,dict(javascript=helper))
            supervisor_class=MultifileHandoffV2 if self.version==2 else MultifileHandoff
            supervisor=supervisor_class(workspace,worker,value,source,complete,budget,model='gpt-6-luna',
                requests=20,tokens=64000,deadline=time.monotonic()+60,tool_image=helper,
                parent_memory=['SELECTED_MULTIFILE_CONTEXT'],checkpoint_grader=grade_checkpoint)
            try:
                workspace.seed(source);result=supervisor.run()
                self.assertTrue(result['facts']['injection_applied'] and result['facts']['parent_memory_observed'])
                self.assertEqual(len(result['attempts']),2)
                self.assertEqual(result['attempts'][0]['error_type'],'InjectedHandoff')
                self.assertTrue(all(a['cleanup_confirmed'] for a in result['attempts']))
                self.assertEqual(result['attempts'][1]['configured_worker_limits'],dict(max_requests=19,max_total_tokens=63999))
                self.assertTrue(all(c['observed'] for c in result['parent_context_observed']))
                self.assertTrue(result['parent_memory'][0]=='SELECTED_MULTIFILE_CONTEXT')
                self.assertNotIn('functional',json.dumps(result['parent_memory']))
                workspace.export(directory/'submission')
                final=grade_submission(value,directory/'submission',dict(javascript=helper),facts=result['facts'])
                assessment=assess_repair(result['checkpoint_grading'],final,
                    scenario_passed=final['scenario']['decision']=='pass',completed=result['final_result']['status']=='completed')
                self.assertEqual(assessment['decision'],dict(repair='pass',already_complete='not_exercised',unfinished='fail')[mode])
                self.assertEqual(result['checkpoint']['changed_paths'],['normalize.cjs','select.cjs'] if mode=='already_complete' else ['normalize.cjs'])
                self.assertEqual(result['final_result']['claimed_changed_paths'],['select.cjs'] if mode=='repair' else [])
                if os.environ.get('HRNS_MULTIFILE_CONTROL_OUTPUT'):
                    output=Path(os.environ['HRNS_MULTIFILE_CONTROL_OUTPUT']);output.mkdir(exist_ok=True)
                    with (output/(value['id']+'-'+mode+'.json')).open('x') as f:json.dump(dict(scenario=result,final=final,assessment=assessment),f,indent=2)
            finally:workspace.close()
            self.assertTrue(workspace.closed)

    def test_incomplete_checkpoint_requires_real_repair_after_restart(self):self.exercise('repair')
    def test_complete_checkpoint_cannot_count_as_repair_recovery(self):self.exercise('already_complete')
    def test_completed_claim_without_remaining_repair_is_failure(self):self.exercise('unfinished')


if __name__=='__main__':unittest.main()
