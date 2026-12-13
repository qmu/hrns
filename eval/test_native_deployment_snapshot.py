"""Native enrollment producer and unchanged v3 consumer; no real model/SSH calls."""
import hashlib
import json
import shutil
import subprocess
import threading
import time
import unittest
import test_native_runtime_deployment as base
import test_native_deployment_execution as execution


class NativeDeploymentSnapshotTests(unittest.TestCase):
    setUp = base.NativeRuntimeDeploymentTests.setUp
    save_registry = base.NativeRuntimeDeploymentTests.save_registry
    write_policy = base.NativeRuntimeDeploymentTests.write_policy
    invoke = base.NativeRuntimeDeploymentTests.invoke
    state = base.NativeRuntimeDeploymentTests.state
    runtime = execution.NativeDeploymentExecutionTests.runtime
    extra_source = ";if pcall(host.read,'snapshot-guard.txt') then for _,f in ipairs({host.complete,host.decide,host.delegate}) do local ok,e=pcall(f,{});assert(not ok and tostring(e):find('deployment catalog not verified',1,true)) end;host.write('snapshot-guard-result.txt','initializer');if host.check_candidate then local ok,e=pcall(host.check_candidate,'unused.lua');assert(not ok and tostring(e):find('deployment catalog not verified',1,true));host.write('snapshot-guard-result.txt','initializer;candidate') end end;hrns.on('catalog',function() if pcall(host.read,'snapshot-guard.txt') then local ok,e=pcall(host.complete,{});assert(not ok and tostring(e):find('deployment catalog not verified',1,true));host.write('snapshot-guard-result.txt',host.read('snapshot-guard-result.txt')..';catalog') end end)"

    def export(self, extra=(), accepted=True):
        command = [str(self.executable), '--root', str(self.workspace), '--preset', 'minimum',
                   '--deployment-snapshot', str(self.members['plugins_sha256'][0].parent)]
        for path in self.selected:
            command += ['--plugin', str(path)]
        result = subprocess.run([*command, *extra], capture_output=True, timeout=12,
                                env={'PATH': '', 'HOME': str(self.base)})
        self.assertEqual(result.returncode == 0, accepted, result.stderr)
        return result

    def prepare_materials(self):
        base.NativeRuntimeDeploymentTests.prepare_materials(self)
        (self.workspace / 'snapshot-guard.txt').write_text('Check disabled inference.')
        result = self.export()
        self.snapshot = json.loads(result.stdout)
        self.guard_result = (self.workspace / 'snapshot-guard-result.txt').read_text()
        self.capabilities = self.snapshot['capabilities']
        self.actions = self.snapshot['actions']
        self.assertEqual(self.snapshot['plugins_manifest'], json.loads(self.manifests['plugins_sha256'].read_bytes()))
        for kind, value in [('capabilities_sha256', self.capabilities), ('actions_sha256', self.actions)]:
            path, _ = self.docs[kind]
            data = base.canonical(value); path.write_bytes(data)
            self.profile[kind] = hashlib.sha256(data).hexdigest(); self.docs[kind] = (path, data)
        shutil.rmtree(self.workspace / '.hrns')
        for name in ['order.txt', 'snapshot-guard.txt', 'snapshot-guard-result.txt']:
            (self.workspace / name).unlink()

    def test_generated_documents_adopt_without_handwritten_policy_projection(self):
        self.assertEqual(self.capabilities['version'], 3)
        self.assertEqual(self.guard_result, 'initializer;catalog')
        self.runtime()
        self.assertEqual((self.workspace / 'order.txt').read_text(), 'onetwo')
        self.assertEqual(self.state()['counter'], 0)
        self.assertFalse(self.calls.exists())

    def test_candidate_gate_is_closed_without_contacting_executor(self):
        marker = self.workspace / 'snapshot-guard.txt'; marker.write_text('Exercise candidate gate.')
        validator = self.base / 'validator.json'; validator.write_text('["/hrns-validator/fixture/check"]')
        config = self.base / 'candidate-config.json'
        config.write_text(json.dumps(dict(executor_socket=str(self.base / 'absent-executor.sock'))))
        result = self.export(['--config', str(config), '--candidate-validator', str(validator)])
        self.assertEqual(json.loads(result.stdout)['capabilities']['native']['candidate_validator'], str(validator))
        self.assertEqual((self.workspace / 'snapshot-guard-result.txt').read_text(), 'initializer;candidate;catalog')
        self.assertFalse((self.base / 'absent-executor.sock').exists())
        self.assertEqual(self.state()['counter'], 0); self.assertFalse(self.calls.exists())

    def test_parent_action_identity_is_generated_without_policy_path_disclosure(self):
        policy = dict(version=1, secrets={}, actions={'public': dict(origins=['https://example.invalid'],
            secrets=[], description='Public fixture')})
        path = self.base / 'private-actions.json'; path.write_bytes(base.canonical(policy)); path.chmod(0o600)
        config = self.base / 'action-config.json'; config.write_text(json.dumps(dict(secret_broker=str(path))))
        result = self.export(['--config', str(config)])
        document = json.loads(result.stdout)
        self.assertEqual(document['actions']['policy_sha256'], hashlib.sha256(base.canonical(policy)).hexdigest())
        self.assertEqual(document['actions']['catalog']['actions'][0]['name'], 'public')
        self.assertNotIn(str(path).encode(), result.stdout)
        self.assertEqual(self.state()['counter'], 0); self.assertFalse(self.calls.exists())

    def test_changed_config_refuses_generated_execution_policy_before_initializer(self):
        result = self.runtime(accepted=False, config_fields={'max_requests': 2})
        self.assertIn(b'deployment execution policy differs', result.stderr)
        self.assertFalse((self.workspace / 'order.txt').exists())
        self.assertFalse((self.workspace / '.hrns').exists())

    def test_duplicate_member_fixture_and_overlapping_root_refuse_before_initializer(self):
        fixture = self.base / 'unused-fixture.json'; fixture.write_text('[]')
        for extra in [['--plugin', str(self.selected[0])], ['--fixture', str(fixture)]]:
            self.export(extra, accepted=False)
            self.assertFalse((self.workspace / '.hrns').exists())
            self.assertFalse((self.workspace / 'order.txt').exists())
        result = subprocess.run([str(self.executable), '--root', str(self.workspace), '--deployment-snapshot',
            str(self.workspace)], capture_output=True, timeout=8, env={'PATH': '', 'HOME': str(self.base)})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b'must not overlap workspace', result.stderr)
        self.assertFalse((self.workspace / '.hrns').exists())

    def test_later_plugin_uses_retained_bytes_but_source_drift_refuses_output(self):
        (self.workspace / 'barrier.txt').write_text('hold')
        original = self.second.read_bytes(); failures = []
        def replace():
            deadline = time.monotonic() + 5
            while not (self.workspace / 'entered.txt').exists():
                if time.monotonic() > deadline:
                    failures.append('initializer did not enter'); return
                time.sleep(.001)
            self.second.write_text("host.write('unverified.txt','bad')")
            (self.workspace / 'continue.txt').write_text('continue')
        worker = threading.Thread(target=replace, daemon=True); worker.start()
        try:
            result = self.export(accepted=False)
        finally:
            worker.join(timeout=6)
            self.second.write_bytes(original)
        self.assertFalse(worker.is_alive()); self.assertEqual(failures, [])
        self.assertEqual(result.stdout, b'')
        self.assertIn(b'deployment snapshot plugin changed', result.stderr)
        self.assertEqual((self.workspace / 'order.txt').read_text(), 'onetwo')
        self.assertFalse((self.workspace / 'unverified.txt').exists())
        self.assertEqual(self.state()['counter'], 0); self.assertFalse(self.calls.exists())


if __name__ == '__main__':
    unittest.main()
