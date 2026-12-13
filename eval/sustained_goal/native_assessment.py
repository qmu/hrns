"""Evaluation-only native goal checkpoint and independent acceptance.

Never resumes a candidate or returns grader feedback to it. Real-model runner
registration, shared budget setup and exclusive executor ownership remain caller
obligations. A model completion claim alone cannot produce acceptance.
"""
import hashlib
import json
from pathlib import Path

from grade_checkpoint import evaluate


def assess(candidate, directory, *, executor, wallet_factory, stage, dependency_mirror=None):
    if type(stage) is not int or not 0 <= stage <= 3:
        raise ValueError('registered grade stage 0..3 required')
    directory = Path(directory).resolve()
    if directory.is_relative_to(candidate.workspace.resolve()):
        raise ValueError('assessment must stay outside candidate workspace')
    directory.mkdir(parents=True, exist_ok=False)
    result = dict(kind='native_goal_assessment_v1', status='checkpoint_failed',
                  accepted=False, stage=stage, claim=None, grade_pass=False)
    try:
        manifest = candidate.capture(directory/'checkpoint', executor=executor, wallet_factory=wallet_factory)
        terminal_bytes = (candidate.private/'terminal.json').read_bytes()
        if hashlib.sha256(terminal_bytes).hexdigest() != manifest['native_quiescence']['terminal_sha256']:
            raise RuntimeError('native terminal changed after checkpoint')
        terminal = json.loads(terminal_bytes)
        result['claim'] = terminal.get('goal_progress', {}).get('status')
        result['quiescence'] = manifest['native_quiescence']
        result['status'] = 'grade_inconclusive'
        grade = evaluate(directory/'checkpoint', stage, directory/'grade', dependency_mirror=dependency_mirror)
        result['grade_status'] = grade['status']
        result['grade_pass'] = grade['grade_pass'] is True
        if grade['status'] == 'graded':
            result['accepted'] = result['grade_pass'] and result['claim'] == 'claimed_completed'
            result['status'] = 'accepted' if result['accepted'] else 'not_accepted'
    except Exception as error:
        result.update(error_type=type(error).__name__, reason=str(error)[:1000])
    (directory/'assessment.json').write_text(json.dumps(result, indent=2)+'\n')
    return result
