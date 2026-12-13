"""Regression: build inside the actual private server tool, not a sibling CLI."""
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

from adapters import Adapter
from delivery import events
from isolation import CandidateSandbox
from opencode_server import private_server
from dependencies import configure


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_POST(self):
        body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.server.requests.append(body)
        if len(self.server.requests)==1:
            output=[dict(type='function_call',id='fc_build',call_id='call_build',name=getattr(self.server,'tool_name','shell'),
                arguments=json.dumps(dict(command='cargo build --offline && ./target/debug/receivables')),status='completed')]
        else:
            output=[dict(type='message',id='msg_done',role='assistant',status='completed',content=[dict(type='output_text',text='Fixture complete.',annotations=[])])]
        data=events(dict(id='resp_fixture',object='response',created_at=1,model='gpt-6-luna',status='completed',output=output,
            usage=dict(input_tokens=20,output_tokens=5,total_tokens=25)))
        self.send_response(200);self.send_header('Content-Type','text/event-stream');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)


@unittest.skipUnless(os.environ.get('HRNS_SUSTAINED_NATIVE')=='1' and os.environ.get('HRNS_PILOT_VENDOR') and sys.platform=='darwin','explicit actual private server and frozen vendor')
class ServerToolEnvironment(unittest.TestCase):
    def test_real_pi_bash_builds_csv_and_json_with_prepared_compiler_and_vendor(self):
        with tempfile.TemporaryDirectory(prefix='hrns-pi-tool-env-') as temporary, ExitStack() as stack:
            root=Path(temporary);workspace=root/'workspace';(workspace/'src').mkdir(parents=True)
            (workspace/'Cargo.toml').write_text('[package]\nname="receivables"\nversion="0.1.0"\nedition="2021"\n[dependencies]\ncsv="1"\nserde_json="1"\n')
            (workspace/'src/main.rs').write_text('fn main(){let mut r=csv::Reader::from_reader(&b"a,b\\n1,2\\n"[..]);let n=r.records().count();println!("{}",serde_json::json!({"SERVER_TOOL_BUILD_PROOF":n}));}')
            provider=ThreadingHTTPServer(('127.0.0.1',0),Handler);provider.requests=[];provider.tool_name='bash'
            thread=threading.Thread(target=provider.serve_forever,daemon=True);thread.start()
            stack.callback(provider.server_close);stack.callback(provider.shutdown)
            binary=Path(shutil.which('pi'));adapter=Adapter('pi',binary,workspace,root/'adapter',
                'http://127.0.0.1:'+str(provider.server_port)+'/v1','gpt-6-luna',responses_profile=True)
            compiler=Path(subprocess.check_output(['rustc','--print','sysroot'],text=True).strip());developer=Path(subprocess.check_output(['xcode-select','-p'],text=True).strip())
            mirror=Path(os.environ['HRNS_PILOT_VENDOR']);launcher=binary.resolve();current=launcher.parent.parent/'install/current-version'
            runtimes=[current,current.parent/'releases'/current.read_text().strip(),Path(shutil.which('node')).resolve(),mirror]
            boundary=CandidateSandbox(adapter,root/'candidate.sb',runtime_paths=runtimes,compiler_root=compiler,developer_root=developer)
            configure(adapter.env['CARGO_HOME'],mirror)
            result=adapter.invoke('Run the registered synthetic build tool.',timeout=40)
            self.assertEqual(result['exit_code'],0,result);self.assertEqual(len(provider.requests),2)
            outputs=[x for x in provider.requests[1]['input'] if x.get('type')=='function_call_output' and x.get('call_id')=='call_build']
            self.assertEqual(len(outputs),1)
            text=outputs[0]['output']
            if isinstance(text,list):text='\n'.join(p.get('text','') for p in text)
            proofs=[json.loads(line) for line in text.splitlines() if line.startswith('{')]
            self.assertIn({'SERVER_TOOL_BUILD_PROOF':1},proofs)
            self.assertTrue((workspace/'Cargo.lock').is_file());self.assertTrue((workspace/'target/debug/receivables').is_file())
            destination=os.environ.get('HRNS_PI_ENV_REPORT')
            if destination:
                with Path(destination).open('x') as stream:json.dump(dict(model_requests=0,synthetic_requests=2,result=result,
                    tool_output=outputs[0],policy=boundary.path.read_text(),compiler=str(compiler)),stream,indent=2)

    def test_real_opencode_shell_builds_csv_and_json_with_prepared_compiler_and_vendor(self):
        with tempfile.TemporaryDirectory(prefix='hrns-server-env-') as temporary, ExitStack() as stack:
            root=Path(temporary);workspace=root/'workspace';(workspace/'src').mkdir(parents=True)
            (workspace/'Cargo.toml').write_text('[package]\nname="receivables"\nversion="0.1.0"\nedition="2021"\n[dependencies]\ncsv="1"\nserde_json="1"\n')
            (workspace/'src/main.rs').write_text('fn main(){let mut r=csv::Reader::from_reader(&b"a,b\\n1,2\\n"[..]);let n=r.records().count();println!("{}",serde_json::json!({"SERVER_TOOL_BUILD_PROOF":n}));}')
            provider=ThreadingHTTPServer(('127.0.0.1',0),Handler);provider.requests=[]
            thread=threading.Thread(target=provider.serve_forever,daemon=True);thread.start()
            stack.callback(provider.server_close);stack.callback(provider.shutdown)
            binary=Path(shutil.which('opencode'));adapter=Adapter('opencode',binary,workspace,root/'adapter',
                'http://127.0.0.1:'+str(provider.server_port)+'/v1','gpt-6-luna',responses_profile=True)
            compiler=Path(subprocess.check_output(['rustc','--print','sysroot'],text=True).strip());developer=Path(subprocess.check_output(['xcode-select','-p'],text=True).strip())
            mirror=Path(os.environ['HRNS_PILOT_VENDOR'])
            def wrap(argv,port):
                boundary=CandidateSandbox(adapter,root/'candidate.sb',runtime_paths=[mirror],compiler_root=compiler,developer_root=developer,listen_port=port)
                configure(adapter.env['CARGO_HOME'],mirror)
                return boundary.wrap(argv)
            url,environment=stack.enter_context(private_server(binary,workspace,adapter.env,root,command_wrapper=wrap,mcp_name=None))
            adapter.attach_private_server(url,environment['OPENCODE_SERVER_PASSWORD'])
            result=adapter.invoke('Run the registered synthetic build tool.',timeout=40)
            self.assertEqual(result['exit_code'],0,result)
            self.assertEqual(len(provider.requests),2)
            outputs=[x for x in provider.requests[1]['input'] if x.get('type')=='function_call_output' and x.get('call_id')=='call_build']
            self.assertEqual(len(outputs),1)
            self.assertIn('SERVER_TOOL_BUILD_PROOF',json.dumps(outputs[0]))
            self.assertEqual(json.loads(outputs[0]['output'].splitlines()[-1]),{'SERVER_TOOL_BUILD_PROOF':1})
            self.assertTrue((workspace/'Cargo.lock').is_file())
            self.assertTrue((workspace/'target/debug/receivables').is_file())
            self.assertTrue(environment['PATH'].startswith(str(compiler/'bin')))
            self.assertEqual(environment['CARGO_HOME'],adapter.env['CARGO_HOME'])
            destination=os.environ.get('HRNS_SERVER_ENV_REPORT')
            if destination:
                from probe_clients import digest
                with Path(destination).open('x') as stream:
                    json.dump(dict(model_requests=0,synthetic_requests=len(provider.requests),result=result,
                        tool_output=outputs[0],server_compiler_path=environment['PATH'].split(':')[0],
                        server_cargo_home=environment['CARGO_HOME'],policy=(root/'candidate.sb').read_text(),
                        lock_sha256=digest(workspace/'Cargo.lock'),binary_sha256=digest(workspace/'target/debug/receivables')),stream,indent=2)



if __name__=='__main__':unittest.main()
