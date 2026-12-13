"""Parent local authority bootstrap and actual authenticated use, synthetic keys only."""
import hashlib
import json
import shutil
import subprocess
import unittest
import test_native_parent_enrollment as enrollment
from test_native_terminal import Terminal


class NativeParentAuthorityTests(unittest.TestCase):
    setUp = enrollment.NativeParentEnrollmentTests.setUp
    save_registry = enrollment.NativeParentEnrollmentTests.save_registry
    write_policy = enrollment.NativeParentEnrollmentTests.write_policy
    invoke = enrollment.NativeParentEnrollmentTests.invoke
    state = enrollment.NativeParentEnrollmentTests.state
    runtime = enrollment.NativeParentEnrollmentTests.runtime
    export = enrollment.NativeParentEnrollmentTests.export
    extra_source = enrollment.NativeParentEnrollmentTests.extra_source
    prepare_materials = enrollment.NativeParentEnrollmentTests.prepare_materials
    parent_setup = enrollment.NativeParentEnrollmentTests.parent_setup
    parent_run = enrollment.NativeParentEnrollmentTests.parent_run
    enrollment_setup = enrollment.NativeParentEnrollmentTests.enrollment_setup
    messages = enrollment.NativeParentEnrollmentTests.messages

    def authority_setup(self, discover=False):
        extra = self.enrollment_setup(discover=discover)
        self.authority_root = self.root; self.authority_root.chmod(0o700)
        self.seal = self.registry.parent / 'coordinator-seal-test-service.json'
        self.grant['authority'] = dict(root=str(self.authority_root), registry=str(self.registry),
            sha256=hashlib.sha256(self.registry.read_bytes()).hexdigest())
        self.write_grant()
        return extra

    def write_grant(self):
        self.grant['authority']['sha256'] = hashlib.sha256(self.registry.read_bytes()).hexdigest()
        self.parent_config.write_text(json.dumps(dict(parent_deployments={'worker': self.grant})))

    def authority_results(self, name='initialize_deployment_authority', session='main'):
        rows = [json.loads(line) for line in (self.workspace / '.hrns' / (session + '.jsonl')).read_text().splitlines()]
        values = []
        for row in rows:
            if row.get('type') == 'tool_end' and row.get('name') == name:
                self.assertNotIn(str(self.base), row['result'])
                if row['is_error']:
                    values.append('error'); continue
                value = json.loads(row['result']); self.assertEqual(value['scope'], 'local_authority_readiness')
                self.assertFalse(value['automatic_replay']); values.append(value['outcome'])
        return values

    def initialize(self, extra):
        self.messages(['initialize_deployment_client', 'initialize_deployment_authority', 'deployment_authority_status'])
        result = self.parent_run(extra); self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.authority_results()[-1], 'ready')
        self.assertEqual(self.authority_results('deployment_authority_status')[-1], 'ready')
        self.assertFalse(self.calls.exists())

    def test_parent_bootstrap_accepts_authenticated_client_and_preserves_used_counter(self):
        extra = self.authority_setup(); self.initialize(extra)
        record = self.authority_root / '.hrns/rpc-counter-node-a.json'
        self.assertEqual(json.loads(record.read_text())['counter'], 0)
        reply = self.invoke(dict(operation='observe', workspace_id='workspace'), root=self.client_root, config=self.client_config)
        self.assertEqual(reply['counter'], 1); self.assertEqual(json.loads(record.read_text())['counter'], 1)
        files = [path for path in self.authority_root.joinpath('.hrns').iterdir() if path.is_file()] + [self.seal]
        before = {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in files}
        self.messages(['initialize_deployment_authority', 'deployment_authority_status'])
        result = self.parent_run(extra); self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.authority_results(), ['ready', 'ready'])
        self.assertEqual(before, {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in files})
        self.assertEqual(self.calls.read_bytes(), b'called\n')

    def test_missing_counter_is_never_recreated_by_parent_bootstrap(self):
        extra = self.authority_setup(); self.initialize(extra)
        record = self.authority_root / '.hrns/rpc-counter-node-a.json'; record.unlink()
        seal = self.seal.read_bytes()
        self.messages(['initialize_deployment_authority', 'deployment_authority_status'])
        result = self.parent_run(extra); self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.authority_results()[-1], 'error')
        self.assertEqual(self.authority_results('deployment_authority_status')[-1], 'error')
        self.assertFalse(record.exists()); self.assertEqual(self.seal.read_bytes(), seal)
        self.assertFalse(self.calls.exists())

    def test_external_ready_seal_prevents_reset_after_all_authority_state_is_lost(self):
        extra = self.authority_setup(); self.initialize(extra); seal = self.seal.read_bytes()
        private = self.authority_root / '.hrns'; shutil.rmtree(private)
        self.messages(['deployment_authority_status'])
        result = self.parent_run(extra); self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.authority_results('deployment_authority_status')[-1], 'error'); self.assertFalse(private.exists())
        self.messages(['initialize_deployment_authority'])
        result = self.parent_run(extra); self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.authority_results()[-1], 'error')
        self.assertFalse((private / 'rpc-counter-node-a.json').exists()); self.assertFalse((private / 'rpc-ready.json').exists())
        self.assertEqual(self.seal.read_bytes(), seal); self.assertFalse(self.calls.exists())

    def test_profile_or_duplicate_key_registry_refuses_before_authority_state(self):
        extra = self.authority_setup(); original = json.loads(self.registry.read_text())
        for kind in ['profile', 'duplicate-key']:
            policy = json.loads(json.dumps(original))
            if kind == 'profile':
                policy['nodes']['node-a']['bindings']['workspace']['actions_sha256'] = '0'*64
            else:
                policy['nodes']['node-b']['key_file'] = policy['nodes']['node-a']['key_file']
            self.registry.write_text(json.dumps(policy)); self.write_grant()
            self.messages(['initialize_deployment_client', 'initialize_deployment_authority'])
            result = self.parent_run(extra); self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(self.authority_results()[-1], 'error')
            self.assertFalse((self.authority_root / '.hrns').exists()); self.assertFalse(self.seal.exists())
        self.assertFalse(self.calls.exists())

    def test_authority_setup_requires_tracked_local_client(self):
        extra = self.authority_setup()
        self.messages(['initialize_deployment_authority'])
        result = self.parent_run(extra); self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.authority_results(), ['error'])
        self.assertFalse((self.client_root / '.hrns').exists()); self.assertFalse((self.authority_root / '.hrns').exists())

    def test_read_only_and_no_exec_native_initialization_is_denied(self):
        extra = self.authority_setup()
        self.probe.write_text("local ok,e=pcall(host.parent_deployment_authority,'initialize','worker');assert(not ok and tostring(e):find('initialization unavailable',1,true));assert(hrns.tools.initialize_deployment_authority==nil)")
        self.messages(['deployment_authority_status'])
        for flag in ['--read-only', '--no-exec']:
            result = self.parent_run([*extra, flag]); self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse((self.authority_root / '.hrns').exists()); self.assertFalse(self.seal.exists())
        self.assertEqual(self.authority_results('deployment_authority_status'), ['untracked', 'untracked'])

    def test_ordinary_tui_bootstraps_named_registry_without_private_path_output(self):
        extra = self.authority_setup(discover=True)
        self.messages(['initialize_deployment_client', 'initialize_deployment_authority', 'deployment_authority_status'], discover=True)
        terminal = Terminal(self.workspace, self.fixture, extra, binary=self.executable)
        try:
            terminal.wait('| C:', seconds=15); terminal.send('Initialize configured authority storage.\r')
            terminal.wait('Local readiness observed.', seconds=25); terminal.wait('終了 0', seconds=15)
            self.assertEqual(self.authority_results(), ['ready'])
            public = (self.workspace / 'parent-public-config.json').read_text()
            self.assertNotIn(str(self.registry), public); self.assertNotIn('parent_deployments', public)
            terminal.send('/quit\r'); self.assertEqual(terminal.finish(), 0)
        finally:
            terminal.close()
        self.assertFalse(self.calls.exists())

    def test_restarted_queue_parent_preserves_registered_counters_and_readiness(self):
        extra = self.authority_setup(); queue = self.base / 'authority-queue'; before = None
        self.messages(['initialize_deployment_client', 'initialize_deployment_authority', 'deployment_authority_status'])
        for name in ['register-authority', 'observe-authority']:
            spec = self.base / (name + '.json'); spec.write_text(json.dumps(dict(id=name, prompt='Prepare configured authority storage.')))
            submitted = subprocess.run([str(self.executable), 'queue', str(queue), 'enqueue', str(spec)],
                capture_output=True, timeout=8, env={'PATH': '', 'HOME': str(self.base)})
            self.assertEqual(submitted.returncode, 0, submitted.stderr)
            result = subprocess.run([str(self.executable), '--root', str(self.workspace), '--daemon', str(queue),
                '--daemon-wakes', '1', '--fixture', str(self.fixture), *extra],
                capture_output=True, timeout=30, env={'PATH': '', 'HOME': str(self.base)})
            self.assertEqual(result.returncode, 0, result.stderr)
            state = json.loads((queue / '.hrns/queue.record').read_text()); job = next(job for job in state['jobs'] if job['id'] == name)
            self.assertEqual(job['status'], 'returned', job)
            self.assertEqual(self.authority_results(session=job['session']), ['ready'])
            files = [path for path in self.authority_root.joinpath('.hrns').iterdir() if path.is_file()] + [self.seal]
            after = {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in files}
            if before is not None:
                self.assertEqual(before, after)
            before = after
        self.assertFalse(self.calls.exists())

    def test_registry_cannot_be_stored_in_a_deployed_source_package(self):
        extra = self.authority_setup()
        source = self.members['runtime_source_sha256'][0].parent
        misplaced = source / 'private-registry.json'; misplaced.write_bytes(self.registry.read_bytes()); misplaced.chmod(0o600)
        self.grant['authority']['registry'] = str(misplaced)
        self.write_grant(); self.messages(['initialize_deployment_authority'])
        result = self.parent_run(extra)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b'authority storage overlaps protected deployment paths', result.stderr)
        self.assertFalse((self.workspace / 'parent-public-config.json').exists())
        self.assertFalse((self.authority_root / '.hrns').exists())

    def test_snapshot_catalog_cannot_bootstrap_authority(self):
        extra = self.authority_setup(); self.messages(['initialize_deployment_client'])
        result = self.parent_run(extra); self.assertEqual(result.returncode, 0, result.stderr)
        guard = self.selected[0].parent / 'authority-guard.lua'
        guard.write_text("local function blocked() local ok,e=pcall(host.parent_deployment_authority,'initialize','worker');assert(not ok and tostring(e):find('authority unavailable or outcome unknown',1,true));local ok,s=pcall(host.read,'authority-gate-proof');host.write('authority-gate-proof',(ok and s or '')..'blocked;') end;blocked();hrns.on('catalog',blocked)")
        self.selected.append(guard); self.export(['--config', str(self.parent_config)])
        self.assertGreaterEqual((self.workspace / 'authority-gate-proof').read_text().count('blocked;'), 2)
        self.assertFalse((self.authority_root / '.hrns').exists()); self.assertFalse(self.seal.exists())


if __name__ == '__main__':
    unittest.main()
