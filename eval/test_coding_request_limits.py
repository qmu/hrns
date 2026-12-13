import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from run_coding_comparison_v1 import client_request_limit,LiveHrns,ResponsesFrontend

class RequestLimits(unittest.TestCase):
    def test_historical_default_and_explicit_aligned_limit(self):
        self.assertEqual(client_request_limit({}),24)
        self.assertEqual(client_request_limit(dict(native_request_limit=8)),24)
        self.assertEqual(client_request_limit(dict(client_request_limit=64,native_request_limit=64,per_run=dict(requests=64))),64)
    def test_invalid_or_disagreeing_limits_are_refused(self):
        for value in [True,0,-1,10001,'64',None]:
            with self.assertRaises(ValueError):client_request_limit(dict(client_request_limit=value,native_request_limit=value,per_run=dict(requests=value)))
        for parent,admission in [(8,64),(64,8),(None,64),(64,True)]:
            with self.assertRaises(ValueError):client_request_limit(dict(client_request_limit=64,native_request_limit=parent,per_run=dict(requests=admission)))
    def test_hrns_written_configuration_uses_registered_limit(self):
        for plan,expected in [({},24),(dict(client_request_limit=64,native_request_limit=64,per_run=dict(requests=64)),64)]:
            with tempfile.TemporaryDirectory() as tmp:
                frontend=object.__new__(LiveHrns);frontend.plan=plan;frontend.directory=Path(tmp)
                with patch.object(ResponsesFrontend,'candidate_args',return_value=({},['-p','task'])):
                    config,_=frontend.candidate_args('synthetic')
                self.assertEqual(config['max_requests'],expected)
                self.assertEqual(json.loads((Path(tmp)/'hrns.json').read_text())['max_requests'],expected)

if __name__=='__main__':unittest.main()
