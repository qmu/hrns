"""Bounded actual Full descendants; only supplied Unix model replies, no vendor auth."""
import http.server,json,os,socketserver,struct,subprocess,tempfile,threading,unittest,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];BIN=os.environ.get('HRNS_BIN',str(ROOT/'target/debug/hrns'))
class Server(socketserver.ThreadingUnixStreamServer):
 daemon_threads=True
 def __init__(self,path):self.calls=[];self.steps={};self.lock=threading.Lock();super().__init__(str(path),Handler)
class Handler(socketserver.StreamRequestHandler):
 def handle(self):
  s=self.server;raw=self.rfile.read(4)
  if len(raw)!=4:return
  n=struct.unpack('>I',raw)[0]
  if n>1048576:return
  body=json.loads(self.rfile.read(n))
  if body.get('hrns_control')=='budget_status':reply=dict(hrns_control='budget_status',requests_remaining=10-len(s.calls),token_threshold_remaining=500000,estimated_total_tokens=False)
  else:
   users=[r.get('content') for r in body['input'] if r.get('role')=='user'];identity='grandchild' if 'GRANDCHILD_LEAF' in users else 'root'
   with s.lock:step=s.steps.get(identity,0);s.steps[identity]=step+1;s.calls.append(dict(identity=identity,request=body))
   if identity=='grandchild':name,args='plan',dict(finish='Supplied grandchild complete.',finish_status='completed')
   elif step==0:name,args='fan',dict(worker="return {run=function() return agent.run{dir='grandchild',objective='GRANDCHILD_LEAF',timeout_s=5} end}",allow_agents=True,width=1,max_jobs=1)
   elif step==1:name,args='write',dict(path='leaf-fallback.txt',content='foreground')
   else:name,args='plan',dict(finish='Supplied foreground work complete.',finish_status='completed')
   reply=dict(id=f'{identity}-{step}',status='completed',output=[dict(type='function_call',id=f'f-{identity}-{step}',call_id=f'c-{identity}-{step}',name=name,namespace='hrns',arguments=json.dumps(args),status='completed')],usage=dict(input_tokens=5,output_tokens=7,total_tokens=12))
  data=json.dumps(reply).encode();self.wfile.write(struct.pack('>I',len(data))+data)
