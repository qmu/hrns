"""Freeze a successor after the first TUI evaluator stalled before inference."""
import argparse
import json
from pathlib import Path

from make_native_runtime_revision_plan import ROOT, digest


def make(binary):
    previous=ROOT/'eval/evidence/native-tui-agent-revision-live-plan-1.json'
    plan=json.loads(previous.read_text())
    changed=[]
    for name, old in plan['source_sha256'].items():
        current=digest(ROOT/name)
        if current!=old:
            changed.append(name)
            plan['source_sha256'][name]=current
    plan['source_sha256']['eval/make_native_tui_agent_revision_plan_v2.py']=digest(__file__)
    plan.update(
        kind='native_full_tui_agent_queued_runtime_revision_v2',
        evidence='eval/evidence/native-tui-agent-revision-live-development-2.json',
        previous_condition='eval/evidence/native-tui-agent-revision-live-interpretation-1.json',
        preflight_evidence='eval/evidence/native-tui-agent-revision-live-preflight-2.json',
        changes_from_previous=[
            'First registered condition timed out before any foreground model request or queued job; its failure remains unchanged.',
            'Evaluator now drains PTY output while waiting, requires a foreground journal within 60 seconds, and retains a bounded terminal tail on timeout.',
            'Same product binary, changed-form task, two repair rounds, six-stage deployment, models, limits and independent grader.',
            'Changed frozen source paths since previous condition: '+', '.join(changed),
        ],
    )
    return plan


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--binary',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    with args.output.open('x') as stream:
        stream.write(json.dumps(make(args.binary),indent=2)+'\n')
