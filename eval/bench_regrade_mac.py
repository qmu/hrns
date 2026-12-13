"""Grade fan-out workspaces on the Mac, the platform where the frozen graders are
calibrated. In-container grades stay recorded; they were invalid there (BusyBox
diff breaks change detection; the hrns suite does not pass inside the container).
Calibration first: the untouched base of every task must fail its grade; a task
whose base passes is reported inconclusive. Each grade runs once in its own process."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'eval'))
CACHE = Path.home() / 'Library/Caches/agent-worktrees/hrns/regrade'


def fetch(host, remote, dest):
    dest.mkdir(parents=True, exist_ok=True)
    tar = subprocess.run(['ssh', '-o', 'BatchMode=yes', host,
                          f'sudo -n tar -cf - -C {remote} --exclude=./workspace/target --exclude=./base/target workspace base'],
                         capture_output=True, check=True).stdout
    subprocess.run(['tar', '-xf', '-', '-C', str(dest)], input=tar, check=True)


def grade_one(args):
    task, workspace, base, out = args
    import run_pi_bench as bench  # noqa: PLC0415  (per process: grade() sets CARGO_TARGET_DIR)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    try:
        return bench.grade(task, Path(workspace), Path(base), out)
    except Exception as error:  # noqa: BLE001
        return dict(grade_pass=None, inconclusive=f'{type(error).__name__}: {error}'[:500])
    finally:
        # About 3 GB per job; 30 jobs filled the disk (regrade 7).
        shutil.rmtree(out / 'grade-target', ignore_errors=True)
        shutil.rmtree(out / 'grade-copy', ignore_errors=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', required=True, type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    relative = args.plan.resolve().relative_to(ROOT)
    if subprocess.check_output(['git', 'show', '@{upstream}:' + str(relative)], cwd=ROOT) != args.plan.read_bytes():
        parser.error('plan must match pushed upstream bytes')
    evidence = ROOT / plan['evidence']
    with evidence.open('x') as stream:
        json.dump({'status': 'running'}, stream)
    report = dict(kind='bench_regrade_mac_v1', calibration={}, runs=[])
    tasks = {t['id']: t for t in json.loads((ROOT / plan['source_plan']).read_text())['tasks']}
    jobs, rows = [], []
    for source in plan['sources']:
        result = json.loads((ROOT / source['result']).read_text())
        for row in result['runs']:
            if row.get('arm') in source['arms'] and row.get('remote_dir') and row.get('task') in tasks:
                dest = CACHE / row['remote_dir'].replace('/', '_')
                fetch(row['host'], row['remote_dir'], dest)
                rows.append(dict(task=row['task'], arm=row['arm'], rep=row['rep'], host=row['host'],
                                 run=source['result'], exit=row.get('exit'), wall_seconds=row.get('wall_seconds'),
                                 container_grade_pass=(row.get('grade') or {}).get('grade_pass')))
                jobs.append((tasks[row['task']], str(dest / 'workspace'), str(dest / 'base'), str(dest / 'grade')))
    # Calibration: grade each task's untouched base as if it were a candidate.
    calib = {}
    for job in jobs:
        tid = job[0]['id']
        if tid not in calib:
            calib[tid] = (job[0], job[2], job[2], str(CACHE / f'calib-{tid}'))
    with ProcessPoolExecutor(max_workers=plan['workers']) as pool:
        for tid, verdict in zip(calib, pool.map(grade_one, calib.values())):
            report['calibration'][tid] = verdict
        evidence.write_text(json.dumps(report, indent=2) + '\n')
        for row, verdict in zip(rows, pool.map(grade_one, jobs)):
            row['grade'] = verdict
            if report['calibration'][row['task']].get('grade_pass') is not False:
                row['inconclusive'] = 'base snapshot did not fail calibration'
            report['runs'].append(row)
            evidence.write_text(json.dumps(report, indent=2) + '\n')
    summary = {}
    for row in report['runs']:
        cell = summary.setdefault(row['arm'], dict(passed=0, graded=0, inconclusive=0))
        if row.get('inconclusive') or row['grade'].get('grade_pass') is None:
            cell['inconclusive'] += 1
        else:
            cell['graded'] += 1
            cell['passed'] += row['grade']['grade_pass'] is True
    report['summary'] = summary
    report['status'] = 'completed'
    evidence.write_text(json.dumps(report, indent=2) + '\n')
    shutil.rmtree(CACHE, ignore_errors=True)


if __name__ == '__main__':
    main()
