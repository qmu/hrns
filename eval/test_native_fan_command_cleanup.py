"""Actual native fan proc.run process-group cleanup, no inference."""
import json,os,shutil,signal,subprocess,tempfile,time,unittest
from pathlib import Path
from eval.test_native_children_interrupt import processes
ROOT=Path(__file__).resolve().parents[1];BIN=os.environ.get('HRNS_BIN',str(ROOT/'target/debug/hrns'))
class FanCommands(unittest.TestCase):
 def run_case(self,timeout):
  with tempfile.TemporaryDirectory(prefix='hn-fcc-',dir='/tmp') as tmp:
   p=Path(tmp);root=p/'work';root.mkdir();owned={}
   command='echo $$ > leader.pid; sleep 30 & echo $! > child.pid; printf done; '+('wait' if timeout else 'exit 0')
   worker=p/'worker.lua';worker.write_text('return {run=function() return proc.run({"sh","-c",'+json.dumps(command)+'},{timeout_s=1}) end}')
   argv=[BIN,'fan','--worker',str(worker),'--root',str(root),'--nodes','local:1','--out',str(p/'fan'),'--model','fixture:0','--allow-exec','--retries','0','--deadline','8']
   try:
    completed=subprocess.run(argv,env=dict(PATH=os.defpath,HOME=str(p)),stdin=subprocess.DEVNULL,capture_output=True,timeout=12)
    rows=[json.loads(x) for x in (p/'fan/results.jsonl').read_text().splitlines()];receipt=rows[0]['output']
    child=int((root/'child.pid').read_text());leader=int((root/'leader.pid').read_text());before=processes()
    if child in before:owned[child]=before[child]
    until=time.monotonic()+1
    while True:
     after=processes();live=[pid for pid,v in owned.items() if pid in after and after[pid]['start']==v['start'] and not after[pid]['state'].startswith('Z')]
     if not live or time.monotonic()>=until:break
     time.sleep(.02)
    data=dict(exit_code=completed.returncode,receipt=receipt,leader=leader,child=child,observed_child=before.get(child),live=live,external_model_requests=0)
    if os.environ.get('HRNS_FAN_COMMAND_EVIDENCE'):
     out=Path(os.environ['HRNS_FAN_COMMAND_EVIDENCE'])/self._testMethodName;out.mkdir(parents=True,exist_ok=False);(out/'result.json').write_text(json.dumps(data,indent=2)+'\n');(out/'stdout').write_bytes(completed.stdout);(out/'stderr').write_bytes(completed.stderr);(out/'command.json').write_text(json.dumps(argv,indent=2)+'\n');shutil.copyfile(worker,out/'worker.lua');shutil.copytree(root,out/'workspace');shutil.copytree(p/'fan',out/'fan')
    self.assertEqual(completed.returncode,0,completed.stderr);self.assertEqual(receipt['timed_out'],timeout);self.assertEqual(receipt['stdout'],'done');self.assertEqual(receipt['stderr'],'');self.assertEqual(live,[],data)
    if not timeout:self.assertEqual(receipt['exit_code'],0)
   finally:
    after=processes()
    for pid,v in owned.items():
     if pid in after and after[pid]['start']==v['start']:
      try:os.kill(pid,signal.SIGKILL)
      except ProcessLookupError:pass
 def test_timeout_removes_command_group(self):self.run_case(True)
 def test_normal_exit_removes_remaining_group_members(self):self.run_case(False)
if __name__=='__main__':unittest.main()
