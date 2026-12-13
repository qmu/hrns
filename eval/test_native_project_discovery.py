"""Full source discovery must survive an early oversized evidence directory."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get('HRNS_DISCOVERY_BIN', ROOT / 'target/debug/hrns'))


class NativeProjectDiscoveryTests(unittest.TestCase):
    def test_source_is_visible_after_root_listing_truncates(self):
        with tempfile.TemporaryDirectory(prefix='hrns-discovery-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'
            root.mkdir()
            evidence = root / 'eval/evidence'
            evidence.mkdir(parents=True)
            for number in range(2100):
                (evidence / f'item-{number:04d}.json').write_text('{}')
            (root / 'src').mkdir()
            (root / 'src/main.rs').write_text('fn main() {}\n')
            (root / 'eval/test_native_terminal.py').write_text('target_source = true\n')
            (root / 'tests').mkdir()
            (root / 'tests/check.rs').write_text('')
            (root / 'README.md').write_text('Test project\n')
            outside = Path(tmp) / 'outside.rs'
            outside.write_text('secret\n')
            (root / 'src/outside.rs').symlink_to(outside)

            def call(name, args):
                return {'role': 'assistant', 'tool_calls': [{
                    'id': name, 'type': 'function',
                    'function': {'name': name, 'arguments': json.dumps(args)}}]}

            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([call('inspect_project', {}),
                                           call('find_paths', {'query': 'main'}),
                                           call('find_paths', {'query': 'test_native_terminal'}),
                                           call('find_paths', {'query': 'outside.rs'}),
                                           call('find_paths', {'query': 'item-'}),
                                           call('search_many', {'queries':[{'path':'eval',
                                               'query':'target_source'}]}),
                                           {'role': 'assistant', 'content': 'done'}]))
            config = Path(tmp) / 'config.json'
            config.write_text(json.dumps({'max_total_tokens': 500000}))
            result = subprocess.run([str(BIN), '--preset', 'full', '--root', str(root),
                                     '--config', str(config), '--fixture', str(fixture),
                                     '--json', '-p', 'Inspect.'],
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            state = json.loads((root / '.hrns/main.json').read_text())
            outputs = [json.loads(message['content']) for message in state['messages']
                       if message['role'] == 'tool']
            self.assertEqual(len(outputs), 6)
            project, found, test_path, symlink, bounded, searched = outputs
            self.assertTrue(project['paths_truncated'])
            self.assertIn('src/main.rs', project['paths'])
            self.assertIn('tests/check.rs', project['paths'])
            self.assertLess(len(project['paths']), 40)
            self.assertIn('src/main.rs', found['paths'])
            self.assertEqual(test_path['paths'], ['eval/test_native_terminal.py'])
            self.assertEqual(symlink['paths'], [])
            self.assertEqual(len(bounded['paths']), 64)
            self.assertTrue(bounded['truncated'])
            self.assertEqual(searched[0]['matches'][0]['path'],'eval/test_native_terminal.py')
            self.assertTrue(searched[0]['truncated'])


if __name__ == '__main__':
    unittest.main()
