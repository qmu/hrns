"""Trusted entrypoint mounted read-only in the calibration grader container."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys

import probe_selfhost_grader_identity


def main():
    source_commit = sys.argv[1]
    directory = Path('/tmp/grader-private')
    directory.mkdir(mode=0o700)
    captured = io.StringIO()
    with contextlib.redirect_stdout(captured):
        probe_selfhost_grader_identity.main()
    identity = json.loads(captured.getvalue())
    if not identity['passed']:
        raise RuntimeError('grader identity control failed')
    output = directory / 'report.json'
    run = subprocess.run([sys.executable, '/grader/grade_selfhost_unknown_action_schema.py',
        '--binary', '/candidate/hrns', '--candidate-uid', '11000',
        '--source-commit', source_commit, '--output', str(output)],
        capture_output=True, timeout=100, env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
    if run.returncode != 0 or not output.is_file():
        raise RuntimeError('container grader failed: '+run.stderr.decode(errors='replace')[-2000:])
    if output.stat().st_size > 65536:
        raise RuntimeError('grader report exceeds bound')
    print(json.dumps(dict(identity_control=identity, grade=json.loads(output.read_text()))))


if __name__ == '__main__':
    main()
