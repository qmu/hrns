"""Independent actual-binary grade for pinned repair source reports."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


TESTS = [
    'test_native_terminal.NativeTerminalTests.test_ordinary_tui_queues_typed_failed_repair_chain_without_foreground_replanning',
    'test_native_web_queue.NativeWebQueueTests.test_web_repair_queue_rechecks_source_report_at_parent_dispatch',
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    args = parser.parse_args()
    binary = args.binary.resolve()
    env = {**os.environ, 'PYTHONPATH': str(Path(__file__).resolve().parent),
           'HRNS_TUI_BIN': str(binary), 'HRNS_WEB_BIN': str(binary)}
    run = subprocess.run([sys.executable, '-m', 'unittest', *TESTS, '-v'],
                         capture_output=True, text=True, env=env, timeout=120)
    passed = run.returncode == 0 and 'Ran 2 tests' in run.stderr
    print(json.dumps({'passed': passed, 'exit_code': run.returncode,
                      'result': run.stderr[-2500:]}, indent=2))
    raise SystemExit(0 if passed else 1)


if __name__ == '__main__':
    main()
