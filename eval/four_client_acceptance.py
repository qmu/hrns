"""Prospective acceptance contract; never regrades closed v1 campaigns."""
from frame_task_v1.comparison import stable_hash
from frame_task_v1.task_registry import selected

MINIMUM_TESTS={'frame-repair':5,'journal-repair':5,'graph-build':1,'csv-record':2,'ttl-cache':2}
from coding_protocol_v2 import ALIASES
MINIMUM_TESTS.update({alias:MINIMUM_TESTS[base] for alias,base in ALIASES.items()})
VALIDITY=('cleanup_confirmed','runtime_unchanged','frontend_bundle_matches','model_identity_matches',
          'relay_parent_counts_match','parent_policy_matches','parent_usage_reconciles')

def contract(task_name, max_requests, max_tokens):
    if task_name not in MINIMUM_TESTS:
        raise ValueError('unsupported task')
    if type(max_requests) is not int or not 1<=max_requests<=10000 or type(max_tokens) is not int or max_tokens<1:
        raise ValueError('explicit finite registered limits required')
    oracle,_,_=selected(task_name)
    return dict(kind='four_client_acceptance_v3',task_name=task_name,task_sha256=stable_hash(oracle.task()),
        minimum_final_source_tests=MINIMUM_TESTS[task_name],max_requests=max_requests,max_tokens=max_tokens,
        report_policy='native_end_and_nonempty_bounded_report',usage_authority='parent_settlement_ledger')

def assess(record, registered):
    expected=contract(registered['task_name'],registered['max_requests'],registered['max_tokens'])
    if registered!=expected:
        raise ValueError('registered task acceptance contract changed')
    if (not isinstance(record,dict) or record.get('acceptance_contract_sha256')!=stable_hash(registered)
        or record.get('task_name')!=registered['task_name'] or record.get('task_sha256')!=registered['task_sha256']):
        return dict(status='inconclusive',reason='prospective_contract_identity_missing_or_changed')
    budget=record.get('budget',{})
    known=(isinstance(budget,dict) and type(budget.get('requests')) is int and 1<=budget['requests']<=registered['max_requests']
        and type(budget.get('tokens')) is int and 0<=budget['tokens']<=registered['max_tokens']
        and budget.get('estimated') is False and budget.get('halted') is False
        and type(record.get('settlements')) is int and record['settlements']==budget['requests']
        and type(record.get('unresolved_requests')) is int and record['unresolved_requests']==0)
    validity={key:record.get(key) is True for key in VALIDITY}
    if registered['task_name'] in ALIASES:
        validity['grading_transport_matches']=record.get('grading_transport_verified') is True
    counts=record.get('final_source_test_counts',[]);text=record.get('final_text')
    try:report=isinstance(text,str) and bool(text.strip()) and len(text.encode())<=16384
    except UnicodeError:report=False
    functional=record.get('independent_functional_accepted')
    validity['functional_evidence_known']=(record.get('independent_grade_measured') is True and type(functional) is bool)
    components=dict(functional_correctness=functional if validity['functional_evidence_known'] else None,
        independent_grade_contract=record.get('independent_grade_accepted') is True,
        protected_inputs=record.get('public_inputs_preserved') is True,
        final_source_verification=isinstance(counts,list) and any(type(n) is int and n>=registered['minimum_final_source_tests'] for n in counts),
        native_completion=record.get('native_completed') is True,brief_report_present=report,
        clean_candidate_exit=type(record.get('candidate_exit_code')) is int and record['candidate_exit_code']==0,
        no_runtime_limit_failure=all(record.get(k) is False for k in ('timed_out','oom_killed','output_truncated')))
    status='inconclusive' if not known or not all(validity.values()) else 'accepted' if all(components.values()) else 'rejected'
    return dict(status=status,known_usage=known,validity=validity,components=components,
        exact_report_marker_required=False,report_semantic_truth='not_assessed',added_test_meaningfulness='separate_review_required')
