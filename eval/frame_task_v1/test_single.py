import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from .comparison import CLIENTS, design
from .live import registered_slot, run_campaign
from .single import run_single
from .test_comparison import accepted


class IndependentCell(unittest.TestCase):
    def plan(self,client='hrns'):
        return dict(design(),execution_scope=dict(kind='independent_cell_v1',client=client))

    def test_one_selected_cell_no_ratios_no_replay_even_after_unknown(self):
        for client in ['hrns','claude','opencode']:
            for status in ['accepted','rejected','inconclusive']:
                with self.subTest(client=client,status=status),tempfile.TemporaryDirectory() as temp:
                    out=Path(temp)/'run';calls=[]
                    def run(p,c,path,**kwargs):
                        calls.append((c,path));r=accepted(c)
                        if status=='rejected':r['native_completed']=False
                        if status=='inconclusive':r['client_usage_reconciles']=False
                        return r
                    report=run_single(self.plan(client),out,cell_runner=run)
                    self.assertEqual(report['record']['status'],status)
                    self.assertEqual(calls,[(client,out/f'cell-{CLIENTS.index(client)}-{client}')])
                    self.assertEqual(report['ratios'],{})
                    with self.assertRaises(FileExistsError):run_single(self.plan(client),out,cell_runner=run)
                    self.assertEqual(len(calls),1)

    def test_invalid_scope_never_creates_output_or_runs_campaign(self):
        with tempfile.TemporaryDirectory() as temp:
            for scope in [None,{},dict(kind='independent_cell_v1',client='other'),dict(kind='independent_cell_v1',client='hrns',extra=True)]:
                plan=self.plan();plan['execution_scope']=scope;out=Path(temp)/'run'
                with self.assertRaises(ValueError):run_single(plan,out)
                self.assertFalse(out.exists())
            with self.assertRaises(ValueError):run_campaign(self.plan(),Path(temp)/'campaign')

    def test_selected_slot_requires_exact_claim_and_no_existing_attempt(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);plan=self.plan();plan['output']='run';run=root/'run';run.mkdir()
            (run/'plan.json').write_text(json.dumps(plan));cell=run/'cell-2-hrns'
            with patch('frame_task_v1.live.ROOT',root):
                registered_slot(plan,'hrns',cell)
                with self.assertRaises(ValueError):registered_slot(plan,'claude',run/'cell-3-claude')
                with self.assertRaises(ValueError):registered_slot(plan,'hrns',run/'wrong')
                cell.mkdir()
                with self.assertRaises(ValueError):registered_slot(plan,'hrns',cell)
                cell.rmdir();(run/'result.json').write_text('{}')
                with self.assertRaises(ValueError):registered_slot(plan,'hrns',cell)

    def test_registered_scope_cannot_replace_runner_or_destination(self):
        with tempfile.TemporaryDirectory() as temp:
            plan=self.plan();plan['output']='somewhere'
            with patch('frame_task_v1.single.verify_pushed',return_value=plan):
                with self.assertRaises(ValueError):run_single(plan,Path(temp)/'run',registration='plan',cell_runner=lambda *_:None)
                with self.assertRaises(ValueError):run_single(plan,Path(temp)/'run',registration='plan')
                self.assertFalse((Path(temp)/'run').exists())
