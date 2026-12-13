"""Always-on native fault/repair/deployment integration, fixed model responses.

Retained generated Lua, real mTLS browser, Docker, signed S3 and OAuth Drive
fixtures. No inference or Python product parent. Original failed evidence retained.
"""
import fcntl
import hashlib
import json
import os
from contextlib import contextmanager
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time
import unittest
from unittest import mock

from make_native_runtime_revision_plan_v2 import make_v2
import native_cloud_generated as cloud
from native_runtime_revision import grade_revision
from native_mountless_duckdb_grade import remote_database_verifier
import run_native_pipeline as pipeline
import test_native_six_step as six
from test_native_terminal import Terminal


@contextmanager
def retained_failure_directory():
    base = Path(tempfile.mkdtemp(prefix='hrns-daemon-repair-', dir='/tmp')).resolve()
    try:
        yield base
    except BaseException:
        print(f'offline repair diagnostics retained in {base}')
        raise
    else:
        shutil.rmtree(base)


@unittest.skipUnless(six.IMAGE, 'set HRNS_NATIVE_PIPELINE_IMAGE to an installed immutable tool image')
class NativeDaemonRuntimeRevisionTests(unittest.TestCase):
    recover_declared = False
    tui_autostart = False
    mountless_database_verifier = False
    def test_returned_fault_is_repaired_once_and_accepted_source_runs_six_stages(self):
        with retained_failure_directory() as base:
            queue = base / 'queue'
            session = 'queue-' + hashlib.sha256((str(queue)+'\0repair').encode()).hexdigest()[:32]
            plan = make_v2(six.BIN)
            if self.recover_declared:
                plan['trainings'][0]['specification']['deployment']=dict(specification='pipeline.json',step='download')
            # Session paths are bound before startup or any candidate observation.
            plan = json.loads(json.dumps(plan).replace('main-1', session+'-1')
                              .replace('main-2', session+'-2').replace('main-3', session+'-3'))
            plan['image'] = six.IMAGE
            if 'browser' in plan:
                plan['browser']['image'] = six.IMAGE
            root, site, store, values, urls = pipeline.setup(base, plan)
            pipeline.audited(site)
            pipeline.audited(store)
            process = None
            daemon_pid = None
            checkpoint = None
            terminal = None
            try:
                cloud.prepare(root, base, plan, urls)
                config = dict(plan['worker_config'], secret_broker=str(base/'actions.json'),
                              docker=dict(program=six.DOCKER, images=[six.IMAGE], browser=plan['browser']))
                if self.recover_declared:
                    from native_owner_checkpoint import NativeOwnerCheckpoint
                    checkpoint=NativeOwnerCheckpoint(base,base/'actions.json',base/'certs')
                config_path = base/'worker.json'
                config_path.write_text(json.dumps(config))
                config_path.chmod(0o600)
                fixture = (six.ROOT/'eval/fixtures/native_runtime_revision.json').read_text()
                for key, value in urls.items():
                    fixture = fixture.replace('{'+key+'}', value)
                fixture_path = base/'fixture.json'
                messages=json.loads(fixture)
                if self.recover_declared:
                    runs=[i for i,m in enumerate(messages) if any(t.get('function',{}).get('name')=='run_pipeline' for t in m.get('choices',[{}])[0].get('message',{}).get('tool_calls',[]))]
                    self.assertEqual(len(runs),2)
                    del messages[runs[1]]
                fixture_path.write_text(json.dumps(messages))
                env = dict(PATH='', HOME=str(base))
                if self.recover_declared:
                    job = base/'job.json'
                    job.write_text(json.dumps(dict(id='repair', prompt=plan['prompt'])))
                    queued = subprocess.run([str(six.BIN), 'queue', str(queue), 'enqueue', str(job)],
                                            capture_output=True, env=env, timeout=10)
                    self.assertEqual(queued.returncode, 0, queued.stderr)
                else:
                    tui_args = ('--queue', str(queue))
                    tui_fixture = None
                    if self.tui_autostart:
                        tui_args += ('--config', str(config_path), '--plugin', str(base/'cloud-prime.lua'))
                        tui_fixture = fixture_path
                    terminal = Terminal(root, tui_fixture, tui_args, binary=six.BIN, home=base)
                    terminal.wait('| C:')
                    if self.tui_autostart:
                        terminal.wait('常時稼働親を起動し')
                    terminal.send('\x1b[200~/queue --id repair '+plan['prompt']+'\x1b[201~\r')
                    terminal.wait('ジョブ repair を投入しました')
                command = [str(six.BIN), '--daemon', str(queue), '--root', str(root), '--config', str(config_path),
                           '--plugin', str(base/'cloud-prime.lua'), '--fixture', str(fixture_path)]
                if checkpoint:command += ['--plugin',str(checkpoint.plugin)]
                if self.tui_autostart:
                    (base/'stdout').write_bytes(b'')
                    (base/'stderr').write_bytes(b'')
                with (base/'stdout').open('ab') as out, (base/'stderr').open('ab') as err:
                    if not self.tui_autostart:
                        process = subprocess.Popen(command, env=env, stdout=out, stderr=err)
                    if checkpoint:
                        self.assertTrue(checkpoint.reached.wait(100),'builder checkpoint did not arrive')
                        training_path=next((root/'repair-training').glob('*/report.json'))
                        saved_training=training_path.read_bytes()
                        saved=json.loads(saved_training)
                        self.assertEqual([r['status'] for r in saved['rounds']],['evaluated'])
                        process.kill();process.wait(timeout=10);checkpoint.release.set()
                        # Skip only the fixed initial failed child and first repair
                        # round, not by inspecting/adapting candidate answers.
                        finishes=[i+1 for i,m in enumerate(messages) if any(t.get('function',{}).get('name')=='finish' for t in m.get('choices',[{}])[0].get('message',{}).get('tool_calls',[]))]
                        fixture_path.write_text(json.dumps(messages[finishes[1]:-1]))
                        process=subprocess.Popen(command,env=env,stdout=out,stderr=err)
                    deadline = time.monotonic()+150
                    while time.monotonic() < deadline:
                        state = json.loads((queue/'.hrns/queue.record').read_text())
                        expected_jobs=3 if checkpoint else 1
                        if len(state['jobs'])==expected_jobs and state['jobs'][-1]['status']=='returned':
                            break
                        if process is not None and process.poll() is not None:
                            self.fail('daemon exited: '+(base/'stderr').read_text())
                        time.sleep(.05)
                    else:
                        self.fail('repair job did not return before deadline')
                    if process is not None:
                        process.terminate()
                        process.wait(timeout=10)
                    else:
                        daemon_pid = state['jobs'][0]['owner_pid']
                if process is not None:
                    self.assertEqual(process.returncode, 0, (base/'stderr').read_text())
                if terminal is not None:
                    mark=len(terminal.data)
                    terminal.send('/jobs\r')
                    terminal.wait('repair  ·  returned',mark)
                    mark=len(terminal.data)
                    terminal.send('\r')
                    terminal.wait('状態: returned',mark)
                    mark=len(terminal.data)
                    terminal.send('\x1b');terminal.wait('常時稼働ジョブ',mark)
                    mark=len(terminal.data)
                    terminal.send('\x1b');terminal.wait('| C:',mark)
                    time.sleep(.15)
                    terminal.send('/quit\r')
                    self.assertEqual(terminal.finish(),0)
                    self.assertTrue(json.loads(terminal.restored.read_text()))
                if daemon_pid is not None:
                    name = subprocess.check_output(['ps','-p',str(daemon_pid),'-o','comm='], text=True).strip()
                    self.assertEqual(Path(name).name, 'hrns')
                    os.kill(daemon_pid, signal.SIGTERM)
                    deadline = time.monotonic()+10
                    while time.monotonic()<deadline:
                        with (queue/'.hrns/daemon.lock').open('rb') as owner_lock:
                            try:
                                fcntl.flock(owner_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                                break
                            except BlockingIOError:
                                pass
                        time.sleep(.05)
                    else:
                        self.fail('TUI-started daemon did not release queue ownership')
                    daemon_pid = None
                self.assertEqual(state['jobs'][0]['session'], session)
                self.assertEqual(state['jobs'][0]['harness_intents'],state['jobs'][0]['harness_reports'])
                deployment_session=session
                if checkpoint:
                    self.assertEqual([j['status'] for j in state['jobs']],['unknown','returned','returned'])
                    self.assertEqual(state['jobs'][1]['pipeline_outcome'],'blocked')
                    self.assertEqual(state['jobs'][1]['request_settlement']['main_calls'],0)
                    self.assertEqual(state['jobs'][2]['harness_outcome'],'finished')
                    deployment_session=state['jobs'][2]['session'];plan['pipeline_sequence']=1
                    updated=json.loads(training_path.read_text())
                    self.assertEqual(updated['deployment']['status'],'completed')
                    self.assertEqual(updated['rounds'][0],saved['rounds'][0])
                    self.assertEqual((training_path.parent/'resume-1-before.json').read_bytes(),saved_training)
                    self.assertEqual(checkpoint.visits,['/round-1-complete'])
                if self.mountless_database_verifier:
                    with mock.patch.object(subprocess, 'run', side_effect=remote_database_verifier(
                            subprocess.run, plan['docker'], plan['image'])) as patched:
                        checks, details, report = pipeline.grade(root, base, plan, site, store,
                                                                session=deployment_session)
                    self.assertEqual(patched.call_count, 1)
                else:
                    checks, details, report = pipeline.grade(root, base, plan, site, store, session=deployment_session)
                self.assertTrue(all(checks.values()), (checks, details))
                accepted, revision = grade_revision(root, plan, report, session=session)
                self.assertTrue(accepted, revision)
                self.assertTrue(cloud.grade(root, plan, store))
                self.assertTrue(any(r['method']=='PUT' and r['path']=='/reports/2026-09.duckdb'
                                    and r['valid'] for r in store.state['s3_requests']))
                self.assertGreaterEqual(store.state['refreshes'], 2)
                events = [json.loads(line) for line in (root/'.hrns'/f'{session}.jsonl').read_text().splitlines()]
                calls = [e.get('name') for e in events if e.get('type')=='tool_start']
                self.assertEqual(calls.count('run_pipeline'),1 if checkpoint else 2)
                self.assertEqual(calls.count('build_harness'), 1)
                self.assertFalse(set(calls) & {'exec','write','edit','run_subagent','deploy_harness'})
                original_reports = {p:p.read_bytes() for p in root.rglob('report.json')}
                original_requests = list(store.state['s3_requests'])
                fixture_path.write_text('[]')
                idle = subprocess.run([*command, '--daemon-wakes','1'], env=env, capture_output=True, timeout=15)
                self.assertEqual(idle.returncode, 0, idle.stderr)
                self.assertEqual(len(json.loads((queue/'.hrns/queue.record').read_text())['jobs']),3 if checkpoint else 1)
                self.assertEqual({p:p.read_bytes() for p in original_reports}, original_reports)
                self.assertEqual(store.state['s3_requests'], original_requests)
                exposed = (base/'stdout').read_bytes()+(base/'stderr').read_bytes()+b''.join(
                    p.read_bytes() for p in root.rglob('*') if p.is_file())
                for secret in [*values.values(), *site.state['sessions'],
                               (base/'certs/client.key').read_text()]:
                    self.assertNotIn(secret.encode(), exposed)
            finally:
                if terminal is not None:terminal.close()
                if process is not None and process.poll() is None:
                    process.kill()
                    process.wait(timeout=10)
                if daemon_pid is not None:
                    try:
                        name=subprocess.check_output(['ps','-p',str(daemon_pid),'-o','comm='],text=True,timeout=3).strip()
                        if Path(name).name=='hrns': os.kill(daemon_pid,signal.SIGTERM)
                    except (OSError,subprocess.SubprocessError): pass
                if (root/'.hrns/native-executor.record').exists():
                    (base/'cleanup.json').write_text('[]')
                    cleanup=subprocess.run([str(six.BIN),'--root',str(root),'--preset','full','--config',str(base/'worker.json'),
                        '--fixture',str(base/'cleanup.json'),'--no-exec','--list-tools'],env=dict(PATH='',HOME=str(base)),
                        capture_output=True,timeout=60)
                    self.assertEqual(cleanup.returncode,0,cleanup.stderr)
                if checkpoint:checkpoint.close()
                for server in (site, store):
                    server.shutdown()
                    server.server_close()


class NativeDaemonRecoveredRevisionTests(NativeDaemonRuntimeRevisionTests):
    recover_declared = True
