import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from contextlib import contextmanager

from gateway_probe import environment_for
from opencode_server import private_server
from run_opencode import setup
from auth import Store
from native_requests import MCP_NAMES
from baseline_probe import CaptureCleanupError

_real_mkdtemp = tempfile.mkdtemp

def fixed_run_directory(directory):
    def make(*args, **kwargs):
        if kwargs.get('prefix') == 'hrns-oc-dev-':
            return str(directory)
        return _real_mkdtemp(*args, **kwargs)
    return make

def qualified_grader(*args):
    return {'passed': Path(args[1]).name != 'invalid', 'cleanup_confirmed': True}


class SetupTests(unittest.TestCase):
    def test_unconfirmed_native_cleanup_prevents_grading_even_when_executor_stopped(self):
        from run_opencode import main
        with tempfile.TemporaryDirectory(prefix="hrns-oc-cleanup-", dir="/tmp") as temporary:
            parent = Path(temporary).resolve()
            directory = parent / "run"
            directory.mkdir(mode=0o700)
            tool, client = parent / "tool", parent / "client"
            tool.write_bytes(b"trusted tool fixture")
            client.write_bytes(b"trusted client fixture")
            def ready(process, path):
                if path.name == "http-access.json":
                    Store(path.parent).save(path.name, {"token": "synthetic", "base_url": "http://127.0.0.1:9/v1",
                        "delivery": "buffered_client_events", "request_profile": "opencode-mcp-v2"})
            @contextmanager
            def server(binary, root, environment, output):
                yield "http://127.0.0.1:9", environment
            argv = ["run_opencode", "--task", "interval-union", "--opencode", str(client),
                    "--binary", str(tool), "--model", "test", "--image", "sha256:" + "a" * 64]
            with patch.object(sys, "argv", argv), patch("run_opencode.tempfile.mkdtemp", side_effect=fixed_run_directory(directory)), patch(
                    "run_opencode.subprocess.Popen"), patch("run_opencode.ready", side_effect=ready), patch(
                    "run_opencode.private_server", server), patch("run_opencode.stop", return_value=True), patch(
                    "opencode_turns.capture", side_effect=CaptureCleanupError("controlled failure")), patch(
                    "run_opencode.grade", side_effect=qualified_grader) as grade, patch("builtins.print"):
                self.assertEqual(main(), 1)
                self.assertEqual(grade.call_count, 2)
            report = json.loads((directory / "run-report.json").read_text())
            self.assertTrue(report["executor_cleanup_confirmed"], report)
            self.assertFalse(report["capture_cleanup_confirmed"])
            self.assertFalse(report["passed"])
            self.assertNotIn("grading", report)

    def test_native_server_teardown_failure_prevents_grading_after_client_completion(self):
        from types import SimpleNamespace
        from run_opencode import main
        with tempfile.TemporaryDirectory(prefix='hrns-native-teardown-') as temporary:
            parent = Path(temporary).resolve()
            directory = parent / 'run'; directory.mkdir(mode=0o700)
            tool, client = parent / 'tool', parent / 'client'
            tool.write_bytes(b'trusted'); client.write_bytes(b'trusted')
            def ready(process, path):
                if path.name == 'http-access.json':
                    Store(path.parent).save(path.name, {'token': 'synthetic', 'base_url': 'http://127.0.0.1:9/v1',
                        'delivery': 'buffered_client_events', 'request_profile': 'opencode-mcp-v2'})
            @contextmanager
            def server(*args, **kwargs):
                yield 'http://127.0.0.1:9', {}
                raise CaptureCleanupError('native server cleanup unconfirmed')
            turns = SimpleNamespace(invoke=lambda *args: {'outcome': 'completed'}, cleanup_confirmed=True,
                last={'completion_record_verified': True}, session='ses_test', last_result={})
            argv = ['run_opencode', '--task', 'interval-union', '--opencode', str(client), '--binary', str(tool),
                    '--model', 'fixture', '--image', 'sha256:' + 'a' * 64]
            with patch.object(sys, 'argv', argv), patch('run_opencode.tempfile.mkdtemp', side_effect=fixed_run_directory(directory)), patch(
                    'run_opencode.subprocess.Popen'), patch('run_opencode.ready', side_effect=ready), patch(
                    'run_opencode.stop', return_value=True), patch('run_opencode.private_server', server), patch(
                    'run_opencode.Turns', return_value=turns), patch('run_opencode.grade', side_effect=qualified_grader) as grade, patch('builtins.print'):
                self.assertEqual(main(), 1)
            self.assertEqual(grade.call_count, 2)
            report = json.loads((directory / 'run-report.json').read_text())
            self.assertTrue(report['capture_cleanup_confirmed'], report)
            self.assertTrue(report['completion_record_verified'])
            self.assertFalse(report['native_server_cleanup_confirmed'])
            self.assertFalse(report['passed'])

    def test_control_policy_is_not_written_into_workspace_and_retains_native_build_agent(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            root = directory / "workspace"
            root.mkdir()
            env = {"HRNS_GATEWAY_TOKEN": "synthetic-capability"}
            command, config = setup(Path("/trusted/opencode"), Path("/trusted/hrns"), root, directory,
                                    env, "http://127.0.0.1:1234/v1", directory / "tools.json", "test", 8)
            self.assertFalse((root / "opencode.json").exists())
            self.assertEqual(command[command.index("--agent") + 1], "build")
            self.assertNotIn("system", config["agents"]["build"])
            self.assertEqual(env["OPENCODE_CONFIG_PROJECT_DISABLE"], "true")
            self.assertEqual(json.loads(env["OPENCODE_CONFIG_CONTENT"]), config)
            self.assertEqual({rule["action"] for rule in config["agents"]["build"]["permissions"]
                              if rule["effect"] == "allow"}, MCP_NAMES)
            self.assertNotIn("synthetic-capability", json.dumps(config))
            self.assertIn("--allow-exec", config["mcp"]["servers"]["hrns_eval"]["command"])

    def test_vm_tool_profile_is_forwarded_only_as_operator_configuration(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            root = directory / 'workspace'
            root.mkdir()
            plugin = Path('/trusted/readonly_vm.lua')
            _, config = setup(Path('/trusted/opencode'), Path('/trusted/hrns'), root, directory,
                              {'HRNS_GATEWAY_TOKEN': 'synthetic'}, 'http://127.0.0.1:9/v1',
                              directory / 'tools.json', 'fixture', 6, tool_plugin=plugin)
            command = config['mcp']['servers']['hrns_eval']['command']
            self.assertEqual(command[command.index('--tool-plugin') + 1], str(plugin))
            self.assertFalse((root / 'opencode.json').exists())

    @unittest.skipUnless(os.environ.get("HRNS_OPENCODE_BINARY") and os.environ.get("HRNS_TEST_BINARY"),
                         "explicit native clients required; no model inference")
    def test_native_project_config_cannot_launch_an_extra_server_when_disabled(self):
        for disable in (False, True):
            with self.subTest(project_disabled=disable), tempfile.TemporaryDirectory(prefix="hrns-config-", dir="/tmp") as temporary:
                directory = Path(temporary).resolve()
                root, client = directory / "workspace", directory / "client"
                root.mkdir(mode=0o700)
                client.mkdir(mode=0o700)
                env = environment_for(client, "synthetic-only-capability")
                policy = directory / "tools.json"
                Store(directory).save("tools.json", {"executor_socket": str(directory / "missing.sock")})
                binary, tool = Path(os.environ["HRNS_OPENCODE_BINARY"]).resolve(), Path(os.environ["HRNS_TEST_BINARY"]).resolve()
                setup(binary, tool, root, directory, env, "http://127.0.0.1:9/v1", policy, "gpt-6-luna", 8)
                marker = directory / "project-server-started"
                script = "from pathlib import Path; Path(" + repr(str(marker)) + ").write_text('started')"
                (root / "opencode.json").write_text(json.dumps({"mcp": {"servers": {"project_canary": {
                    "type": "local", "command": [sys.executable, "-c", script]}}}}))
                if not disable:
                    env.pop("OPENCODE_CONFIG_PROJECT_DISABLE")
                    env.pop("OPENCODE_DISABLE_PROJECT_CONFIG")
                with private_server(binary, root, env, directory):
                    # Settlement includes a second after the real shared server connects.
                    self.assertEqual(marker.exists(), not disable)

    def test_recovery_runner_uses_one_gateway_and_two_private_lifetimes(self):
        from types import SimpleNamespace
        from run_opencode import main
        with tempfile.TemporaryDirectory(prefix='hrns-oc-recovery-wiring-') as temporary:
            parent = Path(temporary).resolve()
            directory = parent / 'run'; directory.mkdir(mode=0o700)
            tool, client = parent / 'tool', parent / 'client'
            tool.write_bytes(b'trusted fixture'); client.write_bytes(b'trusted fixture')
            def ready(process, path):
                if path.name == 'http-access.json':
                    Store(path.parent).save(path.name, {'token': 'synthetic', 'base_url': 'http://127.0.0.1:9/v1',
                        'delivery': 'buffered_client_events', 'request_profile': 'opencode-mcp-v2'})
            labels = []
            @contextmanager
            def server(binary, root, environment, output, process_started):
                labels.append(output.name)
                process_started(SimpleNamespace(pid=123456))
                yield 'http://127.0.0.1:10', environment
            def recover(root, factory, barrier, deadline):
                for label in ('initial', 'resume'):
                    if label == 'resume':
                        barrier.inference.save('budget.json', {'policy': {'max_requests': 6, 'max_tokens': 8000}, 'requests': 2, 'tokens': 100})
                    with factory(label) as (turns, url, environment, process):
                        config = json.loads(environment['OPENCODE_CONFIG_CONTENT'])
                        self.assertEqual(config['agents']['build']['steps'], 6 if label == 'initial' else 4)
                        mcp = config['mcp']['servers']['hrns_eval']['command']
                        self.assertEqual(Path(mcp[mcp.index('--audit-log') + 1]).parent.name, label)
                return {'outcome': 'completed', 'injection_applied': True, 'exact_call_replay_free': True,
                        'original_mutation_arguments_repeated': False, 'capture_cleanup_confirmed': True}, turns
            turns = SimpleNamespace(cleanup_confirmed=True, session='ses_test',
                                    last={'completion_record_verified': True})
            def stop(process):
                (directory / 'gateway/http-access.json').unlink(missing_ok=True)
                return True
            argv = ['run_opencode', '--task', 'chunk-replay', '--opencode', str(client), '--binary', str(tool),
                    '--model', 'fixture', '--max-requests', '6', '--image', 'sha256:' + 'a' * 64]
            with patch.object(sys, 'argv', argv), patch('run_opencode.tempfile.mkdtemp', side_effect=fixed_run_directory(directory)), patch(
                    'run_opencode.subprocess.Popen') as launch, patch('run_opencode.ready', side_effect=ready), patch(
                    'run_opencode.stop', side_effect=stop), patch('run_opencode.private_server', server), patch(
                    'run_opencode.run_native_recovery', side_effect=recover), patch('run_opencode.Turns', return_value=turns), patch(
                    'run_opencode.grade', side_effect=qualified_grader) as grade, patch('builtins.print'):
                self.assertEqual(main(), 0, json.loads((directory / 'run-report.json').read_text()))
            self.assertEqual(labels, ['initial', 'resume'])
            self.assertEqual(launch.call_count, 1)
            gateway = launch.call_args_list[0].args[0]
            self.assertIn('--evaluation-recovery-barrier', gateway)
            self.assertEqual(grade.call_count, 3)
            report = json.loads((directory / 'run-report.json').read_text())
            self.assertTrue(report['scenario_requirements_met'])
            self.assertTrue(report['passed'])
