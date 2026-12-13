import json
from pathlib import Path
import tempfile
import unittest
from audit_native_failures import audit


class FailureAudit(unittest.TestCase):
    def test_exact_numbered_receipt_only_and_no_provider_text(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);call=root/'cell/native-call-6';call.mkdir(parents=True)
            (call/'error.json').write_text(json.dumps(dict(kind='transient',message='SYNTHETIC_SECRET')))
            broker=root/'cell/broker';broker.mkdir()
            receipt=dict(request_number=7,http_status=503,body_parsed=False,detail='SYNTHETIC_SECRET')
            (broker/'provider-error-7.json').write_text(json.dumps(receipt))
            (broker/'provider-error.json').write_text(json.dumps(dict(request_number=99,http_status=429,body_parsed=True)))
            result=audit(root);r=result['failures'][0]
            self.assertEqual(r['category'],'upstream_http_unparsed');self.assertEqual(r['http_status'],503)
            self.assertNotIn('SYNTHETIC_SECRET',json.dumps(result));self.assertFalse(r['usage_complete'])
            receipt['request_number']=8;(broker/'provider-error-7.json').write_text(json.dumps(receipt))
            r=audit(root)['failures'][0];self.assertFalse(r['provider_record_matched']);self.assertIsNone(r['http_status'])

    def test_missing_malformed_and_untrusted_vocabulary_stay_unknown(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);call=root/'native-call-0';call.mkdir()
            (call/'error.json').write_text(json.dumps(dict(kind=['SYNTHETIC_SECRET'])))
            r=audit(root)['failures'][0];self.assertEqual(r['kind'],'unknown');self.assertIsNone(r['http_status'])
            broker=root/'broker';broker.mkdir();(broker/'provider-error-1.json').write_text('{')
            self.assertEqual(audit(root)['failures'][0],r)
            (call/'error.json').write_text(json.dumps(dict(kind='timeout')))
            self.assertEqual(audit(root)['failures'][0]['category'],'native_transport')

    def test_bool_status_and_request_numbers_are_not_integers(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);call=root/'native-call-0';call.mkdir();(call/'error.json').write_text('{}')
            broker=root/'broker';broker.mkdir()
            p=broker/'provider-error-1.json';p.write_text(json.dumps(dict(request_number=True,http_status=True,body_parsed='false')))
            r=audit(root)['failures'][0];self.assertFalse(r['provider_record_matched']);self.assertIsNone(r['http_status']);self.assertIsNone(r['body_parsed'])


if __name__=='__main__':unittest.main()
