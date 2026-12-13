import json
from pathlib import Path
import tempfile
import unittest

from artifact_probe import offline_verified


class ArtifactEvidenceTests(unittest.TestCase):
    def test_completion_text_without_successful_tools_and_external_file_check_is_insufficient(self):
        events = [{"type": "tool_end", "name": "write", "is_error": False},
                  {"type": "tool_end", "name": "read", "is_error": False, "result": "1: Hello from hrns."},
                  {"type": "done", "text": "finished"}]
        def encode(items):
            return b"\n".join(json.dumps({"session": "main", "event": item}).encode() for item in items)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertFalse(offline_verified(encode(events), root))
            (root / "hello.txt").write_bytes(b"Hello from hrns.\n")
            self.assertTrue(offline_verified(encode(events), root))
            self.assertFalse(offline_verified(encode(events[2:]), root))
            events[1]["is_error"] = True
            self.assertFalse(offline_verified(encode(events), root))
