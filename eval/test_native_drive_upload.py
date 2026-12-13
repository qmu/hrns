"""Drive wire-protocol controls using real native HTTPS, without model inference."""
import json
from test_native_secret_broker import NativeSecretTests, ROOT, PDF
from test_native_web import call, finish


class NativeDriveTests(NativeSecretTests):
    def setUp(self):
        super().setUp()
        self.recipe = ROOT / 'recipes/drive_upload.lua'
        (self.root / 'invoice.pdf').write_bytes(PDF)

    def upload(self, **changes):
        args = dict(action='upload', token='token', folder_id='folder-123', path='invoice.pdf',
            name='請求書.pdf', content_type='application/pdf',
            upload_url=self.origin+'/upload/drive/v3/files?uploadType=multipart')
        args.update(changes)
        return call('drive_upload', args)

    def drive_results(self):
        rows = [json.loads(x) for x in (self.root/'.hrns/main.jsonl').read_text().splitlines()]
        return [json.loads(x['result']) if isinstance(x['result'], str) else x['result']
            for x in rows if x.get('type')=='tool_end' and x.get('name')=='drive_upload']

    def test_drive_metadata_binary_and_parent_auth(self):
        self.run_worker([self.upload(), {"role":"assistant","content":"Observed result."}])
        self.assertEqual(len(self.server.seen), 1)
        self.assertTrue(self.server.seen[0][4])
        self.assertEqual(self.drive_results()[0]['file']['id'], 'drive-file-123')
        self.assertEqual(self.drive_results()[0]['status'], 200)
        self.assertEqual(self.server.objects['drive-file-123'],PDF)

    def test_drive_from_scoped_pipeline_child(self):
        (self.root/'drive.lua').write_bytes(self.recipe.read_bytes())
        (self.root/'pipeline.json').write_text(json.dumps({'id':'drive', 'output_prefix':'runs','steps':[
            {'id':'upload','objective':'Upload invoice to Drive','preset':'minimum',
             'image':'sha256:'+'1'*64,'plugins':['drive.lua'],
             'inputs':[{'from':'invoice.pdf','to':'invoice.pdf'}],'outputs':[]}]}))
        self.run_worker([call('run_pipeline',{'specification':'pipeline.json'}),self.upload(),finish(),
            {'role':'assistant','content':'Observed pipeline.'}])
        self.assertEqual(len(self.server.seen),1)
        reports=list((self.root/'runs').glob('*/report.json'))
        self.assertEqual(len(reports),1)
        self.assertEqual(json.loads(reports[0].read_text())['status'],'completed')
        self.assertEqual(self.server.objects['drive-file-123'],PDF)

    def test_drive_failed_post_not_retried_or_reported_success(self):
        self.run_worker([self.upload(upload_url=self.origin+'/unauthorized-write'), {"role":"assistant","content":"Observed result."}])
        self.assertEqual(len(self.server.seen), 1)
        result=self.drive_results()[0]
        self.assertEqual(result['status'],401)
        self.assertIn('error',result)
        self.assertNotIn('file',result)

    def test_drive_success_without_file_id_is_unknown(self):
        self.run_worker([self.upload(upload_url=self.origin+'/unknown-success'), {"role":"assistant","content":"Observed result."}])
        self.assertEqual(len(self.server.seen),1)
        self.assertTrue(self.drive_results()[0]['outcome_unknown'])

    def test_multipart_invalid_inputs_do_not_send(self):
        self.recipe=ROOT/'recipes/broker_http.lua'
        base=dict(action='upload', url=self.origin+'/upload', method='POST',body_file='invoice.pdf',
            multipart=dict(metadata={'name':'test'},content_type='application/pdf'))
        invalid=[dict(multipart={'metadata':[], 'content_type':'application/pdf'}),
            dict(multipart={'metadata':{'name':'test'},'content_type':'application/pdf\r\nX-Test: bad'}),
            dict(headers={'Content-Type':'text/plain'}), dict(body_file='../token'),
            dict(form={'field':'conflict'}), dict(multipart={'metadata':{'name':'test'},'content_type':'application/pdf','extra':1})]
        messages=[call('broker_http',{**base,**changes}) for changes in invalid]
        self.run_worker(messages+[{"role":"assistant","content":"Observed result."}])
        self.assertEqual(self.server.seen,[])
        errors=[json.loads(x)['error'] for x in self.results()]
        self.assertIn('metadata must be an object',errors[0])
        self.assertIn('invalid multipart media type',errors[1])
        self.assertIn('broker owns multipart',errors[2])
        self.assertIn('artifact path',errors[3])
        self.assertIn('select one body source',errors[4])
        self.assertIn('unknown argument: extra',errors[5])


def load_tests(loader, tests, pattern):
    # Reuse fixture setup, not inherited controls with a different recipe.
    import unittest
    return unittest.TestSuite(NativeDriveTests(name) for name in NativeDriveTests.__dict__ if name.startswith('test_'))
