import copy
import json
from pathlib import Path
import tempfile
import unittest
from .accounting import client_usage, normalize_usage, reconcile


class ClientAccounting(unittest.TestCase):
    def test_cache_counts_are_added_only_for_fresh_input_clients(self):
        samples=dict(pi=dict(input=1,output=2,cacheRead=3,cacheWrite=5,totalTokens=11),
            opencode=dict(input=1,output=2,cache=dict(read=3,write=5)),
            claude=dict(input_tokens=1,output_tokens=2,cache_read_input_tokens=3,cache_creation_input_tokens=5),
            codex=dict(input_tokens=9,output_tokens=2,cached_input_tokens=3,cache_write_input_tokens=5),
            hrns=dict(input_tokens=9,output_tokens=2,total_tokens=11,input_tokens_details=dict(cached_tokens=3,cache_write_tokens=5)))
        for client,usage in samples.items():
            with self.subTest(client=client):
                result=normalize_usage(client,usage)
                self.assertEqual((result['input_tokens'],result['output_tokens'],result['total_tokens']),(9,2,11))
                self.assertEqual((result['cache_read_tokens'],result['cache_write_tokens']),(3,5))
                for key in ['output' if client in ('pi','opencode') else 'output_tokens']:
                    for invalid in [True,-1,None,2**64]:
                        bad=copy.deepcopy(usage);bad[key]=invalid
                        with self.assertRaises(ValueError):normalize_usage(client,bad)

    def test_absent_cache_metadata_is_unknown_never_invented_zero(self):
        result=normalize_usage('codex',dict(input_tokens=9,output_tokens=2))
        self.assertIsNone(result['cache_read_tokens']);self.assertIsNone(result['cache_write_tokens'])
        with self.assertRaises(ValueError):normalize_usage('pi',dict(input=1,output=2,totalTokens=3))
        with self.assertRaises(ValueError):normalize_usage('hrns',dict(input_tokens=1,output_tokens=2,input_tokens_details=dict(cached_tokens=2)))

    def test_duplicate_or_missing_aggregate_and_malformed_events_refuse(self):
        row=dict(type='turn.completed',usage=dict(input_tokens=9,output_tokens=2))
        self.assertEqual(client_usage('codex',(json.dumps(row)+'\n').encode())['total_tokens'],11)
        for raw in [b'',b'not json',b'[]',((json.dumps(row)+'\n')*2).encode()]:
            with self.assertRaises((ValueError,UnicodeError)):client_usage('codex',raw)

    def test_parent_receipt_and_usage_mutations_fail_closed(self):
        root=Path(__file__).resolve().parents[1]/'evidence/frame-frozen-launch-20261115/native/codex'
        parent=root/'rust-fixture/inference';policy=json.loads((parent/'budget.json').read_text())['policy']
        original=reconcile('codex',root/'cell/candidate.stdout',parent,policy)
        self.assertTrue(original['matched'])
        with tempfile.TemporaryDirectory() as temporary:
            directory=Path(temporary)
            for p in parent.glob('*.json'):(directory/p.name).write_bytes(p.read_bytes())
            def mutate(name,change):
                path=directory/name;before=path.read_bytes();value=json.loads(before);change(value);path.write_text(json.dumps(value))
                self.assertFalse(reconcile('codex',root/'cell/candidate.stdout',directory,policy)['matched']);path.write_bytes(before)
            mutate('budget.json',lambda value:value.update(estimated=True))
            mutate('budget.json',lambda value:value.update(halted=True))
            mutate('budget.json',lambda value:value.update(tokens=7))
            mutate('completion-1.json',lambda value:value.update(request_number=True))
            mutate('completion-1.json',lambda value:value['model_observation'].update(reported_model_state='different'))
            mutate('request-1.json',lambda value:value.update(reservation_tokens=1))
            mutate('request-1.json',lambda value:value.update(request_stage='prepared_only'))
            mutate('request-1.json',lambda value:value.update(serialized_payload_sha256='not-a-hash'))
            (directory/'completion-4.json').unlink()
            self.assertEqual(reconcile('codex',root/'cell/candidate.stdout',directory,policy)['reason'],'receipt_set_mismatch')

    def test_all_five_cached_native_recordings_and_bound_fixture_mode(self):
        from .qualify_accounting import audit_cell
        from .qualify_frontends import run
        root=Path(__file__).resolve().parents[1]/'evidence/frame-cached-accounting-20261115/native'
        for client in ['pi','codex','hrns','claude','opencode']:
            with self.subTest(client=client):
                result=audit_cell(client,root/client)
                self.assertTrue(result['matched'],result)
                self.assertEqual(result['client_usage']['total_tokens'],44)
                self.assertEqual(result['client_usage']['cache_read_tokens'],12)
                self.assertEqual(result['client_usage']['cache_write_tokens'],20)
        with tempfile.TemporaryDirectory() as temporary:
            path=Path(temporary)/'not-created'
            with self.assertRaises(ValueError):run(path,['pi'],usage_mode='invented')
            self.assertFalse(path.exists())

    def test_hrns_summary_attempts_count_once_even_when_summary_is_unusable(self):
        usage=dict(input_tokens=9,output_tokens=2,total_tokens=11)
        rows=[dict(event=dict(type='assistant',usage=usage)),
              dict(event=dict(type='compaction_inference',usage=usage)),
              dict(event=dict(type='compaction_inference',usage=usage)),
              dict(event=dict(type='compaction',tokens=33,requests=3))]
        result=client_usage('hrns',b'\n'.join(json.dumps(r).encode() for r in rows))
        self.assertEqual(result['usage_records'],3);self.assertEqual(result['total_tokens'],33)
        rows[1]['event'].pop('usage')
        with self.assertRaises(ValueError):client_usage('hrns',b'\n'.join(json.dumps(r).encode() for r in rows))
