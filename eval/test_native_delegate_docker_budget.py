"""Offline checks for the post-attempt Docker child budget guidance."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from run_native_tui_delegate_docker_live_v2 import broker_budget_path


ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get('HRNS_DELEGATE_DOCKER_BIN', ROOT / 'target/debug/hrns'))
IMAGE = os.environ.get('HRNS_DELEGATE_DOCKER_IMAGE')


class DockerBudgetTests(unittest.TestCase):
    def test_future_runner_finds_broker_by_live_tui_pid(self):
        with tempfile.TemporaryDirectory(prefix='hrns-broker-locator-', dir='/tmp') as tmp:
            base = Path(tmp)
            receipt = base / 'hrns-terminal-123-456/broker/budget.json'
            receipt.parent.mkdir(parents=True)
            receipt.write_text('{}')
            terminal = SimpleNamespace(process=SimpleNamespace(pid=42))
            with patch('run_native_tui_delegate_docker_live_v2.subprocess.check_output',
                       return_value='123 42 /usr/local/bin/hrns --root /tmp/workspace\n'):
                self.assertEqual(broker_budget_path(terminal, base), receipt)

    def test_full_binary_advertises_minimum_child_allowance(self):
        if not IMAGE:
            self.skipTest('set HRNS_DELEGATE_DOCKER_IMAGE to an installed pinned image')
        with tempfile.TemporaryDirectory(prefix='hrns-delegate-docker-budget-', dir='/tmp') as tmp:
            base = Path(tmp)
            root = base / 'workspace'; root.mkdir()
            config = base / 'config.json'
            config.write_text(json.dumps({'docker': {'program': '/usr/local/bin/docker',
                'images': [IMAGE]}, 'max_subagents': 2}))
            result = subprocess.run([str(BIN), '--root', str(root), '--preset', 'full',
                '--config', str(config), '--list-tools'], capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            offered = {tool['function']['name']: tool['function'] for tool in json.loads(result.stdout)}
            docker = offered['delegate_docker']
            self.assertEqual(docker['parameters']['properties']['max_total_tokens']['minimum'], 4000)
            self.assertIn('model request after exec to finish', docker['description'])


if __name__ == '__main__':
    unittest.main()
