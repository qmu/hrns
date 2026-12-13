"""Freeze the contract-preserving Lua builder prompt in a distinct live condition."""
import argparse
import json
import subprocess
from pathlib import Path

from make_native_runtime_revision_plan import ROOT, digest


def make(binary):
    plan = json.loads((ROOT / 'eval/evidence/native-tui-agent-revision-live-plan-5.json').read_text())
    changed = []
    for name, prior in plan['source_sha256'].items():
        current = digest(ROOT / name)
        if current != prior:
            changed.append(name)
            plan['source_sha256'][name] = current
    plan['source_sha256']['eval/make_native_tui_agent_revision_plan_v6.py'] = digest(__file__)
    plan.update(
        kind='native_full_tui_agent_queued_runtime_revision_v6',
        product_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT,
                                                text=True).strip(),
        binary=str(binary.resolve()),
        binary_sha256=digest(binary),
        evidence='eval/evidence/native-tui-agent-revision-live-development-6.json',
        preflight_evidence='eval/evidence/native-tui-agent-revision-live-preflight-6.json',
        previous_condition='eval/evidence/native-tui-agent-revision-live-interpretation-5.json',
        changes_from_previous=[
            'Plan 5 remains failed: both generated candidates changed the retained plugin credential input contract and scored 0/1; no accepted source or held-out deployment existed.',
            'The Lua builder revision prompt now directs the generator to preserve the previous source input fields, parent secret placeholders, output paths and caller protocol rather than inventing required job fields.',
            'The same six-stage task, disclosed form drift, two fixed repair rounds, models, 180-second HTTP deadline, budgets, source inputs and independent grader are retained.',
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
