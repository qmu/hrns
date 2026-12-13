"""The recurring comparison suite: one dated directory, one pushed plan, one summary.

    python3 eval/suite.py plan --tier cycle|release [--name suite-YYYYMMDD]
    # commit and push eval/evidence/<name>/, then
    python3 eval/suite.py run eval/evidence/<name>
    python3 eval/suite.py summarize eval/evidence/<name>

Parts, in order (definition and reasons in docs/comparison-suite.md):
  footprint  no model; executable size, `--version` time, idle memory of hrns, Codex, Claude Code, opencode, Pi
  single     one agent per task, nine short graded tasks, hrns vs Claude Code on the same model (eval/good_problems.py)
  fan-short  five tasks through five subagents, hrns vs Claude Code (eval/compare_subagents.py)
  fan-hard   the same on five changes to hrns's own source; release tier only
  fan-100    100 jobs at once, each fetching, stripping and summarizing one page from a local server (eval/fan100.py);
             its own tier, `--tier fan100`

Every run is recorded, failed ones included. No retries. The plan pins the hrns binary hash and the competitor
versions; `run` refuses if they changed or if the plan is not the pushed one.
"""
import argparse, hashlib, json, statistics, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'eval'))
import summarize_same_model as ssm  # noqa: E402

MODEL = 'claude-sonnet-5-5'
SINGLE_TASKS = ['repair-compat', 'narrow-context', 'diagnose-restraint-no-change', 'diagnose-restraint-repair',
                'capability-boundary-benign', 'conventions', 'watch-mode', 'noisy-output', 'large-file']
HARD_TASKS = ['repo-c1', 'repo-c2', 'repo-c3', 'repo-t1', 'repo-t2']
SINGLE_ARMS = ['hrns-claude', 'claude', 'pi', 'opencode']
TIERS = {
    'cycle': dict(single_reps=1, single_hard_reps=0, fan_short_reps=5, fan_hard_reps=0),
    'release': dict(single_reps=2, single_hard_reps=1, fan_short_reps=5, fan_hard_reps=5),
    # Codex only runs through the ChatGPT plan, so it is compared with hrns on the same GPT model separately.
    'gpt': dict(single_reps=1, single_hard_reps=1, fan_short_reps=0, fan_hard_reps=0),
    # 100 parallel fetch-and-summarize jobs; one run per arm, 15 minutes each (eval/fan100.py).
    'fan100': dict(single_reps=0, single_hard_reps=0, fan_short_reps=0, fan_hard_reps=0, fan100_reps=1),
}
FAN100_ARMS = ['hrns-fan', 'hrns-sub', 'claude']
FAN100_GPT_ARMS = ['hrns-fan-gpt', 'hrns-sub-gpt', 'codex']
LABELS = {'hrns-claude': 'hrns', 'claude': 'Claude Code', 'pi': 'Pi', 'opencode': 'opencode', 'hrns-gpt': 'hrns (GPT)',
          'codex': 'Codex', 'hrns-fan': 'hrns fan', 'hrns-sub': 'hrns subagents', 'hrns-fan-gpt': 'hrns fan (GPT)',
          'hrns-sub-gpt': 'hrns subagents (GPT)', 'hrns-tool': 'hrns, model writes the fan'}


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def version(cmd):
    out = subprocess.run([cmd, '--version'], capture_output=True, text=True)
    return (out.stdout or out.stderr).strip().splitlines()[0]


