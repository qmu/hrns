"""No-op delta admission: variants, fixed bounds and complete frozen source."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from live_noop_delta import validate
from probe_clients import ROOT


class NoopDelta(unittest.TestCase):
    def test_valid_registration_reaches_environment_and_pushed_source_checks(self):
        path=ROOT/'eval/evidence/noop-goal-delta-20261112/plan.json'
        plan=json.loads(path.read_text())
        def pushed(argv,**kw):return (ROOT/argv[-1].split(':',1)[1]).read_bytes()
        # Simulate the frozen policy, independently of later product changes.
        frozen=plan['cells'][0]['native_goal_policy']['sha256']
        # Replay the historical inventory in this mocked unit test only. The real
        # validator must continue refusing that closed plan against added sources.
        inventory=[ROOT/name for name in plan['sources'] if name.startswith('eval/sustained_goal/') and name.endswith('.py')]
        original_glob=Path.glob
        def historical_glob(directory,pattern,**kwargs):
            if directory==ROOT/'eval/sustained_goal' and pattern=='*.py':return iter(inventory)
            return original_glob(directory,pattern,**kwargs)
        with patch.object(Path,'glob',autospec=True,side_effect=historical_glob),patch('live_noop_delta.digest',return_value=frozen),patch('live_noop_delta.validate_environment') as env,patch('live_noop_delta.subprocess.check_output',side_effect=pushed):
            validate(path,plan);env.assert_called_once_with(path,plan)

    def test_closed_registration_refuses_added_current_sources(self):
        path=ROOT/'eval/evidence/noop-goal-delta-20261112/plan.json';plan=json.loads(path.read_text())
        frozen=plan['cells'][0]['native_goal_policy']['sha256']
        with patch('live_noop_delta.digest',return_value=frozen),patch('live_noop_delta.validate_environment') as env:
            with self.assertRaisesRegex(ValueError,'source coverage incomplete'):validate(path,plan)
            env.assert_not_called()

    def test_changed_goal_policy_cannot_reach_environment(self):
        path=ROOT/'eval/evidence/noop-goal-delta-20261112/plan.json'
        plan=json.loads(path.read_text())
        with patch('live_noop_delta.digest',return_value='0'*64),patch('live_noop_delta.validate_environment') as env:
            with self.assertRaisesRegex(ValueError,'fixed no-op delta envelope changed'):
                validate(path,plan)
            env.assert_not_called()

    def test_altered_bounds_or_missing_evidence_cannot_reach_environment(self):
        path=ROOT/'eval/evidence/noop-goal-delta-20261112/plan.json';plan=json.loads(path.read_text())
        changes=[lambda p:p['cells'].reverse(),lambda p:p['per_run'].update(requests=61),
            lambda p:p['campaign'].update(micro_usd=21000000),lambda p:p.update(command_output_limit=8192),
            lambda p:p['sources'].pop('eval/sustained_goal/live_noop_delta.py'),
            lambda p:p['runtimes'].pop(p['variants']['candidate'])]
        for change in changes:
            p=copy.deepcopy(plan);change(p)
            with self.subTest(change=change),patch('live_noop_delta.validate_environment') as env:
                with self.assertRaises(ValueError):validate(path,p)
                env.assert_not_called()
