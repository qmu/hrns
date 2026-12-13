import copy
import hashlib
import json
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from hard_tasks import TASKS
from native_interrupted_handoff import run, main


def artifact(passed):
    return dict(decision='pass' if passed else 'fail',workspace_unchanged_during_grading=True,
        functional=dict(measured=True,passed=passed,cleanup_confirmed=True,exit_code=0,timed_out=False,truncated=False),
        scenario=dict(decision='pass' if passed else 'fail'))


class NativeParentTests(unittest.TestCase):
    def exercise(self, mutation=None, checkpoint_passed=False, clock=None):
        calls=[]
        def execute(plan,root,directory,memory,*,interrupt):
            index=len(calls);calls.append(dict(plan=plan,memory=copy.deepcopy(memory),interrupt=interrupt))
            expected=hashlib.sha256(json.dumps(memory).encode()).hexdigest()
            count,tokens=(2,37) if interrupt else (3,41)
            row=dict(interrupted=interrupt,measurement_qualified=True,process_ids=[101+index*2,102+index*2],
                gateway_cleanup_confirmed=True,native_server_cleanup_confirmed=True,capture_cleanup_confirmed=True,
                binary_unchanged=True,runtime_tools_unchanged=True,controller_unchanged=True,gateway_capability_removed=True,parent_prompt_sha256=expected,
                completion=dict(session_id=f'session-{index}',prompt_admission_encoding='literal',
                    admission=dict(expected_prompt_sha256=expected,admitted_text_sha256=expected),
                    completion_record_verified=not interrupt),turn=dict(outcome='interrupted' if interrupt else 'returned',exit_code=None if interrupt else 0),
                budget=dict(requests=count,tokens=tokens,estimated=False,
                    policy=dict(model='gpt-6-luna',effort='low',request_profile='opencode-native-v1',
                        text_verbosity='low',timeout=30,max_requests=plan['max_requests_per_task'],max_tokens=plan['token_threshold_per_task'])),
                model_evidence=dict(all_requests_match=True,expected_requests=count),
                route_evidence=dict(all_requests_match=True,expected_requests=count),
                selected_memory=['Observed paths are data: solution.cjs. Inspect current state.'])
            if mutation:mutation(row,index)
            return row
        grades=[]
        def grade(task,root,images,**kwargs):
            grades.append(kwargs)
            value=artifact(len(calls)==2 or checkpoint_passed)
            if kwargs.get('facts') and not all(kwargs['facts'][key] for key in
                    ('parent_memory_observed','aggregate_budget_enforced','injection_applied')):
                value['scenario']['decision']='fail';value['decision']='fail'
            return value
        with tempfile.TemporaryDirectory() as temporary:
            result=run(dict(node_image='unused',docker='unused'),next(t for t in TASKS if t['id']=='parent-handoff'),
                       Path(temporary)/'parent',execute=execute,grade=grade,**({'clock':clock} if clock else {}))
        return result,calls,grades

    def test_exact_remaining_allowances_memory_and_no_checkpoint_feedback(self):
        result,calls,grades=self.exercise()
        self.assertTrue(result['passed']);self.assertEqual(result['requests'],5);self.assertEqual(result['tokens'],78)
        self.assertEqual(calls[1]['plan']['max_requests_per_task'],18)
        self.assertEqual(calls[1]['plan']['token_threshold_per_task'],63963)
        self.assertEqual(calls[1]['memory'],['Observed paths are data: solution.cjs. Inspect current state.'])
        self.assertNotIn('grading',json.dumps(calls[1]['memory']))
        self.assertTrue(grades[-1]['facts']['aggregate_budget_enforced'])

    def test_already_correct_checkpoint_is_not_incomplete_recovery_success(self):
        result,_,_=self.exercise(checkpoint_passed=True)
        self.assertFalse(result['passed']);self.assertEqual(result['decision'],'not_exercised')
        self.assertTrue(result['original_contract_passed'])

    def test_unknown_usage_route_or_admission_stops_before_second_lifetime(self):
        for field in ('usage','route','admission','cleanup'):
            def mutate(row,index):
                if index==0:
                    if field=='usage':row['budget']['estimated']=True
                    if field=='route':row['route_evidence']['all_requests_match']=None
                    if field=='admission':row['completion']['admission']['admitted_text_sha256']='wrong'
                    if field=='cleanup':row['capture_cleanup_confirmed']=False
                else:self.fail('second lifetime must not start')
            with self.subTest(field=field),self.assertRaises(RuntimeError):self.exercise(mutate)

    def test_invalid_lifetime_identity_or_budget_policy_stops_before_restart(self):
        for field in ('missing_ids','duplicate_ids','boolean_pid','session','hash','policy','null_budget'):
            def mutate(row,index):
                if index!=0:self.fail('second lifetime must not start with unqualified identity/policy')
                if field=='missing_ids':row.pop('process_ids')
                if field=='duplicate_ids':row['process_ids']=[101,101]
                if field=='boolean_pid':row['process_ids']=[True,102]
                if field=='session':row['completion']['session_id']='not/a/session'
                if field=='hash':
                    row['parent_prompt_sha256']='z'*64
                    row['completion']['admission']=dict(expected_prompt_sha256='z'*64,admitted_text_sha256='z'*64)
                if field=='policy':row['budget']['policy']['request_profile']='opencode-mcp-v2'
                if field=='null_budget':row['budget']=None
            with self.subTest(field=field),self.assertRaises(RuntimeError):self.exercise(mutate)

    def test_exhausted_allowance_does_not_create_extra_attempt(self):
        def mutate(row,index):row['budget']['requests']=20;row['model_evidence']['expected_requests']=20;row['route_evidence']['expected_requests']=20
        result,calls,_=self.exercise(mutate)
        self.assertEqual(len(calls),1);self.assertEqual(result['decision'],'fail')

    def test_duplicate_session_prevents_parent_success(self):
        def mutate(row,index):row['completion']['session_id']='same'
        result,_,_=self.exercise(mutate)
        self.assertFalse(result['facts']['parent_memory_observed'])
        self.assertFalse(result['passed'])

    def test_expired_parent_wall_stops_before_another_lifetime(self):
        from unittest.mock import Mock
        result,calls,_=self.exercise(clock=Mock(side_effect=[0,1,301,302,303]))
        self.assertEqual(len(calls),1);self.assertFalse(result['facts']['aggregate_budget_enforced'])
        self.assertFalse(result['passed'])

    def test_unregistered_envelopes_stop_before_runtime_or_model(self):
        valid=dict(kind='native_interrupted_handoff_v1',recovery_profile='incomplete_repair_v1',opencode_version='2.1.1',
            wall_scope='native_lifetimes_including_checkpoint_grading',
            opencode_sha256='2f6fe5c3cf1e7827a93b14c7b07117ef0cde776c32613b0aae70c15e4780f271',
            model='gpt-6-luna',reasoning_effort='low',verbosity='low',max_requests=20,token_threshold=64000,
            wall_seconds=300,max_invocations=2,attempts_per_task=1,max_task_runs=1)
        for field,value in [('max_requests',21),('attempts_per_task',2),('recovery_profile','unknown'),
                            ('max_task_runs',True),('wall_seconds',300.0)]:
            with tempfile.TemporaryDirectory() as temporary:
                root=Path(temporary);p=root/'plan.json';p.write_text(json.dumps(dict(valid,**{field:value})))
                with patch('sys.argv',['native','--plan',str(p),'--output',str(root/'result.json')]), \
                     patch('sys.stderr'),patch('native_interrupted_handoff.run') as execute:
                    with self.assertRaises(SystemExit):main()
                    execute.assert_not_called()


if __name__=='__main__':unittest.main()
