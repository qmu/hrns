from pathlib import Path
import tomllib
import unittest

from codex_mcp_probe import command_for, read_completed


class CodexMcpTests(unittest.TestCase):
    def test_probe_has_only_read_and_requires_server_without_changing_user_config(self):
        command = command_for(Path("/trusted/codex"), Path("/trusted/hrns"),
                              Path("/task/workspace"), Path("/private/run"), "gpt-6-luna")
        settings = {}
        for index, value in enumerate(command):
            if value == "-c":
                entry = tomllib.loads(command[index + 1])
                settings.update(entry.get("mcp_servers", {}).get("hrns_eval", {}))
        self.assertEqual(settings["enabled_tools"], ["read"])
        self.assertTrue(settings["required"])
        self.assertIn("--read-only", settings["args"])
        self.assertIn("--ignore-user-config", command)
        self.assertIn("--ignore-rules", command)
        self.assertIn("view_image", command)
        self.assertNotIn("tools.view_image=false", command)
        self.assertNotIn("--allow-exec", settings["args"])

    def test_resource_or_failed_call_does_not_prove_shared_tool_success(self):
        item = {"type": "mcp_tool_call", "server": "hrns_eval", "tool": "read",
                "status": "completed", "error": None, "result": {"content": []}}
        event = {"type": "item.completed", "item": item}
        self.assertTrue(read_completed([event]))
        for field, value in [("tool", "read_mcp_resource"), ("status", "failed"),
                             ("server", "other"), ("error", {"message": "failed"})]:
            self.assertFalse(read_completed([{**event, "item": {**item, field: value}}]))
        self.assertFalse(read_completed([{**event, "type": "item.started"}]))
