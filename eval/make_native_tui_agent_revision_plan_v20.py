"""Preregister one Full TUI typed repair with native confined suffix execution."""
import argparse
import json
import subprocess
from pathlib import Path

from make_native_runtime_revision_plan import ROOT, digest
from make_native_tui_agent_revision_plan_v19 import make as make_v19


def make(binary):
    plan = make_v19(binary)
    for name in list(plan['source_sha256']):
        plan['source_sha256'][name] = digest(ROOT / name)
    for name in ('eval/make_native_tui_agent_revision_plan_v20.py',
                 'eval/evidence/native-tui-agent-revision-live-interpretation-19.json'):
        plan['source_sha256'][name] = digest(ROOT / name)
    plan.update(
        kind='native_full_tui_confined_extract_repair_v20',
        product_commit=subprocess.check_output(
            ['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        evidence='eval/evidence/native-tui-agent-revision-live-development-20.json',
        previous_condition='eval/evidence/native-tui-agent-revision-live-interpretation-19.json',
        repair_api='queue_repair_chain_auto',
        agent_prompt=(
            'Recover the retained Python-free six-stage invoice workflow through the ordinary Full TUI. '
            'Submit exactly one queue_repair_chain call with pipeline_specification=failure.json, '
            'repair_specification=repair.json, step=extract, plan_specification=repaired.json, '
            'id=invoices, output_prefix=runs and job_id=repair. This typed native parent job runs the '
            'initial pipeline, two fixed repair rounds, and the hash-pinned repaired suffix automatically '
            'only if all stopped-step and training command effects are verified confined to network-disabled '
            'local Docker with cleanup. The browser download must not replay. Do not submit a second queue '
            'job or run pipeline, builder, edit or write tools. After the job returns, inspect its recorded '
            'initial and suffix outcomes and report the actual result. If effects are uncertain, the job '
            'returns an unrun plan; report that blocker truthfully without a human approval wait.'),
        changes_from_previous=[
            'Plan 19 is terminal failed and is neither rerun nor regraded.',
            'The native typed repair job now verifies confined command effects and runs the pinned suffix in the same job.',
            'A fixed-response ordinary Full PTY with actual Docker passed both automatic suffix and browser-effect rejection controls.',
            'This distinct one-attempt condition retains the same Python-free source typo, fixed training, held-out data and budgets.'
        ],
        acceptance=[
            'Initial Python-free pipeline completes browser download and stops at extract; later stages remain pending.',
            'One typed native parent job runs two fixed October repair rounds, retains all candidate evidence and a hash-pinned suffix plan.',
            'Parent-observed network-disabled command receipts and cleanup authorize the same job to run the suffix; completed download is not replayed.',
            'One ordinary Full TUI repair submission yields exactly one queue job with both initial and suffix reports; no manual suffix submission.',
            'Held-out September six-stage result passes independent PDF, JSON, CSV, DuckDB, signed S3 and OAuth Drive checks.',
            'Deployed Lua and the image use no Python; frozen sources, binary, routes, credentials, budgets and no approval wait are verified.'
        ])
    return plan


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    with args.output.open('x') as stream:
        stream.write(json.dumps(make(args.binary), indent=2) + '\n')
