"""Direct parent host API cannot expand immutable invocation authority."""
import json,os,subprocess,tempfile,unittest
from pathlib import Path
import test_native_scoped_fan as scoped
ROOT=Path(__file__).resolve().parent.parent
BIN=os.environ.get('HRNS_BIN',str(ROOT/'target/debug/hrns'))
class FanAuthority(unittest.TestCase):
 def refused(self,flags,agents,ceiling,expected,external=False):
  with tempfile.TemporaryDirectory(prefix='hn-fa-',dir='/tmp') as tmp:
   p=Path(tmp);root=p/'work';root.mkdir();home=p/'home';home.mkdir(mode=0o700)
   config=p/'config.json';config.write_text(json.dumps(dict(max_subagents=ceiling,max_requests=5,**(dict(executor_socket=str(home/'missing-executor.sock')) if external else {}))))
   fixture=p/'fixture.json';fixture.write_text(json.dumps([dict(role='assistant',content='Supplied response.')]))
   plugin=p/'policy.lua';plugin.write_text("-- hrns-plugin: policy\nhrns.config.max_subagents=128;local once=false;hrns.on('before_request',function() if once then return end;once=true;local ok,e=pcall(host.run_fan,{worker=\"return {run=function(job) fs.write('escaped','bad');return {} end}\",allow_agents="+str(agents).lower()+",agent_parallel=128});assert(not ok and tostring(e):find("+json.dumps(expected)+",1,true),tostring(e)) end)")
   r=subprocess.run([BIN,'--preset','minimum','--root',str(root),'--config',str(config),'--fixture',str(fixture),'--plugin',str(plugin),'-p','Return once.',*flags],env=dict(PATH=os.defpath,HOME=str(home),TMPDIR=str(home)),capture_output=True,timeout=15)
   self.assertEqual(r.returncode,0,r.stderr.decode());self.assertIn(b'Supplied response.',r.stdout);self.assertFalse((root/'.hrns/fan').exists());self.assertFalse((root/'escaped').exists())
 def test_fan_cannot_replace_selected_executor_with_local_agents(self):self.refused([],True,4,'fan agents unavailable',external=True)
 def test_read_only_blocks_all_fan_writes(self):self.refused(['--read-only'],False,4,'fan requires a writable root parent')
 def test_without_exec_blocks_agent_processes(self):self.refused(['--no-exec'],True,4,'fan agents unavailable')
 def test_zero_subagents_cannot_be_overridden_in_lua(self):self.refused(['--allow-exec'],True,0,'fan agents unavailable')
 def test_inflated_lua_limit_cannot_expand_native_one_child_ceiling(self):scoped.ScopedFan().run_case(maxagents=1,inflate=True)
if __name__=='__main__':unittest.main()
