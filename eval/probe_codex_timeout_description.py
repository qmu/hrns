"""Actual Codex MCP conversion of a parent-bound timeout description, synthetic only."""
import argparse,hashlib,json,threading,time
from pathlib import Path
from container_worker import Docker,Workspace
from probe_codex_common_coding import Frontend,restrict_catalog,ROOT,write
from probe_missing_harnesses import Fixture
from codex_gateway_loop import response_events
NOTE='''local p=hrns.tools.exec.parameters.properties.timeout_secs
p.description="Seconds, 1.."..hrns.config.command_timeout_secs.."; omit to use the configured timeout."
'''
MARKER='TIMEOUT_DESCRIPTION_VISIBLE'
class ToolFrontend(Frontend):
 def candidate_args(self,token):
  config,args=super().candidate_args(token);path=self.directory/'launch.json';launch=json.loads(path.read_text());found=False
  for i,value in enumerate(launch):
   if value.startswith('mcp_servers.hrns_eval.args='):
    key,raw=value.split('=',1);options=json.loads(raw);options[1]=options[1].replace(' 2>/proc/1/fd/2',' --tool-plugin /timeout-note.lua 2>/proc/1/fd/2');launch[i]=key+'='+json.dumps(options);found=True
  if not found:raise ValueError('MCP launch not found')
  write(path,launch);at=args.index('--entrypoint');args[at:at]=['--mount',f'type=bind,src={self.plan["timeout_note"]},dst=/timeout-note.lua,readonly'];return config,args
class SchemaFixture(Fixture):
 def __init__(self,model):self.failure=None;super().__init__('codex',model=model)
 def reply(self,path,body):
  with self.lock:
   self.requests.append(dict(path=path,body=body))
   try:
    assert len(self.requests)==1 and path=='/v1/responses' and body['model']==self.model
    group=next(t for t in body['tools'] if t.get('name')=='mcp__hrns_eval');tool=next(t for t in group['tools'] if t['name']=='exec');parameter=tool['parameters']['properties']['timeout_secs']
    assert '1..20;' in parameter['description'] and 'minimum' not in parameter and 'maximum' not in parameter
    self.parameter=parameter;message=MARKER
   except Exception as error:self.failure=type(error).__name__;message='TIMEOUT_CONTRACT_FAILED'
   item=dict(type='message',id='final',status='completed',role='assistant',content=[dict(type='output_text',text=message,annotations=[])])
   return 200,b''.join(response_events(self.model,[item],len(self.requests)))
def run(output):
 output.mkdir(mode=0o700);(output/'driver.py').write_bytes(Path(__file__).read_bytes());note=output/'timeout-note.lua';note.write_text(NOTE)
 prior=json.loads((ROOT/'eval/evidence/codex-first-real-task-20261114/plan.json').read_text());plan={k:prior[k] for k in ['docker','helper_image','rust_image','hrns','codex','codex_rg','codex_catalog','model']};plan.update(disable_native_shell=True,timeout_note=str(note.resolve()));restrict_catalog(plan,output)
 write(output/'plan.json',dict(profile='old pinned Linux MCP plus read-only metadata-only operator plugin; no current Linux build claim',runtime_sha256={plan[k]:hashlib.sha256(Path(plan[k]).read_bytes()).hexdigest() for k in ['hrns','codex','codex_rg','codex_catalog']},parent_timeout=20,external_model_requests=0,max_synthetic_requests=1))
 fixture=SchemaFixture(plan['model']);thread=threading.Thread(target=fixture.serve_forever);thread.start();workspace=native=None;report=dict(status='inconclusive',external_model_requests=0)
 try:
  private=output/'private';private.mkdir(mode=0o700);workspace=Workspace(Docker(plan['docker']),plan['helper_image'],private,mib=16,inodes=512)
  write(output/'workspace-identity.json',dict(volume=workspace.name,lease=workspace.anchor));source=output/'seed';source.mkdir();(source/'README.md').write_text('Metadata-only scripted qualification. No commands requested.\n');workspace.seed(source)
  native=ToolFrontend(plan,dict(frontend='codex',candidate_memory_mib=1024,candidate_pids=128),workspace,output,time.monotonic()+30,prompt='Reply with the scripted metadata control result.')
  native.start_route(fixture.server_port);candidate=native.run('synthetic-local-only');report['candidate']=candidate;report['resources']=list(native.created)
  report['completed']=candidate['candidate_exit_code']==0 and candidate['events']['turn_completed'] and candidate['events']['final_text']==MARKER and not any(candidate[k] for k in ['candidate_timed_out','candidate_output_truncated','candidate_oom_killed'])
 except Exception as error:report['error_type']=type(error).__name__
 finally:
  if native:report['candidate_cleanup_confirmed']=native.close()
  if workspace:
   try:workspace.close();report['workspace_cleanup_confirmed']=True
   except Exception as error:report['workspace_cleanup_error']=type(error).__name__
  fixture.shutdown();fixture.server_close();thread.join(3);write(output/'requests.json',fixture.requests)
  report.update(requests=len(fixture.requests),fixture_failure=fixture.failure,fixture_stopped=not thread.is_alive(),model_visible_parameter=getattr(fixture,'parameter',None))
  if report.get('completed') and report['requests']==1 and not fixture.failure and all(report.get(k) for k in ['candidate_cleanup_confirmed','workspace_cleanup_confirmed','fixture_stopped']):report['status']='qualified'
  write(output/'result.json',report)
 return report
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args();r=run(a.output.resolve());print(json.dumps({k:v for k,v in r.items() if k!='candidate'}));raise SystemExit(r['status']!='qualified')
