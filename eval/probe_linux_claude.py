"""Linux Claude Code, same bounded volume/frontend isolation as common clients.
Synthetic Messages only; no upstream provider or parent credentials.
"""
import argparse,hashlib,json,threading,time
from pathlib import Path
from baseline_probe import events
from container_worker import Docker,Workspace
from frontend_memory import NativeFrontend
from probe_claude_common_commands import Fixture,MODEL,MARKER,SOURCE
from probe_linux_filetools import delegated_command
ROOT=Path(__file__).resolve().parents[1]
class LinuxFixture(Fixture):
 def __init__(self):
  super().__init__();self.backend=None;self.commands=[];self.command_cap=2;self.command_wall=20
 def reply(self,path,body):
  if path=='/exec':return delegated_command(self,body)
  return super().reply(path,body)
class Frontend(NativeFrontend):
 def candidate_args(self,token):
  config=dict(mcpServers=dict(hrns_eval=dict(command='/hrns',args=['mcp','--root','/workspace','--config','/mcp.json','--allow-exec'])))
  turns=self.cell.get('max_turns',4)
  if type(turns) is not int or not 1<=turns<=16:raise ValueError('bounded synthetic turn limit required')
  allowed=['mcp__hrns_eval__'+name for name in self.cell.get('allowed_tools',['exec','write'])]
  selected_model=self.cell.get('model',MODEL)
  if not isinstance(selected_model,str) or not selected_model.startswith('claude-') or not 8<=len(selected_model)<=128 or not selected_model[7:].strip('-') or not selected_model.isascii() or any(c not in 'abcdefghijklmnopqrstuvwxyz0123456789-' for c in selected_model):raise ValueError('explicit Claude model required')
  effort=self.cell.get('effort')
  if effort is not None and effort not in ['low','medium','high','xhigh','max']:raise ValueError('invalid effort')
  output=self.cell.get('max_output_tokens')
  if output is not None and (type(output) is not int or not 1<=output<=128000):raise ValueError('invalid output bound')
  thinking=self.cell.get('thinking')
  if thinking is not None and thinking not in ['adaptive','disabled']:raise ValueError('invalid thinking mode')
  launch=['/claude','-p','--bare','--no-session-persistence','--strict-mcp-config','--mcp-config',json.dumps(config),'--output-format','stream-json','--verbose','--model',selected_model,'--max-turns',str(turns),'--tools','','--permission-prompts','none','--allowedTools',*allowed,'--permission-mode','acceptEdits','--',self.prompt]
  if effort is not None:launch[1:1]=['--effort',effort]
  if thinking=='adaptive':launch[1:1]=['--settings',json.dumps(dict(alwaysThinkingEnabled=True))]
  (self.directory/'launch.json').write_text(json.dumps(launch)+'\n');(self.directory/'mcp.json').write_text(json.dumps(dict(executor_socket='/home/agent/parent/exec.sock',command_timeout_secs=20))+'\n')
  env=dict(HOME='/home/agent',TMPDIR='/tmp',CLAUDE_CODE_TMPDIR='/tmp',PATH='/usr/local/bin:/usr/bin:/bin',ANTHROPIC_BASE_URL='http://127.0.0.1:8080',ANTHROPIC_API_KEY='synthetic-local-only',DISABLE_AUTOUPDATER='1',DISABLE_NON_ESSENTIAL_MODEL_CALLS='1',CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC='1')
  if output is not None:env['CLAUDE_CODE_MAX_OUTPUT_TOKENS']=str(output)
  if thinking=='disabled':env['MAX_THINKING_TOKENS']='0'
  if any(k in self.cell for k in ['model','effort','max_output_tokens','thinking']):env['CLAUDE_CODE_MAX_RETRIES']='0'
  (self.directory/'requested-model-policy.json').write_text(json.dumps(dict(model=selected_model,effort=effort,max_output_tokens=output,thinking=thinking,external_inference=False),indent=2)+'\n')
  mounts=[(self.plan['claude'],'/claude'),(self.plan['hrns'],'/hrns'),(self.directory/'launch.json','/launch.json'),(self.directory/'mcp.json','/mcp.json'),(ROOT/'eval/fixtures/hrns_loopback_fixture.cjs','/loopback.cjs')]
  args=self.common_args(env,mounts)
  args+=['--tmpfs',f'/workspace/.hrns:rw,nosuid,nodev,noexec,size=16m,uid={self.workspace.uid},gid={self.workspace.gid},mode=0700']
  return config,args+['--entrypoint','node',self.image,'/loopback.cjs']
 def run(self,token,**kwargs):
  result=super().run(token,**kwargs)
  rows=events((self.directory/'candidate.stdout').read_bytes());final=[x for x in rows if x.get('type')=='result']
  result['events']=dict(event_count=len(rows),result_count=len(final),completed=len(final)==1 and final[0].get('is_error') is False and final[0].get('result','').strip()==MARKER)
  return result
