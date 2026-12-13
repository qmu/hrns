"""Preregister the distinct fully graded Full TUI extraction repair condition."""
import argparse
import json
import subprocess
from pathlib import Path

from make_native_runtime_revision_plan import ROOT, digest
from make_native_tui_agent_revision_plan_v16 import make as make_v16


def make(binary):
    plan = make_v16(binary)
    maker = 'eval/make_native_tui_agent_revision_plan_v17.py'
    plan['source_sha256'][maker] = digest(ROOT / maker)
    for name in list(plan['source_sha256']):
        plan['source_sha256'][name] = digest(ROOT / name)
    plan['source_sha256']['eval/evidence/native-tui-agent-revision-live-interpretation-16.json'] = digest(
        ROOT / 'eval/evidence/native-tui-agent-revision-live-interpretation-16.json')
    plan.update(
        kind='native_full_tui_python_free_extract_repair_v17',
        product_commit=subprocess.check_output(
            ['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        evidence='eval/evidence/native-tui-agent-revision-live-development-17.json',
        previous_condition='eval/evidence/native-tui-agent-revision-live-interpretation-16.json',
        changes_from_previous=[
            'Plan 16 is terminal failed: the native suffix completed but the TUI failed to follow it, and independent grading did not run.',
            'The product TUI now watches queue_repaired_pipeline completion, with a two-follow-up offline regression.',
            'The independent grader now joins one completed download prefix and the five-stage suffix from exact recorded receipts; synthetic positive and negative controls pass.',
            'This new one-attempt condition keeps the same Python-free generated six-source task and fixed training/held-out data while measuring the repaired product and grading route.',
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
