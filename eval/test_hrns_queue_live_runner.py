"""Offline controls for the registered queue integration runner."""
import json
from pathlib import Path
import tempfile
import unittest

from run_hrns_queue_live import wait_for_two_finals
from test_native_terminal import Terminal


class RunnerTests(unittest.TestCase):
    def test_one_completed_turn_without_registered_queue_job_stops_early(self):
        with tempfile.TemporaryDirectory(prefix='hrns-queue-runner-',dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([{'role':'assistant','content':'No queue submission.'}]))
            terminal=Terminal(root,fixture)
            try:
                terminal.wait('hrns Full')
                terminal.send('Do not queue a job.\r')
                with self.assertRaisesRegex(RuntimeError,'without the registered queued job'):
                    wait_for_two_finals(terminal,root,Path(tmp)/'queue','registered',8)
                terminal.send('/quit\r')
                self.assertEqual(terminal.finish(),0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
            finally: terminal.close()


if __name__=='__main__': unittest.main()
