"""Register one measured Full TUI repair with host process topology sampling."""
import argparse
import json
import subprocess
from pathlib import Path

from make_native_runtime_revision_plan import ROOT, digest
from make_native_tui_agent_revision_plan_v20 import make as make_v20


def make(binary):
    plan = make_v20(binary)
    for name in list(plan['source_sha256']):
        plan['source_sha256'][name] = digest(ROOT / name)
    for name in ('eval/make_native_tui_agent_revision_plan_v21.py',
                 'eval/native_full_topology.py',
                 'eval/test_native_full_topology.py',
                 'eval/evidence/native-tui-agent-revision-live-interpretation-20.json'):
        plan['source_sha256'][name] = digest(ROOT / name)
    plan.update(
        kind='native_full_tui_confined_repair_host_topology_v21',
        product_commit=subprocess.check_output(
            ['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        evidence='eval/evidence/native-tui-agent-revision-live-development-21.json',
        previous_condition='eval/evidence/native-tui-agent-revision-live-interpretation-20.json',
        host_topology=True,
        changes_from_previous=[
            'Plan 20 passed once and remains terminal; its report is not rerun or regraded.',
            'This separate condition repeats the pinned task once with a 50 ms host process RSS observer attached to ordinary Full TUI, detached queue parent and their descendants.',
            'The observer records process roles, RSS sum and sampling errors; it excludes evaluation servers and Docker container memory.',
            'Independent six-stage grading, fixed training, frozen task, models and budgets remain the same.'
        ],
        acceptance=[
            *plan['acceptance'],
            'At least 20 host samples include TUI, queue parent, foreground worker and native inference broker with no observer errors; RSS sum and role peaks are reported.'
        ],
        limitations=[*plan['limitations'],
            'Host process RSS sum double-counts shared pages and can miss peaks; Docker container RSS, physical Pi and comparison frontend topology are outside this condition.'])
    return plan


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    with args.output.open('x') as stream:
        stream.write(json.dumps(make(args.binary), indent=2) + '\n')
