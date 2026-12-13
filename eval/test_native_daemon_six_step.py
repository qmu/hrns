"""Six real TLS/PDF/Docker stages across native daemon SIGKILL; scripted inference.

The HTTPS checkpoint is an evaluator barrier, not a product service. Credentials
and action policy stay in the parent. Reuse the independent six-stage grader.
"""
import http.server
import json
from pathlib import Path
import ssl
import subprocess
import threading
import time

import test_native_six_step as six


class NativeDaemonSixStepTests(six.NativeSixStepTests):
    checkpoint_step = 'download'

    def execute_pipeline(self, base, root, certs, config, fixture):
        reached, release = threading.Event(), threading.Event()
        visits = []

        class Barrier(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                visits.append(self.path)
                reached.set()
                release.wait(60)
                self.close_connection = True

        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Barrier)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(certs / 'server.pem', certs / 'server.key')
        server.socket = context.wrap_socket(server.socket, server_side=True)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        processes, outputs = [], []
        try:
            configuration = json.loads(config.read_text())
            configuration['max_requests'] = 40
            configuration['command_timeout_secs'] = 60
            config.write_text(json.dumps(configuration))
            policy_path = Path(configuration['secret_broker'])
            policy = json.loads(policy_path.read_text())
            origin = f'https://127.0.0.1:{server.server_port}'
            policy['actions']['checkpoint'] = dict(origins=[origin], secrets=[], ca=str(certs / 'ca.pem'))
            policy_path.write_text(json.dumps(policy))
            plugin = base / 'checkpoint.lua'
            request = json.dumps(dict(action='checkpoint', method='GET', url=origin + '/'+self.checkpoint_step+'-complete'))
            plugin.write_text("hrns.on('pipeline_step',function(e) if e.step==" + json.dumps(self.checkpoint_step) + " and e.status=='completed' then "
                              "host.exec({'hrns-broker'," + json.dumps(request) + "},60) end end)")
            queue = base / 'queue'
            job = base / 'job.json'
            job.write_text(json.dumps(dict(id='six', prompt='Run pipeline.json')))
            env = {'PATH': '', 'HOME': str(base)}
            queued = subprocess.run([str(six.BIN), 'queue', str(queue), 'enqueue', str(job)],
                                    capture_output=True, env=env, timeout=10)
            self.assertEqual(queued.returncode, 0, queued.stderr)
            messages = json.loads(fixture.read_text())
            specification = json.loads((root / 'pipeline.json').read_text())
            completed_count = next(i for i, step in enumerate(specification['steps'], 1)
                                   if step['id'] == self.checkpoint_step)
            finishes = [i+1 for i, message in enumerate(messages)
                        if any(t.get('function', {}).get('name') == 'finish'
                               for t in message.get('choices', [{}])[0].get('message', {}).get('tool_calls', []))]
            boundary = finishes[completed_count-1]
            self.assertGreater(boundary, 1)
            command = [str(six.BIN), '--daemon', str(queue), '--root', str(root), '--config', str(config),
                       '--plugin', str(plugin), '--fixture', str(fixture), '--allow-exec']

            def launch():
                p = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
                processes.append(p)
                return p

            def wait(predicate, process, seconds):
                deadline = time.monotonic() + seconds
                while time.monotonic() < deadline:
                    if predicate():
                        return
                    if process.poll() is not None:
                        out, err = process.communicate()
                        self.fail(f'daemon exited {process.returncode}: {out!r} {err!r}')
                    time.sleep(.05)
                self.fail('daemon checkpoint/completion timed out')

            first = launch()
            wait(reached.is_set, first, 60)
            # Resolve the exact durable path from the queue, not session assumptions.
            state = json.loads((queue / '.hrns/queue.record').read_text())
            report_path = root / state['jobs'][0]['pipeline_reports'][0]
            checkpoint = report_path.read_bytes()
            before = json.loads(checkpoint)
            self.assertEqual([s['status'] for s in before['steps']],
                             ['completed'] * completed_count + ['pending'] * (6-completed_count))
            first.kill()
            outputs.append(first.communicate(timeout=10))
            release.set()
            fixture.write_text(json.dumps(messages[boundary:-1]))
            second = launch()

            def completed():
                state = json.loads((queue / '.hrns/queue.record').read_text())
                return len(state['jobs']) == 2 and state['jobs'][1]['status'] == 'returned'

            wait(completed, second, 60)
            second.terminate()
            outputs.append(second.communicate(timeout=10))
            self.assertEqual(second.returncode, 0, outputs[-1][1])
            state = json.loads((queue / '.hrns/queue.record').read_text())
            self.assertEqual([j['status'] for j in state['jobs']], ['unknown', 'returned'])
            self.assertEqual(state['jobs'][1]['pipeline_outcome'], 'completed')
            after = json.loads(report_path.read_text())
            self.assertEqual(after['steps'][:completed_count], before['steps'][:completed_count])
            self.assertEqual((report_path.parent / 'resume-1-before.json').read_bytes(), checkpoint)
            self.assertEqual(visits, ['/'+self.checkpoint_step+'-complete'])
            final_report = report_path.read_bytes()
            fixture.write_text('[]')
            idle = subprocess.Popen([*command, '--daemon-wakes', '1'], stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, env=env)
            processes.append(idle)
            outputs.append(idle.communicate(timeout=15))
            self.assertEqual(idle.returncode, 0, outputs[-1][1])
            self.assertEqual(report_path.read_bytes(), final_report)
            self.assertEqual(len(json.loads((queue / '.hrns/queue.record').read_text())['jobs']), 2)
            self.pipeline_report_path = report_path
            return subprocess.CompletedProcess(command, 0, b''.join(o for o, _ in outputs),
                                               b''.join(e for _, e in outputs))
        finally:
            release.set()
            for process in processes:
                if process.poll() is None:
                    process.kill()
                process.communicate(timeout=10)
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)


