"""Native scope closure during graceful Full interruption; no model or credentials."""
import json,os,select,signal,socket,struct,subprocess,tempfile,time,unittest,shutil
from pathlib import Path
from process_tree_resources import descendants
ROOT=Path(__file__).resolve().parents[1]
BIN=Path(os.environ.get('HRNS_BIN',ROOT/'target/debug/hrns'))
def processes():
 rows={}
 for line in subprocess.check_output(['ps','-axo','pid=,ppid=,stat=,lstart='],text=True,timeout=3).splitlines():
  pid,ppid,state,start=line.split(maxsplit=3);rows[int(pid)]=dict(ppid=int(ppid),state=state,start=start)
 return rows
class ScopedFanInterrupt(unittest.TestCase):
 def query(self,path,body):
  with socket.socket(socket.AF_UNIX) as s:
   s.settimeout(3);s.connect(str(path));data=json.dumps(body).encode();s.sendall(struct.pack('>I',len(data))+data)
   def exact(n):
    value=b''
    while len(value)<n:
     more=s.recv(n-len(value));self.assertTrue(more);value+=more
    return value
   return json.loads(exact(struct.unpack('>I',exact(4))[0]))
 def run_case(self,abrupt=False,resume=False):
  with tempfile.TemporaryDirectory(prefix='hn-sfi-',dir='/tmp') as tmp:
   case_name=('resume-' if resume else '')+('owner-loss' if abrupt else 'interrupt')
   base=Path(tmp);root=base/'work';root.mkdir();home=base/'home';home.mkdir(mode=0o700);auth=base/'auth';auth.mkdir(mode=0o700)
   broker=subprocess.Popen([str(BIN.with_name('hrns-control')),'serve','--auth-dir',str(auth),'--run-dir',str(base/'run'),'--model','claude-fixture','--max-requests','10','--max-tokens','100000','--input-token-bound','64','--max-output-tokens','32'],env={'PATH':os.defpath},stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
   parent=None;observed=set()
   try:
    self.assertTrue(select.select([broker.stdout],[],[],5)[0]);self.assertEqual(broker.stdout.readline(),b'Native inference broker ready\n')
    config=base/'config.json';config.write_text(json.dumps(dict(model='claude-fixture',broker_socket=str(base/'run/inference.sock'),max_requests=10,max_total_tokens=100000,max_output_tokens=32,model_options=dict(reasoning_effort='low'))))
    worker="return {run=function() local ok,v=pcall(fs.read,'started');fs.write('started',tostring((ok and tonumber(v) or 0)+1));sleep(30000);fs.write('after-interrupt','bad');return {} end}"
    fixture=base/'fixture.json';fixture.write_text(json.dumps([dict(role='assistant',content=None,tool_calls=[dict(id='fan',type='function',function=dict(name='fan',arguments=json.dumps(dict(worker=worker,width=1,max_jobs=1))))]),dict(role='assistant',content='Must not run.')]))
    parent=subprocess.Popen([str(BIN),'--root',str(root),'--preset','full','--config',str(config),'--fixture',str(fixture),'--plugin',str(ROOT/'recipes/fan_scoped_broker.lua'),'--json','-p','Run the supplied operation.'],env=dict(PATH=os.defpath,HOME=str(home),TMPDIR=str(home)),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    until=time.monotonic()+12
    while not (root/'started').exists() and parent.poll() is None and time.monotonic()<until:time.sleep(.03)
    if not (root/'started').exists():
     stdout,stderr=parent.communicate(timeout=3)
     if os.environ.get('HRNS_SCOPED_INTERRUPT_EVIDENCE'):
      out=Path(os.environ['HRNS_SCOPED_INTERRUPT_EVIDENCE'])/case_name;out.mkdir(parents=True,exist_ok=False);(out/'stdout').write_bytes(stdout);(out/'stderr').write_bytes(stderr);shutil.copytree(root,out/'workspace')
     self.fail('fan did not reach barrier: '+stderr.decode())
    before=processes();observed=descendants(before,parent.pid)
    started=time.monotonic();parent.send_signal(signal.SIGKILL if abrupt else signal.SIGINT);stdout,stderr=parent.communicate(timeout=10);elapsed=time.monotonic()-started
    refs=list(home.glob('hs-*/scope.json'));self.assertEqual(len(refs),1);reference=json.loads(refs[0].read_text())
    body=dict(hrns_control='scope_status',ledger_id=reference['ledger_id'],scope_id=reference['scope_id']);status=self.query(base/'run/inference.sock',body)
    until=time.monotonic()+8
    while time.monotonic()<until:
     after=processes();live=[pid for pid in observed if pid in after and not after[pid]['state'].startswith('Z')]
     if not live:break
     time.sleep(.05)
    # A clean broker restart must retain the original scope identity and zero use.
    command=broker.args;broker.send_signal(signal.SIGTERM);broker.wait(timeout=4);broker.stdout.close();broker.stderr.close()
    broker=subprocess.Popen(command,env={'PATH':os.defpath},stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    self.assertTrue(select.select([broker.stdout],[],[],5)[0]);self.assertEqual(broker.stdout.readline(),b'Native inference broker ready\n')
    restarted=self.query(base/'run/inference.sock',body);budget=self.query(base/'run/inference.sock',dict(hrns_control='budget_status'))
    resumed=None
    if resume:
     previous_fans=sorted(str(p.relative_to(root)) for p in (root/'.hrns/fan').iterdir())
     continuation=base/'resume.json';continuation.write_text(json.dumps([
      dict(role='assistant',content=None,tool_calls=[dict(id='inspect',type='function',function=dict(name='read',arguments=json.dumps(dict(path='started'))))]),
      dict(role='assistant',content=None,tool_calls=[dict(id='partial',type='function',function=dict(name='plan',arguments=json.dumps(dict(finish='Interrupted operation remains unverified; existing counter inspected.',finish_status='partial'))))])]))
     # Full asks once to continue after a partial finish; supply one final partial.
     scripted=json.loads(continuation.read_text());final=json.loads(json.dumps(scripted[-1]));final['tool_calls'][0]['id']='partial-final';scripted.append(final)
     continuation.write_text(json.dumps([dict(choices=[dict(message=m,finish_reason='tool_calls')],usage=dict(input_tokens=5,output_tokens=7,total_tokens=12)) for m in scripted]))
     check=base/'resume-policy.lua';check.write_text("-- hrns-plugin: policy\nhrns.on('before_request',function(r) local objectives,original,receipts=0,0,0;for _,m in ipairs(r.messages) do if m.role=='user' and m.content=='Run the supplied operation.' then objectives=objectives+1 end;if m.role=='assistant' then for _,c in ipairs(m.tool_calls or {}) do if c.id=='fan' then original=original+1 end end end;if m.role=='tool' and m.tool_call_id=='fan' then receipts=receipts+1;assert(m.content:find('unknown',1,true) or m.content:find('cancel',1,true) or m.content:find('interrupt',1,true),'interrupted fan must remain uncertain') end end;assert(objectives==1 and original==1 and receipts==1,'resume must retain original task and close the missing call without replay') end)")
     invocation=subprocess.run([str(BIN),'--root',str(root),'--preset','full','--config',str(config),'--fixture',str(continuation),'--plugin',str(ROOT/'recipes/fan_scoped_broker.lua'),'--plugin',str(check),'--json','--continue'],env=dict(PATH=os.defpath,HOME=str(home),TMPDIR=str(home)),capture_output=True,timeout=15)
     state=json.loads((root/'.hrns/main.json').read_text());events=[json.loads(line) for line in invocation.stdout.splitlines()];events=[r.get('event',r) for r in events]
     resumed=dict(exit_code=invocation.returncode,stdout=invocation.stdout.decode(),stderr=invocation.stderr.decode(),done=[e for e in events if e.get('type')=='done'],messages=state['messages'],scope=self.query(base/'run/inference.sock',body),registry=json.loads((base/'run/inference-scopes.json').read_text()),fan_directories=sorted(str(p.relative_to(root)) for p in (root/'.hrns/fan').iterdir()))
    result=dict(resumed=resumed,abrupt=abrupt,restarted_scope=restarted,restarted_budget=budget,exit_code=parent.returncode,interrupt_seconds=elapsed,scope=status,reference=reference,observed_pids=sorted(observed),live_observed_pids=live,remaining_process_rows={pid:after[pid] for pid in observed if pid in after},outcomes=[e for e in map(json.loads,stdout.splitlines()) if e.get('type')=='agent_outcome'],external_model_requests=0)
    if os.environ.get('HRNS_SCOPED_INTERRUPT_EVIDENCE'):
     out=Path(os.environ['HRNS_SCOPED_INTERRUPT_EVIDENCE'])/case_name;out.mkdir(parents=True,exist_ok=False)
     (out/'result.json').write_text(json.dumps(result,indent=2)+'\n');(out/'stdout').write_bytes(stdout);(out/'stderr').write_bytes(stderr)
     shutil.copytree(root,out/'workspace');shutil.copytree(home,out/'private-home',ignore=shutil.ignore_patterns('*.sock'));shutil.copytree(base/'run',out/'broker',ignore=shutil.ignore_patterns('*.sock'));shutil.copyfile(config,out/'config.json');shutil.copyfile(fixture,out/'fixture.json')
     if resume:shutil.copyfile(continuation,out/'resume.json');shutil.copyfile(check,out/'resume-policy.lua')
    if resume:
     original_receipt=[m for m in resumed['messages'] if m.get('role')=='tool' and m.get('tool_call_id')=='fan'];self.assertEqual(len(original_receipt),1)
     recovery=json.loads(original_receipt[0]['content']);self.assertEqual(recovery['records_directory'],'.hrns/fan');self.assertEqual(recovery['inference_usage'],'unknown');self.assertFalse(recovery['replayed'])
     self.assertEqual(invocation.returncode,0,invocation.stderr.decode());self.assertEqual(resumed['done'][-1]['status'],'partial');self.assertEqual(resumed['done'][-1]['source'],'tool');self.assertEqual(resumed['fan_directories'],previous_fans);self.assertEqual((root/'started').read_text(),'1');self.assertFalse((root/'after-interrupt').exists());self.assertEqual(resumed['scope'],restarted);self.assertEqual(len(resumed['registry']['scopes']),1)
    self.assertNotEqual(parent.returncode,0);self.assertEqual(result['outcomes'],[]) if abrupt else self.assertTrue(any(e.get('status')=='unknown' and e.get('reason')=='interrupted' for e in result['outcomes']))
    self.assertGreaterEqual(len(observed),3);self.assertEqual(live,[]);self.assertFalse((root/'after-interrupt').exists());self.assertEqual(status['scope']['state'],'open' if abrupt else 'closed');self.assertEqual(status['scope']['requests'],0);self.assertEqual(status['scope']['tokens'],0);self.assertEqual(restarted,status);self.assertEqual(budget['requests_remaining'],10);self.assertEqual(budget['ledger_id'],reference['ledger_id'])
   finally:
    # Only clean processes from this test, with the same observed start identity.
    current=processes()
    for pid in observed:
     if pid in current and pid in before and current[pid]['start']==before[pid]['start'] and not current[pid]['state'].startswith('Z'):
      try:os.kill(pid,signal.SIGKILL)
      except ProcessLookupError:pass
    for p in [parent,broker]:
     if p is None:continue
     if p.poll() is None:p.kill()
     p.wait(timeout=4);p.stdout.close();p.stderr.close()
 def test_resume_after_interrupt_observes_original_call_without_replay(self):self.run_case(resume=True)
 def test_resume_after_owner_loss_observes_original_call_without_replay(self):self.run_case(True,True)
 def test_interrupt_fences_original_native_scope_without_replay(self):self.run_case()
 def test_owner_loss_stops_observed_fan_and_preserves_original_scope(self):self.run_case(True)
if __name__=='__main__':unittest.main()
