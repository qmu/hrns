"""Bounded synthetic multi-task qualification: two cells, then cap refusal.
Actual Pi and Codex CLIs; supplied responses only; never user authentication.
"""
import argparse,json
from pathlib import Path
from native_coding_campaign import control
from qualify_four_client_openai_cell import configuration
from run_coding_comparison_v1 import ROOT,render_coding_frontend
from registered_four_client_comparison import source_paths,RUNTIMES
from frame_task_v1.task_registry import comparison_profile
from probe_clients import runtime_digest

ORDER=[dict(task='ttl-cache',client='pi',repeat=1),dict(task='csv-record',client='codex',repeat=2),dict(task='journal-repair',client='hrns',repeat=3)]


def qualify(output):
    output=Path(output).resolve();output.mkdir(mode=0o700)
    plan,_=configuration()
    plan.update(rust_image=comparison_profile('ttl-cache')['rust_image'],reservation_output=128000,
        campaign=dict(requests=8,tokens=6000000,micro_usd=10000000))
    render=output/'launch-render';render.mkdir()
    plan['expected_frontend_bundles']={c:render_coding_frontend(plan,c,render/c) for c in ['hrns','pi','opencode','codex']}
    paths=set(source_paths())|{'eval/native_coding_campaign.py','eval/qualify_native_coding_campaign.py','eval/test_native_coding_campaign.py'}
    frozen={str(ROOT/p):runtime_digest(ROOT/p) for p in sorted(paths)}
    frozen.update({str(Path(plan[k])):runtime_digest(Path(plan[k])) for k in RUNTIMES})
    (output/'identities.json').write_text(json.dumps(frozen,indent=2)+'\n')
    (output/'driver.py').write_bytes(Path(__file__).read_bytes())
    def verify():return all(runtime_digest(Path(p))==h for p,h in frozen.items())
    report=control(plan,ORDER,output/'control',verify=verify)
    passed=(report['executed_slots']==2 and [r['status'] for r in report['rows']]==['accepted','accepted','unexercised']
        and report['stop']['phase']=='before_admission' and verify())
    result=dict(qualified=passed,external_model_requests=0,scheduled_cells=3,executed_cells=report['executed_slots'],
        live_qualification=False,scope='two native supplied-response cells across tasks/clients/repeats; third refused before startup')
    (output/'qualification.json').write_text(json.dumps(result,indent=2)+'\n')
    return passed

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',required=True,type=Path);args=parser.parse_args()
    raise SystemExit(not qualify(args.output))
