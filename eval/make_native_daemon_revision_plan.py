"""Freeze one native always-on retained-source repair attempt, without inference."""
import argparse
import json
from pathlib import Path
from make_native_runtime_revision_plan_v2 import make_v2
from make_native_runtime_revision_plan import ROOT, digest


def make(binary):
    plan = make_v2(binary)
    plan.update(kind='native_always_on_retained_source_revision_v1', entrypoint='daemon',
                evidence='eval/evidence/native-daemon-runtime-revision-development-1.json')
    plan['previous_condition']='eval/evidence/native-runtime-revision-interpretation-2.json'
    plan['changes_from_previous']=['Native persistent queue owns the parent invocation, instead of one-shot -p.',
        'Resolve daemon session-dependent paths before setup and inference; independent graders use that exact session.',
        'Current native call-grant accounting and runtime; fixed two rounds, original fault and models unchanged.']
    plan['limitations']=[s for s in plan['limitations'] if not s.startswith('Single parent tool-loop')]
    plan['limitations'] += ['One queued parent job in an always-on daemon; no injected crash during builder or distributed redundancy.',
        'Retained generated six-stage sources; only download repaired by new model inference.']
    plan['acceptance'] += ['Native queue records the expected parent session as returned; no mandatory human confirmation.']
    for name in ['eval/make_native_daemon_revision_plan.py','eval/test_native_daemon_runtime_revision.py']:
        plan['source_sha256'][name]=digest(ROOT/name)
    return plan


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--binary',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    with args.output.open('x') as stream:
        stream.write(json.dumps(make(args.binary),indent=2)+'\n')
