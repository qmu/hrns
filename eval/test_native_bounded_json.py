"""Small shared Lua graphs must not expand into unbounded native JSON trees."""
import unittest
import test_native_dynamic_deployment as dynamic
import test_native_runtime_deployment as base

class NativeBoundedJsonTests(unittest.TestCase):
    setUp=dynamic.NativeDynamicDeploymentTests.setUp
    save_registry=dynamic.NativeDynamicDeploymentTests.save_registry
    write_policy=dynamic.NativeDynamicDeploymentTests.write_policy
    invoke=dynamic.NativeDynamicDeploymentTests.invoke
    state=dynamic.NativeDynamicDeploymentTests.state
    runtime=dynamic.NativeDynamicDeploymentTests.runtime
    run_loop=dynamic.NativeDynamicDeploymentTests.run_loop
    use_v2=True

    def prepare_materials(self):
        graph="local a=string.rep('x',4096);for i=1,24 do a={a,a} end;"
        variants={
            'test_command_vector_refuses_before_string_duplication':"local a={};local s=string.rep('x',65536);for i=1,100000 do a[i]=s end;local ok,e=pcall(host.exec,a,1);assert(not ok and tostring(e):find('Lua string vector',1,true));host.write('bounded-vector.txt','rejected')",
            'test_decode_depth_refuses_and_request_remains_usable':"local text=string.rep('[',65)..'null'..string.rep(']',65);local ok,e=pcall(hrns.decode,text);assert(not ok and tostring(e):find('JSON decode depth bound exceeded',1,true));host.write('decode-depth.txt','rejected')",
            'test_decode_nodes_refuse_and_request_remains_usable':"local text='['..string.rep('false,',40000)..'false]';local ok,e=pcall(hrns.decode,text);assert(not ok and tostring(e):find('JSON decode node bound exceeded',1,true));host.write('decode-nodes.txt','rejected')",
            'test_decode_bytes_refuse_and_request_remains_usable':"local text=string.rep(' ',2*1024*1024)..'[]';local ok,e=pcall(hrns.decode,text);assert(not ok and tostring(e):find('JSON decode byte bound exceeded',1,true));host.write('decode-bytes.txt','rejected')",
            'test_decode_valid_unicode_and_runtime_duplicate_keys':r"""local v=hrns.decode([=[{"text":"\u65e5\u672c[]{}","same":1,"same":2,"a":[null,true,false]}]=]);assert(v.text=='日本[]{}' and v.same==2 and #v.a==3);host.write('decode-valid.txt',hrns.encode(v))""",
            'test_wire_response_nodes_refuse_before_native_tree':"",
            'test_wire_normal_response_remains_usable':"",
            'test_shared_registry_parameters_refuse_without_expansion':graph+"hrns.tools.read.parameters.properties={bomb=a};r.tools=hrns.array({})",
            'test_shared_model_request_refuses_without_expansion':graph+"r.messages[2].content=a",
            'test_shared_json_encode_refuses_and_ordinary_request_still_runs':graph+"local ok,e=pcall(hrns.encode,a);assert(not ok and tostring(e):find('Lua JSON byte bound exceeded',1,true));host.write('bounded-encode.txt','rejected')",
        }
        self.extra_source=dynamic.NativeDynamicDeploymentTests.extra_source+";hrns.on('before_request',function(r) "+variants[self._testMethodName]+" end)"
        base.NativeRuntimeDeploymentTests.prepare_materials(self)

    def refused(self):
        result=self.run_loop([dict(role='assistant',content='must not consume')])
        self.assertNotEqual(result.returncode,0,result.stdout)
        self.assertIn(b'Lua JSON byte bound exceeded',result.stderr)
        self.assertNotIn(b'must not consume',result.stdout)

    def test_shared_registry_parameters_refuse_without_expansion(self):self.refused()
    def test_shared_model_request_refuses_without_expansion(self):self.refused()
    def test_shared_json_encode_refuses_and_ordinary_request_still_runs(self):
        result=self.run_loop([dict(role='assistant',content='Returned.')])
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual((self.workspace/'bounded-encode.txt').read_text(),'rejected')
        self.assertIn(b'Returned.',result.stdout)

    def test_command_vector_refuses_before_string_duplication(self):
        result=self.run_loop([dict(role='assistant',content='Returned.')])
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual((self.workspace/'bounded-vector.txt').read_text(),'rejected')
        self.assertIn(b'Returned.',result.stdout)

    def decoded(self,name):
        result=self.run_loop([dict(role='assistant',content='Returned.')])
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn(b'Returned.',result.stdout)
        return (self.workspace/name).read_text()

    def test_decode_depth_refuses_and_request_remains_usable(self):self.assertEqual(self.decoded('decode-depth.txt'),'rejected')
    def test_decode_nodes_refuse_and_request_remains_usable(self):self.assertEqual(self.decoded('decode-nodes.txt'),'rejected')
    def test_decode_bytes_refuse_and_request_remains_usable(self):self.assertEqual(self.decoded('decode-bytes.txt'),'rejected')
    def test_decode_valid_unicode_and_runtime_duplicate_keys(self):
        import json
        self.assertEqual(json.loads(self.decoded('decode-valid.txt')),dict(text='日本[]{}',same=2,a=[None,True,False]))

    def wire_response(self,body):
        import http.server,json,subprocess,threading
        seen=[]
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                self.rfile.read(int(self.headers.get('Content-Length','0')));seen.append(self.path)
                self.send_response(200);self.send_header('Content-Type','application/json')
                self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
        server=http.server.HTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        config=self.base/'wire-config.json';config.write_text(json.dumps(dict(deployment_client=dict(root=str(self.root_client),config=str(self.config)))))
        command=[str(self.executable),'--root',str(self.workspace),'--preset','minimum','--config',str(config),
            '--model','synthetic-wire-model','--base-url','http://127.0.0.1:'+str(server.server_port)+'/v1','--json','-p','Return once.']
        for path in self.selected:command+=['--plugin',str(path)]
        try:result=subprocess.run(command,capture_output=True,timeout=12,env={'PATH':'','HOME':str(self.base)})
        finally:server.shutdown();server.server_close();thread.join(timeout=2)
        self.assertFalse(thread.is_alive());self.assertEqual(seen,['/v1/chat/completions'])
        self.assertEqual(self.state()['counter'],0);self.assertFalse(self.calls.exists())
        return result

    def test_wire_response_nodes_refuse_before_native_tree(self):
        result=self.wire_response(b'['+b'false,'*40000+b'false]')
        self.assertNotEqual(result.returncode,0,result.stdout)
        self.assertIn(b'JSON decode node bound exceeded',result.stderr)

    def test_wire_normal_response_remains_usable(self):
        import json
        body=json.dumps(dict(choices=[dict(message=dict(role='assistant',content='Wire returned.'))],
            usage=dict(prompt_tokens=1,completion_tokens=1,total_tokens=2))).encode()
        result=self.wire_response(body)
        self.assertEqual(result.returncode,0,result.stderr);self.assertIn(b'Wire returned.',result.stdout)
