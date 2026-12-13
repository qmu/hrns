"""Provisioned parent grant -> ordinary native Runtime; synthetic credentials/provider."""
import hashlib
import json
import subprocess
import unittest
import test_native_registry_blueprint as blueprint


class NativeGrantAdoptionTests(unittest.TestCase):
    save_registry = blueprint.NativeRegistryBlueprintTests.save_registry
    write_policy = blueprint.NativeRegistryBlueprintTests.write_policy
    invoke = blueprint.NativeRegistryBlueprintTests.invoke
    state = blueprint.NativeRegistryBlueprintTests.state
    extra_source = blueprint.NativeRegistryBlueprintTests.extra_source
    parent_setup = blueprint.NativeRegistryBlueprintTests.parent_setup
    parent_run = blueprint.NativeRegistryBlueprintTests.parent_run
    enrollment_setup = blueprint.NativeRegistryBlueprintTests.enrollment_setup
    authority_setup = blueprint.NativeRegistryBlueprintTests.authority_setup
    messages = blueprint.NativeRegistryBlueprintTests.messages
    authority_results = blueprint.NativeRegistryBlueprintTests.authority_results
    initialize = blueprint.NativeRegistryBlueprintTests.initialize
    write_grant = blueprint.NativeRegistryBlueprintTests.write_grant
    blueprint_setup = blueprint.NativeRegistryBlueprintTests.blueprint_setup

    def setUp(self):
        self.route_fields = {}
        blueprint.NativeRegistryBlueprintTests.setUp(self)

    def prepare_materials(self):
        if self._testMethodName == 'test_adopted_runtime_uses_bound_synthetic_route':
            import http.server
            import threading
            self.seen = []
            seen = self.seen
            class Provider(http.server.BaseHTTPRequestHandler):
                def log_message(self, *args):
                    pass
                def do_POST(self):
                    seen.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                    body = json.dumps(dict(choices=[dict(message=dict(role='assistant', content='Provisioned runtime returned.'))],
                        usage=dict(total_tokens=2))).encode()
                    self.send_response(200); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)
            server = http.server.HTTPServer(('127.0.0.1', 0), Provider)
            worker = threading.Thread(target=server.serve_forever, daemon=True); worker.start()
            def cleanup():
                server.shutdown(); server.server_close(); worker.join(timeout=2); self.assertFalse(worker.is_alive())
            self.addCleanup(cleanup)
            self.route_fields = dict(model='synthetic-provisioned', base_url=f'http://127.0.0.1:{server.server_port}/v1')
            self.route_config = self.base / 'route-config.json'; self.route_config.write_text(json.dumps(self.route_fields))
        blueprint.NativeRegistryBlueprintTests.prepare_materials(self)

    def export(self, extra=(), accepted=True):
        if self.route_fields:
            extra = [*extra, '--config', str(self.route_config)]
        return blueprint.NativeRegistryBlueprintTests.export(self, extra, accepted)

    def adopt(self, accepted=True, run=False):
        path = self.base / 'adopt-runtime.json'
        path.write_text(json.dumps(dict(deployment_client=self.grant, **self.route_fields)))
        command = [str(self.executable), '--root', str(self.workspace), '--preset', 'minimum', '--config', str(path)]
        for plugin in self.selected:
            command += ['--plugin', str(plugin)]
        command += ['-p', 'Return the configured response.'] if run else ['--list-tools']
        calls = self.calls.read_bytes() if self.calls.exists() else None
        result = subprocess.run(command, capture_output=True, timeout=15, env={'PATH':'', 'HOME':str(self.base)})
        self.assertEqual(result.returncode == 0, accepted, result.stderr)
        self.assertEqual(self.calls.read_bytes() if self.calls.exists() else None, calls, 'adoption must never send coordinator transport')
        return result

    def ready(self):
        extra = self.blueprint_setup(); self.initialize(extra)
        self.assertFalse((self.workspace / 'order.txt').exists())

    def immutable_state(self):
        paths = [self.registry, self.marker, self.seal, *self.client_root.joinpath('.hrns').glob('*'), *self.authority_root.joinpath('.hrns').glob('*')]
        return {str(path):(path.read_bytes(), path.stat().st_mtime_ns) for path in paths if path.is_file()}

    def test_ready_parent_grant_adopts_real_plugins_and_preserves_all_private_state(self):
        self.ready()
        response = self.invoke(dict(operation='observe', workspace_id='workspace'), root=self.client_root, config=self.client_config)
        self.assertEqual(response['counter'], 1); self.assertEqual(self.calls.read_bytes(), b'called\n')
        before = self.immutable_state(); self.adopt()
        self.assertEqual((self.workspace / 'order.txt').read_text(), 'onetwo')
        self.assertEqual(before, self.immutable_state())

    def test_runtime_never_initializes_untracked_client_or_authority(self):
        self.blueprint_setup(); self.adopt(accepted=False)
        self.assertFalse(self.marker.exists()); self.assertFalse(self.registry.exists()); self.assertFalse(self.seal.exists())
        self.assertFalse((self.client_root / '.hrns').exists()); self.assertFalse((self.workspace / 'order.txt').exists())

    def test_ready_client_without_authority_is_refused_without_generating_registry(self):
        extra = self.blueprint_setup(); self.messages(['initialize_deployment_client'])
        result = self.parent_run(extra); self.assertEqual(result.returncode, 0, result.stderr)
        self.adopt(accepted=False)
        self.assertFalse(self.registry.exists()); self.assertFalse(self.seal.exists()); self.assertFalse((self.workspace / 'order.txt').exists())

    def test_lost_registry_is_not_restored_by_runtime_startup(self):
        self.ready(); self.registry.unlink(); before = self.immutable_state(); self.adopt(accepted=False)
        self.assertFalse(self.registry.exists()); self.assertEqual(before, self.immutable_state())
        self.assertFalse((self.workspace / 'order.txt').exists())

    def test_lost_authority_counter_is_not_recreated(self):
        self.ready(); counter = self.authority_root / '.hrns/rpc-counter-node-a.json'; counter.unlink()
        before = self.immutable_state(); self.adopt(accepted=False)
        self.assertFalse(counter.exists()); self.assertEqual(before, self.immutable_state())
        self.assertFalse((self.workspace / 'order.txt').exists())

    def test_issued_client_refuses_without_replay_or_counter_reset(self):
        self.ready(); path = self.client_root / '.hrns/coordinator-client.json'
        state = json.loads(path.read_text()); state.update(counter=7, outcome='issued', request_sha256='a'*64)
        path.write_text(json.dumps(state)); before = self.immutable_state(); self.adopt(accepted=False)
        self.assertEqual(before, self.immutable_state()); self.assertFalse((self.workspace / 'order.txt').exists())

    def test_changed_grant_config_and_material_refuse_before_plugin_initializer(self):
        self.ready(); original = self.client_config.read_bytes(); self.client_config.write_bytes(original + b' ')
        result = self.adopt(accepted=False); self.assertIn(b'config digest differs', result.stderr)
        self.client_config.write_bytes(original)
        self.selected[1].write_text("host.write('unverified.txt','changed')")
        self.adopt(accepted=False); self.assertFalse((self.workspace / 'unverified.txt').exists())
        self.assertFalse((self.workspace / 'order.txt').exists())

    def test_running_daemon_refuses_live_deployment_client_change(self):
        import time
        self.ready(); before = self.immutable_state()
        queue = self.base / 'runtime-grant-queue'; config = self.base / 'daemon-config.json'; config.write_text('{}')
        fixture = self.base / 'daemon-fixture.json'; fixture.write_text('[]')
        process = subprocess.Popen([str(self.executable), '--root', str(self.workspace), '--daemon', str(queue),
            '--config', str(config), '--fixture', str(fixture)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env={'PATH':'', 'HOME':str(self.base)})
        record = queue / '.hrns/queue.record'
        try:
            deadline = time.monotonic() + 12
            while True:
                self.assertIsNone(process.poll())
                if record.exists() and json.loads(record.read_text()).get('recovery', {}).get('status') == 'ready':
                    break
                self.assertLess(time.monotonic(), deadline); time.sleep(.02)
            config.write_text(json.dumps(dict(deployment_client=self.grant)))
            spec = self.base / 'adopt-job.json'; spec.write_text(json.dumps(dict(id='adopt-job', prompt='Run selected deployment.')))
            result = subprocess.run([str(self.executable), 'queue', str(queue), 'enqueue', str(spec)],
                capture_output=True, timeout=8, env={'PATH':'', 'HOME':str(self.base)})
            self.assertEqual(result.returncode, 0, result.stderr)
            deadline = time.monotonic() + 12
            while True:
                job = next((job for job in json.loads(record.read_text())['jobs'] if job['id'] == 'adopt-job'), None)
                if job and job['status'] in ['failed', 'returned', 'unknown']:
                    break
                self.assertLess(time.monotonic(), deadline); time.sleep(.02)
            self.assertEqual(job['status'], 'failed', job)
            self.assertIn('deployment client reference changed before dispatch', job.get('error', ''))
            self.assertFalse((self.workspace / '.hrns' / (job['session'] + '.jsonl')).exists())
            self.assertFalse((self.workspace / 'order.txt').exists()); self.assertEqual(before, self.immutable_state())
        finally:
            if process.poll() is None:
                process.terminate()
            try:
                process.communicate(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill(); process.communicate(timeout=3)

    def test_adopted_runtime_uses_bound_synthetic_route(self):
        self.ready(); before = self.immutable_state(); result = self.adopt(run=True)
        self.assertIn(b'Provisioned runtime returned.', result.stdout)
        self.assertEqual(len(self.seen), 1); self.assertEqual(self.seen[0]['model'], 'synthetic-provisioned')
        request = json.dumps(self.seen[0]); self.assertNotIn(str(self.client_config), request)
        self.assertNotIn(str(self.registry), request); self.assertNotIn('"deployment_client":', request)
        self.assertEqual(before, self.immutable_state()); self.assertEqual((self.workspace / 'order.txt').read_text(), 'onetwo')


if __name__ == '__main__':
    unittest.main()
