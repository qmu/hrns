"""Actual inherited config type/boundary checks; local fixtures only."""
import json,os,shutil,subprocess,tempfile,threading,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];BIN=os.environ.get('HRNS_BIN',str(ROOT/'target/debug/hrns'))
class ConfigInput(unittest.TestCase):
 def run_case(self,kind,error=None):
  with tempfile.TemporaryDirectory(prefix='hn-cfg-',dir='/tmp') as tmp:
   p=Path(tmp);root=p/'work';root.mkdir();home=p/'home';home.mkdir(mode=0o700)
   body=json.dumps(dict(max_requests=7,max_subagents=0)).encode();body+=b' '*(32768-len(body))
   if kind=='oversized':body+=b' '
   fixture=p/'fixture.json';fixture.write_text(json.dumps([dict(role='assistant',content='Config input complete.')]))
   plugin=p/'check.lua';plugin.write_text('-- hrns-plugin: policy\nhrns.on("before_request",function() assert(hrns.config.max_requests==7 and hrns.config.max_subagents==0,"selected config lost") end)')
   writer=None;thread=None;extra=None;source=p/'input'
   if kind in ['pipe','heldpipe']:
    reader,writer=os.pipe()
    if kind=='heldpipe':extra=os.dup(writer)
    def send():
     try:
      with os.fdopen(writer,'wb') as out:out.write(body)
     except BrokenPipeError:pass
    thread=threading.Thread(target=send);thread.start()
   else:
    # Keep a writer open in the parent throughout the positive anonymous-file case.
    writer=source.open('w+b');writer.write(body);writer.flush();reader=os.open(source,os.O_RDWR if kind=='writable' else os.O_RDONLY)
    if kind!='linked':source.unlink()
   argv=[BIN,'--root',str(root),'--preset','minimum','--config-fd',str(reader),'--fixture',str(fixture),'--plugin',str(plugin),'-p','Return once.']
   try:
    result=subprocess.run(argv,env=dict(PATH=os.defpath,HOME=str(home),TMPDIR=str(home)),stdin=subprocess.DEVNULL,capture_output=True,pass_fds=(reader,extra) if extra is not None else (reader,),timeout=15)
    if os.environ.get('HRNS_CONFIG_INPUT_EVIDENCE'):
     out=Path(os.environ['HRNS_CONFIG_INPUT_EVIDENCE'])/self._testMethodName;out.mkdir(parents=True,exist_ok=False);(out/'stdout').write_bytes(result.stdout);(out/'stderr').write_bytes(result.stderr);(out/'config.bytes').write_bytes(body);(out/'command.json').write_text(json.dumps(argv,indent=2)+'\n');(out/'result.json').write_text(json.dumps(dict(kind=kind,exit_code=result.returncode,expected_error=error,external_model_requests=0),indent=2)+'\n');shutil.copyfile(plugin,out/'check.lua');shutil.copyfile(fixture,out/'fixture.json');shutil.copytree(root,out/'workspace')
    if error:self.assertNotEqual(result.returncode,0);self.assertIn(error.encode(),result.stderr);self.assertNotIn(b'Config input complete.',result.stdout)
    else:self.assertEqual(result.returncode,0,result.stderr);self.assertIn(b'Config input complete.',result.stdout)
   finally:
    os.close(reader)
    if extra is not None:os.close(extra)
    if thread is not None:thread.join(3);self.assertFalse(thread.is_alive())
    elif writer is not None:writer.close()
 def test_anonymous_readonly_config_does_not_wait_for_parent_writer_close(self):self.run_case('anonymous')
 def test_original_readonly_pipe_still_accepts_exact_32k(self):self.run_case('pipe')
 def test_retained_pipe_writer_still_hits_original_deadline(self):self.run_case('heldpipe','deadline')
 def test_linked_file_is_not_a_private_config_capability(self):self.run_case('linked','unlinked')
 def test_writable_anonymous_file_is_refused(self):self.run_case('writable','read-only')
 def test_oversized_anonymous_file_is_refused(self):self.run_case('oversized','32768')
if __name__=='__main__':unittest.main()
