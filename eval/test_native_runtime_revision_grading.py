"""Reject forged repair success when independent bytes or original failure disagree."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from native_runtime_revision import grade_revision


class RevisionGradingTests(unittest.TestCase):
    def test_runtime_failure_training_and_deployment_are_all_required(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            def write(name,value):
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                target.write_text(value if isinstance(value,str) else json.dumps(value))
            failed=dict(status='failed',stopped_at='download',steps=[dict(status='partial')]+[dict(status='pending') for _ in range(5)])
            write('failed.json',failed);write('runtime.lua','-- broken');write('retained.lua','-- broken')
            run='training/main-2/'
            write(run+'initial-source.lua','-- broken');write(run+'initial-feedback.json',(root/'failed.json').read_text())
            write(run+'round-1/candidate.lua','-- repaired');write(run+'best.lua','-- repaired')
            write(run+'round-1/case-1/output-1','actual PDF bytes')
            report=dict(status='finished',accepted=True,best=dict(round=1),revision=dict(verified=False),held_out_evidence=False,
                rounds=[dict(passed=1,cases=[dict(index=1,child_status='completed',artifacts_complete=True,model_receipt=dict(proposed_tool_calls=dict(counts={'produce':1,'finish':1},complete=True)))])])
            write(run+'report.json',report)
            spec=dict(output_prefix='training',rounds=1,revision=dict(source='runtime.lua'),cases=[dict(model_tool_calls={'produce':1,'finish':1},outputs=[dict(expected_sha256=hashlib.sha256(b'actual PDF bytes').hexdigest())])])
            plan=dict(runtime_revision=dict(failed_report='failed.json',original_source='retained.lua',deployment_model_tool_calls={'produce':1,'finish':1}),trainings=[dict(specification=spec)])
            pipeline=dict(steps=[dict(model_receipt=dict(proposed_tool_calls=dict(counts={'produce':1,'finish':1},complete=True)),deployment=dict(plugins=[dict(sha256=hashlib.sha256(b'-- repaired').hexdigest())]))])
            self.assertTrue(grade_revision(root,plan,pipeline)[0])
            for name,contents in [(run+'round-1/case-1/output-1','forged'),(run+'initial-feedback.json','{}'),
                    ('runtime.lua','-- edited after execution'),(run+'best.lua','-- untested')]:
                with self.subTest(name=name):
                    original=(root/name).read_text();write(name,contents)
                    self.assertFalse(grade_revision(root,plan,pipeline)[0]);write(name,original)
            wrong=copy.deepcopy(pipeline);wrong['steps'][0]['deployment']['plugins'][0]['sha256']='0'*64
            self.assertFalse(grade_revision(root,plan,wrong)[0])
            for observation in [dict(counts={'produce':2,'finish':1},complete=True),dict(counts={'produce':1,'finish':1},complete=False),{}]:
                wrong=copy.deepcopy(pipeline);wrong['steps'][0]['model_receipt']['proposed_tool_calls']=observation
                self.assertFalse(grade_revision(root,plan,wrong)[0])
                forged=copy.deepcopy(report);forged['rounds'][0]['cases'][0]['model_receipt']['proposed_tool_calls']=observation
                write(run+'report.json',forged)
                self.assertFalse(grade_revision(root,plan,pipeline)[0]);write(run+'report.json',report)
            failed['steps'][1]['status']='completed';write('failed.json',failed)
            write(run+'initial-feedback.json',(root/'failed.json').read_text())
            self.assertFalse(grade_revision(root,plan,pipeline)[0])
