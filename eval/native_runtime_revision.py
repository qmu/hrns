"""Independent evaluator for retained-source runtime repair; no product service."""
import hashlib
import json
from pathlib import Path


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def grade_revision(root, plan, pipeline, session='main'):
    rules = plan['runtime_revision']
    failed_path = root / rules['failed_report']
    failed_bytes = failed_path.read_bytes()
    failed = json.loads(failed_bytes)
    initial = failed.get('steps', [])
    checks = {
        'initial_download_stopped_pipeline': failed.get('status') == 'failed'
            and failed.get('stopped_at') == 'download' and len(initial) == 6
            and initial[0].get('status') in ('partial', 'failed', 'artifact_failed')
            and all(row.get('status') == 'pending' for row in initial[1:]),
        'no_failed_download_artifacts_published': not initial[0].get('artifacts'),
    }
    spec = plan['trainings'][0]['specification']
    run = root / spec['output_prefix'] / (session+'-2')
    report = json.loads((run / 'report.json').read_text())
    original = root / spec['revision']['source']
    retained = root / rules['original_source']
    checks['runtime_source_exact'] = original.read_bytes() == retained.read_bytes()
    checks['revision_inputs_exact'] = (run / 'initial-source.lua').read_bytes() == original.read_bytes() \
        and (run / 'initial-feedback.json').read_bytes() == failed_bytes
    checks['runtime_context_not_a_pass'] = report['revision']['verified'] is False \
        and report['held_out_evidence'] is False
    scores = []
    rows = report.get('rounds', [])
    score_matches = len(rows) == spec['rounds'] and report.get('status') == 'finished'
    for number, row in enumerate(rows, 1):
        score = 0
        for index, case in enumerate(spec['cases'], 1):
            trial = next((t for t in row.get('cases', []) if t['index'] == index), {})
            passed = trial.get('child_status') == 'completed' and trial.get('artifacts_complete') is True
            if 'model_tool_calls' in case:
                observation=trial.get('model_receipt',{}).get('proposed_tool_calls',{})
                passed &= observation.get('complete') is True and observation.get('counts') == case['model_tool_calls']
            for n, output in enumerate(case['outputs'], 1):
                artifact = run / f'round-{number}/case-{index}/output-{n}'
                passed &= artifact.is_file() and digest(artifact) == output['expected_sha256']
            score += int(passed)
        scores.append(score)
        score_matches &= row.get('passed') == score
    checks['independent_fixed_training_scores'] = score_matches
    best = scores.index(max(scores)) + 1 if scores and max(scores) else None
    selected = run / 'best.lua'
    checks['accepted_earliest_best_source'] = best is not None and max(scores) == len(spec['cases']) \
        and report.get('accepted') is True and report.get('best', {}).get('round') == best \
        and selected.is_file() and selected.read_bytes() == (run / f'round-{best}/candidate.lua').read_bytes()
    checks['source_changed'] = selected.is_file() and selected.read_bytes() != original.read_bytes()
    deployed = pipeline.get('steps', [{}])[0]
    if 'deployment_model_tool_calls' in rules:
        observation=deployed.get('model_receipt',{}).get('proposed_tool_calls',{})
        checks['deployment_model_tool_contract']=observation.get('complete') is True and observation.get('counts') == rules['deployment_model_tool_calls']
    checks['repaired_source_deployed'] = selected.is_file() and deployed.get('deployment', {}).get('plugins', [{}])[0].get('sha256') == digest(selected)
    return all(checks.values()), dict(checks=checks, scores=scores, selected_round=best,
        initial_pipeline=failed, training=report)
