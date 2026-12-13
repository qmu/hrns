import contextlib,http.client,io,json,tempfile,threading,unittest
from pathlib import Path
from types import SimpleNamespace
from probe_linux_responses import Bridge

class BridgeDiagnostics(unittest.TestCase):
    def test_handler_exception_is_recorded_once_without_message_or_body(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);calls=[]
            class Unix:
                def budget_status(self):
                    calls.append(1);raise ValueError('PRIVATE_SENTINEL_MUST_NOT_BE_LOGGED')
            server=Bridge(SimpleNamespace(model='fixture',directory=root),Unix(),None)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            errors=io.StringIO()
            try:
                with contextlib.redirect_stderr(errors):
                    client=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=3)
                    try:
                        client.request('POST','/native-responses',json.dumps({'hrns_control':'budget_status'}),{'Content-Type':'application/json'})
                        with self.assertRaises((http.client.RemoteDisconnected,ConnectionResetError)):client.getresponse()
                    finally:client.close()
            finally:server.shutdown();server.server_close();thread.join(timeout=3)
            self.assertFalse(thread.is_alive());self.assertEqual(calls,[1])
            path=root/'bridge-errors.jsonl';self.assertTrue(path.exists())
            self.assertEqual([json.loads(x) for x in path.read_text().splitlines()],[dict(type='bridge_handler_error',error_type='ValueError')])
            self.assertNotIn('PRIVATE_SENTINEL',path.read_text()+errors.getvalue())
    def test_unknown_exception_class_is_bounded_and_redacted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);server=Bridge(SimpleNamespace(model='fixture',directory=root),None,None)
            try:
                try:raise type('PRIVATE_CLASS_SENTINEL',(Exception,),{})('PRIVATE_MESSAGE_SENTINEL')
                except Exception:server.handle_error(None,None)
            finally:server.server_close()
            self.assertEqual(json.loads((root/'bridge-errors.jsonl').read_text()),dict(type='bridge_handler_error',error_type='unknown'))
    def test_success_keeps_budget_reply_and_has_no_error_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);server=Bridge(SimpleNamespace(model='fixture',directory=root),SimpleNamespace(budget_status=lambda:{'requests':0,'tokens':0}),None)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                client=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=3)
                try:
                    client.request('POST','/native-responses',json.dumps({'hrns_control':'budget_status'}),{'Content-Type':'application/json'})
                    response=client.getresponse();self.assertEqual(response.status,200);self.assertEqual(json.loads(response.read()),{'requests':0,'tokens':0})
                finally:client.close()
            finally:server.shutdown();server.server_close();thread.join(timeout=3)
            self.assertFalse((root/'bridge-errors.jsonl').exists())

if __name__=='__main__':unittest.main()
