"""Exact Adapter timeout clock -> Unix budget -> real hrns -> synthetic provider."""
from pathlib import Path
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from adapters import Adapter
from gateway import Gateway
from unix_gateway import UnixGateway
from test_adapters import responses


class WallClock(unittest.TestCase):
    def test_scope_absence_expiry_overlap_and_cleanup(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            cap=dict(tokens=10000,micro_usd=10000,requests=3)
            prices=dict(input=1000000,cached=100000,cache_write=2000000,output=4000000)
            gateway=Gateway(root/'gateway',root/'wallet',prices,cap,cap,'clock','fixture',100,16,None)
            unix=UnixGateway(root/'budget.sock',gateway)
            try:
                self.assertNotIn('wall_time_remaining_ms',unix.budget_status())
                with unix.deadline_scope(time.monotonic()+10):
                    self.assertTrue(0 < unix.budget_status()['wall_time_remaining_ms'] <= 10000)
                    with self.assertRaises(RuntimeError),unix.deadline_scope(time.monotonic()+100):pass
                with self.assertRaisesRegex(RuntimeError,'interrupted'):
                    with unix.deadline_scope(time.monotonic()-1):
                        self.assertEqual(unix.budget_status()['wall_time_remaining_ms'],0)
                        raise RuntimeError('interrupted')
                self.assertNotIn('wall_time_remaining_ms',unix.budget_status())
                for bad in [True,None,float('inf'),float('nan')]:
                    with self.assertRaises(ValueError),unix.deadline_scope(bad):pass
            finally:unix.server_close();gateway.server_close()

    @unittest.skipUnless(os.environ.get('HRNS_SUSTAINED_NATIVE')=='1','explicit current Full binary synthetic qualification')
    def test_actual_cli_receives_own_deadline_and_stops_at_it(self):
        with tempfile.TemporaryDirectory(prefix='hrns-wall-') as temporary:
            root=Path(temporary);workspace=root/'workspace';workspace.mkdir();calls=[];snapshots=[]
            def upstream(path,body):
                calls.append(body)
                snapshots.append(unix.budget_status()['wall_time_remaining_ms'])
                return 200,'text/event-stream',responses('SYNTHETIC_ONLY',body['model'])
            cap=dict(tokens=1000000,micro_usd=10000000,requests=3)
            prices=dict(input=1000000,cached=100000,cache_write=2000000,output=4000000)
            gateway=Gateway(root/'gateway',root/'wallet',prices,cap,cap,'clock','gpt-6-luna',32768,2048,upstream)
            unix=UnixGateway(root/'budget.sock',gateway);threads=[]
            for server in [gateway,unix]:
                thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();threads.append(thread)
            try:
                binary=Path(__file__).resolve().parents[2]/'target/debug/hrns'
                adapter=Adapter('hrns',binary,workspace,root/'adapter',
                    'http://127.0.0.1:'+str(gateway.server_port)+'/v1','gpt-6-luna',responses_profile=True,native_socket=root/'budget.sock')
                adapter.attach_deadline_scope(unix.deadline_scope,'adapter-monotonic-invocation-v1')
                result=adapter.invoke('SYNTHETIC_CLOCK_QUALIFICATION',timeout=20)
                self.assertEqual(result['status'],'exited',result)
                self.assertEqual(result['exit_code'],0,result)
                self.assertEqual(len(calls),1)
                self.assertIn('Parent-reported wall time',json.dumps(calls[0]))
                self.assertTrue(0 < snapshots[0] <= 20000)
                reopened=Adapter('hrns',binary,workspace,root/'adapter',
                    adapter.endpoint,'gpt-6-luna',responses_profile=True,native_socket=root/'budget.sock')
                with self.assertRaisesRegex(RuntimeError,'deadline scope is not attached'):
                    reopened.invoke('MUST_NOT_DISPATCH',timeout=1)
                self.assertFalse((root/'adapter/turn-1').exists())
                self.assertNotIn('wall_time_remaining_ms',unix.budget_status())
                # Replace the candidate with a local process that does not exit:
                # the same Adapter clock must enforce, not just report, timeout.
                adapter.command_wrapper=lambda argv:['/bin/sleep','5']
                timeout=adapter.invoke('NEVER_DELIVERED_TO_MODEL',timeout=.15)
                self.assertEqual(timeout['status'],'timeout')
                self.assertLess(timeout['elapsed_s'],1)
                self.assertEqual(len(calls),1)
                self.assertNotIn('wall_time_remaining_ms',unix.budget_status())
                wallet=gateway.wallet()
                try:usage=wallet.totals();self.assertEqual(usage['requests'],1)
                finally:wallet.close()
                report=os.environ.get('HRNS_WALL_CLOCK_RECORDS')
                if report:
                    destination=Path(report);destination.mkdir(parents=True)
                    for name in ['adapter','gateway']:shutil.copytree(root/name,destination/name)
                    (destination/'result.json').write_text(json.dumps(dict(result=result,timeout=timeout,requests=calls,wall_snapshots_ms=snapshots,usage=usage,real_model_calls=0),indent=2)+'\n')
            finally:
                gateway.seal_and_drain(1)
                for server in [unix,gateway]:server.shutdown();server.server_close()
                for thread in threads:thread.join(timeout=2)


if __name__=='__main__':unittest.main()
