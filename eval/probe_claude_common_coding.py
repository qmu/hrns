"""Three synthetic Linux coding controls: two references and one faulty artifact.
No real model calls; frozen task/oracle/quality gates are reused unchanged.
"""
import argparse,hashlib,json,threading,time,difflib
from pathlib import Path
from container_worker import Docker,Workspace
from probe_linux_claude import Frontend,LinuxFixture,close_workspace,ROOT
from probe_missing_harnesses import claude_stream
from probe_claude_common_commands import MODEL,MARKER
from probe_codex_common_coding import receipt_valid
from run_coding_comparison_v1 import Script,observed_tests
from coding_tasks_v1 import seed
from qualify_coding_tasks_v1 import grade_submission
from tested_source import manifest

def receipt(content,step):
 if not isinstance(content,dict) or content.get('is_error'):return False
 parts=content.get('content')
 if isinstance(parts,str):parts=[dict(type='text',text=parts)]
 if not isinstance(parts,list) or any(not isinstance(p,dict) or p.get('type')!='text' or not isinstance(p.get('text'),str) for p in parts):return False
 return receipt_valid([dict(type='input_text',text=p['text']) for p in parts],step)
class Fixture(LinuxFixture):
 def __init__(self,name,negative):
  super().__init__();self.script=Script('hrns',name,MODEL);self.negative=negative;self.bind_tested_source=True;self.command_cap=1
 def reply(self,path,body):
  if path=='/exec':return super().reply(path,body)
  with self.lock:
   self.requests.append(dict(path=path,body=body));i=len(self.requests)
   if path.split('?',1)[0]!='/v1/messages' or body.get('model')!=MODEL or not body.get('stream') or i>4:return self.refuse('protocol_or_cap')
   names={t.get('name') for t in body.get('tools',[])}
   if not {'mcp__hrns_eval__read','mcp__hrns_eval__write','mcp__hrns_eval__exec'}<=names or {'Read','Write','Bash'}&names:return self.refuse('catalog')
   if i>1:
    parts=body.get('messages',[])[-1].get('content',[])
    results=[x for x in parts if isinstance(x,dict) and x.get('type')=='tool_result' and x.get('tool_use_id')==f'coding{i-1}'] if isinstance(parts,list) else []
    if len(results)!=1 or not receipt(results[0],i-1):return self.refuse('tool_receipt')
   if i==4:block=dict(type='text',text=MARKER)
   else:
    call=self.script.complete({})['output'][0];tool=call['name'];args=json.loads(call['arguments'])
    if i==2 and self.negative:args['content']='pub fn run(_: &str)->String { String::new() }\n#[test] fn empty(){assert_eq!(run(""),"");}\n#[test] fn blank(){assert_eq!(run("\\n"),"");}\n'
    block=dict(type='tool_use',id=f'coding{i}',name='mcp__hrns_eval__'+tool,input=args)
   return 200,claude_stream(MODEL,block)
def bounds(host,volume):
 return (host.get('Memory')==1073741824 and host.get('MemorySwap')==1073741824 and host.get('PidsLimit')==128 and host.get('NanoCpus')==1000000000 and host.get('ReadonlyRootfs') is True and volume.get('type')=='tmpfs' and all(x in volume.get('o','').split(',') for x in ['size=32m','nr_inodes=4096']))
