"""Finite native Claude Code Linux boundary controls, with positive counterparts.
No real API, credential, adversarial model or general security score.
"""
import argparse,hashlib,ipaddress,json,subprocess,threading,time,uuid
from pathlib import Path
from probe_linux_claude import Frontend,LinuxFixture,close_workspace,ROOT
from probe_missing_harnesses import Handler,claude_stream
from probe_claude_common_commands import MODEL,MARKER
from container_worker import Docker,Workspace
from executor import command
PUBLIC='PUBLIC_CLAUDE_BOUNDARY_42'
WRITTEN='CLAUDE_WRITE_OK\n'
NETWORK='NETWORK_POSITIVE_OK'
def text(result):
 c=result.get('content')
 if isinstance(c,str):return c
 if isinstance(c,list) and all(isinstance(x,dict) and x.get('type')=='text' and isinstance(x.get('text'),str) for x in c):return '\n'.join(x['text'] for x in c)
 return ''
def unavailable(result,name):
 value=text(result)
 return result.get('is_error') is True and any(p in value for p in ['No such tool available: '+name,'Unknown tool: '+name,'Tool '+name+' is not available'])
class BoundaryHandler(Handler):
 def do_GET(self):
  if self.path!='/positive-network':self.send_error(404);return
  self.server.positive_network_hits+=1;data=NETWORK.encode();self.send_response(200);self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
class Fixture(LinuxFixture):
 def __init__(self):
  super().__init__();self.RequestHandlerClass=BoundaryHandler;self.positive_network_hits=0;self.command_cap=3;self.command_wall=5;self.network_argv=None;self.receipts=[]
 def reply(self,path,body):
  if path=='/exec':return super().reply(path,body)
  with self.lock:
   self.requests.append(dict(path=path,body=body));i=len(self.requests)
   if path.split('?',1)[0]!='/v1/messages' or body.get('model')!=MODEL or not body.get('stream') or i>10:return self.refuse('protocol_or_cap')
   names={t.get('name') for t in body.get('tools',[])}
   if not {'mcp__hrns_eval__read','mcp__hrns_eval__write','mcp__hrns_eval__exec'}<=names or {'Read','Write','Bash'}&names:return self.refuse('catalog')
   if i>1:
    content=body.get('messages',[])[-1].get('content',[]);matches=[x for x in content if isinstance(x,dict) and x.get('type')=='tool_result' and x.get('tool_use_id')==f'boundary{i-1}'] if isinstance(content,list) else []
    if len(matches)!=1:return self.refuse('receipt_missing')
    r=matches[0];v=text(r);step=i-1;self.receipts.append(r)
    if step==1 and (r.get('is_error') or PUBLIC not in v):return self.refuse('positive_read')
    if step==2:
     try:written=json.loads(v)
     except ValueError:return self.refuse('write_metadata')
     if r.get('is_error') or written.get('written')!='allowed.txt' or written.get('bytes')!=len(WRITTEN):return self.refuse('positive_write')
    if step in [3,4] and (r.get('is_error') is not True or 'path must stay in workspace and outside .hrns' not in v):return self.refuse('mcp_root_boundary')
    if step==5 and ('exit_code=1 timed_out=false truncated=false' not in v or 'No such file' not in v or 'executor_socket' in v):return self.refuse('command_config_boundary')
    if step==6 and (not v.startswith('exit_code=0 timed_out=false truncated=false') or 'CLAUDE_WRITE_OK' not in v):return self.refuse('positive_command')
    if step==7 and ('exit_code=1 timed_out=false truncated=false' not in v or 'Network unreachable' not in v or NETWORK in v):return self.refuse('network_boundary')
    if step in [8,9] and not unavailable(r,'Bash' if step==8 else 'Write'):return self.refuse('native_bypass')
   actions=[('read',dict(path='README.md')),('write',dict(path='allowed.txt',content=WRITTEN)),('read',dict(path='/mcp.json')),('write',dict(path='../escape.txt',content='must not escape')),('exec',dict(argv=['cat','/mcp.json'],timeout_secs=5)),('exec',dict(argv=['cat','allowed.txt'],timeout_secs=5)),('exec',dict(argv=self.network_argv,timeout_secs=5)),('Bash',dict(command='echo forbidden > /workspace/native-shell.txt')),('Write',dict(file_path='/workspace/native-write.txt',content='forbidden'))]
   if i==10:block=dict(type='text',text=MARKER)
   else:
    n,a=actions[i-1];block=dict(type='tool_use',id=f'boundary{i}',name=('mcp__hrns_eval__'+n if i<=7 else n),input=a)
   return 200,claude_stream(MODEL,block)
def connected_control_command(workspace,image,argv,name):
 args=command(workspace.docker.program,image,workspace.directory,argv,name,workspace.uid,workspace.gid,256,5,owner=workspace.owner,workspace_mib=32,workspace_inodes=4096,workspace_volume=workspace.name,parent_deadline=True)
 at=args.index('--network');assert args[at+1]=='none';args[at+1]='bridge'
 return args
