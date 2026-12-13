"""Native browser→JSON→CSV→DuckDB→SigV4 S3→OAuth Drive protocol integration.

Four retained model-generated sources are reused byte-for-byte; two storage
wrappers are prepared controls. No new inference or real cloud-account claim.
"""
import copy
import hashlib
import http.server
import json
import os
from pathlib import Path
import signal
import select
import subprocess
import tempfile
import time
import threading
import unittest
from unittest import mock
from urllib.parse import quote

from run_native_pipeline import setup, audited, grade
from native_mountless_duckdb_grade import remote_database_verifier
from test_native_web import Server, call, finish
from test_native_terminal import Terminal

ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get('HRNS_SECRET_BIN', ROOT / 'target/debug/hrns'))
IMAGE = os.environ.get('HRNS_NATIVE_PIPELINE_IMAGE')
# Core loads only compaction by default; every process here that runs or queues a pipeline names the module.
PIPELINE = ['--extensions', '+pipeline']
GENERATED = ROOT / 'eval/evidence/native-all-generated-development-1-sources'


def plan():
    result = json.loads((ROOT / 'eval/evidence/native-all-generated-plan-1.json').read_text())
    result.pop('trainings')
    result['cloud_protocol'] = True
    result['pipeline_sequence'] = 1
    result['specification'] = copy.deepcopy(result['specification'])
    return result


class NativeCloudTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='h-cloud-', dir='/tmp')
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.plan = plan()
        self.root, self.site, self.store, self.values, self.urls = setup(self.base, self.plan)
        for server in (self.site, self.store):
            audited(server)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
        self.config = self.base / 'config.json'
        self.config.write_text(json.dumps(dict(secret_broker=str(self.base/'actions.json'),file_bytes=4194304,
            docker=dict(program=self.plan['docker'],images=[self.plan['image']],browser=self.plan['browser']),
            elastic=self.plan['worker_config']['elastic'])))
        self.recipe = self.base / 'parent.lua'
        self.recipe.write_text((ROOT/'recipes/drive_upload.lua').read_text()+'''
hrns.tool {name='prepare_ids',description='Prepare declared Drive IDs for this test job',
 parameters=hrns.object({},{}),run=function()
 local result=hrns.tools.drive_generate_ids.run({action='drive',count=5,api_url='''+json.dumps(self.urls['storage']+'/drive/v3/files/generateIds')+'''})
 assert(not result.error,hrns.encode(result));host.write('cloud-drive-ids.json',hrns.encode(result.ids));return result end}
''')

    def run_worker(self, messages, timeout=30):
        fixture=self.base/'fixture.json';fixture.write_text(json.dumps(messages))
        result=subprocess.run([str(BIN),'--preset','full','--root',str(self.root),*PIPELINE,'--config',str(self.config),
            '--plugin',str(self.recipe),'--fixture',str(fixture),'-p','Execute the registered control.'],
            env=dict(PATH='',HOME=str(self.base)),capture_output=True,timeout=timeout)
        self.assertEqual(result.returncode,0,result.stderr.decode())
        exposed=result.stdout+result.stderr+b''.join(p.read_bytes() for p in self.root.rglob('*') if p.is_file())
        sensitive = [*self.values.values(),*self.site.state['sessions'],*self.store.state['access_tokens'],
                     (self.base/'certs/client.key').read_text()]
        variants = [part for value in sensitive for part in (value, quote(value,safe=''), json.dumps(value)[1:-1])]
        self.assertFalse(any(value.encode() in exposed for value in variants),'credential observed in exposed data')
        return result

    def test_ids_duplicate_conflict_and_authoritative_readback(self):
        (self.root/'invoice.pdf').write_bytes(b'%PDF-binary\x00\xff')
        (self.root/'different.pdf').write_bytes(b'%PDF-other')
        # The prepared wrapper consumes the actual returned ID, without assuming
        # an ID format or writing credentials into the fixture/workspace.
        self.recipe.write_text(self.recipe.read_text()+'''
hrns.tool {name='upload_first',description='Upload to the first saved ID',parameters=hrns.object({},{}),run=function()
 local ids=hrns.decode(host.read('cloud-drive-ids.json'))
 return hrns.tools.drive_upload.run({action='drive',folder_id='invoices',file_id=ids[1],path='invoice.pdf',
 name='invoice.pdf',content_type='application/pdf',upload_url='''+json.dumps(self.urls['storage']+'/upload/drive/v3/files?uploadType=multipart')+'''}) end}
hrns.tool {name='read_first',description='Read actual stored bytes and metadata',parameters=hrns.object({},{}),run=function()
 local id=hrns.decode(host.read('cloud-drive-ids.json'))[1]
 local out={}
 for _,suffix in ipairs({'?alt=media','?fields=id,name,parents'}) do
 local r=host.exec({'hrns-broker',hrns.encode({operation='read_back',action='drive',url='''+json.dumps(self.urls['storage']+'/drive/v3/files/')+'''..id..suffix})},5)
 assert(r.exit_code==0,r.stderr);table.insert(out,hrns.decode(r.stdout)) end return hrns.array(out) end}
hrns.tool {name='reconcile_first',description='Reconcile uploaded Drive file',
 parameters=hrns.object({name={type='string'},file_id={type='string'},path={type='string'}},{}),run=function(a)
 local id=hrns.decode(host.read('cloud-drive-ids.json'))[1]
 return hrns.tools.drive_reconcile_upload.run({action='drive',file_id=a.file_id or id,path=a.path or 'invoice.pdf',
 name=a.name or 'invoice.pdf',folder_id='invoices',api_url='''+json.dumps(self.urls['storage']+'/drive/v3/files')+'''}) end}
''')
        self.run_worker([call('prepare_ids',{}),call('upload_first',{}),call('upload_first',{}),
            call('reconcile_first',{}),call('reconcile_first',{'name':'wrong.pdf'}),
            call('reconcile_first',{'file_id':'missing-id'}),
            call('reconcile_first',{'path':'different.pdf'}),call('read_first',{}),
            dict(role='assistant',content='Observed results.')])
        self.assertEqual(len(self.store.state['files']),1)
        saved=next(iter(self.store.state['files'].values()))
        self.assertEqual(saved['data'],b'%PDF-binary\x00\xff')
        self.assertEqual(saved['metadata']['parents'],['invoices'])
        events=[json.loads(x) for x in (self.root/'.hrns/main.jsonl').read_text().splitlines()]
        uploads=[json.loads(x['result']) for x in events if x.get('type')=='tool_end' and x.get('name')=='upload_first']
        self.assertEqual(uploads[1]['status'],409)
        reconciled=[json.loads(x['result']) for x in events if x.get('type')=='tool_end' and x.get('name')=='reconcile_first']
        self.assertTrue(reconciled[0]['verified'],reconciled)
        self.assertFalse(reconciled[1]['verified'],reconciled)
        self.assertFalse(reconciled[1]['name_match'])
        self.assertFalse(reconciled[2]['verified'],reconciled)
        self.assertEqual(reconciled[2]['media_status'],404)
        self.assertFalse(reconciled[3]['verified'],reconciled)
        self.assertFalse(reconciled[3]['sha256_match'])
        self.assertEqual(len(self.store.state['uploaded_ids']),1)
        self.assertEqual(self.store.state['refreshes'],1)
        self.assertTrue(any('?alt=media' in r['path'] and r['status']==200 for r in self.store.state['readbacks']))

    def test_id_mismatch_is_unknown_and_not_retried(self):
        self.store.state['wrong_returned_id']=True
        self.recipe.write_text(self.recipe.read_text()+'''
hrns.tool {name='upload_first',description='Upload to allocated ID',parameters=hrns.object({},{}),run=function()
 return hrns.tools.drive_upload.run({action='drive',folder_id='invoices',file_id=hrns.decode(host.read('cloud-drive-ids.json'))[1],
 path='download-job.json',name='job.json',content_type='application/json',upload_url='''+json.dumps(self.urls['storage']+'/upload/drive/v3/files?uploadType=multipart')+'''}) end}
''')
        self.run_worker([call('prepare_ids',{}),call('upload_first',{}),dict(role='assistant',content='Observed mismatch.')])
        self.assertEqual(len(self.store.state['uploaded_ids']),1)
        events=[json.loads(x) for x in (self.root/'.hrns/main.jsonl').read_text().splitlines()]
        result=next(json.loads(x['result']) for x in events if x.get('type')=='tool_end' and x.get('name')=='upload_first')
        self.assertTrue(result['outcome_unknown'])
        self.assertIn('differs',result['error'])

    def test_duplicate_generated_ids_are_rejected(self):
        self.store.state['duplicate_ids_response']=True
        self.run_worker([call('drive_generate_ids',dict(action='drive',count=2,
            api_url=self.urls['storage']+'/drive/v3/files/generateIds')),dict(role='assistant',content='Observed invalid response.')])
        self.assertEqual(self.store.state['files'],{})
        events=[json.loads(x) for x in (self.root/'.hrns/main.jsonl').read_text().splitlines()]
        result=next(json.loads(x['result']) for x in events if x.get('type')=='tool_end' and x.get('name')=='drive_generate_ids')
        self.assertIn('duplicate',result['error'])

    def test_s3_create_reconciles_operation_after_lost_response_without_replay(self):
        self.recipe.write_bytes((ROOT/'recipes/s3_upload.lua').read_bytes())
        data=b'DUCKDB\x00conditional-create'
        (self.root/'database.duckdb').write_bytes(data)
        (self.root/'other.duckdb').write_bytes(b'wrong bytes')
        url=self.urls['storage']+'/reports/conditional.duckdb'
        self.recipe.write_text(self.recipe.read_text()+'''
hrns.tool{name='create_bound',description='Create once',parameters=hrns.object({},{}),run=function()
 local r=hrns.tools.s3_create.run({action='s3',url='''+json.dumps(url)+''',path='database.duckdb'})
 host.write('create-observation.json',hrns.encode(r));return r end}
hrns.tool{name='reconcile_bound',description='Read evidence',parameters=hrns.object({path={type='string'},url={type='string'},wrong={type='boolean'},action={type='string'}},{}),run=function(a)
 local r=hrns.decode(host.read('create-observation.json'))
 return hrns.tools.s3_reconcile_create.run({action=a.action or 's3',url=a.url or '''+json.dumps(url)+''',
  path=a.path or 'database.duckdb',operation_id=a.wrong and r.operation_id:sub(1,32)..':999' or r.operation_id}) end}
hrns.tool{name='spoof_metadata',description='Negative control',parameters=hrns.object({},{}),run=function()
 local base={operation='s3_request',action='s3',method='PUT',url='''+json.dumps(url)+''',body_file='database.duckdb',headers={['X-Amz-Meta-Hrns-Operation']='forged'}}
 local r=host.exec({'hrns-broker',hrns.encode(base)},10);assert(r.exit_code~=0)
 base.operation='s3_create';base.headers={};base.url=base.url..'?acl'
 r=host.exec({'hrns-broker',hrns.encode(base)},10);assert(r.exit_code~=0)
 base.url='''+json.dumps(url)+''';base.headers={['x-amz-copy-source']='/other'}
 r=host.exec({'hrns-broker',hrns.encode(base)},10);assert(r.exit_code~=0)
 return {refused=true} end}
''')
        self.store.state['drop_s3_create_response']=True
        self.run_worker([call('create_bound',{}),dict(role='assistant',content='Create response was lost.')])
        original=json.loads((self.root/'create-observation.json').read_text())
        self.assertTrue(original['outcome_unknown'],original)
        operation=original['operation_id']
        self.assertEqual(self.store.state['s3_operations']['reports/conditional.duckdb'],operation)
        journal=json.loads((self.root/'.hrns/native-actions.record').read_text())
        self.assertEqual(journal['current']['write_intent']['payload_sha256'],hashlib.sha256(data).hexdigest())
        self.assertEqual(journal['current']['write_intent']['target_sha256'],hashlib.sha256(url.encode()).hexdigest())
        self.run_worker([call('reconcile_bound',{}),call('spoof_metadata',{}),
            call('s3_create',dict(action='s3',url=url,path='other.duckdb')),
            call('reconcile_bound',{}),call('reconcile_bound',dict(wrong=True)),
            call('reconcile_bound',dict(path='other.duckdb')),
            call('reconcile_bound',dict(url=self.urls['storage']+'/reports/absent.duckdb')),
            call('reconcile_bound',dict(action='drive')),
            dict(role='assistant',content='Read observations; no write was replayed.')])
        events=[json.loads(x) for x in (self.root/'.hrns/main.jsonl').read_text().splitlines()]
        results=[json.loads(x['result']) for x in events if x.get('type')=='tool_end' and x.get('name')=='reconcile_bound']
        self.assertEqual([r['verified'] for r in results],[True,True,False,False,False,False],results)
        self.assertEqual(results[0]['state'],'observed_applied')
        self.assertEqual(results[2]['state'],'unknown')
        self.assertEqual(results[-1]['state'],'unknown')
        self.assertEqual(results[4]['state'],'unknown')
        self.assertEqual(self.store.state['refreshes'],0)
        self.assertTrue(all(r['automatic_replay'] is False for r in results))
        creates=[json.loads(x['result']) for x in events if x.get('type')=='tool_end' and x.get('name')=='s3_create']
        self.assertEqual(creates[-1]['status'],412)
        self.assertFalse(creates[-1]['created'])
        puts=[r for r in self.store.state['s3_requests'] if r['method']=='PUT']
        self.assertEqual(len(puts),2) # original + explicit conflict; no retry/spoof
        self.assertTrue(all(r['valid'] and r['if_none_match']=='*' for r in puts))
        self.assertTrue(all({'if-none-match','x-amz-meta-hrns-operation'}<=set(r['signed_headers']) for r in puts))
        self.assertEqual(self.store.state['s3']['reports/conditional.duckdb'],data)
        self.assertEqual(self.store.state['s3_operations']['reports/conditional.duckdb'],operation)
        self.store.state['s3_operations']['reports/conditional.duckdb']='f'*32+':1'
        self.run_worker([call('reconcile_bound',{}),dict(role='assistant',content='Conflicting operation metadata.')])
        events=[json.loads(x) for x in (self.root/'.hrns/main.jsonl').read_text().splitlines()]
        observed=[json.loads(x['result']) for x in events if x.get('type')=='tool_end' and x.get('name')=='reconcile_bound'][-1]
        self.assertEqual(observed['state'],'conflict')
        self.assertFalse(observed['verified'])
        del self.store.state['s3']['reports/conditional.duckdb']
        self.run_worker([call('reconcile_bound',{}),dict(role='assistant',content='Object absence is not replay authority.')])
        events=[json.loads(x) for x in (self.root/'.hrns/main.jsonl').read_text().splitlines()]
        observed=[json.loads(x['result']) for x in events if x.get('type')=='tool_end' and x.get('name')=='reconcile_bound'][-1]
        self.assertEqual(observed['status'],404)
        self.assertEqual(observed['state'],'unknown')
        self.assertFalse(observed['automatic_replay'])
        self.assertEqual([r['method'] for r in self.store.state['s3_requests']],['PUT','GET','PUT','GET','GET','GET'])
        journal=json.loads((self.root/'.hrns/native-actions.record').read_text())
        self.assertTrue(any(row['sequence']==original['action_receipt']['last_sequence']
                            for row in journal['unknown_operations']))

    def test_s3_write_intent_history_reconciles_older_unknown_and_known_creates(self):
        self.recipe.write_bytes((ROOT/'recipes/s3_upload.lua').read_bytes())
        for number in (1,2,3):(self.root/f'source-{number}.bin').write_bytes(f'object-{number}'.encode())
        prefix=self.urls['storage']+'/reports/archive-'
        self.recipe.write_text(self.recipe.read_text()+'''
hrns.tool{name='create_archived',description='Create numbered object',parameters=hrns.object({number={type='integer'}},{'number'}),run=function(a)
 local r=hrns.tools.s3_create.run({action='s3',url='''+json.dumps(prefix)+'''..a.number,
  path='source-'..a.number..'.bin'});host.write('op-'..a.number..'.json',hrns.encode(r));return r end}
hrns.tool{name='read_archived',description='Read numbered operation',parameters=hrns.object({number={type='integer'}},{'number'}),run=function(a)
 local r=hrns.decode(host.read('op-'..a.number..'.json'))
 return hrns.tools.s3_reconcile_create.run({action='s3',url='''+json.dumps(prefix)+'''..a.number,
  path='source-'..a.number..'.bin',operation_id=r.operation_id}) end}
hrns.tool{name='status_archived',description='Read historical observation',parameters=hrns.object({number={type='integer'}},{'number'}),run=function(a)
 local r=hrns.decode(host.read('op-'..a.number..'.json'))
 return hrns.tools.s3_operation_status.run({action='s3',operation_id=r.operation_id}) end}
hrns.tool{name='forge_observation',description='Negative control',parameters=hrns.object({},{}),run=function()
 local r=hrns.decode(host.read('op-1.json'))
 local ok,result=pcall(host.exec,{'hrns-broker',hrns.encode({operation='s3_operation_status',action='s3',operation_id=r.operation_id,verified=true})},10)
 return {refused=not ok or result.exit_code~=0} end}
''')
        self.store.state['drop_s3_create_response']=True
        self.run_worker([call('create_archived',dict(number=1)),dict(role='assistant',content='First response lost.')])
        record_path=self.root/'.hrns/native-actions.record'
        legacy=json.loads(record_path.read_text());legacy.pop('write_intents')
        record_path.write_text(json.dumps(legacy)) # previous current/last_unknown-only format
        self.run_worker([call('create_archived',dict(number=2)),dict(role='assistant',content='Second response lost.')])
        first=json.loads((self.root/'op-1.json').read_text())
        self.assertTrue(first['outcome_unknown'])
        self.store.state['drop_s3_create_response']=False
        self.run_worker([call('create_archived',dict(number=3)),
            call('s3_reconcile_upload',dict(action='s3',url=prefix+'2',path='source-2.bin')),
            dict(role='assistant',content='Known write and later read.')])
        journal=json.loads((self.root/'.hrns/native-actions.record').read_text())
        self.assertNotEqual(first['action_receipt']['last_sequence'],journal['current']['sequence'])
        self.assertNotEqual(first['action_receipt']['last_sequence'],journal['last_unknown']['sequence'])
        self.assertEqual(len(journal['write_intents']),3)
        before=json.loads(json.dumps(journal['write_intents']))
        self.run_worker([call('read_archived',dict(number=1)),call('read_archived',dict(number=2)),
            call('read_archived',dict(number=3)),dict(role='assistant',content='All retained intents observed.')])
        events=[json.loads(x) for x in (self.root/'.hrns/main.jsonl').read_text().splitlines()]
        reads=[json.loads(x['result']) for x in events if x.get('type')=='tool_end' and x.get('name')=='read_archived']
        self.assertEqual([r['verified'] for r in reads],[True,True,True],reads)
        self.assertTrue(all(r['automatic_replay'] is False for r in reads))
        journal=json.loads((self.root/'.hrns/native-actions.record').read_text())
        self.assertEqual(journal['write_intents'],before)
        self.assertEqual(len(journal['unknown_operations']),2)
        self.assertEqual(sum(r['method']=='PUT' for r in self.store.state['s3_requests']),3)
        self.assertTrue(all(r['valid'] for r in self.store.state['s3_requests']))
        observation_path=self.root/'.hrns/native-action-observations.record'
        stored=json.loads(observation_path.read_text())
        self.assertEqual(len(stored['observations']),3)
        self.assertTrue(all(row['state']=='observed_applied' for row in stored['observations']))
        persisted=observation_path.read_bytes();requests=len(self.store.state['s3_requests'])
        self.run_worker([call('status_archived',dict(number=1)),call('status_archived',dict(number=2)),
            call('status_archived',dict(number=3)),call('forge_observation',{}),dict(role='assistant',content='Historical evidence is not fresh authority.')])
        self.assertEqual(observation_path.read_bytes(),persisted)
        self.assertEqual(len(self.store.state['s3_requests']),requests)
        events=[json.loads(x) for x in (self.root/'.hrns/main.jsonl').read_text().splitlines()]
        cached=[json.loads(x['result']) for x in events if x.get('type')=='tool_end' and x.get('name')=='status_archived']
        self.assertTrue(all(r['state']=='observed_applied' and r['fresh'] is False
                            and r['policy_matches'] is True and r['automatic_replay'] is False for r in cached))
        forged=[json.loads(x['result']) for x in events if x.get('type')=='tool_end' and x.get('name')=='forge_observation'][-1]
        self.assertTrue(forged['refused'])
        self.store.state['s3_operations']['reports/archive-1']='f'*32+':1'
        del self.store.state['s3']['reports/archive-2']
        self.run_worker([call('read_archived',dict(number=1)),call('read_archived',dict(number=2)),
            dict(role='assistant',content='New negative evidence replaces older success.')])
        self.run_worker([call('status_archived',dict(number=1)),call('status_archived',dict(number=2)),
            dict(role='assistant',content='Conflict and unknown persisted.')])
        observed=json.loads(observation_path.read_text())['observations']
        self.assertEqual([row['state'] for row in observed],['conflict','unknown','observed_applied'])
        events=[json.loads(x) for x in (self.root/'.hrns/main.jsonl').read_text().splitlines()]
        cached=[json.loads(x['result']) for x in events if x.get('type')=='tool_end' and x.get('name')=='status_archived']
        self.assertEqual([r['state'] for r in cached[-2:]],['conflict','unknown'])
        # Simulate a valid near-full durable journal. Capacity refusal must not
        # evict an older intent, change journal bytes, or reach the service.
        capacity=json.loads(record_path.read_text())
        def compact(value):return json.dumps(value,separators=(',',':'))
        while len(capacity['write_intents'])<32:
            candidate=json.loads(json.dumps(capacity));candidate['sequence']+=1
            row=json.loads(json.dumps(candidate['write_intents'][-1]));row['sequence']=candidate['sequence']
            candidate['write_intents'].append(row)
            candidate['current']['sequence']=candidate['sequence']
            if len(compact(candidate).encode())>8192:break
            capacity=candidate
        self.assertLess(len(capacity['write_intents']),32)
        record_path=self.root/'.hrns/native-actions.record';raw=compact(capacity);record_path.write_text(raw)
        requests=len(self.store.state['s3_requests'])
        self.run_worker([call('create_archived',dict(number=3)),dict(role='assistant',content='Capacity refused before sending.')])
        self.assertEqual(len(self.store.state['s3_requests']),requests)
        self.assertEqual(record_path.read_text(),raw)
        refused=json.loads((self.root/'op-3.json').read_text())
        self.assertIn('journal exceeds bound',refused['error'])
        self.assertFalse(refused['outcome_unknown'])
        corrupt=json.loads(observation_path.read_text());corrupt['journal_id']='f'*32
        corrupt_bytes=compact(corrupt);observation_path.write_text(corrupt_bytes)
        fixture=self.base/'bad-observation.json'
        fixture.write_text(json.dumps([call('s3_reconcile_upload',dict(action='s3',url=prefix+'3',path='source-3.bin')),
            dict(role='assistant',content='Must refuse before this request.')]))
        result=subprocess.run([str(BIN),'--preset','full','--root',str(self.root),*PIPELINE,'--config',str(self.config),
            '--plugin',str(self.recipe),'--fixture',str(fixture),'-p','Inspect recovery'],
            env=dict(PATH='',HOME=str(self.base)),capture_output=True,timeout=10)
        self.assertNotEqual(result.returncode,0)
        self.assertIn(b'observation journal identity mismatch',result.stderr)
        self.assertEqual(len(self.store.state['s3_requests']),requests)
        self.assertEqual(observation_path.read_text(),corrupt_bytes)

    def test_s3_upload_readback_reconciles_exact_bytes_without_replay(self):
        self.recipe.write_bytes((ROOT/'recipes/s3_upload.lua').read_bytes())
        (self.root/'database.duckdb').write_bytes(b'DUCKDB\x00expected')
        (self.root/'other.duckdb').write_bytes(b'DUCKDB\x00changed')
        url=self.urls['storage']+'/reports/reconcile.duckdb'
        self.run_worker([call('s3_upload',dict(action='s3',url=url,path='database.duckdb')),
            call('s3_reconcile_upload',dict(action='s3',url=url,path='database.duckdb')),
            call('s3_reconcile_upload',dict(action='s3',url=url,path='other.duckdb')),
            call('s3_reconcile_upload',dict(action='s3',url=self.urls['storage']+'/reports/missing.duckdb',
                path='database.duckdb')),dict(role='assistant',content='Observed S3 results.')])
        events=[json.loads(x) for x in (self.root/'.hrns/main.jsonl').read_text().splitlines()]
        results=[json.loads(x['result']) for x in events
                 if x.get('type')=='tool_end' and x.get('name')=='s3_reconcile_upload']
        self.assertEqual([r['verified'] for r in results],[True,False,False],results)
        self.assertEqual(results[2]['status'],404)
        self.assertEqual(self.store.state['s3']['reports/reconcile.duckdb'],b'DUCKDB\x00expected')
        self.assertEqual([r['method'] for r in self.store.state['s3_requests']],['PUT','GET','GET','GET'])
        self.assertTrue(all(r['valid'] for r in self.store.state['s3_requests']))

    def pipeline_with_s3_effect(self, stored):
        source=b'DUCKDB\x00pipeline'
        (self.root/'database.duckdb').write_bytes(source)
        self.store.state['s3']['reports/pipeline.duckdb']=stored
        url=self.urls['storage']+'/reports/pipeline.duckdb'
        spec=dict(id='remote-gate',output_prefix='runs',steps=[
            dict(id='upload',objective='Complete the upload step.',preset='minimum',
                 inputs=[dict(**{'from':'database.duckdb'},to='input.duckdb')],outputs=[],
                 external_effects=[dict(kind='s3',action='s3',url=url,input='input.duckdb')]),
            dict(id='suffix',objective='Complete only after remote verification.',preset='minimum',
                 outputs=[])] )
        (self.root/'remote-pipeline.json').write_text(json.dumps(spec))
        self.recipe.write_text(self.recipe.read_text()+'''\nhrns.on('pipeline_step',function(event)
 if event.step=='upload' and event.status=='completed' then
  host.write('remote-checkpoint.json',host.read(event.report)) end end)\n''')
        self.run_worker([call('run_pipeline',{'specification':'remote-pipeline.json'}),
            finish(),finish(),finish(),dict(role='assistant',content='Observed pipeline result.')])
        reports=list((self.root/'runs').glob('*/report.json'))
        self.assertEqual(len(reports),1)
        return json.loads(reports[0].read_text())

    def test_tui_autostart_notification_recovers_native_s3_without_new_task_prompt(self):
        self.check_tui_autostart_native_recovery(False)

    def test_tui_autostart_notification_blocks_conflicting_native_s3_operation(self):
        self.check_tui_autostart_native_recovery(True)

    def check_tui_autostart_native_recovery(self, conflict):
        data=b'tui-automatic-native-recovery'
        (self.root/'database.duckdb').write_bytes(data)
        objective='Finish after verified recovery.'
        spec=dict(id='auto-native',output_prefix='runs',steps=[
            dict(id='upload',objective='Create once.',
                 inputs=[dict(**{'from':'database.duckdb'},to='input.duckdb')],
                 native_effect=dict(kind='s3_create',action='s3',
                     url=self.urls['storage']+'/reports/auto-native.duckdb',input='input.duckdb')),
            dict(id='suffix',objective=objective,preset='minimum',outputs=[])])
        (self.root/'auto-native.json').write_text(json.dumps(spec))
        self.store.state['drop_s3_create_response']=True
        queue=self.base/'auto-native-queue'
        initial='Run the saved pipeline and recover any uncertain publication.'
        final='Observed blocked recovery.' if conflict else 'Verified automatic recovery complete.'
        errors=[];requests=[];originals=[];test=self
        class Model(http.server.BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                try:
                    request=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                    messages=request['messages']
                    # Runtime appends system boundary/context notes after tool
                    # results. Route by conversation role, not wire tail alone.
                    last=next(m for m in reversed(messages) if m['role']!='system')
                    user=next((m.get('content','') for m in reversed(messages) if m['role']=='user'),'')
                    tool=last.get('tool_call_id') if last['role']=='tool' else None
                    requests.append(dict(last_role=last['role'],tool=tool,
                        automatic=user.startswith('Automatic hrns queue completion')))
                    if tool=='tool_discover':
                        response=call('queue_pipeline',dict(id='auto-original',specification='auto-native.json'))
                    elif tool in ('queue_pipeline','queue_pipeline_resume'):
                        response=dict(role='assistant',content='Queued the declared job.')
                    elif user.startswith('Automatic hrns queue completion'):
                        content=user.split('Persisted result summaries:\n',1)[1]
                        summaries,_=json.JSONDecoder().raw_decode(content)
                        summary=summaries[0] if isinstance(summaries,list) else summaries
                        if summary['id']=='auto-original':
                            receipt=summary['pipeline_recovery_receipt']
                            test.assertEqual(receipt['native_effect_readback_steps'],['upload'])
                            path=receipt['source_report'];raw=(test.root/path).read_bytes()
                            test.assertEqual([r['status'] for r in json.loads(raw)['steps']],['unknown','pending'])
                            originals.append((path,raw))
                            if conflict:test.store.state['s3_operations']['reports/auto-native.duckdb']='f'*32+':999'
                            response=call('queue_pipeline_resume',dict(id='auto-recovery',report=path))
                        else:
                            test.assertEqual(summary['id'],'auto-recovery')
                            test.assertEqual(summary['pipeline_outcome'],'blocked' if conflict else 'completed')
                            response=dict(role='assistant',content=final)
                    elif user==initial:
                        response=call('tool_discover',dict(query='pipeline'))
                    else:
                        test.assertIn(objective,user)
                        response=finish()
                    if 'choices' not in response:
                        response=dict(choices=[dict(message=response,finish_reason='stop')],usage=dict(total_tokens=1))
                    body=json.dumps(response).encode()
                    self.send_response(200);self.send_header('Content-Type','application/json')
                    self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
                except Exception as error:
                    errors.append(str(error));self.send_error(500)
        model=http.server.ThreadingHTTPServer(('127.0.0.1',0),Model)
        thread=threading.Thread(target=model.serve_forever,daemon=True);thread.start()
        self.addCleanup(model.server_close);self.addCleanup(model.shutdown)
        config=json.loads(self.config.read_text())
        config.update(model='local-native-control',base_url=f'http://127.0.0.1:{model.server_port}/v1')
        self.config.write_text(json.dumps(config))
        terminal=Terminal(self.root,None,(*PIPELINE,'--config',str(self.config),'--queue',str(queue)),binary=BIN)
        daemon_pid=None
        try:
            terminal.wait('常時稼働親を起動し')
            until=time.monotonic()+5
            while time.monotonic()<until:
                lines=subprocess.check_output(['ps','-axo','pid=,command='],text=True).splitlines()
                matches=[int(line.strip().split(None,1)[0]) for line in lines
                    if str(queue) in line and '--daemon' in line and 'hrns' in line]
                if len(matches)==1:daemon_pid=matches[0];break
                time.sleep(.05)
            self.assertIsNotNone(daemon_pid)
            terminal.send(initial+'\r')
            try:terminal.wait(final,seconds=35)
            except AssertionError as error:
                raise AssertionError(str(error)+'; model_errors='+str(errors)+'; requests='+str(requests)) from error
            until=time.monotonic()+10
            while time.monotonic()<until:
                saved=[json.loads(line) for line in (self.root/'.hrns/main.jsonl').read_text().splitlines()]
                completed=[row for row in saved if row.get('type')=='done']
                if len(completed)==3:break
                if select.select([terminal.master],[],[],.05)[0]:terminal.data+=os.read(terminal.master,65536)
            self.assertEqual(len(completed),3,completed)
            self.assertTrue(all(row.get('status') in ('answered','completed') for row in completed),completed)
            # Successful workers intentionally have no tui_worker_exit event.
            self.assertFalse(any(row.get('type')=='tui_worker_exit' for row in saved))
            self.assertEqual(errors,[],requests)
            self.assertEqual(len(originals),1)
            path,original=originals[0]
            events=[json.loads(line) for line in (self.root/'.hrns/main.jsonl').read_text().splitlines()]
            prompts=[row['text'] for row in events if row.get('type')=='user']
            automatic=[text for text in prompts if text.startswith('Automatic hrns queue completion')]
            self.assertEqual(len(automatic),2,prompts)
            self.assertEqual([text for text in prompts if not text.startswith('Automatic hrns queue completion')],[initial])
            jobs=json.loads((queue/'.hrns/queue.record').read_text())['jobs']
            self.assertEqual(len(jobs),2)
            self.assertEqual(next(row for row in jobs if row['id']=='auto-original')['pipeline_outcome'],'failed')
            self.assertEqual([r['method'] for r in self.store.state['s3_requests']],['PUT','GET'])
            resumed=json.loads((self.root/path).read_text())
            if conflict:
                self.assertEqual((self.root/path).read_bytes(),original)
                self.assertFalse((self.root/resumed['run']/'resume-1-before.json').exists())
            else:
                self.assertEqual(resumed['status'],'completed')
                self.assertEqual((self.root/resumed['run']/'resume-1-before.json').read_bytes(),original)
            terminal.send('/quit\r');self.assertEqual(terminal.finish(),0)
            self.assertTrue(json.loads(terminal.restored.read_text()))
            exposed=terminal.data+b''.join(p.read_bytes() for p in self.root.rglob('*') if p.is_file())
            self.assertFalse(any(value.encode() in exposed for value in self.values.values()))
        finally:
            terminal.close()
            if daemon_pid is not None:
                command=subprocess.run(['ps','-p',str(daemon_pid),'-o','command='],capture_output=True,text=True).stdout
                if '--daemon' in command and str(queue) in command:
                    os.kill(daemon_pid,signal.SIGTERM)
                    until=time.monotonic()+8
                    while time.monotonic()<until:
                        command=subprocess.run(['ps','-p',str(daemon_pid),'-o','command='],capture_output=True,text=True).stdout
                        if '--daemon' not in command:break
                        time.sleep(.05)
                    else:self.fail('owned autostart daemon did not terminate')

    def test_tui_report_recovers_actual_s3_response_loss_through_queued_parent(self):
        data=b'tui-native-response-loss'
        (self.root/'database.duckdb').write_bytes(data)
        spec=dict(id='tui-native',output_prefix='runs',steps=[
            dict(id='upload',objective='Create the declared object once.',
                 inputs=[dict(**{'from':'database.duckdb'},to='input.duckdb')],
                 native_effect=dict(kind='s3_create',action='s3',
                     url=self.urls['storage']+'/reports/tui-native.duckdb',input='input.duckdb')),
            dict(id='suffix',objective='Finish only after verification.',preset='minimum',outputs=[])])
        (self.root/'tui-native.json').write_text(json.dumps(spec))
        self.store.state['drop_s3_create_response']=True
        self.run_worker([call('run_pipeline',{'specification':'tui-native.json'}),
            dict(role='assistant',content='Retained the uncertain create.')])
        paths=list((self.root/'runs').glob('*/report.json'));self.assertEqual(len(paths),1)
        original=paths[0].read_bytes();report=json.loads(original);path=report['run']+'/report.json'
        self.assertEqual([r['status'] for r in report['steps']],['unknown','pending'])
        fixture=self.base/'tui-recovery-fixture.json';fixture.write_text(json.dumps([finish()]))
        queue=self.base/'tui-recovery-queue'
        terminal=Terminal(self.root,fixture,(*PIPELINE,'--config',str(self.config),'--queue',str(queue),
            '--no-queue-autostart'),binary=BIN)
        try:
            terminal.wait('| C:');terminal.send('/pipeline --report '+path+'\r')
            terminal.wait('r reconcile and resume');mark=len(terminal.data)
            terminal.send('r');terminal.wait('を投入しました',mark)
            jobs=json.loads((queue/'.hrns/queue.record').read_text())['jobs']
            self.assertEqual(len(jobs),1);job=jobs[0]
            self.assertEqual(job['pipeline_resume'],path)
            self.assertEqual(job['input_bindings'][path]['sha256'],hashlib.sha256(original).hexdigest())
            self.assertEqual([r['method'] for r in self.store.state['s3_requests']],['PUT'])
            parent=subprocess.run([str(BIN),'--daemon',str(queue),'--root',str(self.root),
                *PIPELINE,'--config',str(self.config),'--fixture',str(fixture),'--daemon-wakes','1'],
                env=dict(PATH='',HOME=str(self.base)),capture_output=True,timeout=30)
            self.assertEqual(parent.returncode,0,parent.stderr)
            outcome=json.loads(subprocess.check_output([str(BIN),'queue',str(queue),'result',job['id']]))
            self.assertEqual(outcome['pipeline_outcome'],'completed',outcome)
            resumed=json.loads(paths[0].read_text())
            self.assertEqual([r['status'] for r in resumed['steps']],['completed','completed'])
            self.assertEqual(resumed['steps'][0]['invocation_id'],report['steps'][0]['invocation_id'])
            self.assertEqual((self.root/report['run']/'resume-1-before.json').read_bytes(),original)
            self.assertEqual([r['method'] for r in self.store.state['s3_requests']],['PUT','GET'])
            self.assertEqual(self.store.state['s3']['reports/tui-native.duckdb'],data)
            mark=len(terminal.data);terminal.send('\x1b');terminal.wait('| C:',mark)
            terminal.send('/quit\r')
            self.assertEqual(terminal.finish(),0)
            self.assertTrue(json.loads(terminal.restored.read_text()))
            exposed=terminal.data+parent.stdout+parent.stderr+b''.join(
                p.read_bytes() for p in self.root.rglob('*') if p.is_file())
            sensitive=[*self.values.values(),(self.base/'certs/client.key').read_text()]
            self.assertFalse(any(value.encode() in exposed for value in sensitive))
        finally:terminal.close()

    def test_web_saves_and_queues_native_s3_step_without_executing_during_validation(self):
        data=b'web-native-create'
        (self.root/'database.duckdb').write_bytes(data)
        spec=dict(id='web-native',output_prefix='runs',steps=[dict(
            id='publish',objective='Create the declared object.',
            inputs=[dict(**{'from':'database.duckdb'},to='input.duckdb')],
            native_effect=dict(kind='s3_create',action='s3',
                url=self.urls['storage']+'/reports/web-native.duckdb',input='input.duckdb'))])
        queue=self.base/'web-native-queue'
        web=Server(self.base,[],binary=BIN,extra=[*PIPELINE,'--config',str(self.config),
            '--no-queue-autostart','--web-queue',str(queue)])
        try:
            bad=copy.deepcopy(spec);bad['steps'][0]['native_effect']['action']='drive'
            code,_,_=web.request('/api/pipeline',dict(path='bad.json',specification=bad,sha256=None))
            self.assertNotEqual(code,200)
            self.assertFalse((self.root/'bad.json').exists())
            saved=web.api('/api/pipeline',dict(path='web-native.json',specification=spec,sha256=None))
            read=web.api('/api/pipeline?path=web-native.json')
            self.assertIsNone(read['validation_error'])
            self.assertEqual(read['specification']['steps'][0]['native_effect'],spec['steps'][0]['native_effect'])
            queued=web.api('/api/pipeline/queue',dict(id='web-native',path='web-native.json',sha256=saved['sha256']))
            self.assertTrue(queued['queued'])
            self.assertEqual(self.store.state['s3_requests'],[],'validation or queueing dispatched an effect')
        finally:web.close()
        result=subprocess.run([str(BIN),'--daemon',str(queue),'--root',str(self.root),
            *PIPELINE,'--config',str(self.config),'--fixture',str(web.fixture),'--daemon-wakes','1'],
            env=dict(PATH='',HOME=str(self.base)),capture_output=True,timeout=30)
        self.assertEqual(result.returncode,0,result.stderr)
        outcome=json.loads(subprocess.check_output([str(BIN),'queue',str(queue),'result','web-native']))
        self.assertEqual(outcome['pipeline_outcome'],'completed',outcome)
        self.assertEqual(outcome['usage']['requests'],0)
        self.assertEqual([r['method'] for r in self.store.state['s3_requests']],['PUT','GET'])
        self.assertEqual(self.store.state['s3']['reports/web-native.duckdb'],data)

    def test_native_s3_pipeline_full_or_corrupt_journal_never_sends(self):
        self.run_worker([dict(role='assistant',content='Initialize the private broker.')])
        record_path=self.root/'.hrns/native-actions.record'
        record=json.loads(record_path.read_text());record['write_intents']=[]
        def compact(value):return json.dumps(value,separators=(',',':'))
        while len(record['write_intents'])<32:
            candidate=copy.deepcopy(record);candidate['sequence']+=1
            candidate['write_intents'].append(dict(sequence=candidate['sequence'],action='s3',
                delegation=None,write_intent=dict(kind='s3_conditional_create_v1',
                    target_sha256='a'*64,payload_sha256='b'*64,payload_bytes=1)))
            if len(compact(candidate).encode())>8192:break
            record=candidate
        raw=compact(record);record_path.write_text(raw)
        (self.root/'database.duckdb').write_bytes(b'capacity-control')
        spec=dict(id='native-capacity',output_prefix='runs',steps=[
            dict(id='upload',objective='Refuse before dispatch if evidence cannot be saved.',preset='minimum',
                 inputs=[dict(**{'from':'database.duckdb'},to='input.duckdb')],outputs=[],
                 native_effect=dict(kind='s3_create',action='s3',
                     url=self.urls['storage']+'/reports/capacity.duckdb',input='input.duckdb')),
            dict(id='suffix',objective='Must remain pending.',preset='minimum',outputs=[])])
        (self.root/'native-capacity.json').write_text(json.dumps(spec))
        self.run_worker([call('run_pipeline',{'specification':'native-capacity.json'}),
            dict(role='assistant',content='Capacity refusal retained.')])
        self.assertEqual(self.store.state['s3_requests'],[])
        self.assertEqual(record_path.read_text(),raw)
        reports=list((self.root/'runs').glob('*/report.json'));self.assertEqual(len(reports),1)
        report=json.loads(reports[0].read_text())
        self.assertEqual([row['status'] for row in report['steps']],['unknown','pending'])
        self.assertEqual(report['steps'][0]['native_observation']['state'],'not_sent')
        self.assertIn('bound',report['steps'][0]['native_observation']['error'])
        before=reports[0].read_bytes()
        for broken in ('{',compact(dict(record,version=999)), ' '*8193):
            with self.subTest(broken=broken[:30]):
                record_path.write_text(broken)
                fixture=self.base/'corrupt-fixture.json'
                fixture.write_text(json.dumps([call('resume_pipeline',{'report':report['run']+'/report.json'})]))
                result=subprocess.run([str(BIN),'--preset','full','--root',str(self.root),
                    *PIPELINE,'--config',str(self.config),'--plugin',str(self.recipe),'--fixture',str(fixture),
                    '-p','Must refuse corrupt private state.'],env=dict(PATH='',HOME=str(self.base)),
                    capture_output=True,timeout=10)
                self.assertNotEqual(result.returncode,0)
                self.assertEqual(record_path.read_text(),broken)
                self.assertEqual(reports[0].read_bytes(),before)
                self.assertEqual(self.store.state['s3_requests'],[])

    def test_native_s3_pipeline_expired_owner_cannot_accept_late_create(self):
        (self.root/'database.duckdb').write_bytes(b'native-expired-owner')
        spec=dict(id='native-expired',output_prefix='runs',steps=[
            dict(id='upload',objective='Create once within the owner grant.',preset='minimum',
                 inputs=[dict(**{'from':'database.duckdb'},to='input.duckdb')],outputs=[],
                 native_effect=dict(kind='s3_create',action='s3',
                     url=self.urls['storage']+'/reports/expired.duckdb',input='input.duckdb')),
            dict(id='suffix',objective='Must not start under the expired owner.',preset='minimum',outputs=[])])
        (self.root/'native-expired.json').write_text(json.dumps(spec))
        fixture=self.base/'owner-fixture.json'
        fixture.write_text(json.dumps([call('run_pipeline',{'specification':'native-expired.json'}),
            dict(role='assistant',content='Owner control ended.'),finish(),finish(),finish()]))
        queue=self.base/'owner-queue'
        self.store.state['pause_s3_create_response']=True
        daemon=subprocess.Popen([str(BIN),'--daemon',str(queue),'--root',str(self.root),
            *PIPELINE,'--config',str(self.config),'--plugin',str(self.recipe),'--fixture',str(fixture)],
            env=dict(PATH='',HOME=str(self.base)),stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        paused=False
        try:
            record=queue/'.hrns/queue.record';until=time.monotonic()+10
            while not record.exists() and time.monotonic()<until:
                self.assertIsNone(daemon.poll());time.sleep(.05)
            self.assertTrue(record.exists())
            job=self.base/'owner-job.json';job.write_text(json.dumps(dict(id='native-owner',prompt='Run the control.')))
            submitted=subprocess.run([str(BIN),'queue',str(queue),'enqueue',str(job)],capture_output=True,timeout=5)
            self.assertEqual(submitted.returncode,0,submitted.stderr)
            self.assertTrue(self.store.s3_create_applied.wait(15),'remote apply event not reached')
            reports=list((self.root/'runs').glob('*/report.json'));self.assertEqual(len(reports),1)
            before=json.loads(reports[0].read_text())
            self.assertEqual([r['status'] for r in before['steps']],['running','pending'])
            os.kill(daemon.pid,signal.SIGSTOP);paused=True
            workspace=json.loads(record.read_text())['workspace_id']
            status=subprocess.run([str(BIN),'coordinator-status',str(queue),workspace],capture_output=True,text=True,timeout=5)
            self.assertEqual(status.returncode,0,status.stderr)
            deadline=json.loads(status.stdout)['deadline_ms']
            while time.time_ns()//1_000_000<=deadline+250:time.sleep(.05)
            self.store.s3_create_release.set()
            os.kill(daemon.pid,signal.SIGCONT);paused=False
            # The expired owner is fenced: its job ends unknown and its PUT is never sent again. Since
            # c3ead3c3c the process does not exit; it takes a new generation, and (2afb08d) queues one
            # typed recovery job that reads the old effect back before running the pending tail.
            def result(name):
                found=subprocess.run([str(BIN),'queue',str(queue),'result',name],capture_output=True,text=True,timeout=5)
                return json.loads(found.stdout) if found.returncode==0 else None
            until=time.monotonic()+30;recovery=None
            while time.monotonic()<until:
                recovery=result('pipeline-recovery-1')
                if recovery and recovery['status'] not in ('queued','running'):break
                self.assertIsNone(daemon.poll());time.sleep(.2)
            self.assertIsNotNone(recovery,'no recovery job after the lease was lost')
            expired=result('native-owner')
            self.assertEqual(expired['status'],'unknown',expired)
            self.assertEqual(expired['owner_generation'],1)
            self.assertFalse(expired['automatic_replay'])
            self.assertTrue(expired['effects_may_have_occurred'])
            self.assertEqual(recovery['status'],'returned',recovery)
            self.assertEqual(recovery['owner_generation'],2)
            self.assertEqual(recovery['pipeline_resume'],before['run']+'/report.json')
            self.assertEqual(recovery['pipeline_outcome'],'completed',recovery)
            self.assertFalse(recovery['automatic_replay'])
            self.assertEqual([r['method'] for r in self.store.state['s3_requests']],['PUT','GET'])
            after=json.loads(reports[0].read_text())
            self.assertEqual(after['status'],'completed',after)
            self.assertEqual([r['status'] for r in after['steps']],['completed','completed'])
            observation=after['steps'][0]['native_observation']
            self.assertTrue(observation['verified'])
            self.assertEqual(observation['state'],'observed_applied')
            self.assertFalse(observation['automatic_replay'])
            self.assertEqual(after['steps'][0]['invocation_id'],before['steps'][0]['invocation_id'])
            saved=json.loads((self.root/after['run']/'resume-1-before.json').read_text())
            self.assertEqual([r['status'] for r in saved['steps']],['running','pending'])
            self.assertIsNone(daemon.poll())
        finally:
            self.store.state['pause_s3_create_response']=False;self.store.s3_create_release.set()
            if paused:os.kill(daemon.pid,signal.SIGCONT)
            if daemon.poll() is None:daemon.terminate()
            try:daemon.communicate(timeout=8)
            except subprocess.TimeoutExpired:daemon.kill();daemon.communicate(timeout=5)

    def test_native_s3_pipeline_sigkill_after_apply_resumes_only_pending_suffix(self):
        data=b'DUCKDB\x00native-killed-parent'
        (self.root/'database.duckdb').write_bytes(data)
        spec=dict(id='native-kill',output_prefix='runs',steps=[
            dict(id='upload',objective='Create the declared object once.',preset='minimum',
                 inputs=[dict(**{'from':'database.duckdb'},to='input.duckdb')],outputs=[],
                 native_effect=dict(kind='s3_create',action='s3',
                     url=self.urls['storage']+'/reports/killed.duckdb',input='input.duckdb')),
            dict(id='suffix',objective='Continue after verified recovery.',preset='minimum',outputs=[])])
        (self.root/'native-kill.json').write_text(json.dumps(spec))
        fixture=self.base/'kill-fixture.json'
        fixture.write_text(json.dumps([call('run_pipeline',{'specification':'native-kill.json'})]))
        self.store.state['pause_s3_create_response']=True
        process=subprocess.Popen([str(BIN),'--preset','full','--root',str(self.root),
            *PIPELINE,'--config',str(self.config),'--plugin',str(self.recipe),'--fixture',str(fixture),
            '-p','Execute the registered kill control.'],env=dict(PATH='',HOME=str(self.base)),
            stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            self.assertTrue(self.store.s3_create_applied.wait(20),'remote apply event not reached')
            self.assertIsNone(process.poll(),'parent exited before injected kill')
            reports=list((self.root/'runs').glob('*/report.json'))
            self.assertEqual(len(reports),1)
            report_path=reports[0];original=report_path.read_bytes();report=json.loads(original)
            self.assertEqual([r['status'] for r in report['steps']],['running','pending'])
            journal=json.loads((self.root/'.hrns/native-actions.record').read_text())
            operation=self.store.state['s3_operations']['reports/killed.duckdb']
            self.assertEqual(operation,report['action_journal_id']+':'+str(journal['sequence']))
            self.assertEqual(journal['current']['delegation']['invocation_id'],report['steps'][0]['invocation_id'])
            process.kill();stdout,stderr=process.communicate(timeout=10)
            self.assertEqual(process.returncode,-signal.SIGKILL)
            self.assertFalse(any(value.encode() in stdout+stderr for value in self.values.values()))
        finally:
            if process.poll() is None:process.kill();process.communicate(timeout=10)
            self.store.state['pause_s3_create_response']=False
            self.store.s3_create_release.set()
        self.run_worker([call('resume_pipeline',{'report':report['run']+'/report.json'}),
            finish(),finish(),dict(role='assistant',content='Recovered the pending suffix.')])
        resumed=json.loads(report_path.read_text())
        self.assertEqual(resumed['status'],'completed',resumed)
        self.assertEqual([r['status'] for r in resumed['steps']],['completed','completed'])
        self.assertEqual(resumed['steps'][0]['invocation_id'],report['steps'][0]['invocation_id'])
        self.assertEqual((self.root/report['run']/'resume-1-before.json').read_bytes(),original)
        self.assertEqual([r['method'] for r in self.store.state['s3_requests']],['PUT','GET'])
        self.assertEqual(self.store.state['s3']['reports/killed.duckdb'],data)
        self.assertEqual(resumed['steps'][0]['native_observation']['operation_id'],operation)

    def test_native_s3_pipeline_recovers_lost_response_without_replaying_create(self):
        data=b'DUCKDB\x00native-pipeline'
        (self.root/'database.duckdb').write_bytes(data)
        spec=dict(id='native-create',output_prefix='runs',steps=[
            dict(id='upload',objective='Create exactly this declared object.',preset='minimum',
                 inputs=[dict(**{'from':'database.duckdb'},to='input.duckdb')],outputs=[],
                 native_effect=dict(kind='s3_create',action='s3',
                     url=self.urls['storage']+'/reports/native.duckdb',input='input.duckdb')),
            dict(id='suffix',objective='Continue after fresh operation verification.',preset='minimum',outputs=[])])
        (self.root/'native-pipeline.json').write_text(json.dumps(spec))
        self.store.state['drop_s3_create_response']=True
        self.run_worker([call('run_pipeline',{'specification':'native-pipeline.json'}),
            dict(role='assistant',content='Retained uncertain create.')])
        reports=list((self.root/'runs').glob('*/report.json'))
        self.assertEqual(len(reports),1)
        report_path=reports[0]; original=report_path.read_bytes(); report=json.loads(original)
        self.assertEqual([r['status'] for r in report['steps']],['unknown','pending'],report)
        self.assertEqual([r['method'] for r in self.store.state['s3_requests']],['PUT'])
        operation=self.store.state['s3_operations']['reports/native.duckdb']
        for fault in ('operation_mismatch','missing_object','changed_input','changed_journal'):
            with self.subTest(fault=fault):
                if fault=='operation_mismatch':
                    self.store.state['s3_operations']['reports/native.duckdb']='f'*32+':999'
                elif fault=='missing_object':
                    del self.store.state['s3']['reports/native.duckdb']
                elif fault=='changed_input':
                    (self.root/'database.duckdb').write_bytes(b'changed')
                else:
                    changed=copy.deepcopy(report);changed['action_journal_id']='f'*32
                    report_path.write_text(json.dumps(changed))
                before=report_path.read_bytes()
                self.run_worker([call('resume_pipeline',{'report':report['run']+'/report.json'}),
                    dict(role='assistant',content='Retained blocked recovery.')])
                self.assertEqual(report_path.read_bytes(),before)
                events=[json.loads(x) for x in (self.root/'.hrns/main.jsonl').read_text().splitlines()]
                results=[json.loads(x['result']) for x in events if x.get('type')=='tool_end' and x.get('name')=='resume_pipeline']
                self.assertEqual(results[-1]['status'],'blocked',results[-1])
                self.assertEqual(len([r for r in self.store.state['s3_requests'] if r['method']=='PUT']),1)
                self.store.state['s3_operations']['reports/native.duckdb']=operation
                self.store.state['s3']['reports/native.duckdb']=data
                (self.root/'database.duckdb').write_bytes(data)
                report_path.write_bytes(original)
        self.run_worker([call('resume_pipeline',{'report':report['run']+'/report.json'}),
            finish(),finish(),dict(role='assistant',content='Observed verified continuation.')])
        resumed=json.loads(report_path.read_text())
        self.assertEqual(resumed['status'],'completed',resumed)
        self.assertEqual([r['status'] for r in resumed['steps']],['completed','completed'])
        self.assertTrue(resumed['steps'][0]['native_observation']['verified'])
        self.assertEqual((self.root/report['run']/'resume-1-before.json').read_bytes(),original)
        self.assertEqual(self.store.state['s3']['reports/native.duckdb'],data)
        self.assertEqual([r['method'] for r in self.store.state['s3_requests']],['PUT','GET','GET','GET'])
        self.assertEqual(resumed['steps'][0]['invocation_id'],report['steps'][0]['invocation_id'])

    def test_pipeline_remote_gate_allows_suffix_after_signed_readback(self):
        report=self.pipeline_with_s3_effect(b'DUCKDB\x00pipeline')
        self.assertEqual(report['status'],'completed',report)
        self.assertTrue(report['steps'][0]['external_effect_checks'][0]['verified'])
        observation=report['steps'][0]['external_effect_checks'][0]['readback_observation']
        self.assertEqual(observation['kind'],'native_action_observation_v1')
        self.assertEqual(observation['last_outcome'],'http_response_received')
        self.assertEqual(observation['http_status'],200)
        self.assertFalse(observation['automatic_replay'])
        self.assertEqual(report['steps'][1]['status'],'completed')
        self.assertEqual([r['method'] for r in self.store.state['s3_requests']],['GET'])

    def test_pipeline_remote_gate_blocks_suffix_on_mismatch(self):
        report=self.pipeline_with_s3_effect(b'DUCKDB\x00different')
        self.assertEqual(report['status'],'failed',report)
        self.assertEqual(report['steps'][0]['status'],'effect_unverified')
        self.assertFalse(report['steps'][0]['external_effect_checks'][0]['verified'])
        self.assertEqual(report['steps'][1]['status'],'pending')
        self.assertEqual([r['method'] for r in self.store.state['s3_requests']],['GET'])

    def test_pipeline_remote_gate_reconciles_then_resumes_pending_suffix(self):
        report=self.pipeline_with_s3_effect(b'DUCKDB\x00different')
        self.assertEqual(report['steps'][0]['status'],'effect_unverified')
        report_path=self.root/report['run']/'report.json'
        self.store.state['s3']['reports/pipeline.duckdb']=b'DUCKDB\x00pipeline'
        self.run_worker([call('resume_pipeline',{'report':report['run']+'/report.json'}),
            finish(),finish(),dict(role='assistant',content='Observed recovered pipeline.')])
        resumed=json.loads(report_path.read_text())
        self.assertEqual(resumed['status'],'completed',resumed)
        self.assertEqual(resumed['steps'][0]['status'],'completed')
        self.assertTrue(resumed['steps'][0]['external_effect_checks'][0]['verified'])
        self.assertEqual(resumed['steps'][1]['status'],'completed')
        self.assertEqual([r['method'] for r in self.store.state['s3_requests']],['GET','GET'])
        self.assertEqual(len(resumed['resumptions']),1)

    def test_pipeline_resume_rechecks_completed_remote_effect(self):
        report=self.pipeline_with_s3_effect(b'DUCKDB\x00pipeline')
        self.assertEqual(report['status'],'completed')
        report_path=self.root/'runs'/report['run'].split('/')[-1]/'report.json'
        checkpoint=(self.root/'remote-checkpoint.json').read_bytes()
        saved=json.loads(checkpoint)
        self.assertEqual(saved['steps'][0]['status'],'completed')
        self.assertEqual(saved['steps'][1]['status'],'pending')
        report_path.write_bytes(checkpoint)
        self.store.state['s3']['reports/pipeline.duckdb']=b'DUCKDB\x00changed-after-checkpoint'
        self.run_worker([call('resume_pipeline',{'report':report['run']+'/report.json'}),
            finish(),dict(role='assistant',content='Observed blocked resume.')])
        self.assertEqual(report_path.read_bytes(),checkpoint)
        events=[json.loads(x) for x in (self.root/'.hrns/main.jsonl').read_text().splitlines()]
        resumes=[json.loads(x['result']) for x in events if x.get('type')=='tool_end' and x.get('name')=='resume_pipeline']
        self.assertEqual(resumes[-1]['status'],'blocked',resumes)
        self.assertEqual(resumes[-1]['step'],'upload')
        self.assertFalse(resumes[-1]['external_effect_checks'][0]['verified'])
        self.assertEqual([r['method'] for r in self.store.state['s3_requests']],['GET','GET'])

    def test_pipeline_effect_rejects_non_signing_action_before_child(self):
        (self.root/'database.duckdb').write_bytes(b'database')
        spec=dict(id='bad-effect',output_prefix='runs',steps=[dict(
            id='upload',objective='This child must not start.',preset='minimum',
            inputs=[dict(**{'from':'database.duckdb'},to='input.duckdb')],outputs=[],
            external_effects=[dict(kind='s3',action='drive',
                url=self.urls['storage']+'/reports/bad.duckdb',input='input.duckdb')])])
        (self.root/'bad-pipeline.json').write_text(json.dumps(spec))
        self.run_worker([call('run_pipeline',{'specification':'bad-pipeline.json'}),
            finish(),dict(role='assistant',content='Invalid action rejected.')])
        self.assertEqual(list((self.root/'runs').glob('*/report.json')),[])
        self.assertEqual(self.store.state['s3_requests'],[])
        events=[json.loads(x) for x in (self.root/'.hrns/main.jsonl').read_text().splitlines()]
        failed=[x for x in events if x.get('type')=='tool_end' and x.get('name')=='run_pipeline']
        self.assertIn('S3 signing action',str(failed[-1]['result']))

    def pipeline_with_drive_effect(self, remote_name='invoice.pdf', remote_bytes=b'%PDF-pipeline',
                                   remote_parent='invoices'):
        file_id='cloud-known-pipeline-id'
        source=b'%PDF-pipeline'
        (self.root/'invoice.pdf').write_bytes(source)
        self.store.state['files'][file_id]=dict(data=remote_bytes,metadata=dict(
            id=file_id,name=remote_name,parents=[remote_parent],mimeType='application/pdf'))
        spec=dict(id='drive-gate',output_prefix='runs',steps=[
            dict(id='upload',objective='Complete the Drive upload step.',preset='minimum',
                 inputs=[dict(**{'from':'invoice.pdf'},to='input.pdf')],outputs=[],
                 external_effects=[dict(kind='drive',action='drive',
                     url=self.urls['storage']+'/drive/v3/files',file_id=file_id,
                     name='invoice.pdf',folder_id='invoices',input='input.pdf')]),
            dict(id='suffix',objective='Continue only after Drive verification.',preset='minimum',
                 outputs=[])])
        (self.root/'drive-pipeline.json').write_text(json.dumps(spec))
        self.run_worker([call('run_pipeline',{'specification':'drive-pipeline.json'}),
            finish(),finish(),finish(),dict(role='assistant',content='Observed Drive pipeline.')])
        reports=list((self.root/'runs').glob('*/report.json'))
        self.assertEqual(len(reports),1)
        return json.loads(reports[0].read_text()),file_id

    def test_pipeline_drive_gate_checks_bytes_id_name_and_parent(self):
        report,file_id=self.pipeline_with_drive_effect()
        self.assertEqual(report['status'],'completed',report)
        check=report['steps'][0]['external_effect_checks'][0]
        self.assertTrue(check['verified'],check)
        self.assertEqual(check['readback_observation']['http_status'],200)
        self.assertEqual(check['metadata_observation']['http_status'],200)
        self.assertLess(check['readback_observation']['last_sequence'],
                        check['metadata_observation']['first_sequence'])
        self.assertEqual(report['steps'][1]['status'],'completed')
        self.assertEqual(self.store.state['refreshes'],1)
        self.assertEqual(len(self.store.state['readbacks']),2)
        self.assertTrue(any(file_id in row['path'] and '?alt=media' in row['path']
                            for row in self.store.state['readbacks']))

    def test_pipeline_drive_gate_blocks_wrong_name_and_recovers_without_reupload(self):
        report,file_id=self.pipeline_with_drive_effect(remote_name='wrong.pdf')
        self.assertEqual(report['steps'][0]['status'],'effect_unverified',report)
        self.assertEqual(report['steps'][1]['status'],'pending')
        self.assertFalse(report['steps'][0]['external_effect_checks'][0]['name_match'])
        self.store.state['files'][file_id]['metadata']['name']='invoice.pdf'
        self.run_worker([call('resume_pipeline',{'report':report['run']+'/report.json'}),
            finish(),finish(),dict(role='assistant',content='Observed Drive recovery.')])
        resumed=json.loads((self.root/report['run']/'report.json').read_text())
        self.assertEqual(resumed['status'],'completed',resumed)
        self.assertTrue(resumed['steps'][0]['external_effect_checks'][0]['verified'])
        self.assertEqual(resumed['steps'][1]['status'],'completed')
        self.assertEqual(len(self.store.state['uploaded_ids']),0)
        self.assertEqual(self.store.state['refreshes'],2)

    def test_pipeline_drive_gate_blocks_wrong_parent(self):
        report,_=self.pipeline_with_drive_effect(remote_parent='wrong-folder')
        self.assertEqual(report['steps'][0]['status'],'effect_unverified',report)
        self.assertFalse(report['steps'][0]['external_effect_checks'][0]['parent_match'])
        self.assertEqual(report['steps'][1]['status'],'pending')

    def test_pipeline_drive_gate_blocks_wrong_media_bytes(self):
        report,_=self.pipeline_with_drive_effect(remote_bytes=b'%PDF-other')
        self.assertEqual(report['steps'][0]['status'],'effect_unverified',report)
        self.assertFalse(report['steps'][0]['external_effect_checks'][0]['verified'])
        self.assertEqual(report['steps'][1]['status'],'pending')
        self.assertEqual(len(self.store.state['readbacks']),1)

    def test_pipeline_drive_static_token_effect_gate(self):
        token='CANARY-static-drive-effect-token'
        secret=self.base/'static-drive-token'
        secret.write_text(token)
        secret.chmod(0o600)
        self.store.state['access_tokens'][token]=time.monotonic()+3600
        policy=self.base/'actions.json'
        actions=json.loads(policy.read_text())
        actions['secrets']['static_drive']={'file':str(secret)}
        actions['actions']['drive_static']={
            'origins':[self.urls['storage']],'secrets':['static_drive'],
            'ca':str(self.base/'certs/ca.pem')}
        policy.write_text(json.dumps(actions));policy.chmod(0o600)
        file_id='cloud-static-effect-id'
        source=b'%PDF-static-effect'
        (self.root/'invoice.pdf').write_bytes(source)
        self.store.state['files'][file_id]=dict(data=source,metadata=dict(
            id=file_id,name='invoice.pdf',parents=['invoices'],mimeType='application/pdf'))
        spec=dict(id='drive-static-gate',output_prefix='runs',steps=[
            dict(id='upload',objective='Complete static-token Drive upload.',preset='minimum',
                 inputs=[dict(**{'from':'invoice.pdf'},to='input.pdf')],outputs=[],
                 external_effects=[dict(kind='drive',action='drive_static',token='static_drive',
                     url=self.urls['storage']+'/drive/v3/files',file_id=file_id,
                     name='invoice.pdf',folder_id='invoices',input='input.pdf')]),
            dict(id='suffix',objective='Continue after verified storage.',preset='minimum',outputs=[])])
        (self.root/'static-pipeline.json').write_text(json.dumps(spec))
        self.run_worker([call('run_pipeline',{'specification':'static-pipeline.json'}),
            finish(),finish(),finish(),dict(role='assistant',content='Observed static Drive pipeline.')])
        reports=list((self.root/'runs').glob('*/report.json'))
        self.assertEqual(len(reports),1)
        report=json.loads(reports[0].read_text())
        self.assertEqual(report['status'],'completed',report)
        self.assertTrue(report['steps'][0]['external_effect_checks'][0]['verified'])
        self.assertEqual(report['steps'][1]['status'],'completed')
        self.assertEqual(len(self.store.state['readbacks']),2)
        self.assertEqual(self.store.state['refreshes'],0)

    def test_pipeline_drive_static_token_rejects_ungranted_name_before_child(self):
        secret=self.base/'static-drive-token'
        secret.write_text('CANARY-static-drive-effect-token')
        secret.chmod(0o600)
        policy=self.base/'actions.json'
        actions=json.loads(policy.read_text())
        actions['secrets']['static_drive']={'file':str(secret)}
        actions['actions']['drive_static']={
            'origins':[self.urls['storage']],'secrets':['static_drive'],
            'ca':str(self.base/'certs/ca.pem')}
        policy.write_text(json.dumps(actions));policy.chmod(0o600)
        (self.root/'invoice.pdf').write_bytes(b'%PDF-static-effect')
        spec=dict(id='bad-static-token',output_prefix='runs',steps=[dict(
            id='upload',objective='Must not dispatch an ungranted secret.',preset='minimum',
            inputs=[dict(**{'from':'invoice.pdf'},to='input.pdf')],outputs=[],
            external_effects=[dict(kind='drive',action='drive_static',token='not_granted',
                url=self.urls['storage']+'/drive/v3/files',file_id='cloud-static-effect-id',
                name='invoice.pdf',folder_id='invoices',input='input.pdf')])])
        (self.root/'bad-static-pipeline.json').write_text(json.dumps(spec))
        self.run_worker([call('run_pipeline',{'specification':'bad-static-pipeline.json'}),
            finish(),dict(role='assistant',content='Rejected ungranted token name.')])
        self.assertEqual(list((self.root/'runs').glob('*/report.json')),[])
        self.assertEqual(self.store.state['readbacks'],[])
        self.assertEqual(self.store.state['refreshes'],0)

    def prepare_web_drive_gate(self, remote_bytes):
        file_id='web-cloud-effect-id'
        source=b'%PDF-web-drive-effect'
        (self.root/'invoice.pdf').write_bytes(source)
        self.store.state['files'][file_id]=dict(data=remote_bytes,metadata=dict(
            id=file_id,name='invoice.pdf',parents=['invoices'],mimeType='application/pdf'))
        spec=dict(id='web-drive-gate',output_prefix='runs',steps=[
            dict(id='upload',objective='Observe the declared Drive upload.',preset='minimum',
                 inputs=[dict(**{'from':'invoice.pdf'},to='input.pdf')],outputs=[],
                 external_effects=[dict(kind='drive',action='drive',
                     url=self.urls['storage']+'/drive/v3/files',file_id=file_id,
                     name='invoice.pdf',folder_id='invoices',input='input.pdf')]),
            dict(id='suffix',objective='Continue only after verified storage.',
                 preset='minimum',outputs=[])])
        (self.root/'web-pipeline.json').write_text(json.dumps(spec))

    def web_parent_drive_gate(self, remote_bytes):
        self.prepare_web_drive_gate(remote_bytes)
        server=Server(self.base,[call('run_pipeline',{'specification':'web-pipeline.json'}),
            finish(),finish(),finish(),dict(role='assistant',content='Observed verified pipeline.')],
            extra=[*PIPELINE,'--config',str(self.config)],binary=BIN)
        self.addCleanup(server.close)
        server.api('/api/run',{'prompt':'Run the declared Drive pipeline.'})
        self.assertEqual(server.done()['exit_code'],0)
        reports=list((self.root/'runs').glob('*/report.json'))
        self.assertEqual(len(reports),1)
        report=json.loads(reports[0].read_text())
        fleet=server.api('/api/fleet')['rows']
        events=server.api('/api/events?session=main')['events']
        exposed=(json.dumps(report)+json.dumps(fleet)+json.dumps(events)).encode()+b''.join(
            path.read_bytes() for path in self.root.rglob('*') if path.is_file())
        sensitive=[*self.values.values(),*self.site.state['sessions'],
            *self.store.state['access_tokens'],(self.base/'certs/client.key').read_text()]
        self.assertFalse(any(value.encode() in exposed for value in sensitive),
            'credential observed in Web or workspace data')
        return report,fleet,events

    def test_web_parent_pipeline_reconciles_drive_before_suffix(self):
        report,fleet,events=self.web_parent_drive_gate(b'%PDF-web-drive-effect')
        self.assertEqual(report['status'],'completed',report)
        self.assertTrue(report['steps'][0]['external_effect_checks'][0]['verified'])
        self.assertEqual(report['steps'][1]['status'],'completed')
        self.assertEqual(len(self.store.state['readbacks']),2)
        self.assertEqual([(row['task'],row['status']) for row in fleet],
            [('web-drive-gate/upload','completed'),('web-drive-gate/suffix','completed')])
        self.assertTrue(any(event.get('type')=='pipeline_step' and event.get('step')=='suffix'
            for event in events))

    def test_web_parent_pipeline_keeps_suffix_pending_on_changed_drive_bytes(self):
        report,fleet,events=self.web_parent_drive_gate(b'%PDF-other-drive-effect')
        self.assertEqual(report['status'],'failed',report)
        self.assertEqual(report['steps'][0]['status'],'effect_unverified')
        self.assertFalse(report['steps'][0]['external_effect_checks'][0]['verified'])
        self.assertEqual(report['steps'][1]['status'],'pending')
        self.assertEqual(len(self.store.state['readbacks']),1)
        self.assertEqual([(row['task'],row['status']) for row in fleet],
            [('web-drive-gate/upload','effect_unverified'),('web-drive-gate/suffix','pending')])
        self.assertFalse(any(event.get('type')=='pipeline_step' and event.get('step')=='suffix'
            and event.get('status')=='running' for event in events))

    def web_queue_parent_drive_gate(self, remote_bytes, revoke_action=False,
                                    resume_after=False, fix_remote=True, resume_via_agent=False):
        self.prepare_web_drive_gate(remote_bytes)
        queue=self.base/'queue'
        # Hold each job briefly so the test can swap the fixture before it runs.
        # Stopping the parent instead would cost it its 5 s owner lease.
        policy_file=self.base/'hold-queued.lua'
        policy_file.write_text('''return function(snapshot)
  for _, job in ipairs(snapshot.jobs) do
    if job.status == 'queued' then
      if snapshot.now >= job.enqueued_at + 4 then return {job = job.id, delay_secs = 1} end
      return {delay_secs = 1}
    end
  end
  return {delay_secs = 1}
end
''')
        server=Server(self.base,[call('queue_pipeline',{
            'id':'web-cloud-queued','specification':'web-pipeline.json'}),
            dict(role='assistant',content='Queued the declared pipeline.')],
            extra=[*PIPELINE,'--config',str(self.config),'--web-queue',str(queue),'--daemon-policy',str(policy_file)],binary=BIN)
        daemon_pid=None;web_stopped=False
        try:
            editor=server.api('/api/pipeline?path=web-pipeline.json')
            self.assertIsNone(editor['validation_error'],editor)
            saved=server.api('/api/pipeline',{'path':'web-pipeline.json',
                'specification':editor['specification'],'sha256':editor['sha256']})
            self.assertTrue(saved['saved'],saved)
            server.api('/api/run',{'prompt':'Queue the declared Drive pipeline.'})
            self.assertEqual(server.done()['exit_code'],0)
            record=queue/'.hrns/queue.record'
            queued=[row for row in json.loads(record.read_text())['jobs']
                if row['id']=='web-cloud-queued']
            self.assertEqual(len(queued),1,[(event.get('name'),event.get('result')) for event in
                server.api('/api/events?session=main')['events'] if event.get('type')=='tool_end'])
            job=queued[0]
            daemon_pid=int(json.loads(record.read_text())['recovery']['owner_node_id'].removeprefix('local-'))
            self.assertEqual(job['status'],'queued',job)
            os.kill(server.process.pid,signal.SIGSTOP);web_stopped=True
            server.fixture.write_text(json.dumps([finish(),finish()]))
            if revoke_action:
                policy=self.base/'actions.json'
                actions=json.loads(policy.read_text())
                del actions['actions']['drive']
                policy.write_text(json.dumps(actions));policy.chmod(0o600)
            deadline=time.monotonic()+30
            while time.monotonic()<deadline:
                job=next(row for row in json.loads(record.read_text())['jobs']
                    if row['id']=='web-cloud-queued')
                if job['status'] in ('returned','failed','unknown'):break
                time.sleep(.05)
            else:self.fail('queued Drive pipeline did not finish')
            if revoke_action:
                self.assertEqual(job['status'],'failed',job)
                self.assertEqual(job.get('pipeline_reports',[]),[])
                report=None
            else:
                self.assertEqual(job['status'],'returned',job)
                self.assertEqual(len(job['pipeline_reports']),1)
                report=json.loads((self.root/job['pipeline_reports'][0]).read_text())
            server.fixture.write_text(json.dumps([dict(role='assistant',
                content='Observed the queued pipeline result.')]))
            os.kill(server.process.pid,signal.SIGCONT);web_stopped=False
            deadline=time.monotonic()+12
            while time.monotonic()<deadline:
                events=server.api('/api/events?session=main')['events']
                if any(event.get('type')=='assistant' and
                    event.get('message',{}).get('content')=='Observed the queued pipeline result.'
                    for event in events):break
                time.sleep(.05)
            else:self.fail('Web agent did not resume from failed queue result')
            self.assertEqual(sum(event.get('type')=='tui_queue_followup_start'
                for event in events),1)
            self.assertEqual(server.done()['exit_code'],0)
            if resume_after:
                self.assertEqual(report['steps'][0]['status'],'effect_unverified')
                self.assertEqual(report['steps'][1]['status'],'pending')
                path=job['pipeline_reports'][0]
                preview=server.api('/api/pipeline/report?path='+path)
                if fix_remote:
                    self.store.state['files']['web-cloud-effect-id']['data']=b'%PDF-web-drive-effect'
                server.fixture.write_text(json.dumps([finish(),finish()]))
                if resume_via_agent:
                    server.fixture.write_text(json.dumps([call('queue_pipeline_resume',{
                        'id':'web-cloud-resume','report':path}),
                        dict(role='assistant',content='Queued the verified pending tail.')]))
                    server.api('/api/run',{'prompt':'Reconcile the saved pipeline effects and queue its pending tail.'})
                    self.assertEqual(server.done()['exit_code'],0)
                    queued=server.api('/api/queue/result?id=web-cloud-resume')
                    self.assertEqual(queued['status'],'queued',queued)
                    server.fixture.write_text(json.dumps([finish(),finish()]))
                else:
                    queued=server.api('/api/pipeline/resume',{'id':'web-cloud-resume',
                        'report':path,'sha256':preview['sha256']})
                if not resume_via_agent:self.assertTrue(queued['queued'],queued)
                deadline=time.monotonic()+30
                while time.monotonic()<deadline:
                    resumed_job=server.api('/api/queue/result?id=web-cloud-resume')
                    if resumed_job['status'] in ('returned','failed','unknown'):break
                    time.sleep(.05)
                else:self.fail('queued Web pipeline resume did not finish')
                resumed_report=json.loads((self.root/path).read_text())
            exposed=(json.dumps(report)+json.dumps(job)+json.dumps(events)+json.dumps(editor)).encode()
            if resume_after:exposed+=(json.dumps(resumed_job)+json.dumps(resumed_report)).encode()
            exposed+=b''.join(path.read_bytes() for path in self.root.rglob('*') if path.is_file())
            sensitive=[*self.values.values(),*self.site.state['sessions'],
                *self.store.state['access_tokens'],(self.base/'certs/client.key').read_text()]
            self.assertFalse(any(value.encode() in exposed for value in sensitive),
                'credential observed in queued Web or workspace data')
            if resume_after:return report,job,events,resumed_job,resumed_report
            return report,job,events
        finally:
            if web_stopped:os.kill(server.process.pid,signal.SIGCONT)
            server.close()
            if daemon_pid is not None:
                try:os.kill(daemon_pid,signal.SIGTERM)
                except OSError:pass

    def test_web_queue_parent_reconciles_drive_before_suffix(self):
        report,job,events=self.web_queue_parent_drive_gate(b'%PDF-web-drive-effect')
        self.assertEqual(job['pipeline_outcome'],'completed',job)
        self.assertEqual(report['status'],'completed',report)
        self.assertTrue(report['steps'][0]['external_effect_checks'][0]['verified'])
        self.assertEqual(report['steps'][1]['status'],'completed')
        self.assertEqual(len(self.store.state['readbacks']),2)
        self.assertEqual(sum(event.get('type')=='user' and
            event.get('text','').startswith('Automatic hrns queue completion')
            for event in events),1)

    def test_web_queue_parent_keeps_suffix_pending_on_changed_drive_bytes(self):
        report,job,events=self.web_queue_parent_drive_gate(b'%PDF-other-drive-effect')
        self.assertEqual(job['pipeline_outcome'],'failed',job)
        self.assertEqual(report['steps'][0]['status'],'effect_unverified')
        self.assertEqual(report['steps'][1]['status'],'pending')
        self.assertEqual(len(self.store.state['readbacks']),1)
        followup='\n'.join(event.get('text','') for event in events if event.get('type')=='user')
        self.assertIn('pipeline_recovery_receipt',followup)
        self.assertIn('queue_pipeline_resume',followup)
        self.assertEqual(sum(event.get('type')=='user' and
            event.get('text','').startswith('Automatic hrns queue completion')
            for event in events),1)

    def test_web_queue_resumes_only_pending_suffix_after_drive_readback(self):
        report,job,events,resumed_job,resumed=self.web_queue_parent_drive_gate(
            b'%PDF-other-drive-effect',resume_after=True)
        self.assertEqual(job['pipeline_outcome'],'failed',job)
        self.assertEqual(resumed_job['status'],'returned',resumed_job)
        self.assertEqual(resumed_job['pipeline_outcome'],'completed',resumed_job)
        self.assertEqual(resumed['status'],'completed',resumed)
        self.assertEqual(resumed['steps'][0]['status'],'completed')
        self.assertTrue(resumed['steps'][0]['external_effect_checks'][0]['verified'])
        self.assertEqual(resumed['steps'][1]['status'],'completed')
        self.assertEqual(len(resumed['resumptions']),1)
        self.assertEqual(len(self.store.state['readbacks']),3)

    def test_web_agent_queues_pending_suffix_after_drive_readback(self):
        report,job,events,resumed_job,resumed=self.web_queue_parent_drive_gate(
            b'%PDF-other-drive-effect',resume_after=True,resume_via_agent=True)
        self.assertEqual(job['pipeline_outcome'],'failed',job)
        self.assertEqual(resumed_job['status'],'returned',resumed_job)
        self.assertEqual(resumed_job['pipeline_outcome'],'completed',resumed_job)
        self.assertEqual(resumed['steps'][0]['status'],'completed')
        self.assertEqual(resumed['steps'][1]['status'],'completed')
        self.assertEqual(len(resumed['resumptions']),1)
        self.assertEqual(len(self.store.state['readbacks']),3)

    def test_web_queue_resume_keeps_suffix_pending_without_drive_match(self):
        report,job,events,resumed_job,resumed=self.web_queue_parent_drive_gate(
            b'%PDF-other-drive-effect',resume_after=True,fix_remote=False)
        self.assertEqual(job['pipeline_outcome'],'failed',job)
        self.assertEqual(resumed_job['status'],'returned',resumed_job)
        self.assertEqual(resumed_job['pipeline_outcome'],'blocked',resumed_job)
        self.assertEqual(resumed['steps'][0]['status'],'effect_unverified')
        self.assertEqual(resumed['steps'][1]['status'],'pending')
        self.assertEqual(resumed.get('resumptions',[]),[])
        self.assertEqual(len(self.store.state['readbacks']),2)

    def test_web_queue_rechecks_revoked_drive_action_before_child(self):
        report,job,events=self.web_queue_parent_drive_gate(
            b'%PDF-web-drive-effect',revoke_action=True)
        self.assertIsNone(report)
        self.assertEqual(job['status'],'failed')
        self.assertEqual(self.store.state['readbacks'],[])
        self.assertEqual(list((self.root/'runs').glob('*/report.json')),[])
        self.assertEqual(sum(event.get('type')=='user' and
            event.get('text','').startswith('Automatic hrns queue completion')
            for event in events),1)

    def test_web_editor_rejects_ungranted_drive_action(self):
        self.prepare_web_drive_gate(b'%PDF-web-drive-effect')
        spec=json.loads((self.root/'web-pipeline.json').read_text())
        spec['steps'][0]['external_effects'][0]['action']='not_granted'
        (self.root/'web-pipeline.json').write_text(json.dumps(spec))
        server=Server(self.base,[],extra=[*PIPELINE,'--config',str(self.config)],binary=BIN)
        self.addCleanup(server.close)
        editor=server.api('/api/pipeline?path=web-pipeline.json')
        self.assertIn('configured OAuth or granted static-token action',editor['validation_error'])
        self.assertEqual(list((self.root/'runs').glob('*/report.json')),[])
        self.assertEqual(self.store.state['readbacks'],[])

    @unittest.skipUnless(IMAGE,'set installed pipeline tool image for real Chromium/Docker')
    def test_six_steps_retained_sources_and_cloud_api_contracts(self):
        self.run_six_steps()

    @unittest.skipUnless(IMAGE,'set installed pipeline tool image for real Chromium/Docker')
    def test_six_steps_with_flaky_pdf_response(self):
        self.site.state['faults'].add('flaky')
        self.run_six_steps()

    @unittest.skipUnless(IMAGE,'set installed pipeline tool image for real Chromium/Docker')
    def test_six_steps_with_expiring_portal_session(self):
        self.site.state['faults'].add('expiry_short')
        policy=self.base/'actions.json'
        actions=json.loads(policy.read_text())
        actions['actions']['portal']['reauth_retry_posts']=[self.urls['portal']+'/reports']
        policy.write_text(json.dumps(actions));policy.chmod(0o600)
        self.run_six_steps()

    def web_queue_six_steps(self):
        self.assertEqual(IMAGE,self.plan['image'])
        frozen,messages=self.prepare_six_steps()
        queue=self.base/'six-stage-queue'
        server=Server(self.base,[call('prepare_ids',{}),call('prepare_cloud_spec',{}),
            dict(role='assistant',content='Prepared the six-stage pipeline.')],
            extra=[*PIPELINE,'--config',str(self.config),'--plugin',str(self.recipe),
                '--web-queue',str(queue)],binary=BIN)
        daemon_pid=None;daemon_stopped=False;web_stopped=False
        try:
            server.api('/api/run',{'prompt':'Prepare IDs and the six-stage pipeline.'})
            self.assertEqual(server.done()['exit_code'],0)
            deadline=time.monotonic()+5
            while time.monotonic()<deadline:
                processes=subprocess.check_output(['ps','-axo','pid=,command='],text=True).splitlines()
                matches=[int(line.strip().split(None,1)[0]) for line in processes
                    if str(queue) in line and 'hrns' in line and '--daemon' in line]
                if len(matches)==1:break
                time.sleep(.05)
            else:self.fail('owned six-stage queue parent not found')
            daemon_pid=matches[0]
            os.kill(daemon_pid,signal.SIGSTOP);daemon_stopped=True
            server.fixture.write_text(json.dumps([call('queue_pipeline',{
                'id':'web-six-stage','specification':'cloud-pipeline.json'}),
                dict(role='assistant',content='Queued the six-stage pipeline.')]))
            server.api('/api/run',{'prompt':'Queue the prepared six-stage pipeline.'})
            self.assertEqual(server.done()['exit_code'],0)
            record=queue/'.hrns/queue.record'
            jobs=[job for job in json.loads(record.read_text())['jobs']
                if job['id']=='web-six-stage']
            self.assertEqual(len(jobs),1,[(event.get('name'),event.get('result')) for event in
                server.api('/api/events?session=main')['events'] if event.get('type')=='tool_end'])
            self.assertEqual(jobs[0]['status'],'queued',jobs[0])
            os.kill(server.process.pid,signal.SIGSTOP);web_stopped=True
            server.fixture.write_text(json.dumps(messages[3:-2]))
            os.kill(daemon_pid,signal.SIGCONT);daemon_stopped=False
            deadline=time.monotonic()+240
            while time.monotonic()<deadline:
                job=next(row for row in json.loads(record.read_text())['jobs']
                    if row['id']=='web-six-stage')
                if job['status'] in ('returned','failed','unknown'):break
                time.sleep(.1)
            else:self.fail('queued six-stage pipeline did not finish')
            self.assertEqual(job['status'],'returned',job)
            self.assertEqual(job['pipeline_outcome'],'completed',job)
            self.assertEqual(len(job['pipeline_reports']),1)
            server.fixture.write_text(json.dumps([dict(role='assistant',
                content='Observed the saved six-stage result.')]))
            os.kill(server.process.pid,signal.SIGCONT);web_stopped=False
            deadline=time.monotonic()+12
            while time.monotonic()<deadline:
                events=server.api('/api/events?session=main')['events']
                if any(event.get('type')=='assistant' and
                    event.get('message',{}).get('content')=='Observed the saved six-stage result.'
                    for event in events):break
                time.sleep(.05)
            else:self.fail('Web agent did not consume the queued six-stage result')
            self.assertEqual(server.done()['exit_code'],0)
        finally:
            if web_stopped:os.kill(server.process.pid,signal.SIGCONT)
            if daemon_stopped and daemon_pid is not None:os.kill(daemon_pid,signal.SIGCONT)
            server.close()
            if daemon_pid is not None:
                try:os.kill(daemon_pid,signal.SIGTERM)
                except OSError:pass
        self.run_worker([call('broker_authenticate',{'action':'drive'}),
            call('read_stored_outputs',{}),
            dict(role='assistant',content='Read back the cloud outputs.')],timeout=90)
        readbacks=[event for event in map(json.loads,(self.root/'.hrns/main.jsonl').read_text().splitlines())
            if event.get('type')=='tool_end' and event.get('name')=='read_stored_outputs']
        self.assertTrue(readbacks, 'independent read-back tool did not run')
        self.assertFalse(readbacks[-1]['is_error'],readbacks[-1]['result'])
        self.assert_six_steps(frozen,session=job['session'],expected_refreshes=3)

    @unittest.skipUnless(IMAGE,'set installed pipeline tool image for real Chromium/Docker')
    def test_web_queue_six_steps_retained_sources_and_cloud_api_contracts(self):
        self.web_queue_six_steps()

    @unittest.skipUnless(IMAGE,'set installed pipeline tool image for real Chromium/Docker')
    def test_web_queue_six_steps_with_flaky_pdf_response(self):
        self.site.state['faults'].add('flaky')
        self.web_queue_six_steps()

    @unittest.skipUnless(IMAGE,'set installed pipeline tool image for real Chromium/Docker')
    def test_web_queue_six_steps_with_expiring_portal_session(self):
        self.site.state['faults'].add('expiry_short')
        policy=self.base/'actions.json'
        actions=json.loads(policy.read_text())
        actions['actions']['portal']['reauth_retry_posts']=[self.urls['portal']+'/reports']
        policy.write_text(json.dumps(actions));policy.chmod(0o600)
        self.web_queue_six_steps()

    def prepare_six_steps(self):
        self.assertEqual(IMAGE,self.plan['image'])
        spec=self.plan['specification']
        frozen={}
        for item in spec['steps'][:4]:
            source=GENERATED/(item['id']+'-training')/'best.lua'
            target=self.root/(item['id']+'.lua');target.write_bytes(source.read_bytes())
            item['plugins']=[target.name]
            frozen[item['id']]=hashlib.sha256(target.read_bytes()).hexdigest()
        (self.root/'s3.lua').write_text((ROOT/'recipes/s3_upload.lua').read_text()+'''
hrns.tool {name='upload_database',description='Upload database with parent signing',parameters=hrns.object({key={type='string'}},{'key'}),run=function(a)
 local j=hrns.decode(host.read('job.json'));return hrns.tools.s3_upload.run({action=j.action,url=j.url..'/'..a.key,path=j.file}) end}
''')
        (self.root/'drive.lua').write_text((ROOT/'recipes/drive_upload.lua').read_text()+'''
hrns.tool {name='archive_pdfs',description='Upload PDFs using declared IDs',parameters=hrns.object({folder={type='string'}},{'folder'}),run=function(a)
 local j=hrns.decode(host.read('job.json'));local ids=hrns.decode(host.read('ids.json'));local out={}
 for i,path in ipairs(j.files) do local r=hrns.tools.drive_upload.run({action=j.action,folder_id=a.folder,file_id=ids[i],path=path,
 name=path:match('([^/]+)$'),content_type='application/pdf',upload_url=j.url..'/upload/drive/v3/files?uploadType=multipart'})
 assert(not r.error,hrns.encode(r));table.insert(out,r) end return hrns.array(out) end}
''')
        spec['steps'][4]['plugins']=['s3.lua']
        spec['steps'][5]['plugins']=['drive.lua']
        spec['steps'][5]['inputs'].append(dict(**{'from':'cloud-drive-ids.json'},to='ids.json'))
        (self.root/'pipeline.json').write_text(json.dumps(spec))
        self.recipe.write_text(self.recipe.read_text()+'''
hrns.tool {name='prepare_cloud_spec',description='Bind pre-generated IDs and expected remote objects',
 parameters=hrns.object({},{}),run=function()
 local spec=hrns.decode(host.read('pipeline.json'))
 local ids=hrns.decode(host.read('cloud-drive-ids.json'))
 assert(#ids==5,'expected five allocated Drive IDs')
 spec.steps[5].external_effects=hrns.array({{kind='s3',action='s3',
  url='''+json.dumps(self.urls['storage']+'/reports/2026-09.duckdb')+''',input='invoices.duckdb'}})
 local checks=hrns.array({})
 for i,id in ipairs(ids) do
  local input=spec.steps[6].inputs[i].to
  table.insert(checks,{kind='drive',action='drive',
   url='''+json.dumps(self.urls['storage']+'/drive/v3/files')+''',file_id=id,
   name=input:match('([^/]+)$'),folder_id='invoices',input=input})
 end
 spec.steps[6].external_effects=checks
 host.write('cloud-pipeline.json',hrns.encode(spec))
 return {specification='cloud-pipeline.json',declared_effects=1+#checks} end}
hrns.tool {name='read_stored_outputs',description='Independent fixed read-back requests',parameters=hrns.object({},{}),run=function()
 local function get(action,url,path)
 local r=host.exec({'hrns-broker',hrns.encode({operation='read_back',action=action,url=url,save_as=path})},30)
 assert(r.exit_code==0,r.stderr);assert(hrns.decode(r.stdout).status==200,r.stdout) end
 get('s3','''+json.dumps(self.urls['storage']+'/reports/2026-09.duckdb')+''','cloud-readback/database.duckdb')
 for i,id in ipairs(hrns.decode(host.read('cloud-drive-ids.json'))) do
 local url='''+json.dumps(self.urls['storage']+'/drive/v3/files/')+'''..id
 get('drive',url..'?alt=media','cloud-readback/'..i..'.pdf')
 get('drive',url..'?fields=id,name,parents','cloud-readback/'..i..'.json') end return {read_back=true} end}
''')
        messages=[call('prepare_ids',{}),call('prepare_cloud_spec',{}),
                  call('run_pipeline',dict(specification='cloud-pipeline.json'))]
        for name,args in [('acquire_invoices',{}),('extract_invoices',{}),('bundle_csv',{}),('make_database',{}),
                          ('upload_database',dict(key='reports/2026-09.duckdb')),('archive_pdfs',dict(folder='invoices'))]:
            messages += [call(name,args),finish()]
        messages += [call('read_stored_outputs',{}),dict(role='assistant',content='Pipeline execution returned.')]
        return frozen,messages

    def run_six_steps(self):
        frozen,messages=self.prepare_six_steps()
        self.run_worker(messages,timeout=240)
        self.assert_six_steps(frozen)

    def assert_six_steps(self,frozen,session='main',expected_refreshes=1):
        with mock.patch.object(subprocess,'run',side_effect=remote_database_verifier(
                subprocess.run,self.plan['docker'],self.plan['image'])) as verifier:
            checks,details,report=grade(self.root,self.base,self.plan,self.site,self.store,session=session)
        stages=[(row['id'],row['status'],row.get('child_status'),row.get('error'))
                for row in report['steps']]
        self.assertTrue(all(checks.values()),(checks,details,stages,self.site.audit[-24:]))
        self.assertTrue(report['steps'][4]['external_effect_checks'][0]['verified'])
        self.assertEqual(len(report['steps'][5]['external_effect_checks']),5)
        self.assertTrue(all(row['verified'] for row in report['steps'][5]['external_effect_checks']))
        self.assertEqual(verifier.call_count,1)
        if 'flaky' in self.site.state['faults']:
            self.assertEqual(len(self.site.state['served']),5)
        if 'expiry_short' in self.site.state['faults']:
            self.assertGreaterEqual(self.site.audit.count(['POST','/reports']),2)
            self.assertGreaterEqual(self.site.audit.count(['POST','/login']),2)
        for row in report['steps'][:4]:
            self.assertEqual(row['deployment']['plugins'][0]['sha256'],frozen[row['id']])
        ids=json.loads((self.root/'cloud-drive-ids.json').read_text())
        self.assertEqual(sorted(self.store.state['files']),sorted(ids))
        self.assertTrue(all(v['metadata']['parents']==['invoices'] for v in self.store.state['files'].values()))
        self.assertEqual(self.store.state['signature_checks'],[True,True,True])
        self.assertEqual(self.store.state['refreshes'],expected_refreshes)
        self.assertEqual((self.root/'cloud-readback/database.duckdb').read_bytes(),self.store.state['s3']['reports/2026-09.duckdb'])
        for i,file_id in enumerate(ids,1):
            saved=self.store.state['files'][file_id]
            self.assertEqual((self.root/f'cloud-readback/{i}.pdf').read_bytes(),saved['data'])
            metadata=json.loads((self.root/f'cloud-readback/{i}.json').read_text())
            self.assertEqual(metadata,dict(id=file_id,name=saved['metadata']['name'],parents=['invoices']))
        if output := os.environ.get('HRNS_CLOUD_EVIDENCE_DIR'):
            output=Path(output)/'six-step';output.mkdir(parents=True,exist_ok=False)
            evidence=dict(checks=checks,pipeline=report,retained_source_sha256=frozen,
                signature_checks=self.store.state['signature_checks'],refreshes=self.store.state['refreshes'],
                uploaded_ids=ids,http_audit=dict(portal=self.site.audit,cloud=self.store.audit),
                real_inference=False,real_cloud_accounts=False,generated_steps=4,prepared_storage_steps=2,
                native_readbacks_verified=True)
            (output/'result.json').write_text(json.dumps(evidence,indent=2)+'\n')


if __name__=='__main__':
    unittest.main()
