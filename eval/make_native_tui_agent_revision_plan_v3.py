"""Preregister a distinct autonomous repair condition with parent-recorded paths."""
import argparse
import json
from pathlib import Path

from make_native_runtime_revision_plan import ROOT, digest


def make(binary):
    previous = ROOT / 'eval/evidence/native-tui-agent-revision-live-plan-2.json'
    plan = json.loads(previous.read_text())
    plan['kind'] = 'native_full_tui_agent_queued_runtime_revision_v3'
    plan['agent_revision_dynamic'] = True
    plan['binary'] = str(binary.resolve())
    plan['binary_sha256'] = digest(binary)
    plan['evidence'] = 'eval/evidence/native-tui-agent-revision-live-development-3.json'
    plan['preflight_evidence'] = 'eval/evidence/native-tui-agent-revision-live-preflight-3.json'
    plan['previous_condition'] = 'eval/evidence/native-tui-agent-revision-live-interpretation-2.json'
    plan['specification']['steps'][0]['plugins'] = ['retained/download.lua']
    plan['trainings'][0]['specification'].pop('revision', None)
    plan['runtime_revision'].pop('failed_report', None)
    plan['agent_prompt'] = (
        'The retained six-stage invoice workflow must recover from a changed portal form. '
        'Delegate the dependent run, inspect, repair, score and redeploy sequence to one '
        'general queue_job, without an operator slash command. Pin existing workspace inputs '
        'in queue_job.inputs: failure.json, pipeline.json, repair.json, retained/download.lua, '
        'retained/extract.lua, retained/csv.lua, retained/database.lua, retained/s3.lua, '
        'retained/drive.lua, download-job.json, training/download-job.json, upload-job.json, '
        'archive-job.json and reserved-drive-ids.json. The parent job must use actual recorded '
        'report and source paths, never a guessed queue session. Return to the original TUI '
        'conversation with verified results; report failure or unknown honestly. No routine '
        'human approval or replay of uncertain effects.')
    plan['prompt'] = (
        'Own the complete invoice recovery. Run failure.json exactly once with run_pipeline. '
        'Inspect its actual saved failed report path and the download source snapshot path in '
        'that report. If download did not fail before later stages, stop and report honestly. '
        'Edit only repair.json.revision.source and .feedback to those actual paths, preserving '
        'every other repair setting and the fixed two rounds; then call build_harness once. '
        'Inspect its actual report and stop if no candidate was accepted. Edit only the '
        'download plugin path in pipeline.json to the actual accepted best.lua path reported '
        'by the builder, preserving all six steps and other settings. Run pipeline.json exactly '
        'once for the other-month six-stage deployment. Inspect the saved pipeline report and '
        'return its outcome truthfully. Do not guess a session/run path, change input data or '
        'test expectations, substitute outputs, retry uncertain effects, or ask for routine '
        'human confirmation.')
    plan['limitations'] = [
        'One registered autonomous Full TUI attempt; prior failed attempts remain unchanged.',
        'Synthetic certificate portal and local S3/Drive contracts, not real accounts.',
        'Six retained generated Lua sources; only the download stage is revised.',
        'Known form drift is disclosed; no general repair-rate or blind-diagnosis claim.',
        'Two fixed repair rounds and one held-out six-stage deployment; no retry-until-pass.',
        'No injected parent crash, distributed takeover, Pi hardware or full-topology comparison.',
        'No claim of complete Full v1 product acceptance.'
    ]
    plan['changes_from_previous'] = [
        'Previous plan 2 failed in the evaluator after autonomous model job creation; its outcome is unchanged.',
        'The foreground delegates one dependent sequence to a general parent job and pins declared inputs.',
        'The parent constructs repair and deployment paths from actual saved reports, not a fixed repair ID.',
        'The evaluator observes all model-created jobs and independently grades the saved report chain.',
        'The six-stage scenario, fault, two repair rounds, models and independent artifact checks remain.'
    ]
    for name in list(plan['source_sha256']):
        plan['source_sha256'][name] = digest(ROOT / name)
    for name in ('eval/native_agent_queue_watch.py', 'eval/native_agent_revision_grade.py',
                 'eval/test_native_agent_queue_watch.py', 'eval/test_native_agent_revision_grade.py',
                 'eval/make_native_tui_agent_revision_plan_v3.py'):
        plan['source_sha256'][name] = digest(ROOT / name)
    return plan


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    with args.output.open('x') as stream:
        stream.write(json.dumps(make(args.binary), indent=2) + '\n')
