"""A dead candidate must not cause admitted parent inference to lose its usage."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from gateway import Gateway


class AccountingDrain(unittest.TestCase):
    def test_disconnected_client_settles_but_no_new_request_is_admitted(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);entered=threading.Event();release=threading.Event();calls=[]
            def upstream(path,body):
                calls.append(body);entered.set()
                if not release.wait(3):raise TimeoutError('test barrier')
                return 200,'application/json',json.dumps(dict(status='completed',usage=dict(input_tokens=20,output_tokens=5,total_tokens=25))).encode()
            prices=dict(input=1000000,cached=100000,cache_write=2000000,output=4000000)
            cap=dict(tokens=10000,micro_usd=10000,requests=3)
            gateway=Gateway(root/'gateway',root/'wallet',prices,cap,cap,'drain','fixture',100,16,upstream)
            # Exercise the public HTTP handler; client disconnects mid-inference.
            server=threading.Thread(target=gateway.serve_forever,daemon=True);server.start()
            body=dict(model='fixture',max_output_tokens=16)
            try:
                with socket.create_connection(('127.0.0.1',gateway.server_port)) as client:
                    payload=json.dumps(body).encode()
                    client.sendall(b'POST /v1/responses HTTP/1.0\r\nContent-Length: '+str(len(payload)).encode()+b'\r\n\r\n'+payload)
                    self.assertTrue(entered.wait(2))
                # A bounded drain timeout preserves the reservation and seals.
                self.assertFalse(gateway.seal_and_drain(0))
                wallet=gateway.wallet()
                try:self.assertEqual(len(wallet.unresolved('drain')),1)
                finally:wallet.close()
                self.assertEqual(gateway.dispatch('/v1/responses',body)[0],503)
                self.assertEqual(len(calls),1)
                with ThreadPoolExecutor(max_workers=1) as executor:
                    pending=executor.submit(gateway.seal_and_drain,2)
                    release.set()
                    self.assertTrue(pending.result(timeout=3))
                wallet=gateway.wallet()
                try:
                    self.assertEqual(wallet.unresolved('drain'),[])
                    self.assertEqual(wallet.totals()['tokens'],25)
                    self.assertIsNone(wallet.db.execute('SELECT reason FROM halted').fetchone())
                finally:wallet.close()
                self.assertEqual(len(calls),1)
                self.assertEqual(gateway.dispatch('/v1/responses',body)[0],503)
            finally:
                release.set();gateway.shutdown();gateway.server_close();server.join(timeout=2)


if __name__=='__main__':unittest.main()
