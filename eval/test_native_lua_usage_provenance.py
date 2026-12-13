"""Lua decisions and persisted reply/discard events retain native usage qualifiers."""
import json
import unittest
import test_native_decision_authority as direct


def response(text='Ordinary response.', usage=None, reason='stop'):
    value = dict(choices=[dict(message=dict(role='assistant', content=text), finish_reason=reason)])
    if usage is not None:
        value['usage'] = usage
    return value


class NativeLuaUsageProvenanceTests(unittest.TestCase):
    setUp = direct.NativeDecisionAuthorityTests.setUp
    invoke = direct.NativeDecisionAuthorityTests.invoke

    def events(self):
        return [json.loads(line) for line in (self.root / '.hrns/main.jsonl').read_text().splitlines()]

    def assert_qualifiers(self, value, current, cumulative, overflow=False):
        self.assertIs(value['estimated_usage'], current)
        self.assertIs(value['estimated_total_tokens'], cumulative)
        self.assertIs(value['cumulative_token_overflow'], overflow)

    def test_chat_decision_log_labels_worker_cumulative_estimated_tokens(self):
        source = '''
local chosen,record=hrns.decide({question='Choose.',options={{id='left'},{id='right'}}})
assert(chosen=='left' and hrns.decision.log[1]==record)
host.write('decision-log.json',hrns.encode(record))
'''
        result = self.invoke(source, {}, [response('left'), response(usage={'total_tokens': 1})],
                             ['--extensions', 'decide', '-p', 'Return once.'])
        self.assertEqual(result.returncode, 0, result.stderr)
        record = json.loads((self.root / 'decision-log.json').read_text())
        self.assertEqual(record['tokens_scope'], 'worker_process')
        self.assertGreater(record['tokens'], 0)
        self.assert_qualifiers(record, True, True)
        event = next(row for row in self.events() if row['type'] == 'assistant')
        self.assert_qualifiers(event, False, True)

    def test_clef_log_labels_call_usage_and_retains_cumulative_decision_tokens(self):
        source = '''
local answers,record=hrns.clef({question='Choose.'},{choice={type='choice',criteria={left='Left',right='Right'}}},'synthetic')
assert(answers.choice=='left' and hrns.decision.log[1]==record)
host.write('decision-log.json',hrns.encode(record))
'''
        config = dict(elastic={'decision': {'max_calls': 1, 'models': {'synthetic': 'https://example.invalid/decide'}}})
        result = self.invoke(source, config, [dict(answers={'choice': 'left'}, usage=dict(total_tokens=2,
            input_tokens=250, output_tokens=150)), response(usage={'total_tokens': 1})],
            ['--extensions', 'decide', '-p', 'Return once.'])
        self.assertEqual(result.returncode, 0, result.stderr)
        record = json.loads((self.root / 'decision-log.json').read_text())
        self.assertEqual(record['tokens_scope'], 'decision_call')
        self.assertEqual(record['tokens'], 400)
        self.assertEqual(record['decision_tokens'], 400)
        self.assert_qualifiers(record, True, True)
        event = next(row for row in self.events() if row['type'] == 'assistant')
        self.assertEqual(event['tokens'], 401)
        self.assert_qualifiers(event, False, True)

    def test_assistant_event_retains_cumulative_arithmetic_overflow(self):
        source = "host.complete({messages={{role='user',content='Warmup.'}}})"
        result = self.invoke(source, {}, [response('Warmup.', {'total_tokens': 1}),
            response('Overflow retained.', {'total_tokens': 2**64 - 1})], ['-p', 'Return once.'])
        self.assertEqual(result.returncode, 0, result.stderr)
        event = next(row for row in self.events() if row['type'] == 'assistant')
        self.assert_qualifiers(event, False, True, True)

    def discarded(self, kind, text, reason, source=''):
        result = self.invoke(source, {}, [response(text, reason=reason), response(usage={'total_tokens': 1})],
                             ['-p', 'Return once.'])
        self.assertEqual(result.returncode, 0, result.stderr)
        events = self.events()
        event = next(row for row in events if row['type'] == kind)
        self.assert_qualifiers(event, True, True)
        self.assert_qualifiers(next(row for row in events if row['type'] == 'assistant'), False, True)

    def test_discarded_length_reply_retains_estimate_flags(self):
        self.discarded('cut_reply_discarded', 'Cut reply.', 'length')

    def test_length_retry_event_retains_estimate_flags(self):
        self.discarded('length_retry', 'Cut reply.', 'length', "hrns.on('on_length',function() return true end)")

    def test_oversized_discard_event_retains_estimate_flags(self):
        self.discarded('oversized_reply_discarded', 'x' * 30000, 'stop')


if __name__ == '__main__':
    unittest.main()
