import json
from pathlib import Path
import tempfile
import unittest
from .comparison import CLIENTS, design
from .live import run_campaign
from .test_comparison import accepted


class CampaignControls(unittest.TestCase):
    def test_order_is_finite_known_rejections_continue_and_failed_cost_is_kept(self):
        seen=[]
        def cell(plan,client,output,**kwargs):
            seen.append(client);output.mkdir();record=accepted(client)
            if client=='pi':record.update(independent_grade_accepted=False,status='rejected')
            else:record['status']='accepted'
            return record
        with tempfile.TemporaryDirectory() as temporary:
            output=Path(temporary)/'run';report=run_campaign(design(),output,cell_runner=cell)
            self.assertEqual(seen,list(CLIENTS));self.assertEqual(report['rows'][0]['budget']['tokens'],100)
            self.assertNotIn('hrns_to_peer_tokens',report['comparisons'][0])
            with self.assertRaises(FileExistsError):run_campaign(design(),output,cell_runner=cell)

    def test_unknown_stops_and_records_remaining_cells_unexercised(self):
        seen=[]
        def cell(plan,client,output,**kwargs):
            seen.append(client);record=accepted(client);record['budget']['estimated']=True;record['status']='inconclusive';return record
        with tempfile.TemporaryDirectory() as temporary:
            report=run_campaign(design(),Path(temporary)/'run',cell_runner=cell)
            self.assertEqual(seen,['pi']);self.assertTrue(report['campaign_stopped'])
            self.assertEqual([r['status'] for r in report['rows']],['inconclusive']+['unexercised']*4)

    def test_draft_cannot_launch_registered_campaign(self):
        from .comparison import verify_files
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaisesRegex(ValueError,'not registered'):verify_files(design(),Path(temporary))

    def test_callback_status_cannot_override_unknown_accounting(self):
        seen=[]
        def cell(plan,client,output,**kwargs):
            seen.append(client);record=accepted(client);record['status']='accepted';record['budget']['estimated']=True;return record
        with tempfile.TemporaryDirectory() as temporary:
            report=run_campaign(design(),Path(temporary)/'run',cell_runner=cell)
            self.assertEqual(seen,['pi']);self.assertTrue(report['campaign_stopped'])

    def test_unhandled_cell_failure_records_stop_without_inventing_zero_cost(self):
        def cell(*_,**__):raise RuntimeError('arbitrary private diagnostic must not be serialized')
        with tempfile.TemporaryDirectory() as temporary:
            out=Path(temporary)/'run';report=run_campaign(design(),out,cell_runner=cell)
            self.assertEqual(report['rows'][0]['budget'],{})
            self.assertEqual(report['rows'][0]['status'],'inconclusive')
            self.assertNotIn('private diagnostic',json.dumps(json.loads((out/'cell-0-pi-controller-error.json').read_text())))

    def test_runtime_change_is_not_a_comparable_cell(self):
        import hashlib
        from .live import runtime_matches
        with tempfile.TemporaryDirectory() as temporary:
            path=Path(temporary)/'runtime';path.write_bytes(b'original')
            plan={'runtimes':{str(path):hashlib.sha256(path.read_bytes()).hexdigest()}}
            self.assertTrue(runtime_matches(plan));path.write_bytes(b'changed')
            self.assertFalse(runtime_matches(plan));path.unlink();self.assertFalse(runtime_matches(plan))

    def test_unexported_source_is_saved_before_workspace_deletion(self):
        from .live import finish_workspace
        class Workspace:
            name='volume';anchor='anchor'
            def __init__(self):self.closed=False;self.exported=False
            def export(self,out,**_):
                out.mkdir();(out/'unfinished.rs').write_text('unpublished work');self.exported=True
            def close(self):
                if not self.exported:raise AssertionError('source deleted before export')
                self.closed=True
        with tempfile.TemporaryDirectory() as temporary:
            workspace=Workspace();record={}
            finish_workspace(workspace,record,Path(temporary),drained=True,native_quiet=True)
            self.assertTrue(workspace.closed);self.assertTrue(record['workspace_cleanup_confirmed'])
            self.assertIn('unfinished.rs',record['recovery_source_manifest'])

    def test_active_writer_or_failed_export_keeps_workspace(self):
        from .live import finish_workspace
        class Workspace:
            name='volume';anchor='anchor'
            def export(self,*_,**__):raise OSError('cannot retain source')
            def close(self):raise AssertionError('must not delete only source')
        with tempfile.TemporaryDirectory() as temporary:
            for drained,quiet in [(False,True),(True,False),(True,True)]:
                record={};finish_workspace(Workspace(),record,Path(temporary),drained=drained,native_quiet=quiet)
                self.assertIn('workspace_retained_for_unknown_writeback',record)
                self.assertNotIn('workspace_cleanup_confirmed',record)

    def test_qualification_never_turns_synthetic_usage_into_efficiency_ratios(self):
        def cell(plan,client,output,**kwargs):
            record=accepted(client);record['status']='accepted';return record
        with tempfile.TemporaryDirectory() as temporary:
            report=run_campaign(design(),Path(temporary)/'run',cell_runner=cell)
            self.assertTrue(all(row['status']=='accepted' for row in report['rows']))
            for pair in report['comparisons']:
                self.assertNotIn('hrns_to_peer_tokens',pair)
                self.assertFalse(pair['model_efficiency_comparison_eligible'])

    def test_registered_cell_cannot_bypass_campaign_claim_order_or_output(self):
        from unittest.mock import patch
        from . import live
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);campaign=root/'run';campaign.mkdir();plan=dict(design(),output='run')
            (campaign/'plan.json').write_text(json.dumps(plan))
            with patch.object(live,'ROOT',root):
                live.registered_slot(plan,'pi',campaign/'cell-0-pi')
                with self.assertRaises(ValueError):live.registered_slot(plan,'pi',root/'another-run')
                with self.assertRaises(FileNotFoundError):live.registered_slot(plan,'codex',campaign/'cell-1-codex')
                progress={'campaign_stopped':False,'rows':[{'client':c,'status':'accepted' if i==0 else 'unexercised'} for i,c in enumerate(CLIENTS)]}
                (campaign/'result.json').write_text(json.dumps(progress))
                live.registered_slot(plan,'codex',campaign/'cell-1-codex')
                with self.assertRaises(ValueError):live.registered_slot(plan,'pi',campaign/'cell-0-pi')
                progress['campaign_stopped']=True;(campaign/'result.json').write_text(json.dumps(progress))
                with self.assertRaises(ValueError):live.registered_slot(plan,'codex',campaign/'cell-1-codex')
