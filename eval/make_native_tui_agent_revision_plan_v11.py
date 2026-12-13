"""Freeze a six-stage Full TUI repair-chain condition with later session expiry."""
import argparse
import json
import subprocess
from pathlib import Path

from make_native_runtime_revision_plan import ROOT, digest


def make(binary):
    plan=json.loads((ROOT/'eval/evidence/native-tui-agent-revision-live-plan-10.json').read_text())
    changed=[]
    for name,previous in plan['source_sha256'].items():
        current=digest(ROOT/name)
        if current!=previous:
            changed.append(name)
            plan['source_sha256'][name]=current
    name='eval/make_native_tui_agent_revision_plan_v11.py'
    plan['source_sha256'][name]=digest(ROOT/name)
    plan.update(
        kind='native_full_tui_agent_queued_later_expiry_repair_chain_v11',
        attempts=1,
        product_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        binary=str(binary.resolve()),binary_sha256=digest(binary),
        faults=['expiry'],repair_api='run_pipeline_with_repair',
        evidence='eval/evidence/native-tui-agent-revision-live-development-11.json',
        previous_condition='eval/evidence/native-tui-agent-revision-live-interpretation-10.json',
        changes_from_previous=[
            'Plan 10 failed without invoking repair and remains terminal; it is not rerun or regraded.',
            'The portal now allows the first PDF GET and expires before a later authenticated GET, a distinct partial-download condition from plan 10.',
            'The product uses the native run_pipeline_with_repair chain, records a suffix-only plan, and exposes queue_repaired_pipeline for a separately pinned follow-up job.',
            'The six retained stages, fixed two-round training, independent September artifact/remote grader, model envelope and one-attempt rule remain. Changed source hashes: '+', '.join(changed),
        ],
    )
    plan['trainings'][0]['specification']['objective']=(
        'Repair retained acquire_invoices Lua when a certificate portal session expires after the first '
        'PDF GET. A later authenticated GET is redirected or refused. Inspect actual browser receipts. '
        'Reauthenticate and continue safely within one acquire_invoices call, preserving {{user}} and '
        '{{pw}}, declared paths, native DOM browser use and the caller protocol. Do not hardcode invoice '
        'IDs or bypass the browser through direct HTTP. Return a complete standalone Lua plugin. '
        'Two fixed rounds do not certify general reliability.')
    plan['prompt']=(
        'Call run_pipeline_with_repair exactly once with pipeline_specification=failure.json, '
        'repair_specification=repair.json, step=download, plan_specification=repaired.json, '
        'id=invoices and output_prefix=runs. Inspect the returned status and saved pipeline and builder '
        'reports. This native chain runs the initial pipeline once, trains the repair on the actual '
        'failed source/report, and prepares a suffix-only plan only if accepted. Do not use separate '
        'run_pipeline, repair_pipeline_step, build_harness, edit, write or deployment calls. Do not '
        'guess queue paths or claim that a prepared plan has been deployed. Return the real outcome.')
    plan['agent_prompt']=(
        'Recover the retained six-stage invoice workflow through the ordinary Full TUI and native '
        'always-on parent. Queue one general job with id repair and the following task: '+plan['prompt']+
        ' Pin these existing inputs in queue_job.inputs: failure.json, repair.json, '
        'retained/download.lua, retained/extract.lua, retained/csv.lua, retained/database.lua, '
        'retained/s3.lua, retained/drive.lua, download-job.json, training/download-job.json, '
        'upload-job.json, archive-job.json and reserved-drive-ids.json. After its result returns to '
        'this TUI session, inspect the actual reports and plan receipt. The injected fault is a '
        'read-only PDF GET after the portal session expires; account for any observed remote effects '
        'and do not assume unobserved effects are safe. Only if training accepted a plan and the '
        'stopped external effects are accounted for, call queue_repaired_pipeline with source_job=repair '
        'exactly once. Inspect the follow-up job and report the independent six-stage result honestly. '
        'No routine human approval or blind replay.')
    plan['acceptance']=[
        'Initial six-stage pipeline stops at download after a later authenticated PDF GET is denied; no incomplete artifacts are published.',
        'One native run_pipeline_with_repair call binds the actual failed source/report and performs exactly two fixed training rounds; independent PDF digests agree.',
        'One recorded suffix-only repair plan is linked to the source job and separately submitted by queue_repaired_pipeline with its saved SHA-256 and repair origin.',
        'The accepted source completes the different-month six-stage deployment; independent JSON, CSV, DuckDB, signed S3 and OAuth Drive checks pass.',
        'No root mutation/substitute or mandatory approval wait; bounded measured usage, per-step model routes and no retained credential leak.',
        'The original TUI conversation resumes from each queued result and reports failure or unknown truthfully.'
    ]
    plan['limitations']=[
        'One registered attempt on later session expiry; plans 6-10 remain terminal and unchanged.',
        'Synthetic certificate portal and local S3/Drive contracts, not real cloud accounts.',
        'Six retained generated Lua sources; only the download stage is revised.',
        'Session expiry is disclosed; no blind-diagnosis or general repair-rate claim.',
        'Two fixed repair rounds and one held-out six-stage deployment; no retry-until-pass.',
        'No injected parent crash, distributed takeover, Pi hardware or full-topology comparison.',
        'No claim of complete Full v1 product acceptance.'
    ]
    return plan


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--binary',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    with args.output.open('x') as stream:
        stream.write(json.dumps(make(args.binary),indent=2)+'\n')
