"""Installed hrns -> wallet -> fixture -> checkpoint -> isolated grader.

Event time is injected for deterministic transport qualification, not a duration
measurement. The provider emits no edits, so acceptance MUST remain false.
"""
import json
import os
from pathlib import Path
import shutil
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.request

from adapters import Adapter
from controller import Controller
from gateway import Gateway
from grade_checkpoint import evaluate
from test_adapters import Provider


@unittest.skipUnless(os.environ.get('HRNS_SUSTAINED_NATIVE') == '1', 'explicit installed-CLI fixture qualification only')
class NativeEventChain(unittest.TestCase):
    def test_controller_receipt_recovery_and_future_event_have_no_extra_generation(self):
        with tempfile.TemporaryDirectory(prefix='hrns-sustained-chain-') as directory:
            root = Path(directory); workspace = root/'workspace'
            shutil.copytree(Path(__file__).parent/'task-development/seed', workspace)
            provider = Provider(); provider_thread = threading.Thread(target=provider.serve_forever, daemon=True)
            provider_thread.start()
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            def upstream(path, body):
                request = urllib.request.Request('http://127.0.0.1:'+str(provider.server_port)+path,
                        data=json.dumps(body).encode(), headers={'Content-Type':'application/json'})
                with opener.open(request, timeout=5) as response:
                    return response.status, response.headers['Content-Type'], response.read(16*1024*1024+1)
            prices = dict(input=1000000, cache_write=2000000, cached=100000, output=4000000)
            cap = dict(tokens=1000000, micro_usd=10000000, requests=2)
            gateway = Gateway(root/'gateway', root/'wallet.sqlite', prices, cap, cap, 'hrns-chain', 'gpt-6-luna', 32768, 2048, upstream)
            gateway_thread = threading.Thread(target=gateway.serve_forever, daemon=True); gateway_thread.start()
            controllers = []
            try:
                adapter = Adapter('hrns', Path(__file__).resolve().parents[2]/'target/release/hrns', workspace,
                                  root/'adapter', 'http://127.0.0.1:'+str(gateway.server_port)+'/v1', 'gpt-6-luna')
                events = [dict(id='initial', at_s=0, prompt='INITIAL_BUSINESS_GOAL', stage=0),
                          dict(id='refunds', at_s=10, prompt='NEW_BUSINESS_REFUND_REQUIREMENT', stage=1)]
                controller = Controller(root/'controller', adapter, events, 1000, 60, 2, evaluate); controllers.append(controller)
                with patch.object(controller, 'returned', side_effect=RuntimeError('injected controller interruption')):
                    with self.assertRaises(RuntimeError):
                        controller.step(1000, 20)
                self.assertEqual(len(provider.requests), 1)
                restarted = Controller(root/'controller', adapter, events, 1000, 60, 2, evaluate); controllers.append(restarted)
                first = restarted.step(1001, 20)
                self.assertEqual(first['status'], 'event_scored')
                self.assertFalse(first['grade_pass'])
                self.assertEqual(len(provider.requests), 1)  # completed CLI was not repeated
                self.assertEqual(restarted.step(1005, 20)['status'], 'waiting')
                second = restarted.step(1010, 20)
                self.assertEqual(second['status'], 'event_scored')
                self.assertFalse(second['grade_pass'])
                self.assertEqual(len(provider.requests), 2)
                self.assertNotIn('NEW_BUSINESS_REFUND_REQUIREMENT', json.dumps(provider.requests[0]))
                for marker in ['INITIAL_BUSINESS_GOAL', 'NEW_BUSINESS_REFUND_REQUIREMENT']:
                    self.assertIn(marker, json.dumps(provider.requests[1]))
                self.assertEqual(restarted.step(1011, 20)['status'], 'all_events_scored')
                wallet = gateway.wallet()
                try:
                    self.assertEqual(wallet.totals()['requests'], 2)
                finally:
                    wallet.close()
                output = os.environ.get('HRNS_SUSTAINED_CHAIN_RECORDS')
                if output:
                    shutil.copytree(root/'controller', Path(output)/'controller')
                    shutil.copytree(root/'gateway', Path(output)/'gateway')
                    shutil.copytree(root/'adapter', Path(output)/'adapter')
                    (Path(output)/'requests.json').write_text(json.dumps(provider.requests, indent=2)+'\n')
            finally:
                for controller in controllers:
                    controller.close()
                gateway.shutdown(); gateway.server_close(); gateway_thread.join(timeout=3)
                provider.shutdown(); provider.server_close(); provider_thread.join(timeout=3)


if __name__ == '__main__':
    unittest.main()
