"""Matched native workers in a fixed ABBA development goal comparison."""
import argparse
import json
import os
from pathlib import Path
from live_pilot import execute,validate_environment
from native_goal import READER_ID
from probe_clients import ROOT,digest


def validate(path,plan):
    if set(plan['variants'])!={'baseline','candidate'} or len(set(plan['variants'].values()))!=2:
        raise ValueError('two distinct frozen worker variants required')
    policy=dict(path=str(ROOT/'examples/goal.lua'),sha256=digest(ROOT/'examples/goal.lua'))
    expected=[dict(id='cell-'+str(i),arm='hrns',variant=variant,binary=plan['variants'][variant],
        executor_binary=plan['parent_binary'],wall_clock_telemetry=True,native_goal_policy=policy)
        for i,variant in enumerate(['baseline','candidate','candidate','baseline'])]
    if (plan['kind']!='iteration_yield_goal_delta_v1' or plan['arms']!=['hrns']
        or plan['binaries']!={'hrns':plan['parent_binary']} or plan['wall_clock_telemetry'] is not True
        or plan['matched_execution_environment'] is not True
        or plan['cells']!=expected or plan['goal_contract']!=dict(goal_id='sustained',max_invocations=3,grade_stage=3,lifecycle=READER_ID)
        or plan['seed']!='eval/sustained_goal/task-development-yield-delta/seed' or plan['attempts_per_cell']!=1
        or plan['parent_environment']!={'HRNS_EXECUTOR_TIMING':'1'}
        or plan['model']!='gpt-6-luna' or plan['effort']!='low'
        or plan['reasoning_summary']!='auto' or plan['verbosity']!='low'
        or plan['max_output']!=8192 or plan['input_bound']!=1050000
        or plan['per_run']!=dict(tokens=4000000,micro_usd=5000000,requests=60)
        or plan['campaign']!=dict(tokens=16000000,micro_usd=20000000,requests=240)
        or plan['wall_per_arm']!=900 or plan['invocation_timeout']!=300
        or plan['native_timeout']!=120 or plan['transport_timeout']!=125
        or plan['faults']!=[] or len(plan['events'])!=1
        or plan['events'][0]['at_s']!=0 or plan['events'][0]['stage']!=3):
        raise ValueError('fixed candidate-goal envelope changed')
    if plan['events'][0]['prompt']!=(Path(__file__).parent/'task-development-yield-delta/seed/GOAL.md').read_text():
        raise ValueError('fixed goal input changed')
    for binary in [plan['parent_binary'],*plan['variants'].values()]:
        if binary not in plan['runtimes']:raise ValueError('unfrozen variant or parent')
    validate_environment(path,plan)


def run(path,check_only=False):
    plan=json.loads(path.read_text());validate(path,plan)
    if os.environ.get('HRNS_EXECUTOR_TIMING')!='1':raise ValueError('registered parent diagnostics missing')
    if check_only:return dict(status='registered_iteration_yield_delta_validated',model_requests=0)
    return execute(path,plan)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True);parser.add_argument('--check-only',action='store_true')
    args=parser.parse_args();print(json.dumps(run(args.plan,args.check_only),indent=2))
