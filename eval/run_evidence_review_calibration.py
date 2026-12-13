"""One registered four-call review-only calibration; no coding trial replay."""
import argparse,hashlib,json,os,platform,shutil,subprocess,sys,tempfile,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/'sustained_goal'))
from budget import Budget
from gateway import normalized_usage
from native_upstream import NativeSocket,NATIVE_ERROR_KINDS
ROOT=Path(__file__).resolve().parents[1]
def digest(path):
 with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(path,value):Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
def feedback_verdict(response,limit=1024):
 text=''.join(p.get('text','') for m in response.get('output',[]) if m.get('type')=='message' and m.get('role')=='assistant' for p in m.get('content',[]) if p.get('type')=='output_text').strip(' \t\n\r\v\f')
 first,sep,feedback=text.partition('\n')
 if first not in ['accept','revise'] or not sep or not feedback.strip(' \t\n\r\v\f') or len(feedback.encode())>limit:return None,None
 return first,feedback

def verdict(response):
 text=''.join(p.get('text','') for m in response.get('output',[]) if m.get('type')=='message' and m.get('role')=='assistant' for p in m.get('content',[]) if p.get('type')=='output_text').strip(' \t\n\r\v\f')
 return text if text in ['accept','revise'] else None

def registered_effort(kind):
 efforts={'evidence_review_calibration_v1':'low','evidence_review_effort_calibration_v1':'high','evidence_review_feedback_calibration_v1':'high'}
 if kind not in efforts:raise ValueError('unregistered calibration kind')
 return efforts[kind]

def validate(plan,path,pushed=True):
 expected=dict(kind=plan['kind'],model='gpt-6-luna',effort=registered_effort(plan['kind']),max_output=4096,input_bound=1050000,attempts_per_case=1,wall_seconds=300,
  campaign=dict(requests=4,tokens=1500000,micro_usd=3000000),per_run=dict(requests=1,tokens=1100000,micro_usd=2000000),prices=dict.fromkeys(['input','cached','cache_write','cache_write_12h','output'],1650000))
 if plan['kind']=='evidence_review_feedback_calibration_v1':expected['feedback_bytes']=1024
 for key,value in expected.items():
  if plan.get(key)!=value:raise ValueError('frozen envelope changed: '+key)
 if plan['python_version']!=sys.version or plan['platform']!=platform.platform():raise ValueError('runtime platform changed')
 if digest(plan['binary'])!=plan['binary_sha256']:raise ValueError('broker binary changed')
 for name,sha in plan['sources'].items():
  if digest(ROOT/name)!=sha:raise ValueError('frozen source changed: '+name)
  if pushed and subprocess.check_output(['git','show','@{upstream}:'+name],cwd=ROOT)!=(ROOT/name).read_bytes():raise ValueError('source not pushed')
 if pushed and subprocess.check_output(['git','show','@{upstream}:'+str(path.relative_to(ROOT))],cwd=ROOT)!=path.read_bytes():raise ValueError('plan not pushed')
 rows=json.loads((ROOT/plan['cases']).read_text())
 if [r['id'] for r in rows]!=plan['order'] or len(rows)!=4:raise ValueError('case order changed')
 if [r['expected'] for r in rows]!=['revise','accept','revise','accept']:raise ValueError('registered labels changed')
 for r in rows:
  b=r['request']
  if b['model']!=plan['model'] or b['max_output_tokens']!=4096 or b.get('tools') or b.get('reasoning',{}).get('effort')!=plan['effort']:raise ValueError('review request differs')
  if plan['kind']=='evidence_review_feedback_calibration_v1':
   if len(b['input'])!=2 or b['input'][0].get('content')!=plan['decision_instruction'] or not b['input'][1].get('content','').startswith('Independently review the parent-selected original/current files against the requirements.'):raise ValueError('feedback frame differs')
  if r['id'] in json.dumps(b) or 'expected' in b:raise ValueError('evaluation labels leaked into request')
 if Path(plan['output'])!=path.parent/'run-1':raise ValueError('fixed output changed')
 return rows

