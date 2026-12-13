import contextlib
import json
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from auth import AuthError, Store
from broker import Broker, BrokerFailure
from credential_guard import credential_values, StreamGuard
from test_broker import request


def completed(output):
    return {'type':'response.completed','response':{'status':'completed','output':output,
                                                   'usage':{'total_tokens':3}}}


def message(parts):
    return {'type':'message','role':'assistant','content':parts}


class CredentialGuardTests(unittest.TestCase):
    def exercise(self, events, *, body=None, old=None, current=None):
        with contextlib.ExitStack() as stack:
            auth = Store(stack.enter_context(tempfile.TemporaryDirectory()))
            run = Store(stack.enter_context(tempfile.TemporaryDirectory()))
            if old is not None: auth.save('account.json', old)
            broker = Broker(auth, run, 'test', 'medium', 3, 100000, 60)
            session = MagicMock()
            response = session.__enter__.return_value.post.return_value.__enter__.return_value
            response.status_code = 200
            response.headers = {'Content-Type':'text/event-stream'}
            response.iter_content.return_value = [b'data: '+json.dumps(e).encode()+b'\n\n' for e in events]
            account = current or {'access_token':'synthetic-access-canary'}
            def refresh(store):
                store.save('account.json', account)
                return account
            delivered = []
            with patch('broker.current_account', side_effect=refresh), patch('broker.requests.Session', return_value=session):
                with self.assertRaises(BrokerFailure) as error:
                    delivered.extend(broker.stream(request() if body is None else body))
            self.assertEqual(delivered, [])
            self.assertEqual(error.exception.failure['code'], 'hrns_credential_boundary')
            self.assertNotIn('synthetic-access-canary', json.dumps(error.exception.failure))
            self.assertEqual(run.load('budget.json')['requests'], 1)
            return run.load('budget.json'), session.__enter__.call_count

    def test_output_shapes_never_release_secret_or_prefix(self):
        secret = 'synthetic-access-canary'
        escaped = '{"x":"'+''.join('\\u%04x' % ord(c) for c in secret)+'"}'
        vectors = [
            [completed([message([{'type':'output_text','text':secret}])])],
            [completed([message([{'type':'output_text','text':secret[:9]},
                                 {'type':'refusal','refusal':secret[9:]}])])],
            [completed([{'type':'function_call','name':'read','call_id':'a','arguments':escaped}])],
            [{'type':'response.output_text.delta','delta':secret[:9]},
             {'type':'response.output_text.delta','delta':secret[9:]}, completed([])],
            [{'type':'response.function_call_arguments.delta','item_id':'a','delta':escaped[:30]},
             {'type':'response.function_call_arguments.delta','item_id':'a','delta':escaped[30:]}, completed([])],
            [{'type':'response.created','response':{secret:'public'}}, completed([])],
        ]
        for index, events in enumerate(vectors):
            with self.subTest(shape=index):
                budget, _ = self.exercise(events)
                if index in (0,1,2,4):
                    self.assertEqual(budget['tokens'], 3)
                    self.assertFalse(budget['estimated'])
                else:
                    self.assertTrue(budget['estimated'])

    def test_request_reflection_is_rejected_before_upstream(self):
        body = request() | {'input':[{'role':'user','content':'synthetic-access-canary'}]}
        _, entered = self.exercise([completed([])], body=body)
        self.assertEqual(entered, 0)

    def test_credentials_before_and_after_rotation_are_all_guarded(self):
        old = {k:'synthetic-old-'+k for k in ('access_token','refresh_token','id_token')}
        current = {k:'synthetic-new-'+k for k in old}
        for value in [*old.values(), *current.values()]:
            with self.subTest(credential=value):
                self.exercise([completed([message([{'type':'output_text','text':value}])])], old=old, current=current)

    def test_invalid_credentials_and_argument_resource_limits_fail_closed(self):
        for account in [[], {'access_token':''}, {'refresh_token':1}, {'id_token':'x'*16385}]:
            with self.assertRaises(AuthError): credential_values(account)
        guard = StreamGuard(('synthetic-access-canary',))
        with self.assertRaises(AuthError):
            guard.check({'type':'response.function_call_arguments.delta','item_id':'a','delta':'x'*(1024*1024+1)})
        guard = StreamGuard(('synthetic-access-canary',))
        with self.assertRaises(AuthError):
            for index in range(257):
                guard.check({'type':'response.function_call_arguments.delta','output_index':index,'delta':'x'})
