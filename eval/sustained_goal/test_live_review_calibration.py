import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from live_review_calibration import assembled,execute,valid

PRICES=dict(input=440000,cached=44000,cache_write=550000,cache_write_12h=1100000,output=1650000)

class CalibrationRunner(unittest.TestCase):
    def test_entry_dispatch_forwards_validated_rows_and_check_only_never_executes(self):
        from live_review_calibration import run
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'plan.json';path.write_text('{}');rows=[{'fixture':'row'}]
            with patch('live_review_calibration.validate',return_value=rows),patch('live_review_calibration.execute',return_value={'status':'fixture'}) as execute_mock:
                self.assertEqual(run(path),{'status':'fixture'})
                execute_mock.assert_called_once_with(path,{},rows)
                execute_mock.reset_mock()
                self.assertEqual(run(path,True),dict(status='registered',requests=0))
                execute_mock.assert_not_called()

    def test_protocol_rejects_wrong_bindings_quotes_and_missing_citations(self):
        row=assembled('fixture-reviewer')[0]
        reply=dict(kind='factual_log_review_v1',input_sha256=row['input_sha256'],policy_sha256=row['policy_sha256'],coverage='entire_log',
            decisions=[dict(criterion='verification',verdict='supported',quote=row['context']['log'],evidence=[row['context']['evidence'][0]['id']],reason='Fixture wiring only.')])
        self.assertEqual(valid(row,reply),dict(verification='supported'))
        for field,value in [('quote','not in log'),('evidence',[])]:
            changed=copy.deepcopy(reply);changed['decisions'][0][field]=value
            with self.assertRaises(ValueError):valid(row,changed)
        changed=copy.deepcopy(reply);changed['input_sha256']='b'*64
        with self.assertRaises(ValueError):valid(row,changed)

    def test_scoring_exposes_false_acceptance_in_an_all_supported_reviewer(self):
        from review_calibration_analysis import summarize
        rows=assembled('fixture-reviewer')
        report=dict(cases=[dict(id=row['id'],status='reviewed',decisions={k:'supported' for k in row['context']['policy']['criteria']}) for row in rows])
        score=summarize(report)
        self.assertEqual(score['total_reports'],20)
        self.assertEqual(score['exact_reports'],6)
        self.assertEqual(sum(sum(c.values()) for c in score['confusion'].values()),44)
        self.assertEqual(len(score['false_full_acceptance']),14)
        self.assertFalse(score['open_calibration_pass']);self.assertFalse(score['full_task_enrollment'])

    def test_one_submission_settles_or_retains_unknown_and_never_retries(self):
        for fail in [False,True]:
            with self.subTest(fail=fail),tempfile.TemporaryDirectory() as t:
                root=Path(t);auth=root/'.local/share/hrns-control/auth';auth.mkdir(parents=True);(auth/'account.json').write_text('{}')
                rows=assembled('fixture-reviewer')[:2];calls=[]
                class Broker:
                    pid=12345;returncode=None
                    def __init__(self,argv,**kwargs):
                        directory=Path(argv[argv.index('--run-dir')+1]);directory.mkdir();(directory/'inference.sock').touch();(directory/'diagnostic.json').write_text('{}')
                    def poll(self):return self.returncode
                    def terminate(self):self.returncode=0
                    def wait(self,timeout=None):return self.returncode
                class Transport:
                    def __init__(self,*args):self.native=type('Native',(),{})()
                    def complete(self,body):
                        calls.append(body)
                        if fail:raise TimeoutError('fixture only')
                        # A settled malformed semantic response is retained as invalid, not retried.
                        return dict(model='gpt-6-luna',status='completed',output=[],usage=dict(input_tokens=10,output_tokens=0,total_tokens=10))
                plan=dict(model='gpt-6-luna',effort='low',output=str(root/'result'),binary='/unused/hrns',
                          prices_upper=PRICES,campaign=dict(requests=20,tokens=3000000,micro_usd=3000000),
                          per_run=dict(requests=1,tokens=1054096,micro_usd=1161759),input_bound=1050000,wall_seconds=1500,kind='fixture')
                path=root/'plan.json';path.write_text('{}')
                with patch('live_review_calibration.Path.home',return_value=root),patch('live_review_calibration.subprocess.Popen',Broker),patch('live_review_calibration.RecordingTransport',Transport):
                    result=execute(path,plan,rows)
                self.assertEqual(len(calls),1 if fail else 2)
                self.assertEqual(result['unresolved'],1 if fail else 0)
                self.assertEqual(result['cases'][0]['status'],'inconclusive' if fail else 'protocol_invalid')
                if fail:self.assertEqual(result['cases'][1]['status'],'unexercised')
                self.assertTrue((root/'result/broker-records/diagnostic.json').is_file())
                self.assertFalse((root/'result/broker-records/inference.sock').exists())
                self.assertEqual(json.loads((root/'result/report.json').read_text()),result)
