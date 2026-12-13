"""Preregistered 2x2 build-profile prompt delta; not an endurance trial."""
import argparse
import json
from pathlib import Path
from live_pilot import execute, validate_environment


def validate(path, plan):
    expected = [('cell-0','baseline'),('cell-1','candidate'),
                ('cell-2','candidate'),('cell-3','baseline')]
    if ('goal_contract' in plan or 'wall_clock_telemetry' in plan or plan['kind'] != 'functional_build_profile_delta_v1'
        or plan['arms'] != ['hrns']
        or [(c['id'],c['variant']) for c in plan['cells']] != expected
        or any(set(c) != {'id','arm','binary','variant'} or c['arm'] != 'hrns'
               or c['binary'] != plan['variants'][c['variant']] for c in plan['cells'])
        or plan['parent_binary'] != plan['variants']['baseline']
        or plan['binaries'] != {'hrns': plan['parent_binary']}
        or plan['model'] != 'gpt-6-luna' or plan['effort'] != 'low'
        or plan['reasoning_summary'] != 'auto' or plan['verbosity'] != 'low'
        or plan['max_output'] != 8192 or plan['input_bound'] != 1050000
        or plan['per_run'] != dict(tokens=4000000,micro_usd=5000000,requests=60)
        or plan['campaign'] != dict(tokens=16000000,micro_usd=20000000,requests=240)
        or plan['wall_per_arm'] != 170 or plan['invocation_timeout'] != 170
        or plan['native_timeout'] != 120 or plan['transport_timeout'] != 125
        or plan['faults'] != [] or len(plan['events']) != 1
        or plan['events'][0]['at_s'] != 0 or plan['events'][0]['stage'] != 0):
        raise ValueError('fixed delta envelope changed')
    for binary in plan['variants'].values():
        if binary not in plan['runtimes']:
            raise ValueError('unfrozen variant binary')
    if plan['events'][0]['prompt'] != (Path(__file__).parent/'task-development/seed/GOAL.md').read_text().rstrip()+'\n\n実行環境は EVALUATION_ENVIRONMENT.md に記載しています。':
        raise ValueError('fixed development input changed')
    validate_environment(path,plan)


def run(path, check_only=False):
    plan=json.loads(path.read_text())
    validate(path,plan)
    if check_only:
        return dict(status='registered_delta_validated',model_requests=0)
    return execute(path,plan)


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--check-only',action='store_true')
    args=parser.parse_args()
    print(json.dumps(run(args.plan,args.check_only),indent=2))
