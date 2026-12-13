"""Scoped workspace recovery with real workers, scripted inference and SIGKILL."""
import fcntl
import http.server
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import threading
import unittest

import test_native_daemon as daemon

BIN = daemon.BIN


class NativeScratchTests(unittest.TestCase):
    setUp = daemon.NativeDaemonTests.setUp
    stop_all = daemon.NativeDaemonTests.stop_all
    enqueue = daemon.NativeDaemonTests.enqueue
    state = daemon.NativeDaemonTests.state
    until = daemon.NativeDaemonTests.until
    launch = daemon.NativeDaemonTests.launch

    def journal(self):
        return json.loads((self.root/'.hrns/native-scratch.record').read_text())

    def restart(self):
        return subprocess.run([str(BIN), '--preset', 'full', '--root', str(self.root), '--fixture',
            str(self.fixture), '-p', 'new work'], env=self.env, capture_output=True, timeout=10)

    def test_normal_scope_publishes_output_and_cleans_without_recovery(self):
        (self.root/'pipeline.json').write_text(json.dumps(dict(id='normal',output_prefix='runs',steps=[
            dict(id='write',objective='write effect and finish',preset='minimum',outputs=['effect.txt'])])))
        self.fixture.write_text(json.dumps([
            daemon.call('run_pipeline',dict(specification='pipeline.json')),
            daemon.call('write',dict(path='effect.txt',content='published')),
            daemon.finish(['effect.txt']),dict(role='assistant',content='returned')] ))
        result=self.restart()
        self.assertEqual(result.returncode,0,result.stderr)
        record=self.journal()
        self.assertEqual(record['status'],'removed')
        self.assertFalse(record['recovered'])
        self.assertFalse(Path(record['path']).exists())
        report=json.loads(next(self.root.glob('runs/*/report.json')).read_text())
        self.assertEqual(report['status'],'completed')
        self.assertEqual((self.root/report['steps'][0]['manifest']['effect.txt']['path']).read_text(),'published')

    def seeded(self):
        # Match the actual native mkdtemp layout, including its private permissions.
        scratch = Path('/tmp')/('hrns-step-'+secrets.token_hex(3))
        scratch.mkdir(mode=0o700)
        self.addCleanup(lambda: shutil.rmtree(scratch, ignore_errors=True))
        (scratch/'unpublished.txt').write_text('unpublished child output')
        meta = scratch.stat()
        state = self.root/'.hrns'; state.mkdir(mode=0o700)
        record = state/'native-scratch.record'
        record.write_text(json.dumps(dict(version=1,status='pending',path=str(scratch),
            device=meta.st_dev,inode=meta.st_ino,automatic_replay=False,recovered=False)))
        record.chmod(0o600)
        return scratch

    def test_absent_directory_recovers_and_reports_unknown_without_publication(self):
        scratch = self.seeded(); shutil.rmtree(scratch)
        result = self.restart()
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(self.journal()['status'],'removed')
        self.assertTrue(self.journal()['recovered'])
        self.assertFalse((self.root/'unpublished.txt').exists())
        session=json.loads((self.root/'.hrns/main.json').read_text())
        self.assertIn('task outcome is unknown',session['system'])
        events=[json.loads(line) for line in (self.root/'.hrns/main.jsonl').read_text().splitlines()]
        self.assertTrue(any(e.get('type')=='scratch_recovery' for e in events))

    def test_identity_mismatch_refuses_cleanup_and_new_work(self):
        scratch = self.seeded()
        path=self.root/'.hrns/native-scratch.record'
        record=self.journal(); record['inode']+=1;path.write_text(json.dumps(record))
        result=self.restart()
        self.assertNotEqual(result.returncode,0)
        self.assertTrue(scratch.exists())
        self.assertEqual(self.journal()['status'],'pending')
        self.assertFalse((self.root/'written.txt').exists())

    def test_reclaims_owned_directory_without_following_internal_symlink(self):
        scratch=self.seeded()
        outside=self.base/'unrelated';outside.mkdir();(outside/'keep').write_text('keep')
        (scratch/'link').symlink_to(outside,target_is_directory=True)
        result=self.restart()
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertFalse(scratch.exists())
        self.assertEqual((outside/'keep').read_text(),'keep')
        self.assertEqual(self.journal()['status'],'removed')
        self.assertFalse((self.root/'unpublished.txt').exists())

    def test_symlink_refuses_cleanup_and_preserves_destination(self):
        scratch=self.seeded(); shutil.rmtree(scratch)
        outside=self.base/'unrelated';outside.mkdir();(outside/'keep').write_text('keep')
        scratch.symlink_to(outside,target_is_directory=True)
        self.addCleanup(scratch.unlink)
        self.assertNotEqual(self.restart().returncode,0)
        self.assertEqual((outside/'keep').read_text(),'keep')
        self.assertEqual(self.journal()['status'],'pending')

    def test_live_lease_keeps_queue_unclaimed_then_recovers_automatically(self):
        scratch=self.seeded()
        fd=os.open(scratch,os.O_RDONLY)
        try:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            self.assertEqual(self.enqueue('fresh').returncode,0)
            worker=self.launch()
            self.until(lambda:self.state().get('recovery',{}).get('status')=='blocked')
            self.assertEqual(self.state()['jobs'][0]['status'],'queued')
            self.assertTrue(scratch.exists())
            self.assertFalse((self.root/'written.txt').exists())
        finally:
            os.close(fd)
        self.until(lambda:self.state()['jobs'][0]['status']=='returned',seconds=15)
        self.assertFalse(scratch.exists())
        self.assertTrue(self.journal()['recovered'])
        self.assertIsNone(worker.poll())

    def test_sigkill_reclaims_real_scoped_effect_before_next_job(self):
        waiting=threading.Event();release=threading.Event();requests=[]
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self,*args): pass
            def do_POST(self):
                requests.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                if len(requests)==1:
                    message=daemon.call('run_pipeline',dict(specification='pipeline.json'))
                elif len(requests)==2:
                    message=daemon.call('write',dict(path='effect.txt',content='applied before crash'))
                else:
                    waiting.set();release.wait(15)
                    message=dict(choices=[dict(message=dict(role='assistant',content='unobserved'),finish_reason='stop')],
                                 usage=dict(total_tokens=7))
                data=json.dumps(message).encode()
                try:
                    self.send_response(200);self.send_header('Content-Length',str(len(data)))
                    self.end_headers();self.wfile.write(data)
                except (BrokenPipeError,ConnectionResetError): pass
        server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=server.serve_forever,kwargs=dict(poll_interval=.02),daemon=True)
        thread.start()
        def close():
            release.set();server.shutdown();server.server_close();thread.join(timeout=2)
        self.addCleanup(close)
        config=self.base/'config.json'
        config.write_text(json.dumps(dict(base_url=f'http://127.0.0.1:{server.server_port}/v1',
                                         model='fixture',max_requests=5,http_timeout_secs=20)))
        (self.root/'pipeline.json').write_text(json.dumps(dict(id='interrupted',output_prefix='runs',steps=[
            dict(id='write',objective='write effect and finish',preset='minimum',outputs=['effect.txt'])])))
        self.assertEqual(self.enqueue('interrupted').returncode,0)
        first=self.launch(['--config',str(config)],fixture=False)
        self.assertTrue(waiting.wait(15),'scoped child did not reach second inference')
        scratch=Path(self.journal()['path'])
        self.addCleanup(lambda: shutil.rmtree(scratch,ignore_errors=True))
        self.assertEqual((scratch/'effect.txt').read_text(),'applied before crash')
        first.kill();first.communicate(timeout=5);release.set()
        second=self.launch()
        self.until(lambda:self.journal()['status']=='removed',seconds=20)
        self.assertFalse(scratch.exists())
        self.assertTrue(self.journal()['recovered'])
        self.until(lambda:self.state()['jobs'][0]['status']=='unknown')
        self.assertFalse(list(self.root.glob('runs/**/output-*')))
        self.assertEqual(self.enqueue('fresh').returncode,0)
        self.until(lambda:any(job['id']=='fresh' and job['status']=='returned'
                              for job in self.state()['jobs']))
        self.assertEqual((self.root/'written.txt').read_text(),'native daemon')
        self.assertEqual(len(requests),3,'interrupted task was replayed')
        self.assertIsNone(second.poll())


if __name__=='__main__': unittest.main()