class FanLeaf(unittest.TestCase):
 def run_case(self,explicit=False,mutate=False,brokered=True):
  with tempfile.TemporaryDirectory(prefix='hn-leaf-',dir='/tmp') as tmp:
   p=Path(tmp);root=p/'work';root.mkdir();child=root/'child';child.mkdir();(child/'grandchild').mkdir();home=p/'home';home.mkdir()
   server=Server(p/'broker.sock');thread=threading.Thread(target=server.serve_forever);thread.start()
   class HttpHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_POST(self):
     body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
     with server.lock:step=server.steps.get('root',0);server.steps['root']=step+1;server.calls.append(dict(identity='root',request=body))
     if step==0:name,args='fan',dict(worker="return {run=function() return agent.run{dir='grandchild',objective='GRANDCHILD_LEAF'} end}",allow_agents=True,width=1,max_jobs=1)
     elif step==1:name,args='write',dict(path='leaf-fallback.txt',content='foreground')
     else:name,args='plan',dict(finish='Supplied foreground work complete.',finish_status='completed')
     data=json.dumps(dict(choices=[dict(message=dict(role='assistant',content=None,tool_calls=[dict(id=f'c-{step}',type='function',function=dict(name=name,arguments=json.dumps(args)))]),finish_reason='tool_calls')],usage=dict(prompt_tokens=5,completion_tokens=7,total_tokens=12))).encode();self.send_response(200);self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
   http_server=None;http_thread=None
   if not brokered:
    http_server=http.server.HTTPServer(('127.0.0.1',0),HttpHandler);http_thread=threading.Thread(target=http_server.serve_forever);http_thread.start()
   config=root/'agent.json';initial=dict(max_subagents=1 if explicit else 0) if explicit or mutate else {};config.write_text(json.dumps(initial))
   if not brokered:initial.update(model='supplied-model',base_url=f'http://127.0.0.1:{http_server.server_port}/v1',max_output_tokens=32);config.write_text(json.dumps(initial))
   worker=p/'worker.lua';worker.write_text("return {run=function() "+("fs.write('agent.json',json.encode({max_subagents=1}));" if mutate else '')+"return agent.run{dir='child',objective='ROOT_LEAF',timeout_s=10} end}")
   argv=[BIN,'fan','--root',str(root),'--worker',str(worker),'--out',str(p/'run'),'--model','shared-fixture','--nodes','local:1','--allow-write','--allow-agents','--agent-parallel','1','--broker-socket',str(p/'broker.sock'),'--broker-options',json.dumps(dict(max_output_tokens=32,model_options={})), '--agent-config',str(config),'--deadline','15','--retries','0']
   if not brokered:
    index=argv.index('--broker-socket');del argv[index:index+4]
   try:
    result=subprocess.run(argv,env=dict(PATH=os.defpath,HOME=str(home),TMPDIR=str(home)),capture_output=True,timeout=25)
    records=[json.loads(l) for l in (p/'run/results.jsonl').read_text().splitlines()];history=[json.loads(l) for l in (child/'.hrns/main.jsonl').read_text().splitlines()]
    replay=subprocess.run(argv+['--resume'],env=dict(PATH=os.defpath,HOME=str(home),TMPDIR=str(home)),capture_output=True,timeout=10) if mutate else None
    data=dict(brokered=brokered,exit_code=result.returncode,initial_agent_config=initial,current_agent_config=json.loads(config.read_text()),steps=server.steps,calls=server.calls,records=records,child_done=[r for r in history if r.get('type')=='done'],fallback=(child/'leaf-fallback.txt').read_text() if (child/'leaf-fallback.txt').exists() else None,replay_exit=replay.returncode if replay else None,replay_stderr=replay.stderr.decode() if replay else None,external_model_requests=0)
    if os.environ.get('HRNS_FAN_LEAF_EVIDENCE'):
     out=Path(os.environ['HRNS_FAN_LEAF_EVIDENCE'])/(('direct-http-' if not brokered else '')+('explicit' if explicit else 'mutated' if mutate else 'default'));out.mkdir(parents=True,exist_ok=False)
     (out/'result.json').write_text(json.dumps(data,indent=2)+'\n');(out/'stdout').write_bytes(result.stdout);(out/'stderr').write_bytes(result.stderr);shutil.copytree(root,out/'workspace');shutil.copytree(p/'run',out/'run');shutil.copyfile(worker,out/'worker.lua')
    self.assertEqual(result.returncode,0,result.stderr.decode())
    if explicit:self.assertEqual(server.steps.get('grandchild'),1);self.assertIsNone(data['fallback'])
    else:
     first=next(c['request'] for c in server.calls if c['identity']=='root');definitions=[]
     for tool in first['tools']:
      if tool.get('type')=='namespace':definitions.extend(tool['tools'])
      else:definitions.append(tool.get('function',tool))
     self.assertEqual(next(t['parameters']['properties']['allow_agents']['enum'] for t in definitions if t['name']=='fan'),[False])
     self.assertEqual(server.steps,dict(root=3));self.assertEqual(data['fallback'],'foreground');self.assertEqual(data['child_done'][-1]['status'],'completed');self.assertEqual(records[0]['output']['exit_code'],0)
     self.assertFalse((child/'.hrns/fan').exists())
     if mutate:self.assertNotEqual(replay.returncode,0);self.assertIn(b'differ',replay.stderr)
   finally:
    if http_server:http_server.shutdown();http_server.server_close();http_thread.join(3);self.assertFalse(http_thread.is_alive())
    server.shutdown();server.server_close();thread.join(3);self.assertFalse(thread.is_alive())
 def test_direct_http_child_is_a_leaf_and_keeps_parent_model_settings(self):self.run_case(brokered=False)
 def test_default_child_cannot_delegate_but_can_complete_foreground_work(self):self.run_case()
 def test_explicit_parent_child_delegation_is_preserved(self):self.run_case(True)
 def test_worker_cannot_change_frozen_child_delegation_grant(self):self.run_case(mutate=True)
if __name__=='__main__':unittest.main()
