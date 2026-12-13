import json
import unittest
from probe_linux_opencode import native_completion

class CompletionContract(unittest.TestCase):
    def encode(self, rows):return '\n'.join(json.dumps(r) for r in rows)
    def test_final_text_does_not_replace_stop_event(self):
        text=dict(type='text',part=dict(text='SYNTHETIC_TRANSPORT_OK'))
        self.assertFalse(native_completion(self.encode([text])))
        self.assertFalse(native_completion(self.encode([text,dict(type='step_finish',part=dict(reason='tool-calls'))])))
        self.assertTrue(native_completion(self.encode([text,dict(type='step_finish',part=dict(reason='stop'))])))
        self.assertFalse(native_completion(self.encode([dict(type='step_finish',part=dict(reason='stop')),dict(type='error')])))
