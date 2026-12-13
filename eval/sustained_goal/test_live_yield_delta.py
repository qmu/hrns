"""Fixed matched-worker ABBA envelope; no real inference."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from live_yield_delta import validate
from native_goal import READER_ID
from probe_clients import ROOT,digest


class YieldDeltaEnvelope(unittest.TestCase):
    def test_budget_order_workers_executor_and_goal_are_frozen(self):
        path=ROOT/'eval/evidence/native-goal-live-calibration-20261111/plan.json'
        plan=json.loads(path.read_text());parent=plan['parent_binary'];baseline=plan['binaries']['hrns']
        candidate=str(Path.home()/'Library/Caches/agent-worktrees/hrns/sustained-goal-pilot-20261111/binaries/hrns-iteration-yield-v1')
        plan.update(kind='iteration_yield_goal_delta_v1',arms=['hrns'],binaries={'hrns':parent},variants=dict(baseline=baseline,candidate=candidate),
            matched_execution_environment=True,wall_clock_telemetry=True,seed='eval/sustained_goal/task-development-yield-delta/seed',
            per_run=dict(tokens=4000000,micro_usd=5000000,requests=60),campaign=dict(tokens=16000000,micro_usd=20000000,requests=240))
        plan['runtimes'][candidate]='fixture-environment-patched'
        plan['events'][0]['prompt']=(ROOT/plan['seed']/'GOAL.md').read_text()
        policy=dict(path=str(ROOT/'examples/goal.lua'),sha256=digest(ROOT/'examples/goal.lua'))
        plan['cells']=[dict(id='cell-'+str(i),arm='hrns',variant=variant,binary=plan['variants'][variant],executor_binary=parent,
            wall_clock_telemetry=True,native_goal_policy=policy) for i,variant in enumerate(['baseline','candidate','candidate','baseline'])]
        with patch('live_yield_delta.validate_environment') as environment:
            validate(path,plan);environment.assert_called_once_with(path,plan)
        changes=[lambda p:p['cells'].reverse(),lambda p:p['cells'][0].update(executor_binary=candidate),
            lambda p:p['cells'][1].update(binary=baseline),lambda p:p['variants'].update(candidate=baseline),
            lambda p:p['cells'][1].update(wall_clock_telemetry=False),lambda p:p['goal_contract'].update(max_invocations=4),
            lambda p:p['goal_contract'].update(grade_stage=0),lambda p:p['per_run'].update(requests=61),
            lambda p:p['campaign'].update(micro_usd=20000001),lambda p:p.update(attempts_per_cell=2),
            lambda p:p.update(invocation_timeout=301),lambda p:p['events'][0].update(prompt='rescue'),
            lambda p:p.update(matched_execution_environment=False)]
        for change in changes:
            modified=copy.deepcopy(plan);change(modified)
            with self.subTest(change=change),patch('live_yield_delta.validate_environment') as environment:
                with self.assertRaises(ValueError):validate(path,modified)
                environment.assert_not_called()


if __name__=='__main__':unittest.main()
