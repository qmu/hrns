"""Reject changes to anything but the preselected executor backend."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from executor_delta import validate


class ExecutorDeltaContract(unittest.TestCase):
    def test_envelope_rejects_unfair_changes(self):
        path=Path(__file__).resolve().parents[1]/'evidence/native-executor-sha-delta-20261111/plan.json'
        plan=json.loads(path.read_text())
        with patch('executor_delta.validate_environment') as environment:
            validate(path,plan);environment.assert_called_once_with(path,plan)
        mutations=[lambda p:p['cells'][1].update(binary=p['parent_binary']),
                   lambda p:p['cells'][0].update(executor_binary=p['executors']['candidate']),
                   lambda p:p.update(wall_clock_telemetry=False),
                   lambda p:p.update(invocation_timeout=200),
                   lambda p:p['campaign'].update(requests=241),
                   lambda p:p['events'][0].update(prompt='solution hint')]
        for mutate in mutations:
            changed=copy.deepcopy(plan);mutate(changed)
            with self.subTest(mutation=mutate),patch('executor_delta.validate_environment') as environment:
                with self.assertRaises(ValueError):validate(path,changed)
                environment.assert_not_called()


if __name__=='__main__':unittest.main()
