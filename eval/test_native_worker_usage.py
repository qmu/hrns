"""Native decision consistency and worker usage provenance; fixtures only."""
import json
import unittest
import test_native_daemon as daemon
import test_native_decision_authority as direct


class NativeWorkerUsageTests(unittest.TestCase):
    setUp = direct.NativeDecisionAuthorityTests.setUp
    invoke = direct.NativeDecisionAuthorityTests.invoke

    def test_contradictory_decision_receipt_qualifies_budget_and_blocks_next_call(self):
        source = '''
local response=host.decide({model='synthetic',state={},questions={}})
assert(response.tokens==4000 and response.estimated_usage==true)
assert(response.estimated_total_tokens==true and response.cumulative_token_overflow==false)
assert(response.usage.total_tokens==2)
local ok,e=pcall(host.decide,{model='synthetic',state={},questions={}})
assert(not ok and tostring(e):find('model token budget exhausted',1,true))
local ok2,e2=pcall(host.complete,{messages={{role='user',content='Must not consume.'}}})
assert(not ok2 and tostring(e2):find('model token budget exhausted',1,true))
local b=host.budget_status();assert(b.decision_calls==1 and b.estimated_total_tokens==true)
host.write('usage-budget.json',hrns.encode(b))
'''
        config = dict(max_total_tokens=4000, elastic={'decision': {'max_calls': 2,
            'models': {'synthetic': 'https://example.invalid/decide'}}})
        result = self.invoke(source, config, [dict(answers={}, usage=dict(total_tokens=2,
            input_tokens=2500, output_tokens=1500)), dict(role='assistant', content='Must not consume.')], ['--list-tools'])
        self.assertEqual(result.returncode, 0, result.stderr)
        budget = json.loads((self.root / 'usage-budget.json').read_text())
        self.assertEqual(budget['decision_tokens'], 4000)
        self.assertEqual(budget['token_threshold_remaining'], 0)
        self.assertFalse(budget['cumulative_token_overflow'])


class NativeDecisionReceiptQueueTests(unittest.TestCase):
    setUp = daemon.NativeDaemonTests.setUp
    stop_all = daemon.NativeDaemonTests.stop_all
    enqueue = daemon.NativeDaemonTests.enqueue
    state = daemon.NativeDaemonTests.state
    launch = daemon.NativeDaemonTests.launch

    def test_contradictory_decision_receipt_withholds_refund_on_normal_return(self):
        config = self.base / 'config.json'
        config.write_text(json.dumps(dict(max_total_tokens=4000, daemon_max_tokens=4000,
            elastic={'decision': {'max_calls': 1, 'models': {'synthetic': 'https://example.invalid/decide'}}})))
        plugin = self.base / 'decision.lua'
        plugin.write_text("host.decide({model='synthetic',state={},questions={}})")
        self.fixture.write_text(json.dumps([dict(answers={}, usage=dict(total_tokens=2,
            input_tokens=250, output_tokens=150)),
            dict(choices=[dict(message=dict(role='assistant', content='Returned.'))], usage=dict(total_tokens=1))]))
        for name in ['first', 'pending']:
            self.enqueue(name).check_returncode()
        process = self.launch(['--config', str(config), '--plugin', str(plugin), '--daemon-wakes', '1'])
        _, error = process.communicate(timeout=20)
        self.assertEqual(process.returncode, 0, error)
        state = self.state()
        self.assertEqual(state['jobs'][0]['status'], 'returned')
        self.assertEqual(state['jobs'][0]['usage']['tokens'], 401)
        self.assertTrue(state['jobs'][0]['usage']['estimated'])
        self.assertFalse(state['jobs'][0]['usage']['cumulative_token_overflow'])
        self.assertEqual(state['token_budget']['refunded'], 0)
        self.assertEqual(state['token_budget']['reserved'], 4000)
        self.assertIsNone(state['jobs'][0]['token_settlement']['measured_tokens'])
        second = self.launch(['--config', str(config), '--plugin', str(plugin), '--daemon-wakes', '1'])
        _, error = second.communicate(timeout=20)
        self.assertEqual(second.returncode, 0, error)
        self.assertEqual(self.state()['jobs'][1]['status'], 'queued')
        self.assertEqual(self.state()['token_budget']['reserved'], 4000)


if __name__ == '__main__':
    unittest.main()
