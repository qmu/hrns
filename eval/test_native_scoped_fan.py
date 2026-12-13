"""Actual scoped Full fan workflow; upstream scope protocol is supplied, not billing proof."""
import json,os,re,socketserver,struct,subprocess,tempfile,threading,time,unittest,shutil
from pathlib import Path
from fan_agent_operations import WORKER,seed,grade,grade_history
ROOT=Path(__file__).resolve().parent.parent
BIN=os.environ.get('HRNS_BIN',str(ROOT/'target/debug/hrns'))
class Backend(socketserver.ThreadingUnixStreamServer):
 daemon_threads=True
 def __init__(self,path,bad=False):
  self.lock=threading.Lock();self.steps={};self.requests=[];self.active=set();self.peak=0;self.errors=[];self.scope=None;self.pending=0;self.used=0;self.closed=False;self.closes=0;self.bad=bad;self.controls=[]
  super().__init__(str(path),Handler);os.chmod(path,0o600)
 def status(self,command):
  return dict(hrns_control=command,ledger_id=('c' if self.bad and self.closed else 'a')*64,scope=dict(self.scope),usage_complete=self.closed,global_halted=False,task_acceptance='not_assessed')
class Handler(socketserver.StreamRequestHandler):
 def handle(self):
  s=self.server
  try:
   size=struct.unpack('>I',self.rfile.read(4))[0]
   if size>1048576:raise ValueError('frame bound')
   body=json.loads(self.rfile.read(size));command=body.get('hrns_control')
   if command:
    with s.lock:
     s.controls.append(command)
     if command=='budget_status':
      response=dict(hrns_control=command,ledger_id='a'*64,in_flight_requests=s.pending,observed_settlement_state='in_flight' if s.pending else 'settled',registered_input_token_bound=64,requests_remaining=30-len(s.requests),token_threshold_remaining=1000000-s.used,estimated_total_tokens=bool(s.pending),halted=False)
     elif command=='scope_open':
      if s.scope is not None:raise ValueError('duplicate scope open')
      s.scope=dict(scope_id='b'*64,max_requests=body['max_requests'],max_tokens=body['max_tokens'],deadline=body['deadline'],requests=0,tokens=0,in_flight=0,state='open');response=s.status(command)
      fault=getattr(s,'setup_fault',None)
      if fault=='publish':
       refs=list(s.private_home.glob('hs-*/scope.json'))
       if len(refs)!=1:raise ValueError('opening intent must precede scope RPC')
       refs[0].chmod(0o644)
      if fault=='lost':return
      if fault=='grant':response['scope']['max_requests']+=1
     elif command in ['scope_close','scope_status']:
      if body['ledger_id']!='a'*64 or body['scope_id']!='b'*64:raise ValueError('scope mismatch')
      if command=='scope_close':
       s.closes+=1;s.closed=s.pending==0;s.scope['state']='closed' if s.closed else 'closing'
      response=s.status(command)
     else:raise ValueError('unexpected controller operation')
   else:
    if body.get('hrns_scope')!=dict(ledger_id='a'*64,scope_id='b'*64):raise ValueError('unscoped or overridden model call')
    request=body['request'];matches=set(re.findall(r'fixture-item-[0-9]{3}',json.dumps(request['input'])))
    if len(matches)!=1 or request['model']!='claude-fixture':raise ValueError('child identity/model')
    identity=matches.pop()
    with s.lock:
     if s.closed or s.scope['state']!='open':raise ValueError('closed scope')
     step=s.steps.get(identity,0);s.steps[identity]=step+1;s.requests.append(body);s.pending+=1;s.scope['requests']+=1;s.scope['in_flight']+=1;s.scope['tokens']+=96
     s.active.add(identity);s.peak=max(s.peak,len(s.active))
    if step==0:name,args='read',dict(path='input.txt')
    elif step==1:name,args='exec',dict(argv=['sh','-c','LC_ALL=C sort input.txt > output.txt'])
    elif step==2:name,args='plan',dict(finish='Supplied operation complete.',finish_status='completed')
    else:raise ValueError('unexpected model request; no rescue')
    time.sleep(.05)
    response=dict(id=f'{identity}-{step}',status='completed',output=[dict(type='function_call',id=f'fc-{identity}-{step}',call_id=f'call-{identity}-{step}',name=name,namespace='hrns',arguments=json.dumps(args),status='completed')],usage=dict(input_tokens=5,output_tokens=7,total_tokens=12))
    with s.lock:
     s.pending-=1;s.used+=12;s.scope['tokens']-=84;s.scope['in_flight']-=1
     if step==2:s.active.remove(identity)
     if s.scope['state']=='closing' and not s.pending:s.closed=True;s.scope['state']='closed'
   data=json.dumps(response).encode();self.wfile.write(struct.pack('>I',len(data))+data)
  except Exception as error:
   with s.lock:s.errors.append(type(error).__name__)

