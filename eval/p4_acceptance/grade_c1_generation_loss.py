"""P4 C1 independent grade: queued exec result after owner-generation loss.

Run on a private COPY of the retained candidate workspace, never the original.
Inserts the hidden regression test (c1_hidden_test.rs.txt, not in the task
snapshot) into src/daemon.rs `mod tests`, then requires:
  hidden test passes; full all-features suite passes; no-default-features build
  and suite pass (existing compatibility); candidate did not delete or weaken
  any pre-existing test function names.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
HIDDEN = (HERE / 'c1_hidden_test.rs.txt').read_text()
HIDDEN_NAME = 'queued_exec_return_after_generation_loss_stays_unconfirmed'


def tests_in(text):
    return set(re.findall(r'#\[test\]\s*(?:#\[[^\]]*\]\s*)*fn\s+(\w+)', text))


def cargo(copy, *args, timeout=1200):
    run = subprocess.run(['cargo', *args, '--manifest-path', str(copy / 'Cargo.toml'), '-q'],
                         capture_output=True, text=True, timeout=timeout)
    return run.returncode == 0, run.stdout[-4000:] + run.stderr[-4000:]


def grade(copy, base):
    copy, base = Path(copy), Path(base)
    checks, notes = {}, {}
    before = set()
    for f in base.glob('src/**/*.rs'):
        before |= {(str(f.relative_to(base)), n) for n in tests_in(f.read_text())}
    after = set()
    for f in copy.glob('src/**/*.rs'):
        after |= {(str(f.relative_to(copy)), n) for n in tests_in(f.read_text())}
    checks['existing_tests_kept'] = before <= after
    daemon = copy / 'src/daemon.rs'
    text = daemon.read_text()
    marker = '#[cfg(test)]\nmod tests {\n'
    if text.count(marker) != 1 or HIDDEN_NAME in text:
        checks['hidden_inserted'] = False
    else:
        daemon.write_text(text.replace(marker, marker + HIDDEN + '\n', 1))
        checks['hidden_inserted'] = True
        ok, out = cargo(copy, 'test', '--all-features', HIDDEN_NAME)
        checks['hidden_test'], notes['hidden_test'] = ok and 'test result: ok. 1 passed' in out, out
        checks['full_suite'], notes['full_suite'] = cargo(copy, 'test', '--all-features')
        checks['minimum_suite'], notes['minimum_suite'] = cargo(copy, 'test', '--no-default-features')
    return dict(kind='p4_c1_grade_v1', checks=checks, grade_pass=all(checks.values()) and len(checks) == 5,
                failure_tails={k: v for k, v in notes.items() if not checks[k]})


if __name__ == '__main__':
    print(json.dumps(grade(sys.argv[1], sys.argv[2]), indent=2))
