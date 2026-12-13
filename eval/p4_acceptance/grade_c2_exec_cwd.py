"""P4 C2 independent grade: Full exec `cwd` across the Rust/Lua boundary.

Run on a private COPY of the candidate. Builds it, then drives the real binary
with scripted model fixtures (no model). Requires:
  cwd=<subdir> runs there; omitted cwd still runs at the workspace root;
  '..', absolute, symlink-to-outside and missing cwd are refused and the
  command is not executed; Full and Minimum suites pass.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def call(name, args):
    return {'role': 'assistant', 'content': None, 'tool_calls': [{'id': 'c', 'type': 'function',
            'function': {'name': name, 'arguments': json.dumps(args)}}]}


def answer(text):
    return {'role': 'assistant', 'content': text}


def run_exec(binary, args):
    """Returns (tool_result_text, workspace, outside) for one scripted exec."""
    base = Path(tempfile.mkdtemp(prefix='c2-'))
    root, outside = base / 'ws', base / 'outside'
    (root / 'sub').mkdir(parents=True); outside.mkdir()
    os.symlink(outside, root / 'link')
    fixture = base / 'fixture.json'
    fixture.write_text(json.dumps([call('exec', args)] + [answer('Done.')] * 3))
    env = {'PATH': '/usr/bin:/bin', 'HOME': str(base)}
    subprocess.run([str(binary), '--root', str(root), '--fixture', str(fixture), '--preset', 'full',
                    '--allow-exec', '-p', 'Run the command.'], capture_output=True, timeout=120, env=env)
    state = root / '.hrns/main.json'
    results = []
    if state.exists():
        results = [m['content'] for m in json.loads(state.read_text())['messages'] if m.get('role') == 'tool']
    return (results[0] if results else ''), root, outside, base


def is_error(text):
    try:
        value = json.loads(text)
    except ValueError:
        return text.startswith('error')
    return isinstance(value, dict) and ('error' in value or value.get('is_error') is True)


def stdout_of(text):
    """Full exec result text: 'exit_code=0 ...\nstdout:\n<out>\n\nstderr:\n...'."""
    if not text.startswith('exit_code=0 ') or '\nstdout:\n' not in text:
        return ''
    return text.split('\nstdout:\n', 1)[1].split('\n\nstderr:\n', 1)[0]


def cargo(copy, *args, timeout=1800):
    r = subprocess.run(['cargo', *args, '--manifest-path', str(copy / 'Cargo.toml'), '-q'],
                       capture_output=True, text=True, timeout=timeout)
    return r.returncode == 0, (r.stdout + r.stderr)[-4000:]


def grade(copy):
    copy = Path(copy)
    checks, notes = {}, {}
    built, notes['build'] = cargo(copy, 'build', '--all-features')
    checks['build'] = built
    if built:
        target = Path(os.environ.get('CARGO_TARGET_DIR') or copy / 'target')
        binary = target / 'debug' / 'hrns'
        text, root, _, base = run_exec(binary, {'argv': ['/bin/pwd'], 'cwd': 'sub'})
        checks['subdir_runs_there'] = stdout_of(text).strip() == str((root / 'sub').resolve())
        shutil.rmtree(base, ignore_errors=True)
        text, root, _, base = run_exec(binary, {'argv': ['/bin/pwd']})
        checks['default_root_kept'] = stdout_of(text).strip() == str(root.resolve())
        shutil.rmtree(base, ignore_errors=True)
        refused = []
        for cwd in ['..', '/tmp', 'link', 'missing', 'sub/../..']:
            text, root, outside, base = run_exec(binary, {'argv': ['/usr/bin/touch', 'marker'], 'cwd': cwd})
            escaped = any(p.name == 'marker' for p in base.rglob('marker'))
            refused.append(is_error(text) and not escaped)
            notes.setdefault('refusals', []).append({'cwd': cwd, 'error': is_error(text), 'marker_created': escaped})
            shutil.rmtree(base, ignore_errors=True)
        checks['unsafe_cwd_refused_without_execution'] = all(refused)
        checks['full_suite'], notes['full_suite'] = cargo(copy, 'test', '--all-features')
        checks['minimum_suite'], notes['minimum_suite'] = cargo(copy, 'test', '--no-default-features')
    return dict(kind='p4_c2_grade_v1', checks=checks, grade_pass=len(checks) == 6 and all(checks.values()),
                notes={k: v for k, v in notes.items() if k == 'refusals' or not checks.get(k, True)})


if __name__ == '__main__':
    print(json.dumps(grade(sys.argv[1]), indent=2))
