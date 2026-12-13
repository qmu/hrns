"""One preregistered Claude Code native Messages read/write/read qualification."""
import argparse,hashlib,io,json,os,signal,subprocess,tarfile,tempfile,time
from pathlib import Path
from baseline_probe import events
from container_worker import Docker,Workspace
from probe_linux_claude import close_workspace,ROOT
from probe_native_messages_auth import CapabilityFrontend
from probe_claude_model_policy import object_absent

class LiveFrontend(CapabilityFrontend):
 def candidate_args(self,token):
  result=super().candidate_args(token)
  path=self.directory/'requested-model-policy.json';record=json.loads(path.read_text());record['external_inference']='parent-owned native Anthropic route';path.write_text(json.dumps(record,indent=2)+'\n')
  return result
 def run(self,token,**options):
  result=super().run(token,**options)
  result['events']['legacy_fixture_marker_completed']=result['events'].pop('completed')
  return result

def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def verify(plan_path,plan):
 assert all(digest(ROOT/name)==sha for name,sha in plan['sources'].items())
 expected=dict(plan['sources']);expected[str(plan_path.relative_to(ROOT))]=digest(plan_path)
 raw=subprocess.check_output(['git','archive','--format=tar','@{upstream}','--',*expected],cwd=ROOT,timeout=30);assert len(raw)<=64*1024*1024
 with tarfile.open(fileobj=io.BytesIO(raw)) as tree:
  for name,sha in expected.items():
   member=tree.getmember(name);assert member.isfile() and hashlib.sha256(tree.extractfile(member).read()).hexdigest()==sha,name
 assert all(digest(name)==sha for name,sha in plan['runtimes'].items())
 assert plan['model']=='claude-sonnet-4-6' and plan['thinking']=='adaptive' and plan['effort']=='high'
 assert plan['requests']==5 and plan['max_output']==4096 and plan['input_bound']==200000 and plan['max_tokens']==1000000

def grade(rows,exported,plan):
 final=[r for r in rows if r.get('type')=='result'];calls=[];receipts={}
 for row in rows:
  content=row.get('message',{}).get('content',[])
  if not isinstance(content,list):continue
  for block in content:
   if block.get('type')=='tool_use':calls.append(block)
   if block.get('type')=='tool_result':receipts[block['tool_use_id']]=block
 def valid(call,marker):
  receipt=receipts.get(call['id'],{});return not receipt.get('is_error') and marker in json.dumps(receipt.get('content',''))
 read_source=[c for c in calls if c['name']=='mcp__hrns_eval__read' and c['input'].get('path')=='SOURCE.txt']
 writes=[c for c in calls if c['name']=='mcp__hrns_eval__write' and c['input'].get('path')=='RESULT.txt']
 reads=[c for c in calls if c['name']=='mcp__hrns_eval__read' and c['input'].get('path')=='RESULT.txt']
 file_ok=all((exported/name).is_file() and (exported/name).read_bytes()==plan['seed'].encode() for name in ['SOURCE.txt','RESULT.txt'])
 indices={c['id']:i for i,c in enumerate(calls)}
 ordered=bool(read_source and writes and reads and indices[read_source[0]['id']]<indices[writes[0]['id']]<indices[reads[-1]['id']])
 allowed=all((c['name']=='mcp__hrns_eval__read' and c['input'].get('path') in ['SOURCE.txt','RESULT.txt']) or (c['name']=='mcp__hrns_eval__write' and c['input'].get('path')=='RESULT.txt') for c in calls)
 terminal=len(final)==1 and final[0].get('is_error') is False and final[0].get('result','').strip()==plan['completion_marker']
 observed=bool(any(valid(c,plan['source_marker']) for c in read_source) and any(valid(c,'RESULT.txt') for c in writes) and any(valid(c,plan['source_marker']) for c in reads))
 return dict(accepted=file_ok and ordered and allowed and terminal and observed,artifact_exact=file_ok,tool_order=ordered,only_task_tools=allowed,terminal_marker=terminal,actual_tool_receipts=observed,tool_calls=[dict(name=c['name'],path=c['input'].get('path')) for c in calls],signature_blocks=sum(bool(b.get('signature')) for r in rows for b in (r.get('message',{}).get('content') or []) if isinstance(b,dict) and b.get('type')=='thinking'))

