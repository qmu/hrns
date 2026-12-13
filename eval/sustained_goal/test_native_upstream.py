import copy
import json
import os
import subprocess
import time
from pathlib import Path
import socket
import struct
import tempfile
import threading
import unittest

from native_upstream import NativeSocket, NativeError, canonical_request, client_response


class WireMapping(unittest.TestCase):
    def test_explicit_effort_allowance_preserves_choice_without_widening_defaults(self):
        body=dict(model='fixture',input=[],reasoning={'effort':'high'},max_output_tokens=64)
        before=copy.deepcopy(body)
        with self.assertRaises(ValueError):canonical_request(body,'fixture','low',4096,'auto')
        selected=canonical_request(body,'fixture','low',4096,'auto',['high'])
        self.assertEqual(selected['reasoning'],{'effort':'high','summary':'auto'})
        self.assertEqual(selected['max_output_tokens'],64);self.assertEqual(body,before)
        body['reasoning']={'effort':'low'}
        self.assertEqual(canonical_request(body,'fixture','low',4096,'auto',['high'])['reasoning']['effort'],'low')
        for invalid in [{'effort':'medium'},{'effort':'high','summary':'detailed'},{'effort':'high','other':True}]:
            body['reasoning']=invalid
            with self.assertRaises(ValueError):canonical_request(body,'fixture','low',4096,'auto',['high'])
        for allowance in ['high',None,[''],['bad effort'],['high']*9]:
            with self.assertRaises(ValueError):canonical_request(before,'fixture','low',4096,'auto',allowance)

    def test_cache_boundary_is_preserved_without_history_or_authority_changes(self):
        body=dict(model='fixture',prompt_cache_options={'mode':'implicit'},input=[
            dict(type='function_call_output',call_id='c',output=[dict(type='input_text',text='exact result',prompt_cache_breakpoint={'mode':'explicit'})]),
            dict(role='user',content='transient note')])
        before=copy.deepcopy(body);result=canonical_request(body,'fixture','low',2048)
        self.assertEqual(result['input'],before['input']);self.assertEqual(result['prompt_cache_options'],before['prompt_cache_options'])
        self.assertEqual(body,before)

    def test_cache_ttl_prewarm_multiple_and_misplaced_markers_are_rejected(self):
        base=dict(model='fixture',prompt_cache_options={'mode':'implicit'},input=[dict(role='user',content=[
            dict(type='input_text',text='exact',prompt_cache_breakpoint={'mode':'explicit'})])])
        changes=[lambda b:b['prompt_cache_options'].update(ttl='12h'),lambda b:b['prompt_cache_options'].update(prewarm=True),
            lambda b:b['input'][0]['content'][0]['prompt_cache_breakpoint'].update(ttl='12h'),
            lambda b:b['input'].append(copy.deepcopy(b['input'][0])),lambda b:b.pop('prompt_cache_options'),
            lambda b:b['input'][0].update(role='assistant')]
        for change in changes:
            body=copy.deepcopy(base);change(body)
            with self.subTest(change=change),self.assertRaises(ValueError):canonical_request(body,'fixture','low',2048)

    def test_order_arguments_results_and_encrypted_reasoning_roundtrip(self):
        history = [dict(role='user',content='Do the original task.'),
                   dict(type='reasoning',id='r',encrypted_content='OPAQUE_KEEP_EXACT',summary=[]),
                   dict(type='function_call',call_id='c',name='read',arguments='{"path":"a b.rs"}'),
                   dict(type='function_call_output',call_id='c',output='code\nline2'),
                   dict(role='user',content='A later requirement.')]
        body = dict(model='fixture',instructions='System rule.',input=history,
                    tools=[dict(type='function',name='read',parameters={'type':'object'})])
        original = copy.deepcopy(body)
        canonical = canonical_request(body,'fixture','low',2048)
        self.assertEqual(body,original)
        self.assertEqual(canonical['input'][0],dict(role='developer',content='System rule.'))
        for index,item in enumerate(history,1):
            expected = dict(item,namespace='hrns') if item.get('type') == 'function_call' else item
            self.assertEqual(canonical['input'][index],expected)
        response = dict(status='completed',model='fixture',output=copy.deepcopy(history[1:3]),usage={'input_tokens':20,'output_tokens':5})
        flat = client_response(response,True)
        self.assertNotIn('namespace',flat['output'][1])
        self.assertEqual(flat['output'][0],history[1])
        again = canonical_request(dict(model='fixture',input=flat['output']),'fixture','low',2048)
        self.assertEqual(again['input'],canonical['input'][2:4])
        self.assertEqual(flat['usage'],response['usage'])

    def test_reasoning_summary_is_preserved_only_when_common_policy_registers_it(self):
        body=dict(model='fixture',input=[],reasoning={'effort':'low','summary':'auto'})
        with self.assertRaises(ValueError):
            canonical_request(body,'fixture','low',2048)
        result=canonical_request(body,'fixture','low',2048,reasoning_summary='auto')
        self.assertEqual(result['reasoning'],body['reasoning'])
        plain=canonical_request(dict(model='fixture',input=[]),'fixture','low',2048,reasoning_summary='auto')
        self.assertEqual(plain['reasoning'],body['reasoning'])

    def test_policy_conflicts_and_hosted_tools_are_not_silently_dropped(self):
        for extra in [dict(previous_response_id='hidden'),dict(model='other'),dict(reasoning={'effort':'high'}),
                      dict(tools=[dict(type='web_search')]),dict(max_output_tokens=2049),dict(tool_choice='required')]:
            body = dict(model='fixture',input=[])
            body.update(extra)
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                canonical_request(body,'fixture','low',2048)

    def test_saved_requests_keep_history_or_reject_explicit_metadata_policy_conflict(self):
        path = Path(__file__).resolve().parents[1]/'evidence/sustained-goal-adapters-20261111/native-requests.json'
        requests = json.loads(path.read_text())['opencode']['requests']
        converted, rejected = 0, 0
        for row in requests:
            body = row['body']
            if body.get('reasoning') not in [None, {'effort':'low'}]:
                with self.assertRaisesRegex(ValueError,'reasoning'):
                    canonical_request(body,'gpt-6-luna','low',2048)
                rejected += 1
            else:
                result = canonical_request(body,'gpt-6-luna','low',2048)
                self.assertEqual(result['input'][-len(body['input']):],body['input'])
                converted += 1
        self.assertEqual((converted,rejected),(2,1))

    def test_unix_native_transport_submits_once_and_preserves_response(self):
        with tempfile.TemporaryDirectory(prefix='hrns-upstream-',dir='/tmp') as directory:
            path = Path(directory)/'s'; listener = socket.socket(socket.AF_UNIX); listener.bind(str(path)); listener.listen()
            seen = []
            expected = dict(status='completed',output=[],usage=dict(input_tokens=1,output_tokens=2))
            def serve():
                with listener.accept()[0] as client:
                    def exact(size):
                        data=b''
                        while len(data)<size:
                            part=client.recv(size-len(data))
                            if not part: raise RuntimeError('test client disconnected')
                            data+=part
                        return data
                    size=struct.unpack('>I',exact(4))[0];seen.append(json.loads(exact(size)))
                    raw=json.dumps(expected).encode();client.sendall(struct.pack('>I',len(raw))+raw)
            thread=threading.Thread(target=serve);thread.start()
            try:
                self.assertEqual(NativeSocket(path).complete({'model':'fixture'}),expected)
                self.assertEqual(seen,[{'model':'fixture'}])
            finally:
                listener.close();thread.join(timeout=3)

    def test_unix_native_transport_preserves_redacted_transient_error(self):
        with tempfile.TemporaryDirectory(prefix='hrns-upstream-',dir='/tmp') as directory:
            path = Path(directory)/'s'; listener = socket.socket(socket.AF_UNIX); listener.bind(str(path)); listener.listen()
            seen = []
            expected = dict(error=dict(kind='transient',message='SYNTHETIC_SECRET',retryable=True))
            def serve():
                with listener.accept()[0] as client:
                    def exact(size):
                        data=b''
                        while len(data)<size:
                            part=client.recv(size-len(data))
                            if not part: raise RuntimeError('test client disconnected')
                            data+=part
                        return data
                    size=struct.unpack('>I',exact(4))[0];seen.append(json.loads(exact(size)))
                    raw=json.dumps(expected).encode();client.sendall(struct.pack('>I',len(raw))+raw)
            thread=threading.Thread(target=serve);thread.start()
            try:
                with self.assertRaises(NativeError) as caught:NativeSocket(path).complete({'model':'fixture'})
                self.assertEqual(caught.exception.kind,'transient')
                self.assertNotIn('SYNTHETIC_SECRET',str(caught.exception))
                self.assertEqual(seen,[{'model':'fixture'}])
            finally:
                listener.close();thread.join(timeout=3)


