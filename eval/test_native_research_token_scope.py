"""Actual parent/research loops must use child-interval native usage, not parent totals."""
import json
import unittest
import test_native_decision_authority as direct


def tool(name, arguments, identity, tokens):
    return dict(choices=[dict(message=dict(role='assistant', tool_calls=[dict(id=identity, type='function',
        function=dict(name=name, arguments=json.dumps(arguments)))]), finish_reason='tool_calls')],
        usage=dict(total_tokens=tokens))


def answer(text='PARENT DONE', tokens=1):
    return dict(choices=[dict(message=dict(role='assistant', content=text), finish_reason='stop')],
                usage=dict(total_tokens=tokens))


class NativeResearchTokenScopeTests(unittest.TestCase):
    setUp = direct.NativeDecisionAuthorityTests.setUp
    invoke = direct.NativeDecisionAuthorityTests.invoke

    def events(self, session):
        return [json.loads(line) for line in (self.root / f'.hrns/{session}.jsonl').read_text().splitlines()]

    def run_research(self, limit, responses, config=None, source=''):
        (self.root / 'input.txt').write_text('Observed input.\n')
        values = dict(max_requests=10, max_total_tokens=10000, subagent_turns=8)
        values.update(config or {})
        first = tool('subagent', dict(task='Read input and return findings.', max_tokens=limit), 'research', 100)
        return self.invoke(source, values, [first, *responses], ['--extensions', 'subagent', '-p', 'Research then report.'])

    def test_parent_spend_is_not_charged_again_to_child_soft_allowance(self):
        result = self.run_research(20, [tool('read', {'path': 'input.txt'}, f'read-{i}', 8) for i in range(3)] + [answer()])
        self.assertEqual(result.returncode, 0, result.stderr)
        child = self.events('main-child-1'); parent = self.events('main')
        stop = next(row for row in child if row['type'] == 'subagent_token_limit')
        facts = dict(child_requests=sum(row['type'] == 'assistant' for row in child),
                     child_tokens=stop['tokens'], parent_requests=sum(row['type'] == 'assistant' for row in parent))
        self.assertEqual(facts, dict(child_requests=3, child_tokens=24, parent_requests=2))
        self.assertEqual(stop['tokens_scope'], 'worker_process_delta')
        self.assertEqual(stop['worker_tokens_start'], 100)
        self.assertIn(b'PARENT DONE', result.stdout)

    def test_decision_calls_during_child_are_included_in_child_interval(self):
        source = """
hrns.on('after_response',function(state,response)
  if state.depth==1 then host.decide({model='synthetic',state={},questions={}}) end
end)
"""
        responses = [tool('read', {'path': 'input.txt'}, 'read-1', 4), dict(answers={}, usage=dict(total_tokens=4)),
                     tool('read', {'path': 'input.txt'}, 'read-2', 4), dict(answers={}, usage=dict(total_tokens=4)), answer()]
        result = self.run_research(12, responses, dict(elastic={'decision': {'max_calls': 2,
            'models': {'synthetic': 'https://example.invalid/decide'}}}), source)
        self.assertEqual(result.returncode, 0, result.stderr)
        child = self.events('main-child-1')
        stop = next(row for row in child if row['type'] == 'subagent_token_limit')
        self.assertEqual(sum(row['type'] == 'assistant' for row in child), 2)
        self.assertEqual(stop['tokens'], 16)
        self.assertEqual(stop['worker_tokens_start'], 100)
        self.assertFalse(stop['estimated_total_tokens'])
        self.assertIn(b'PARENT DONE', result.stdout)

    def test_second_research_child_starts_a_new_interval_after_parent_work(self):
        responses = [tool('read', {'path': 'input.txt'}, f'first-{i}', 8) for i in range(3)]
        responses += [tool('subagent', dict(task='Research again.', max_tokens=20), 'research-2', 5)]
        responses += [tool('read', {'path': 'input.txt'}, f'second-{i}', 8) for i in range(3)]
        responses += [answer()]
        result = self.run_research(20, responses)
        self.assertEqual(result.returncode, 0, result.stderr)
        for session, baseline in [('main-child-1', 100), ('main-child-2', 129)]:
            events = self.events(session)
            stop = next(row for row in events if row['type'] == 'subagent_token_limit')
            self.assertEqual(sum(row['type'] == 'assistant' for row in events), 3)
            self.assertEqual(stop['tokens'], 24)
            self.assertEqual(stop['worker_tokens_start'], baseline)
        parent = [row for row in self.events('main') if row['type'] == 'assistant']
        self.assertEqual(len(parent), 3)
        self.assertEqual(parent[-1]['tokens'], 154)

    def test_native_shared_threshold_still_stops_research_before_next_request(self):
        result = self.run_research(100, [tool('read', {'path': 'input.txt'}, 'read-1', 8),
            tool('read', {'path': 'input.txt'}, 'read-2', 8), answer('MUST NOT CONSUME')], dict(max_total_tokens=110))
        # The shared threshold ends with a durable partial record, not a crash.
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b'Model token budget exhausted', result.stdout)
        done = [row for row in self.events('main') if row['type'] == 'done']
        self.assertEqual([(row['status'], row['source']) for row in done], [('partial', 'budget')])
        self.assertNotIn(b'MUST NOT CONSUME', result.stdout)
        self.assertEqual(sum(row['type'] == 'assistant' for row in self.events('main-child-1')), 2)


if __name__ == '__main__':
    unittest.main()
