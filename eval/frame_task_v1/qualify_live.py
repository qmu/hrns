"""Credential-free production controller path; first auth refusal must stop the campaign."""
import argparse
import hashlib
import json
import re
from pathlib import Path
from test_frontend_memory import FakeWorkspace
from probe_codex_common_coding import restrict_catalog
from .comparison import CLIENTS, design
from .frontends import create
from .live import run_campaign
from .qualify import IMAGE
from .qualify_frontends import ROOT, runtime_inputs


def prepare(output, *, task_name="frame-repair", artifact=None):
    output.mkdir(mode=0o700)
    old=json.loads((ROOT/'eval/evidence/codex-ledger-native-registration-20261115/plan.json').read_text())
    inputs=runtime_inputs(old,artifact=artifact) if artifact is not None else runtime_inputs(old)
    runtime={key:inputs[key] for key in ['docker','helper_image','codex','codex_rg','codex_catalog','hrns','claude','opencode','pi_modules']}
    runtime['rust_image']=IMAGE
    restrict_catalog(runtime,output)
    bundles={}
    for client in CLIENTS:
        directory=output/(client+'-render');directory.mkdir()
        recorder=create(runtime,client,FakeWorkspace(),directory,0,capture_only=True,task_name=task_name)
        recorder.candidate_args('QUALIFICATION_RENDER_CAPABILITY')
        bundles[client]=json.loads((directory/'effective-frame-frontend.json').read_text())
    paths=[Path(runtime[name]).resolve() for name in ['docker','codex','codex_rg','codex_catalog','hrns','claude','opencode']]
    parent=(ROOT/'target/debug/hrns').resolve();paths.append(parent)
    # Qualification identity checks only. Full Pi dependency/source closure still
    # needs the complete future registration, never inferred from these few files.
    plan=dict(design(task_name),parent=str(parent),runtime_plan=runtime,frontend_bundles=bundles,
        runtimes={str(path):hashlib.sha256(path.read_bytes()).hexdigest() for path in paths})
    (output/'qualification-plan.json').write_text(json.dumps(plan,indent=2)+'\n')
    return plan


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    output=args.output.resolve();plan=prepare(output)
    report=run_campaign(plan,output/'campaign')
    expected=report['campaign_stopped'] and [r['status'] for r in report['rows']]==['inconclusive']+['unexercised']*4
    record=json.loads((output/'campaign/cell-0-pi/result.json').read_text())
    rows=[json.loads(line) for line in (output/'campaign/cell-0-pi/candidate.stdout').read_text().splitlines() if line.strip()]
    auth_refusal=any(re.search(r'"kind"\s*:\s*"auth"',row.get('message',{}).get('errorMessage','')) for row in rows)
    expected=expected and auth_refusal and record.get('budget',{}).get('requests')==0 and record.get('budget',{}).get('tokens')==0 and record.get('cleanup_confirmed') is True
    (output/'qualification-result.json').write_text(json.dumps(dict(qualified=expected,external_model_requests=0,scope='no-auth production parent/controller stop path'),indent=2)+'\n')
    raise SystemExit(not expected)
