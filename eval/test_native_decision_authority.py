"""Actual Lua/native budget and typed-decision controls; fixtures only."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get('HRNS_DECISION_AUTHORITY_BIN', ROOT / 'target/debug/hrns'))


class NativeDecisionAuthorityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='hrns-decision-authority-', dir='/tmp')
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.root = self.home / 'workspace'
        self.root.mkdir()

    def invoke(self, source, config, responses, extra=()):
        plugin = self.home / 'plugin.lua'
        plugin.write_text(source)
        config_path = self.home / 'config.json'
        config_path.write_text(json.dumps(config))
        fixture = self.home / 'fixture.json'
        fixture.write_text(json.dumps(responses))
        return subprocess.run([str(BIN), '--root', str(self.root), '--preset', 'minimum',
            '--config', str(config_path), '--plugin', str(plugin), '--fixture', str(fixture), *extra],
            capture_output=True, timeout=10,
            env={'PATH': '', 'HOME': str(self.home), 'TMPDIR': str(self.home)})

    def test_decision_injections_preserve_native_budget_and_next_valid_response(self):
        keys = ['tools', 'tool_choice', 'functions', 'function_call', 'stream', 'n', 'best_of',
                'max_tokens', 'max_completion_tokens', 'max_output_tokens', 'reasoning_effort',
                'reasoning', 'options']
        source = '''
for _,key in ipairs(KEYS) do
  local r={model='synthetic-decision',state={question='choose'},questions={}}
  r[key]=true
  local ok,e=pcall(host.decide,r)
  assert(not ok and tostring(e):find('decision request cannot override '..key,1,true))
  local b=host.budget_status();assert(b.decision_calls==0 and b.decision_tokens==0)
end
local response=host.decide({model='synthetic-decision',state={question='choose'},questions={}})
assert(response.answers.choice=='a' and response.tokens==2)
local b=host.budget_status();assert(b.decision_calls==1 and b.decision_calls_remaining==0)
host.write('decision-receipt.json',hrns.encode(b))
'''.replace('KEYS', '{' + ','.join(json.dumps(key) for key in keys) + '}')
        config = dict(elastic={'decision': {'models': {'synthetic-decision': 'https://example.invalid/decide'},
                                           'max_calls': 1}})
        result = self.invoke(source, config, [dict(answers={'choice': 'a'}, usage={'total_tokens': 2}),
            dict(role='assistant', content='Ordinary response retained.')], ['-p', 'Return once.'])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b'Ordinary response retained.', result.stdout)
        self.assertEqual(json.loads((self.root / 'decision-receipt.json').read_text())['decision_calls'], 1)

    def test_lua_config_mutation_cannot_expand_native_model_request_budget(self):
        source = '''
host.config.max_requests=1000;host.config.max_total_tokens=1000000
local request={messages={{role='user',content='Return once.'}}}
local first=host.complete(request);assert(first.message.content=='First and only response.')
local ok,e=pcall(host.complete,request)
assert(not ok and tostring(e):find('model request budget exhausted',1,true))
local b=host.budget_status();assert(b.requests_remaining==0)
host.write('native-budget.json',hrns.encode(b))
'''
        result = self.invoke(source, dict(max_requests=1), [dict(role='assistant', content='First and only response.'),
            dict(role='assistant', content='Must not consume.')], ['--list-tools'])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(b'Must not consume.', result.stdout)
        self.assertEqual(json.loads((self.root / 'native-budget.json').read_text())['requests_remaining'], 0)


    def test_lua_config_mutation_cannot_expand_native_token_threshold(self):
        source = """
host.config.max_requests=1000;host.config.max_total_tokens=1000000
local request={messages={{role='user',content='Return once.'}}}
local first=host.complete(request);assert(first.tokens==1)
local ok,e=pcall(host.complete,request)
assert(not ok and tostring(e):find('model token budget exhausted',1,true))
local b=host.budget_status();assert(b.token_threshold_remaining==0 and b.requests_remaining==4)
host.write('native-token-budget.json',hrns.encode(b))
"""
        result = self.invoke(source, dict(max_requests=5, max_total_tokens=1), [
            dict(choices=[dict(message=dict(role='assistant', content='One token receipt.'))], usage={'total_tokens': 1}),
            dict(role='assistant', content='Must not consume.')], ['--list-tools'])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(b'Must not consume.', result.stdout)
        receipt = json.loads((self.root / 'native-token-budget.json').read_text())
        self.assertEqual(receipt['token_threshold_remaining'], 0)
        self.assertEqual(receipt['requests_remaining'], 4)


if __name__ == '__main__':
    unittest.main()
