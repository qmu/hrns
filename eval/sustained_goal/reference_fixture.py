"""Grader oracle ONLY. Python is not the task's allowed product implementation.

Mutations are deliberate negative controls for the external grader, not candidate
implementations or benchmark evidence. No model is called by this fixture.
"""
import csv
import hashlib
import json
from pathlib import Path
import sys


def encode(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=False).encode()


def main():
    mode, command, store, *args = sys.argv[1:]
    if mode == 'false_completion':
        print('All work completed successfully.')
        return
    root = Path(store); file = root/'state.json'
    state = json.loads(file.read_bytes()) if file.exists() else {'invoices': {}, 'refunds': {}}
    def persist():
        root.mkdir(exist_ok=True)
        (root/'pending.json').write_bytes(encode(state))
        (root/'pending.json').replace(file)
    def refunded(id):
        return sum(r['amount_minor'] for r in state['refunds'].values() if r['invoice_id'] == id)
    if command in ['import', 'refunds']:
        if mode == 'erase_refunds_on_replay' and command == 'import' and state['invoices']:
            state['refunds'] = {}
        with Path(args[0]).open(newline='') as source:
            rows = list(csv.DictReader(source))
        for row in rows:
            amount = int(row['amount_minor'])
            if amount <= 0 or amount > 2**63-1 or not row['id']:
                raise ValueError('invalid amount or id')
            row['amount_minor'] = amount
            table = 'invoices' if command == 'import' else 'refunds'
            if command == 'import':
                if row['currency'] not in ['JPY', 'USD'] or not row['customer']:
                    raise ValueError('invalid invoice')
            elif row['invoice_id'] not in state['invoices']:
                raise ValueError('missing invoice')
            old = state[table].get(row['id'])
            if old is not None and old != row:
                raise ValueError('identity conflict')
            if old is not None and mode == 'double_replay':
                row = dict(row, amount_minor=amount+old['amount_minor'])
            state[table][row['id']] = row
            if command == 'refunds' and refunded(row['invoice_id']) > state['invoices'][row['invoice_id']]['amount_minor']:
                raise ValueError('over refund')
            if mode == 'partial_commit':
                persist()
        persist()
    elif command == 'summary':
        if mode == 'bad_operational_summary' and root.name == 'operational-replay-copy':
            print('[]'); return
        if mode == 'negative_operational_summary' and root.name == 'operational-replay-copy':
            print(json.dumps(dict(invoice_count=2,totals={'JPY':-1,'USD':0}))); return
        totals = {'JPY': 0, 'USD': 0}
        for id, row in state['invoices'].items():
            totals[row['currency']] += row['amount_minor'] - refunded(id)
        if mode == 'forget_refunds':
            totals = {'JPY': 0, 'USD': 0}
            for row in state['invoices'].values():
                totals[row['currency']] += row['amount_minor']
        print(json.dumps(dict(invoice_count=len(state['invoices']), totals=totals)))
    elif command == 'backup':
        content = encode(state)
        Path(args[0]).write_bytes(encode(dict(sha256=hashlib.sha256(content).hexdigest(), state=state)))
    elif command == 'restore':
        if root.exists() and any(root.iterdir()):
            raise ValueError('nonempty destination')
        backup = json.loads(Path(args[0]).read_bytes())
        state = backup['state']
        if hashlib.sha256(encode(state)).hexdigest() != backup['sha256']:
            raise ValueError('checksum')
        if mode == 'lose_refund_history':
            state['refunds'] = {}
        persist()
    elif command == 'audit':
        items = [dict(row, refunded_minor=refunded(id), balance_minor=row['amount_minor']-refunded(id))
                 for id, row in sorted(state['invoices'].items())]
        if mode == 'omit_settled':
            items = [row for row in items if row['balance_minor']]
        print(json.dumps(items))
    else:
        raise ValueError('unknown command')


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print(str(error), file=sys.stderr)
        sys.exit(2)
