import copy
import unittest
from probe_linux_responses import Script, OPAQUE
from native_upstream import ResponseUpstream

class NativeResponsesContract(unittest.TestCase):
    def initial(self):return dict(model='fixture',input=[],stream=True)

    def test_actual_bridge_constructor_and_namespaced_opaque_output(self):
        script=Script('fixture','PUBLIC')
        try:
            upstream=ResponseUpstream(script,'fixture','low',1024,flat_tools=False,reasoning_summary='auto')
            status,media,payload=upstream('/v1/responses',self.initial())
            self.assertEqual(status,200)
            self.assertIn(OPAQUE.encode(),payload)
            self.assertIn(b'"namespace": "hrns"',payload)
        finally:script.fixture.server_close()

    def test_lost_duplicated_or_altered_reasoning_refuses_next_call(self):
        for history in [[],[dict(type='reasoning',encrypted_content='wrong')],
                        [dict(type='reasoning',encrypted_content=OPAQUE)]*2]:
            script=Script('fixture','PUBLIC')
            try:
                script.complete(self.initial())
                body=dict(self.initial(),input=[*history,dict(type='function_call_output',call_id='fixture_1',output='PUBLIC')])
                with self.assertRaises(ValueError):script.complete(body)
                self.assertEqual(len(script.fixture.requests),1)
            finally:script.fixture.server_close()

    def test_exact_opaque_history_and_matching_result_advance(self):
        script=Script('fixture','PUBLIC')
        try:
            first=script.complete(self.initial())
            history=[copy.deepcopy(first['output'][0]),dict(type='function_call_output',call_id='fixture_1',output='PUBLIC')]
            response=script.complete(dict(self.initial(),input=history))
            self.assertEqual(script.history_checks,1)
            self.assertEqual(response['output'][0]['name'],'write')
            self.assertEqual(response['output'][0]['namespace'],'hrns')
        finally:script.fixture.server_close()
