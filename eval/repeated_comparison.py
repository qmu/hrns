"""Aggregate already-adjudicated trials; never acts as a grader or inference runner."""
from collections import Counter
from itertools import combinations
from statistics import median
from math import isfinite

STATUSES = {'accepted', 'rejected', 'inconclusive', 'unexercised'}

def key(row):
    if not isinstance(row, dict) or any(not isinstance(row.get(k), str) or not row[k] for k in ('task', 'client')):
        raise ValueError('explicit task/client required')
    if type(row.get('repeat')) is not int or row['repeat'] < 1:
        raise ValueError('positive repeat required')
    return row['task'], row['client'], row['repeat']

def summarize(order, records):
    scheduled = [key(r) for r in order]
    if not scheduled or len(set(scheduled)) != len(scheduled):
        raise ValueError('nonempty unique schedule required')
    supplied = {}
    for record in records:
        identity = key(record)
        if identity not in scheduled or identity in supplied:
            raise ValueError('unscheduled or duplicate result')
        if record.get('status') not in STATUSES:
            raise ValueError('explicit adjudicated status required')
        for field in ('known_tokens', 'unresolved_reserved_tokens', 'known_micro_usd'):
            value = record.get(field)
            if value is not None and (type(value) is not int or value < 0):
                raise ValueError('invalid usage accounting')
        if record['status'] == 'accepted' and (type(record.get('known_tokens')) is not int or record.get('unresolved_reserved_tokens') != 0):
            raise ValueError('accepted comparison needs known usage and zero unresolved reserve')
        wall = record.get('cell_wall_seconds')
        if wall is not None and (type(wall) not in (int, float) or not isfinite(wall) or wall < 0):
            raise ValueError('invalid whole-cell time')
        if record.get('known_micro_usd') is not None and (not isinstance(record.get('cost_basis'), str) or not record['cost_basis']):
            raise ValueError('explicit cost basis required')
        supplied[identity] = dict(record)
    rows = [supplied.get(k, dict(task=k[0], client=k[1], repeat=k[2], status='unexercised', reason='missing_result')) for k in scheduled]
    bases = {r['cost_basis'] for r in rows if r.get('known_micro_usd') is not None}
    if len(bases) > 1:
        raise ValueError('incompatible cost bases must be reported separately')
    clients = sorted({k[1] for k in scheduled})
    totals = {}
    for client in clients:
        selected = [r for r in rows if r['client'] == client]
        totals[client] = dict(scheduled=len(selected), acceptance_rate=sum(r['status']=='accepted' for r in selected)/len(selected),
            known_micro_usd=sum(r.get('known_micro_usd') or 0 for r in selected),
            missing_cost_records=sum(r['status'] != 'unexercised' and r.get('known_micro_usd') is None for r in selected),
            cell_wall_seconds=sum(r.get('cell_wall_seconds') or 0 for r in selected),
            missing_time_records=sum(r['status'] != 'unexercised' and r.get('cell_wall_seconds') is None for r in selected), statuses=dict(Counter(r['status'] for r in selected)),
            known_tokens=sum(r.get('known_tokens') or 0 for r in selected),
            missing_usage_records=sum(r['status'] != 'unexercised' and r.get('known_tokens') is None for r in selected),
            unresolved_reserved_tokens=sum(r.get('unresolved_reserved_tokens') or 0 for r in selected),
            unknown_reservation_records=sum(r['status'] != 'unexercised' and r.get('unresolved_reserved_tokens') is None for r in selected))
    pairs = []
    for a, b in combinations(clients, 2):
        matched = []
        for task, repeat in sorted({(k[0], k[2]) for k in scheduled}):
            left, right = supplied.get((task, a, repeat)), supplied.get((task, b, repeat))
            if left and right and left['status'] == right['status'] == 'accepted':
                matched.append(dict(task=task, repeat=repeat, numerator_tokens=left['known_tokens'], denominator_tokens=right['known_tokens'],
                    ratio=left['known_tokens']/right['known_tokens'] if right['known_tokens'] > 0 else None))
        ratios = [m['ratio'] for m in matched if m['ratio'] is not None]
        pairs.append(dict(numerator=a, denominator=b, accepted_matches=matched,
            median_ratio=median(ratios) if ratios else None, ratio_count=len(ratios)))
    return dict(rows=rows, totals=totals, pairs=pairs, cost_basis=next(iter(bases),None), general_rank_established=False,
        scope='already-adjudicated records; known consumption and unresolved reservations are separate')
