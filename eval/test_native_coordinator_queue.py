"""Authority snapshot CAS and hash-bound bulk transfer. Synthetic keys, no inference."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
import test_native_coordinator_rpc as rpc


def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()


class NativeCoordinatorQueueTests(unittest.TestCase):
    save_registry=rpc.NativeCoordinatorRpcTests.save_registry
    envelope=rpc.NativeCoordinatorRpcTests.envelope

    def setUp(self):
        rpc.NativeCoordinatorRpcTests.setUp(self)
        self.counter={'node-a':0,'node-b':0}
        self.grant=self.call('acquire',lease_ms=60000,minimum_generation=0)[0]['result']

    def execute(self,envelope,body=b'',accepted=True):
        result=subprocess.run([str(rpc.BIN),'coordinator-rpc',str(self.root),str(self.registry)],
            input=canonical(envelope)+b'\n'+body,capture_output=True,timeout=8)
        self.assertEqual(result.returncode==0,accepted,result.stderr.decode())
        self.assertFalse(any(key in result.stdout+result.stderr for key in self.keys.values()))
        if not accepted:self.assertEqual(result.stdout,b'');return None
        header,_,body=result.stdout.partition(b'\n')
        return json.loads(header),body

    def call(self,operation,node='node-a',body=b'',accepted=True,**extra):
        self.counter[node]+=1
        request=dict(operation=operation,workspace_id='workspace',**extra)
        return self.execute(self.envelope(node,self.counter[node],request),body,accepted)

    def publish(self,value,publication='publish-1',expected=0,node='node-a',grant=None,accepted=True):
        body=canonical(value);grant=grant or self.grant
        return self.call('queue_publish',node,body,accepted,generation=grant['generation'],token=grant['token'],
            expected_revision=expected,publication_id=publication,payload_bytes=len(body),payload_sha256=hashlib.sha256(body).hexdigest())

    def record(self):return self.root/'.hrns/rpc-queue-workspace.json'

    def test_publish_and_receipt_share_record_duplicate_is_idempotent_and_conflict_refuses(self):
        value=dict(version=1,jobs=[dict(id='job-1',prompt='bounded task')])
        first=self.publish(value)[0]['result'];before=self.record().read_bytes()
        self.assertEqual(first['receipt']['revision'],1)
        self.assertEqual(self.publish(value)[0]['result'],first)
        self.assertEqual(self.record().read_bytes(),before)
        self.publish(dict(version=1,jobs=[]),accepted=False)
        self.publish(value,publication='another',accepted=False)
        self.assertEqual(self.record().read_bytes(),before)
        observed=self.call('queue_publication',publication_id='publish-1')[0]['result']
        self.assertEqual(observed['receipt'],first['receipt'])
        self.assertIsNone(self.call('queue_publication',publication_id='absent')[0]['result']['receipt'])
        header,body=self.call('queue_read');self.assertEqual(body,canonical(value))
        self.assertEqual(header['result']['payload_sha256'],hashlib.sha256(body).hexdigest())

    def test_full_two_mebibyte_body_is_preserved_not_truncated(self):
        value=dict(padding='');value['padding']='x'*(2*1024*1024-len(canonical(value)))
        self.assertEqual(len(canonical(value)),2*1024*1024)
        self.publish(value)
        header,body=self.call('queue_read')
        self.assertEqual(body,canonical(value));self.assertEqual(header['result']['payload_bytes'],len(body))
        self.publish(dict(padding=value['padding']+'x'),publication='oversize',expected=1,accepted=False)
        self.assertEqual(self.call('queue_observe')[0]['result']['revision'],1)

    def test_old_generation_cannot_publish_but_new_owner_can_lookup_old_receipt(self):
        self.publish(dict(jobs=[]));before=self.record().read_bytes()
        self.call('release',generation=1,token=self.grant['token'])
        next_grant=self.call('acquire','node-b',lease_ms=60000,minimum_generation=0)[0]['result']
        self.publish(dict(jobs=[1]),publication='late',expected=1,accepted=False)
        self.assertEqual(self.record().read_bytes(),before)
        prior=self.call('queue_publication','node-b',publication_id='publish-1')[0]['result']
        self.assertEqual(prior['receipt']['node_id'],'node-a')
        self.publish(dict(jobs=[2]),publication='next',expected=1,node='node-b',grant=next_grant)
        self.assertEqual(self.call('queue_observe','node-b')[0]['result']['revision'],2)

    def test_truncated_tampered_noncanonical_and_trailing_bodies_do_not_publish(self):
        valid=canonical(dict(jobs=[]));before=self.record().read_bytes()
        for actual,digest_body,size in [(valid[:-1],valid,len(valid)),(valid,valid+b'x',len(valid)),
                (valid+b'x',valid,len(valid)),(b'{ "jobs": [] }',b'{ "jobs": [] }',14),
                (b'{"a":1,"a":2}',b'{"a":1,"a":2}',13)]:
            with self.subTest(body=actual):
                self.counter['node-a']+=1
                request=dict(operation='queue_publish',workspace_id='workspace',generation=1,token=self.grant['token'],
                    expected_revision=0,publication_id='invalid',payload_bytes=size,payload_sha256=hashlib.sha256(digest_body).hexdigest())
                self.execute(self.envelope('node-a',self.counter['node-a'],request),actual,False)
                self.assertEqual(self.record().read_bytes(),before)

    def test_incomplete_bulk_deadline_leaves_no_staging_or_queue_change(self):
        body=canonical(dict(jobs=[]));before=self.record().read_bytes()
        names=set((self.root/'.hrns').iterdir())
        request=dict(operation='queue_publish',workspace_id='workspace',generation=1,token=self.grant['token'],
            expected_revision=0,publication_id='unfinished',payload_bytes=len(body),payload_sha256=hashlib.sha256(body).hexdigest())
        process=subprocess.Popen([str(rpc.BIN),'coordinator-rpc',str(self.root),str(self.registry)],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            process.stdin.write(canonical(self.envelope('node-a',2,request))+b'\n'+body[:1]);process.stdin.flush()
            process.wait(timeout=7)
            self.assertNotEqual(process.returncode,0)
            self.assertEqual(process.stdout.read(),b'')
            self.assertIn(b'authenticated coordinator request refused',process.stderr.read())
            self.assertEqual(self.record().read_bytes(),before)
            self.assertEqual(set((self.root/'.hrns').iterdir()),names)
        finally:
            if process.poll() is None:process.kill();process.wait(timeout=3)
            process.stdin.close();process.stdout.close();process.stderr.close()

    def test_missing_or_corrupt_queue_is_not_bootstrapped_after_service_use(self):
        self.publish(dict(jobs=[]));original=self.record().read_bytes()
        for content in (None,b'{',original.replace(b'"revision":1',b'"revision":2',1)):
            if content is None:self.record().unlink()
            else:self.record().write_bytes(content)
            self.call('queue_observe',accepted=False)
            self.publish(dict(jobs=[]),publication='new',expected=1,accepted=False)
            if content is None:self.assertFalse(self.record().exists())
            else:self.assertEqual(self.record().read_bytes(),content)
            self.record().write_bytes(original)

    def test_payload_near_nesting_bound_never_commits_an_unreadable_record(self):
        value={}
        for _ in range(127):value={'nested':value}
        body=canonical(value);before=self.record().read_bytes()
        self.counter['node-a']+=1
        request=dict(operation='queue_publish',workspace_id='workspace',generation=1,token=self.grant['token'],
            expected_revision=0,publication_id='nested',payload_bytes=len(body),payload_sha256=hashlib.sha256(body).hexdigest())
        result=subprocess.run([str(rpc.BIN),'coordinator-rpc',str(self.root),str(self.registry)],
            input=canonical(self.envelope('node-a',self.counter['node-a'],request))+b'\n'+body,capture_output=True,timeout=8)
        if result.returncode==0:
            self.assertEqual(self.call('queue_read')[1],body)
        else:self.assertEqual(self.record().read_bytes(),before)
        self.call('queue_observe')

    def test_receipt_capacity_refuses_without_discarding_old_identities(self):
        for n in range(256):
            self.publish(dict(sequence=n),publication='publication-'+str(n),expected=n)
        before=self.record().read_bytes()
        self.publish(dict(sequence=256),publication='overflow',expected=256,accepted=False)
        self.assertEqual(self.record().read_bytes(),before)
        result=self.call('queue_publication',publication_id='publication-0')[0]['result']
        self.assertEqual(result['receipt']['revision'],1)
        self.assertEqual(result['revision'],256)

    def test_workspace_grant_changes_require_explicit_migration(self):
        self.config['nodes']['node-a']['workspaces'].append('other');self.save_registry()
        self.call('queue_observe',accepted=False)
        self.assertFalse((self.root/'.hrns/rpc-queue-other.json').exists())


class NativeCoordinatorQueueClientTests(unittest.TestCase):
    save_registry=NativeCoordinatorQueueTests.save_registry
    envelope=NativeCoordinatorQueueTests.envelope
    setUp=NativeCoordinatorQueueTests.setUp
    execute=NativeCoordinatorQueueTests.execute
    call=NativeCoordinatorQueueTests.call
    record=NativeCoordinatorQueueTests.record

    def test_lost_publish_reply_has_one_revision_and_fresh_lookup_then_verified_bulk_read(self):
        base=self.base;client=base/'client';client.mkdir();mode=base/'mode';mode.write_text('normal')
        ssh=base/'queue-ssh';script='''import json,subprocess,sys
from pathlib import Path
base=Path(BASE)
wire=sys.stdin.buffer.read()
envelope=json.loads(wire.split(b'\\n',1)[0])
saved=json.loads((base/'client/.hrns/coordinator-client.json').read_text())
assert saved['outcome']=='issued' and saved['counter']==envelope['counter']
result=subprocess.run([BINARY,'coordinator-rpc',str(base/'authority'),str(base/'registry.json')],input=wire,capture_output=True)
mode=(base/'mode').read_text()
if mode=='drop':sys.exit(255)
if result.returncode:sys.exit(255)
reply=result.stdout
if mode=='tamper':reply=reply[:-1]+b'!'
sys.stdout.buffer.write(reply)
'''.replace('BASE',json.dumps(str(base))).replace('BINARY',json.dumps(str(rpc.BIN)))
        ssh.write_text('#!'+sys.executable+'\n'+script);ssh.chmod(0o500)
        for name in ('identity','pins'):
            p=base/name;p.write_text('synthetic');p.chmod(0o600)
        config=base/'client.json';config.write_bytes(canonical(dict(version=1,node_id='node-b',service_id='test-service',
            program=str(ssh),host='test.invalid',port=22,user='test-user',identity_file=str(base/'identity'),
            known_hosts_file=str(base/'pins'),key_file=str(base/'node-b.key'),seconds=3)));config.chmod(0o600)
        def invoke(request=None,body=b'',accepted=True):
            command='coordinator-client' if request else 'coordinator-client-init'
            result=subprocess.run([str(rpc.BIN),command,str(client),str(config)],
                input=None if request is None else canonical(request)+b'\n'+body,capture_output=True,timeout=8)
            self.assertEqual(result.returncode==0,accepted,result.stderr.decode())
            if not accepted:self.assertEqual(result.stdout,b'');return
            head,_,data=result.stdout.partition(b'\n');return json.loads(head),data
        invoke()
        self.call('release',generation=1,token=self.grant['token'])
        grant=invoke(dict(operation='acquire',workspace_id='workspace',lease_ms=60000,minimum_generation=0))[0]['result']
        value=dict(padding='');value['padding']='x'*(2*1024*1024-len(canonical(value)));body=canonical(value)
        request=dict(operation='queue_publish',workspace_id='workspace',generation=grant['generation'],token=grant['token'],
            expected_revision=0,publication_id='lost-reply',payload_bytes=len(body),payload_sha256=hashlib.sha256(body).hexdigest())
        mode.write_text('drop');invoke(request,body,False)
        self.assertEqual(json.loads((client/'.hrns/coordinator-client.json').read_text())['outcome'],'issued')
        self.assertEqual(json.loads(self.record().read_bytes())['revision'],1)
        mode.write_text('normal')
        observed=invoke(dict(operation='queue_publication',workspace_id='workspace',publication_id='lost-reply'))[0]
        self.assertEqual(observed['result']['receipt']['revision'],1);self.assertEqual(observed['counter'],3)
        header,returned=invoke(dict(operation='queue_read',workspace_id='workspace'))
        self.assertEqual(returned,body);self.assertEqual(header['counter'],4)
        mode.write_text('tamper');invoke(dict(operation='queue_read',workspace_id='workspace'),accepted=False)
        self.assertEqual(json.loads((client/'.hrns/coordinator-client.json').read_text())['outcome'],'issued')
