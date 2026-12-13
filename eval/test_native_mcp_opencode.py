"""Actual pinned OpenCode -> native MCP with a synthetic local provider only."""
import http.server
import http.client
import select
import subprocess
from urllib.parse import urlsplit
import json
import os
from pathlib import Path
import secrets
import tempfile
import threading
import time
import unittest
from native_client_config import MCP_NAMES, environment_for, setup
from opencode_server import private_server
from opencode_turns import Turns


@unittest.skipUnless(os.environ.get('HRNS_OPENCODE_BINARY') and os.environ.get('HRNS_TEST_BINARY'),'explicit native binaries required')
class NativeMcpOpenCodeTests(unittest.TestCase):
    def test_actual_client_initializes_executes_native_write_and_observes_result(self):
        self.run_client()

    @unittest.skipUnless(os.environ.get('HRNS_NATIVE_DOCKER_IMAGE'),'explicit installed Docker image required')
    def test_actual_client_executes_native_docker_and_observes_result(self):
        self.run_client(os.environ['HRNS_NATIVE_DOCKER_IMAGE'])

    def run_client(self,image=None):
        requests=[];capability=secrets.token_hex(32)
        mode=os.environ.get('HRNS_MCP_TEST_EVENTS','native')
        arguments=json.dumps(dict(argv=['/bin/sh','-c',"printf 'native MCP observed\\n' | /bin/busybox tee client-written.txt"],timeout_secs=10)) if image else json.dumps(dict(path='client-written.txt',content='native MCP observed\n'))
        tool_name='hrns_eval_exec' if image else 'hrns_eval_write'
        class Provider(http.server.BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                if self.path!='/v1/responses' or self.headers.get('Authorization')!='Bearer '+capability:
                    self.send_error(403);return
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=1024*1024:self.send_error(400);return
                requests.append(json.loads(self.rfile.read(size)))
                if len(requests)>2:self.send_error(429);return
                index=len(requests)
                item=(dict(id='fc_native_mcp',type='function_call',call_id='call_native_mcp',name=tool_name,
                    arguments=arguments,status='completed') if index==1 else
                    dict(id='msg_native_mcp',type='message',role='assistant',status='completed',content=[dict(type='output_text',text='Native MCP completed.',annotations=[])]))
                response=dict(id='resp_native_mcp_'+str(index),object='response',created_at=int(time.time()),model='gpt-6-luna',status='completed',error=None,output=[item],usage=dict(input_tokens=30,output_tokens=5,total_tokens=35))
                events=[dict(type='response.completed',response=response)]
                if mode=='full':
                    prefix=[dict(type='response.created',response=response|dict(status='in_progress',output=[])),dict(type='response.output_item.added',output_index=0,item=item|dict(status='in_progress',**({'arguments':''} if index==1 else {'content':[]})))]
                    if index==1:
                        prefix+=[dict(type='response.function_call_arguments.delta',item_id=item['id'],output_index=0,delta=item['arguments']),dict(type='response.function_call_arguments.done',item_id=item['id'],output_index=0,arguments=item['arguments'])]
                    else:
                        prefix+=[dict(type='response.content_part.added',item_id=item['id'],output_index=0,content_index=0,part=dict(type='output_text',text='',annotations=[])),dict(type='response.output_text.delta',item_id=item['id'],output_index=0,content_index=0,delta='Native MCP completed.'),dict(type='response.output_text.done',item_id=item['id'],output_index=0,content_index=0,text='Native MCP completed.'),dict(type='response.content_part.done',item_id=item['id'],output_index=0,content_index=0,part=item['content'][0])]
                    events=prefix+[dict(type='response.output_item.done',output_index=0,item=item)]+events
                data=b''.join(b'data: '+json.dumps(event).encode()+b'\n\n' for event in events)
                if mode=='native':
                    data=(Path(__file__).with_name('fixtures')/('native_mcp_delivery_call.sse' if index==1 else 'native_mcp_delivery_message.sse')).read_bytes()
                    if image and index==1:
                        # Retain the pinned client's event envelope; only the prescribed tool call changes.
                        original=json.dumps(dict(path='client-written.txt',content='native MCP observed\n'))
                        def replace(value):
                            if isinstance(value,dict):return {key:replace(item) for key,item in value.items()}
                            if isinstance(value,list):return [replace(item) for item in value]
                            if value=='hrns_eval_write':return tool_name
                            if value==original:return arguments
                            return value
                        data=b''.join(b'data: '+json.dumps(replace(json.loads(line[6:]))).encode()+b'\n\n' for line in data.splitlines() if line.startswith(b'data: '))
                self.send_response(200);self.send_header('Content-Type','text/event-stream');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
        provider=http.server.ThreadingHTTPServer(('127.0.0.1',0),Provider)
        thread=threading.Thread(target=provider.serve_forever,daemon=True);thread.start()
        directory=Path(tempfile.mkdtemp(prefix='hrns-mcp-client-',dir='/tmp')).resolve()
        print('Protected synthetic run:',directory)
        try:
            root=directory/'workspace';root.mkdir(mode=0o700);client=directory/'client';client.mkdir(mode=0o700)
            (root/'README.md').write_text('Synthetic MCP integration task.')
            policy=directory/'tools.json'
            policy.write_text(json.dumps(dict(docker=dict(program=os.environ.get('HRNS_NATIVE_DOCKER_PROGRAM','/usr/local/bin/docker'),images=[image])) if image else dict(executor_socket=str(directory/'not-used.sock'))));policy.chmod(0o600)
            binary=Path(os.environ['HRNS_OPENCODE_BINARY']).resolve();tool=Path(os.environ['HRNS_TEST_BINARY']).resolve()
            environment=environment_for(client,capability)
            command,config=setup(binary,tool,root,directory,environment,f'http://127.0.0.1:{provider.server_port}/v1',policy,'gpt-6-luna',3,native_mcp=True,exec_image=image)
            self.assertEqual(config['mcp']['servers']['hrns_eval']['command'][:2],[str(tool),'mcp'])
            with private_server(binary,root,environment,directory) as (server,environment):
                command[2:2]=['--server',server]
                turns=Turns(command,binary,root,environment,directory,server,time.monotonic()+45,
                            initial_permissions=config['agents']['build']['permissions'])
                result=turns.invoke('Use the common '+('exec' if image else 'write')+' tool to create client-written.txt, then report completion.',0,30)
            report=dict(mode=mode,executor='native-docker' if image else 'unused',requests=len(requests),outcome=result.get('outcome'),artifact=(root/'client-written.txt').read_text() if (root/'client-written.txt').exists() else None)
            (directory/'integration.json').write_text(json.dumps(report,indent=2)+'\n')
            (directory/'provider-requests.json').write_text(json.dumps(requests,indent=2)+'\n')
            for request in requests:
                self.assertTrue({tool.get('name') for tool in request.get('tools',[])} <= MCP_NAMES)
            self.assertEqual(report['artifact'],'native MCP observed\n',report)
            self.assertEqual(report['outcome'],'completed',report)
            self.assertTrue(turns.last['completion_record_verified'])
            self.assertEqual(len(requests),2)
            self.assertTrue(any(item.get('type')=='function_call_output' and item.get('call_id')=='call_native_mcp' and item.get('output') for item in requests[1]['input']))
            self.assertIn('native MCP observed',json.dumps(requests[1]['input']))
            if image:
                record=json.loads((root/'.hrns/native-executor.record').read_text())
                self.assertEqual(record['status'],'removed')
                self.assertIn('--exec-image',config['mcp']['servers']['hrns_eval']['command'])
            auth=directory/'empty-auth';auth.mkdir(mode=0o700)
            run=directory/'native-http'
            gateway=subprocess.Popen([str(tool),'control','gateway','--auth-dir',str(auth),'--run-dir',str(run),
                '--model','gpt-6-luna','--request-profile','opencode-mcp-v2','--max-requests','2','--max-tokens','100000'],
                stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=dict(PATH='',HOME=str(directory)))
            try:
                self.assertTrue(select.select([gateway.stdout],[],[],8)[0])
                self.assertEqual(gateway.stdout.readline(),b'Private native gateway ready\n')
                access=json.loads((run/'http-access.json').read_text());url=urlsplit(access['base_url'])
                statuses=[]
                profile_responses=[]
                for request in requests:
                    connection=http.client.HTTPConnection('127.0.0.1',url.port,timeout=8)
                    connection.request('POST','/v1/responses',body=json.dumps(request),headers={'Authorization':'Bearer '+access['token'],'Content-Type':'application/json'})
                    response=connection.getresponse();data=json.loads(response.read());connection.close()
                    statuses.append(response.status)
                    profile_responses.append(dict(status=response.status,body=data))
                    (directory/'native-profile-responses.json').write_text(json.dumps(profile_responses,indent=2)+'\n')
                    self.assertEqual((response.status,data['error']['kind']),(401,'auth'))
                report['native_profile_statuses']=statuses
                self.assertEqual(json.loads((run/'inference/budget.json').read_text())['requests'],2)
                self.assertEqual(list((run/'inference').glob('request-*.json')),[])
                (directory/'integration.json').write_text(json.dumps(report,indent=2)+'\n')
            finally:
                gateway.terminate();gateway.communicate(timeout=8)
            audit=(directory/'mcp-audit.jsonl').read_text()
            self.assertIn('tools/call',audit)
            self.assertNotIn('client-written.txt',audit)
        finally:
            provider.shutdown();provider.server_close();thread.join(timeout=3)
