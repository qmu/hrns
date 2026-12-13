"""Evaluation-only setup and independent grading for six generated native stages."""
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[1]
def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def prepare(root, plan, urls):
    for item in plan['trainings']:
        text=json.dumps(item['specification'])
        for key,url in urls.items():text=text.replace('{'+key+'}',url)
        (root/item['path']).write_text(text)
    for target,source in plan.get('binary_inputs',{}).items():
        path=root/target;path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes((ROOT/source).read_bytes())
    for argv in plan.get('seed_commands',[]):
        result=subprocess.run([plan['docker'],'run','--rm','--network=none','--read-only',
            '--cap-drop=ALL','--security-opt=no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}',
            '--mount',f'type=bind,src={root},dst=/workspace','--workdir','/workspace',plan['image'],*argv],
            capture_output=True,timeout=30)
        if result.returncode:raise RuntimeError('fixed training input preparation failed')


def inspect(path, rule, plan):
    result=subprocess.run([plan['docker'],'run','--rm','--network=none','--read-only',
        '--cap-drop=ALL','--security-opt=no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}',
        '--workdir','/','--mount',f'type=bind,src={path},dst=/artifact,readonly',
        plan['image'],*rule['argv']],capture_output=True,timeout=rule.get('seconds',30))
    return result.returncode==0 and result.stdout==rule['expected_stdout'].encode()


def grade_all(root, plan, pipeline, store):
    results={};all_valid=True
    for sequence,item in enumerate(plan['trainings'],1):
        spec=item['specification'];run=root/spec['output_prefix']/f'main-{sequence}'
        try:
            report=json.loads((run/'report.json').read_text());scores=[];seen_readbacks=set()
            valid=report['status']=='finished' and len(report['rounds'])==spec['rounds']
            for number,row in enumerate(report['rounds'],1):
                score=0
                for index,case in enumerate(spec['cases'],1):
                    trial=next((t for t in row.get('cases',[]) if t['index']==index),{})
                    passed=trial.get('child_status')=='completed' and trial.get('artifacts_complete') is True
                    for n,output in enumerate(case['outputs'],1):
                        path=run/f'round-{number}/case-{index}/output-{n}'
                        check=path.is_file()
                        if check:
                            if 'expected_sha256' in output:check=digest(path)==output['expected_sha256']
                            elif 'inspection' in output:check=inspect(path,output['inspection'],plan)
                            else:check=path.read_bytes()==output['expected'].encode()
                        if 'readback' in output:
                            # Consult the independent mock server's body digests/statuses,
                            # not a candidate or builder's success report.
                            from urllib.parse import urlsplit
                            rule=output['readback']
                            url=(rule['urls'][number-1] if 'urls' in rule else rule['url']).replace('{{trial}}',trial.get('trial_id','missing'))
                            target=urlsplit(url.replace('{storage}','https://fixture.invalid'))
                            route=target.path+('?' + target.query if target.query else '')
                            check &= route not in seen_readbacks
                            seen_readbacks.add(route)
                            reads=[r for r in store.state.get('readbacks',[]) if r['path']==route]
                            check &= len(reads)==2 and reads[0]['status']==404 and reads[1]['status']==200
                            check &= bool(path.is_file() and len(reads)==2 and reads[1]['sha256']==digest(path))
                        passed &= check
                    score+=int(passed)
                valid &= row['passed']==score;scores.append(score)
            best=scores.index(max(scores))+1
            selected=run/'best.lua';original=run/f'round-{best}/candidate.lua'
            valid &= max(scores)==len(spec['cases']) and report['accepted'] is True and report['best']['round']==best
            valid &= selected.read_bytes()==original.read_bytes()
            step=next(s for s in pipeline['steps'] if s['id']==item['id'])
            valid &= len(step['deployment']['plugins'])==1 and step['deployment']['plugins'][0]['sha256']==digest(selected)
            results[item['id']]=dict(valid=bool(valid),scores=scores,report=report,selected_sha256=digest(selected))
            all_valid &= valid
        except Exception as error:
            all_valid=False;results[item['id']]=dict(valid=False,error=type(error).__name__)
    return bool(all_valid),results


