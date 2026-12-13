"""Offline native Claude Code split routing with real compile/tests and independent grading."""
import argparse,difflib,hashlib,json,subprocess,threading,time
from pathlib import Path
from http.server import BaseHTTPRequestHandler
from container_worker import Docker,Workspace
from probe_linux_claude import Frontend,close_workspace,ROOT
from probe_claude_common_coding import Fixture,receipt,bounds
from probe_claude_common_commands import MARKER
from probe_claude_model_policy import object_absent
from native_messages_command_relay import SplitRelay
from probe_missing_harnesses import claude_stream
from run_coding_comparison_v1 import Script,observed_tests
from coding_tasks_v1 import seed
from qualify_coding_tasks_v1 import grade_submission
from tested_source import manifest
MODEL='claude-sonnet-4-6'
class ModelHandler(BaseHTTPRequestHandler):
 def log_message(self,*_):pass
 def do_POST(self):
  length=self.headers.get('Content-Length','')
  if not length.isdigit() or not 0<int(length)<=1048576:self.send_error(400);return
  raw=self.rfile.read(int(length))
  try:body=json.loads(raw)
  except (ValueError,UnicodeError):self.send_error(400);return
  status,data=self.server.reply(self.path,body)
  with self.server.wire_lock:
   index=len(self.server.wire_rows)+1
   (self.server.output/f'upstream-wire-{index}.json').write_bytes(raw)
   self.server.wire_rows.append(dict(body_sha256=hashlib.sha256(raw).hexdigest(),response_sha256=hashlib.sha256(data).hexdigest(),status=status))
  self.send_response(status);self.send_header('Content-Type','text/event-stream' if status==200 else 'application/json');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
class NativeModel(Fixture):
 def __init__(self,task,negative,output):
  super().__init__(task,negative);self.task_name=task;self.script=Script('hrns',task,MODEL);self.output=output;self.wire_rows=[];self.wire_lock=threading.Lock();self.RequestHandlerClass=ModelHandler
  if task=='build_graph':
   from build_graph_script import BuildGraphScript
   self.script=BuildGraphScript()
 def reply(self,path,body):
  with self.lock:
   self.requests.append(dict(path=path,body=body));index=len(self.requests)
   if self.path_invalid(path,body,index):return self.refuse('native_policy_or_cap')
   names={t.get('name') for t in body.get('tools',[])}
   if not {'mcp__hrns_eval__read','mcp__hrns_eval__write','mcp__hrns_eval__exec'}<=names or {'Read','Write','Bash'}&names:return self.refuse('catalog')
   if self.task_name=='frame-repair':
    from frame_task_v1.wire import blocks,claude_stream as frame_stream
    try:contents=blocks(index,body,'claude',self.command_relay.commands)
    except (ValueError,KeyError,TypeError):return self.refuse('frame_tool_receipts')
    for block in contents:
     if block['type']=='tool_use':block['name']='mcp__hrns_eval__'+block['name']
     elif index==4:block['text']=MARKER
    return 200,frame_stream(MODEL,contents,cached=getattr(self,'cached_usage',False))
   if index>1:
    parts=body['messages'][-1].get('content',[]);returned=[p for p in parts if isinstance(p,dict) and p.get('type')=='tool_result' and p.get('tool_use_id')==f'split{index-1}']
    if len(returned)!=1 or not receipt(returned[0],index-1):return self.refuse('actual_tool_receipt')
   if index==4:block=dict(type='text',text=MARKER)
   else:
    call=self.script.complete({})['output'][0];arguments=json.loads(call['arguments'])
    if index==2 and self.negative:arguments['content']='pub fn run(_: &str)->String { String::new() }\n#[test] fn empty(){assert_eq!(run(""),"");}\n#[test] fn blank(){assert_eq!(run("\\n"),"");}\n'
    block=dict(type='tool_use',id=f'split{index}',name='mcp__hrns_eval__'+call['name'],input=arguments)
   raw=claude_stream(MODEL,block)
   if getattr(self,'explicit_cache_usage',False):
    raw=raw.replace(b'"input_tokens": 20, "output_tokens": 0',b'"input_tokens": 20, "output_tokens": 0, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0')
   return 200,raw
 def path_invalid(self,path,body,index):
  return path.split('?',1)[0]!='/v1/messages' or body.get('model')!=MODEL or body.get('stream') is not True or body.get('max_tokens')!=4096 or body.get('output_config',{}).get('effort')!='high' or body.get('thinking',{}).get('type')!=getattr(self,'thinking','adaptive') or index>4

