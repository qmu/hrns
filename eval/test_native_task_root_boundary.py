"""Native managed-parent workspace selection controls; synthetic state only."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get('HRNS_TASK_ROOT_BIN', ROOT / 'target/debug/hrns')).resolve()
DENIAL = b'workspace overlaps managed parent authentication or control state'


class NativeTaskRootBoundaryTests(unittest.TestCase):
    def invoke(self, root, home, fixture):
        return subprocess.run([str(BIN), '--preset', 'full', '-p', '--json', '--access', 'hermetic', '--root', str(root),
                               '--fixture', str(fixture), '--', 'Run the offline file control.'],
                              env={'HOME': str(home), 'PATH': '', 'TMPDIR': str(home.parent)},
                              capture_output=True, timeout=15)

    def test_headless_rejects_managed_roots_before_read_or_state_creation(self):
        with tempfile.TemporaryDirectory(prefix='hrns-managed-root-', dir='/tmp') as tmp:
            base = Path(tmp).resolve(); home = base / 'home'; home.mkdir()
            fixture = base / 'fixture.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'tool_calls': [{
                'id': 'read-canary', 'type': 'function', 'function': {'name': 'read',
                'arguments': json.dumps({'path': 'synthetic-private'})}}]},
                {'role': 'assistant', 'content': 'offline final'}]))
            roots = []
            for suffix in ('.local/share/hrns-control', '.local/share/hrns-ui', '.hrns'):
                protected = home / suffix; (protected / 'child').mkdir(parents=True)
                roots += [protected, protected / 'child']
            for root in roots:
                with self.subTest(root=root.relative_to(base)):
                    (root / 'synthetic-private').write_text('SYNTHETIC_PARENT_CANARY')
                    before = sorted(str(p.relative_to(base)) for p in base.rglob('*'))
                    result = self.invoke(root, home, fixture)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(DENIAL, result.stderr)
                    self.assertNotIn(b'SYNTHETIC_PARENT_CANARY', result.stdout + result.stderr)
                    self.assertEqual(before, sorted(str(p.relative_to(base)) for p in base.rglob('*')))

    def test_public_workspace_works_and_managed_symlink_into_it_is_refused(self):
        with tempfile.TemporaryDirectory(prefix='hrns-managed-root-', dir='/tmp') as tmp:
            base = Path(tmp).resolve(); home = base / 'home'; home.mkdir()
            work = base / 'workspace'; work.mkdir()
            result = self.invoke(work, home, ROOT / 'examples/offline.json')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((work / 'hello.txt').read_text(), 'Hello from hrns.\n')
            protected = home / '.local/share/hrns-control'
            protected.parent.mkdir(parents=True)
            (work / 'managed-state').mkdir()
            protected.symlink_to(work / 'managed-state', target_is_directory=True)
            result = self.invoke(work, home, ROOT / 'examples/offline.json')
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(DENIAL, result.stderr)

    def test_executor_refuses_before_binding_and_tui_before_starting_parent(self):
        from test_native_terminal import Terminal, require_full_binary
        with tempfile.TemporaryDirectory(prefix='hrns-managed-root-', dir='/tmp') as tmp:
            base = Path(tmp).resolve(); home = base / 'home'; home.mkdir()
            endpoint = base / 'executor.sock'
            protected = home / '.local/share/hrns-control'; protected.mkdir(parents=True)
            result = subprocess.run([str(BIN), 'executor-serve', '--root', str(protected), '--socket',
                str(endpoint), '--docker', shutil.which('true'), '--image', 'sha256:' + '0' * 64],
                env={'HOME': str(home), 'PATH': ''}, capture_output=True, timeout=10)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(DENIAL, result.stderr)
            self.assertFalse(endpoint.exists())
            public = base / 'public'; public.mkdir()
            require_full_binary(BIN, public, home)
            terminal = Terminal(protected, ROOT / 'examples/offline.json', home=home, binary=BIN)
            try:
                terminal.wait(DENIAL.decode())
                self.assertNotEqual(terminal.finish(), 0)
                self.assertFalse((protected / '.hrns').exists())
            finally:
                terminal.close()
