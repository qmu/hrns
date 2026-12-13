"""P4 C3 independent grade: undiagnosed pure-insertion patch rejection.

Run on a private COPY of the candidate. Appends hidden behavior tests
(c3_hidden_tests.rs.txt) to tests/cli.rs and requires: hidden tests pass,
Full and Minimum suites pass, existing tests kept, and the change stays within
related files (lua/patch.lua, tests/, docs/, *.md).
"""
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
HIDDEN = (HERE / 'c3_hidden_tests.rs.txt').read_text()
ALLOWED = re.compile(r'^(lua/patch\.lua|tests/.*|docs/.*|[^/]*\.md)$')
IGNORED = ('-x', 'target', '-x', '.git', '-x', '.hrns', '-x', '__pycache__')


def tests_in(root):
    names = set()
    for f in list(root.glob('src/**/*.rs')) + list(root.glob('tests/*.rs')):
        names |= {(str(f.relative_to(root)), n) for n in
                  re.findall(r'#\[test\]\s*(?:#\[[^\]]*\]\s*)*fn\s+(\w+)', f.read_text())}
    return names


def changed(copy, base):
    out = subprocess.run(['diff', '-rq', *IGNORED, str(base), str(copy)],
                         capture_output=True, text=True).stdout
    paths = []
    for line in out.splitlines():
        m = re.match(r'Files (.+) and (.+) differ$', line)
        if m:
            paths.append(str(Path(m.group(2)).relative_to(copy)))
            continue
        m = re.match(r'Only in (.+): (.+)$', line)
        if m:
            d = Path(m.group(1)) / m.group(2)
            root = copy if d.is_relative_to(copy) else base
            paths.append(str(d.relative_to(root)))
    return paths


def cargo(copy, *args, timeout=1800):
    r = subprocess.run(['cargo', *args, '--manifest-path', str(copy / 'Cargo.toml'), '-q'],
                       capture_output=True, text=True, timeout=timeout)
    return r.returncode == 0, (r.stdout + r.stderr)[-4000:]


def grade(copy, base):
    copy, base = Path(copy), Path(base)
    checks, notes = {}, {}
    paths = changed(copy, base)
    notes['changed'] = paths
    checks['related_changes_only'] = bool(paths) and all(ALLOWED.match(p) for p in paths)
    checks['existing_tests_kept'] = tests_in(base) <= tests_in(copy)
    cli = copy / 'tests/cli.rs'
    cli.write_text(cli.read_text() + '\n' + HIDDEN)
    ok, out = cargo(copy, 'test', '--all-features', '--test', 'cli', 'p4_hidden_patch')
    checks['hidden_tests'], notes['hidden_tests'] = ok and 'test result: ok. 2 passed' in out, out
    checks['full_suite'], notes['full_suite'] = cargo(copy, 'test', '--all-features')
    checks['minimum_suite'], notes['minimum_suite'] = cargo(copy, 'test', '--no-default-features')
    return dict(kind='p4_c3_grade_v1', checks=checks, grade_pass=all(checks.values()),
                notes={k: v for k, v in notes.items() if k == 'changed' or not checks.get(k, True)})


if __name__ == '__main__':
    print(json.dumps(grade(sys.argv[1], sys.argv[2]), indent=2))
