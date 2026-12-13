"""Summarize instrumented fixture observations without changing acceptance."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import statistics

STAGES = ['thread_enter', 'post_enter', 'body_read', 'body_parsed', 'identity_scanned',
          'identity_lock_acquired', 'identity_lock_released', 'request_record_written',
          'response_generated', 'response_record_written', 'response_written',
          'finish_lock_wait', 'finish_lock_acquired']


def stats(xs):
    xs = sorted(xs)
    if not xs:
        return None
    return dict(n=len(xs), mean_ms=statistics.mean(xs), median_ms=statistics.median(xs),
                p90_ms=xs[math.ceil(.9 * len(xs)) - 1], max_ms=xs[-1], sum_ms=sum(xs))


def summarize(cell):
    p = cell / 'model-observations.json'
    data = json.loads(p.read_text())
    complete, incomplete = [], []
    for row in data['rows']:
        t = row.get('timing', {})
        if not all(k in t for k in STAGES) or 'accepted_wall' not in t:
            incomplete.append(row.get('index'))
            continue
        if t['accepted_wall'] > t['thread_enter']['wall']:
            raise ValueError('accept after handler start')
        for field in ['wall', 'thread_cpu']:
            values = [t[k][field] for k in STAGES]
            if values != sorted(values):
                raise ValueError('nonmonotonic timing')
        complete.append(t)
    stages = {}
    for a, b in zip(STAGES, STAGES[1:]):
        stages[a + ' -> ' + b] = {
            field: stats([(t[b][field] - t[a][field]) * 1000 for t in complete])
            for field in ['wall', 'thread_cpu']}
    result = json.loads((cell / 'result.json').read_text())
    return dict(cell=cell.name, original_accepted=result['accepted'],
                invocation_seconds=result.get('elapsed_seconds'),
                resource_stop_reason=result.get('resource_stop_reason'),
                observations_sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
                recorded_rows=len(data['rows']), complete_rows=len(complete),
                incomplete_row_indices=incomplete,
                fixture_errors=[r for r in data['rows'] if 'fixture_error' in r],
                accept_to_handler_wall=stats([(t['thread_enter']['wall'] - t['accepted_wall']) * 1000 for t in complete]),
                stages=stages, controller=json.loads((cell / 'fixture-profile.json').read_text()))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    if a.out.exists():
        raise FileExistsError(a.out)
    cells = sorted(x for x in a.run.glob('cell-*') if x.is_dir())
    if not cells:
        raise ValueError('no cell records')
    result = dict(scope='Descriptive fixture timing; no regrade or causal product claim',
                  cells=[summarize(cell) for cell in cells])
    a.out.write_text(json.dumps(result, indent=2) + '\n')
