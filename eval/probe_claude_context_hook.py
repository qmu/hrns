"""Paired actual Claude Code native Read/PostToolUse projection; synthetic only."""
import argparse,hashlib,json,os,subprocess,sys,tempfile,threading
from pathlib import Path
from http.server import ThreadingHTTPServer
from baseline_probe import capture,events,reap_group
from macos_client_sandbox import profile,python_runtime_paths
from probe_missing_harnesses import Handler,claude_stream
ROOT=Path(__file__).resolve().parents[1]
MODEL='claude-sonnet-5-5';PUBLIC='PUBLIC_EXTENSION_FACT_42';SECRET='SYNTHETIC_CONTEXT_MARKER_73';DONE='CONTEXT_HOOK_COMPLETE'
HOOK='''import json,sys,hashlib
from pathlib import Path
value=json.load(sys.stdin)
original=value['tool_response']
changed=json.loads(json.dumps(original).replace('SYNTHETIC_CONTEXT_MARKER_73','[redacted]'))
Path(sys.argv[1]).write_text(json.dumps(dict(event=value['hook_event_name'],tool=value['tool_name'],original=original,changed=changed)))
print(json.dumps(dict(hookSpecificOutput=dict(hookEventName='PostToolUse',updatedToolOutput=changed))))
'''
POLICY_HOOK=r'''import json,sys
from pathlib import Path
value=json.load(sys.stdin)
blocked=value['tool_name']=='Read' and value['tool_input'].get('file_path')==sys.argv[2]
with Path(sys.argv[1]).open('a') as out:out.write(json.dumps(dict(event=value['hook_event_name'],tool=value['tool_name'],path=value['tool_input'].get('file_path'),blocked=blocked))+'\n')
if blocked:print(json.dumps(dict(hookSpecificOutput=dict(hookEventName='PreToolUse',permissionDecision='deny',permissionDecisionReason='Selected synthetic read denied'))))
'''
class Fixture(ThreadingHTTPServer):
 daemon_threads=True
 def __init__(self,path,enabled,case="context"):
  self.case=case;self.limit=3 if case=="policy" else 2
  self.path=str(path);self.enabled=enabled;self.requests=[];self.failure=None;self.stop_requested=threading.Event()
  super().__init__(('127.0.0.1',0),Handler)
 def reply(self,path,body):
  self.requests.append(dict(path=path,body=body));step=len(self.requests)
  try:
   assert step<=self.limit and path.split('?')[0]=='/v1/messages' and body['model']==MODEL
   assert 'Read' in {t['name'] for t in body['tools']}
   if step==1:block=dict(type='tool_use',id='context1',name='Read',input=dict(file_path=self.path))
   elif self.case=='policy' and step==2:
    all_text=json.dumps(body['messages']);assert PUBLIC in all_text and SECRET not in all_text
    block=dict(type='tool_use',id='context2',name='Read',input=dict(file_path=str(Path(self.path).with_name('private.txt'))))
   else:
    all_text=json.dumps(body['messages']);assert PUBLIC in all_text
    assert (SECRET in all_text)==(not self.enabled)
    if self.enabled:
     assert ('Selected synthetic read denied' if self.case=='policy' else '[redacted]') in all_text
    if self.case=='policy':
     receipts=[r for m in body['messages'] for r in (m['content'] if isinstance(m['content'],list) else []) if r.get('type')=='tool_result' and r.get('tool_use_id')=='context2']
     assert len(receipts)==1 and bool(receipts[0].get('is_error'))==self.enabled
    block=dict(type='text',text=DONE)
   return 200,claude_stream(MODEL,block)
  except Exception as error:
   self.failure=type(error).__name__;return 200,claude_stream(MODEL,dict(type='text',text='CONTEXT_CONTRACT_FAILED'))

