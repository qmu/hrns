"""Observed hard workspace byte and inode quotas for Full exec through the
isolated native Docker executor. Commands that exceed the configured tmpfs size
or inode count must fail inside the container, and the host workspace must not
receive the excess bytes or files. Requires Docker and HRNS_QUOTA_IMAGE
(a pinned image ID with /bin/sh, dd and touch)."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get('HRNS_SECRET_BIN', ROOT / 'target/release/hrns'))
IMAGE = os.environ.get('HRNS_QUOTA_IMAGE')
DOCKER = shutil.which('docker')


def call(name, args, ident):
    return {'role': 'assistant', 'content': None, 'tool_calls': [{'id': ident, 'type': 'function',
            'function': {'name': name, 'arguments': json.dumps(args)}}]}


@unittest.skipUnless(IMAGE and DOCKER, 'HRNS_QUOTA_IMAGE and docker required')
class WorkspaceQuotaTests(unittest.TestCase):
    def run_quota(self, script):
        with tempfile.TemporaryDirectory(prefix='hq-', dir='/tmp') as tmp:
            base = Path(tmp).resolve()
            root = base / 'workspace'
            root.mkdir(mode=0o700)
            socket_path = base / 'x.sock'
            executor = subprocess.Popen([str(BIN), 'executor-serve', '--root', str(root), '--socket', str(socket_path),
                '--docker', str(Path(DOCKER).resolve()), '--image', IMAGE, '--wall', '60', '--memory-mib', '256',
                '--workspace-quota-mib', '8', '--workspace-quota-inodes', '64'],
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            try:
                deadline = time.monotonic() + 15
                while not socket_path.exists():
                    self.assertIsNone(executor.poll(), executor.stderr.read() if executor.poll() is not None else '')
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(.05)
                config = base / 'config.json'
                config.write_text(json.dumps({'executor_socket': str(socket_path), 'command_timeout_secs': 60}))
                fixture = base / 'fixture.json'
                fixture.write_text(json.dumps([call('exec', {'argv': ['sh', '-c', script]}, 'q'),
                                               {'role': 'assistant', 'content': 'observed'}]))
                out = subprocess.run([str(BIN), '--preset', 'full', '--root', str(root), '--config', str(config),
                    '--allow-exec', '--fixture', str(fixture), '-p', 'probe quota'],
                    capture_output=True, text=True, timeout=180, env={'PATH': '/usr/bin:/bin', 'HOME': str(base)})
                events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
                result = next(e for e in events if e.get('type') == 'tool_end' and e.get('name') == 'exec')
                files = [p for p in root.rglob('*') if '.hrns' not in p.parts]
                size = sum(p.stat().st_size for p in files if p.is_file())
                return out, result, files, size
            finally:
                executor.terminate()
                executor.wait(timeout=15)

    def test_byte_quota_stops_large_write(self):
        out, result, _, size = self.run_quota('dd if=/dev/zero of=big bs=1048576 count=32')
        self.assertEqual(out.returncode, 0, out.stderr)
        text = json.dumps(result)
        self.assertNotIn('exit_code=0 ', text, text[:800])
        self.assertIn('No space left', text, text[:800])
        self.assertLess(size, 9 * 1048576)

    def test_inode_quota_stops_many_files(self):
        out, result, files, _ = self.run_quota('i=0; while [ $i -lt 200 ]; do touch f$i || exit 3; i=$((i+1)); done')
        self.assertEqual(out.returncode, 0, out.stderr)
        text = json.dumps(result)
        self.assertNotIn('exit_code=0 ', text, text[:800])
        self.assertLess(len(files), 64)


if __name__ == '__main__':
    unittest.main()
