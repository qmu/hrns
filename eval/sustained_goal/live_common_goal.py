"""New common-command goal calibration; closed trials are never replayed.

Registration and pricing verification are required before this can send a request.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path
from live_pilot import execute, validate_environment
from native_goal import READER_ID
from probe_clients import ROOT, digest


def validate(path, plan):
    composite=plan['kind']=='common_native_command_goal_composite_v2'
    expected_seed='eval/sustained_goal/task-development-common-goal-v2/seed' if composite else 'eval/sustained_goal/task-development-native-goal/seed'
    if composite and plan.get('parent_binary')!=plan['binaries']['hrns']:
        raise ValueError('composite parent must use registered current hrns binary')
    if composite and (plan.get('features')!=dict(explicit_goal_tools=True,command_record_limit=128,composite_checkpoint=True)
        or plan.get('operational_receipts')!=dict(invoices=[dict(id='opening-1',customer='北商店',currency='JPY',amount_minor=12345),dict(id='opening-2',customer='Smith, Inc.',currency='USD',amount_minor=2099)],refunds=[])):
        raise ValueError('fixed composite features and parent receipts required')
    expected = [dict(id=arm, arm=arm, binary=plan['binaries'][arm], wall_clock_telemetry=arm=='hrns')
                for arm in ['hrns','pi','opencode']]
    expected[0]['native_goal_policy'] = dict(path=str(ROOT/'examples/goal.lua'),sha256=digest(ROOT/'examples/goal.lua'))
    if (plan['kind'] not in ['common_native_command_goal_calibration_v1','common_native_command_goal_composite_v2']
        or plan['arms'] != ['hrns','pi','opencode'] or plan['cells'] != expected
        or plan['goal_contract'] != dict(goal_id='sustained',max_invocations=3,grade_stage=3,lifecycle=READER_ID)
        or plan['seed'] != expected_seed
        or plan['pi_context_window'] != 1050000
        or plan['attempts_per_cell'] != 1 or plan['command_output_limit'] != 65536
        or plan['model'] != 'gpt-6-luna' or plan['effort'] != 'low'
        or plan['reasoning_summary'] != 'auto' or plan['verbosity'] != 'low'
        or plan['executor']['image'] != 'sha256:4baa7371a7cc96377b378ebcb40df3b7806a512eddd81d5d19cf098f5b762fb0'
        or plan['max_output'] != 8192 or plan['input_bound'] != 1050000
        or plan['per_run'] != dict(tokens=6000000,micro_usd=10000000,requests=80)
        or plan['campaign'] != dict(tokens=18000000,micro_usd=30000000,requests=240)
        or plan['wall_per_arm'] != 900 or plan['invocation_timeout'] != 300
        or plan['native_timeout'] != 120 or plan['transport_timeout'] != 125
        or plan['python_version'] != sys.version
        or plan['faults'] != [] or len(plan['events']) != 1
        or plan['events'][0] != dict(id='initial-goal',at_s=0,stage=3,prompt=(ROOT/plan['seed']/'GOAL.md').read_text())):
        raise ValueError('common-command calibration envelope changed')
    sources = {str(p.relative_to(ROOT)) for p in (ROOT/'eval/sustained_goal').glob('*.py')}
    sources |= {str(p.relative_to(ROOT)) for p in (ROOT/plan['seed']).rglob('*') if p.is_file()}
    for directory in ['pi_native','opencode_native',*(['goal_state_tool'] if composite else [])]:
        sources |= {str(p.relative_to(ROOT)) for p in (ROOT/'eval/sustained_goal'/directory).rglob('*') if p.is_file()}
    sources |= {'eval/macos_client_sandbox.py','eval/opencode_server.py','examples/goal.lua'}
    if set(plan['sources']) != sources:
        raise ValueError('source coverage incomplete')
    required = {*plan['binaries'].values(),plan['node'],plan['pi_native_package'],str(Path(plan['pi_native_package']).parent.parent),plan['dependency_mirror'],str(Path(sys.executable).resolve())}
    if set(plan['runtimes']) != required:
        raise ValueError('runtime coverage incomplete')
    if not Path(plan['working_directory']).resolve().is_relative_to(Path.home()/'Library/Caches/agent-worktrees/hrns'):
        raise ValueError('temporary work must use repository cache')
    if not (ROOT/plan['output']).resolve().is_relative_to(ROOT/'eval/evidence'):
        raise ValueError('output must use evidence directory')
    validate_environment(path,plan)
    for name in sources:
        if subprocess.check_output(['git','show','@{upstream}:'+name],cwd=ROOT)!=(ROOT/name).read_bytes():
            raise ValueError('registered source not pushed: '+name)


def run(path,check_only=False):
    plan=json.loads(path.read_text());validate(path,plan)
    if check_only:return dict(status='registered_common_goal_validated',model_requests=0)
    if plan['kind']=='common_native_command_goal_composite_v2':
        return execute(path,plan,common_clients=True,**plan['features'])
    return execute(path,plan,common_clients=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True);parser.add_argument('--check-only',action='store_true')
    args=parser.parse_args();print(json.dumps(run(args.plan,args.check_only),indent=2))
