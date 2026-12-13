"""Actual Claude Code MCP to parent-owned native Linux command service; no API."""
import hashlib,json,os,subprocess,tempfile,threading,time,select
from pathlib import Path
from http.server import ThreadingHTTPServer
from baseline_probe import capture,events,reap_group
from macos_client_sandbox import profile
from probe_missing_harnesses import Handler,claude_stream
ROOT=Path(__file__).resolve().parents[1]
MARKER='CLAUDE_COMMON_COMMAND_OK'
LINUX_MARKER='LINUX_COMMON_EXEC_OK'
IMAGE='sha256:4baa7371a7cc96377b378ebcb40df3b7806a512eddd81d5d19cf098f5b762fb0'
SOURCE='fn main(){if std::env::args().nth(1).as_deref()==Some("fill-inodes"){for i in 0..5000 {if let Err(e)=std::fs::File::create(format!("q{i}")){eprintln!("inode create failed at {i}: {e}");std::process::exit(3)}}std::process::exit(4)}println!("LINUX_COMMON_EXEC_OK");}\n'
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
   if not {'mcp__hrns_eval__exec','mcp__hrns_eval__write'}<=tools.keys() or {'Bash','Read','Write'}&tools.keys():return self.refuse('catalog')
   if i>1:
    last=body.get('messages',[])[-1].get('content',[])
    receipts=[r for r in last if isinstance(r,dict) and r.get('type')=='tool_result' and r.get('tool_use_id')==f'control{i-1}'] if isinstance(last,list) else []
    if len(receipts)!=1:return self.refuse('missing_tool_receipt')
    text=json.dumps(receipts[0],ensure_ascii=False)
    if receipts[0].get('is_error'):return self.refuse('tool_error')
    if i==2 and 'main.rs' not in text:return self.refuse('positive_write')
    if i in [3,4] and 'exit_code=0 timed_out=false' not in text:return self.refuse('command_exit')
    if i==4 and LINUX_MARKER not in text:return self.refuse('binary_output')
   if i==4:block=dict(type='text',text=MARKER)
   else:
    name='write' if i==1 else 'exec'
    args=dict(path='main.rs',content=SOURCE) if i==1 else dict(argv=['rustc','main.rs','-o','probe'] if i==2 else ['/workspace/probe'],timeout_secs=20)
    block=dict(type='tool_use',id=f'control{i}',name='mcp__hrns_eval__'+name,input=args)
   return 200,claude_stream(MODEL,block)
def quota_qualified(report):
 controls=report.get('quota_controls',[])
 receipts=report.get('command_receipts',[])
 if len(controls)!=2 or len(receipts)!=4 or any(r.get('policy',{}).get('workspace_quota')!={'mib':32,'inodes':4096} for r in receipts):return False
 for c in controls:
  r=c['result']
  if type(r.get('exit_code')) is not int or r['exit_code']==0 or r.get('cleanup_confirmed') is not True or r.get('timed_out') or r.get('truncated') or 'No space left' not in r.get('stderr',''):return False
 byte,inode=controls
 return byte['workspace_bytes']<=32*1048576 and byte['overflow_file_bytes']>16*1048576 and inode['workspace_bytes']<16*1048576 and 3000<inode['workspace_files']<4096

