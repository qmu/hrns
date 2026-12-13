"""Two actual native cells share one synthetic wallet; a third never starts."""
import argparse,json
from pathlib import Path
from qualify_repeated_native_cells import qualify
from qualify_four_client_openai_cell import configuration
from budget import Budget

def run(output):
    output.mkdir(mode=0o700)
    wallet=output/'shared-wallet.sqlite';caps=dict(requests=10,tokens=8000000,micro_usd=20000000)
    rows=[]
    for task,client,expected in [('frame-repair','hrns',True),('csv-record','pi',True),('journal-repair','codex',False)]:
        directory=output/(task+'-'+client)
        passed=qualify(directory,task,wallet_path=wallet,campaign_caps=caps,clients=[client])
        summary=json.loads((directory/'campaign/summary.json').read_text())
        valid=(passed==expected and summary['executed_slots']==(1 if expected else 0))
        if not expected:
            valid=valid and summary['stopped'] and summary['stop']['phase']=='before_admission' and summary['rows'][0]['status']=='unexercised'
            valid=valid and not list((directory/'campaign').glob('cell-*/native'))
        rows.append(dict(task=task,client=client,expected_execution=expected,passed=valid,executed_slots=summary['executed_slots']))
        if not valid:break
    plan,_=configuration();ledger=Budget(wallet,plan['prices'],caps,plan['per_run'])
    try:
        totals=ledger.totals();runs=ledger.db.execute('SELECT DISTINCT run FROM requests ORDER BY run').fetchall()
        unresolved=ledger.db.execute('SELECT COUNT(*) FROM requests WHERE usage IS NULL').fetchone()[0]
    finally:ledger.close()
    passed=len(rows)==3 and all(r['passed'] for r in rows) and totals['requests']==10 and totals['tokens']==250 and len(runs)==2 and unresolved==0
    (output/'result.json').write_text(json.dumps(dict(qualified=passed,rows=rows,ledger=totals,run_ids=runs,
        unresolved_requests=unresolved,external_model_requests=0,scope='two supplied-reference native CLI cells and before-start budget refusal; not model-quality evaluation'),indent=2)+'\n')
    return passed

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    raise SystemExit(not run(args.output.resolve()))
