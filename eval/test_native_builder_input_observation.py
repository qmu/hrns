"""Declared input observation reaches the builder before generation, without inference."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_web import call, finish

ROOT = Path(__file__).resolve().parents[1]
IMAGE = os.environ.get('HRNS_NATIVE_TOOLS_IMAGE')
BIN = Path(os.environ.get('HRNS_NATIVE_TOOLS_BIN', ROOT / 'target/release/hrns'))


@unittest.skipUnless(IMAGE, 'set HRNS_NATIVE_TOOLS_IMAGE to the installed immutable image ID')
class NativeBuilderInputObservationTests(unittest.TestCase):
    def test_declared_pdf_text_is_recorded_before_candidate_generation(self):
        with tempfile.TemporaryDirectory(prefix='hrns-builder-observe-', dir='/tmp') as temporary:
            base = Path(temporary)
            root = base / 'workspace'
            root.mkdir()
            source = ROOT / 'eval/mockworld/pdfs/INV-20260006.pdf'
            (root / 'sample.pdf').write_bytes(source.read_bytes())
            spec = dict(objective='Generate one produce tool.', rounds=1, output_prefix='training',
                preset='minimum', child_max_requests=2, image=IMAGE,
                input_observations=[dict(**{'from': 'sample.pdf', 'to': 'pdfs/sample.pdf'},
                    argv=['pdftotext', '-layout', 'pdfs/sample.pdf', '-'], seconds=20)],
                cases=[dict(objective='Call produce and finish.', inputs=[
                    {'from': 'sample.pdf', 'to': 'pdfs/sample.pdf'}],
                    outputs=[dict(path='out.txt', expected='ok')])])
            (root / 'spec.json').write_text(json.dumps(spec))
            (base / 'config.json').write_text(json.dumps(dict(
                docker=dict(program='/usr/local/bin/docker', images=[IMAGE]),
                max_requests=6, max_subagents=2, command_timeout_secs=30)))
            plugin = "hrns.tool{name='produce',description='Produce',parameters=hrns.object({},{}),run=function() host.write('out.txt','ok');return 'saved' end}"
            (base / 'fixture.json').write_text(json.dumps([
                call('build_harness', {'specification': 'spec.json'}),
                dict(role='assistant', content='```lua\n' + plugin + '\n```'),
                call('produce', {}), finish(), dict(role='assistant', content='Builder returned.')]))
            result = subprocess.run([str(BIN), '--root', str(root), '--preset', 'full',
                '--config', str(base / 'config.json'), '--fixture', str(base / 'fixture.json'),
                '--json', '-p', 'Build spec.json once.'], env={'PATH': '', 'HOME': str(base)},
                capture_output=True, timeout=90)
            self.assertEqual(result.returncode, 0, result.stderr.decode()[-1500:])
            report = json.loads((root / 'training/main-1/report.json').read_text())
            self.assertTrue(report['accepted'], report)
            self.assertEqual(len(report['input_observations']), 1)
            observation = report['input_observations'][0]
            self.assertEqual(observation['input_sha256'], hashlib.sha256(source.read_bytes()).hexdigest())
            self.assertEqual(observation['stdout_sha256'], hashlib.sha256(observation['stdout'].encode()).hexdigest())
            self.assertIn('Date 2026-10-12', observation['stdout'])
            self.assertNotIn('expected', json.dumps(observation))

    def test_undeclared_input_is_rejected_before_generation(self):
        with tempfile.TemporaryDirectory(prefix='hrns-builder-observe-bad-', dir='/tmp') as temporary:
            base = Path(temporary)
            root = base / 'workspace'
            root.mkdir()
            (root / 'sample.txt').write_text('sample')
            spec = dict(objective='Generate tool.', rounds=1, output_prefix='training', image=IMAGE,
                input_observations=[dict(**{'from': 'sample.txt', 'to': 'sample.txt'},
                    argv=['busybox', 'cat', 'sample.txt'])],
                cases=[dict(objective='Run tool.', inputs=[], outputs=[dict(path='out.txt', expected='ok')])])
            (root / 'spec.json').write_text(json.dumps(spec))
            (base / 'config.json').write_text(json.dumps(dict(
                docker=dict(program='/usr/local/bin/docker', images=[IMAGE]))))
            (base / 'fixture.json').write_text(json.dumps([call('build_harness', {'specification': 'spec.json'})]))
            result = subprocess.run([str(BIN), '--root', str(root), '--preset', 'full',
                '--config', str(base / 'config.json'), '--fixture', str(base / 'fixture.json'),
                '--json', '-p', 'Build spec.json once.'], env={'PATH': '', 'HOME': str(base)},
                capture_output=True, timeout=30)
            self.assertIn(b'input observation must select a declared training input', result.stdout + result.stderr)
            self.assertFalse((root / 'training').exists())


if __name__ == '__main__':
    unittest.main()
