"""One bounded real-SSH control: native worker/profile lease, no live model/accounts.
Uses an existing parent identity; never copies its private bytes or changes SSH setup.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import time
import uuid

ROOT=Path(__file__).resolve().parents[1]

def digest(path):
    value=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(65536),b''):
            value.update(block)
    return value.hexdigest()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',required=True)
    parser.add_argument('--linux-report',required=True,type=Path)
    parser.add_argument('--ssh-metadata',required=True,type=Path)
    parser.add_argument('--host-binary',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args()
    if args.output.exists():
        parser.error('output exists')
    if len(args.source)!=40 or any(c not in '0123456789abcdef' for c in args.source):
        parser.error('full source SHA required')
    subprocess.run(['git','diff','--quiet',args.source,'--','src','lua','Cargo.toml','Cargo.lock'],cwd=ROOT,check=True)
    linux=json.loads(args.linux_report.read_text())
    if linux['source_commit']!=args.source or not linux['passed'] or not linux['cleanup_confirmed'] or linux['configuration']!='full':
        parser.error('successful matching pinned Full Linux build required')
    binary=Path(linux['binary'])
    if binary.stat().st_size>64*1024*1024 or digest(binary)!=linux['binary_sha256']:
        parser.error('Linux binary differs or exceeds bound')
    connection=json.loads(args.ssh_metadata.read_text())
    if connection.get('proxyjump') or connection.get('proxycommand'):
        parser.error('direct existing SSH connection required')
    identities=[Path(item['path']) for item in connection['identity_candidates'] if item['private'] and item['owned']]
    if len(identities)!=1:
        parser.error('one existing private parent identity required')
    identity=identities[0];host=connection['host'][0];user=connection['user'][0];port=int(connection['port'][0])
    known=[]
    for value in connection.get('known_hosts') or []:
        known.extend(Path(path).expanduser() for path in shlex.split(value))
    pins=[]
    for path in known:
        if not path.is_file():
            continue
        for query in [host if port==22 else f'[{host}]:{port}','rpi-zero2-01']:
            found=subprocess.run(['ssh-keygen','-F',query,'-f',str(path)],capture_output=True,text=True,timeout=8)
            for line in found.stdout.splitlines():
                if not line or line.startswith('#'):
                    continue
                fields=line.split()
                if fields[0].startswith('@'):
                    parser.error('explicit host-key marker needs separate review; no trust fallback')
                if len(fields)>=3:
                    pins.append('test-service '+fields[1]+' '+fields[2])
    if not pins:
        parser.error('existing pinned public host key unavailable')
    pins='\n'.join(sorted(set(pins)))+'\n'
    owner=uuid.uuid4().hex;remote_root='/tmp/hrns-remote-adoption-'+owner
    controller=Path(tempfile.mkdtemp(prefix='hrns-remote-adoption-controller-',dir='/tmp'))
    frozen=controller/'hrns';shutil.copyfile(args.host_binary,frozen);frozen.chmod(0o500)
    os.environ['HRNS_COORDINATOR_BIN']=str(frozen)
    started=time.monotonic();deadline=started+240
    report=dict(kind='native_remote_adoption_real_ssh_development_v1',source_commit=args.source,
        linux_binary_sha256=linux['binary_sha256'],host_binary_sha256=digest(frozen),driver_sha256=digest(__file__),
        host_alias='rpi-zero2-01',remote_namespace=remote_root,model_inference=False,
        provider_kind='one scripted local HTTP response',existing_parent_ssh_identity_used=True,
        private_ssh_identity_copied=False,credentials_in_model_or_evidence=False,
        ssh_account_or_service_settings_changed=False,packages_or_governor_or_swap_changed=False,
        real_remote_transport=True,pi_used=True,physical_worker_takeover_tested=False,
        passed=False,cleanup_confirmed=False,limits=dict(wall_seconds=240,binary_bytes=64*1024*1024,runtime_seconds=35),
        frozen_attempt='one; no lease retry or alternate-identity fallback')
    fixture=None;created=False;stage='identity-preflight'
    pinned_ssh=[]
    def invoke(remote_command,body=None,file=None,timeout=15):
        remaining=deadline-time.monotonic()
        if remaining<=0:
            raise TimeoutError('control wall budget exhausted')
        # Same pinned disk identity and host-key mode as the preflight; no config/agent fallback.
        argv=[*pinned_ssh,remote_command]
        result=subprocess.run(argv,input=body,stdin=file,capture_output=True,timeout=min(timeout,remaining))
        if result.returncode:
            raise RuntimeError('SSH control failed; no fallback or lease replay')
        return result.stdout
    try:
        # Test the exact disk identity/pin mode before creating remote state.
        pin_file=controller/'pins';pin_file.write_text(pins);pin_file.chmod(0o600)
        pinned_ssh[:]=['ssh','-F','/dev/null','-T','-o','BatchMode=yes','-o','IdentitiesOnly=yes',
            '-o','IdentityAgent=none','-o','StrictHostKeyChecking=yes','-o','GlobalKnownHostsFile=/dev/null',
            '-o','HostKeyAlias=test-service','-o','UserKnownHostsFile='+str(pin_file),'-o','ForwardAgent=no',
            '-o','ConnectTimeout=5','-i',str(identity),'-p',str(port),'-l',user,host]
        probe=[*pinned_ssh,'uname','-m']
        test=subprocess.run(probe,capture_output=True,timeout=12)
        if test.returncode or test.stdout.strip()!=b'aarch64':
            raise RuntimeError('pinned disk-identity preflight failed; no credential fallback')
        report['pinned_disk_identity_preflight']=True
        stage='create-owned-namespace'
        invoke(f'umask 077; mkdir -m 700 {remote_root} && mkdir -m 700 {remote_root}/authority && printf %s {owner} > {remote_root}/owner')
        created=True
        stage='upload-pinned-native-binary'
        with binary.open('rb') as stream:
            invoke(f'cat > {remote_root}/hrns && chmod 500 {remote_root}/hrns',file=stream,timeout=60)
        actual=invoke(f'sha256sum {remote_root}/hrns').decode().split()[0]
        if actual!=linux['binary_sha256']:
            raise RuntimeError('remote binary hash differs')
        import test_native_remote_adoption as native
        class RealFixture(native.NativeRemoteAdoptionTests):
            def runTest(self):
                pass
            def prepare_materials(self):
                native.NativeRemoteAdoptionTests.prepare_materials(self)
                self.ssh.chmod(0o700)
                self.ssh.write_text('#!/bin/sh\nexec /usr/bin/ssh "$@" '+remote_root+'/hrns coordinator-rpc '+remote_root+'/authority '+remote_root+'/registry.json\n')
                self.ssh.chmod(0o500)
                public=self.base/'real-pins';public.write_text(pins);public.chmod(0o600)
                self.policy.update(identity_file=str(identity),known_hosts_file=str(public),host=host,user=user,port=port,seconds=5)
        stage='prepare-pinned-worker'
        fixture=RealFixture();fixture.setUp();fixture.remote_ready()
        registry=json.loads(fixture.registry.read_text())
        for node,entry in registry['nodes'].items():
            entry['key_file']=remote_root+'/'+node+'.key'
            invoke(f'cat > {remote_root}/{node}.key && chmod 600 {remote_root}/{node}.key',body=fixture.keys[node])
        invoke(f'cat > {remote_root}/registry.json && chmod 600 {remote_root}/registry.json',body=json.dumps(registry).encode())
        stage='native-profile-bound-runtime-once'
        result=fixture.remote_run()
        if b'Owned runtime response.' not in result.stdout or len(fixture.seen)!=1:
            raise RuntimeError('native runtime response not verified')
        saved=fixture.client_state()
        stage='read-back-token-free-status'
        status=json.loads(invoke(f'{remote_root}/hrns coordinator-status {remote_root}/authority workspace'))
        counter=json.loads(invoke(f'cat {remote_root}/authority/.hrns/rpc-counter-node-a.json'))['counter']
        if status['generation']!=8 or status['node_id']!='node-a' or saved['counter']!=counter or saved['outcome']!='returned':
            raise RuntimeError('native remote read-back differs')
        if 'token' in status or str(identity) in json.dumps(fixture.seen):
            raise RuntimeError('private-reference absence check failed')
        report.update(passed=True,client_counter=saved['counter'],client_outcome=saved['outcome'],server_counter=counter,
            remote_status=status,model_requests=len(fixture.seen),worker_has_local_authority_reference=False,
            worker_has_local_other_node_key=(fixture.base/'node-b.key').exists(),
            retained_worker_profile_sha256=hashlib.sha256(json.dumps(fixture.profile,sort_keys=True,separators=(',',':')).encode()).hexdigest())
        stage='cleanup-owned-namespace'
        invoke(f'test ! -L {remote_root} && test "$(cat {remote_root}/owner)" = {owner} && rm -rf -- {remote_root} && test ! -e {remote_root}')
        report['cleanup_confirmed']=True
    except Exception as error:
        report['passed']=False;report['failure_stage']=stage;report['error_type']=type(error).__name__
        # Do not print exception arguments: they may contain private SSH paths.
        if fixture is not None and hasattr(fixture,'client_root'):
            try:
                state=fixture.client_state();report['client_counter']=state['counter'];report['client_outcome']=state['outcome']
                retained=controller/'retained-client-state';retained.mkdir(mode=0o700)
                for path in (fixture.client_root/'.hrns').glob('*.json'):
                    shutil.copyfile(path,retained/path.name);(retained/path.name).chmod(0o600)
                if fixture.marker.exists():
                    shutil.copyfile(fixture.marker,retained/'enrollment-attempt.json');(retained/'enrollment-attempt.json').chmod(0o600)
            except Exception:
                pass
        report['retained_private_controller']=str(controller)
        report['remote_namespace_retained']=created
    finally:
        if fixture is not None:
            fixture.doCleanups()
        report['elapsed_seconds']=round(time.monotonic()-started,3)
        if report['passed'] and report['cleanup_confirmed']:
            shutil.rmtree(controller)
        args.output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({key:report.get(key) for key in ['passed','cleanup_confirmed','failure_stage','error_type','elapsed_seconds']}))
    return 0 if report['passed'] else 1

if __name__=='__main__':
    raise SystemExit(main())
