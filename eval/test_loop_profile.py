import copy
import json
import unittest

from loop_profile import profile


def response(names=(), finish=False, tokens=10):
    calls = [dict(function=dict(name=n, arguments=json.dumps(
        {'finish': 'private final text'} if n == 'plan' and finish else {}))) for n in names]
    return dict(type='assistant', message=dict(content='private text', tool_calls=calls),
                usage=dict(total_tokens=tokens), estimated_usage=False)


class LoopProfileTests(unittest.TestCase):
    def test_categories_and_totals_do_not_claim_savings(self):
        rows = [response(['plan']), response(['list', 'read']), response(['plan', 'edit']),
                response(['exec']), response(['plan'], finish=True), response()]
        result = profile(rows)
        self.assertEqual(result['tokens'], 60)
        self.assertEqual(result['categories']['plan_only']['responses'], 1)
        self.assertEqual(result['categories']['plan_finish']['responses'], 1)
        self.assertEqual(result['categories']['mixed_or_action']['responses'], 2)
        self.assertEqual(result['tool_calls']['plan'], 3)
        self.assertNotIn('private', json.dumps(result))

    def test_unmeasured_usage_is_not_silently_dropped(self):
        for change in [{'estimated_usage': True}, {'usage': {}}, {'estimated_usage': None}]:
            row = response(['plan'])
            row.update(change)
            result = profile([response(), row])
            self.assertFalse(result['tokens_measured'])
            self.assertIsNone(result['tokens'])
            self.assertIsNone(result['categories']['plan_only']['tokens'])

    def test_bad_records_and_usage_rejected(self):
        original = response(['plan'])
        bad = [None, {}, dict(type='assistant', message=None)]
        for value in [True, -1, 1.5, '10']:
            row = copy.deepcopy(original)
            row['usage']['total_tokens'] = value
            bad.append(row)
        for value in ['oops', [{}], [dict(function=dict(name='plan', arguments='[]'))]]:
            row = copy.deepcopy(original)
            row['message']['tool_calls'] = value
            bad.append(row)
        for row in bad:
            with self.subTest(row=row), self.assertRaises(ValueError):
                profile([row])

    def test_unknown_names_are_redacted_and_no_completion_claim(self):
        result = profile([response(['secret-plugin-name']), response(['plan'], finish=True)])
        self.assertEqual(result['tool_calls'], {'other': 1, 'plan': 1})
        self.assertNotIn('secret-plugin-name', json.dumps(result))
        self.assertNotIn('passed', result)
        self.assertIsNone(profile([])['tokens'])
        self.assertFalse(profile([])['tokens_measured'])

    def test_null_calls_and_non_assistant_events(self):
        row = response()
        row['message']['tool_calls'] = None
        result = profile([dict(type='tool_end', result='private'), row])
        self.assertEqual(result['assistant_responses'], 1)
        self.assertEqual(result['responses'][0]['kind'], 'message')


if __name__ == '__main__':
    unittest.main()
