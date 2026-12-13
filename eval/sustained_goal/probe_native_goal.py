"""Persist a two-invocation native goal/controller qualification. No inference."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import time
from goal_continuation import GoalContinuation,NEUTRAL
from native_goal import NativeGoalAdapter,READER_ID

ROOT=Path(__file__).resolve().parents[2]


def run(output):
    output=Path(output).resolve();output.mkdir()
    cache=Path.home()/'Library/Caches/agent-worktrees/hrns/native-goal-controller-20261111'
    cache.mkdir(parents=True,exist_ok=True)
    binary=ROOT/'target/debug/hrns'
    def record(path,value):path.write_text(json.dumps(value,indent=2)+'\n')
    def finish(status=None):
        args=dict(finish='More work remains.' if status else 'Synthetic completion claim, no business implementation.')
        if status:args['finish_status']=status
        return dict(role='assistant',content=None,tool_calls=[dict(id='finish',type='function',
            function=dict(name='plan',arguments=json.dumps(args)))])
    with tempfile.TemporaryDirectory(prefix='qualification-',dir=cache) as temporary:
        root=Path(temporary);workspace=root/'workspace';workspace.mkdir()
        adapter=NativeGoalAdapter('hrns',binary,workspace,output/'adapter','http://127.0.0.1:1/v1',
            'fixture',goal_plugin=ROOT/'examples/goal.lua')
        fixtures=[]
        for index,messages in enumerate([[finish('partial'),finish('partial')],[finish()]]):
            path=output/f'fixture-{index}.json';record(path,messages);fixtures.append(path)
        def wrap(argv):
            index=adapter.state['invocations']
            command=[argv[0],'--fixture',str(fixtures[index]),*argv[1:]]
            record(output/f'argv-{index}.json',command)
            return command
        adapter.command_wrapper=wrap
        started=time.monotonic()
        args=dict(directory=output/'controller',adapter=adapter,goal_id='sustained',
            goal='QUALIFICATION ONLY: retain this original goal and exercise native session lifecycle.',
            started_at=started,wall_seconds=60,max_invocations=2,admission_guard=lambda:True,
            guard_id='no-network-fixture-admission-v1',claim_reader=adapter.read_goal_claim,claim_reader_id=READER_ID)
        events=[]
        for index in range(2):
            event=GoalContinuation(**args).step(time.monotonic(),15);events.append(event)
            record(output/f'event-{index}.json',event)
            shutil.copyfile(workspace/'.hrns/sustained.json',output/f'session-{index}.json')
        terminal=GoalContinuation(**args).step(time.monotonic(),15)
        assert [e['status'] for e in events]==['continue','claimed_completed']
        assert terminal['status']=='claimed_completed' and adapter.state['invocations']==2
        inputs=[json.loads((adapter.private/f'turn-{i}/input.json').read_text())['prompt'] for i in range(2)]
        assert inputs==[args['goal'],NEUTRAL]
        assert not (workspace/'GOAL_STATE.json').exists()
        report=dict(status='scripted_native_goal_controller_qualified',events=events,terminal=terminal,
            invocations=2,real_model_requests=0,synthetic_model_responses=3,api_exposure_usd=0,
            autonomy='unexercised',business_work='unexercised',independent_acceptance='unexercised',
            binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
            source_sha256={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in [
                'eval/sustained_goal/adapters.py','eval/sustained_goal/goal_continuation.py',
                'eval/sustained_goal/native_goal.py','eval/sustained_goal/probe_native_goal.py','examples/goal.lua']},
            policy_sha256=adapter.goal_plugin_sha256,workspace_state_file='native session only')
    report['temporary_workspace_removed']=not root.exists()
    record(output/'result.json',report)
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True)
    print(json.dumps(run(parser.parse_args().output),indent=2))
