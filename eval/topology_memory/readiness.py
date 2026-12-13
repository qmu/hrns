"""Five isolated native headless request-readiness controls, synthetic only."""
import argparse,hashlib,json,os,platform,statistics,subprocess,sys,tempfile,threading,time
from contextlib import contextmanager,ExitStack
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
BASE=Path(__file__).resolve().parent;ROOT=BASE.parents[1]
sys.path[:0]=[str(BASE.parent/'sustained_goal'),str(BASE.parent)]
from sampler import Topology,snapshot
from baseline_probe import capture,events,assess,setup
from macos_client_sandbox import profile
from run_native_codex_gateway import configure
from probe_missing_harnesses import claude_stream
from test_adapters import responses
from adapters import Adapter
from probe_clients import runtime_digest
from opencode_server import private_server
MARKER='LOCAL_READINESS_ONLY';MODEL='gpt-6-luna'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(p,x):p.write_text(json.dumps(x,indent=2)+'\n')
class Fixture(ThreadingHTTPServer):
 daemon_threads=True
 def __init__(self,model):
  self.model=model;self.requests=[];self.ready_at=self.released_at=None;self.cancel=threading.Event();self.lock=threading.Lock()
  super().__init__(('127.0.0.1',0),Handler)
 def reply(self,path,body):
  with self.lock:
   self.requests.append(dict(path=path,body=body));index=len(self.requests)
  if index>1:self.cancel.set();return 429,b'{"error":"one-response fixture exhausted"}','application/json'
  if body.get('model')!=self.model or not path.split('?')[0].endswith(('/responses','/chat/completions','/messages')):return 400,b'{"error":"protocol mismatch"}','application/json'
  self.ready_at=time.monotonic();time.sleep(2);self.released_at=time.monotonic()
  if path.split('?')[0].endswith('/messages'):return 200,claude_stream(self.model,dict(type='text',text=MARKER)),'text/event-stream'
  if path.split('?')[0].endswith('/responses'):return 200,responses(MARKER,self.model),'text/event-stream'
  base=dict(id='readiness',created=int(time.time()),model=self.model);usage=dict(prompt_tokens=20,completion_tokens=5,total_tokens=25)
  if body.get('stream'):
   rows=[dict(base,object='chat.completion.chunk',choices=[dict(index=0,delta=dict(role='assistant',content=MARKER),finish_reason=None)]),dict(base,object='chat.completion.chunk',choices=[dict(index=0,delta={},finish_reason='stop')],usage=usage)]
   return 200,b''.join(('data: '+json.dumps(x)+'\n\n').encode() for x in rows)+b'data: [DONE]\n\n','text/event-stream'
  return 200,json.dumps(dict(base,object='chat.completion',choices=[dict(index=0,message=dict(role='assistant',content=MARKER),finish_reason='stop')],usage=usage)).encode(),'application/json'
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def do_POST(self):
  length=self.headers.get('Content-Length','')
  if not length.isdigit() or not 0<int(length)<=2097152:self.send_error(413);return
  try:body=json.loads(self.rfile.read(int(length)));assert isinstance(body,dict)
  except (ValueError,AssertionError):self.send_error(400);return
  status,data,kind=self.server.reply(self.path,body);self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
def completed(arm,stdout):
 rows=events(stdout)
 if arm=='hrns':rows=[x.get('event',x) for x in rows]
 if arm in ['codex','opencode']:
  x=assess(arm,rows,marker=MARKER);return x['marker_matched'] and x['completion_event_observed'] and x['tool_events_observed']==0
 if arm=='claude_code':return any(x.get('type')=='result' and x.get('is_error') is False and x.get('result','').strip()==MARKER for x in rows)
 if arm=='hrns':return any(x.get('type')=='done' and x.get('status')=='answered' and MARKER in json.dumps(x) for x in rows)
 finals=[x for x in rows if x.get('type')=='agent_end'];messages=finals[-1].get('messages',[]) if finals else [];last=messages[-1] if messages else {}
 return last.get('role')=='assistant' and last.get('stopReason')=='stop' and ''.join(x.get('text','') for x in last.get('content',[]) if x.get('type')=='text').strip()==MARKER

@contextmanager
def serving(model):
 fixture=Fixture(model);thread=threading.Thread(target=fixture.serve_forever);thread.start()
 try:yield fixture,thread
 finally:
  if thread.is_alive():fixture.shutdown();thread.join(3)
  fixture.server_close()

