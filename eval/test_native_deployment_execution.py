"""Version3 deployment startup policy; synthetic keys, no transport or inference."""
import hashlib
import http.server
import threading
import json
import subprocess
import unittest
import test_native_runtime_deployment as base


class NativeDeploymentExecutionTests(unittest.TestCase):
    setUp = base.NativeRuntimeDeploymentTests.setUp
    save_registry = base.NativeRuntimeDeploymentTests.save_registry
    write_policy = base.NativeRuntimeDeploymentTests.write_policy
    invoke = base.NativeRuntimeDeploymentTests.invoke
    state = base.NativeRuntimeDeploymentTests.state
    use_v2 = True
    extra_source = ";host.write('execution-config.json',hrns.encode(host.config));hrns.on('catalog',function(r) host.write('registered.json',hrns.encode(hrns.schemas())) end)"

    def prepare_materials(self):
        base.NativeRuntimeDeploymentTests.prepare_materials(self)
        observed = self.workspace / 'execution-config.json'
        config = json.loads(observed.read_text())
        observed.unlink()
        self.capabilities['version'] = 3
        self.capabilities['execution'] = dict(config=config,
            inference=dict(model='', base_url='http://127.0.0.1:8080/v1',
                max_tokens_parameter='max_tokens', model_options={}, elastic=None),
            daemon=dict(max_requests=0, max_tokens=0), parent_artifacts_sha256=None)
        if self._testMethodName == 'test_bound_production_route_reaches_only_the_selected_synthetic_provider':
            seen = []
            class Handler(http.server.BaseHTTPRequestHandler):
                def log_message(self, *args):
                    pass
                def do_POST(self):
                    seen.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                    body = json.dumps(dict(choices=[dict(message=dict(role='assistant', content='Bound route returned.'))],
                                           usage=dict(total_tokens=2))).encode()
                    self.send_response(200)
                    self.send_header('Content-Length', str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
            server = http.server.HTTPServer(('127.0.0.1', 0), Handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            def cleanup():
                server.shutdown(); server.server_close(); thread.join(timeout=2)
                self.assertFalse(thread.is_alive())
            self.addCleanup(cleanup)
            self.seen = seen
            self.route_fields = dict(model='bound-synthetic-model', base_url=f'http://127.0.0.1:{server.server_port}/v1')
            config['elastic']['models'] = ['bound-synthetic-model']
            config['elastic']['default_model'] = 'bound-synthetic-model'
            self.capabilities['execution']['inference'].update(self.route_fields)
        if self._testMethodName == 'test_missing_execution_does_not_fall_back_to_legacy_document':
            self.capabilities.pop('execution')
        path, _ = self.docs['capabilities_sha256']
        data = base.canonical(self.capabilities)
        path.write_bytes(data)
        self.profile['capabilities_sha256'] = hashlib.sha256(data).hexdigest()
        self.docs['capabilities_sha256'] = (path, data)

    def runtime(self, accepted=True, config_fields=None):
        config = self.base / 'runtime.json'
        config.write_text(json.dumps(dict(deployment_client=dict(root=str(self.root_client),
            config=str(self.config)), **(config_fields or {}))))
        command = [str(self.executable), '--root', str(self.workspace), '--preset', 'minimum',
                   '--config', str(config), '--list-tools']
        for path in self.selected:
            command += ['--plugin', str(path)]
        result = subprocess.run(command, capture_output=True, timeout=12,
                                env={'PATH': '', 'HOME': str(self.base)})
        self.assertEqual(result.returncode == 0, accepted, result.stderr)
        self.assertEqual(self.state()['counter'], 0)
        self.assertFalse(self.calls.exists())
        return result

    def assert_preinitializer_refusal(self, fields):
        result = self.runtime(accepted=False, config_fields=fields)
        self.assertIn(b'deployment execution policy differs', result.stderr)
        self.assertFalse((self.workspace / 'order.txt').exists())
        self.assertFalse((self.workspace / '.hrns').exists())

    def test_exact_execution_projection_preserves_registry_and_offline_enrollment(self):
        self.runtime()
        self.assertEqual((self.workspace / 'order.txt').read_text(), 'onetwo')

    def test_route_options_and_elastic_grant_changes_refuse_before_initializer(self):
        for fields in [dict(model='other-model'), dict(base_url='http://127.0.0.1:9999/v1'),
                       dict(max_tokens_parameter='max_completion_tokens'),
                       dict(model_options={'temperature': 0}),
                       dict(elastic={'models': ['other-model']})]:
            with self.subTest(fields=fields):
                self.assert_preinitializer_refusal(fields)

    def test_numeric_limits_refuse_increases_and_decreases(self):
        config = self.capabilities['execution']['config']
        for key in ['max_requests', 'max_total_tokens', 'max_output_tokens', 'max_turns',
                    'max_subagents', 'max_tool_calls', 'command_timeout_secs', 'http_timeout_secs',
                    'lua_instructions', 'lua_memory_bytes', 'file_bytes']:
            for delta in [-1, 1]:
                with self.subTest(key=key, delta=delta):
                    self.assert_preinitializer_refusal({key: config[key] + delta})
        for fields in [dict(daemon_max_requests=5), dict(daemon_max_tokens=5000)]:
            self.assert_preinitializer_refusal(fields)

    def test_missing_execution_does_not_fall_back_to_legacy_document(self):
        # This malformed v3 document is itself enrolled in the pinned profile.
        # Its missing field must not reinterpret it as an older schema.
        self.runtime(accepted=False)
        self.assertFalse((self.workspace / 'order.txt').exists())
        self.assertFalse((self.workspace / '.hrns').exists())

    def test_bound_production_route_reaches_only_the_selected_synthetic_provider(self):
        config = self.base / 'runtime.json'
        config.write_text(json.dumps(dict(deployment_client=dict(root=str(self.root_client),
            config=str(self.config)), **self.route_fields)))
        command = [str(self.executable), '--root', str(self.workspace), '--preset', 'minimum',
                   '--config', str(config), '-p', 'Return once.']
        for path in self.selected:
            command += ['--plugin', str(path)]
        result = subprocess.run(command, capture_output=True, timeout=12,
                                env={'PATH': '', 'HOME': str(self.base)})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b'Bound route returned.', result.stdout)
        self.assertEqual(len(self.seen), 1)
        self.assertEqual(self.seen[0]['model'], 'bound-synthetic-model')
        self.assertEqual(self.seen[0]['max_tokens'], 2048)
        self.assertFalse(self.calls.exists())
        self.assertEqual(self.state()['counter'], 0)

    def test_local_fixture_cannot_manufacture_production_inference(self):
        fixture = self.base / 'model-fixture.json'
        fixture.write_text('[{"role":"assistant","content":"must not consume"}]')
        config = self.base / 'runtime.json'
        config.write_text(json.dumps(dict(deployment_client=dict(root=str(self.root_client), config=str(self.config)))))
        command = [str(self.executable), '--root', str(self.workspace), '--preset', 'minimum',
                   '--config', str(config), '--fixture', str(fixture), '-p', 'Return once.']
        for path in self.selected:
            command += ['--plugin', str(path)]
        for args in [command, command + ['--list-tools']]:
            result = subprocess.run(args, capture_output=True, timeout=12,
                                    env={'PATH': '', 'HOME': str(self.base)})
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b'version3 deployment inference cannot use a local fixture', result.stderr)
            self.assertNotIn(b'must not consume', result.stdout)
        self.assertFalse((self.workspace / 'order.txt').exists())
        self.assertFalse((self.workspace / '.hrns').exists())
        self.assertFalse(self.calls.exists())
        self.assertEqual(self.state()['counter'], 0)


if __name__ == '__main__':
    unittest.main()
