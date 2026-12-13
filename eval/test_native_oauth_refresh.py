"""Parent OAuth refresh + Drive multipart over real TLS, scripted inference only."""
import http.server
import hashlib
import json
import time
import unittest
from email.parser import BytesParser
from email.policy import default
from urllib.parse import parse_qs, quote
from test_native_secret_broker import NativeSecretTests, ROOT, PDF
from test_native_web import call, finish

CLIENT='synthetic-oauth-client&+id'
CLIENT_SECRET='synthetic-oauth-client-secret&+value'
REFRESH='synthetic-oauth-refresh&+value'
TOKEN_PREFIX='synthetic-new-access-token-'
ID_TOKEN='synthetic-unused-id-token'
DONE={'role':'assistant','content':'Observed result.'}


class OAuth(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_POST(self):self.action()
    def do_GET(self):self.action()
    def action(self):
        body=self.rfile.read(int(self.headers.get('Content-Length','0')))
        self.server.seen.append((self.command,self.path))
        status,data=200,b''
        if self.path=='/token':
            expected={'grant_type':['refresh_token'],'client_id':[CLIENT],
                'client_secret':[CLIENT_SECRET],'refresh_token':[self.server.expected_refresh]}
            valid=self.command=='POST' and parse_qs(body.decode())==expected and not self.headers.get('Authorization')
            self.server.refreshes+=1
            self.server.valid_forms.append(valid)
            status=200 if valid else 400
            token=TOKEN_PREFIX+str(self.server.refreshes)
            self.server.tokens.append(token)
            value={'access_token':token,'token_type':'Bearer','expires_in':self.server.lifetime,'id_token':ID_TOKEN}
            if self.server.mode=='invalid_type':value['token_type']='mac'
            if self.server.mode=='rotated' and valid and self.server.refreshes==1:
                value['refresh_token']='synthetic-rotated-refresh-value'
                self.server.expected_refresh=value['refresh_token']
            if self.server.mode=='redirect':status=302
            if self.server.mode=='failure':
                status=400;value={'error':'invalid_grant','detail':CLIENT_SECRET+REFRESH+token}
            data=json.dumps(value).encode()
        else:
            valid=self.headers.get('Authorization')=='Bearer '+self.server.tokens[-1] if self.server.tokens else False
            if not valid:status=401
            elif self.server.reject_first and self.server.resources==0:status=401
            elif self.path=='/echo':data=(self.server.tokens[-1]+' '+ID_TOKEN).encode()
            elif self.command=='GET':data=PDF
            else:
                message=BytesParser(policy=default).parsebytes(('Content-Type: '+self.headers.get('Content-Type','')+'\r\n\r\n').encode()+body)
                parts=list(message.iter_parts())
                valid=(message.get_content_type()=='multipart/related' and len(parts)==2
                    and json.loads(parts[0].get_payload(decode=True))=={'name':'invoice.pdf','parents':['folder']}
                    and parts[1].get_payload(decode=True)==PDF)
                if valid:
                    self.server.uploaded.append(parts[1].get_payload(decode=True))
                    data=json.dumps({'id':'created-file-'+str(self.server.resources)}).encode()
                else:status=400
            self.server.resources+=1
            if self.server.slow_first and self.server.resources==1:time.sleep(1.2)
        self.send_response(status)
        if status==302:self.send_header('Location','/token-again')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class NativeOAuthTests(NativeSecretTests):
    def setUp(self):
        super().setUp()
        self.server.RequestHandlerClass=OAuth
        self.server.refreshes=0;self.server.resources=0;self.server.tokens=[]
        self.server.valid_forms=[];self.server.uploaded=[]
        self.server.lifetime=3600;self.server.mode='normal'
        self.server.expected_refresh=REFRESH
        self.server.reject_first=False;self.server.slow_first=False
        for name,value in [('client',CLIENT),('client_secret',CLIENT_SECRET),('refresh',REFRESH)]:
            p=self.base/name;p.write_text(value);p.chmod(0o600)
            self.policy['secrets'][name]={'file':str(p)}
        self.policy['actions']['drive']={'origins':[self.origin],'secrets':['certificate'],
            'client_cert':'certificate','ca':str(self.cert_dir/'ca.pem'),
            'oauth':{'token_url':self.origin+'/token','client_id':'client','client_secret':'client_secret','refresh_token':'refresh'}}
        self.policy_path.write_text(json.dumps(self.policy))
        self.recipe=ROOT/'recipes/drive_upload.lua'
        (self.root/'invoice.pdf').write_bytes(PDF)

    def upload(self):
        return call('drive_upload',{'action':'drive','folder_id':'folder','path':'invoice.pdf','name':'invoice.pdf',
            'content_type':'application/pdf','upload_url':self.origin+'/upload/drive/v3/files?uploadType=multipart'})

    def assert_clean(self,output=b''):
        super().assert_clean(output)
        data=output+b''.join(p.read_bytes() for p in self.root.rglob('*') if p.is_file())
        for value in [CLIENT,CLIENT_SECRET,REFRESH,ID_TOKEN,'synthetic-rotated-refresh-value',*self.server.tokens]:
            self.assertNotIn(value.encode(),data)
            self.assertNotIn(quote(value,safe='').encode(),data)

    def drive_results(self):
        events=[json.loads(x) for x in (self.root/'.hrns/main.jsonl').read_text().splitlines()]
        return [json.loads(x['result']) for x in events if x.get('type')=='tool_end' and x.get('name')=='drive_upload']

    def test_refresh_and_cached_token_for_two_uploads(self):
        self.run_worker([self.upload(),self.upload(),DONE])
        self.assertEqual(self.server.refreshes,1)
        self.assertEqual(self.server.valid_forms,[True])
        self.assertEqual(self.server.uploaded,[PDF,PDF])
        self.assertTrue(all('file' in x for x in self.drive_results()))
        record=json.loads((self.root/'.hrns/native-actions.record').read_text())
        self.assertEqual(record['sequence'],3)

    def test_expiry_refreshes_before_next_upload(self):
        self.server.lifetime=1;self.server.slow_first=True
        self.run_worker([self.upload(),self.upload(),DONE])
        self.assertEqual(self.server.refreshes,2)
        self.assertEqual(self.server.uploaded,[PDF,PDF])
        self.assertEqual([path for _,path in self.server.seen].count('/token'),2)

    def test_two_scoped_children_share_parent_refresh_cache(self):
        (self.root/'drive.lua').write_text(self.recipe.read_text()+'\nassert(hrns.config.secret_broker == nil)\n')
        steps=[{'id':'upload'+str(i),'objective':'Upload invoice','preset':'minimum','image':'sha256:'+'1'*64,
            'plugins':['drive.lua'],'inputs':[{'from':'invoice.pdf','to':'invoice.pdf'}],'outputs':[]} for i in range(2)]
        (self.root/'pipeline.json').write_text(json.dumps({'id':'oauth','output_prefix':'runs','steps':steps}))
        self.run_worker([call('run_pipeline',{'specification':'pipeline.json'}),self.upload(),finish(),self.upload(),finish(),DONE],extensions='+pipeline')
        self.assertEqual(self.server.refreshes,1)
        self.assertEqual(self.server.uploaded,[PDF,PDF])
        report=json.loads(next((self.root/'runs').glob('*/report.json')).read_text())
        self.assertEqual(report['status'],'completed')

    def test_401_does_not_replay_post_and_next_explicit_call_refreshes(self):
        self.server.reject_first=True
        self.run_worker([self.upload(),self.upload(),DONE])
        self.assertEqual(self.server.refreshes,2)
        self.assertEqual(self.server.resources,2)
        self.assertEqual(self.drive_results()[0]['status'],401)
        self.assertIn('file',self.drive_results()[1])
        self.assertEqual(self.server.uploaded,[PDF])

    def test_refresh_failure_never_sends_resource_or_exposes_response(self):
        self.server.mode='failure'
        self.run_worker([self.upload(),DONE])
        self.assertEqual(self.server.seen,[('POST','/token')])
        self.assertIn('HTTP 400',self.drive_results()[0]['error'])
        self.assertNotIn('file',self.drive_results()[0])

    def test_refresh_redirect_not_followed(self):
        self.server.mode='redirect'
        self.run_worker([self.upload(),DONE])
        self.assertEqual(self.server.seen,[('POST','/token')])
        self.assertIn('HTTP 302',self.drive_results()[0]['error'])

    def test_invalid_token_type_not_used(self):
        self.server.mode='invalid_type'
        self.run_worker([self.upload(),DONE])
        self.assertEqual(self.server.resources,0)
        self.assertIn('unsupported OAuth token type',self.drive_results()[0]['error'])

    def test_rotating_refresh_token_not_silently_discarded(self):
        self.server.mode='rotated'
        self.run_worker([self.upload(),self.upload(),DONE])
        self.assertEqual(self.server.resources,0)
        self.assertEqual(self.server.refreshes,1)
        self.assertIn('persistent credential store',self.drive_results()[0]['error'])
        self.assertIn('operator repair',self.drive_results()[1]['error'])
        self.run_worker([self.upload(),DONE])
        self.assertEqual(self.server.refreshes,1)
        self.assertIn('operator repair',self.drive_results()[-1]['error'])
        (self.base/'refresh').write_text('synthetic-rotated-refresh-value')
        self.run_worker([self.upload(),DONE])
        self.assertEqual(self.server.refreshes,2)
        self.assertEqual(self.server.valid_forms,[True,True])

    def test_rotating_refresh_token_persists_before_resource_and_survives_restart(self):
        store=self.base/'refresh-store';store.mkdir(mode=0o700)
        self.policy['actions']['drive']['oauth']['refresh_store']=str(store)
        self.policy_path.write_text(json.dumps(self.policy))
        self.server.mode='rotated'
        self.run_worker([self.upload(),DONE])
        self.assertEqual(self.server.resources,1)
        saved=json.loads((store/'refresh.json').read_text())
        self.assertEqual(saved['refresh_token'],'synthetic-rotated-refresh-value')
        self.assertEqual((store/'refresh.json').stat().st_mode & 0o077,0)
        self.run_worker([self.upload(),DONE])
        self.assertEqual(self.server.refreshes,2)
        self.assertEqual(self.server.valid_forms,[True,True])
        self.assertEqual(self.server.resources,2)

    def test_rotated_refresh_token_is_used_for_next_expired_token(self):
        store=self.base/'refresh-store';store.mkdir(mode=0o700)
        self.policy['actions']['drive']['oauth']['refresh_store']=str(store)
        self.policy_path.write_text(json.dumps(self.policy))
        self.server.mode='rotated';self.server.lifetime=1;self.server.slow_first=True
        self.run_worker([self.upload(),self.upload(),DONE])
        self.assertEqual(self.server.refreshes,2)
        self.assertEqual(self.server.valid_forms,[True,True])
        self.assertEqual(self.server.resources,2)

    def test_unfinished_refresh_is_not_replayed_after_restart(self):
        self.run_worker([self.upload(),DONE])
        record_path=self.root/'.hrns/native-actions.record'
        record=json.loads(record_path.read_text())
        record['oauth_refresh_pending']={'drive':hashlib.sha256(REFRESH.encode()).hexdigest()}
        record['current']={'sequence':record['sequence']+1,'action':'drive',
            'method':'POST','phase':'oauth_refresh','outcome':'unknown','automatic_replay':False}
        record['sequence']+=1
        record_path.write_text(json.dumps(record))
        self.run_worker([self.upload(),DONE])
        self.assertEqual(self.server.refreshes,1)
        self.assertIn('operator repair',self.drive_results()[-1]['error'])

    def test_readback_has_no_implicit_post_and_authenticate_prepares_it(self):
        recipe=self.base/'readback.lua'
        recipe.write_text('''hrns.tool {
          name='readback', description='fixture readback', parameters=hrns.object({},{}),
          run=function() local r=host.exec({'hrns-broker',hrns.encode({operation='read_back',action='drive',
            url='''+json.dumps(self.origin+'/files')+''',save_as='readback.bin'})},5)
            if r.exit_code~=0 then return {error=r.stderr} end return r.stdout end }\n''')
        self.recipe=recipe
        self.run_worker([call('readback',{}),call('broker_authenticate',{'action':'drive'}),call('readback',{}),DONE],extensions='+broker')
        self.assertEqual(self.server.seen,[('POST','/token'),('GET','/files')])
        self.assertEqual((self.root/'readback.bin').read_bytes(),PDF)
        events=[json.loads(x) for x in (self.root/'.hrns/main.jsonl').read_text().splitlines()]
        first=next(json.loads(x['result']) for x in events if x.get('type')=='tool_end' and x.get('name')=='readback')
        self.assertIn('GET-only read-back',first['error'])

    def test_invalid_resource_request_does_not_refresh(self):
        self.recipe=ROOT/'recipes/broker_http.lua'
        self.run_worker([call('broker_http',{'action':'drive','url':self.origin+'/files','headers':{'Authorization':'forged'}}),
            call('broker_http',{'action':'drive','url':'https://127.0.0.1:1/files'}),DONE])
        self.assertEqual(self.server.seen,[])

    def test_resource_echo_of_issued_access_and_id_tokens_is_redacted(self):
        self.recipe=ROOT/'recipes/broker_http.lua'
        self.run_worker([call('broker_http',{'action':'drive','url':self.origin+'/echo'}),DONE])
        self.assertEqual(self.server.seen,[('POST','/token'),('GET','/echo')])
        self.assertIn('[redacted]',self.results()[0])


def load_tests(loader,tests,pattern):
    return unittest.TestSuite(NativeOAuthTests(name) for name in NativeOAuthTests.__dict__ if name.startswith('test_'))
