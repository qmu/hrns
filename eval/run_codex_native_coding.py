"""One preregistered portable Codex coding task with common commands and independent grading."""
import argparse,hashlib,io,json,os,signal,subprocess,tarfile,tempfile,time
from pathlib import Path
from baseline_probe import events
from native_messages_command_relay import SplitRelay
import threading
from coding_tasks_v1 import seed
from qualify_coding_tasks_v1 import grade_submission
from run_coding_comparison_v1 import observed_tests
from tested_source import manifest
from container_worker import Docker,Workspace
from probe_linux_claude import close_workspace,ROOT
from probe_codex_common_coding import Frontend
from probe_claude_model_policy import object_absent
from effective_frontend import rendered_bundle,require_registered_bundle

class RegisteredFrontend(Frontend):
 def candidate_args(self,token):
  config,args=super().candidate_args(token)
  bundle=rendered_bundle(config,self.directory,"codex",token)
  require_registered_bundle(self.plan.get("frontend_bundle"),bundle)
  (self.directory/"effective-frontend.json").write_text(json.dumps(bundle,indent=2)+"\n")
  return config,args

def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def verify(plan_path,plan):
 assert plan.get('disable_native_shell') is True, 'common MCP qualification must explicitly disable native shell'
 assert isinstance(plan.get('frontend_bundle'),dict), 'registered rendered frontend bundle required'
 assert all(digest(ROOT/name)==sha for name,sha in plan['sources'].items())
 expected=dict(plan['sources']);expected[str(plan_path.relative_to(ROOT))]=digest(plan_path)
 raw=subprocess.check_output(['git','archive','--format=tar','@{upstream}','--',*expected],cwd=ROOT,timeout=30);assert len(raw)<=64*1024*1024
 with tarfile.open(fileobj=io.BytesIO(raw)) as tree:
  for name,sha in expected.items():
   member=tree.getmember(name);assert member.isfile() and hashlib.sha256(tree.extractfile(member).read()).hexdigest()==sha,name
 assert all(digest(name)==sha for name,sha in plan['runtimes'].items())
 assert plan['kind']=='codex_native_coding_v1' and plan['task'] in ('intervals','ledger') and plan['attempts']==1
 assert plan['reasoning_effort']=='high' and plan['codex_reasoning_summary']=='none'
 assert plan['model']=='claude-sonnet-4-6' and plan['thinking']=='disabled' and plan['effort']=='high'
 assert plan['requests']==8 and plan['max_output']==4096 and plan['input_bound']==200000 and plan['max_tokens']==2000000

def terminal(rows,marker):
 final=[r.get('item',{}).get('text','') for r in rows if r.get('type')=='item.completed' and r.get('item',{}).get('type')=='agent_message']
 return bool(final) and final[-1].strip()==marker and any(r.get('type')=='turn.completed' for r in rows) and not any(r.get('type')=='turn.failed' for r in rows)

