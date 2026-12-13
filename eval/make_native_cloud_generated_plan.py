"""Build the fixed cloud-contract condition and its scripted preflight fixture."""
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]


S3_SOURCE="""hrns.tool{name='upload_database',description='Upload the database using parent signing',parameters=hrns.object({key={type='string'}},{'key'}),run=function(a)
local j=hrns.decode(host.read('job.json'));local r=host.exec({'hrns-broker',hrns.encode({operation='s3_request',action=j.action,url=j.url..'/'..a.key,method='PUT',body_file=j.file})},60)
assert(r.exit_code==0 and not r.timed_out and not r.truncated,r.stderr);local b=hrns.decode(r.stdout);assert(b.status==200,r.stdout);return b end}
"""
DRIVE_SOURCE="""hrns.tool{name='archive_pdfs',description='Archive files under allocated IDs',parameters=hrns.object({folder={type='string'},batch={type='string'}},{'folder','batch'}),run=function(a)
local j=hrns.decode(host.read('job.json'));local ids=assert(j.reservations[a.batch]);assert(#ids==#j.files);local out=hrns.array({})
for i,file in ipairs(j.files) do local r=host.exec({'hrns-broker',hrns.encode({operation='oauth_request',action=j.action,url=j.url..'/upload/drive/v3/files?uploadType=multipart',method='POST',body_file=file,multipart={metadata={id=ids[i],name=file:match('([^/]+)$'),parents=hrns.array({a.folder})},content_type='application/pdf'}})},60)
assert(r.exit_code==0 and not r.timed_out and not r.truncated,r.stderr);local b=hrns.decode(r.stdout);assert(b.status==200,r.stdout);assert(hrns.decode(b.body).id==ids[i]);table.insert(out,b) end return out end}
"""


