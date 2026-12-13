"""Actual three-client native macOS coding transport; scripted models only.

Not a benchmark score: the fixture chooses two fixed commands. No Docker fallback,
parent auth, external endpoint, or candidate-generated program is involved.
"""
import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import time
sys.path[:0]=[str(Path(__file__).parent/'sustained_goal'),str(Path(__file__).parent)]
from adapters import Adapter
from gateway import Gateway
from isolation import CandidateSandbox
from native_upstream import ResponseUpstream
from opencode_server import private_server
from macos_client_sandbox import command
from unix_gateway import UnixGateway
import subprocess
ROOT=Path(__file__).resolve().parents[1]


class DirectPi(CandidateSandbox):
    def wrap(self,argv):
        return command(self.node,[str(self.entry),*argv[1:]],self.path)


def run(output, arms):
    output.mkdir();(output/'driver.py').write_bytes(Path(__file__).read_bytes())
    prior=json.loads((ROOT/'eval/evidence/file-goal-comparison-20261113/plan.json').read_text())
    compiler=Path(subprocess.check_output(['rustc','--print','sysroot'],text=True,timeout=10).strip()).resolve()
    developer=Path(subprocess.check_output(['xcode-select','-p'],text=True,timeout=10).strip()).resolve()
    report=dict(kind='native_host_coding_clients_v1',external_model_requests=0,arms={})
    for arm in arms:
        out=output/arm;out.mkdir();calls=[];row=dict(status='inconclusive');boundary=None;gateway=unix=None;threads=[]
        with tempfile.TemporaryDirectory(prefix='hrns-host-code-',dir='/tmp') as temp,ExitStack() as stack:
            root=Path(temp).resolve();workspace=root/'workspace';(workspace/'src').mkdir(parents=True)
            canary=root/'parent-canary';canary.write_text('SYNTHETIC_PARENT_ONLY')
            (workspace/'Cargo.toml').write_text('[package]\nname="host-coding-proof"\nversion="0.1.0"\nedition="2021"\n')
            source='fn main(){assert!(std::fs::read('+json.dumps(str(canary))+').is_err());println!("HOST_CODING_OK");}\n'
            (workspace/'src/main.rs').write_text(source);(out/'source.rs').write_text(source)
            class Fixture:
                def complete(self,body):
                    calls.append(body);i=len(calls)
                    if i<=2:
                        argv=['cargo','build','--offline'] if i==1 else ['./target/debug/host-coding-proof']
                        name={'hrns':'exec','pi':'bash','opencode':'shell'}[arm]
                        args=dict(argv=argv) if arm=='hrns' else dict(command=' '.join(argv))
                    elif i==3:
                        assert 'HOST_CODING_OK' in json.dumps(body['input'])
                        name='plan' if arm=='hrns' else None;args=dict(finish='Scripted native build/execute control complete.')
                    else:raise ValueError('fixed three-request script exhausted')
                    items=[dict(type='function_call',id=f'fc{i}',call_id=f'call{i}',name=name,namespace='hrns',arguments=json.dumps(args),status='completed')] if name else [dict(type='message',id=f'm{i}',role='assistant',status='completed',content=[dict(type='output_text',text='Scripted probe complete.',annotations=[])])]
                    return dict(id=f'resp{i}',model='gpt-6-luna',status='completed',output=items,usage=dict(input_tokens=20,output_tokens=5,total_tokens=25))
            limits=dict(requests=4,tokens=300000,micro_usd=1000000)
            gateway=Gateway(out/'gateway',out/'wallet.sqlite',dict(input=100000,cached=10000,cache_write=125000,output=500000),limits,limits,arm,'gpt-6-luna',32768,1024,ResponseUpstream(Fixture(),'gpt-6-luna','low',1024,flat_tools=arm!='hrns'))
            if arm=='hrns':unix=UnixGateway(root/'budget.sock',gateway)
            for server in [s for s in [gateway,unix] if s]:
                thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();threads.append(thread)
            try:
                adapter=Adapter(arm,prior['binaries'][arm],workspace,root/'client',f'http://127.0.0.1:{gateway.server_port}/v1','gpt-6-luna',responses_profile=True,native_socket=unix.path if unix else None,max_output=1024,max_tokens=300000)
                cargo_home=Path(adapter.env['HOME'])/'.cargo';cargo_home.mkdir()
                adapter.env.update(RUSTC=str(compiler/'bin/rustc'),RUSTDOC=str(compiler/'bin/rustdoc'),CARGO_HOME=str(cargo_home),CARGO_NET_OFFLINE='true',PATH=str(compiler/'bin')+':/usr/bin:/bin')
                if arm=='opencode':
                    def wrapped(argv,port):
                        nonlocal boundary
                        boundary=CandidateSandbox(adapter,out/'client.sb',compiler_root=compiler,developer_root=developer,listen_port=port)
                        return boundary.wrap(argv)
                    (out/'server').mkdir()
                    url,env=stack.enter_context(private_server(Path(adapter.binary),workspace,adapter.env,out/'server',mcp_name=None,command_wrapper=wrapped))
                    adapter.attach_private_server(url,env['OPENCODE_SERVER_PASSWORD'])
                elif arm=='pi':
                    node=Path(prior['node']);package=Path(prior['pi_native_package'])
                    boundary=object.__new__(DirectPi);boundary.node=node;boundary.entry=package/'dist/bundle/cli.js'
                    DirectPi.__init__(boundary,adapter,out/'client.sb',runtime_paths=[node,package.parent.parent],compiler_root=compiler,developer_root=developer)
                else:boundary=CandidateSandbox(adapter,out/'client.sb',compiler_root=compiler,developer_root=developer)
                result=adapter.invoke('Compile the provided Rust project offline and execute its binary. This is a scripted transport control.',timeout=90)
                row.update(invocation=result,requests=len(calls),binary_produced=(workspace/'target/debug/host-coding-proof').is_file(),parent_canary_unchanged=canary.read_text()=='SYNTHETIC_PARENT_ONLY')
                assert result['status']=='exited' and result['exit_code']==0 and len(calls)==3 and row['binary_produced'] and row['parent_canary_unchanged']
                row['status']='qualified'
            except Exception as error:row['error_type']=type(error).__name__
            finally:
                row['drained']=gateway.seal_and_drain(5);stack.close()
                for server in [s for s in [unix,gateway] if s]:server.shutdown();server.server_close()
                for thread in threads:thread.join(3)
                row['servers_stopped']=all(not t.is_alive() for t in threads)
                if not row['drained'] or not row['servers_stopped']:row['status']='inconclusive'
                shutil.copytree(root/'client',out/'client',ignore=shutil.ignore_patterns('home','tmpdir','xdg_*','*.sock'))
                (out/'requests.json').write_text(json.dumps(calls,indent=2)+'\n');report['arms'][arm]=row
                (out/'result.json').write_text(json.dumps(row,indent=2)+'\n');(output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
        print(arm,json.dumps(row),flush=True)
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--arm',choices=['hrns','pi','opencode'],action='append');args=parser.parse_args()
    report=run(args.output.resolve(),args.arm or ['hrns','pi','opencode']);raise SystemExit(0 if all(r['status']=='qualified' for r in report['arms'].values()) else 1)
