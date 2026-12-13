"""Full parent observes private publications by alias through model/TUI/queue paths."""
import json
import shutil
from pathlib import Path
import subprocess
import unittest
import test_native_deployment_publication as publication
from test_native_terminal import Terminal
from test_native_web import call


class NativeParentDeploymentTests(unittest.TestCase):
    setUp = publication.NativeDeploymentPublicationTests.setUp
    save_registry = publication.NativeDeploymentPublicationTests.save_registry
    write_policy = publication.NativeDeploymentPublicationTests.write_policy
    invoke = publication.NativeDeploymentPublicationTests.invoke
    state = publication.NativeDeploymentPublicationTests.state
    runtime = publication.NativeDeploymentPublicationTests.runtime
    export = publication.NativeDeploymentPublicationTests.export
    extra_source = publication.NativeDeploymentPublicationTests.extra_source
    prepare_materials = publication.NativeDeploymentPublicationTests.prepare_materials

    def parent_setup(self, alias='worker', discover=False):
        self.discover = discover
        self.parent_config = self.base / 'parent-config.json'
        self.parent_config.write_text(json.dumps(dict(parent_deployments={alias: str(self.output)})))
        self.fixture = self.base / 'parent-fixture.json'
        messages = [call('deployment_status', {'deployment': alias}),
            {'role': 'assistant', 'content': 'Publication observation saved.'}]
        if discover:
            messages.insert(0, call('tool_discover', {'query': 'deployment'}))
        self.fixture.write_text(json.dumps(messages))
        self.probe = self.base / 'parent-probe.lua'
        self.probe.write_text("assert(host.config.parent_deployments==nil);assert(hrns.config.parent_deployments==nil);host.write('parent-public-config.json',hrns.encode(host.config))")
        return ['--config', str(self.parent_config), '--plugin', str(self.probe)]

    def parent_run(self, extra=()):
        return subprocess.run([str(self.executable), '--root', str(self.workspace), '--preset', 'full',
            '--fixture', str(self.fixture), *extra, '-p', 'Observe the configured material publication.'],
            capture_output=True, timeout=20, env={'PATH': '', 'HOME': str(self.base)})

    def observation(self, session='main', outcome='applied'):
        rows = [json.loads(line) for line in (self.workspace / '.hrns' / (session + '.jsonl')).read_text().splitlines()]
        if self.discover:
            discovered = json.loads(next(row['result'] for row in rows
                if row.get('type') == 'tool_end' and row.get('name') == 'tool_discover'))
            self.assertIn('deployment_status', discovered['enabled'])
        tool = next(row for row in rows if row.get('type') == 'tool_end' and row.get('name') == 'deployment_status')
        self.assertFalse(tool['is_error'], tool)
        result = json.loads(tool['result'])
        self.assertEqual(result, dict(kind='native_parent_deployment_status_v1', version=1,
            deployment='worker', scope='material_publication', outcome=outcome, automatic_replay=False))
        self.assertNotIn(str(self.generations), tool['result'])
        config = (self.workspace / 'parent-public-config.json').read_text()
        self.assertNotIn('parent_deployments', config); self.assertNotIn(str(self.generations), config)
        self.assertFalse(self.calls.exists()); self.assertEqual(self.state()['counter'], 0)
        self.assertFalse((self.workspace / 'order.txt').exists())
        return result

    def test_headless_parent_discovers_and_records_status_without_exposing_private_paths(self):
        extra = self.parent_setup()
        before = {p: p.read_bytes() for p in self.output.iterdir()}
        result = self.parent_run(extra)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.observation()
        self.assertEqual(before, {p: p.read_bytes() for p in self.output.iterdir()})

    def test_ordinary_tui_worker_retains_parent_grant_but_hides_it_from_lua(self):
        extra = self.parent_setup(discover=True)
        terminal = Terminal(self.workspace, self.fixture, extra, binary=self.executable)
        try:
            terminal.wait('| C:', seconds=15)
            terminal.send('Observe configured deployment.\r')
            terminal.wait('Publication observation saved.', seconds=20)
            terminal.wait('終了 0', seconds=15)
            self.observation()
            terminal.send('/quit\r'); self.assertEqual(terminal.finish(), 0)
            self.assertTrue(json.loads(terminal.restored.read_text()))
        finally:
            terminal.close()

    def test_queue_parent_rechecks_current_material_after_restart_without_republication(self):
        extra = self.parent_setup(); queue = self.base / 'status-queue'
        publication_before = (self.output / 'publication.json').read_bytes()
        intent = self.generations / '.hrns-publication-generation1.json'; intent_before = intent.read_bytes()
        for name, outcome in [('observe-one', 'applied'), ('observe-two', 'conflict')]:
            if outcome == 'conflict':
                (self.output / 'actions.json').write_bytes(b'{}')
            spec = self.base / (name + '.json'); spec.write_text(json.dumps(dict(id=name, prompt='Observe publication.')))
            submitted = subprocess.run([str(self.executable), 'queue', str(queue), 'enqueue', str(spec)],
                capture_output=True, timeout=8, env={'PATH': '', 'HOME': str(self.base)})
            self.assertEqual(submitted.returncode, 0, submitted.stderr)
            result = subprocess.run([str(self.executable), '--root', str(self.workspace), '--daemon', str(queue),
                '--daemon-wakes', '1', '--fixture', str(self.fixture), *extra],
                capture_output=True, timeout=25, env={'PATH': '', 'HOME': str(self.base)})
            self.assertEqual(result.returncode, 0, result.stderr)
            state = json.loads((queue / '.hrns/queue.record').read_text())
            job = next(job for job in state['jobs'] if job['id'] == name)
            self.assertEqual(job['status'], 'returned', job)
            self.observation(job['session'], outcome)
        self.assertEqual((self.output / 'publication.json').read_bytes(), publication_before)
        self.assertEqual(intent.read_bytes(), intent_before)
        self.assertEqual(list(self.generations.glob('.hrns-enroll-*')), [])

    def test_private_observation_grant_is_bound_by_actual_v3_runtime_adoption(self):
        self.parent_setup()
        generation = self.generations / 'grant-bound'
        receipt = json.loads(self.export(['--config', str(self.parent_config),
            '--deployment-output', str(generation)]).stdout)
        declared = json.loads((generation / 'capabilities.json').read_text())['execution']
        self.assertIn('parent_deployments_sha256', declared)
        for kind, material in receipt['materials'].items():
            self.policy['local_binding']['materials'][kind] = material
            self.profile[kind] = receipt['digests'][kind]
        self.root_client = self.base / 'grant-client'; self.root_client.mkdir()
        self.write_policy(); self.invoke(initialize=True)
        shutil.rmtree(self.workspace / '.hrns'); (self.workspace / 'order.txt').unlink()
        grant = {'worker': str(self.output)}
        self.runtime(config_fields=dict(parent_deployments=grant))
        self.assertEqual((self.workspace / 'order.txt').read_text(), 'onetwo')
        shutil.rmtree(self.workspace / '.hrns'); (self.workspace / 'order.txt').unlink()
        changed = {'worker': str(self.generations / 'other')}
        result = self.runtime(accepted=False, config_fields=dict(parent_deployments=changed))
        self.assertIn(b'deployment execution policy differs', result.stderr)
        self.assertFalse((self.workspace / 'order.txt').exists())
        self.assertFalse((self.workspace / '.hrns').exists())

    def test_no_grant_has_no_status_tool_and_invalid_grant_refuses_before_initializer(self):
        extra = self.parent_setup()
        for grant in [{}, {'worker': str(self.workspace / 'generation')}, {'../bad': str(self.output)}]:
            self.parent_config.write_text(json.dumps(dict(parent_deployments=grant)))
            result = self.parent_run(extra)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((self.workspace / 'parent-public-config.json').exists())
        self.parent_config.write_text('{}')
        result = subprocess.run([str(self.executable), '--root', str(self.workspace), '--preset', 'full',
            '--list-tools', '--config', str(self.parent_config)], capture_output=True, timeout=12,
            env={'PATH': '', 'HOME': str(self.base)})
        self.assertEqual(result.returncode, 0, result.stderr)
        names = [row['function']['name'] for row in json.loads(result.stdout)]
        self.assertNotIn('deployment_status', names)

    def test_parent_directory_replacement_after_startup_refuses_without_private_error_paths(self):
        extra = self.parent_setup()
        marker = self.base / 'parent-swap.lua'
        # The test driver, not Lua, changes the parent directory while initialization waits.
        marker.write_text("host.write('parent-entered.txt','ready');while not pcall(host.read,'parent-continue.txt') do end")
        import threading
        import time
        failures = []
        def replace():
            try:
                deadline = time.monotonic() + 5
                while not (self.workspace / 'parent-entered.txt').exists():
                    if time.monotonic() > deadline:
                        raise AssertionError('parent initializer not entered')
                    time.sleep(.001)
                self.generations.rename(self.base / 'old-generations'); self.generations.mkdir(mode=0o700)
            except Exception as error:
                failures.append(repr(error))
            finally:
                (self.workspace / 'parent-continue.txt').write_text('continue')
        worker = threading.Thread(target=replace, daemon=True); worker.start()
        try:
            result = self.parent_run([*extra, '--plugin', str(marker)])
        finally:
            worker.join(timeout=6)
        self.assertFalse(worker.is_alive()); self.assertEqual(failures, [])
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = [json.loads(line) for line in (self.workspace / '.hrns/main.jsonl').read_text().splitlines()]
        tool = next(row for row in rows if row.get('type') == 'tool_end' and row.get('name') == 'deployment_status')
        self.assertTrue(tool['is_error']); self.assertIn('deployment status unavailable', tool['result'])
        self.assertNotIn(str(self.generations), tool['result'])
        self.assertEqual(list(self.generations.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
