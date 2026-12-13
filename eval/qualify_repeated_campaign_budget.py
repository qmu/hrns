"""Actual SQLite admission with finite orchestration; no model/provider or CLI."""
import argparse,json
from pathlib import Path
from budget import Budget,Refused
from repeated_campaign import run

PRICES=dict(input=1000000,cached=1000000,cache_write=1000000,output=1000000)
ORDER=[dict(task=t,client=('hrns','pi','opencode','codex')[(index+phase)%4],repeat=n)
    for n in (1,2,3) for phase in range(4) for index,t in enumerate(('frame','journal','graph','csv','cache'))]
def qualify(output):
    output.mkdir(mode=0o700);rows=[]
    for axis in ['tokens','micro_usd','requests','unknown_usage']:
        root=output/axis;root.mkdir()
        caps=dict(tokens=1000,micro_usd=1000,requests=100)
        if axis in caps:caps[axis]=3 if axis=='requests' else 30
        per_run=dict(tokens=100,micro_usd=100,requests=10);calls=[]
        (root/'profile.json').write_text(json.dumps(dict(prices=PRICES,campaign=caps,per_run=per_run),indent=2)+'\n')
        def execute(slot,directory):
            calls.append(slot);number=len(calls);identity=slot['task']+'-'+slot['client']+'-'+str(slot['repeat'])
            wallet=Budget(root/'wallet.sqlite',PRICES,caps,per_run)
            try:
                try:wallet.reserve(identity,identity,10,0)
                except Refused:return dict(slot,status='inconclusive',reason='global_admission_refused',known_tokens=0,unresolved_reserved_tokens=0)
                if axis=='unknown_usage' and number==2:
                    try:wallet.settle(identity,None)
                    except Refused:pass
                    return dict(slot,status='inconclusive',reason='unknown_usage',known_tokens=0,unresolved_reserved_tokens=10)
                wallet.settle(identity,dict(input=10,cached=0,cache_write=0,output=0))
                return dict(slot,status='accepted',known_tokens=10,unresolved_reserved_tokens=0,
                    known_micro_usd=10,cost_basis='synthetic_fixture_not_invoice',cell_wall_seconds=0)
            finally:wallet.close()
        def admit(slot):
            identity=slot['task']+'-'+slot['client']+'-'+str(slot['repeat'])
            wallet=Budget(root/'wallet.sqlite',PRICES,caps,per_run)
            try:return wallet.can_reserve(identity,10,0)
            finally:wallet.close()
        summary=run(ORDER,root/'campaign',verify=lambda:True,execute=execute,admit=admit)
        wallet=Budget(root/'wallet.sqlite',PRICES,caps,per_run)
        try:
            totals=wallet.totals();unresolved=wallet.db.execute('SELECT COUNT(*) FROM requests WHERE usage IS NULL').fetchone()[0]
            if axis=='unknown_usage':
                try:wallet.reserve('later','another-task-another-client',1,0)
                except Refused:halted=True
                else:halted=False
                passed=len(calls)==2 and unresolved==1 and halted and totals['tokens']==20
            else:passed=len(calls)==3 and totals['requests']==3 and totals['tokens']==30 and unresolved==0
        finally:wallet.close()
        passed=passed and sum(r['status']=='unexercised' for r in summary['rows'])==60-len(calls)
        rows.append(dict(axis=axis,passed=passed,executed_slots=len(calls),ledger=totals,unresolved_requests=unresolved))
    report=dict(qualified=all(r['passed'] for r in rows),rows=rows,external_model_requests=0,scope='real SQLite budget, simulated task outcomes, no model-quality claim')
    (output/'result.json').write_text(json.dumps(report,indent=2)+'\n');return report['qualified']

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    raise SystemExit(not qualify(args.output.resolve()))
