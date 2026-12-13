"""Registered development ABBA: original-path vs grouped-path edit_many, no retries."""
import argparse,json,os,platform,subprocess,sys
from pathlib import Path
from run_coding_comparison_v1 import ROOT,cell,write,uncertain
from run_debug_lru_v1 import Script,task_digest,digest
from coding_debug_lru_v1 import seed
from qualify_debug_lru_v1 import grade_submission
from probe_clients import runtime_digest
from container_worker import Docker

def validate(plan,path,live):
 assert plan['kind']=='edit_batch_abba_v1' and plan['order']==['baseline','grouped','grouped','baseline']
 assert plan['model']=='gpt-6-luna' and plan['max_output']==4096 and plan['input_bound']==1050000
 assert plan['per_run']==dict(requests=24,tokens=2000000,micro_usd=5000000)
 assert plan['campaign']==dict(requests=96,tokens=8000000,micro_usd=20000000)
 assert plan['wall']==300 and plan['minimum_tests']==5 and plan['attempts_per_cell']==1
 assert plan['prices']==dict.fromkeys(['input','cached','cache_write','cache_write_12h','output'],1650000)
 assert plan['task_sha256']==task_digest() and plan['python_version']==sys.version and plan['platform']==platform.platform()
 assert {'eval/run_edit_batch_abba.py','eval/run_coding_comparison_v1.py','eval/run_debug_lru_v1.py','eval/coding_debug_lru_v1.py','eval/qualify_debug_lru_v1.py'}<=set(plan['sources'])
 assert {plan['baseline'],plan['grouped'],plan['mac_hrns']}<=set(plan['runtimes'])
 for name,expected in plan['sources'].items():assert digest(ROOT/name)==expected,name
 for name,expected in plan['runtimes'].items():assert runtime_digest(name)==expected,name
 for key in ['helper_image','rust_image']:Docker(plan['docker']).inspect(plan[key])
 if live:
  assert path.parent/'run-1'==Path(plan['live_output'])
  for name in [*plan['sources'],str(path.resolve().relative_to(ROOT))]:
   assert subprocess.check_output(['git','show','@{upstream}:'+name],cwd=ROOT)==(ROOT/name).read_bytes(),name

def run(plan,path,output,live=False):
 validate(plan,path,live)
 if live:assert output==Path(plan['live_output'])
 output.mkdir(mode=0o700);write(output/'driver.json',dict(pid=os.getpid(),external_model=live,plan_sha256=digest(path)))
 (output/'driver.py').write_bytes(Path(__file__).read_bytes())
 rows=[];halt=False
 for index,policy in enumerate(plan['order']):
  if halt:rows.append(dict(policy=policy,status='unexercised'));continue
  config=dict(plan,hrns=plan[policy]);run_id=f'edit-batch-{index}-{policy}'
  row=cell(config,output/f'{index}-{policy}',output/'wallet.sqlite','lru-repair','hrns',not live,run_id=run_id,script_factory=Script,seed_factory=seed,grader=grade_submission,minimum_tests=5)
  row.update(policy=policy,run_id=run_id);rows.append(row)
  halt=uncertain(row) or row['status']=='inconclusive'
  write(output/'result.json',dict(status='running',rows=rows,external_model=live));print(index,policy,row['status'],flush=True)
 validate(plan,path,live)
 report=dict(status='closed',rows=rows,external_model=live);write(output/'result.json',report);return report

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--live',action='store_true');a=p.parse_args()
 run(json.loads(a.plan.read_text()),a.plan.resolve(),a.output.resolve(),a.live)
