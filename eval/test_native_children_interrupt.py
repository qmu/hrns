"""Actual child-command cancellation, supplied loopback response, no vendor calls."""
import http.server,json,os,signal,subprocess,tempfile,threading,time,unittest,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
BIN=os.environ.get('HRNS_BIN',str(ROOT/'target/debug/hrns'))
def processes():
 rows={}
 for line in subprocess.check_output(['ps','-axo','pid=,ppid=,pgid=,stat=,lstart='],text=True,timeout=3).splitlines():
  pid,parent,group,state,start=line.split(maxsplit=4);rows[int(pid)]=dict(parent=int(parent),group=int(group),state=state,start=start)
 return rows
class ChildrenInterrupt(unittest.TestCase):
 def run_case(self,fan=False):
  with tempfile.TemporaryDirectory(prefix='hn-ci-',dir='/tmp') as tmp:
   p=Path(tmp);root=p/'work';root.mkdir();child=root/'child';child.mkdir();home=p/'home';home.mkdir(mode=0o700);calls=[];parent=None;owned={}
   class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_POST(self):
     calls.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
     message=dict(role='assistant',content=None,tool_calls=[dict(id='command',type='function',function=dict(name='exec',arguments=json.dumps(dict(argv=['sh','-c','echo $$ > command.pid; exec sleep 30'],timeout_secs=40))))])
     raw=json.dumps(dict(choices=[dict(message=message,finish_reason='tool_calls')],usage=dict(prompt_tokens=5,completion_tokens=7,total_tokens=12))).encode();self.send_response(200);self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
   server=http.server.HTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=server.serve_forever);thread.start()
   config=p/'config.json';config.write_text(json.dumps(dict(model='supplied',base_url=f'http://127.0.0.1:{server.server_port}/v1',max_subagents=1,max_requests=2,max_output_tokens=64)))
   fixture=p/'fixture.json';fixture.write_text(json.dumps([dict(role='assistant',content='Must not continue.')]))
   policy=p/'policy.lua';policy.write_text('-- hrns-plugin: policy\nhrns.on("before_request",function() host.run_children({{dir="child",objective="Run supplied command",max_requests=2,max_total_tokens=10000}}) end)')
   try:
    argv=[BIN,'--root',str(root),'--preset','minimum','--allow-exec','--config',str(config),'--fixture',str(fixture),'--plugin',str(policy),'-p','Run child']
    if fan:
     worker=p/'worker.lua';worker.write_text('return {run=function() return agent.run{dir="child",objective="Run supplied command",timeout_s=2} end}')
     argv=[BIN,'fan','--worker',str(worker),'--root',str(root),'--nodes','local:1','--out',str(p/'fan'),'--model','fixture:1','--allow-agents','--agent-config',str(config),'--retries','0','--deadline','12']
    parent=subprocess.Popen(argv,env=dict(PATH=os.defpath,HOME=str(home),TMPDIR=str(home)),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    until=time.monotonic()+8
    while not (child/'command.pid').exists() and parent.poll() is None and time.monotonic()<until:time.sleep(.02)
    if not (child/'command.pid').exists():
     stdout,stderr=parent.communicate(timeout=3)
     if os.environ.get('HRNS_CHILD_INTERRUPT_EVIDENCE'):
      out=Path(os.environ['HRNS_CHILD_INTERRUPT_EVIDENCE'])/self._testMethodName;out.mkdir(parents=True,exist_ok=False);(out/'stdout').write_bytes(stdout);(out/'stderr').write_bytes(stderr);shutil.copytree(root,out/'workspace');shutil.copyfile(config,out/'config.json');shutil.copyfile(policy,out/'policy.lua')
     self.fail('command did not start: '+stderr.decode())
    pid=int((child/'command.pid').read_text());before=processes();self.assertIn(pid,before);owned[pid]=before[pid]
    frontend=before[pid]['parent'];self.assertIn(frontend,before);owned[frontend]=before[frontend]
    started=time.monotonic()
    if not fan:parent.send_signal(signal.SIGINT)
    stdout,stderr=parent.communicate(timeout=8)
    until=time.monotonic()+2
    while True:
     after=processes();live=[n for n,v in owned.items() if n in after and after[n]['start']==v['start'] and not after[n]['state'].startswith('Z')]
     if not live or time.monotonic()>=until:break
     time.sleep(.02)
    data=dict(trigger='fan_agent_timeout_2s' if fan else 'parent_SIGINT',exit_code=parent.returncode,elapsed_seconds=time.monotonic()-started,processes_before={n:before[n] for n in owned},processes_after={n:after[n] for n in live},live=live,requests=calls,external_model_requests=0,private_config_directories=[x.name for x in home.glob('hrns-children-*')])
    if os.environ.get('HRNS_CHILD_INTERRUPT_EVIDENCE'):
     out=Path(os.environ['HRNS_CHILD_INTERRUPT_EVIDENCE'])/self._testMethodName;out.mkdir(parents=True,exist_ok=False);(out/'result.json').write_text(json.dumps(data,indent=2)+'\n');(out/'stdout').write_bytes(stdout);(out/'stderr').write_bytes(stderr);shutil.copytree(root,out/'workspace');shutil.copyfile(config,out/'config.json');shutil.copyfile(policy,out/'policy.lua')
    if os.environ.get('HRNS_CHILD_INTERRUPT_EVIDENCE'):
     (out/'command.json').write_text(json.dumps(argv,indent=2)+'\n')
     if fan:shutil.copyfile(worker,out/'worker.lua')
    if fan:
     rows=[json.loads(line) for line in (p/'fan/results.jsonl').read_text().splitlines()];data['fan_results']=rows
     if os.environ.get('HRNS_CHILD_INTERRUPT_EVIDENCE'):shutil.copytree(p/'fan',out/'fan');(out/'result.json').write_text(json.dumps(data,indent=2)+'\n')
     self.assertTrue(rows[0]['output']['timed_out']);self.assertNotEqual(rows[0]['output']['exit_code'],0)
    else:self.assertNotEqual(parent.returncode,0)
    self.assertEqual(live,[],data);self.assertEqual(len(calls),1);self.assertEqual(data['private_config_directories'],[])
   finally:
    if parent is not None and parent.poll() is None:parent.kill();parent.communicate(timeout=3)
    current=processes()
    for pid,identity in owned.items():
     if pid in current and current[pid]['start']==identity['start']:
      try:os.kill(pid,signal.SIGKILL)
      except ProcessLookupError:pass
    server.shutdown();server.server_close();thread.join(3)
 def test_interrupt_reaps_child_and_its_foreground_command(self):self.run_case()
 def test_fan_agent_timeout_reaps_foreground_command(self):self.run_case(fan=True)
if __name__=='__main__':unittest.main()
