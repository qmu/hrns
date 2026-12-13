"""Worker adoption from its own key and authenticated profile-bound service only."""
import json
import subprocess
import unittest
import test_native_runtime_lease as lease


class NativeRemoteAdoptionTests(unittest.TestCase):
    extra_source=lease.NativeRuntimeLeaseTests.extra_source

    def prepare_materials(self):
        self.service=self.base/'service-only';self.service.mkdir(mode=0o700)
        # The service owns a different state/registry and both synthetic node keys.
        # The worker keeps only its own node-a key and no authority reference.
        self.root.rmdir();self.root=self.service/'authority';self.root.mkdir(mode=0o700)
        previous=self.registry;self.registry=self.service/'registry.json';previous.rename(self.registry)
        for node,key in self.keys.items():
            path=self.service/(node+'.key');path.write_bytes(key);path.chmod(0o600)
        source=self.ssh.read_text()
        expected="str(base/'authority'),str(base/'registry.json')"
        replacement="str(base/'service-only/authority'),str(base/'service-only/registry.json')"
        if expected not in source:
            raise AssertionError('service transport routing anchor absent')
        self.ssh.chmod(0o700);self.ssh.write_text(source.replace(expected,replacement));self.ssh.chmod(0o500)
        lease.NativeRuntimeLeaseTests.prepare_materials(self)

    def remote_ready(self,wrong_profile=False,initialize=True):
        extra=self.blueprint_setup()
        self.grant={key:self.grant[key] for key in ['generation','client']}
        self.parent_config.write_text(json.dumps(dict(parent_deployments={'worker':self.grant})))
        profile=dict(self.profile)
        if wrong_profile:
            profile['binary_sha256']='c'*64
        remote_profile=dict(self.profile,root='/remote/node-b')
        registry=dict(version=3,service_id='test-service',nodes={
            'node-a':dict(key_file=str(self.service/'node-a.key'),workspaces=['workspace'],bindings={'workspace':profile}),
            'node-b':dict(key_file=str(self.service/'node-b.key'),workspaces=['workspace'],bindings={'workspace':remote_profile})})
        self.registry.write_text(json.dumps(registry));self.registry.chmod(0o600)
        if initialize:
            self.messages(['initialize_deployment_client'])
            result=self.parent_run(extra);self.assertEqual(result.returncode,0,result.stderr)
        (self.base/'node-b.key').unlink()
        self.assertFalse((self.base/'authority').exists());self.assertFalse((self.base/'registry.json').exists())
        self.assertFalse((self.root/'.hrns').exists());self.assertFalse(self.calls.exists())
        self.assertNotIn('authority',self.grant)

    def remote_run(self,accepted=True,lease_enabled=True,catalog=False):
        fields=dict(self.route_fields)
        if not lease_enabled:
            fields.pop('deployment_lease')
        config=self.base/'remote-runtime.json';config.write_text(json.dumps(dict(deployment_client=self.grant,**fields)))
        self.assertNotIn(str(self.registry),config.read_text());self.assertNotIn(str(self.service/'node-b.key'),config.read_text())
        command=[str(self.executable),'--root',str(self.workspace),'--preset','minimum','--config',str(config)]
        for plugin in self.selected:
            command+=['--plugin',str(plugin)]
        command+=['--list-tools'] if catalog else ['-p','Return the authenticated response.']
        result=subprocess.run(command,capture_output=True,timeout=35,env={'PATH':'','HOME':str(self.base)})
        self.assertEqual(result.returncode==0,accepted,result.stderr)
        return result

    def test_own_key_only_adopts_without_local_registry_or_other_node_key(self):
        self.remote_ready();result=self.remote_run()
        self.assertIn(b'Owned runtime response.',result.stdout);self.assertEqual(self.operations(),['acquire'])
        self.assertEqual((self.workspace/'order.txt').read_text(),'onetwo')
        grant=json.loads((self.root/'.hrns/lease-workspace.json').read_text());self.assertEqual(grant['generation'],8)
        request=json.dumps(self.seen);self.assertNotIn(grant['token'],request)
        self.assertNotIn(str(self.registry),request);self.assertNotIn(str(self.service/'node-b.key'),request)
        self.assertFalse((self.base/'node-b.key').exists())

    def test_peer_profile_mismatch_refuses_before_any_initializer(self):
        self.remote_ready(wrong_profile=True);self.remote_run(accepted=False)
        self.assertEqual(self.operations(),['acquire']);self.assertEqual(self.client_state()['outcome'],'issued')
        self.assertFalse((self.workspace/'order.txt').exists());self.assertEqual(self.seen,[])
        self.assertFalse((self.root/'.hrns/lease-workspace.json').exists())

    def test_omitted_lease_policy_cannot_bypass_peer_proof(self):
        self.remote_ready();self.remote_run(accepted=False,lease_enabled=False)
        self.assertEqual(self.operations(),[]);self.assertFalse((self.workspace/'order.txt').exists());self.assertEqual(self.seen,[])

    def test_untracked_client_is_not_initialized_by_remote_adoption(self):
        self.remote_ready(initialize=False);self.remote_run(accepted=False)
        self.assertFalse(self.marker.exists());self.assertFalse((self.client_root/'.hrns').exists())
        self.assertEqual(self.operations(),[]);self.assertFalse((self.workspace/'order.txt').exists())

    def test_catalog_listing_cannot_acquire_remote_proof(self):
        self.remote_ready();self.remote_run(accepted=False,catalog=True)
        self.assertEqual(self.operations(),[]);self.assertFalse((self.root/'.hrns').exists())

    def test_lost_acquire_remains_issued_and_restart_never_replays(self):
        self.remote_ready();self.mode.write_text('drop-acquire');self.remote_run(accepted=False)
        saved=self.client_state();self.assertEqual(saved['counter'],1);self.assertEqual(saved['outcome'],'issued')
        self.mode.write_text('normal');self.remote_run(accepted=False)
        self.assertEqual(saved,self.client_state());self.assertEqual(self.operations(),['acquire']);self.assertEqual(self.seen,[])

    def test_remote_lease_renewal_needs_no_local_authority(self):
        self.remote_ready();result=self.remote_run()
        self.assertIn(b'Owned runtime response.',result.stdout);self.assertEqual(self.operations(),['acquire','renew'])
        self.assertEqual(self.client_state()['counter'],2);self.assertEqual(self.client_state()['outcome'],'returned')


for name in ['setUp','save_registry','write_policy','invoke','state','parent_setup','parent_run',
             'enrollment_setup','authority_setup','messages','authority_results','initialize','write_grant',
             'blueprint_setup','export','operations','client_state','immutable_state']:
    setattr(NativeRemoteAdoptionTests,name,getattr(lease.NativeRuntimeLeaseTests,name))

if __name__=='__main__':
    unittest.main()
