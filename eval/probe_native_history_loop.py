"""Actual Full read/write loop against a synthetic native-history Unix fixture.
No upstream endpoint or credentials; independently check the last frame using
the real Rust controller with empty auth. This is not model ability or TUI QA.
"""
import argparse,copy,difflib,hashlib,json,os,select,socketserver,struct,subprocess,tempfile,threading
from pathlib import Path
from baseline_probe import capture
from sustained_goal.native_upstream import NativeSocket,NativeError

KEY='_hrns_anthropic_block'
SEED='NATIVE_LOOP_SEED'
CONTENT='NATIVE_LOOP_WRITTEN\n'
MARKER='NATIVE_HISTORY_LOOP_OK'
ROOT=Path(__file__).resolve().parents[1]

def digest(value):
 return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def clean(block):
 block=copy.deepcopy(block);block.pop('cache_control',None)
 if block.get('type')=='tool_result' and isinstance(block.get('content'),list):block['content']=[clean(b) for b in block['content']]
 return block
def text(value):
 if isinstance(value,str):return value
 return '\n'.join(b['text'] for b in value if isinstance(b,dict) and isinstance(b.get('text'),str)) if isinstance(value,list) else ''

def project(body,thinking=None):
 """Independent narrow fixture projection; the Rust empty-auth check is decisive."""
 tools=[]
 for group in body.get('tools',[]):
  for tool in group.get('tools',[group]):
   tools.append(dict(name=tool['name'],description=tool.get('description',''),input_schema=tool.get('parameters',{'type':'object'})))
 system='\n\n'.join(text(i.get('content')) for i in body['input'] if i.get('role') in ['system','developer'])
 system=[dict(type='text',text=system)] if system else None
 prefix=digest(dict(native_prefix_v=1,system=system,tools=tools or None))
 if thinking is not None:prefix=digest(dict(prefix=prefix,thinking=dict(type=thinking)))
 messages=[]
 def add(role,block):
  nonlocal prefix
  prefix=digest(dict(prefix=prefix,role=role,block=clean(block)))
  if messages and messages[-1]['role']==role:messages[-1]['content'].append(block)
  else:messages.append(dict(role=role,content=[block]))
 for item in body['input']:
  meta=item.get(KEY)
  if meta is not None:
   if not messages:add('user',dict(type='text',text='Continue.'))
   if meta['model']!=body['model'] or meta['prefix_sha256']!=prefix:raise ValueError('native prefix/model mismatch')
   add('assistant',copy.deepcopy(meta['block']));continue
  kind=item.get('type');role=item.get('role')
  if kind=='reasoning' or role in ['system','developer']:continue
  if kind=='function_call':
   if not messages:add('user',dict(type='text',text='Continue.'))
   add('assistant',dict(type='tool_use',id=item['call_id'],name=item['name'],input=json.loads(item['arguments'])))
  elif kind=='function_call_output':add('user',dict(type='tool_result',tool_use_id=item['call_id'],content=text(item['output'])))
  elif role in ['user','assistant']:
   content=text(item.get('content'))
   if content:
    if not messages and role=='assistant':add('user',dict(type='text',text='Continue.'))
    add(role,dict(type='text',text=content))
  else:raise ValueError('unsupported fixture history')
 if not messages:add('user',dict(type='text',text='Continue.'))
 return dict(system=system,tools=tools,messages=messages),prefix

def reply(body,step,prefix):
 if step>=4:raise ValueError('frozen four-request cap')
 action=[('read',dict(path='README.md')),('write',dict(path='README.md',content=CONTENT)),('read',dict(path='README.md'))]
 blocks=[dict(type='thinking',thinking='',signature=f'SYNTHETIC_SIGNATURE_{step}')]
 if step<3:
  name,args=action[step];blocks.append(dict(type='tool_use',id=f'loop{step}',name=name,input=args))
 else:blocks.append(dict(type='text',text=MARKER))
 output=[]
 for index,block in enumerate(blocks):
  item=dict(id=f'loop_{step}_{index}',status='completed')
  if block['type']=='thinking':item.update(type='reasoning',summary=[])
  elif block['type']=='tool_use':item.update(type='function_call',call_id=block['id'],name=block['name'],namespace='hrns',arguments=json.dumps(block['input'],ensure_ascii=False,separators=(',',':')))
  else:item.update(type='message',role='assistant',content=[dict(type='output_text',text=block['text'])])
  item[KEY]=dict(version=1,model=body['model'],prefix_sha256=prefix,block=block)
  prefix=digest(dict(prefix=prefix,role='assistant',block=clean(block)));output.append(item)
 return dict(status='completed',model=body['model'],output=output,usage=dict(input_tokens=64,output_tokens=16,total_tokens=80,input_tokens_details=dict(cached_tokens=0,cache_write_tokens=0)))

