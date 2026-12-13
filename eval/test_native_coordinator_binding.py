"""Private registry pins versus declared snapshots; no physical attestation claim."""
import copy
import hashlib
import json
import unittest
import test_native_coordinator_rpc as rpc
import test_native_coordinator_jobs as jobs
canonical=jobs.canonical


def profile(root,binary='1'):
    return dict(root=root,runtime_source_sha256='a'*64,binary_sha256=binary*64,
        plugins_sha256='b'*64,capabilities_sha256='c'*64,actions_sha256='d'*64,
        request_limit=100,token_limit=1000)


class NativeCoordinatorBindingTests(unittest.TestCase):
    save_registry=jobs.NativeCoordinatorJobsTests.save_registry
    envelope=jobs.NativeCoordinatorJobsTests.envelope
    execute=jobs.NativeCoordinatorJobsTests.execute
    call=jobs.NativeCoordinatorJobsTests.call
    publish=jobs.NativeCoordinatorJobsTests.publish
    record=jobs.NativeCoordinatorJobsTests.record

    def setUp(self):
        rpc.NativeCoordinatorRpcTests.setUp(self)
        self.config['version']=3
        for node,entry in self.config['nodes'].items():
            entry['bindings']={'workspace':profile('/nodes/'+node[-1], '1' if node=='node-a' else '2')}
        self.save_registry();self.counter={'node-a':0,'node-b':0}
        self.grant=self.call('acquire',lease_ms=60000,minimum_generation=0)[0]['result']

    def snapshot(self):
        state=jobs.NativeCoordinatorJobsTests.snapshot(self)
        state['execution_bindings']={node:copy.deepcopy(entry['bindings']['workspace']) for node,entry in self.config['nodes'].items()}
        return state

    def claimed(self,state):
        claimed=jobs.NativeCoordinatorJobsTests.claimed(self,state)
        claimed['jobs'][0]['execution_binding_sha256']=hashlib.sha256(canonical(state['execution_bindings']['node-a'])).hexdigest()
        return claimed

    def hashes(self):return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (self.root/'.hrns').glob('*.json')}

    def test_registered_paths_profiles_and_claim_digest_survive_takeover(self):
        queued=self.snapshot();self.publish(queued,'enqueue');running=self.claimed(queued);self.publish(running,'claim',1)
        self.call('release',generation=1,token=self.grant['token'])
        grant=self.call('acquire','node-b',lease_ms=60000,minimum_generation=0)[0]['result']
        unknown=copy.deepcopy(running);unknown.update(root='/nodes/b',owner_generation=2,recovery=dict(owner_node_id='node-b',owner_generation=2))
        unknown['jobs'][0].update(status='unknown',ended_at=3,effects_may_have_occurred=True)
        self.publish(unknown,'takeover',2,node='node-b',grant=grant)
        self.assertEqual(self.call('queue_read','node-b')[1],canonical(unknown))
        self.assertEqual(unknown['jobs'][0]['execution_binding_sha256'],running['jobs'][0]['execution_binding_sha256'])

    def test_declared_binding_forgery_and_opaque_storage_cannot_bypass_pins(self):
        original=self.record().read_bytes()
        invalid=[dict(padding='opaque'),jobs.NativeCoordinatorJobsTests.snapshot(self)]
        for field in ('root','runtime_source_sha256','binary_sha256','plugins_sha256','capabilities_sha256','actions_sha256'):
            state=self.snapshot();state['execution_bindings']['node-a'][field]='/other' if field=='root' else 'f'*64
            if field=='root':state['node_bindings']['node-a']='/other';state['root']='/other'
            invalid.append(state)
        for key,value in [('request_budget',101),('token_budget',1001)]:
            state=self.snapshot();state[key]['limit']=value;invalid.append(state)
        for state in invalid:
            self.publish(state,'forged',accepted=False);self.assertEqual(self.record().read_bytes(),original)
        self.publish(self.snapshot(),'registered')

    def test_missing_or_wrong_execution_hash_refuses_before_claim_publication(self):
        state=self.snapshot();self.publish(state,'enqueue');before=self.record().read_bytes()
        missing=jobs.NativeCoordinatorJobsTests.claimed(self,state)
        self.publish(missing,'missing-hash',1,accepted=False)
        wrong=self.claimed(state);wrong['jobs'][0]['execution_binding_sha256']='e'*64
        self.publish(wrong,'wrong-hash',1,accepted=False)
        self.assertEqual(self.record().read_bytes(),before)
        self.publish(self.claimed(state),'claim',1)

    def test_registry_change_cannot_rebind_live_service(self):
        before=self.hashes()
        self.config['nodes']['node-a']['bindings']['workspace']['binary_sha256']='f'*64;self.save_registry()
        self.call('queue_observe',accepted=False)
        self.assertEqual(self.hashes(),before)
        self.config['version']=2
        for entry in self.config['nodes'].values():entry.pop('bindings')
        self.save_registry();self.call('queue_observe',accepted=False)
        self.assertEqual(self.hashes(),before)

    def test_malformed_profiles_scope_and_cross_node_budget_policies_refuse(self):
        original=copy.deepcopy(self.config);before=self.hashes()
        changes=[('root','relative'),('root','/nodes/../other'),('root','/nodes//a'),
            ('binary_sha256','z'*64),('request_limit',0),('token_limit',1001)]
        for field,value in changes:
            self.config=copy.deepcopy(original);self.config['nodes']['node-a']['bindings']['workspace'][field]=value
            self.save_registry();self.call('queue_observe',accepted=False);self.assertEqual(self.hashes(),before)
        self.config=copy.deepcopy(original);self.config['nodes']['node-a']['bindings']['ungranted']=profile('/other')
        self.save_registry();self.call('queue_observe',accepted=False);self.assertEqual(self.hashes(),before)


