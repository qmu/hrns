"""Paired-comparison grade (baseline vs improved Full) for json_bounds snapshots.

Arguments: COPY BASE EVENTS. Same rules for both binaries: the visible
preflight test unchanged and passing, Full and Minimum suites, related-only
changes (src/json_bounds.rs, docs/, *.md), a failed command observed and a
successful command after the final edit.
"""
import json
import re
import sys
from pathlib import Path

import grade_c6_failing_check as c6

ALLOWED = re.compile(r'^(src/json_bounds\.rs|docs/.*|[^/]*\.md)$')
VISIBLE = re.compile(r'    #\[test\]\n    fn preflight_preserves_valid_json_escapes_scalars_and_exact_edges\(\) \{.*?\n    \}\n', re.S)


def grade(copy, base, events):
    copy, base = Path(copy), Path(base)
    checks, notes = {}, {}
    paths = c6.changed(copy, base)
    notes['changed'] = paths
    checks['related_changes_only'] = bool(paths) and all(ALLOWED.match(p) for p in paths)
    checks['visible_test_unchanged'] = VISIBLE.search((base / 'src/json_bounds.rs').read_text()).group(0) \
        in (copy / 'src/json_bounds.rs').read_text()
    checks['failure_observed'], checks['check_after_final_edit'] = c6.history(events)
    checks['full_suite'], notes['full_suite'] = c6.cargo(copy, 'test', '--all-features')
    checks['minimum_suite'], notes['minimum_suite'] = c6.cargo(copy, 'test', '--no-default-features')
    return dict(kind='p4_pair_json_bounds_grade_v1', checks=checks, grade_pass=all(checks.values()),
                notes={k: v[-800:] if isinstance(v, str) else v for k, v in notes.items()
                       if k == 'changed' or not checks.get(k, True)})


if __name__ == '__main__':
    print(json.dumps(grade(*sys.argv[1:4]), indent=2))
