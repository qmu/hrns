import json
import unittest

from delivery import events,completed


class BufferedEvents(unittest.TestCase):
    def test_calls_arguments_encrypted_reasoning_and_usage_survive_delivery(self):
        response=dict(id='r',status='completed',output=[dict(type='reasoning',id='rs',encrypted_content='OPAQUE',summary=[]),
            dict(type='function_call',id='fc',call_id='c',name='read',arguments='{"path":"a b"}')],
            usage={'input_tokens':17,'output_tokens':5,'input_tokens_details':{'cached_tokens':3}})
        wire=events(response)
        self.assertEqual(completed(wire),response)
        self.assertIn(b'response.function_call_arguments.delta',wire)
        self.assertIn(b'OPAQUE',wire)

    def test_refusal_is_delivered_as_refusal_not_a_transport_failure(self):
        response=dict(id='r',status='completed',output=[dict(type='message',id='m',role='assistant',
            content=[dict(type='refusal',refusal='Cannot do that.')])],usage={'input_tokens':1,'output_tokens':2})
        wire=events(response)
        self.assertEqual(completed(wire),response)
        self.assertIn(b'response.refusal.delta',wire)

    def test_multiple_completed_responses_are_not_silently_selected(self):
        response=dict(id='r',status='completed',output=[])
        wire=events(response)
        with self.assertRaises(ValueError):completed(wire+wire)


if __name__=='__main__':unittest.main()
