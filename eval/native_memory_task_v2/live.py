"""One registered real staged pilot; no synthetic parent or provider override."""
import argparse
from pathlib import Path
from frame_task_v1.parent import ParentSession
from native_memory_task_v1.workflow import execute,write
from .registration import ROOT,verify_pushed,verify_files
from . import oracle


def run(path):
    plan=verify_pushed(path,ROOT)
    parent=lambda directory:ParentSession(plan['parent'],'hrns',directory,registration=path)
    output=ROOT/plan['output']
    result=execute(output,plan['artifact'],plan['runtime_plan'],parent,synthetic=False,task_definition=oracle)
    try:verify_files(plan,ROOT);result['runtime_unchanged']=True
    except (ValueError,OSError):result.update(runtime_unchanged=False,accepted=False,status='inconclusive')
    write(output/'registration-plan.json',plan)
    write(output/'live-result.json',result)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--plan',type=Path,required=True);p.add_argument('--check-only',action='store_true')
    a=p.parse_args()
    if a.check_only:verify_pushed(a.plan,ROOT);print('pushed fixed staged memory registration verified; no inference')
    else:print(run(a.plan)['status'])
