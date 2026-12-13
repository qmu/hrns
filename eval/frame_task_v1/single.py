"""One prospectively selected, exclusively claimed cell; never resumes a campaign."""
import argparse
import json
from pathlib import Path
from .comparison import CLIENTS, classify, verify_pushed
from .live import ROOT, execute_cell, write


def run_single(plan, output, *, registration=None, cell_runner=execute_cell):
    scope=plan.get('execution_scope')
    if (not isinstance(scope,dict) or set(scope)!={'kind','client'}
        or scope['kind']!='independent_cell_v1' or scope['client'] not in CLIENTS):
        raise ValueError('one frozen independent cell required')
    if registration is not None:
        if cell_runner is not execute_cell or verify_pushed(registration,ROOT)!=plan:
            raise ValueError('registered execution changed')
        if Path(output).resolve()!=(ROOT/plan['output']).resolve():raise ValueError('registered output changed')
    output=Path(output);output.mkdir(mode=0o700)
    write(output/'plan.json',plan)
    client=scope['client'];cell=output/f'cell-{CLIENTS.index(client)}-{client}'
    try:
        record=cell_runner(plan,client,cell,registration=registration)
        if not isinstance(record,dict) or record.get('client')!=client:raise ValueError('invalid cell record')
        record['status']=classify(record,plan['completion_marker'])
    except Exception as error:
        record=dict(client=client,status='inconclusive',controller_error_type=type(error).__name__)
        write(output/'cell-controller-error.json',record)
    report=dict(kind='independent_cell_result_v1',qualification=registration is None,
        execution_scope=scope,record=record,ratios={},general_rank_established=False,
        scope='one independent cell; other clients not scheduled here, not inferred results')
    write(output/'result.json',report)
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--check-only',action='store_true');args=parser.parse_args()
    plan=verify_pushed(args.plan,ROOT)
    if 'execution_scope' not in plan:raise ValueError('independent scope required')
    if args.check_only:print('pushed independent registration verified; no inference')
    else:run_single(plan,ROOT/plan['output'],registration=args.plan)