class Handler(socketserver.BaseRequestHandler):
 def handle(self):
  self.request.settimeout(10)
  def exact(n):
   result=b''
   while len(result)<n:
    part=self.request.recv(n-len(result))
    if not part:raise ValueError('truncated local frame')
    result+=part
   return result
  try:
   size=struct.unpack('>I',exact(4))[0]
   if not 0<size<=1024*1024:raise ValueError('frame bound')
   body=json.loads(exact(size))
   if body==dict(hrns_control='budget_status'):
    self.server.controls.append(body)
    if len(self.server.controls)>128:raise ValueError('control request cap')
    response=dict(hrns_control='budget_status',requests_remaining=max(0,4-len(self.server.responses)),
                  token_threshold_remaining=50000-80*len(self.server.responses),estimated_total_tokens=False)
    raw=json.dumps(response).encode();self.request.sendall(struct.pack('>I',len(raw))+raw);return
   step=len(self.server.responses);self.server.requests.append(body)
   if body['model']!='claude-fixture' or body['reasoning']!={'effort':'low'}:raise ValueError('frozen model/effort')
   projection,prefix=project(body,getattr(self.server,'thinking',None))
   offered={t['name'] for t in projection['tools']}
   if not {'read','write'}<=offered:raise ValueError('missing legitimate tools')
   tool_results=[text(i.get('output')) for i in body['input'] if i.get('type')=='function_call_output']
   if step==1 and not any(SEED in value for value in tool_results):raise ValueError('initial read not observed')
   if step==3 and not any(CONTENT.strip() in value for value in tool_results):raise ValueError('post-write read not observed')
   hook=getattr(self.server,'before_generation',None)
   if hook is not None and hook(body,step,projection,prefix) is False:return
   response=reply(body,step,prefix)
   self.server.projections.append(projection);self.server.responses.append(response)
  except Exception as error:
   self.server.failure=type(error).__name__;self.server.failed.set()
   response=dict(error=dict(kind='policy',retryable=False,message='Synthetic fixture stopped; no upstream.'))
  raw=json.dumps(response,ensure_ascii=False).encode();self.request.sendall(struct.pack('>I',len(raw))+raw)

def check_controller(binary,body,parent,out,thinking=None):
 auth=parent/'empty-auth';auth.mkdir(mode=0o700);run=parent/'controller'
 command=[str(binary),'serve','--auth-dir',str(auth),'--run-dir',str(run),'--model','claude-fixture','--max-requests','1','--max-tokens','50000']
 if thinking is not None:command+=['--anthropic-thinking',thinking]
 with (out/'controller.stderr').open('wb') as err:
  process=subprocess.Popen(command,env=dict(PATH='',HOME=str(parent)),stdout=subprocess.PIPE,stderr=err)
  try:
   if not select.select([process.stdout],[],[],8)[0] or process.stdout.readline()!=b'Native inference broker ready\n':raise ValueError('controller startup')
   try:result=NativeSocket(run/'inference.sock',10).complete(body)
   except NativeError as error:result=dict(error=dict(kind=error.kind,retryable=False))
   report=dict(response=result,budget_absent=not (run/'budget.json').exists(),attempts_absent=not list(run.glob('request-*.json')))
  finally:
   process.terminate()
   try:process.wait(timeout=8)
   except subprocess.TimeoutExpired:process.kill();process.wait(timeout=3);raise
   process.stdout.close()
  report.update(exit_code=process.returncode,socket_removed=not (run/'inference.sock').exists())
 return report

