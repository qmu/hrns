"""Fixed four-rotation request-wait RSS observations; no inference or retries."""
import argparse,json,platform,statistics,subprocess
from pathlib import Path
from readiness import ROOT,run_arm,runtime_digest,sha,write
ARMS=['hrns','pi','opencode','claude_code']
ORDERS=[ARMS[i:]+ARMS[:i] for i in range(4)]
def validate(path,plan,pushed=True):
 if plan['kind']!='selected_request_wait_rss_rotations_v1' or plan['orders']!=ORDERS or set(plan['products'])!=set(ARMS):raise ValueError('fixed products/order changed')
 if plan['maximum_cells']!=16 or plan['native_wall_per_cell']!=25 or plan['expected_local_requests_per_cell']!=1:raise ValueError('fixed bounds changed')
 if platform.platform()!=plan['platform']:raise ValueError('platform changed')
 for name,expected in plan['sources'].items():
  if sha(ROOT/name)!=expected:raise ValueError('source changed: '+name)
 for name,expected in plan['runtimes'].items():
  if runtime_digest(name)!=expected:raise ValueError('runtime changed: '+name)
 if pushed:
  names=[*plan['sources'],str(path.resolve().relative_to(ROOT))]
  for name in names:
   if subprocess.check_output(['git','show','@{upstream}:'+name],cwd=ROOT)!=(ROOT/name).read_bytes():raise ValueError('input not pushed: '+name)
def execute(path,plan,out):
 validate(path,plan);out.mkdir(mode=0o700);rows=[];halt=False
 for round_index,order in enumerate(ORDERS):
  for position,arm in enumerate(order):
   cell=f'{round_index}-{position}-{arm}';record=dict(cell=cell,round=round_index,position=position,arm=arm)
   if halt:record.update(status='unexercised_after_stop')
   else:
    try:
     row=run_arm(arm,plan['products'][arm],out/cell,plan['pi']);record.update(status='qualified' if row['qualified'] else 'failed',result=row)
    except Exception as error:record.update(status='inconclusive',error_type=type(error).__name__)
    if record['status']!='qualified':halt=True
   rows.append(record);write(out/'progress.json',dict(rows=rows,halted=halt))
 # Never widen a failed run into a clean median using a reduced denominator.
 unchanged=all(sha(ROOT/n)==s for n,s in plan['sources'].items()) and all(runtime_digest(n)==s for n,s in plan['runtimes'].items())
 summary={}
 if not halt and unchanged:
  for arm in ARMS:
   values=[r['result']['request_wait_median_rss_kib']/1024 for r in rows if r['arm']==arm]
   summary[arm]=dict(samples=len(values),median_mib=statistics.median(values),minimum_mib=min(values),maximum_mib=max(values))
 result=dict(kind=plan['kind'],plan_sha256=sha(path),closed=not halt and unchanged,inputs_unchanged=unchanged,rows=rows,summary=summary,external_model_requests=0,scope=plan['scope']);write(out/'result.json',result);return result
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--plan',type=Path,required=True);p.add_argument('--out',type=Path);p.add_argument('--check-only',action='store_true');a=p.parse_args();plan=json.loads(a.plan.read_text())
 if a.check_only:validate(a.plan,plan);print('pushed synthetic registration validated')
 else:
  if a.out is None:p.error('--out is required')
  result=execute(a.plan,plan,a.out.resolve());print(json.dumps({k:v for k,v in result.items() if k!='rows'}));raise SystemExit(not result['closed'])
