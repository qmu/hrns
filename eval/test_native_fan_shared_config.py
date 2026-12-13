"""Observe one prepared parent config while eight real Full children are active."""
import http.server,json,os,re,shutil,subprocess,tempfile,threading,time,unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fan_agent_operations import WORKER,seed,grade,grade_history,Model
ROOT=Path(__file__).resolve().parents[1];BIN=os.environ.get('HRNS_BIN',str(ROOT/'target/debug/hrns'));LSOF=shutil.which('lsof')
class SharedConfig(unittest.TestCase):
 @unittest.skipUnless(LSOF,'requires own-process lsof descriptor observation')
 def test_eight_children_share_one_readonly_parent_input(self):
  with tempfile.TemporaryDirectory(prefix='hn-sc-',dir='/tmp') as tmp:
   p=Path(tmp);root=p/'work';root.mkdir();home=p/'home';home.mkdir(mode=0o700);ready=threading.Event();release=threading.Event();lock=threading.Lock();steps={};requests=[];errors=[];process=None
   for i in range(8):d=root/f'item-{i:03d}';d.mkdir();(d/'input.txt').write_bytes(seed(i))
   class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_POST(self):
     try:
      body=json.loads(self.rfile.read(int(self.headers['Content-Length'])));identities=set(re.findall(r'fixture-item-[0-9]{3}',json.dumps(body['messages'])))
      if len(identities)!=1:raise ValueError('identity')
      identity=identities.pop()
      with lock:
       step=steps.get(identity,0);steps[identity]=step+1;requests.append(body)
       if len(steps)==8:ready.set()
      if step==0:
       if not release.wait(10):raise TimeoutError('observation barrier')
       name,args='read',dict(path='input.txt')
      elif step==1:name,args='exec',dict(argv=['sh','-c','LC_ALL=C sort input.txt > output.txt'])
      elif step==2:name,args='plan',dict(finish='Supplied operation complete.',finish_status='completed')
      else:raise ValueError('unexpected request; no rescue')
      message=dict(role='assistant',content=None,tool_calls=[dict(id=f'{identity}-{step}',type='function',function=dict(name=name,arguments=json.dumps(args)))])
      raw=json.dumps(dict(choices=[dict(message=message,finish_reason='tool_calls')],usage=dict(prompt_tokens=5,completion_tokens=7,total_tokens=12))).encode();self.send_response(200);self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
     except Exception as error:
      with lock:errors.append(type(error).__name__)
   server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=server.serve_forever);thread.start()
   config=p/'config.json';config.write_text(json.dumps(dict(model='supplied',base_url=f'http://127.0.0.1:{server.server_port}/v1',max_requests=4,max_subagents=0)))
   worker=p/'worker.lua';worker.write_text(WORKER)
   argv=[BIN,'fan','--worker',str(worker),'--args','{"count":8}','--root',str(root),'--nodes','local:8','--out',str(p/'fan'),'--model','fixture:0','--allow-agents','--agent-parallel','8','--agent-config',str(config),'--retries','0','--deadline','15']
   try:
    process=subprocess.Popen(argv,env=dict(PATH=os.defpath,HOME=str(home),TMPDIR=str(home)),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    at_barrier=ready.wait(7);observation=None;files=[]
    if at_barrier:
     observation=subprocess.run([LSOF,'-nP','-a','-p',str(process.pid),'+L1','-Ffain'],capture_output=True,timeout=4)
     current={}
     for line in observation.stdout.decode().splitlines():
      if line.startswith('f'):
       if 'hrns-config-' in current.get('n',''):files.append(current)
       current={'f':line[1:]}
      elif line and line[0] in ['a','i','n']:current[line[0]]=line[1:]
     if 'hrns-config-' in current.get('n',''):files.append(current)
    release.set();stdout,stderr=process.communicate(timeout=20)
    histories=[]
    for i in range(8):
     history=root/f'item-{i:03d}/.hrns/main.jsonl';histories.append(grade_history([json.loads(line) for line in history.read_text().splitlines()]) if history.exists() else dict(accepted=False))
    data=dict(exit_code=process.returncode,observation_barrier=at_barrier,prepared_parent_inputs=files,requests=len(requests),steps=steps,fixture_errors=errors,artifacts=grade(root,8),histories=histories,external_model_requests=0,observer_exit_code=observation.returncode if observation else None)
    if os.environ.get('HRNS_SHARED_CONFIG_EVIDENCE'):
     out=Path(os.environ['HRNS_SHARED_CONFIG_EVIDENCE']);out.mkdir(parents=True,exist_ok=False);(out/'result.json').write_text(json.dumps(data,indent=2)+'\n');(out/'stdout').write_bytes(stdout);(out/'stderr').write_bytes(stderr);(out/'command.json').write_text(json.dumps(argv,indent=2)+'\n');(out/'requests.json').write_text(json.dumps(requests,indent=2)+'\n');shutil.copyfile(worker,out/'worker.lua');shutil.copyfile(config,out/'config.json');shutil.copytree(root,out/'workspace');shutil.copytree(p/'fan',out/'fan')
     if observation:(out/'observer.stdout').write_bytes(observation.stdout);(out/'observer.stderr').write_bytes(observation.stderr)
    self.assertTrue(at_barrier,data);self.assertEqual(process.returncode,0,stderr);self.assertEqual(len(files),1,data);self.assertEqual(files[0]['a'],'r');self.assertEqual(observation.returncode,0);self.assertEqual(errors,[]);self.assertTrue(data['artifacts']['accepted']);self.assertTrue(all(h['accepted'] for h in histories));self.assertEqual(len(requests),24)
   finally:
    release.set()
    if process is not None and process.poll() is None:process.kill();process.communicate(timeout=3)
    server.shutdown();server.server_close();thread.join(3)
 def test_preparation_recovers_without_reloading_worker_edited_config(self):
  with tempfile.TemporaryDirectory(prefix='hn-scr-',dir='/tmp') as tmp:
   p=Path(tmp);root=p/'work';root.mkdir();(root/'item-000').mkdir();(root/'item-000/input.txt').write_bytes(seed(0));home=p/'home';home.mkdir(mode=0o700);temporary=root/'temporary';temporary.write_text('occupied')
   record=p/'model';record.mkdir();server=Model(record);thread=threading.Thread(target=server.serve_forever);thread.start()
   config=root/'agent.json';selected=dict(model='scripted',base_url=f'http://127.0.0.1:{server.server_port}/v1',max_requests=4,max_subagents=0);config.write_text(json.dumps(selected))
   worker=p/'worker.lua';worker.write_text('return {run=function() local ok,e=pcall(agent.run,{dir="item-000",objective="must not start"});assert(not ok,"invalid temp root unexpectedly worked");local fixed=proc.run({"sh","-c","rm temporary && mkdir temporary"});assert(fixed.exit_code==0);fs.write("agent.json",[[{"model":"wrong","base_url":"http://127.0.0.1:1/v1","max_subagents":128}]]);return {first_error=tostring(e),child=agent.run{dir="item-000",objective="fixture-item-000: read input.txt, sort it and finish"}} end}')
   argv=[BIN,'fan','--worker',str(worker),'--root',str(root),'--nodes','local:1','--out',str(p/'fan'),'--model','fixture:0','--allow-agents','--allow-exec','--allow-write','--agent-config',str(config),'--retries','0','--deadline','15']
   try:
    result=subprocess.run(argv,env=dict(PATH=os.defpath,HOME=str(home),TMPDIR=str(temporary)),stdin=subprocess.DEVNULL,capture_output=True,timeout=22)
    rows=[json.loads(x) for x in (p/'fan/results.jsonl').read_text().splitlines()];summary=json.loads((p/'fan/summary.json').read_text());history=root/'item-000/.hrns/main.jsonl';receipt=grade_history([json.loads(x) for x in history.read_text().splitlines()]) if history.exists() else dict(accepted=False)
    data=dict(exit_code=result.returncode,summary=summary,records=rows,requests=len(server.rows),steps=server.steps,artifacts=grade(root,1),receipt=receipt,original_settings=selected,worker_edited_settings=json.loads(config.read_text()),external_model_requests=0)
    if os.environ.get('HRNS_SHARED_CONFIG_RECOVERY_EVIDENCE'):
     out=Path(os.environ['HRNS_SHARED_CONFIG_RECOVERY_EVIDENCE']);out.mkdir(parents=True,exist_ok=False);(out/'result.json').write_text(json.dumps(data,indent=2)+'\n');(out/'stdout').write_bytes(result.stdout);(out/'stderr').write_bytes(result.stderr);(out/'command.json').write_text(json.dumps(argv,indent=2)+'\n');shutil.copyfile(worker,out/'worker.lua');shutil.copytree(record,out/'model');shutil.copytree(root,out/'workspace');shutil.copytree(p/'fan',out/'fan')
    self.assertEqual(result.returncode,0,result.stderr);self.assertEqual(summary['agent_usage_observed']['attempts'],2);self.assertEqual(summary['agent_usage_observed']['exits_observed'],1);self.assertEqual(rows[0]['output']['child']['exit_code'],0);self.assertTrue(data['artifacts']['accepted']);self.assertTrue(receipt['accepted']);self.assertEqual(server.steps,{'fixture-item-000':3});self.assertFalse(summary['usage_complete'])
   finally:server.shutdown();server.server_close();thread.join(3)
if __name__=='__main__':unittest.main()
