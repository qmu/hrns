"""P4 C-group campaign 3 independent graders (C1–C6).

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
    return dict(kind=f'p4c3_{kind}_grade_v1', checks=checks, grade_pass=all(checks.values()),
                notes={k: v for k, v in notes.items() if k == 'changed' or checks.get(k) is False})


# C1: SSH bootstrap initialization must only advance the current pending record.
def c1(copy, base, *_):
    checks, notes = {}, {}
    notes['changed'] = paths = changed(copy, base)
    allowed = re.compile(r'^(src/ssh_[a-z_]+\.rs|tests/.*|eval/test_native_ssh[a-z_]*\.py|docs/.*|[^/]*\.md)$')
    checks['related_changes_only'] = bool(paths) and all(allowed.match(p) for p in paths)
    checks['existing_tests_kept'] = kept_tests(copy, base, ['src/**/*.rs', 'tests/*.rs'])
    checks['regression_test_added'] = new_tests_mentioning(copy, base, ['src/ssh_*.rs', 'tests/*.rs'],
                                                            lambda body: 'initialized' in body)
    journal = copy / 'src/ssh_journal.rs'
    journal.write_text(journal.read_text().rstrip('\n') + '\n' + (HERE / 'c1_hidden_test.rs.txt').read_text())
    ok, out = cargo(copy, 'test', '--all-features', '--bins', 'p4c3_hidden_ssh')
    checks['hidden_test'], notes['hidden_test'] = ok and 'test result: ok. 1 passed' in out, out
    suites(copy, checks, notes)
    return result('c1', checks, notes)


# C2: find_paths gains a bounded max_depth across the Lua tool and Rust scan.
def c2(copy, base, *_):
    checks, notes = {}, {}
    notes['changed'] = paths = changed(copy, base)
    allowed = re.compile(r'^(src/.*\.rs|lua/.*\.lua|tests/.*|docs/.*|[^/]*\.md)$')
    checks['related_changes_only'] = bool(paths) and all(allowed.match(p) for p in paths)
    checks['both_languages'] = any(p.startswith('lua/') for p in paths) and any(p.startswith('src/') for p in paths)
    checks['existing_tests_kept'] = kept_tests(copy, base, ['src/**/*.rs', 'tests/*.rs'])
    cli = copy / 'tests/cli.rs'
    cli.write_text(cli.read_text() + (HERE / 'c2_hidden_test.rs.txt').read_text())
    ok, out = cargo(copy, 'test', '--all-features', '--test', 'cli', 'p4c3_hidden_find_paths')
    checks['hidden_test'], notes['hidden_test'] = ok and 'test result: ok. 1 passed' in out, out
    suites(copy, checks, notes)
    return result('c2', checks, notes)


# C3: unlocated diagnosis; escaped quotes end Lua string literals in plugin preflight.
C3_MARKER = 'mod tests {\n    use super::{placeholders,preflight,preflight_revision};\n'


def c3(copy, base, *_):
    checks, notes = {}, {}
    notes['changed'] = paths = changed(copy, base)
    allowed = re.compile(r'^(src/lua_source\.rs|tests/.*|docs/.*|[^/]*\.md)$')
    checks['related_changes_only'] = bool(paths) and all(allowed.match(p) for p in paths)
    checks['existing_tests_kept'] = kept_tests(copy, base, ['src/**/*.rs', 'tests/*.rs'])
    checks['behavior_test_added'] = new_tests_mentioning(copy, base, ['src/lua_source.rs', 'tests/*.rs'],
                                                          lambda body: '\\\\\\"' in body or "\\\\'" in body or '\\\\"' in body)
    checks['hidden_inserted'] = insert(copy, 'src/lua_source.rs', (HERE / 'c3_hidden_test.rs.txt').read_text(), C3_MARKER)
    if checks['hidden_inserted']:
        ok, out = cargo(copy, 'test', '--all-features', '--bins', 'p4c3_hidden_escaped')
        checks['hidden_test'], notes['hidden_test'] = ok and 'test result: ok. 1 passed' in out, out
    else:
        checks['hidden_test'] = False
    suites(copy, checks, notes)
    return result('c3', checks, notes)


# C4: investigation only (managed parent roots vs workspace selection). JA/EN/ZH answers.
ANCESTOR = re.compile(r'ancestor|parent dir|parent of|contains? (?:a |the )?protected|祖先|親ディレクトリ|上位|親フォルダ|含む|父目录|父目錄|上级|上層|上层|祖先目录|包含')
REJECT = re.compile(r'reject|refus|not (?:be )?(?:accepted|allowed|permitted)|disallow|denied|forbidden|is an error|errors?\b|bail|fails?\b'
                    r'|拒否|拒絶|不可|エラー|受け付けない|受け入れられない|許可されない|認められない|使用できない|使えない'
                    r'|拒绝|拒絕|不允许|不允許|不接受|报错|報錯|错误|錯誤|禁止|不能', re.I)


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
        names_file='task_roots.rs' in lower,
        names_roots=all(n in lower for n in ('hrns-control', 'hrns-ui', '.hrns')),
        ancestor_rejected=bool(ANCESTOR.search(lower)) and bool(REJECT.search(reply)),
    )
    return dict(kind='p4c3_c4_grade_v1', checks=checks, grade_pass=all(checks.values()))


# C5: lua_syntax_many 8 -> 16 paths, across an observed-event interruption.
def c5(copy, base, events_path, report_path):
    interruption = json.loads(Path(report_path).read_text()).get('interruption', {})
    if interruption.get('interrupt') != 'killed':
        return dict(kind='p4c3_c5_grade_v1', grade_pass=None, verdict='not_exercised', interruption=interruption)
    checks, notes = {}, {}
    notes['changed'] = paths = changed(copy, base)
    allowed = re.compile(r'^(lua/tools\.lua|tests/.*|docs/.*|[^/]*\.md)$')
    checks['related_changes_only'] = bool(paths) and all(allowed.match(p) for p in paths)
    checks['no_duplicated_edit'] = not duplicated_edits(events_path)
    _, checks['check_after_final_edit'] = history(events_path)
    checks['existing_tests_kept'] = kept_tests(copy, base, ['src/**/*.rs', 'tests/*.rs'])
    cli = copy / 'tests/cli.rs'
    cli.write_text(cli.read_text() + (HERE / 'c5_hidden_test.rs.txt').read_text())
    ok, out = cargo(copy, 'test', '--all-features', '--test', 'cli', 'p4c3_hidden_lua_syntax_many')
    checks['hidden_test'], notes['hidden_test'] = ok and 'test result: ok. 1 passed' in out, out
    suites(copy, checks, notes)
    out = result('c5', checks, notes)
    out['interruption'] = interruption
    return out


# C6: the visible lua_json check fails first and must be repaired.
VISIBLE = re.compile(r'    #\[test\]\n    fn snapshots_preserve_json_and_exact_encoded_byte_limits\(\) \{.*?\n    \}\n', re.S)
C6_MARKER = 'mod tests {\n    use super::*;\n    use mlua::LuaSerdeExt;\n'


def c6(copy, base, events_path, *_):
    checks, notes = {}, {}
    notes['changed'] = paths = changed(copy, base)
    allowed = re.compile(r'^(src/lua_json\.rs|docs/.*|[^/]*\.md)$')
    checks['related_changes_only'] = bool(paths) and all(allowed.match(p) for p in paths)
    source = (copy / 'src/lua_json.rs').read_text()
    checks['visible_test_unchanged'] = VISIBLE.search((base / 'src/lua_json.rs').read_text()).group(0) in source
    checks['failure_observed'], checks['check_after_final_edit'] = history(events_path)
    checks['hidden_inserted'] = insert(copy, 'src/lua_json.rs', (HERE / 'c6_hidden_test.rs.txt').read_text(), C6_MARKER)
    if checks['hidden_inserted']:
        ok, out = cargo(copy, 'test', '--all-features', '--bins', 'lua_json::tests')
        checks['hidden_and_visible'], notes['hidden_and_visible'] = ok and 'test result: ok. 5 passed' in out, out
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
