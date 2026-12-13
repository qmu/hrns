"""Offline Full parent -> scoped Docker child through the ordinary Lua tool."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_ssh import call, finish
from test_native_terminal import Terminal


ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get('HRNS_DELEGATE_DOCKER_BIN', ROOT / 'target/debug/hrns'))
IMAGE = os.environ.get('HRNS_DELEGATE_DOCKER_IMAGE')
DOCKER = os.environ.get('HRNS_NATIVE_DOCKER_PROGRAM', '/usr/local/bin/docker')


class NativeDelegateDockerTests(unittest.TestCase):
    def test_parent_budget_preflight_rejects_docker_child_before_execution(self):
        if not IMAGE:
            self.skipTest('set HRNS_DELEGATE_DOCKER_IMAGE to an installed pinned image')
        with tempfile.TemporaryDirectory(prefix='hrns-delegate-docker-budget-',dir='/tmp') as tmp:
            base=Path(tmp)
            root=base/'workspace';root.mkdir()
            config=base/'config.json'
            config.write_text(json.dumps({'docker':{'program':DOCKER,'images':[IMAGE]},
                'max_subagents':2,'max_requests':2,'max_total_tokens':12000}))
            fixture=base/'fixture.json'
            fixture.write_text(json.dumps([
                call('delegate_docker',{'objective':'Write out.txt with a Docker command.',
                    'image':IMAGE,'inputs':[],
                    'outputs':[{'from':'out.txt','to':'published.txt'}]}),
                {'role':'assistant','content':'Child was not started.'}]))
            result=subprocess.run([str(BIN),'--root',str(root),'--preset','full',
                '--config',str(config),'--fixture',str(fixture),'-p','Try the child.'],
                capture_output=True,timeout=120)
            self.assertEqual(result.returncode,0,result.stderr.decode())
            events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
            ended=[row for row in events if row.get('type')=='tool_end'
                and row.get('name')=='delegate_docker']
            self.assertEqual(len(ended),1)
            self.assertTrue(ended[0]['is_error'])
            self.assertIn('two remaining model requests',ended[0]['result'])
            self.assertFalse((root/'published.txt').exists())

    def test_full_tui_exposes_and_uses_scoped_docker_child(self):
        if not IMAGE:
            self.skipTest('set HRNS_DELEGATE_DOCKER_IMAGE to an installed pinned image')
        with tempfile.TemporaryDirectory(prefix='hrns-tui-delegate-docker-', dir='/tmp') as tmp:
            base = Path(tmp)
            root = base / 'workspace'; root.mkdir()
            (root / 'seed.txt').write_text('tui\n')
            config = base / 'config.json'
            config.write_text(json.dumps({'docker': {'program': DOCKER, 'images': [IMAGE]},
                'max_subagents': 2, 'max_requests': 5, 'max_total_tokens': 12000}))
            fixture = base / 'fixture.json'
            fixture.write_text(json.dumps([
                call('delegate_docker', {'objective': 'Copy input.txt to out.txt.',
                    'image': IMAGE, 'inputs': [{'from': 'seed.txt', 'to': 'input.txt'}],
                    'outputs': [{'from': 'out.txt', 'to': 'published.txt'}]}),
                call('exec', {'argv': ['/bin/sh', '-c', 'cat input.txt > out.txt']}),
                finish([]), {'role': 'assistant', 'content': 'TUI_DOCKER_DONE'}]))
            terminal = Terminal(root, fixture, ('--config', str(config)), binary=BIN, home=base)
            try:
                terminal.wait('| C:')
                terminal.wait('child commands via Docker')
                mark = len(terminal.data)
                terminal.send('/status\r')
                terminal.wait('子ワーカー exec 有効（宣言ファイル + Docker）', start=mark)
                terminal.send('Run the scoped child.\r')
                terminal.wait('TUI_DOCKER_DONE', seconds=20)
                terminal.wait('終了 0', seconds=10)
                self.assertEqual((root / 'published.txt').read_text(), 'tui\n')
                terminal.send('/quit\r')
                self.assertEqual(terminal.finish(), 0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
            finally:
                terminal.close()

    def test_parent_publishes_only_declared_completed_child_output(self):
        if not IMAGE:
            self.skipTest('set HRNS_DELEGATE_DOCKER_IMAGE to an installed pinned image')
        with tempfile.TemporaryDirectory(prefix='hrns-delegate-docker-', dir='/tmp') as tmp:
            base = Path(tmp)
            root = base / 'workspace'; root.mkdir()
            (root / 'seed.txt').write_text('seed\n')
            config = base / 'config.json'
            config.write_text(json.dumps({'docker': {'program': DOCKER, 'images': [IMAGE]},
                'max_subagents': 2, 'max_requests': 5, 'max_total_tokens': 12000}))
            fixture = base / 'fixture.json'
            fixture.write_text(json.dumps([
                call('delegate_docker', {'objective': 'Copy the declared input to out.txt.',
                    'image': IMAGE, 'inputs': [{'from': 'seed.txt', 'to': 'input.txt'}],
                    'outputs': [{'from': 'out.txt', 'to': 'published.txt'}]}),
                call('exec', {'argv': ['/bin/sh', '-c', 'cat input.txt > out.txt']}),
                finish([]), {'role': 'assistant', 'content': 'Scoped child returned; inspect artifacts.'}]))
            result = subprocess.run([str(BIN), '--root', str(root), '--preset', 'full',
                '--config', str(config), '--fixture', str(fixture), '-p', 'Use a scoped Docker child.'],
                capture_output=True, timeout=120)
            journal = root / '.hrns/main.jsonl'
            evidence = journal.read_text()[-8000:] if journal.exists() else ''
            self.assertEqual(result.returncode, 0,
                result.stderr.decode() + result.stdout.decode() + evidence)
            self.assertEqual((root / 'published.txt').read_text(), 'seed\n')
            self.assertFalse((root / 'out.txt').exists())
            self.assertFalse((root / 'input.txt').exists())
            events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
            delegated = [event for event in events if event.get('type') == 'tool_end'
                and event.get('name') == 'delegate_docker']
            self.assertEqual(len(delegated), 1)
            self.assertFalse(delegated[0].get('is_error'), delegated[0])
            self.assertIn('published.txt', json.dumps(delegated[0]))

    def test_partial_child_does_not_publish_declared_output(self):
        if not IMAGE:
            self.skipTest('set HRNS_DELEGATE_DOCKER_IMAGE to an installed pinned image')
        with tempfile.TemporaryDirectory(prefix='hrns-delegate-docker-partial-', dir='/tmp') as tmp:
            base = Path(tmp)
            root = base / 'workspace'; root.mkdir()
            config = base / 'config.json'
            config.write_text(json.dumps({'docker': {'program': DOCKER, 'images': [IMAGE]},
                'max_subagents': 2, 'max_requests': 5, 'max_total_tokens': 12000}))
            fixture = base / 'fixture.json'
            fixture.write_text(json.dumps([
                call('delegate_docker', {'objective': 'Write out.txt, then stop partially.',
                    'image': IMAGE, 'inputs': [],
                    'outputs': [{'from': 'out.txt', 'to': 'published.txt'}]}),
                call('write', {'path': 'out.txt', 'content': 'unfinished\n'}),
                call('finish', {'status': 'partial', 'reason_code': 'offline',
                    'summary': 'Unfinished.', 'handoff': 'Check before retrying.',
                    'changed_paths': ['out.txt']}),
                {'role': 'assistant', 'content': 'Partial child; no published output.'}]))
            result = subprocess.run([str(BIN), '--root', str(root), '--preset', 'full',
                '--config', str(config), '--fixture', str(fixture), '-p', 'Use a scoped Docker child.'],
                capture_output=True, timeout=120)
            self.assertEqual(result.returncode, 0, result.stderr.decode() + result.stdout.decode())
            self.assertFalse((root / 'published.txt').exists())
            events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
            delegated = [json.loads(event['result']) for event in events
                if event.get('type') == 'tool_end' and event.get('name') == 'delegate_docker']
            self.assertEqual(len(delegated), 1)
            self.assertEqual(delegated[0]['result']['status'], 'partial')
            self.assertFalse(delegated[0]['artifacts_complete'])


if __name__ == '__main__':
    unittest.main()
