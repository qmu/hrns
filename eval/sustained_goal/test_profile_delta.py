"""Reject unfair or unbounded delta cells before any live request."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from profile_delta import validate


class ProfileDeltaContract(unittest.TestCase):
    def test_frozen_envelope_and_tampering(self):
        path=Path(__file__).resolve().parents[1]/'evidence/functional-build-profile-delta-20261111/plan.json'
        plan=json.loads(path.read_text())
        with patch('profile_delta.validate_environment') as environment:
            validate(path,plan)
            environment.assert_called_once_with(path,plan)
        mutations=[lambda p:p['cells'][0].update(binary=p['variants']['candidate']),
                   lambda p:p.update(parent_binary=p['variants']['candidate']),
                   lambda p:p['cells'][3].update(id='cell-0'),
                   lambda p:p['campaign'].update(requests=241),
                   lambda p:p.update(invocation_timeout=200),
                   lambda p:p['events'][0].update(prompt='extra solution hint'),
                   lambda p:p.update(model='different-model'),
                   lambda p:p['runtimes'].pop(p['variants']['candidate'])]
        for mutate in mutations:
            changed=copy.deepcopy(plan);mutate(changed)
            with self.subTest(mutation=mutate), patch('profile_delta.validate_environment') as environment:
                with self.assertRaises(ValueError):
                    validate(path,changed)
                environment.assert_not_called()


if __name__=='__main__':
    unittest.main()
