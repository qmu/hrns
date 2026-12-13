"""Actual Full PTY to always-on native six-stage job with retained generated Lua.

Python drives this offline evaluator only; the product path is native Rust/Lua.
"""
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import time

from test_native_six_step import NativeSixStepRetainedGeneratedCsvTests
from test_native_terminal import Terminal


class NativeTuiGeneratedPipelineTests(NativeSixStepRetainedGeneratedCsvTests):
    def execute_pipeline(self, base, root, certs, config, fixture):
        messages = json.loads(fixture.read_text())
        # /pipeline is a local TUI command. The daemon consumes only step calls.
        fixture.write_text(json.dumps(messages[1:-1]))
        queue = base / 'queue'
        terminal = Terminal(root, fixture, ('--config', str(config), '--queue', str(queue)),
                            binary=self.binary)
        daemon_pid = None
        try:
            terminal.wait('| C:', seconds=15)
            terminal.wait('常時稼働親を起動し', seconds=15)
            terminal.send('/pipeline --id generated-six pipeline.json\r')
            terminal.wait('パイプライン generated-six を投入しました', seconds=15)
            record = queue / '.hrns/queue.record'
            deadline = time.monotonic() + 90
            job = None
            while time.monotonic() < deadline:
                if record.exists():
                    state = json.loads(record.read_text())
                    job = next((item for item in state['jobs'] if item['id'] == 'generated-six'), None)
                    if job and job['status'] in ('returned', 'failed', 'unknown'):
                        break
                if select.select([terminal.master], [], [], .05)[0]:
                    terminal.data += os.read(terminal.master, 65536)
            else:
                self.fail('TUI six-stage job did not finish')
            daemon_pid = job['owner_pid']
            self.assertEqual(job['status'], 'returned', job)
            self.assertEqual(job['pipeline_outcome'], 'completed', job)
            snapshot = job['pipeline_start']['path']
            self.assertEqual(json.loads((root / snapshot).read_text()),
                             json.loads((root / 'pipeline.json').read_text()))
            self.assertEqual(len(job['pipeline_reports']), 1)
            self.pipeline_report_path = root / job['pipeline_reports'][0]
            terminal.wait('ジョブ generated-six: returned', seconds=15)
            terminal.send('/job generated-six\r')
            terminal.wait('状態: returned', seconds=10)
            mark = len(terminal.data)
            terminal.send('\x1b')
            terminal.wait('| C:', mark, seconds=10)
            terminal.send('/quit\r')
            self.assertEqual(terminal.finish(), 0)
            self.assertTrue(json.loads(terminal.restored.read_text()))
            return subprocess.CompletedProcess(['hrns', 'Full', '/pipeline'], 0,
                                               terminal.data, b'')
        finally:
            terminal.close()
            if daemon_pid is not None:
                try:
                    command = subprocess.check_output(['ps', '-p', str(daemon_pid), '-o', 'comm='],
                                                      text=True, timeout=3).strip()
                    if Path(command).name == 'hrns':
                        os.kill(daemon_pid, signal.SIGTERM)
                except (OSError, subprocess.SubprocessError):
                    pass

    @property
    def binary(self):
        from test_native_six_step import BIN
        return BIN
