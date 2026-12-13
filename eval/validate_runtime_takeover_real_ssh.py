"""P6 long-running Full-runtime takeover over real SSH (rpi-zero2-01 authority).
A native runtime on this Mac holds a profile-bound lease across many model turns
(renewing at native gates), is SIGKILLed, node-b on the Pi takes over after expiry,
and a restarted node-a runtime fails closed while node-b holds, then resumes at a
higher generation after node-b releases. Scripted local provider; no live model.

Based on: one bounded real-SSH control: native worker/profile lease, no live model/accounts.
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
TURN_SECONDS=6
TURNS=12
KILL_AFTER=40
TURNS_OVERRIDE=[False]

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
    started=time.monotonic();deadline=started+1500
    report=dict(kind='p6_runtime_takeover_real_ssh_v1',source_commit=args.source,
        linux_binary_sha256=linux['binary_sha256'],host_binary_sha256=digest(frozen),driver_sha256=digest(__file__),
        host_alias='rpi-zero2-01',remote_namespace=remote_root,model_inference=False,
        provider_kind='one scripted local HTTP response',existing_parent_ssh_identity_used=True,
        private_ssh_identity_copied=False,credentials_in_model_or_evidence=False,
        ssh_account_or_service_settings_changed=False,packages_or_governor_or_swap_changed=False,
        real_remote_transport=True,pi_used=True,physical_worker_takeover_tested=False,
        passed=False,cleanup_confirmed=False,limits=dict(wall_seconds=1500,binary_bytes=64*1024*1024,runtime_seconds=35),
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
        import gzip
        packed=gzip.compress(binary.read_bytes(),9)
        report['upload_compressed_bytes']=len(packed)
        invoke(f'gunzip -c > {remote_root}/hrns && chmod 500 {remote_root}/hrns',body=packed,timeout=900)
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
        import http.server,threading
        seen=[]
        class Provider(http.server.BaseHTTPRequestHandler):
            def log_message(self,*a):pass
            def do_POST(self):
                seen.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                time.sleep(TURN_SECONDS)
                message=dict(role='assistant',content=None,tool_calls=[dict(id=f'p{len(seen)}',type='function',
                    function=dict(name='hrns_turn_probe',arguments='{}'))]) if len(seen)<TURNS and not TURNS_OVERRIDE[0] else dict(role='assistant',content='Long runtime finished.')
                body=json.dumps(dict(choices=[dict(message=message)],usage=dict(total_tokens=2))).encode()
                self.send_response(200);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
        # The provider URL is part of the pinned execution policy, so keep the fixture's
        # server and port and swap only its request handler.
        import gc
        port=int(fixture.route_fields['base_url'].rsplit(':',1)[1].split('/')[0])
        servers=[o for o in gc.get_objects() if isinstance(o,http.server.HTTPServer) and o.server_port==port]
        if len(servers)!=1:raise RuntimeError('fixture provider server not found')
        servers[0].RequestHandlerClass=Provider
        class _Server:
            def shutdown(self):pass
        server=_Server()
        config=fixture.base/'long-runtime.json';config.write_text(json.dumps(dict(deployment_client=fixture.grant,**fixture.route_fields)))
        command=[str(fixture.executable),'--root',str(fixture.workspace),'--preset','minimum','--config',str(config)]
        for plugin in fixture.selected:command+=['--plugin',str(plugin)]
        status=lambda:json.loads(invoke(f'{remote_root}/hrns coordinator-status {remote_root}/authority workspace'))
        def poll():
            try:return status()
            except Exception as error:return dict(poll_error=type(error).__name__)
        stage='long-runtime-holds-and-renews'
        runtime_err=(fixture.base/'runtime-stderr').open('wb')
        runtime=subprocess.Popen(command+['-p','Keep working until told to stop.'],stdout=subprocess.DEVNULL,
            stderr=runtime_err,env={'PATH':'','HOME':str(fixture.base)},start_new_session=True)
        observed=[];until=time.monotonic()+KILL_AFTER
        while time.monotonic()<until:
            time.sleep(5);observed.append(poll())
        alive_before_kill=runtime.poll() is None
        held=[o for o in observed if o.get('node_id')=='node-a']
        deadlines=[o['deadline_ms'] for o in held]
        c=dict(turns_before_kill=len(seen),alive_before_kill=alive_before_kill,
            generations_while_running=sorted({o['generation'] for o in held}),
            client_counter_before_kill=fixture.client_state()['counter'],
            deadline_advanced=len(deadlines)>1 and max(deadlines)>min(deadlines))
        err=(fixture.base/'runtime-stderr').read_bytes()[-600:].decode(errors='replace')
        for secret in (str(identity),remote_root,str(fixture.base)):err=err.replace(secret,'<owned>')
        c['runtime_stderr_tail']=err;c['runtime_exit_before_kill']=runtime.poll()
        c['poll_errors']=sum(1 for o in observed if 'poll_error' in o)
        stage='sigkill-runtime'
        if runtime.poll() is None:os.killpg(runtime.pid,9)
        runtime.wait(timeout=10)
        saved=fixture.client_state();c['client_after_kill']=dict(counter=saved['counter'],outcome=saved['outcome'])
        report['runtime_takeover']=c
        g_a=held[-1]['generation'] if held else None
        stage='node-b-takeover-on-pi'
        invoke(f'printf unused > {remote_root}/none-identity && printf unused > {remote_root}/none-pins && chmod 600 {remote_root}/none-identity {remote_root}/none-pins && '
               f"printf '#!/bin/sh\\nexec {remote_root}/hrns coordinator-rpc {remote_root}/authority {remote_root}/registry.json\\n' > {remote_root}/local-rpc && chmod 500 {remote_root}/local-rpc && mkdir -m 700 {remote_root}/client-b")
        policy_b=dict(version=1,node_id='node-b',service_id='test-service',program=f'{remote_root}/local-rpc',host='localhost',port=22,
            user=user,identity_file=f'{remote_root}/none-identity',known_hosts_file=f'{remote_root}/none-pins',key_file=f'{remote_root}/node-b.key',seconds=5)
        invoke(f'cat > {remote_root}/policy-b.json && chmod 600 {remote_root}/policy-b.json && {remote_root}/hrns coordinator-client-init {remote_root}/client-b {remote_root}/policy-b.json',
               body=json.dumps(policy_b).encode())
        def b(request):
            r=subprocess.run([*pinned_ssh,f'{remote_root}/hrns coordinator-client {remote_root}/client-b {remote_root}/policy-b.json'],
                input=json.dumps(request).encode()+b'\n',capture_output=True,timeout=30)
            return json.loads(r.stdout.partition(b'\n')[0])['result'] if r.returncode==0 else None
        acquire=lambda floor:dict(operation='acquire',workspace_id='workspace',lease_ms=fixture.lease_policy['lease_ms'],minimum_generation=floor)
        c['b_refused_while_live']=b(acquire(0)) is None
        time.sleep(fixture.lease_policy['lease_ms']/1000+2)
        g_b=b(acquire(g_a or 0))
        c['b_takeover_generation']=g_b and g_b['generation']
        stage='restart-node-a-while-b-holds'
        turns=len(seen)
        restarted=subprocess.run(command+['-p','Resume.'],capture_output=True,timeout=60,env={'PATH':'','HOME':str(fixture.base)})
        c['restart_refused_while_b_holds']=restarted.returncode!=0 and len(seen)==turns
        def masked(raw):
            text=raw[-400:].decode(errors='replace')
            for secret in (str(identity),remote_root,str(fixture.base)):text=text.replace(secret,'<owned>')
            return text
        c['restart_stderr_tail']=masked(restarted.stderr)
        c['status_after_refused_restart']={k:status().get(k) for k in ('generation','node_id')}
        stage='node-b-release-and-node-a-resume'
        released=b(dict(operation='release',workspace_id='workspace',generation=g_b['generation'],token=g_b['token'])) if g_b else None
        resumed_turns=len(seen)
        TURNS_OVERRIDE[0]=True
        resumed=subprocess.run(command+['-p','Resume after release.'],capture_output=True,timeout=120,env={'PATH':'','HOME':str(fixture.base)})
        after=status()
        c['resume_stderr_tail']=masked(resumed.stderr)
        saved=fixture.client_state();c['client_after_resume']=dict(counter=saved['counter'],outcome=saved['outcome'])
        c.update(b_released=released is not None,resume_exit=resumed.returncode,resume_model_requests=len(seen)-resumed_turns,
            generation_after_resume=after.get('generation'),node_after_resume=after.get('node_id'))
        tokens_hidden='token' not in after and not any(str(identity) in json.dumps(x) for x in seen)
        c['passed']=bool(alive_before_kill and c['turns_before_kill']>=3 and c['generations_while_running']==[g_a]
            and c['deadline_advanced'] and c['client_counter_before_kill']>=2 and c['b_refused_while_live']
            and g_b and g_b['generation']>g_a and c['restart_refused_while_b_holds']
            and c['status_after_refused_restart']=={'generation':g_b['generation'],'node_id':'node-b'}
            and released is not None and resumed.returncode==0 and after.get('node_id')=='node-a'
            and after.get('generation',0)>g_b['generation'] and tokens_hidden)
        report['runtime_takeover']=c
        report.update(passed=c['passed'])
        server.shutdown()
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
