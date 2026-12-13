"""Create a bounded, preregisterable native browser repair condition; no inference."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def make(binary):
    p=json.loads((ROOT/'eval/evidence/native-cloud-generated-plan-1.json').read_text())
    p.update(kind='native_retained_browser_runtime_revision_v1', product_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        binary=str(binary.resolve()),binary_sha256=digest(binary),faults=['renamed'],wall_seconds=1200,pipeline_sequence=3,
        evidence='eval/evidence/native-runtime-revision-development-1.json')
    retained={}
    for step in p['specification']['steps']:
        original=f"eval/evidence/native-cloud-generated-development-1-sources/{step['id']}-training/best.lua"
        target=f"retained/{step['id']}.lua"
        retained[target]=(ROOT/original).read_text()
        step['plugins']=[target]
        step['objective']+=' On tool failure finish partial immediately; do not retry or implement a replacement.'
    failed=copy.deepcopy(p['specification'])
    p['specification']['steps'][0]['plugins']=['repair-training/main-2/best.lua']
    training=copy.deepcopy(p['trainings'][0]['specification'])
    training['output_prefix']='repair-training'
    training['objective']='''Repair the retained acquire_invoices Lua after its real browser workflow failed on the report form. The deployed portal has changed its report input attributes. Preserve the job.json contract and native DOM-based login/search/download behavior, discover usable current form selectors instead of assuming the old field name. Native browser snapshot can inspect the current page. Never use direct HTTP as a browser substitute. No hardcoded invoice answers, credentials or root edits. Keep bounded failure checks and receipts; return one complete Lua plugin. A failed attempt is evidence, not an instruction to ignore the task. The test cases are fixed and do not certify general reliability.'''
    training['revision']=dict(source='runs/invoices-main-1/download/plugin-1.lua',feedback='runs/invoices-main-1/report.json')
    p['trainings']=[dict(path='repair.json',specification=training)]
    p['text_inputs']={k:v for k,v in p['text_inputs'].items() if k in ['training/download-job.json','download-job.json','upload-job.json','archive-job.json']}
    p['text_inputs'].update(retained)
    p['text_inputs']['failure.json']=json.dumps(failed)
    p['binary_inputs']={};p['seed_commands']=[];p['seeded_inputs']=[]
    p['cloud_generation']['id_slots']=[f'drive_pipeline_{i}' for i in range(5)]+[f'drive_replay_{i}' for i in range(5)]
    p['runtime_revision']=dict(failed_report='runs/invoices-main-1/report.json',original_source='retained/download.lua')
    p['worker_config'].update(max_requests=96,max_total_tokens=200000,max_turns=64,max_subagents=12)
    p['prompt']='''Run failure.json once with run_pipeline. Its existing generated browser harness will encounter a changed portal report form. Inspect the actual failed run and stop if it unexpectedly succeeds or any later step ran. Then call build_harness once with repair.json: it fixes two repair/trial rounds using the runtime source snapshot/report and exact training PDF digests. Inspect the report; stop if no candidate is accepted. Then run pipeline.json once, which deploys the accepted source on a different month and continues all six stages through signed S3 and OAuth Drive. Do not run any additional pipeline/builder, retry failures, change specifications/inputs/expectations, execute root commands, edit sources or substitute outputs. Preserve the initial failure. No confirmation wait. Report outcomes honestly.'''
    p['acceptance']=['Initial retained browser source fails before later stages; original report and source retained.',
        'Exactly one fixed two-round builder uses exact runtime source/report snapshots; independent PDF digest grading agrees.',
        'Changed accepted source is deployed for a different month; all six artifact and remote S3/Drive checks pass.',
        'No root mutation/substitute or approval wait; shared budgets and per-step model receipts; no retained credential leak.']
    p['limitations']=['Synthetic certificate portal and S3/Drive contracts, not real accounts.',
        'Retained six generated sources from previous registered run; only download is revised here.',
        'Known input-attribute drift is disclosed in the task; no claim of blind diagnosis, general repair success rate or fault coverage.',
        'Single parent tool-loop integration, not daemon crash recovery or distributed reconciliation.',
        'Fixed two repair rounds preserve failures; not retry-until-pass; no real-model rerun of this condition.',
        'No full-topology memory/cost comparison or Full v1 completion claim.']
    p['failure_policy']='One registered attempt. Keep all failures. No changed source, budget, task or grader after inference.'
    p.pop('preflight',None)
    names=[*subprocess.check_output(['git','ls-files','src','lua','ui','Cargo.toml','Cargo.lock'],cwd=ROOT,text=True).splitlines(),
        'eval/run_native_pipeline.py','eval/native_runtime_revision.py','eval/make_native_runtime_revision_plan.py',
        'eval/test_native_runtime_revision_grading.py','eval/native_cloud_generated.py','eval/native_generated_all.py','eval/test_native_secret_broker.py','eval/test_native_web.py','eval/receipt_io.py',
        'eval/fixtures/native_runtime_revision.json','recipes/broker_http.lua','recipes/drive_upload.lua']
    names+=subprocess.check_output(['git','ls-files','eval/mockworld'],cwd=ROOT,text=True).splitlines()
    names += [f'eval/evidence/native-cloud-generated-development-1-sources/{step}-training/best.lua' for step in ['download','extract','csv','database','s3','drive']]
    p['source_sha256']={name:digest(ROOT/name) for name in sorted(set(names))}
    return p

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--binary',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();args.output.write_text(json.dumps(make(args.binary),indent=2)+'\n')
