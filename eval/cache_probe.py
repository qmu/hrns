"""Prompt-cache probe: replay a fixed synthetic transcript against one registered model.

No agent loop and no tools run: each request is the fixed transcript up to that turn.
Arms alternate turn by turn, so they see the same time of day. Each session has its own
salt at the very start of the prompt, so no arm can read another arm's cache. Records
what the provider reports, with null for what it does not. Runs once, with no retries;
the plan and this driver must match their pushed bytes.
"""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import subprocess
import time
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
WORDS = ('request history budget parser module buffer socket thread config error token stream '
         'worker session cache prefix message result source branch commit review harness').split()
CHARS_PER_TOKEN = 3  # Deliberately low for English words, so ceilings are upper bounds.
TOOLS = [{'type': 'function', 'function': {'name': 'read', 'description': 'Read a file.',
          'parameters': {'type': 'object', 'properties': {'path': {'type': 'string'}}}}}]
SECRET_ENV = ('CLOUDFLARE_ACCOUNT_ID', 'CLOUDFLARE_API_TOKEN')


def text(seed, chars):
    out, length, index = [], 0, 0
    while length < chars:
        digest = hashlib.sha256(f'{seed}:{index}'.encode()).digest()
        for byte in digest:
            out.append(WORDS[byte % len(WORDS)])
            length += len(out[-1]) + 1
        index += 1
    return ' '.join(out)[:chars]


def messages(plan, arm, rep, turn):
    """The bytes of one request. Everything before the turn's end is shared by later turns."""
    shape = plan['transcript']
    salt = f'Session {plan["id"]} {arm} {rep}.\n'
    history = [{'role': 'system', 'content': salt + text('system', shape['system_chars'])},
               {'role': 'user', 'content': text('task', shape['user_chars'])}]
    for index in range(turn):
        call = f'call_{index}'
        history.append({'role': 'assistant', 'content': None, 'tool_calls': [
            {'id': call, 'type': 'function', 'function': {'name': 'read', 'arguments': json.dumps({'path': f'src/f{index}.rs'})}}]})
        history.append({'role': 'tool', 'tool_call_id': call, 'content': text(f'tool{index}', shape['tool_result_chars'])})
    if plan['arms'][arm]['dropped_note']:
        history.append({'role': 'system', 'content': f'Budget: {plan["transcript"]["turns"] - turn} model requests remain.'})
    return history


def body(plan, arm, rep, turn):
    return {'model': plan['model'], 'messages': messages(plan, arm, rep, turn), 'tools': TOOLS, 'tool_choice': 'none',
            'max_tokens': plan['max_output_tokens'], 'stream': True, 'stream_options': {'include_usage': True}}


def schedule(plan):
    """Interleave turn by turn, rotating which arm goes first."""
    names = list(plan['arms'])
    for rep in range(1, plan['replicates'] + 1):
        for turn in range(plan['transcript']['turns']):
            for offset in range(len(names)):
                yield names[(turn + offset) % len(names)], rep, turn


def estimate_tokens(plan, arm, rep, turn):
    return len(json.dumps(body(plan, arm, rep, turn))) // CHARS_PER_TOKEN + 1


def ceilings(plan):
    """Worst case: every input token uncached, every output limit reached."""
    specs = list(schedule(plan))
    input_tokens = sum(estimate_tokens(plan, *spec) for spec in specs)
    output_tokens = len(specs) * plan['max_output_tokens']
    price = plan['pricing_usd_per_million_tokens']
    cost = (input_tokens * price['input'] + output_tokens * price['output']) / 1e6
    return dict(requests=len(specs), input_tokens=input_tokens, output_tokens=output_tokens,
                worst_case_cost_usd=round(cost, 2))


def number(usage, *paths):
    for path in paths:
        value = usage
        for key in path.split('/'):
            value = value.get(key) if isinstance(value, dict) else None
        if isinstance(value, int) and not isinstance(value, bool):
            return value
    return None


def usage_row(usage):
    return dict(input_tokens=number(usage, 'prompt_tokens', 'input_tokens'),
                cached_tokens=number(usage, 'prompt_tokens_details/cached_tokens', 'input_tokens_details/cached_tokens',
                                     'prompt_cache_hit_tokens', 'cache_read_input_tokens'),
                cache_write_tokens=number(usage, 'prompt_tokens_details/cache_write_tokens',
                                          'input_tokens_details/cache_write_tokens', 'cache_creation_input_tokens'),
                output_tokens=number(usage, 'completion_tokens', 'output_tokens'))