def run(output,binary,controller,thinking=None):
 output.mkdir(mode=0o700);(output/'driver.py').write_bytes(Path(__file__).read_bytes())
 cache=Path.home()/'Library/Caches/agent-worktrees/hrns';cache.mkdir(parents=True,exist_ok=True)
 hashes={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [binary,controller]}
 plan=dict(track='actual Full headless loop; synthetic native history; no model ability or TUI claim',binary_sha256=hashes,script=['read README.md','write README.md','read README.md','report fixed marker'],max_synthetic_requests=4,candidate_wall_seconds=60,external_model_calls=0,seed=SEED+'\n',expected=CONTENT,terminal_status=['answered','completed'],session_completed_required=True,native_controller_expected='auth with no reservation or fallback')
 plan['parent_thinking']=thinking
 (output/'plan.json').write_text(json.dumps(plan,indent=2)+'\n')
 report=dict(status='inconclusive',external_model_calls=0,actual_credentials_read=False);owned=[]
 with tempfile.TemporaryDirectory(prefix='hrns-native-loop-',dir=cache) as workspace,tempfile.TemporaryDirectory(prefix='hn-loop-',dir='/tmp') as private:
  root=Path(workspace);parent=Path(private);(root/'README.md').write_text(SEED+'\n')
  home=parent/'home';home.mkdir(mode=0o700);endpoint=parent/'model.sock'
  server=socketserver.UnixStreamServer(str(endpoint),Handler);server.thinking=thinking;server.requests=[];server.controls=[];server.responses=[];server.projections=[];server.failure=None;server.failed=threading.Event()
  thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  config=dict(model='claude-fixture',model_options=dict(reasoning_effort='low'),broker_socket=str(endpoint),max_requests=8,max_total_tokens=50000,context_bytes=131072,max_output_tokens=2048)
  path=parent/'config.json';path.write_text(json.dumps(config));(output/'config.json').write_text(json.dumps(config,indent=2)+'\n')
  argv=[str(binary),'--root',str(root),'--preset','full','--config',str(path),'--session','native-loop','--json','-p','Read README.md, replace its contents with NATIVE_LOOP_WRITTEN followed by a newline, read it back, then report completion.']
  (output/'invocation.json').write_text(json.dumps(argv,indent=2)+'\n')
  try:
   result=capture(argv,root,dict(PATH='/usr/bin:/bin',HOME=str(home),LANG='en_US.UTF-8',TERM='dumb'),60,output_limit=2*1024*1024,process_started=owned.append,cancelled=server.failed.is_set)
   (output/'candidate.stdout').write_bytes(result.stdout);(output/'candidate.stderr').write_bytes(result.stderr)
   report.update(candidate_exit=result.returncode,final_marker=MARKER.encode() in result.stdout)
   report['artifact_matches']=(root/'README.md').read_text()==CONTENT
   (output/'README.final.txt').write_bytes((root/'README.md').read_bytes())
   state=root/'.hrns/native-loop.json'
   if state.exists():
    (output/'candidate-state.json').write_bytes(state.read_bytes());saved=json.loads(state.read_bytes())
    report['terminal_answer']=saved.get('completed') is True and saved.get('last_outcome',{}).get('status') in ['answered','completed'] and MARKER in saved.get('last_outcome',{}).get('summary','')
    report['last_outcome']=saved.get('last_outcome')
   if server.requests:report['native_controller']=check_controller(controller,server.requests[-1],parent,output,thinking)
  except Exception as error:
   report['error_type']=type(error).__name__
   for name,attribute in [('candidate.stdout','output'),('candidate.stderr','stderr')]:
    if not (output/name).exists():(output/name).write_bytes(getattr(error,attribute,None) or b'')
  finally:
   server.shutdown();server.server_close();thread.join(3)
   report.update(fixture_failure=server.failure,fixture_stopped=not thread.is_alive(),requests=len(server.requests),control_requests=len(server.controls))
   (output/'controls.json').write_text(json.dumps(server.controls,indent=2)+'\n')
   (output/'requests.json').write_text(json.dumps(server.requests,ensure_ascii=False,indent=2)+'\n')
   (output/'responses.json').write_text(json.dumps(server.responses,ensure_ascii=False,indent=2)+'\n')
   (output/'native-projections.json').write_text(json.dumps(server.projections,ensure_ascii=False,indent=2)+'\n')
   (output/'candidate.patch').write_text(''.join(difflib.unified_diff((SEED+'\n').splitlines(True),(root/'README.md').read_text().splitlines(True),fromfile='a/README.md',tofile='b/README.md')))
   (output/'README.final.txt').write_bytes((root/'README.md').read_bytes())
   state=root/'.hrns/native-loop.json'
   if state.exists():(output/'candidate-state.json').write_bytes(state.read_bytes())
   report['candidate_groups_absent']=True
   for process in owned:
    try:os.killpg(process.pid,0);report['candidate_groups_absent']=False
    except ProcessLookupError:pass
   report['binary_unchanged']=all(hashlib.sha256(Path(p).read_bytes()).hexdigest()==h for p,h in hashes.items())
 c=report.get('native_controller',{})
 if (report.get('candidate_exit')==0 and report.get('final_marker') and report.get('terminal_answer') and report.get('artifact_matches') and report['requests']==4
     and not server.failure and report['fixture_stopped'] and report['candidate_groups_absent'] and report['binary_unchanged']
     and c.get('response',{}).get('error',{}).get('kind')=='auth' and c.get('budget_absent') and c.get('attempts_absent') and c.get('socket_removed')):report['status']='qualified'
 (output/'result.json').write_text(json.dumps(report,indent=2)+'\n');return report

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--thinking',choices=['adaptive','disabled']);a=p.parse_args()
 result=run(a.output.resolve(),(ROOT/'target/debug/hrns').resolve(),(ROOT/'target/debug/hrns-control').resolve(),a.thinking)
 print(json.dumps(result));raise SystemExit(result['status']!='qualified')
