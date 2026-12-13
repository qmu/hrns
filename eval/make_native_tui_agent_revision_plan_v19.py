"""Preregister one Full TUI repair attempt with bounded isolated-command evidence."""
import argparse
import json
import subprocess
from pathlib import Path

from make_native_runtime_revision_plan import ROOT, digest
from make_native_tui_agent_revision_plan_v18 import make as make_v18


def make(binary):
    plan = make_v18(binary)
    maker = 'eval/make_native_tui_agent_revision_plan_v19.py'
    plan['source_sha256'][maker] = digest(ROOT / maker)
    for name in list(plan['source_sha256']):
        plan['source_sha256'][name] = digest(ROOT / name)
    plan['source_sha256']['eval/evidence/native-tui-agent-revision-live-interpretation-18.json'] = digest(
        ROOT / 'eval/evidence/native-tui-agent-revision-live-interpretation-18.json')
    plan.update(
        kind='native_full_tui_python_free_extract_repair_v19',
        product_commit=subprocess.check_output(
            ['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        evidence='eval/evidence/native-tui-agent-revision-live-development-19.json',
        previous_condition='eval/evidence/native-tui-agent-revision-live-interpretation-18.json',
        changes_from_previous=[
            'Plan 18 is terminal failed: the accepted repair was not followed by a pinned suffix submission; it is not rerun or regraded.',
            'The ordinary Full TUI now supplies bounded stopped-step and fixed-training receipts plus a conservative isolated_commands_only flag for a cleaned local Docker command with no published artifacts.',
            'A real PTY fixed-response control confirms the repair receipt reaches the automatic foreground continuation and the queued suffix route still completes.',
            'This distinct one-attempt condition retains the same Python-free task, fixed training and held-out data, six-stage independent grading and budgets.',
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
