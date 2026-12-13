"""Read-only reconciliation of known synthetic native recordings; no inference."""
import argparse
import hashlib
import json
from pathlib import Path
from .accounting import reconcile
from .comparison import CLIENTS, PROFILES


def fixture_policy(client):
    policy=dict(model='claude-sonnet-4-6',effort='high',anthropic_thinking='disabled',input_token_bound=200000,
        max_output_tokens=4096,max_requests=8,max_tokens=2000000,timeout=10,request_profile=PROFILES[client])
    if client=='hrns':policy.pop('request_profile')  # Strict is the native parent's implicit default.
    if client=='claude':
        policy.update(messages_beta='claude-code-20250219,interleaved-thinking-2025-05-14,context-management-2025-06-27,thinking-token-count-2026-05-13,effort-2025-11-24',messages_browser_access=True)
    return policy


def audit_cell(client,directory):
    cell=directory/('frame-repair-reference' if client=='claude' else 'cell')
    inference=(cell/'native-parent/inference') if client=='claude' else directory/'rust-fixture/inference'
    return reconcile(client,cell/'candidate.stdout',inference,fixture_policy(client))


def run(records,output):
    output.mkdir(mode=0o700);rows=[]
    for client in CLIENTS:
        directory=records/client
        cell=directory/('frame-repair-reference' if client=='claude' else 'cell')
        inference=(cell/'native-parent/inference') if client=='claude' else directory/'rust-fixture/inference'
        expected=fixture_policy(client)
        result=reconcile(client,cell/'candidate.stdout',inference,expected)
        result['expected_fixture_policy']=expected
        paths=[cell/'candidate.stdout',*sorted(inference.glob('*.json'))]
        result['observed_hashes']={str(p.relative_to(records)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
        (output/(client+'.json')).write_text(json.dumps(result,indent=2)+'\n');rows.append(result)
        print(client,result['matched'],result.get('client_usage'),result.get('reason'),flush=True)
    report=dict(qualified=all(r['matched'] for r in rows),rows=rows,external_model_requests=0,
        scope='synthetic fixture usage reconciliation; not prospective live-parent policy qualification')
    (output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--records',required=True,type=Path);parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args();raise SystemExit(not run(args.records.resolve(),args.output.resolve())['qualified'])