def send(endpoint, token, payload, affinity, timeout):
    """One request, never retried. A failure keeps its class name and status, not its body."""
    row = dict(status=None, headers_ms=None, first_token_ms=None, total_ms=None, error=None,
               **usage_row({}))
    parts = urlsplit(endpoint)
    kind = http.client.HTTPSConnection if parts.scheme == 'https' else http.client.HTTPConnection
    connection = kind(parts.netloc, timeout=timeout)
    headers = {'Content-Type': 'application/json', 'Authorization': f'Bearer {token}', 'Accept': 'text/event-stream'}
    if affinity:
        headers['x-session-affinity'] = affinity
    started = time.monotonic()
    elapsed = lambda: round((time.monotonic() - started) * 1000)  # noqa: E731
    try:
        connection.request('POST', parts.path, json.dumps(payload), headers)
        response = connection.getresponse()
        row['headers_ms'], row['status'] = elapsed(), response.status
        if response.status != 200:
            response.read(65536)
        else:
            for raw in response:
                line = raw.decode('utf-8', 'replace').strip()
                if not line.startswith('data:') or line == 'data: [DONE]':
                    continue
                event = json.loads(line[5:])
                choices = event.get('choices') or [{}]
                delta = choices[0].get('delta') or {}
                if row['first_token_ms'] is None and (delta.get('content') or delta.get('reasoning_content')
                                                      or delta.get('reasoning')):
                    row['first_token_ms'] = elapsed()
                if isinstance(event.get('usage'), dict):
                    row.update(usage_row(event['usage']))
        row['total_ms'] = elapsed()
    except (OSError, ValueError, http.client.HTTPException) as error:
        row['error'] = type(error).__name__
    finally:
        connection.close()
    return row


def run(plan, endpoint, token, write):
    """Apply the stop rule. `write` receives the whole report after every request."""
    report = dict(kind='cache_probe_result_v1', status='running', stop_reason=None, rows=[])
    limit = plan['ceilings']
    spent, failures = 0, 0
    for count, (arm, rep, turn) in enumerate(schedule(plan)):
        estimate = estimate_tokens(plan, arm, rep, turn) + plan['max_output_tokens']
        total_limit = limit['input_tokens'] + limit['output_tokens']
        if count >= limit['requests']:
            report['stop_reason'] = 'request_ceiling'
        elif spent + estimate > total_limit:
            report['stop_reason'] = 'token_ceiling'
        if report['stop_reason']:
            break
        affinity = f'{plan["id"]}-{arm}-{rep}' if plan['arms'][arm]['affinity'] else None
        row = send(endpoint, token, body(plan, arm, rep, turn), affinity, plan['request_timeout_seconds'])
        row.update(arm=arm, replicate=rep, turn=turn)
        report['rows'].append(row)
        reported = (row['input_tokens'] or 0) + (row['output_tokens'] or 0)
        spent += reported or estimate
        failures = 0 if row['status'] == 200 and not row['error'] else failures + 1
        write(report)
        if row['status'] == 429:
            report['stop_reason'] = 'rate_limited'
        elif failures >= plan['stop_after_consecutive_failures']:
            report['stop_reason'] = 'consecutive_failures'
        if report['stop_reason']:
            break
    report['status'] = 'stopped' if report['stop_reason'] else 'completed'
    write(report)
    return report


def pushed(path, root=ROOT):
    relative = Path(path).resolve().relative_to(Path(root).resolve())
    upstream = subprocess.run(['git', 'show', f'@{{upstream}}:{relative}'], cwd=root, capture_output=True)
    return upstream.returncode == 0 and upstream.stdout == Path(path).read_bytes()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', required=True, type=Path)
    parser.add_argument('--print-ceilings', action='store_true', help='compute only; no network')
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    computed = ceilings(plan)
    if args.print_ceilings:
        print(json.dumps(computed, indent=1))
        return
    if computed != plan['ceilings']:
        parser.error('plan ceilings differ from the transcript they describe')
    if not pushed(args.plan) or not pushed(__file__):
        parser.error('plan and driver must match pushed upstream bytes')
    missing = [name for name in SECRET_ENV if not os.environ.get(name)]
    if missing:
        parser.error('missing environment variables: ' + ', '.join(missing))
    endpoint = plan['endpoint_template'].replace('{account_id}', os.environ['CLOUDFLARE_ACCOUNT_ID'])
    evidence = ROOT / plan['evidence']
    plan_sha = hashlib.sha256(args.plan.read_bytes()).hexdigest()
    driver_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with evidence.open('x') as stream:
        json.dump({'status': 'running'}, stream)

    def write(report):
        evidence.write_text(json.dumps(dict(report, plan_sha256=plan_sha, runner_sha256=driver_sha), indent=1) + '\n')
    run(plan, endpoint, os.environ['CLOUDFLARE_API_TOKEN'], write)


if __name__ == '__main__':
    main()
