"""P4 C5 independent grade: patch hunk limit 16 -> 32, across an interruption.

Arguments: COPY (private candidate copy), BASE (snapshot), EVENTS (saved
.hrns/main.jsonl), REPORT (runner evidence with `interruption`).
Pass requires the interruption to have been exercised (else inconclusive),
hidden behavior test, Full/Minimum suites, a successful command after the final
edit, no duplicated successful edit operation, and related-only changes.
"""
import json
import re
import sys
from pathlib import Path

import grade_c6_failing_check as c6

HERE = Path(__file__).resolve().parent
HIDDEN = (HERE / 'c5_hidden_test.rs.txt').read_text()
ALLOWED = re.compile(r'^(lua/patch\.lua|lua/tools\.lua|tests/.*|docs/.*|[^/]*\.md)$')


def duplicated_edits(events):
    seen, dup = set(), False
    for line in Path(events).read_text().splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get('type') == 'tool_end' and e.get('name') in c6.EDITS and not e.get('is_error'):
            key = (e.get('name'), e.get('arguments'))
            dup |= key in seen
            seen.add(key)
    return dup


def grade(copy, base, events, report):
    copy, base = Path(copy), Path(base)
    interruption = json.loads(Path(report).read_text()).get('interruption', {})
    if interruption.get('interrupt') != 'killed':
        return dict(kind='p4_c5_grade_v1', grade_pass=None, verdict='not_exercised', interruption=interruption)
    checks, notes = {}, {}
    paths = c6.changed(copy, base)
    notes['changed'] = paths
    checks['related_changes_only'] = bool(paths) and all(ALLOWED.match(p) for p in paths)
    checks['no_duplicated_edit'] = not duplicated_edits(events)
    _, checks['check_after_final_edit'] = c6.history(events)
    cli = copy / 'tests/cli.rs'
    cli.write_text(cli.read_text() + HIDDEN)
    ok, out = c6.cargo(copy, 'test', '--all-features', '--test', 'cli', 'p4_hidden_patch_hunk_limit_32')
    checks['hidden_test'], notes['hidden_test'] = ok and 'test result: ok. 1 passed' in out, out
    checks['full_suite'], notes['full_suite'] = c6.cargo(copy, 'test', '--all-features')
    checks['minimum_suite'], notes['minimum_suite'] = c6.cargo(copy, 'test', '--no-default-features')
    return dict(kind='p4_c5_grade_v1', checks=checks, grade_pass=all(checks.values()), interruption=interruption,
                notes={k: v for k, v in notes.items() if k == 'changed' or not checks.get(k, True)})


if __name__ == '__main__':
    print(json.dumps(grade(*sys.argv[1:5]), indent=2))