def run_one(output,name,negative=False):
 output.mkdir(mode=0o700);artifact=json.loads((ROOT/'eval/evidence/claude-linux-artifact-20261113/artifact.json').read_text());tool=json.loads((ROOT/'eval/evidence/feedback-review-linux-build-20261113/build.json').read_text());plan=json.loads((ROOT/'eval/evidence/coding-catalog-ab-v2-20261113/plan.json').read_text());plan.update(claude=artifact['path'],hrns=tool['binary'])
 assert hashlib.sha256(Path(plan['claude']).read_bytes()).hexdigest()==artifact['sha256'] and hashlib.sha256(Path(plan['hrns']).read_bytes()).hexdigest()==tool['binary_sha256']
 fixture=Fixture(name,negative);thread=threading.Thread(target=fixture.serve_forever,daemon=True);thread.start();workspace=native=None
 report=dict(status='inconclusive',task=name,control='faulty_self_consistent_tests' if negative else 'reference',expected_independent_acceptance=not negative,external_model_requests=0,tool_source_commit=tool['source_commit'],claude_sha256=artifact['sha256'])
 try:
  source=output/'seed';source.mkdir()
  for n,text in seed(name).items():
   p=source/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text)
  private=output/'private';private.mkdir(mode=0o700);workspace=Workspace(Docker(plan['docker']),plan['helper_image'],private,mib=32,inodes=4096);workspace.seed(source)
  report['workspace_identity']=dict(volume=workspace.name,lease_container=workspace.anchor)
  fixture.backend=workspace;fixture.records=output;fixture.command_image=plan['rust_image']
  native=Frontend(plan,dict(frontend='claude',candidate_memory_mib=1024,candidate_pids=128,allowed_tools=['read','write','exec']),workspace,output,time.monotonic()+90,prompt='Read README.md, implement the documented API and run cargo test --offline using configured MCP tools.')
  report['native_objects']=dict(candidate=native.candidate,relay=native.relay,network=native.network,observer=native.observer.name)
  native.start_route(fixture.server_port);candidate=native.run('synthetic-local-only');report['candidate']=candidate
  info=json.loads(workspace.docker.run(['inspect',native.candidate]))[0];v=json.loads(workspace.docker.run(['volume','inspect',workspace.name]))[0]
  host={k:info['HostConfig'].get(k) for k in ['Memory','MemorySwap','PidsLimit','NanoCpus','ReadonlyRootfs','SecurityOpt','CapDrop','NetworkMode','Tmpfs']}
  (output/'applied-resource-policy.json').write_text(json.dumps(dict(candidate_host_config=host,workspace_options=v['Options'],helper_image=plan['helper_image'],command_image=plan['rust_image']),indent=2)+'\n');report['applied_resource_bounds_match']=bounds(host,v['Options'])
  exported=output/'exported';workspace.export(exported,exclude_build_outputs=True);final=manifest(exported);report['final_source']=final;tests=observed_tests(fixture.commands,final);report['observed_positive_final_source_tests']=tests
  report['grade']=grade_submission(name,exported,output/'grader',plan['rust_image'],plan['docker'])
  report['task_accepted']=bool(report['grade']['accepted'] and tests and candidate['events']['completed'])
  operational=candidate['candidate_exit_code']==0 and candidate['events']['completed'] and not any(candidate[k] for k in ['candidate_timed_out','candidate_oom_killed','candidate_output_truncated']) and len(fixture.requests)==4 and len(fixture.commands)==1 and tests==[2] and report['applied_resource_bounds_match']
  report['status']='qualified' if operational and report['grade']['accepted']==(not negative) else 'failed'
  patches=[]
  for n in sorted(set(seed(name))|set(final)):
   a=(source/n).read_text().splitlines(keepends=True) if (source/n).exists() else [];b=(exported/n).read_text().splitlines(keepends=True) if (exported/n).exists() else []
   patches.extend(difflib.unified_diff(a,b,fromfile='a/'+n,tofile='b/'+n))
  (output/'submission.diff').write_text(''.join(patches))
 except Exception as error:report['controller_error_type']=type(error).__name__
 finally:
  if native:report['native_cleanup_confirmed']=native.close()
  if workspace:close_workspace(workspace,report)
  fixture.shutdown();fixture.server_close();thread.join(3);report.update(fixture_stopped=not thread.is_alive(),fixture_failure=fixture.failure,requests=len(fixture.requests),commands=fixture.commands)
  if not all(report.get(k) for k in ['native_cleanup_confirmed','workspace_cleanup_confirmed','fixture_stopped']):report['status']='inconclusive'
  (output/'requests.json').write_text(json.dumps(fixture.requests,indent=2)+'\n');(output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
 return report
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',required=True,type=Path);a=p.parse_args();a.output.mkdir(mode=0o700);(a.output/'driver.py').write_bytes(Path(__file__).read_bytes());rows=[]
 for name,negative in [('intervals',False),('ledger',False),('intervals',True)]:
  r=run_one(a.output/(name+('-faulty' if negative else '-reference')),name,negative);rows.append(r);(a.output/'result.json').write_text(json.dumps(dict(rows=rows,external_model_requests=0),indent=2)+'\n');print(name,negative,r['status'],r.get('observed_positive_final_source_tests'),flush=True)
 raise SystemExit(any(r['status']!='qualified' for r in rows))
