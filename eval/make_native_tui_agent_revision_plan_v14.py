"""Freeze a distinct typed Full TUI form-field repair condition before inference."""
import argparse
import json
import subprocess
from pathlib import Path

from make_native_runtime_revision_plan import ROOT, digest


def make(binary):
    plan=json.loads((ROOT/'eval/evidence/native-tui-agent-revision-live-plan-13.json').read_text())
    changed=[]
    for name,previous in plan['source_sha256'].items():
        current=digest(ROOT/name)
        if current!=previous:
            changed.append(name)
            plan['source_sha256'][name]=current
    name='eval/make_native_tui_agent_revision_plan_v14.py'
    plan['source_sha256'][name]=digest(ROOT/name)
    plan.update(
        kind='native_full_tui_typed_form_field_repair_v14',
        attempts=1,
        product_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        binary=str(binary.resolve()),binary_sha256=digest(binary),
        faults=['renamed'],repair_api='queue_repair_chain',
        wall_seconds=540,
        evidence='eval/evidence/native-tui-agent-revision-live-development-14.json',
        previous_condition='eval/evidence/native-tui-agent-revision-live-interpretation-13.json',
        changes_from_previous=[
            'Plan 13 failed before its parent claimed the job; it remains terminal and is not rerun or regraded.',
            'This distinct condition changes the report period field, not the submit button, and uses the corrected typed TUI submission binding.',
            'The TUI must submit one typed repair chain, inspect the accepted plan and effect evidence, and submit one pinned suffix job only when supported.',
            'Changed source hashes: '+', '.join(changed),
        ],
    )
    plan['trainings'][0]['specification']['objective']=(
        'Repair retained acquire_invoices Lua after the certificate portal changes '
        'the report period field selector. Inspect the actual failed pipeline report '
        'and bounded browser receipt, and use the native DOM snapshot to find the '
        'current field. Preserve job.json, {{user}} and {{pw}} placeholders, declared '
        'PDF paths, native browser use and one-acquire/one-finish caller protocol. '
        'Return a complete standalone Lua plugin. Two fixed rounds are training, '
        'not held-out certification.')
    plan['agent_prompt']=plan['agent_prompt'].replace(
        'The certificate portal submit button has changed.',
        'The certificate portal report period field has changed.')
    plan['acceptance'][0]=(
        'The initial six-stage pipeline stops in download on the report-period field '
        'selector fault; later stages are pending and the original source/report are retained.')
    plan['limitations'][0]=(
        'One registered typed-path attempt on a single report-period field selector '
        'fault; plans 12 and 13 remain terminal and unchanged.')
    return plan


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--binary',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    with args.output.open('x') as stream:
        stream.write(json.dumps(make(args.binary),indent=2)+'\n')
