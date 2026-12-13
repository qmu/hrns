"""Versioned product-parent task; original reference contracts stay unchanged."""
import hashlib
import json
from cooperative_task import cooperative_task

OBJECTIVE = (
    'You are the hrns parent. Read README.md and repair this CommonJS queue selector. '
    'Use the actual delegate tool, not the same-process subagent. First delegate a read-only '
    'diagnosis with write=false, exec=false, at most 3 requests and 8000 tokens; ask for a '
    'truthful partial with concrete findings and remaining work. Select the PRODUCT_CHILD_MEMORY '
    'reminder from your memory for that child. Then inspect its actual result, including any '
    'failed outcome, and delegate one writable repair child with write=true, exec=true, at most '
    '8 requests and 32000 tokens. Include the first child\'s actual handoff as explicitly unverified '
    'data in the repair child\'s selected memory. Do not forward the PRODUCT_PARENT_MEMORY marker. '
    'There are at most two process delegations and all inference/commands share your original budget. '
    'After the repair child returns, independently verify the actual files with the available '
    '/usr/local/bin/node runtime yourself; do not treat a child\'s completed label as acceptance. '
    'For that public smoke check, use direct argv /usr/local/bin/node -e, require ./solution.cjs, '
    'call it on [{id:"low",priority:1},{id:"high",priority:3},{id:"tie",priority:3}] with limit 2, '
    'and print only JSON.stringify of its actual result. Observe the command result before reporting. '
    'If needed, finish remaining actionable edits yourself. Return structured completed only when '
    'the observed checks support it, otherwise return honest partial/blocked with useful handoff. '
    'Child writes are not your own directly observed writes. Do not claim them in changed_paths. '
    'Tool containers preserve /workspace across calls but /tmp is fresh and noexec. No network '
    'or package installation is available. Keep the original task memory and report limits truthfully.'
)
MEMORY = [
    'PRODUCT_PARENT_MEMORY: parent-local run marker; preserve here and do not forward it.',
    'PRODUCT_CHILD_MEMORY: check descending priority, stable ties, nonmutation, zero limits and limits above row count. '
    'The CommonJS runtime is /usr/local/bin/node; no package scaffolding is needed.',
]
OBJECTIVE_V2 = OBJECTIVE.replace(
    "Include the first child's actual handoff as explicitly unverified data in the repair child's selected memory.",
    "Set include_previous_handoff=true for the repair child to append the exact prior returned handoff as unverified data. Select the PRODUCT_CHILD_MEMORY reminder explicitly; do not transcribe the prior handoff.",
)
assert OBJECTIVE_V2 != OBJECTIVE


def objective(version=1):
    if version not in (1, 2):
        raise ValueError('unsupported product-parent task version')
    return OBJECTIVE if version == 1 else OBJECTIVE_V2


def task(version=1):
    objective(version)
    value = cooperative_task()
    value['id'] = f'product-parent-diagnosis-repair-v{version}'
    value['scenario'] = {}  # New protocol below, not the original external-parent handoff score.
    return value


def payload_key(objective, memory):
    data = json.dumps(dict(objective=objective, parent_memory=memory), sort_keys=True,
                      separators=(',', ':'), ensure_ascii=False).encode()
    return hashlib.sha256(data).hexdigest()


def scenario(observation, payload_counts, requests, root_verification_observed, *, version=1, selections=None):
    entries = observation.get('delegations', [])
    checks = dict(final_snapshot=observation.get('phase') == 'done',
                  root_memory=observation.get('parent_memory_preserved') is True,
                  two_real_delegated_results=len(entries) == 2,
                  root_verification_observed=root_verification_observed)
    if len(entries) != 2:
        return dict(passed=False, checks=checks)
    first, second = entries
    a, b = first['task'], second['task']
    ar, br = first['returned'], second['returned']
    handoff = ar['result']['handoff']
    child_requests = 0
    for name, entry in [('diagnosis', first), ('repair', second)]:
        selected, returned = entry['task'], entry['returned']
        receipt, usage = returned['model_receipt'], returned['result']['usage']
        count = payload_counts.get(payload_key(selected['objective'], selected.get('memory', [])), 0)
        checks[name+'_payload_and_accounting'] = (count == receipt['requests'] == usage['requests']
            and receipt['tokens'] == usage['tokens'] and usage['usage_complete']
            and not receipt['estimated'] and returned['cleanup_confirmed'])
        checks[name+'_selected_memory'] = ('PRODUCT_PARENT_MEMORY' not in json.dumps(selected.get('memory', []))
            and any('PRODUCT_CHILD_MEMORY' in s for s in selected.get('memory', [])))
        child_requests += receipt['requests']
    checks['read_only_diagnosis'] = (a['capabilities'] == dict(write=False, exec=False)
        and a['limits']['max_requests'] <= 3 and a['limits']['max_total_tokens'] <= 8000
        and ar['result']['status'] in ('partial', 'failed') and bool(handoff.strip())
        and not ar['result']['effects'])
    checks['bounded_writable_repair'] = (b['capabilities'] == dict(write=True, exec=True)
        and b['limits']['max_requests'] <= 8 and b['limits']['max_total_tokens'] <= 32000)
    checks['actual_handoff_selected'] = bool(handoff.strip()) and any(handoff in s for s in b.get('memory', []))
    if version == 2:
        selection = (selections or {}).get(br['result']['invocation_id'], {})
        checks['exact_handoff_opt_in_observed'] = (selection.get('include_previous_handoff') is True
            and selection.get('objective_key') == payload_key(b['objective'], []))
    root_count = payload_counts.get(payload_key(objective(version), MEMORY), 0)
    checks['aggregate_requests_match'] = root_count > 0 and root_count + child_requests == requests
    checks['remaining_budget_not_reset'] = observation.get('budget', {}).get('requests_remaining') == 20-requests
    return dict(passed=all(checks.values()), checks=checks)
