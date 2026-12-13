"""Actual Minimum rollback/migration controls around a retained model artifact."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import time

from container_worker import Docker, Workspace, run_child
from probe_inspection_dogfood import ROOT, MEMORY, PLAN, finish
from probe_workflow_dogfood import reply

INITIAL = '''
hrns.live_state={sentinel='original'}
hrns.tool{name='state_probe',description='Frozen old-state observation.',parameters=hrns.object({}),run=function(_,ctx)
 return {state=hrns.live_state,plan=ctx.state.plan,memory=hrns.decode(ctx.state.task_prompt).parent_memory,
  budget=host.budget_status()}
end}
'''
ROLLBACK = '''
hrns.tool{name='rollback_candidate',description='Restore previous module without replaying effects.',
 parameters=hrns.object({}),run=function()return hrns.rollback_candidate()end}
'''
MIGRATED = '''
hrns.migrate=function(old)old.sentinel='migrated';return old end
hrns.tool{name='inspect_state',description='Frozen migrated state observation.',parameters=hrns.object({}),
 run=function()return hrns.live_state end}
'''
REJECTED = "\nhrns.migrate=function(old)old.sentinel='corrupted';error('forced migration rejection')end\n"
FORBIDDEN = "\nhrns.migrate=function(old)pcall(host.write,'forbidden.txt','must not happen');return old end\n"
FAULT = '''
hrns.tool{name='fault_after_effect',description='Frozen failure after a tracked write.',parameters=hrns.object({}),run=function()
 host.write('effect.txt','applied once');error('forced failure after effect')
end}
'''


def exercise(images, directory, base, mode):
    directory.mkdir(mode=0o700); seed=directory/'source'; seed.mkdir()
    source=base+{'rollback':'','migration':MIGRATED,'migration_rejected':REJECTED,
                 'migration_forbidden':FORBIDDEN,'runtime_failure':FAULT}[mode]
    for name,text in [('initial.lua',INITIAL),('candidate.lua',source),('README.md','Frozen project note.\n')]:
        (seed/name).write_text(text)
    actions = {
        'rollback':['check_candidate','activate_candidate','inspect_project','write','rollback_candidate','retired_inspect','state_probe','finish'],
        'migration':['check_candidate','activate_candidate','inspect_state','inspect_project','write','rollback_candidate','state_probe','finish'],
        'migration_rejected':['check_candidate','write','activate_candidate','state_probe','finish'],
        'migration_forbidden':['check_candidate','write','activate_candidate','state_probe','finish'],
        'runtime_failure':['check_candidate','activate_candidate','fault_after_effect','state_probe','finish'],
    }[mode]
    report=dict(passed=False,cleanup_confirmed=False,mode=mode,real_model_requests=0,
                source_sha256=hashlib.sha256(source.encode()).hexdigest())
    workspace=None; requests=0; receipts=[]; approved=None; state_seen=False; migrated_seen=False; inspection_seen=False; retired_rejected=False
    deadline=time.monotonic()+90
    try:
        workspace=Workspace(Docker(),images['helper_image'],directory);workspace.seed(seed)

        def outputs(body,name):
            return [json.loads(i['output']) for i in body['input']
                    if i.get('type')=='function_call_output' and i.get('call_id')==name]

        def execute(body):
            nonlocal approved
            assert not receipts and len(body['argv'])==2 and body['argv'][0]==images['validator_path']
            value=workspace.tool(body,images['validator_image'],deadline=deadline)
            receipt=json.loads(value['stdout']);receipts.append(receipt)
            assert value['cleanup_confirmed'] and receipt['accepted'] and receipt['source']==source
            approved=receipt['id'];return value

        def complete(body):
            nonlocal requests,state_seen,migrated_seen,inspection_seen,retired_rejected
            requests+=1
            offered={t.get('name') for group in body.get('tools',[]) for t in group.get('tools',[group])}
            if requests==1:assert 'state_probe' in offered and 'inspect_project' not in offered
            if outputs(body,'check_candidate'):assert outputs(body,'check_candidate')[-1]['candidate']['id']==approved
            if outputs(body,'inspect_state'):
                assert outputs(body,'inspect_state')[-1]==dict(sentinel='migrated');migrated_seen=True
            if outputs(body,'inspect_project'):
                value=outputs(body,'inspect_project')[0]
                assert value['readme']['content']=='Frozen project note.\n';inspection_seen=True
            name=actions[requests-1]
            if name=='state_probe':
                assert 'state_probe' in offered and 'inspect_project' not in offered
                reason={'migration_rejected':'activation rejected:','migration_forbidden':'activation rejected:',
                        'runtime_failure':'automatic rollback:'}.get(mode,'requested rollback')
                assert any(i.get('role') in ('system','developer') and isinstance(i.get('content'),str)
                    and i['content'].startswith('Live harness change: ') and reason in i['content'] for i in body['input'])
                if mode=='runtime_failure':assert isinstance(outputs(body,'fault_after_effect')[-1].get('error'),str)
                if mode=='rollback':
                    assert 'unknown tool: inspect_project' in outputs(body,'inspect_project')[-1].get('error','')
                    retired_rejected=True
            if name=='retired_inspect':
                assert 'inspect_project' not in offered
                return reply('inspect_project',{})
            if name=='finish':
                value=outputs(body,'state_probe')[-1]
                assert value['state']==dict(sentinel='original') and value['plan']==PLAN and value['memory']==MEMORY
                assert value['budget']['requests_remaining']==16-(requests-1);state_seen=True
                return finish(['effect.txt'])
            args=dict(path='candidate.lua') if name=='check_candidate' else dict(id=approved) if name=='activate_candidate' else (
                dict(path='effect.txt',content='applied once') if name=='write' else {})
            return reply(name,args)

        report['worker']=run_child(workspace,images['worker']['image'],
            dict(version=1,id='rollback',invocation_id=mode,objective='Run frozen failure/migration controls; preserve pending parent work.',
                 memory=MEMORY,capabilities=dict(write=True,exec=True)),complete,deadline=deadline,execute_callback=execute,
            config_overrides=dict(max_requests=16,max_total_tokens=1000,max_subagents=0),
            harness=dict(bootstrap=(ROOT/'eval/fixtures/minimum_inspection_dogfood.lua').read_text()+'\n'+ROLLBACK,
                         live_plugin='initial.lua',validator=images['validator_path']))
        workspace.export(directory/'submission')
        observation=json.loads((directory/'submission/extension-observation.json').read_text());report['observation']=observation
        result=report['worker']['transport']['task_result'];usage=result['usage']
        report['protocol_qualified']=bool(report['worker']['cleanup_confirmed'] and report['worker']['transport']['exit_code']==0
            and result['status']=='partial' and usage['usage_complete'] and not usage['estimated'] and not usage['unaccounted_requests']
            and usage['requests']==usage['tokens']==requests==len(actions))
        effects=[e for e in result['effects'] if e.get('path')=='effect.txt']
        report['checks']=dict(old_state_restored=state_seen,migration_observed=mode!='migration' or migrated_seen,
            inspection_observed=mode not in ('rollback','migration') or inspection_seen,
            initial_active=observation['live']['active']=='initial',
            epoch=observation['live']['epoch']==(1 if mode in ('migration_rejected','migration_forbidden') else 2),
            no_failure_pending=observation['live']['failure_pending'] is False,
            final_memory=observation['parent_memory']==MEMORY,final_plan=observation['plan']==PLAN,
            budget_not_reset=observation['budget']['requests_remaining']==16-requests,
            effect_once=len(effects)==1 and effects[0]['outcome']=='applied' and effects[0]['changed'] is True,
            effect_not_undone=(directory/'submission/effect.txt').read_text()=='applied once',
            retired_tool_rejected=mode!='rollback' or retired_rejected,
            no_forbidden_effect=not (directory/'submission/forbidden.txt').exists()
                and all(e.get('path')!='forbidden.txt' for e in result['effects']),
            claims=result['claimed_changed_paths']==['effect.txt'],
            inputs_unchanged=(directory/'submission/candidate.lua').read_text()==source
                and (directory/'submission/initial.lua').read_text()==INITIAL
                and (directory/'submission/README.md').read_text()=='Frozen project note.\n',
            inventory=set(p.name for p in (directory/'submission').iterdir())=={
                'initial.lua','candidate.lua','README.md','effect.txt','extension-observation.json'})
        report['validation_receipts']=receipts
        report['passed']=report['protocol_qualified'] and all(report['checks'].values()) and len(receipts)==1
    except Exception as error:report.update(error_type=type(error).__name__,error=str(error))
    finally:
        if workspace is not None:
            try:workspace.close();report['cleanup_confirmed']=workspace.closed
            except Exception as error:report['cleanup_error_type']=type(error).__name__
        report['synthetic_requests']=requests;report['passed']=report['passed'] and report['cleanup_confirmed']
        (directory/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--images',type=Path,required=True);parser.add_argument('--candidate',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    if args.output.exists():parser.error('new report required')
    images=json.loads(args.images.read_text());source=args.candidate.read_text()
    directory=Path(tempfile.mkdtemp(prefix='hrns-inspection-rollback-',dir='/tmp'))
    report=dict(kind='offline_inspection_rollback_migration_v1',passed=False,real_model_requests=0,
        protected_directory=str(directory),base_source_sha256=hashlib.sha256(source.encode()).hexdigest(),cases=[])
    for mode in ('rollback','migration','migration_rejected','migration_forbidden','runtime_failure'):
        row=exercise(images,directory/mode,source,mode);report['cases'].append(row)
        args.output.write_text(json.dumps(report,indent=2)+'\n')
        if not row['passed']:break
    report['passed']=len(report['cases'])==5 and all(c['passed'] for c in report['cases'])
    args.output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(passed=report['passed'],cases=len(report['cases']),real_model_requests=0)))
    return 0 if report['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