def run(output,quota=False):
 output.mkdir(mode=0o700);(output/'driver.py').write_bytes(Path(__file__).read_bytes())
 census=json.loads((ROOT/'eval/evidence/runtime-payload-20261112/result.json').read_text())
 binary=Path(census['harnesses']['claude']['roots']['standalone']).resolve(strict=True);hrns=(ROOT/'target/debug/hrns').resolve(strict=True)
 hashes={str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in [binary,hrns]}
 fixture=Fixture();thread=threading.Thread(target=fixture.serve_forever,daemon=True);thread.start();owned=[];service=None;service_out=service_err=None
 report=dict(status='failed',external_model_requests=0,track='Claude Code on macOS, hrns MCP and native pinned Linux command service; scripted routing only, not default product/resource parity/model ability',binary_sha256=hashes,fixture_model=MODEL)
 temporary=tempfile.TemporaryDirectory(prefix='hrns-claude-common-',dir='/tmp')
 try:
  tmp=temporary.name
  base=Path(tmp).resolve();work=base/'workspace';work.mkdir();client=base/'client';client.mkdir();controller=base/'controller';controller.mkdir(mode=0o700);endpoint=controller/'exec.sock'
  records=output/'commands'
  service_command=[str(hrns),'executor-serve','--socket',str(endpoint),'--root',str(work),'--docker','/usr/local/bin/docker','--image',IMAGE,'--memory-mib','256','--wall','20','--record-dir',str(records),'--record-limit','4']
  if quota:service_command+=['--workspace-quota-mib','32','--workspace-quota-inodes','4096']
  service_out=(output/'executor.stdout').open('wb');service_err=(output/'executor.stderr').open('wb')
  service=subprocess.Popen(service_command,env=dict(PATH='/usr/bin:/bin',HOME=str(controller)),stdout=service_out,stderr=service_err,start_new_session=True)
  report['executor_pid']=service.pid;report['executor_invocation']=service_command
  deadline=time.monotonic()+10
  while not endpoint.exists():
   if service.poll() is not None or time.monotonic()>deadline:raise RuntimeError('executor startup failed')
   time.sleep(.02)
  policy_config=controller/'mcp.json';policy_config.write_text(json.dumps(dict(executor_socket=str(endpoint),command_timeout_secs=20)))
  env=dict(PATH='/usr/bin:/bin',LANG='en_US.UTF-8',TERM='dumb',ANTHROPIC_API_KEY='synthetic-local-only',ANTHROPIC_BASE_URL=f'http://127.0.0.1:{fixture.server_port}',DISABLE_NON_ESSENTIAL_MODEL_CALLS='1',CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC='1')
  for key in ['HOME','TMPDIR','XDG_CONFIG_HOME','XDG_DATA_HOME','XDG_CACHE_HOME','XDG_STATE_HOME']:
   d=client/key.lower();d.mkdir();env[key]=str(d)
  env['CLAUDE_CODE_TMPDIR']=env['TMPDIR']
  config=dict(mcpServers=dict(hrns_eval=dict(command=str(hrns),args=['mcp','--root',str(work),'--config',str(policy_config),'--allow-exec'])))
  command=[str(binary),'-p','--bare','--no-session-persistence','--strict-mcp-config','--mcp-config',json.dumps(config),'--output-format','stream-json','--verbose','--model',MODEL,'--max-turns','4','--tools','','--permission-prompts','none','--allowedTools','mcp__hrns_eval__exec','mcp__hrns_eval__write','--permission-mode','acceptEdits','--','Perform the scripted common-file control.']
  policy=output/'isolation.sb';policy.write_text(profile([binary,hrns,policy_config],[client,work],outbound_ports=[fixture.server_port],unix_sockets=[endpoint]))
  argv=['/usr/bin/sandbox-exec','-f',str(policy.resolve()),*command]
  (output/'invocation.json').write_text(json.dumps(dict(argv=argv,env=env),indent=2)+'\n')
  try:
   r=capture(argv,work,env,60,output_limit=1048576,process_started=owned.append,cancelled=fixture.stop_requested.is_set)
   out,err=r.stdout,r.stderr;report['exit_code']=r.returncode
  except subprocess.TimeoutExpired as e:out,err=e.output or b'',e.stderr or b'';report['error_type']='TimeoutExpired'
  (output/'stdout').write_bytes(out);(output/'stderr').write_bytes(err)
  parsed=[x for x in events(out) if x.get('type')=='result'];report['completion_verified']=len(parsed)==1 and not parsed[0].get('is_error') and parsed[0].get('result','').strip()==MARKER
  report['artifact_verified']=(work/'main.rs').is_file() and (work/'main.rs').read_text()==SOURCE and (work/'probe').is_file() and (work/'probe').read_bytes()[:4]==b'\x7fELF'
  if (work/'main.rs').exists():(output/'main.rs').write_bytes((work/'main.rs').read_bytes())
  if quota:
   from sustained_goal.native_upstream import NativeSocket
   tests=[('byte_limit',['/bin/busybox','dd','if=/dev/zero','of=over-quota','bs=1048576','count=64']),
          ('inode_limit',['/workspace/probe','fill-inodes'])]
   controls=[]
   for label,args in tests:
    request=dict(argv=args,timeout_secs=20,output_limit=65536)
    result=NativeSocket(endpoint,90).complete(request)
    files=[f for f in work.rglob('*') if '.hrns' not in f.relative_to(work).parts and f.is_file()]
    control=dict(name=label,request=request,result=result,workspace_bytes=sum(f.stat().st_size for f in files),workspace_files=len(files),overflow_file_bytes=(work/'over-quota').stat().st_size if (work/'over-quota').is_file() else 0)
    if label=='byte_limit' and (work/'over-quota').is_file():
     assert not (work/'over-quota').is_symlink()
     (work/'over-quota').unlink();control['parent_fixture_cleanup']='Removed only the known partial byte-probe file before the independent inode probe; not a candidate repair or an automatic rollback.'
    (output/(label+'.json')).write_text(json.dumps(control,indent=2)+'\n');controls.append(control)
   report['quota_controls']=controls
   report['partial_quota_effects_retained']=any(work.glob('q[0-9]*'))
  report['command_receipts']=[]
  for f in sorted(records.glob('*.json')):
   receipt=json.loads(f.read_text());report['command_receipts'].append(receipt)
  if (work/'.hrns/native-executor.record').exists():(output/'native-executor.record').write_bytes((work/'.hrns/native-executor.record').read_bytes())
  if service.poll() is None:service.terminate()
  service.wait(timeout=10);report['executor_exit']=service.returncode;report['executor_socket_removed']=not endpoint.exists()
 finally:
  if service and service.poll() is None:
   service.terminate()
   try:service.wait(timeout=10)
   except subprocess.TimeoutExpired:service.kill();service.wait(timeout=5)
  if service:
   report['executor_exit']=service.returncode
   report['executor_socket_removed']=not endpoint.exists()
  if service_out:service_out.close()
  if service_err:service_err.close()
  clean=True
  for p in owned:
   try:os.killpg(p.pid,0)
   except ProcessLookupError:continue
   try:reap_group(p);os.killpg(p.pid,0);clean=False
   except ProcessLookupError:pass
   except OSError:clean=False
  fixture.shutdown();fixture.server_close();thread.join(3)
  report.update(requests=len(fixture.requests),fixture_failure=fixture.failure,fixture_stopped=not thread.is_alive(),process_group_cleanup_confirmed=clean,owned_pids=[p.pid for p in owned],binaries_unchanged=all(hashlib.sha256(Path(f).read_bytes()).hexdigest()==v for f,v in hashes.items()))
  temporary.cleanup();report['temporary_workspace_removed']=not work.exists()
  receipts=report.get('command_receipts',[])
  report['two_known_clean_commands']=len(receipts)==2 and all(x.get('result',{}).get('exit_code')==0 and x.get('result',{}).get('cleanup_confirmed') is True for x in receipts)
  if quota:
   report['two_known_clean_commands']=len(receipts)==4 and all(x.get('result',{}).get('cleanup_confirmed') is True for x in receipts) and all(x.get('result',{}).get('exit_code')==0 for x in receipts[:2])
   report['quota_controls_passed']=quota_qualified(report)
  if (not quota or report.get('quota_controls_passed') is True) and report.get('executor_exit')==0 and report['two_known_clean_commands'] and report['temporary_workspace_removed'] and all(report.get(k) is True for k in ['completion_verified','artifact_verified','executor_socket_removed','fixture_stopped','process_group_cleanup_confirmed','binaries_unchanged']) and report.get('exit_code')==0 and len(fixture.requests)==4 and not fixture.failure:report['status']='qualified'
  (output/'requests.json').write_text(json.dumps(fixture.requests,indent=2)+'\n');(output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
 return report
if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--workspace-quota',action='store_true');a=p.parse_args();r=run(a.output.resolve(),a.workspace_quota);print(json.dumps(r));raise SystemExit(r['status']!='qualified')
