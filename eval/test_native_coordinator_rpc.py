"""Parent-only coordinator authentication controls. Synthetic keys, no inference."""
import hashlib
import hmac
import json
import os
from pathlib import Path
import subprocess
import shutil
import tempfile
import time
import unittest

ROOT=Path(__file__).resolve().parents[1]
BIN=Path(os.environ.get('HRNS_COORDINATOR_BIN',ROOT/'target/debug/hrns'))


class NativeCoordinatorRpcTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='hrns-coordinator-rpc-',dir='/tmp')
        self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name).resolve();self.root=self.base/'authority';self.root.mkdir()
        self.keys={'node-a':b'A'*32,'node-b':b'B'*32}
        self.registry=self.base/'registry.json'
        nodes={}
        for node,key in self.keys.items():
            path=self.base/(node+'.key');path.write_bytes(key);path.chmod(0o600)
            nodes[node]=dict(key_file=str(path),workspaces=['workspace'])
        self.config=dict(version=2,service_id="test-service",nodes=nodes)
        self.save_registry()

    def save_registry(self):
        self.registry.write_text(json.dumps(self.config));self.registry.chmod(0o600)

    def envelope(self,node,counter,request,key=None):
        value=dict(version=2,service_id="test-service",node_id=node,counter=counter,request=request)
        encoded=json.dumps(value,sort_keys=True,separators=(',',':')).encode()
        value['mac']=hmac.new(key or self.keys[node],encoded,hashlib.sha256).hexdigest()
        return value

    def invoke(self,value,accepted=True,refused=False):
        result=subprocess.run([str(BIN),'coordinator-rpc',str(self.root),str(self.registry)],
            input=json.dumps(value).encode()+b'\n',capture_output=True,timeout=8,
            env={'HOME':str(self.base),'PATH':''})
        self.assertFalse(any(key in result.stdout+result.stderr for key in self.keys.values()))
        if refused:
            # Authenticated, counter-consuming lease decision refusal: settled outcome, no grant.
            self.assertEqual(result.returncode,0,result.stderr.decode())
            reply=json.loads(result.stdout)
            self.assertEqual(reply,dict(version=2,service_id='test-service',node_id=value['node_id'],
                                        counter=value['counter'],refused=True))
            return reply
        self.assertEqual(result.returncode==0,accepted,result.stderr.decode())
        if accepted:return json.loads(result.stdout)['result']
        self.assertEqual(result.stdout,b'')
        self.assertIn(b'authenticated coordinator request refused',result.stderr)

    def acquire(self,node='node-a',counter=1):
        return self.invoke(self.envelope(node,counter,dict(operation='acquire',
            workspace_id='workspace',lease_ms=30000,minimum_generation=0)))

    def records(self):
        return {p.name:p.read_bytes() for p in (self.root/'.hrns').glob('*.json')}

    def test_authenticated_principal_replay_and_stale_owner_rejection(self):
        grant=self.acquire();self.assertEqual(grant['node_id'],'node-a')
        self.assertEqual(grant['generation'],1)
        first=self.records()
        self.invoke(self.envelope('node-a',1,dict(operation='acquire',workspace_id='workspace',
            lease_ms=30000,minimum_generation=0)),accepted=False)
        self.assertEqual(self.records(),first)
        forged=self.envelope('node-b',1,dict(operation='observe',workspace_id='workspace'),key=self.keys['node-a'])
        self.invoke(forged,accepted=False);self.assertEqual(self.records(),first)
        request=dict(operation='check',workspace_id='workspace',generation=1,token=grant['token'])
        self.assertTrue(self.invoke(self.envelope('node-a',2,request))['current'])
        self.invoke(self.envelope('node-b',1,request),refused=True)
        self.assertEqual(self.records()['lease-workspace.json'],first['lease-workspace.json'])
        renewed=self.invoke(self.envelope('node-a',3,dict(request,operation='renew',lease_ms=30000)))
        self.assertEqual(renewed['generation'],1);self.assertEqual(renewed['token'],grant['token'])
        self.invoke(self.envelope('node-a',4,dict(request,operation='release')))
        next_grant=self.acquire('node-b',2);self.assertEqual(next_grant['generation'],2)
        self.invoke(self.envelope('node-a',5,request),refused=True)
        observed=self.invoke(self.envelope('node-b',3,dict(operation='observe',workspace_id='workspace')))
        self.assertNotIn('token',observed);self.assertEqual(observed['node_id'],'node-b')
        before=self.records()
        self.invoke(self.envelope('node-b',2,dict(operation='observe',workspace_id='workspace')),accepted=False)
        self.assertEqual(self.records(),before)

    def test_ungranted_workspace_and_extra_identity_never_mutate_authority(self):
        bad=dict(operation='acquire',workspace_id='other',lease_ms=30000,minimum_generation=0)
        self.invoke(self.envelope('node-a',1,bad),accepted=False)
        self.assertEqual(self.records(),{})
        bad.update(workspace_id='workspace',node_id='node-b')
        self.invoke(self.envelope('node-a',1,bad),accepted=False)
        self.assertEqual(self.records(),{})

    def test_shared_or_unsafe_key_registry_is_refused_before_authority_creation(self):
        self.config['nodes']['node-b']['key_file']=self.config['nodes']['node-a']['key_file']
        self.save_registry();request=dict(operation='observe',workspace_id='workspace')
        self.invoke(self.envelope('node-a',1,request),accepted=False);self.assertEqual(self.records(),{})
        self.config['nodes']['node-b']['key_file']=str(self.base/'node-b.key');self.save_registry()
        (self.base/'node-a.key').chmod(0o644)
        self.invoke(self.envelope('node-a',1,request),accepted=False);self.assertEqual(self.records(),{})

    def test_corrupt_replay_record_is_not_reset_or_used_for_another_grant(self):
        self.acquire();path=self.root/'.hrns/rpc-counter-node-a.json';path.write_text('{')
        before=self.records()
        self.invoke(self.envelope('node-a',2,dict(operation='observe',workspace_id='workspace')),accepted=False)
        self.assertEqual(self.records(),before)

    def test_lost_replay_state_or_readiness_is_never_reinitialized_after_use(self):
        self.acquire()
        for name in ('rpc-counter-node-a.json','rpc-ready.json'):
            with self.subTest(name=name):
                path=self.root/'.hrns'/name;raw=path.read_bytes();path.unlink()
                before=self.records()
                self.invoke(self.envelope('node-a',2,dict(operation='observe',workspace_id='workspace')),accepted=False)
                self.assertEqual(self.records(),before)
                path.write_bytes(raw);path.chmod(0o600)

    def test_authority_tree_loss_and_other_root_cannot_rebootstrap_same_service(self):
        self.acquire()
        seal=self.base/'coordinator-seal-test-service.json';original=seal.read_bytes()
        alternate=self.base/'other-authority';alternate.mkdir()
        request=self.envelope('node-a',2,dict(operation='observe',workspace_id='workspace'))
        result=subprocess.run([str(BIN),'coordinator-rpc',str(alternate),str(self.registry)],
            input=json.dumps(request).encode()+b'\n',capture_output=True,timeout=8)
        self.assertNotEqual(result.returncode,0);self.assertEqual(result.stdout,b'')
        self.assertEqual(seal.read_bytes(),original)
        shutil.rmtree(self.root/'.hrns')
        self.invoke(request,accepted=False)
        self.assertEqual(self.records(),{});self.assertEqual(seal.read_bytes(),original)

    def test_frame_limit_and_truncation_refuse_without_mutation(self):
        valid=json.dumps(self.envelope('node-a',1,dict(operation='observe',workspace_id='workspace')))
        duplicate=(valid[:-1]+',"counter":1}\n').encode()
        for data in (b'x'*4097,b'{}',b'{}\n{}\n',duplicate):
            result=subprocess.run([str(BIN),'coordinator-rpc',str(self.root),str(self.registry)],
                input=data,capture_output=True,timeout=8)
            self.assertNotEqual(result.returncode,0);self.assertEqual(result.stdout,b'')
            self.assertEqual(self.records(),{})

    def test_incomplete_frame_has_absolute_input_deadline(self):
        process=subprocess.Popen([str(BIN),'coordinator-rpc',str(self.root),str(self.registry)],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            started=time.monotonic();process.stdin.write(b'{');process.stdin.flush()
            process.wait(timeout=7)
            elapsed=time.monotonic()-started
            self.assertGreater(elapsed,4);self.assertLess(elapsed,7)
            process.stdin.close();process.stdin=None
            stdout,stderr=process.communicate(timeout=1)
            self.assertNotEqual(process.returncode,0);self.assertEqual(stdout,b'')
            self.assertIn(b'authenticated coordinator request refused',stderr)
            self.assertEqual(self.records(),{})
        finally:
            if process.poll() is None:process.kill();process.communicate(timeout=2)
