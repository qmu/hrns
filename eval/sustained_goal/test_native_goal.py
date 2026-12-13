"""Native session reader and actual CLI continuation; fixed local responses only."""
import copy
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from goal_continuation import GoalContinuation,NEUTRAL
from native_goal import NativeGoalAdapter,READER_ID,adapter_type
from adapters import Adapter

ROOT=Path(__file__).resolve().parents[2]


class NativeGoal(unittest.TestCase):
    def test_live_driver_requires_explicit_registered_mode_and_policy_digest(self):
        path=ROOT/'examples/goal.lua'
        cell=dict(arm='hrns',native_goal_policy=dict(path=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
        contract=dict(lifecycle=READER_ID,goal_id='sustained')
        selected,options=adapter_type(cell,contract)
        self.assertIs(selected,NativeGoalAdapter);self.assertEqual(options,dict(goal_plugin=path))
        self.assertEqual(adapter_type(dict(arm='hrns'),None),(Adapter,{}))
        for changed,mode in [(dict(cell,arm='pi'),contract),(cell,None),(cell,dict(contract,goal_id='goal-1')),
            (dict(cell,native_goal_policy=dict(path=str(path),sha256='0'*64)),contract),
            (dict(cell,native_goal_policy=dict(path='relative.lua',sha256='0'*64)),contract)]:
            with self.assertRaises(ValueError):adapter_type(changed,mode)

    def adapter(self,root):
        workspace=root/'workspace';workspace.mkdir(exist_ok=True)
        return NativeGoalAdapter('hrns',ROOT/'target/debug/hrns',workspace,root/'adapter',
            'http://127.0.0.1:1/v1','fixture',goal_plugin=ROOT/'examples/goal.lua')

    def fixture(self,adapter,revision=1):
        directory=adapter.private/'turn-0';directory.mkdir(exist_ok=True)
        (directory/'input.json').write_text(json.dumps(dict(prompt='ORIGINAL GOAL')))
        (directory/'stdout').write_text(json.dumps(dict(session='sustained',event=dict(type='done',status='partial',source='tool')))+'\n')
        state=dict(id='sustained',goal_v1=dict(version=1,goal_id='sustained',objective='ORIGINAL GOAL',revision=revision,
                   status='active',reason='More work remains.',outcome_status='partial',outcome_source='tool'),
                   last_outcome=dict(status='partial',source='tool',summary='More work remains.'))
        (adapter.workspace/'.hrns').mkdir(exist_ok=True)
        path=adapter.workspace/'.hrns/sustained.json';path.write_text(json.dumps(state))
        return state,path,dict(invocation=0,status='exited',exit_code=0,elapsed_s=0)

    def test_reader_rejects_stale_corrupt_contradictory_and_unpublished_claims(self):
        with tempfile.TemporaryDirectory() as temp:
            adapter=self.adapter(Path(temp));state,path,result=self.fixture(adapter)
            read=lambda:adapter.read_goal_claim(adapter.workspace,'sustained',0,0,result)
            self.assertEqual(read()[0]['status'],'active')
            mutations=[lambda s:s['goal_v1'].update(revision=0),lambda s:s['goal_v1'].update(revision=True),
                lambda s:s['goal_v1'].update(status='completed'),lambda s:s['goal_v1'].update(objective='other'),
                lambda s:s['goal_v1'].update(wait_seconds=10),lambda s:s['goal_v1'].update(status=[]),
                lambda s:s['last_outcome'].update(status='completed'),lambda s:s.update(id='other'),
                lambda s:s['goal_v1'].update(status='waiting',wait_seconds=True),
                lambda s:s['goal_v1'].update(status='waiting',wait_seconds=1,reason=' ')]
            for mutate in mutations:
                altered=copy.deepcopy(state);mutate(altered);path.write_text(json.dumps(altered))
                with self.assertRaises(ValueError):read()
            path.write_text(json.dumps(state))
            stdout=adapter.private/'turn-0/stdout';original=stdout.read_text()
            for text in ['',original+original,original.replace('"partial"','"completed"'),original.replace('"sustained"','"other"')]:
                stdout.write_text(text)
                with self.assertRaises(ValueError):read()

    def test_reader_never_follows_links_or_reads_special_or_oversized_state(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);adapter=self.adapter(root);state,path,result=self.fixture(adapter)
            def read():return adapter.read_goal_claim(adapter.workspace,'sustained',0,0,result)
            for text in ['{"id":"sustained","id":"sustained"}', '['*2000,' '* (2*1024*1024+1)]:
                path.write_text(text)
                with self.assertRaises((ValueError,RecursionError)):read()
            path.unlink();outside=root/'outside';outside.write_text(json.dumps(state))
            path.symlink_to(outside)
            with self.assertRaises(OSError):read()
            path.unlink();os.link(outside,path)
            with self.assertRaises(ValueError):read()
            path.unlink();os.mkfifo(path)
            with self.assertRaises(ValueError):read()
            path.unlink();(adapter.workspace/'.hrns').rmdir();(adapter.workspace/'.hrns').symlink_to(root,target_is_directory=True)
            with self.assertRaises(OSError):read()

    def test_policy_is_pinned_and_reader_mode_cannot_change_after_registration(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);adapter=self.adapter(root)
            args=dict(directory=root/'controller',adapter=adapter,goal_id='sustained',goal='ORIGINAL GOAL',
                started_at=1000,wall_seconds=100,max_invocations=2,admission_guard=lambda:True,guard_id='fixture',
                claim_reader=adapter.read_goal_claim,claim_reader_id=READER_ID)
            GoalContinuation(**args)
            for change in [dict(claim_reader_id=None),dict(claim_reader_id='other'),dict(claim_reader=None,claim_reader_id=None)]:
                with self.assertRaises(ValueError):GoalContinuation(**dict(args,**change))
            adapter.goal_plugin.write_text('-- changed')
            with self.assertRaises(ValueError):adapter.command('goal')

    @unittest.skipUnless((ROOT/'target/debug/hrns').exists(),'build native Full executable first')
    def test_actual_cli_drives_neutral_continuation_and_stops_after_completion(self):
        def finish(status=None):
            args=dict(finish='Work remains.' if status else 'Verified completion claim.')
            if status:args['finish_status']=status
            return dict(role='assistant',content=None,tool_calls=[dict(id='finish',type='function',function=dict(name='plan',arguments=json.dumps(args)))])
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);adapter=self.adapter(root)
            fixtures=[]
            for index,messages in enumerate([[finish('partial'),finish('partial')],[finish()]]):
                path=adapter.private/f'fixture-{index}.json';path.write_text(json.dumps(messages));fixtures.append(path)
            adapter.command_wrapper=lambda args:[args[0],'--fixture',str(fixtures[adapter.state['invocations']]),*args[1:]]
            args=dict(directory=root/'controller',adapter=adapter,goal_id='sustained',goal='ORIGINAL GOAL',
                started_at=1000,wall_seconds=100,max_invocations=2,admission_guard=lambda:True,guard_id='fixture',
                claim_reader=adapter.read_goal_claim,claim_reader_id=READER_ID)
            first=GoalContinuation(**args).step(1000,15)
            self.assertEqual(first['status'],'continue')
            second=GoalContinuation(**args).step(1002,15)
            self.assertEqual(second['status'],'claimed_completed')
            self.assertEqual(GoalContinuation(**args).step(1003,15)['status'],'claimed_completed')
            self.assertEqual(adapter.state['invocations'],2)
            inputs=[json.loads((adapter.private/f'turn-{i}/input.json').read_text())['prompt'] for i in range(2)]
            self.assertEqual(inputs,['ORIGINAL GOAL',NEUTRAL])
            self.assertFalse((adapter.workspace/'GOAL_STATE.json').exists())
            records=list((root/'controller').glob('observation-*.json'))
            self.assertEqual(len(records),2)


if __name__=='__main__':unittest.main()