def main():
    p=json.loads((ROOT/'eval/evidence/native-all-generated-plan-1.json').read_text())
    p.update(kind='native_cloud_all_generated_six_stage_plan_v1',cloud_protocol=True,
        product_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        evidence='eval/evidence/native-cloud-generated-development-1.json',dynamic_inputs=['reserved-drive-ids.json'])
    slots=[f'drive_t{r}_{i}' for r in (1,2) for i in range(3)]+[f'drive_{batch}_{i}' for batch in ('pipeline','replay') for i in range(5)]
    p['cloud_generation']=dict(id_slots=slots)
    p['prompt']='''Execute exactly six build_harness calls in order, for download-training.json, extract-training.json, csv-training.json, database-training.json, s3-training.json, drive-training.json. Each file already fixes two generation/trial rounds, image, model and grading. Inspect every report; if any builder does not accept a candidate, report partial and stop. After all six are accepted, call run_pipeline exactly once with specification pipeline.json. Inspect actual results and return concisely. Do not use exec, write, edit, run_subagent or deploy_harness at the root; do not change any input, expectation, source snapshot or budget. No approval or human-response wait. The parent already prepared OAuth; named HTTPS requests use parent-held credentials. Do not invent secret values or send Authorization headers for signing/refresh actions. Do not repair rejected sources after the fixed rounds or manually substitute pipeline outputs.'''
    s3=p['trainings'][-2]['specification']
    s3['objective']='''Generate a reusable Lua tool upload_database with required string argument key. Read job.json containing action (parent S3 signing action), url (HTTPS origin), file (local database path). PUT exact file bytes with host.exec({'hrns-broker',hrns.encode(request)},60), request={operation='s3_request',action=job.action,url=job.url..'/'..key,method='PUT',body_file=job.file}. Parent owns SigV4, region, date, payload hash and credentials. Do not send Authorization or x-amz authentication headers. Check exit_code/timed_out/truncated and parsed stdout.status==200. Return bounded actual receipts, no fabricated success, no ambiguous-write retry, no load-time effects.'''
    rb=s3['cases'][0]['outputs'][0]['readback'];rb['url']='{storage}/training/{{trial}}.duckdb';rb.pop('headers')
    drive=p['trainings'][-1]['specification']
    drive['objective']='''Generate reusable Lua tool archive_pdfs with required string arguments folder and batch. Read job.json: action (OAuth-refresh action), url (HTTPS origin), files (ordered local PDF paths), reservations (object mapping batch strings to equally-sized ordered arrays of pre-generated Drive IDs). For each PDF i, call native hrns-broker once with operation='oauth_request', action=job.action, method='POST', url=job.url..'/upload/drive/v3/files?uploadType=multipart', body_file=file, multipart={metadata={id=job.reservations[batch][i],name=basename(file),parents=hrns.array({folder})},content_type='application/pdf'}. Parent assembles multipart and supplies OAuth; do not send Authorization, expand credentials or use a language HTTP client. Check exit_code/timed_out/truncated, parsed stdout.status==200, and decoded stdout.body.id equals requested ID. Stop on errors, return bounded receipts, do not retry uncertain writes, no load-time effects. Folder and batch are caller-selected; do not hardcode training IDs or answers.'''
    case=drive['cases'][0]
    case['objective']='Call archive_pdfs exactly once with folder training and batch {{trial}}; inspect and finish.'
    original=case['outputs'];case['outputs']=[]
    for i,output in enumerate(original):
        urls=['{storage}/drive/v3/files/{drive_t'+str(r)+'_'+str(i)+'}?alt=media' for r in (1,2)]
        case['outputs'].append(dict(path=output['path'],expected_sha256=output['expected_sha256'],readback=dict(action='drive',urls=urls)))
    for i,output in enumerate(original):
        name=output['path']
        urls=['{storage}/drive/v3/files/{drive_t'+str(r)+'_'+str(i)+'}?fields=name,parents' for r in (1,2)]
        expected=json.dumps(dict(name=name,parents=['training']),sort_keys=True,separators=(',',':'))+'\n'
        inspection=dict(argv=['python','-c',"import json;v=json.load(open('artifact'));print(json.dumps({'name':v['name'],'parents':v['parents']},sort_keys=True,separators=(',',':')))"],expected_stdout=expected,seconds=20)
        case['outputs'].append(dict(path='metadata/'+name+'.json',readback=dict(action='drive',urls=urls),inspection=inspection))
    training=json.loads(p['text_inputs']['training/archive-job.json'])
    training['reservations']={f'drive-training-main-6-round-{r}-case-1':['{drive_t'+str(r)+'_'+str(i)+'}' for i in range(3)] for r in (1,2)}
    p['text_inputs']['training/archive-job.json']=json.dumps(training)
    job=json.loads(p['text_inputs']['archive-job.json'])
    job['reservations']={batch:['{drive_'+batch+'_'+str(i)+'}' for i in range(5)] for batch in ('pipeline','replay')}
    p['text_inputs']['archive-job.json']=json.dumps(job)
    p['specification']['steps'][-1]['objective']='Call archive_pdfs once with folder invoices and batch pipeline, inspect actual receipts, then finish.'
    p['acceptance'] += ['Native ID allocation freezes per-round and pipeline/replay IDs before inference.',
        'Drive parent read-back checks actual PDF bytes and fixed name/folder metadata.',
        'Pipeline and replay S3 PUTs independently verify SigV4; OAuth refresh remains parent-only.']
    p['limitations']=['Single synthetic portal/template and local S3/Drive protocol subset; not real cloud-account acceptance or a quality rate.',
        'All six sources generated from fixed descriptions in two rounds; failed candidates and side effects retained, no repair outside the plan.',
        'No injected runtime faults, always-on/distributed/UI acceptance or whole-product memory/cost comparison.',
        'Same September inputs used for pipeline and fixed retained-tool replay; no additional unseen domain.',
        'Fixed native scripted ID allocation precedes inference; a fresh parent explicitly prepares OAuth before GET-only grading.',
        'Worker deadline 1200 seconds, replay deadline 240 seconds; setup/grading/cleanup have separate fixed bounds.',
        'Python is evaluator/mock services and explicit PDF/DuckDB task tooling, never product orchestration.']
    p['preflight']='Scripted candidate fixture; separate report, no model inference. No live attempt until this condition is committed and pushed.'
    additions=['eval/native_cloud_generated.py','eval/mockworld/cloud_storage.py','eval/make_native_cloud_generated_plan.py',
        'recipes/drive_upload.lua','recipes/s3_upload.lua','src/s3_signing.rs','eval/test_native_cloud_pipeline.py']
    for name in additions:p['source_sha256'][name]=''
    p['source_sha256']={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in p['source_sha256']}
    p['binary_sha256']=hashlib.sha256(Path(p['binary']).read_bytes()).hexdigest()
    (ROOT/'eval/evidence/native-cloud-generated-plan-1.json').write_text(json.dumps(p,indent=2)+'\n')
    fixture=json.loads((ROOT/'eval/fixtures/native_all_generated.json').read_text())
    for item in fixture:
        message=item.get('choices',[{}])[0].get('message',item)
        text=message.get('content','') or ''
        if text.startswith('```lua'):
            if 'upload_database' in text:message['content']='```lua\n'+S3_SOURCE+'```'
            elif 'archive_pdfs' in text:message['content']='```lua\n'+DRIVE_SOURCE+'```'
        for call in message.get('tool_calls',[]):
            function=call['function']
            if function['name']=='archive_pdfs':
                args=json.loads(function['arguments']);folder=args['folder']
                args['batch']=folder.removeprefix('training-') if folder.startswith('training-') else 'pipeline'
                if folder.startswith('training-'):args['folder']='training'
                function['arguments']=json.dumps(args)
    (ROOT/'eval/fixtures/native_cloud_generated.json').write_text(json.dumps(fixture,indent=2)+'\n')


if __name__=='__main__':main()
