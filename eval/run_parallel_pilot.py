"""One finite, preregistered four-task serial/concurrent native comparison.

No retries or background continuation. The controller admits an entire concurrent
wave before execution; a stopped wave prevents all later admissions.
"""
import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent/'sustained_goal'))
from budget import Budget
from coding_workload import REGISTRY,specification,seed,script,grade
from container_worker import Docker
from parallel_batch import compare,summarize
from probe_clients import runtime_digest
from run_coding_comparison_v1 import cell,uncertain,write

ROOT=Path(__file__).resolve().parents[1]
ORDER=[['hrns',1],['pi',4],['opencode',1],['hrns',4],['pi',1],['opencode',4]]


def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def validate(plan,path,live):
    if live and plan.get('inference_registration')!='real finite 24-job pilot':
        raise ValueError('scripted registration cannot authorize live inference')
    if live and digest(ROOT/plan['protocol_document'])!=plan['protocol_document_sha256']:
        raise ValueError('registered protocol document changed')
    expected=dict(kind='four_task_parallel_pilot_v1',model='gpt-6-luna',wall=300,
                  input_bound=1050000,max_output=4096,bind_tested_source=True,
                  order=ORDER,tasks=list(REGISTRY),
                  per_run=dict(requests=24,tokens=2000000,micro_usd=5000000),
                  campaign=dict(requests=432,tokens=12000000,micro_usd=30000000),
                  prices=dict.fromkeys(['input','cached','cache_write','cache_write_12h','output'],1650000))
    for key,value in expected.items():
        if plan.get(key)!=value:raise ValueError('registered envelope mismatch: '+key)
    if plan['workload']!={name:specification(name) for name in REGISTRY}:raise ValueError('task specifications changed')
    if plan['platform']!=platform.platform():raise ValueError('host platform changed')
    if not plan.get('sources') or not plan.get('runtimes'):raise ValueError('source/runtime registration missing')
    for name,sha in plan['sources'].items():
        if digest(ROOT/name)!=sha:raise ValueError('registered source changed: '+name)
    for key in ['hrns','mac_hrns','pi_modules','opencode','docker']:
        name=plan[key]
        if name not in plan['runtimes'] or runtime_digest(name)!=plan['runtimes'][name]:raise ValueError('registered runtime changed: '+key)
    docker=Docker(plan['docker'])
    for key in ['helper_image','rust_image']:docker.inspect(plan[key])
    if json.loads(docker.run(['info','--format','{{json .ID}}']))!=plan['docker_engine_id']:raise ValueError('Docker engine changed')
    if live:
        for name in [*plan['sources'],plan['protocol_document'],str(path.resolve().relative_to(ROOT))]:
            if subprocess.check_output(['git','show','@{upstream}:'+name],cwd=ROOT)!= (ROOT/name).read_bytes():
                raise ValueError('registration must be pushed: '+name)


def capacity(wallet,plan,count):
    """Conservative headroom for one maximum request from every new job.

Actual request reservation remains transactional inside Budget.reserve. A wave
may exhaust its remaining per-job/campaign allowance later; no caps are refilled.
Unresolved requests here mean uncertainty because prior waves are already closed.
"""
    if wallet.db.execute('SELECT 1 FROM halted').fetchone():return 'campaign halted'
    if wallet.db.execute('SELECT 1 FROM requests WHERE usage IS NULL').fetchone():return 'unresolved prior usage'
    tokens=plan['input_bound']+plan['max_output']
    usd=(plan['input_bound']*max(v for k,v in plan['prices'].items() if k!='output')+plan['max_output']*plan['prices']['output']+999999)//1000000
    required=dict(tokens=tokens*count,micro_usd=usd*count,requests=count)
    used=wallet.totals()
    if any(used[k]+required[k]>plan['campaign'][k] for k in required):return 'insufficient next-wave reservation capacity'
    return None


