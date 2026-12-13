"""Evaluation-only setup/verification for generated cloud-contract stages."""
import json
import os
from pathlib import Path
import subprocess

from test_native_web import call

ROOT = Path(__file__).resolve().parents[1]


def prepare(root, base, plan, variables):
    """Allocate IDs through the product, without any model inference, then freeze inputs."""
    slots = plan['cloud_generation']['id_slots']
    source = (ROOT/'recipes/drive_upload.lua').read_text()+'''
hrns.tool {name='allocate_ids',description='Allocate declared evaluation IDs',parameters=hrns.object({},{}),run=function()
 local r=hrns.tools.drive_generate_ids.run({action='drive',count='''+str(len(slots))+''',api_url='''+json.dumps(variables['storage']+'/drive/v3/files/generateIds')+'''})
 assert(not r.error,hrns.encode(r));host.write('reserved-drive-ids.json',hrns.encode(r.ids));return {allocated=#r.ids} end}
'''
    (base/'cloud-allocate.lua').write_text(source)
    config=dict(secret_broker=str(base/'actions.json'),file_bytes=4194304)
    (base/'cloud-allocate-config.json').write_text(json.dumps(config))
    (base/'cloud-allocate-config.json').chmod(0o600)
    (base/'cloud-allocate-fixture.json').write_text(json.dumps([call('allocate_ids',{}),dict(role='assistant',content='Allocated IDs.')]))
    result=subprocess.run([plan['binary'],'--preset','full','--root',str(root),'--session','cloud-setup',
        '--config',str(base/'cloud-allocate-config.json'),'--plugin',str(base/'cloud-allocate.lua'),
        '--fixture',str(base/'cloud-allocate-fixture.json'),'-p','Allocate the declared IDs once.'],
        env=dict(PATH='',HOME=str(base)),capture_output=True,timeout=60)
    (base/'cloud-allocate.stdout').write_bytes(result.stdout)
    (base/'cloud-allocate.stderr').write_bytes(result.stderr)
    if result.returncode:raise RuntimeError('native Drive ID allocation failed')
    ids=json.loads((root/'reserved-drive-ids.json').read_text())
    if len(ids)!=len(slots) or len(set(ids))!=len(ids):raise RuntimeError('invalid allocated IDs')
    variables.update(zip(slots,ids))
    files=[*plan['text_inputs'],*[item['path'] for item in plan['trainings']]]
    for name in files:
        path=root/name;text=path.read_text()
        for key,value in variables.items():text=text.replace('{'+key+'}',value)
        path.write_text(text)
    # Bind the evaluator to the same pre-inference resolution as the product.
    # Expectations stay frozen after this step; no candidate result is consulted.
    for item in plan['trainings']:
        item['specification']=json.loads((root/item['path']).read_text())
    # Fresh parent processes must explicitly prepare OAuth before GET-only grading.
    (base/'cloud-prime.lua').write_text("local r=host.exec({'hrns-broker',hrns.encode({operation='authenticate',action='drive'})},60)\nassert(r.exit_code==0 and not r.truncated,r.stderr)\n")
    return dict(id_count=len(ids),native_fixture_only=True,worker_exit=result.returncode)


def grade(root, plan, store, batch='pipeline', folder='invoices'):
    job=json.loads((root/'archive-job.json').read_text())
    ids=job['reservations'][batch]
    names=[Path(name).name for name in job['files']]
    if len(ids)!=len(names) or len(set(ids))!=len(ids):return False
    selected={key:row for key,row in store.state['files'].items() if row['metadata']['parents']==[folder]}
    return sorted(selected)==sorted(ids) and all(selected[key]['metadata']['id']==key
        and selected[key]['metadata']['name']==name and selected[key]['metadata']['mimeType']=='application/pdf'
        for key,name in zip(ids,names))
