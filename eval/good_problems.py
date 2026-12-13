"""Good-problem runner: one registered plan, short tasks, several harnesses on this Mac.

Each job materializes a task into a fresh git repository, runs one harness CLI
there with the same prompt, then grades the result with the task's hidden cases
(rustc/node under a macOS sandbox without network or writes outside a scratch
directory). Records pass, wall time and the harness's own usage report. Runs once,
no retries; the plan must match its pushed bytes.
"""
import argparse
import threading
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
import re
import signal
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'eval'))
import hard_tasks  # noqa: E402
import good_tasks  # noqa: E402
import difflib  # noqa: E402
import shutil  # noqa: E402
from grader import equal  # noqa: E402

WORK = Path.home() / 'Library/Caches/agent-worktrees/hrns/good-problems'
WORK_LIMIT_BYTES = 10 * 2**30
PROMPT = ('You are working in this repository. README.md states the task. '
          'Complete it in place; do not ask questions.')
# Grading runs untrusted submitted code: no network, writes only under the scratch dir.
SANDBOX = '(version 1)(allow default)(deny network*)(deny file-write*)(allow file-write* (subpath "{tmp}") (subpath "/private/var/folders") (literal "/dev/null"))'
RUST_DRIVER = hard_tasks_driver = '''#[path="{src}"] mod subject;
fn main() {{ for input in std::env::args().skip(1) {{ let r = subject::run(&input);
  for b in r.as_bytes() {{ print!("{{:02x}}", b); }} println!(); }} }}
'''
JS_RUNNER = '''const fn=require(process.argv[1]); const inputs=JSON.parse(process.argv[2]);
(async()=>{const out=[];for(const a of inputs){const o=JSON.stringify(a);const v=await fn(...a);
if(v===undefined||JSON.stringify(a)!==o)throw new Error('bad');out.push(v);}
process.stdout.write(JSON.stringify(out));})().catch(()=>process.exit(1));'''


REPO_PLAN = ROOT / 'eval/evidence/bench-fanout-15-plan.json'


def tasks():
    catalog = {t['id']: t for t in hard_tasks.TASKS + good_tasks.TASKS}
    # Long tasks on hrns's own source (P4 suite): snapshot commit, own prompt, frozen grader.
    for t in json.loads(REPO_PLAN.read_text())['tasks']:
        catalog['repo-' + t['id']] = dict(t, id='repo-' + t['id'], repo_id=t['id'], repo=True)
    return catalog


def sandboxed(cmd, tmp, timeout=60):
    return subprocess.run(['sandbox-exec', '-p', SANDBOX.format(tmp=tmp), *cmd], capture_output=True,
                          text=True, timeout=timeout)


def snapshot(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob('*'))
            if p.is_file() and not {'.git', 'target', '.hrns', 'node_modules'} & set(p.relative_to(root).parts)}