def cell(output,task,negative,plan,*,parent_factory=None,task_family="v1",frontend_factory=None):
 if task_family=="v1" and task in ('intervals','ledger'):task_seed,submission_grader=seed,grade_submission
 elif task_family=="v2" and task=='build_graph':
  from coding_tasks_v2 import seed as task_seed
  from qualify_coding_tasks_v2 import grade_submission as submission_grader
 elif task_family=='frame-v1' and task=='frame-repair' and not negative:
  from frame_task_v1.oracle import seed as frame_seed
  from frame_task_v1.qualify import grade_submission as submission_grader
  task_seed=lambda name:frame_seed()
 else:raise ValueError('explicit qualified Claude task family required')
 output.mkdir();model=NativeModel(task,negative,output);relay=None;threads=[];started_servers=[];native=workspace=None
 parent=None
 report=dict(status='inconclusive',task=task,control='faulty_self_consistent_tests' if negative else 'reference',external_model_requests=0,task_family=task_family)
 try:
  source=output/'seed';source.mkdir()
  for name,text in task_seed(task).items():p=source/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text)
  private=output/'private';private.mkdir(mode=0o700);workspace=Workspace(Docker(plan['docker']),plan['helper_image'],private,mib=32,inodes=4096);workspace.seed(source)
  parent=parent_factory(model,output) if parent_factory else None
  relay=SplitRelay(parent.port if parent else model.server_port,workspace,output,plan['rust_image'],command_cap=1)
  model.command_relay=relay
  for server in [model,relay]:
   thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();threads.append(thread);started_servers.append(server)
  native=(frontend_factory or Frontend)(plan,dict(frontend='claude',candidate_memory_mib=1024,candidate_pids=128,allowed_tools=['read','write','exec'],max_turns=4,model=MODEL,effort='high',thinking='disabled' if parent else 'adaptive',max_output_tokens=4096),workspace,output,time.monotonic()+90,prompt='Read README.md, implement the documented API and run cargo test --offline using configured MCP tools.')
  report['objects']=[('container',n) for n in [native.candidate,native.relay,native.observer.name,workspace.anchor]]+[('network',native.network),('volume',workspace.name)]
  native.start_route(relay.server_port);report['candidate']=native.run('synthetic-local-only')
  host=json.loads(workspace.docker.run(['inspect',native.candidate]))[0]['HostConfig'];volume=json.loads(workspace.docker.run(['volume','inspect',workspace.name]))[0]['Options']
  (output/'applied-policy.json').write_text(json.dumps(dict(host={k:host.get(k) for k in ['Memory','MemorySwap','PidsLimit','NanoCpus','ReadonlyRootfs']},volume=volume),indent=2)+'\n')
  report['resource_bounds']=bounds(host,volume)
  exported=output/'exported';workspace.export(exported,exclude_build_outputs=True);final=manifest(exported);report['final_source']=final
  report['observed_positive_final_source_tests']=observed_tests(relay.commands,final)
  report['grade']=submission_grader(task,exported,output/'grader',plan['rust_image'],plan['docker'])
  wire_equal=len(model.wire_rows)==len(relay.model_rows)==4 and all(a['body_sha256']==b['body_sha256'] and a['response_sha256']==b['response_sha256'] for a,b in zip(model.wire_rows,relay.model_rows))
  report['wire_hashes_match']=wire_equal
  report['task_accepted']=bool(report['grade']['accepted'] and report['observed_positive_final_source_tests']==([5] if task_family=='frame-v1' else [2]) and report['candidate']['events']['completed'])
  operational=report['candidate']['candidate_exit_code']==0 and report['candidate']['events']['completed'] and not any(report['candidate'][k] for k in ['candidate_timed_out','candidate_output_truncated','candidate_oom_killed']) and report['resource_bounds'] and wire_equal and len(relay.commands)==1 and report['observed_positive_final_source_tests']==([5] if task_family=='frame-v1' else [2])
  if operational and report['grade']['accepted']==(not negative):report['status']='qualified'
  patch=[]
  for name in sorted(set(task_seed(task))|set(final)):
   before=(source/name).read_text().splitlines(True) if (source/name).exists() else [];after=(exported/name).read_text().splitlines(True) if (exported/name).exists() else []
   patch.extend(difflib.unified_diff(before,after,fromfile='a/'+name,tofile='b/'+name))
  (output/'submission.patch').write_text(''.join(patch))
 except Exception as error:report.update(error_type=type(error).__name__,reason=str(error)[:300])
 finally:
  if native:report['native_cleanup_confirmed']=native.close()
  if workspace:close_workspace(workspace,report)
  if parent:report['native_parent']=parent.close()
  for server in [relay,model]:
   if server:
    if server in started_servers:server.shutdown()
    server.server_close()
  for thread in threads:thread.join(3)
  report['threads_stopped']=all(not t.is_alive() for t in threads)
  (output/'model-requests.json').write_text(json.dumps(model.requests,indent=2)+'\n');(output/'model-wire-hashes.json').write_text(json.dumps(model.wire_rows,indent=2)+'\n')
  if relay:
   report['commands']=relay.commands
   for command in relay.commands:
    name=command.get('result',{}).get('container')
    if name:report.setdefault('objects',[]).append(('container',name))
  grader=output/'grader/receipt.json'
  if grader.exists():report.setdefault('objects',[]).append(('container',json.loads(grader.read_text())['container']))
  report['absence']=[]
  for kind,name in report.get('objects',[]):
   result=__import__('subprocess').run([plan['docker'],kind,'inspect',name],capture_output=True,timeout=10)
   report['absence'].append(dict(kind=kind,name=name,absent=object_absent(result,kind,name)))
  if not (report.get('native_cleanup_confirmed') and report.get('workspace_cleanup_confirmed') and report['threads_stopped'] and report['absence'] and all(r['absent'] for r in report['absence'])):report['status']='inconclusive'
  (output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
 return report
if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',required=True,type=Path);args=parser.parse_args();output=args.output.resolve();output.mkdir(mode=0o700);(output/'driver.py').write_bytes(Path(__file__).read_bytes()); (output/'relay.py').write_bytes((ROOT/'eval/native_messages_command_relay.py').read_bytes())
 plan=json.loads((ROOT/'eval/evidence/coding-catalog-ab-v2-20261113/plan.json').read_text());artifact=json.loads((ROOT/'eval/evidence/claude-linux-artifact-20261113/artifact.json').read_text());tool=json.loads((ROOT/'eval/evidence/feedback-review-linux-build-20261113/build.json').read_text());plan.update(claude=artifact['path'],hrns=tool['binary'])
 for name,expected in [(plan['claude'],artifact['sha256']),(plan['hrns'],tool['binary_sha256'])]:assert hashlib.sha256(Path(name).read_bytes()).hexdigest()==expected
 (output/'runtime.json').write_text(json.dumps(dict(claude=artifact,hrns=tool,helper_image=plan['helper_image'],rust_image=plan['rust_image']),indent=2)+'\n')
 rows=[]
 for task,negative in [('intervals',False),('ledger',False),('intervals',True)]:
  row=cell(output/(task+('-faulty' if negative else '-reference')),task,negative,plan);rows.append(row);print(task,negative,row['status'],flush=True)
  (output/'result.json').write_text(json.dumps(dict(rows=rows,external_model_requests=0),indent=2)+'\n')
 raise SystemExit(any(r['status']!='qualified' for r in rows))
