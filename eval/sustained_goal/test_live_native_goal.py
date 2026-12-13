"""New native goal envelope is separate from the previous frozen file trial."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from live_native_goal import validate
from native_goal import READER_ID
from probe_clients import ROOT,digest


class NativeEnvelope(unittest.TestCase):
    def test_new_native_contract_is_pinned_before_environment_or_model_calls(self):
        path=ROOT/'eval/evidence/candidate-goal-live-calibration-20261111/plan.json'
        plan=json.loads(path.read_text())
        plan['kind']='native_goal_development_calibration_v1'
        plan['seed']='eval/sustained_goal/task-development-native-goal/seed'
        plan['goal_contract']=dict(goal_id='sustained',max_invocations=3,grade_stage=3,lifecycle=READER_ID)
        plan['events'][0]['prompt']=(ROOT/'eval/sustained_goal/task-development-native-goal/seed/GOAL.md').read_text()
        plan['cells'][0]['native_goal_policy']=dict(path=str(ROOT/'examples/goal.lua'),sha256=digest(ROOT/'examples/goal.lua'))
        with patch('live_native_goal.validate_environment') as environment:
            validate(path,plan);environment.assert_called_once_with(path,plan)
        changes=[lambda p:p.update(kind='candidate_goal_development_calibration_v1'),
            lambda p:p['goal_contract'].update(max_invocations=4),lambda p:p['goal_contract'].update(goal_id='goal-1'),
            lambda p:p['goal_contract'].update(lifecycle='file'),lambda p:p['cells'][0].pop('native_goal_policy'),
            lambda p:p.update(seed='eval/sustained_goal/task-development-goal/seed'),lambda p:p.update(attempts_per_cell=2),
            lambda p:p['cells'][0]['native_goal_policy'].update(sha256='0'*64),
            lambda p:p['per_run'].update(requests=81),lambda p:p['events'][0].update(prompt='rescue hint'),
            lambda p:p.update(invocation_timeout=301)]
        for change in changes:
            modified=copy.deepcopy(plan);change(modified)
            with self.subTest(change=change),patch('live_native_goal.validate_environment') as environment:
                with self.assertRaises(ValueError):validate(path,modified)
                environment.assert_not_called()


if __name__=='__main__':unittest.main()