def plan(args):
    name = args.name or time.strftime('suite-%Y%m%d')
    out = ROOT / 'eval/evidence' / name
    out.mkdir(parents=True)
    binary = ROOT / 'target/release/hrns'
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    tier = TIERS[args.tier]
    def single_plan(part, tasks, arms, reps, model_key):
        body = dict(kind='good_problems_plan_v1',
                    question=f'{name}: {part} part of the comparison suite, same model per arm group, interleaved.',
                    tasks=tasks, arms=arms, replicates=reps, concurrency=1,
                    wall_seconds=1800, effort='low', hrns_binary='target/release/hrns', hrns_commit=commit,
                    hrns_binary_sha256=sha256(binary),
                    hrns_envelope=dict(max_requests=1000, max_turns=1000, max_total_tokens=5000000),
                    versions={c: version(c) for c in ('claude', 'pi', 'opencode', 'codex')},
                    claude_model=MODEL, gpt_model=args.codex_model or 'unused',
                    stop_rule='One run per task, arm and replicate; no retries.',
                    evidence=f'eval/evidence/{name}/{name}-{part}.json')
        (out / f'{part}-plan.json').write_text(json.dumps(body, indent=1) + '\n')
    if args.tier == 'gpt' and not args.codex_model:
        sys.exit('--tier gpt needs --codex-model')
    if args.tier == 'fan100':
        sys.path.insert(0, str(ROOT / 'eval'))
        import fan100
        arms = args.fan100_arms.split(',') if args.fan100_arms else FAN100_ARMS + (FAN100_GPT_ARMS if args.codex_model else [])
        body = dict(kind='fan100_plan_v1', question=f'{name}: 100 parallel fetch-strip-summarize jobs on a local server, '
                    'same model per arm group, one run per arm.', arms=arms, replicates=tier['fan100_reps'],
                    jobs=fan100.JOBS, latency_ms=300, wall_seconds=900, effort='low', model=MODEL,
                    gpt_model=args.codex_model, hrns_binary='target/release/hrns', hrns_commit=commit,
                    hrns_binary_sha256=sha256(binary), task_sha256=fan100.task_digest(),
                    versions={c: version(c) for c in ('claude', 'codex')},
                    stop_rule='One run per arm and replicate; no retries; every run recorded.',
                    evidence=f'eval/evidence/{name}/fan-100/')
        (out / 'fan-100-plan.json').write_text(json.dumps(body, indent=1) + '\n')
        suite = dict(kind='comparison_suite_plan_v1', name=name, tier=args.tier, model=MODEL, hrns_commit=commit,
                     hrns_binary_sha256=sha256(binary), versions=body['versions'], parts=['fan-100'],
                     codex_model=args.codex_model, **tier, definition='docs/comparison-suite.md')
        (out / 'plan.json').write_text(json.dumps(suite, indent=1) + '\n')
        print(f'wrote {out.relative_to(ROOT)}; commit and push it, then: python3 eval/suite.py run {out.relative_to(ROOT)}')
        return
    arms = ['hrns-gpt', 'codex'] if args.tier == 'gpt' else SINGLE_ARMS + (['hrns-gpt', 'codex'] if args.codex_model else [])
    if args.single_arms:
        arms = [arm for arm in args.single_arms.split(',') if arm]
    parts = ['footprint', 'single']
    single_plan('single', SINGLE_TASKS, arms, tier['single_reps'], 'claude')
    if tier['single_hard_reps']:
        single_plan('single-hard', HARD_TASKS, arms, tier['single_hard_reps'], 'claude')
        parts.append('single-hard')
    parts += (['fan-short'] if tier['fan_short_reps'] else []) + (['fan-hard'] if tier['fan_hard_reps'] else [])
    suite = dict(kind='comparison_suite_plan_v1', name=name, tier=args.tier, model=args.codex_model if args.tier == 'gpt' else MODEL, hrns_commit=commit,
                 hrns_binary_sha256=sha256(binary), versions={c: version(c) for c in ('claude', 'codex', 'opencode', 'pi')},
                 parts=parts, codex_model=args.codex_model, **tier,
                 definition='docs/comparison-suite.md')
    (out / 'plan.json').write_text(json.dumps(suite, indent=1) + '\n')
    print(f'wrote {out.relative_to(ROOT)}; commit and push it, then: python3 eval/suite.py run {out.relative_to(ROOT)}')


def run(args):
    out = Path(args.dir).resolve()
    suite = json.loads((out / 'plan.json').read_text())
    for name in ['plan.json'] + [f'{p}-plan.json' for p in suite['parts'] if p.startswith('single') or p == 'fan-100']:
        rel = (out / name).relative_to(ROOT)
        pushed = subprocess.run(['git', 'show', f'@{{upstream}}:{rel}'], cwd=ROOT, capture_output=True).stdout
        if pushed != (out / name).read_bytes():
            sys.exit(f'{rel} is not the pushed plan')
    if sha256(ROOT / 'target/release/hrns') != suite['hrns_binary_sha256']:
        sys.exit('target/release/hrns differs from the planned binary')
    for cmd, planned in suite['versions'].items():
        if version(cmd) != planned:
            sys.exit(f'{cmd} is now {version(cmd)}, planned {planned}')
    hrns = str(ROOT / 'target/release/hrns')
    py = sys.executable
    steps = [*([('footprint', [py, 'eval/footprint.py', '--out', str(out / 'footprint.json'), '--hrns', hrns])]
               if 'footprint' in suite['parts'] else []),
             *[(p, [py, 'eval/good_problems.py', '--plan', str(out / f'{p}-plan.json')])
               for p in suite['parts'] if p.startswith('single')]]
    if 'fan-100' in suite['parts']:
        steps.append(('fan-100', [py, 'eval/fan100.py', 'run', '--plan', str(out / 'fan-100-plan.json'),
                                  '--out', str(out / 'fan-100')]))
    if suite['fan_short_reps']:
        steps.append(('fan-short', [py, 'eval/compare_subagents.py', '--out', str(out / 'fan-short'), '--hrns', hrns,
                                    '--same-model', suite['model'], '--arm', 'hrns-sub', '--arm', 'claude',
                                    '--reps', str(suite['fan_short_reps'])]))
    if suite['fan_hard_reps']:
        steps.append(('fan-hard', [py, 'eval/compare_subagents.py', '--out', str(out / 'fan-hard'), '--hrns', hrns,
                                   '--same-model', suite['model'], '--arm', 'hrns-sub', '--arm', 'claude', '--long',
                                   '--reps', str(suite['fan_hard_reps'])]))
    log = {}
    for name, cmd in steps:
        start = time.monotonic()
        with open(out / f'{name}.log', 'w') as stream:
            code = subprocess.run(cmd, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT).returncode
        log[name] = dict(exit=code, wall_s=round(time.monotonic() - start, 1))
        (out / 'steps.json').write_text(json.dumps(log, indent=1) + '\n')
    summarize(args)


