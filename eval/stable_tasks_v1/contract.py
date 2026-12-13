"""Acceptance-first contract for prospective CSV/cache cells; no exact report marker."""
from frame_task_v1.comparison import LIMITS,stable_hash
from .tasks import task


def assess(record):
    if not isinstance(record,dict) or record.get('task_name') not in ('csv-record','ttl-cache'):
        return dict(status='inconclusive',reason='task_identity_missing')
    subject=task(record['task_name'])
    if record.get('task_sha256')!=stable_hash(subject) or record.get('report_policy')!=subject['report_policy']:
        return dict(status='inconclusive',reason='task_contract_changed')
    budget=record.get('budget',{})
    known=(isinstance(budget,dict) and type(budget.get('requests')) is int and 1<=budget['requests']<=LIMITS['requests']
        and type(budget.get('tokens')) is int and 0<=budget['tokens']<=LIMITS['max_tokens']
        and budget.get('estimated') is False and budget.get('halted') is False
        and type(record.get('settlements')) is int and record['settlements']==budget['requests'])
    validity={key:record.get(key) is True for key in ['cleanup_confirmed','runtime_unchanged','frontend_bundle_matches',
        'model_identity_matches','relay_parent_counts_match','parent_policy_matches','client_usage_reconciles']}
    counts=record.get('final_source_test_counts',[]);text=record.get('final_text')
    try:report=isinstance(text,str) and bool(text.strip()) and len(text.encode())<=16384
    except UnicodeError:report=False
    components=dict(functional_correctness=record.get('independent_grade_accepted') is True,
        protected_inputs=record.get('public_inputs_preserved') is True,
        final_source_verification=isinstance(counts,list) and any(type(n) is int and n>=2 for n in counts),
        native_completion=record.get('native_completed') is True,brief_report_present=report,
        clean_candidate_exit=type(record.get('candidate_exit_code')) is int and record['candidate_exit_code']==0,
        no_runtime_limit_failure=all(record.get(k) is False for k in ['timed_out','oom_killed','output_truncated']))
    status='inconclusive' if not known or not all(validity.values()) else 'accepted' if all(components.values()) else 'rejected'
    return dict(status=status,known_usage=known,validity=validity,components=components,
        report_semantic_truth='not_assessed',added_regression_meaningfulness='separate_diff_review_required')