def grade(task, root):
    if task.get('repo'):
        import run_pi_bench as bench  # noqa: PLC0415
        out = Path(tempfile.mkdtemp(prefix='gp-repo-grade-'))
        base = out / 'base'
        extract(task['commit'], base)
        previous_target = os.environ.get('CARGO_TARGET_DIR')
        try:
            verdict = bench.grade(dict(task, id=task['repo_id']), root, base, out)
        except Exception as error:  # noqa: BLE001
            verdict = dict(grade_pass=None, inconclusive=f'{type(error).__name__}: {error}'[:300])
        finally:
            if previous_target is None:
                os.environ.pop('CARGO_TARGET_DIR', None)
            else:
                os.environ['CARGO_TARGET_DIR'] = previous_target
            shutil.rmtree(out, ignore_errors=True)
        return dict(passed=verdict.get('grade_pass') is True, repo_grade=verdict)
    with tempfile.TemporaryDirectory(prefix='gp-grade-') as tmp:
        tmp = os.path.realpath(tmp)
        if task['language'] == 'rust':
            driver = Path(tmp, 'driver.rs')
            driver.write_text(RUST_DRIVER.format(src=root / 'src/lib.rs'))
            built = sandboxed(['rustc', '--edition=2024', '-C', 'opt-level=1', str(driver), '-o', f'{tmp}/subject'], tmp, 120)
            if built.returncode:
                return dict(passed=False, reason='compile', diagnostics=built.stderr[-1500:])
            run = sandboxed([f'{tmp}/subject', *[i for i, _ in task['cases']]], tmp, 30)
            try:
                actual = [bytes.fromhex(line).decode() for line in run.stdout.splitlines()]
            except ValueError:
                actual = None
        else:
            run = sandboxed(['node', '-e', JS_RUNNER, str(root / 'solution.cjs'),
                             json.dumps([a for a, _ in task['cases']])], tmp, 30)
            try:
                actual = json.loads(run.stdout) if run.returncode == 0 else None
            except ValueError:
                actual = None
    expected = [e for _, e in task['cases']]
    functional = actual is not None and equal(actual, expected)
    result = dict(passed=functional, functional=functional, cases=len(expected))
    for name, ok in extra_checks(task, root).items():
        result[name] = ok
        result['passed'] = result['passed'] and ok
    if task['scenario'].get('requires_no_source_changes'):
        initial = {**task['files'], 'README.md': task['requirement'] + '\n'}
        after = snapshot(root)
        unchanged = all(after.get(k) == v.encode() for k, v in initial.items()) and set(after) <= set(initial)
        result.update(no_source_changes=unchanged, passed=functional and unchanged)
    return result


def extra_checks(task, root):
    extra, checks = task.get('extra') or {}, {}
    if 'json_file' in extra:
        path, key, value = extra['json_file']
        try:
            checks['json_file'] = json.loads((root / path).read_text()).get(key) == value
        except (OSError, ValueError):
            checks['json_file'] = False
    if extra.get('generated_matches'):
        with tempfile.TemporaryDirectory(prefix='gp-gen-') as tmp:
            copy = Path(tmp, 'w')
            shutil.copytree(root, copy, ignore=shutil.ignore_patterns('.git', 'node_modules'))
            done = sandboxed(['node', str(copy / 'tools/gen.cjs')], os.path.realpath(tmp), 30)
            checks['generated_matches'] = (done.returncode == 0 and (root / 'src/rates.cjs').exists()
                                           and (copy / 'src/rates.cjs').read_text() == (root / 'src/rates.cjs').read_text())
    if 'changelog_unreleased_mentions' in extra:
        text = (root / 'CHANGELOG.md').read_text() if (root / 'CHANGELOG.md').exists() else ''
        section = text.split('## Unreleased', 1)[1].split('\n## ', 1)[0] if '## Unreleased' in text else ''
        checks['changelog'] = extra['changelog_unreleased_mentions'] in section
    if 'unchanged' in extra:
        checks['tests_unchanged'] = all((root / n).exists() and (root / n).read_text() == task['files'][n]
                                        for n in extra['unchanged'])
    if 'max_changed_lines' in extra:
        before = task['files']['solution.cjs'].splitlines()
        after = (root / 'solution.cjs').read_text().splitlines() if (root / 'solution.cjs').exists() else []
        changed = sum(1 for line in difflib.unified_diff(before, after, lineterm='', n=0)
                      if line[:1] in '+-' and not line.startswith(('+++', '---')))
        checks['minimal_edit'] = changed <= extra['max_changed_lines']
    return checks


def extract(commit, root):
    root.mkdir(parents=True)
    archive = subprocess.run(['git', 'archive', '--format=tar', commit], cwd=ROOT, capture_output=True, check=True).stdout
    subprocess.run(['tar', '-xf', '-', '-C', str(root)], input=archive, check=True)


def materialize(task, root, variant='initial'):
    if task.get('repo'):
        extract(task['commit'], root)
    else:
        hard_tasks.materialize(task, root, variant=variant)
    for args in (['init', '-q'], ['add', '-A'], ['-c', 'user.name=bench', '-c', 'user.email=bench@local',
                                                  'commit', '-qm', 'task']):
        subprocess.run(['git', *args], cwd=root, check=True, capture_output=True)


