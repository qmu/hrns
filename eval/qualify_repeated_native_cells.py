"""Connect finite orchestration to actual native cells, synthetic inference only."""
import argparse,json
from pathlib import Path
from qualify_four_client_openai_cell import configuration,CodexScript
from run_coding_comparison_v1 import cell,Script,ROOT,uncertain
from repeated_campaign import run
from probe_clients import runtime_digest

SOURCES=['eval/repeated_campaign.py','eval/repeated_comparison.py','eval/qualify_repeated_native_cells.py',
 'eval/qualify_four_client_openai_cell.py','eval/run_coding_comparison_v1.py','eval/frontend_memory.py',
 'eval/probe_linux_delegated_clients.py','eval/probe_linux_responses.py','eval/qualify_coding_tasks_v1.py',
 'eval/sustained_goal/gateway.py','eval/sustained_goal/budget.py','eval/sustained_goal/native_upstream.py','eval/sustained_goal/codex_common_upstream.py']

def outcome_status(raw):
    if raw.get('status') not in ('accepted','unaccepted') or uncertain(raw):
        return 'inconclusive'
    return 'accepted' if raw['status']=='accepted' else 'rejected'

def qualify(output,task_name="intervals",*,wallet_path=None,campaign_caps=None,repeat=1,clients=None,freeze_launch=False,neutral_acceptance=False,parent_noauth=False):
    clients=['hrns','pi','opencode','codex'] if clients is None else clients
    if (not isinstance(clients,(list,tuple)) or not clients or any(not isinstance(c,str) or c not in ('hrns','pi','opencode','codex') for c in clients)
        or len(set(clients))!=len(clients)):
        raise ValueError('explicit unique qualification clients required')
    if neutral_acceptance and (not freeze_launch or task_name=='intervals'):raise ValueError('neutral qualification requires supported task and frozen launch')
    if type(parent_noauth) is not bool or parent_noauth and not neutral_acceptance:
        raise ValueError('native noauth control requires explicit neutral qualification')
    if type(repeat) is not int or repeat<1:raise ValueError('positive trial repeat required')
    output.mkdir(mode=0o700);plan,_=configuration()
    if campaign_caps is not None:plan['campaign']=dict(campaign_caps)
    wallet_path=Path(wallet_path) if wallet_path is not None else output/'wallet.sqlite'
    (output/'wallet-profile.json').write_text(json.dumps(dict(path=str(wallet_path.resolve()),campaign=plan['campaign'],per_run=plan['per_run']),indent=2)+'\n')
    sources=list(SOURCES)
    if parent_noauth:
        source=ROOT/'eval/evidence/common-openai-parent-policy-20261116'
        captured=json.loads((source/'result.json').read_text())
        if not captured['qualified'] or runtime_digest(Path(plan['mac_hrns']))!=captured['binary_sha256']:
            raise ValueError('registered native parent binary differs')
        plan['qualification_empty_auth']=True
        plan['native_parent_policies']=json.loads((source/'parent-policies.json').read_text())
        sources+=['eval/native_parent_evidence.py','eval/evidence/common-openai-parent-policy-20261116/parent-policies.json']

    if task_name!='intervals':
        from frame_task_v1.task_registry import comparison_profile
        plan['rust_image']=comparison_profile(task_name)['rust_image']
        sources+=['eval/frame_openai_fixture.py','eval/four_client_acceptance.py','eval/schedule_task_v1/qualify.py',
            'eval/coding_tasks_v2.py','eval/qualify_coding_tasks_v2.py']
        for package in ['frame_task_v1','journal_task_v1','graph_task_v1','stable_tasks_v1','coding_reference_v2']:
            sources+=[str(p.relative_to(ROOT)) for p in (ROOT/'eval'/package).rglob('*') if p.is_file() and p.suffix in ('.py','.rs','.toml')]
    if type(freeze_launch) is not bool:raise ValueError('explicit launch freeze selection required')
    if freeze_launch:
        from run_coding_comparison_v1 import render_coding_frontend
        render=output/'launch-render';render.mkdir()
        bundles={client:render_coding_frontend(plan,client,render/client) for client in clients}
        plan['expected_frontend_bundles']=bundles
        (output/'registered-launch-bundles.json').write_text(json.dumps(bundles,indent=2)+'\n')
        sources+=['eval/effective_frontend.py']
    if neutral_acceptance:
        from four_client_acceptance import contract
        registered=contract(task_name,plan['native_request_limit'],plan['per_run']['tokens'])
        (output/'registered-acceptance.json').write_text(json.dumps(registered,indent=2)+'\n')
        sources+=['eval/common_cell_acceptance.py','eval/native_coding_trial.py']
    paths=[ROOT/s for s in sources]+[Path(plan[k]) for k in ['hrns','pi_modules','opencode','codex','codex_rg','codex_catalog']]
    if parent_noauth:paths.append(Path(plan['mac_hrns']))
    frozen={str(p):runtime_digest(p) for p in paths}
    (output/'task-profile.json').write_text(json.dumps(dict(task=task_name,rust_image=plan['rust_image'],external_model_requests=0),indent=2)+'\n')
    (output/'identities.json').write_text(json.dumps(frozen,indent=2)+'\n')
    (output/'driver.py').write_bytes(Path(__file__).read_bytes())
    order=[dict(task=task_name,client=c,repeat=repeat) for c in clients]
    def verify():
        return all(runtime_digest(Path(p))==h for p,h in frozen.items())
    def identity(slot):return 'synthetic-'+slot['task']+'-'+slot['client']+'-'+str(slot['repeat'])
    def admit(slot):
        from budget import Budget
        wallet=Budget(wallet_path,plan['prices'],plan['campaign'],plan['per_run'])
        try:return wallet.can_reserve(identity(slot),plan['input_bound'],plan.get('reservation_output',plan['max_output']))
        finally:wallet.close()
    def execute(slot,directory):
        client=slot['client'];effective=dict(plan,max_output=128000 if client=='codex' else 4096)
        if neutral_acceptance:
            from native_coding_trial import execute as execute_trial
            return execute_trial(slot,directory,effective,wallet_path,registered,run_id=identity(slot),verify=verify,
                mode='empty_auth' if parent_noauth else 'synthetic')
        options={}
        if task_name!='intervals':
            from frame_openai_fixture import FrameScript
            from frame_task_v1.task_registry import selected,comparison_profile
            oracle,grader,_=selected(task_name)
            options=dict(script_factory=FrameScript,seed_factory=lambda _:oracle.seed(),grader=grader,
                minimum_tests=comparison_profile(task_name)['minimum_final_source_tests'])
        else:options=dict(script_factory=CodexScript if client=='codex' else Script,minimum_tests=2)
        raw=cell(effective,directory/'native',wallet_path,slot['task'],client,not parent_noauth,
            run_id=identity(slot),**options)
        status=outcome_status(raw)

        amounts=[json.loads(p.read_text()) for p in (directory/'native/gateway').glob('*/settlement.json')]
        known=sum(sum(usage.values()) for usage in amounts)
        upper=raw.get('usage_upper',{});unresolved=raw.get('unresolved')
        reserve=0 if unresolved==0 else upper['tokens']-known if type(upper.get('tokens')) is int else None
        print(client,status,flush=True)
        return dict(slot,status=status,known_tokens=known,unresolved_reserved_tokens=reserve,
            known_micro_usd=upper.get('micro_usd') if unresolved==0 else None,cost_basis='synthetic_fixture_equivalent_not_invoice',
            cell_wall_seconds=raw['timings_seconds']['total_before_result_write'])
    report=run(order,output/'campaign',verify=verify,execute=execute,admit=admit)
    passed=not report['stopped'] and report['executed_slots']==len(clients) and all(r['status']=='accepted' for r in report['rows'])
    (output/'qualification.json').write_text(json.dumps(dict(qualified=passed,external_model_requests=0,
        scope='finite orchestration plus actual native single-family cells and selected source/runtime identities; synthetic usage only'),indent=2)+'\n')
    return passed

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--freeze-launch',action='store_true');parser.add_argument('--neutral-acceptance',action='store_true');parser.add_argument('--parent-noauth',action='store_true');parser.add_argument('--task',choices=['intervals','frame-repair','journal-repair','graph-build','csv-record','ttl-cache'],default='intervals');args=parser.parse_args()
    raise SystemExit(not qualify(args.output.resolve(),args.task,freeze_launch=args.freeze_launch,neutral_acceptance=args.neutral_acceptance,parent_noauth=args.parent_noauth))