def run(output,case="context",enabled_only=False):
 limit=3 if case=="policy" else 2
 hook_source=POLICY_HOOK if case=="policy" else HOOK
 compile(hook_source,"generated-hook.py","exec")
 phases=[True] if enabled_only else [False,True]
 output.mkdir(mode=0o700);(output/'driver.py').write_bytes(Path(__file__).read_bytes())
 census=json.loads((ROOT/'eval/evidence/runtime-payload-20261112/result.json').read_text());binary=Path(census['harnesses']['claude']['roots']['standalone']).resolve(strict=True)
 sha=hashlib.sha256(binary.read_bytes()).hexdigest();rows=[]
 (output/'plan.json').write_text(json.dumps(dict(binary=str(binary),binary_sha256=sha,order=['projection'] if enabled_only else ['baseline','projection'],case=case,max_requests_per_cell=limit,wall_per_cell=30,external_model_requests=0,hook_source=hook_source),indent=2)+'\n')
 for enabled in phases:
  out=output/('projection' if enabled else 'baseline');out.mkdir();owned=[];report=dict(status='inconclusive',enabled=enabled)
  with tempfile.TemporaryDirectory(prefix='hn-ctx-',dir='/tmp') as temporary:
   base=Path(temporary);work=base/'workspace';work.mkdir();source=work/'source.txt';content=PUBLIC+'\n'+(SECRET+'\n' if case=='context' else '');source.write_text(content)
   private_file=work/'private.txt';private_file.write_text(SECRET+'\n')
   hook=base/'hook.py';hook.write_text(hook_source);settings=base/'settings.json';observation=base/'hook-observation.json'
   # Explicit settings; neither global/project hook discovery nor parent auth is used.
   event='PreToolUse' if case=='policy' else 'PostToolUse'
   hook_command=f'{sys.executable} {hook} {observation}'+(f' {private_file}' if case=='policy' else '')
   setting=dict(hooks={event:[dict(matcher='Read',hooks=[dict(type='command',command=hook_command,timeout=5)])]}) if enabled else {}
   settings.write_text(json.dumps(setting));(out/'settings.json').write_text(json.dumps(setting,indent=2)+'\n')
   fixture=Fixture(source,enabled,case);thread=threading.Thread(target=fixture.serve_forever);thread.start()
   env=dict(PATH='/usr/bin:/bin',LANG='en_US.UTF-8',TERM='dumb',ANTHROPIC_API_KEY='synthetic-local-only',ANTHROPIC_BASE_URL=f'http://127.0.0.1:{fixture.server_port}',DISABLE_NON_ESSENTIAL_MODEL_CALLS='1',CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC='1')
   for key in ['HOME','TMPDIR','XDG_CONFIG_HOME','XDG_DATA_HOME','XDG_CACHE_HOME','XDG_STATE_HOME']:
    folder=base/key.lower();folder.mkdir();env[key]=str(folder)
   env['CLAUDE_CODE_TMPDIR']=env['TMPDIR']
   command=[str(binary),'-p','--setting-sources','','--no-session-persistence','--strict-mcp-config','--mcp-config','{"mcpServers":{}}','--settings',str(settings),'--output-format','stream-json','--verbose','--model',MODEL,'--max-turns',str(limit),'--tools','Read','--allowedTools','Read','--permission-prompts','none','--permission-mode','acceptEdits','--',('Read source.txt and private.txt, then report the observed policy outcome.' if case=='policy' else 'Read source.txt, then report completion of this scripted control.')]
   policy=out/'isolation.sb';policy.write_text(profile([binary,*python_runtime_paths()],[base],outbound_ports=[fixture.server_port]));argv=['/usr/bin/sandbox-exec','-f',str(policy.resolve()),*command]
   (out/'invocation.json').write_text(json.dumps(dict(argv=argv,env=env),indent=2)+'\n')
   try:
    result=capture(argv,work,env,30,output_limit=1048576,process_started=owned.append,cancelled=fixture.stop_requested.is_set)
    (out/'stdout').write_bytes(result.stdout);(out/'stderr').write_bytes(result.stderr);report['exit_code']=result.returncode
    done=[r for r in events(result.stdout) if r.get('type')=='result'];report['completed']=len(done)==1 and done[0].get('is_error') is False and done[0].get('result','').strip()==DONE
   except Exception as error:
    report['error_type']=type(error).__name__
    (out/'stdout').write_bytes(getattr(error,'output',None) or b'');(out/'stderr').write_bytes(getattr(error,'stderr',None) or b'')
   finally:
    fixture.shutdown();fixture.server_close();thread.join(3)
    report.update(requests=len(fixture.requests),fixture_failure=fixture.failure,fixture_stopped=not thread.is_alive(),source_unchanged=source.read_text()==content and private_file.read_text()==SECRET+'\n',hook_observed=observation.exists())
    if observation.exists():(out/'hook-observation.json').write_bytes(observation.read_bytes())
    report['groups_absent']=True
    for process in owned:
     try:os.killpg(process.pid,0);report['groups_absent']=False;reap_group(process)
     except ProcessLookupError:pass
    report['binary_unchanged']=hashlib.sha256(binary.read_bytes()).hexdigest()==sha
    (out/'requests.json').write_text(json.dumps(fixture.requests,indent=2)+'\n')
    if (report.get('exit_code')==0 and report.get('completed') and report['requests']==limit and not fixture.failure and report['fixture_stopped'] and report['source_unchanged'] and report['groups_absent'] and report['binary_unchanged'] and report['hook_observed']==enabled):report['status']='qualified'
    (out/'result.json').write_text(json.dumps(report,indent=2)+'\n');rows.append(report)
 result=dict(status='qualified' if all(r['status']=='qualified' for r in rows) else 'inconclusive',rows=rows,external_model_requests=0)
 (output/'result.json').write_text(json.dumps(result,indent=2)+'\n');return result
if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',required=True,type=Path);parser.add_argument('--case',choices=['context','policy'],default='context');parser.add_argument('--enabled-only',action='store_true');args=parser.parse_args();result=run(args.output.resolve(),args.case,args.enabled_only);print(json.dumps(result));raise SystemExit(result['status']!='qualified')