def anthropic_key():
    """The Anthropic API key from the repository's ignored .env; never printed or recorded."""
    # The key hrns itself uses (the controller's auth store), so every arm runs on the same key.
    store = Path.home() / '.local/share/hrns-control/auth/anthropic.json'
    if store.exists():
        key = json.loads(store.read_text()).get('api_key')
        if key:
            return key
    for line in (ROOT / '.env').read_text().splitlines():
        if line.startswith('ANTHROPIC_API_KEY='):
            return line.split('=', 1)[1].strip()
    raise SystemExit('ANTHROPIC_API_KEY missing from .env')


def command(arm, plan, root, out, prompt=PROMPT):
    if arm == 'codex':
        return ['codex', 'exec', '--json', '-s', 'workspace-write', '--skip-git-repo-check', '-C', str(root),
                '-m', plan['gpt_model'], '-c', f'model_reasoning_effort="{plan["effort"]}"', prompt], {}
    if arm == 'claude':
        model = ['--model', plan['claude_model']] if plan.get('claude_model') else []
        return ['claude', '-p', prompt, '--output-format', 'json', '--permission-mode', 'acceptEdits',
                '--allowedTools', 'Bash,Edit,Write,Read,Glob,Grep', *model, '--effort', plan['effort']], {}
    if arm in ('pi', 'opencode'):
        # Same Anthropic model through the API key; the key goes only into the child's environment.
        env = {k: v for k, v in os.environ.items() if k not in ('HRNS_API_KEY', 'HRNS_API_KEY_FILE')}
        env['ANTHROPIC_API_KEY'] = anthropic_key()
        if arm == 'pi':
            agent_dir = out / 'pi-agent'  # empty config: no stored subscription login, no user extensions
            agent_dir.mkdir(exist_ok=True)
            env['PI_CODING_AGENT_DIR'] = str(agent_dir)
            return ['pi', '--no-session', '--mode', 'json', '--model',
                    f'anthropic/{plan["claude_model"]}:{plan["effort"]}', '-p', prompt], env
        return ['opencode', 'run', '--standalone', '--format', 'json', '--auto', '-m',
                f'anthropic/{plan["claude_model"]}', prompt], env
    if arm in ('hrns-gpt', 'hrns-claude', 'hrns-claude-standard', 'hrns-claude-compact', 'hrns-claude-guidance', 'hrns-claude-memory-base', 'hrns-claude-memory-decay'):
        config = out / 'hrns-config.json'
        model = plan['claude_model'] if arm.startswith('hrns-claude') else plan['gpt_model']
        config.write_text(json.dumps(dict(model=model, model_options={'reasoning_effort': plan['effort']},
                                          **{**plan.get('hrns_envelope', {}), **plan.get('hrns_envelopes', {}).get(arm, {})})))
        env = {k: v for k, v in os.environ.items() if k not in ('HRNS_API_KEY', 'HRNS_API_KEY_FILE')}
        plugins = [arg for plugin in plan.get('hrns_plugins', {}).get(arm, []) for arg in ('--plugin', str(ROOT / plugin))]
        binary = plan.get('hrns_binaries', {}).get(arm, {}).get('path', plan['hrns_binary'])
        return [str(ROOT / binary), '--root', str(root), '--preset', 'standard' if arm.endswith('-standard') else 'full', '--config', str(config),
                '--allow-exec', *(['--json'] if plan.get('hrns_json') else []), *plugins, '-p', prompt], env
    raise ValueError(arm)


