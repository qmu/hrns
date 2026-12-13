"""Native binding artifact -> pinned blueprint -> parent registry publication/bootstrap."""
import hashlib
import json
import subprocess
import unittest
import test_native_parent_authority as authority
from test_native_terminal import Terminal


class NativeRegistryBlueprintTests(unittest.TestCase):
    setUp = authority.NativeParentAuthorityTests.setUp
    save_registry = authority.NativeParentAuthorityTests.save_registry
    write_policy = authority.NativeParentAuthorityTests.write_policy
    invoke = authority.NativeParentAuthorityTests.invoke
    state = authority.NativeParentAuthorityTests.state
    runtime = authority.NativeParentAuthorityTests.runtime
    export = authority.NativeParentAuthorityTests.export
    extra_source = authority.NativeParentAuthorityTests.extra_source
    prepare_materials = authority.NativeParentAuthorityTests.prepare_materials
    parent_setup = authority.NativeParentAuthorityTests.parent_setup
    parent_run = authority.NativeParentAuthorityTests.parent_run
    enrollment_setup = authority.NativeParentAuthorityTests.enrollment_setup
    authority_setup = authority.NativeParentAuthorityTests.authority_setup
    messages = authority.NativeParentAuthorityTests.messages
    authority_results = authority.NativeParentAuthorityTests.authority_results
    initialize = authority.NativeParentAuthorityTests.initialize

    def write_grant(self):
        # Called by the legacy setup before the blueprint is selected.
        if 'blueprint' not in self.grant['authority']:
            self.grant['authority']['sha256'] = hashlib.sha256(self.registry.read_bytes()).hexdigest()
        self.parent_config.write_text(json.dumps(dict(parent_deployments={'worker': self.grant})))

    def blueprint_setup(self, discover=False):
        extra = self.authority_setup(discover=discover)
        spec = self.base / 'binding-spec.json'
        spec.write_text(json.dumps(dict(version=1, workspace_id='workspace', workspace=str(self.workspace),
            state_root=str(self.client_root), request_limit=self.profile['request_limit'], token_limit=self.profile['token_limit'],
            materials=self.policy['local_binding']['materials']))); spec.chmod(0o600)
        prepared = subprocess.run([str(self.executable), 'deployment-binding', str(spec)], capture_output=True,
            timeout=12, env={'PATH': '', 'HOME': str(self.base)})
        self.assertEqual(prepared.returncode, 0, prepared.stderr)
        self.binding = self.base / 'binding-artifact.json'; self.binding.write_bytes(prepared.stdout); self.binding.chmod(0o600)
        document = json.loads(prepared.stdout)
        self.assertEqual(document['local_binding'], self.policy['local_binding'])
        self.blueprint = self.base / 'registry-blueprint.json'
        self.plan = dict(version=1, service_id=self.policy['service_id'], nodes={'node-a':dict(
            key_file=self.policy['key_file'], bindings=[dict(path=str(self.binding), sha256=hashlib.sha256(prepared.stdout).hexdigest())])})
        self.blueprint.write_text(json.dumps(self.plan)); self.blueprint.chmod(0o600)
        self.registry.unlink()
        self.grant['authority'] = dict(root=str(self.authority_root), registry=str(self.registry),
            blueprint=dict(path=str(self.blueprint), sha256=hashlib.sha256(self.blueprint.read_bytes()).hexdigest()))
        self.write_grant()
        return extra

    def test_native_binding_generates_registry_then_authenticated_rpc_uses_it(self):
        extra = self.blueprint_setup(); self.initialize(extra)
        value = json.loads(self.registry.read_text())
        self.assertEqual(value, dict(version=3, service_id=self.policy['service_id'], nodes={'node-a':dict(
            key_file=self.policy['key_file'], workspaces=['workspace'], bindings={'workspace':self.profile})}))
        self.assertEqual(self.registry.stat().st_nlink, 1); self.assertEqual(self.registry.stat().st_mode & 0o777, 0o600)
        reply = self.invoke(dict(operation='observe', workspace_id='workspace'), root=self.client_root, config=self.client_config)
        self.assertEqual(reply['counter'], 1)
        before = (self.registry.read_bytes(), self.registry.stat().st_mtime_ns)
        self.messages(['initialize_deployment_authority'])
        result = self.parent_run(extra); self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.authority_results(), ['ready', 'ready'])
        self.assertEqual(before, (self.registry.read_bytes(), self.registry.stat().st_mtime_ns))
        self.assertEqual(json.loads((self.authority_root / '.hrns/rpc-counter-node-a.json').read_text())['counter'], 1)
        self.assertEqual(self.calls.read_bytes(), b'called\n')

    def test_status_is_read_only_and_cannot_generate_missing_registry(self):
        extra = self.blueprint_setup(); self.messages(['deployment_authority_status'])
        for flag in [None, '--read-only', '--no-exec']:
            current = extra if flag is None else [*extra, flag]
            # Read-only controls cannot run the probe's ordinary workspace write.
            self.probe.write_text("assert(host.config.parent_deployments==nil)")
            result = self.parent_run(current); self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(self.registry.exists()); self.assertFalse(self.seal.exists())
            self.assertFalse((self.authority_root / '.hrns').exists())
        self.assertEqual(self.authority_results('deployment_authority_status'), ['untracked']*3)

    def test_existing_different_registry_is_never_replaced(self):
        extra = self.blueprint_setup(); self.registry.write_bytes(b'{}'); self.registry.chmod(0o600)
        self.messages(['initialize_deployment_client', 'initialize_deployment_authority'])
        result = self.parent_run(extra); self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.registry.read_bytes(), b'{}')
        self.assertFalse((self.authority_root / '.hrns').exists()); self.assertFalse(self.seal.exists())
        self.assertFalse((self.workspace / 'parent-public-config.json').exists())

    def test_binding_digest_drift_and_duplicate_scopes_refuse_before_generation(self):
        extra = self.blueprint_setup(); original = self.binding.read_bytes()
        self.binding.write_bytes(original + b' ')
        self.messages(['initialize_deployment_authority'])
        result = self.parent_run(extra); self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.registry.exists()); self.assertFalse((self.authority_root / '.hrns').exists())
        self.binding.write_bytes(original)
        self.plan['nodes']['node-a']['bindings'] *= 2
        self.blueprint.write_text(json.dumps(self.plan)); self.grant['authority']['blueprint']['sha256'] = hashlib.sha256(self.blueprint.read_bytes()).hexdigest(); self.write_grant()
        result = self.parent_run(extra); self.assertNotEqual(result.returncode, 0)
        self.assertIn(b'duplicate registry workspace binding', result.stderr)
        self.assertFalse(self.registry.exists())

    def test_shared_key_registry_is_rejected_before_publication(self):
        extra = self.blueprint_setup()
        self.plan['nodes']['node-b'] = json.loads(json.dumps(self.plan['nodes']['node-a']))
        self.blueprint.write_text(json.dumps(self.plan)); self.grant['authority']['blueprint']['sha256'] = hashlib.sha256(self.blueprint.read_bytes()).hexdigest(); self.write_grant()
        self.messages(['initialize_deployment_client', 'initialize_deployment_authority'])
        result = self.parent_run(extra); self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.authority_results(), ['error'])
        self.assertFalse(self.registry.exists()); self.assertFalse(self.seal.exists()); self.assertFalse(self.calls.exists())

    def test_published_registry_survives_bootstrap_lock_failure_and_is_not_rewritten(self):
        import fcntl
        extra = self.blueprint_setup()
        lock_path = self.registry.parent / 'coordinator-seal-test-service.lock'; lock_path.write_bytes(b''); lock_path.chmod(0o600)
        self.messages(['initialize_deployment_client', 'initialize_deployment_authority'])
        with lock_path.open('rb') as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            result = self.parent_run(extra); self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.authority_results(), ['error']); self.assertTrue(self.registry.exists())
        self.assertFalse((self.authority_root / '.hrns/rpc-ready.json').exists())
        before = (self.registry.read_bytes(), self.registry.stat().st_mtime_ns)
        self.messages(['initialize_deployment_authority'])
        result = self.parent_run(extra); self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.authority_results(), ['error', 'ready'])
        self.assertEqual(before, (self.registry.read_bytes(), self.registry.stat().st_mtime_ns))
        self.assertFalse(self.calls.exists())

    def test_missing_immutable_registry_is_unknown_then_restores_exact_bytes_without_counter_reset(self):
        extra = self.blueprint_setup(); self.initialize(extra)
        self.invoke(dict(operation='observe', workspace_id='workspace'), root=self.client_root, config=self.client_config)
        original = self.registry.read_bytes()
        counter = self.authority_root / '.hrns/rpc-counter-node-a.json'
        before = (counter.read_bytes(), counter.stat().st_mtime_ns)
        self.registry.unlink(); self.messages(['deployment_authority_status'])
        result = self.parent_run(extra); self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.authority_results('deployment_authority_status')[-1], 'unknown')
        self.assertFalse(self.registry.exists())
        self.messages(['initialize_deployment_authority'])
        result = self.parent_run(extra); self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.authority_results()[-1], 'ready'); self.assertEqual(self.registry.read_bytes(), original)
        self.assertEqual(before, (counter.read_bytes(), counter.stat().st_mtime_ns))
        self.assertEqual(self.calls.read_bytes(), b'called\n')

    def test_queue_parent_generates_once_then_preserves_registry_on_restart(self):
        extra = self.blueprint_setup(); queue = self.base / 'blueprint-queue'; before = None
        self.messages(['initialize_deployment_client', 'initialize_deployment_authority', 'deployment_authority_status'])
        for name in ['create-registry', 'reuse-registry']:
            spec = self.base / (name + '.json'); spec.write_text(json.dumps(dict(id=name, prompt='Prepare pinned registry.')))
            submitted = subprocess.run([str(self.executable), 'queue', str(queue), 'enqueue', str(spec)],
                capture_output=True, timeout=8, env={'PATH': '', 'HOME': str(self.base)})
            self.assertEqual(submitted.returncode, 0, submitted.stderr)
            result = subprocess.run([str(self.executable), '--root', str(self.workspace), '--daemon', str(queue),
                '--daemon-wakes', '1', '--fixture', str(self.fixture), *extra],
                capture_output=True, timeout=40, env={'PATH': '', 'HOME': str(self.base)})
            self.assertEqual(result.returncode, 0, result.stderr)
            state = json.loads((queue / '.hrns/queue.record').read_text()); job = next(job for job in state['jobs'] if job['id'] == name)
            self.assertEqual(job['status'], 'returned', job); self.assertEqual(self.authority_results(session=job['session']), ['ready'])
            after = (self.registry.read_bytes(), self.registry.stat().st_mtime_ns)
            if before is not None:
                self.assertEqual(before, after)
            before = after
        self.assertFalse(self.calls.exists())

    def test_binding_change_after_parent_startup_stops_before_registry_publication(self):
        import threading
        import time
        extra = self.blueprint_setup()
        self.probe.write_text(self.probe.read_text() + ";host.write('blueprint-entered','wait');while not pcall(host.read,'blueprint-continue') do end")
        self.messages(['initialize_deployment_client', 'initialize_deployment_authority']); failures = []
        def change():
            try:
                deadline = time.monotonic() + 5
                while not (self.workspace / 'blueprint-entered').exists():
                    if time.monotonic() > deadline:
                        raise AssertionError('parent initializer did not enter')
                    time.sleep(.001)
                self.binding.write_bytes(self.binding.read_bytes() + b' ')
            except Exception as error:
                failures.append(repr(error))
            finally:
                (self.workspace / 'blueprint-continue').write_text('continue')
        worker = threading.Thread(target=change, daemon=True); worker.start()
        try:
            result = self.parent_run(extra)
        finally:
            worker.join(timeout=6)
        self.assertFalse(worker.is_alive()); self.assertEqual(failures, [])
        self.assertEqual(result.returncode, 0, result.stderr); self.assertEqual(self.authority_results(), ['error'])
        self.assertFalse(self.registry.exists()); self.assertFalse((self.authority_root / '.hrns').exists())

    def test_running_daemon_cannot_pick_up_a_wider_private_grant_from_live_config(self):
        import time
        extra = self.blueprint_setup(); granted = self.parent_config.read_text(); self.parent_config.write_text('{}')
        queue = self.base / 'grant-drift-queue'
        self.messages(['initialize_deployment_client', 'initialize_deployment_authority'])
        process = subprocess.Popen([str(self.executable), '--root', str(self.workspace), '--daemon', str(queue),
            '--fixture', str(self.fixture), *extra], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env={'PATH': '', 'HOME': str(self.base)})
        record = queue / '.hrns/queue.record'
        try:
            deadline = time.monotonic() + 12
            while True:
                self.assertIsNone(process.poll())
                if record.exists() and json.loads(record.read_text()).get('recovery', {}).get('status') == 'ready':
                    break
                self.assertLess(time.monotonic(), deadline); time.sleep(.02)
            self.parent_config.write_text(granted)
            spec = self.base / 'grant-drift.json'; spec.write_text(json.dumps(dict(id='grant-drift', prompt='Prepare authority.')))
            submitted = subprocess.run([str(self.executable), 'queue', str(queue), 'enqueue', str(spec)],
                capture_output=True, timeout=8, env={'PATH': '', 'HOME': str(self.base)})
            self.assertEqual(submitted.returncode, 0, submitted.stderr)
            deadline = time.monotonic() + 12
            while True:
                state = json.loads(record.read_text()); job = next((job for job in state['jobs'] if job['id'] == 'grant-drift'), None)
                if job and job['status'] in ['failed', 'returned', 'unknown']:
                    break
                self.assertLess(time.monotonic(), deadline); time.sleep(.02)
            self.assertEqual(job['status'], 'failed', job)
            self.assertIn('parent deployment grant changed before dispatch', job.get('error', ''))
            self.assertFalse((self.workspace / '.hrns' / (job['session'] + '.jsonl')).exists())
            self.assertFalse(self.registry.exists()); self.assertFalse((self.client_root / '.hrns').exists())
        finally:
            if process.poll() is None:
                process.terminate()
            try:
                process.communicate(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill(); process.communicate(timeout=3)

    def test_ordinary_tui_generates_private_registry_without_profile_transcription(self):
        extra = self.blueprint_setup(discover=True)
        self.messages(['initialize_deployment_client', 'initialize_deployment_authority', 'deployment_authority_status'], discover=True)
        terminal = Terminal(self.workspace, self.fixture, extra, binary=self.executable)
        try:
            terminal.wait('| C:', seconds=15); terminal.send('Prepare configured registry from bindings.\r')
            terminal.wait('Local readiness observed.', seconds=25); terminal.wait('終了 0', seconds=15)
            self.assertEqual(self.authority_results(), ['ready']); self.assertTrue(self.registry.exists())
            public = (self.workspace / 'parent-public-config.json').read_text()
            self.assertNotIn(str(self.registry), public); self.assertNotIn('parent_deployments', public)
            terminal.send('/quit\r'); self.assertEqual(terminal.finish(), 0)
        finally:
            terminal.close()
        self.assertFalse(self.calls.exists())


if __name__ == '__main__':
    unittest.main()