def replay_all(root, base, plan, site, store, urls):
    from run_native_pipeline import grade
    from test_native_web import call,finish
    replay=base/'all-replay';replay.mkdir()
    spec=copy.deepcopy(plan['specification'])
    for sequence,item in enumerate(plan['trainings'],1):
        source=root/item['specification']['output_prefix']/f'main-{sequence}/best.lua'
        (replay/(item['id']+'.lua')).write_bytes(source.read_bytes())
        step=next(s for s in spec['steps'] if s['id']==item['id']);step['plugins']=[item['id']+'.lua']
    for name in plan['text_inputs']:
        path=replay/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes((root/name).read_bytes())
    text=json.dumps(spec)
    for key,url in urls.items():text=text.replace('{'+key+'}',url)
    (replay/'pipeline.json').write_text(text)
    fixture=[call('run_pipeline',dict(specification='pipeline.json'))]
    archive={'folder':'replay-invoices'}
    if 'cloud_generation' in plan:archive['batch']='replay'
    for tool,args in [('acquire_invoices',{}),('extract_invoices',{}),('bundle_csv',{}),('make_database',{}),
                      ('upload_database',{'key':'replay-reports/2026-09.duckdb'}),('archive_pdfs',archive)]:
        fixture += [call(tool,args),finish()]
    fixture.append(dict(role='assistant',content='Replay returned.'))
    (base/'all-replay-fixture.json').write_text(json.dumps(fixture))
    config=dict(docker=dict(program=plan['docker'],images=[plan['image']],browser=plan['browser']),
        secret_broker=str(base/'actions.json'),max_requests=14,max_subagents=6,command_timeout_secs=60,
        file_bytes=4194304,elastic=plan['worker_config']['elastic'])
    (base/'all-replay-config.json').write_text(json.dumps(config))
    try:
        command=[plan['binary'],'--preset','full','--root',str(replay),'--config',str(base/'all-replay-config.json'),
            '--fixture',str(base/'all-replay-fixture.json')]
        if 'cloud_generation' in plan:command+=['--plugin',str(base/'cloud-prime.lua')]
        result=subprocess.run([*command,'-p','Invoke the retained tools once in pipeline order.'],
            env=dict(PATH='',HOME=str(base)),capture_output=True,timeout=plan['replay_wall_seconds'])
    finally:
        (base/'all-replay-cleanup.json').write_text('[]')
        clean=subprocess.run([plan['binary'],'--preset','full','--root',str(replay),'--config',str(base/'all-replay-config.json'),
            '--fixture',str(base/'all-replay-cleanup.json'),'--no-exec','--list-tools'],capture_output=True,timeout=60)
        if clean.returncode:raise RuntimeError('generated all-stage replay cleanup failed')
    replay_plan={**plan,'pipeline_sequence':1}
    remote=SimpleNamespace(state={'s3':{'reports/2026-09.duckdb':store.state['s3'].get('replay-reports/2026-09.duckdb')},
        'drive':{'invoices':store.state['drive'].get('replay-invoices',{})}})
    checks,details,report=grade(replay,base,replay_plan,site,remote)
    if 'cloud_generation' in plan:
        from native_cloud_generated import grade as grade_cloud
        checks['drive_ids_names_and_folders']=grade_cloud(root,plan,store,batch='replay',folder='replay-invoices')
        checks['replay_s3_put_signed']=any(r['method']=='PUT' and r['path']=='/replay-reports/2026-09.duckdb' and r['valid'] for r in store.state['s3_requests'])
    return result.returncode==0 and all(checks.values()),dict(worker_exit=result.returncode,checks=checks,
        grading_details=details,pipeline=report,no_model_inference=True,no_source_revision=True)
