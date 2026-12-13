"""Independent PTY gate: newest queued job is selected first in Full's jobs view."""
import json
import os
from pathlib import Path
import tempfile
import unittest

from test_native_terminal import Terminal


class JobsNewestGrade(unittest.TestCase):
    def test_newest_job_is_selected_and_opens_first(self):
        binary = Path(os.environ['HRNS_SELFHOST_BIN']).resolve()
        with tempfile.TemporaryDirectory(prefix='hrns-jobs-newest-', dir='/tmp') as tmp:
            base = Path(tmp)
            root = base / 'workspace'
            root.mkdir()
            fixture = base / 'fixture.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'content': 'unused'}]))
            terminal = Terminal(root, fixture, ('--queue', str(base / 'queue'),
                                                '--no-queue-autostart'),
                                binary=binary, home=base)
            try:
                terminal.wait('hrns Full')
                terminal.send('/queue --id first Inspect first.\r')
                terminal.wait('ジョブ first を投入しました')
                terminal.send('/queue --id second Inspect second.\r')
                terminal.wait('ジョブ second を投入しました')
                mark = len(terminal.data)
                terminal.send('/jobs\r')
                terminal.wait('常時稼働ジョブ', mark)
                terminal.wait('❯ second  ·  queued', mark)
                terminal.send('\r')
                terminal.wait('ジョブ second', mark)
                terminal.send('\x1b\x1b/quit\r')
                self.assertEqual(terminal.finish(), 0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
            finally:
                terminal.close()


if __name__ == '__main__':
    unittest.main()