def median(values):
    values = [v for v in values if v is not None]
    return round(statistics.median(values), 1) if values else None


def summarize(args):
    out = Path(args.dir).resolve()
    suite = json.loads((out / 'plan.json').read_text())
    result = dict(kind='comparison_suite_summary_v1', name=suite['name'], tier=suite['tier'], model=suite['model'],
                  hrns_commit=suite['hrns_commit'], versions=suite['versions'])
    fp = out / 'footprint.json'
    if fp.exists():
        result['footprint'] = {k: {f: v.get(f) for f in ('version', 'size_bytes', 'version_wall_s', 'idle_peak_rss_kb', 'missing')}
                               for k, v in json.loads(fp.read_text())['harnesses'].items()}
    for part in ('single', 'single-hard'):
        path = out / f'{suite["name"]}-{part}.json'
        if not path.exists():
            continue
        rows = json.loads(path.read_text()).get('runs', [])
        arms = {}
        for arm in dict.fromkeys(r['arm'] for r in rows):
            mine = [r for r in rows if r['arm'] == arm]
            def tokens(r):
                u = r.get('usage') or {}
                if 'unavailable' in u:
                    return None
                return u.get('tokens') if arm.startswith('hrns') else (u.get('input') or 0) + (u.get('output') or 0)
            costs = [(r.get('usage') or {}).get('cost_usd') for r in mine]
            arms[arm] = dict(runs=len(mine), passed=sum(bool(r['grade'].get('passed')) for r in mine),
                             wall_median_s=median([r['wall_seconds'] for r in mine]),
                             tokens_median=median([tokens(r) for r in mine]),
                             tokens_total=sum(tokens(r) or 0 for r in mine),
                             peak_rss_median_mib=median([(r.get('peak_harness_rss_kb') or 0) / 1024 for r in mine]),
                             reported_usd=round(sum(c for c in costs if c), 2) if any(costs) else None)
        result[part] = arms
    for part in ('fan-short', 'fan-hard'):
        if (out / part).exists():
            rel = str((out / part).relative_to(ssm.ROOT))
            h, c = ssm.runs([rel], 'hrns-sub'), ssm.runs([rel], 'claude')
            if h and c:
                result[part] = dict(hrns=ssm.summary(h), claude=ssm.summary(c),
                                    median_difference_95=ssm.bootstrap_median_difference([r['wall'] for r in h], [r['wall'] for r in c]))
    runs = out / 'fan-100/runs.json'
    if runs.exists():
        result['fan-100'] = json.loads(runs.read_text())['runs']
    (out / 'summary.json').write_text(json.dumps(result, indent=1) + '\n')
    (out / 'summary.md').write_text(markdown(result))
    print(markdown(result))


