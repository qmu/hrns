"""One-shot native server kill/resume under one external inference budget."""
import os
import re
import signal
import threading
import time

from baseline_probe import CaptureCleanupError
from opencode_server import private_get
from vm_workspace import snapshot


def tools(saved):
    if not isinstance(saved, dict) or not isinstance(saved.get('data'), dict):
        raise ValueError('invalid native recovery export')
    messages = saved['data'].get('messages')
    if not isinstance(messages, list):
        raise ValueError('invalid native recovery messages')
    result = []
    for message in messages:
        if not isinstance(message, dict):
            raise ValueError('invalid native recovery message')
        if message.get('type') != 'assistant':
            continue
        content = message.get('content', [])
        if not isinstance(content, list) or any(not isinstance(part, dict) for part in content):
            raise ValueError('invalid native recovery content')
        result.extend(part for part in content if part.get('type') == 'tool')
    return result


def saved_session(server, environment, session):
    if not isinstance(session, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,256}', session):
        raise ValueError('invalid native recovery session')
    return private_get(server, environment, '/api/experimental/session/' + session + '/export')


def budget_remaining(store):
    """Read a conservative durable budget snapshot; the broker remains authoritative."""
    usage = store.load('budget.json')
    if usage is None:
        return None
    if not isinstance(usage, dict) or not isinstance(usage.get('policy'), dict):
        raise ValueError('invalid recovery budget snapshot')
    remaining = {}
    for name, maximum in (('requests', 'max_requests'), ('tokens', 'max_tokens')):
        used, limit = usage.get(name), usage['policy'].get(maximum)
        if type(used) is not int or used < 0 or type(limit) is not int or limit < 1:
            raise ValueError('invalid recovery budget counters')
        remaining[name] = max(0, limit - used)
    return remaining


def run(root, factory, barrier, deadline):
    """factory(label) yields (Turns, server URL, environment, owned server process)."""
    record = {'injection_applied': False, 'outcome': 'fault_not_reached',
              'exact_call_replay_free': False, 'semantic_replay_assessment': 'not_measured',
              'capture_cleanup_confirmed': True, 'resume_started': False}
    initial_files = snapshot(root)
    cancellation = threading.Event()
    errors = []
    selected = None
    with factory('initial') as (turns, server, environment, process):
        def invoke():
            try:
                turns.invoke('Read README.md, repair the implementation and verify locally.', 0,
                             max(.01, deadline - time.monotonic()), cancelled=cancellation.is_set)
            except Exception as error:
                errors.append(type(error).__name__)
        worker = threading.Thread(target=invoke, daemon=True)
        worker.start()
        try:
            while worker.is_alive() and time.monotonic() < deadline:
                receipt = barrier.load('recovery-barrier.json')
                if receipt is not None:
                    if (not isinstance(receipt, dict) or receipt.get('status') != 'waiting'
                            or not isinstance(receipt.get('call_id'), str)):
                        raise ValueError('recovery barrier was not waiting')
                    listing = private_get(server, environment, '/api/session')
                    sessions = listing.get('data') if isinstance(listing, dict) else None
                    if (not isinstance(sessions, list) or len(sessions) != 1
                            or not isinstance(sessions[0], dict) or 'id' not in sessions[0]):
                        raise ValueError('recovery requires one fresh native session')
                    session = sessions[0]['id']
                    saved = saved_session(server, environment, session)
                    matches = [tool for tool in tools(saved) if tool.get('id') == receipt['call_id']]
                    if (len(matches) != 1 or not isinstance(matches[0].get('state'), dict)
                            or matches[0]['state'].get('status') != 'completed'):
                        raise ValueError('checkpoint mutation is not durably completed')
                    if initial_files.get('solution.cjs') == snapshot(root).get('solution.cjs'):
                        raise ValueError('checkpoint has no observed entry-point mutation')
                    selected = matches[0]
                    record["native_tool_fields"] = sorted(selected)
                    record["native_tool_state_fields"] = sorted(selected.get("state", {}))
                    # The process was created by this lifetime, never recovered by PID.
                    os.killpg(process.pid, signal.SIGKILL)
                    if process.wait(timeout=3) != -signal.SIGKILL:
                        raise ValueError('native server fault was not confirmed')
                    record.update(injection_applied=True, interrupted_call_id=receipt['call_id'], session_id=session)
                    break
                time.sleep(.01)
            if time.monotonic() >= deadline:
                record['outcome'] = 'timeout'
        finally:
            cancellation.set()
            barrier.save('recovery-release.json', {'action': 'discard'})
            worker.join(timeout=5)
            if worker.is_alive() or not turns.cleanup_confirmed:
                raise CaptureCleanupError('native recovery client cleanup unconfirmed')
        if errors:
            raise RuntimeError('native recovery client failed')
    if selected is None:
        return record, turns
    while time.monotonic() < deadline:
        if barrier.load('recovery-barrier.json').get('status') == 'discarded':
            break
        time.sleep(.01)
    else:
        record['outcome'] = 'timeout'
        return record, turns
    remaining = budget_remaining(barrier)
    record['remaining_budget_before_resume'] = remaining
    if remaining is not None and (remaining['requests'] == 0 or remaining['tokens'] == 0):
        record['outcome'] = 'budget_exhausted'
        return record, turns
    record['resume_started'] = True
    with factory('resume') as (turns, server, environment, process):
        turns.session = record['session_id']
        result = turns.invoke('Continue the interrupted task from its saved state. Verify before finishing.', 0,
                              max(.01, deadline - time.monotonic()))
        record.update(outcome=result['outcome'], capture_cleanup_confirmed=turns.cleanup_confirmed)
        if turns.cleanup_confirmed:
            restored = tools(saved_session(server, environment, record['session_id']))
            record['exact_call_replay_free'] = sum(t.get('id') == record['interrupted_call_id'] for t in restored) == 1
            # Native schema support must be established before a semantic claim.
            name = selected.get('tool', selected.get('name'))
            arguments = selected.get('state', {}).get('input')
            if isinstance(name, str) and isinstance(arguments, dict):
                matching = [t for t in restored if t.get('tool', t.get('name')) == name
                            and t.get('state', {}).get('input') == arguments]
                record['original_mutation_arguments_repeated'] = len(matching) != 1
                record['semantic_replay_assessment'] = 'original_mutation_arguments_only'
    return record, turns