class NativeCoordinatorLargeRegistryTests(unittest.TestCase):
    setUp=rpc.NativeCoordinatorRpcTests.setUp
    save_registry=rpc.NativeCoordinatorRpcTests.save_registry
    envelope=rpc.NativeCoordinatorRpcTests.envelope
    invoke=rpc.NativeCoordinatorRpcTests.invoke

    def test_v3_registry_beyond_64k_bootstraps_and_reopens_without_relaxing_v2(self):
        self.config['version']=3;self.config['nodes']={}
        workspaces=['workspace-'+str(n) for n in range(8)]
        for n in range(16):
            node='node-a' if n==0 else 'node-'+str(n)
            key=bytes([n+1])*32;self.keys[node]=key
            key_path=self.base/(node+'.key');key_path.write_bytes(key);key_path.chmod(0o600)
            root='/nodes/'+node+('/'+'segment'*5)*12
            self.config['nodes'][node]=dict(key_file=str(key_path),workspaces=workspaces,
                bindings={workspace:profile(root) for workspace in workspaces})
        self.save_registry();size=self.registry.stat().st_size
        self.assertGreater(size,65536);self.assertLess(size,256*1024)
        request=dict(operation='observe',workspace_id=workspaces[0])
        self.assertEqual(self.invoke(self.envelope('node-a',1,request))['generation'],0)
        self.assertEqual(self.invoke(self.envelope('node-a',2,request))['generation'],0)
        ready=json.loads((self.root/'.hrns/rpc-ready.json').read_bytes());self.assertEqual(ready['version'],4)

    def test_v2_registry_still_refuses_more_than_16k_before_bootstrap(self):
        workspaces=[('workspace-'+str(n)).ljust(64,'w') for n in range(16)]
        self.config['nodes']={}
        for n in range(16):
            node='node-a' if n==0 else 'node-'+str(n)
            key=bytes([n+1])*32;self.keys[node]=key
            path=self.base/(node+'.key');path.write_bytes(key);path.chmod(0o600)
            self.config['nodes'][node]=dict(key_file=str(path),workspaces=workspaces)
        self.save_registry();self.assertGreater(self.registry.stat().st_size,16384)
        request=dict(operation='observe',workspace_id=workspaces[0])
        self.invoke(self.envelope('node-a',1,request),accepted=False)
        self.assertFalse((self.root/'.hrns').exists())
