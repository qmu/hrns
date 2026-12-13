"""One post-implementation observation; closed v2 registrations stay unchanged."""
import argparse
from pathlib import Path
from frame_task_v1.parent import ParentSession
from native_memory_task_v1.workflow import execute,write,events
from native_memory_task_v1.registration import ROOT,verify_contract,verify_pushed_contract
from .registration import design as previous_design,REQUIRED as PREVIOUS
from . import oracle

REQUIRED=PREVIOUS|{'eval/native_memory_task_v2/summary_budget_revision.py'}
BINARY='06a04eccb9b2796063545a2c99dccc7c6070b18f2edf41b8b93bc0a2ef6ee28d'


def design():
    value=previous_design()
    value.update(kind='native_memory_summary_budget_revision_v1',qualified_linux_binary_sha256=BINARY)
    return value


def verify_files(plan,root=ROOT):return verify_contract(plan,root,design(),REQUIRED)
def verify_pushed(path,root=ROOT):return verify_pushed_contract(path,root,verify_files)


def summary_budgets(output):
    path=Path(output)/'phase-2.stdout'
    return [event['summary_body_budget_bytes'] for event in events(path)
        if event.get('type')=='compaction' and type(event.get('summary_body_budget_bytes')) is int
        and event['summary_body_budget_bytes']>0] if path.exists() else []


def run(path):
    plan=verify_pushed(path,ROOT);output=ROOT/plan['output']
    parent=lambda directory:ParentSession(plan['parent'],'hrns',directory,registration=path)
    result=execute(output,plan['artifact'],plan['runtime_plan'],parent,synthetic=False,task_definition=oracle)
    result['observed_summary_body_budgets']=summary_budgets(output)
    if result.get('accepted') and not result['observed_summary_body_budgets']:
        result.update(accepted=False,status='inconclusive',revision_evidence_missing=True)
    try:verify_files(plan,ROOT);result['runtime_unchanged']=True
    except (ValueError,OSError):result.update(runtime_unchanged=False,accepted=False,status='inconclusive')
    write(output/'registration-plan.json',plan);write(output/'live-result.json',result)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--plan',type=Path,required=True);p.add_argument('--check-only',action='store_true');a=p.parse_args()
    if a.check_only:verify_pushed(a.plan,ROOT);print('pushed summary-budget revision verified; no inference')
    else:print(run(a.plan)['status'])
