"""Qualify the shared coding cell's explicit Codex route; scripted only."""
import argparse,copy,json
from pathlib import Path
from run_coding_comparison_v1 import ROOT,cell,Script,write
OPAQUE='SYNTHETIC_SHARED_CODEX_OPAQUE'
class CodexScript:
 def __init__(self,arm,task,model):self.calls=[];self.script=Script('hrns',task,model);self.model=model
 def complete(self,body):
  self.calls.append(copy.deepcopy(body));i=len(self.calls)
  if i>1 and sum(x.get('encrypted_content')==OPAQUE for x in body['input'])!=1:raise ValueError('opaque history')
  if i<=3:
   response=self.script.complete(body);response['output'][0]['namespace']='mcp__hrns_eval'
  elif i==4:response=dict(id='resp_codex_shared_final',object='response',status='completed',model=self.model,output=[dict(type='message',id='final',role='assistant',status='completed',content=[dict(type='output_text',text='Synthetic common coding finished.')])],usage=dict(input_tokens=20,output_tokens=5,total_tokens=25))
  else:raise ValueError('four-generation cap')
  if i==1:response['output'].insert(0,dict(type='reasoning',id='opaque_shared',summary=[],encrypted_content=OPAQUE))
  return response

def plan():
 p=json.loads((ROOT/'eval/evidence/coding-catalog-ab-v2-20261113/plan.json').read_text());cache=Path.home()/'Library/Caches/agent-worktrees/hrns/codex-linux-arm64-0.167.1'
 p.update(codex=str(cache/'codex'),codex_rg=str(cache/'rg'),codex_catalog=str(ROOT/'eval/evidence/codex-linux-tools-v2-20261113/compat-models.json'),mac_hrns=str(ROOT/'target/debug/hrns'),native_request_limit=8,max_output=128000,input_bound=1050000,bind_tested_source=True,wall=300)
 p['per_run']=p['campaign']=dict(requests=8,tokens=2000000,micro_usd=5000000)
 for key in ['sources','runtimes']:p.pop(key,None)
 p['kind']='codex_shared_coding_cell_development_v1';p['order']=[['intervals','codex']]
 p['prices']=dict.fromkeys(['input','cached','cache_write','cache_write_12h','output'],1650000)
 return p
if __name__=='__main__':
 a=argparse.ArgumentParser(description=__doc__);a.add_argument('--output',type=Path,required=True);args=a.parse_args();out=args.output.resolve();out.mkdir(mode=0o700);(out/'driver.py').write_bytes(Path(__file__).read_bytes());p=plan();write(out/'plan.json',p)
 r=cell(p,out/'cell',out/'wallet.sqlite','intervals','codex',True,script_factory=CodexScript,minimum_tests=2);write(out/'result.json',r);print(json.dumps({k:r.get(k) for k in ['status','grade','observed_positive_test_runs','usage_upper','unresolved','wallet_halted','drained']}));raise SystemExit(r['status']!='accepted')
