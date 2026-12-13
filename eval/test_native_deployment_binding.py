"""Native binding preparation -> existing registry/client/Runtime; synthetic keys only."""
import json
import os
import subprocess
import unittest
import test_native_deployment_publication as publication
import test_native_coordinator_local_binding as local


class NativeDeploymentBindingTests(unittest.TestCase):
    setUp = publication.NativeDeploymentPublicationTests.setUp
    save_registry = publication.NativeDeploymentPublicationTests.save_registry
    write_policy = publication.NativeDeploymentPublicationTests.write_policy
    invoke = publication.NativeDeploymentPublicationTests.invoke
    state = publication.NativeDeploymentPublicationTests.state
    runtime = publication.NativeDeploymentPublicationTests.runtime
    export = publication.NativeDeploymentPublicationTests.export
    extra_source = publication.NativeDeploymentPublicationTests.extra_source

    def prepare_materials(self):
        publication.NativeDeploymentPublicationTests.prepare_materials(self)
        self.spec_path = self.base / 'binding-spec.json'
        self.spec = dict(version=1, workspace_id='workspace', workspace=str(self.workspace),
                         state_root=str(self.root_client), request_limit=self.profile['request_limit'],
                         token_limit=self.profile['token_limit'],
                         materials=self.policy['local_binding']['materials'])
        result = self.prepare_binding()
        self.generated = json.loads(result.stdout)
        self.assertEqual(self.generated['kind'], 'native_deployment_binding_v1')
        self.assertEqual(self.generated['local_binding'], self.policy['local_binding'])
        self.policy['local_binding'] = self.generated['local_binding']
        self.profile = self.policy['local_binding']['profile']
        self.assertFalse((self.root_client / '.hrns').exists())
        self.assertFalse(self.calls.exists()); self.assertFalse((self.workspace / 'order.txt').exists())

    def prepare_binding(self, spec=None, accepted=True, path=None):
        self.spec_path.write_text(json.dumps(self.spec if spec is None else spec)); self.spec_path.chmod(0o600)
        result = subprocess.run([str(self.executable), 'deployment-binding', str(path or self.spec_path)],
                                capture_output=True, timeout=8, env={'PATH': '', 'HOME': str(self.base)})
        self.assertEqual(result.returncode == 0, accepted, result.stderr)
        if not accepted:
            self.assertEqual(result.stdout, b'')
        return result

    def test_generated_binding_registers_initializes_and_adopts_without_manual_hashes(self):
        self.runtime()
        self.assertEqual((self.workspace / 'order.txt').read_text(), 'onetwo')
        self.assertEqual(self.state()['counter'], 0); self.assertFalse(self.calls.exists())

    def test_authority_queue_accepts_generated_profile_and_claim_digest(self):
        local.NativeCoordinatorLocalBindingTests.test_registered_snapshot_claim_and_read_match_checked_local_profile(self)

    def test_preparation_does_not_reset_initialized_client_or_rewrite_materials(self):
        state = self.root_client / '.hrns'
        paths = [*state.iterdir(), *self.output.iterdir(), *self.manifests.values()]
        before = {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in paths}
        self.assertEqual(json.loads(self.prepare_binding().stdout), self.generated)
        self.assertEqual(before, {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in paths})
        self.assertFalse(self.calls.exists()); self.assertFalse((self.workspace / 'order.txt').exists())

    def test_changed_package_bytes_refuse_instead_of_pinning_a_false_manifest(self):
        for kind in ['runtime_source_sha256', 'plugins_sha256']:
            path = self.members[kind][0]; original = path.read_bytes()
            path.write_bytes(b'changed')
            self.prepare_binding(accepted=False)
            path.write_bytes(original)
        self.assertEqual(self.state()['counter'], 0); self.assertFalse(self.calls.exists())

    def test_unsafe_or_noncanonical_documents_refuse(self):
        artifact = self.output / 'actions.json'; original = artifact.read_bytes()
        for invalid in [b'{"actions":[],"actions":[]}', original + b'\n']:
            artifact.write_bytes(invalid); self.prepare_binding(accepted=False)
        artifact.write_bytes(original); artifact.chmod(0o644); self.prepare_binding(accepted=False)
        artifact.chmod(0o600); artifact.unlink(); artifact.symlink_to(self.output / 'capabilities.json')
        self.prepare_binding(accepted=False)
        self.assertEqual(self.state()['counter'], 0); self.assertFalse(self.calls.exists())

    def test_invalid_policy_and_workspace_placement_refuse_without_state_changes(self):
        saved = self.state()
        for fields in [dict(request_limit=0), dict(token_limit=0), dict(token_limit=10**12+1),
                       dict(request_limit=1.5), dict(extra='unknown'), dict(workspace_id='bad/id'),
                       dict(state_root=str(self.workspace)), dict(workspace=str(self.base))]:
            self.prepare_binding(dict(self.spec, **fields), accepted=False)
        alias = self.base / 'workspace-alias'; alias.symlink_to(self.workspace)
        self.prepare_binding(dict(self.spec, workspace=str(alias)), accepted=False)
        self.assertEqual(self.state(), saved); self.assertFalse(self.calls.exists())
        self.assertFalse((self.workspace / '.hrns').exists())

    def test_specification_must_be_private_regular_and_outside_mutable_roots(self):
        for root in [self.workspace, self.root_client]:
            path = root / 'binding-spec.json'; path.write_text(json.dumps(self.spec)); path.chmod(0o600)
            self.prepare_binding(path=path, accepted=False)
        self.spec_path.write_text(json.dumps(self.spec)); self.spec_path.chmod(0o644)
        result = subprocess.run([str(self.executable), 'deployment-binding', str(self.spec_path)],
                                capture_output=True, timeout=8)
        self.assertNotEqual(result.returncode, 0); self.assertEqual(result.stdout, b'')
        self.spec_path.unlink(); os.mkfifo(self.spec_path, mode=0o600)
        result = subprocess.run([str(self.executable), 'deployment-binding', str(self.spec_path)],
                                capture_output=True, timeout=8)
        self.assertNotEqual(result.returncode, 0); self.assertEqual(result.stdout, b'')
        self.assertEqual(self.state()['counter'], 0); self.assertFalse(self.calls.exists())

    def test_new_policy_binding_does_not_reinitialize_existing_client(self):
        changed = dict(self.spec, request_limit=self.spec['request_limit']-1)
        generated = json.loads(self.prepare_binding(changed).stdout)
        self.policy['local_binding'] = generated['local_binding']; self.write_policy()
        before = self.state()
        self.invoke(initialize=True, accepted=False)
        self.assertEqual(self.state(), before)
        self.runtime(accepted=False)
        self.assertFalse((self.workspace / 'order.txt').exists())


if __name__ == '__main__':
    unittest.main()
