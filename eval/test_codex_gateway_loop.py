import json
import unittest

from codex_gateway_loop import Challenge


class SyntheticLoopTests(unittest.TestCase):
    def initial(self):
        return {'model': 'fixture', 'tools': [{'type': 'namespace', 'name': 'mcp__hrns_eval',
                'tools': [{'type': 'function', 'name': 'read'}]}]}

    def test_roundtrip_keeps_namespace_call_identity_and_requires_returned_marker(self):
        challenge = Challenge('fixture', 'PUBLIC_MARKER')
        status, stream, media = challenge(self.initial())
        self.assertEqual((status, media), (200, 'text/event-stream'))
        final = json.loads(stream[-1][6:].strip())['response']
        call = final['output'][0]
        self.assertEqual((call['namespace'], call['name']), ('mcp__hrns_eval', 'read'))
        self.assertEqual(json.loads(call['arguments']), {'path': 'marker.txt'})
        status, stream, _ = challenge({'model': 'fixture', 'input': [
            {'type': 'function_call_output', 'call_id': call['call_id'], 'output': 'PUBLIC_MARKER'}]})
        self.assertEqual(status, 200)
        self.assertTrue(challenge.result_returned)
        self.assertEqual(json.loads(stream[-1][6:].strip())['response']['output'][0]['content'][0]['text'], 'PUBLIC_MARKER')
        self.assertEqual(challenge(self.initial())[0], 400)

    def test_missing_wrong_or_duplicated_tool_results_do_not_complete(self):
        for returned in [[], [{'type': 'function_call_output', 'call_id': 'wrong', 'output': 'PUBLIC'}],
                         [{'type': 'function_call_output', 'call_id': 'call_synthetic_read', 'output': 'wrong'}],
                         [{'type': 'function_call_output', 'call_id': 'call_synthetic_read', 'output': 'PUBLIC'}]*2]:
            challenge = Challenge('fixture', 'PUBLIC')
            self.assertEqual(challenge(self.initial())[0], 200)
            self.assertEqual(challenge({'model': 'fixture', 'input': returned})[0], 400)
            self.assertFalse(challenge.result_returned)
        self.assertEqual(Challenge('fixture', 'PUBLIC')({'model': 'different'})[0], 400)
        self.assertEqual(Challenge('fixture', 'PUBLIC')({'model': 'fixture', 'tools': []})[0], 400)
