"""Frozen actual-PTY grade for opening a saved pipeline report from /job."""
import json
import os
from pathlib import Path
import select
import subprocess
import tempfile
import time
import unittest

from test_native_terminal import Terminal
from test_native_web import call, finish

ROOT = Path(__file__).resolve().parents[1]
_BINARY = None


def candidate_binary():
    global _BINARY
    if _BINARY is None:
        override = os.environ.get('HRNS_SELFHOST_BIN')
        if override:
            _BINARY = Path(override).resolve()
        else:
            subprocess.run(['cargo', 'build', '--features', 'full', '--manifest-path',
                            str(ROOT / 'Cargo.toml')], check=True, timeout=240, cwd=ROOT)
            _BINARY = ROOT / 'target/debug/hrns'
    return _BINARY


def drain(terminal):
    if select.select([terminal.master], [], [], .05)[0]:
        terminal.data += os.read(terminal.master, 65536)


class JobReportNavigationGrade(unittest.TestCase):
    def test_open_pipeline_report_from_job_and_return_to_detail(self):
        with tempfile.TemporaryDirectory(prefix='hrns-report-nav-grade-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            spec = {'id': 'navigation', 'output_prefix': 'runs', 'steps': [{
                'id': 'one', 'objective': 'Create out.txt', 'preset': 'minimum',
                'outputs': ['out.txt']}]}
            (root / 'pipeline.json').write_text(json.dumps(spec))
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([
                call('write', {'path': 'out.txt', 'content': 'navigation done'}),
                finish(['out.txt'])]))
            terminal = Terminal(root, fixture, binary=candidate_binary())
            try:
                terminal.wait('hrns Full')
                terminal.send('/pipeline --id navigation-job pipeline.json\r')
                terminal.wait('パイプライン navigation-job を投入しました', seconds=12)
                record = terminal.default_queue / '.hrns/queue.record'
                deadline = time.monotonic() + 25
                while time.monotonic() < deadline:
                    job = next((item for item in json.loads(record.read_text())['jobs']
                                if item['id'] == 'navigation-job'), None)
                    if job and job['status'] in ('returned', 'failed', 'unknown'):
                        break
                    drain(terminal)
                else:
                    self.fail('queued pipeline did not reach a terminal status')
                self.assertEqual(job['status'], 'returned', job)
                self.assertEqual(job['pipeline_outcome'], 'completed', job)
                self.assertEqual(len(job['pipeline_reports']), 1, job)
                report_path = job['pipeline_reports'][0]
                events = root / '.hrns/main.jsonl'
                before = events.read_bytes() if events.exists() else b''

                detail_start = len(terminal.data)
                terminal.send('/job navigation-job\r')
                terminal.wait('Esc 一覧へ', start=detail_start, seconds=8)
                terminal.wait('/open ' + report_path, start=detail_start, seconds=8)
                open_start = len(terminal.data)
                terminal.send('o')
                terminal.wait('ファイル ' + report_path, start=open_start, seconds=8)
                back_start = len(terminal.data)
                terminal.send('\x1b')
                terminal.wait('ジョブ navigation-job', start=back_start, seconds=8)
                terminal.wait('Esc 一覧へ', start=back_start, seconds=8)
                main_start = len(terminal.data)
                terminal.send('\x1b')
                terminal.wait('MESSAGE', start=main_start, seconds=8)
                terminal.send('/quit\r')
                self.assertEqual(terminal.finish(), 0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
                after = events.read_bytes() if events.exists() else b''
                self.assertEqual(after, before, 'local report navigation made a model turn')
            finally:
                terminal.close()


if __name__ == '__main__':
    unittest.main()
