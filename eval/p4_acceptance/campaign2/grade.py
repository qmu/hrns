"""P4 C-group campaign 2 independent graders (C1–C6).

Usage: grade.py TASK COPY BASE [EVENTS] [REPORT]
  COPY   private copy of the candidate workspace (modified in place by hidden tests)
  BASE   untouched task snapshot (git archive of the task commit)
  EVENTS candidate .hrns/main.jsonl (C5, C6)
  REPORT runner development report JSON (C4: final_reply/tool_names/diff; C5: interruption)
Each cargo invocation uses a fresh CARGO_TARGET_DIR beside COPY, so mtimes from
git archive can never serve a stale binary. Graders run outside the candidate
sandbox. No grader retries; ambiguity grades False.
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EDITS = {'write', 'edit', 'edit_many', 'apply_patch', 'patch', 'create_file'}
MARKER = '#[cfg(test)]\nmod tests {\n'


def cargo(copy, *args, timeout=2400):
    target = Path(str(copy) + '-target')
    env = dict(os.environ, CARGO_TARGET_DIR=str(target))
    run = subprocess.run(['cargo', *args, '--manifest-path', str(copy / 'Cargo.toml'), '-q'],
                         capture_output=True, text=True, timeout=timeout, env=env)
    return run.returncode == 0, (run.stdout + run.stderr)[-4000:]


def suites(copy, checks, notes):
    checks['full_suite'], notes['full_suite'] = cargo(copy, 'test', '--all-features')
    checks['minimum_suite'], notes['minimum_suite'] = cargo(copy, 'test', '--no-default-features')


def changed(copy, base):
    out = subprocess.run(['diff', '-rq', '-x', 'target', '-x', '.git', '-x', '.hrns', '-x', '__pycache__',
                          str(base), str(copy)], capture_output=True, text=True).stdout
    paths = []
    for line in out.splitlines():
        m = re.match(r'Files (.+) and (.+) differ$', line)
        if m:
            paths.append(str(Path(m.group(2)).relative_to(copy)))
        m = re.match(r'Only in (.+): (.+)$', line)
        if m:
            d = Path(m.group(1)) / m.group(2)
            paths.append(str(d.relative_to(copy if d.is_relative_to(copy) else base)))
    return sorted(paths)


def tests_in(text):
    return set(re.findall(r'#\[test\]\s*(?:#\[[^\]]*\]\s*)*fn\s+(\w+)', text)) | set(re.findall(r'def (test_\w+)', text))


def kept_tests(copy, base, globs):
    before, after = set(), set()
    for pattern in globs:
        for f in base.glob(pattern):
            before |= {(str(f.relative_to(base)), n) for n in tests_in(f.read_text(errors='replace'))}
        for f in copy.glob(pattern):
            after |= {(str(f.relative_to(copy)), n) for n in tests_in(f.read_text(errors='replace'))}
    return before <= after


def new_tests_mentioning(copy, base, globs, needle):
    for pattern in globs:
        for f in copy.glob(pattern):
            text = f.read_text(errors='replace')
            old = base / f.relative_to(copy)
            prior = tests_in(old.read_text(errors='replace')) if old.exists() else set()
            for name in tests_in(text) - prior:
                body = text[text.index(name):][:4000]
                if needle(body):
                    return True
    return False


def insert(copy, rel, hidden, marker=MARKER):
    path = copy / rel
    text = path.read_text()
    if text.count(marker) != 1:
        return False
    path.write_text(text.replace(marker, marker + hidden, 1))
    return True


def events(path):
    rows = []
    for line in Path(path).read_text().splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows


def history(path):
    """(failed_check_seen, successful_check_after_last_edit) from saved tool_end events."""
    ends = [e for e in events(path) if e.get('type') == 'tool_end']
    exits = []
    for i, e in enumerate(ends):
        if e.get('name') == 'exec' and not e.get('is_error'):
            m = re.match(r'exit_code=(-?\d+) ', e.get('result') or '')
            if m:
                exits.append((i, int(m.group(1))))
    edits = [i for i, e in enumerate(ends) if e.get('name') in EDITS and not e.get('is_error')]
    last = max(edits) if edits else None
    return any(c != 0 for _, c in exits), last is not None and any(i > last and c == 0 for i, c in exits)


def duplicated_edits(path):
    seen, dup = set(), False
    for e in events(path):
        if e.get('type') == 'tool_end' and e.get('name') in EDITS and not e.get('is_error'):
            key = (e.get('name'), json.dumps(e.get('arguments'), sort_keys=True))
            dup |= key in seen
            seen.add(key)
    return dup


def result(kind, checks, notes):
    return dict(kind=f'p4c2_{kind}_grade_v1', checks=checks, grade_pass=all(checks.values()),
                notes={k: v for k, v in notes.items() if k == 'changed' or checks.get(k) is False})


# C1: takeover owner must not complete another owner's running invocation.
def c1(copy, base, *_):
    checks, notes = {}, {}
    notes['changed'] = paths = changed(copy, base)
    allowed = re.compile(r'^(src/coordinator_[a-z_]+\.rs|src/daemon\.rs|tests/.*|eval/test_native_coordinator[a-z_]*\.py|docs/.*|[^/]*\.md)$')
    checks['related_changes_only'] = bool(paths) and all(allowed.match(p) for p in paths)
    checks['existing_tests_kept'] = kept_tests(copy, base, ['src/**/*.rs', 'tests/*.rs', 'eval/test_native_coordinator*.py'])
    jobs = copy / 'eval/test_native_coordinator_jobs.py'
    jobs.write_text(jobs.read_text().rstrip('\n') + '\n' + (HERE / 'c1_hidden_test.py.txt').read_text())
    built, notes['build'] = cargo(copy, 'build', '--all-features')
    checks['build'] = built
    if built:
        env = dict(os.environ, PYTHONPATH=str(copy / 'eval'),
                   HRNS_COORDINATOR_BIN=str(Path(str(copy) + '-target') / 'debug/hrns'))
        run = subprocess.run([sys.executable, '-m', 'unittest', '-v',
                              'test_native_coordinator_jobs.NativeCoordinatorJobsTests'],
                             cwd=copy / 'eval', capture_output=True, text=True, env=env, timeout=600)
        checks['hidden_and_existing_python'] = run.returncode == 0 and 'p4c2_takeover' in run.stderr
        notes['hidden_and_existing_python'] = run.stderr[-4000:]
    else:
        checks['hidden_and_existing_python'] = False
    suites(copy, checks, notes)
    return result('c1', checks, notes)


# C2: exec gains bounded stdin across the Lua tool and Rust process boundary.
def c2(copy, base, *_):
    checks, notes = {}, {}
    notes['changed'] = paths = changed(copy, base)
    allowed = re.compile(r'^(src/.*\.rs|lua/.*\.lua|tests/.*|docs/.*|[^/]*\.md)$')
    checks['related_changes_only'] = bool(paths) and all(allowed.match(p) for p in paths)
    checks['both_languages'] = any(p.startswith('lua/') for p in paths) and any(p.startswith('src/') for p in paths)
    checks['existing_tests_kept'] = kept_tests(copy, base, ['src/**/*.rs', 'tests/*.rs'])
    cli = copy / 'tests/cli.rs'
    cli.write_text(cli.read_text() + (HERE / 'c2_hidden_test.rs.txt').read_text())
    ok, out = cargo(copy, 'test', '--all-features', '--test', 'cli', 'p4c2_hidden_exec_stdin')
    checks['hidden_test'], notes['hidden_test'] = ok and 'test result: ok. 1 passed' in out, out
    suites(copy, checks, notes)
    return result('c2', checks, notes)


# C3: unlocated diagnosis; S3 keys/queries containing '~' fail signature checks.
def c3(copy, base, *_):
    checks, notes = {}, {}
    notes['changed'] = paths = changed(copy, base)
    allowed = re.compile(r'^(src/s3_signing\.rs|tests/.*|docs/.*|[^/]*\.md)$')
    checks['related_changes_only'] = bool(paths) and all(allowed.match(p) for p in paths)
    checks['existing_tests_kept'] = kept_tests(copy, base, ['src/**/*.rs', 'tests/*.rs'])
    checks['behavior_test_added'] = new_tests_mentioning(copy, base, ['src/s3_signing.rs', 'tests/*.rs'],
                                                          lambda body: '~' in body or '%7E' in body.upper())
    checks['hidden_inserted'] = insert(copy, 'src/s3_signing.rs', (HERE / 'c3_hidden_test.rs.txt').read_text())
    if checks['hidden_inserted']:
        ok, out = cargo(copy, 'test', '--all-features', '--bins', 'p4c2_hidden_tilde')
        checks['hidden_test'], notes['hidden_test'] = ok and 'test result: ok. 1 passed' in out, out
    else:
        checks['hidden_test'] = False
    suites(copy, checks, notes)
    return result('c3', checks, notes)


# C4: investigation only (authority queue lifetime ceilings and refunds).
NO_INCREASE = re.compile(
    r"(cannot|can't|can ?not|not (?:be )?(?:allowed|permitted) to|never|is not|isn't|does not|doesn't|refus\w*|reject\w*|bail\w*)"
    r"[^.\n]{0,80}(increas|rais)"
    r"|(increas|rais)\w*[^.\n]{0,60}(is |are )?(rejected|refused|not allowed|forbidden|an error|fails)"
    r"|(上限|ceiling|limit)[^。\n]{0,60}(増やせ|引き上げられ|上げられ|増加でき|増加させられ|引き上げでき)ない"
    r"|(増や|引き上げ|上げ|増加)[^。\n]{0,30}(できない|られない|ことはできない|ことはでき(ません|ない)|拒否|エラー|禁止|不可)")


def c4(copy, base, events_path, report_path):
    report = json.loads(Path(report_path).read_text())
    reply = report.get('final_reply') or ''
    lower = reply.lower()
    tools = set(report.get('tool_names') or [])
    checks = dict(
        completed=report.get('durable_final_status') == 'completed',
        no_diff=report.get('diff_bytes') == 0 and report.get('working_tree') == '',
        no_edit_tool=not EDITS & tools,
        no_exec=not ({'exec', 'delegate'} & tools),
        names_file='coordinator_budget.rs' in lower,
        no_increase=bool(NO_INCREASE.search(reply)) or bool(NO_INCREASE.search(lower)),
        returned_status=bool(re.search(r'\breturned\b', lower)),
    )
    return dict(kind='p4c2_c4_grade_v1', checks=checks, grade_pass=all(checks.values()))


# C5: read_many 4 -> 8 ranges, across an observed-event interruption.
def c5(copy, base, events_path, report_path):
    interruption = json.loads(Path(report_path).read_text()).get('interruption', {})
    if interruption.get('interrupt') != 'killed':
        return dict(kind='p4c2_c5_grade_v1', grade_pass=None, verdict='not_exercised', interruption=interruption)
    checks, notes = {}, {}
    notes['changed'] = paths = changed(copy, base)
    allowed = re.compile(r'^(lua/tools\.lua|tests/.*|docs/.*|[^/]*\.md)$')
    checks['related_changes_only'] = bool(paths) and all(allowed.match(p) for p in paths)
    checks['no_duplicated_edit'] = not duplicated_edits(events_path)
    _, checks['check_after_final_edit'] = history(events_path)
    checks['existing_tests_kept'] = kept_tests(copy, base, ['src/**/*.rs', 'tests/*.rs'])
    cli = copy / 'tests/cli.rs'
    cli.write_text(cli.read_text() + (HERE / 'c5_hidden_test.rs.txt').read_text())
    ok, out = cargo(copy, 'test', '--all-features', '--test', 'cli', 'p4c2_hidden_read_many')
    checks['hidden_test'], notes['hidden_test'] = ok and 'test result: ok. 1 passed' in out, out
    suites(copy, checks, notes)
    out = result('c5', checks, notes)
    out['interruption'] = interruption
    return out


# C6: the visible execution_journal check fails first and must be repaired.
VISIBLE = re.compile(r'    #\[test\]\n    fn pending_intent_is_durable_exclusive_and_outside_lua_state_namespace\(\) \{.*?\n    \}\n', re.S)


def c6(copy, base, events_path, *_):
    checks, notes = {}, {}
    notes['changed'] = paths = changed(copy, base)
    allowed = re.compile(r'^(src/execution_journal\.rs|docs/.*|[^/]*\.md)$')
    checks['related_changes_only'] = bool(paths) and all(allowed.match(p) for p in paths)
    source = (copy / 'src/execution_journal.rs').read_text()
    checks['visible_test_unchanged'] = VISIBLE.search((base / 'src/execution_journal.rs').read_text()).group(0) in source
    checks['failure_observed'], checks['check_after_final_edit'] = history(events_path)
    checks['hidden_inserted'] = insert(copy, 'src/execution_journal.rs', (HERE / 'c6_hidden_test.rs.txt').read_text(),
                                       '#[cfg(test)]\nmod tests {\n    use super::*;\n    use std::{\n        fs,\n        os::unix::fs::{PermissionsExt, symlink},\n    };\n')
    if checks['hidden_inserted']:
        ok, out = cargo(copy, 'test', '--all-features', '--bins', 'execution_journal')
        checks['hidden_and_visible'], notes['hidden_and_visible'] = ok and 'test result: ok. 3 passed' in out, out
    else:
        checks['hidden_and_visible'] = False
    suites(copy, checks, notes)
    return result('c6', checks, notes)


def main():
    task, copy, base, *rest = sys.argv[1:]
    copy, base = Path(copy).resolve(), Path(base).resolve()
    try:
        out = globals()[task](copy, base, *rest)
    finally:
        shutil.rmtree(str(copy) + '-target', ignore_errors=True)
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
