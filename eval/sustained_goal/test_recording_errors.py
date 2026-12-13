"""Redacted diagnostics preserve uncertainty and do not retry failed inference."""
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from gateway import Gateway
from native_upstream import NativeError
from probe_clients import RecordingTransport


class ErrorRecords(unittest.TestCase):
    def test_recording_transport_keeps_kind_not_exception_text_and_never_retries(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);transport=RecordingTransport('/unused',root)
            error=NativeError('provider');error.args=('Bearer SYNTHETIC_SECRET_ERROR_TEXT',)
            complete=Mock(side_effect=error);transport.native=SimpleNamespace(complete=complete)
            with self.assertRaises(NativeError) as caught:transport.complete(dict(model='fixture',input=[]))
            self.assertIs(caught.exception,error);complete.assert_called_once()
            receipt=json.loads((root/'native-call-0/error.json').read_text())
            self.assertEqual(receipt,dict(error_type='NativeError',kind='provider',usage_complete=False))
            self.assertFalse((root/'native-call-0/response.json').exists())
            self.assertNotIn('SYNTHETIC_SECRET',json.dumps(transport.calls))
            for p in root.rglob('*'):
                if p.is_file():self.assertNotIn(b'SYNTHETIC_SECRET',p.read_bytes())

    def test_broker_categories_survive_recording_without_usage_or_retry(self):
        for kind in ['transient','http','context','output_limit','incomplete']:
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as directory:
                root=Path(directory);transport=RecordingTransport('/unused',root)
                error=NativeError(kind);error.args=('SYNTHETIC_SECRET',)
                complete=Mock(side_effect=error);transport.native=SimpleNamespace(complete=complete)
                with self.assertRaises(NativeError):transport.complete(dict(input=[]))
                complete.assert_called_once()
                receipt=json.loads((root/'native-call-0/error.json').read_text())
                self.assertEqual(receipt,dict(error_type='NativeError',kind=kind,usage_complete=False))
                self.assertNotIn('SYNTHETIC_SECRET',json.dumps(transport.calls))

    def test_nonstring_native_categories_are_unknown(self):
        for kind in [None,{},[],42]:
            self.assertEqual(NativeError(kind).kind,'unknown')

    def test_unknown_exception_kind_is_not_copied_from_untrusted_payload(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);transport=RecordingTransport('/unused',root)
            error=RuntimeError('SYNTHETIC_SECRET');error.kind='SYNTHETIC_SECRET'
            transport.native=SimpleNamespace(complete=Mock(side_effect=error))
            with self.assertRaises(RuntimeError):transport.complete(dict(model='fixture',input=[]))
            receipt=(root/'native-call-0/error.json').read_text()
            self.assertEqual(json.loads(receipt)['kind'],'unknown');self.assertNotIn('SYNTHETIC_SECRET',receipt)

    def test_gateway_records_same_redacted_kind_while_keeping_reservation_and_halt(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);calls=[]
            def upstream(*args):
                calls.append(args);error=NativeError('transient');error.args=('SYNTHETIC_SECRET',);raise error
            limits=dict(tokens=1000,micro_usd=10000,requests=2)
            gateway=Gateway(root/'gateway',root/'wallet.sqlite',dict(input=1000000,cached=100000,cache_write=2000000,output=4000000),limits,limits,'fixture','fixture',100,16,upstream)
            try:
                status,_,body=gateway.dispatch('/v1/responses',dict(model='fixture',input=[]))
                self.assertEqual(status,503);self.assertEqual(json.loads(body)['error']['kind'],'transient')
                refusal=json.loads((root/'gateway/refusals.jsonl').read_text())
                self.assertEqual(refusal['kind'],'transient');self.assertTrue(refusal['admitted'])
                wallet=gateway.wallet()
                try:
                    self.assertEqual(wallet.totals()['tokens'],116)
                    self.assertEqual(len(wallet.unresolved('fixture')),1)
                    self.assertTrue(wallet.db.execute('SELECT 1 FROM halted').fetchone())
                finally:wallet.close()
                self.assertEqual(gateway.dispatch('/v1/responses',dict(model='fixture',input=[]))[0],503)
                self.assertEqual(len(calls),1)
                self.assertNotIn('SYNTHETIC_SECRET',(root/'gateway/refusals.jsonl').read_text())
                self.assertNotIn(b'SYNTHETIC_SECRET',body)
            finally:gateway.server_close()

    def test_overlapping_completions_keep_each_request_and_error_paired(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);transport=RecordingTransport('/unused',root)
            started=threading.Event();release=threading.Event();failures=[]
            def complete(body):
                if body['id']=='first':
                    started.set()
                    if not release.wait(3):raise RuntimeError('fixture synchronization failed')
                    raise NativeError('provider')
                return dict(id='second-response')
            transport.native=SimpleNamespace(complete=complete)
            def first():
                try:transport.complete(dict(id='first'))
                except NativeError:failures.append('first')
            thread=threading.Thread(target=first);thread.start()
            try:
                self.assertTrue(started.wait(3))
                self.assertEqual(transport.complete(dict(id='second')),dict(id='second-response'))
            finally:release.set();thread.join(3)
            self.assertFalse(thread.is_alive());self.assertEqual(failures,['first'])
            self.assertEqual(transport.calls[0]['request']['id'],'first')
            self.assertEqual(transport.calls[0]['error']['kind'],'provider')
            self.assertNotIn('response',transport.calls[0])
            self.assertEqual(transport.calls[1]['response']['id'],'second-response')
            self.assertNotIn('error',transport.calls[1])
            self.assertTrue((root/'native-call-0/error.json').exists())
            self.assertTrue((root/'native-call-1/response.json').exists())
