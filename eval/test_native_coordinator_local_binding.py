"""Private client v2 local root/file preflight; synthetic credentials only."""
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
import test_native_coordinator_rpc as rpc
import test_native_coordinator_binding as binding
canonical=binding.canonical


class NativeCoordinatorLocalBindingTests(unittest.TestCase):
    save_registry=rpc.NativeCoordinatorRpcTests.save_registry

    def setUp(self):
        rpc.NativeCoordinatorRpcTests.setUp(self)
        self.workspace=self.base/'workspace';self.workspace.mkdir()
        self.root_client=self.base/'client';self.root_client.mkdir()
        self.executable=self.base/'installed-hrns';shutil.copyfile(rpc.BIN,self.executable);self.executable.chmod(0o500)
        self.calls=self.base/'calls';self.mode=self.base/'mode';self.mode.write_text('normal')
        self.ssh=self.base/'ssh-control'
        script='''import hashlib,json,subprocess,sys
from pathlib import Path
base=Path(BASE)
wire=sys.stdin.buffer.read();request=json.loads(wire.split(b'\\n',1)[0])
with (base/'calls').open('ab') as out:out.write(b'called\\n')
if (base/'mode').read_text()=='wrong-local':
 profile=json.loads((base/'client.json').read_text())['local_binding']['profile']
 profile['binary_sha256']='0'*64
 body=json.dumps(dict(execution_bindings={'node-a':profile}),sort_keys=True,separators=(',',':')).encode()
 result=dict(workspace_id='workspace',revision=1,payload_bytes=len(body),payload_sha256=hashlib.sha256(body).hexdigest())
 header=dict(version=2,service_id='test-service',node_id='node-a',counter=request['counter'],result=result)
 sys.stdout.buffer.write(json.dumps(header).encode()+b'\\n'+body)
else:
 result=subprocess.run([BINARY,'coordinator-rpc',str(base/'authority'),str(base/'registry.json')],input=wire,capture_output=True)
 mode=(base/'mode').read_text()
 if result.returncode==0 and ((mode=='swap-read' and request['request']['operation']=='queue_read') or (mode=='swap-publish' and request['request']['operation']=='queue_publish')):
  (base/'workspace').rename(base/'workspace-original')
  (base/'workspace').mkdir()
  (base/'workspace/input.txt').write_bytes(b'before')
 if result.returncode==0 and mode=='change-material-publish' and request['request']['operation']=='queue_publish':
  (base/'deployment/plugins/plugin.lua').write_bytes(b'tampered plugin')
 sys.stdout.buffer.write(result.stdout);sys.exit(result.returncode)
'''.replace('BASE',json.dumps(str(self.base))).replace('BINARY',json.dumps(str(rpc.BIN)))
        self.ssh.write_text('#!'+sys.executable+'\n'+script);self.ssh.chmod(0o500)
        for name in ('identity','pins'):
            p=self.base/name;p.write_text('synthetic fixture');p.chmod(0o600)
        self.profile=binding.profile(str(self.workspace));self.profile['binary_sha256']=hashlib.sha256(self.executable.read_bytes()).hexdigest()
        self.config=self.base/'client.json'
        self.policy=dict(version=2,node_id='node-a',service_id='test-service',program=str(self.ssh),host='test.invalid',port=22,
            user='test-user',identity_file=str(self.base/'identity'),known_hosts_file=str(self.base/'pins'),
            key_file=str(self.base/'node-a.key'),seconds=3,local_binding=dict(workspace_id='workspace',profile=self.profile))
        self.prepare_materials()
        self.write_policy()
        # Server pins declare profiles; only the local client's root/binary are checked here.
        self.registry_policy=json.loads(self.registry.read_bytes());self.registry_policy['version']=3
        for node,entry in self.registry_policy['nodes'].items():
            entry['bindings']={'workspace':self.profile if node=='node-a' else binding.profile('/nodes/b','2')}
        self.registry.write_bytes(canonical(self.registry_policy));self.registry.chmod(0o600)
        self.invoke(initialize=True)

    def prepare_materials(self):pass

    def write_policy(self):self.config.write_bytes(canonical(self.policy));self.config.chmod(0o600)

    def invoke(self,request=None,body=b'',initialize=False,accepted=True,root=None,config=None,executable=None):
        result=subprocess.run([str(executable or self.executable),'coordinator-client-init' if initialize else 'coordinator-client',
            str(root or self.root_client),str(config or self.config)],input=None if initialize else canonical(request)+b'\n'+body,
            capture_output=True,timeout=8)
        self.assertEqual(result.returncode==0,accepted,result.stderr.decode())
        if not accepted:self.assertEqual(result.stdout,b'');return
        header,_,self.last_body=result.stdout.partition(b'\n')
        return json.loads(header)

    def fresh(self,name):
        root=self.base/name;root.mkdir();return root
    def state(self):return json.loads((self.root_client/'.hrns/coordinator-client.json').read_bytes())
    def observe(self):return dict(operation='observe',workspace_id='workspace')

    def test_canonical_workspace_and_installed_binary_preflight_allows_private_client(self):
        result=self.invoke(self.observe());self.assertEqual(result['counter'],1)
        self.assertEqual(self.state()['outcome'],'returned');self.assertEqual(self.calls.read_bytes(),b'called\n')

    def test_registered_snapshot_claim_and_read_match_checked_local_profile(self):
        grant=self.invoke(dict(operation='acquire',workspace_id='workspace',lease_ms=60000,minimum_generation=0))['result']
        state=binding.jobs.NativeCoordinatorJobsTests.snapshot(self)
        state['root']=str(self.workspace);state['node_bindings']['node-a']=str(self.workspace)
        state['execution_bindings']={node:entry['bindings']['workspace'] for node,entry in self.registry_policy['nodes'].items()}
        def publish(value,revision,publication):
            body=canonical(value)
            return self.invoke(dict(operation='queue_publish',workspace_id='workspace',generation=grant['generation'],token=grant['token'],
                expected_revision=revision,publication_id=publication,payload_bytes=len(body),payload_sha256=hashlib.sha256(body).hexdigest()),body)
        publish(state,0,'enqueue')
        running=binding.jobs.NativeCoordinatorJobsTests.claimed(self,state)
        running['jobs'][0]['execution_binding_sha256']=hashlib.sha256(canonical(self.profile)).hexdigest()
        publish(running,1,'claim')
        read=self.invoke(dict(operation='queue_read',workspace_id='workspace'))
        self.assertEqual(read['result']['revision'],2);self.assertEqual(self.last_body,canonical(running))
        self.assertEqual(self.state()['counter'],4);self.assertEqual(self.state()['outcome'],'returned')

    def bound_job(self,typed=False):
        source=self.workspace/'input.txt';source.write_bytes(b'before')
        receipt=dict(bytes=6,sha256=hashlib.sha256(b'before').hexdigest())
        grant=self.invoke(dict(operation='acquire',workspace_id='workspace',lease_ms=60000,minimum_generation=0))['result']
        state=binding.jobs.NativeCoordinatorJobsTests.snapshot(self)
        state['root']=str(self.workspace);state['node_bindings']['node-a']=str(self.workspace)
        state['execution_bindings']={node:entry['bindings']['workspace'] for node,entry in self.registry_policy['nodes'].items()}
        if typed:
            directory=self.workspace/'pipeline-jobs';directory.mkdir();snapshot=directory/'job.json';snapshot.write_bytes(b'{}')
            state['jobs'][0]['pipeline_start']=dict(path='pipeline-jobs/job.json',sha256=hashlib.sha256(b'{}').hexdigest(),
                bindings={'input.txt':receipt})
        else:state['jobs'][0]['input_bindings']={'input.txt':receipt}
        self.publish_bound(state,grant,0,'enqueue-input')
        running=binding.jobs.NativeCoordinatorJobsTests.claimed(self,state)
        running['jobs'][0]['execution_binding_sha256']=hashlib.sha256(canonical(self.profile)).hexdigest()
        return source,grant,running

    def publish_bound(self,state,grant,revision,publication,accepted=True):
        body=canonical(state)
        return self.invoke(dict(operation='queue_publish',workspace_id='workspace',generation=grant['generation'],token=grant['token'],
            expected_revision=revision,publication_id=publication,payload_bytes=len(body),payload_sha256=hashlib.sha256(body).hexdigest()),body,accepted=accepted)

    def test_changed_missing_linked_inputs_never_publish_a_new_claim(self):
        source,grant,running=self.bound_job();record=self.root/'.hrns/rpc-queue-workspace.json';before=record.read_bytes()
        outside=self.base/'outside-input';outside.write_bytes(b'before')
        for condition in ('changed-size','changed-bytes','missing','symlink','hardlink'):
            source.unlink()
            if condition=='changed-size':source.write_bytes(b'changed')
            elif condition=='changed-bytes':source.write_bytes(b'xxxxxx')
            elif condition=='symlink':source.symlink_to(outside)
            elif condition=='hardlink':os.link(outside,source)
            self.publish_bound(running,grant,1,'claim-invalid',accepted=False)
            self.assertEqual(record.read_bytes(),before)
            if source.exists() or source.is_symlink():source.unlink()
            source.write_bytes(b'before')
        self.assertEqual(self.state()['counter'],7) # acquire + enqueue + five observations, no claim
        self.publish_bound(running,grant,1,'claim-valid')
        self.assertEqual(self.state()['counter'],9)
        self.assertEqual(json.loads(record.read_bytes())['revision'],2)

    def test_running_job_can_publish_stop_after_its_own_input_writes(self):
        source,grant,running=self.bound_job();self.publish_bound(running,grant,1,'claim-valid')
        source.write_bytes(b'after!')
        stopping=copy.deepcopy(running);stopping['jobs'][0]['cancel_requested_at']=4
        self.publish_bound(stopping,grant,2,'stop-running')
        self.assertEqual(self.state()['counter'],6) # two observations and four actual requests
        record=json.loads((self.root/'.hrns/rpc-queue-workspace.json').read_bytes())
        self.assertEqual(record['payload']['jobs'][0]['cancel_requested_at'],4)

    def test_typed_snapshot_and_nested_input_hashes_are_checked_before_claim(self):
        source,grant,running=self.bound_job(typed=True);record=self.root/'.hrns/rpc-queue-workspace.json';before=record.read_bytes()
        snapshot=self.workspace/'pipeline-jobs/job.json';snapshot.write_bytes(b'{"changed":true}')
        self.publish_bound(running,grant,1,'changed-snapshot',accepted=False);self.assertEqual(record.read_bytes(),before)
        snapshot.write_bytes(b'{}');source.write_bytes(b'after!')
        self.publish_bound(running,grant,1,'changed-nested',accepted=False);self.assertEqual(record.read_bytes(),before)
        source.write_bytes(b'before');self.publish_bound(running,grant,1,'typed-claim')
        self.assertEqual(self.state()['counter'],6)
        self.assertEqual(json.loads(record.read_bytes())['revision'],2)

    def restore_workspace(self):
        self.workspace.rename(self.base/'workspace-replacement')
        (self.base/'workspace-original').rename(self.workspace)
        self.mode.write_text('normal')

    def test_replaced_workspace_between_requests_cannot_reuse_private_client_binding(self):
        original=self.workspace.stat().st_ino
        self.workspace.rename(self.base/'workspace-original');self.workspace.mkdir()
        self.assertNotEqual(self.workspace.stat().st_ino,original)
        self.invoke(self.observe(),accepted=False)
        self.assertEqual(self.state()['counter'],0);self.assertFalse(self.calls.exists())
        self.invoke(initialize=True,accepted=False);self.assertEqual(self.state()['counter'],0)
        self.restore_workspace();self.invoke(self.observe())
        self.assertEqual(self.state()['counter'],1)

    def test_workspace_replacement_during_preflight_read_does_not_publish_claim(self):
        _,grant,running=self.bound_job();record=self.root/'.hrns/rpc-queue-workspace.json';before=record.read_bytes()
        self.mode.write_text('swap-read')
        self.publish_bound(running,grant,1,'claim',accepted=False)
        self.assertEqual(self.state()['counter'],3);self.assertEqual(self.state()['outcome'],'issued')
        self.assertEqual(record.read_bytes(),before)
        self.mode.write_text('normal');self.invoke(self.observe(),accepted=False)
        self.assertEqual(self.state()['counter'],3)
        self.restore_workspace();self.publish_bound(running,grant,1,'claim')
        self.assertEqual(json.loads(record.read_bytes())['revision'],2)

    def test_applied_publication_with_late_workspace_swap_stays_unknown_until_restored_lookup(self):
        _,grant,running=self.bound_job();record=self.root/'.hrns/rpc-queue-workspace.json'
        self.mode.write_text('swap-publish')
        self.publish_bound(running,grant,1,'applied-claim',accepted=False)
        self.assertEqual(self.state()['counter'],4);self.assertEqual(self.state()['outcome'],'issued')
        self.assertEqual(json.loads(record.read_bytes())['revision'],2)
        self.restore_workspace()
        result=self.invoke(dict(operation='queue_publication',workspace_id='workspace',publication_id='applied-claim'))
        self.assertEqual(result['result']['receipt']['revision'],2)
        self.assertEqual(self.state()['counter'],5);self.assertEqual(self.state()['outcome'],'returned')
        self.assertEqual(json.loads(record.read_bytes())['revision'],2)

    def test_wrong_installed_binary_digest_refuses_even_fresh_initialization(self):
        self.policy['local_binding']['profile']['binary_sha256']='0'*64;self.write_policy();root=self.fresh('wrong-binary')
        self.invoke(initialize=True,root=root,accepted=False)
        self.assertFalse((root/'.hrns').exists());self.assertFalse(self.calls.exists())

    def test_private_config_keys_pins_and_ssh_program_cannot_be_inside_job_workspace(self):
        original=copy.deepcopy(self.policy)
        for field in ('identity_file','known_hosts_file','key_file','program'):
            self.policy=copy.deepcopy(original);p=self.workspace/field
            shutil.copyfile(self.policy[field],p);p.chmod(0o500 if field=='program' else 0o600)
            self.policy[field]=str(p);self.write_policy();root=self.fresh('inside-'+field)
            self.invoke(initialize=True,root=root,accepted=False);self.assertFalse((root/'.hrns').exists())
        self.policy=original;self.write_policy();inside=self.workspace/'client.json';shutil.copyfile(self.config,inside);inside.chmod(0o600)
        root=self.fresh('inside-config');self.invoke(initialize=True,root=root,config=inside,accepted=False)
        self.assertFalse((root/'.hrns').exists());self.assertFalse(self.calls.exists())

    def test_state_or_installed_executable_inside_workspace_refuses_without_state_files(self):
        state=self.workspace/'state';state.mkdir()
        self.invoke(initialize=True,root=state,accepted=False);self.assertFalse((state/'.hrns').exists())
        executable=self.workspace/'hrns';shutil.copyfile(self.executable,executable);executable.chmod(0o500)
        root=self.fresh('inside-executable');self.invoke(initialize=True,root=root,executable=executable,accepted=False)
        self.assertFalse((root/'.hrns').exists());self.assertFalse(self.calls.exists())

    def test_symlink_workspace_and_wrong_request_scope_refuse_before_transport(self):
        alias=self.base/'workspace-alias';alias.symlink_to(self.workspace,target_is_directory=True)
        self.policy['local_binding']['profile']['root']=str(alias);self.write_policy();root=self.fresh('symlink-state')
        self.invoke(initialize=True,root=root,accepted=False);self.assertFalse((root/'.hrns').exists())
        self.policy['local_binding']['profile']['root']=str(self.workspace);self.write_policy()
        self.invoke(dict(operation='observe',workspace_id='other'),accepted=False)
        self.assertEqual(self.state()['counter'],0);self.assertFalse(self.calls.exists())

    def test_forged_snapshot_profile_is_refused_before_counter_or_ssh(self):
        profile=copy.deepcopy(self.profile);profile['binary_sha256']='0'*64
        body=canonical(dict(execution_bindings={'node-a':profile}))
        request=dict(operation='queue_publish',workspace_id='workspace',generation=1,token='0'*64,
            expected_revision=0,publication_id='forged',payload_bytes=len(body),payload_sha256=hashlib.sha256(body).hexdigest())
        self.invoke(request,body,accepted=False)
        self.assertEqual(self.state()['counter'],0);self.assertFalse(self.calls.exists())

    def test_forged_read_profile_keeps_issued_instead_of_returned(self):
        self.mode.write_text('wrong-local')
        self.invoke(dict(operation='queue_read',workspace_id='workspace'),accepted=False)
        self.assertEqual(self.state()['counter'],1);self.assertEqual(self.state()['outcome'],'issued')
        self.assertEqual(self.calls.read_bytes(),b'called\n')
