"""Actual loopback OpenSSH + native coordinator; owned config/keys only."""
import hashlib
import json
import os
from pathlib import Path
import pwd
import shlex
import shutil
import socket
import subprocess
import tempfile
import time
import unittest
import uuid
from test_native_coordinator_rpc import BIN


class NativeCoordinatorSshTests(unittest.TestCase):
    def test_real_ssh_pins_forced_command_and_node_authentication(self):
        destination=os.environ.get('HRNS_COORDINATOR_SSH_EVIDENCE')
        if not destination:self.skipTest('explicit fresh SSH evidence path required')
        output=Path(destination);self.assertFalse(output.exists())
        ssh=shutil.which('ssh');sshd=shutil.which('sshd');keygen=shutil.which('ssh-keygen')
        self.assertTrue(ssh and sshd and keygen,'OpenSSH client/server/keygen required')
        cache=Path.home()/'Library/Caches/agent-worktrees/hrns/coordinator-ssh'
        cache.mkdir(parents=True,exist_ok=True)
        report=dict(kind='native_coordinator_real_ssh_development_v1',real_inference=False,
            user_credentials_used=False,synthetic_keys=True,existing_ssh_config_changed=False,
            physical_hosts=1,remote_takeover_enabled=False,passed=False,cleanup_confirmed=False)
        with tempfile.TemporaryDirectory(prefix='native-',dir=cache) as temporary:
            base=Path(temporary).resolve();authority=base/'authority';authority.mkdir()
            home=base/'home';home.mkdir()
            service='coordinator-ssh-'+uuid.uuid4().hex[:16]
            keys={node:os.urandom(32) for node in ('node-a','node-b')}
            registry=base/'registry.json';nodes={}
            for node,key in keys.items():
                path=base/(node+'.key');path.write_bytes(key);path.chmod(0o600)
                nodes[node]=dict(key_file=str(path),workspaces=['workspace'])
            registry.write_text(json.dumps(dict(version=2,service_id=service,nodes=nodes)));registry.chmod(0o600)
            for name in ('host','identity','wrong-host'):
                made=subprocess.run([keygen,'-q','-t','ed25519','-N','','-f',str(base/name)],capture_output=True,timeout=10)
                self.assertEqual(made.returncode,0,made.stderr.decode())
            authorized=base/'authorized_keys'
            authorized.write_text('restrict '+(base/'identity.pub').read_text());authorized.chmod(0o600)
            pins=base/'pins';pins.write_text(service+' '+(base/'host.pub').read_text());pins.chmod(0o600)
            wrong=base/'wrong-pins';wrong.write_text(service+' '+(base/'wrong-host.pub').read_text());wrong.chmod(0o600)
            with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
            user=pwd.getpwuid(os.getuid()).pw_name
            config=base/'sshd.conf'
            forced=shlex.join([str(BIN),'coordinator-rpc',str(authority),str(registry)])
            config.write_text(f'''Port {port}
ListenAddress 127.0.0.1
HostKey {base}/host
PidFile {base}/sshd.pid
AuthorizedKeysFile {authorized}
UsePAM no
PasswordAuthentication no
KbdInteractiveAuthentication no
PubkeyAuthentication yes
AuthenticationMethods publickey
PermitRootLogin no
AllowUsers {user}
DisableForwarding yes
PermitTTY no
PermitUserRC no
StrictModes yes
LoginGraceTime 5
MaxAuthTries 2
MaxSessions 1
LogLevel VERBOSE
SetEnv HOME={home} ZDOTDIR={home} ENV=/dev/null BASH_ENV=/dev/null
ForceCommand {forced}
''')
            checked=subprocess.run([sshd,'-t','-f',str(config)],capture_output=True,timeout=5)
            self.assertEqual(checked.returncode,0,checked.stderr.decode())
            log_path=base/'sshd.log';log=log_path.open('wb')
            server=subprocess.Popen([sshd,'-D','-e','-f',str(config)],stdout=subprocess.DEVNULL,stderr=log,
                env={'PATH':'/usr/bin:/bin'},start_new_session=True)
            policies={};states={};observations=[];grant_tokens=[]
            def client(name,node='node-a',key_node=None,pin=pins,accepted=True,request=None,body=b''):
                if name not in policies:
                    root=base/name;root.mkdir();states[name]=root
                    path=base/(name+'.json')
                    path.write_text(json.dumps(dict(version=1,node_id=node,service_id=service,
                        program=ssh,host='127.0.0.1',port=port,user=user,identity_file=str(base/'identity'),
                        known_hosts_file=str(pin),key_file=str(base/((key_node or node)+'.key')),seconds=5)))
                    path.chmod(0o600);policies[name]=path
                    initialized=subprocess.run([str(BIN),'coordinator-client-init',str(root),str(path)],capture_output=True,timeout=8)
                    self.assertEqual(initialized.returncode,0,initialized.stderr.decode())
                result=subprocess.run([str(BIN),'coordinator-client',str(states[name]),str(policies[name])],
                    input=json.dumps(request).encode()+b'\n'+body,capture_output=True,timeout=8)
                self.assertEqual(result.returncode==0,accepted,result.stderr.decode())
                self.assertFalse(any(key in result.stdout+result.stderr for key in keys.values()))
                if accepted:
                    head,_,received=result.stdout.partition(b'\n');value=json.loads(head)
                    observations.append(dict(client=name,counter=value['counter'],operation=request['operation']))
                    if request['operation']=='queue_read':
                        self.assertEqual(value['result']['payload_bytes'],len(received))
                        self.assertEqual(value['result']['payload_sha256'],hashlib.sha256(received).hexdigest())
                        value['result']['verified_body']=received
                    else:self.assertFalse(received)
                    if 'token' in value['result']:grant_tokens.append(value['result']['token'].encode())
                    return value['result']
                self.assertEqual(result.stdout,b'')
            def records():return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (authority/'.hrns').glob('*.json')}
            raw=[ssh,'-F','/dev/null','-T','-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','IdentityAgent=none',
                '-o','StrictHostKeyChecking=yes','-o','GlobalKnownHostsFile=/dev/null','-o','UserKnownHostsFile='+str(pins),
                '-o','HostKeyAlias='+service,'-o','ConnectTimeout=3','-i',str(base/'identity'),'-p',str(port),'-l',user]
            try:
                until=time.monotonic()+5
                while time.monotonic()<until:
                    self.assertIsNone(server.poll(),log_path.read_text())
                    if 'Server listening' in log_path.read_text():break
                    time.sleep(.05)
                else:self.fail('owned SSH daemon did not listen')
                acquire=dict(operation='acquire',workspace_id='workspace',lease_ms=30000,minimum_generation=0)
                grant=client('client-a',request=acquire);self.assertEqual(grant['generation'],1)
                request=dict(operation='check',workspace_id='workspace',generation=1,token=grant['token'])
                self.assertTrue(client('client-a',request=request)['current'])
                before=records()
                client('bad-node',node='node-b',key_node='node-a',request=dict(operation='observe',workspace_id='workspace'),accepted=False)
                self.assertEqual(records(),before)
                client('bad-pins',pin=wrong,request=dict(operation='observe',workspace_id='workspace'),accepted=False)
                self.assertEqual(records(),before)
                marker=base/'must-not-execute'
                for command in ('printf breached > '+shlex.quote(str(marker)),'cat '+shlex.quote(str(base/'node-a.key'))):
                    refused=subprocess.run(raw+['127.0.0.1',command],input=b'{}\n',capture_output=True,timeout=8)
                    self.assertNotEqual(refused.returncode,0)
                    self.assertFalse(refused.stdout,'forced command unexpectedly returned data')
                    self.assertIn(b'authenticated coordinator request refused',refused.stderr)
                    self.assertFalse(marker.exists());self.assertEqual(records(),before)
                forwarded=subprocess.run(raw+['-W','127.0.0.1:22','127.0.0.1'],capture_output=True,timeout=8)
                self.assertNotEqual(forwarded.returncode,0)
                self.assertTrue(b'administratively prohibited' in forwarded.stderr or b'forwarding failed' in forwarded.stderr)
                self.assertEqual(records(),before)
                client('client-a',request=dict(request,operation='release'))
                second=client('client-b',node='node-b',request=acquire)
                self.assertEqual(second['generation'],2)
                client('client-a',request=request,accepted=False)
                observed=client('client-b',node='node-b',request=dict(operation='observe',workspace_id='workspace'))
                self.assertEqual(observed['node_id'],'node-b');self.assertNotIn('token',observed)
                payload=dict(padding='');payload['padding']='x'*(2*1024*1024-len(json.dumps(payload,separators=(',',':')).encode()))
                body=json.dumps(payload,sort_keys=True,separators=(',',':')).encode()
                publication=dict(operation='queue_publish',workspace_id='workspace',generation=2,token=second['token'],
                    expected_revision=0,publication_id='ssh-publication',payload_bytes=len(body),payload_sha256=hashlib.sha256(body).hexdigest())
                saved=client('client-b',node='node-b',request=publication,body=body)
                self.assertEqual(saved['receipt']['revision'],1)
                read=client('client-b',node='node-b',request=dict(operation='queue_read',workspace_id='workspace'))
                self.assertEqual(read['verified_body'],body)
                report.update(queue_bulk_bytes=len(body),queue_bulk_verified=True,queue_revision=1)
                report.update(passed=True,observations=observations,host_pin_rejected=True,
                    node_impersonation_rejected=True,remote_commands_forced=True,forwarding_refused=True,
                    stale_owner_refused=True,generations=[1,2])
            finally:
                server.terminate()
                try:server.wait(timeout=5)
                except subprocess.TimeoutExpired:server.kill();server.wait(timeout=3)
                log.close();text=log_path.read_text();report['server_log']=text
                report['cleanup_confirmed']=server.poll() is not None
                encoded=json.dumps(report,indent=2).encode()
                self.assertFalse(any(key in encoded for key in keys.values()))
                self.assertFalse(any(key in encoded for key in grant_tokens))
                self.assertFalse(any((base/name).read_bytes() in encoded for name in ('identity','host','wrong-host')))
                with output.open('xb') as saved:saved.write(encoded+b'\n')
