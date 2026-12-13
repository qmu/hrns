"""Native private client counters and SSH policy. Explicit synthetic SSH backend."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import unittest
import test_native_coordinator_rpc as rpc
BIN=rpc.BIN


class NativeCoordinatorClientTests(unittest.TestCase):
    save_registry=rpc.NativeCoordinatorRpcTests.save_registry

    def setUp(self):
        rpc.NativeCoordinatorRpcTests.setUp(self)
        self.client_root=self.base/'client';self.client_root.mkdir()
        self.mode=self.base/'mode';self.mode.write_text('normal')
        self.calls=self.base/'calls.jsonl'
        self.ssh=self.base/'ssh-control'
        script='''import json,os,subprocess,sys,time
from pathlib import Path
base=Path(BASE)
request=sys.stdin.buffer.readline()
value=json.loads(request)
saved=json.loads((base/'client/.hrns/coordinator-client.json').read_text())
assert saved['counter']==value['counter'] and saved['outcome']=='issued'
with (base/'calls.jsonl').open('a') as stream:
 stream.write(json.dumps(dict(counter=value['counter'],operation=value['request']['operation'],
  persisted_outcome=saved['outcome'],argv=sys.argv[1:],env_names=sorted(os.environ)))+'\\n')
mode=(base/'mode').read_text()
if mode=='stall':time.sleep(10)
result=subprocess.run([BINARY,'coordinator-rpc',str(base/'authority'),str(base/'registry.json')],input=request,capture_output=True)
if mode=='drop':sys.exit(255)
if result.returncode:sys.exit(255)
reply=json.loads(result.stdout)
if mode=='forge':reply['counter']+=1
if mode=='wrong-service':reply['service_id']='other'
if mode=='wrong-workspace':reply['result']['workspace_id']='other'
if mode=='oversized':sys.stdout.write('x'*5000)
else:sys.stdout.write(json.dumps(reply)+'\\n')
'''.replace('BASE',json.dumps(str(self.base))).replace('BINARY',json.dumps(str(BIN)))
        self.ssh.write_text('#!'+sys.executable+'\n'+script);self.ssh.chmod(0o500)
        for name,content in [('identity','synthetic SSH identity'),('pins','test-service ssh-ed25519 synthetic')]:
            path=self.base/name;path.write_text(content);path.chmod(0o600)
        self.config=self.base/'client.json'
        self.policy=dict(version=1,node_id='node-a',service_id='test-service',program=str(self.ssh),
            host='test.invalid',port=22,user='test-user',identity_file=str(self.base/'identity'),
            known_hosts_file=str(self.base/'pins'),key_file=str(self.base/'node-a.key'),seconds=2)
        self.config.write_text(json.dumps(self.policy));self.config.chmod(0o600)
        self.invoke(None,initialize=True)

    def invoke(self,request,accepted=True,initialize=False):
        command='coordinator-client-init' if initialize else 'coordinator-client'
        result=subprocess.run([str(BIN),command,str(self.client_root),str(self.config)],
            input=None if initialize else json.dumps(request).encode()+b'\n',capture_output=True,timeout=6,
            env=dict(os.environ,SSH_AUTH_SOCK='/must-not-forward',SSH_ASKPASS='/must-not-run'))
        self.assertEqual(result.returncode==0,accepted,result.stderr.decode())
        self.assertFalse(any(key in result.stdout+result.stderr for key in self.keys.values()))
        if accepted:return json.loads(result.stdout)
        self.assertEqual(result.stdout,b'')
        self.assertIn(b'no request retried',result.stderr)

    def state(self):return json.loads((self.client_root/'.hrns/coordinator-client.json').read_text())
    def call_records(self):return [json.loads(line) for line in self.calls.read_text().splitlines()] if self.calls.exists() else []
    def observe(self):return dict(operation='observe',workspace_id='workspace')

    def test_private_counter_precedes_transport_and_fixed_ssh_policy(self):
        response=self.invoke(dict(operation='acquire',workspace_id='workspace',lease_ms=30000,minimum_generation=0))
        grant=response['result'];self.assertEqual(grant['generation'],1)
        self.invoke(dict(operation='check',workspace_id='workspace',generation=1,token=grant['token']))
        self.assertEqual(self.state()['counter'],2);self.assertEqual(self.state()['outcome'],'returned')
        calls=self.call_records();self.assertEqual([row['counter'] for row in calls],[1,2])
        options=calls[0]['argv']
        for option in ('StrictHostKeyChecking=yes','IdentityAgent=none','ForwardAgent=no',
            'ClearAllForwardings=yes','GlobalKnownHostsFile=/dev/null','ControlMaster=no',
            'UserKnownHostsFile='+str(self.base/'pins'),'HostKeyAlias=test-service'):
            self.assertIn(option,options)
        self.assertEqual(options[:2],['-F','/dev/null']);self.assertEqual(options[-1],'test.invalid')
        self.assertNotIn('SSH_AUTH_SOCK',calls[0]['env_names']);self.assertNotIn('SSH_ASKPASS',calls[0]['env_names'])

    def test_authenticated_refusal_settles_counter_and_allows_later_acquire(self):
        acquire=dict(operation='acquire',workspace_id='workspace',lease_ms=30000,minimum_generation=0)
        grant=self.invoke(acquire)['result'];self.assertEqual(grant['generation'],1)
        # A live lease refuses another acquire. The refusal is a known outcome, not transport loss.
        self.invoke(acquire,accepted=False)
        self.assertEqual(self.state()['counter'],2);self.assertEqual(self.state()['outcome'],'refused')
        self.invoke(dict(operation='release',workspace_id='workspace',generation=1,token=grant['token']))
        later=self.invoke(dict(acquire,minimum_generation=1))['result']
        self.assertEqual(later['generation'],2);self.assertEqual(self.state()['outcome'],'returned')
        self.assertEqual([row['counter'] for row in self.call_records()],[1,2,3,4])

    def test_lost_response_spends_counter_without_replaying_acquire(self):
        self.mode.write_text('drop')
        self.invoke(dict(operation='acquire',workspace_id='workspace',lease_ms=30000,minimum_generation=0),accepted=False)
        self.assertEqual(self.state()['counter'],1);self.assertEqual(self.state()['outcome'],'issued')
        self.assertEqual(len(self.call_records()),1)
        self.mode.write_text('normal');observed=self.invoke(self.observe())
        self.assertEqual(observed['counter'],2);self.assertEqual(observed['result']['generation'],1)
        self.assertEqual([row['operation'] for row in self.call_records()],['acquire','observe'])

    def test_response_identity_size_and_semantic_mismatch_are_unknown_not_success(self):
        for mode in ('forge','oversized','wrong-workspace','wrong-service'):
            with self.subTest(mode=mode):
                self.mode.write_text(mode);before=self.state()['counter']
                self.invoke(self.observe(),accepted=False)
                self.assertEqual(self.state()['counter'],before+1)
                self.assertEqual(self.state()['outcome'],'issued')
        self.assertEqual(len(self.call_records()),4)

    def test_changed_pins_lost_state_and_reinit_refuse_before_transport(self):
        self.invoke(None,initialize=True,accepted=False)
        pins=self.base/'pins';original=pins.read_bytes();pins.write_text('changed pins')
        self.invoke(self.observe(),accepted=False);self.assertEqual(self.call_records(),[])
        pins.write_bytes(original)
        state=self.client_root/'.hrns/coordinator-client.json';state.unlink()
        self.invoke(self.observe(),accepted=False);self.invoke(None,initialize=True,accepted=False)
        self.assertFalse(state.exists());self.assertEqual(self.call_records(),[])

    def test_transport_deadline_spends_one_counter_and_does_not_wait_for_server(self):
        self.mode.write_text('stall');started=time.monotonic()
        self.invoke(self.observe(),accepted=False)
        self.assertLess(time.monotonic()-started,4)
        self.assertEqual(self.state()['counter'],1);self.assertEqual(self.state()['outcome'],'issued')
        self.assertEqual(len(self.call_records()),1)

    def test_invalid_request_corrupt_or_exhausted_counter_never_starts_transport(self):
        self.invoke(dict(self.observe(),node_id='node-b'),accepted=False)
        self.assertEqual(self.call_records(),[])
        path=self.client_root/'.hrns/coordinator-client.json';initial=self.state()
        exhausted=dict(initial,counter=2**64-1,outcome='issued',request_sha256='a'*64)
        for raw in ('{',json.dumps(exhausted)):
            with self.subTest(raw=raw[:20]):
                path.write_text(raw)
                self.invoke(self.observe(),accepted=False)
                self.assertEqual(path.read_text(),raw);self.assertEqual(self.call_records(),[])
