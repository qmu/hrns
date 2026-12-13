"""Independent Full TUI grade for locating task text in a long named source."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
TESTS = [
    'test_native_terminal.NativeTerminalTests.test_project_inspection_locates_task_word_in_large_named_source',
    'test_native_terminal.NativeTerminalTests.test_project_inspection_previews_named_source_in_tui',
    'test_native_terminal.NativeTerminalTests.test_project_inspection_previews_two_named_sources',
    'test_native_terminal.NativeTerminalTests.test_project_inspection_prioritizes_named_source_over_long_readme',
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    args = parser.parse_args()
    env = {**os.environ, 'PYTHONPATH': str(ROOT / 'eval'),
           'HRNS_TUI_BIN': str(args.binary.resolve())}
    run = subprocess.run([sys.executable, '-m', 'unittest', *TESTS, '-v'],
                         cwd=ROOT, capture_output=True, text=True, env=env, timeout=90)
    passed = run.returncode == 0 and 'Ran 4 tests' in run.stderr
    print(json.dumps({'passed': passed, 'exit_code': run.returncode,
                      'result': run.stderr[-3500:]}, indent=2))
    raise SystemExit(0 if passed else 1)


if __name__ == '__main__':
    main()
