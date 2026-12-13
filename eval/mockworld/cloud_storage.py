"""Evaluation-only subset of S3 SigV4, Drive v3 and OAuth refresh over HTTPS.

No SDK or product service. Independent stdlib verification inspects received wire
bytes. This is a local protocol fixture, not proof of real-cloud compatibility.
"""
import datetime
import hashlib
import hmac
import json
import secrets
import ssl
import threading
import time
from email.parser import BytesParser
from email.policy import default
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote_from_bytes, unquote_to_bytes, urlsplit


def verify_s3(method, target, headers, body, credentials):
    try:
        scheme, text = headers['Authorization'].split(' ', 1)
        fields = dict(item.strip().split('=', 1) for item in text.split(','))
        access, scope = fields['Credential'].split('/', 1)
        date, region, service, ending = scope.split('/')
        if (scheme, access, region, service, ending) != ('AWS4-HMAC-SHA256', credentials['access'], credentials['region'], 's3', 'aws4_request'):
            return False
        stamp = headers['X-Amz-Date']
        observed = datetime.datetime.strptime(stamp, '%Y%m%dT%H%M%SZ').replace(tzinfo=datetime.timezone.utc)
        if date != stamp[:8] or abs(time.time() - observed.timestamp()) > 300:
            return False
        if headers.get('X-Amz-Security-Token') != credentials.get('session'):
            return False
        digest = hashlib.sha256(body).hexdigest()
        if headers['X-Amz-Content-Sha256'] != digest:
            return False
        names = fields['SignedHeaders'].split(';')
        if names != sorted(set(names)) or not {'host', 'x-amz-date', 'x-amz-content-sha256'}.issubset(names):
            return False
        if credentials.get('session') and 'x-amz-security-token' not in names:
            return False
        url = urlsplit(target)
        encode = lambda text: quote_from_bytes(unquote_to_bytes(text), safe='-_.~')
        path = '/'.join(encode(part) for part in url.path.split('/'))
        pairs = [item.partition('=') for item in url.query.split('&')] if url.query else []
        query = '&'.join(k + '=' + v for k, v in sorted((encode(k), encode(v)) for k, _, v in pairs))
        canonical_headers = ''.join(name + ':' + ','.join(' '.join(v.split()) for v in headers.get_all(name)) + '\n' for name in names)
        canonical = '\n'.join([method, path, query, canonical_headers, fields['SignedHeaders'], digest])
        text = '\n'.join(['AWS4-HMAC-SHA256', stamp, scope, hashlib.sha256(canonical.encode()).hexdigest()])
        key = ('AWS4' + credentials['secret']).encode()
        for value in [date, region, service, ending]:
            key = hmac.new(key, value.encode(), hashlib.sha256).digest()
        return hmac.compare_digest(hmac.new(key, text.encode(), hashlib.sha256).hexdigest(), fields['Signature'])
    except (KeyError, TypeError, ValueError):
        return False


