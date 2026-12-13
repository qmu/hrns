"""Actual Pi worker over SSH stdio with a scripted provider; no model inference."""
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import run_pi_live as runner
from hard_tasks import TASKS, fingerprint


@unittest.skipUnless(os.environ.get('HRNS_PI_HOST') and os.environ.get('HRNS_PI_WORKER')
                     and os.environ.get('HRNS_CONTAINER_HELPER_IMAGE'), 'explicit Pi host, ARM64 worker and grader image required')
class PiLiveControl(unittest.TestCase):
    def test_scripted_repair_crosses_ssh_stdio_and_is_graded_on_mac(self):
        task = next(t for t in TASKS if t['id'] == 'diagnose-restraint-repair')
        class Scripted:
            def __init__(self, binary, directory, model, requests, tokens, deadline):
                self.directory = directory; self.requests = 0; self.action_trace = []; self.last_error_kind = None
                (directory/'inference').mkdir()
                def reply(name, args):
                    return dict(status='completed', output=[dict(type='function_call', namespace='hrns', name=name,
                        call_id=name, arguments=json.dumps(args))], usage=dict(total_tokens=7))
                self.queue = [reply('write', dict(path='solution.cjs', content=task['reference_files']['solution.cjs'])),
                              reply('finish', dict(status='completed', reason_code='offline_fixture', summary='Synthetic repair.',
                                                   handoff='', changed_paths=['solution.cjs']))]
            def complete(self, body):
                self.requests += 1
                (self.directory/'inference/budget.json').write_text(json.dumps(dict(requests=self.requests,
                    tokens=self.requests*7, estimated=False, policy=dict(max_requests=12, max_tokens=48000,
                        model='gpt-6-luna', effort='low', text_verbosity='low', timeout=30))))
                return self.queue.pop(0)
            def close(self): pass
        with tempfile.TemporaryDirectory() as temporary:
            worker = Path(os.environ['HRNS_PI_WORKER']).resolve(strict=True)
            plan = dict(kind='physical_pi_live_task_v1', model='gpt-6-luna', attempts=1, max_requests=12, token_threshold=48000,
                        wall_seconds=180, worker=str(worker), worker_sha256=runner.digest(worker), native_controller=__file__,
                        native_controller_sha256=runner.digest(__file__), source_sha256={}, task=task['id'],
                        task_sha256=fingerprint(task), host=os.environ['HRNS_PI_HOST'], objective='Repair per README.',
                        helper_image=os.environ['HRNS_CONTAINER_HELPER_IMAGE'], docker='/usr/local/bin/docker')
            path = Path(temporary)/'plan.json'; path.write_text(json.dumps(plan)); output = Path(temporary)/'report.json'
            with patch.object(runner, 'NativeBridge', Scripted), \
                 patch.object(runner, 'model_completion_evidence', return_value=dict(all_requests_match=True)), \
                 patch.object(runner, 'attempted_route_evidence', return_value=dict(all_requests_match=True)), \
                 patch('sys.argv', ['runner', '--plan', str(path), '--output', str(output)]), \
                 contextlib.redirect_stdout(io.StringIO()):
                code = runner.main()
            report = json.loads(output.read_text())
            self.assertEqual(code, 0, {k: report.get(k) for k in ('error_type', 'grading', 'pi', 'transport')})
            self.assertTrue(report['remote_cleanup_confirmed'])
            self.assertEqual(report['grading']['functional']['passed'], True)
            self.assertGreater(report['pi']['samples'], 0)
            self.assertEqual(report['pi']['peaks_bytes'].get('VmSwap'), 0)
            if os.environ.get('HRNS_PI_LIVE_CONTROL_OUTPUT'):
                Path(os.environ['HRNS_PI_LIVE_CONTROL_OUTPUT']).write_text(json.dumps(report, indent=2))


if __name__ == '__main__':
    unittest.main()
