"""Parent-only local client initialization/reconciliation. Synthetic credentials only."""
import json
import hashlib
import shutil
import subprocess
import unittest
import test_native_parent_deployment as parent
from test_native_terminal import Terminal
from test_native_web import call


class NativeParentEnrollmentTests(unittest.TestCase):
    setUp = parent.NativeParentDeploymentTests.setUp
    save_registry = parent.NativeParentDeploymentTests.save_registry
    write_policy = parent.NativeParentDeploymentTests.write_policy
    invoke = parent.NativeParentDeploymentTests.invoke
    state = parent.NativeParentDeploymentTests.state
    runtime = parent.NativeParentDeploymentTests.runtime
    export = parent.NativeParentDeploymentTests.export
    extra_source = parent.NativeParentDeploymentTests.extra_source
    prepare_materials = parent.NativeParentDeploymentTests.prepare_materials
    parent_setup = parent.NativeParentDeploymentTests.parent_setup
    parent_run = parent.NativeParentDeploymentTests.parent_run

    def enrollment_setup(self, existing=False, discover=False):
        extra = self.parent_setup(discover=discover)
        self.client_root = self.root_client if existing else self.base / 'enrollment-client'
        if not existing:
            self.client_root.mkdir(mode=0o700)
        else:
            self.client_root.chmod(0o700)
        self.client_config = self.base / 'enrollment-client.json'
        self.client_config.write_text(json.dumps(self.policy)); self.client_config.chmod(0o600)
        self.grant = dict(generation=str(self.output), client=dict(root=str(self.client_root), config=str(self.client_config), sha256=hashlib.sha256(self.client_config.read_bytes()).hexdigest()))
        self.parent_config.write_text(json.dumps(dict(parent_deployments={'worker': self.grant})))
        self.marker = self.generations / '.hrns-client-generation1.json'
        return extra

    def messages(self, names, discover=False):
        messages = [call(name, {'deployment': 'worker'}) for name in names]
        if discover:
            messages.insert(0, call('tool_discover', {'query': 'deployment'}))
        self.fixture.write_text(json.dumps([*messages, {'role': 'assistant', 'content': 'Local readiness observed.'}]))

    def outcomes(self, name='initialize_deployment_client', session='main'):
        rows = [json.loads(line) for line in (self.workspace / '.hrns' / (session + '.jsonl')).read_text().splitlines()]
        results = []
        for row in rows:
            if row.get('type') == 'tool_end' and row.get('name') == name:
                self.assertFalse(row['is_error'], row)
                value = json.loads(row['result']); self.assertEqual(value['scope'], 'local_client_readiness')
                self.assertFalse(value['automatic_replay']); self.assertNotIn(str(self.base), row['result'])
                results.append(value['outcome'])
        return results

    def test_initialization_then_restart_only_observes_and_never_resets_state(self):
        extra = self.enrollment_setup()
        self.messages(['deployment_client_status', 'initialize_deployment_client', 'deployment_client_status'])
        result = self.parent_run(extra); self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.outcomes(), ['ready'])
        self.assertEqual(self.outcomes('deployment_client_status'), ['untracked', 'ready'])
        paths = [*self.client_root.joinpath('.hrns').iterdir(), self.marker]
        before = {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in paths}
        self.messages(['initialize_deployment_client', 'deployment_client_status'])
        result = self.parent_run(extra); self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.outcomes(), ['ready', 'ready'])
        self.assertEqual(before, {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in paths})
        state = json.loads((self.client_root / '.hrns/coordinator-client.json').read_text())
        self.assertEqual(state['counter'], 0); self.assertEqual(state['outcome'], 'idle')
        self.assertFalse(self.calls.exists()); self.assertFalse((self.workspace / 'order.txt').exists())

    def test_initialized_client_adopts_published_runtime_without_manual_private_state(self):
        extra = self.enrollment_setup(); self.messages(['initialize_deployment_client'])
        result = self.parent_run(extra); self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.outcomes(), ['ready'])
        self.root_client = self.client_root; self.config = self.client_config
        self.runtime()
        self.assertEqual((self.workspace / 'order.txt').read_text(), 'onetwo')
        self.assertEqual(self.state()['counter'], 0); self.assertFalse(self.calls.exists())

    def test_lost_client_state_is_unknown_and_existing_attempt_never_reinitializes(self):
        extra = self.enrollment_setup(); self.messages(['initialize_deployment_client'])
        result = self.parent_run(extra); self.assertEqual(result.returncode, 0, result.stderr)
        marker = self.marker.read_bytes()
        shutil.rmtree(self.client_root / '.hrns')
        result = self.parent_run(extra); self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.outcomes(), ['ready', 'unknown'])
        self.assertFalse((self.client_root / '.hrns').exists()); self.assertEqual(self.marker.read_bytes(), marker)
        self.assertFalse(self.calls.exists())

    def test_existing_used_or_issued_client_is_observed_without_counter_reset(self):
        extra = self.enrollment_setup(existing=True)
        state_path = self.client_root / '.hrns/coordinator-client.json'
        saved = json.loads(state_path.read_text()); saved.update(counter=7, outcome='issued', request_sha256='a'*64)
        state_path.write_text(json.dumps(saved)); state_path.chmod(0o600)
        self.messages(['initialize_deployment_client', 'deployment_client_status'])
        result = self.parent_run(extra); self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.outcomes(), ['transport_unknown'])
        self.assertEqual(self.outcomes('deployment_client_status'), ['transport_unknown'])
        self.assertEqual(json.loads(state_path.read_text()), saved); self.assertFalse(self.calls.exists())

    def test_ordinary_tui_can_initialize_only_the_named_private_client(self):
        extra = self.enrollment_setup(discover=True)
        self.messages(['initialize_deployment_client', 'deployment_client_status'], discover=True)
        terminal = Terminal(self.workspace, self.fixture, extra, binary=self.executable)
        try:
            terminal.wait('| C:', seconds=15); terminal.send('Initialize configured local client.\r')
            terminal.wait('Local readiness observed.', seconds=20); terminal.wait('終了 0', seconds=15)
            self.assertEqual(self.outcomes(), ['ready'])
            public = (self.workspace / 'parent-public-config.json').read_text()
            self.assertNotIn('parent_deployments', public); self.assertNotIn(str(self.client_root), public)
            terminal.send('/quit\r'); self.assertEqual(terminal.finish(), 0)
        finally:
            terminal.close()
        self.assertFalse(self.calls.exists())

    def test_busy_client_before_state_write_reserves_attempt_and_never_replays(self):
        import fcntl
        extra = self.enrollment_setup()
        private = self.client_root / '.hrns'; private.mkdir(mode=0o700)
        lock_path = private / 'coordinator-client.lock'; lock_path.write_bytes(b''); lock_path.chmod(0o600)
        self.messages(['initialize_deployment_client'])
        with lock_path.open('rb') as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            result = self.parent_run(extra); self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.marker.exists())
        marker = self.marker.read_bytes()
        self.assertFalse((private / 'coordinator-client.json').exists())
        result = self.parent_run(extra); self.assertEqual(result.returncode, 0, result.stderr)
        rows = [json.loads(line) for line in (self.workspace / '.hrns/main.jsonl').read_text().splitlines()]
        tools = [row for row in rows if row.get('type') == 'tool_end' and row.get('name') == 'initialize_deployment_client']
        self.assertTrue(tools[0]['is_error'])
        self.assertFalse(tools[1]['is_error']); self.assertEqual(json.loads(tools[1]['result'])['outcome'], 'unknown')
        self.assertEqual(self.marker.read_bytes(), marker)
        self.assertFalse((private / 'coordinator-client.json').exists()); self.assertFalse(self.calls.exists())

    def test_private_client_config_change_during_parent_initialization_refuses(self):
        import threading
        import time
        extra = self.enrollment_setup(); self.messages(['initialize_deployment_client'])
        self.probe.write_text(self.probe.read_text() + ";host.write('enrollment-entered','wait');while not pcall(host.read,'enrollment-continue') do end")
        failures = []
        def change():
            try:
                deadline = time.monotonic() + 5
                while not (self.workspace / 'enrollment-entered').exists():
                    if time.monotonic() > deadline:
                        raise AssertionError('parent initializer did not enter')
                    time.sleep(.001)
                policy = json.loads(self.client_config.read_text()); policy['seconds'] = 2
                self.client_config.write_text(json.dumps(policy))
            except Exception as error:
                failures.append(repr(error))
            finally:
                (self.workspace / 'enrollment-continue').write_text('continue')
        worker = threading.Thread(target=change, daemon=True); worker.start()
        try:
            result = self.parent_run(extra)
        finally:
            worker.join(timeout=6)
        self.assertFalse(worker.is_alive()); self.assertEqual(failures, [])
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = [json.loads(line) for line in (self.workspace / '.hrns/main.jsonl').read_text().splitlines()]
        tool = next(row for row in rows if row.get('name') == 'initialize_deployment_client' and row.get('type') == 'tool_end')
        self.assertTrue(tool['is_error']); self.assertNotIn(str(self.base), tool['result'])
        self.assertFalse(self.marker.exists()); self.assertFalse((self.client_root / '.hrns').exists())

    def test_read_only_and_no_exec_invocations_cannot_initialize_even_through_native_host(self):
        extra = self.enrollment_setup()
        self.probe.write_text("local ok,e=pcall(host.parent_deployment_client,'initialize','worker');assert(not ok and tostring(e):find('initialization unavailable',1,true));assert(hrns.tools.initialize_deployment_client==nil)")
        self.messages(['deployment_client_status'])
        for flag in ['--read-only', '--no-exec']:
            result = self.parent_run([*extra, flag]); self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(self.marker.exists()); self.assertFalse((self.client_root / '.hrns').exists())
        self.assertEqual(self.outcomes('deployment_client_status'), ['untracked', 'untracked'])

    def test_queue_parent_initializes_once_and_restarted_parent_observes_without_writes(self):
        extra = self.enrollment_setup(); self.messages(['initialize_deployment_client', 'deployment_client_status'])
        queue = self.base / 'enrollment-queue'; before = None
        for name in ['initialize-once', 'observe-existing']:
            spec = self.base / (name + '.json'); spec.write_text(json.dumps(dict(id=name, prompt='Check configured local readiness.')))
            submitted = subprocess.run([str(self.executable), 'queue', str(queue), 'enqueue', str(spec)],
                capture_output=True, timeout=8, env={'PATH': '', 'HOME': str(self.base)})
            self.assertEqual(submitted.returncode, 0, submitted.stderr)
            result = subprocess.run([str(self.executable), '--root', str(self.workspace), '--daemon', str(queue),
                '--daemon-wakes', '1', '--fixture', str(self.fixture), *extra],
                capture_output=True, timeout=25, env={'PATH': '', 'HOME': str(self.base)})
            self.assertEqual(result.returncode, 0, result.stderr)
            state = json.loads((queue / '.hrns/queue.record').read_text()); job = next(job for job in state['jobs'] if job['id'] == name)
            self.assertEqual(job['status'], 'returned', job)
            self.assertEqual(self.outcomes(session=job['session']), ['ready'])
            paths = [*self.client_root.joinpath('.hrns').iterdir(), self.marker]
            after = {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in paths}
            if before is not None:
                self.assertEqual(before, after)
            before = after
        self.assertFalse(self.calls.exists())

    def test_snapshot_initializers_and_catalog_callbacks_cannot_initialize_clients(self):
        self.enrollment_setup()
        guard = self.selected[0].parent / 'enrollment-guard.lua'
        guard.write_text("local function blocked() local ok,e=pcall(host.parent_deployment_client,'initialize','worker');assert(not ok and tostring(e):find('deployment client unavailable or outcome unknown',1,true));local ok,s=pcall(host.read,'enrollment-gate-proof');host.write('enrollment-gate-proof',(ok and s or '')..'blocked;') end;blocked();hrns.on('catalog',blocked)")
        self.selected.append(guard)
        self.export(['--config', str(self.parent_config)])
        self.assertGreaterEqual((self.workspace / 'enrollment-gate-proof').read_text().count('blocked;'), 2)
        self.assertFalse(self.marker.exists()); self.assertFalse((self.client_root / '.hrns').exists())
        self.assertFalse(self.calls.exists())

    def test_unverified_generation_does_not_start_initialization(self):
        extra = self.enrollment_setup()
        (self.output / 'actions.json').write_bytes(b'{}')
        self.messages(['initialize_deployment_client'])
        result = self.parent_run(extra); self.assertEqual(result.returncode, 0, result.stderr)
        rows = [json.loads(line) for line in (self.workspace / '.hrns/main.jsonl').read_text().splitlines()]
        tool = next(row for row in rows if row.get('name') == 'initialize_deployment_client' and row.get('type') == 'tool_end')
        self.assertTrue(tool['is_error']); self.assertNotIn(str(self.base), tool['result'])
        self.assertFalse(self.marker.exists()); self.assertFalse((self.client_root / '.hrns').exists())
        self.assertFalse(self.calls.exists())


if __name__ == '__main__':
    unittest.main()
