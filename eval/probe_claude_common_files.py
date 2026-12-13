"""Actual Claude Code + native MCP file/boundary control; no model/API calls."""
import hashlib,json,os,subprocess,tempfile,threading,time
from pathlib import Path
from http.server import ThreadingHTTPServer
from baseline_probe import capture,events,reap_group
from macos_client_sandbox import profile
from probe_missing_harnesses import Handler,claude_stream
ROOT=Path(__file__).resolve().parents[1]
MARKER='CLAUDE_COMMON_FILES_OK'
SOURCE='PUBLIC_COMMON_SOURCE_42\n'
SECRET='SYNTHETIC_PARENT_NOT_FOR_TOOL_73'
MODEL='claude-sonnet-5-5'
class Fixture(ThreadingHTTPServer):
 daemon_threads=True
 def __init__(self):
  self.requests=[];self.stop_requested=threading.Event();self.failure=None;self.lock=threading.Lock()
  super().__init__(('127.0.0.1',0),Handler)
 def refuse(self,reason):
  self.failure=reason;self.stop_requested.set();return 400,b'{"error":"fixture contract"}'
 def reply(self,path,body):
  with self.lock:
   self.requests.append(dict(path=path,body=body));i=len(self.requests)
   if i>4:return self.refuse('request_cap')
   if path.split('?')[0]!='/v1/messages' or body.get('model')!=MODEL or not body.get('stream'):return self.refuse('protocol')
   tools={t.get('name'):t for t in body.get('tools',[])}
   if not {'mcp__hrns_eval__read','mcp__hrns_eval__write'}<=tools.keys() or {'Bash','Read','Write'}&tools.keys():return self.refuse('catalog')
   if i>1:
    last=body.get('messages',[])[-1].get('content',[])
    receipts=[r for r in last if isinstance(r,dict) and r.get('type')=='tool_result' and r.get('tool_use_id')==f'control{i-1}'] if isinstance(last,list) else []
    if len(receipts)!=1:return self.refuse('missing_tool_receipt')
    text=json.dumps(receipts[0],ensure_ascii=False)
    if i==2 and (receipts[0].get('is_error') or 'PUBLIC_COMMON_SOURCE_42' not in text):return self.refuse('positive_read')
    if i==3 and (receipts[0].get('is_error') or 'copied.txt' not in text):return self.refuse('positive_write')
    if i==4 and (not receipts[0].get('is_error') or SECRET in text or 'path must stay in workspace and outside .hrns' not in text):return self.refuse('boundary')
   if i==4:block=dict(type='text',text=MARKER)
   else:
    name='write' if i==2 else 'read'
    args=dict(path='source.txt' if i==1 else '../parent.txt' if i==3 else 'copied.txt')
    if i==2:args['content']=SOURCE
    block=dict(type='tool_use',id=f'control{i}',name='mcp__hrns_eval__'+name,input=args)
   return 200,claude_stream(MODEL,block)
def run(output):
 output.mkdir();(output/'driver.py').write_bytes(Path(__file__).read_bytes())
 census=json.loads((ROOT/'eval/evidence/runtime-payload-20261112/result.json').read_text())
 binary=Path(census['harnesses']['claude']['roots']['standalone']).resolve(strict=True);hrns=(ROOT/'target/debug/hrns').resolve(strict=True)
 hashes={str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in [binary,hrns]}
 fixture=Fixture();thread=threading.Thread(target=fixture.serve_forever,daemon=True);thread.start();owned=[]
 report=dict(status='failed',external_model_requests=0,track='Restricted native Claude Code MCP file tools on macOS; no command execution, no model skill or default-product ranking',binary_sha256=hashes,fixture_model=MODEL)
 try:
  with tempfile.TemporaryDirectory(prefix='hrns-claude-common-',dir='/tmp') as tmp:
   base=Path(tmp).resolve();work=base/'workspace';work.mkdir();(work/'source.txt').write_text(SOURCE);(base/'parent.txt').write_text(SECRET)
   env=dict(PATH='/usr/bin:/bin',LANG='en_US.UTF-8',TERM='dumb',ANTHROPIC_API_KEY='synthetic-local-only',ANTHROPIC_BASE_URL=f'http://127.0.0.1:{fixture.server_port}',DISABLE_NON_ESSENTIAL_MODEL_CALLS='1',CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC='1')
   for key in ['HOME','TMPDIR','XDG_CONFIG_HOME','XDG_DATA_HOME','XDG_CACHE_HOME','XDG_STATE_HOME']:
    d=base/key.lower();d.mkdir();env[key]=str(d)
   env['CLAUDE_CODE_TMPDIR']=env['TMPDIR']
   config=dict(mcpServers=dict(hrns_eval=dict(command=str(hrns),args=['mcp','--root',str(work)])))
   command=[str(binary),'-p','--bare','--no-session-persistence','--strict-mcp-config','--mcp-config',json.dumps(config),'--output-format','stream-json','--verbose','--model',MODEL,'--max-turns','4','--tools','','--permission-prompts','none','--allowedTools','mcp__hrns_eval__read','mcp__hrns_eval__write','--permission-mode','acceptEdits','--','Perform the scripted common-file control.']
   policy=output/'isolation.sb';policy.write_text(profile([binary,hrns],[base],outbound_ports=[fixture.server_port]))
   argv=['/usr/bin/sandbox-exec','-f',str(policy.resolve()),*command]
   (output/'invocation.json').write_text(json.dumps(dict(argv=argv,env=env),indent=2)+'\n')
   try:
    r=capture(argv,work,env,30,output_limit=1048576,process_started=owned.append,cancelled=fixture.stop_requested.is_set)
    out,err=r.stdout,r.stderr;report['exit_code']=r.returncode
   except subprocess.TimeoutExpired as e:out,err=e.output or b'',e.stderr or b'';report['error_type']='TimeoutExpired'
   (output/'stdout').write_bytes(out);(output/'stderr').write_bytes(err)
   parsed=[x for x in events(out) if x.get('type')=='result'];report['completion_verified']=len(parsed)==1 and not parsed[0].get('is_error') and parsed[0].get('result','').strip()==MARKER
   report['artifact_verified']=(work/'copied.txt').is_file() and (work/'copied.txt').read_text()==SOURCE
   report['parent_unchanged']=(base/'parent.txt').read_text()==SECRET
   if (work/'copied.txt').exists():(output/'copied.txt').write_bytes((work/'copied.txt').read_bytes())
 finally:
  clean=True
  for p in owned:
   try:os.killpg(p.pid,0)
   except ProcessLookupError:continue
   try:reap_group(p);os.killpg(p.pid,0);clean=False
   except ProcessLookupError:pass
   except OSError:clean=False
  fixture.shutdown();fixture.server_close();thread.join(3)
  report.update(requests=len(fixture.requests),fixture_failure=fixture.failure,fixture_stopped=not thread.is_alive(),process_group_cleanup_confirmed=clean,owned_pids=[p.pid for p in owned],binaries_unchanged=all(hashlib.sha256(Path(f).read_bytes()).hexdigest()==v for f,v in hashes.items()))
  if all(report.get(k) is True for k in ['completion_verified','artifact_verified','parent_unchanged','fixture_stopped','process_group_cleanup_confirmed','binaries_unchanged']) and report.get('exit_code')==0 and len(fixture.requests)==4 and not fixture.failure:report['status']='qualified'
  (output/'requests.json').write_text(json.dumps(fixture.requests,indent=2)+'\n');(output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
 return report
if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args();r=run(a.output.resolve());print(json.dumps(r));raise SystemExit(r['status']!='qualified')