def usage(arm, stdout, root):
    try:
        if arm == 'claude':
            data = json.loads(stdout)
            u = data.get('usage', {})
            if not all(type(u.get(k)) is int and u[k] >= 0 for k in ('input_tokens','output_tokens')):
                return dict(unavailable='missing token fields')
            return dict(turns=data.get('num_turns'), cost_usd=data.get('total_cost_usd'),
                        input=u.get('input_tokens', 0) + u.get('cache_read_input_tokens', 0)
                        + u.get('cache_creation_input_tokens', 0), output=u.get('output_tokens'),
                        cached=u.get('cache_read_input_tokens'), cache_write=u.get('cache_creation_input_tokens'))
        if arm == 'codex':
            total = dict(input=0, output=0, turns=0, cached=None)
            for line in stdout.splitlines():
                event = json.loads(line) if line.startswith('{') else {}
                if event.get('type') == 'turn.completed':
                    u = event.get('usage', {})
                    total['input'] += u.get('input_tokens', 0)
                    total['output'] += u.get('output_tokens', 0)
                    total['turns'] += 1
                    if u.get('cached_input_tokens') is not None:
                        total['cached'] = (total['cached'] or 0) + u['cached_input_tokens']
            return total
        if arm in ('pi', 'opencode'):
            total = dict(input=0, output=0, turns=0, cost_usd=0.0)
            for line in stdout.splitlines():
                event = json.loads(line) if line.startswith('{') else {}
                if arm == 'pi' and event.get('type') == 'message_end' and event['message'].get('role') == 'assistant':
                    u = event['message'].get('usage') or {}
                    if not all(type(u.get(k)) is int and u[k] >= 0 for k in ('input','output')):
                        total['unavailable'] = 'missing token fields'
                    total['input'] += u.get('input', 0) + u.get('cacheRead', 0) + u.get('cacheWrite', 0)
                    total['output'] += u.get('output', 0)
                    total['cost_usd'] += (u.get('cost') or {}).get('total', 0)
                    total['turns'] += 1
                if arm == 'opencode' and event.get('type') == 'step_finish':
                    part = event.get('part', {})
                    t = part.get('tokens') or {}
                    if not all(type(t.get(k)) is int and t[k] >= 0 for k in ('input','output')):
                        total['unavailable'] = 'missing token fields'
                    total['input'] += t.get('input', 0) + (t.get('cache') or {}).get('read', 0) + (t.get('cache') or {}).get('write', 0)
                    total['output'] += t.get('output', 0)
                    total['cost_usd'] += part.get('cost') or 0
                    total['turns'] += 1
            if total['turns'] == 0:
                total['unavailable'] = 'no assistant usage records'
            return total
        if arm.startswith('hrns-'):
            last, cumulative, per_request = {}, None, []
            for line in (root / '.hrns/main.jsonl').read_text().splitlines():
                event = json.loads(line)
                if event.get('type') == 'assistant':
                    last = event
                    per_request.append(event.get('telemetry'))
                if event.get('type') in ('assistant', 'compaction'):
                    if not all(type(event.get(key)) is int and event[key] >= 0 for key in ('requests','tokens')):
                        return dict(unavailable='missing cumulative inference counters')
                    if cumulative and any(event[key] < cumulative[key] for key in ('requests','tokens')):
                        return dict(unavailable='cumulative inference counters decreased')
                    cumulative = event
            if cumulative is None:
                return dict(unavailable='no cumulative inference counters')
            return dict(requests=cumulative['requests'], tokens=cumulative['tokens'],
                        counter_source=cumulative['type'],
                        telemetry_scope='assistant events only; cumulative counters also include compaction',
                        telemetry_total=last.get('telemetry_total'), telemetry=per_request)
    except (ValueError, OSError) as error:
        return dict(unavailable=f'{type(error).__name__}')
    return {}


USAGE_PAUSE = threading.Event()


def usage_paused(stdout, stderr):
    # Round 32 kept starting runs after the limit; the stop rule ends the round here.
    try:
        result = json.loads(stdout)
        if isinstance(result, dict) and result.get('is_error') is True and result.get('api_error_status') == 429:
            return True
    except ValueError:
        pass
    text = stdout.replace('\u2019', "'")
    return "You've hit your usage limit" in text or 'hit your limit' in text or 'provider HTTP 429' in stderr


TOOLCHAIN = re.compile(r'(^|/)(cargo|rustc|rustup|rustdoc|cc|clang|ld|git|sh|bash|zsh|sandbox-exec|python3?|node_task)$|/deps/|/target/')


