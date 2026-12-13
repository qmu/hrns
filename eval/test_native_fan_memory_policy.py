"""Actual Full parent -> fan -> children with an opt-in admission estimate.
Only the parent-owned upstream Responses transport is supplied; no vendor auth.
"""
import json,os,re,socketserver,struct,subprocess,tempfile,threading,time,unittest,shutil
from pathlib import Path
from fan_agent_operations import WORKER,seed,grade,grade_history
ROOT=Path(__file__).resolve().parent.parent
BIN=os.environ.get('HRNS_BIN',str(ROOT/'target/debug/hrns'))
class Broker(socketserver.ThreadingUnixStreamServer):
 daemon_threads=True
 def __init__(self,path):
  self.lock=threading.Lock();self.steps={};self.requests=[];self.active=set();self.peak=0;self.errors=[]
  super().__init__(str(path),Handler)
class Handler(socketserver.StreamRequestHandler):
 def handle(self):
  s=self.server
  try:
   raw=self.rfile.read(4)
   if len(raw)!=4:raise ValueError('frame')
   size=struct.unpack('>I',raw)[0]
   if size>1048576:raise ValueError('bound')
   request=json.loads(self.rfile.read(size))
   if request.get('hrns_control')=='budget_status':
    response=dict(hrns_control='budget_status',requests_remaining=30,token_threshold_remaining=1000000,estimated_total_tokens=False)
   else:
    matches=set(re.findall(r'fixture-item-[0-9]{3}',json.dumps(request['input'])))
    if len(matches)!=1:raise ValueError('identity')
    identity=matches.pop()
    with s.lock:
     step=s.steps.get(identity,0);s.steps[identity]=step+1;s.requests.append(request)
     s.active.add(identity);s.peak=max(s.peak,len(s.active))
    if step==0:name,args='read',dict(path='input.txt')
    elif step==1:name,args='exec',dict(argv=['sh','-c','LC_ALL=C sort input.txt > output.txt'])
    elif step==2:name,args='plan',dict(finish='Supplied operation complete.',finish_status='completed')
    else:raise ValueError('unexpected call; no scripted rescue')
    # Fixed local delay makes simultaneous admissions observable, not model performance.
    time.sleep(.05)
    response=dict(id=f'{identity}-{step}',status='completed',output=[dict(type='function_call',id=f'fc-{identity}-{step}',call_id=f'call-{identity}-{step}',name=name,namespace='hrns',arguments=json.dumps(args),status='completed')],usage=dict(input_tokens=5,output_tokens=7,total_tokens=12))
    if step==2:
     with s.lock:s.active.remove(identity)
   data=json.dumps(response).encode();self.wfile.write(struct.pack('>I',len(data))+data)
  except Exception as error:
   with s.lock:s.errors.append(type(error).__name__)

class MemoryPolicy(unittest.TestCase):
 def test_real_parent_limits_children_and_retains_unknown_fan_accounting(self):
  with tempfile.TemporaryDirectory(prefix='hrns-fan-memory-',dir='/tmp') as tmp:
   scratch=Path(tmp);root=scratch/'workspace';root.mkdir();home=scratch/'home';home.mkdir()
   for i in range(4):
    p=root/f'item-{i:03d}';p.mkdir();(p/'input.txt').write_bytes(seed(i))
   server=Broker(scratch/'broker.sock');thread=threading.Thread(target=server.serve_forever);thread.start()
   config=scratch/'config.json';config.write_text(json.dumps(dict(model='shared-fixture',broker_socket=str(scratch/'broker.sock'),max_requests=30,max_total_tokens=1000000,max_subagents=8)))
   fixture=scratch/'fixture.json';fixture.write_text(json.dumps([dict(role='assistant',content=None,tool_calls=[dict(id='fan',type='function',function=dict(name='fan',arguments=json.dumps(dict(worker=WORKER,args=dict(count=4),width=8,max_jobs=5,allow_agents=True))))]),dict(role='assistant',content='Supplied parent complete.')]))
   recipe=ROOT/'recipes/fan_memory_slots.lua'
   argv=[BIN,'--root',str(root),'--preset','full','--allow-exec','--config',str(config),'--fixture',str(fixture),'--plugin',str(recipe),'--json','-p','Perform the four supplied operations.']
   evidence=Path(os.environ['HRNS_FAN_MEMORY_EVIDENCE']) if os.environ.get('HRNS_FAN_MEMORY_EVIDENCE') else None
   try:
    result=subprocess.run(argv,env=dict(PATH=os.defpath,HOME=str(home),TMPDIR=str(home)),capture_output=True,timeout=40)
    artifacts=grade(root,4);histories=[]
    for i in range(4):
     p=root/f'item-{i:03d}/.hrns/main.jsonl'
     histories.append(grade_history([json.loads(line) for line in p.read_text().splitlines()]) if p.exists() else dict(accepted=False))
    metrics=dict(exit_code=result.returncode,artifacts=artifacts,receipts=histories,steps=server.steps,workflow_peak=server.peak,errors=server.errors,requests=len(server.requests),external_model_requests=0,scope='actual native Full parent/fan/child operations with supplied Responses and fixed50ms delay; not hard RSS or model quality')
    if evidence:
     evidence.mkdir(parents=True,exist_ok=False)
     (evidence/'stdout').write_bytes(result.stdout);(evidence/'stderr').write_bytes(result.stderr)
     (evidence/'metrics.json').write_text(json.dumps(metrics,indent=2)+'\n');(evidence/'requests.json').write_text(json.dumps(server.requests,indent=2)+'\n')
     (evidence/'command.json').write_text(json.dumps(argv,indent=2)+'\n');shutil.copytree(root,evidence/'workspace');shutil.copyfile(config,evidence/'config.json');shutil.copyfile(fixture,evidence/'fixture.json')
    self.assertNotEqual(result.returncode,0)
    self.assertIn(b'fan usage incomplete; original grant retained; later inference stopped',result.stderr)
    events=[json.loads(line) for line in result.stdout.splitlines()]
    self.assertTrue(any(r.get('type')=='agent_outcome' and r.get('status')=='unknown' for r in events))
    journal=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
    self.assertEqual(len([r for r in journal if r.get('type')=='assistant']),1)
    self.assertEqual(len([r for r in journal if r.get('type')=='tool_start' and r.get('name')=='fan']),1)
    self.assertNotIn(b'Supplied parent complete.',result.stdout)
    self.assertTrue(artifacts['accepted']);self.assertTrue(all(r['accepted'] for r in histories))
    self.assertEqual(server.steps,{f'fixture-item-{i:03d}':3 for i in range(4)})
    self.assertEqual(server.peak,2);self.assertEqual(server.errors,[])
   finally:server.shutdown();server.server_close();thread.join(3);self.assertFalse(thread.is_alive())
if __name__=='__main__':unittest.main()
