"""Actual daemon settlement, fixtures only: native counters, no model inference."""
import json
import subprocess
import unittest
import test_native_daemon as daemon


class NativeDaemonBudgetSettlementTests(unittest.TestCase):
    setUp=daemon.NativeDaemonTests.setUp
    stop_all=daemon.NativeDaemonTests.stop_all
    enqueue=daemon.NativeDaemonTests.enqueue
    state=daemon.NativeDaemonTests.state
    launch=daemon.NativeDaemonTests.launch

    def until(self,condition,seconds=12):
        def checked():
            process=self.processes[-1]
            if process.poll() is not None and process.returncode!=0:
                _,stderr=process.communicate(timeout=3);self.fail(stderr.decode(errors='replace'))
            return condition()
        return daemon.NativeDaemonTests.until(self,checked,seconds)

    def config(self,**extra):
        path=self.base/'budget.json'
        path.write_text(json.dumps(dict(max_requests=4,daemon_max_requests=6,**extra)))
        return path

    def stop(self,process):
        process.terminate();stdout,stderr=process.communicate(timeout=8)
        self.assertEqual(process.returncode,0,stderr)
        return stdout

    def test_completed_native_calls_return_unused_allowance_once_across_restart(self):
        config=self.config()
        # A model response cannot choose its own settlement counters.
        self.fixture.write_text(json.dumps([{'role':'assistant','content':'{"main_calls":0,"unused_refunded":4}'}]))
        for name in ('one','two','three','pending'):self.enqueue(name).check_returncode()
        first=self.launch(['--config',str(config)])
        self.until(lambda:self.state().get('request_budget',{}).get('status')=='exhausted',seconds=20)
        state=self.state();self.assertEqual([job['status'] for job in state['jobs']],['returned']*3+['queued'])
        budget=state['request_budget']
        self.assertEqual({key:budget[key] for key in ('version','reserved','granted','refunded','settled_calls')},
            dict(version=2,reserved=3,granted=12,refunded=9,settled_calls=3))
        for job in state['jobs'][:3]:
            self.assertEqual(job['request_settlement'],dict(main_calls=1,decision_calls=0,unused_refunded=3,source='native_provider_counters'))
        self.assertNotIn('request_settlement',state['jobs'][-1])
        self.stop(first)
        second=self.launch(['--config',str(config),'--daemon-wakes','1'])
        _,stderr=second.communicate(timeout=10);self.assertEqual(second.returncode,0,stderr)
        self.assertEqual(self.state()['request_budget'],budget)
        status=subprocess.run([str(daemon.BIN),'queue',str(self.queue),'status'],env=self.env,capture_output=True,timeout=10)
        self.assertEqual(status.returncode,0,status.stderr)
        self.assertEqual(json.loads(status.stdout)['jobs'][0]['request_settlement']['main_calls'],1)

    def test_decision_and_main_calls_are_settled_and_archival_does_not_reset_ledger(self):
        config=self.base/'decision.json'
        config.write_text(json.dumps(dict(max_requests=4,daemon_max_requests=14,
            elastic=dict(decision=dict(max_calls=3,models={'cheap':'https://127.0.0.1:9/decide'})))))
        plugin=self.base/'decision.lua';plugin.write_text("host.decide({model='cheap'})")
        self.fixture.write_text(json.dumps([dict(answers=['yes'],usage=dict(input_tokens=1)),dict(role='assistant',content='done')]))
        self.enqueue('one').check_returncode()
        first=self.launch(['--config',str(config),'--plugin',str(plugin)])
        self.until(lambda:self.state()['jobs'][0]['status']=='returned')
        state=self.state();self.assertEqual(state['jobs'][0]['request_settlement'],dict(main_calls=1,decision_calls=1,unused_refunded=5,source='native_provider_counters'))
        self.assertEqual(state['request_budget']['reserved'],2)
        self.assertEqual(state['request_budget']['settled_calls'],2)
        self.stop(first)
        policy=self.base/'archive.lua';policy.write_text("return function(s) return {archive={'one'},delay_secs=1} end")
        self.fixture.write_text('[]')
        second=self.launch(['--config',str(config),'--plugin',str(plugin),'--daemon-policy',str(policy),'--daemon-wakes','1'])
        _,stderr=second.communicate(timeout=10);self.assertEqual(second.returncode,0,stderr)
        self.assertEqual(self.state()['jobs'],[])
        self.assertEqual(self.state()['request_budget'],state['request_budget'])

    def test_initialization_failure_keeps_full_reservation(self):
        config=self.base/'decision.json'
        config.write_text(json.dumps(dict(max_requests=4,daemon_max_requests=14,
            elastic=dict(decision=dict(max_calls=3,models={'cheap':'https://127.0.0.1:9/decide'})))))
        plugin=self.base/'fail.lua';plugin.write_text("host.decide({model='cheap'});error('initializer failed')")
        self.fixture.write_text(json.dumps([dict(answers=['yes'],usage=dict(input_tokens=1))]))
        self.enqueue('failed').check_returncode()
        first=self.launch(['--config',str(config),'--plugin',str(plugin)])
        self.until(lambda:self.state()['jobs'][0]['status']=='failed')
        state=self.state();self.assertNotIn('request_settlement',state['jobs'][0])
        self.assertEqual(state['request_budget']['reserved'],7)
        self.assertEqual(state['request_budget']['refunded'],0)
        self.stop(first)

    def test_changed_config_cannot_increase_effective_calls_after_claim(self):
        config=self.config();self.fixture.write_text('[]')
        first=self.launch(['--config',str(config)])
        self.until(lambda:self.state().get('root'))
        config.write_text(json.dumps(dict(max_requests=5,daemon_max_requests=6)))
        self.enqueue('changed').check_returncode()
        self.until(lambda:self.state()['jobs'][0]['status']=='failed')
        state=self.state();self.assertIn('exceeds reserved grant',state['jobs'][0]['error'])
        self.assertNotIn('request_settlement',state['jobs'][0])
        self.assertEqual(state['request_budget']['reserved'],4)
        self.assertEqual(state['request_budget']['refunded'],0)
        self.stop(first)

    def test_v1_completed_jobs_keep_their_old_reservation_on_upgrade(self):
        self.enqueue('old').check_returncode();self.enqueue('new').check_returncode()
        path=self.queue/'.hrns/queue.record';state=json.loads(path.read_text())
        state['jobs'][0].update(status='returned',response='{"main_calls":0}',request_grant=dict(main=4,decision=0))
        state['request_budget']=dict(version=1,limit=10,reserved=4,legacy_unreserved=False,
            semantics='whole_invocation_provider_call_grants_no_refund')
        path.write_text(json.dumps(state))
        config=self.base/'upgrade.json';config.write_text(json.dumps(dict(max_requests=4,daemon_max_requests=10)))
        self.fixture.write_text(json.dumps([dict(role='assistant',content='done')]))
        first=self.launch(['--config',str(config)])
        self.until(lambda:self.state()['jobs'][1]['status']=='returned')
        state=self.state();self.assertNotIn('request_settlement',state['jobs'][0])
        self.assertEqual({key:state['request_budget'][key] for key in ('version','granted','reserved','refunded','settled_calls')},
            dict(version=2,granted=8,reserved=5,refunded=3,settled_calls=1))
        self.stop(first)
