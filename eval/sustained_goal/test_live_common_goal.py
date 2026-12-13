"""Admission must reject altered comparison bounds before any model call."""
import copy
import json
import sys
from pathlib import Path
import unittest
from unittest.mock import patch
from live_common_goal import validate
from native_goal import READER_ID
from probe_clients import ROOT,digest


class CommonEnvelope(unittest.TestCase):
    def plan(self):
        plan=json.loads((ROOT/'eval/evidence/candidate-goal-live-calibration-20261111/plan.json').read_text())
        plan.update(kind='common_native_command_goal_calibration_v1',command_output_limit=65536,pi_context_window=1050000,python_version=sys.version,
            seed='eval/sustained_goal/task-development-native-goal/seed',pi_native_package='/registered/pi',
            goal_contract=dict(goal_id='sustained',max_invocations=3,grade_stage=3,lifecycle=READER_ID))
        plan['executor']['image']='sha256:4baa7371a7cc96377b378ebcb40df3b7806a512eddd81d5d19cf098f5b762fb0'
        plan['events'][0]['prompt']=(ROOT/plan['seed']/'GOAL.md').read_text()
        plan['cells'][0]['native_goal_policy']=dict(path=str(ROOT/'examples/goal.lua'),sha256=digest(ROOT/'examples/goal.lua'))
        sources={str(p.relative_to(ROOT)) for p in (ROOT/'eval/sustained_goal').glob('*.py')}
        sources|={str(p.relative_to(ROOT)) for p in (ROOT/plan['seed']).rglob('*') if p.is_file()}
        for name in ['pi_native','opencode_native']:
            sources|={str(p.relative_to(ROOT)) for p in (ROOT/'eval/sustained_goal'/name).rglob('*') if p.is_file()}
        sources|={'eval/macos_client_sandbox.py','eval/opencode_server.py','examples/goal.lua'}
        plan['sources']={p:digest(ROOT/p) for p in sources}
        plan['runtimes']={p:'fixture' for p in {*plan['binaries'].values(),plan['node'],plan['pi_native_package'],str(Path(plan['pi_native_package']).parent.parent),plan['dependency_mirror'],str(Path(sys.executable).resolve())}}
        return plan

    def test_budget_output_sources_and_order_cannot_drift_before_environment_admission(self):
        plan=self.plan()
        changes=[lambda p:p.update(pi_context_window=32768),lambda p:p.update(command_output_limit=8192),lambda p:p.update(attempts_per_cell=2),
            lambda p:p['campaign'].update(micro_usd=31000000),lambda p:p['per_run'].update(requests=81),
            lambda p:p['cells'].reverse(),lambda p:p['sources'].pop('eval/sustained_goal/common_executor_clients.py'),
            lambda p:p['runtimes'].pop(p['pi_native_package']),lambda p:p['events'][0].update(prompt='rescue hint')]
        for change in changes:
            modified=copy.deepcopy(plan);change(modified)
            with self.subTest(change=change),patch('live_common_goal.validate_environment') as env:
                with self.assertRaises(ValueError):validate(ROOT/'unused.json',modified)
                env.assert_not_called()

    def test_unpushed_sources_are_rejected_after_matching_environment(self):
        plan=self.plan()
        with patch('live_common_goal.validate_environment'),patch('live_common_goal.subprocess.check_output',return_value=b'changed'):
            with self.assertRaisesRegex(ValueError,'not pushed'):validate(ROOT/'unused.json',plan)

    def composite_plan(self):
        plan=self.plan();plan.update(kind='common_native_command_goal_composite_v2',seed='eval/sustained_goal/task-development-common-goal-v2/seed',
            features=dict(explicit_goal_tools=True,command_record_limit=128,composite_checkpoint=True),
            operational_receipts=dict(invoices=[dict(id='opening-1',customer='北商店',currency='JPY',amount_minor=12345),dict(id='opening-2',customer='Smith, Inc.',currency='USD',amount_minor=2099)],refunds=[]))
        plan['parent_binary']=plan['binaries']['hrns']
        plan['events'][0]['prompt']=(ROOT/plan['seed']/'GOAL.md').read_text()
        sources={str(p.relative_to(ROOT)) for p in (ROOT/'eval/sustained_goal').glob('*.py')}
        sources|={str(p.relative_to(ROOT)) for p in (ROOT/plan['seed']).rglob('*') if p.is_file()}
        for name in ['pi_native','opencode_native','goal_state_tool']:
            sources|={str(p.relative_to(ROOT)) for p in (ROOT/'eval/sustained_goal'/name).rglob('*') if p.is_file()}
        sources|={'eval/macos_client_sandbox.py','eval/opencode_server.py','examples/goal.lua'}
        plan['sources']={p:digest(ROOT/p) for p in sources}
        return plan

    def test_composite_features_receipts_and_source_coverage_are_frozen(self):
        plan=self.composite_plan()
        changes=[lambda p:p.update(parent_binary='/unregistered/old-hrns'),lambda p:p['features'].update(explicit_goal_tools=False),lambda p:p['features'].update(command_record_limit=127),
                 lambda p:p['features'].update(composite_checkpoint=False),lambda p:p['operational_receipts']['invoices'].pop(),
                 lambda p:p['sources'].pop('eval/sustained_goal/goal_state_tool/state.mjs')]
        for change in changes:
            changed=copy.deepcopy(plan);change(changed)
            with patch('live_common_goal.validate_environment') as env,self.assertRaises(ValueError):validate(ROOT/'unused.json',changed)
            env.assert_not_called()

    def test_composite_dispatch_forwards_all_registered_features(self):
        from live_common_goal import run
        import tempfile
        plan=self.composite_plan()
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'plan.json';path.write_text(json.dumps(plan))
            with patch('live_common_goal.validate'),patch('live_common_goal.execute',return_value={'status':'fixture'}) as execute:
                self.assertEqual(run(path),{'status':'fixture'})
                execute.assert_called_once_with(path,plan,common_clients=True,**plan['features'])