def run(path,output):
 plan=json.loads(path.read_text());verify(path,plan);assert output==ROOT/plan['output']
 output.mkdir(mode=0o700);(output/'driver.py').write_bytes(Path(__file__).read_bytes());(output/'plan.json').write_bytes(path.read_bytes())
 report=dict(status='inconclusive',driver_reads_vendor_credentials=False,financial_hard_cap=False);workspace=native=parent=relay=None;relay_thread=None
 with tempfile.TemporaryDirectory(prefix='hm-live-',dir='/tmp') as temporary:
  base=Path(temporary);run_dir=base/'parent'
  command=[plan['parent'],'control','gateway','--auth-dir',str(Path.home()/'.local/share/hrns-control/auth'),'--run-dir',str(run_dir),'--model',plan['model'],'--effort',plan['effort'],'--request-profile','codex-anthropic-text-mcp-v1','--anthropic-thinking',plan['thinking'],'--input-token-bound',str(plan['input_bound']),'--max-output-tokens',str(plan['max_output']),'--max-requests',str(plan['requests']),'--max-tokens',str(plan['max_tokens']),'--timeout',str(plan['timeout'])]
  (output/'parent-invocation.json').write_text(json.dumps(command,indent=2)+'\n')
  with (output/'parent.stdout').open('wb') as stdout,(output/'parent.stderr').open('wb') as stderr:
   try:
    parent=subprocess.Popen(command,stdout=stdout,stderr=stderr,start_new_session=True,env=dict(PATH='/usr/bin:/bin',HOME=str(base)))
    deadline=time.monotonic()+10
    while not (run_dir/'http-access.json').exists():
     if parent.poll() is not None or time.monotonic()>deadline:raise RuntimeError('parent startup')
     time.sleep(.03)
    access=json.loads((run_dir/'http-access.json').read_text());assert access['request_profile']=='codex-anthropic-text-mcp-v1'
    port=int(access['base_url'].split(':')[2].split('/')[0])
    private=output/'private';private.mkdir(mode=0o700);workspace=Workspace(Docker(plan['docker']),plan['helper_image'],private,mib=32,inodes=4096)
    source=output/'seed';source.mkdir();
    for name,text in seed(plan['task']).items():
     file=source/name;file.parent.mkdir(parents=True,exist_ok=True);file.write_text(text)
    workspace.seed(source)
    relay=SplitRelay(port,workspace,output,plan['rust_image'],command_cap=plan['command_cap'],model_timeout=plan['timeout']+5,model_protocol='responses')
    relay_thread=threading.Thread(target=relay.serve_forever,daemon=True);relay_thread.start()
    native=RegisteredFrontend(plan,dict(frontend='codex',candidate_memory_mib=1024,candidate_pids=128),workspace,output,time.monotonic()+plan['wall'],prompt=plan['prompt'])
    report['objects']=[('container',n) for n in [native.candidate,native.relay,native.observer.name,workspace.anchor]]+[('network',native.network),('volume',workspace.name)]
    native.start_route(relay.server_port);report['candidate']=native.run(access['token'])
    rows=events((output/'candidate.stdout').read_bytes());exported=output/'exported';workspace.export(exported,exclude_build_outputs=True)
    report['native_terminal']=terminal(rows,plan['completion_marker'])
    report['final_source']=manifest(exported)
    report['test_counts']=observed_tests(relay.commands,report['final_source'])
    report['grade']=grade_submission(plan['task'],exported,output/'grader',plan['rust_image'],plan['docker'])
    metadata=json.loads(workspace.docker.run(['inspect',native.candidate]))[0]
    report['applied_host_policy']={k:metadata['HostConfig'].get(k) for k in ['Memory','MemorySwap','PidsLimit','NanoCpus','ReadonlyRootfs','SecurityOpt','CapDrop','NetworkMode','Tmpfs']}
    report['sdk_usage']=report['candidate']['events'].get('reported_usage')
   except Exception as error:report.update(error_type=type(error).__name__,reason=str(error)[:300])
   finally:
    if native:report['native_cleanup_confirmed']=native.close()
    if workspace:close_workspace(workspace,report)
    if relay:
     relay.shutdown();relay.server_close();relay_thread.join(3)
     report['relay_stopped']=not relay_thread.is_alive();report['commands']=relay.commands
     for command in relay.commands:
      if command.get('result',{}).get('container'):report.setdefault('objects',[]).append(('container',command['result']['container']))
    grader=output/'grader/receipt.json'
    if grader.exists():report.setdefault('objects',[]).append(('container',json.loads(grader.read_text())['container']))
    if parent:
     if parent.poll() is None:os.killpg(parent.pid,signal.SIGTERM)
     try:parent.wait(timeout=10)
     except subprocess.TimeoutExpired:os.killpg(parent.pid,signal.SIGKILL);parent.wait(timeout=5)
     report['parent_exit']=parent.returncode
     try:os.killpg(parent.pid,0);report['parent_group_absent']=False
     except ProcessLookupError:report['parent_group_absent']=True
    report['access_file_removed']=not (run_dir/'http-access.json').exists()
    for file in run_dir.rglob('*.json'):
     if file.name!='http-access.json':
      target=output/'parent-records'/file.relative_to(run_dir);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(file.read_bytes())
  report['absence']=[]
  for kind,name in report.get('objects',[]):
   p=subprocess.run([plan['docker'],kind,'inspect',name],capture_output=True,timeout=10)
   report['absence'].append(dict(kind=kind,name=name,absent=object_absent(p,kind,name)))
 budget_file=output/'parent-records/inference/budget.json'
 if budget_file.exists():report['budget']=json.loads(budget_file.read_text())
 completions=list((output/'parent-records/inference').glob('completion-*.json'));requests=list((output/'parent-records/inference').glob('request-*.json'))
 relay_file=output/'relay-model.json';relay_rows=json.loads(relay_file.read_text()) if relay_file.exists() else []
 report['relay_parent_request_counts_match']=bool(relay_rows) and len(relay_rows)==len(requests) and all(row['status']==200 for row in relay_rows)
 report['wire_identity_attested']=False  # Parent receipt hashes prepared semantics, not incoming bytes.
 budget=report.get('budget',{});report['known_accounting']=bool(budget and budget.get('estimated') is False and budget.get('halted') is False and budget.get('requests')==len(completions)==len(requests) and 1<=len(requests)<=plan['requests'])
 usage=report.get('sdk_usage') or {};counts=[usage.get(k) for k in ['input_tokens','output_tokens']]
 report['sdk_usage_reconciles']=all(type(n) is int and n>=0 for n in counts) and sum(counts)==budget.get('tokens') if budget else False
 report['conservative_usd_at_frozen_uniform_15_per_million']=budget.get('tokens',0)*15/1000000 if budget and budget.get('estimated') is False else None
 report['runtime_unchanged']=all(digest(name)==sha for name,sha in plan['runtimes'].items())
 clean=report.get('parent_exit')==0 and report.get('parent_group_absent') and report.get('access_file_removed') and report.get('native_cleanup_confirmed') and report.get('workspace_cleanup_confirmed') and report.get('relay_stopped') and report['absence'] and all(r['absent'] for r in report['absence'])
 candidate_safe=not any(report.get('candidate',{}).get(k) for k in ['candidate_timed_out','candidate_oom_killed','candidate_output_truncated'])
 if clean and candidate_safe and report['relay_parent_request_counts_match'] and report['sdk_usage_reconciles'] and report['known_accounting'] and report['runtime_unchanged'] and report.get('candidate',{}).get('candidate_exit_code')==0 and report.get('grade',{}).get('accepted') and report.get('native_terminal') and any(n>=2 for n in report.get('test_counts',[])):report['status']='accepted'
 elif clean and report['known_accounting']:report['status']='rejected'
 (output/'result.json').write_text(json.dumps(report,indent=2)+'\n');return report
if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--plan',required=True,type=Path);parser.add_argument('--output',type=Path);parser.add_argument('--check-only',action='store_true');args=parser.parse_args()
 if args.check_only:
  verify(args.plan.resolve(),json.loads(args.plan.read_text()));print('pushed registration and runtimes match');raise SystemExit(0)
 if args.output is None:parser.error('--output required')
 result=run(args.plan.resolve(),args.output.resolve());print(json.dumps({k:result.get(k) for k in ['status','known_accounting','sdk_usage_reconciles','native_terminal','grade','test_counts','budget','absence']}));raise SystemExit(result['status']!='accepted')
