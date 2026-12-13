"""Independent native-process grade for the bounded pipeline recovery follow-up."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
TESTS = [
    'test_native_cloud_pipeline.NativeCloudTests.test_web_queue_parent_keeps_suffix_pending_on_changed_drive_bytes',
    'test_native_cloud_pipeline.NativeCloudTests.test_web_agent_queues_pending_suffix_after_drive_readback',
]
IMAGE = 'sha256:fbc97f4890b4c222571244c26d11c53cec623f44e277b2886cba29eb0eb5f7ee'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    args = parser.parse_args()
    env = {**os.environ, 'PYTHONPATH': str(ROOT / 'eval'),
           'HRNS_SECRET_BIN': str(args.binary.resolve()),
           'HRNS_WEB_BIN': str(args.binary.resolve()),
           'HRNS_NATIVE_PIPELINE_IMAGE': IMAGE}
    run = subprocess.run([sys.executable, '-m', 'unittest', *TESTS, '-v'],
                         cwd=ROOT, capture_output=True, text=True, env=env, timeout=180)
    passed = run.returncode == 0 and 'Ran 2 tests' in run.stderr
    print(json.dumps({'passed': passed, 'exit_code': run.returncode,
                      'result': run.stderr[-3500:]}, indent=2))
    raise SystemExit(0 if passed else 1)


if __name__ == '__main__':
    main()
