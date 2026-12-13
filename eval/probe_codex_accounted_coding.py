"""Actual configured Codex/MCP coding through the explicit synthetic accounting path."""
import argparse,copy,json,hashlib
from pathlib import Path
from probe_codex_common_coding import Fixture,run,ROOT
from codex_common_upstream import CodexCommonUpstream,PROFILE
from gateway import Gateway
from delivery import completed
OPAQUE='SYNTHETIC_OPAQUE_COMMON_KEEP_EXACT'
class Transport:
 def __init__(self,fixture):self.fixture=fixture;self.calls=[];self.history_checks=0
 def complete(self,body):
  self.calls.append(copy.deepcopy(body))
  if len(self.calls)>1:
   opaque=[i for i in body['input'] if i.get('type')=='reasoning' and i.get('encrypted_content')==OPAQUE]
   if len(opaque)!=1:raise ValueError('opaque native history not preserved')
   self.history_checks+=1
  status,payload=Fixture.reply(self.fixture,'/v1/responses',body)
  if status!=200:raise ValueError('coding fixture refused')
  value=completed(payload)
  if len(self.calls)==1:value['output'].insert(0,dict(type='reasoning',id='opaque_common',summary=[],encrypted_content=OPAQUE))
  return value
class AccountedFixture(Fixture):
 def __init__(self,model,task,output):
  super().__init__(model,task);self.transport=Transport(self);cap=dict(tokens=10000,micro_usd=10000,requests=4)
  self.gateway=Gateway(output/'accounting',output/'wallet.sqlite',dict(input=1000,cached=1000,cache_write=1000,output=1000),cap,cap,'synthetic-codex',model,100,50,CodexCommonUpstream(self.transport,model),request_profile=PROFILE)
 def reply(self,path,body):
  if path=='/v1/responses':
   status,media,payload=self.gateway.dispatch(path,body);return status,payload
  return super().reply(path,body)
def execute(output):
 holders=[]
 def factory(model,task):
  fixture=AccountedFixture(model,task,output);holders.append(fixture);return fixture
 try:raw=run(output,'intervals',True,True,fixture_factory=factory)
 finally:
  if holders:holders[0].gateway.server_close()
 if not holders:raise ValueError('fixture not created')
 fixture=holders[0];w=fixture.gateway.wallet()
 try:
  totals=w.totals('synthetic-codex');unresolved=len(w.unresolved('synthetic-codex'));halted=bool(w.db.execute('SELECT reason FROM halted').fetchone())
 finally:w.close()
 (output/'accounting-driver.py').write_bytes(Path(__file__).read_bytes())
 result=dict(status='qualified' if raw['status']=='qualified' and totals['requests']==4 and totals['tokens']==8 and unresolved==0 and not halted and fixture.transport.history_checks==3 else 'inconclusive',coding_status=raw['status'],synthetic_usage=totals,unresolved=unresolved,halted=halted,opaque_continuations=fixture.transport.history_checks,requests_unchanged=fixture.transport.calls==[r['body'] for r in fixture.requests],external_model_requests=0)
 if not result['requests_unchanged']:result['status']='inconclusive'
 (output/'accounting-result.json').write_text(json.dumps(result,indent=2)+'\n')
 (output/'forwarded-requests.json').write_text(json.dumps(fixture.transport.calls,indent=2)+'\n')
 return result
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args();r=execute(a.output.resolve());print(json.dumps(r));raise SystemExit(r['status']!='qualified')
