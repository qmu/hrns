import json
import unittest
from probe_missing_harnesses import Fixture, MODEL, MARKER, completion, claude_stream


class TransportQualificationTests(unittest.TestCase):
    def test_protocol_and_cap(self):
        for arm, path in [('codex', '/v1/responses'), ('claude', '/v1/messages?beta=true')]:
            fixture = Fixture(arm)
            try:
                self.assertEqual(fixture.reply(path, dict(model='wrong', stream=True))[0], 400)
                self.assertEqual(fixture.reply(path, dict(model=MODEL, stream=False))[0], 400)
                self.assertEqual(fixture.reply('/wrong', dict(model=MODEL, stream=True))[0], 400)
                self.assertEqual(fixture.reply(path, dict(model=MODEL, stream=True))[0], 200)
                self.assertEqual(fixture.reply(path, dict(model=MODEL, stream=True))[0], 429)
            finally:
                fixture.server_close()

    def test_marker_in_an_error_or_incomplete_stream_is_not_success(self):
        for arm in ['codex', 'claude']:
            self.assertFalse(completion(arm, MARKER.encode()))
            self.assertFalse(completion(arm, json.dumps(dict(type='error', result=MARKER)).encode()))
        result=dict(type='result', is_error=False, result=MARKER)
        self.assertTrue(completion('claude', json.dumps(result).encode()))
        self.assertFalse(completion('claude', json.dumps(result|dict(is_error=True)).encode()))
        self.assertFalse(completion('claude', (json.dumps(result)+'\n'+json.dumps(result)).encode()))
        stream='\n'.join(map(json.dumps,[dict(type='item.completed',item=dict(type='agent_message',text=MARKER)),dict(type='turn.completed',usage={})])).encode()
        self.assertTrue(completion('codex',stream))
        self.assertFalse(completion('codex',stream+b'\n'+json.dumps(dict(type='item.completed',item=dict(type='command_execution'))).encode()))

    def test_tool_fixture_requires_actual_read_result_and_uses_tool_stop_reason(self):
        from pathlib import Path
        fixture = Fixture('claude', Path('/synthetic'))
        try:
            status, stream = fixture.reply('/v1/messages', dict(model=MODEL, stream=True, tools=[{'name':'Read'},{'name':'Bash'}]))
            self.assertEqual(status, 200)
            frames = [json.loads(line[6:]) for line in stream.decode().splitlines() if line.startswith('data: ')]
            self.assertEqual(frames[-2]['delta']['stop_reason'], 'tool_use')
            self.assertEqual(frames[1]['content_block']['name'], 'Read')
            status, _ = fixture.reply('/v1/messages', dict(model=MODEL, stream=True, messages=[]))
            self.assertEqual(status, 400)
        finally:
            fixture.server_close()
