"""Preregister Python-free typed Full TUI repair after a local extraction fault."""
import argparse
import json
import subprocess
from pathlib import Path

from make_native_runtime_revision_plan import ROOT, digest


NATIVE_IMAGE = 'sha256:a73ed4267b5aef46c40ec69894fad5dbef181937f325ffd330b3c2dc1ef885bd'
SOURCE_ROOT = 'eval/evidence/native-tui-six-generated-live-development-9-artifacts'
SOURCE_STEPS = ['download', 'extract', 'csv', 'database', 's3', 'drive']


def make(binary):
    plan=json.loads((ROOT/'eval/evidence/native-tui-agent-revision-live-plan-14.json').read_text())
    for name in list(plan['source_sha256']):
        plan['source_sha256'][name]=digest(ROOT/name)
    maker='eval/make_native_tui_agent_revision_plan_v15.py'
    plan['source_sha256'][maker]=digest(ROOT/maker)
    plan['source_sha256']['eval/evidence/native-tui-six-generated-live-plan-9.json'] = digest(
        ROOT/'eval/evidence/native-tui-six-generated-live-plan-9.json')
    plan['source_sha256']['eval/evidence/native-tui-six-generated-live-interpretation-9.json'] = digest(
        ROOT/'eval/evidence/native-tui-six-generated-live-interpretation-9.json')
    for index,step in enumerate(SOURCE_STEPS,1):
        source=next((ROOT/SOURCE_ROOT/f'{step}-training').glob('*/best.lua'))
        relative=str(source.relative_to(ROOT))
        plan['source_sha256'][relative]=digest(source)
        content=source.read_text()
        if step=='extract':
            old='^Subtotal'
            assert content.count(old)==2
            content=content.replace(old,'^Subtotall')
        plan['text_inputs'][f'retained/{step}.lua']=content
    for name in ('INV-20260006','INV-20260007','INV-20260008'):
        relative=f'eval/mockworld/pdfs/{name}.pdf'
        plan['binary_inputs'][f'training/pdfs/{name}.pdf']=relative
        plan['source_sha256'][relative]=digest(ROOT/relative)
    training=json.loads((ROOT/'eval/evidence/native-tui-six-generated-live-plan-9.json').read_text())
    training=next(row['specification'] for row in training['trainings'] if row['id']=='extract')
    training['objective']=(
        'Repair the retained extract_invoices Lua after its Subtotal label matcher '
        'was misspelled. Inspect the exact stopped pipeline report and original '
        'source, then return a complete standalone Lua plugin. Use native Poppler '
        'in the declared Python-free image, preserve six-field invoice JSON, '
        'filename and arithmetic checks, one-extract/one-finish protocol and '
        'the no-Python runtime requirement. The October case is fixed training, '
        'not held-out September certification.')
    training.update(preset='minimum',child_model='gpt-6.1-sol',image=NATIVE_IMAGE,
                    revision_required=True,output_prefix='repair-training')
    plan['trainings']=[{'path':'repair.json','specification':training}]
    plan['image']=NATIVE_IMAGE
    plan['browser']={'image':NATIVE_IMAGE,'program':'/usr/bin/chromium'}
    plan['faults']=[]
    for step in plan['specification']['steps']:
        step['image']=NATIVE_IMAGE
    plan['text_inputs']['failure.json']=json.dumps(plan['specification'])
    plan['runtime_revision']={'original_source':'retained/extract.lua',
                              'deployment_model_tool_calls':{'extract_invoices':1,'finish':1}}
    plan.update(
        kind='native_full_tui_python_free_extract_repair_v15',
        attempts=1,
        product_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        binary=str(binary.resolve()),binary_sha256=digest(binary),
        repair_api='queue_repair_chain',wall_seconds=720,
        evidence='eval/evidence/native-tui-agent-revision-live-development-15.json',
        previous_condition='eval/evidence/native-tui-agent-revision-live-interpretation-14.json',
        changes_from_previous=[
            'Plan 14 failed at browser-effect assessment; it remains terminal and is not rerun or regraded.',
            'This distinct condition uses the six Python-free accepted sources from plan 9 and injects a Subtotal matcher typo in the retained extractor.',
            'The initial browser download must complete; only the failed local extraction and its downstream suffix may run again.',
            'One typed repair chain and one pinned suffix follow-up are scored under the native image.'
        ],
        agent_prompt=(
            'Recover the retained Python-free six-stage invoice workflow through the ordinary Full TUI. '
            'Submit exactly one queue_repair_chain call with pipeline_specification=failure.json, '
            'repair_specification=repair.json, step=extract, plan_specification=repaired.json, '
            'id=invoices, output_prefix=runs and job_id=repair. This typed job runs the initial '
            'pipeline and two fixed repair rounds in the native parent. Do not use queue_job, '
            'separate run_pipeline, repair_pipeline_step, build_harness, edit or write. The retained '
            'extractor has a Subtotal label matcher typo. After the typed job returns, inspect its '
            'exact pipeline and builder reports, the failed step effects, and the pinned plan. '
            'The browser download should already be completed and must not be replayed. If the '
            'failed extract step has no external write and a plan was accepted, call '
            'queue_repaired_pipeline with source_job=repair exactly once. Inspect that follow-up '
            'and report the independent six-stage outcome truthfully. Preserve unknown effects; '
            'do not introduce a human approval wait or claim deployment before it happens.'),
    )
    plan['acceptance']=[
        'Initial native Python-free pipeline completes the browser download, then stops at extract on the injected Subtotal matcher typo; later stages remain pending.',
        'One typed repair-chain job runs two fixed October training rounds and retains the initial failure, candidates, scoring, accepted source and one hash-pinned suffix plan.',
        'The ordinary Full TUI automatically resumes, verifies that only the local failed extract is repeated, and queues exactly one pinned repaired suffix job.',
        'The held-out September six-stage pipeline completes without repeating browser download; independent PDF, JSON, CSV, DuckDB, signed S3 and OAuth Drive checks pass.',
        'All deployed Lua and the selected task image have no Python executable or Python invocation; source and binary hashes, routes, credentials, measured budgets and no approval wait remain valid.',
    ]
    plan['limitations']=[
        'One registered attempt on a single retained extractor source typo; prior plans remain terminal.',
        'Synthetic certificate portal and local S3/Drive protocol subset, not real accounts.',
        'Six previously generated and accepted Python-free Lua sources; only the extract source is revised.',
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
