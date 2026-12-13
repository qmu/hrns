"""Queued builder dependencies stay bound to submission-time bytes (scripted, no inference)."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_web import BIN, Server, call, finish


class HarnessQueuedBindingsTests(unittest.TestCase):
    def test_web_queued_builder_runs_unchanged_training_input(self):
        with tempfile.TemporaryDirectory(prefix='hrns-builder-bindings-pass-') as directory:
            queue = Path(directory) / 'queue'
            server = Server(directory, [], extra=['--no-queue-autostart', '--web-queue', str(queue)])
            try:
                (server.root / 'case.txt').write_text('training input')
                spec = dict(objective='Generate an emit tool.',rounds=1,output_prefix='training',
                    cases=[dict(objective='Use emit and finish.',
                        inputs=[{'from':'case.txt','to':'case.txt'}],
                        outputs=[dict(path='out.txt',expected='ok')])])
                (server.root / 'builder.json').write_text(json.dumps(spec))
                preview = server.api('/api/harness/preview?path=builder.json')
                server.api('/api/harness/queue',
                    dict(id='bound-builder',path='builder.json',sha256=preview['sha256']))
            finally:
                server.close()
            source = "hrns.tool{name='emit',description='Emit',parameters=hrns.object({},{}),run=function() host.write('out.txt','ok');return 'saved' end}"
            fixture = server.fixture
            fixture.write_text(json.dumps([dict(role='assistant',content='```lua\n'+source+'\n```'),
                call('emit',{}),finish(['out.txt'])]))
            flow = next(Path(directory).rglob('flow.json')).resolve()
            run = subprocess.run([str(BIN), '--daemon', str(queue), '--root', str(server.root),
                '--fixture', str(fixture), '--flow', str(flow), '--daemon-wakes', '1'], capture_output=True,
                timeout=30, env={'PATH':'','HOME':directory})
            self.assertEqual(run.returncode, 0, run.stderr)
            result = json.loads(subprocess.check_output([str(BIN), 'queue', str(queue),
                'result', 'bound-builder'], env={'PATH':'','HOME':directory}))
            self.assertEqual(result['status'], 'returned', result)
            self.assertEqual(result['harness_outcome'], 'finished', result)
            self.assertIs(result['harness_accepted'], True)
            report = json.loads((server.root / result['harness_reports'][0]).read_text())
            self.assertEqual(report['identity']['inputs'][0]['path'], 'case.txt')

    def test_changed_training_revision_and_deployment_sources_fail_before_generation(self):
        for changed in ('case.txt', 'initial.lua', 'feedback.json', 'pipeline.json', 'helper.lua', 'deploy-input.txt'):
            with self.subTest(changed=changed), tempfile.TemporaryDirectory(prefix='hrns-builder-bindings-') as directory:
                queue = Path(directory) / 'queue'
                server = Server(directory, [], extra=['--no-queue-autostart', '--web-queue', str(queue)])
                try:
                    files = {
                        'case.txt': 'training input',
                        'initial.lua': 'return {}\n',
                        'feedback.json': '{"ok":true}',
                        'helper.lua': '-- helper\n',
                        'deploy-input.txt': 'deployment input',
                    }
                    for name, content in files.items():
                        (server.root / name).write_text(content)
                    pipeline = dict(id='deployment', output_prefix='deployments', steps=[
                        dict(id='prepare', objective='Prepare', preset='minimum', plugins=['helper.lua'],
                             inputs=[{'from':'deploy-input.txt','to':'input.txt'}], outputs=['prepared.txt']),
                        dict(id='produce', objective='Use output', preset='minimum',
                             after=['prepare'], outputs=['out.txt'])])
                    (server.root / 'pipeline.json').write_text(json.dumps(pipeline))
                    spec = dict(objective='Generate a tool.', rounds=1, output_prefix='training',
                        revision=dict(source='initial.lua', feedback='feedback.json'),
                        cases=[dict(objective='Create out.txt',
                            inputs=[{'from':'case.txt','to':'case.txt'}],
                            outputs=[dict(path='out.txt',expected='ok')])],
                        deployment=dict(specification='pipeline.json',step='produce'))
                    (server.root / 'builder.json').write_text(json.dumps(spec))
                    preview = server.api('/api/harness/preview?path=builder.json')
                    server.api('/api/harness/queue',
                        dict(id='bound-builder',path='builder.json',sha256=preview['sha256']))
                    queued = server.api('/api/queue/result?id=bound-builder')
                    self.assertEqual(set(queued['harness_start']['bindings']),
                        {'case.txt','initial.lua','feedback.json','pipeline.json','helper.lua','deploy-input.txt'})
                    target = server.root / changed
                    before = target.read_bytes()
                    after = before.replace(b'Prepare', b'Another') if changed == 'pipeline.json' else b'X' + before[1:]
                    self.assertEqual(len(before), len(after))
                    target.write_bytes(after)
                finally:
                    server.close()
                fixture = server.fixture; fixture.write_text('[]')
                flow = next(Path(directory).rglob('flow.json')).resolve()
                run = subprocess.run([str(BIN), '--daemon', str(queue), '--root', str(server.root),
                    '--fixture', str(fixture), '--flow', str(flow), '--daemon-wakes', '1'], capture_output=True,
                    timeout=30, env={'PATH':'','HOME':directory})
                self.assertEqual(run.returncode, 0, run.stderr)
                result = json.loads(subprocess.check_output([str(BIN), 'queue', str(queue),
                    'result', 'bound-builder'], env={'PATH':'','HOME':directory}))
                self.assertEqual(result['status'], 'failed', result)
                self.assertIn('queued harness dependency changed before execution', result['error'])
                self.assertFalse((server.root / 'training').exists())
