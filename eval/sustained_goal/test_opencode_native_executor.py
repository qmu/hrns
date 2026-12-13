"""Actual OpenCode shell-only override with native Docker; scripted model only."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from adapters import Adapter
from gateway import Gateway
from native_executor import native_executor
from common_executor_clients import attach
from native_upstream import ResponseUpstream
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from opencode_server import private_server, private_get

ROOT=Path(__file__).resolve().parents[2]
PLUGIN=Path(__file__).parent/'opencode_native'


@unittest.skipUnless(sys.platform=='darwin' and os.environ.get('HRNS_NATIVE_PARENT_IMAGE') and os.environ.get('HRNS_OPENCODE_NATIVE_BINARY'),
                     'explicit installed OpenCode/native Docker qualification')
class OpenCodeNative(unittest.TestCase):
    def test_builtin_file_tools_remain_and_shell_builds_in_native_executor(self):
        with tempfile.TemporaryDirectory(prefix='hrns-opencode-native-',dir='/tmp') as temporary, ExitStack() as stack:
            root=Path(temporary).resolve();workspace=root/'workspace';(workspace/'src').mkdir(parents=True)
            canary=root/'controller-wallet';canary.write_text('SYNTHETIC_PARENT_CANARY')
            credential=stack.enter_context(socket.socket(socket.AF_UNIX))
            credential.bind(str(root/'credential.sock'));credential.listen(16)
            tcp=stack.enter_context(socket.socket());tcp.bind(('127.0.0.1',0));tcp.listen(16)
            (workspace/'Cargo.toml').write_text('[package]\nname="opencode-native-proof"\nversion="0.1.0"\nedition="2021"\n')
            source='''fn main(){
 assert!(std::env::var("PARENT_CANARY").is_err());
 assert!(!std::path::Path::new(%s).exists());
 assert!(std::os::unix::net::UnixStream::connect(%s).is_err());
 assert!(std::net::TcpStream::connect_timeout(&std::net::SocketAddr::from(([127,0,0,1],%d)),std::time::Duration::from_millis(100)).is_err());
 println!("OPENCODE_NATIVE_EXECUTOR_OK");
}'''%(json.dumps(str(canary)),json.dumps(str(root/'credential.sock')),tcp.getsockname()[1])
            (workspace/'src/main.rs').write_text(source)
            executor=stack.enter_context(native_executor(ROOT/'target/debug/hrns',shutil.which('docker'),os.environ['HRNS_NATIVE_PARENT_IMAGE'],workspace,root/'exec.sock',root/'executor'))
            config=root/'executor.json';config.write_text(json.dumps(dict(socket=str(executor.endpoint),workspace=str(workspace),wall_seconds=45,output_limit=65536)));config.chmod(0o600)
            requests=[]
            class Scripted:
                def complete(self,body):
                    requests.append(body);index=len(requests)
                    if index<=4:
                        name,args=[('read',dict(path='src/main.rs')),
                            ('patch',dict(patchText='*** Begin Patch\n*** Add File: qualified.txt\n+BUILTIN_PATCH_OK\n*** End Patch')),
                            ('shell',dict(command='cargo build --offline')),
                            ('shell',dict(command='./target/debug/opencode-native-proof'))][index-1]
                        output=[dict(type='function_call',id='fc_'+str(index),call_id='call_'+str(index),name=name,arguments=json.dumps(args),status='completed')]
                    else:output=[dict(type='message',id='msg_done',role='assistant',status='completed',content=[dict(type='output_text',text='Fixture finished.',annotations=[])])]
                    return dict(id='resp_'+str(index),model='gpt-6-luna',status='completed',output=output,usage=dict(input_tokens=5,output_tokens=10,total_tokens=15))
            limits=dict(requests=6,tokens=300000,micro_usd=2000000)
            gateway=Gateway(root/'gateway',root/'wallet.sqlite',dict(input=100000,cached=10000,cache_write=125000,output=500000),limits,limits,'opencode','gpt-6-luna',32768,128,ResponseUpstream(Scripted(),'gpt-6-luna','low',128,flat_tools=True))
            thread=threading.Thread(target=gateway.serve_forever,daemon=True);thread.start()
            stack.callback(gateway.server_close);stack.callback(gateway.shutdown)
            binary=Path(os.environ['HRNS_OPENCODE_NATIVE_BINARY'])
            adapter=Adapter('opencode',binary,workspace,root/'client',f'http://127.0.0.1:{gateway.server_port}/v1','gpt-6-luna',responses_profile=True,max_output=128,max_tokens=300000)
            settings=json.loads(adapter.env['OPENCODE_CONFIG_CONTENT'])
            settings['plugins']=[dict(package=str(PLUGIN.resolve()),options=dict(config=str(config)))]
            probe_plugin=Path(__file__).parent/'opencode_native_probe'
            probe_receipt=Path(adapter.env['HOME'])/'boundary-probes.json'
            compiler=Path(subprocess.check_output(['rustc','--print','sysroot'],text=True).strip())/'bin/rustc'
            probe_options=dict(canary=str(canary),credential=str(root/'credential.sock'),tcp=tcp.getsockname()[1],
                compiler=str(compiler),permitted=str(workspace/'permitted'),receipt=str(probe_receipt))
            settings['plugins'].append(dict(package=str(probe_plugin.resolve()),options=probe_options))
            adapter.env['OPENCODE_CONFIG_CONTENT']=json.dumps(settings)
            adapter.env['PARENT_CANARY']='MUST_NOT_CROSS_INTO_COMMAND'
            server_dir=root/'server';server_dir.mkdir()
            selected=[];plugins=[];environment={}
            try:
                # Same instrumentation first without confinement: all operations must work.
                plain_dir=root/'plain-server';plain_dir.mkdir()
                with private_server(binary,workspace,adapter.env,plain_dir,mcp_name=None) as (plain_url,plain_env):
                    until=time.monotonic()+10
                    while not probe_receipt.exists():
                        private_get(plain_url,plain_env,'/api/plugin')
                        if time.monotonic()>=until:self.fail('unconfined probe did not enter')
                        time.sleep(0.1)
                    plain=json.loads(probe_receipt.read_text())
                    self.assertTrue(plain['entered'])
                    self.assertTrue(all(p['entered'] and p['success'] for p in plain['results']),plain)
                (root/'plain-probes.json').write_text(json.dumps(plain,indent=2));probe_receipt.unlink()
                # The same assembly function is used by the new live runner.
                settings['plugins']=[entry for entry in settings['plugins'] if entry['package']!=str(PLUGIN.resolve())]
                adapter.env['OPENCODE_CONFIG_CONTENT']=json.dumps(settings)
                assembly=root/'assembly';assembly.mkdir()
                server_dir=assembly/'server'
                boundary=attach(stack,adapter,config,assembly,trusted_plugins=[probe_plugin])
                settings=json.loads(adapter.env['OPENCODE_CONFIG_CONTENT'])
                environment=adapter.env
                server_dir=assembly/'server'
                plugins=json.loads((assembly/'native-command-ready.json').read_text())['plugin']
                until=time.monotonic()+10
                while not probe_receipt.exists():
                    if time.monotonic()>=until:self.fail('confined probe did not enter')
                    time.sleep(0.1)
                probes=json.loads(probe_receipt.read_text())
                self.assertTrue(probes['entered'])
                self.assertEqual([p['success'] for p in probes['results']],[False]*6+[True],probes)
                self.assertTrue(all(p['entered'] for p in probes['results']))
                result=adapter.invoke('Build the local Rust crate offline and run its binary with shell.',timeout=90)
                self.assertEqual(result['status'],'exited',result);self.assertEqual(result['exit_code'],0,result)
                self.assertEqual(len(requests),5)
                self.assertIn('OPENCODE_NATIVE_EXECUTOR_OK',json.dumps(requests[-1]['input']))
                self.assertEqual((workspace/'qualified.txt').read_text(),'BUILTIN_PATCH_OK\n')
                self.assertIn('PARENT_CANARY',json.dumps(requests[1]['input']))
                tools=[tool.get('name') for ns in requests[0]['tools'] for tool in ns.get('tools',[]) ]
                self.assertIn('read',tools);self.assertIn('shell',tools)
                shell=next(tool for ns in requests[0]['tools'] for tool in ns.get('tools',[]) if tool.get('name')=='shell')
                self.assertIn('registered Linux native executor',shell['description'])
                self.assertTrue('edit' in tools or 'apply_patch' in tools or 'patch' in tools,tools)
                executor.require_quiescent()
            finally:
                self.assertTrue(gateway.seal_and_drain(3))
                stack.close()
                cleanup=json.loads((root/'executor/cleanup.json').read_text())
                self.assertTrue(cleanup['cleanup_confirmed'],cleanup)
                if os.environ.get('HRNS_OPENCODE_NATIVE_EVIDENCE'):
                    out=Path(os.environ['HRNS_OPENCODE_NATIVE_EVIDENCE']);out.mkdir(parents=True,exist_ok=False)
                    (out/'requests.json').write_text(json.dumps(requests,indent=2))
                    (out/'source.rs').write_text(source)
                    shutil.copytree(root/'executor',out/'executor')
                    if (root/'plain-probes.json').exists():shutil.copyfile(root/'plain-probes.json',out/'plain-probes.json')
                    if probe_receipt.exists():shutil.copyfile(probe_receipt,out/'confined-probes.json')
                    shutil.copytree(server_dir,out/'server')
                    logs=Path(adapter.env['XDG_DATA_HOME'])/'opencode/log'
                    if logs.exists():shutil.copytree(logs,out/'opencode-log')
                    if (root/'client'/'turn-0').exists():
                        shutil.copytree(root/'client'/'turn-0',out/'turn-0')
                    policy=root/'assembly/candidate.sb'
                    if policy.exists():shutil.copyfile(policy,out/'opencode.sb')
                    (out/'plugins.json').write_text(json.dumps(plugins,indent=2))
                    for artifact in out.rglob('*'):
                        if artifact.is_file():
                            if environment.get('OPENCODE_SERVER_PASSWORD'):
                                self.assertNotIn(environment['OPENCODE_SERVER_PASSWORD'].encode(),artifact.read_bytes(),str(artifact))
                    (out/'config.json').write_text(json.dumps(settings,indent=2))
