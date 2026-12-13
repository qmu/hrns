"""Real installed CLI -> budget gateway -> local fixture provider. No paid model."""
import json
import os
from pathlib import Path
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from adapters import Adapter
from gateway import Gateway
from test_adapters import Provider


@unittest.skipUnless(os.environ.get('HRNS_SUSTAINED_NATIVE') == '1', 'explicit installed-CLI synthetic smoke only')
class NativeBudgetBoundary(unittest.TestCase):
    def test_every_cli_request_including_title_is_admitted_and_settled(self):
        reports = {}
        for arm, expected in [('hrns', 1), ('pi', 1), ('opencode', 2)]:
            with self.subTest(arm=arm), tempfile.TemporaryDirectory(prefix='hrns-sustained-budget-') as directory:
                root = Path(directory); workspace = root/'workspace'; workspace.mkdir()
                provider = Provider(); provider_thread = threading.Thread(target=provider.serve_forever, daemon=True)
                provider_thread.start()
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                def upstream(path, body):
                    request = urllib.request.Request('http://127.0.0.1:'+str(provider.server_port)+path,
                        data=json.dumps(body).encode(), headers={'Content-Type':'application/json'})
                    with opener.open(request, timeout=5) as response:
                        return response.status, response.headers['Content-Type'], response.read(16*1024*1024+1)
                prices = dict(input=1000000, cache_write=2000000, cached=100000, output=4000000)
                cap = dict(tokens=1000000, micro_usd=10000000, requests=expected)
                gateway = Gateway(root/'gateway', root/'wallet.sqlite', prices, cap, cap, arm,
                                  'gpt-6-luna', 32768, 2048, upstream)
                gateway_thread = threading.Thread(target=gateway.serve_forever, daemon=True); gateway_thread.start()
                try:
                    binary = str(Path(__file__).resolve().parents[2]/'target/release/hrns') if arm == 'hrns' else shutil.which(arm)
                    endpoint = 'http://127.0.0.1:'+str(gateway.server_port)+'/v1'
                    adapter = Adapter(arm, binary, workspace, root/'private', endpoint, 'gpt-6-luna')
                    result = adapter.invoke('SYNTHETIC_BUDGET_TRANSPORT_ONLY', timeout=45)
                    self.assertEqual(result['exit_code'], 0, (arm, result, (root/'private/turn-0/stderr').read_text()))
                    self.assertEqual(result['status'], 'exited', result)
                    self.assertEqual(len(provider.requests), expected)
                    wallet = gateway.wallet()
                    try:
                        totals = wallet.totals()
                    finally:
                        wallet.close()
                    self.assertEqual(totals, dict(tokens=25*expected, micro_usd=40*expected, requests=expected))
                    # A later generation must be stopped BEFORE upstream, regardless of client.
                    request = urllib.request.Request(endpoint+'/responses', data=json.dumps(dict(model='gpt-6-luna', input=[])).encode(),
                                                     headers={'Content-Type':'application/json'})
                    with self.assertRaises(urllib.error.HTTPError) as denied:
                        opener.open(request, timeout=3)
                    self.assertEqual(denied.exception.code, 503); denied.exception.close()
                    self.assertEqual(len(provider.requests), expected)
                    settlements = [json.loads(p.read_text()) for p in (root/'gateway').glob('*/settlement.json')]
                    self.assertEqual(len(settlements), expected)
                    reports[arm] = dict(result=result, usage=totals, settlements=settlements, requests=provider.requests,
                                        refusals=[json.loads(line) for line in (root/'gateway/refusals.jsonl').read_text().splitlines()])
                finally:
                    gateway.shutdown(); gateway.server_close(); gateway_thread.join(timeout=3)
                    provider.shutdown(); provider.server_close(); provider_thread.join(timeout=3)
        output = os.environ.get('HRNS_SUSTAINED_GATEWAY_REPORT')
        if output:
            with Path(output).open('x') as stream:
                json.dump(reports, stream, indent=2)


if __name__ == '__main__':
    unittest.main()
