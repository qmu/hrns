"""Freeze one Full TUI six-stage repair condition with two form-selector changes."""
import argparse
import json
import subprocess
from pathlib import Path

from make_native_runtime_revision_plan import ROOT, digest


def make(binary):
    plan=json.loads((ROOT/'eval/evidence/native-tui-agent-revision-live-plan-11.json').read_text())
    changed=[]
    for name,previous in plan['source_sha256'].items():
        current=digest(ROOT/name)
        if current!=previous:
            changed.append(name)
            plan['source_sha256'][name]=current
    name='eval/make_native_tui_agent_revision_plan_v12.py'
    plan['source_sha256'][name]=digest(ROOT/name)
    plan.update(
        kind='native_full_tui_agent_queued_two_selector_repair_chain_v12',
        attempts=1,
        product_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        binary=str(binary.resolve()),binary_sha256=digest(binary),
        faults=['renamed','button_renamed'],repair_api='run_pipeline_with_repair',
        wall_seconds=600,
        evidence='eval/evidence/native-tui-agent-revision-live-development-12.json',
        previous_condition='eval/evidence/native-tui-agent-revision-live-interpretation-11.json',
        changes_from_previous=[
            'Plan 11 failed on session expiry and remains terminal; no retry or regrade.',
            'This distinct fault changes both the report period input and submit button, without session expiry.',
            'The current product records browser failure categories in the failed pipeline report and passes them to fixed builder feedback.',
            'One ordinary Full TUI foreground, one native always-on parent repair chain, one separately pinned suffix deployment and independent six-stage grader remain required.',
            'Changed source hashes: '+', '.join(changed),
        ],
    )
    plan['worker_config']['max_requests']=50
    plan['worker_config']['max_total_tokens']=160000
    plan['trainings'][0]['specification']['objective']=(
        'Repair retained acquire_invoices Lua after the certificate portal changes both '
        'the report period field and submit button selectors. Inspect the actual failed '
        'pipeline report and bounded browser receipts, and use the native DOM snapshot '
        'to discover the current form. Preserve the existing job.json contract, '
        '{{user}} and {{pw}} placeholders, declared PDF paths, native browser use and '
        'one-acquire/one-finish caller protocol. Return a complete standalone Lua '
        'plugin; never hardcode invoice IDs or use direct HTTP as a browser substitute. '
        'Two fixed rounds are training, not held-out certification.')
    plan['prompt']=(
        'Call run_pipeline_with_repair exactly once with pipeline_specification=failure.json, '
        'repair_specification=repair.json, step=download, plan_specification=repaired.json, '
        'id=invoices and output_prefix=runs. Inspect the returned status and saved pipeline '
        'and builder reports. The portal report field and submit button have both changed; '
        'the native browser report can show the stopped selector and a separate snapshot '
        'can expose current DOM controls. Do not call separate run_pipeline, '
        'repair_pipeline_step, build_harness, edit, write or deployment tools. '
        'Do not guess paths or claim an unexecuted plan is deployed. Return the real outcome.')
    plan['agent_prompt']=(
        'Recover the retained six-stage invoice workflow through the ordinary Full TUI '
        'and native always-on parent. Queue one general job with id repair and task: '+
        plan['prompt']+' Pin these existing inputs in queue_job.inputs: failure.json, '
        'repair.json, retained/download.lua, retained/extract.lua, retained/csv.lua, '
        'retained/database.lua, retained/s3.lua, retained/drive.lua, download-job.json, '
        'training/download-job.json, upload-job.json, archive-job.json and '
        'reserved-drive-ids.json. After the result returns to this TUI session, '
        'inspect the recorded reports and plan receipt. Account for the stopped '
        'step’s observed external effects; a missing PDF artifact alone is not '
        'proof that every earlier action was effect-free. If training accepted a '
        'plan and its effects are accounted for, call queue_repaired_pipeline '
        'with source_job=repair exactly once. Inspect the follow-up report and '
        'report the independently checked six-stage result honestly. No routine '
        'human approval or blind replay.')
    plan['acceptance']=[
        'The initial pipeline stops in download on the combined form-selector fault; later steps remain pending and the original source/report are retained.',
        'One native repair chain binds that exact source/report, runs two fixed training rounds and records a parent-observed browser receipt; independent PDF digests agree.',
        'One accepted standalone Lua source yields one suffix-only plan and a separately queued follow-up pinned to the recorded SHA-256.',
        'The accepted source completes the different-month six-stage deployment; independent JSON, CSV, DuckDB, signed S3 and OAuth Drive checks pass.',
        'No root mutation/substitution or mandatory approval wait; bounded measured usage, per-step model routes and no retained credential leak.',
        'The original TUI conversation resumes from queued results and reports failure or unknown truthfully.',
    ]
    plan['limitations']=[
        'One registered attempt on combined selector drift; plans 6-11 remain terminal and unchanged.',
        'Synthetic certificate portal and local S3/Drive contracts, not real cloud accounts.',
        'Six retained generated Lua sources; only download is revised.',
        'The selector fault is disclosed; no claim of blind diagnosis or general repair rate.',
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
