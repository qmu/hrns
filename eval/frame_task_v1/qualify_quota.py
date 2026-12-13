"""Actual native clients at a synthetic two-admission quota; never model evidence."""
import argparse
import hashlib
import json
from pathlib import Path
from . import qualify_combined as combined
from .accounting import reconcile
from .comparison import CLIENTS
from .live import execute_cell
from .qualify_live import ROOT, prepare


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()


def run(output):
    from journal_task_v1.wire import blocks, MARKER
    combined.blocks=blocks;combined.MARKER=MARKER
    plan=prepare(output,task_name='journal-repair',artifact=ROOT/'eval/evidence/mcp-absolute-paths-20261115/linux-build.json')
    rows=[]
    for client in CLIENTS:
        directory=output/('cell-'+client)
        record=execute_cell(plan,client,directory,parent_factory=lambda p,c,o:combined.SyntheticParent(p,c,o,quota_boundary=True))
        # Find the controller-owned retained fixture, without reading access/auth files.
        fixtures=list(directory.rglob('fixture-result.json'))
        if len(fixtures)!=1:raise ValueError('missing or ambiguous fixture result')
        parent=fixtures[0].parent
        fixture=json.loads(fixtures[0].read_text());budget=fixture['budget'];handled=fixture['handled']
        path=parent/'records/inference/admission-refusals.json'
        receipt=json.loads(path.read_text()) if path.exists() else None
        entries=receipt['entries'] if receipt else []
        bound=True
        for i,entry in enumerate(entries,3):
            body=json.loads((parent/f'fixture-request-{i}.json').read_text())
            bound=bound and entry['input_sha256']==digest(body) and entry['policy_sha256']==digest(budget['policy'])
            bound=bound and entry['provider_attempted'] is False and entry['reason']=='quota_exhausted'
            bound=bound and entry['ledger']=={k:budget[k] for k in ('requests','tokens','estimated','halted')}
        relay_rows=json.loads((directory/'relay-model.json').read_text())
        # Separately audit the explicit synthetic two-call grant. The frozen
        # task classifier retains its eight-call policy and remains inconclusive.
        accounting=reconcile(client,directory/'candidate.stdout',parent/'records/inference',budget['policy'],relay_rows=relay_rows)
        (directory/'synthetic-quota-accounting.json').write_text(json.dumps(accounting,indent=2)+'\n')
        accounting_expected=(accounting.get('relay_parent_counts_match') is True
            and (accounting.get('matched') is True if client!='codex' else
                 accounting.get('matched') is False and accounting.get('reason')=='missing_or_duplicate_aggregate_usage'))
        shutdown=record.get('parent_shutdown',{})
        qualified=(record['status']=='inconclusive' and budget['requests']==2 and budget['tokens']==22
            and budget['estimated'] is False and budget['halted'] is False and shutdown.get('clean') is True
            and shutdown.get('upstream_requests')==2 and shutdown.get('upstream_failures')==[]
            and len(entries)==handled-2 and bound and (receipt is None or receipt['overflowed'] is False)
            and record.get('absence') and all(a['absent'] for a in record['absence'])
            and record.get('relay_handlers_drained') is True and accounting_expected)
        rows.append(dict(client=client,qualified=bool(qualified),http_attempts=handled,provider_admissions=budget['requests'],
            quota_refusals=len(entries),input_and_policy_bound=bound,known_parent_tokens=budget['tokens'],
            status=record['status'],native_completed=record.get('native_completed'),accounting_matched=accounting.get('matched'),
            accounting_reason=accounting.get('reason'),shutdown=shutdown))
        result=dict(qualified=all(r['qualified'] for r in rows) and len(rows)==len(CLIENTS),rows=rows,
            external_model_requests=0,scope='synthetic quota mechanism only; frozen live plan intentionally differs; no quality or efficiency scores')
        (output/'qualification-result.json').write_text(json.dumps(result,indent=2)+'\n')
        print(client,bool(qualified),handled,len(entries),flush=True)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',required=True,type=Path)
    result=run(parser.parse_args().output.resolve());raise SystemExit(not result['qualified'])
