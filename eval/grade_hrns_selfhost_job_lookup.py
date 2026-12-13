"""Independent actual-PTY check for local Full TUI archived job lookup."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_terminal import Terminal

ROOT = Path(__file__).resolve().parents[1]


def candidate_binary():
    override = os.environ.get('HRNS_SELFHOST_BIN')
    if override:
        return Path(override).resolve()
    subprocess.run(['cargo','build','--features','full','--manifest-path',str(ROOT/'Cargo.toml')],
                   check=True,timeout=240,cwd=ROOT)
    return ROOT/'target/debug/hrns'


class JobLookupGrade(unittest.TestCase):
    def test_archived_result_opens_locally_without_a_model_turn(self):
        with tempfile.TemporaryDirectory(prefix='hrns-job-lookup-grade-',dir='/tmp') as tmp:
            base=Path(tmp);root=base/'workspace';root.mkdir()
            queue=base/'queue'
            terminal=Terminal(root,None,('--queue',str(queue),'--no-queue-autostart'),
                              binary=candidate_binary())
            try:
                terminal.wait('hrns Full')
                marker=len(terminal.data)
                terminal.send('/jobs\r')
                terminal.wait('常時稼働ジョブ',start=marker,seconds=6)
                marker=len(terminal.data)
                terminal.send('\x1b')
                terminal.wait('MESSAGE',start=marker,seconds=6)
                archive=queue/'.hrns'/('archive-'+hashlib.sha256(b'old-task').hexdigest()+'.record')
                archive.write_text(json.dumps({'id':'old-task','status':'returned',
                    'response':'ARCHIVED_RESULT_7'}))
                archive.chmod(0o600)
                marker=len(terminal.data)
                terminal.send('/job old-task\r')
                terminal.wait('ARCHIVED_RESULT_7',start=marker,seconds=6)
                marker=len(terminal.data)
                terminal.send('\x1b')
                terminal.wait('MESSAGE',start=marker,seconds=6)
                marker=len(terminal.data)
                terminal.send('/job missing-task\r')
                terminal.wait('job not found',start=marker,seconds=6)
                terminal.send('\x1b[200~/quit\x1b[201~\r')
                self.assertEqual(terminal.finish(),0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
                journal=root/'.hrns/main.jsonl'
                self.assertFalse(journal.exists(), 'local job lookup must not create a model conversation')
            finally:
                terminal.close()


if __name__=='__main__':
    unittest.main()
