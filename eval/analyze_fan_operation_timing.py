"""Read-only timing decomposition of archived supplied-response Full operations.

Does not rerun a cell, change acceptance, or attribute delays to a component.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import statistics
import tarfile


def distribution(values):
    values = sorted(values)
    return dict(count=len(values), mean_ms=statistics.mean(values),
                median_ms=statistics.median(values),
                p90_ms=values[math.ceil(.9 * len(values)) - 1], max_ms=values[-1])


def analyze(archive):
    observations = records = None
    with tarfile.open(archive, 'r|xz') as stream:
        for member in stream:
            if member.name.endswith('/model-observations.json'):
                if observations is not None:
                    raise ValueError('duplicate observations')
                observations = json.load(stream.extractfile(member))
            elif member.name.endswith('/native/results.jsonl'):
                if records is not None:
                    raise ValueError('duplicate native records')
                records = [json.loads(line) for line in stream.extractfile(member)]
    if observations is None or records is None:
        raise ValueError('missing archived records')
    groups = {}
    for row in observations['rows']:
        if 'fixture_error' in row:
            raise ValueError('fixture errors require separate analysis')
        group = groups.setdefault(row['identity'], {})
        if row['step'] in group:
            raise ValueError('duplicate response step')
        group[row['step']] = row
    children = {row['input']['id']: row for row in records if row['parent'] == 0}
    if set(groups) != set(children):
        raise ValueError('child identities do not match')
    rows = []
    for identity, steps in sorted(groups.items()):
        if set(steps) != {0, 1, 2}:
            raise ValueError('expected three supplied responses')
        handler = [(steps[k]['finished'] - steps[k]['started']) * 1000 for k in range(3)]
        gaps = [(steps[k + 1]['started'] - steps[k]['finished']) * 1000 for k in range(2)]
        span = (steps[2]['finished'] - steps[0]['started']) * 1000
        if min(handler + gaps) < 0 or abs(sum(handler + gaps) - span) > .001:
            raise ValueError('inconsistent sequential timing')
        child = children[identity]
        if child['ok'] is not True or child['output']['exit_code'] != 0:
            raise ValueError('unsuccessful child requires separate analysis')
        rows.append(dict(identity=identity, handler_ms=handler, between_handler_ms=gaps,
                         observed_span_ms=span, child_ms=child['output']['ms']))
    return dict(archive=archive.name, archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
                children=len(rows), handler=distribution([x for row in rows for x in row['handler_ms']]),
                after_read=distribution([row['between_handler_ms'][0] for row in rows]),
                after_exec=distribution([row['between_handler_ms'][1] for row in rows]),
                observed_span=distribution([row['observed_span_ms'] for row in rows]),
                rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    archives = sorted(args.run.glob('cell-*.tar.xz'))
    if not archives:
        raise ValueError('no archives')
    result = dict(scope='Post-run timing observations only; original acceptance unchanged',
                  cells=[analyze(path) for path in archives])
    args.out.write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