@unittest.skipUnless(os.environ.get('HRNS_SUSTAINED_NATIVE') == '1','explicit credential-free native validation')
class NativePolicyValidation(unittest.TestCase):
    def test_canonical_function_history_passes_policy_then_stops_at_missing_auth(self):
        with tempfile.TemporaryDirectory(prefix='hrns-native-wire-',dir='/tmp') as directory:
            root=Path(directory);auth=root/'auth';auth.mkdir()
            binary=Path(__file__).resolve().parents[2]/'target/release/hrns'
            with (root/'log').open('wb') as log:
                process=subprocess.Popen([str(binary),'control','serve','--auth-dir',str(auth),'--run-dir',str(root/'broker'),
                    '--model','fixture','--effort','low','--reasoning-summary','auto','--verbosity','low','--max-requests','1','--max-tokens','4096','--timeout','2'],
                    env={'PATH':'/usr/bin:/bin','HOME':str(root)},stdin=subprocess.DEVNULL,stdout=log,stderr=log)
                try:
                    endpoint=root/'broker/inference.sock';deadline=time.monotonic()+5
                    while not endpoint.exists():
                        if process.poll() is not None or time.monotonic()>deadline:
                            self.fail('credential-free broker did not start')
                        time.sleep(.02)
                    body=canonical_request(dict(model='fixture',instructions='Rule.',input=[dict(role='user',content='inspect')],
                        tools=[dict(type='function',name='read',parameters={'type':'object'})]),'fixture','low',2048,reasoning_summary='auto')
                    with self.assertRaises(NativeError) as stopped:
                        NativeSocket(endpoint,timeout=3).complete(body)
                    self.assertEqual(stopped.exception.kind,'auth')
                    from receipt_io import list_receipt_names
                    self.assertEqual(list_receipt_names(root/'broker','request'),[])
                    self.assertEqual(list_receipt_names(root/'broker','completion'),[])
                finally:
                    process.terminate();process.wait(timeout=5)


if __name__ == '__main__':
    unittest.main()