class ScopedFan(unittest.TestCase):
 def run_case(self,bad=False,maxagents=8,inflate=False):
  with tempfile.TemporaryDirectory(prefix='hn-sf-',dir='/tmp') as tmp:
   scratch=Path(tmp);root=scratch/'workspace';root.mkdir();home=scratch/'home';home.mkdir(mode=0o700)
   for i in range(4):p=root/f'item-{i:03d}';p.mkdir();(p/'input.txt').write_bytes(seed(i))
   server=Backend(scratch/'broker.sock',bad);thread=threading.Thread(target=server.serve_forever);thread.start()
   config=scratch/'config.json';config.write_text(json.dumps(dict(model='claude-fixture',broker_socket=str(scratch/'broker.sock'),max_requests=30,max_total_tokens=1000000,max_subagents=maxagents)))
   fixture=scratch/'fixture.json';fixture.write_text(json.dumps([dict(role='assistant',content=None,tool_calls=[dict(id='fan',type='function',function=dict(name='fan',arguments=json.dumps(dict(worker=WORKER,args=dict(count=4),width=8,max_jobs=5,allow_agents=True))))]),dict(role='assistant',content=None,tool_calls=[dict(id='finish',type='function',function=dict(name='plan',arguments=json.dumps(dict(finish='Supplied parent complete.',finish_status='completed'))))])]))
   argv=[BIN,'--root',str(root),'--preset','full','--allow-exec','--config',str(config),'--fixture',str(fixture),'--plugin',str(ROOT/'recipes/fan_memory_slots.lua'),'--plugin',str(ROOT/'recipes/fan_scoped_broker.lua'),'--json','-p','Perform four supplied operations.']
   if inflate:
    plugin=scratch/'inflate.lua';plugin.write_text('-- hrns-plugin: policy\nhrns.config.max_subagents=128')
    argv[argv.index('--json'):argv.index('--json')]=['--plugin',str(plugin)]
   try:
    result=subprocess.run(argv,env=dict(PATH=os.defpath,HOME=str(home),TMPDIR=str(home)),capture_output=True,timeout=40)
    artifacts=grade(root,4);receipts=[]
    for i in range(4):
     p=root/f'item-{i:03d}/.hrns/main.jsonl';receipts.append(grade_history([json.loads(line) for line in p.read_text().splitlines()]) if p.exists() else dict(accepted=False))
    parent=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
    events=[json.loads(line) for line in result.stdout.splitlines()]
    data=dict(exit_code=result.returncode,artifacts=artifacts,receipts=receipts,steps=server.steps,workflow_peak=server.peak,errors=server.errors,scope=server.scope,scope_closes=server.closes,controls=server.controls,requests=server.requests,parent_done=[r for r in parent if r.get('type')=='done'],parent_assistants=len([r for r in parent if r.get('type')=='assistant']),outcomes=[r for r in events if r.get('type')=='agent_outcome'],private_recovery_records=[str(p.relative_to(home)) for p in home.glob('hs-*/scope.json')],external_model_requests=0,qualification_scope='native Full/proxy/fan/child with supplied scope protocol; not native broker end-to-end billing or model quality')
    if os.environ.get('HRNS_SCOPED_FAN_EVIDENCE'):
     out=Path(os.environ['HRNS_SCOPED_FAN_EVIDENCE'])/('mismatch' if bad else 'known');out.mkdir(parents=True,exist_ok=False)
     (out/'stdout').write_bytes(result.stdout);(out/'stderr').write_bytes(result.stderr);(out/'result.json').write_text(json.dumps(data,indent=2)+'\n')
     shutil.copytree(root,out/'workspace');shutil.copytree(home,out/'private-home');shutil.copyfile(config,out/'config.json');shutil.copyfile(fixture,out/'fixture.json')
    self.assertTrue(artifacts['accepted']);self.assertTrue(all(r['accepted'] for r in receipts));self.assertEqual(server.peak,min(2,maxagents));self.assertEqual(server.errors,[])
    self.assertEqual(server.steps,{f'fixture-item-{i:03d}':3 for i in range(4)});self.assertEqual(server.closes,1);self.assertEqual(server.scope['tokens'],144)
    if bad:
     self.assertNotEqual(result.returncode,0);self.assertIn(b'fan usage incomplete',result.stderr);self.assertEqual(data['parent_assistants'],1);self.assertTrue(data['private_recovery_records'])
     self.assertTrue(any(r.get('status')=='unknown' for r in data['outcomes']))
    else:
     self.assertEqual(result.returncode,0,result.stderr.decode());self.assertEqual(data['parent_assistants'],2);self.assertEqual(data['parent_done'][-1]['status'],'completed');self.assertEqual(data['private_recovery_records'],[])
   finally:server.shutdown();server.server_close();thread.join(3);self.assertFalse(thread.is_alive())
 def run_setup_fault(self,mode):
  with tempfile.TemporaryDirectory(prefix='hn-sff-',dir='/tmp') as tmp:
   base=Path(tmp);root=base/'work';root.mkdir();home=base/'home';home.mkdir(mode=0o700)
   server=Backend(base/'broker.sock');server.setup_fault=mode;server.private_home=home
   thread=threading.Thread(target=server.serve_forever);thread.start()
   config=base/'config.json';config.write_text(json.dumps(dict(model='claude-fixture',broker_socket=str(base/'broker.sock'),max_requests=10,max_total_tokens=100000,max_subagents=1)))
   worker="return {run=function(job) fs.write('must-not-run.txt','unexpected');return {ok=true} end}"
   fixture=base/'fixture.json';fixture.write_text(json.dumps([dict(role='assistant',content=None,tool_calls=[dict(id='fan',type='function',function=dict(name='fan',arguments=json.dumps(dict(worker=worker,width=1,max_jobs=1))))])]))
   argv=[BIN,'--root',str(root),'--preset','full','--config',str(config),'--fixture',str(fixture),'--plugin',str(ROOT/'recipes/fan_scoped_broker.lua'),'--json','-p','Start the supplied bounded fan.']
   try:
    result=subprocess.run(argv,env=dict(PATH=os.defpath,HOME=str(home),TMPDIR=str(home)),capture_output=True,timeout=20)
    refs=list(home.glob('hs-*/scope.json'));history=[json.loads(x) for x in (root/'.hrns/main.jsonl').read_text().splitlines()]
    ends=[x for x in history if x.get('type')=='tool_end' and x.get('name')=='fan']
    data=dict(mode=mode,exit_code=result.returncode,scope=server.scope,scope_closes=server.closes,controls=server.controls,model_requests=server.requests,fixture_errors=server.errors,private_records=[json.loads(p.read_text()) for p in refs],fan_tool_results=ends,worker_marker=(root/'must-not-run.txt').exists(),fan_runs=list(map(str,(root/'.hrns/fan').glob('*'))),external_model_requests=0,scope_of_evidence='Actual Full setup failure with supplied scope protocol; no native monetary settlement or real reasoning')
    if os.environ.get('HRNS_SCOPED_FAN_EVIDENCE'):
     out=Path(os.environ['HRNS_SCOPED_FAN_EVIDENCE'])/('setup-'+mode);out.mkdir(parents=True,exist_ok=False)
     (out/'result.json').write_text(json.dumps(data,indent=2)+'\n');(out/'stdout').write_bytes(result.stdout);(out/'stderr').write_bytes(result.stderr)
     shutil.copytree(root,out/'workspace');shutil.copytree(home,out/'private-home');shutil.copyfile(config,out/'config.json');shutil.copyfile(fixture,out/'fixture.json')
    self.assertNotEqual(result.returncode,0);self.assertFalse(data['worker_marker']);self.assertEqual(data['fan_runs'],[])
    self.assertEqual(len(ends),1);self.assertTrue(ends[0]['is_error']);self.assertEqual(server.errors,[]);self.assertEqual(server.requests,[])
    self.assertEqual(server.controls.count('scope_open'),1);self.assertEqual(server.closes,0 if mode=='lost' else 1)
    self.assertEqual(len(refs),1);self.assertEqual(data['private_records'][0]['kind'],'hrns_scoped_endpoint_opening_v1');self.assertIsNone(data['private_records'][0]['scope_id'])
    self.assertFalse(list(home.glob('hs-*/inference.sock')))
   finally:
    server.shutdown();server.server_close();thread.join(3);self.assertFalse(thread.is_alive())
 def test_scope_setup_publication_failure_fences_once(self):self.run_setup_fault('publish')
 def test_scope_setup_lost_reply_preserves_intent_without_retry(self):self.run_setup_fault('lost')
 def test_scope_setup_mismatched_grant_fences_once(self):self.run_setup_fault('grant')
 def test_known_scope_closure_allows_parent_to_finish(self):self.run_case()
 def test_mismatched_scope_closure_keeps_parent_unknown(self):self.run_case(True)
if __name__=='__main__':unittest.main()
