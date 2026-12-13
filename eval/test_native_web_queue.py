"""Native Web queue integration; actual daemon/worker, no model inference."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import tempfile
import time
import unittest

from test_native_web import BIN, Server, call, stop_test_queue_parent
from test_native_terminal import Terminal


class NativeWebQueueTests(unittest.TestCase):
    def test_web_repair_queue_rechecks_source_report_at_parent_dispatch(self):
        web=self.server(['--no-queue-autostart','--web-queue',str(self.queue)])
        root=web.root
        plan={'id':'repaired','output_prefix':'runs-repair','steps':[
            {'id':'produce','objective':'Write marker.txt','preset':'minimum',
             'outputs':['marker.txt']}]}
        source=json.dumps(plan).encode()
        (root/'repaired.json').write_bytes(source)
        sha=hashlib.sha256(source).hexdigest()
        for path,kind in [('runs/source/report.json','native_pipeline_v1'),
                          ('training/source/report.json','native_harness_training_v1')]:
            report=root/path
            report.parent.mkdir(parents=True,exist_ok=True)
            body={'kind':kind,'run':path.removesuffix('/report.json')}
            if kind=='native_pipeline_v1':
                body.update(stopped_at='one',steps=[{'id':'one','plugins':[]}])
            report.write_text(json.dumps(body))
        web.api('/api/queue/enqueue',{'id':'source','prompt':'Saved repair source'})
        record=self.queue/'.hrns/queue.record'
        state=json.loads(record.read_text())
        pipeline_sha=hashlib.sha256((root/'runs/source/report.json').read_bytes()).hexdigest()
        harness_sha=hashlib.sha256((root/'training/source/report.json').read_bytes()).hexdigest()
        state['jobs'][0].update(status='returned',repair_chain_outcome='plan_ready',
            pipeline_intents=['runs/source/report.json'],
            pipeline_reports=['runs/source/report.json'],
            repair_plans=[{'path':'repaired.json','sha256':sha,
                'pipeline_report':'runs/source/report.json',
                'pipeline_report_sha256':pipeline_sha,
                'harness_report':'training/source/report.json',
                'harness_report_sha256':harness_sha}])
        record.write_text(json.dumps(state))
        web.fixture.write_text(json.dumps([call('write',{'path':'marker.txt','content':'ran'})]))
        daemon=subprocess.Popen([str(BIN),'--daemon',str(self.queue),'--root',str(root),
            '--fixture',str(web.fixture)],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,
            env={'PATH':'','HOME':str(self.base),'TMPDIR':str(self.base)})
        stopped=False
        try:
            deadline=time.monotonic()+8
            while time.monotonic()<deadline:
                if daemon.poll() is not None:self.fail('parent exited: '+daemon.stderr.read().decode())
                if json.loads(record.read_text()).get('recovery',{}).get('status')=='ready':break
                time.sleep(.05)
            else:self.fail('repair parent did not become ready')
            with (self.queue/'.hrns/queue.lock').open('r+') as lock:
                deadline=time.monotonic()+5
                while time.monotonic()<deadline:
                    try:
                        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                        fcntl.flock(lock,fcntl.LOCK_UN)
                        break
                    except BlockingIOError:time.sleep(.02)
                else:self.fail('parent queue publication did not release its lock')
            os.kill(daemon.pid,signal.SIGSTOP);stopped=True
            editor=web.api('/api/pipeline?path=repaired.json')
            self.assertIsNone(editor['validation_error'],editor)
            submitted=web.api('/api/pipeline/queue',{
                'path':'repaired.json','sha256':editor['sha256'],
                'id':'follow','repair_job':'source'})
            self.assertTrue(submitted['queued'],submitted)
            follow=web.api('/api/queue/result?id=follow')
            self.assertEqual(follow['status'],'queued',follow)
            (root/'runs/source/report.json').write_text(json.dumps({
                'kind':'native_pipeline_v1','run':'runs/source','changed':'same identity'}))
            os.kill(daemon.pid,signal.SIGCONT);stopped=False
            deadline=time.monotonic()+15
            while time.monotonic()<deadline:
                follow=web.api('/api/queue/result?id=follow')
                if follow['status'] in ('returned','failed','unknown'):break
                time.sleep(.05)
            else:self.fail('repair followup did not finish')
            self.assertEqual(follow['status'],'failed',follow)
            self.assertIn('cannot confirm repair suffix unstarted',follow['error'])
            self.assertEqual(follow.get('pipeline_reports',[]),[])
            self.assertFalse((root/'marker.txt').exists())
            self.assertFalse((root/'runs-repair').exists())
            source_result=web.api('/api/queue/result?id=source')
            self.assertEqual(source_result['repair_followups'][0]['id'],'follow')
            self.assertEqual(source_result['repair_followups'][0]['status'],'failed')
        finally:
            if stopped:os.kill(daemon.pid,signal.SIGCONT)
            if daemon.poll() is None:daemon.terminate()
            daemon.communicate(timeout=10)

    def test_cli_status_and_result_show_orphaned_running_as_unknown_without_rewrite(self):
        web=self.server(['--no-queue-autostart','--web-queue',str(self.queue)])
        web.api('/api/queue/enqueue',{'id':'orphan','prompt':'PRIVATE-PROMPT'})
        record=self.queue/'.hrns/queue.record'
        state=json.loads(record.read_text())
        state['jobs'][0]['status']='running'
        record.write_text(json.dumps(state))
        original=record.read_bytes()
        def cli(*args):
            result=subprocess.run([str(BIN),'queue',str(self.queue),*args],capture_output=True,
                                  text=True,timeout=5)
            self.assertEqual(result.returncode,0,result.stderr)
            return json.loads(result.stdout)
        with (self.queue/'.hrns/daemon.lock').open('r+') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            try:
                lock_only=cli('status')
                self.assertFalse(lock_only['owner_active'])
                self.assertFalse(lock_only['owner_lease_active'])
                self.assertEqual(lock_only['jobs'][0]['status'],'unknown')
                self.assertEqual(lock_only['usage_visibility']['owner_absent_running_jobs'],1)
                self.assertIsNone(lock_only['usage_totals'])
                self.assertEqual(cli('result','orphan')['status'],'unknown')
            finally:fcntl.flock(lock,fcntl.LOCK_UN)
        absent=cli('status')
        self.assertFalse(absent['owner_active'])
        self.assertEqual(absent['jobs'][0]['recorded_status'],'running')
        self.assertEqual(absent['jobs'][0]['status'],'unknown')
        self.assertEqual(web.api('/api/queue')['usage_visibility']['owner_absent_running_jobs'],1)
        result=cli('result','orphan')
        self.assertEqual(result['recorded_status'],'running')
        self.assertEqual(result['status'],'unknown')
        self.assertIn('effects may have occurred',result['reason'])
        self.assertNotIn('prompt',result)
        self.assertNotIn('PRIVATE-PROMPT',json.dumps(absent))
        self.assertEqual(record.read_bytes(),original)

    def test_cli_and_web_result_share_policy_and_repair_followups(self):
        web=self.server(['--no-queue-autostart','--web-queue',str(self.queue)])
        for key in ('source','follow'):
            web.api('/api/queue/enqueue',{'id':key,'prompt':'PRIVATE-PROMPT'})
        record=self.queue/'.hrns/queue.record'
        state=json.loads(record.read_text())
        state['jobs'][0]['parent_policy']='a'*64
        state['jobs'][0]['repair_chain_outcome']='plan_ready'
        state['jobs'][0]['repair_effects_reason']='stopped_image'
        state['jobs'][1]['repair_origin']={'job':'source','path':'repair.json','sha256':'0'*64}
        state['jobs'][1]['pipeline_start']={'path':'repair.json','sha256':'0'*64}
        state['jobs'][1]['status']='running'
        state['recovery']={'policy_identity':'b'*64,'status':'ready'}
        record.write_text(json.dumps(state))
        original=record.read_bytes()
        command=subprocess.run([str(BIN),'queue',str(self.queue),'result','source'],
                               capture_output=True,text=True,timeout=5)
        self.assertEqual(command.returncode,0,command.stderr)
        cli=json.loads(command.stdout)
        web_result=web.api('/api/queue/result?id=source')
        self.assertEqual(cli,web_result)
        self.assertEqual(cli['repair_effects_reason'],'stopped_image')
        self.assertEqual(web.api('/api/queue')['jobs'][0]['repair_effects_reason'],'stopped_image')
        self.assertEqual(cli['repair_followups'][0]['id'],'follow')
        self.assertEqual(cli['repair_followups'][0]['status'],'unknown')
        self.assertEqual(cli['repair_followups'][0]['recorded_status'],'running')
        self.assertIn('effects may have occurred',cli['repair_followups'][0]['reason'])
        self.assertFalse(cli['waiting_for_parent_policy'])
        with (self.queue/'.hrns/daemon.lock').open('r+') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            try:
                lock_only=subprocess.run([str(BIN),'queue',str(self.queue),'result','source'],
                                      capture_output=True,text=True,timeout=5)
                self.assertEqual(lock_only.returncode,0,lock_only.stderr)
                observed=json.loads(lock_only.stdout)
                self.assertFalse(observed['waiting_for_parent_policy'])
                self.assertEqual(observed['repair_followups'][0]['status'],'unknown')
            finally: fcntl.flock(lock,fcntl.LOCK_UN)
        self.assertEqual(record.read_bytes(),original)

    def test_cli_writer_waits_briefly_but_cannot_hang_on_queue_lock(self):
        web=self.server(['--no-queue-autostart','--web-queue',str(self.queue)])
        job=self.base/'cli-job.json'
        command=[str(BIN),'queue',str(self.queue),'enqueue',str(job)]
        with (self.queue/'.hrns/queue.lock').open('r+') as lock:
            job.write_text(json.dumps({'id':'brief','prompt':'short lock'}))
            fcntl.flock(lock,fcntl.LOCK_EX)
            process=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                time.sleep(.12)
                fcntl.flock(lock,fcntl.LOCK_UN)
                stdout,stderr=process.communicate(timeout=2)
                self.assertEqual(process.returncode,0,stderr)
                self.assertEqual(json.loads(stdout)['status'],'queued')
            finally:
                fcntl.flock(lock,fcntl.LOCK_UN)
                if process.poll() is None:process.kill();process.communicate()
            job.write_text(json.dumps({'id':'held','prompt':'long lock'}))
            fcntl.flock(lock,fcntl.LOCK_EX)
            started=time.monotonic()
            try:
                held=subprocess.run(command,capture_output=True,timeout=2)
                self.assertNotEqual(held.returncode,0)
                self.assertIn(b'queue is busy; retry',held.stderr)
                self.assertLess(time.monotonic()-started,.9)
            finally:fcntl.flock(lock,fcntl.LOCK_UN)
        self.assertEqual([row['id'] for row in web.api('/api/queue')['jobs']],['brief'])

    def test_logical_workspace_id_follows_web_queue_and_daemon(self):
        web=self.server(['--no-queue-autostart','--web-queue',str(self.queue),
                         '--queue-workspace-id','project_one'])
        self.assertEqual(web.api('/api/queue')['workspace_id'],'project_one')
        record=json.loads((self.queue/'.hrns/queue.record').read_text())
        self.assertEqual(record['workspace_id'],'project_one')
        with self.assertRaisesRegex(AssertionError,'different logical workspace'):
            Server(self.base,[],extra=['--no-queue-autostart','--web-queue',str(self.queue),
                                       '--queue-workspace-id','project_two'])
        daemon=subprocess.run([str(BIN),'--daemon',str(self.queue),'--root',str(web.root),
                               '--fixture',str(web.fixture),'--daemon-wakes','1',
                               '--queue-workspace-id','project_one'],capture_output=True,
                              env={'PATH':'','HOME':str(self.base),'TMPDIR':str(self.base)},timeout=15)
        self.assertEqual(daemon.returncode,0,daemon.stderr)
        self.assertEqual(web.api('/api/queue')['workspace_id'],'project_one')
        self.assertEqual(web.api('/api/queue')['owner_generation'],1)
        successor=subprocess.run([str(BIN),'--daemon',str(self.queue),'--root',str(web.root),
                                  '--fixture',str(web.fixture),'--daemon-wakes','1',
                                  '--queue-workspace-id','project_one'],capture_output=True,
                                 env={'PATH':'','HOME':str(self.base),'TMPDIR':str(self.base)},timeout=15)
        self.assertEqual(successor.returncode,0,successor.stderr)
        self.assertEqual(web.api('/api/queue')['owner_generation'],2)
        web.fixture.write_text(json.dumps([{'role':'assistant','content':'Session ready.'}]))
        web.api('/api/run',{'prompt':'Report readiness without queue tools.'})
        self.assertEqual(web.done()['exit_code'],0)

    def test_saved_web_job_waits_for_its_selected_parent_policy(self):
        web = self.server(['--no-queue-autostart', '--web-queue', str(self.queue)])
        fixture = web.fixture
        fixture.write_text(json.dumps([call('write', {'path': 'policy-owned.txt', 'content': 'selected'}),
                                       {'role': 'assistant', 'content': 'Completed.'}]))
        web.api('/api/queue/enqueue', {'id': 'policy-owned', 'prompt': 'Write policy-owned.txt.'})
        web.close()

        def launch(*extra):
            return subprocess.Popen([str(BIN), '--daemon', str(self.queue), '--root', str(web.root),
                                     '--fixture', str(fixture), *extra],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                    env={'PATH': '', 'HOME': str(self.base), 'TMPDIR': str(self.base)})

        # A bare daemon now shares Web's implicit flow. Keep this boundary
        # control on a genuinely different invocation authority.
        older = launch('--no-exec')
        try:
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                if older.poll() is not None:
                    self.fail('older parent exited: ' + older.stderr.read().decode())
                record = json.loads((self.queue / '.hrns/queue.record').read_text())
                if record.get('recovery', {}).get('status') == 'ready': break
                time.sleep(.05)
            else: self.fail('older parent did not become ready')
            time.sleep(.5)
            record = json.loads((self.queue / '.hrns/queue.record').read_text())
            self.assertEqual(record['jobs'][0]['status'], 'queued', record['jobs'][0])
            self.assertFalse((web.root / 'policy-owned.txt').exists())
            inspect = Server(self.base, [], extra=['--no-queue-autostart', '--web-queue', str(self.queue)])
            try:
                overview = inspect.api('/api/queue')
                self.assertTrue(overview['jobs'][0]['waiting_for_parent_policy'])
                self.assertTrue(overview['writable'])
                self.assertFalse(overview['submittable'])
                self.assertIn('設定が異なります', overview['policy_error'])
                self.assertTrue(inspect.api('/api/queue/result?id=policy-owned')['waiting_for_parent_policy'])
            finally:
                inspect.close()
        finally:
            if older.poll() is None: older.terminate()
            older.communicate(timeout=10)

        selected = Server(self.base, [call('write', {'path': 'policy-owned.txt', 'content': 'selected'}),
                                      {'role': 'assistant', 'content': 'Completed.'}],
                          extra=['--web-queue', str(self.queue)])
        self.addCleanup(selected.close)
        try:
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                if selected.process.poll() is not None:
                    self.fail('selected Web exited before the saved job finished')
                record = json.loads((self.queue / '.hrns/queue.record').read_text())
                if record['jobs'][0]['status'] in ('returned', 'failed', 'unknown'): break
                time.sleep(.05)
            else: self.fail('selected parent did not finish the saved job: ' + json.dumps(record))
            self.assertEqual(record['jobs'][0]['status'], 'returned', record['jobs'][0])
            self.assertEqual((web.root / 'policy-owned.txt').read_text(), 'selected')
            self.assertFalse(selected.api('/api/queue/result?id=policy-owned')['waiting_for_parent_policy'])
        finally:
            owner = selected.api('/api/queue')['recovery'].get('owner_pid')
            selected.close()
            if owner:
                try: os.kill(owner, signal.SIGTERM)
                except OSError: pass

    def test_older_parent_policy_keeps_web_open_and_rejects_new_jobs(self):
        initial = self.server(['--no-queue-autostart', '--web-queue', str(self.queue)])
        root = initial.root
        initial.close()
        fixture = self.base / 'older-parent.json'
        fixture.write_text('[]')
        daemon = subprocess.Popen([str(BIN), '--daemon', str(self.queue), '--root', str(root),
                                   '--fixture', str(fixture)],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                  env={'PATH': '', 'HOME': str(self.base), 'TMPDIR': str(self.base)})
        try:
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                if daemon.poll() is not None:
                    self.fail('older parent exited: ' + daemon.stderr.read().decode())
                record = json.loads((self.queue / '.hrns/queue.record').read_text())
                if record.get('recovery', {}).get('status') == 'ready': break
                time.sleep(.05)
            else: self.fail('older parent did not become ready')
            web = self.server(['--web-queue', str(self.queue)])
            status = web.api('/api/queue')
            self.assertTrue(status['owner_active'])
            self.assertTrue(status['writable'], 'cancellation remains available')
            self.assertFalse(status['submittable'], 'mismatched parent cannot accept new work')
            self.assertIn('設定が異なります', status['policy_error'])
            self.assertEqual(web.api('/api/sessions')['sessions'], [])
            code, error, _ = web.request('/api/queue/enqueue',
                {'id': 'must-not-run', 'prompt': 'Do not execute under the old policy.'})
            self.assertEqual(code, 400, error)
            self.assertIn('設定が異なります', error['error'])
            self.assertEqual(web.api('/api/queue')['jobs'], [])
            daemon.terminate()
            daemon.communicate(timeout=10)
            recovered = web.api('/api/queue')
            self.assertFalse(recovered['owner_active'])
            self.assertTrue(recovered['submittable'])
            self.assertNotIn('policy_error', recovered)
            self.assertIn('設定が異なります', recovered['last_parent_start_error'])
        finally:
            if daemon.poll() is None: daemon.terminate()
            daemon.communicate(timeout=10)

    def test_corrupt_default_queue_record_does_not_block_web_or_replay(self):
        first = Server(self.base, [])
        first.close()
        queue = next((self.base / '.hrns' / 'queues').iterdir())
        (queue / '.hrns/queue.record').write_text('{broken')
        reopened = Server(self.base, [])
        self.addCleanup(reopened.close)
        status = reopened.api('/api/queue')
        self.assertFalse(status['configured'])
        self.assertTrue(status['reason'])
        self.assertFalse(reopened.api('/api/sessions')['status']['active'])
        processes = subprocess.check_output(['ps', '-axo', 'pid=,command='], text=True).splitlines()
        self.assertFalse(any(str(queue) in line and '--daemon' in line for line in processes))

    def test_unavailable_default_queue_keeps_web_sessions_usable(self):
        state = self.base / '.hrns'
        state.mkdir(mode=0o700)
        queues = state / 'queues'
        queues.mkdir(mode=0o755)
        server = Server(self.base, [])
        self.addCleanup(server.close)
        queue = server.api('/api/queue')
        self.assertFalse(queue['configured'])
        self.assertIn('must be private', queue['reason'])
        self.assertFalse(server.api('/api/sessions')['status']['active'])
        self.assertEqual(server.request('/api/queue/enqueue',
            {'id': 'unavailable', 'prompt': 'task'})[0], 400)
        self.assertFalse(any(queues.iterdir()))

    # The TUI names its model and --web does not. The parent policy identity hashes the
    # model that actually runs (the default when unnamed), so both are one policy (2026-11-25).
    def test_web_job_is_recovered_by_tui_given_the_same_queue_and_visible_on_web_reopen(self):
        # --web still derives a default queue for its workspace; the TUI has no implicit queue
        # since core became the only profile, so it is given that same location with --queue.
        web = Server(self.base, [], extra=['--no-queue-autostart'])
        web.api('/api/queue/enqueue', {'id': 'shared-ui', 'prompt': 'Write through TUI parent.'})
        self.assertFalse(web.api('/api/queue')['owner_active'])
        root = web.root
        web.close()
        fixture = web.fixture
        fixture.write_text(json.dumps([call('write', {'path': 'shared-ui.txt', 'content': 'visible'}),
                                      {'role': 'assistant', 'content': 'Completed.'}]))
        terminal = Terminal(root, fixture, home=self.base, queue=True)
        owner = None
        try:
            terminal.wait('| C:')
            self.assertEqual(terminal.default_queue.resolve(),
                             next((self.base / '.hrns' / 'queues').iterdir()).resolve())
            processes = subprocess.check_output(['ps', '-axo', 'pid=,command='], text=True).splitlines()
            matches = [int(line.strip().split(None, 1)[0]) for line in processes
                       if str(terminal.default_queue) in line and '--daemon' in line]
            self.assertEqual(len(matches), 1, matches)
            owner = matches[0]
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                job = json.loads((terminal.default_queue / '.hrns/queue.record').read_text())['jobs'][0]
                if job['status'] in ('returned', 'failed', 'unknown'):
                    break
                time.sleep(.05)
            else:
                self.fail('shared UI job did not finish')
            self.assertEqual(job['status'], 'returned', job)
            self.assertEqual((root / 'shared-ui.txt').read_text(), 'visible')
            terminal.send('/quit\r')
            self.assertEqual(terminal.finish(), 0)
            reopened = Server(self.base, [], extra=['--no-queue-autostart'])
            self.addCleanup(reopened.close)
            self.assertEqual(reopened.api('/api/queue/result?id=shared-ui')['status'], 'returned')
        finally:
            terminal.close()
            if owner is not None:
                try: os.kill(owner, signal.SIGTERM)
                except OSError: pass
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    try: os.kill(owner, 0)
                    except OSError: break
                    time.sleep(.05)

    def test_default_web_queue_recovers_pending_job_on_reopen(self):
        first = Server(self.base, [], extra=['--no-queue-autostart'])
        self.assertFalse(first.api('/api/queue')['owner_active'])
        first.api('/api/queue/enqueue', {'id': 'pending-web', 'prompt': 'Write after reopen.'})
        first.close()
        second = Server(self.base, [call('write', {'path': 'reopened.txt', 'content': 'restored'}),
                                    {'role': 'assistant', 'content': 'Completed.'}])
        self.addCleanup(second.close)
        owner = None
        try:
            queue = next((self.base / '.hrns' / 'queues').iterdir())
            processes = subprocess.check_output(['ps', '-axo', 'pid=,command='], text=True).splitlines()
            matches = [int(line.strip().split(None, 1)[0]) for line in processes
                       if str(queue) in line and '--daemon' in line]
            self.assertEqual(len(matches), 1, matches)
            owner = matches[0]
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                job = second.api('/api/queue/result?id=pending-web')
                if job['status'] in ('returned', 'failed', 'unknown'):
                    break
                time.sleep(.05)
            else:
                self.fail('reopened default Web queue did not finish')
            self.assertEqual(job['status'], 'returned', job)
            self.assertEqual((second.root / 'reopened.txt').read_text(), 'restored')
        finally:
            if owner is not None:
                try: os.kill(owner, signal.SIGTERM)
                except OSError: pass

    def test_open_web_recovers_queued_work_after_parent_crash(self):
        server = Server(self.base, [])
        self.addCleanup(server.close)
        queue = self.base / '.hrns' / 'queues'
        owner = None
        successor = None
        try:
            saved = server.api('/api/queue/enqueue', {'id': 'after-crash',
                'prompt': 'Run after the scheduled time.', 'not_before': int(time.time()) + 120})
            self.assertEqual(saved['status'], 'queued')
            row = next(row for row in server.api('/api/queue')['jobs'] if row['id'] == 'after-crash')
            self.assertEqual(row['status'], 'queued')
            self.assertGreater(row['not_before'], int(time.time()))
            self.assertIsNone(row['usage'])
            path = next(queue.iterdir())
            deadline = time.monotonic() + 12
            while time.monotonic() < deadline:
                status = server.api('/api/queue')
                if status['owner_active']:
                    processes = subprocess.check_output(['ps', '-axo', 'pid=,command='], text=True)
                    matches = [int(line.strip().split(None, 1)[0]) for line in processes.splitlines()
                               if str(path) in line and '--daemon' in line]
                    self.assertEqual(len(matches), 1, matches)
                    owner = matches[0]
                    generation = status['owner_generation']
                    break
                time.sleep(.05)
            else:
                self.fail('first parent did not become ready: ' + json.dumps(status))
            os.kill(owner, signal.SIGKILL)
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                status = server.api('/api/queue')
                self.assertIsInstance(status['parent_recovery_starting'], bool)
                if status['owner_active'] and status['owner_generation'] > generation:
                    processes = subprocess.check_output(['ps', '-axo', 'pid=,command='], text=True)
                    matches = [int(line.strip().split(None, 1)[0]) for line in processes.splitlines()
                               if str(path) in line and '--daemon' in line
                               and int(line.strip().split(None, 1)[0]) != owner]
                    self.assertEqual(len(matches), 1, matches)
                    successor = matches[0]
                    break
                time.sleep(.1)
            else:
                self.fail('open Web did not restart the parent for saved queued work')
            self.assertNotEqual(successor, owner)
            self.assertFalse(status['parent_recovery_starting'])
            self.assertEqual(server.api('/api/queue/result?id=after-crash')['status'], 'queued')
            self.assertTrue((path / '.hrns' / 'queue.record').exists())
            second_owner = successor
            os.kill(second_owner, signal.SIGKILL)
            killed_at = time.monotonic()
            deadline = killed_at + 25
            while time.monotonic() < deadline:
                status = server.api('/api/queue')
                if status['owner_active'] and status['owner_generation'] > generation + 1:
                    processes = subprocess.check_output(['ps', '-axo', 'pid=,command='], text=True)
                    matches = [int(line.strip().split(None, 1)[0]) for line in processes.splitlines()
                               if str(path) in line and '--daemon' in line
                               and int(line.strip().split(None, 1)[0]) not in (owner, second_owner)]
                    self.assertEqual(len(matches), 1, matches)
                    successor = matches[0]
                    break
                time.sleep(.1)
            else:
                self.fail('second parent crash was not recovered')
            self.assertGreaterEqual(time.monotonic() - killed_at, 2,
                                    'rapid crashes must not cause an immediate restart loop')
        finally:
            if successor:
                try: os.kill(successor, signal.SIGTERM)
                except OSError: pass

    def test_default_web_does_not_start_for_a_different_saved_policy(self):
        first = Server(self.base, [], extra=['--no-queue-autostart', '--model', 'first-model'])
        try:
            self.assertEqual(first.api('/api/queue/enqueue',
                {'id': 'other-policy', 'prompt': 'Keep this for the selected parent.'})['status'],
                'queued')
        finally:
            first.close()
        second = Server(self.base, [], extra=['--model', 'second-model'])
        try:
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                status = second.api('/api/queue')
                self.assertFalse(status['owner_active'], status)
                self.assertEqual(status['jobs'][0]['status'], 'queued')
                time.sleep(.1)
        finally:
            second.close()

    def test_default_web_queue_starts_on_first_submission(self):
        server = Server(self.base, [call('write', {'path': 'default-web.txt', 'content': 'ready'}),
                                    {'role': 'assistant', 'content': 'Completed.'}])
        self.addCleanup(server.close)
        owner = None
        try:
            idle = server.api('/api/queue')
            self.assertFalse(idle['owner_active'])
            self.assertTrue(idle['submittable'])
            self.assertEqual(server.api('/api/queue/enqueue',
                {'id': 'default-web', 'prompt': 'Write the file.'})['status'], 'queued')
            queue = self.base / '.hrns' / 'queues'
            paths = list(queue.iterdir())
            self.assertEqual(len(paths), 1)
            status = server.api('/api/queue')
            self.assertTrue(status['owner_active'], status)
            processes = subprocess.check_output(['ps', '-axo', 'pid=,command='], text=True).splitlines()
            matches = [int(line.strip().split(None, 1)[0]) for line in processes
                       if str(paths[0]) in line and '--daemon' in line]
            self.assertEqual(len(matches), 1, matches)
            owner = matches[0]
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                job = server.api('/api/queue/result?id=default-web')
                if job['status'] in ('returned', 'failed', 'unknown'):
                    break
                time.sleep(.05)
            else:
                self.fail('default Web queue job did not finish')
            self.assertEqual(job['status'], 'returned', job)
            self.assertEqual((server.root / 'default-web.txt').read_text(), 'ready')
        finally:
            if owner is not None:
                try: os.kill(owner, signal.SIGTERM)
                except OSError: pass

    def test_invalid_default_web_submission_does_not_start_parent(self):
        server = Server(self.base, [])
        self.addCleanup(server.close)
        self.assertFalse(server.api('/api/queue')['owner_active'])
        status, result, _ = server.request('/api/queue/enqueue',
            {'id': 'bad id', 'prompt': 'Do not run.'})
        self.assertEqual(status, 400, result)
        queue = server.api('/api/queue')
        self.assertFalse(queue['owner_active'], queue)
        self.assertEqual(queue['jobs'], [])

    def test_saved_web_job_is_reported_when_parent_start_fails(self):
        server = Server(self.base, [call('write', {'path': 'recovered.txt', 'content': 'ready'}),
                                         {'role': 'assistant', 'content': 'Completed.'}])
        self.addCleanup(server.close)
        queue_path = next((self.base / '.hrns' / 'queues').iterdir())
        blocked = queue_path / '.hrns' / 'start.lock'
        blocked.mkdir()
        submitted = server.api('/api/queue/enqueue',
            {'id': 'saved-no-parent', 'prompt': 'Keep this queued.'})
        self.assertEqual(submitted['status'], 'queued', submitted)
        self.assertTrue(submitted.get('parent_start_error'), submitted)
        result = server.api('/api/queue/result?id=saved-no-parent')
        self.assertEqual(result['status'], 'queued', result)
        self.assertFalse(server.api('/api/queue')['owner_active'])
        self.assertEqual(server.request('/api/queue/start', {})[0], 400)
        self.assertEqual(len(server.api('/api/queue')['jobs']), 1)
        blocked.rmdir()
        owner = None
        try:
            self.assertTrue(server.api('/api/queue/start', {})['parent_ready'])
            processes = subprocess.check_output(['ps', '-axo', 'pid=,command='], text=True).splitlines()
            matches = [int(line.strip().split(None, 1)[0]) for line in processes
                       if str(queue_path) in line and '--daemon' in line]
            self.assertEqual(len(matches), 1, matches)
            owner = matches[0]
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                result = server.api('/api/queue/result?id=saved-no-parent')
                if result['status'] in ('returned', 'failed', 'unknown'): break
                time.sleep(.05)
            self.assertEqual(result['status'], 'returned', result)
            self.assertEqual((server.root / 'recovered.txt').read_text(), 'ready')
            self.assertEqual(server.request('/api/queue/start', {})[0], 400)
        finally:
            if owner is not None:
                stop_test_queue_parent(owner)

    def test_web_port_conflict_does_not_start_queue_parent(self):
        root = self.base / 'workspace'
        root.mkdir()
        fixture = self.base / 'fixture.json'
        fixture.write_text('[]')
        with socket.socket() as occupied:
            occupied.bind(('127.0.0.1', 0))
            occupied.listen()
            read_link, write_link = os.pipe()
            try:
                run = subprocess.run([str(BIN), '--web', '--root', str(root),
                    '--web-port', str(occupied.getsockname()[1]), '--web-queue', str(self.queue),
                    '--fixture', str(fixture), '--web-link-fd', str(write_link)],
                    capture_output=True, text=True, pass_fds=(write_link,),
                    env={'HOME': str(self.base), 'PATH': '', 'TMPDIR': str(self.base)}, timeout=15)
            finally:
                os.close(read_link)
                os.close(write_link)
        self.assertNotEqual(run.returncode, 0)
        processes = subprocess.check_output(['ps', '-axo', 'pid=,command='], text=True).splitlines()
        owners = [line for line in processes if str(self.queue) in line and '--daemon' in line]
        self.assertEqual(owners, [])

    def test_web_queue_starts_parent_and_job_finishes_after_browser_server_closes(self):
        server = Server(self.base, [call('write', {'path': 'from-web.txt', 'content': 'finished'}),
                                    {'role': 'assistant', 'content': 'Web job returned.'}],
                        extra=['--web-queue', str(self.queue)])
        self.addCleanup(server.close)
        owner = None
        try:
            status = server.api('/api/queue')
            self.assertTrue(status['owner_active'], status)
            processes = subprocess.check_output(['ps', '-axo', 'pid=,command='], text=True).splitlines()
            matches = [int(line.strip().split(None, 1)[0]) for line in processes
                       if str(self.queue) in line and 'hrns' in line and '--daemon' in line]
            self.assertEqual(len(matches), 1, matches)
            owner = matches[0]
            self.assertEqual(server.api('/api/queue/enqueue',
                {'id': 'web-auto', 'prompt': 'Create the file.'})['status'], 'queued')
            server.close()
            os.kill(owner, 0)
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                result = subprocess.run([str(BIN), 'queue', str(self.queue), 'result', 'web-auto'],
                    capture_output=True, text=True, timeout=5)
                self.assertEqual(result.returncode, 0, result.stderr)
                job = json.loads(result.stdout)
                if job['status'] in ('returned', 'failed', 'unknown'):
                    break
                time.sleep(.05)
            else:
                self.fail('autostarted Web job did not finish after the server closed')
            self.assertEqual(job['status'], 'returned', job)
            self.assertEqual((server.root / 'from-web.txt').read_text(), 'finished')
        finally:
            if owner is not None:
                try: os.kill(owner, signal.SIGTERM)
                except OSError: pass

    def test_read_only_web_queue_does_not_start_a_parent(self):
        server = self.server(['--web-queue', str(self.queue), '--no-exec'])
        status = server.api('/api/queue')
        self.assertFalse(status['owner_active'])
        self.assertFalse(status['writable'])
        self.assertFalse(status['submittable'])
        self.assertEqual(server.request('/api/queue/start', {})[0], 400)

    def test_running_stop_request_interrupts_owned_command_without_claiming_undo(self):
        server = self.server(['--no-queue-autostart', '--web-queue', str(self.queue)])
        server.api('/api/queue/enqueue', {'id': 'stop-running', 'prompt': 'Run the long command.'})
        fixture = server.fixture
        fixture.write_text(json.dumps([call('exec', {'command':
            'printf started > started; /bin/sleep 8; printf finished > finished'}),
            {'role': 'assistant', 'content': 'command returned'}]))
        daemon = subprocess.Popen([str(BIN), '--daemon', str(self.queue), '--root', str(server.root),
                                   '--fixture', str(fixture), '--daemon-wakes', '1'],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  env={'PATH': '', 'HOME': str(self.base)})
        try:
            deadline = time.monotonic() + 8
            while not (server.root / 'started').exists() and time.monotonic() < deadline:
                if daemon.poll() is not None: self.fail('daemon exited before command: ' + daemon.stderr.read().decode())
                time.sleep(.03)
            self.assertTrue((server.root / 'started').exists())
            requested = server.api('/api/queue/cancel', {'id': 'stop-running'})
            self.assertEqual(requested['status'], 'stopping')
            self.assertTrue(requested['effects_may_have_occurred'])
            deadline = time.monotonic() + 12
            while time.monotonic() < deadline:
                result = server.api('/api/queue/result?id=stop-running')
                if result['status'] != 'running': break
                time.sleep(.05)
            self.assertEqual(result['status'], 'cancelled', result)
            self.assertTrue(result['effects_may_have_occurred'])
            self.assertFalse((server.root / 'finished').exists())
            self.assertNotIn('request_settlement', result)
        finally:
            if daemon.poll() is None: daemon.terminate()
            daemon.communicate(timeout=10)

    def test_queued_cancel_is_durable_and_running_job_is_not_claimed_cancelled(self):
        server = self.server(['--no-queue-autostart', '--web-queue', str(self.queue)])
        server.api('/api/queue/enqueue', {'id': 'cancel-me', 'prompt': 'PRIVATE-PROMPT'})
        self.assertEqual(server.request('/api/queue/cancel', {'id': 'cancel-me'},
                                        headers={'Origin': 'https://invalid.example'})[0], 403)
        self.assertEqual(server.api('/api/queue/cancel', {'id': 'cancel-me'})['status'], 'cancelled')
        self.assertEqual(server.api('/api/queue/cancel', {'id': 'cancel-me'})['status'], 'cancelled')
        result = server.api('/api/queue/result?id=cancel-me')
        self.assertEqual(result['status'], 'cancelled')
        self.assertNotIn('prompt', result)
        self.assertNotIn('PRIVATE-PROMPT', json.dumps(server.api('/api/queue')))
        self.assertEqual(server.request('/api/queue/cancel', {'id': '../bad'})[0], 400)
        fixture = self.base / 'empty.json'
        fixture.write_text('[]')
        idle = subprocess.run([str(BIN), '--daemon', str(self.queue), '--root', str(server.root),
                               '--fixture', str(fixture), '--daemon-wakes', '1'],
                              capture_output=True, timeout=15, env={'PATH': '', 'HOME': str(self.base)})
        self.assertEqual(idle.returncode, 0, idle.stderr)
        self.assertEqual(server.api('/api/queue/result?id=cancel-me')['status'], 'cancelled')
        path = self.queue / '.hrns/queue.record'
        self.assertNotIn('request_grant', json.loads(path.read_text())['jobs'][0])
        server.api('/api/queue/enqueue', {'id': 'running', 'prompt': 'leave alone'})
        state = json.loads(path.read_text())
        state['jobs'][1]['status'] = 'running'
        path.write_text(json.dumps(state))
        self.assertEqual(server.request('/api/queue/cancel', {'id': 'running'})[0], 400)
        self.assertEqual(json.loads(path.read_text())['jobs'][1]['status'], 'running')
        server.api('/api/queue/enqueue', {'id': 'cli', 'prompt': 'cancel using the native CLI'})
        cli = subprocess.run([str(BIN), 'queue', str(self.queue), 'cancel', 'cli'],
                             capture_output=True, env={'PATH': '', 'HOME': str(self.base)}, timeout=10)
        self.assertEqual(cli.returncode, 0, cli.stderr)
        self.assertEqual(json.loads(cli.stdout)['status'], 'cancelled')
        self.assertEqual(server.api('/api/queue/result?id=cli')['status'], 'cancelled')

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='hrns-web-queue-', dir='/tmp')
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.queue = self.base / 'queue'

    def server(self, extra=()):
        server = Server(self.base, [], extra=extra)
        self.addCleanup(server.close)
        return server

    def test_submission_runs_in_real_daemon_and_result_opens_same_workspace_session(self):
        server = self.server(['--no-queue-autostart', '--web-queue', str(self.queue),
                              '--queue-workspace-id','project_one','--queue-node-id','node_a'])
        self.assertFalse(server.api('/api/queue')['owner_active'])
        job = {'id': 'first', 'prompt': 'PRIVATE-PROMPT: create the artifact'}
        self.assertEqual(server.api('/api/queue/enqueue', job)['status'], 'queued')
        self.assertNotIn('PRIVATE-PROMPT', json.dumps(server.api('/api/queue')))
        self.assertNotIn('prompt', server.api('/api/queue/result?id=first'))
        self.assertEqual(server.request('/api/queue/enqueue', job)[0], 400)
        self.assertEqual(server.request('/api/queue/enqueue', {'id': 'csrf', 'prompt': 'x'}, headers={'Origin': 'https://invalid.example'})[0], 403)
        fixture = server.fixture
        fixture.write_text(json.dumps([call('write', {'path': 'queued.txt', 'content': 'from queued worker'}),
                                      {'role': 'assistant', 'content': 'Queued response.'}]))
        daemon = subprocess.Popen([str(BIN), '--daemon', str(self.queue), '--root', str(server.root), '--fixture', str(fixture),
                                   '--queue-workspace-id','project_one','--queue-node-id','node_a'],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, env={'PATH': '', 'HOME': str(self.base)})
        try:
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                result = server.api('/api/queue/result?id=first')
                if result['status'] == 'returned': break
                time.sleep(.05)
            self.assertEqual(result['status'], 'returned', result)
            self.assertEqual((server.root / 'queued.txt').read_text(), 'from queued worker')
            self.assertTrue(server.api('/api/queue')['owner_active'])
            self.assertTrue(server.api('/api/queue')['owner_lease_active'])
            self.assertEqual(server.api('/api/queue')['recovery']['owner_node_id'],'node_a')
            self.assertEqual(server.api('/api/queue')['jobs'][0]['owner_node_id'],'node_a')
            token_budget=server.api('/api/queue')['token_budget']
            self.assertEqual(token_budget['reserved'],token_budget['next_grant'])
            self.assertEqual(token_budget['refunded'],0)
            self.assertIsNone(result['token_settlement']['measured_tokens'])
            self.assertIn(result['session'], server.api('/api/sessions')['sessions'])
            self.assertEqual(result['response'], 'Queued response.')
        finally:
            daemon.terminate()
            try: daemon.communicate(timeout=8)
            except subprocess.TimeoutExpired:
                daemon.kill(); daemon.communicate(timeout=3)
        self.assertFalse(server.api('/api/queue')['owner_active'])

    def test_no_queue_restrictions_and_nonblocking_lock(self):
        server = self.server(['--no-queue-autostart', '--web-queue', str(self.queue), '--no-exec'])
        self.assertFalse(server.api('/api/queue')['writable'])
        self.assertEqual(server.request('/api/queue/enqueue', {'id': 'restricted', 'prompt': 'x'})[0], 400)
        self.assertEqual(server.request('/api/queue/cancel', {'id': 'restricted'})[0], 400)
        self.assertEqual(server.api('/api/queue')['jobs'], [])
        server.close()
        server = self.server(['--no-queue-autostart', '--web-queue', str(self.queue)])
        self.assertEqual(server.request('/api/queue/start', {})[0], 400)
        with (self.queue / '.hrns/queue.lock').open('r+') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            started = time.monotonic()
            self.assertEqual(server.request('/api/queue/enqueue', {'id': 'busy', 'prompt': 'x'})[0], 400)
            self.assertLess(time.monotonic() - started, 2)
            self.assertTrue(server.api('/api/queue')['configured'])
        self.assertEqual(server.api('/api/queue')['jobs'], [])

    def test_archived_result_and_unknown_state_are_preserved(self):
        import hashlib
        server = self.server(['--no-queue-autostart', '--web-queue', str(self.queue)])
        server.api('/api/queue/enqueue', {'id': 'lost', 'prompt': 'private'})
        path = self.queue / '.hrns/queue.record'
        state = json.loads(path.read_text())
        state['jobs'][0].update(status='unknown', effects_may_have_occurred=True, reason='owner stopped')
        path.write_text(json.dumps(state))
        self.assertEqual(server.api('/api/queue')['jobs'][0]['status'], 'unknown')
        self.assertFalse(server.api('/api/queue/result?id=lost')['automatic_replay'])
        key = 'archived'
        archived = self.queue / ('.hrns/archive-' + hashlib.sha256(key.encode()).hexdigest() + '.record')
        archived.write_text(json.dumps({'id': key, 'prompt': 'hidden', 'status': 'returned', 'response': 'old result'}))
        archived.chmod(0o600)
        result = server.api('/api/queue/result?id=archived')
        self.assertEqual(result['response'], 'old result')
        self.assertNotIn('prompt', result)
        self.assertEqual(server.request('/api/queue/result?id=../outside')[0], 400)

    def test_ownerless_running_job_is_shown_unknown_without_changing_record(self):
        server = self.server(['--no-queue-autostart', '--web-queue', str(self.queue)])
        server.api('/api/queue/enqueue', {'id': 'interrupted', 'prompt': 'task'})
        path = self.queue / '.hrns/queue.record'
        state = json.loads(path.read_text())
        state['jobs'][0]['status'] = 'running'
        path.write_text(json.dumps(state))
        status = server.api('/api/queue')['jobs'][0]
        self.assertEqual(status['status'], 'unknown')
        self.assertEqual(status['recorded_status'], 'running')
        self.assertEqual(server.api('/api/queue/result?id=interrupted')['status'], 'unknown')
        self.assertEqual(json.loads(path.read_text())['jobs'][0]['status'], 'running')

    def test_default_queue_respects_no_exec(self):
        server = self.server(['--no-exec'])
        self.assertTrue(server.api('/api/queue')['configured'])
        self.assertFalse(server.api('/api/queue')['owner_active'])
        self.assertEqual(server.request('/api/queue/enqueue', {'id': 'missing', 'prompt': 'task'})[0], 400)

    def test_queue_binding_rejects_another_workspace(self):
        server = self.server(['--no-queue-autostart', '--web-queue', str(self.queue)])
        server.close()
        other = self.base / 'other'
        other.mkdir()
        with self.assertRaisesRegex(AssertionError, 'different workspace'):
            Server(other, [], extra=['--no-queue-autostart', '--web-queue', str(self.queue)])


if __name__ == '__main__':
    unittest.main()
