"""Actual Runtime adopts initialized v3 indexed plugin bytes; synthetic keys only."""
import hashlib
import json
import shutil
import subprocess
import threading
import time
import unittest
import test_native_coordinator_material as material
import test_native_coordinator_local_binding as local
canonical=local.canonical


class NativeRuntimeDeploymentTests(unittest.TestCase):
    setUp=local.NativeCoordinatorLocalBindingTests.setUp
    save_registry=local.NativeCoordinatorLocalBindingTests.save_registry
    write_policy=local.NativeCoordinatorLocalBindingTests.write_policy
    invoke=local.NativeCoordinatorLocalBindingTests.invoke
    state=local.NativeCoordinatorLocalBindingTests.state

    def prepare_materials(self):
        material.NativeCoordinatorMaterialTests.prepare_materials(self)
        first,_=self.members['plugins_sha256']
        first.write_text("assert(host.config.deployment_client==nil);host.write('order.txt','one');if pcall(host.read,'barrier.txt') then host.write('entered.txt','ready');while not pcall(host.read,'continue.txt') do end end")
        if self._testMethodName=='test_initializer_cannot_call_native_model_before_catalog_validation':
            first.write_text(first.read_text()+";if host.config.deployment_client==nil and pcall(host.read,'guard-enabled.txt') then for _,f in ipairs({host.complete,host.decide}) do local ok,e=pcall(f,{});assert(not ok and tostring(e):find('deployment catalog not verified',1,true)) end;host.write('model-guard.txt','blocked') end")
        first.write_text(first.read_text()+getattr(self,'extra_source',''))
        self.second=first.parent/'second.lua'
        self.second.write_text("local ok,s=pcall(host.read,'order.txt');host.write('order.txt',(ok and s or '')..'two')")
        manifest=self.manifests['plugins_sha256']
        manifest.write_bytes(canonical(dict(version=1,files={p.name:dict(bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in [first,self.second]})))
        self.profile['plugins_sha256']=hashlib.sha256(manifest.read_bytes()).hexdigest()
        self.selected=[first,self.second]
        preset=getattr(self,'runtime_preset','full' if self._testMethodName=='test_actual_daemon_worker_preserves_private_deployment_reference' else 'minimum')
        self.runtime_fields={}
        if self._testMethodName=='test_actual_parent_broker_policy_and_catalog_are_bound':
            self.broker_policy=dict(version=1,secrets={},actions={'public':dict(origins=['https://example.invalid'],secrets=[],description='Public fixture')})
            self.broker_path=self.base/'broker-policy.json';self.broker_path.write_bytes(canonical(self.broker_policy));self.broker_path.chmod(0o600)
            self.runtime_fields=dict(secret_broker=str(self.broker_path))
        fixture=self.base/'catalog-fixture.json';fixture.write_text('[]')
        argv=[str(self.executable),'--root',str(self.workspace),'--preset',preset,'--fixture',str(fixture),'--list-tools']
        if self.runtime_fields:
            baseline_config=self.base/'baseline-config.json';baseline_config.write_text(json.dumps(self.runtime_fields));argv+=['--config',str(baseline_config)]
        for path in self.selected:argv+=['--plugin',str(path)]
        baseline=subprocess.run(argv,capture_output=True,timeout=12,env={'PATH':'','HOME':str(self.base)})
        self.assertEqual(baseline.returncode,0,baseline.stderr)
        tools=json.loads(baseline.stdout)
        shutil.rmtree(self.workspace/'.hrns');(self.workspace/'order.txt').unlink()
        extensions=[] if preset=='minimum' else ['memory','compaction','subagent','standard','workflow','parent_artifacts',
            'project','patch','tool_routing','resources','decide','flow','fleet','broker','builder','pipeline']
        self.capabilities=dict(version=1,native=dict(preset=preset,extensions=extensions,read_only=False,allow_exec=True,
            executor_stdio=False,executor_socket=None,broker_stdio=False,broker_socket=None,parent_stdio=False,artifact_stdio=False,
            docker=None,ssh=None,candidate_validator=None,tool_only=False,tool_image=None),plugins=[p.name for p in self.selected],tools=tools)
        if getattr(self,'use_v2',False):
            self.capabilities['version']=2;self.capabilities['initial_tools']=tools
            registered=self.workspace/'registered.json'
            self.capabilities['tools']=json.loads(registered.read_text());registered.unlink()
        self.actions=dict(version=1,policy_sha256=None,catalog=dict(actions=[]))
        if self.runtime_fields:
            self.actions=dict(version=1,policy_sha256=hashlib.sha256(canonical(self.broker_policy)).hexdigest(),catalog=dict(actions=[dict(name='public',description='Public fixture',origins=['https://example.invalid'],placeholders=[],client_cert=None,automatic_login=False)]))
        if self._testMethodName=='test_wrong_action_document_refuses_before_plugin_initializer':
            self.actions['catalog']['actions']=[dict(name='unconfigured')]
        if self._testMethodName=='test_wrong_tool_catalog_refuses_constructor_success':self.capabilities['tools']=[]
        for kind,value in [('capabilities_sha256',self.capabilities),('actions_sha256',self.actions)]:
            path,_=self.docs[kind];data=canonical(value);path.write_bytes(data)
            self.profile[kind]=hashlib.sha256(data).hexdigest();self.docs[kind]=(path,data)

    def runtime(self,accepted=True,extra=(),reference=None,config_fields=None,expected_counter=0):
        config=self.base/'runtime.json';fixture=self.base/'fixture.json';fixture.write_text('[]')
        config.write_text(json.dumps(dict(deployment_client=reference or dict(root=str(self.root_client),config=str(self.config)),**dict(self.runtime_fields,**(config_fields or {})))))
        argv=[str(self.executable),'--root',str(self.workspace),'--preset','minimum','--config',str(config),'--fixture',str(fixture),'--list-tools']
        for path in self.selected:argv+=['--plugin',str(path)]
        result=subprocess.run([*argv,*extra],capture_output=True,timeout=12,env={'PATH':'','HOME':str(self.base)})
        self.assertEqual(result.returncode==0,accepted,result.stderr.decode())
        self.assertFalse(self.calls.exists(),'code adoption must not send SSH requests')
        self.assertEqual(self.state()['counter'],expected_counter)
        return result

    def test_indexed_plugins_execute_in_selected_order_without_transport_or_metadata_disclosure(self):
        self.runtime();self.assertEqual((self.workspace/'order.txt').read_text(),'onetwo')
        self.selected.reverse();self.runtime(accepted=False);self.assertEqual((self.workspace/'order.txt').read_text(),'onetwo')

    def test_bad_later_member_refuses_before_any_initializer_or_workspace_state(self):
        self.second.write_text("host.write('bad.txt','unverified')")
        self.runtime(accepted=False)
        for name in ['order.txt','bad.txt','.hrns']:self.assertFalse((self.workspace/name).exists())

    def test_unindexed_duplicate_and_different_workspace_selections_refuse(self):
        unknown=self.selected[0].parent/'unindexed.lua';unknown.write_text("host.write('bad.txt','bad')")
        first=self.selected[0]
        for selected in [[unknown],[first,first]]:
            self.selected=selected;self.runtime(accepted=False)
            self.assertFalse((self.workspace/'order.txt').exists())
        self.selected=[first]
        wrong=self.base/'other-workspace';wrong.mkdir()
        self.runtime(accepted=False,extra=['--root',str(wrong)])
        self.assertFalse((wrong/'.hrns').exists())

    def test_old_client_missing_readiness_and_issued_outcome_never_fall_back(self):
        original=self.config.read_bytes();self.policy['version']=2
        self.policy['local_binding'].pop('materials');self.write_policy()
        self.runtime(accepted=False);self.config.write_bytes(original)
        ready=self.root_client/'.hrns/coordinator-client-ready.json';saved=ready.read_bytes();ready.unlink()
        self.runtime(accepted=False);ready.write_bytes(saved);ready.chmod(0o600)
        path=self.root_client/'.hrns/coordinator-client.json';state=json.loads(path.read_bytes())
        state.update(counter=1,outcome='issued',request_sha256='a'*64);path.write_bytes(canonical(state))
        self.runtime(accepted=False,expected_counter=1)
        self.assertEqual(self.state()['outcome'],'issued')
        self.assertFalse((self.workspace/'.hrns').exists())

    def test_other_code_receipts_and_unverified_lua_overrides_are_refused(self):
        custom=self.base/'custom-flow.json';custom.write_text('{}')
        for extra,fields in [([],dict(plugin_bindings=[])),(['--lua-dir',str(self.base)],{}),
                (['--flow',str(custom)],{}),(['--live-plugin','plugin.lua'],{})]:
            self.runtime(accepted=False,extra=extra,config_fields=fields)
            self.assertFalse((self.workspace/'.hrns').exists())

    def test_changed_material_during_initializer_fences_later_initializer_effects(self):
        (self.workspace/'barrier.txt').write_text('hold first initializer')
        failures=[]
        def replace():
            deadline=time.monotonic()+5
            while not (self.workspace/'entered.txt').exists():
                if time.monotonic()>deadline:
                    failures.append('first initializer did not enter');return
                time.sleep(.001)
            self.second.write_text("host.write('unverified.txt','bad')")
            (self.workspace/'continue.txt').write_text('continue')
        thread=threading.Thread(target=replace,daemon=True);thread.start()
        result=self.runtime(accepted=False)
        thread.join(timeout=6);self.assertFalse(thread.is_alive());self.assertEqual(failures,[])
        # Earlier effects survive; the next initializer's write is now fenced.
        self.assertEqual((self.workspace/'order.txt').read_text(),'one')
        self.assertFalse((self.workspace/'unverified.txt').exists())
        self.assertIn(b'deployment binding invalidated',result.stderr)

    def test_actual_daemon_worker_preserves_private_deployment_reference(self):
        config=self.base/'daemon-runtime.json'
        config.write_text(json.dumps(dict(deployment_client=dict(root=str(self.root_client),config=str(self.config)))))
        fixture=self.base/'daemon-fixture.json';fixture.write_text(json.dumps([dict(role='assistant',content='Returned.')]))
        job=self.base/'job.json';job.write_text(json.dumps(dict(id='one',prompt='Return once.')))
        queue=self.base/'daemon-queue';env={'PATH':'','HOME':str(self.base)}
        submitted=subprocess.run([str(self.executable),'queue',str(queue),'enqueue',str(job)],capture_output=True,timeout=8,env=env)
        self.assertEqual(submitted.returncode,0,submitted.stderr)
        argv=[str(self.executable),'--daemon',str(queue),'--root',str(self.workspace),'--preset','minimum',
            '--config',str(config),'--fixture',str(fixture),'--daemon-wakes','1']
        for path in self.selected:argv+=['--plugin',str(path)]
        result=subprocess.run(argv,capture_output=True,timeout=15,env=env)
        self.assertEqual(result.returncode,0,result.stderr)
        state=json.loads((queue/'.hrns/queue.record').read_text())
        self.assertEqual(state['jobs'][0]['status'],'returned',state['jobs'][0])
        self.assertEqual((self.workspace/'order.txt').read_text(),'onetwo')
        self.assertEqual(self.state()['counter'],0);self.assertFalse(self.calls.exists())

    def test_changed_native_authority_and_transport_refuse_before_initialization(self):
        for extra,fields in [(['--no-exec'],{}),(['--read-only'],{}),(['--preset','standard'],{}),
                ([],dict(executor_stdio=True)),([],dict(broker_stdio=True))]:
            result=self.runtime(accepted=False,extra=extra,config_fields=fields)
            self.assertIn(b'deployment native capabilities',result.stderr)
            self.assertFalse((self.workspace/'order.txt').exists())

    def test_wrong_action_document_refuses_before_plugin_initializer(self):
        result=self.runtime(accepted=False)
        self.assertIn(b'deployment actions differ',result.stderr)
        self.assertFalse((self.workspace/'order.txt').exists())

    def test_wrong_tool_catalog_refuses_constructor_success(self):
        result=self.runtime(accepted=False)
        self.assertIn(b'deployment tools differ',result.stderr)
        self.assertEqual((self.workspace/'order.txt').read_text(),'onetwo')

    def test_actual_parent_broker_policy_and_catalog_are_bound(self):
        self.runtime();self.assertEqual((self.workspace/'order.txt').read_text(),'onetwo')
        (self.workspace/'order.txt').unlink()
        # An unused synthetic secret changes the canonical private policy hash
        # while leaving this action's public catalog unchanged. No HTTPS is sent.
        secret=self.base/'unused-synthetic-secret';secret.write_text('synthetic-unused-canary');secret.chmod(0o600)
        self.broker_policy['secrets']['unused']=dict(file=str(secret))
        self.broker_path.write_bytes(canonical(self.broker_policy))
        result=self.runtime(accepted=False)
        self.assertIn(b'deployment actions differ',result.stderr)
        self.assertFalse((self.workspace/'order.txt').exists())

    def test_initializer_cannot_call_native_model_before_catalog_validation(self):
        (self.workspace/'guard-enabled.txt').write_text('only the bound invocation')
        self.runtime()
        self.assertEqual((self.workspace/'model-guard.txt').read_text(),'blocked')
