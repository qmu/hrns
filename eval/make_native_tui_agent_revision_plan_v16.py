"""Preregister the post-fix Python-free Full TUI extraction repair condition."""
import argparse
import json
import subprocess
from pathlib import Path

from make_native_runtime_revision_plan import ROOT, digest
from make_native_tui_agent_revision_plan_v15 import make as make_v15


def make(binary):
    plan = make_v15(binary)
    maker = 'eval/make_native_tui_agent_revision_plan_v16.py'
    plan['source_sha256'][maker] = digest(ROOT / maker)
    for name in list(plan['source_sha256']):
        plan['source_sha256'][name] = digest(ROOT / name)
    plan.update(
        kind='native_full_tui_python_free_extract_repair_v16',
        product_commit=subprocess.check_output(
            ['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        evidence='eval/evidence/native-tui-agent-revision-live-development-16.json',
        previous_condition='eval/evidence/native-tui-agent-revision-live-interpretation-15.json',
        changes_from_previous=[
            'Plan 15 failed after repair training because verified completed-prefix inputs overlapped the requested suffix output tree; it remains terminal and is not rerun or regraded.',
            'The native repair planner now selects runs-repair when the completed download artifacts lie under the requested runs output tree.',
            'This distinct one-attempt condition measures the full TUI repair and six-stage suffix deployment after that product fix.',
        ],
    )
    plan['source_sha256']['eval/evidence/native-tui-agent-revision-live-interpretation-15.json'] = digest(
        ROOT / 'eval/evidence/native-tui-agent-revision-live-interpretation-15.json')
    plan['acceptance'].insert(2,
        'The verified completed download artifacts are bound as external inputs under a distinct runs-repair suffix output tree; the completed browser step is not replayed.')
    return plan


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    with args.output.open('x') as stream:
        stream.write(json.dumps(make(args.binary), indent=2) + '\n')