def run(plan,path,output,scripted=False,execute=cell,verify=validate):
    verify(plan,path,not scripted)
    output.mkdir(mode=0o700)
    protocol=digest(path);wallet_path=output/'wallet.sqlite'
    wallet=Budget(wallet_path,plan['prices'],plan['campaign'],plan['per_run']);wallet.close()
    report=dict(status='running',scripted=scripted,protocol_sha256=protocol,groups=[],unexercised=[],comparisons={})
    write(output/'configuration.json',plan)
    halt=None
    for group_index,(arm,concurrency) in enumerate(plan['order']):
        jobs=plan['tasks']
        if halt:
            report['unexercised'].extend(dict(group=group_index,arm=arm,task=name,reason=halt) for name in jobs)
            continue
        group_dir=output/f'{group_index}-{arm}-c{concurrency}';group_dir.mkdir()
        rows=[];started=None;provenance=True
        try:
            verify(plan,path,not scripted)
            started=time.monotonic()
            for offset in range(0,len(jobs),concurrency):
                wave=jobs[offset:offset+concurrency]
                wallet=Budget(wallet_path,plan['prices'],plan['campaign'],plan['per_run'])
                try:halt=capacity(wallet,plan,len(wave))
                finally:wallet.close()
                if halt:break
                def one(name):
                    run_id=f'g{group_index}-{arm}-c{concurrency}-{name}'
                    try:
                        row=execute(plan,group_dir/name,wallet_path,name,arm,scripted,run_id=run_id,
                                    script_factory=script,seed_factory=seed,grader=grade,
                                    minimum_tests=plan['workload'][name]['minimum_tests'])
                    except Exception as error:
                        row=dict(status='inconclusive',task=name,arm=arm,run_id=run_id,error_type=type(error).__name__)
                    row['job_id']=name
                    return row
                with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
                    # All jobs in this wave are admitted together. A failing job
                    # never causes its bounded, already admitted peers to restart.
                    completed=list(pool.map(one,wave))
                rows.extend(completed)
                write(group_dir/'partial.json',dict(rows=rows))
                if any(r['status']=='inconclusive' or uncertain(r) for r in completed):
                    halt='inconclusive execution, accounting or cleanup';break
            elapsed=time.monotonic()-started
            verify(plan,path,not scripted)
        except Exception as error:
            halt='validation/controller failure: '+type(error).__name__;provenance=False
            elapsed=time.monotonic()-started if started is not None else 0.000001
        group=dict(arm=arm,concurrency=concurrency,workload=plan['workload'],rows=rows,
                   protocol_sha256=protocol,inference_kind='scripted' if scripted else 'real',
                   elapsed_seconds=elapsed,bind_tested_source=True,provenance_valid=provenance)
        group['summary']=summarize(group)
        write(group_dir/'result.json',group);report['groups'].append(group)
        exercised={r['job_id'] for r in rows}
        report['unexercised'].extend(dict(group=group_index,arm=arm,task=n,reason=halt) for n in jobs if n not in exercised)
        write(output/'result.json',report)
        print(group_index,arm,concurrency,group['summary']['accepted'],halt,flush=True)
    wallet=Budget(wallet_path,plan['prices'],plan['campaign'],plan['per_run'])
    try:
        report['usage_upper']=wallet.totals()
        report['pending']=wallet.db.execute('SELECT COUNT(*) FROM requests WHERE usage IS NULL').fetchone()[0]
        report['wallet_halted']=bool(wallet.db.execute('SELECT 1 FROM halted').fetchone())
    finally:wallet.close()
    for arm in ['hrns','pi','opencode']:
        pair={g['concurrency']:g for g in report['groups'] if g['arm']==arm}
        if set(pair)=={1,4} and all(g['provenance_valid'] for g in pair.values()):report['comparisons'][arm]=compare(pair[1],pair[4])
    report.update(status='closed',stop_reason=halt,
                  scope='One exposed-family descriptive pilot; no statistical ranking,100/1000 useful agents or native Full fan claim.')
    write(output/'result.json',report)
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan',required=True,type=Path);parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--live',action='store_true');args=parser.parse_args()
    run(json.loads(args.plan.read_text()),args.plan,args.output,not args.live)
