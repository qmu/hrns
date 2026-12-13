"""One pushed, fixed native Codex common-tool coding attempt; no retries."""
import argparse,hashlib,json,platform,subprocess,sys
from pathlib import Path
from run_coding_comparison_v1 import ROOT,cell,write

def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def validate(path,p):
 assert p['kind']=='codex_common_first_real_task_v1' and p['model']=='gpt-6-luna' and p['task']=='intervals'
 assert p['max_output']==128000 and p['input_bound']==1050000 and p['native_request_limit']==8 and p['wall']==300
 assert p['per_run']==p['campaign']==dict(requests=8,tokens=2000000,micro_usd=5000000)
 assert p['prices']==dict.fromkeys(['input','cached','cache_write','cache_write_12h','output'],1650000)
 assert p['platform']==platform.platform() and p['python']==sys.version
 for name,sha in p['sources'].items():
  assert digest(ROOT/name)==sha,name
  assert subprocess.check_output(['git','show','@{upstream}:'+name],cwd=ROOT)==(ROOT/name).read_bytes(),name
 for name,sha in p['runtimes'].items():assert digest(name)==sha,name
 assert subprocess.check_output(['git','show','@{upstream}:'+str(path.resolve().relative_to(ROOT))],cwd=ROOT)==path.read_bytes()
if __name__=='__main__':
 a=argparse.ArgumentParser(description=__doc__);a.add_argument('--plan',type=Path,required=True);a.add_argument('--output',type=Path);a.add_argument('--check-only',action='store_true');args=a.parse_args();p=json.loads(args.plan.read_text());validate(args.plan,p)
 if args.check_only:print('pushed registration and runtime hashes match');raise SystemExit(0)
 if args.output is None:a.error('--output required')
 out=args.output.resolve();out.mkdir(mode=0o700);(out/'driver.py').write_bytes(Path(__file__).read_bytes());(out/'plan.json').write_bytes(args.plan.read_bytes())
 result=cell(p,out/'cell',out/'wallet.sqlite','intervals','codex',False,run_id='codex-first-real-20261114',minimum_tests=2)
 write(out/'result.json',result);validate(args.plan,p)
 print(json.dumps({k:result.get(k) for k in ['status','grade','native_completed','observed_positive_test_runs','usage_upper','unresolved','wallet_halted','drained','broker_exit']}));raise SystemExit(result['status']!='accepted')
