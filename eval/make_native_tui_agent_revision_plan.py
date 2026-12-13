"""Freeze a distinct Full TUI agent-queued runtime revision condition, without inference."""
import argparse
import json
from pathlib import Path
import subprocess

from make_native_runtime_revision_plan import ROOT, digest


def make(binary):
    previous = ROOT / 'eval/evidence/native-tui-runtime-revision-live-plan-1.json'
    plan = json.loads(previous.read_text())
    changed = []
    for name, old in plan['source_sha256'].items():
        current = digest(ROOT / name)
        if current != old:
            changed.append(name)
            plan['source_sha256'][name] = current
    plan['source_sha256']['eval/make_native_tui_agent_revision_plan.py'] = digest(__file__)
    plan.update(
        kind='native_full_tui_agent_queued_runtime_revision_v1',
        product_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        binary=str(binary.resolve()),
        binary_sha256=digest(binary),
        evidence='eval/evidence/native-tui-agent-revision-live-development-1.json',
        entrypoint='tui_daemon_agent',
        preflight_evidence=None,
        previous_condition='eval/evidence/native-tui-runtime-revision-live-interpretation-1.json',
        changes_from_previous=[
            'Operator does not submit /queue. Ordinary Full TUI foreground agent must choose queue_job and submit exactly one general parent job.',
            'The same registered changed-form failure, two-round repair and different-month six-stage deployment are graded independently.',
            'Original parent prompt is given to the foreground agent as the task; the agent constructs its queued prompt. No scripted foreground tool call.',
            'Changed frozen source paths since previous condition: '+', '.join(changed),
        ],
        agent_prompt=(
            'The retained invoice workflow must recover from a changed portal form. '
            'Own the task end to end. Run the registered failure.json pipeline once, '
            'inspect its actual failure, build and score the repair specified in repair.json, '
            'then deploy the accepted result through pipeline.json on a different month. '
            'This is a long job that may continue after the foreground TUI turn; use the '
            'always-on parent when appropriate and return to the original conversation '
            'with observed results. Do not change the specs or inputs, retry uncertain '
            'external effects, ask for routine human approval, or claim success without '
            'the saved reports.'
        ),
    )
    plan['acceptance'] += [
        'Foreground Full TUI model calls queue_job exactly once, without an operator slash submission or direct foreground builder/pipeline execution.',
        'The original TUI session automatically resumes exactly once after the parent job and has no mandatory approval wait.',
    ]
    plan['limitations'] += [
        'One synthetic changed-form portal and local cloud-protocol mocks; no real accounts or cross-host ownership.',
        'This condition tests one autonomous foreground delegation decision, not general self-development reliability.',
    ]
    return plan


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--binary',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    with args.output.open('x') as stream:
        stream.write(json.dumps(make(args.binary),indent=2)+'\n')
