"""Freeze one session-expiry repair condition using the pipeline repair API."""
import argparse
import json
import subprocess
from pathlib import Path

from make_native_runtime_revision_plan import ROOT, digest


def make(binary):
    plan = json.loads((ROOT / 'eval/evidence/native-tui-agent-revision-live-plan-9.json').read_text())
    changed = []
    for name, previous in plan['source_sha256'].items():
        current = digest(ROOT / name)
        if current != previous:
            changed.append(name)
            plan['source_sha256'][name] = current
    name = 'eval/make_native_tui_agent_revision_plan_v10.py'
    plan['source_sha256'][name] = digest(ROOT / name)
    plan.update(
        kind='native_full_tui_agent_queued_session_expiry_revision_v10',
        attempts=1,
        product_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        binary=str(binary.resolve()), binary_sha256=digest(binary),
        faults=['expiry_short'], repair_api='repair_pipeline_step',
        evidence='eval/evidence/native-tui-agent-revision-live-development-10.json',
        previous_condition='eval/evidence/native-tui-agent-revision-live-interpretation-9.json',
        changes_from_previous=[
            'Plan 9 failed on transient PDF 503 and is terminal; it is not rerun or regraded.',
            'This distinct condition expires each authenticated portal session after two requests, so the retained download stops at its first PDF GET.',
            'The current product adds explicit report/source binding through repair_pipeline_step, preserved secret placeholders, and a usable local command path under empty PATH.',
            'The retained six stages, two fixed repair rounds, models, budgets and independent artifact grader remain; changed source hashes: ' + ', '.join(changed),
        ],
    )
    plan['trainings'][0]['specification']['revision_required'] = True
    plan['trainings'][0]['specification']['objective'] = (
        'Repair retained acquire_invoices Lua after its browser session expires before the first PDF GET. '
        'The report form, button and job.json contract are unchanged. Each login session allows only two '
        'authenticated requests; a later request is redirected or refused. Inspect the actual browser '
        'receipts and distinguish confirmed read-only GET failure from an unknown effect. Reauthenticate '
        'and continue safely within one acquire_invoices call, preserving {{user}} and {{pw}}, declared '
        'paths, native DOM browser use and the caller protocol. Do not hardcode invoice IDs or bypass the '
        'browser through direct HTTP. Return a complete standalone Lua plugin. Two fixed rounds do not '
        'certify general reliability.'
    )
    plan['prompt'] = (
        'Own the complete invoice session-expiry recovery. Run failure.json exactly once with run_pipeline; '
        'the retained browser source should stop before the first PDF publication. Inspect the actual saved '
        'pipeline report and use repair_pipeline_step with its exact report path, step=download and repair.json. '
        'Do not edit a revision binding by hand or call build_harness. Inspect the builder report and stop '
        'if no source was accepted. Edit only the download plugin path in pipeline.json to the actual accepted '
        'best.lua, preserving all six steps and other settings. Run pipeline.json exactly once for the '
        'different-month six-stage deployment. Inspect the saved report and return the outcome truthfully. '
        'Do not guess queue paths, alter inputs or expectations, substitute outputs, replay uncertain effects, '
        'or ask for routine human confirmation.'
    )
    plan['agent_prompt'] = plan['agent_prompt'].replace(
        'transient HTTP 503 on first PDF GET',
        'a session expiring before the first PDF GET')
    plan['acceptance'][0] = (
        'Initial retained source encounters a short-lived authenticated session, stops before publishing a PDF, '
        'and retains the failed report and source snapshot.')
    plan['acceptance'][1] = (
        'Exactly one repair_pipeline_step call binds the actual failed source/report, runs two fixed training rounds, '
        'and independent PDF digest grading agrees.')
    plan['limitations'] = [
        'One registered attempt on short-lived sessions; plans 6–9 remain terminal and unchanged.',
        'Synthetic certificate portal and local S3/Drive contracts, not real accounts.',
        'Six retained generated Lua sources; only the download stage is revised.',
        'Session expiry is disclosed; no blind-diagnosis or general repair-rate claim.',
        'Two fixed repair rounds and one held-out six-stage deployment; no retry-until-pass.',
        'No injected parent crash, distributed takeover, Pi hardware or full-topology comparison.',
        'No claim of complete Full v1 product acceptance.',
    ]
    return plan


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    with args.output.open('x') as stream:
        stream.write(json.dumps(make(args.binary), indent=2) + '\n')