def run(path,plan):
 rows=validate(plan,path);output=Path(plan['output']);output.mkdir(mode=0o700)
 wallet=Budget(output/'wallet.sqlite',plan['prices'],plan['campaign'],plan['per_run'])
 sockets=Path(tempfile.mkdtemp(prefix='hrns-review-calibration-',dir='/tmp'));broker=None;report=dict(status='running',cases=[],plan_sha256=digest(path));halt=None;start=time.monotonic()
 try:
  auth=Path.home()/'.local/share/hrns-control/auth'
  if json.loads((auth/'account.json').read_text()).get('chatgpt_account_id'):raise ValueError('registered output cap requires API-bound route')
  argv=[plan['binary'],'control','serve','--auth-dir',str(auth),'--run-dir',str(sockets/'broker'),'--model',plan['model'],'--effort',plan['effort'],'--reasoning-summary','auto','--verbosity','low','--max-requests','4','--max-tokens','1500000','--max-output-tokens','4096','--timeout','60']
  save(output/'invocation.json',dict(argv=argv))
  with (output/'broker.stdout').open('xb') as out,(output/'broker.stderr').open('xb') as err:broker=subprocess.Popen(argv,env=dict(PATH=os.defpath,HOME=str(Path.home())),stdin=subprocess.DEVNULL,stdout=out,stderr=err,start_new_session=True)
  report['broker_pid']=broker.pid;endpoint=sockets/'broker/inference.sock';deadline=time.monotonic()+5
  while not endpoint.exists():
   if broker.poll() is not None or time.monotonic()>deadline:raise RuntimeError('broker startup failed')
   time.sleep(.02)
  for case in rows:
   row=dict(id=case['id'],expected=case['expected'],status='unexercised');report['cases'].append(row)
   if halt or time.monotonic()-start>plan['wall_seconds']:halt=halt or 'campaign_wall';continue
   directory=output/case['id'];directory.mkdir();save(directory/'request.json',case['request'])
   try:
    wallet.reserve(case['id'],case['id'],plan['input_bound'],plan['max_output']);row['status']='admitted'
    response=NativeSocket(endpoint,65).complete(case['request']) # Exactly one submission.
    save(directory/'response.json',response)
    if response.get('model')!=plan['model']:raise ValueError('model mismatch')
    usage=normalized_usage('/v1/responses','application/json',json.dumps(response).encode(),split_cache_lifetimes=True);wallet.settle(case['id'],usage)
    if plan['kind']=='evidence_review_feedback_calibration_v1':
     choice,feedback=feedback_verdict(response,plan['feedback_bytes']);row['feedback']=feedback
     row['factuality']='requires_frozen_rubric_audit'
    else:choice=verdict(response)
    row.update(status='reviewed' if choice else 'protocol_invalid',choice=choice,correct=choice==case['expected'],usage=usage)
   except Exception as error:
    kind=getattr(error,'kind','unknown');kind=kind if isinstance(kind,str) and kind in NATIVE_ERROR_KINDS else 'unknown'
    row.update(status='inconclusive' if row['status']=='admitted' else 'unexercised',error_type=type(error).__name__,kind=kind);halt='admission_or_inference_or_accounting_failure'
    save(directory/'error.json',dict(error_type=type(error).__name__,kind=kind,usage_complete=False))
    if wallet.unresolved(case['id']):wallet.halt('unknown usage; reservation retained')
   save(output/'result.json',report)
 except Exception as error:halt='controller_failure';report['controller_error_type']=type(error).__name__
 finally:
  if broker:
   if broker.poll() is None:
    broker.terminate()
    try:broker.wait(timeout=5)
    except subprocess.TimeoutExpired:broker.kill();broker.wait(timeout=5)
   report['broker_exit']=broker.returncode
  if (sockets/'broker').exists():shutil.copytree(sockets/'broker',output/'broker-records',ignore=shutil.ignore_patterns('*.sock','lock'))
  try:validate(plan,path)
  except Exception:report['provenance_valid']=False;halt='final_provenance_failure'
  else:report['provenance_valid']=True
  seen={r['id'] for r in report['cases']};report['cases'].extend(dict(id=r['id'],expected=r['expected'],status='unexercised') for r in rows if r['id'] not in seen)
  report.update(status='closed',stop_reason=halt,usage_upper=wallet.totals(),unresolved=wallet.db.execute('SELECT COUNT(*) FROM requests WHERE usage IS NULL').fetchone()[0],wallet_halted=bool(wallet.db.execute('SELECT 1 FROM halted').fetchone()))
  wallet.close();shutil.rmtree(sockets);save(output/'result.json',report)
 return report
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--plan',type=Path,required=True);p.add_argument('--check-only',action='store_true');a=p.parse_args();path=a.plan.resolve();plan=json.loads(path.read_text())
 if a.check_only:validate(plan,path);print('pushed registration validated; no inference')
 else:print(json.dumps(run(path,plan)))
