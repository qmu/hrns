"""Actual native multi-ticket gateway, empty auth and no provider inference."""
import copy
import hashlib
import json
import subprocess
import threading
import time
import unittest
import test_native_http_gateway as boundary
import test_native_gateway_recovery_barrier as mcp_barrier

class NativeToolBarrierTests(unittest.TestCase):
    setUp=boundary.NativeHttpGatewayTests.setUp
    close=boundary.NativeHttpGatewayTests.close
    request=boundary.NativeHttpGatewayTests.request
    used=mcp_barrier.NativeGatewayRecoveryBarrierTests.used
    gateway_extra=['--request-profile','opencode-native-v1','--evaluation-native-recovery-barrier','--evaluation-barrier-timeout','2']

    def body(self,identifier='private-call-one'):
        return dict(model='fixture',reasoning=dict(effort='low'),store=False,stream=True,
            include=['reasoning.encrypted_content'],input=[
                dict(type='function_call',name='patch',call_id=identifier,arguments='{"patch":"private-body"}'),
                dict(type='function_call_output',call_id=identifier,output='private-result')],
            tools=[dict(type='function',name='patch',parameters=dict(type='object'))])

    def park(self,body,ticket,used=0):
        results=[];errors=[]
        def invoke():
            try:results.append(self.request(json.dumps(body)))
            except Exception as error:errors.append(type(error).__name__)
        thread=threading.Thread(target=invoke,daemon=True);thread.start()
        self.addCleanup(lambda:thread.join(timeout=4))
        path=self.run/f'native-recovery-{ticket}.json';until=time.monotonic()+3
        while not path.exists() and time.monotonic()<until:time.sleep(.01)
        record=json.loads(path.read_text())
        self.assertEqual(record['ticket'],ticket);self.assertEqual(record['status'],'waiting')
        digest=lambda text:hashlib.sha256(text.encode()).hexdigest()
        self.assertEqual(record['acknowledgements'],[dict(call_id_sha256=digest(body['input'][-2]['call_id']),
            arguments_sha256=digest(body['input'][-2]['arguments']),output_sha256=digest(body['input'][-1]['output']))])
        self.assertNotIn('private',path.read_text())
        self.assertEqual(self.used(),used)
        self.assertEqual(list((self.run/'inference').glob('request-*.json')),[])
        return thread,results,errors

    def release(self,ticket,action,**extra):
        temporary=self.run/'release.tmp';temporary.write_text(json.dumps(dict(ticket=ticket,action=action,**extra)));temporary.chmod(0o600)
        temporary.replace(self.run/f'native-recovery-release-{ticket}.json')

    def finish(self,thread,results,errors,status):
        thread.join(timeout=4);self.assertFalse(thread.is_alive());self.assertEqual(errors,[])
        self.assertEqual(results[0][0],status)

    def test_continue_old_history_passes_and_next_acknowledgement_can_be_discarded(self):
        body=self.body();thread,results,errors=self.park(body,1)
        self.release(1,'continue');self.finish(thread,results,errors,401)
        self.assertEqual(self.used(),1)
        self.assertEqual(json.loads((self.run/'native-recovery-1.json').read_text())['status'],'continued')
        self.assertEqual(self.request(json.dumps(body))[0],401);self.assertEqual(self.used(),2)
        body['input']+=self.body('private-call-two')['input']
        thread,results,errors=self.park(body,2,used=2)
        self.release(2,'discard');self.finish(thread,results,errors,409)
        self.assertEqual(self.used(),2)
        self.assertEqual(self.request(json.dumps(body))[0],409)
        self.assertEqual(json.loads((self.run/'native-recovery-2.json').read_text())['status'],'discarded')

    def test_changed_acknowledgement_closes_without_another_dispatch(self):
        body=self.body();thread,results,errors=self.park(body,1)
        self.release(1,'continue');self.finish(thread,results,errors,401)
        changed=copy.deepcopy(body);changed['input'][-1]['output']='changed'
        self.assertEqual(self.request(json.dumps(changed))[0],400)
        self.assertEqual(self.request(json.dumps(body))[0],409);self.assertEqual(self.used(),1)
        self.assertFalse((self.run/'native-recovery-2.json').exists())

    def test_duplicate_acknowledgement_and_policy_error_close_before_any_ticket(self):
        body=self.body();body['input'].append(body['input'][-1])
        self.assertEqual(self.request(json.dumps(body))[0],400)
        self.assertEqual(self.request(json.dumps(self.body()))[0],409);self.assertEqual(self.used(),0)
        self.assertFalse((self.run/'native-recovery-1.json').exists())

    def test_policy_error_closes_before_any_ticket(self):
        body=self.body();body['model']='forbidden'
        self.assertEqual(self.request(json.dumps(body))[0],400)
        self.assertEqual(self.request(json.dumps(self.body()))[0],409);self.assertEqual(self.used(),0)

    def test_invalid_release_and_expiry_never_forward(self):
        thread,results,errors=self.park(self.body(),1)
        self.release(1,'continue',unexpected=True);self.finish(thread,results,errors,409)
        self.assertEqual(json.loads((self.run/'native-recovery-1.json').read_text())['status'],'invalid_release')
        self.assertEqual(self.request(json.dumps(self.body()))[0],409);self.assertEqual(self.used(),0)

    def test_expiry_stays_closed_after_late_release(self):
        thread,results,errors=self.park(self.body(),1);self.finish(thread,results,errors,409)
        self.assertEqual(json.loads((self.run/'native-recovery-1.json').read_text())['status'],'expired')
        self.release(1,'continue')
        self.assertEqual(self.request(json.dumps(self.body()))[0],409);self.assertEqual(self.used(),0)

    def test_shutdown_removes_access_without_forwarding_parked_request(self):
        thread,results,errors=self.park(self.body(),1)
        self.proc.terminate();self.proc.wait(timeout=8);thread.join(timeout=4)
        self.assertFalse(thread.is_alive())
        self.assertEqual(json.loads((self.run/'native-recovery-1.json').read_text())['status'],'cancelled')
        self.assertFalse((self.run/'http-access.json').exists());self.assertEqual(self.used(),0)

    def test_wrong_profile_conflicting_flags_and_reused_state_reject_startup(self):
        self.proc.terminate();self.proc.wait(timeout=8)
        base=self.command[:self.command.index('--request-profile')]
        for flags in [[],['--request-profile','opencode-mcp-v2'],['--request-profile','opencode-native-v1','--evaluation-recovery-barrier'],
                ['--request-profile','opencode-native-v1']]:
            result=subprocess.run([*base,*flags,'--evaluation-native-recovery-barrier'],capture_output=True,env={'PATH':'','HOME':str(self.base)},timeout=8)
            self.assertNotEqual(result.returncode,0)