class Watch:
 def __init__(self,out,fixture):
  self.out=out;self.fixture=fixture;self.owned=[];self.roots=[];self.tracker=None;self.thread=None;self.errors=[];self.samples=[];self.stop=threading.Event();self.lock=threading.Lock()
 def register(self,process,role):
  self.owned.append(process);row=dict(pid=process.pid,private_group=process.pid,role=role);self.roots.append(row);write(self.out/'roots.json',self.roots)
  current=snapshot();row['birth']=current[process.pid].birth
  with self.lock:
   if self.tracker is None:self.tracker=Topology([process.pid],current)
   else:self.tracker.add_root(process.pid,current)
  write(self.out/'roots.json',self.roots)
  if self.thread is None:self.thread=threading.Thread(target=self.observe,daemon=True);self.thread.start()
 def observe(self):
  while not self.stop.is_set():
   try:
    current=snapshot()
    with self.lock:x=self.tracker.sample(current)
    x['controller_rss_kib']=current[os.getpid()].rss_kib;x['phase']='request_wait' if self.fixture.ready_at is not None and self.fixture.released_at is None else 'startup_or_completion';self.samples.append(x)
   except Exception as e:self.errors.append(type(e).__name__);break
   self.stop.wait(.1)
 def close(self):
  self.stop.set()
  if self.thread:self.thread.join(6)
 def absent(self):
  current=snapshot()
  return all(not any(p.active and p.group==proc.pid for p in current.values()) for proc in self.owned) and not any(p.active and self.tracker and p.identity in self.tracker.owned for p in current.values())

