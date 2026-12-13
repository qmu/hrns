"""Native SSH ownership/restart controls, with real processes and no model service."""
import hashlib
import fcntl
import http.server
import json
import os
from pathlib import Path
import secrets
import shlex
import shutil
import subprocess
import threading
import time
import unittest

import test_native_ssh as ssh_controls
BIN = ssh_controls.BIN
call = ssh_controls.call


class NativeSshRecoveryTests(unittest.TestCase):
    def setUp(self):
        ssh_controls.NativeSshTests.setUp(self)
        self.config = self.base/'recovery-config.json'
        self.fixture = self.base/'recovery-fixture.json'
        self.fixture.write_text(json.dumps([call('write', dict(path='fresh.txt', content='new work')),
                                           dict(role='assistant', content='returned')]))
        self.queue = self.base/'queue'
        self.env = {k:v for k,v in os.environ.items() if not k.startswith('HRNS_') and k not in ('OPENAI_API_KEY', 'ANTHROPIC_API_KEY')}
        self.processes = []
        self.addCleanup(self.stop_all)

    def stop_all(self):
        for p in self.processes:
            if p.poll() is None:
                p.terminate()
            try:
                p.communicate(timeout=8)
            except subprocess.TimeoutExpired:
                p.kill(); p.communicate(timeout=5)

    def configure(self, **extra):
        self.config.write_text(json.dumps(dict(ssh=dict(pi=self.target), max_requests=4,
            max_total_tokens=10000, **extra)))

    def until(self, fn, seconds=15):
        end = time.monotonic()+seconds
        while time.monotonic()<end:
            try:
                value=fn()
                if value:
                    return value
            except (FileNotFoundError, json.JSONDecodeError, KeyError):
                pass
            time.sleep(.02)
        self.fail('expected lifecycle state not observed')

    def journal(self):
        return json.loads((self.root/'.hrns/native-ssh.record').read_text())

    def restart(self):
        return subprocess.run([str(BIN), '--root', str(self.root), '--config', str(self.config),
            '--fixture', str(self.fixture), '-p', 'new work'], capture_output=True, timeout=25, env=self.env)

    def seeded_pending(self, actual_owner=None, absent=False):
        if os.environ.get('HRNS_SSH_HOST'):
            self.skipTest('seeded ownership controls require the local transport fixture')
        base=Path('/tmp')/('hrns-remote-'+secrets.token_hex(6))
        owner='a'*64
        if not absent:
            base.mkdir(mode=0o700)
            self.addCleanup(lambda: shutil.rmtree(base, ignore_errors=True))
            shutil.copyfile(BIN,base/'hrns');(base/'hrns').chmod(0o500)
            (base/'deployment-owner').write_text(actual_owner or owner)
            (base/'deployment-owner').chmod(0o600)
        target=dict(self.target)
        for key in ('ssh','scp','worker'):
            target[key]=str(Path(target[key]).resolve())
        identity=subprocess.run([str(BIN),'remote-identity'],capture_output=True,check=True,timeout=5)
        record=dict(version=1,status='pending',target=target,base=str(base),owner=owner,
                    program_sha256=hashlib.sha256(Path(target['ssh']).read_bytes()).hexdigest(),
                    host_identity=json.loads(identity.stdout),automatic_replay=False,recovered=False)
        state=self.root/'.hrns';state.mkdir(mode=0o700)
        file=state/'native-ssh.record';file.write_text(json.dumps(record));file.chmod(0o600)
        self.configure()
        return base

    def test_wrong_host_identity_does_not_treat_absent_bundle_as_cleaned(self):
        self.seeded_pending(absent=True)
        record=self.journal()
        identity=record['host_identity']['id']
        record['host_identity']['id']=('0' if identity[0]!='0' else '1')+identity[1:]
        (self.root/'.hrns/native-ssh.record').write_text(json.dumps(record))
        p=self.restart()
        self.assertNotEqual(p.returncode,0)
        self.assertEqual(self.journal()['status'],'pending')
        self.assertFalse((self.root/'fresh.txt').exists())

    def test_changed_owner_blocks_recovery_and_new_work(self):
        base=self.seeded_pending(actual_owner='b'*64)
        p=self.restart()
        self.assertNotEqual(p.returncode,0)
        self.assertTrue(base.exists())
        self.assertFalse((self.root/'fresh.txt').exists())
        self.assertEqual(self.journal()['status'],'pending')

    def test_dangling_owner_link_does_not_allow_tokenless_cleanup(self):
        base=self.seeded_pending()
        (base/'deployment-owner').unlink()
        (base/'deployment-owner').symlink_to(base/'missing-owner')
        p=subprocess.run([str(BIN),'remote-clean',str(base)],capture_output=True,timeout=5)
        self.assertNotEqual(p.returncode,0)
        self.assertTrue(base.exists())

    def test_changed_ssh_executable_blocks_recovery(self):
        base=self.seeded_pending()
        with Path(self.target['ssh']).open('a') as f:
            f.write('\n# replaced transport\n')
        p=self.restart()
        self.assertNotEqual(p.returncode,0)
        self.assertTrue(base.exists())
        self.assertFalse((self.root/'fresh.txt').exists())

    def test_removed_target_blocks_recovery(self):
        base=self.seeded_pending()
        self.config.write_text('{}')
        p=self.restart()
        self.assertNotEqual(p.returncode,0)
        self.assertTrue(base.exists())
        self.assertFalse((self.root/'fresh.txt').exists())

    def test_active_ownership_lock_blocks_cleanup_and_new_work(self):
        base=self.seeded_pending()
        state=base/'.hrns';state.mkdir(mode=0o700)
        with (state/'remote-owner.lock').open('wb') as lease:
            os.chmod(lease.name,0o600)
            fcntl.flock(lease,fcntl.LOCK_EX|fcntl.LOCK_NB)
            p=self.restart()
            self.assertNotEqual(p.returncode,0)
            self.assertTrue(base.exists())
            self.assertFalse((self.root/'fresh.txt').exists())
            self.assertEqual(self.journal()['status'],'pending')

    def test_unreachable_transport_keeps_queue_unclaimed_until_recovery(self):
        if os.environ.get('HRNS_SSH_HOST'):
            self.skipTest('transport outage control uses a local fixture')
        flag=self.base/'transport-offline'
        ssh=Path(self.target['ssh'])
        ssh.write_text(ssh.read_text().replace('#!/bin/sh\n',
            '#!/bin/sh\nif test -e '+shlex.quote(str(flag))+'; then exit 255; fi\n'))
        base=self.seeded_pending()
        flag.touch()
        self.enqueue('fresh')
        daemon=self.daemon(fixture=True)
        self.until(lambda: self.state().get('recovery',{}).get('status')=='blocked')
        self.assertEqual(self.state()['jobs'][0]['status'],'queued')
        self.assertFalse((self.root/'fresh.txt').exists())
        self.assertEqual(self.journal()['status'],'pending')
        flag.unlink()
        self.until(lambda: self.state()['jobs'][0]['status']=='returned',seconds=20)
        self.assertFalse(base.exists())
        self.assertTrue(self.journal()['recovered'])
        self.assertEqual((self.root/'fresh.txt').read_text(),'new work')
        self.assertIsNone(daemon.poll())

    def test_absent_acknowledged_bundle_recovers_without_replay(self):
        self.seeded_pending(absent=True)
        p=self.restart()
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertEqual(self.journal()['status'],'removed')
        self.assertTrue(self.journal()['recovered'])
        self.assertFalse(self.journal()['automatic_replay'])
        state=json.loads((self.root/'.hrns/main.json').read_text())
        self.assertIn('Previous native SSH deployment:',state['system'])
        self.assertIn('do not blindly replay',state['system'])
        events=[json.loads(line) for line in (self.root/'.hrns/main.jsonl').read_text().splitlines()]
        self.assertTrue(any(e.get('type')=='ssh_recovery' for e in events))
        self.assertEqual((self.root/'fresh.txt').read_text(),'new work')

    def enqueue(self, name):
        file=self.base/(name+'.json');file.write_text(json.dumps(dict(id=name,prompt=name)))
        p=subprocess.run([str(BIN),'queue',str(self.queue),'enqueue',str(file)],capture_output=True,timeout=10,env=self.env)
        self.assertEqual(p.returncode,0,p.stderr)

    def state(self):
        return json.loads((self.queue/'.hrns/queue.record').read_text())

    def daemon(self, fixture=False):
        command=[str(BIN),'--daemon',str(self.queue),'--root',str(self.root),'--config',str(self.config)]
        if fixture:
            command += ['--fixture',str(self.fixture)]
        p=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=self.env)
        self.processes.append(p)
        return p

    def remote_command(self, command):
        return subprocess.run([self.target['ssh'],'-T','-o','BatchMode=yes','-o','ConnectTimeout=5',
            self.target['host'],command],capture_output=True,timeout=10,env=self.env)

    def remote_read(self, base, path):
        if not os.environ.get('HRNS_SSH_HOST'):
            return (base/path).read_bytes()
        p=self.remote_command('cat '+shlex.quote(str(base/path)))
        if p.returncode:
            raise FileNotFoundError('remote control artifact unavailable')
        return p.stdout

    def test_sigkill_daemon_recovers_remote_before_claiming_next_job(self):
        waiting=threading.Event();release=threading.Event();requests=[]
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self,*args):
                pass
            def do_POST(self):
                requests.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                if len(requests)==1:
                    response=call('deploy_harness',dict(objective='wait for response',plugins=[],remote='pi',
                                  preset='minimum',write=True,max_requests=2,max_total_tokens=1000))
                elif len(requests)==2:
                    response=call('write',dict(path='effect.txt',content='applied before crash'))
                else:
                    waiting.set();release.wait(15)
                    response=dict(choices=[dict(message=dict(role='assistant',content='unobserved'),finish_reason='stop')],usage=dict(total_tokens=7))
                data=json.dumps(response).encode()
                try:
                    self.send_response(200);self.send_header('Content-Type','application/json')
                    self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
                except (BrokenPipeError,ConnectionResetError):
                    pass
        server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=server.serve_forever,kwargs=dict(poll_interval=.02),daemon=True);thread.start()
        def close():
            release.set();server.shutdown();server.server_close();thread.join(timeout=2)
        self.addCleanup(close)
        self.target['seconds']=5
        self.configure(base_url=f'http://127.0.0.1:{server.server_port}/v1',model='fixture',http_timeout_secs=20)
        self.enqueue('interrupted')
        first=self.daemon()
        # A physical Pi needs several bounded SSH bootstrap/transfer round trips
        # before its first broker request; the local transport fixture does not.
        bootstrap_wait = 90 if os.environ.get('HRNS_SSH_HOST') else 20
        self.assertTrue(waiting.wait(bootstrap_wait),'remote child never requested inference')
        record=self.journal();self.assertEqual(record['status'],'pending')
        scratch_record=self.root/'.hrns/native-scratch.record'
        scratch=Path(json.loads(scratch_record.read_text())['path'])
        self.assertTrue(scratch.is_dir())
        remote=Path(record['base'])
        def cleanup_remote():
            self.stop_all()
            if os.environ.get('HRNS_SSH_HOST'):
                self.remote_command(f'{remote}/hrns remote-clean {remote} {record["owner"]}')
            else:
                subprocess.run([str(BIN),'remote-clean',str(remote),record['owner']],capture_output=True,timeout=8)
        self.addCleanup(cleanup_remote)
        self.assertEqual(json.loads(self.remote_read(remote,'.hrns/remote-launch.record'))['status'],'running')
        self.assertEqual(self.remote_read(remote,'workspace/effect.txt').decode(),'applied before crash')
        first.kill();first.communicate(timeout=5);release.set()
        self.until(lambda: json.loads(self.remote_read(remote,'.hrns/remote-launch.record')).get('worker_reaped'))
        second=self.daemon(fixture=True)
        self.until(lambda: self.journal()['status']=='removed')
        self.assertTrue(self.journal()['recovered'])
        if os.environ.get('HRNS_SSH_HOST'):
            self.assertEqual(self.remote_command(f'test ! -e {remote}').returncode,0)
        else:
            self.assertFalse(remote.exists())
        self.until(lambda: json.loads(scratch_record.read_text())['status']=='removed')
        self.assertFalse(scratch.exists())
        self.until(lambda: self.state()['jobs'][0]['status']=='unknown')
        self.until(lambda: self.state().get('recovery',{}).get('status')=='ready')
        self.assertEqual(self.state()['recovery']['ssh']['effects'],'unknown')
        self.assertFalse(self.state()['recovery']['ssh']['automatic_replay'])
        self.enqueue('fresh')
        self.until(lambda: len(self.state()['jobs'])==2 and self.state()['jobs'][1]['status']=='returned')
        self.assertEqual((self.root/'fresh.txt').read_text(),'new work')
        self.assertEqual(len(requests),3,'old task replayed after ownership recovery')
        self.assertIsNone(second.poll())


if __name__=='__main__':
    unittest.main()
