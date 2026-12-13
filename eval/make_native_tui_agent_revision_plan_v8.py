"""Freeze a combined report-field and button drift condition; no inference."""
import argparse
import json
import subprocess
from pathlib import Path

from make_native_runtime_revision_plan import ROOT, digest


def make(binary):
    plan=json.loads((ROOT/'eval/evidence/native-tui-agent-revision-live-plan-7.json').read_text())
    changed=[]
    for name,prior in plan['source_sha256'].items():
        current=digest(ROOT/name)
        if current!=prior:
            changed.append(name)
            plan['source_sha256'][name]=current
    for name in ('src/lua_source.rs','eval/make_native_tui_agent_revision_plan_v8.py'):
        plan['source_sha256'][name]=digest(ROOT/name)
    plan.update(kind='native_full_tui_agent_queued_combined_form_revision_v8',attempts=1,
        product_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        binary=str(binary.resolve()),binary_sha256=digest(binary),
        faults=['renamed','button_renamed'],
        evidence='eval/evidence/native-tui-agent-revision-live-development-8.json',
        preflight_evidence=None,
        previous_condition='eval/evidence/native-tui-agent-revision-live-interpretation-7.json',
        changes_from_previous=[
            'Plan 7 failed on its sole button-drift attempt and remains unchanged.',
            'This condition combines report input name drift (period to range) with submit button ID drift (search to fetch); both affect the retained browser source.',
            'The current product adds selector-specific failure receipts, standalone Lua guidance and generated-plugin preflight before child dispatch.',
            'The same six retained generated stages, fixed two repair rounds, model allocation, budgets and independent grader remain; changed source hashes: '+', '.join(changed),
        ])
    plan['trainings'][0]['specification']['objective']=(
        'Repair the retained acquire_invoices Lua after its actual browser workflow failed on a changed report form. '
        'Both the report input name and submit button ID changed; the job.json input contract did not. '
        'Use a native browser snapshot to discover current input and button metadata, not guessed selectors. '
        'Keep the parent secret placeholders, declared output paths and caller protocol. '
        'Use DOM-based login/search/download, not direct HTTP or hardcoded invoices. '
        'On browser failure, return partial with bounded failure details and receipts. '
        'Call acquire_invoices once with no arguments, then finish once; discovery and fresh-page continuation '
        'must happen inside that one tool call. Return a complete standalone Lua plugin. '
        'Two fixed training rounds do not certify general reliability.')
    plan['prompt']=plan['prompt'].replace(
        'its retained browser source should fail at the report submit button.',
        'its retained browser source should fail on the changed report form.')
    plan['agent_prompt']=plan['agent_prompt'].replace(
        'changed portal report button','changed portal report input and button')
    plan['limitations']=[
        'One registered attempt on a combined input/button selector drift; plans 6 and 7 remain terminal and unchanged.',
        'Synthetic certificate portal and local S3/Drive contracts, not real accounts.',
        'Six retained generated Lua sources; only the download stage is revised.',
        'The two drifts are disclosed; no blind-diagnosis or general repair-rate claim.',
        'Two fixed repair rounds and one held-out six-stage deployment; no retry-until-pass.',
        'No injected parent crash, distributed takeover, Pi hardware or full-topology comparison.',
        'No claim of complete Full v1 product acceptance.',
    ]
    return plan


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--binary',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    with args.output.open('x') as stream:
        stream.write(json.dumps(make(args.binary),indent=2)+'\n')
