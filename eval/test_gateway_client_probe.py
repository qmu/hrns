import copy
import unittest

from gateway_client_probe import budget_verified
from native_requests import OPENCODE_PROFILE


class BudgetEvidenceTests(unittest.TestCase):
    def test_missing_estimated_or_mismatched_route_cannot_prove_budgeted_connectivity(self):
        report = {"model": "test", "budget": {"requests": 2, "estimated": False},
                  "route_receipts": [{"endpoint": "https://api.openai.com/v1/responses", "model": "test",
                    "effort": "low", "request_profile": OPENCODE_PROFILE, "request_number": index} for index in (1, 2)]}
        self.assertTrue(budget_verified(report))
        self.assertFalse(budget_verified({"model": "test"}))
        for field, value in [("endpoint", "https://other.example/responses"), ("model", "other"),
                             ("effort", "high"), ("request_number", 99), ("request_profile", "opencode-mcp-v1")]:
            wrong = copy.deepcopy(report)
            wrong["route_receipts"][0][field] = value
            self.assertFalse(budget_verified(wrong))
        for budget in [{"requests": 2, "estimated": True}, {"requests": 4, "estimated": False}]:
            self.assertFalse(budget_verified(report | {"budget": budget}))


class ProbeCleanupTests(unittest.TestCase):
    def test_teardown_exception_cannot_leave_a_passing_probe(self):
        from contextlib import contextmanager
        import json
        from pathlib import Path
        import subprocess
        import sys
        import tempfile
        from unittest.mock import Mock, patch
        from auth import Store
        from baseline_probe import CaptureCleanupError
        from gateway_client_probe import main
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary).resolve()
            directory = base / 'run'; directory.mkdir(mode=0o700)
            binary = base / 'binary'; binary.write_bytes(b'trusted fixture')
            process = Mock()
            process.poll.return_value = None
            process.wait.return_value = 0
            def start(*args, **kwargs):
                Store(directory / 'gateway').save('http-access.json', {'token': 'synthetic', 'base_url': 'http://127.0.0.1:9/v1',
                    'delivery':'buffered_client_events','request_profile':OPENCODE_PROFILE})
                return process
            process.terminate.side_effect = lambda: (directory / 'gateway/http-access.json').unlink()
            @contextmanager
            def server(*args, **kwargs):
                yield 'http://127.0.0.1:9', {}
                raise CaptureCleanupError('fixture teardown failure')
            argv = ['gateway_client_probe', '--opencode', str(binary), '--binary', str(binary), '--model', 'fixture']
            with patch.object(sys, 'argv', argv), patch('gateway_client_probe.tempfile.mkdtemp', return_value=str(directory)), patch(
                    'gateway_client_probe.subprocess.Popen', side_effect=start), patch(
                    'gateway_client_probe.enable_mcp', return_value=[str(binary), 'run', '--standalone', 'prompt']), patch(
                    'gateway_client_probe.configure', side_effect=lambda *args: args[-1]), patch(
                    'gateway_client_probe.private_server', server), patch('gateway_client_probe.capture',
                    return_value=subprocess.CompletedProcess([], 0, b'', b'')), patch(
                    'gateway_client_probe.assess', return_value={'marker_matched': True, 'tool_events_observed': 1}), patch(
                    'gateway_client_probe.export_opencode', return_value={'completion_record_verified': True}), patch(
                    'gateway_client_probe.budget_verified', return_value=True), patch('builtins.print'):
                self.assertEqual(main(), 1)
            report = json.loads((directory / 'report.json').read_text())
            self.assertTrue(report['completion_record_verified'])
            self.assertFalse(report['native_server_cleanup_confirmed'])
            self.assertFalse(report['passed'])
            self.assertEqual(report['error_type'], 'CaptureCleanupError')
