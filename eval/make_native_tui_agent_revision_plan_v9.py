"""Freeze one distinct transient-PDF-failure repair condition; no inference."""
import argparse
import json
import subprocess
from pathlib import Path

from make_native_runtime_revision_plan import ROOT, digest


def make(binary):
    plan=json.loads((ROOT/'eval/evidence/native-tui-agent-revision-live-plan-8.json').read_text())
    changed=[]
    for name,prior in plan['source_sha256'].items():
        current=digest(ROOT/name)
        if current!=prior:
            changed.append(name)
            plan['source_sha256'][name]=current
    plan['source_sha256']['eval/make_native_tui_agent_revision_plan_v9.py']=digest(ROOT/'eval/make_native_tui_agent_revision_plan_v9.py')
    plan.update(kind='native_full_tui_agent_queued_transient_pdf_revision_v9',attempts=1,
        product_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        binary=str(binary.resolve()),binary_sha256=digest(binary),
        faults=['flaky'],evidence='eval/evidence/native-tui-agent-revision-live-development-9.json',
        preflight_evidence=None,previous_condition='eval/evidence/native-tui-agent-revision-live-interpretation-8.json',
        changes_from_previous=[
            'Plan 8 failed on combined report-field/button drift and is terminal; no rerun or regrade.',
            'This distinct condition leaves the report form unchanged and returns HTTP 503 on the first GET of each PDF.',
            'Current product preserves the last preflight-valid Lua source after a rejected candidate and retains exact parent secret placeholders.',
            'The six retained generated stages, two fixed repair rounds, model allocation, budgets and independent artifact grader remain; changed source hashes: '+', '.join(changed),
        ])
    plan['trainings'][0]['specification']['objective']=(
        'Repair the retained acquire_invoices Lua after its actual browser workflow stopped on a transient PDF GET. '
        'The report form and job.json input contract are unchanged. The portal returns a confirmed HTTP 503 on the first GET '
        'of each requested PDF, then serves that PDF on a later GET. Distinguish a confirmed failed GET with no published '
        'artifact from an unknown effect; never blindly replay uncertain effects. Preserve the parent secret placeholders, '
        'declared output paths and caller protocol. Use native DOM browser login/search/download, not direct HTTP or '
        'hardcoded invoices. Inspect browser step receipts and return partial with bounded details if recovery is unverified. '
        'Call acquire_invoices once with no arguments, then finish once; any safe recovery must occur inside that call. '
        'Return a complete standalone Lua plugin. Two fixed training rounds do not certify general reliability.')
    plan['prompt']=plan['prompt'].replace(
        'its retained browser source should fail on the changed report form.',
        'its retained browser source should stop on the first PDF GET returning HTTP 503.')
    plan['agent_prompt']=plan['agent_prompt'].replace(
        'changed portal report input and button','transient HTTP 503 on first PDF GET')
    plan['acceptance'][0]=('Initial retained source encounters a confirmed HTTP 503 on a PDF GET, '
                           'stops before later stages, and retains the original report and source.')
    plan['limitations']=[
        'One registered attempt on a transient PDF GET failure; plans 6–8 remain terminal and unchanged.',
        'Synthetic certificate portal and local S3/Drive contracts, not real accounts.',
        'Six retained generated Lua sources; only the download stage is revised.',
        'The 503 behavior is disclosed; no blind-diagnosis or general repair-rate claim.',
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
