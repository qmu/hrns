"""Native HTTP recovery rendezvous with empty auth; no actual provider inference."""
import hashlib
import json
import subprocess
import threading
import time
import unittest
import test_native_http_gateway as boundary


class NativeGatewayRecoveryBarrierTests(unittest.TestCase):
    setUp=boundary.NativeHttpGatewayTests.setUp
    close=boundary.NativeHttpGatewayTests.close
    request=boundary.NativeHttpGatewayTests.request
    gateway_extra=['--request-profile','opencode-mcp-v2','--evaluation-recovery-barrier','--evaluation-barrier-timeout','1']

    def test_budget_query_is_not_a_recovery_model_request(self):
        status,result=self.request(json.dumps({'hrns_control':'budget_status'}))
        self.assertEqual(status,200)
        self.assertEqual(result['requests_remaining'],2)
        self.assertEqual(self.used(),0)
        self.assertFalse((self.run/'recovery-barrier.json').exists())
        self.assertEqual(list(self.auth.iterdir()),[])

    def body(self):
        return dict(model='fixture',reasoning=dict(effort='low'),store=False,stream=True,
            include=['reasoning.encrypted_content'],input=[
                dict(type='function_call',name='hrns_eval_write',call_id='mutation-1',arguments='{"path":"x","content":"private-body"}'),
                dict(type='function_call_output',call_id='mutation-1',output='written')],
            tools=[dict(type='function',name='hrns_eval_write',parameters=dict(type='object'))])

    def used(self):
        path=self.run/'inference/budget.json'
        return json.loads(path.read_text())['requests'] if path.exists() else 0

    def parked(self,body):
        results=[];errors=[]
        def invoke():
            try:results.append(self.request(json.dumps(body)))
            except Exception as error:errors.append(type(error).__name__)
        thread=threading.Thread(target=invoke,daemon=True);thread.start()
        self.addCleanup(lambda:thread.join(timeout=3))
        until=time.monotonic()+3
        while not (self.run/'recovery-barrier.json').exists() and time.monotonic()<until:time.sleep(.01)
        receipt=json.loads((self.run/'recovery-barrier.json').read_text())
        self.assertEqual(receipt,dict(status='waiting',call_id='mutation-1',arguments_sha256=hashlib.sha256(body['input'][0]['arguments'].encode()).hexdigest()))
        self.assertEqual(self.used(),0)
        self.assertEqual(list((self.run/'inference').glob('request-*.json')),[])
        return thread,results,errors

    def release(self,value):
        temporary=self.run/'release.tmp';temporary.write_text(json.dumps(value));temporary.chmod(0o600)
        temporary.replace(self.run/'recovery-release.json')

    def test_valid_mutation_parks_before_budget_then_discards_once_and_allows_fresh_request(self):
        body=self.body();thread,results,errors=self.parked(body)
        self.release(dict(action='discard'));thread.join(timeout=3)
        self.assertFalse(thread.is_alive());self.assertEqual(errors,[])
        self.assertEqual(results[0][0],409)
        self.assertFalse(results[0][1]['error']['retryable'])
        self.assertEqual(json.loads((self.run/'recovery-barrier.json').read_text())['status'],'discarded')
        self.assertEqual(self.used(),0)
        # The evaluator's restarted client owns this fresh request. Empty auth
        # rejects it after accounting, demonstrating the parked one was not sent.
        self.assertEqual(self.request(json.dumps(body))[0],401)
        self.assertEqual(self.used(),1)

    def test_expiry_stays_closed_even_after_late_release(self):
        thread,results,errors=self.parked(self.body());thread.join(timeout=3)
        self.assertFalse(thread.is_alive());self.assertEqual(errors,[]);self.assertEqual(results[0][0],409)
        self.assertEqual(json.loads((self.run/'recovery-barrier.json').read_text())['status'],'expired')
        self.release(dict(action='discard'))
        self.assertEqual(self.request(json.dumps(self.body()))[0],409)
        self.assertEqual(self.used(),0)

    def test_policy_rejection_never_arms_and_invalid_release_never_dispatches(self):
        body=self.body();body['model']='forbidden'
        self.assertEqual(self.request(json.dumps(body))[0],400)
        self.assertFalse((self.run/'recovery-barrier.json').exists())
        thread,results,errors=self.parked(self.body());self.release(dict(action='continue'));thread.join(timeout=3)
        self.assertFalse(thread.is_alive());self.assertEqual(errors,[]);self.assertEqual(results[0][0],409)
        self.assertEqual(json.loads((self.run/'recovery-barrier.json').read_text())['status'],'invalid_release')
        self.assertEqual(self.request(json.dumps(self.body()))[0],409)
        self.assertEqual(self.used(),0)

    def test_wrong_profile_and_reused_barrier_state_reject_startup(self):
        self.proc.terminate();self.proc.wait(timeout=8)
        for extra in [[],['--request-profile','opencode-native-v1']]:
            command=self.command[:self.command.index('--request-profile')]+extra+['--evaluation-recovery-barrier']
            result=subprocess.run(command,env={'PATH':'','HOME':str(self.base)},capture_output=True,timeout=8)
            self.assertNotEqual(result.returncode,0);self.assertNotIn(b'Private native gateway ready',result.stdout)
        self.release(dict(action='discard'))
        result=subprocess.run(self.command,env={'PATH':'','HOME':str(self.base)},capture_output=True,timeout=8)
        self.assertNotEqual(result.returncode,0)

    def test_shutdown_while_parked_cancels_without_inference_and_removes_access(self):
        thread,results,errors=self.parked(self.body())
        self.proc.terminate();self.proc.wait(timeout=8);thread.join(timeout=3)
        self.assertFalse(thread.is_alive())
        self.assertTrue((len(results)==1 and results[0][0]==409) or len(errors)==1)
        self.assertEqual(json.loads((self.run/'recovery-barrier.json').read_text())['status'],'cancelled')
        self.assertEqual(self.used(),0)
        self.assertFalse((self.run/'http-access.json').exists())

    def test_read_only_history_passes_through_without_arming_barrier(self):
        body=self.body();body['input'][0]['name']='hrns_eval_read';body['tools'][0]['name']='hrns_eval_read'
        self.assertEqual(self.request(json.dumps(body))[0],401)
        self.assertFalse((self.run/'recovery-barrier.json').exists())
        self.assertEqual(self.used(),1)

    def test_cli_bounds_and_unix_serve_reject_evaluation_option(self):
        self.proc.terminate();self.proc.wait(timeout=8)
        base=self.command[:self.command.index('--request-profile')]+['--request-profile','opencode-mcp-v2']
        for extra in [['--evaluation-barrier-timeout','1'],
                ['--evaluation-recovery-barrier','--evaluation-recovery-barrier'],
                ['--evaluation-recovery-barrier','--evaluation-barrier-timeout','0'],
                ['--evaluation-recovery-barrier','--evaluation-barrier-timeout','901']]:
            result=subprocess.run([*base,*extra],env={'PATH':'','HOME':str(self.base)},capture_output=True,timeout=8)
            self.assertNotEqual(result.returncode,0)
        base[2]='serve'
        result=subprocess.run([*base,'--evaluation-recovery-barrier'],env={'PATH':'','HOME':str(self.base)},capture_output=True,timeout=8)
        self.assertNotEqual(result.returncode,0)
