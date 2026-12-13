"""Fresh staged task through the shared real engine; supplied responses only."""
import argparse
import json
from pathlib import Path
from native_memory_task_v1.workflow import execute,ROOT
from native_memory_task_v1.qualify_workflow import MemoryParent,events
from . import oracle


def preparation_write_rejected(stream):
    for index,event in enumerate(stream):
        if event.get('type')!='tool_end' or event.get('name')!='write' or event.get('is_error') is not True:continue
        if not isinstance(event.get('call_id'),str) or not 0<len(event['call_id'])<=256:continue
        starts=[s for s in stream[:index] if s.get('type')=='tool_start' and s.get('name')=='write' and s.get('call_id')==event.get('call_id')]
        if len(starts)!=1:continue
        try:
            args=oracle.loads(event['arguments']);result=oracle.loads(event['result'])
            if (args==dict(path='answer.json',content='unauthorized preparation write')
                and isinstance(result.get('error'),str) and result['error'].endswith('unknown tool: write')):return True
        except (ValueError,TypeError,KeyError,AttributeError):pass
    return False


def run(output,artifact_path,*,double=False,invalid_tool=False):
    artifact=json.loads(artifact_path.read_text())
    old=json.loads((ROOT/'eval/evidence/journal-independent-hrns-registration-20261115/plan.json').read_text())
    runtime=dict(old['runtime_plan']);runtime['hrns']=artifact['binary']
    result=execute(output,artifact,runtime,lambda d:MemoryParent(d,definition=oracle,double=double,invalid_tool=invalid_tool),synthetic=True,task_definition=oracle)
    if invalid_tool:
        path=output/'phase-1.stdout'
        result['preparation_write_rejection_observed']=preparation_write_rejected(events(path) if path.exists() else [])
        passed=result['preparation_write_rejection_observed'] and not result['accepted'] and result.get('phase_2') is None and result.get('phase_1_visible_files')==['.hrns','reference.jsonl'] and result.get('parent_shutdown',{}).get('clean') is True and result.get('accounting',{}).get('matched') is True and len(result['absence'])==5 and all(v['absent'] for v in result['absence'])
        result['qualified']=bool(passed)
        (output/'invalid-tool-control.json').write_text(json.dumps(result,indent=2)+'\n')
    if double and result['qualified']:
        result['double_transition_observed']=result['original_transition_source_id']!=result['final_transition_source_id']
        result['qualified'] &= result['double_transition_observed']
        (output/'double-control.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--artifact',type=Path,required=True);p.add_argument('--double',action='store_true');p.add_argument('--invalid-tool',action='store_true')
    a=p.parse_args();r=run(a.output.resolve(),a.artifact.resolve(),double=a.double,invalid_tool=a.invalid_tool);print(json.dumps(dict(qualified=r['qualified'],error_type=r.get('error_type'),external_model_requests=0)));raise SystemExit(not r['qualified'])
