"""Freeze a successor for the bounded research-subagent product change."""
import argparse
import json
from pathlib import Path

from make_native_runtime_revision_plan import ROOT, digest


def make(binary):
    previous = ROOT / 'eval/evidence/native-tui-agent-revision-live-plan-3.json'
    plan = json.loads(previous.read_text())
    changed = []
    for name, prior in plan['source_sha256'].items():
        current = digest(ROOT / name)
        if current != prior:
            changed.append(name)
            plan['source_sha256'][name] = current
    plan['source_sha256']['eval/make_native_tui_agent_revision_plan_v4.py'] = digest(__file__)
    plan.update(
        kind='native_full_tui_agent_queued_runtime_revision_v4',
        binary=str(binary.resolve()),
        binary_sha256=digest(binary),
        evidence='eval/evidence/native-tui-agent-revision-live-development-4.json',
        preflight_evidence='eval/evidence/native-tui-agent-revision-live-preflight-4.json',
        previous_condition='eval/evidence/native-tui-agent-revision-live-interpretation-3.json',
        changes_from_previous=[
            'Plan 3 failed before any pipeline report after the parent exhausted its registered token threshold; its result remains unchanged.',
            'Read-only research subagents now default to one fifth of the configured token total, at most 40000, and return incomplete findings at the limit.',
            'Same six-stage task, form drift, two fixed revision rounds, model routes, budgets, prompt, source inputs and independent artifact grader.',
            'Changed frozen source paths: ' + ', '.join(changed),
        ],
    )
    return plan


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    with args.output.open('x') as stream:
        stream.write(json.dumps(make(args.binary), indent=2) + '\n')
