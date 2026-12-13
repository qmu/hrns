import argparse,hashlib,json,os,subprocess,tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[2]
parser=argparse.ArgumentParser(description="Offline review diagnostics; reproduced defects are not acceptance gates.")
parser.add_argument('--binary',type=Path,required=True)
parser.add_argument('--output',type=Path,required=True)
args=parser.parse_args()
if args.output.exists():parser.error('new report path required')
binary=args.binary.resolve(strict=True);observations=[]
def call(name,args,identity):return dict(role='assistant',tool_calls=[dict(id=identity,type='function',function=dict(name=name,arguments=json.dumps(args)))])
def finish(status):return call('finish',dict(status=status,reason_code='bounded_handoff',summary='Work remains; handing off honestly.',handoff='Continue the pending implementation.',changed_paths=[]),'f')
with tempfile.TemporaryDirectory(prefix='hrns-review-') as temporary:
 d=Path(temporary);w=d/'workspace';w.mkdir()
 task=dict(version=1,id='review',invocation_id='one',objective='Complete the documented implementation.',memory=['Parent-selected invariant: preserve the existing API.'],capabilities=dict(write=False,exec=False),limits=dict(max_requests=4))
 (d/'task.json').write_text(json.dumps(task))
 for name,messages in [('partial_without_plan',[finish('partial')]),('partial_with_pending_plan',[call('plan',dict(items=[dict(id='remaining',description='Remaining implementation',status='in_progress')]),'p'),finish('partial'),finish('partial'),finish('partial')])]:
  (d/'fixture.json').write_text(json.dumps(messages))
  p=subprocess.run([str(binary),'--root',str(w),'--task',str(d/'task.json'),'--fixture',str(d/'fixture.json'),'-p'],capture_output=True,text=True,timeout=10,env={k:v for k,v in os.environ.items() if not k.startswith('HRNS_')})
  observations.append(dict(probe=name,exit_code=p.returncode,result=json.loads(p.stdout),stderr=p.stderr))
 plugin='''
local agent=hrns.agent
function hrns.agent(state,allowed,turns)
  local prompt=assert(state.task_prompt,'missing original task anchor')
  for i=1,8 do table.insert(state.messages,{role='assistant',content=string.rep('x',900)}) end
  table.insert(state.messages,{role='user',content='Use finish to return the structured outcome.'})
  table.insert(state.messages,{role='assistant',content='Pending.'})
  hrns.compact(state)
  local original=false
  for _,message in ipairs(state.messages) do
    if message.content==prompt then original=true end
  end
  assert(original,'original task lost after compaction')
  return agent(state,allowed,turns)
end
'''
 (d/'probe.lua').write_text(plugin);(d/'config.json').write_text(json.dumps(dict(context_bytes=4096,tool_output_bytes=512)))
 (d/'fixture.json').write_text(json.dumps([dict(role='assistant',content='Earlier activity summarized.'),finish('partial')]))
 p=subprocess.run([str(binary),'--root',str(w),'--task',str(d/'task.json'),'--fixture',str(d/'fixture.json'),'--config',str(d/'config.json'),'--plugin',str(d/'probe.lua'),'-p'],capture_output=True,text=True,timeout=10,env={k:v for k,v in os.environ.items() if not k.startswith('HRNS_')})
 observations.append(dict(probe='compaction_retains_exact_task_after_later_user_feedback',exit_code=p.returncode,result=json.loads(p.stdout),stderr=p.stderr,synthetic_plugin=plugin,scope='Diagnostic uses reachable message shapes and actual compactor with a synthetic summary. Not live-model frequency or proof of semantic loss in every summary. Successful assertion means exact original task/memory was retained.'))
result=dict(kind='architecture_review_offline_diagnosis',date='2026-10-22',real_model_requests=0,binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),build='caller-supplied binary; see binary digest and recorded build command',probe_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),source_sha256={f:hashlib.sha256((root/f).read_bytes()).hexdigest() for f in ['lua/core.lua','lua/workflow.lua','lua/compaction.lua','lua/tools.lua','src/runtime.rs','src/task.rs']},observations=observations)
args.output.write_text(json.dumps(result,indent=2)+'\n')
for o in observations:print(json.dumps(dict(probe=o['probe'],exit_code=o['exit_code'],status=o['result']['status'],requests=o['result']['usage']['requests'],reason_code=o['result']['reason_code'],summary=o['result']['summary'])))
