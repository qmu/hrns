"""Synthetic native usage overflow must remain blocked across owner restart."""
import json
import subprocess
import unittest
import test_native_daemon as daemon


class NativeAccountingFaultTests(unittest.TestCase):
    setUp = daemon.NativeDaemonTests.setUp
    stop_all = daemon.NativeDaemonTests.stop_all
    enqueue = daemon.NativeDaemonTests.enqueue
    state = daemon.NativeDaemonTests.state
    launch = daemon.NativeDaemonTests.launch

    def until(self, condition, seconds=15):
        def checked():
            process = self.processes[-1]
            if process.poll() is not None and process.returncode != 0:
                _, error = process.communicate(timeout=3)
                self.fail(error.decode(errors='replace'))
            return condition()
        return daemon.NativeDaemonTests.until(self, checked, seconds)

    def test_overflow_completion_retains_results_and_blocks_after_archive_restart(self):
        config = self.base / 'config.json'
        config.write_text(json.dumps(dict(max_requests=3, max_total_tokens=4000)))
        plugin = self.base / 'warmup.lua'
        plugin.write_text("""
local ok,n=pcall(host.read,'initializer-count.txt');n=ok and tonumber(n) or 0
host.write('initializer-count.txt',tostring(n+1))
if n>0 then host.complete({messages={{role='user',content='Synthetic warmup.'}}}) end
""")
        def response(count):
            return dict(choices=[dict(message=dict(role='assistant', content='Synthetic result.'))],
                        usage=dict(total_tokens=count))
        self.fixture.write_text(json.dumps([response(1), response(2**64-1)]))
        for name in ['one', 'two', 'pending']:
            self.enqueue(name).check_returncode()
        first = self.launch(['--config', str(config), '--plugin', str(plugin)])
        self.until(lambda: len(self.state()['jobs']) == 3 and self.state()['jobs'][1]['status'] in ('returned', 'failed'))
        state = self.state()
        self.assertEqual(state['accounting_fault'], dict(version=1, kind='counter_overflow', scope='token_settlement'))
        self.assertEqual(state['token_budget']['status'], 'accounting_blocked')
        self.assertEqual(state['token_budget']['reserved'], 4001)
        self.assertEqual(state['usage_totals']['tokens'], 1)
        self.assertTrue(state['usage_totals']['historical_unknown'])
        self.assertEqual(state['jobs'][1]['usage']['tokens'], 2**64-1)
        self.assertTrue(state['jobs'][1]['usage']['estimated'])
        self.assertTrue(state['jobs'][1]['usage']['cumulative_token_overflow'])
        self.assertEqual(state['jobs'][2]['status'], 'queued')
        self.assertEqual((self.root / 'initializer-count.txt').read_text(), '2')
        first.terminate(); _, error = first.communicate(timeout=8)
        self.assertEqual(first.returncode, 0, error)
        # Archival must preserve the root fault, even after the large receipt
        # leaves the active job list. A policy can still perform housekeeping.
        policy = self.base / 'archive.lua'
        policy.write_text("return function(s) return {archive={'one','two'},delay_secs=1} end")
        second = self.launch(['--config', str(config), '--plugin', str(plugin),
                              '--daemon-policy', str(policy), '--daemon-wakes', '1'])
        _, error = second.communicate(timeout=15)
        self.assertEqual(second.returncode, 0, error)
        state = self.state()
        self.assertEqual([job['id'] for job in state['jobs']], ['pending'])
        self.assertEqual(state['accounting_fault']['scope'], 'token_settlement')
        third = self.launch(['--config', str(config), '--plugin', str(plugin), '--daemon-wakes', '1'])
        _, error = third.communicate(timeout=15)
        self.assertEqual(third.returncode, 0, error)
        self.assertEqual(self.state()['jobs'][0]['status'], 'queued')
        self.assertEqual((self.root / 'initializer-count.txt').read_text(), '2')
        self.assertEqual(self.state()['accounting_fault'], state['accounting_fault'])


if __name__ == '__main__':
    unittest.main()
