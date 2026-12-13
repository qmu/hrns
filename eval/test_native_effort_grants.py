"""Native Full caller/automatic-parent effort controls; no paid model or credentials."""
import json,os,socket,socketserver,struct,subprocess,tempfile,threading,time,unittest
from pathlib import Path
from test_native_terminal import Terminal,BIN,ROOT

class NativeEffortGrants(unittest.TestCase):
 def test_automatic_parent_forwards_explicit_efforts_and_preserves_empty_default(self):
  for efforts in [[],['high']]:
   with self.subTest(efforts=efforts),tempfile.TemporaryDirectory(prefix='hrt-effort-',dir='/tmp') as d:
    home=Path(d);(home/'.local/share/hrns-control/auth').mkdir(parents=True,mode=0o700);root=home/'workspace';root.mkdir()
    config=home/'config.json';config.write_text(json.dumps(dict(model='fixture',max_requests=3,max_total_tokens=30000,model_options=dict(reasoning_effort='low'),elastic=dict(efforts=efforts))))
    t=Terminal(root,None,['--config',str(config)],binary=BIN)
    try:
     t.wait('| C:');t.send('Check the selected route.\r');t.wait('provider credentials unavailable');t.wait('終了 1')
     t.send('/quit\r');self.assertEqual(t.finish(),0)
     path=next((home/'.hrns/budget-grants').glob('*/active.json'))
     active=json.loads(path.read_text());grant=path.parent/active['id']
     policy=active['policy']
     self.assertEqual(policy['options']['reasoning_effort'],'low');self.assertEqual(policy['requests'],3)
     self.assertEqual(policy.get('efforts'),efforts or None)
     self.assertEqual(active['policy'].get('efforts'),efforts or None)
     if os.environ.get('HRNS_EFFORT_RECORDS'):
      out=Path(os.environ['HRNS_EFFORT_RECORDS'])/('automatic-high' if efforts else 'automatic-empty');out.mkdir(parents=True,exist_ok=False)
      for name,value in [('policy.json',policy),('active-grant.json',active)]: (out/name).write_text(json.dumps(value,indent=2)+'\n')
      (out/'terminal.raw').write_bytes(t.data)
    finally:t.close()

 def test_native_parent_denies_ungranted_high_before_auth_and_accepts_only_explicit_grant(self):
  for grant,expected in [(False,'policy'),(True,'auth')]:
   with self.subTest(grant=grant),tempfile.TemporaryDirectory(prefix='hrt-parent-',dir='/tmp') as d:
    base=Path(d);auth=base/'auth';auth.mkdir(mode=0o700);run=base/'broker'
    args=[str(BIN),'control','serve','--auth-dir',str(auth),'--run-dir',str(run),'--model','fixture','--effort','low','--max-requests','1','--max-tokens','1000','--max-output-tokens','64','--timeout','1']
    if grant:args+=['--efforts','["high"]']
    process=subprocess.Popen(args,env=dict(HOME=d,PATH='',TMPDIR=d),stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
     endpoint=run/'inference.sock';deadline=time.monotonic()+5
     while not endpoint.exists():
      self.assertIsNone(process.poll());self.assertLess(time.monotonic(),deadline);time.sleep(.02)
     body=dict(model='fixture',input=[dict(role='user',content='Return once.')],reasoning=dict(effort='high'),store=False,stream=True,include=['reasoning.encrypted_content'],max_output_tokens=64)
     with socket.socket(socket.AF_UNIX) as connection:
      connection.settimeout(3);connection.connect(str(endpoint));raw=json.dumps(body).encode();connection.sendall(struct.pack('!I',len(raw))+raw)
      def exact(n):
       data=b''
       while len(data)<n:
        part=connection.recv(n-len(data));self.assertTrue(part);data+=part
       return data
      response=json.loads(exact(struct.unpack('!I',exact(4))[0]))
     self.assertEqual(response['error']['kind'],expected)
     budget=json.loads((run/'budget.json').read_text()) if (run/'budget.json').exists() else None
     if grant:
      self.assertEqual(budget['requests'],1);self.assertTrue(budget['estimated'])
     else:self.assertIsNone(budget)
     if os.environ.get('HRNS_EFFORT_RECORDS'):
      out=Path(os.environ['HRNS_EFFORT_RECORDS'])/('parent-granted' if grant else 'parent-denied');out.mkdir(parents=True,exist_ok=False)
      (out/'response.json').write_text(json.dumps(response,indent=2)+'\n');(out/'budget.json').write_text(json.dumps(budget,indent=2)+'\n')
    finally:process.terminate();process.communicate(timeout=5)
 def test_review_only_high_and_cached_resume_leave_main_requests_low(self):
  with tempfile.TemporaryDirectory(prefix='hrt-mixed-',dir='/tmp') as d:
   base=Path(d);root=base/'workspace';(root/'src').mkdir(parents=True);(root/'src/lib.rs').write_text('pub fn value()->u8{1}\n')
   requests=[];errors=[]
   class Handler(socketserver.BaseRequestHandler):
    def handle(self):
     def exact(n):
      data=b''
      while len(data)<n:
       piece=self.request.recv(n-len(data))
       if not piece:raise EOFError()
       data+=piece
      return data
     try:
      n=struct.unpack('!I',exact(4))[0];assert n<=1048576;body=json.loads(exact(n))
      if body.get('hrns_control')=='budget_status':response=dict(hrns_control='budget_status',requests_remaining=24-len(requests),token_threshold_remaining=200000,estimated_total_tokens=False)
      else:
       requests.append(body);i=len(requests)
       output=([dict(type='message',id=f'm{i}',role='assistant',status='completed',content=[dict(type='output_text',text='accept',annotations=[])])] if not body.get('tools') else [dict(type='function_call',id=f'f{i}',call_id=f'c{i}',namespace='hrns',name='plan',arguments=json.dumps(dict(finish='Selected evidence reviewed.',finish_status='completed')),status='completed')])
       response=dict(id=f'r{i}',model='fixture',status='completed',output=output,usage=dict(input_tokens=20,output_tokens=5,total_tokens=25))
      raw=json.dumps(response).encode();self.request.sendall(struct.pack('!I',len(raw))+raw)
     except Exception as error:errors.append(type(error).__name__)
   server=socketserver.ThreadingUnixStreamServer(str(base/'model.sock'),Handler);server.daemon_threads=True;thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
   config=base/'config.json';config.write_text(json.dumps(dict(model='fixture',broker_socket=str(base/'model.sock'),max_requests=24,max_total_tokens=200000,max_output_tokens=4096,model_options=dict(reasoning_effort='low'),elastic=dict(efforts=['high']))))
   parent=base/'parent.lua';parent.write_text('-- hrns-plugin: adds\nhrns.evidence_review={requirements="value() must return 1",paths={"src/lib.rs"},effort="high",max_output_tokens=4096}\n')
   t=Terminal(root,None,['--config',str(config),'--plugin',str(parent),'--plugin',str(ROOT/'recipes/evidence_finish_gate.lua'),'--no-exec'],binary=BIN)
   try:
    t.wait('| C:')
    for prompt in ['Review the selected evidence.','Report the same selected evidence.']:
     mark=len(t.data);t.send(prompt+'\r');t.wait('Selected evidence reviewed.',start=mark);t.wait('終了 0',start=mark)
    t.send('/quit\r');self.assertEqual(t.finish(),0);self.assertTrue(json.loads(t.restored.read_text()))
    self.assertEqual([r['reasoning']['effort'] for r in requests],['low','high','low'])
    self.assertEqual(sum(not r.get('tools') for r in requests),1);self.assertEqual(errors,[])
    state=json.loads((root/'.hrns/main.json').read_text());self.assertEqual(state['evidence_finish_review']['attempts'],1)
    config_data=json.loads(config.read_text());config_data['elastic']={};config.write_text(json.dumps(config_data))
    refused=subprocess.run([str(BIN),'--preset','full','--root',str(root),'--config',str(config),'--plugin',str(parent),'--plugin',str(ROOT/'recipes/evidence_finish_gate.lua'),'--list-tools'],env=dict(HOME=d,PATH='',TMPDIR=d),capture_output=True,timeout=10)
    self.assertNotEqual(refused.returncode,0);self.assertIn(b'review reasoning effort not granted',refused.stderr);self.assertEqual(len(requests),3)
   finally:
    if os.environ.get('HRNS_EFFORT_RECORDS'):
     out=Path(os.environ['HRNS_EFFORT_RECORDS'])/'mixed';out.mkdir(parents=True,exist_ok=False)
     (out/'requests.json').write_text(json.dumps(requests,indent=2)+'\n');(out/'errors.json').write_text(json.dumps(errors)+'\n')
     (out/'terminal.raw').write_bytes(t.data);(out/'screen.txt').write_text(t.screen())
     for filename in ['main.json','main.jsonl']:
      path=root/'.hrns'/filename
      if path.exists():(out/filename).write_bytes(path.read_bytes())
    t.close();server.shutdown();server.server_close();thread.join(3)
   self.assertFalse(thread.is_alive())
if __name__=='__main__':unittest.main()
