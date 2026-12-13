"""Frozen candidate-driven goal calibration envelope."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from live_goal import validate


class GoalEnvelope(unittest.TestCase):
    def test_frozen_goal_and_budget_contract(self):
        path=Path(__file__).resolve().parents[1]/'evidence/candidate-goal-live-calibration-20261111/plan.json'
        plan=json.loads(path.read_text())
        with patch('live_goal.validate_environment') as environment:
            validate(path,plan);environment.assert_called_once_with(path,plan)
        changes=[lambda p:p['goal_contract'].update(max_invocations=4),
                 lambda p:p['goal_contract'].update(grade_stage=0),
                 lambda p:p.update(invocation_timeout=301),
                 lambda p:p['per_run'].update(requests=81),
                 lambda p:p['events'][0].update(prompt='next-work hint'),
                 lambda p:p['goal_contract'].update(lifecycle='hrns-native-session-goal-v1'),
                 lambda p:p['cells'][0].update(native_goal_policy={'path':'unregistered','sha256':'0'*64}),
                 lambda p:p['cells'][0].update(wall_clock_telemetry=False)]
        for change in changes:
            modified=copy.deepcopy(plan);change(modified)
            with self.subTest(change=change),patch('live_goal.validate_environment') as environment:
                with self.assertRaises(ValueError):validate(path,modified)
                environment.assert_not_called()


if __name__=='__main__':unittest.main()
