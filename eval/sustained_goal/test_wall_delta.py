"""Wall comparison may change only parent telemetry, never agent or deadline."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from wall_delta import validate


class WallDeltaContract(unittest.TestCase):
    def test_registered_envelope_and_unfair_changes(self):
        path=Path(__file__).resolve().parents[1]/'evidence/parent-wall-telemetry-delta-20261111/plan.json'
        plan=json.loads(path.read_text())
        with patch('wall_delta.validate_environment') as environment:
            validate(path,plan);environment.assert_called_once_with(path,plan)
        mutations=[lambda p:p['cells'][1].update(binary=p['parent_binary']),
                   lambda p:p['cells'][1].update(wall_clock_telemetry=1),
                   lambda p:p['cells'][0].update(wall_clock_telemetry=True),
                   lambda p:p.update(invocation_timeout=200),
                   lambda p:p['campaign'].update(requests=241),
                   lambda p:p['events'][0].update(prompt='solution hint')]
        for mutate in mutations:
            changed=copy.deepcopy(plan);mutate(changed)
            with self.subTest(mutation=mutate),patch('wall_delta.validate_environment') as environment:
                with self.assertRaises(ValueError):validate(path,changed)
                environment.assert_not_called()


if __name__=='__main__':unittest.main()
