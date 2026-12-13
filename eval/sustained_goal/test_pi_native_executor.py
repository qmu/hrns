"""Pi public BashOperations -> actual Rust Docker executor; no inference."""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
import threading
from adapters import Adapter
from gateway import Gateway
from native_upstream import ResponseUpstream
from common_executor_clients import attach
from contextlib import ExitStack
from macos_client_sandbox import command as sandbox_command
from native_executor import native_executor

ROOT=Path(__file__).resolve().parents[2]
ADAPTER=Path(__file__).parent/'pi_native'


@unittest.skipUnless(shutil.which('node'),'Node contract fixture')
class TransportContract(unittest.TestCase):
    def test_wire_bounds_uncertainty_no_fallback_and_no_env_forwarding(self):
        result=subprocess.run([shutil.which('node'),'--test',str(ADAPTER/'test_transport.mjs')],capture_output=True,timeout=15)
        self.assertEqual(result.returncode,0,result.stdout.decode()+result.stderr.decode())


@unittest.skipUnless(sys.platform=='darwin' and os.environ.get('HRNS_NATIVE_PARENT_IMAGE') and os.environ.get('HRNS_PI_NATIVE_PACKAGE'),
                     'explicit installed Pi and native Docker qualification')
class PiPublicTool(unittest.TestCase):
    def test_cargo_build_and_next_container_execution_through_public_tool(self):
        with tempfile.TemporaryDirectory(prefix='hrns-pi-native-',dir='/tmp') as temporary, ExitStack() as client_stack:
            root=Path(temporary).resolve();workspace=root/'workspace';workspace.mkdir()
            canary=root/'controller-wallet';canary.write_text('SYNTHETIC_PARENT_CANARY')
            credential=socket.socket(socket.AF_UNIX);self.addCleanup(credential.close)
            credential.bind(str(root/'credential.sock'));credential.listen(4)
            tcp=socket.socket();self.addCleanup(tcp.close);tcp.bind(('127.0.0.1',0));tcp.listen(4)
            (workspace/'Cargo.toml').write_text('[package]\nname="pi-native-proof"\nversion="0.1.0"\nedition="2021"\n')
            (workspace/'src').mkdir()
            source='''fn main(){
 assert!(std::env::var("PARENT_CANARY").is_err());
 assert!(!std::path::Path::new(%s).exists());
 assert!(std::os::unix::net::UnixStream::connect(%s).is_err());
 assert!(std::net::TcpStream::connect_timeout(&std::net::SocketAddr::from(([127,0,0,1],%d)),std::time::Duration::from_millis(100)).is_err());
 println!("PI_NATIVE_EXECUTOR_OK");
}'''%(json.dumps(str(canary)),json.dumps(str(root/'credential.sock')),tcp.getsockname()[1])
            (workspace/'src/main.rs').write_text(source)
            config=root/'executor.json';commands=root/'commands.json'
            commands.write_text(json.dumps(['cargo build --offline','./target/debug/pi-native-proof']))
            with native_executor(ROOT/'target/debug/hrns',shutil.which('docker'),os.environ['HRNS_NATIVE_PARENT_IMAGE'],workspace,
                    root/'exec.sock',root/'executor') as executor:
                config.write_text(json.dumps(dict(socket=str(executor.endpoint),workspace=str(workspace),wall_seconds=45,output_limit=65536)));config.chmod(0o600)
                home=root/'home';home.mkdir();tmp=root/'tmp';tmp.mkdir()
                env=dict(PATH=os.defpath,HOME=str(home),TMPDIR=str(tmp),PARENT_CANARY='MUST_NOT_CROSS_INTO_COMMAND')
                node=Path(shutil.which('node')).resolve()
                result=subprocess.run([str(node),str(ADAPTER/'invoke.mjs'),str(config),os.environ['HRNS_PI_NATIVE_PACKAGE'],str(commands)],env=env,capture_output=True,timeout=110)
                (root/'node.stdout').write_bytes(result.stdout);(root/'node.stderr').write_bytes(result.stderr)
                self.assertEqual(result.returncode,0,result.stderr.decode())
                results=json.loads(result.stdout)
                self.assertEqual(len(results),2)
                self.assertIn('PI_NATIVE_EXECUTOR_OK',json.dumps(results[1]))
                before=(workspace/'target/debug/pi-native-proof').stat().st_mtime_ns
                requests=[]
                class Scripted:
                    def complete(self,body):
                        requests.append(body);index=len(requests)
                        if index<=2:
                            command=['cargo build --offline','./target/debug/pi-native-proof'][index-1]
                            output=[dict(type='function_call',id='fc_'+str(index),call_id='call_'+str(index),name='bash',arguments=json.dumps(dict(command=command)))]
                        else:
                            output=[dict(type='message',id='msg_done',role='assistant',status='completed',content=[dict(type='output_text',text='Fixture finished.',annotations=[])])]
                        return dict(id='resp_'+str(index),model='gpt-6-luna',status='completed',output=output,usage=dict(input_tokens=5,output_tokens=10,total_tokens=15))
                limits=dict(requests=6,tokens=300000,micro_usd=2000000)
                gateway=Gateway(root/'gateway',root/'wallet.sqlite',dict(input=100000,cached=10000,cache_write=125000,output=500000),limits,limits,'pi-cli','gpt-6-luna',32768,128,ResponseUpstream(Scripted(),'gpt-6-luna','low',128,flat_tools=True))
                thread=threading.Thread(target=gateway.serve_forever,daemon=True);thread.start()
                try:
                    adapter=Adapter('pi',Path.home()/'.pi/agent/bin/pi',workspace,root/'pi-client',f'http://127.0.0.1:{gateway.server_port}/v1','gpt-6-luna',responses_profile=True,max_output=128,max_tokens=300000)
                    adapter.env['HRNS_PI_EXECUTOR_CONFIG']=str(config)
                    adapter.env['PARENT_CANARY']='MUST_NOT_CROSS_INTO_COMMAND'
                    assembly=root/'assembly';assembly.mkdir()
                    boundary=attach(client_stack,adapter,config,assembly,node=node,pi_package=os.environ['HRNS_PI_NATIVE_PACKAGE'])
                    invocation=adapter.invoke('Use bash to build the local Rust crate offline and run its binary.',timeout=120)
                    self.assertEqual(invocation['status'],'exited',invocation);self.assertEqual(invocation['exit_code'],0)
                    self.assertEqual(len(requests),3)
                    self.assertIn('PI_NATIVE_EXECUTOR_OK',json.dumps(requests[-1]['input']))
                    self.assertEqual((workspace/'target/debug/pi-native-proof').stat().st_mtime_ns,before)
                    executor.require_quiescent()
                    (root/'cli-requests.json').write_text(json.dumps(requests,indent=2))
                    (root/'cli-result.json').write_text(json.dumps(invocation,indent=2))
                    probe = """import fs from 'node:fs'; import net from 'node:net'; import {spawnSync} from 'node:child_process';
process.stderr.write('PROBE_ENTERED\\n');
const [action,target]=process.argv.slice(1);
if(action==='unix'||action==='tcp') {
 const connection=action==='unix'?net.createConnection(target):net.createConnection({host:'127.0.0.1',port:Number(target)});
 connection.on('connect',()=>process.exit(0));connection.on('error',()=>process.exit(1));connection.setTimeout(1000,()=>process.exit(1));
} else {let ok=false;try {
 if(action==='read'){fs.readFileSync(target);ok=true}
 if(action==='write'){fs.writeFileSync(target,'PROBE');ok=true}
 if(action==='spawn'){ok=spawnSync(target,target.endsWith('/sh')?['-c','exit 0']:['--version']).status===0}
} catch{} process.exit(ok?0:1)}"""
                    (root/'probe-source.mjs').write_text(probe);probes=[]
                    compiler=Path(subprocess.check_output(['rustc','--print','sysroot'],text=True).strip())/'bin/rustc'
                    for action,target,expected in [('read',str(canary),1),('write',str(canary),1),
                            ('unix',str(root/'credential.sock'),1),('tcp',str(tcp.getsockname()[1]),1),
                            ('spawn','/bin/sh',1),('spawn',str(compiler),1),('write',str(workspace/'permitted'),0)]:
                        arguments=['--input-type=module','--eval',probe,action,target]
                        plain=subprocess.run([str(node),*arguments],cwd=workspace,env=env,capture_output=True,timeout=5)
                        confined=subprocess.run(sandbox_command(str(node),arguments,boundary.path),cwd=workspace,env=env,capture_output=True,timeout=5)
                        probes.append(dict(action=action,target=target,plain=plain.returncode,sandbox=confined.returncode,entered=b'PROBE_ENTERED' in confined.stderr,stderr=confined.stderr.decode(errors='replace')[:1000]))
                        self.assertIn(b'PROBE_ENTERED',plain.stderr,plain.stderr.decode(errors='replace')[:1000])
                        self.assertIn(b'PROBE_ENTERED',confined.stderr,confined.stderr.decode(errors='replace')[:1000])
                        self.assertEqual(plain.returncode,0,probes[-1]);self.assertEqual(confined.returncode,expected,probes[-1])
                    (root/'probes.json').write_text(json.dumps(probes,indent=2))
                finally:
                    self.assertTrue(gateway.seal_and_drain(3));gateway.shutdown();gateway.server_close();thread.join(3)
            cleanup=json.loads((root/'executor/cleanup.json').read_text())
            self.assertTrue(cleanup['cleanup_confirmed']);self.assertEqual(cleanup['journal_status'],'removed')
            if os.environ.get('HRNS_PI_NATIVE_EVIDENCE'):
                out=Path(os.environ['HRNS_PI_NATIVE_EVIDENCE']);out.mkdir(parents=True,exist_ok=False)
                shutil.copyfile(root/'assembly/candidate.sb',out/'pi.sb')
                for name in ['node.stdout','node.stderr','executor.json','commands.json','cli-requests.json','cli-result.json','probes.json','probe-source.mjs']:
                    shutil.copyfile(root/name,out/name)
                shutil.copytree(root/'executor',out/'executor')
                shutil.copytree(root/'pi-client/turn-0',out/'cli-turn')
                (out/'source.rs').write_text(source)
                (out/'result.json').write_text(json.dumps(dict(real_model_requests=0,tool_api='installed Pi createBashTool/BashOperations',commands=4,scripted_model_requests=3,pi_cli_extension_loaded=True,mtime_preserved_across_cli_build=True,host_shell_and_compiler_denied=True,
                    cargo_build=True,next_container_binary_execution=True,parent_env_absent=True,parent_wallet_absent=True,
                    credential_socket_inaccessible=True,unregistered_tcp_inaccessible=True,cleanup_confirmed=True,
                    limits='Selected macOS host fallback/credential probes and actual Pi CLI routing; not an exhaustive sandbox certification or comparative quality result'),indent=2))