def run(path,output):
 plan=json.loads(path.read_text());verify(path,plan);assert output==ROOT/plan['output']
 output.mkdir(mode=0o700);(output/'driver.py').write_bytes(Path(__file__).read_bytes());(output/'plan.json').write_bytes(path.read_bytes())
 report=dict(status='inconclusive',driver_reads_vendor_credentials=False,financial_hard_cap=False);workspace=native=parent=None
 with tempfile.TemporaryDirectory(prefix='hm-live-',dir='/tmp') as temporary:
  base=Path(temporary);run_dir=base/'parent'
  command=[plan['parent'],'control','gateway','--auth-dir',str(Path.home()/'.local/share/hrns-control/auth'),'--run-dir',str(run_dir),'--model',plan['model'],'--effort',plan['effort'],'--request-profile','claude-messages-v1','--anthropic-thinking',plan['thinking'],'--input-token-bound',str(plan['input_bound']),'--max-output-tokens',str(plan['max_output']),'--max-requests',str(plan['requests']),'--max-tokens',str(plan['max_tokens']),'--messages-beta',plan['beta'],'--messages-browser-access','true','--timeout',str(plan['timeout'])]
  (output/'parent-invocation.json').write_text(json.dumps(command,indent=2)+'\n')
  with (output/'parent.stdout').open('wb') as stdout,(output/'parent.stderr').open('wb') as stderr:
   try:
    parent=subprocess.Popen(command,stdout=stdout,stderr=stderr,start_new_session=True,env=dict(PATH='/usr/bin:/bin',HOME=str(base)))
    deadline=time.monotonic()+10
    while not (run_dir/'http-access.json').exists():
     if parent.poll() is not None or time.monotonic()>deadline:raise RuntimeError('parent startup')
     time.sleep(.03)
    access=json.loads((run_dir/'http-access.json').read_text());assert access['request_profile']=='claude-messages-v1'
    port=int(access['base_url'].split(':')[2].split('/')[0])
    private=output/'private';private.mkdir(mode=0o700);workspace=Workspace(Docker(plan['docker']),plan['helper_image'],private,mib=32,inodes=4096)
    source=output/'seed';source.mkdir();(source/'SOURCE.txt').write_text(plan['seed']);workspace.seed(source)
    native=LiveFrontend(plan,dict(frontend='claude',candidate_memory_mib=1024,candidate_pids=128,allowed_tools=['read','write'],max_turns=4,model=plan['model'],effort=plan['effort'],max_output_tokens=plan['max_output'],thinking=plan['thinking']),workspace,output,time.monotonic()+plan['wall'],prompt=plan['prompt'])
    report['objects']=[('container',n) for n in [native.candidate,native.relay,native.observer.name,workspace.anchor]]+[('network',native.network),('volume',workspace.name)]
    native.start_route(port);report['candidate']=native.run(access['token'])
    rows=events((output/'candidate.stdout').read_bytes());exported=output/'exported';workspace.export(exported,exclude_build_outputs=True)
    report['grade']=grade(rows,exported,plan)
    finals=[r for r in rows if r.get('type')=='result']
    report['sdk_usage']=finals[-1].get('usage') if finals else None
    report['sdk_reported_cost_usd']=finals[-1].get('total_cost_usd') if finals else None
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
 completions=list((output/'parent-records/inference').glob('completion-*.json'));requests=list((output/'parent-records/inference').glob('request-*.json'));wires=list((output/'parent-records/inference').glob('wire-request-*.json'))
 budget=report.get('budget',{});report['known_accounting']=bool(budget and budget.get('estimated') is False and budget.get('halted') is False and budget.get('requests')==len(completions)==len(requests)==len(wires) and 1<=len(requests)<=plan['requests'])
 usage=report.get('sdk_usage') or {};counts=[usage.get(k) for k in ['input_tokens','output_tokens','cache_creation_input_tokens','cache_read_input_tokens']]
 report['sdk_usage_reconciles']=all(type(n) is int and n>=0 for n in counts) and sum(counts)==budget.get('tokens') if budget else False
 report['conservative_usd_at_frozen_uniform_15_per_million']=budget.get('tokens',0)*15/1000000 if budget and budget.get('estimated') is False else None
 report['runtime_unchanged']=all(digest(name)==sha for name,sha in plan['runtimes'].items())
 clean=report.get('parent_exit')==0 and report.get('parent_group_absent') and report.get('access_file_removed') and report.get('native_cleanup_confirmed') and report.get('workspace_cleanup_confirmed') and report['absence'] and all(r['absent'] for r in report['absence'])
 candidate_safe=not any(report.get('candidate',{}).get(k) for k in ['candidate_timed_out','candidate_oom_killed','candidate_output_truncated'])
 if clean and candidate_safe and report['sdk_usage_reconciles'] and report['known_accounting'] and report['runtime_unchanged'] and report.get('candidate',{}).get('candidate_exit_code')==0 and report.get('grade',{}).get('accepted'):report['status']='accepted'
 elif clean and report['known_accounting']:report['status']='rejected'
 (output/'result.json').write_text(json.dumps(report,indent=2)+'\n');return report
if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--plan',required=True,type=Path);parser.add_argument('--output',required=True,type=Path);args=parser.parse_args();result=run(args.plan.resolve(),args.output.resolve());print(json.dumps(result));raise SystemExit(result['status']!='accepted')
