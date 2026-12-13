"""Register native repair/deployment across one fixed owner-loss boundary."""
import argparse
import json
from pathlib import Path
from make_native_daemon_revision_plan import make as daemon_plan
from make_native_runtime_revision_plan import ROOT, digest


def make(binary):
    plan=daemon_plan(binary)
    plan.update(kind='native_six_stage_builder_owner_loss_v1',entrypoint='daemon_builder_recovery',
                evidence='eval/evidence/native-six-stage-builder-recovery-development-1.json')
    plan['previous_condition']='eval/evidence/native-daemon-runtime-revision-interpretation-1.json'
    plan['trainings'][0]['specification']['deployment']=dict(specification='pipeline.json',step='download')
    plan['worker_config']['daemon_max_requests']=192
    plan['prompt']='''Run failure.json once with run_pipeline. Its retained browser harness encounters a changed portal form. Preserve the actual failure and stop if it unexpectedly succeeds or any later stage ran. Then call build_harness exactly once with repair.json. It fixes two training rounds against the exact runtime source/report and PDF digests, and declares pipeline.json/download as its downstream deployment. A fully accepted source is automatically deployed by the native builder on the different month through all six stages. Do not call run_pipeline again: deployment is built in. Do not retry, alter specifications, expectations, inputs or sources, execute root commands or substitute outputs. The evaluator will terminate this parent at the first evaluated repair-round boundary, whether that round passes or fails; native daemon recovery must continue only remaining fixed rounds and the declared deployment. No confirmation wait. Preserve outcomes honestly.'''
    plan['changes_from_previous']=['Declare accepted-source downstream deployment before generation.',
        'Exactly one SIGKILL after first evaluated repair round, independent of its score.',
        'Same native broker and global96-request/200k-token budget across owners; queue lifetime reservation ceiling192.',
        'Resume only later fixed rounds and declared pipeline; no original parent prompt replay.',
        'Resolve and verify original builder and recovered deployment session paths independently.']
    plan['acceptance'] += ['One recorded owner loss at the fixed first evaluated round; exact original checkpoint archived.',
        'Original queue job remains unknown, failed initial pipeline assessment returns blocked with zero model calls, typed builder continuation returns finished.',
        'Declared deployment link matches native queue registration; six-stage independent bytes and requested model routes pass across the original broker request offset.']
    plan['limitations']=[s for s in plan['limitations'] if not s.startswith('One queued parent job')]
    plan['limitations'] += ['Exactly one owner-loss boundary after a completed round, not during an uncertain browser/trial effect.',
        'No second deployment crash in this real-model condition; separate scripted two-crash control is not substituted for it.']
    for name in ['eval/make_native_recovery_deployment_plan.py','eval/native_owner_checkpoint.py','eval/test_native_daemon_runtime_revision.py']:
        plan['source_sha256'][name]=digest(ROOT/name)
    return plan


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--binary',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    with args.output.open('x') as stream:stream.write(json.dumps(make(args.binary),indent=2)+'\n')
