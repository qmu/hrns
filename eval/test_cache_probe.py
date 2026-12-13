"""Offline tests for the cache probe, against a local fake server only."""
import copy
import http.server
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest

import cache_probe as probe

PLAN_PATH = Path(__file__).parent / 'evidence/cache-probe-1-plan.json'
TOKEN = 'test-token-not-a-secret'


class Fake(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        server = self.server
        server.seen.append(dict(body=data, affinity=self.headers.get('x-session-affinity'),
                                auth=self.headers.get('Authorization')))
        status = server.statuses.pop(0) if server.statuses else 200
        self.send_response(status)
        self.end_headers()
        if status != 200:
            self.wfile.write(json.dumps({'echo': TOKEN}).encode())
            return
        usage = dict(server.usage)
        for chunk in ({'choices': [{'delta': {'content': 'ok'}}]}, {'choices': [], 'usage': usage}):
            self.wfile.write(f'data: {json.dumps(chunk)}\n\n'.encode())
        self.wfile.write(b'data: [DONE]\n\n')

    def log_message(self, *_):
        pass


class Probe(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads(PLAN_PATH.read_text())
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Fake)
        self.server.seen, self.server.statuses = [], []
        self.server.usage = {'prompt_tokens': 100, 'completion_tokens': 2, 'prompt_tokens_details': {'cached_tokens': 60}}
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.endpoint = f'http://127.0.0.1:{self.server.server_port}/chat/completions'

    def small(self, turns=2):
        plan = copy.deepcopy(self.plan)
        plan['transcript']['turns'] = turns
        plan['ceilings'] = probe.ceilings(plan)
        return plan

    def test_plan_is_bounded_and_matches_its_transcript(self):
        self.assertEqual(self.plan['ceilings'], probe.ceilings(self.plan))
        self.assertEqual(self.plan['ceilings']['requests'], 270)
        for name in probe.SECRET_ENV:
            self.assertIn(name, self.plan['credentials_from_environment'])

    def test_stable_arms_are_prefixes_and_the_note_arm_drops_its_note(self):
        for arm, dropped in (('stable_affinity', False), ('stable_no_affinity', False), ('dropped_note_affinity', True)):
            earlier, later = (probe.messages(self.plan, arm, 1, turn) for turn in (3, 4))
            if dropped:
                self.assertEqual(earlier[:-1], later[:len(earlier) - 1])
                self.assertNotEqual(earlier[-1], later[len(earlier) - 1])
            else:
                self.assertEqual(earlier, later[:len(earlier)])

    def test_sessions_cannot_share_a_cache_and_arms_interleave(self):
        first = probe.messages(self.plan, 'stable_affinity', 1, 0)[0]['content']
        self.assertNotEqual(first, probe.messages(self.plan, 'stable_no_affinity', 1, 0)[0]['content'])
        self.assertNotEqual(first, probe.messages(self.plan, 'stable_affinity', 2, 0)[0]['content'])
        specs = list(probe.schedule(self.plan))
        self.assertEqual(len({s[0] for s in specs[:3]}), 3)
        self.assertNotEqual(specs[0][0], specs[3][0])

    def test_records_usage_and_affinity_only_where_planned(self):
        reports = []
        report = probe.run(self.small(), self.endpoint, TOKEN, lambda r: reports.append(json.dumps(r)))
        self.assertEqual(report['status'], 'completed')
        self.assertEqual(len(report['rows']), 18)
        row = report['rows'][0]
        self.assertEqual((row['input_tokens'], row['cached_tokens'], row['output_tokens'], row['status']), (100, 60, 2, 200))
        self.assertIsNone(row['cache_write_tokens'])
        self.assertIsNotNone(row['first_token_ms'])
        for seen, row in zip(self.server.seen, report['rows']):
            self.assertEqual(seen['affinity'] is None, row['arm'] == 'stable_no_affinity')
            self.assertEqual(seen['body']['max_tokens'], self.plan['max_output_tokens'])
        self.assertNotIn(TOKEN, reports[-1])

    def test_missing_cache_counts_stay_null(self):
        self.server.usage = {'prompt_tokens': 100}
        row = probe.run(self.small(), self.endpoint, TOKEN, lambda _: None)['rows'][0]
        self.assertIsNone(row['cached_tokens'])
        self.assertIsNone(row['output_tokens'])

    def test_rate_limit_stops_at_once_and_is_kept(self):
        self.server.statuses = [200, 429]
        report = probe.run(self.small(), self.endpoint, TOKEN, lambda _: None)
        self.assertEqual((report['status'], report['stop_reason']), ('stopped', 'rate_limited'))
        self.assertEqual(len(self.server.seen), 2)
        self.assertEqual(report['rows'][1]['status'], 429)
        self.assertNotIn(TOKEN, json.dumps(report))

    def test_failures_are_kept_without_retry_and_repeated_failures_stop(self):
        self.server.statuses = [500] * 50
        report = probe.run(self.small(), self.endpoint, TOKEN, lambda _: None)
        limit = self.plan['stop_after_consecutive_failures']
        self.assertEqual(report['stop_reason'], 'consecutive_failures')
        self.assertEqual(len(self.server.seen), limit)
        self.assertEqual(len(report['rows']), limit)

    def test_transport_failure_keeps_only_its_class(self):
        report = probe.run(self.small(), 'http://127.0.0.1:9/none', TOKEN, lambda _: None)
        self.assertEqual(report['rows'][0]['error'], 'ConnectionRefusedError')
        self.assertIsNone(report['rows'][0]['status'])

    def test_token_ceiling_stops_before_sending(self):
        plan = self.small()
        plan['ceilings']['input_tokens'] = 0
        plan['ceilings']['output_tokens'] = 0
        report = probe.run(plan, self.endpoint, TOKEN, lambda _: None)
        self.assertEqual(report['stop_reason'], 'token_ceiling')
        self.assertEqual(self.server.seen, [])

    def test_refuses_unpushed_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            run = lambda *a: subprocess.run(['git', *a], cwd=root, check=True, capture_output=True)  # noqa: E731
            run('init', '-q', '-b', 'main')
            path = root / 'plan.json'
            path.write_text('{}')
            run('add', '.')
            run('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qm', 'x')
            self.assertFalse(probe.pushed(path, root))  # no upstream
            run('remote', 'add', 'origin', str(root))
            run('update-ref', 'refs/remotes/origin/main', 'HEAD')
            run('branch', '--set-upstream-to=origin/main', 'main')
            self.assertTrue(probe.pushed(path, root))
            path.write_text('{"changed":true}')
            self.assertFalse(probe.pushed(path, root))


if __name__ == '__main__':
    unittest.main()
