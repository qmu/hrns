"""Independent PTY grade: first-turn queue use without an idle parent for plain chat."""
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


def processes(queue):
    output = subprocess.check_output(['ps', '-axo', 'pid=,ppid=,command='], text=True, timeout=3)
    matches = []
    for line in output.splitlines():
        fields = line.strip().split(None, 2)
        if len(fields) == 3 and fields[0].isdigit() and fields[1].isdigit():
            if f'--daemon {queue}' in fields[2] and 'hrns' in fields[2]:
                matches.append((int(fields[0]), int(fields[1])))
    return matches


def drain(terminal, seconds=.05):
    if select.select([terminal.master], [], [], seconds)[0]:
        terminal.data += os.read(terminal.master, 65536)


class LazyQueueStartGrade(unittest.TestCase):
    def test_plain_first_turn_leaves_default_parent_stopped(self):
        with tempfile.TemporaryDirectory(prefix='hrns-lazy-plain-grade-', dir='/tmp') as tmp:
            base = Path(tmp)
            root = base / 'workspace'; root.mkdir()
            fixture = base / 'fixture.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'content': 'PLAIN_CHAT_DONE_57'}]))
            terminal = Terminal(root, fixture, binary=candidate_binary())
            try:
                terminal.wait('hrns Full')
                queue = terminal.default_queue
                self.assertEqual(processes(queue), [], 'idle TUI started the queue parent')
                terminal.send('Say the completion marker without tools.\r')
                terminal.wait('PLAIN_CHAT_DONE_57', seconds=12)
                terminal.wait('終了 0', seconds=12)
                self.assertEqual(processes(queue), [], 'plain chat started an unused queue parent')
                terminal.send('/quit\r'); self.assertEqual(terminal.finish(), 0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
            finally: terminal.close()

    def test_first_turn_queue_tool_starts_parent_from_tui(self):
        with tempfile.TemporaryDirectory(prefix='hrns-lazy-tool-grade-', dir='/tmp') as tmp:
            base = Path(tmp)
            root = base / 'workspace'; root.mkdir()
            spec = {'id': 'grade', 'output_prefix': 'runs', 'steps': [{
                'id': 'one', 'objective': 'Create out.txt', 'preset': 'minimum',
                'outputs': ['out.txt']}]}
            (root / 'pipeline.json').write_text(json.dumps(spec))
            fixture = base / 'fixture.json'
            fixture.write_text(json.dumps([
                call('queue_pipeline', {'specification': 'pipeline.json', 'id': 'grade-job'}),
                call('exec', {'argv': ['/bin/sleep', '3']}),
                {'role': 'assistant', 'content': 'QUEUED_FROM_FIRST_TURN_58'}]))
            terminal = Terminal(root, fixture, binary=candidate_binary())
            try:
                terminal.wait('hrns Full')
                queue = terminal.default_queue
                self.assertEqual(processes(queue), [], 'idle TUI started the queue parent')
                terminal.send('Queue the saved pipeline.\r')
                record = queue / '.hrns/queue.record'
                deadline = time.monotonic() + 15
                while time.monotonic() < deadline:
                    jobs = [job for job in json.loads(record.read_text())['jobs']
                            if job['id'] == 'grade-job']
                    if jobs: break
                    drain(terminal)
                else: self.fail('first-turn queue tool did not submit a job')
                self.assertEqual(jobs[0]['status'], 'queued', jobs[0])
                owners = processes(queue)
                self.assertEqual(len(owners), 1, owners)
                tui = [int(line.strip().split(None, 2)[0]) for line in subprocess.check_output(
                    ['ps', '-axo', 'pid=,ppid=,command='], text=True).splitlines()
                    if len(line.strip().split(None, 2)) == 3
                    and line.strip().split(None, 2)[1] == str(terminal.process.pid)
                    and 'hrns' in line]
                self.assertEqual(len(tui), 1, tui)
                self.assertEqual(owners[0][1], tui[0], 'daemon must be started by the TUI parent')
                fixture.write_text(json.dumps([
                    call('write', {'path': 'out.txt', 'content': 'LAZY_CHILD_OUTPUT_59'}),
                    finish(['out.txt'])]))
                terminal.wait('QUEUED_FROM_FIRST_TURN_58', seconds=12)
                deadline = time.monotonic() + 20
                while time.monotonic() < deadline:
                    job = next(job for job in json.loads(record.read_text())['jobs']
                               if job['id'] == 'grade-job')
                    if job['status'] in ('returned', 'failed', 'unknown'): break
                    drain(terminal)
                else: self.fail('queued job did not settle')
                self.assertEqual(job['status'], 'returned', job)
                self.assertEqual(job['pipeline_outcome'], 'completed', job)
                report = json.loads((root / job['pipeline_reports'][0]).read_text())
                self.assertEqual((root / report['run'] / 'one/output-1').read_text(),
                                 'LAZY_CHILD_OUTPUT_59')
                fixture.write_text(json.dumps([{'role': 'assistant', 'content': 'REPORTED_RESULT_60'}]))
                terminal.wait('ジョブ grade-job: returned', seconds=12)
                terminal.send('/quit\r'); self.assertEqual(terminal.finish(), 0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
            finally: terminal.close()


if __name__ == '__main__':
    unittest.main()
