"""One known all-requirements goal per client, candidate-selected continuation."""
import argparse
import json
import os
from pathlib import Path
from live_pilot import execute,validate_environment


def validate(path,plan):
    expected=[dict(id=arm,arm=arm,binary=plan['binaries'][arm],wall_clock_telemetry=arm=='hrns')
              for arm in ['hrns','pi','opencode']]
    if (plan['kind']!='candidate_goal_development_calibration_v1' or plan['arms']!=['hrns','pi','opencode']
        or plan['cells']!=expected or plan['goal_contract']!=dict(goal_id='goal-1',max_invocations=3,grade_stage=3)
        or plan['parent_environment']!={'HRNS_EXECUTOR_TIMING':'1'}
        or plan['model']!='gpt-6-luna' or plan['effort']!='low'
        or plan['reasoning_summary']!='auto' or plan['verbosity']!='low'
        or plan['max_output']!=8192 or plan['input_bound']!=1050000
        or plan['per_run']!=dict(tokens=6000000,micro_usd=10000000,requests=80)
        or plan['campaign']!=dict(tokens=18000000,micro_usd=30000000,requests=240)
        or plan['wall_per_arm']!=900 or plan['invocation_timeout']!=300
        or plan['native_timeout']!=120 or plan['transport_timeout']!=125
        or plan['faults']!=[] or len(plan['events'])!=1
        or plan['events'][0]['at_s']!=0 or plan['events'][0]['stage']!=3):
        raise ValueError('fixed candidate-goal envelope changed')
    if plan['events'][0]['prompt']!=(Path(__file__).parent/'task-development-goal/seed/GOAL.md').read_text():
        raise ValueError('fixed goal input changed')
    validate_environment(path,plan)


def run(path,check_only=False):
    plan=json.loads(path.read_text());validate(path,plan)
    if os.environ.get('HRNS_EXECUTOR_TIMING')!='1':raise ValueError('registered parent diagnostics missing')
    if check_only:return dict(status='registered_candidate_goal_validated',model_requests=0)
    return execute(path,plan)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True);parser.add_argument('--check-only',action='store_true')
    args=parser.parse_args();print(json.dumps(run(args.plan,args.check_only),indent=2))
