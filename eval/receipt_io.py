"""Bounded, nonblocking reads of evaluator-owned regular JSON receipts."""
import json
import os
import re
import stat
from pathlib import Path

JOURNAL_LIMIT = 64 * 1024 * 1024
RECEIPT_NAME = re.compile(r'(?:request|wire-request|input-layout|settlement|completion|provider-error)-[0-9]+\.json\Z')


def unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError('duplicate receipt key')
        result[key] = value
    return result


def read_receipt(path):
    path = Path(path)
    try:
        value = _read_json(path, 16384)
    except FileNotFoundError:
        if not RECEIPT_NAME.fullmatch(path.name):
            raise
        found = None
        for record in _journal(path.parent):
            if record['name'] == path.name:
                found = record['value']
        if found is None:
            raise FileNotFoundError(path)
        return found
    if RECEIPT_NAME.fullmatch(path.name) and os.path.lexists(path.parent / 'receipts.jsonl'):
        if any(record['name'] == path.name for record in _journal(path.parent)):
            raise ValueError('duplicate legacy and journal receipt')
    return value


def _read_json(path, limit):
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid()
                or info.st_size > limit):
            raise ValueError('unsafe receipt')
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError('receipt exceeds limit')
    return json.loads(raw, object_pairs_hook=unique)


def _journal(directory):
    path = directory / 'receipts.jsonl'
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid()
                or info.st_size > JOURNAL_LIMIT):
            raise ValueError('unsafe receipt journal')
        raw = stream.read(JOURNAL_LIMIT + 1)
    if len(raw) > JOURNAL_LIMIT or raw and not raw.endswith(b'\n'):
        raise ValueError('incomplete receipt journal')
    records = []
    for line in raw.splitlines():
        if len(records) >= 65536 or len(line) > 1024 * 1024:
            raise ValueError('receipt journal record limit')
        value = json.loads(line, object_pairs_hook=unique)
        if (not isinstance(value, dict) or set(value) != {'name', 'value'}
                or not isinstance(value['name'], str) or not RECEIPT_NAME.fullmatch(value['name'])
                or not isinstance(value['value'], dict)):
            raise ValueError('invalid receipt journal record')
        records.append(value)
    return records


def list_receipt_names(directory, prefix):
    if prefix not in ('request', 'wire-request', 'input-layout', 'settlement', 'completion', 'provider-error'):
        raise ValueError('invalid receipt prefix')
    directory = Path(directory)
    names = {path.name for path in directory.glob(f'{prefix}-*.json')}
    if os.path.lexists(directory / 'receipts.jsonl'):
        journal_names = {row['name'] for row in _journal(directory) if row['name'].startswith(prefix + '-')}
        if names & journal_names:
            raise ValueError('duplicate legacy and journal receipt')
        names.update(journal_names)
    return sorted(names, key=lambda name: int(name.removeprefix(prefix + '-').removesuffix('.json')))
