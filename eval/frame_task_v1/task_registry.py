"""Fixed built-in repair families; no plan-selected imports or external callbacks."""
def selected(name):
    from coding_protocol_v2 import ALIASES,selected as protocol_selected
    if name in ALIASES:return protocol_selected(name)
    if name=='frame-repair':
        from . import oracle
        from .qualify import grade_submission
        return oracle,grade_submission,'FRAME_REPAIR_VERIFIED'
    if name=='journal-repair':
        from journal_task_v1 import oracle
        from journal_task_v1.qualify import grade_submission
        return oracle,grade_submission,'JOURNAL_REPAIR_VERIFIED'
    if name=='graph-build':
        from graph_task_v1 import oracle
        return oracle,oracle.grade_submission,None
    if name in ('csv-record','ttl-cache'):
        from types import SimpleNamespace
        from stable_tasks_v1.tasks import task,seed
        from stable_tasks_v1.qualify import grade_submission
        return SimpleNamespace(task=lambda:task(name),seed=lambda:seed(name)),grade_submission,None
    raise ValueError('unsupported frozen repair family')


def comparison_profile(name):
    """Explicit prospective common Rust/test profile; old selected() is unchanged."""
    selected(name)
    from schedule_task_v1.qualify import IMAGE
    from four_client_acceptance import MINIMUM_TESTS
    result=dict(task_name=name,rust_image=IMAGE,minimum_final_source_tests=MINIMUM_TESTS[name])
    from coding_protocol_v2 import ALIASES,PROMPT
    if name in ALIASES:result['required_prompt']=PROMPT
    return result
