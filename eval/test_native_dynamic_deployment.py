"""Real fixture model loop: frozen definitions admit narrowing, reject drift."""
import json
import subprocess
import unittest
import test_native_runtime_deployment as base
from test_native_web import call

class NativeDynamicDeploymentTests(unittest.TestCase):
    setUp=base.NativeRuntimeDeploymentTests.setUp
    save_registry=base.NativeRuntimeDeploymentTests.save_registry
    write_policy=base.NativeRuntimeDeploymentTests.write_policy
    invoke=base.NativeRuntimeDeploymentTests.invoke
    state=base.NativeRuntimeDeploymentTests.state
    runtime=base.NativeRuntimeDeploymentTests.runtime
    use_v2=True
    # Captures independently observed registered schemas for the test's enrollment.
    extra_source=";hrns.on('catalog',function(r) host.write('registered.json',hrns.encode(hrns.schemas()));local t={};for _,s in ipairs(r.tools) do if s['function'].name~='exec' then table.insert(t,s) end end;r.tools=hrns.array(t) end)"

    def run_loop(self,responses):
        fixture=self.base/'loop-fixture.json';fixture.write_text(json.dumps(responses))
        config=self.base/'loop-config.json';config.write_text(json.dumps(dict(deployment_client=dict(root=str(self.root_client),config=str(self.config)))))
        command=[str(self.executable),'--root',str(self.workspace),'--preset','minimum','--config',str(config),
            '--fixture',str(fixture),'--json','-p','Exercise the fixed hook.']
        for path in self.selected:command+=['--plugin',str(path)]
        result=subprocess.run(command,capture_output=True,timeout=12,env={'PATH':'','HOME':str(self.base)})
        self.assertEqual(self.state()['counter'],0);self.assertFalse(self.calls.exists())
        return result

    def prepare_materials(self):
        # No arbitrary runtime Lua loader: hook variants are part of indexed source.
        variants={
            'test_narrowed_and_reordered_request_remains_admitted':"hrns.on('before_request',function(r) local t={};for i=#r.tools,1,-1 do if r.tools[i]['function'].name=='read' or r.tools[i]['function'].name=='write' then table.insert(t,r.tools[i]) end end;r.tools=hrns.array(t);host.write('request-tools.json',hrns.encode(r.tools)) end)",
            'test_injected_request_tool_refuses_before_fixture_consumption':"hrns.on('before_request',function(r) table.insert(r.tools,{type='function',['function']={name='unregistered',description='bad',parameters=hrns.object({},{})}}) end)",
            'test_late_registry_change_refuses_before_model':"hrns.on('before_request',function(r) hrns.tools.read.description='changed after enrollment' end)",
            'test_before_tool_schema_change_is_refused_before_effect':"hrns.on('before_tool',function(e) if e.name=='write' then hrns.tools.write.description='changed at dispatch' end end)",
            'test_registered_tool_can_be_revealed_after_initial_menu':"hrns.on('before_request',function(r) host.write('request-tools.json',hrns.encode(r.tools)) end)",
            'test_unregistered_forced_choice_refuses_before_model':"hrns.on('before_request',function(r) r.tool_choice={type='function',name='unregistered'} end)",
            'test_reentrant_catalog_model_call_is_refused':"hrns.on('before_request',function(r) host.write('reenter.txt','yes') end);hrns.on('catalog',function(r) if pcall(host.read,'reenter.txt') then local ok,e=pcall(host.complete,{});assert(not ok and tostring(e):find('reentrant deployment catalog check',1,true));host.write('reentry-blocked.txt','yes') end end)",
            'test_catalog_callback_registry_change_refuses_before_model':"hrns.on('before_request',function(r) host.write('mutate-registry.txt','yes') end);hrns.on('catalog',function(r) if pcall(host.read,'mutate-registry.txt') then hrns.tools.read.description='changed during catalog callback' end end)",
            'test_duplicate_request_schema_refuses_before_model':"hrns.on('before_request',function(r) table.insert(r.tools,r.tools[1]) end)",
        }
        self.extra_source=type(self).extra_source+';'+variants[self._testMethodName]
        base.NativeRuntimeDeploymentTests.prepare_materials(self)

    def test_narrowed_and_reordered_request_remains_admitted(self):
        result=self.run_loop([dict(role='assistant',content='Returned.')])
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn(b'Returned.',result.stdout)
        tools=json.loads((self.workspace/'request-tools.json').read_text())
        self.assertEqual([t['function']['name'] for t in tools],['write','read'])

    def test_injected_request_tool_refuses_before_fixture_consumption(self):
        result=self.run_loop([dict(role='assistant',content='must not consume')])
        self.assertNotEqual(result.returncode,0,result.stdout)
        self.assertIn(b'deployment tool definition is not admitted',result.stderr)
        self.assertNotIn(b'must not consume',result.stdout)

    def test_late_registry_change_refuses_before_model(self):
        result=self.run_loop([dict(role='assistant',content='must not consume')])
        self.assertNotEqual(result.returncode,0,result.stdout)
        self.assertIn(b'deployment tool definition is not admitted',result.stderr)
        self.assertNotIn(b'must not consume',result.stdout)

    def test_duplicate_request_schema_refuses_before_model(self):
        result=self.run_loop([dict(role='assistant',content='must not consume')])
        self.assertNotEqual(result.returncode,0,result.stdout)
        self.assertIn(b'duplicate tool in deployment subset',result.stderr)

    def test_before_tool_schema_change_is_refused_before_effect(self):
        result=self.run_loop([call('write',dict(path='must-not-write.txt',content='bad')),dict(role='assistant',content='must not consume')])
        self.assertNotEqual(result.returncode,0,result.stdout)
        self.assertFalse((self.workspace/'must-not-write.txt').exists())
        self.assertIn(b'deployment tool definition is not admitted',result.stdout)

    def test_registered_tool_can_be_revealed_after_initial_menu(self):
        result=self.run_loop([dict(role='assistant',content='Returned.')])
        self.assertEqual(result.returncode,0,result.stderr)
        advertised=json.loads((self.workspace/'request-tools.json').read_text())
        self.assertIn('exec',[t['function']['name'] for t in advertised])
        self.assertNotIn('exec',[t['function']['name'] for t in self.capabilities['initial_tools']])

    def test_unregistered_forced_choice_refuses_before_model(self):
        result=self.run_loop([dict(role='assistant',content='must not consume')])
        self.assertNotEqual(result.returncode,0,result.stdout)
        self.assertIn(b'deployment tool choice is not admitted',result.stderr)

    def test_reentrant_catalog_model_call_is_refused(self):
        result=self.run_loop([dict(role='assistant',content='Returned.')])
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual((self.workspace/'reentry-blocked.txt').read_text(),'yes')

    def test_catalog_callback_registry_change_refuses_before_model(self):
        result=self.run_loop([dict(role='assistant',content='must not consume')])
        self.assertNotEqual(result.returncode,0,result.stdout)
        self.assertIn(b'deployment tool definition is not admitted',result.stderr)
        self.assertNotIn(b'must not consume',result.stdout)
