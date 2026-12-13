"""Fresh native CLI qualification of prospective acceptance; no vendor inference.
Uses the existing synthetic Messages parent, not an OpenAI compatibility claim.
"""
import argparse,json,hashlib
from pathlib import Path
from four_client_acceptance import contract,assess
from frame_task_v1.comparison import stable_hash
from frame_task_v1.qualify_live import prepare
from frame_task_v1.qualify_combined import SyntheticParent
from frame_task_v1.live import execute_cell

ROOT=Path(__file__).resolve().parents[1]
def parent_usage_proof(record,directory):
    from frame_task_v1.accounting import reconcile_parent_settlements
    proof=reconcile_parent_settlements(directory/'parent/records/inference')
    accounting=record.get('accounting',{});budget=record.get('budget',{})
    proof['verified']=(proof['verified'] and proof.get('requests')==budget.get('requests')==accounting.get('settlements')
        and proof.get('tokens')==budget.get('tokens') and accounting.get('parent_policy_matches') is True
        and accounting.get('model_identity_matches') is True and record.get('relay_parent_counts_match') is True)
    return proof


def run(output):
    artifact=ROOT/'eval/evidence/hrns-linux-comparison-refresh-20261116/build.json'
    plan=prepare(output,artifact=artifact)
    acceptance=contract('frame-repair',64,2000000)
    clients=['hrns','pi','opencode','codex']
    (output/'prospective-contract.json').write_text(json.dumps(dict(acceptance=acceptance,clients=clients,
        external_model_requests=0,scope='fresh synthetic native CLI qualification, supplied reference, Messages fixture only'),indent=2)+'\n')
    rows=[]
    for client in clients:
        report='Implemented the repair and checked the final source ('+client+').'
        def factory(plan,name,directory):
            parent=SyntheticParent(plan,name,directory)
            parent.upstream.final_text=report
            return parent
        record=execute_cell(plan,client,output/client,parent_factory=factory)
        proof=parent_usage_proof(record,output/client)
        (output/client/'parent-usage-proof.json').write_text(json.dumps(proof,indent=2)+'\n')
        parent_known=proof['verified']
        projected=dict(record,task_name='frame-repair',task_sha256=acceptance['task_sha256'],
            acceptance_contract_sha256=stable_hash(acceptance),parent_usage_reconciles=parent_known,
            unresolved_requests=0 if parent_known else None)
        assessment=assess(projected,acceptance)
        (output/client/'prospective-record.json').write_text(json.dumps(projected,indent=2)+'\n')
        (output/client/'prospective-assessment.json').write_text(json.dumps(assessment,indent=2)+'\n')
        passed=(assessment['status']=='accepted' and record['status']=='rejected' and record.get('final_text')==report
            and record.get('parent_shutdown',{}).get('process_group_absent') is True
            and record.get('parent_shutdown',{}).get('upstream_stopped') is True)
        rows.append(dict(client=client,passed=passed,legacy_status=record['status'],prospective_status=assessment['status'],
            synthetic_requests=record.get('budget',{}).get('requests'),cleanup_confirmed=record.get('cleanup_confirmed')))
        (output/'result.json').write_text(json.dumps(dict(qualified=len(rows)==4 and all(r['passed'] for r in rows),rows=rows,external_model_requests=0),indent=2)+'\n')
        print(client,passed,flush=True)
        if not passed:break
    return len(rows)==4 and all(r['passed'] for r in rows)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();raise SystemExit(not run(args.output.resolve()))
