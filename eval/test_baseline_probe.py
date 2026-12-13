from pathlib import Path
import tempfile
import unittest

from baseline_probe import MARKER, assess, safe_usage, saved_completion, setup


class BaselineProbeTests(unittest.TestCase):
    def test_codex_requires_real_terminal_event_and_marker(self):
        data = [{"type": "item.completed", "item": {"type": "agent_message", "text": MARKER}},
                {"type": "turn.completed", "usage": {"input_tokens": 12, "output_tokens": 3}}]
        result = assess("codex", data)
        self.assertTrue(result["marker_matched"])
        self.assertTrue(result["completion_event_observed"])
        self.assertFalse(assess("codex", data[:1])["completion_event_observed"])
        data.append({"type": "item.completed", "item": {"type": "command_execution"}})
        self.assertEqual(assess("codex", data)["tool_events_observed"], 1)

    def test_opencode_text_does_not_fabricate_completion_or_usage(self):
        result = assess("opencode", [{"type": "text", "part": {"text": MARKER}}])
        self.assertTrue(result["marker_matched"])
        self.assertFalse(result["completion_event_observed"])
        self.assertEqual(result["reported_usage"], [])
        self.assertFalse(saved_completion({"messages": []})["completion_record_verified"])
        message = {"type": "assistant", "finish": "stop", "time": {"completed": 100}, "tokens": {"input": 10}}
        self.assertTrue(saved_completion({"messages": [message]})["completion_record_verified"])
        self.assertFalse(saved_completion({"messages": [message, {"type": "user"}]})["completion_record_verified"])
        self.assertFalse(saved_completion({"messages": [message, {"type": "assistant", "finish": "tool-calls"}]})["completion_record_verified"])
        self.assertFalse(saved_completion({"messages": [message, {**message, "error": {"code": "failed"}}]})["completion_record_verified"])
        message["time"]["completed"] = True
        self.assertFalse(saved_completion({"messages": [message]})["completion_record_verified"])

    def test_usage_metadata_never_copies_arbitrary_strings(self):
        self.assertEqual(safe_usage({"input": 10, "output": True, "token": "secret", "cache": {"read": 2}}),
                         {"input": 10, "cache": {"read": 2}})

    def test_opencode_probe_denies_all_actions_and_does_not_modify_auth(self):
        import json
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            command = setup("opencode", Path("/trusted/opencode"), "gpt-6-luna", root)
            config = json.loads((root / "opencode.json").read_text())
            self.assertEqual(config["agents"]["hrns_probe"]["permissions"],
                             [{"action": "*", "resource": "*", "effect": "deny"}])
            self.assertEqual(config["agents"]["hrns_probe"]["steps"], 1)
            self.assertIn("--standalone", command)


if __name__ == "__main__":
    unittest.main()
