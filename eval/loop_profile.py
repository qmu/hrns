"""Content-free descriptive profile of hrns assistant responses, not a quality gate."""
import argparse
from collections import Counter
import json
from pathlib import Path

TOOLS = frozenset(('plan', 'list', 'read', 'search', 'write', 'edit', 'exec',
                   'git_diff', 'research', 'memory'))
MAX_BYTES = 64 * 1024 * 1024


def profile(events):
    responses = []
    for event in events:
        if not isinstance(event, dict) or not isinstance(event.get('type'), str):
            raise ValueError('invalid journal event')
        if event['type'] != 'assistant':
            continue
        message = event.get('message')
        if not isinstance(message, dict):
            raise ValueError('invalid assistant message')
        calls = message.get('tool_calls')
        if calls is None:
            calls = []
        if not isinstance(calls, list):
            raise ValueError('invalid tool calls')
        names, finishing = [], False
        for call in calls:
            function = call.get('function') if isinstance(call, dict) else None
            if not isinstance(function, dict) or not isinstance(function.get('name'), str):
                raise ValueError('invalid tool definition')
            name = function['name']
            names.append(name if name in TOOLS else 'other')
            if name == 'plan':
                try:
                    arguments = json.loads(function['arguments'])
                except (KeyError, TypeError, ValueError):
                    raise ValueError('invalid plan arguments') from None
                if not isinstance(arguments, dict):
                    raise ValueError('invalid plan arguments')
                finishing = finishing or isinstance(arguments.get('finish'), str)
        kind = ('message' if not names else
                'plan_finish' if all(n == 'plan' for n in names) and finishing else
                'plan_only' if all(n == 'plan' for n in names) else
                'inspection_only' if all(n in ('list', 'read', 'search') for n in names) else
                'mixed_or_action')
        usage = event.get('usage')
        tokens = usage.get('total_tokens') if isinstance(usage, dict) else None
        if tokens is not None and (type(tokens) is not int or tokens < 0):
            raise ValueError('invalid token usage')
        measured = tokens is not None and event.get('estimated_usage') is False
        responses.append(dict(index=len(responses) + 1, kind=kind, tools=names,
                              tokens=tokens, measured=measured))
    kinds = {}
    for kind in sorted({r['kind'] for r in responses}):
        rows = [r for r in responses if r['kind'] == kind]
        measured = all(r['measured'] for r in rows)
        kinds[kind] = dict(responses=len(rows), tokens_measured=measured,
                           tokens=sum(r['tokens'] for r in rows) if measured else None)
    measured = bool(responses) and all(r['measured'] for r in responses)
    return dict(kind='hrns_loop_profile', assistant_responses=len(responses),
                tokens_measured=measured,
                tokens=sum(r['tokens'] for r in responses) if measured else None,
                tool_calls=dict(Counter(n for r in responses for n in r['tools'])),
                categories=kinds, responses=responses,
                scope='Observed response usage only; excludes failed requests without assistant events, '
                      'compaction and researcher usage. A finish argument is an attempt, not proof of completion. '
                      'No counterfactual savings or quality conclusion.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('journal', type=Path)
    args = parser.parse_args()
    # Bound even files that grow between stat and read. Never print source text.
    with args.journal.open('rb') as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        parser.error('journal exceeds profile size limit')
    try:
        result = profile(json.loads(line) for line in data.splitlines() if line.strip())
    except (ValueError, UnicodeError):
        parser.error('invalid journal or profile fields')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
