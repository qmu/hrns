"""Actual hrns CLI through the common assembly, synthetic inference only."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import unittest
from common_executor_clients import attach
from gateway import Gateway
from native_executor import native_executor
from native_goal import NativeGoalAdapter
from native_upstream import ResponseUpstream
from unix_gateway import UnixGateway

ROOT=Path(__file__).resolve().parents[2]


@unittest.skipUnless(sys.platform=='darwin' and os.environ.get('HRNS_NATIVE_PARENT_IMAGE'),'explicit native image qualification')
class CommonWorker(unittest.TestCase):
    def test_native_goal_cli_builds_and_runs_without_host_compiler_grants(self):
        with tempfile.TemporaryDirectory(prefix='hrns-common-worker-',dir='/tmp') as tmp, ExitStack() as stack:
            root=Path(tmp).resolve();workspace=root/'workspace';(workspace/'src').mkdir(parents=True)
            (workspace/'Cargo.toml').write_text('[package]\nname="common-proof"\nversion="0.1.0"\nedition="2021"\n')
            (workspace/'src/main.rs').write_text('fn main(){println!("COMMON_WORKER_NATIVE_OK");}\n')
            calls=[]
            class Scripted:
                def complete(self,body):
                    calls.append(body);i=len(calls)
                    name,args=[('exec',dict(argv=['cargo','build','--offline'])),
                        ('exec',dict(argv=['./target/debug/common-proof'])),
                        ('plan',dict(finish='Synthetic assembly check complete.'))][i-1]
                    return dict(id='resp_'+str(i),model='gpt-6-luna',status='completed',
                        output=[dict(type='function_call',id='fc_'+str(i),call_id='call_'+str(i),name=name,namespace='hrns',arguments=json.dumps(args),status='completed')],
                        usage=dict(input_tokens=5,output_tokens=10,total_tokens=15))
            limits=dict(requests=6,tokens=300000,micro_usd=2000000)
            gateway=Gateway(root/'gateway',root/'wallet.sqlite',dict(input=100000,cached=10000,cache_write=125000,output=500000),limits,limits,'hrns','gpt-6-luna',32768,128,ResponseUpstream(Scripted(),'gpt-6-luna','low',128,flat_tools=False))
            front=UnixGateway(root/'budget.sock',gateway)
            for server in [gateway,front]:
                t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
                stack.callback(server.server_close);stack.callback(server.shutdown)
            executor=stack.enter_context(native_executor(ROOT/'target/debug/hrns',shutil.which('docker'),os.environ['HRNS_NATIVE_PARENT_IMAGE'],workspace,root/'exec.sock',root/'executor',record_limit=8))
            config=root/'command.json';config.write_text(json.dumps(dict(socket=str(executor.endpoint),workspace=str(workspace),wall_seconds=45,output_limit=65536)));config.chmod(0o600)
            adapter=NativeGoalAdapter('hrns',ROOT/'target/debug/hrns',workspace,root/'client',f'http://127.0.0.1:{gateway.server_port}/v1','gpt-6-luna',responses_profile=True,native_socket=front.path,executor_socket=executor.endpoint,max_output=128,max_tokens=300000,goal_plugin=ROOT/'examples/goal.lua')
            assembly=root/'assembly';assembly.mkdir();boundary=attach(stack,adapter,config,assembly)
            try:
                result=adapter.invoke('Build the Rust crate offline, run its binary, and finish.',timeout=90)
                self.assertEqual(result['status'],'exited',result);self.assertEqual(result['exit_code'],0,result)
                self.assertEqual(len(calls),3)
                self.assertIn('COMMON_WORKER_NATIVE_OK',json.dumps(calls[-1]['input']))
                executor.require_quiescent()
                from log_review import evidence
                records=evidence(executor.command_records)
                self.assertEqual(len(records),2)
                self.assertEqual([r['receipt']['result']['exit_code'] for r in records],[0,0])
                self.assertEqual(records[0]['receipt']['request']['argv'],['cargo','build','--offline'])
                self.assertEqual(records[1]['receipt']['request']['argv'],['./target/debug/common-proof'])
            finally:
                self.assertTrue(gateway.seal_and_drain(3));stack.close()
                if os.environ.get('HRNS_COMMON_WORKER_EVIDENCE'):
                    out=Path(os.environ['HRNS_COMMON_WORKER_EVIDENCE']);out.mkdir(parents=True,exist_ok=False)
                    (out/'requests.json').write_text(json.dumps(calls,indent=2))
                    shutil.copyfile(boundary.path,out/'candidate.sb')
                    shutil.copytree(root/'client/turn-0',out/'turn-0')
                    shutil.copytree(root/'executor',out/'executor')
