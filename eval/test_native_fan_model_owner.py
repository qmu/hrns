"""Actual fan parent vs simulated SSH peer; fixture model only, no real SSH."""
import json,os,shutil,subprocess,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];BIN=os.environ.get('HRNS_BIN',str(ROOT/'target/debug/hrns'))
class ModelOwner(unittest.TestCase):
 def run_case(self,mode):
  with tempfile.TemporaryDirectory(prefix='hn-fmo-',dir='/tmp') as tmp:
   p=Path(tmp);root=p/'work';root.mkdir();fake=p/'bin';fake.mkdir();binary=p/'node-binary';binary.write_text('simulated protocol peer')
   peer=fake/'ssh';peer.write_text('#!'+sys.executable+'\n'+'''import json,sys
if any('test -x' in arg for arg in sys.argv):sys.exit(0)
def send(value):print(json.dumps(value),flush=True)
json.loads(input());send({'t':'ready'});job=json.loads(input())
mode='''+repr(mode)+'''
send({'t':'model','call':'controlled','id':job['id']+100 if mode=='unknown' else job['id'],'attempt':job['attempt']-1 if mode=='stale' else job['attempt'],'prompt':'Controlled admission','max_tokens':1})
reply=json.loads(input());send({'t':'done','id':job['id'],'attempt':job['attempt'],'output':{'reply':reply}});send({'t':'stats','stats':{}})
for line in sys.stdin:
 if json.loads(line).get('t')=='shutdown':break
''');peer.chmod(0o700)
   worker=p/'worker.lua';worker.write_text('return {run=function() return {} end}')
   argv=[BIN,'fan','--worker',str(worker),'--root',str(root),'--nodes','controlled-peer:1','--node-binary',str(binary),'--out',str(p/'fan'),'--model','fixture:0','--model-parallel','1','--retries','0','--deadline','3']
   result=subprocess.run(argv,env=dict(PATH=str(fake)+':'+os.defpath,HOME=str(p)),capture_output=True,timeout=18);summary=json.loads((p/'fan/summary.json').read_text());rows=[json.loads(x) for x in (p/'fan/results.jsonl').read_text().splitlines()];calls=[json.loads(x) for x in (p/'fan/model-calls.jsonl').read_text().splitlines()];reply=rows[0]['output']['reply']
   if os.environ.get('HRNS_FAN_MODEL_OWNER_EVIDENCE'):
    out=Path(os.environ['HRNS_FAN_MODEL_OWNER_EVIDENCE'])/self._testMethodName;out.mkdir(parents=True,exist_ok=False);(out/'result.json').write_text(json.dumps(dict(mode=mode,exit_code=result.returncode,summary=summary,external_model_requests=0,real_ssh_calls=0),indent=2)+'\n');(out/'stdout').write_bytes(result.stdout);(out/'stderr').write_bytes(result.stderr);(out/'command.json').write_text(json.dumps(argv,indent=2)+'\n');shutil.copyfile(peer,out/'simulated-peer.py');shutil.copyfile(worker,out/'worker.lua');shutil.copytree(p/'fan',out/'fan')
   self.assertEqual(result.returncode,0,result.stderr);self.assertEqual(summary['requests'],1 if mode=='valid' else 0);self.assertEqual(len(calls),1);self.assertEqual(calls[0]['requests'],1 if mode=='valid' else 0)
   if mode=='valid':self.assertIn('text',reply);self.assertNotIn('error',reply)
   else:self.assertIn('job no longer owns model admission',reply['error'])
 def test_current_owner_can_admit(self):self.run_case('valid')
 def test_stale_attempt_cannot_admit(self):self.run_case('stale')
 def test_unknown_job_cannot_admit(self):self.run_case('unknown')
if __name__=='__main__':unittest.main()
