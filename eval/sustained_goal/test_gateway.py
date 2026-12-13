import json
from pathlib import Path
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from gateway import Gateway, normalized_usage
from test_adapters import responses


class WireUsage(unittest.TestCase):
    def test_cache_is_not_double_counted_in_either_wire_profile(self):
        for path, value in [('/v1/chat/completions', dict(usage=dict(prompt_tokens=20, completion_tokens=5,
                prompt_tokens_details=dict(cached_tokens=12)), choices=[dict(finish_reason='stop')])),
                ('/v1/responses', dict(status='completed', usage=dict(input_tokens=20, output_tokens=5,
                input_tokens_details=dict(cached_tokens=12))))]:
            with self.subTest(path=path):
                self.assertEqual(normalized_usage(path, 'application/json', json.dumps(value).encode()),
                                 dict(input=8, cached=12, cache_write=0, output=5))

    def test_cache_writes_are_disjoint_and_two_lifetimes_require_two_prices(self):
        data = dict(status='completed', usage=dict(input_tokens=12000, output_tokens=50,
            input_tokens_details=dict(cached_tokens=4000,cache_write_tokens=7000,
                cache_write_tokens_details=dict(ttl_30m_tokens=3000,ttl_12h_tokens=4000))))
        raw = json.dumps(data).encode()
        usage = normalized_usage('/v1/responses','application/json',raw,split_cache_lifetimes=True)
        self.assertEqual(usage,dict(input=1000,cached=4000,cache_write=3000,cache_write_12h=4000,output=50))
        self.assertEqual(sum(usage.values()),12050)
        with self.assertRaises(ValueError):
            normalized_usage('/v1/responses','application/json',raw)
        data['usage']['input_tokens_details']['cache_write_tokens_details']['ttl_12h_tokens'] = 3999
        with self.assertRaises(ValueError):
            normalized_usage('/v1/responses','application/json',json.dumps(data).encode(),True)

    def test_incomplete_or_conflicting_usage_is_not_success(self):
        for payload in [b'data: {"choices":[{"finish_reason":"stop"}]}\n\n',
                b'data: {"choices":[{"finish_reason":"stop"}],"usage":{"prompt_tokens":1,"completion_tokens":2}}\n\n'
                b'data: {"usage":{"prompt_tokens":2,"completion_tokens":2}}\n\n',
                b'data: {"choices":[{"finish_reason":"stop"}],"usage":{"prompt_tokens":1,"completion_tokens":2}}\n\n'
                b'data: {"error":{"message":"failed"}}\n\n']:
            with self.assertRaises(ValueError):
                normalized_usage('/v1/chat/completions', 'text/event-stream', payload)


