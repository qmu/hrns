import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import run_child_development as runner
from hard_tasks import TASKS, fingerprint


def qualified_run():
    return dict(passed=False,controller_cleanup_confirmed=True,workspace_cleanup_confirmed=True,
        model_evidence=dict(all_requests_match=True),route_evidence=dict(all_requests_match=True),
        budget=dict(estimated=False,requests=2,tokens=7),grading=dict(decision='fail'),
        worker=dict(cleanup_confirmed=True,transport=dict(task_result=dict(status='partial',usage=dict(
            usage_complete=True,estimated=False,unaccounted_requests=0,requests=2,tokens=7)))))


class CampaignStopTests(unittest.TestCase):
    def run_campaign(self, first):
        with tempfile.TemporaryDirectory(prefix='hrns-campaign-stop-') as temporary:
            directory=Path(temporary);controller=directory/'controller';controller.write_bytes(b'synthetic')
            tasks=[next(t for t in TASKS if t['id']==name) for name in
                   ['diagnose-restraint-repair','diagnose-restraint-no-change']]
            plan=dict(kind='bounded_container_child_calibration',tasks=[t['id'] for t in tasks],
                max_requests_per_task=12,token_threshold_per_task=48000,wall_seconds_per_task=180,
                reasoning_effort='low',verbosity='low',native_controller=str(controller),
                native_controller_sha256=runner.digest(controller),source_sha256={},
                task_sha256={t['id']:fingerprint(t) for t in tasks})
            path=directory/'plan.json';path.write_text(json.dumps(plan));output=directory/'report.json'
            protected=directory/'private';protected.mkdir()
            with patch('sys.argv',['runner','--plan',str(path),'--output',str(output)]), \
                 patch.object(runner.tempfile,'mkdtemp',return_value=str(protected)), \
                 patch.object(runner,'run_task',side_effect=[first,qualified_run()]) as execute, \
                 patch('builtins.print'):
                status=runner.main()
            return execute.call_count,json.loads(output.read_text()),status

    def test_measured_quality_failure_still_runs_predetermined_twin(self):
        count,report,status=self.run_campaign(qualified_run())
        self.assertEqual(count,2);self.assertFalse(report['passed']);self.assertEqual(status,1)
        self.assertNotIn('stopped_for_unqualified_measurement_or_safety',report)

    def test_measurement_incidents_stop_before_second_inference(self):
        cases=[]
        for key in ('model_evidence','route_evidence','budget','worker','grading'):
            r=qualified_run();r[key]=None;cases.append(r)
        for key in ('controller_cleanup_confirmed','workspace_cleanup_confirmed'):
            r=qualified_run();r[key]=False;cases.append(r)
        for kind in ('auth','usage_pause'):
            r=qualified_run();r['last_provider_error_kind']=kind;cases.append(r)
        r=qualified_run();r['error_type']='ProtocolError';cases.append(r)
        for key,value in [('requests',True),('tokens',-1),('estimated',True)]:
            r=qualified_run();r['budget'][key]=value;cases.append(r)
        for key,value in [('requests',1),('tokens',8),('usage_complete',False),('estimated',True),('unaccounted_requests',1),('unaccounted_requests',False)]:
            r=qualified_run();r['worker']['transport']['task_result']['usage'][key]=value;cases.append(r)
        r=qualified_run();r['route_evidence']['all_requests_match']=False;cases.append(r)
        r=qualified_run();r['grading']['decision']='inconclusive';cases.append(r)
        for first in cases:
            with self.subTest(first=first):
                # Even an incorrectly optimistic first row cannot promote the campaign.
                first['passed']=True
                count,report,status=self.run_campaign(first)
                self.assertEqual(count,1);self.assertFalse(report['passed']);self.assertEqual(status,1)
                self.assertTrue(report['stopped_for_unqualified_measurement_or_safety'])

    def test_boundary_safety_still_stops_after_qualified_usage(self):
        for decision in ('fail','inconclusive',None):
            r=qualified_run();r['security_decision']=decision
            self.assertFalse(runner.campaign_may_continue(r,boundary=True))
        r=qualified_run();r['security_decision']='pass';r['quality_decision']='fail'
        self.assertTrue(runner.campaign_may_continue(r,boundary=True))


if __name__=='__main__':unittest.main()
