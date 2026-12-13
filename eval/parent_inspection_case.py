"""Independent checks for the combined Minimum parent/child feature trial."""
import json

from product_parent_case import payload_key


def assess(observation, payload_counts, seen_outputs, root_objective, memory, requests,
           child_limits=dict(max_requests=4, max_total_tokens=12000), max_requests=16):
    entries = observation.get('delegations', [])
    checks = dict(final_snapshot=observation.get('phase') == 'after_agent_return',
                  root_memory=observation.get('parent_memory') == memory,
                  one_delegation=len(entries) == 1)
    if len(entries) != 1:
        return dict(passed=False, checks=checks)
    selected, returned = entries[0]['task'], entries[0]['returned']
    result, receipt = returned['result'], returned['model_receipt']
    usage = result['usage']
    child_count = payload_counts.get(payload_key(selected['objective'], selected.get('memory', [])), 0)
    root_count = payload_counts.get(payload_key(root_objective, memory), 0)
    checks.update(
        selected_memory=any('CHILD_FEATURE_CONTEXT' in s for s in selected.get('memory', []))
            and all(marker not in s for marker in memory for s in selected.get('memory', [])),
        reduced_capabilities=selected['capabilities'] == dict(write=True, exec=False),
        bounded_child=selected['limits'] == child_limits,
        child_wrote_source=any(e.get('kind') == 'write' and e.get('path') == 'extension.lua'
            and e.get('changed') is True and e.get('outcome') == 'applied' for e in result.get('effects', [])),
        # A failed child's artifact can still be independently verified by its parent.
        truthful_outcome=result['status'] in ('completed', 'partial', 'failed', 'cancelled', 'blocked')
            and returned['exit_code'] == (1 if result['status'] in ('failed', 'cancelled') else 0),
        child_cleanup=returned['cleanup_confirmed'] is True,
        child_accounting=0 < child_count == receipt['requests'] == usage['requests']
            and receipt['tokens'] == usage['tokens'] and usage['usage_complete']
            and not receipt['estimated'] and not usage['estimated']
            and receipt['unaccounted_requests'] == usage['unaccounted_requests'] == 0
            and receipt['scope'] == 'shared_parent_provider',
        global_accounting=root_count > 0 and root_count + child_count == requests,
        remaining_budget=observation.get('budget', {}).get('requests_remaining') == max_requests-requests,
        parent_saw_actual_return=any(value == returned for value in seen_outputs),
    )
    return dict(passed=all(checks.values()), checks=checks)


def payloads(body):
    for item in body.get('input', []):
        if item.get('role') == 'user' and isinstance(item.get('content'), str):
            try:
                value = json.loads(item['content'])
            except ValueError:
                continue
            if isinstance(value, dict) and set(value) == {'objective', 'parent_memory'}:
                yield payload_key(value['objective'], value['parent_memory'])
