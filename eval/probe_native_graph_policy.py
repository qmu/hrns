"""Synthetic qualification of both native graph policy frontend settings."""
import argparse,json
from pathlib import Path
from unittest.mock import patch
from test_frontend_memory import FakeWorkspace
import run_native_graph_policy_cell as cell
from probe_portable_codex_pipeline import execute


def render(plan, directory):
    captured=[]
    directory.mkdir()
    frontend=cell.RegisteredFrontend(plan,dict(frontend='hrns',candidate_memory_mib=1024,candidate_pids=128),FakeWorkspace(),directory,0,prompt=plan['prompt'])
    with patch.object(cell,'require_registered_bundle',side_effect=lambda expected,actual:captured.append(actual)):
        frontend.candidate_args('synthetic-only')
    return captured[0]


def run(output):
    output.mkdir(mode=0o700)
    (output/'driver.py').write_bytes(Path(__file__).read_bytes())
    old=json.loads((cell.ROOT/'eval/evidence/codex-ledger-native-registration-20261115/plan.json').read_text())
    artifact=cell.ROOT/'eval/evidence/hrns-linux-native-archive-20261115/build.json'
    binary=json.loads(artifact.read_text())['binary']
    rows=[]
    for arm in ['baseline','concise']:
        recipe=str(cell.ROOT/'recipes/concise_tool_descriptions.lua')
        plan=dict(old,hrns=binary,model='claude-sonnet-4-6',reasoning_effort='high',reasoning_summary=None,verbosity=None,
                  arm=arm,recipe=recipe,coding_plugins=[] if arm=='baseline' else [recipe])
        plan['frontend_bundle']=render(plan,output/(arm+'-render'))
        overrides={k:plan[k] for k in ['arm','recipe','coding_plugins','frontend_bundle']}
        report=execute(output/arm,'hrns',True,False,False,'build_graph',artifact,
                       hrns_frontend=cell.RegisteredFrontend,hrns_plan_overrides=overrides)
        rows.append(dict(arm=arm,status=report['status'],frontend_bundle=plan['frontend_bundle']))
        (output/'result.json').write_text(json.dumps(dict(rows=rows,external_model_requests=0),indent=2)+'\n')
        if report['status']!='qualified_synthetic_pipeline':raise RuntimeError('native graph policy qualification failed')
    return rows


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    print(json.dumps(run(args.output.resolve()),indent=2))
