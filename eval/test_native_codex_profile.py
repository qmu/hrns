"""Pinned Codex request policy on native HTTP; synthetic empty auth, no inference."""
import copy
import json
import test_native_http_gateway as boundary


def codex_cases():
    body=dict(model='fixture',reasoning=dict(effort='low'),store=False,stream=True,
        include=['reasoning.encrypted_content'],instructions='trusted',text=dict(verbosity='low'),
        client_metadata={'originator':'codex_exec','turn':1,'flag':True},
        input=[dict(role='user',content='inspect'),dict(type='function_call',name='exec_command',arguments='{}'),
            dict(type='function_call',name='get_time',namespace='clock',arguments='{}'),
            dict(type='custom_tool_call',name='apply_patch',input='*** Begin Patch'),
            dict(type='custom_tool_call_output',output='Done')],
        tools=[dict(type='function',name='exec_command',parameters=dict(type='object')),
            dict(type='custom',name='apply_patch',format=dict(type='grammar',syntax='lark',definition='start: "patch"')),
            dict(type='namespace',name='clock',tools=[dict(type='function',name='get_time',parameters={})])])
    cases=[('base',body,True)]
    for changes in [dict(tool_choice='none'),dict(tool_choice='auto'),dict(client_metadata={'x':'m'*2048}),dict(client_metadata={str(i):i for i in range(32)}),dict(tools=[]),dict(input=[])]:
        cases.append(('allow-'+str(len(cases)),body|changes,True))
    for changes in [dict(model='other'),dict(reasoning=dict(effort='high')),dict(store=True),dict(stream=False),
        dict(include=[]),dict(text=dict(verbosity='high')),dict(tool_choice='required'),dict(parallel_tool_calls=1),
        dict(client_metadata=None),dict(client_metadata={'x':None}),dict(client_metadata={'x':1.0}),dict(client_metadata={'x':{}}),
        dict(client_metadata={'x':'m'*2049}),dict(client_metadata={'k'*65:'value'}),dict(client_metadata={str(i):i for i in range(33)}),
        dict(input=[dict(type='function_call',name='shell',arguments='{}')]),
        dict(input=[dict(type='function_call',name='run',namespace='browser')]),dict(input=[dict(type='custom_tool_call',name='other')]),
        dict(input=[dict(tools=[])]),dict(input=[dict(type=None)]),dict(tools=[dict(type='web_search')]),
        dict(tools=[dict(type='function',name='shell',parameters={})]),dict(tools=[dict(type='function',name='apply_patch',parameters={})]),
        dict(tools=[dict(type='custom',name='run_code')]),dict(tools=[dict(type='namespace',name='browser',tools=[])]),
        dict(tools=[dict(type='namespace',name='clock',tools=[dict(type='web_search',name='x')])]),
        dict(tools=[body['tools'][0]]*2),dict(previous_response_id='hidden')]:
        cases.append(('reject-'+str(len(cases)),body|changes,False))
    return copy.deepcopy(cases)


class NativeCodexProfileTests(boundary.NativeHttpGatewayTests):
    gateway_extra=['--request-profile','codex-native-v1']

    def test_code_mode_additional_tools_are_pinned_before_authentication(self):
        def function(name):return dict(type='function',name=name,parameters={})
        groups=[dict(type='namespace',name='functions',tools=[
            dict(type='custom',name='exec',format=dict(type='grammar',syntax='lark',definition='start: "ok"')),
            function('wait'),function('request_user_input'),function('request_user_input_async')]),
            dict(type='namespace',name='clock',tools=[function('sleep')]),
            dict(type='namespace',name='collaboration',tools=[function('spawn_agent'),function('send_message'),function('wait_agent')])]
        body=dict(model='fixture',reasoning=dict(effort='low',context='all_turns'),store=False,stream=True,
            include=['reasoning.encrypted_content'],input=[dict(type='additional_tools',id='dev-1',role='developer',tools=groups),
                dict(type='message',role='user',content=[dict(type='input_text',text='inspect')])],tools=[])
        for label,changed in [('valid',body),
            ('valid-history',body|dict(input=body['input']+[dict(type='custom_tool_call',name='exec',input='{}'),
                dict(type='function_call',namespace='clock',name='sleep',arguments='{}')])),
            ('wrong-context',body|dict(reasoning=dict(effort='low',context='other'))),
            ('duplicate-envelope',body|dict(input=[body['input'][0],body['input'][0]])),
            ('late-envelope',body|dict(input=[body['input'][1],body['input'][0]])),
            ('wrong-role',body|dict(input=[body['input'][0]|dict(role='user')])),
            ('unknown-group',body|dict(input=[body['input'][0]|dict(tools=groups+[dict(type='namespace',name='browser',tools=[])])])),
            ('unknown-tool',body|dict(input=[body['input'][0]|dict(tools=[groups[0]|dict(tools=[function('shell')])])])),
            ('unregistered-namespaced-call',body|dict(input=[body['input'][0]|dict(tools=[groups[0]]),
                dict(type='function_call',namespace='clock',name='sleep',arguments='{}')])),
            ('wrong-exec-format',body|dict(input=[body['input'][0]|dict(tools=[groups[0]|dict(tools=[dict(type='custom',name='exec',format=dict(type='json'))])])])),
            ('exec-without-catalog',body|dict(input=[dict(type='custom_tool_call',name='exec',input='{}')]))]:
            with self.subTest(label=label):
                status,_=self.request(json.dumps(changed))
                self.assertEqual(status in (401,402),label in ('valid','valid-history'))
        self.assertEqual(list((self.run/'inference').glob('request-*.json')),[])

    def test_actual_policy_preserves_pinned_catalog_and_rejects_widening(self):
        self.assertEqual(self.access['request_profile'],'codex-native-v1')
        for label,body,accepted in codex_cases():
            with self.subTest(label=label):
                status,result=self.request(json.dumps(body))
                self.assertEqual(status in (401,402),accepted,(status,result))
                if not accepted:self.assertEqual(status,400)
        self.assertEqual(list((self.run/'inference').glob('request-*.json')),[])
