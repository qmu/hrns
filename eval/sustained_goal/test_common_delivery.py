"""Three actual CLIs -> same wallet path -> framed synthetic native broker."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import shutil
import socketserver
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest

from adapters import Adapter
from gateway import Gateway
from native_upstream import NativeSocket,NativeError,ResponseUpstream
from unix_gateway import UnixGateway
from isolation import CandidateSandbox
from opencode_server import private_server


class Backend(socketserver.ThreadingUnixStreamServer):
    daemon_threads=True
    def __init__(self,path,model):
        self.requests=[];self.model=model
        super().__init__(str(path),BackendHandler)


class BackendHandler(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(5)
        def exact(size):
            data=b''
            while len(data)<size:
                part=self.request.recv(size-len(data))
                if not part:raise RuntimeError('fixture client disconnected')
                data+=part
            return data
        size=struct.unpack('>I',exact(4))[0];body=json.loads(exact(size));self.server.requests.append(body)
        if len(self.server.requests)==1:
            output=[dict(type='reasoning',id='rs_fixture',summary=[dict(type='summary_text',text='Synthetic inspection.')],
                         encrypted_content='OPAQUE_TOOL_ROUNDTRIP'),
                    dict(type='function_call',id='fc_fixture',call_id='call_read',name='read',namespace='hrns',
                         arguments=json.dumps(dict(path='proof.txt')),status='completed')]
        else:
            output=[dict(type='message',id='msg_fixture',role='assistant',status='completed',
                         content=[dict(type='output_text',text='Read the proof file.',annotations=[])])]
        reply=dict(id='resp_fixture_'+str(len(self.server.requests)),object='response',created_at=int(time.time()),
                   model=self.server.model,status='completed',output=output,usage=dict(input_tokens=20,output_tokens=5,total_tokens=25))
        data=json.dumps(reply).encode();self.request.sendall(struct.pack('>I',len(data))+data)


@unittest.skipUnless(os.environ.get('HRNS_SUSTAINED_NATIVE')=='1' and sys.platform=='darwin','explicit installed CLI synthetic delivery')
class CommonDelivery(unittest.TestCase):
    def test_read_tool_roundtrip_and_reasoning_preservation_for_all_three_clis(self):
        reports={}
        for arm in ['hrns','pi','opencode']:
            with self.subTest(arm=arm),tempfile.TemporaryDirectory(prefix='hrns-common-',dir='/tmp') as directory:
                root=Path(directory);workspace=root/'workspace';workspace.mkdir()
                (workspace/'proof.txt').write_text('TOOL_PROOF_MARKER\n')
                backend=Backend(root/'native.sock','gpt-6-luna');bt=threading.Thread(target=backend.serve_forever,daemon=True);bt.start()
                cap=dict(tokens=1000000,micro_usd=10000000,requests=2)
                prices=dict(input=1000000,cached=100000,cache_write=2000000,output=4000000)
                gateway=Gateway(root/'gateway',root/'wallet.sqlite',prices,cap,cap,arm,'gpt-6-luna',32768,2048,
                    ResponseUpstream(NativeSocket(root/'native.sock',5),'gpt-6-luna','low',2048,flat_tools=arm!='hrns'))
                gt=threading.Thread(target=gateway.serve_forever,daemon=True);gt.start()
                unix=UnixGateway(root/'budget.sock',gateway);ut=threading.Thread(target=unix.serve_forever,daemon=True);ut.start()
                stack=ExitStack()
                try:
                    binary=Path(__file__).resolve().parents[2]/'target/release/hrns' if arm=='hrns' else shutil.which(arm)
                    adapter=Adapter(arm,binary,workspace,root/'adapter','http://127.0.0.1:'+str(gateway.server_port)+'/v1',
                        'gpt-6-luna',responses_profile=True,native_socket=root/'budget.sock' if arm=='hrns' else None)
                    runtimes=[]
                    if arm=='pi':
                        launcher=Path(binary).resolve();current=launcher.parent.parent/'install/current-version'
                        runtimes=[current,current.parent/'releases'/current.read_text().strip(),Path(shutil.which('node')).resolve()]
                    if arm=='opencode':
                        holder=[]
                        def wrap_server(argv,port):
                            boundary=CandidateSandbox(adapter,root/'candidate.sb',runtime_paths=runtimes,listen_port=port)
                            holder.append(boundary);return boundary.wrap(argv)
                        url,environment=stack.enter_context(private_server(Path(binary),workspace,adapter.env,root,
                            command_wrapper=wrap_server,mcp_name=None))
                        adapter.attach_private_server(url,environment['OPENCODE_SERVER_PASSWORD']);boundary=holder[0]
                    else:
                        boundary=CandidateSandbox(adapter,root/'candidate.sb',runtime_paths=runtimes)
                    # An ordinary child must reach the budget socket, but cannot
                    # connect directly to the credential-owning upstream socket.
                    if arm=='hrns':
                        source=root/'connect.rs'
                        source.write_text('fn main(){let p=std::env::args().nth(1).unwrap();std::process::exit(if std::os::unix::net::UnixStream::connect(p).is_ok(){0}else{1});}')
                        probe=Path(adapter.env['TMPDIR'])/'connect-probe'
                        compiled=subprocess.run(['rustc',str(source),'-o',str(probe)],capture_output=True,timeout=20)
                        self.assertEqual(compiled.returncode,0,compiled.stderr)
                        allowed=subprocess.run(boundary.wrap([str(probe),str((root/'budget.sock').resolve())]),
                            env=adapter.env,capture_output=True,timeout=3)
                        denied=subprocess.run(boundary.wrap([str(probe),str((root/'native.sock').resolve())]),
                            env=adapter.env,capture_output=True,timeout=3)
                        self.assertEqual(allowed.returncode,0,allowed.stderr)
                        self.assertNotEqual(denied.returncode,0)
                    before=NativeSocket(root/'budget.sock',3).complete({'hrns_control':'budget_status'})
                    self.assertEqual(before['requests_remaining'],2)
                    result=adapter.invoke('Read proof.txt and report its contents.',timeout=25)
                    diagnostic=(root/'adapter/turn-0/stderr').read_text()+(root/'adapter/turn-0/stdout').read_text()[-3000:]
                    self.assertEqual(result['exit_code'],0,(arm,result,diagnostic))
                    self.assertEqual(len(backend.requests),2,(arm,len(backend.requests),diagnostic))
                    first,second=backend.requests
                    self.assertNotIn('TOOL_PROOF_MARKER',json.dumps(first))
                    results=[x for x in second['input'] if x.get('type')=='function_call_output' and x.get('call_id')=='call_read']
                    self.assertEqual(len(results),1)
                    self.assertIn('TOOL_PROOF_MARKER',json.dumps(results[0]))
                    self.assertIn('OPAQUE_TOOL_ROUNDTRIP',json.dumps(second['input']))
                    self.assertEqual(first['reasoning'],dict(effort='low',summary='auto'))
                    self.assertEqual(second['reasoning'],first['reasoning'])
                    wallet=gateway.wallet()
                    try:self.assertEqual(wallet.totals(),dict(tokens=50,micro_usd=80,requests=2))
                    finally:wallet.close()
                    after=NativeSocket(root/'budget.sock',3).complete({'hrns_control':'budget_status'})
                    self.assertEqual(after['requests_remaining'],0)
                    self.assertEqual(after['token_threshold_remaining'],999950)
                    self.assertFalse(after['estimated_total_tokens'])
                    with self.assertRaises(NativeError) as stopped:
                        NativeSocket(root/'budget.sock',3).complete(dict(model='gpt-6-luna',input=[]))
                    self.assertEqual(stopped.exception.kind,'budget')
                    self.assertEqual(len(backend.requests),2)
                    reports[arm]=dict(result=result,budget_before=before,budget_after=after,policy=boundary.path.read_text(),canonical_requests=backend.requests,
                        settlements=[json.loads(p.read_text()) for p in (root/'gateway').glob('*/settlement.json')])
                finally:
                    stack.close()
                    unix.shutdown();unix.server_close();ut.join(timeout=3)
                    gateway.shutdown();gateway.server_close();gt.join(timeout=3)
                    backend.shutdown();backend.server_close();bt.join(timeout=3)
        destination=os.environ.get('HRNS_COMMON_DELIVERY_REPORT')
        if destination:
            with Path(destination).open('x') as stream:json.dump(reports,stream,indent=2)


if __name__=='__main__':unittest.main()
