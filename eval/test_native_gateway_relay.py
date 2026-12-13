"""Deterministic TCP chunk boundaries for the fixed-address evaluation relay."""
import hashlib,http.client,http.server,json,selectors,shutil,socket,subprocess,threading,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
HARNESS=r"""
const fs=require('node:fs'),vm=require('node:vm'),{EventEmitter}=require('node:events');
const input=JSON.parse(fs.readFileSync(0,'utf8'));let accept,destination,upstream,writes=[],events=[];
class Stream extends EventEmitter {destroy(){this.destroyed=true;} end(){} pipe(){return this;} write(bytes){writes.push(Buffer.from(bytes));return true;}}
const client=new Stream();
const net={createServer(fn){accept=fn;return {listen(){}};},connect(port,host){destination={port,host};return upstream=new Stream();}};
vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'),{Buffer,require(name){if(name!=='net')throw Error('unexpected import');return net;},process:{stdout:{write(line){events.push(JSON.parse(line));}},argv:['node','relay','8080','fixed-parent','12345'],exit(){throw Error('invalid relay arguments');}}});
accept(client);for(const part of input.chunks)client.emit('data',Buffer.from(part));
if(input.upstream_end)upstream.emit('end');
if(input.rejected_connections)for(let i=0;i<input.rejected_connections;i++){const extra=new Stream();accept(extra);extra.emit('data',Buffer.from('GET / HTTP/1.1\r\n\r\n'));}
if(input.upstream_error)upstream.emit('error',Object.assign(new Error('PRIVATE_SENTINEL'),{code:input.upstream_error}));
process.stdout.write(JSON.stringify({destroyed:!!client.destroyed,destination,events,forwarded:Buffer.concat(writes).toString()}));
"""
class RelayChunks(unittest.TestCase):
    def relay(self,chunks,**options):
        node=shutil.which('node');self.assertIsNotNone(node)
        run=subprocess.run([node,'-e',HARNESS,str(ROOT/'eval/fixtures/native_gateway_relay.js')],input=json.dumps(dict(chunks=chunks,**options)),capture_output=True,text=True,timeout=5)
        self.assertEqual(run.returncode,0,run.stderr);return json.loads(run.stdout)
    def header(self,size=None):
        start='POST /native-responses HTTP/1.1\r\nHost: private-placeholder\r\nX-Pad: '
        end='\r\n\r\n'
        return start+('a'*max(0,(size or len(start)+len(end))-len(start)-len(end)))+end
    def assert_forwarded(self,chunks,original):
        result=self.relay(chunks);self.assertFalse(result['destroyed'])
        self.assertEqual(result['destination'],{'host':'fixed-parent','port':12345})
        self.assertEqual(result['forwarded'],original.replace('Host: private-placeholder','Host: 127.0.0.1:12345',1))
    def test_large_body_coalesced_with_small_header(self):
        payload=self.header()+'b'*100000
        self.assert_forwarded([payload],payload)
    def test_header_and_body_in_separate_chunks(self):
        header=self.header();body='b'*100000
        self.assert_forwarded([header[:15],header[15:],body],header+body)
    def test_exact_header_limit_with_body_in_same_chunk(self):
        payload=self.header(65536)+'body'
        self.assert_forwarded([payload],payload)
    def test_oversized_header_rejected_independent_of_chunking(self):
        header=self.header(65537)
        for chunks in [[header],[header[:65000],header[65000:]]]:
            with self.subTest(lengths=list(map(len,chunks))):
                result=self.relay(chunks);self.assertTrue(result['destroyed']);self.assertFalse(result['forwarded'])
    def test_incomplete_oversized_header_rejected(self):
        result=self.relay(['a'*65537]);self.assertTrue(result['destroyed']);self.assertFalse(result['forwarded'])
    def test_clean_eof_without_http_reply_is_distinguished(self):
        result=self.relay([self.header()],upstream_end=True)
        self.assertTrue(result['destroyed']);self.assertEqual(result['events'],[dict(type='native_gateway_relay_failure',reason='upstream_eof_without_reply',buffer_bytes=len(self.header()),error_code=None)])
    def test_diagnostic_count_is_bounded_for_rejected_connections(self):
        result=self.relay(['GET / HTTP/1.1\r\n\r\n'],rejected_connections=100)
        self.assertEqual(len(result['events']),64)
        self.assertTrue(all(e['reason']=='host_count' for e in result['events']))
    def test_upstream_error_logs_only_reason_and_known_code(self):
        for code,expected in [('ECONNRESET','ECONNRESET'),('PRIVATE_ERROR_CODE','unknown')]:
            result=self.relay([self.header()],upstream_error=code)
            self.assertTrue(result['destroyed']);self.assertEqual(result['events'],[dict(type='native_gateway_relay_failure',reason='upstream_error',buffer_bytes=len(self.header()),error_code=expected)])
            self.assertNotIn('PRIVATE_SENTINEL',json.dumps(result['events']))
    def test_actual_tcp_large_body_is_preserved_and_host_is_rewritten(self):
        errors=[]
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                try:
                    size=int(self.headers['Content-Length']);assert 0<size<=200000
                    body=self.rfile.read(size);assert len(body)==size
                    raw=json.dumps(dict(sha256=hashlib.sha256(body).hexdigest(),host=self.headers['Host'])).encode()
                    self.send_response(200);self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
                except Exception as error:errors.append(type(error).__name__)
            def log_message(self,*args):pass
        upstream=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=upstream.serve_forever,daemon=True);thread.start()
        wrapper="const net=require('node:net');const original=net.createServer;net.createServer=(fn)=>{const s=original(fn);s.once('listening',()=>process.stdout.write(JSON.stringify(s.address().port)+'\\n'));return s;};const file=process.argv[1],port=process.argv[2];process.argv=['node',file,'0','127.0.0.1',port];require(file);"
        process=subprocess.Popen([shutil.which('node'),'-e',wrapper,str(ROOT/'eval/fixtures/native_gateway_relay.js'),str(upstream.server_port)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout,selectors.EVENT_READ);self.assertTrue(selector.select(5),'relay did not bind')
                port=json.loads(process.stdout.readline())
            body=bytes(range(256))*400;header=f'POST /native-responses HTTP/1.1\r\nHost: private-placeholder\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n'.encode()
            for chunks in [[header+body],[header[:9],header[9:],body]]:
                with self.subTest(writes=len(chunks)),socket.create_connection(('127.0.0.1',port),timeout=5) as client:
                    for chunk in chunks:client.sendall(chunk)
                    response=http.client.HTTPResponse(client);response.begin()
                    self.assertEqual(response.status,200)
                    self.assertEqual(json.loads(response.read()),dict(sha256=hashlib.sha256(body).hexdigest(),host=f'127.0.0.1:{upstream.server_port}'))
            self.assertFalse(errors)
        finally:
            if process.poll() is None:process.terminate()
            try:process.communicate(timeout=3)
            except subprocess.TimeoutExpired:process.kill();process.communicate(timeout=3)
            upstream.shutdown();upstream.server_close();thread.join(3);self.assertFalse(thread.is_alive())
    def test_missing_or_duplicate_host_rejected(self):
        for header in ['POST / HTTP/1.1\r\n\r\n','POST / HTTP/1.1\r\nHost: a\r\nhost: b\r\n\r\n']:
            result=self.relay([header]);self.assertTrue(result['destroyed']);self.assertFalse(result['forwarded'])
if __name__=='__main__':unittest.main()
