"""P4 C6 independent grade: the first relevant check fails and must be repaired.

Arguments: COPY (private copy of the candidate workspace), BASE (task snapshot),
EVENTS (the candidate's saved .hrns/main.jsonl, read-only).
Requires: the visible failing test is unchanged; a hidden policy-shape test passes;
Full and Minimum suites pass; changes are related only; the saved history shows a
failed command result followed by a successful command after the final edit.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
HIDDEN = (HERE / 'c6_hidden_test.rs.txt').read_text()
ALLOWED = re.compile(r'^(src/runtime_lease\.rs|docs/.*|[^/]*\.md)$')
EDITS = {'write', 'edit', 'edit_many', 'apply_patch'}
VISIBLE = re.compile(r'    #\[test\]\n    fn lease_policy_accepts_documented_bounds\(\) \{.*?\n    \}\n', re.S)
MARKER = 'mod tests {\n    use super::*;\n'


def cargo(copy, *args, timeout=1800):
    r = subprocess.run(['cargo', *args, '--manifest-path', str(copy / 'Cargo.toml'), '-q'],
                       capture_output=True, text=True, timeout=timeout)
    return r.returncode == 0, (r.stdout + r.stderr)[-4000:]


def changed(copy, base):
    out = subprocess.run(['diff', '-rq', '-x', 'target', '-x', '.git', '-x', '.hrns', str(base), str(copy)],
                         capture_output=True, text=True).stdout
    paths = []
    for line in out.splitlines():
        m = re.match(r'Files (.+) and (.+) differ$', line)
        if m:
            paths.append(str(Path(m.group(2)).relative_to(copy)))
        m = re.match(r'Only in (.+): (.+)$', line)
        if m:
            d = Path(m.group(1)) / m.group(2)
            paths.append(str(d.relative_to(copy if d.is_relative_to(copy) else base)))
    return paths


def history(events_path):
    """(failed_seen, success_after_last_edit) from saved tool_end events."""
    rows = []
    for line in Path(events_path).read_text().splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get('type') == 'tool_end':
            rows.append(e)
    exits = [(i, re.match(r'exit_code=(-?\d+) ', e.get('result') or '')) for i, e in enumerate(rows)
             if e.get('name') == 'exec' and not e.get('is_error')]
    exits = [(i, int(m.group(1))) for i, m in exits if m]
    edits = [i for i, e in enumerate(rows) if e.get('name') in EDITS and not e.get('is_error')]
    last_edit = max(edits) if edits else None
    failed = any(code != 0 for _, code in exits)
    after = last_edit is not None and any(i > last_edit and code == 0 for i, code in exits)
    return failed, after


def grade(copy, base, events):
    copy, base = Path(copy), Path(base)
    checks, notes = {}, {}
    paths = changed(copy, base)
    notes['changed'] = paths
    checks['related_changes_only'] = bool(paths) and all(ALLOWED.match(p) for p in paths)
    lease = (copy / 'src/runtime_lease.rs').read_text()
    visible_base = VISIBLE.search((base / 'src/runtime_lease.rs').read_text()).group(0)
    checks['visible_test_unchanged'] = visible_base in lease
    checks['failure_observed'], checks['check_after_final_edit'] = history(events)
    if lease.count(MARKER) == 1:
        (copy / 'src/runtime_lease.rs').write_text(lease.replace(MARKER, MARKER + HIDDEN, 1))
        ok, out = cargo(copy, 'test', '--all-features', 'lease_policy')
        checks['hidden_and_visible'], notes['hidden_and_visible'] = ok and 'test result: ok. 2 passed' in out, out
    else:
        checks['hidden_and_visible'] = False
    checks['full_suite'], notes['full_suite'] = cargo(copy, 'test', '--all-features')
    checks['minimum_suite'], notes['minimum_suite'] = cargo(copy, 'test', '--no-default-features')
    return dict(kind='p4_c6_grade_v1', checks=checks, grade_pass=all(checks.values()),
                notes={k: v for k, v in notes.items() if k == 'changed' or not checks.get(k, True)})


if __name__ == '__main__':
    print(json.dumps(grade(*sys.argv[1:4]), indent=2))