def serve(port, credentials, certs):
    state = dict(s3={}, drive={}, files={}, reserved=set(), refreshes=0, access_tokens={},
                 readbacks=[], signature_checks=[], s3_requests=[], uploaded_ids=[], wrong_returned_id=False,
                 duplicate_ids_response=False, region=credentials['region'])

    write_lock=threading.Lock()
    state['s3_operations']={}
    state['drop_s3_create_response']=False
    state['pause_s3_create_response']=False
    create_applied=threading.Event()
    create_release=threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, code, body=None, kind='application/json', headers=None):
            data = body if isinstance(body, bytes) else json.dumps(body or {}).encode()
            self.send_response(code)
            self.send_header('Content-Type', kind)
            self.send_header('Content-Length', str(len(data)))
            for key,value in (headers or {}).items():self.send_header(key,value)
            self.end_headers()
            # Record before sending so the caller cannot race the receipt append.
            if self.command == 'GET':
                state['readbacks'].append(dict(path=self.path, status=code,
                    sha256=hashlib.sha256(data).hexdigest(), bytes=len(data)))
            try:self.wfile.write(data)
            except (BrokenPipeError,ConnectionResetError,ssl.SSLError):pass

        def do_GET(self):
            self.action()

        def do_PUT(self):
            self.action()

        def do_POST(self):
            self.action()

        def action(self):
            length = int(self.headers.get('Content-Length', '0'))
            if length < 0 or length > 8 * 1024 * 1024:
                return self.reply(413)
            body = self.rfile.read(length)
            url = urlsplit(self.path)
            query = parse_qs(url.query)
            if url.path == '/token':
                expected = {'grant_type': ['refresh_token'], 'client_id': [credentials['client']],
                    'client_secret': [credentials['client_secret']], 'refresh_token': [credentials['refresh']]}
                if self.command != 'POST' or parse_qs(body.decode()) != expected:
                    return self.reply(400, {'error': 'invalid_grant'})
                token = 'CANARY-cloud-issued-' + secrets.token_hex(16)
                state['access_tokens'][token] = time.monotonic() + 3600
                state['refreshes'] += 1
                return self.reply(200, dict(access_token=token, token_type='Bearer', expires_in=3600))
            if url.path.startswith('/drive/') or url.path.startswith('/upload/drive/'):
                token = self.headers.get('Authorization', '').removeprefix('Bearer ')
                if state['access_tokens'].get(token, 0) <= time.monotonic():
                    return self.reply(401, {'error': 'invalid_token'})
                return self.drive(url, query, body)
            valid = verify_s3(self.command, self.path, self.headers, body, credentials)
            state['signature_checks'].append(valid)
            authorization=self.headers.get('Authorization','')
            signed=authorization.split('SignedHeaders=',1)[1].split(',')[0].split(';') if 'SignedHeaders=' in authorization else []
            state['s3_requests'].append(dict(method=self.command,path=self.path,valid=valid,
                operation_id=self.headers.get('x-amz-meta-hrns-operation'),
                if_none_match=self.headers.get('If-None-Match'),signed_headers=signed))
            if not valid:
                return self.reply(403, {'error': 'SignatureDoesNotMatch'})
            key = unquote_to_bytes(url.path.lstrip('/')).decode()
            if self.command == 'PUT':
                operation=self.headers.get('x-amz-meta-hrns-operation')
                with write_lock:
                    if self.headers.get('If-None-Match')=='*' and key in state['s3']:
                        return self.reply(412)
                    state['s3'][key] = body
                    if operation:state['s3_operations'][key]=operation
                    else:state['s3_operations'].pop(key,None)
                if operation and state['pause_s3_create_response']:
                    create_applied.set()
                    if not create_release.wait(30):
                        self.close_connection=True
                        return
                if operation and state['drop_s3_create_response']:
                    self.close_connection=True
                    try:self.connection.shutdown(2)
                    except OSError:pass
                    return
                return self.reply(200)
            if self.command == 'GET':
                metadata=state['s3_operations'].get(key)
                return self.reply(200, state['s3'][key], 'application/octet-stream',
                    {'x-amz-meta-hrns-operation':metadata} if metadata else {}) if key in state['s3'] else self.reply(404)
            return self.reply(405)

        def drive(self, url, query, body):
            if self.command == 'GET' and url.path == '/drive/v3/files/generateIds':
                count = int(query.get('count', ['10'])[0])
                if not 1 <= count <= 1000 or query.get('space', ['drive']) != ['drive']:
                    return self.reply(400)
                ids = ['cloud-' + secrets.token_hex(16) for _ in range(count)]
                state['reserved'].update(ids)
                if state['duplicate_ids_response'] and count > 1:
                    ids[-1] = ids[0]
                return self.reply(200, dict(ids=ids, space='drive', kind='drive#generatedIds'))
            if self.command == 'POST' and url.path == '/upload/drive/v3/files' and query.get('uploadType') == ['multipart']:
                try:
                    message = BytesParser(policy=default).parsebytes(('Content-Type: ' + self.headers.get('Content-Type', '') + '\r\n\r\n').encode() + body)
                    parts = list(message.iter_parts())
                    if message.get_content_type() != 'multipart/related' or len(parts) != 2 or parts[0].get_content_type() != 'application/json':
                        return self.reply(400)
                    metadata = json.loads(parts[0].get_payload(decode=True))
                    file_id = metadata['id']
                    parents = metadata.get('parents', ['root'])
                    if not isinstance(file_id, str) or file_id not in state['reserved'] or len(parents) != 1:
                        return self.reply(400)
                    if file_id in state['files']:
                        return self.reply(409, {'error': 'alreadyExists'})
                    data = parts[1].get_payload(decode=True)
                    name = metadata.get('name', 'Untitled')
                    info = dict(id=file_id, name=name, parents=parents, size=str(len(data)),
                        md5Checksum=hashlib.md5(data).hexdigest(), mimeType=parts[1].get_content_type())
                    state['files'][file_id] = dict(metadata=info, data=data)
                    state['drive'].setdefault(parents[0], {})[name] = data
                    state['uploaded_ids'].append(file_id)
                    result = {**info, 'id': 'wrong-id'} if state['wrong_returned_id'] else info
                    return self.reply(200, result)
                except (KeyError, TypeError, ValueError):
                    return self.reply(400)
            if self.command == 'GET' and url.path.startswith('/drive/v3/files/'):
                file_id = url.path.rsplit('/', 1)[1]
                if file_id not in state['files']:
                    return self.reply(404)
                saved = state['files'][file_id]
                if query.get('alt') == ['media']:
                    return self.reply(200, saved['data'], saved['metadata']['mimeType'])
                fields = query.get('fields', [','.join(saved['metadata'])])[0].split(',')
                return self.reply(200, {k: v for k, v in saved['metadata'].items() if k in fields})
            return self.reply(404)

    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certs / 'server.pem', certs / 'server.key')
    server.socket = context.wrap_socket(server.socket, server_side=True)
    server.state = state
    server.s3_create_applied=create_applied
    server.s3_create_release=create_release
    return server
