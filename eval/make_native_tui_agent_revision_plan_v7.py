"""Freeze a distinct button-selector drift condition; no inference or grading."""
import argparse
import json
import subprocess
from pathlib import Path

from make_native_runtime_revision_plan import ROOT, digest


def make(binary):
    plan = json.loads((ROOT / 'eval/evidence/native-tui-agent-revision-live-plan-6.json').read_text())
    changed = []
    for name, prior in plan['source_sha256'].items():
        current = digest(ROOT / name)
        if current != prior:
            changed.append(name)
            plan['source_sha256'][name] = current
    plan['source_sha256']['eval/make_native_tui_agent_revision_plan_v7.py'] = digest(__file__)
    plan.update(
        kind='native_full_tui_agent_queued_button_revision_v7',
        product_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT,
                                                text=True).strip(),
        binary=str(binary.resolve()),
        binary_sha256=digest(binary),
        faults=['button_renamed'],
        evidence='eval/evidence/native-tui-agent-revision-live-development-7.json',
        preflight_evidence=None,
        previous_condition='eval/evidence/native-tui-agent-revision-live-interpretation-6.json',
        changes_from_previous=[
            'Plan 6 failed on its sole attempt: neither repair candidate scored; no accepted source or held-out deployment. It remains unchanged.',
            'This condition changes a different DOM attribute: the report submit button ID changes from search to fetch, while the period input and job.json contract remain unchanged.',
            'Native browser snapshot now exposes bounded button ID/name/type/text and parent-observed executor receipts survive candidate failures.',
            'The same six retained sources, two fixed repair rounds, model allocation, budgets and independent six-stage grader are used; source paths updated: ' + ', '.join(changed),
        ],
    )
    plan['trainings'][0]['specification']['objective'] = (
        'Repair the retained acquire_invoices Lua after its real browser workflow failed on the report form. '
        'The report submit button selector has changed; the period field and job.json contract have not. '
        'Preserve the existing input fields, parent secret placeholders, output paths and caller protocol. '
        'Discover usable current button metadata with a native browser snapshot rather than guessing the ID. '
        'Use native DOM-based login/search/download, not direct HTTP or hardcoded invoices. '
        'On native browser failure, return partial and keep bounded failure details and receipts. '
        'Call acquire_invoices once with no arguments, then finish once; DOM discovery and any fresh-page '
        'continuation must happen inside that single tool invocation. Return one complete Lua plugin. '
        'The two fixed training rounds do not certify general reliability.'
    )
    plan['prompt'] = plan['prompt'].replace(
        'Run failure.json exactly once with run_pipeline.',
        'Run failure.json exactly once with run_pipeline; its retained browser source should fail at the report submit button.')
    plan['agent_prompt'] = plan['agent_prompt'].replace(
        'changed portal form', 'changed portal report button')
    plan['limitations'] = [
        'One registered attempt on a distinct button-selector drift; previous failed attempts remain unchanged.',
        'Synthetic certificate portal and local S3/Drive contracts, not real accounts.',
        'Six retained generated Lua sources; only the download stage is revised.',
        'Button drift is disclosed; no blind-diagnosis or general repair-rate claim.',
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
