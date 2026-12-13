"""Register one Full repair run with host and owned Docker memory sampling."""
import argparse
import json
import subprocess
from pathlib import Path

from make_native_runtime_revision_plan import ROOT, digest
from make_native_tui_agent_revision_plan_v21 import make as make_v21


def make(binary):
    plan = make_v21(binary)
    for name in list(plan['source_sha256']):
        plan['source_sha256'][name] = digest(ROOT / name)
    for name in ('eval/make_native_tui_agent_revision_plan_v22.py',
                 'eval/evidence/native-tui-agent-revision-live-interpretation-21.json'):
        plan['source_sha256'][name] = digest(ROOT / name)
    plan.update(
        kind='native_full_tui_confined_repair_host_docker_topology_v22',
        product_commit=subprocess.check_output(
            ['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        evidence='eval/evidence/native-tui-agent-revision-live-development-22.json',
        previous_condition='eval/evidence/native-tui-agent-revision-live-interpretation-21.json',
        docker_topology=True,
        changes_from_previous=[
            'Condition 21 is terminal failed: workflow checks passed but the host observer missed the detached parent. It is neither rerun nor regraded.',
            'The host observer now obtains the native owner PID from the running queue job and validates its command and queue path.',
            'A second observer samples only Docker containers with the exact native journal owner label; host RSS and Docker memory are reported separately.',
            'The frozen task, models, budgets, fixed training and independent six-stage checks remain the same.'
        ],
        acceptance=[
            *plan['acceptance'],
            'At least one owned running Docker container has a valid memory sample with no unresolved sampler errors.'
        ],
        limitations=[*(text for text in plan['limitations']
            if 'Docker container RSS' not in text),
            'Host and Docker peaks are separate non-simultaneous samples; this does not prove a simultaneous total or a comparison advantage.'])
    return plan


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    with args.output.open('x') as stream:
        stream.write(json.dumps(make(args.binary), indent=2) + '\n')
