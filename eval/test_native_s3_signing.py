"""Independent stdlib SigV4 verifier over real native TLS; no model or AWS account."""
import datetime
import hashlib
import hmac
import http.server
import json
import subprocess
import unittest
from urllib.parse import urlsplit, unquote_to_bytes, quote_from_bytes
from test_native_secret_broker import NativeSecretTests, ROOT, PDF
from test_native_web import call, finish

ACCESS='AKIAHRNSTESTONLY12345'
SECRET='synthetic-S3-signing-key-never-a-real-AWS-key'
SESSION='synthetic-S3-session-token'
REGION='ap-northeast-1'


def verify(method, target, headers, body):
    """Recompute from received wire data; do not trust sender hashes/receipts."""
    try:
        scheme, text=headers['Authorization'].split(' ',1)
        fields=dict(x.strip().split('=',1) for x in text.split(','))
        key,scope=fields['Credential'].split('/',1)
        date,region,service,ending=scope.split('/')
        if (scheme,key,region,service,ending)!=('AWS4-HMAC-SHA256',ACCESS,REGION,'s3','aws4_request'):return False
        stamp=headers['X-Amz-Date']
        if date!=stamp[:8]:return False
        observed=datetime.datetime.strptime(stamp,'%Y%m%dT%H%M%SZ').replace(tzinfo=datetime.timezone.utc)
        if abs((datetime.datetime.now(datetime.timezone.utc)-observed).total_seconds())>300:return False
        if headers.get('X-Amz-Security-Token')!=SESSION:return False
        digest=hashlib.sha256(body).hexdigest()
        if headers['X-Amz-Content-Sha256']!=digest:return False
        names=fields['SignedHeaders'].split(';')
        if names!=sorted(set(names)) or not {'host','x-amz-date','x-amz-content-sha256','x-amz-security-token'}.issubset(names):return False
        url=urlsplit(target)
        encode=lambda x:quote_from_bytes(unquote_to_bytes(x),safe='-_.~')
        path='/'.join(encode(part) for part in url.path.split('/'))
        pairs=[part.partition('=') for part in url.query.split('&')] if url.query else []
        query='&'.join(k+'='+v for k,v in sorted((encode(k),encode(v)) for k,_,v in pairs))
        canonical_headers=''.join(name+':'+','.join(' '.join(v.split()) for v in headers.get_all(name))+'\n' for name in names)
        canonical='\n'.join([method,path,query,canonical_headers,fields['SignedHeaders'],digest])
        text='\n'.join(['AWS4-HMAC-SHA256',stamp,scope,hashlib.sha256(canonical.encode()).hexdigest()])
        signing=('AWS4'+SECRET).encode()
        for value in [date,region,service,ending]:signing=hmac.new(signing,value.encode(),hashlib.sha256).digest()
        return hmac.compare_digest(hmac.new(signing,text.encode(),hashlib.sha256).hexdigest(),fields['Signature'])
    except (KeyError,TypeError,ValueError):return False


