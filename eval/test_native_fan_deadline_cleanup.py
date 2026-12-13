"""Whole-fan deadline must stop active native operations; no vendor calls."""
import http.server,json,os,shutil,signal,subprocess,tempfile,threading,time,unittest
from pathlib import Path
from eval.test_native_children_interrupt import processes
ROOT=Path(__file__).resolve().parents[1];BIN=os.environ.get('HRNS_BIN',str(ROOT/'target/debug/hrns'))
class FanDeadline(unittest.TestCase):
 def run_case(self,agent):
  with tempfile.TemporaryDirectory(prefix='hn-fdl-',dir='/tmp') as tmp:
   p=Path(tmp);root=p/'work';root.mkdir();child=root/'child';child.mkdir();home=p/'home';home.mkdir(mode=0o700);calls=[];owned={};process=None
   command='echo $$ > command.pid; sleep 4; printf bad > late-effect'
   class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_POST(self):
     calls.append(dict(time=time.monotonic(),body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))))
     name,args=('exec',dict(argv=['sh','-c',command],timeout_secs=20)) if len(calls)==1 else ('plan',dict(finish='Supplied work complete.',finish_status='completed'))
     message=dict(role='assistant',content=None,tool_calls=[dict(id=f'call-{len(calls)}',type='function',function=dict(name=name,arguments=json.dumps(args)))])
     raw=json.dumps(dict(choices=[dict(message=message,finish_reason='tool_calls')],usage=dict(prompt_tokens=5,completion_tokens=7,total_tokens=12))).encode();self.send_response(200);self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
   server=http.server.HTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=server.serve_forever);thread.start()
   config=p/'config.json';config.write_text(json.dumps(dict(model='supplied',base_url=f'http://127.0.0.1:{server.server_port}/v1',max_requests=3,max_subagents=0)))
   worker=p/'worker.lua';worker.write_text('return {run=function() return '+('agent.run{dir="child",objective="Run supplied operation",timeout_s=20}' if agent else 'proc.run({"sh","-c",'+json.dumps(command)+'},{dir="child",timeout_s=20})')+' end}')
   argv=[BIN,'fan','--worker',str(worker),'--root',str(root),'--nodes','local:1','--out',str(p/'fan'),'--model','fixture:0','--allow-agents' if agent else '--allow-exec','--agent-config',str(config),'--retries','0','--deadline','2']
   try:
    started=time.monotonic();process=subprocess.Popen(argv,env=dict(PATH=os.defpath,HOME=str(home),TMPDIR=str(home)),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    until=time.monotonic()+3
    while not (child/'command.pid').exists() and process.poll() is None and time.monotonic()<until:time.sleep(.02)
    barrier=(child/'command.pid').exists()
    if barrier:
     pid=int((child/'command.pid').read_text());before=processes();selected={pid}
     if agent and pid in before:selected.add(before[pid]['parent'])
     while True:
      more={n for n,v in before.items() if v['parent'] in selected}
      if more<=selected:break
      selected|=more
     owned={n:before[n] for n in selected if n in before}
    stdout,stderr=process.communicate(timeout=15);elapsed=time.monotonic()-started;after=processes();live=[n for n,v in owned.items() if n in after and after[n]['start']==v['start'] and not after[n]['state'].startswith('Z')]
    summary=json.loads((p/'fan/summary.json').read_text());data=dict(agent=agent,started_barrier=barrier,elapsed_seconds=elapsed,exit_code=process.returncode,late_effect=(child/'late-effect').exists(),live=live,observed_processes=owned,requests=calls,summary=summary,external_model_requests=0)
    if os.environ.get('HRNS_FAN_DEADLINE_EVIDENCE'):
     out=Path(os.environ['HRNS_FAN_DEADLINE_EVIDENCE'])/self._testMethodName;out.mkdir(parents=True,exist_ok=False);(out/'result.json').write_text(json.dumps(data,indent=2)+'\n');(out/'stdout').write_bytes(stdout);(out/'stderr').write_bytes(stderr);(out/'command.json').write_text(json.dumps(argv,indent=2)+'\n');shutil.copyfile(worker,out/'worker.lua');shutil.copyfile(config,out/'config.json');shutil.copytree(root,out/'workspace');shutil.copytree(p/'fan',out/'fan')
    self.assertTrue(barrier,data);self.assertNotEqual(process.returncode,0);self.assertEqual(summary['failed'],1);self.assertFalse(data['late_effect'],data);self.assertEqual(live,[],data);self.assertEqual(len(calls),1 if agent else 0);self.assertLess(elapsed,6)
   finally:
    if process is not None and process.poll() is None:process.kill();process.communicate(timeout=3)
    after=processes()
    for pid,identity in owned.items():
     if pid in after and after[pid]['start']==identity['start']:
      try:os.kill(pid,signal.SIGKILL)
      except ProcessLookupError:pass
    server.shutdown();server.server_close();thread.join(3)
 def test_queued_model_call_is_not_admitted_after_deadline(self):
  with tempfile.TemporaryDirectory(prefix='hn-fdm-',dir='/tmp') as tmp:
   p=Path(tmp);root=p/'work';root.mkdir();worker=p/'worker.lua';worker.write_text('return {run=function() return model.complete{prompt="Supplied slow response"} end}')
   jobs=p/'jobs.jsonl';jobs.write_text('{}\n{}\n')
   argv=[BIN,'fan','--worker',str(worker),'--jobs',str(jobs),'--root',str(root),'--nodes','local:2','--out',str(p/'fan'),'--model','fixture:2500','--model-parallel','1','--retries','0','--deadline','1']
   started=time.monotonic();result=subprocess.run(argv,env=dict(PATH=os.defpath,HOME=str(p)),capture_output=True,timeout=10);summary=json.loads((p/'fan/summary.json').read_text());data=dict(elapsed_seconds=time.monotonic()-started,exit_code=result.returncode,summary=summary,external_model_requests=0)
   if os.environ.get('HRNS_FAN_DEADLINE_EVIDENCE'):
    out=Path(os.environ['HRNS_FAN_DEADLINE_EVIDENCE'])/self._testMethodName;out.mkdir(parents=True,exist_ok=False);(out/'result.json').write_text(json.dumps(data,indent=2)+'\n');(out/'stdout').write_bytes(result.stdout);(out/'stderr').write_bytes(result.stderr);(out/'command.json').write_text(json.dumps(argv,indent=2)+'\n');shutil.copyfile(worker,out/'worker.lua');shutil.copyfile(jobs,out/'jobs.jsonl');shutil.copytree(p/'fan',out/'fan')
   self.assertNotEqual(result.returncode,0);self.assertEqual(summary['failed'],2);self.assertEqual(summary['requests'],1);self.assertEqual(sum(json.loads(line)['requests'] for line in (p/'fan/model-calls.jsonl').read_text().splitlines()),1);self.assertLess(data['elapsed_seconds'],4)
 def test_whole_deadline_stops_active_command(self):self.run_case(False)
 def test_whole_deadline_stops_active_agent_and_its_command(self):self.run_case(True)
if __name__=='__main__':unittest.main()