def run_arm(arm,row,out,pi):
 out.mkdir();result=dict(qualified=False,external_model_requests=0,arm=arm,phase='native headless request wait; no tools/task/UI',binary_sha256=sha(row['executable']))
 with serving('claude-sonnet-5-5' if arm=='claude_code' else MODEL) as (fixture,server), tempfile.TemporaryDirectory(prefix='hrns-ready-memory-',dir='/tmp') as tmp:
  root=Path(tmp).resolve();workspace=root/'workspace';workspace.mkdir();url=f'http://127.0.0.1:{fixture.server_port}/v1';env=dict(HOME=str(root),TMPDIR=str(root),PATH=row['path'],TERM='dumb',NO_COLOR='1',LANG='en_US.UTF-8')
  for key in ['XDG_CONFIG_HOME','XDG_CACHE_HOME','XDG_DATA_HOME','XDG_STATE_HOME']:
   p=root/key.lower();p.mkdir();env[key]=str(p)
  if arm in ['hrns','pi','opencode']:
   adapter=Adapter(arm,row['executable'],workspace,root/'client',url,MODEL,max_output=1024,max_tokens=100000)
   env.update(adapter.env);env['PATH']=row['path'];argv=adapter.command('Reply exactly '+MARKER+'.')
   if arm=='pi':argv=[pi['node'],pi['entry'],*argv[1:]]
  elif arm=='codex':argv=configure(setup('codex',Path(row['executable']),MODEL,workspace),url);argv[-1]='Reply exactly '+MARKER+'.';env['HRNS_GATEWAY_TOKEN']='synthetic-local-only';env['CODEX_HOME']=str(root/'codex');(root/'codex').mkdir()
  else:
   env.update(CLAUDE_CODE_TMPDIR=str(root),ANTHROPIC_API_KEY='synthetic-local-only',ANTHROPIC_BASE_URL=url[:-3],DISABLE_NON_ESSENTIAL_MODEL_CALLS='1',CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC='1')
   argv=[row['executable'],'-p','--bare','--no-session-persistence','--strict-mcp-config','--mcp-config','{"mcpServers":{}}','--output-format','stream-json','--verbose','--model',fixture.model,'--max-turns','1','--tools','','--permission-prompts','none','--','Reply exactly '+MARKER+'.']
  policy=out/'policy.sb';watch=Watch(out,fixture);services=ExitStack();cleanup_errors=[];started=time.monotonic();stdout=stderr=b''
  try:
   if arm=='opencode' and row.get('route')=='private_server':
    (out/'server').mkdir()
    def wrap_server(command,port):
     policy.write_text(profile(row['read_paths'],[root],outbound_ports=[fixture.server_port,port],listen_port=port));return ['/usr/bin/sandbox-exec','-f',str(policy.resolve()),*command]
    server_url,server_env=services.enter_context(private_server(Path(row['executable']),workspace,env,out/'server',process_started=lambda p:watch.register(p,'private_server'),command_wrapper=wrap_server,mcp_name=None))
    adapter.attach_private_server(server_url,server_env['OPENCODE_SERVER_PASSWORD']);env=dict(adapter.env,PATH=row['path'],TERM='dumb',NO_COLOR='1');argv=adapter.command('Reply exactly '+MARKER+'.')
   else:policy.write_text(profile(row['read_paths'],[root],outbound_ports=[fixture.server_port]))
   if arm=='opencode' and row.get('session_title'):argv[-2:-2]=['--title',row['session_title']]
   argv=['/usr/bin/sandbox-exec','-f',str(policy.resolve()),*argv]
   write(out/'invocation.json',dict(argv=argv,env={k:v for k,v in env.items() if k!='OPENCODE_SERVER_PASSWORD'},private_server_auth_omitted='OPENCODE_SERVER_PASSWORD' in env,endpoint=url))
   remaining=25-(time.monotonic()-started)
   if remaining<=0:raise TimeoutError('configured startup consumed native wall bound')
   response=capture(argv,workspace,env,remaining,output_limit=1048576,process_started=lambda p:watch.register(p,'cli'),cancelled=fixture.cancel.is_set);stdout=response.stdout;stderr=response.stderr;result.update(exit_code=response.returncode,completion_verified=completed(arm,stdout))
  except subprocess.TimeoutExpired as e:stdout=e.output or b'';stderr=e.stderr or b'';result['error_type']=type(e).__name__
  except Exception as e:result['error_type']=type(e).__name__
  finally:
   try:services.close()
   except Exception as e:cleanup_errors.append(type(e).__name__)
   watch.close();fixture.shutdown();fixture.server_close();server.join(3)
   (out/'stdout').write_bytes(stdout);(out/'stderr').write_bytes(stderr);write(out/'samples.json',watch.samples);write(out/'requests.json',fixture.requests)
   try:
    group_absent=watch.absent()
    if not group_absent:
     from baseline_probe import reap_group
     for proc in watch.owned:reap_group(proc)
     group_absent=watch.absent()
   except Exception as e:cleanup_errors.append(type(e).__name__);group_absent=False
   held=[x for x in watch.samples if x['phase']=='request_wait'];span=held[-1]['monotonic']-held[0]['monotonic'] if held else 0
   result.update(requests=len(fixture.requests),request_ready=fixture.ready_at is not None,spawn_to_request_seconds=fixture.ready_at-started if fixture.ready_at else None,held_samples=len(held),held_span_seconds=span,sample_errors=watch.errors,cleanup_errors=cleanup_errors,live_groups_absent=group_absent,fixture_stopped=not server.is_alive(),monitor_stopped=watch.thread is None or not watch.thread.is_alive(),binary_unchanged=sha(row['executable'])==result['binary_sha256'],roots=watch.roots)
   result['qualified']=result.get('exit_code')==0 and result.get('completion_verified',False) and len(fixture.requests)==1 and len(held)>=10 and span>=1.5 and not watch.errors and not cleanup_errors and not any(x['unanchored_groups'] for x in watch.samples) and group_absent and result['fixture_stopped'] and result['monitor_stopped'] and result['binary_unchanged']
   if result['qualified']:result.update(request_wait_median_rss_kib=statistics.median(x['rss_kib'] for x in held),observed_peak_rss_kib=max(x['rss_kib'] for x in watch.samples),peak_processes=max(len(x['processes']) for x in watch.samples))
 write(out/'result.json',result);return result

def run(plan,out):
 assert platform.platform()==plan['platform']
 for name,expected in plan['sources'].items():assert sha(ROOT/name)==expected,'source changed: '+name
 for name,expected in plan['runtimes'].items():assert runtime_digest(name)==expected,'runtime changed: '+name
 out.mkdir(mode=0o700);rows={}
 for arm,row in plan['products'].items():
  assert sha(row['executable'])==row['executable_sha256']
  try:rows[arm]=run_arm(arm,row,out/arm,plan['pi'])
  except Exception as error:rows[arm]=dict(qualified=False,error_type=type(error).__name__,scope='setup/cleanup failure; no memory result')
  write(out/'result.json',dict(rows=rows,external_model_requests=0,scope=plan['scope']))
 unchanged=all(sha(ROOT/name)==expected for name,expected in plan['sources'].items()) and all(runtime_digest(name)==expected for name,expected in plan['runtimes'].items())
 write(out/'result.json',dict(rows=rows,external_model_requests=0,inputs_unchanged=unchanged,scope=plan['scope']))
 if not unchanged:raise ValueError('frozen inputs changed; measurements invalid')
 return rows
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--plan',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();r=run(json.loads(a.plan.read_text()),a.out.resolve());print(json.dumps(r))