class NativeDaemonBrowserSixStepTests(NativeDaemonSixStepTests):
    browser = True


class NativeDaemonUploadedSixStepTests(NativeDaemonSixStepTests):
    browser = True
    checkpoint_step = 's3'


class NativeDaemonRetainedNoPythonSixStepTests(NativeDaemonSixStepTests):
    """Owner loss after download; retained generated extractor and native tools."""
    browser = True
    python_free = True
    retained_extractor = True
    image = six.NativeSixStepNoPythonTests.image

    def run_pipeline(self, base, root, certs, secrets, site, store):
        requests = []
        original = store.RequestHandlerClass
        class Audited(original):
            def do_PUT(self):
                requests.append(('PUT', self.path))
                super().do_PUT()

            def do_POST(self):
                requests.append(('POST', self.path))
                super().do_POST()

        store.RequestHandlerClass = Audited
        super().run_pipeline(base, root, certs, secrets, site, store)
        self.assertEqual([path for method, path in requests if method == 'PUT'],
            ['/s3/reports/2026-09.duckdb'])
        expected = sorted('/drive/invoices/' + row['number'] + '.pdf' for row in
            json.loads((six.ROOT / 'eval/mockworld/invoices.json').read_text())
            if row['date'].startswith('2026-09'))
        self.assertEqual(sorted(path for method, path in requests if method == 'POST'), expected)


class NativeDaemonRetainedNoPythonUploadedSixStepTests(NativeDaemonRetainedNoPythonSixStepTests):
    """Owner loss after an external database upload; do not replay its PUT."""
    checkpoint_step = 's3'


class NativeDaemonRetainedProductRecipesTests(NativeDaemonRetainedNoPythonUploadedSixStepTests):
    """Retained extractor and selectable product recipes through owner loss."""
    product_recipes = True


class NativeDaemonProductRecipesTests(NativeDaemonRetainedProductRecipesTests):
    """All native product recipes survive owner loss after the external S3 write."""
    retained_extractor = False


class NativeDaemonRetainedGeneratedCsvTests(NativeDaemonRetainedProductRecipesTests):
    """Resume after S3 using unchanged generated extractor and CSV sources."""
    retained_csv = True


class NativeDaemonRetainedGeneratedCsvAfterDownloadTests(NativeDaemonRetainedNoPythonSixStepTests):
    """Resume both generated task stages after a completed PDF download."""
    product_recipes = True
    retained_csv = True