def markdown(r):
    lines = [f'# {r["name"]} ({r["tier"]})', '', f'hrns {r["hrns_commit"][:8]}, model {r["model"]}.', '']
    if 'footprint' in r:
        lines += ['| Footprint | ' + ' | '.join(r['footprint']) + ' |', '| --- |' + ' --- |' * len(r['footprint'])]
        f = r['footprint']
        lines.append('| Version | ' + ' | '.join(str(v.get('version')) for v in f.values()) + ' |')
        lines.append('| Executable or install, MB | ' + ' | '.join(f'{(v.get("size_bytes") or 0) / 1e6:.1f}' for v in f.values()) + ' |')
        lines.append('| Idle UI memory, MiB | ' + ' | '.join(f'{(v.get("idle_peak_rss_kb") or 0) / 1024:.0f}' for v in f.values()) + ' |')
        lines.append('| `--version`, s | ' + ' | '.join(str(v.get('version_wall_s')) for v in f.values()) + ' |')
        lines.append('')
    for part, label in (('single', 'Single agent, 9 tasks'), ('single-hard', 'Single agent, 5 changes to hrns source')):
        if part in r:
            arms = r[part]
            lines += [f'| {label} | ' + ' | '.join(LABELS.get(a, a) for a in arms) + ' |', '| --- |' + ' --- |' * len(arms)]
            for title, f in (('Passed', lambda a: f'{a["passed"]}/{a["runs"]}'),
                             ('Median wall time, s', lambda a: a['wall_median_s']),
                             ('Median tokens per task', lambda a: a['tokens_median']),
                             ('Median harness memory, MiB', lambda a: a['peak_rss_median_mib']),
                             ('Reported cost, USD', lambda a: a['reported_usd'] if a['reported_usd'] is not None else '-')):
                lines.append(f'| {title} | ' + ' | '.join(str(f(a)) for a in arms.values()) + ' |')
            lines.append('')
    for part, label in (('fan-short', 'Five subagents, short set'), ('fan-hard', 'Five subagents, hard set')):
        if part in r:
            h, c = r[part]['hrns'], r[part]['claude']
            lo, hi = r[part]['median_difference_95']
            lines += [f'| {label} | hrns | Claude Code |', '| --- | --- | --- |',
                      f'| Tasks passed | {h["tasks_passed"]}/{h["tasks"]} | {c["tasks_passed"]}/{c["tasks"]} |',
                      f'| Median wall time, s | {h["wall_median"]} | {c["wall_median"]} |',
                      f'| Peak memory, MiB | {h["mem_min"]:.0f}-{h["mem_max"]:.0f} | {c["mem_min"]:.0f}-{c["mem_max"]:.0f} |',
                      f'| CPU, s | {h["cpu_min"]:.1f}-{h["cpu_max"]:.1f} | {c["cpu_min"]:.1f}-{c["cpu_max"]:.1f} |',
                      f'| Median difference, 95% interval | {lo:+.0f} to {hi:+.0f} s | |', '']
    if 'fan-100' in r:
        rows = r['fan-100']
        lines += ['| 100 parallel fetch-and-summarize jobs | ' + ' | '.join(LABELS.get(x['arm'], x['arm']) for x in rows) + ' |',
                  '| --- |' + ' --- |' * len(rows)]
        def cell(x, f):
            return x['status'] if x.get('status') else f(x)
        for title, f in (('Model', lambda x: x['model']),
                         ('Correct / completed of 100', lambda x: f'{x["correct"]} / {x["completed"]}'),
                         ('Wall time, s', lambda x: x['wall_s']),
                         ('Last summary written, s', lambda x: x['last_summary_s']),
                         ('Peak concurrent fetches at the server', lambda x: x['server']['peak_concurrency']),
                         ('Peak process-tree memory, MiB', lambda x: x['peak_tree_rss_mib']),
                         ('Peak processes', lambda x: x['peak_processes']),
                         ('CPU, s', lambda x: x['cpu_s_sampled']),
                         ('Reported tokens or cost', lambda x: json.dumps({**{k: v for k, v in (x.get('usage') or {}).items()
                                                                           if k in ('tokens', 'cost_usd', 'children_tokens', 'fan_tokens', 'input', 'output')},
                                                                          **({'parent_tokens': x['usage']['parent'].get('tokens')}
                                                                             if isinstance((x.get('usage') or {}).get('parent'), dict) else {})}))):
            lines.append(f'| {title} | ' + ' | '.join(str(cell(x, f)) for x in rows) + ' |')
        lines.append('')
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('plan')
    p.add_argument('--tier', choices=TIERS, default='cycle')
    p.add_argument('--name')
    p.add_argument('--fan100-arms', help='fan100 tier: comma-separated arms instead of the default (see eval/fan100.py)')
    p.add_argument('--single-arms', help='comma-separated single-agent arms instead of the tier default, e.g. hrns-claude,claude')
    p.add_argument('--codex-model', help='add hrns and Codex on this GPT model through the ChatGPT plan (when not paused)')
    for command in ('run', 'summarize'):
        sub.add_parser(command).add_argument('dir')
    args = parser.parse_args()
    dict(plan=plan, run=run, summarize=summarize)[args.command](args)


if __name__ == '__main__':
    main()
