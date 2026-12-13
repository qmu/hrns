"""Real Rust scope producer and Full fan integration; empty auth, no provider HTTP."""
import json,os,select,signal,socket,socketserver,struct,subprocess,tempfile,threading,unittest,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
BIN=Path(os.environ.get('HRNS_BIN',ROOT/'target/debug/hrns'))
CONTROL=BIN.with_name('hrns-control')
class NativeScopedFanBroker(unittest.TestCase):
 def query(self,path,body):
  with socket.socket(socket.AF_UNIX) as s:
   s.settimeout(3);s.connect(str(path));data=json.dumps(body).encode();s.sendall(struct.pack('>I',len(data))+data)
   def exact(n):
    data=b''
    while len(data)<n:
     part=s.recv(n-len(data));self.assertTrue(part);data+=part
    return data
   return json.loads(exact(struct.unpack('>I',exact(4))[0]))
 def run_case(self,mode,resume=False):
  with tempfile.TemporaryDirectory(prefix='hn-nsf-',dir='/tmp') as tmp:
   base=Path(tmp);root=base/'work';root.mkdir();home=base/'home';home.mkdir(mode=0o700);auth=base/'auth';auth.mkdir(mode=0o700)
   # Empty synthetic direct key selects the path, then fails locally after reservation.
   (auth/'anthropic.json').write_text('{"api_key":""}');(auth/'anthropic.json').chmod(0o600)
   command=[str(CONTROL),'serve','--auth-dir',str(auth),'--run-dir',str(base/'run'),'--model','claude-fixture','--max-requests','10','--max-tokens','100000','--input-token-bound','64','--max-output-tokens','2048']
   process=subprocess.Popen(command,env={'PATH':os.defpath},stdout=subprocess.PIPE,stderr=subprocess.PIPE,stdin=subprocess.DEVNULL)
   try:
    self.assertTrue(select.select([process.stdout],[],[],5)[0]);self.assertEqual(process.stdout.readline(),b'Native inference broker ready\n')
    socketpath=base/'run/inference.sock';before=self.query(socketpath,{'hrns_control':'budget_status'})
    config=base/'config.json';config.write_text(json.dumps(dict(model='claude-fixture',broker_socket=str(socketpath),max_requests=10,max_total_tokens=100000,max_subagents=1,max_output_tokens=32,model_options=dict(reasoning_effort="low"))))
    if mode=='empty':worker="return {run=function(job) fs.write('output.txt','local complete');return {ok=true} end}"
    elif mode=='oversized':worker="return {run=function(job) return model.complete{prompt='Refuse before admission.',max_tokens=64} end}"
    elif mode=='direct':worker="return {run=function(job) return model.complete{prompt='No provider call can occur.',max_tokens=32} end}"
    else:
     (root/'child').mkdir();worker="return {run=function(job) return agent.run{dir='child',objective='No provider call can occur.'} end}"
    calls=[dict(role='assistant',content=None,tool_calls=[dict(id='fan',type='function',function=dict(name='fan',arguments=json.dumps(dict(worker=worker,allow_agents=mode=='child',width=1,max_jobs=1))))]),dict(role='assistant',content=None,tool_calls=[dict(id='finish',type='function',function=dict(name='plan',arguments=json.dumps(dict(finish='Local controller finished.',finish_status='completed'))))])]
    fixture=base/'fixture.json';fixture.write_text(json.dumps(calls))
    r=subprocess.run([str(BIN),'--root',str(root),'--preset','full','--config',str(config),'--fixture',str(fixture),'--plugin',str(ROOT/'recipes/fan_scoped_broker.lua'),'--json','-p','Run the supplied operation.'],env=dict(PATH=os.defpath,HOME=str(home),TMPDIR=str(home)),capture_output=True,timeout=25)
    after=self.query(socketpath,{'hrns_control':'budget_status'});registry=json.loads((base/'run/inference-scopes.json').read_text());scope=registry['scopes'][0]
    refs=list(home.glob('hs-*/scope.json'));history=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
    resumed=None
    if resume:
     process.send_signal(signal.SIGTERM);process.wait(timeout=4);process.stdout.close();process.stderr.close()
     process=subprocess.Popen(command,env={'PATH':os.defpath},stdout=subprocess.PIPE,stderr=subprocess.PIPE,stdin=subprocess.DEVNULL)
     self.assertTrue(select.select([process.stdout],[],[],5)[0]);self.assertEqual(process.stdout.readline(),b'Native inference broker ready\n')
     continuation=base/'resume.json';continuation.write_text(json.dumps([dict(role='assistant',content='MUST_NOT_BE_CONSUMED')]))
     invocation=subprocess.run([str(BIN),'--root',str(root),'--preset','full','--config',str(config),'--fixture',str(continuation),'--plugin',str(ROOT/'recipes/fan_scoped_broker.lua'),'--json','--continue'],env=dict(PATH=os.defpath,HOME=str(home),TMPDIR=str(home)),capture_output=True,timeout=15)
     resumed=dict(exit_code=invocation.returncode,stdout=invocation.stdout.decode(),stderr=invocation.stderr.decode(),budget=self.query(socketpath,dict(hrns_control='budget_status')),registry=json.loads((base/'run/inference-scopes.json').read_text()))
     history=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
    result=dict(resumed=resumed,mode=mode,exit_code=r.returncode,before=before,after=after,registry=registry,parent_assistants=len([e for e in history if e['type']=='assistant']),recovery_records=[json.loads(p.read_text()) for p in refs],outcomes=[e for e in map(json.loads,r.stdout.splitlines()) if e.get('type')=='agent_outcome'],external_model_requests=0)
    if os.environ.get('HRNS_NATIVE_SCOPED_FAN_EVIDENCE'):
     out=Path(os.environ['HRNS_NATIVE_SCOPED_FAN_EVIDENCE'])/(('resume-' if resume else '')+mode);out.mkdir(parents=True,exist_ok=False)
     (out/'result.json').write_text(json.dumps(result,indent=2)+'\n');(out/'stdout').write_bytes(r.stdout);(out/'stderr').write_bytes(r.stderr)
     shutil.copytree(root,out/'workspace');shutil.copytree(home,out/'private-home');shutil.copytree(base/'run',out/'broker',ignore=shutil.ignore_patterns('*.sock'))
     shutil.copyfile(config,out/'config.json');shutil.copyfile(fixture,out/'fixture.json')
     if resume:shutil.copyfile(continuation,out/'resume.json')
    if resume:
     self.assertNotEqual(invocation.returncode,0);self.assertIn(b'admission halted',invocation.stderr);self.assertNotIn(b'MUST_NOT_BE_CONSUMED',invocation.stdout)
     self.assertEqual(resumed['budget'],after);self.assertEqual(resumed['registry'],registry);self.assertEqual(result['parent_assistants'],1)
     resumed_events=[e.get('event',e) for e in map(json.loads,invocation.stdout.splitlines())]
     self.assertFalse(any(e.get('type')=='model_activity' and e.get('phase')=='started' for e in resumed_events))
    self.assertEqual(before['ledger_id'],after['ledger_id']);self.assertEqual(len(registry['scopes']),1)
    if mode=='empty':
     self.assertEqual(r.returncode,0,r.stderr.decode());self.assertEqual(scope['state'],'closed');self.assertEqual(scope['requests'],0);self.assertEqual(result['parent_assistants'],2);self.assertEqual(refs,[]);self.assertEqual((root/'output.txt').read_text(),'local complete')
    elif mode=='oversized':
     self.assertNotEqual(r.returncode,0);self.assertEqual(scope['state'],'closed');self.assertEqual(scope['requests'],0);self.assertEqual(scope['tokens'],0);self.assertFalse(after['halted']);self.assertEqual(result['parent_assistants'],1);self.assertTrue(refs)
    else:
     self.assertNotEqual(r.returncode,0);self.assertTrue(any(e.get('status')=='partial' and e.get('reason')=='admission_halted' for e in result['outcomes']));self.assertIn(b'admission halted',r.stderr);self.assertEqual(result['parent_assistants'],1);self.assertEqual(scope['state'],'unknown');self.assertEqual(scope['requests'],1);self.assertTrue(after['halted']);self.assertTrue(refs)
     self.assertEqual(scope['tokens'],96);self.assertEqual(after['observed_settlement_state'],'unknown');self.assertEqual(after['requests_remaining'],9)
   finally:
    if process.poll() is None:process.send_signal(signal.SIGTERM)
    try:process.wait(timeout=4)
    except subprocess.TimeoutExpired:process.kill();process.wait(timeout=4);raise
    process.stdout.close();process.stderr.close()
 def run_opening_recovery(self,tamper=False):
  with tempfile.TemporaryDirectory(prefix='hn-sol-',dir='/tmp') as tmp:
   base=Path(tmp);root=base/'work';root.mkdir();home=base/'home';home.mkdir(mode=0o700);auth=base/'auth';auth.mkdir(mode=0o700)
   command=[str(CONTROL),'serve','--auth-dir',str(auth),'--run-dir',str(base/'run'),'--model','claude-fixture','--max-requests','10','--max-tokens','100000','--input-token-bound','64','--max-output-tokens','32']
   def launch():
    proc=subprocess.Popen(command,env=dict(PATH=os.defpath),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    self.assertTrue(select.select([proc.stdout],[],[],5)[0]);self.assertEqual(proc.stdout.readline(),b'Native inference broker ready\n');return proc
   broker=launch();native=base/'run/inference.sock';forwarded=[];forwarded_closes=[];errors=[];owner=self
   class Forward(socketserver.StreamRequestHandler):
    def handle(self):
     try:
      size=struct.unpack('>I',self.rfile.read(4))[0]
      if size>1048576:raise ValueError('frame bound')
      body=json.loads(self.rfile.read(size))
      if body.get('hrns_control')=='scope_close':forwarded_closes.append(body)
      reply=owner.query(native,body)
      if body.get('hrns_control')=='scope_open':
       forwarded.append(dict(request=body,reply=json.loads(json.dumps(reply))))
       if not tamper:return
       ident=reply['scope']['opening_id'];reply['scope']['opening_id']=('0' if ident[0]!='0' else '1')+ident[1:]
      data=json.dumps(reply).encode();self.wfile.write(struct.pack('>I',len(data))+data)
     except Exception as e:errors.append(type(e).__name__)
   class Proxy(socketserver.ThreadingUnixStreamServer):daemon_threads=True
   proxy=Proxy(str(base/'proxy.sock'),Forward);(base/'proxy.sock').chmod(0o600);thread=threading.Thread(target=proxy.serve_forever);thread.start()
   try:
    before=self.query(native,dict(hrns_control='budget_status'))
    config=base/'config.json';config.write_text(json.dumps(dict(model='claude-fixture',broker_socket=str(base/'proxy.sock'),max_requests=10,max_total_tokens=100000,max_output_tokens=32,model_options=dict(reasoning_effort='low'))))
    worker="return {run=function() fs.write('must-not-run','bad');return {} end}"
    fixture=base/'fixture.json';fixture.write_text(json.dumps([dict(role='assistant',content=None,tool_calls=[dict(id='fan',type='function',function=dict(name='fan',arguments=json.dumps(dict(worker=worker,width=1,max_jobs=1))))])]))
    result=subprocess.run([str(BIN),'--root',str(root),'--preset','full','--config',str(config),'--fixture',str(fixture),'--plugin',str(ROOT/'recipes/fan_scoped_broker.lua'),'--json','-p','Run the supplied fan.'],env=dict(PATH=os.defpath,HOME=str(home),TMPDIR=str(home)),capture_output=True,timeout=20)
    refs=list(home.glob('hs-*/scope.json'));self.assertEqual(len(refs),1);reference=json.loads(refs[0].read_text())
    lookup=dict(hrns_control='scope_lookup',ledger_id=reference['ledger_id'],opening_id=reference['opening_id'])
    first=self.query(native,lookup)
    unrelated=dict(forwarded[0]['request']);unrelated['opening_id']=('0' if reference['opening_id'][0]!='0' else '1')+reference['opening_id'][1:]
    other=self.query(native,unrelated)
    registry_path=base/'run/inference-scopes.json';original=registry_path.read_bytes()
    again=self.query(native,lookup);missing=dict(lookup,opening_id='f'*64 if reference['opening_id']!='f'*64 else 'e'*64);not_found=self.query(native,missing)
    wrong=self.query(native,dict(lookup,ledger_id=('0' if lookup['ledger_id'][0]!='0' else '1')+lookup['ledger_id'][1:]))
    duplicate=self.query(native,forwarded[0]['request']);read_only_registry=original==registry_path.read_bytes()
    broker.send_signal(signal.SIGTERM);broker.wait(timeout=4);broker.stdout.close();broker.stderr.close();broker=launch()
    restarted=self.query(native,lookup)
    closed=self.query(native,dict(hrns_control='scope_close',ledger_id=lookup['ledger_id'],scope_id=restarted['scope']['scope_id']))
    closed_lookup=self.query(native,lookup);unrelated_status=self.query(native,dict(hrns_control='scope_status',ledger_id=lookup['ledger_id'],scope_id=other['scope']['scope_id']))
    after=self.query(native,dict(hrns_control='budget_status'));registry=json.loads(registry_path.read_text())
    data=dict(tampered_opening_identity=tamper,exit_code=result.returncode,before=before,reference=reference,forwarded_open_calls=forwarded,automatic_close_calls=forwarded_closes,proxy_errors=errors,first_lookup=first,second_lookup=again,unrelated_open=other,not_found=not_found,wrong_ledger=wrong,duplicate_open=duplicate,queries_preserved_registry=read_only_registry,restarted_lookup=restarted,closed=closed,closed_lookup=closed_lookup,unrelated_status=unrelated_status,after=after,registry=registry,worker_marker=(root/'must-not-run').exists(),fan_runs=list(map(str,(root/'.hrns/fan').glob('*'))),external_model_requests=0,qualification_scope='Actual Full and native scope registry, one lost reply via forwarding proxy; no provider HTTP or known nonzero settlement')
    if os.environ.get('HRNS_NATIVE_SCOPED_FAN_EVIDENCE'):
     out=Path(os.environ['HRNS_NATIVE_SCOPED_FAN_EVIDENCE'])/('opening-mismatch' if tamper else 'opening-lookup');out.mkdir(parents=True,exist_ok=False)
     (out/'result.json').write_text(json.dumps(data,indent=2)+'\n');(out/'stdout').write_bytes(result.stdout);(out/'stderr').write_bytes(result.stderr)
     shutil.copytree(root,out/'workspace');shutil.copytree(home,out/'private-home');shutil.copytree(base/'run',out/'broker',ignore=shutil.ignore_patterns('*.sock'));shutil.copyfile(config,out/'config.json');shutil.copyfile(fixture,out/'fixture.json')
    self.assertTrue(before['scope_opening_lookup']);self.assertNotEqual(result.returncode,0);self.assertEqual(len(forwarded),1);self.assertEqual(errors,[]);self.assertEqual(forwarded_closes,[])
    self.assertIsNone(reference['scope_id']);self.assertEqual(reference['kind'],'hrns_scoped_endpoint_opening_v1')
    self.assertEqual(first['found'],True);self.assertEqual(first['scope']['state'],'open');self.assertEqual(first['scope']['opening_id'],reference['opening_id']);self.assertEqual(first['scope']['scope_id'],forwarded[0]['reply']['scope']['scope_id'])
    for key in ['max_requests','max_tokens','deadline']:self.assertEqual(first['scope'][key],reference[key]);self.assertEqual(first['scope'][key],other['scope'][key])
    self.assertNotEqual(first['scope']['scope_id'],other['scope']['scope_id']);self.assertEqual(first,again);self.assertTrue(read_only_registry)
    self.assertFalse(not_found['found']);self.assertFalse(not_found['usage_complete']);self.assertIsNone(not_found['scope']);self.assertIn('error',wrong);self.assertIn('error',duplicate)
    self.assertEqual(first,restarted);self.assertTrue(closed_lookup['found']);self.assertTrue(closed['usage_complete']);self.assertEqual(closed_lookup['scope']['state'],'closed');self.assertEqual(unrelated_status['scope']['state'],'open')
    self.assertEqual(len(registry['scopes']),2);self.assertEqual(before,after);self.assertFalse(data['worker_marker']);self.assertEqual(data['fan_runs'],[]);self.assertFalse(list(home.glob('hs-*/inference.sock')))
   finally:
    proxy.shutdown();proxy.server_close();thread.join(3);self.assertFalse(thread.is_alive())
    if broker.poll() is None:broker.send_signal(signal.SIGTERM)
    broker.wait(timeout=4);broker.stdout.close();broker.stderr.close()
 def test_lost_open_reply_is_identified_without_reopening_after_native_restart(self):self.run_opening_recovery()
 def test_wrong_opening_identity_is_not_closed_and_original_is_recoverable(self):self.run_opening_recovery(True)
 def test_direct_unknown_usage_stops_full_resume_after_broker_restart(self):self.run_case('direct',True)
 def test_child_unknown_usage_stops_full_resume_after_broker_restart(self):self.run_case('child',True)
 def test_worker_cannot_expand_parent_output_limit(self):self.run_case('oversized')
 def test_local_work_closes_empty_native_scope_and_parent_finishes(self):self.run_case('empty')
 def test_direct_fan_auth_failure_retains_native_exposure(self):self.run_case('direct')
 def test_full_child_auth_failure_retains_native_exposure(self):self.run_case('child')
if __name__=='__main__':unittest.main()
