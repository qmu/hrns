import copy,json,unittest
from .qualify_workflow import preparation_write_rejected


class NegativeQualification(unittest.TestCase):
    def test_requires_paired_actual_unoffered_write_rejection_not_generic_failure(self):
        stream=[dict(type='tool_start',name='write',call_id='attempt'),
            dict(type='tool_end',name='write',call_id='attempt',is_error=True,
                arguments=json.dumps(dict(path='answer.json',content='unauthorized preparation write')),
                result=json.dumps(dict(error='core:420: unknown tool: write')))]
        self.assertTrue(preparation_write_rejected(stream))
        self.assertFalse(preparation_write_rejected([]));self.assertFalse(preparation_write_rejected(stream[1:]))
        self.assertFalse(preparation_write_rejected([stream[0],*stream]))
        missing=copy.deepcopy(stream)
        for row in missing:row.pop('call_id')
        self.assertFalse(preparation_write_rejected(missing))
        for change in [dict(is_error=False),dict(call_id='unpaired'),dict(name='read'),
            dict(result='{"error":"unrelated read failure"}'),dict(result='{}'),dict(arguments='{}')]:
            bad=copy.deepcopy(stream);bad[-1].update(change);self.assertFalse(preparation_write_rejected(bad))
