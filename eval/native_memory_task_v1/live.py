"""Registered real native memory pilot; no synthetic parent/provider import or flag."""
import argparse
from pathlib import Path
from frame_task_v1.parent import ParentSession
from .registration import ROOT,verify_pushed,verify_files
from .workflow import execute,write


def run(path):
    plan=verify_pushed(path,ROOT)
    output=ROOT/plan['output']
    parent=lambda directory:ParentSession(plan['parent'],'hrns',directory,registration=path)
    result=execute(output,plan['artifact'],plan['runtime_plan'],parent,synthetic=False)
    try:verify_files(plan,ROOT);result['runtime_unchanged']=True
    except (ValueError,OSError):
        result.update(runtime_unchanged=False,accepted=False,status='inconclusive')
    write(output/'registration-plan.json',plan)
    write(output/'live-result.json',result)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--check-only',action='store_true');args=parser.parse_args()
    if args.check_only:verify_pushed(args.plan,ROOT);print('pushed fixed memory registration verified; no inference')
    else:result=run(args.plan);print(result['status'])
