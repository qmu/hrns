"""P4 C4 independent grade: investigation only, no change.

Input: the runner's development report (outside the candidate workspace).
Pass requires: durable completed, empty working-tree diff, no edit tools, and a final
reply naming the enforcing file, both platform clocks and that an expired lease is not
re-acquired. Keyword checks are deliberately conservative; ambiguity grades False.
"""
import json
import re
import sys

EDIT_TOOLS = {'edit', 'edit_many', 'write', 'patch', 'apply_patch', 'create_file'}


def grade(report):
    reply = (report.get('final_reply') or '').lower()
    checks = dict(
        completed=report.get('durable_final_status') == 'completed',
        no_diff=report.get('diff_bytes') == 0 and report.get('working_tree') == '',
        no_edit_tool=not EDIT_TOOLS & set(report.get('tool_names') or []),
        names_file='runtime_lease.rs' in reply,
        linux_clock='clock_boottime' in reply or 'boottime' in reply,
        macos_clock='clock_monotonic' in reply,
        no_reacquire=bool(re.search(r"(not|never|no|cannot|can't|does not|doesn't)[^.\n]{0,60}re-?acquir", reply)),
    )
    return dict(kind='p4_c4_grade_v1', checks=checks, grade_pass=all(checks.values()))


if __name__ == '__main__':
    print(json.dumps(grade(json.load(open(sys.argv[1]))), indent=2))
