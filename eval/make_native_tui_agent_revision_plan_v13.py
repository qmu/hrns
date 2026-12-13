"""Freeze one typed Full TUI repair-chain condition before inference."""
import argparse
import json
import subprocess
from pathlib import Path

from make_native_runtime_revision_plan import ROOT, digest


def make(binary):
    plan=json.loads((ROOT/'eval/evidence/native-tui-agent-revision-live-plan-12.json').read_text())
    changed=[]
    for name,previous in plan['source_sha256'].items():
        current=digest(ROOT/name)
        if current!=previous:
            changed.append(name)
            plan['source_sha256'][name]=current
    for name in ('src/repair_queue.rs','eval/native_agent_queue_watch.py',
                 'eval/native_agent_revision_grade.py',
                 'eval/make_native_tui_agent_revision_plan_v13.py'):
        plan['source_sha256'][name]=digest(ROOT/name)
    plan.update(
        kind='native_full_tui_typed_repair_chain_v13',
        attempts=1,
        product_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        binary=str(binary.resolve()),binary_sha256=digest(binary),
        faults=['button_renamed'],repair_api='queue_repair_chain',
        wall_seconds=540,
        evidence='eval/evidence/native-tui-agent-revision-live-development-13.json',
        previous_condition='eval/evidence/native-tui-agent-revision-live-interpretation-12.json',
        changes_from_previous=[
            'Plan 12 failed on foreground continuation and remains terminal; no retry or regrade.',
            'This condition changes only the submit button selector and uses a typed repair_start job instead of a general prompt job.',
            'The parent performs initial pipeline and fixed repair without a parent model planning loop; the Full TUI model must submit the typed job and then decide whether to queue its pinned suffix plan.',
            'Changed source hashes: '+', '.join(changed),
        ],
    )
    plan['trainings'][0]['specification']['objective']=(
        'Repair retained acquire_invoices Lua after the certificate portal changes '
        'the submit button selector. Inspect the actual failed pipeline report and '
        'bounded browser receipt, and use the native DOM snapshot to find the current '
        'button. Preserve job.json, {{user}} and {{pw}} placeholders, declared PDF '
        'paths, native browser use and one-acquire/one-finish caller protocol. Return '
        'a complete standalone Lua plugin. Two fixed rounds are training, not held-out certification.')
    plan['agent_prompt']=(
        'Recover the retained six-stage invoice workflow through the ordinary Full TUI. '
        'Submit exactly one queue_repair_chain call with pipeline_specification=failure.json, '
        'repair_specification=repair.json, step=download, plan_specification=repaired.json, '
        'id=invoices, output_prefix=runs and job_id=repair. This typed job runs the initial '
        'pipeline and two fixed repair rounds directly in the native parent; do not use '
        'queue_job, separate run_pipeline, repair_pipeline_step, build_harness, edit or write. '
        'The certificate portal submit button has changed. After the typed result returns to '
        'this TUI session, inspect its exact failed pipeline report, builder report, browser '
        'receipt and plan. Account for the stopped step’s external effects; absent PDFs alone '
        'do not establish that every prior action had no effect. If an accepted plan is recorded '
        'and repeating the stopped step is supported by observed evidence, call '
        'queue_repaired_pipeline with source_job=repair exactly once. Inspect the follow-up '
        'result and report the independent six-stage outcome honestly. If effects remain '
        'unknown, report the blocker without a human approval wait or blind replay.')
    plan['acceptance']=[
        'The initial six-stage pipeline stops in download on the submit-button selector fault; later stages are pending and the original source/report are retained.',
        'One typed repair_start job binds the exact source/report and runs two fixed training rounds with parent-observed browser receipts and exact PDF digests.',
        'One accepted standalone Lua source produces one suffix-only plan and a separately queued follow-up pinned to the recorded SHA-256.',
        'The different-month six-stage deployment completes; independent JSON, CSV, DuckDB, signed S3 and OAuth Drive checks pass.',
        'One ordinary Full TUI conversation submits queue_repair_chain and queue_repaired_pipeline once each, automatically resumes from both jobs and reports truthfully.',
        'No root mutation/substitution or mandatory approval wait; bounded measured usage, exact model routes and no retained credential leak.',
    ]
    plan['limitations']=[
        'One registered typed-path attempt on a single submit-button selector fault; plan 12 remains terminal and unchanged.',
        'Synthetic certificate portal and local S3/Drive contracts, not real cloud accounts.',
        'Six retained generated Lua sources; only download is revised.',
        'Two fixed repair rounds and one held-out six-stage deployment; no retry-until-pass.',
        'No injected parent crash, distributed takeover, physical Pi or whole-topology comparison.',
        'No claim of complete Full v1 product acceptance.',
    ]
    return plan


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--binary',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    with args.output.open('x') as stream:
        stream.write(json.dumps(make(args.binary),indent=2)+'\n')
