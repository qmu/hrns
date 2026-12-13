import copy
import json
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from auth import Store
from native_requests import validate_native_opencode
from native_recovery_barrier import NativeRecoveryBarrier, acknowledgements


def request(name='patch',identifier='call-1'):
    return dict(model='test-model',reasoning={'effort':'low'},store=False,stream=True,
                include=['reasoning.encrypted_content'],tools=[],input=[
        dict(type='function_call',name=name,call_id=identifier,arguments='{"source":"PRIVATE_SOURCE"}'),
        dict(type='function_call_output',call_id=identifier,output='PRIVATE_OUTPUT')])


class NativeBarrierTests(unittest.TestCase):
    def gate(self,root):
        upstream=Mock(return_value=(200,{},'application/json'))
        return NativeRecoveryBarrier(upstream,lambda body:validate_native_opencode(body,'test-model','low'),Store(root),2),upstream

    def dispatch(self,gate,body,store,ticket,release):
        result=[]
        thread=threading.Thread(target=lambda:result.append(gate(body)))
        thread.start()
        try:
            deadline=time.monotonic()+1
            while store.load(f'native-recovery-{ticket}.json') is None:
                self.assertLess(time.monotonic(),deadline);time.sleep(.01)
            record=store.load(f'native-recovery-{ticket}.json')
            self.assertEqual(record['status'],'waiting')
            self.assertNotIn('PRIVATE',json.dumps(record))
            store.save(f'native-recovery-release-{ticket}.json',release)
            thread.join(timeout=3);self.assertFalse(thread.is_alive());self.assertEqual(len(result),1)
            return result[0]
        finally:
            if thread.is_alive():
                store.save(f'native-recovery-release-{ticket}.json',dict(ticket=ticket,action='discard'))
                thread.join(timeout=3)

    def test_only_ordered_native_potential_mutations_are_paired(self):
        for name in ('patch','shell','execute','subagent'):
            self.assertEqual(len(acknowledgements(request(name))),1)
        for name in ('read','glob','grep','hrns_eval_write'):
            self.assertEqual(acknowledgements(request(name)),[])
        for body in [dict(input=request()['input'][:1]),dict(input=list(reversed(request()['input'])))]:
            self.assertEqual(acknowledgements(body),[])

    def test_continue_forwards_exact_request_and_old_history_does_not_repark(self):
        with tempfile.TemporaryDirectory() as root:
            gate,upstream=self.gate(root);body=request();before=copy.deepcopy(body)
            response=self.dispatch(gate,body,Store(root),1,dict(ticket=1,action='continue'))
            self.assertEqual(response[0],200);upstream.assert_called_once_with(body)
            self.assertIs(upstream.call_args.args[0],body);self.assertEqual(body,before)
            self.assertEqual(gate(body)[0],200);self.assertEqual(upstream.call_count,2)
            next_body=request('shell','call-2');next_body['input']=body['input']+next_body['input']
            self.assertEqual(self.dispatch(gate,next_body,Store(root),2,dict(ticket=2,action='discard'))[0],409)
            self.assertEqual(upstream.call_count,2)
            self.assertEqual(gate(request('patch','call-3'))[0],409);self.assertEqual(upstream.call_count,2)

    def test_discard_never_calls_upstream(self):
        with tempfile.TemporaryDirectory() as root:
            gate,upstream=self.gate(root)
            self.assertEqual(self.dispatch(gate,request(),Store(root),1,dict(ticket=1,action='discard'))[0],409)
            upstream.assert_not_called()

    def test_invalid_release_and_expiry_fail_closed(self):
        for release in [dict(ticket=2,action='continue'),dict(ticket=True,action='continue'),
                        dict(ticket=1,action='forward'),dict(ticket=1,action='continue',extra=True)]:
            with self.subTest(release=release),tempfile.TemporaryDirectory() as root:
                gate,upstream=self.gate(root)
                self.assertEqual(self.dispatch(gate,request(),Store(root),1,release)[0],409)
                self.assertEqual(gate(dict(input=[]))[0],409);upstream.assert_not_called()
        with tempfile.TemporaryDirectory() as root:
            gate,upstream=self.gate(root)
            with patch('native_recovery_barrier.time.monotonic',side_effect=[0,3]):
                self.assertEqual(gate(request())[0],409)
            self.assertEqual(Store(root).load('native-recovery-1.json')['status'],'expired')
            upstream.assert_not_called()

    def test_policy_rejection_duplicate_changed_history_and_capacity_stop_before_dispatch(self):
        for mutation in ('policy','duplicate','capacity'):
            with self.subTest(mutation=mutation),tempfile.TemporaryDirectory() as root:
                gate,upstream=self.gate(root);body=request()
                if mutation=='policy':body['model']='other'
                if mutation=='duplicate':body['input'].append(body['input'][-1])
                if mutation=='capacity':gate.ticket=128
                self.assertEqual(gate(body)[0],400);upstream.assert_not_called()
                self.assertFalse(list(Store(root).directory.glob('native-recovery-*.json')))
        with tempfile.TemporaryDirectory() as root:
            gate,upstream=self.gate(root)
            self.dispatch(gate,request(),Store(root),1,dict(ticket=1,action='continue'))
            changed=request();changed['input'][-1]['output']='different'
            self.assertEqual(gate(changed)[0],400);self.assertEqual(upstream.call_count,1)

    def test_fresh_directory_and_timeout_required(self):
        with tempfile.TemporaryDirectory() as root:
            for timeout in (True,0,901):
                with self.assertRaises(ValueError):NativeRecoveryBarrier(Mock(),Mock(),Store(root),timeout)
            Store(root).save('native-recovery-release-1.json',dict(ticket=1,action='continue'))
            with self.assertRaises(ValueError):self.gate(root)

if __name__=='__main__':unittest.main()
