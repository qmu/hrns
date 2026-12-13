"""Independent actual-PTY check for Full TUI local workspace search."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_terminal import Terminal

ROOT = Path(__file__).resolve().parents[1]


def candidate_binary():
    subprocess.run(['cargo', 'build', '--features', 'full', '--manifest-path',
                    str(ROOT / 'Cargo.toml')], check=True, timeout=240, cwd=ROOT)
    return ROOT / 'target/debug/hrns'


class WorkspaceFindGrade(unittest.TestCase):
    def test_find_navigates_source_locally(self):
        with tempfile.TemporaryDirectory(prefix='hrns-workspace-find-grade-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'
            root.mkdir()
            (root / 'alpha.rs').write_text('fn start() {}\nlet target = "FIND_MARKER_47";\n')
            (root / 'beta.rs').write_text('const OTHER: &str = "FIND_MARKER_47";\n')
            terminal = Terminal(root, None, binary=candidate_binary())
            try:
                terminal.wait('hrns Full')
                marker = len(terminal.data)
                terminal.send('/find FIND_MARKER_47\r')
                terminal.wait('alpha.rs:2', start=marker, seconds=8)
                terminal.wait('beta.rs:1', start=marker, seconds=8)
                marker = len(terminal.data)
                terminal.send('\r')
                terminal.wait('ファイル alpha.rs', start=marker, seconds=8)
                terminal.wait('FIND_MARKER_47', start=marker, seconds=8)
                marker = len(terminal.data)
                terminal.send('\x1b')
                terminal.wait('MESSAGE', start=marker, seconds=8)
                marker = len(terminal.data)
                terminal.send('/find MISSING_MARKER_83\r')
                terminal.wait('一致なし', start=marker, seconds=8)
                terminal.send('\x1b[200~/quit\x1b[201~\r')
                self.assertEqual(terminal.finish(), 0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
                self.assertFalse((root / '.hrns/main.jsonl').exists(),
                                 'local source search must not create a model conversation')
            finally:
                terminal.close()


if __name__ == '__main__':
    unittest.main()
