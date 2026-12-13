"""Explicit runtime ownership through actual authenticated native RPC; synthetic keys/model."""
import http.server
import json
import subprocess
import threading
import time
import unittest
import test_native_grant_adoption as adoption
import test_native_registry_blueprint as blueprint


class NativeRuntimeLeaseTests(unittest.TestCase):
    extra_source = adoption.NativeGrantAdoptionTests.extra_source

    def prepare_materials(self):
        self.seen=[]; owner=self
        class Provider(http.server.BaseHTTPRequestHandler):
            def log_message(self,*args):
                pass
            def do_POST(self):
                owner.seen.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                owner.operations_at_request=owner.operations()
                if 'renew' in owner._testMethodName:
                    if 'lost' in owner._testMethodName:
                        owner.mode.write_text('drop-renew')
                    time.sleep(16)
                elif 'expires' in owner._testMethodName:
                    time.sleep(11)
                body=json.dumps(dict(choices=[dict(message=dict(role='assistant',content='Owned runtime response.'))],usage=dict(total_tokens=2))).encode()
                self.send_response(200);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
        server=http.server.HTTPServer(('127.0.0.1',0),Provider)
        worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
        def cleanup():
            server.shutdown();server.server_close();worker.join(timeout=2);self.assertFalse(worker.is_alive())
        self.addCleanup(cleanup)
        duration=10000 if 'expires' in self._testMethodName else 30000
        self.lease_policy=dict(lease_ms=duration,minimum_generation=7)
        self.route_fields=dict(model='synthetic-owner',base_url=f'http://127.0.0.1:{server.server_port}/v1',deployment_lease=self.lease_policy)
        self.route_config=self.base/'lease-route.json';self.route_config.write_text(json.dumps(self.route_fields))
        # Capture only operation names; no request token/key enters test evidence.
        text=self.ssh.read_text().replace("with (base/'calls').open('ab') as out:out.write(b'called\\n')", "with (base/'calls').open('ab') as out:out.write(b'called\\n')\nwith (base/'operations').open('a') as out:out.write(request['request']['operation']+'\\n')")
        anchor=" sys.stdout.buffer.write(result.stdout);sys.exit(result.returncode)"
        replacement=" if (base/'mode').read_text()=='drop-'+request['request']['operation']:sys.exit(9)\n"+anchor
        if anchor not in text:
            raise AssertionError('synthetic transport injection anchor absent')
        self.ssh.chmod(0o700);self.ssh.write_text(text.replace(anchor,replacement));self.ssh.chmod(0o500)
        blueprint.NativeRegistryBlueprintTests.prepare_materials(self)

    def operations(self):
        path=self.base/'operations';return path.read_text().splitlines() if path.exists() else []

    def owned_run(self,accepted=True,policy=None,catalog=False):
        fields=dict(self.route_fields)
        if policy is not None:
            fields['deployment_lease']=policy
        path=self.base/'owned-runtime.json';path.write_text(json.dumps(dict(deployment_client=self.grant,**fields)))
        command=[str(self.executable),'--root',str(self.workspace),'--preset','minimum','--config',str(path)]
        for plugin in self.selected:
            command+=['--plugin',str(plugin)]
        command+=['--list-tools'] if catalog else ['-p','Return the bound response.']
        result=subprocess.run(command,capture_output=True,timeout=35,env={'PATH':'','HOME':str(self.base)})
        self.assertEqual(result.returncode==0,accepted,result.stderr)
        self.assertNotIn(b'A'*32,result.stdout+result.stderr)
        return result

    def client_state(self):
        return json.loads((self.client_root/'.hrns/coordinator-client.json').read_text())

    def test_acquire_uses_actual_native_authority_and_keeps_tokens_private(self):
        self.ready();result=self.owned_run()
        self.assertIn(b'Owned runtime response.',result.stdout);self.assertEqual(self.operations(),['acquire'])
        self.assertEqual(self.client_state()['counter'],1);self.assertEqual(self.client_state()['outcome'],'returned')
        # Read the owned fixture's private authority record without printing it.
        grant=json.loads((self.authority_root/'.hrns/lease-workspace.json').read_text())
        self.assertEqual(grant['generation'],8);self.assertEqual(grant['node_id'],'node-a')
        self.assertNotIn(grant['token'],json.dumps(self.seen));self.assertNotIn(grant['token'].encode(),result.stdout+result.stderr)
        self.assertEqual(len(self.seen),1)

    def test_renewal_at_native_boundary_preserves_generation(self):
        self.ready();result=self.owned_run()
        self.assertIn(b'Owned runtime response.',result.stdout);self.assertEqual(self.operations(),['acquire','renew'])
        self.assertEqual(self.client_state()['counter'],2);self.assertEqual(self.client_state()['outcome'],'returned')

    def test_lease_expires_during_provider_call_without_reacquisition(self):
        self.ready();result=self.owned_run(accepted=False)
        self.assertNotIn(b'Owned runtime response.',result.stdout);self.assertEqual(self.operations(),self.operations_at_request)
        self.assertEqual(self.operations()[0],'acquire');self.assertEqual(self.client_state()['counter'],len(self.operations()))

    def test_lost_acquire_response_is_issued_and_never_replayed_on_restart(self):
        self.ready();self.mode.write_text('drop-acquire');self.owned_run(accepted=False)
        saved=self.client_state();self.assertEqual(saved['counter'],1);self.assertEqual(saved['outcome'],'issued')
        self.mode.write_text('normal');self.owned_run(accepted=False)
        self.assertEqual(saved,self.client_state());self.assertEqual(self.operations(),['acquire']);self.assertEqual(self.seen,[])

    def test_lost_renew_response_is_issued_and_never_replayed_on_restart(self):
        self.ready();result=self.owned_run(accepted=False)
        self.assertNotIn(b'Owned runtime response.',result.stdout)
        saved=self.client_state();self.assertEqual(saved['counter'],2);self.assertEqual(saved['outcome'],'issued')
        self.mode.write_text('normal');self.owned_run(accepted=False)
        self.assertEqual(saved,self.client_state());self.assertEqual(self.operations(),['acquire','renew']);self.assertEqual(len(self.seen),1)

    def test_authority_refuses_wrong_profile_before_lease_creation(self):
        self.ready()
        self.invoke(dict(operation='acquire',workspace_id='workspace',lease_ms=30000,minimum_generation=7,
            profile_sha256='a'*64),root=self.client_root,config=self.client_config,accepted=False)
        self.assertEqual(self.operations(),['acquire']);self.assertEqual(self.client_state()['outcome'],'issued')
        self.assertFalse((self.authority_root/'.hrns/lease-workspace.json').exists());self.assertEqual(self.seen,[])

    def test_live_lease_refusal_is_settled_not_unknown(self):
        self.ready()
        held=self.invoke(dict(operation='acquire',workspace_id='workspace',lease_ms=30000,minimum_generation=7),
            root=self.client_root,config=self.client_config)
        self.assertEqual(held['result']['generation'],8)
        result=self.owned_run(accepted=False)
        self.assertIn(b'refused by authority',result.stderr);self.assertNotIn(b'outcome unknown',result.stderr)
        self.assertEqual(self.client_state()['outcome'],'refused');self.assertEqual(self.seen,[])

    def test_catalog_inspection_does_not_acquire_lease(self):
        self.ready();self.owned_run(accepted=False,catalog=True)
        self.assertEqual(self.operations(),[]);self.assertEqual(self.seen,[])
        self.assertFalse((self.workspace/'order.txt').exists())

    def test_lease_policy_drift_refuses_before_acquire(self):
        self.ready();self.owned_run(accepted=False,policy=dict(self.lease_policy,lease_ms=31000))
        self.assertEqual(self.operations(),[]);self.assertEqual(self.seen,[]);self.assertFalse((self.workspace/'order.txt').exists())


for name in ['setUp','save_registry','write_policy','invoke','state','parent_setup','parent_run',
             'enrollment_setup','authority_setup','messages','authority_results','initialize','write_grant',
             'blueprint_setup','export','ready','immutable_state']:
    setattr(NativeRuntimeLeaseTests,name,getattr(adoption.NativeGrantAdoptionTests,name))

if __name__=='__main__':
    unittest.main()