class GatewayAdmission(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name); self.calls = []
        self.prices = dict(input=1000000, cached=100000, cache_write=2000000, output=4000000)
        self.cap = dict(tokens=1000, micro_usd=10000, requests=2)
        def upstream(path, body):
            self.calls.append(dict(path=path, body=body))
            return 200, 'text/event-stream', responses('fixture', 'fixture-model')
        self.server = Gateway(self.root/'gateway', self.root/'wallet.sqlite', self.prices, self.cap, self.cap,
                              'run-a', 'fixture-model', 100, 50, upstream)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True); self.thread.start()
        self.addCleanup(self.stop)

    def stop(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join(timeout=3)

    def post(self, body=None, path='/v1/responses'):
        request = urllib.request.Request('http://127.0.0.1:'+str(self.server.server_port)+path,
                    data=json.dumps(body or dict(model='fixture-model', input=[])).encode(), headers={'Content-Type':'application/json'})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(request, timeout=3) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as error:
            with error:
                return error.code, error.read()

    def test_http_calls_are_settled_and_later_budget_denial_never_reaches_upstream(self):
        self.assertEqual(self.post()[0], 200)
        self.assertEqual(self.post()[0], 200)
        self.assertEqual(self.post()[0], 503)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.calls[0]['body']['max_output_tokens'], 50)
        wallet = self.server.wallet()
        try:
            self.assertEqual(wallet.totals(), dict(tokens=50, micro_usd=80, requests=2))
        finally:
            wallet.close()

    def test_client_and_forwarded_output_bounds_are_both_retained(self):
        for explicit in [None, 16]:
            body = dict(model='fixture-model', input=[dict(role='user', content='Keep this task.')])
            if explicit is not None:
                body['max_output_tokens'] = explicit
            original = json.loads(json.dumps(body))
            status, _, _ = self.server.dispatch('/v1/responses', body)
            self.assertEqual(status, 200)
            self.assertEqual(body, original)
            records = [p for p in (self.root/'gateway').iterdir() if p.is_dir()]
            matching = [p for p in records if json.loads((p/'client-request.json').read_text())['body'] == original]
            self.assertEqual(len(matching), 1)
            sent = json.loads((matching[0]/'request.json').read_text())['body']
            self.assertEqual(sent, dict(original, max_output_tokens=50 if explicit is None else explicit))
            self.assertEqual(sent, self.calls[-1]['body'])

    def test_policy_rejection_does_not_send_or_spend(self):
        for body in [dict(model='wrong'), dict(model='fixture-model', max_output_tokens=51),
                     dict(model='fixture-model', max_output_tokens=10, max_tokens=1),
                     dict(model='fixture-model', n=2), dict(model='fixture-model',tools=[dict(type='web_search')])]:
            self.assertEqual(self.post(body)[0], 400)
        self.assertEqual(self.calls, [])

    def test_missing_usage_halts_all_subsequent_traffic(self):
        def bad(path, body):
            self.calls.append(body)
            return 200, 'application/json', b'{"status":"completed"}'
        self.server.upstream = bad
        self.assertEqual(self.post()[0], 503)
        self.assertEqual(self.post()[0], 503)
        self.assertEqual(len(self.calls), 1)
        wallet = self.server.wallet()
        try:
            self.assertEqual(wallet.totals(), dict(tokens=150, micro_usd=400, requests=1))
        finally:
            wallet.close()

    def test_structured_429_stops_before_next_upstream_request(self):
        def limited(path, body):
            self.calls.append(body)
            return 429, 'application/json', b'{"error":{"type":"rate_limit_error"}}'
        self.server.upstream = limited
        self.assertEqual(self.post()[0], 503)
        self.assertEqual(self.post()[0], 503)
        self.assertEqual(len(self.calls), 1)

    def test_unexpected_upstream_failure_stops_campaign(self):
        def bad(path, body):
            self.calls.append(body)
            raise TypeError('SYNTHETIC_PRIVATE_VALUE_DO_NOT_LOG')
        self.server.upstream = bad
        self.assertEqual(self.post()[0], 503)
        self.assertEqual(self.post()[0], 503)
        self.assertEqual(len(self.calls), 1)
        self.assertNotIn('SYNTHETIC_PRIVATE_VALUE', (self.root/'gateway/refusals.jsonl').read_text())

    def test_live_gateway_owner_is_not_replaced(self):
        with self.assertRaises(BlockingIOError):
            Gateway(self.root/'gateway', self.root/'wallet.sqlite', self.prices, self.cap, self.cap,
                    'run-a', 'fixture-model', 100, 50, self.server.upstream)

    def test_prior_unknown_exposure_stops_restarted_gateway_without_replay(self):
        wallet = self.server.wallet()
        try:
            wallet.reserve('interrupted-request', 'run-b', 100, 50)
        finally:
            wallet.close()
        with self.assertRaisesRegex(RuntimeError, 'unresolved'):
            Gateway(self.root/'restarted-gateway', self.root/'wallet.sqlite', self.prices, self.cap, self.cap,
                    'run-b', 'fixture-model', 100, 50, self.server.upstream)
        self.assertEqual(self.post()[0], 503)
        self.assertEqual(self.calls, [])

    def test_stream_usage_requested_on_chat_route(self):
        def chat(path, body):
            self.calls.append(body)
            return 200, 'text/event-stream', b'data: {"choices":[{"finish_reason":"stop"}],"usage":{"prompt_tokens":20,"completion_tokens":5}}\n\n'
        self.server.upstream = chat
        self.assertEqual(self.post(dict(model='fixture-model', stream=True), '/v1/chat/completions')[0], 200)
        self.assertTrue(self.calls[0]['stream_options']['include_usage'])


if __name__ == '__main__':
    unittest.main()
