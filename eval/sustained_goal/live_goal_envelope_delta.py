"""Frozen ABBA native-goal envelope comparison. No retries or grader feedback.

Wallets are partitioned: four exclusive single attempts, each $5/80 requests/6M
reported tokens at most. Their sum is the registered $20/320 requests/24M cap.
Unknown exposure or cleanup stops the campaign; all later cells stay unexercised.
"""
import argparse
import json
from pathlib import Path
import platform
import subprocess
import sys
import time

from live_native_parent import execute as execute_cell
from probe_clients import ROOT,digest,runtime_digest

ORDER=[('baseline-1','baseline'),('candidate-1','candidate'),('candidate-2','candidate'),('baseline-2','baseline')]
LIMITS=dict(requests=80,tokens=6000000,micro_usd=5000000)
TOTAL=dict(requests=320,tokens=24000000,micro_usd=20000000)


def validate_envelope(plan):
    common=plan['common']
    if (plan['kind']!='native_goal_envelope_delta_v1' or plan['cells']!=[dict(id=i,arm=a) for i,a in ORDER]
        or plan['campaign']!=TOTAL or plan['attempts_per_cell']!=1
        or common['limits']!=LIMITS or common['model']!='gpt-6-luna'
        or common['model_options']!=dict(reasoning_effort='low',reasoning_summary='auto',verbosity='low')
        or common['seed']!='eval/sustained_goal/task-development-envelope-delta/seed'
        or common['input_bound']!=1050000 or common['max_output']!=8192
        or common['worker']!=dict(requests=20,tokens=1500000)
        or common['goal']!=dict(max_iterations=4,max_requests=80,token_threshold=6000000,duration=900,iteration_seconds=300)
        or common['grade_stage']!=3 or common['native_timeout']!=120 or common['transport_timeout']!=125
        or common['prices_upper']!=dict(input=440000,cached=44000,cache_write=550000,cache_write_12h=1100000,output=1650000)
        or set(plan['binaries'])!={'baseline','candidate'}):
        raise ValueError('fixed ABBA envelope changed')
    ex=common['executor']
    if ex!=dict(docker=ex['docker'],image='sha256:4baa7371a7cc96377b378ebcb40df3b7806a512eddd81d5d19cf098f5b762fb0',wall=45,memory_mib=1024,quota_mib=256,quota_inodes=20000):
        raise ValueError('fixed common executor changed')
    if not Path(plan['working_directory']).resolve().is_relative_to(Path.home()/'Library/Caches/agent-worktrees/hrns'):
        raise ValueError('registered repository cache required')
    if not (ROOT/plan['output']).resolve().is_relative_to(ROOT/'eval/evidence'):
        raise ValueError('registered evidence destination required')


def validate(path,plan):
    validate_envelope(plan)
    common=plan['common']
    if plan['platform']!=platform.platform() or plan['python_version']!=sys.version:raise ValueError('platform changed')
    if plan['rustc_version']!=subprocess.check_output(['rustc','-vV'],text=True):raise ValueError('compiler changed')
    if plan['developer']!=subprocess.check_output(['xcode-select','-p'],text=True).strip():raise ValueError('developer changed')
    required={str(p.relative_to(ROOT)) for p in (ROOT/'eval/sustained_goal').glob('*.py')}
    required|={str(p.relative_to(ROOT)) for p in (ROOT/common['seed']).rglob('*') if p.is_file()}
    required|={'eval/macos_client_sandbox.py','eval/opencode_server.py'}
    if set(plan['sources'])!=required:raise ValueError('source coverage incomplete')
    if set(plan['runtimes'])!={*plan['binaries'].values(),str(Path(sys.executable).resolve()),common['dependency_mirror']}:
        raise ValueError('runtime coverage incomplete')
    for name,expected in plan['sources'].items():
        if digest(ROOT/name)!=expected:raise ValueError('source changed: '+name)
        if subprocess.check_output(['git','show','@{upstream}:'+name],cwd=ROOT)!=(ROOT/name).read_bytes():raise ValueError('source not pushed: '+name)
    for name,expected in plan['runtimes'].items():
        if runtime_digest(name)!=expected:raise ValueError('runtime changed: '+name)
    relative=str(path.resolve().relative_to(ROOT))
    if subprocess.check_output(['git','show','@{upstream}:'+relative],cwd=ROOT)!=path.read_bytes():raise ValueError('plan not pushed')
    ex=common['executor']
    if subprocess.check_output([ex['docker'],'image','inspect','--format','{{.Id}}',ex['image']],text=True,timeout=15).strip()!=ex['image']:raise ValueError('image unavailable')
    return plan


def execute(path,plan,*,cell_executor=execute_cell):
    output=ROOT/plan['output'];output.mkdir(parents=True,exist_ok=False)
    report=dict(kind=plan['kind'],plan_sha256=digest(path),started_unix=time.time(),cells={},stopped=False)
    # Creating the campaign directory is the exclusive intent: controller death
    # must not replay a cell. A new attempt requires a different registration.
    (output/'driver.json').write_text(json.dumps(report,indent=2)+'\n')
    for cell in plan['cells']:
        identity,arm=cell['id'],cell['arm']
        if report['stopped']:
            report['cells'][identity]=dict(arm=arm,status='unexercised_after_campaign_stop',accepted=False)
        else:
            config=dict(plan['common'],kind='native_goal_envelope_delta_cell_v1',binary=plan['binaries'][arm],
                output=str(output/identity),working_directory=str(Path(plan['working_directory'])/identity))
            # Freeze the exact derived cell before any generation, retaining the
            # main registration digest in the existing runner's record as well.
            (output/(identity+'-config.json')).write_text(json.dumps(config,indent=2)+'\n')
            try:
                result=cell_executor(path,config)
                valid=result['status'] in ('accepted','not_accepted')
                valid=valid and result.get('campaign_halted') is False and type(result.get('unresolved_requests')) is int and result['unresolved_requests']==0
                valid=valid and type(result.get('accepted')) is bool and result['accepted']==(result['status']=='accepted')
                valid=valid and all(result.get(key) is True for key in ('accounting_drained','final_accounting_drained','socket_directory_removed'))
                valid=valid and type(result.get('broker_exit')) is int and result['broker_exit']==0
                upper=result.get('usage_upper')
                valid=valid and isinstance(upper,dict) and all(type(upper.get(k)) is int and 0<=upper[k]<=v for k,v in LIMITS.items())
                entry=dict(arm=arm,**result)
                if not valid:
                    report['stopped']=True
                    entry.update(status='inconclusive',accepted=False,reported_status=result['status'],controller_reason='Incomplete or inconsistent cell/accounting evidence; no later launch.')
                report['cells'][identity]=entry
            except Exception as error:
                report['cells'][identity]=dict(arm=arm,status='inconclusive',accepted=False,error_type=type(error).__name__)
                report['stopped']=True
        (output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    report['finished_unix']=time.time()
    (output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


def run(path,check_only=False):
    plan=validate(path,json.loads(path.read_text()))
    if check_only:return dict(status='registered_ABBA_envelope_validated',real_model_requests=0)
    return execute(path,plan)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True);parser.add_argument('--check-only',action='store_true')
    args=parser.parse_args();print(json.dumps(run(args.plan,args.check_only),indent=2))