class S3(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_PUT(self):self.action()
    def do_GET(self):self.action()
    def action(self):
        body=self.rfile.read(int(self.headers.get('Content-Length','0')))
        valid=verify(self.command,self.path,self.headers,body)
        self.server.seen.append((self.command,self.path,valid,dict(self.headers),body))
        # Negative control: the same authenticated request must not validate a different body.
        self.server.tampered_valid |= verify(self.command,self.path,self.headers,body+b'changed')
        status=200 if valid else 403
        data=b''
        if valid and self.server.reject_writes and self.command=='PUT':status=403
        elif valid and self.path.startswith('/echo'):
            data=(self.headers['Authorization']+' '+self.headers['Authorization'].split('Signature=')[1]
                +' '+ACCESS+' '+SECRET+' '+SESSION).encode()
        elif valid and self.command=='PUT':self.server.objects[self.path]=body
        elif valid and self.path in self.server.objects:data=self.server.objects[self.path]
        elif valid:status=404
        self.send_response(status)
        self.send_header('Content-Length',str(len(data)))
        if status==200:self.send_header('ETag','"test-object-etag"')
        self.end_headers()
        self.wfile.write(data)


class NativeS3Tests(NativeSecretTests):
    def setUp(self):
        super().setUp()
        self.server.RequestHandlerClass=S3
        self.server.tampered_valid=False
        self.server.reject_writes=False
        for name,value in [('access',ACCESS),('signing',SECRET),('session',SESSION)]:
            path=self.base/name;path.write_text(value);path.chmod(0o600)
            self.policy['secrets'][name]={'file':str(path)}
        self.policy['actions']['s3']={
            'origins':[self.origin],'secrets':['certificate'],'client_cert':'certificate',
            'ca':str(self.cert_dir/'ca.pem'),
            's3':{'region':REGION,'access_key':'access','secret_key':'signing','session_token':'session'}}
        self.policy_path.write_text(json.dumps(self.policy))
        (self.root/'object.bin').write_bytes(PDF)

    def assert_clean(self,output=b''):
        super().assert_clean(output)
        data=output+b''.join(p.read_bytes() for p in self.root.rglob('*') if p.is_file())
        for value in [ACCESS,SECRET,SESSION]:self.assertNotIn(value.encode(),data)
        for _,_,_,headers,_ in self.server.seen:
            if 'Authorization' in headers:
                self.assertNotIn(headers['Authorization'].split('Signature=')[-1].encode(),data)

    def test_signed_put_readback_encoded_keys_and_query(self):
        route='/bucket//a/../%E6%97%A5%20%25%2F.bin?z=+&a=2&a=1&acl'
        self.run_worker([
            call('broker_http',{'action':'s3','url':self.origin+route,'method':'PUT','body_file':'object.bin'}),
            call('broker_http',{'action':'s3','url':self.origin+route,'save_as':'readback.bin'}),
            {'role':'assistant','content':'Observed result.'}])
        self.assertEqual((self.root/'readback.bin').read_bytes(),PDF)
        self.assertEqual([x[2] for x in self.server.seen],[True,True])
        self.assertEqual(self.server.seen[0][1],'/bucket//a/../%E6%97%A5%20%25%2F.bin?a=1&a=2&acl=&z=%2B')
        self.assertFalse(self.server.tampered_valid)

    def test_auth_echo_redacted_and_signing_keys_not_placeholders(self):
        self.run_worker([
            call('broker_http',{'action':'s3','url':self.origin+'/echo'}),
            call('broker_http',{'action':'s3','url':self.origin+'/secret','headers':{'X-Test':'{{signing}}'}}),
            call('broker_actions',{}),{'role':'assistant','content':'Observed result.'}])
        self.assertEqual(len(self.server.seen),1)
        self.assertTrue(self.server.seen[0][2])
        self.assertIn('[redacted]',self.results()[0])
        self.assertIn('error',self.results()[1])
        events=[json.loads(x) for x in (self.root/'.hrns/main.jsonl').read_text().splitlines()]
        catalog=next(json.loads(x['result']) for x in events if x.get('type')=='tool_end' and x.get('name')=='broker_actions')
        action=next(x for x in catalog['actions'] if x['name']=='s3')
        self.assertEqual(action['authentication'],'s3_sigv4')
        self.assertEqual(action['placeholders'],[])

    def test_caller_auth_overrides_and_bad_escape_not_sent(self):
        messages=[call('broker_http',{'action':'s3','url':self.origin+'/object','headers':{name:'forged'}})
            for name in ['Authorization','X-Amz-Date','X-Amz-Content-Sha256','X-Amz-Security-Token']]
        messages += [call('broker_http',{'action':'s3','url':self.origin+route}) for route in ['/bad%zz','/x?X-Amz-Signature=fake']]
        self.run_worker(messages+[{'role':'assistant','content':'Observed result.'}])
        self.assertEqual(self.server.seen,[])
        self.assertTrue(all('error' in json.loads(x) for x in self.results()))

    def test_scoped_child_upload_recipe_and_readback(self):
        (self.root/'s3.lua').write_bytes((ROOT/'recipes/s3_upload.lua').read_bytes())
        (self.root/'pipeline.json').write_text(json.dumps({'id':'s3','output_prefix':'runs','steps':[
            {'id':'upload','objective':'Upload object','preset':'minimum','image':'sha256:'+'1'*64,
             'plugins':['s3.lua'],'inputs':[{'from':'object.bin','to':'object.bin'}],'outputs':[]}]}))
        self.run_worker([call('run_pipeline',{'specification':'pipeline.json'}),
            call('s3_upload',{'action':'s3','url':self.origin+'/bucket/object','path':'object.bin'}),finish(),
            call('broker_http',{'action':'s3','url':self.origin+'/bucket/object','save_as':'readback.bin'}),
            {'role':'assistant','content':'Observed pipeline.'}])
        self.assertEqual((self.root/'readback.bin').read_bytes(),PDF)
        self.assertTrue(all(x[2] for x in self.server.seen))
        report=json.loads(next((self.root/'runs').glob('*/report.json')).read_text())
        self.assertEqual(report['status'],'completed')

    def test_signed_failure_no_retry(self):
        self.server.reject_writes=True
        self.recipe=ROOT/'recipes/s3_upload.lua'
        self.run_worker([call('s3_upload',{'action':'s3','url':self.origin+'/bucket/object','path':'object.bin'}),
            {'role':'assistant','content':'Observed failure.'}])
        self.assertEqual(len(self.server.seen),1)
        self.assertTrue(self.server.seen[0][2])
        self.assertEqual(self.server.objects,{})
        events=[json.loads(x) for x in (self.root/'.hrns/main.jsonl').read_text().splitlines()]
        result=next(json.loads(x['result']) for x in events if x.get('type')=='tool_end' and x.get('name')=='s3_upload')
        self.assertEqual(result['status'],403)
        self.assertIn('error',result)

    def test_upload_recipe_rejects_unsigned_action(self):
        self.recipe=ROOT/'recipes/s3_upload.lua'
        self.run_worker([call('s3_upload',{'action':'upload','url':self.origin+'/bucket/object','path':'object.bin'}),
            {'role':'assistant','content':'Observed configuration failure.'}])
        self.assertEqual(self.server.seen,[])
        events=[json.loads(x) for x in (self.root/'.hrns/main.jsonl').read_text().splitlines()]
        result=next(json.loads(x['result']) for x in events if x.get('type')=='tool_end' and x.get('name')=='s3_upload')
        self.assertIn('requires a configured S3 signing action',result['error'])

    def test_signing_credentials_cannot_be_expansion_grants(self):
        self.policy['actions']['s3']['secrets'].append('signing')
        self.policy_path.write_text(json.dumps(self.policy))
        result=subprocess.run(self.command([{'role':'assistant','content':'Should not run.'}]),capture_output=True,timeout=10)
        self.assertNotEqual(result.returncode,0)
        self.assertIn(b'cannot be action placeholders',result.stderr)
        self.assertEqual(self.server.seen,[])


def load_tests(loader,tests,pattern):
    return unittest.TestSuite(NativeS3Tests(name) for name in NativeS3Tests.__dict__ if name.startswith('test_'))
