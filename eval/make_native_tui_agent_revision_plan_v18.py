"""Preregister native independent grading of the repaired Full TUI workflow."""
import argparse
import json
import subprocess
from pathlib import Path

from make_native_runtime_revision_plan import ROOT, digest
from make_native_tui_agent_revision_plan_v17 import make as make_v17


def make(binary):
    plan = make_v17(binary)
    maker = 'eval/make_native_tui_agent_revision_plan_v18.py'
    plan['source_sha256'][maker] = digest(ROOT / maker)
    plan['source_sha256']['eval/test_native_repaired_six_stage_grade.py'] = digest(
        ROOT / 'eval/test_native_repaired_six_stage_grade.py')
    plan['source_sha256']['eval/test_native_mountless_duckdb_native.py'] = digest(
        ROOT / 'eval/test_native_mountless_duckdb_native.py')
    for name in list(plan['source_sha256']):
        plan['source_sha256'][name] = digest(ROOT / name)
    plan['source_sha256']['eval/evidence/native-tui-agent-revision-live-interpretation-17.json'] = digest(
        ROOT / 'eval/evidence/native-tui-agent-revision-live-interpretation-17.json')
    plan.update(
        kind='native_full_tui_python_free_extract_repair_v18',
        product_commit=subprocess.check_output(
            ['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        evidence='eval/evidence/native-tui-agent-revision-live-development-18.json',
        previous_condition='eval/evidence/native-tui-agent-revision-live-interpretation-17.json',
        native_database_verifier=True,
        changes_from_previous=[
            'Plan 17 is terminal failed because its independent database check tried Python in the Python-free image, then its repair grader rejected a valid literal-output training case.',
            'The repair grader now accepts frozen expected text or SHA-256, matching the declared contract.',
            'The independent database check now selects the native DuckDB CLI in the pinned image. A fixed-data combined prefix/suffix six-stage grade and the mountless native verifier passed before this new attempt.',
            'This is one distinct registered attempt with the same Python-free product task, fixed training and held-out data; plans 15-17 are not rerun or regraded.',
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
