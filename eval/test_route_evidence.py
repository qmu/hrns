import json
import os
from pathlib import Path
import tempfile
import unittest

from route_evidence import attempted_route_evidence, ENDPOINT


class RouteEvidenceTests(unittest.TestCase):
    def test_journal_route_receipt_stays_at_attempt_scope(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            (root/'receipts.jsonl').write_text(json.dumps(dict(name='request-1.json',value=self.row()))+'\n')
            result=self.summarize(root)
            self.assertIs(result['all_requests_match'],True)
            self.assertIn('attempted',result['scope'].lower())

    def row(self, number=1, native=True):
        result = dict(request_number=number, endpoint=ENDPOINT, model='fixture', effort='low',
                      text_verbosity='low', request_profile='hrns-strict-v1')
        if native:
            result.update(request_stage='provider_attempt', payload_encoding='serde_json_compact_v1',
                          serialized_payload_sha256='a'*64)
        else:
            result['semantic_payload_sha256'] = 'b'*64
        return result

    def summarize(self, root, count=1):
        return attempted_route_evidence(root, {'requests': count}, 'fixture', 'low', 'low', 'hrns-strict-v1')

    def test_every_charged_request_is_required_and_known_mismatches_override_unknowns(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            for index, native in [(1, True), (2, False)]:
                (root/f'request-{index}.json').write_text(json.dumps(self.row(index, native)))
            self.assertIs(self.summarize(root, 2)['all_requests_match'], True)
            self.assertIsNone(self.summarize(root, 3)['all_requests_match'])
            for key, value in [('endpoint', 'https://synthetic-private-route.example'),
                               ('model', 'SYNTHETIC_PRIVATE_MODEL'), ('effort', 'high'),
                               ('text_verbosity', None), ('request_profile', 'SYNTHETIC_PRIVATE_PROFILE')]:
                row = self.row(); row[key] = value
                (root/'request-1.json').write_text(json.dumps(row))
                result = self.summarize(root, 3)
                self.assertIs(result['all_requests_match'], False)
                self.assertEqual((result['different_requests'], result['unknown_requests']), (1, 1))
                self.assertNotIn(value if isinstance(value, str) else 'not_present', json.dumps(result))
            self.assertIsNone(self.summarize(root, 0)['all_requests_match'])

    def test_unsafe_invalid_or_ambiguous_receipts_fail_to_unknown(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name); path = root/'request-1.json'
            invalid = [[], {}, {**self.row(), 'request_number': True}, self.row(2),
                       {**self.row(), 'request_stage': 'completed'},
                       {**self.row(), 'serialized_payload_sha256': 'x'*64},
                       {**self.row(), 'payload_encoding': 'different'},
                       {**self.row(), 'semantic_payload_sha256': 'b'*64},
                       {k:v for k,v in self.row().items() if k != 'text_verbosity'}]
            for row in invalid:
                path.write_text(json.dumps(row))
                self.assertEqual(self.summarize(root)['unknown_requests'], 1)
            for raw in ['x'*16385, '{bad', '{"request_number":2,"request_number":1}', '['*1100+'0'+']'*1100]:
                path.write_text(raw)
                self.assertIsNone(self.summarize(root)['all_requests_match'])
            path.unlink()
            target = root/'target'; target.write_text(json.dumps(self.row()))
            for kind in ('symlink', 'hardlink', 'fifo'):
                if kind == 'symlink': path.symlink_to(target)
                elif kind == 'hardlink': os.link(target, path)
                else: os.mkfifo(path)
                self.assertEqual(self.summarize(root)['unknown_requests'], 1)
                path.unlink()
            for count in (True, -1, 10001, None):
                result = attempted_route_evidence(root, {'requests':count}, 'fixture', 'low', None, 'hrns-strict-v1')
                self.assertFalse(result['measured'])
