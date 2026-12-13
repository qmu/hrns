"""Installed Pi/opencode Responses configuration against a synthetic provider."""
import json
import os
from pathlib import Path
import shutil
import tempfile
import threading
import unittest

from adapters import Adapter
from test_adapters import Provider


@unittest.skipUnless(os.environ.get('HRNS_SUSTAINED_NATIVE') == '1','explicit native profile capture')
class ResponseProfiles(unittest.TestCase):
    def test_two_real_clients_use_responses_and_retain_history_with_low_effort(self):
        reports={}
        for arm in ['pi','opencode']:
            with self.subTest(arm=arm), tempfile.TemporaryDirectory(prefix='hrns-response-profile-') as directory:
                root=Path(directory);workspace=root/'workspace';workspace.mkdir()
                server=Provider();server.include_reasoning=True;thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
                try:
                    adapter=Adapter(arm,shutil.which(arm),workspace,root/'adapter',
                        'http://127.0.0.1:'+str(server.server_port)+'/v1','gpt-6-luna',responses_profile=True)
                    results=[]
                    for prompt in ['INITIAL_RESPONSE_GOAL','LATER_RESPONSE_REQUIREMENT']:
                        result=adapter.invoke(prompt,timeout=30);results.append(result)
                        self.assertEqual(result['exit_code'],0,(arm,result,(root/'adapter'/('turn-'+str(result['invocation']))/'stderr').read_text()))
                    self.assertEqual(len(server.requests),2,[(r['path'],bool(r['body'].get('tools'))) for r in server.requests])
                    for request in server.requests:
                        self.assertEqual(request['path'],'/v1/responses')
                        self.assertEqual(request['body']['reasoning']['effort'],'low')
                    latest=json.dumps(server.requests[-1]['body'])
                    for marker in ['INITIAL_RESPONSE_GOAL','LATER_RESPONSE_REQUIREMENT','SYNTHETIC_ASSISTANT_MEMORY_1','OPAQUE_RESPONSE_HISTORY']:
                        self.assertIn(marker,latest)
                    reports[arm]=dict(results=results,requests=server.requests)
                finally:
                    server.shutdown();server.server_close();thread.join(timeout=3)
        destination=os.environ.get('HRNS_RESPONSES_PROFILE_REPORT')
        if destination:
            with Path(destination).open('x') as stream:
                json.dump(reports,stream,indent=2)


if __name__=='__main__':
    unittest.main()
