"""One pushed four-cell policy comparison. No replay, replacement or replenishment."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from frame_task_v1.comparison import verify_pushed,LIMITS
from frame_task_v1.single import run_single
from frame_task_v1.live import ROOT,write

ORDER=[('csv-record','baseline'),('csv-record','stable'),('ttl-cache','stable'),('ttl-cache','baseline')]


def verify(path):
    path=path.resolve();value=json.loads(path.read_text())
    relative=path.relative_to(ROOT).as_posix()
    if subprocess.check_output(['git','show','@{upstream}:'+relative],cwd=ROOT)!=path.read_bytes():raise ValueError('campaign not pushed')
    if value['kind']!='stable_policy_campaign_v1' or value['order']!=[list(x) for x in ORDER] or value['attempts_per_cell']!=1:raise ValueError('campaign contract changed')
    if value['max_requests']!=32 or value['max_token_threshold_sum']!=4*LIMITS['max_tokens']:raise ValueError('aggregate grant changed')
    if value['stop_policy']!='stop_on_inconclusive_or_unknown_usage_or_identity_or_cleanup':raise ValueError('stop rule changed')
    if len(value['cells'])!=4:raise ValueError('four cells required')
    output=ROOT/value['output'];plans=[]
    for index,(relative,(task,arm)) in enumerate(zip(value['cells'],ORDER)):
        selected=ROOT/relative;plan=verify_pushed(selected,ROOT)
        if plan['task_name']!=task or plan['policy_arm']!=arm or plan['execution_scope']!={'kind':'independent_cell_v1','client':'hrns'}:raise ValueError('cell identity changed')
        if ROOT/plan['output']!=output/('cell-'+str(index)+'-'+task+'-'+arm):raise ValueError('cell output changed')
        plugins=plan['runtime_plan'].get('coding_plugins',[])
        if plugins!=([] if arm=='baseline' else [str(ROOT/'recipes/coding_stable_tools.lua')]):raise ValueError('arm policy changed')
        plans.append((selected,plan))
    for first,second in [(0,1),(3,2)]:
        a,b=plans[first][1],plans[second][1]
        for key in ['task_sha256','seed_sha256','model','limits','parent','report_policy','sources']:
            if a[key]!=b[key]:raise ValueError('paired controlled variable changed: '+key)
        for key in ['configuration_sha256','task_identity','transport_policy']:
            if a['frontend_bundles']['hrns'][key]!=b['frontend_bundles']['hrns'][key]:raise ValueError('paired frontend setting changed: '+key)
        ra,rb=dict(a['runtime_plan']),dict(b['runtime_plan']);ra.pop('coding_plugins',None);rb.pop('coding_plugins',None)
        # Each cell owns a restricted catalog file; hashes and rendered non-hrns
        # metadata bind those files. They are not used by the scheduled hrns client.
        ra.pop('codex_catalog');rb.pop('codex_catalog')
        if ra!=rb:raise ValueError('paired runtime changed')
    return value,plans


def summarize(rows):
    pairs=[]
    for name,base,stable in [('csv-record',0,1),('ttl-cache',3,2)]:
        a,b=rows[base],rows[stable];accepted=a.get('status')==b.get('status')=='accepted'
        pair=dict(task=name,equally_accepted=accepted)
        if accepted:
            x,y=a['budget']['tokens'],b['budget']['tokens'];pair.update(baseline_tokens=x,stable_tokens=y,stable_to_baseline_tokens=y/x if x else None)
        pairs.append(pair)
    return pairs


def run(path):
    campaign,plans=verify(path);output=ROOT/campaign['output']
    if output.exists() or any((ROOT/p['output']).exists() for _,p in plans):raise ValueError('campaign already claimed')
    output.mkdir();write(output/'campaign.json',campaign)
    rows=[dict(task=task,arm=arm,status='unexercised') for task,arm in ORDER];stopped=None
    for index,(selected,plan) in enumerate(plans):
        if stopped:break
        result=run_single(plan,ROOT/plan['output'],registration=selected)['record']
        rows[index]=dict(result,task=plan['task_name'],arm=plan['policy_arm'])
        if result.get('status') not in ('accepted','rejected') or result.get('assessment',{}).get('known_usage') is not True or not all(result.get('assessment',{}).get('validity',{}).values()) or result.get('cleanup_confirmed') is not True:
            stopped='cell-'+str(index)+' uncertainty; remaining cells unexercised'
        write(output/'result.json',dict(closed=False,rows=rows,stopped=stopped))
    report=dict(closed=True,rows=rows,stopped=stopped,pairs=summarize(rows),general_rank_established=False,
        scope='one observation per task/arm; no within-family replication or default promotion')
    write(output/'result.json',report);return report


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--check-only',action='store_true');a=p.parse_args()
    if a.check_only:verify(a.plan);print('pushed four-cell registration verified; no inference')
    else:
        report=run(a.plan);print(json.dumps({'closed':report['closed'],'stopped':report['stopped'],'pairs':report['pairs']}))
