"""Same finite native controller, supplied references only; no vendor auth."""
import argparse,json
from pathlib import Path
from frame_task_v1.live import execute_cell,run_campaign
from frame_task_v1.qualify_live import ROOT,prepare
import frame_task_v1.qualify_combined as combined
from .wire import blocks,MARKER

def run(output,*,fault=False):
    plan=prepare(output,task_name='journal-repair',artifact=ROOT/'eval/evidence/mcp-absolute-paths-20261115/linux-build.json')
    # Only this qualification process substitutes supplied responses. Registered
    # live.py rejects parent/cell overrides and has no synthetic selector.
    combined.blocks=blocks;combined.MARKER=MARKER
    def runner(plan,client,directory,**_):
        return execute_cell(plan,client,directory,parent_factory=lambda plan,client,path:combined.SyntheticParent(plan,client,path,fault=fault))
    report=run_campaign(plan,output/'campaign',cell_runner=runner)
    records=[json.loads(p.read_text()) for p in sorted((output/'campaign').glob('cell-*/result.json'))]
    passed=([r['status'] for r in report['rows']]==['accepted']*5) if not fault else ([r['status'] for r in report['rows']]==['inconclusive']+['unexercised']*4)
    if fault:
        d=records[0];b=d['budget'];p=d['parent_shutdown']
        passed=passed and b['requests']==2 and b['tokens']==69643 and b['estimated'] is True and b['halted'] is True and p['fault_exercised'] and p['upstream_requests']==2 and not p['upstream_failures']
    passed=passed and all(r.get('absence') and all(a['absent'] for a in r['absence'])
        and r['native_cleanup_confirmed'] and r['workspace_cleanup_confirmed'] and r['relay_handlers_drained'] and r['relay_stopped']
        and r['parent_shutdown']['process_group_absent'] and r['parent_shutdown']['upstream_stopped']
        and r['parent_shutdown']['records_retained'] and not r['parent_shutdown']['forced_kill'] for r in records)
    # EOF deliberately fails the cfg(test) parent's four-success assertion (101).
    # Its retained failure is not a clean parent success or accepted model cell.
    passed=passed and all(r['parent_shutdown']['exit_code']==(101 if fault else 0) for r in records)
    if not fault:passed=passed and all(r['cleanup_confirmed'] for r in records)
    result=dict(qualified=passed,fault=fault,external_model_requests=0,rows=report['rows'],scope='native supplied-reference/selected EOF mechanics, not model quality')
    (output/'qualification-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result));return passed
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--fault',action='store_true');a=p.parse_args()
    raise SystemExit(not run(a.output.resolve(),fault=a.fault))
