"""Actual pinned Claude Code -> native parent gateway -> empty-auth refusal; no upstream call."""
import argparse,hashlib,json,os,signal,subprocess,tempfile,time
from pathlib import Path
from container_worker import Docker,Workspace
from probe_linux_claude import Frontend,close_workspace,ROOT
from probe_claude_model_policy import object_absent

class CapabilityFrontend(Frontend):
 def candidate_args(self,token):
  self.native_capability=token
  return super().candidate_args(token)
 def common_args(self,environment,mounts):
  environment['ANTHROPIC_API_KEY']=self.native_capability  # Private gateway capability, not vendor auth.
  return super().common_args(environment,mounts)

def run(output):
 output.mkdir(mode=0o700);(output/'driver.py').write_bytes(Path(__file__).read_bytes())
 binary=ROOT/'target/debug/hrns';report=dict(status='inconclusive',external_model_requests=0,binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),driver_reads_vendor_credentials=False)
 artifact=json.loads((ROOT/'eval/evidence/claude-linux-artifact-20261113/artifact.json').read_text());tool=json.loads((ROOT/'eval/evidence/feedback-review-linux-build-20261113/build.json').read_text());plan=json.loads((ROOT/'eval/evidence/coding-catalog-ab-v2-20261113/plan.json').read_text());plan.update(claude=artifact['path'],hrns=tool['binary'])
 assert hashlib.sha256(Path(plan['claude']).read_bytes()).hexdigest()==artifact['sha256']
 assert hashlib.sha256(Path(plan['hrns']).read_bytes()).hexdigest()==tool['binary_sha256']
 (output/'runtimes.json').write_text(json.dumps(dict(claude=artifact,hrns_tool=tool,parent_sha256=report['binary_sha256']),indent=2)+'\n')
 workspace=native=parent=None
 with tempfile.TemporaryDirectory(prefix='hm-auth-',dir='/tmp') as temporary:
  base=Path(temporary);auth=base/'auth';auth.mkdir(mode=0o700);run=base/'parent'
  beta=json.loads((ROOT/'eval/evidence/claude-native-model-policy-20261114/disabled/requests.json').read_text())[0]['headers']['anthropic-beta'][0]
  command=[str(binary),'control','gateway','--auth-dir',str(auth),'--run-dir',str(run),'--model','claude-sonnet-4-6','--effort','high','--request-profile','claude-messages-v1','--anthropic-thinking','disabled','--input-token-bound','200000','--max-output-tokens','4096','--max-requests','3','--max-tokens','700000','--messages-beta',beta,'--messages-browser-access','true','--timeout','20']
  (output/'parent-invocation.json').write_text(json.dumps(command,indent=2)+'\n')
  with (output/'parent.stdout').open('wb') as stdout,(output/'parent.stderr').open('wb') as stderr:
   try:
    parent=subprocess.Popen(command,stdout=stdout,stderr=stderr,start_new_session=True,env=dict(PATH='/usr/bin:/bin',HOME=str(base)))
    deadline=time.monotonic()+10
    while not (run/'http-access.json').exists():
     if parent.poll() is not None or time.monotonic()>deadline:raise RuntimeError('parent gateway not ready')
     time.sleep(.03)
    access=json.loads((run/'http-access.json').read_text());port=int(access['base_url'].split(':')[2].split('/')[0]);assert access['request_profile']=='claude-messages-v1'
    private=output/'private';private.mkdir(mode=0o700);workspace=Workspace(Docker(plan['docker']),plan['helper_image'],private,mib=32,inodes=4096)
    source=output/'seed';source.mkdir();(source/'README.md').write_text('Empty-auth native route control.\n');workspace.seed(source)
    native=CapabilityFrontend(plan,dict(frontend='claude',candidate_memory_mib=1024,candidate_pids=128,allowed_tools=['read'],max_turns=2,model='claude-sonnet-4-6',effort='high',max_output_tokens=4096,thinking='disabled'),workspace,output,time.monotonic()+60,prompt='Read README.md and report it.')
    report['objects']=[('container',n) for n in [native.candidate,native.relay,native.observer.name,workspace.anchor]]+[('network',native.network),('volume',workspace.name)]
    native.start_route(port);report['candidate']=native.run(access['token'])
    text=(output/'candidate.stdout').read_text()+(output/'candidate.stderr').read_text()
    assert 'direct API credentials' in text and 'no fallback' in text
    assert report['candidate']['candidate_exit_code']!=0 and not report['candidate']['events']['completed']
    assert not list(run.rglob('request-*.json')) and not list(run.rglob('wire-request-*.json'))
    assert all(p.name=='lock' for p in auth.iterdir())
    report.update(status='qualified',explicit_native_auth_refusal=True,no_provider_attempt_receipts=True,auth_contains_only_lock=True)
   except Exception as error:report.update(error_type=type(error).__name__,reason=str(error)[:300])
   finally:
    if native:report['native_cleanup_confirmed']=native.close()
    if workspace:close_workspace(workspace,report)
    if parent:
     if parent.poll() is None:os.killpg(parent.pid,signal.SIGTERM)
     try:parent.wait(timeout=10)
     except subprocess.TimeoutExpired:os.killpg(parent.pid,signal.SIGKILL);parent.wait(timeout=5)
     report['parent_exit']=parent.returncode
     try:os.killpg(parent.pid,0);report['parent_group_absent']=False
     except ProcessLookupError:report['parent_group_absent']=True
    report['access_file_removed']=not (run/'http-access.json').exists()
    for file in run.rglob('*.json'):
     if file.name!='http-access.json':
      target=output/'parent-records'/file.relative_to(run);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(file.read_bytes())
  report['absence']=[]
  for kind,name in report.get('objects',[]):
   p=subprocess.run([plan['docker'],kind,'inspect',name],capture_output=True,timeout=10)
   report['absence'].append(dict(kind=kind,name=name,absent=object_absent(p,kind,name)))
 if not (report.get('parent_exit')==0 and report.get('parent_group_absent') and report.get('access_file_removed') and report.get('native_cleanup_confirmed') and report.get('workspace_cleanup_confirmed') and report['absence'] and all(r['absent'] for r in report['absence'])):report['status']='inconclusive'
 (output/'result.json').write_text(json.dumps(report,indent=2)+'\n');return report
if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',required=True,type=Path);args=parser.parse_args();result=run(args.output.resolve());print(json.dumps(result));raise SystemExit(result['status']!='qualified')
