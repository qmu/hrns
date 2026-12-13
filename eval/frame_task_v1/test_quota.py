import copy
import json
from pathlib import Path
import unittest
from .accounting import client_usage, reconcile
from .quota import parsed_input_identity, quota_refusals

ROOT=Path(__file__).resolve().parents[1]/'evidence/native-quota-boundary-20261115'


class QuotaEvidence(unittest.TestCase):
    def fixture(self,client='pi'):
        root=ROOT/('cell-'+client)
        native=root/'parent';inference=native/'records/inference'
        budget=json.loads((inference/'budget.json').read_text())
        path=inference/'admission-refusals.json'
        receipt=json.loads(path.read_text()) if path.exists() else None
        rows=json.loads((root/'relay-model.json').read_text())
        # Construct a unit-test input from independently retained parsed requests.
        # Do not mutate or reinterpret the old qualification's result records.
        for i,row in enumerate(rows,1):
            body=(native/f'fixture-request-{i}.json').read_bytes()
            row.update(parsed_input_sha256=parsed_input_identity(body),parsed_input_encoding='serde_json_compact_v1')
        return root,inference,budget,receipt,rows

    def test_actual_retained_inputs_bind_for_all_clients(self):
        for client in ['pi','codex','hrns','claude','opencode']:
            with self.subTest(client=client):
                root,inference,budget,receipt,rows=self.fixture(client)
                self.assertEqual(quota_refusals(budget,receipt,rows),0 if client=='hrns' else 1)
        root,inference,budget,receipt,rows=self.fixture()
        result=reconcile('pi',root/'candidate.stdout',inference,budget['policy'],relay_rows=rows)
        self.assertTrue(result['matched'],result)
        self.assertEqual(result['client_usage']['usage_records'],2)
        self.assertEqual(result['client_usage']['excluded_local_quota_events'],1)
        self.assertFalse(reconcile('pi',root/'candidate.stdout',inference,budget['policy'])['matched'])

    def test_missing_wrong_overflowed_or_uncertain_evidence_never_excludes(self):
        _,_,budget,receipt,rows=self.fixture()
        for mutate in [
            lambda b,r,s:r.update(overflowed=True),
            lambda b,r,s:r.update(observed_at_least=True),
            lambda b,r,s:r.update(observed_at_least=2),
            lambda b,r,s:r.update(extra=True),
            lambda b,r,s:r['entries'][0].update(index=True),
            lambda b,r,s:r['entries'][0].update(provider_attempted=True),
            lambda b,r,s:r['entries'][0].update(policy_sha256='0'*64),
            lambda b,r,s:r['entries'][0]['ledger'].update(estimated=True),
            lambda b,r,s:r['entries'][0]['ledger'].update(requests=True),
            lambda b,r,s:s[-1].update(parsed_input_sha256='0'*64),
            lambda b,r,s:s[-1].pop('parsed_input_encoding'),
            lambda b,r,s:s[-1].update(status=200),
            lambda b,r,s:s[0].update(status=502),
            lambda b,r,s:s.append(copy.deepcopy(s[-1])),
            lambda b,r,s:s.reverse(),
            lambda b,r,s:b.update(estimated=True),
            lambda b,r,s:b.update(halted=True),
            lambda b,r,s:b['policy'].update(max_requests=8),
        ]:
            b,r,s=copy.deepcopy((budget,receipt,rows));mutate(b,r,s)
            with self.assertRaises((ValueError,TypeError,KeyError,AttributeError)):quota_refusals(b,r,s)
        with self.assertRaises(ValueError):quota_refusals(budget,None,rows)
        with self.assertRaises(ValueError):quota_refusals(budget,receipt,None)

    def test_zero_error_usage_alone_is_not_excluded(self):
        root,_,_,_,_=self.fixture();raw=(root/'candidate.stdout').read_bytes()
        self.assertEqual(client_usage('pi',raw)['usage_records'],3)
        self.assertEqual(client_usage('pi',raw,verified_quota_refusals=1)['usage_records'],2)
        events=[json.loads(l) for l in raw.splitlines() if l.strip()]
        error=next(r for r in events if r.get('type')=='message_end' and r.get('message',{}).get('stopReason')=='error')
        extra=raw+json.dumps(error).encode()+b'\n'
        with self.assertRaises(ValueError):client_usage('pi',extra,verified_quota_refusals=1)
        error['message']['errorMessage']='provider connection lost'
        self.assertEqual(client_usage('pi',(json.dumps(error)+'\n').encode(),verified_quota_refusals=1)['usage_records'],1)

    def test_unsupported_json_never_gets_a_binding(self):
        self.assertEqual(parsed_input_identity(b'{"z":1,"a":"x"}'),parsed_input_identity(b'{"a":"x", "z":1}'))
        for raw in [b'{"x":1,"x":2}',b'{"x":1.0}',b'{"x":NaN}',b'{"x":18446744073709551616}',b'{"x":"\\ud800"}']:
            with self.assertRaises((ValueError,UnicodeError)):parsed_input_identity(raw)