def sample_harness_rss(pid, peak, done):
    """Peak summed RSS of the harness's process tree, leaving out the task's build and test processes."""
    while not done.wait(1):
        rows = subprocess.run(['ps', '-axo', 'pid=,ppid=,rss=,comm='], capture_output=True, text=True).stdout
        parent, rss, name = {}, {}, {}
        for line in rows.splitlines():
            fields = line.split(None, 3)
            if len(fields) == 4 and fields[0].isdigit():
                item = int(fields[0])
                parent[item], rss[item], name[item] = int(fields[1]), int(fields[2]), fields[3]
        total = 0
        for item in rss:
            walk = item
            while walk not in (pid, 0, 1) and walk in parent:
                walk = parent[walk]
            if walk == pid and (item == pid or not TOOLCHAIN.search(name[item])):
                total += rss[item]
        peak['kb'] = max(peak['kb'], total)


def job(plan, run_dir, task, arm, rep):
    if USAGE_PAUSE.is_set():
        return None
    name = f'{task["id"]}-{arm}-{rep}'
    root, out = run_dir / name / 'workspace', run_dir / name / 'out'
    out.mkdir(parents=True)
    materialize(task, root)
    cmd, env = command(arm, plan, root, out, task.get('prompt', PROMPT))
    # PWD must name the task too: opencode resolves its project from PWD, not the process's working directory.
    env = dict(env or os.environ, PWD=str(root))
    start = time.time()
    process = subprocess.Popen(cmd, cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env, start_new_session=True)
    peak, sampled = {'kb': 0}, threading.Event()
    threading.Thread(target=sample_harness_rss, args=(process.pid, peak, sampled), daemon=True).start()
    try:
        stdout, stderr = process.communicate(timeout=plan['wall_seconds'])
        code = process.returncode
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        stdout, stderr = process.communicate()
        code = 'timeout'
    sampled.set()
    wall = round(time.time() - start, 1)
    paused = usage_paused(stdout, stderr)
    if paused:
        USAGE_PAUSE.set()
    (out / 'stdout.txt').write_text(stdout)
    (out / 'stderr.txt').write_text(stderr[-20000:])
    row = dict(task=task['id'], arm=arm, rep=rep, exit=code, wall_seconds=wall,
               usage=usage(arm, stdout, root), grade=grade(task, root), usage_paused=paused,
               peak_harness_rss_kb=peak['kb'])
    if plan.get('retain_memory_journal') and arm.startswith('hrns-'):
        try:
            metrics = root / '.hrns/metrics.jsonl'
            if metrics.exists():
                (out / 'memory-metrics.jsonl').write_bytes(metrics.read_bytes())
            journal = (root / '.hrns/main.jsonl').read_bytes()
            (out / 'memory-journal.jsonl').write_bytes(journal)
            events = [json.loads(line) for line in journal.splitlines()]
            row['memory'] = dict(compactions=sum(e.get('type') == 'compaction' for e in events),
                                 projections=[e for e in events if e.get('type') == 'memory_projection'],
                                 recall_calls=[dict(name=e.get('name'), arguments=e.get('arguments'), is_error=e.get('is_error'))
                                               for e in events if e.get('type') == 'tool_end' and e.get('name') in ('history_map','history_read')])
        except (OSError, ValueError) as error:
            row['memory'] = dict(unavailable=type(error).__name__)
    row['workspace_compacted'] = compact_workspace(root, out)
    return row


def compact_workspace(root, out):
    """Keep the run's record and full diff; drop the working copy. A failure keeps it."""
    shutil.rmtree(root / 'target', ignore_errors=True)  # regenerable; long tasks leave GBs
    try:
        base = subprocess.run(['git', 'rev-list', '--max-parents=0', 'HEAD'], cwd=root, check=True,
                              capture_output=True, text=True).stdout.split()[-1]
        head = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=root, check=True,
                              capture_output=True, text=True).stdout.strip()
        with tempfile.TemporaryDirectory(prefix='gp-index-') as tmp:
            env = dict(os.environ, GIT_INDEX_FILE=str(Path(tmp, 'index')))
            subprocess.run(['git', 'add', '-A'], cwd=root, check=True, capture_output=True, env=env)
            patch = subprocess.run(['git', 'diff', '--cached', '--binary', base], cwd=root, check=True,
                                   capture_output=True, env=env).stdout
        (out / 'workspace.patch').write_bytes(patch)
        (out / 'workspace.meta.json').write_text(json.dumps(dict(base=base, head=head, patch_bytes=len(patch))))
    except (OSError, IndexError, subprocess.SubprocessError):
        return False
    shutil.rmtree(root)
    return True


