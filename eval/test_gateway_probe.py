import json
from pathlib import Path
import tempfile
import tomllib
import unittest
from unittest.mock import patch

from gateway_probe import configure, enable_mcp, environment_for


class CaptureSetupTests(unittest.TestCase):
    def test_code_mode_diagnostic_is_explicit_and_does_not_remove_or_rewrite_tools(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            root = directory / 'workspace'
            root.mkdir()
            for disabled in (False, True):
                original = enable_mcp('codex', Path('/trusted/codex'), Path('/trusted/hrns'), 'test', root, directory)
                command = configure('codex', Path('/trusted/codex'), 'test', root,
                                    {'HRNS_GATEWAY_TOKEN': 'synthetic'}, 'http://127.0.0.1:9/v1',
                                    original, disable_code_mode=disabled)
                overrides = [command[i + 1] for i, value in enumerate(command) if value == '-c']
                for name in ('code_mode', 'code_mode_host', 'code_mode_only', 'code_mode_only_strict_3p_tools'):
                    self.assertEqual(f'features.{name}=false' in overrides, disabled)
                self.assertTrue(any(value.startswith('mcp_servers.hrns_eval.required=true') for value in overrides))
                self.assertNotIn('synthetic', ' '.join(command))

    def test_provider_credentials_and_real_user_homes_are_not_inherited(self):
        with tempfile.TemporaryDirectory() as temporary, patch.dict("os.environ", {
                "OPENAI_API_KEY": "real-secret-canary", "HOME": "/real-home", "CODEX_HOME": "/real-codex"}):
            directory = Path(temporary)
            environment = environment_for(directory, "synthetic-capability")
            self.assertNotIn("OPENAI_API_KEY", environment)
            self.assertNotIn("real-secret", json.dumps(environment))
            self.assertEqual(environment["HOME"], str(directory / "home"))
            self.assertEqual(environment["CODEX_HOME"], str(directory / "codex"))

    def test_codex_capture_uses_custom_provider_and_retains_required_mcp(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory, root = Path(temporary), Path(temporary) / "workspace"
            root.mkdir()
            environment = {"HRNS_GATEWAY_TOKEN": "synthetic-capability"}
            command = enable_mcp("codex", Path("/trusted/codex"), Path("/trusted/hrns"), "test", root, directory)
            command = configure("codex", Path("/trusted/codex"), "test", root, environment, "http://127.0.0.1:1234/v1", command)
            overrides = {}
            for index, item in enumerate(command):
                if item == "-c":
                    key, value = command[index + 1].split("=", 1)
                    overrides[key] = tomllib.loads("value=" + value)["value"]
            self.assertEqual(overrides["model_provider"], "hrns_gateway")
            self.assertFalse(overrides["model_providers.hrns_gateway.requires_openai_auth"])
            self.assertEqual(overrides["model_providers.hrns_gateway.env_key"], "HRNS_GATEWAY_TOKEN")
            self.assertEqual(overrides["model_providers.hrns_gateway.request_max_retries"], 0)
            self.assertTrue(overrides["mcp_servers.hrns_eval.required"])
            self.assertNotIn("synthetic-capability", " ".join(command))

    def test_opencode_capture_retains_mcp_and_routes_openai_to_local_endpoint(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory, root = Path(temporary), Path(temporary) / "workspace"
            root.mkdir()
            environment = {"HRNS_GATEWAY_TOKEN": "synthetic-capability"}
            command = enable_mcp("opencode", Path("/trusted/opencode"), Path("/trusted/hrns"), "test", root, directory)
            configure("opencode", Path("/trusted/opencode"), "test", root, environment, "http://127.0.0.1:1234/v1", command)
            config = json.loads((root / "opencode.json").read_text())
            self.assertEqual(config["providers"]["openai"]["settings"]["baseURL"], "http://127.0.0.1:1234/v1")
            self.assertIn("hrns_eval", config["mcp"]["servers"])
            self.assertEqual(environment["OPENAI_API_KEY"], "synthetic-capability")
            self.assertNotIn("synthetic-capability", json.dumps(config))