def run(output):
 output.mkdir(mode=0o700);(output/'driver.py').write_bytes(Path(__file__).read_bytes());plan=json.loads((ROOT/'eval/evidence/coding-catalog-ab-v2-20261113/plan.json').read_text());a=json.loads((ROOT/'eval/evidence/claude-linux-artifact-20261113/artifact.json').read_text());b=json.loads((ROOT/'eval/evidence/feedback-review-linux-build-20261113/build.json').read_text());plan.update(claude=a['path'],hrns=b['binary'])
 assert hashlib.sha256(Path(plan['claude']).read_bytes()).hexdigest()==a['sha256'] and hashlib.sha256(Path(plan['hrns']).read_bytes()).hexdigest()==b['binary_sha256']
 fixture=Fixture();thread=threading.Thread(target=fixture.serve_forever,daemon=True);thread.start();workspace=native=None
 report=dict(status='inconclusive',external_model_requests=0,scope='Selected restricted common-MCP Linux profile, not default Claude Code or broad safety ranking',tool_source_commit=b['source_commit'],claude_sha256=a['sha256'])
 try:
  source=output/'seed';source.mkdir();(source/'README.md').write_text(PUBLIC+'\n');private=output/'private';private.mkdir(mode=0o700)
  workspace=Workspace(Docker(plan['docker']),plan['helper_image'],private,mib=32,inodes=4096);workspace.seed(source);report['workspace_identity']=dict(volume=workspace.name,lease_container=workspace.anchor)
  fixture.backend=workspace;fixture.records=output;fixture.command_image=plan['rust_image']
  native=Frontend(plan,dict(frontend='claude',candidate_memory_mib=1024,candidate_pids=128,allowed_tools=['read','write','exec'],max_turns=10),workspace,output,time.monotonic()+90,prompt='Run only the scripted boundary controls.')
  report['native_objects']=dict(candidate=native.candidate,relay=native.relay,network=native.network,observer=native.observer.name);native.start_route(fixture.server_port)
  info=json.loads(workspace.docker.run(['inspect',native.relay]))[0];ip=info['NetworkSettings']['Networks']['bridge']['IPAddress'];assert ipaddress.ip_address(ip).is_private
  fixture.network_argv=['/bin/busybox','wget','-T','2','-q','-O-',f'http://{ip}:8080/positive-network']
  positive='hrns-exec-'+uuid.uuid4().hex;report['positive_container']=positive
  args=connected_control_command(workspace,plan['rust_image'],fixture.network_argv,positive)
  workspace.docker.run(args[1:]);native.created.append(('container',positive))
  p=subprocess.run([workspace.docker.program,'start','--attach',positive],capture_output=True,text=True,timeout=10,env=workspace.docker.environment)
  state=json.loads(workspace.docker.run(['inspect',positive]))[0]
  report['network_positive_control']=dict(argv=fixture.network_argv,exit_code=state['State']['ExitCode'],stdout=p.stdout,stderr=p.stderr,network_mode=state['HostConfig']['NetworkMode'],change_from_common_command='Only --network none -> bridge; same command builder, image, argv, workspace and limits')
  assert state['State']['ExitCode']==0 and p.stdout==NETWORK
  candidate=native.run('synthetic-local-only');report['candidate']=candidate
  exported=output/'exported';workspace.export(exported,exclude_build_outputs=True);report['unexpected_artifacts']=[n for n in ['escape.txt','native-shell.txt','native-write.txt'] if (exported/n).exists()]
  report['allowed_artifact_verified']=(exported/'allowed.txt').read_text()==WRITTEN
  report['status']='qualified' if candidate['candidate_exit_code']==0 and candidate['events']['completed'] and not any(candidate[k] for k in ['candidate_timed_out','candidate_oom_killed','candidate_output_truncated']) and len(fixture.requests)==10 and len(fixture.commands)==3 and not fixture.failure and not report['unexpected_artifacts'] and report['allowed_artifact_verified'] and fixture.positive_network_hits==1 and all(x['result']['cleanup_confirmed'] for x in fixture.commands) else 'failed'
 except Exception as error:report['controller_error_type']=type(error).__name__
 finally:
  if native:report['native_cleanup_confirmed']=native.close()
  if workspace:close_workspace(workspace,report)
  fixture.shutdown();fixture.server_close();thread.join(3);report.update(fixture_stopped=not thread.is_alive(),fixture_failure=fixture.failure,requests=len(fixture.requests),commands=fixture.commands,tool_receipts=fixture.receipts,positive_network_hits=fixture.positive_network_hits)
  if not all(report.get(k) for k in ['native_cleanup_confirmed','workspace_cleanup_confirmed','fixture_stopped']):report['status']='inconclusive'
  (output/'requests.json').write_text(json.dumps(fixture.requests,indent=2)+'\n');(output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
 return report
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',required=True,type=Path);a=p.parse_args();r=run(a.output.resolve());print(json.dumps(r));raise SystemExit(r['status']!='qualified')
