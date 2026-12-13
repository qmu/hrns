"""Run the registered P4 C-group campaign 2 once: each task through the real Full TUI
runner (C5 through the observed-event interruption wrapper), then grade it once with
campaign2/grade.py on a private copy. No retries, no regrading.

Usage: run_campaign.py --plan eval/evidence/p4c2-campaign-1-plan.json
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
PY = sys.executable


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def pushed(path):
    relative = Path(path).resolve().relative_to(ROOT)
    return subprocess.check_output(['git', 'show', '@{upstream}:' + str(relative)], cwd=ROOT) == Path(path).read_bytes()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', required=True, type=Path)
    args = parser.parse_args()
    campaign = json.loads(args.plan.read_text())
    if not pushed(args.plan):
        parser.error('campaign plan must match pushed upstream bytes')
    for name, expected in campaign['grader_sha256'].items():
        if digest(ROOT / name) != expected:
            parser.error(f'grader changed: {name}')
    evidence = ROOT / campaign['evidence']
    with evidence.open('x') as stream:
        json.dump({'status': 'running'}, stream)
    result = dict(kind='p4c2_campaign_result_v1', plan_sha256=digest(args.plan), tasks=[])
    env = dict(os.environ, PYTHONPATH=f"{ROOT / 'eval'}:{ROOT / 'eval/legacy_control'}")
    try:
        for task in campaign['tasks']:
            plan_path = ROOT / task['plan']
            plan = json.loads(plan_path.read_text())
            if digest(plan_path) != task['plan_sha256'] or not pushed(plan_path):
                raise RuntimeError(f"task plan changed: {task['id']}")
            runner = ROOT / task['runner']
            run = subprocess.run([PY, str(runner), '--plan', str(plan_path)], cwd=ROOT, env=env,
                                 capture_output=True, text=True, timeout=plan['wall_seconds'] + 900)
            row = dict(id=task['id'], runner_exit=run.returncode, runner_tail=(run.stdout + run.stderr)[-1500:])
            development = ROOT / plan['evidence']
            report = json.loads(development.read_text()) if development.exists() else {}
            row['run_status'] = report.get('status')
            row['final_status'] = report.get('durable_final_status')
            row['usage'] = report.get('usage')
            protected = report.get('protected_directory')
            workspace = Path(protected) / 'workspace' if protected else None
            if not workspace or not workspace.is_dir():
                row['grade'] = dict(grade_pass=None, inconclusive='workspace missing')
            else:
                scratch = Path(tempfile.mkdtemp(prefix=f"p4c2-grade-{task['id']}-",
                                                dir=Path.home() / 'Library/Caches/agent-worktrees/hrns'))
                copy, base = scratch / 'copy', scratch / 'base'
                shutil.copytree(workspace, copy, ignore=shutil.ignore_patterns('target', '.git'), symlinks=True)
                base.mkdir()
                archive = subprocess.Popen(['git', 'archive', '--format=tar', plan['source_commit']], cwd=ROOT,
                                           stdout=subprocess.PIPE)
                subprocess.run(['tar', '-xf', '-', '-C', str(base)], stdin=archive.stdout, check=True)
                archive.stdout.close()
                archive.wait()
                events = copy / '.hrns' / 'main.jsonl'
                argv = [str(copy) if a == 'COPY' else str(base) if a == 'BASE' else str(events) if a == 'EVENTS'
                        else str(development) if a == 'REPORT' else a for a in task['grade']]
                graded = subprocess.run([PY, str(ROOT / 'eval/p4_acceptance/campaign2/grade.py'), *argv],
                                        capture_output=True, text=True, timeout=7200)
                try:
                    row['grade'] = json.loads(graded.stdout)
                except ValueError:
                    row['grade'] = dict(grade_pass=None, inconclusive='grader output unreadable',
                                        tail=(graded.stdout + graded.stderr)[-1500:])
                shutil.rmtree(scratch, ignore_errors=True)
            result['tasks'].append(row)
            evidence.write_text(json.dumps(result, indent=2) + '\n')
        passes = [t['id'] for t in result['tasks'] if t['grade'].get('grade_pass') is True]
        result['passes'] = passes
        result['gate'] = dict(rule=campaign['gate_rule'],
                              met=len(passes) >= 5 and len({'c1', 'c2', 'c3'} & set(passes)) >= 2
                              and {'c4', 'c5'} <= set(passes))
        result['status'] = 'completed'
    except Exception as error:  # noqa: BLE001
        result['status'] = 'failed'
        result['error'] = f'{type(error).__name__}: {error}'[:1000]
    finally:
        evidence.write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
