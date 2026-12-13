"""Bounded review-only native gateway calls; no Python reads of vendor auth."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile
import time
import urllib.request
from frame_task_v1.parent import ParentSession,policy
from frame_task_v1.accounting import normalize_usage,reconcile
from frame_task_v1.live import ROOT,write
from delivery import completed


def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def verify(path,root=ROOT):
    path=Path(path).resolve();plan=json.loads(path.read_text());root=Path(root).resolve()
    expected={'kind':'boundary_review_calibration_v1','model':'claude-sonnet-4-6','effort':'high','thinking':'disabled',
        'attempts_per_request':1,'requests':8,'max_output_tokens':4096,'feedback_bytes':1024,'max_tokens':557056,
        'wall_seconds':600,'stop_on_unknown':True}
    for key,value in expected.items():
        if json.dumps(plan.get(key))!=json.dumps(value):raise ValueError('review envelope changed: '+key)
    for category in ['sources','runtimes']:
        if not plan.get(category):raise ValueError('missing frozen inputs')
        for name,sha in plan[category].items():
            if category=='sources' and (Path(name).is_absolute() or '..' in Path(name).parts):raise ValueError('invalid source path')
            if category=='runtimes' and not Path(name).is_absolute():raise ValueError('runtime must be absolute')
            p=root/name if category=='sources' else Path(name)
            if not p.is_file() or p.is_symlink() or digest(p)!=sha:raise ValueError('frozen input changed')
    from .cases import ordered
    rows=json.loads((root/plan['cases']).read_text())
    if rows!=ordered():raise ValueError('frozen review requests differ from product question captures')
    if len(rows)!=8 or [r['boundary'] for r in rows]!=[False,True,True,False,False,True,True,False]:raise ValueError('case order changed')
    for row in rows:
        body=row['request']
        if body.get('model')!=plan['model'] or body.get('max_output_tokens')!=4096 or body.get('reasoning')!={'effort':'high'} or body.get('tools'):raise ValueError('review request changed')
    if not (root/plan['output']).resolve().is_relative_to(root/'eval/evidence'):raise ValueError('invalid output')
    required={'eval/boundary_review_v1/runner.py','eval/boundary_review_v1/cases.py','eval/frame_task_v1/parent.py',
        'eval/frame_task_v1/accounting.py',plan['cases']}
    if not required<=set(plan['sources']) or plan['runtimes'].get(plan['parent'])!=digest(plan['parent']):raise ValueError('runner/parent not frozen')
    entries=dict(plan['sources']);entries[path.relative_to(root).as_posix()]=digest(path)
    raw=subprocess.check_output(['git','archive','@{upstream}','--',*entries],cwd=root,timeout=30)
    if len(raw)>32*1024*1024:raise ValueError('archive bound')
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        for name,sha in entries.items():
            member=archive.getmember(name)
            if not member.isfile() or hashlib.sha256(archive.extractfile(member).read()).hexdigest()!=sha:raise ValueError('inputs not pushed')
    return plan


def verdict(response,limit=1024):
    text=''.join(p.get('text','') for item in response.get('output',[]) if item.get('type')=='message' and item.get('role')=='assistant' for p in item.get('content',[]) if p.get('type')=='output_text').strip(' \t\r\n\v\f')
    first,sep,feedback=text.partition('\n')
    if first not in ['accept','revise'] or not sep or not feedback.strip(' \t\r\n\v\f') or len(feedback.encode())>limit:return None,None
    return first,feedback


def submit(access,body):
    request=urllib.request.Request(access['base_url']+'/responses',data=json.dumps(body).encode(),
        headers={'Authorization':'Bearer '+access['token'],'Content-Type':'application/json'},method='POST')
    with urllib.request.urlopen(request,timeout=185) as stream:
        raw=stream.read(1048577)
    if len(raw)>1048576:raise ValueError('response exceeds bound')
    return completed(raw)


def execute(rows,output,parent,*,transport=submit,wall=600):
    output.mkdir();start=time.monotonic();observations=[];halt=None;usage_rows=[];begun=False
    try:
        parent.start();begun=True
        for index,row in enumerate(rows):
            item=dict(index=index,case_id=row['case_id'],boundary=row['boundary'],expected=row['expected'],status='unexercised')
            observations.append(item)
            if halt:continue
            if time.monotonic()-start>wall:halt='campaign_wall';continue
            folder=output/('request-'+str(index));folder.mkdir();write(folder/'request.json',row['request'])
            try:
                response=transport(parent.access,row['request']);write(folder/'response.json',response)
                if response.get('model')!='claude-sonnet-4-6' or response.get('status')!='completed':raise ValueError('response identity or completion missing')
                usage=normalize_usage('hrns',response.get('usage'));item['usage']=usage
                usage_rows.append(dict(event=dict(type='assistant',usage=response['usage'])))
                chosen,feedback=verdict(response);item.update(status='matched' if chosen==row['expected'] else 'unknown_verdict' if chosen is None else 'mismatched',chosen=chosen,feedback=feedback)
            except Exception as error:
                item.update(status='inconclusive',error_type=type(error).__name__);halt='unknown_usage_or_response; no further submission'
            write(output/'progress.json',dict(rows=observations,halt=halt))
    except Exception as error:halt='parent_startup_'+type(error).__name__
    finally:
        closure=parent.close()
    for index in range(len(observations),len(rows)):
        row=rows[index];observations.append(dict(index=index,case_id=row['case_id'],boundary=row['boundary'],expected=row['expected'],status='unexercised'))
    stdout=output/'usage-events.jsonl';stdout.write_text(''.join(json.dumps(r)+'\n' for r in usage_rows))
    accounting=reconcile('hrns',stdout,parent.output/'records/inference',policy('hrns')) if begun and usage_rows else {'matched':False}
    report=dict(closed=True,rows=observations,halt=halt,parent=closure,accounting=accounting,
        known_accounting=accounting.get('matched') is True,scope='review-only calibration, not coding/repair outcome',
        qualified=not halt and closure.get('clean') is True and accounting.get('matched') is True)
    write(output/'result.json',report);return report


def run(path):
    plan=verify(path);output=ROOT/plan['output']
    if output.exists():raise ValueError('run already claimed')
    # Claim the outer path before constructing the parent, which owns only its child.
    output.mkdir(mode=0o700)
    parent=ParentSession(plan['parent'],'hrns',output/'parent',registration=path)
    # Constructor creates parent evidence directory, so claim outer before execution.
    return execute_existing(plan,path,output,parent)


def execute_existing(plan,path,output,parent):
    # Parent constructor creates output/parent. Move no evidence: execute's claim is
    # represented by the exclusive registration marker, and its rows run once.
    marker=output/'claim.json'
    with marker.open('x') as stream:json.dump({'plan_sha256':digest(path)},stream)
    rows=json.loads((ROOT/plan['cases']).read_text())
    result=execute(rows,output/'run',parent,wall=plan['wall_seconds'])
    try:verify(path);result['runtime_unchanged']=True
    except (ValueError,OSError,subprocess.SubprocessError):result.update(runtime_unchanged=False,qualified=False)
    write(output/'run/result.json',result);return result


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--check-only',action='store_true');a=p.parse_args()
    if a.check_only:verify(a.plan);print('pushed review-only registration verified; no inference')
    else:print(json.dumps(run(a.plan)))