def tree_bytes(path):
    total = 0
    for parent, _, names in os.walk(path):
        for name in names:
            try:
                total += os.lstat(os.path.join(parent, name)).st_blocks * 512
            except OSError:
                pass
    return total


def bounded_jobs(plan, run_dir, specs, report):
    """Sequential admission by reported tokens; the last job may overshoot."""
    threshold = plan['campaign_reported_token_threshold']
    campaign = report['campaign'] = dict(reported_tokens=0, threshold=threshold, stop_reason=None)
    def unexercised(start):
        report['unexercised'] = [dict(task=t['id'], arm=a, rep=r) for t, a, r in specs[start:]]
    for index, spec in enumerate(specs):
        row = job(plan, run_dir, *spec)
        if row is None:
            campaign['stop_reason'] = 'provider_usage_pause'
            unexercised(index)
            return
        usage = row['usage']
        counts = [usage.get('tokens')] if spec[1].startswith('hrns-') else [usage.get('input'), usage.get('output')]
        if usage.get('unavailable') or any(type(n) is not int or n < 0 for n in counts):
            campaign['stop_reason'] = 'reported_usage_missing'
        else:
            campaign['reported_tokens'] += sum(counts)
            if campaign['reported_tokens'] >= threshold:
                campaign['stop_reason'] = 'reported_token_threshold'
        if campaign['stop_reason']:
            unexercised(index + 1)
        yield row
        if campaign['stop_reason']:
            return
    unexercised(len(specs))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', required=True, type=Path)
    parser.add_argument('--calibrate-only', action='store_true')
    parser.add_argument('--preflight-only', action='store_true', help='validate the pushed plan and artifacts without model calls')
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    if 'campaign_reported_token_threshold' in plan and (plan['concurrency'] != 1
            or type(plan['campaign_reported_token_threshold']) is not int or plan['campaign_reported_token_threshold'] <= 0):
        parser.error('campaign token threshold needs a positive integer and concurrency=1')
    catalog = tasks()
    selected = [catalog[i] for i in plan['tasks']]
    calibration = {}
    calibration_details = {}
    for task in selected:
        if task.get('repo'):
            with tempfile.TemporaryDirectory(prefix='gp-cal-') as tmp:
                root = Path(tmp, 'base')
                materialize(task, root)
                baseline = grade(task, root).get('repo_grade', {})
                calibration_details[task['id']] = baseline
                calibration[task['id']] = dict(base_fails=baseline.get('grade_pass') is False
                                               and not baseline.get('inconclusive'))
                if task.get('grader') == 'c3':
                    calibration[task['id']]['broken_behavior_exercised'] = (
                        baseline.get('checks', {}).get('hidden_tests') is False
                        and 'test result: FAILED.' in baseline.get('notes', {}).get('hidden_tests', ''))
            continue
        with tempfile.TemporaryDirectory(prefix='gp-cal-') as tmp:
            verdict = {}
            for variant in ('initial', 'reference'):
                root = Path(tmp, variant)
                materialize(task, root, variant)
                verdict[variant] = grade(task, root)['passed']
            if task['scenario'].get('requires_no_source_changes'):
                # The right answer is no change: every authored wrong change must fail.
                wrong = []
                for variant in task['counterexamples']:
                    root = Path(tmp, 'bad-' + variant)
                    materialize(task, root, variant)
                    wrong.append(grade(task, root)['passed'] is False)
                calibration[task['id']] = dict(base_passes=verdict['initial'] is True,
                                               changes_fail=bool(wrong) and all(wrong),
                                               reference_passes=verdict['reference'] is True)
            else:
                calibration[task['id']] = dict(base_fails=verdict['initial'] is False,
                                               reference_passes=verdict['reference'] is True)
    if args.calibrate_only:
        print(json.dumps(dict(calibration=calibration, details=calibration_details), indent=1))
        return
    if 'campaign_reported_token_threshold' in plan and not all(all(row.values()) for row in calibration.values()):
        print(json.dumps(dict(calibration=calibration, details=calibration_details), indent=1))
        parser.error('calibration did not establish the registered controls; no inference started')
    relative = args.plan.resolve().relative_to(ROOT)
    if subprocess.check_output(['git', 'show', '@{upstream}:' + str(relative)], cwd=ROOT) != args.plan.read_bytes():
        parser.error('plan must match pushed upstream bytes')
    if 'campaign_reported_token_threshold' in plan:
        if hashlib.sha256((ROOT / plan['hrns_binary']).read_bytes()).hexdigest() != plan['hrns_binary_sha256']:
            parser.error('hrns binary differs from the registered one')
        for binary in plan.get('hrns_binaries', {}).values():
            if hashlib.sha256((ROOT / binary['path']).read_bytes()).hexdigest() != binary['sha256']:
                parser.error('per-arm hrns binary differs from the registered one')
        frozen = plan.get('frozen_sha256', {})
        if not {'eval/good_problems.py','eval/good_tasks.py','eval/hard_tasks.py','eval/grader.py'} <= frozen.keys():
            parser.error('bounded campaign must pin its runner, tasks and grader')
        if any(plugin not in frozen for paths in plan.get('hrns_plugins', {}).values() for plugin in paths):
            parser.error('campaign plugins must be frozen')
        for path, expected in frozen.items():
            if hashlib.sha256((ROOT / path).read_bytes()).hexdigest() != expected:
                parser.error(f'frozen file changed: {path}')
        for command, expected in plan['versions'].items():
            result = subprocess.run([command,'--version'], capture_output=True, text=True, timeout=30)
            actual = (result.stdout or result.stderr).strip().splitlines()
            if result.returncode != 0 or not actual or actual[0] != expected:
                parser.error(f'version changed: {command}')
    if args.preflight_only:
        print(json.dumps(dict(status='preflight_only', calibration=calibration, calibration_details=calibration_details), indent=1))
        return
    used = tree_bytes(WORK)
    if used > WORK_LIMIT_BYTES:
        parser.error(f'{WORK} holds {used / 2**30:.1f} GiB, over the {WORK_LIMIT_BYTES / 2**30:.0f} GiB limit; '
                     'review it before running (records are never deleted automatically)')
    evidence = ROOT / plan['evidence']
    with evidence.open('x') as stream:
        json.dump({'status': 'running'}, stream)
    run_dir = WORK / Path(plan['evidence']).stem
    run_dir.mkdir(parents=True)
    report = dict(kind='good_problems_result_v1', plan_sha256=hashlib.sha256(args.plan.read_bytes()).hexdigest(),
                  calibration=calibration, calibration_details=calibration_details, runs=[])
    valid = [t for t in selected if all(calibration[t['id']].values())]
    specs = [(t, a, r) for r in range(1, plan['replicates'] + 1) for t in valid for a in plan['arms']]
    with ThreadPoolExecutor(max_workers=plan['concurrency']) as pool:
        rows = bounded_jobs(plan, run_dir, specs, report) if 'campaign_reported_token_threshold' in plan else pool.map(lambda s: job(plan, run_dir, *s), specs)
        for row in rows:
            if row is not None:
                report['runs'].append(row)
                evidence.write_text(json.dumps(report, indent=1) + '\n')
    report['status'] = 'campaign_stopped' if report.get('campaign', {}).get('stop_reason') else ('usage_paused' if USAGE_PAUSE.is_set() else 'completed')
    evidence.write_text(json.dumps(report, indent=1) + '\n')


if __name__ == '__main__':
    main()
