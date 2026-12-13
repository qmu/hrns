import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from frame_task_v1.comparison import design,validate_design,classify,stable_hash,CLIENTS
from frame_task_v1.frontends import create,prompt_for
from frame_task_v1.live import run_campaign,execute_cell
from frame_task_v1.task_registry import selected
from frame_task_v1.test_comparison import accepted
from frame_task_v1.test_frontends import runtime_plan
from test_frontend_memory import FakeWorkspace

class JournalController(unittest.TestCase):
    def test_frozen_family_identity_and_limits(self):
        frame=design();journal=design('journal-repair')
        self.assertTrue(validate_design(journal));self.assertNotEqual(frame['seed_sha256'],journal['seed_sha256'])
        self.assertNotEqual(frame['task_sha256'],journal['task_sha256']);self.assertEqual(frame['limits'],journal['limits'])
        self.assertEqual(journal['completion_marker'],'JOURNAL_REPAIR_VERIFIED')
        for name in ['../journal_task_v1','arbitrary.module',None]:
            with self.assertRaises(ValueError):selected(name)
        wrong=dict(journal,completion_marker=frame['completion_marker'])
        with self.assertRaises(ValueError):validate_design(wrong)

    def test_campaign_uses_selected_marker_and_no_synthetic_ratios(self):
        marker=selected('journal-repair')[2]
        def cell(plan,client,output,**_):
            output.mkdir();r=accepted(client);r['final_text']=marker;return r
        with tempfile.TemporaryDirectory() as d:
            report=run_campaign(design('journal-repair'),Path(d)/'campaign',cell_runner=cell)
        self.assertEqual([r['status'] for r in report['rows']],['accepted']*5)
        self.assertTrue(all('hrns_to_peer_tokens' not in p for p in report['comparisons']))
        self.assertEqual(classify(accepted(),marker),'rejected')

    def test_known_parent_spend_with_missing_sdk_aggregate_remains_inconclusive_and_stops(self):
        path=Path(__file__).resolve().parents[1]/'evidence/frame-metadata-revision-run-20261115/cell-1-codex/result.json'
        failure=json.loads(path.read_text());marker=selected('journal-repair')[2]
        self.assertFalse(failure['budget']['estimated']);self.assertFalse(failure['budget']['halted'])
        self.assertEqual(failure['budget']['tokens'],74639)
        self.assertEqual(classify(failure,marker),'inconclusive')
        def cell(plan,client,output,**_):
            output.mkdir()
            if client=='codex':return failure
            row=accepted(client);row['final_text']=marker;return row
        with tempfile.TemporaryDirectory() as d:
            report=run_campaign(design('journal-repair'),Path(d)/'campaign',cell_runner=cell)
        self.assertEqual([r['status'] for r in report['rows']],['accepted','inconclusive','unexercised','unexercised','unexercised'])
        self.assertFalse(report['rows'][1]['budget']['estimated']);self.assertTrue(report['campaign_stopped'])

    def test_five_rendered_bundles_bind_task_and_reject_frame_replacement(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);runtime=runtime_plan(root)
            for client in CLIENTS:
                a=root/(client+'-frame');b=root/(client+'-journal');c=root/(client+'-replacement')
                for p in [a,b,c]:p.mkdir()
                create(runtime,client,FakeWorkspace(),a,0,capture_only=True).candidate_args('SYNTHETIC')
                create(runtime,client,FakeWorkspace(),b,0,capture_only=True,task_name='journal-repair').candidate_args('SYNTHETIC')
                frame=json.loads((a/'effective-frame-frontend.json').read_text());journal=json.loads((b/'effective-frame-frontend.json').read_text())
                self.assertEqual(journal['task_identity']['name'],'journal-repair');self.assertNotEqual(frame['task_identity'],journal['task_identity'])
                with self.assertRaises(ValueError):
                    create(runtime,client,FakeWorkspace(),c,0,task_name='journal-repair',expected_bundle=frame).candidate_args('SYNTHETIC')

    def test_seed_drift_refuses_before_workspace_or_candidate(self):
        class Parent:
            def start(self):pass
            def close(self):return {'clean':True}
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as d,patch('frame_task_v1.live.Workspace') as workspace:
            plan=dict(design('journal-repair'),runtime_plan={'docker':'unused'},runtimes={})
            with patch('frame_task_v1.live.selected',return_value=(SimpleNamespace(seed=lambda:{'README.md':'tampered'}),None,'JOURNAL_REPAIR_VERIFIED')):
                result=execute_cell(plan,'pi',Path(d)/'cell',parent_factory=lambda *args:Parent())
            workspace.assert_not_called();self.assertEqual(result['controller_error_type'],'ValueError');self.assertEqual(result['status'],'inconclusive')
if __name__=='__main__':unittest.main()
