"""Native goal owner + existing shared wallet; local scripted upstream only."""
import json
import os
import shutil
import sqlite3
from pathlib import Path
import tempfile
import threading
import time
import unittest
from gateway import Gateway
from native_queue import NativeQueueGoal
from unix_gateway import UnixGateway
from native_upstream import ResponseUpstream

ROOT = Path(__file__).resolve().parents[2]
BINARY = ROOT / 'target/debug/hrns'


class NativeQueueWallet(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='hrns-native-wallet-', dir='/tmp')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.addCleanup(self.persist_records)
        self.calls = []
        self.prices = dict(input=1000000, cached=100000, cache_write=2000000, output=4000000)
        self.campaign = dict(tokens=1000, micro_usd=10000, requests=3)
        self.per_run = dict(tokens=1000, micro_usd=10000, requests=3)
        self.servers = []
        self.addCleanup(self.close_servers)

    def close_servers(self):
        for server in reversed(self.servers):
            if isinstance(server, Gateway): self.assertTrue(server.seal_and_drain(3))
            server.shutdown(); server.server_close()

    def persist_records(self):
        selected = os.environ.get('HRNS_NATIVE_QUEUE_EVIDENCE')
        if not selected: return
        out = Path(selected).resolve() / self._testMethodName
        out.mkdir(parents=True, exist_ok=False)
        for path in self.root.rglob('*'):
            if not path.is_file(): continue
            relative = path.relative_to(self.root)
            if relative.parts[0].startswith('gateway-') and path.name != 'owner.lock' or (
                relative.parts[0].startswith('candidate-') and (len(relative.parts) == 2 or
                relative.parts[1:] == ('queue', '.hrns', 'queue.record'))):
                target = out / relative; target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, target)
        database = self.root / 'wallet.sqlite'
        if database.exists():
            db = sqlite3.connect('file:' + str(database) + '?mode=ro', uri=True)
            db.row_factory = sqlite3.Row
            try:
                rows = {table: [dict(row) for row in db.execute('SELECT * FROM ' + table)]
                        for table in ('config', 'halted', 'requests')}
                (out / 'wallet.json').write_text(json.dumps(rows, indent=2))
            finally: db.close()

    def gateway(self, run, unknown=False, native=False, finish=True, waiting=False):
        calls = []
        def upstream(path, body):
            self.calls.append((run, body)); calls.append(body)
            item = dict(id='work', description='Retain and verify work.', status='pending' if len(calls) == 1 else 'done')
            if len(calls) > 1: item['evidence'] = 'Synthetic verification.'
            args = dict(items=[item])
            if len(calls) > 1 and finish: args['finish'] = 'Synthetic result.'
            tool_name='plan'
            if waiting and len(calls)>1:
                tool_name='goal';args=dict(next_status='waiting',reason='Verified synthetic work; waiting for an external event.',wait_seconds=60,finish=True)
            response = dict(model='scripted', choices=[dict(finish_reason='tool_calls', message=dict(role='assistant',
                tool_calls=[dict(id='plan', type='function', function=dict(name=tool_name, arguments=json.dumps(args)))]))])
            if native:
                output = [dict(type='reasoning', id='rs_fixture', summary=[], encrypted_content='OPAQUE_NATIVE_QUEUE_FIXTURE'),
                    dict(type='function_call', id='fc_' + str(len(calls)), call_id='plan_' + str(len(calls)),
                         name=tool_name, namespace='hrns', arguments=json.dumps(args), status='completed')]
                response = dict(id='resp_' + str(len(calls)), object='response', model='gpt-6-luna',
                    status='completed', output=output, usage=dict(input_tokens=5, output_tokens=10, total_tokens=15))
            elif not unknown: response['usage'] = dict(prompt_tokens=5, completion_tokens=10, total_tokens=15)
            return 200, 'application/json', json.dumps(response).encode()
        if native:
            scripted = upstream
            class Transport:
                def complete(self, body): return json.loads(scripted('/v1/responses', body)[2])
            upstream = ResponseUpstream(Transport(), 'gpt-6-luna', 'low', 16, flat_tools=False)
        server = Gateway(self.root / ('gateway-' + run), self.root / 'wallet.sqlite', self.prices,
            self.campaign, self.per_run, run,
            'gpt-6-luna' if native else 'scripted', 100, 16, upstream)
        threading.Thread(target=server.serve_forever, daemon=True).start(); self.servers.append(server)
        return server

    def candidate(self, run, server, native_socket=None, max_iterations=5):
        workspace = self.root / ('workspace-' + run); workspace.mkdir()
        candidate = NativeQueueGoal(BINARY, workspace, self.root / ('candidate-' + run),
            f'http://127.0.0.1:{server.server_port}/v1', 'gpt-6-luna' if native_socket else 'scripted', worker_requests=1,
            worker_tokens=1000, max_output=16, native_socket=native_socket)
        self.addCleanup(candidate.stop)
        candidate.start('Keep this objective and verify work.', dict(max_iterations=max_iterations, max_requests=5,
            token_threshold=5000, deadline=int(time.time()) + 120, iteration_seconds=60))
        return candidate

    def test_checkpoint_observer_accepts_native_wait_after_multiple_work_quanta(self):
        gateway=self.gateway('checkpoint',waiting=True)
        candidate=self.candidate('checkpoint',gateway)
        observation=candidate.wait_checkpoint(15,minimum_revision=2)
        self.assertEqual(observation['kind'],'settled_waiting')
        self.assertEqual(observation['quiescence'],'not_established')
        job=observation['job']
        self.assertEqual(job['goal_progress']['iterations'],2)
        self.assertEqual(job['goal_progress']['revision'],2)
        self.assertEqual(job['goal_progress']['usage']['tokens'],30)
        self.assertEqual(len(self.calls),2)
        self.assertIsNone(candidate.process.poll(),'observation must not stop the owner')
        self.assertEqual(sum(m.get('role')=='user' and m.get('content')=='Keep this objective and verify work.'
            for m in self.calls[-1][1]['messages']),1)
        from checkpoint import Changed
        from unittest.mock import Mock
        executor=Mock()  # This fixture issues only plan/goal bookkeeping, no commands.
        with self.assertRaises(Changed):
            candidate.capture_waiting(observation,self.root/'active-capture',executor=executor,wallet_factory=gateway.wallet)
        candidate.stop()
        (candidate.workspace/'proof.txt').write_text('SYNTHETIC_CAPTURE_BYTES')
        manifest=candidate.capture_waiting(observation,self.root/'settled-capture',executor=executor,wallet_factory=gateway.wallet)
        self.assertEqual((self.root/'settled-capture/workspace/proof.txt').read_text(),'SYNTHETIC_CAPTURE_BYTES')
        self.assertEqual(manifest['native_quiescence']['revision'],2)
        self.assertEqual(manifest['native_quiescence']['acceptance'],'not_assessed')
        self.assertEqual(manifest['native_quiescence']['wallet_totals']['requests'],2)
        (candidate.private/'waiting-capture-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
        changed=json.loads(json.dumps(observation));changed['job']['goal_progress']['revision']=3
        with self.assertRaises(Changed):
            candidate.capture_waiting(changed,self.root/'stale-capture',executor=executor,wallet_factory=gateway.wallet)
        wallet=Mock();wallet.db.execute.return_value.fetchone.return_value=('unsettled',)
        with self.assertRaises(Changed):
            candidate.capture_waiting(observation,self.root/'unknown-capture',executor=executor,wallet_factory=lambda:wallet)
        wallet.close.assert_called_once()
        halted=Mock();halted.db.execute.return_value.fetchone.side_effect=[None,('halted',)]
        with self.assertRaises(Changed):
            candidate.capture_waiting(observation,self.root/'halted-capture',executor=executor,wallet_factory=lambda:halted)
        halted.close.assert_called_once()
        from unittest.mock import patch
        terminal=json.loads(json.dumps(observation));terminal['job']['status']='returned'
        with patch.object(candidate,'observe',return_value=terminal['job']):
            with self.assertRaises(Changed):
                candidate.capture_waiting(terminal,self.root/'terminal-as-wait',executor=executor,wallet_factory=gateway.wallet)
        self.assertEqual(len(self.calls),2,'capture must not buy or replay model work')

    def test_native_quanta_and_two_runs_share_one_campaign_wallet(self):
        first_gateway = self.gateway('first')
        first = self.candidate('first', first_gateway)
        job = first.wait(15); first.stop()
        self.assertEqual(job['goal_progress']['status'], 'claimed_completed')
        self.assertEqual(job['goal_progress']['iterations'], 2)
        self.assertEqual(job['usage']['requests'], 2)
        self.assertEqual(job['usage']['tokens'], 30)
        second_gateway = self.gateway('second')
        second = self.candidate('second', second_gateway)
        stopped = second.wait(15); second.stop()
        self.assertIn(stopped['goal_progress']['status'], ('unknown', 'blocked'))
        self.assertEqual(len(self.calls), 3)
        wallet = second_gateway.wallet()
        try: self.assertEqual(wallet.totals(), dict(tokens=45, micro_usd=135, requests=3))
        finally: wallet.close()
        with self.assertRaises(FileExistsError): first.start('Never replay', {})

    def test_missing_upstream_usage_retains_reservation_and_stops_every_run(self):
        first_gateway = self.gateway('uncertain', unknown=True)
        first = self.candidate('uncertain', first_gateway)
        stopped = first.wait(15); first.stop()
        self.assertIn(stopped['goal_progress']['status'], ('unknown', 'blocked'))
        second_gateway = self.gateway('later')
        second = self.candidate('later', second_gateway)
        stopped = second.wait(15); second.stop()
        self.assertIn(stopped['goal_progress']['status'], ('unknown', 'blocked'))
        self.assertEqual(len(self.calls), 1)
        wallet = second_gateway.wallet()
        try:
            self.assertEqual(wallet.totals()['requests'], 1)
            self.assertEqual(wallet.totals()['tokens'], 116)
            self.assertTrue(wallet.db.execute('SELECT reason FROM halted').fetchone())
        finally: wallet.close()

    def test_native_responses_bridge_preserves_reasoning_across_product_owned_quanta(self):
        gateway = self.gateway('native', native=True)
        front = UnixGateway(self.root / 'budget.sock', gateway)
        threading.Thread(target=front.serve_forever, daemon=True).start(); self.servers.append(front)
        candidate = self.candidate('native', gateway, front.path, max_iterations=2)
        job = candidate.wait(15); candidate.stop()
        self.assertEqual(job['goal_progress']['status'], 'claimed_completed')
        self.assertEqual(job['goal_progress']['iterations'], 2)
        self.assertEqual(job['usage']['tokens'], 30)
        self.assertEqual(len(self.calls), 2)
        first_input = json.dumps(self.calls[0][1]['input'])
        last_input = json.dumps(self.calls[1][1]['input'])
        self.assertIn('iteration 1; 1 future iterations remain', first_input)
        self.assertIn('iteration 2; 0 future iterations remain', last_input)
        self.assertIn('final admitted iteration', last_input)
        self.assertTrue(any(item.get('type') == 'reasoning' and item.get('encrypted_content') ==
            'OPAQUE_NATIVE_QUEUE_FIXTURE' for item in self.calls[1][1]['input']))
        wallet = gateway.wallet()
        try: self.assertEqual(wallet.totals(), dict(tokens=30, micro_usd=90, requests=2))
        finally: wallet.close()

    def test_run_cap_is_not_replenished_by_quanta_and_does_not_halt_other_runs(self):
        self.campaign['requests'] = 5; self.per_run['requests'] = 2
        limited_gateway = self.gateway('limited', finish=False)
        limited = self.candidate('limited', limited_gateway)
        stopped = limited.wait(15); limited.stop()
        self.assertIn(stopped['goal_progress']['status'], ('unknown', 'blocked'))
        self.assertEqual(len(self.calls), 2)
        other_gateway = self.gateway('other')
        other = self.candidate('other', other_gateway)
        completed = other.wait(15); other.stop()
        self.assertEqual(completed['goal_progress']['status'], 'claimed_completed')
        self.assertEqual(len(self.calls), 4)
        wallet = other_gateway.wallet()
        try:
            self.assertEqual(wallet.totals('limited')['requests'], 2)
            self.assertEqual(wallet.totals('other')['requests'], 2)
            self.assertFalse(wallet.db.execute('SELECT reason FROM halted').fetchone())
        finally: wallet.close()

    def test_transport_rejects_remote_routes_and_unbounded_observation(self):
        workspace = self.root / 'workspace'; workspace.mkdir()
        args = dict(worker_requests=1, worker_tokens=1000, max_output=16)
        for endpoint in ('https://api.example.invalid/v1', 'http://localhost/v1', 'http://user@127.0.0.1/v1'):
            with self.assertRaises(ValueError):
                NativeQueueGoal(BINARY, workspace, self.root / 'not-created', endpoint, 'scripted', **args)
        self.assertFalse((self.root / 'not-created').exists())
        transport = NativeQueueGoal(BINARY, workspace, self.root / 'valid', 'http://127.0.0.1:1/v1', 'scripted', **args)
        for duration in (float('inf'), float('nan'), -1, 0, True):
            with self.assertRaises(ValueError): transport.wait(duration)
        self.assertIsNone(transport.process)