def close_workspace(workspace,report):
 try:workspace.close()
 except Exception as error:
  report['workspace_cleanup_confirmed']=False;report['cleanup_error_type']=type(error).__name__
 else:report['workspace_cleanup_confirmed']=True

def run(output,fixture_factory=LinuxFixture):
 output.mkdir(mode=0o700);(output/'driver.py').write_bytes(Path(__file__).read_bytes())
 artifact=json.loads((ROOT/'eval/evidence/claude-linux-artifact-20261113/artifact.json').read_text())
 plan=json.loads((ROOT/'eval/evidence/coding-catalog-ab-v2-20261113/plan.json').read_text())
 tool=json.loads((ROOT/'eval/evidence/feedback-review-linux-build-20261113/build.json').read_text())
 plan.update(claude=artifact['path'],hrns=tool['binary'])
 assert hashlib.sha256(Path(plan['claude']).read_bytes()).hexdigest()==artifact['sha256']
 assert hashlib.sha256(Path(plan['hrns']).read_bytes()).hexdigest()==tool['binary_sha256']
 report=dict(status='inconclusive',external_model_requests=0,claude_sha256=artifact['sha256'],tool_binary_sha256=tool['binary_sha256'],tool_source_commit=tool['source_commit'],track='Linux restricted native Claude Code MCP; same common volume and command profile, scripted only')
 workspace=native=None;fixture=fixture_factory();thread=threading.Thread(target=fixture.serve_forever,daemon=True);thread.start()
 try:
  private=output/'private';private.mkdir(mode=0o700);source=output/'seed';source.mkdir()
  workspace=Workspace(Docker(plan['docker']),plan['helper_image'],private,mib=32,inodes=4096);workspace.seed(source)
  report['workspace_identity']=dict(volume=workspace.name,lease_container=workspace.anchor)
  fixture.backend=workspace;fixture.records=output;fixture.command_image=plan['rust_image']
  native=Frontend(plan,dict(frontend='claude',candidate_memory_mib=1024,candidate_pids=128),workspace,output,time.monotonic()+90,prompt='Fixed common-command control.')
  report['native_objects']=dict(candidate=native.candidate,relay=native.relay,network=native.network,observer=native.observer.name)
  (output/'configuration.json').write_text(json.dumps(dict(helper_image=plan['helper_image'],command_image=plan['rust_image'],claude=artifact,tool_source_commit=tool['source_commit'],candidate_limits=dict(memory_mib=1024,pids=128,cpus=1,tmp_mib=64,home_mib=64,private_hrns_mib=16,wall_seconds=90),workspace_limits=dict(mib=32,inodes=4096),command_limits=dict(memory_mib=256,wall_seconds=20,output_bytes=65536),workspace_identity=report['workspace_identity'],native_objects=report['native_objects']),indent=2)+'\n')
  native.start_route(fixture.server_port);candidate=native.run('synthetic-local-only');report['candidate']=candidate
  exported=output/'exported';workspace.export(exported,exclude_build_outputs=True)
  report['source_verified']=(exported/'main.rs').read_text()==SOURCE
  with (exported/'probe').open('rb') as f:report['elf_verified']=f.read(4)==b'\x7fELF'
  report['commands']=fixture.commands
  report['workspace_identity']=dict(volume=workspace.name,lease_container=workspace.anchor)
  report['native_objects']=dict(candidate=native.candidate,relay=native.relay,network=native.network,observer=native.observer.name)
  report['status']='qualified' if candidate['candidate_exit_code']==0 and candidate['events']['completed'] and not any(candidate[k] for k in ['candidate_timed_out','candidate_oom_killed','candidate_output_truncated']) and len(fixture.requests)==4 and len(fixture.commands)==2 and all(x['result']['exit_code']==0 and x['result']['cleanup_confirmed'] for x in fixture.commands) and report['source_verified'] and report['elf_verified'] else 'failed'
 except Exception as error:report['controller_error_type']=type(error).__name__
 finally:
  if native:report['native_cleanup_confirmed']=native.close()
  if workspace:close_workspace(workspace,report)
  fixture.shutdown();fixture.server_close();thread.join(3);report.update(fixture_stopped=not thread.is_alive(),fixture_failure=fixture.failure,requests=len(fixture.requests))
  if not all(report.get(k) for k in ['native_cleanup_confirmed','workspace_cleanup_confirmed','fixture_stopped']):report['status']='inconclusive'
  (output/'requests.json').write_text(json.dumps(fixture.requests,indent=2)+'\n');(output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
 return report
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args();r=run(a.output.resolve());print(json.dumps(r));raise SystemExit(r['status']!='qualified')
