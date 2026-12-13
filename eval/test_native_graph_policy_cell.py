import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from test_frontend_memory import FakeWorkspace
import run_native_graph_policy_cell as subject


class RegisteredGraphSettings(unittest.TestCase):
    def plan(self, arm):
        plan=json.loads((subject.ROOT/'eval/evidence/codex-ledger-native-registration-20261115/plan.json').read_text())
        artifact=json.loads((subject.ROOT/'eval/evidence/hrns-linux-native-archive-20261115/build.json').read_text())
        recipe=str(subject.ROOT/'recipes/concise_tool_descriptions.lua')
        return dict(plan,hrns=artifact['binary'],arm=arm,recipe=recipe,
                    coding_plugins=[] if arm=='baseline' else [recipe],
                    reasoning_effort='high',reasoning_summary=None,verbosity=None)

    def render(self, plan, directory):
        frontend=subject.RegisteredFrontend(plan,dict(frontend='hrns',candidate_memory_mib=1024,candidate_pids=128),
            FakeWorkspace(),directory,0,prompt='Frozen graph prompt')
        return frontend.candidate_args('synthetic-only')

    def test_exact_registered_settings_match_both_arms_and_reject_changed_policy(self):
        for arm in ['baseline','concise']:
            with self.subTest(arm=arm),tempfile.TemporaryDirectory() as temporary:
                root=Path(temporary);first=root/'first';first.mkdir();captured=[]
                with patch.object(subject,'require_registered_bundle',side_effect=lambda expected,actual:captured.append(actual)):
                    config,args=self.render(self.plan(arm),first)
                self.assertEqual(config['max_retries'],0)
                self.assertEqual(config['max_requests'],8)
                self.assertEqual(config['context_bytes'],49152)
                self.assertEqual(config['max_total_tokens'],557056)
                frozen=dict(self.plan(arm),frontend_bundle=captured[0]);second=root/'second';second.mkdir()
                self.render(frozen,second)
                wrong=dict(frozen,arm='concise' if arm=='baseline' else 'baseline')
                third=root/'third';third.mkdir()
                with self.assertRaisesRegex(ValueError,'policy selection'):self.render(wrong,third)

    def test_dropped_plugin_flag_is_refused_even_with_same_json_config(self):
        original=subject.Frontend.candidate_args
        def dropped(frontend,token):
            config,args=original(frontend,token);at=args.index('--plugin');del args[at:at+2]
            return config,args
        with tempfile.TemporaryDirectory() as temporary,patch.object(subject.Frontend,'candidate_args',dropped):
            with self.assertRaisesRegex(ValueError,'policy launch flags'):
                self.render(self.plan('concise'),Path(temporary))

    def test_terminal_requires_formal_completion_and_exact_marker(self):
        def row(status,text):return {'event':{'type':'done','status':status,'text':text}}
        self.assertTrue(subject.terminal([row('completed','DONE')],'DONE'))
        for rows in [[],[row('answered','DONE')],[row('completed','claimed DONE')]]:
            self.assertFalse(subject.terminal(rows,'DONE'))


class PairedMetrics(unittest.TestCase):
    def test_failed_pair_never_receives_an_efficiency_ratio(self):
        from run_native_graph_policy_ab import summarize
        rows=[dict(status='accepted',budget={'tokens':100}),dict(status='accepted',budget={'tokens':80}),
              dict(status='rejected',budget={'tokens':10}),dict(status='accepted',budget={'tokens':100})]
        pairs=summarize(rows)
        self.assertEqual(pairs[0]['candidate_token_ratio'],.8)
        self.assertFalse(pairs[1]['equally_accepted'])
        self.assertNotIn('candidate_token_ratio',pairs[1])


if __name__=='__main__':unittest.main()
