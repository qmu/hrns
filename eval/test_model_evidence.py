import json
import os
from pathlib import Path
import tempfile
import unittest

from model_evidence import model_completion_evidence


def receipt(index, state='match'):
    return dict(request_number=index, model_observation=dict(requested_model='test',
        reported_model='test' if state=='match' else None, reported_model_state=state,
        matches_requested_model=True if state=='match' else False if state=='different' else None))


class ModelEvidenceTests(unittest.TestCase):
    def test_journal_model_receipt_is_read_without_claiming_missing_attempts(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            (root/'receipts.jsonl').write_text(json.dumps(dict(name='completion-1.json',value=receipt(1)))+'\n')
            self.assertIs(model_completion_evidence(root,{'requests':1},'test')['all_requests_match'],True)
            self.assertIsNone(model_completion_evidence(root,{'requests':2},'test')['all_requests_match'])

    def test_all_attempts_are_required_and_differences_override_unknowns(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root/'completion-1.json').write_text(json.dumps(receipt(1)))
            result = model_completion_evidence(root, {'requests':2}, 'test')
            self.assertIsNone(result['all_requests_match'])
            self.assertEqual(result['unknown_requests'], 1)
            (root/'completion-2.json').write_text(json.dumps(receipt(2)))
            self.assertIs(model_completion_evidence(root, {'requests':2}, 'test')['all_requests_match'], True)
            (root/'completion-2.json').write_text(json.dumps(receipt(2, 'different')))
            result = model_completion_evidence(root, {'requests':3}, 'test')
            self.assertIs(result['all_requests_match'], False)
            self.assertEqual(result['unknown_requests'], 1)

    def test_unknown_and_invalid_records_never_become_matches(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root/'completion-1.json'
            for value in [receipt(1,'missing'), receipt(1,'unusable'), receipt(2),
                          dict(request_number=True), [], {'request_number':1,'model_observation':{} }]:
                path.write_text(json.dumps(value))
                result = model_completion_evidence(root, {'requests':1}, 'test')
                self.assertIsNone(result['all_requests_match'])
                self.assertEqual(result['unknown_requests'], 1)
            for raw in ['{bad', 'x'*16385, '{"request_number":2,"request_number":1}',
                        '['*1100+'0'+']'*1100]:
                path.write_text(raw)
                self.assertIsNone(model_completion_evidence(root, {'requests':1}, 'test')['all_requests_match'])
            path.unlink()
            target = root/'target';target.write_text(json.dumps(receipt(1)))
            for kind in ('symlink','hardlink','fifo'):
                if kind=='symlink':path.symlink_to(target)
                elif kind=='hardlink':os.link(target,path)
                else:os.mkfifo(path)
                self.assertIsNone(model_completion_evidence(root, {'requests':1}, 'test')['all_requests_match'])
                path.unlink()
            for budget in [None, {}, {'requests':True}, {'requests':-1}, {'requests':10001}]:
                self.assertFalse(model_completion_evidence(root,budget,'test')['measured'])
            self.assertIsNone(model_completion_evidence(root,{'requests':0},'test')['all_requests_match'])
