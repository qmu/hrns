"""Actual native stdio MCP: bounded tools, no model/controller process or auth."""
import json
import os
from pathlib import Path
import select
import subprocess
import socket
import threading
import tempfile
import unittest

BIN=Path(os.environ.get('HRNS_MCP_BIN',Path(__file__).resolve().parents[1]/'target/debug/hrns'))


class NativeMcpTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='hrns-mcp-',dir='/tmp')
        self.base=Path(self.temp.name);self.root=self.base/'workspace';self.root.mkdir()
        self.env=dict(PATH='',HOME=str(self.base),HRNS_API_KEY='CANARY-mcp-no-model',TMPDIR=str(self.base))
        self.processes=[];self.addCleanup(self.close)

    def close(self):
        for process in self.processes:
            if process.poll() is None:process.terminate()
            process.communicate(timeout=8)
        self.temp.cleanup()

    def test_exec_timeout_description_tracks_parent_bound_without_relaxing_validation(self):
        for limit in [1,7,20]:
            with self.subTest(limit=limit):
                config=self.base/f'timeout-{limit}.json'
                config.write_text(json.dumps(dict(executor_socket=str(self.base/'never-executed.sock'),command_timeout_secs=limit)))
                process=self.start('--config',str(config),'--allow-exec');self.initialize(process)
                tools=self.send(process,dict(jsonrpc='2.0',id=2,method='tools/list'))['result']['tools']
                parameter=next(t for t in tools if t['name']=='exec')['inputSchema']['properties']['timeout_secs']
                self.assertEqual(parameter['minimum'],1);self.assertEqual(parameter['maximum'],limit)
                result=self.send(process,dict(jsonrpc='2.0',id=3,method='tools/call',params=dict(name='exec',arguments=dict(command='must-not-run',timeout_secs=limit+1))))
                self.assertTrue(result['result']['isError'])
                self.assertIn('above maximum',json.dumps(result['result']))

    def start(self,*extra):
        process=subprocess.Popen([str(BIN),'mcp','--root',str(self.root),*extra],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=self.env,bufsize=0)
        self.processes.append(process);return process

    def receive(self,process):
        self.assertTrue(select.select([process.stdout],[],[],8)[0],'MCP response timed out')
        line=process.stdout.readline()
        self.assertTrue(line,'MCP closed output')
        return json.loads(line)

    def send(self,process,request):
        process.stdin.write(json.dumps(request).encode()+b'\n');process.stdin.flush()
        return self.receive(process) if 'id' in request else None

    def initialize(self,process):
        result=self.send(process,dict(jsonrpc='2.0',id=1,method='initialize',params=dict(protocolVersion='2025-06-18')))
        self.assertEqual(result['result']['protocolVersion'],'2025-06-18')
        self.send(process,dict(jsonrpc='2.0',method='notifications/initialized'))

    def test_read_write_duplicate_and_notification_effects_without_auth(self):
        audit=self.base/'audit.jsonl';process=self.start('--audit-log',str(audit));self.initialize(process)
        tools=self.send(process,dict(jsonrpc='2.0',id=2,method='tools/list'))['result']['tools']
        names={tool['name'] for tool in tools}
        self.assertTrue({'read','write','edit','search','list'}<=names)
        self.assertFalse({'exec','delegate','run_pipeline','finish'}&names)
        call=dict(jsonrpc='2.0',id=3,method='tools/call',params=dict(name='write',arguments=dict(path='written.txt',content='observed CANARY-mcp-payload')))
        self.assertFalse(self.send(process,call)['result']['isError'])
        call['params']['arguments']['content']='must not repeat'
        self.assertEqual(self.send(process,call)['error']['code'],-32600)
        del call['id'];call['params']['arguments']['path']='notification.txt';self.send(process,call)
        result=self.send(process,dict(jsonrpc='2.0',id=4,method='tools/call',params=dict(name='read',arguments=dict(path='written.txt'))))
        self.assertIn('observed CANARY-mcp-payload',result['result']['content'][0]['text'])
        self.assertFalse((self.root/'notification.txt').exists())
        self.assertEqual((self.root/'written.txt').read_text(),'observed CANARY-mcp-payload')
        process.terminate();out,err=process.communicate(timeout=8)
        self.assertEqual(process.returncode,0,(out,err))
        self.assertNotIn('CANARY',audit.read_text())
        self.assertEqual(audit.stat().st_mode&0o777,0o600)
        self.assertFalse((self.base/'.local').exists())
        self.assertEqual(list(self.base.glob('hrns-terminal-*')),[])

    def test_declared_local_absolute_file_aliases_keep_confinement_and_readonly_authority(self):
        self.root=self.root.resolve()  # The MCP server canonicalizes its local root.
        (self.root/'src').mkdir();(self.root/'src/file.txt').write_text('first')
        outside=self.base/'outside.txt';outside.write_text('outside-canary')
        (self.root/'escape').symlink_to(outside)
        os.link(outside,self.root/'hardlink')
        (self.root/'dirlink').symlink_to(self.base,target_is_directory=True)
        (self.root/'.hrns').mkdir(mode=0o700);(self.root/'.hrns/private').write_text('private-canary')
        process=self.start();self.initialize(process)
        counter=1
        def call(name,path,**extra):
            nonlocal counter
            counter+=1
            return self.send(process,dict(jsonrpc='2.0',id=counter,method='tools/call',params=dict(name=name,arguments=dict(path=str(path),**extra))))
        path=self.root/'src/file.txt'
        result=call('read',path)
        self.assertFalse(result['result']['isError']);self.assertIn('first',json.dumps(result))
        self.assertFalse(call('write',path,content='second')['result']['isError'])
        self.assertFalse(call('edit',path,edits=[dict(old='second',new='third')])['result']['isError'])
        self.assertEqual(path.read_text(),'third')
        for name in ['read','write','edit']:
            for denied in [outside,str(self.root)+'2/file',str(self.root)+'/src/../file',self.root/'.hrns/private',self.root/'escape',self.root/'hardlink',self.root/'dirlink/outside.txt']:
                extra=dict(content='must-not-write') if name=='write' else dict(edits=[dict(old='outside-canary',new='must-not-edit')]) if name=='edit' else {}
                result=call(name,denied,**extra)
                self.assertTrue(result['result']['isError'],(name,denied,result))
                self.assertNotIn('outside-canary',json.dumps(result))
                self.assertNotIn('private-canary',json.dumps(result))
        self.assertEqual(outside.read_text(),'outside-canary')
        self.assertEqual((self.root/'.hrns/private').read_text(),'private-canary')
        process.terminate();process.communicate(timeout=8);self.assertEqual(process.returncode,0)
        readonly=self.start('--read-only');self.initialize(readonly)
        result=self.send(readonly,dict(jsonrpc='2.0',id=2,method='tools/call',params=dict(name='read',arguments=dict(path=str(path)))))
        self.assertIn('third',json.dumps(result))
        self.assertEqual(self.send(readonly,dict(jsonrpc='2.0',id=3,method='tools/call',params=dict(name='write',arguments=dict(path=str(path),content='forbidden'))))['error']['code'],-32602)
        self.assertEqual(path.read_text(),'third')

    def test_initialization_readonly_path_and_json_rejections(self):
        process=self.start('--read-only')
        self.assertEqual(self.send(process,dict(jsonrpc='2.0',id=2,method='tools/call',params=dict(name='write',arguments=dict(path='early',content='bad'))))['error']['code'],-32002)
        self.initialize(process)
        names={tool['name'] for tool in self.send(process,dict(jsonrpc='2.0',id=3,method='tools/list'))['result']['tools']}
        self.assertFalse({'write','edit','exec'}&names)
        result=self.send(process,dict(jsonrpc='2.0',id=4,method='tools/call',params=dict(name='read',arguments=dict(path='../outside'))))
        self.assertTrue(result['result']['isError'])
        process.stdin.write(b'{"jsonrpc":"2.0","id":5,"id":6,"method":"ping"}\n');process.stdin.flush()
        self.assertEqual(self.receive(process)['error']['code'],-32700)
        self.assertFalse((self.root/'early').exists())

    def test_initializer_cannot_infer_and_coalesced_frames_do_not_stall(self):
        plugin=self.base/'plugin.lua'
        plugin.write_text("""for _,name in ipairs({'complete','decide'}) do
local ok,err=pcall(host[name],{})
assert(not ok and tostring(err):find('inference disabled for tool server',1,true))
end""")
        process=self.start('--tool-plugin',str(plugin));self.initialize(process)
        messages=[dict(jsonrpc='2.0',id=i,method='ping',params=dict(padding='x'*5000)) for i in range(10,14)]
        process.stdin.write(b''.join(json.dumps(value).encode()+b'\n' for value in messages));process.stdin.flush()
        self.assertEqual([self.receive(process)['id'] for _ in messages],[10,11,12,13])
        self.assertEqual(list(self.base.glob('hrns-terminal-*')),[])

    def test_rejects_inference_and_unconfined_execution_configuration(self):
        for config in [dict(broker_socket='/tmp/forbidden.sock'),dict(base_url='http://127.0.0.1:1/v1'),dict(secret_broker='/tmp/forbidden-policy.json')]:
            path=self.base/'config.json';path.write_text(json.dumps(config))
            result=subprocess.run([str(BIN),'mcp','--root',str(self.root),'--config',str(path)],capture_output=True,input=b'',timeout=8,env=self.env)
            self.assertNotEqual(result.returncode,0)
        result=subprocess.run([str(BIN),'mcp','--root',str(self.root),'--allow-exec'],capture_output=True,input=b'',timeout=8,env=self.env)
        self.assertNotEqual(result.returncode,0)
        self.assertEqual(list(self.base.glob('hrns-terminal-*')),[])

    def test_command_uses_only_the_explicit_external_executor(self):
        sock=self.base/'exec.sock';listener=socket.socket(socket.AF_UNIX);listener.bind(str(sock));listener.listen(1)
        requests=[]
        def serve():
            try:
                connection,_=listener.accept()
                with connection:
                    def read(size):
                        data=b''
                        while len(data)<size:
                            part=connection.recv(size-len(data))
                            if not part:raise EOFError()
                            data+=part
                        return data
                    size=int.from_bytes(read(4),'big');requests.append(json.loads(read(size)))
                    reply=json.dumps(dict(exit_code=0,stdout='isolated executor observed',stderr='',truncated=False,timed_out=False,cleanup_confirmed=True)).encode()
                    connection.sendall(len(reply).to_bytes(4,'big')+reply)
            finally:listener.close()
        thread=threading.Thread(target=serve,daemon=True);thread.start()
        config=self.base/'executor.json';config.write_text(json.dumps(dict(executor_socket=str(sock))))
        process=self.start('--config',str(config),'--allow-exec');self.initialize(process)
        result=self.send(process,dict(jsonrpc='2.0',id=2,method='tools/call',params=dict(name='exec',arguments=dict(command='command-not-on-host'))))
        thread.join(timeout=5)
        self.assertFalse(thread.is_alive())
        self.assertFalse(result['result']['isError'])
        self.assertIn('isolated executor observed',result['result']['content'][0]['text'])
        self.assertEqual(requests[0]['argv'],['/bin/sh','-c','command-not-on-host'])
        self.assertEqual(set(requests[0]),{'argv','timeout_secs','output_limit'})
        config.write_text(json.dumps(dict(docker=dict(images=[]))))
        result=subprocess.run([str(BIN),'mcp','--root',str(self.root),'--config',str(config),'--allow-exec'],input=b'',capture_output=True,timeout=8,env=self.env)
        self.assertNotEqual(result.returncode,0)

    def test_oversized_and_unterminated_frames_never_execute(self):
        call=json.dumps(dict(jsonrpc='2.0',id=1,method='tools/call',params=dict(name='write',arguments=dict(path='must-not-write',content='bad')))).encode()
        for data in [call,b'x'*(1024*1024+1)+b'\n']:
            process=self.start();process.communicate(input=data,timeout=8)
            self.assertFalse((self.root/'must-not-write').exists())

    def test_audit_relative_path_is_private_and_cannot_replace_or_enter_workspace(self):
        command=[str(BIN),'mcp','--root',str(self.root),'--audit-log','audit.jsonl']
        reply=json.dumps(dict(jsonrpc='2.0',id=1,method='ping')).encode()+b'\n'
        result=subprocess.run(command,cwd=self.base,input=reply,capture_output=True,env=self.env,timeout=8)
        self.assertEqual(result.returncode,0,result.stderr)
        audit=self.base/'audit.jsonl';before=audit.read_bytes()
        self.assertEqual(audit.stat().st_mode&0o777,0o600)
        result=subprocess.run(command,cwd=self.base,input=b'',capture_output=True,env=self.env,timeout=8)
        self.assertNotEqual(result.returncode,0)
        self.assertEqual(audit.read_bytes(),before)
        command[-1]=str(self.root/'forbidden-audit')
        result=subprocess.run(command,input=b'',capture_output=True,env=self.env,timeout=8)
        self.assertNotEqual(result.returncode,0)
        self.assertFalse((self.root/'forbidden-audit').exists())

    def test_trusted_server_executable_cannot_live_inside_the_workspace(self):
        result=subprocess.run([str(BIN),'mcp','--root',str(BIN.resolve().parent)],input=b'',capture_output=True,env=self.env,timeout=8)
        self.assertNotEqual(result.returncode,0)
        self.assertIn(b'trusted MCP binary must be outside workspace',result.stderr)
