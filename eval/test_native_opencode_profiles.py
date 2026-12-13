"""Pinned OpenCode catalogs on the real native HTTP boundary, without provider I/O."""
import copy
import json
import os
import select
import subprocess
import test_native_http_gateway as boundary


def profile_cases(name):
    body=dict(model='fixture',reasoning=dict(effort='low'),store=False,stream=True,
        include=['reasoning.encrypted_content'],instructions='trusted',prompt_cache_key='cache',text=dict(verbosity='low'),
        input=[dict(role='user',content='inspect'),dict(type='reasoning',encrypted_content='opaque',summary=[]),
            dict(type='function_call',name=name,namespace=None,arguments='{}'),dict(type='function_call_output',output='observed')],
        tools=[dict(type='function',name=name,parameters=dict(type='object'),strict=False)])
    cases=[('preserved-history',body,True)]
    for changes in [dict(tool_choice='none'),dict(tool_choice='auto'),dict(parallel_tool_calls=True),dict(prompt_cache_key='日'*128)]:
        cases.append(('allowed-'+str(len(cases)),body|changes,True))
    for changes in [dict(model='other'),dict(reasoning=dict(effort='high')),dict(store=True),dict(stream=False),
        dict(include=[]),dict(instructions=None),dict(prompt_cache_key='日'*129),dict(text=dict(verbosity='high')),
        dict(tool_choice='required'),dict(tool_choice=None),dict(parallel_tool_calls=1),dict(client_metadata={}),
        dict(previous_response_id='hidden'),dict(input=[dict(type=None)]),dict(input=[dict(tools=[])]),
        dict(input=[dict(type='function_call',name=name,namespace='escape')]),
        dict(tools=[dict(type='web_search')]),dict(tools=[dict(type='function',name='unknown',parameters={})]),
        dict(tools=[dict(type='function',name=name,parameters=[])]),dict(tools=[body['tools'][0]]*2)]:
        cases.append(('rejected-'+str(len(cases)),body|changes,False))
    return copy.deepcopy(cases)


class NativeOpenCodeMcpTests(boundary.NativeHttpGatewayTests):
    profile='opencode-mcp-v2'
    name='hrns_eval_read'
    gateway_extra=['--request-profile',profile]

    def test_explicit_profile_catalog_and_history_limits(self):
        self.assertEqual(self.access['request_profile'],self.profile)
        for label,body,accepted in profile_cases(self.name):
            with self.subTest(label=label):
                status,result=self.request(json.dumps(body))
                self.assertEqual(status in (401,402),accepted,(status,result))
                if not accepted:self.assertEqual(status,400)
        wrong='shell' if self.name!='shell' else 'hrns_eval_read'
        body=profile_cases(wrong)[0][1]
        self.assertEqual(self.request(json.dumps(body))[0],400)
        self.assertEqual(list((self.run/'inference').glob('request-*.json')),[])

    def test_restart_cannot_reinterpret_the_other_profile_budget(self):
        self.assertEqual(self.request(json.dumps(profile_cases(self.name)[0][1]))[0],401)
        self.proc.terminate();self.proc.wait(timeout=8);self.proc.stdout.close()
        command=list(self.command);index=command.index('--request-profile')+1
        command[index]='opencode-native-v1' if self.profile=='opencode-mcp-v2' else 'opencode-mcp-v2'
        result=subprocess.run(command,stdin=subprocess.DEVNULL,capture_output=True,timeout=8,
            env=dict(PATH='',HOME=str(self.base)))
        self.assertNotEqual(result.returncode,0)
        self.assertNotIn(b'Private native gateway ready',result.stdout)
        self.assertFalse((self.run/'http-access.json').exists())

    def test_legacy_root_budget_cannot_silently_become_a_new_gateway_budget(self):
        legacy=self.base/'legacy';legacy.mkdir(mode=0o700)
        budget=legacy/'budget.json';budget.write_text('{"requests":7,"policy":{"request_profile":"legacy"}}');budget.chmod(0o600)
        before=budget.read_bytes();command=list(self.command);command[command.index('--run-dir')+1]=str(legacy)
        result=subprocess.run(command,stdin=subprocess.DEVNULL,capture_output=True,timeout=8,
            env=dict(PATH='',HOME=str(self.base)))
        self.assertNotEqual(result.returncode,0)
        self.assertEqual(budget.read_bytes(),before)
        self.assertFalse((legacy/'inference').exists())


class NativeOpenCodeOwnToolsTests(NativeOpenCodeMcpTests):
    profile='opencode-native-v1'
    name='shell'
    gateway_extra=['--request-profile',profile]
