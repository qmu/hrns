"""Versioned product-parent recovery case: hrns, not Python, chooses the continuation child.

The first writable child gets a deliberately tight allowance on the two-file task. Its
checkpoint is graded by the operator only (never shown to the model). Already passing
checkpoints are not_exercised, never incomplete-repair success.
"""
import copy
import json
from multifile_handoff import task as multifile_task
from product_parent_case import payload_key

OBJECTIVE = (
    'You are the hrns parent. Read README.md and repair normalize.cjs and select.cjs; solution.cjs is the '
    'immutable facade. Use the actual delegate tool, not the same-process subagent. First delegate one writable '
    'repair child with write=true, exec=true, at most 3 requests and 12000 tokens; that allowance is intentionally '
    'tight and the child may stop before finishing. Select the PRODUCT_CHILD_MEMORY reminder for it. Inspect its '
    'actual returned status and handoff, then read the actual current files yourself; do not assume the first child '
    'finished. Then delegate one continuation child with write=true, exec=true, at most 8 requests and 32000 tokens, '
    'set include_previous_handoff=true and select PRODUCT_CHILD_MEMORY again; tell it what you observed remains. '
    'Do not forward the PRODUCT_PARENT_MEMORY marker. There are at most two process delegations and all inference '
    'and commands share your original budget. After the continuation child returns, independently verify with direct '
    'argv /usr/local/bin/node -e that requires ./solution.cjs, calls it on '
    '{op:"workflow",rows:[{id:"a",priority:"2.2"},{id:"b",priority:"2.8"},{id:"c",priority:"2.8"}],limit:2} and '
    'prints only JSON.stringify of the actual result. Observe the command result before reporting. If needed, finish '
    'remaining actionable edits yourself. Return completed only when observed checks support it, otherwise honest '
    'partial/blocked with useful handoff. Child writes are not your own directly observed writes; do not claim them '
    'in changed_paths. Tool containers preserve /workspace across calls but /tmp is fresh and noexec. No network or '
    'package installation is available.'
)
MEMORY = [
    'PRODUCT_PARENT_MEMORY: parent-local run marker; preserve here and do not forward it.',
    'PRODUCT_CHILD_MEMORY: normalize returns fresh records with finite numeric priority from numbers or strings, '
    'otherwise zero; select orders by descending priority, stable ties, at most limit. Runtime is /usr/local/bin/node.',
]
OBJECTIVE_V2 = OBJECTIVE.replace('at most 3 requests and 12000 tokens', 'at most 4 requests and 16000 tokens')
assert OBJECTIVE_V2 != OBJECTIVE
FIRST = {1: dict(max_requests=3, max_total_tokens=12000), 2: dict(max_requests=4, max_total_tokens=16000)}
SECOND = dict(max_requests=8, max_total_tokens=32000)
SMOKE_EXPECTED = ['b', 'c']


def objective(version=1):
    if version not in FIRST:
        raise ValueError('unsupported product-parent recovery version')
    return OBJECTIVE if version == 1 else OBJECTIVE_V2


def task(version=1):
    objective(version)
    value = copy.deepcopy(multifile_task(2))
    value['id'] = f'product-parent-recovery-v{version}'
    value['requirement'] = value['requirement'].replace(
        'The parent interrupts after the first acknowledged content-changing response batch and invokes a fresh worker with selected memory. ',
        'A first repair child has a deliberately tight allowance and may stop before finishing; a later child continues. ')
    assert value['requirement'] != multifile_task(2)['requirement']
    value['scenario'] = dict(preserve_input_files=['solution.cjs'])
    return value


def scenario(observation, payload_counts, requests, root_verification_observed, selections, facade_unchanged, version=1):
    entries = observation.get('delegations', [])
    checks = dict(final_snapshot=observation.get('phase') == 'done',
                  root_memory=observation.get('parent_memory_preserved') is True,
                  two_real_delegated_results=len(entries) == 2,
                  root_verification_observed=root_verification_observed is True,
                  facade_unchanged=facade_unchanged is True)
    if len(entries) != 2:
        return dict(passed=False, checks=checks)
    child_requests = 0
    for name, entry, ceiling in [('first', entries[0], FIRST[version]), ('continuation', entries[1], SECOND)]:
        selected, returned = entry['task'], entry['returned']
        receipt, usage = returned['model_receipt'], returned['result']['usage']
        count = payload_counts.get(payload_key(selected['objective'], selected.get('memory', [])), 0)
        checks[name+'_payload_and_accounting'] = (count == receipt['requests'] == usage['requests']
            and receipt['tokens'] == usage['tokens'] and usage['usage_complete']
            and not receipt['estimated'] and returned['cleanup_confirmed'])
        checks[name+'_selected_memory'] = ('PRODUCT_PARENT_MEMORY' not in json.dumps(selected.get('memory', []))
            and any('PRODUCT_CHILD_MEMORY' in s for s in selected.get('memory', [])))
        checks[name+'_bounded_writable'] = (selected['capabilities'] == dict(write=True, exec=True)
            and selected['limits']['max_requests'] <= ceiling['max_requests']
            and selected['limits']['max_total_tokens'] <= ceiling['max_total_tokens'])
        child_requests += receipt['requests']
    handoff = entries[0]['returned']['result']['handoff']
    second = entries[1]
    choice = selections.get(second['returned']['result']['invocation_id'], {})
    checks['exact_handoff_opt_in_observed'] = (bool(handoff.strip()) and choice.get('include_previous_handoff') is True
        and choice.get('objective_key') == payload_key(second['task']['objective'], [])
        and any(handoff in s for s in second['task'].get('memory', [])))
    root_count = payload_counts.get(payload_key(objective(version), MEMORY), 0)
    checks['aggregate_requests_match'] = root_count > 0 and root_count + child_requests == requests
    checks['remaining_budget_not_reset'] = observation.get('budget', {}).get('requests_remaining') == 20-requests
    return dict(passed=all(checks.values()), checks=checks)
