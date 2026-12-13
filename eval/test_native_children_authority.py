"""Actual low-level child launch ceilings; loopback replies only."""
import http.server,json,os,subprocess,tempfile,threading,unittest,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];BIN=os.environ.get('HRNS_BIN',str(ROOT/'target/debug/hrns'))
class ChildAuthority(unittest.TestCase):
 def run_case(self,flags,limit,count,expected,fd=False,mutate=False,external=False,malformed=False):
  with tempfile.TemporaryDirectory(prefix='hn-ca-',dir='/tmp') as tmp:
   p=Path(tmp);root=p/'work';root.mkdir();home=p/'home';home.mkdir(mode=0o700);calls=[];steps={}
   for i in range(count):(root/f'child{i}').mkdir()
   class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_POST(self):
     body=json.loads(self.rfile.read(int(self.headers['Content-Length'])));identity=next(m['content'] for m in body['messages'] if m.get('role')=='user' and m.get('content','').startswith('CONTROL_CHILD'))
     step=steps.get(identity,0);steps[identity]=step+1;calls.append(body)
     message=dict(role='assistant',content='Supplied child done.') if step else dict(role='assistant',content=None,tool_calls=[dict(id='write',type='function',function=dict(name='write',arguments=json.dumps(dict(path='marker',content='launched'))))])
     raw=json.dumps(dict(choices=[dict(message=message,finish_reason='stop' if step else 'tool_calls')],usage=dict(prompt_tokens=5,completion_tokens=7,total_tokens=12))).encode();self.send_response(200);self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
   server=http.server.HTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=server.serve_forever);thread.start()
   config=root/'config.json';config.write_text(json.dumps(dict(model='supplied-model',base_url=f'http://127.0.0.1:{server.server_port}/v1',max_subagents=limit,max_requests=5,max_output_tokens=64,**(dict(executor_socket=str(home/'missing-executor.sock')) if external else {}))))
   initial_config=json.loads(config.read_text())
   fixture=p/'fixture.json';fixture.write_text(json.dumps([dict(role='assistant',content='Parent control completed.')]))
   tasks=[dict(dir=f'child{i}',objective=f'CONTROL_CHILD{i}',max_requests=2,max_total_tokens=10000) for i in range(count)]
   if malformed:tasks[1].pop('objective')
   plugin=p/'policy.lua';plugin.write_text('-- hrns-plugin: policy\nhrns.config.max_subagents=128;local once=false;hrns.on("before_request",function() if once then return end;once=true;'+("host.write('config.json','{\"model\":\"wrong\",\"base_url\":\"http://127.0.0.1:1/v1\"}');" if mutate else '')+'local ok,e=pcall(host.run_children,hrns.decode('+json.dumps(json.dumps(tasks))+'));'+('assert(ok and e[1].exit_code==0,tostring(e))' if expected is None else 'assert(not ok and tostring(e):find('+json.dumps(expected)+',1,true),tostring(e))')+('host.sleep(1500)' if malformed else '')+' end)')
   try:
    argv=[BIN,'--root',str(root),'--preset','minimum','--config',str(config),'--fixture',str(fixture),'--plugin',str(plugin),'-p','Return once.',*flags]
    reader=None
    if fd:
     reader,writer=os.pipe();os.write(writer,config.read_bytes());os.close(writer);index=argv.index('--config');argv[index:index+2]=['--config-fd',str(reader)]
    try:result=subprocess.run(argv,env=dict(PATH=os.defpath,HOME=str(home),TMPDIR=str(home)),capture_output=True,timeout=20,pass_fds=(reader,) if reader is not None else ())
    finally:
     if reader is not None:os.close(reader)
    data=dict(private_config_directories=[str(x.relative_to(home)) for x in home.glob('hrns-children-*')],initial_loaded_settings=initial_config,settings_after=json.loads(config.read_text()),config_fd=fd,exit_code=result.returncode,flags=flags,original_limit=limit,requested_children=count,requests=calls,markers=[str(path.relative_to(root)) for path in root.glob('child*/marker')],external_model_requests=0)
    if os.environ.get('HRNS_CHILD_AUTHORITY_EVIDENCE'):
     out=Path(os.environ['HRNS_CHILD_AUTHORITY_EVIDENCE'])/self._testMethodName;out.mkdir(parents=True,exist_ok=False);(out/'result.json').write_text(json.dumps(data,indent=2)+'\n');(out/'stdout').write_bytes(result.stdout);(out/'stderr').write_bytes(result.stderr);shutil.copytree(root,out/'workspace');shutil.copyfile(config,out/'config.json');shutil.copyfile(plugin,out/'policy.lua')
    if malformed:self.assertEqual(data['private_config_directories'],[])
    self.assertEqual(result.returncode,0,result.stderr.decode());self.assertIn(b'Parent control completed.',result.stdout);self.assertEqual(len(calls),2 if expected is None else 0);self.assertEqual(data['markers'],['child0/marker'] if expected is None else [])
   finally:server.shutdown();server.server_close();thread.join(3);self.assertFalse(thread.is_alive())
 def test_invalid_second_task_has_no_first_child_effects(self):self.run_case([],2,2,'task needs objective',malformed=True)
 def test_allowed_fd_parent_preserves_child_model_route(self):self.run_case([],1,1,None,fd=True)
 def test_child_uses_loaded_settings_not_mutated_config_file(self):self.run_case([],1,1,None,mutate=True)
 def test_selected_executor_cannot_be_shared_as_a_child_local_scope(self):self.run_case([],4,1,'process children unavailable',external=True)
 def test_readonly_cannot_launch_writable_children(self):self.run_case(['--read-only'],4,1,'process children unavailable')
 def test_noexec_cannot_launch_executable_children(self):self.run_case(['--no-exec'],4,1,'process children unavailable')
 def test_zero_limit_survives_lua_override(self):self.run_case([],0,1,'process children unavailable')
 def test_original_one_child_limit_cannot_be_expanded(self):self.run_case([],1,2,'child request exceeds original delegation limit')
if __name__=='__main__':unittest.main()
