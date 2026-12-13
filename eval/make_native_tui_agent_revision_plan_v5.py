"""Freeze a distinct autonomous Full repair condition with a longer HTTP deadline."""
import argparse
import json
import subprocess
from pathlib import Path

from make_native_runtime_revision_plan import ROOT, digest


def make(binary):
    previous = ROOT / 'eval/evidence/native-tui-agent-revision-live-plan-4.json'
    plan = json.loads(previous.read_text())
    changed = []
    for name, prior in plan['source_sha256'].items():
        current = digest(ROOT / name)
        if current != prior:
            changed.append(name)
            plan['source_sha256'][name] = current
    plan['source_sha256']['eval/make_native_tui_agent_revision_plan_v5.py'] = digest(__file__)
    plan.update(
        kind='native_full_tui_agent_queued_runtime_revision_v5',
        product_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT,
                                                text=True).strip(),
        binary=str(binary.resolve()),
        binary_sha256=digest(binary),
        evidence='eval/evidence/native-tui-agent-revision-live-development-5.json',
        preflight_evidence='eval/evidence/native-tui-agent-revision-live-preflight-5.json',
        previous_condition='eval/evidence/native-tui-agent-revision-live-interpretation-4.json',
        changes_from_previous=[
            'Plan 4 failed after the initial pipeline: two candidate generations ended in provider stream failures and the parent then exhausted its broker token budget. Its result is retained unchanged.',
            'The registered HTTP request deadline is 180 rather than 130 seconds; all other worker budgets, model routes, task, form drift, two fixed revision rounds and independent grader remain unchanged.',
            'The native broker now classifies timeout failures and retains per-request credential-free details; the worker reads broker budget status; Docker preflight failures without effects return bounded tool results; headless budget outcomes are structured. No automatic inference retry is added.',
            'Changed frozen source paths: ' + ', '.join(changed),
        ],
    )
    plan['worker_config']['http_timeout_secs'] = 180
    return plan


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    with args.output.open('x') as stream:
        stream.write(json.dumps(make(args.binary), indent=2) + '\n')
