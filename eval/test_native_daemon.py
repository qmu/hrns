"""Native durable queue/parent controls; real workers, scripted HTTP/fixtures only."""
import http.server
import fcntl
import hashlib
import json
import os
import signal
import socket
import struct
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest

from test_native_web import call, finish

ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get('HRNS_DAEMON_BIN', ROOT / 'target/debug/hrns'))


class NativeDaemonTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='hrns-daemon-', dir='/tmp')
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / 'workspace'
        self.root.mkdir()
        self.queue = self.base / 'queue'
        self.env = {'PATH': '', 'HOME': str(self.base)}
        self.fixture = self.base / 'fixture.json'
        self.fixture.write_text(json.dumps([call('write', {'path': 'written.txt', 'content': 'native daemon'}),
                                            {'role': 'assistant', 'content': 'Task returned.'}]))
        self.processes = []
        self.addCleanup(self.stop_all)

    def stop_all(self):
        for p in self.processes:
            if p.poll() is None:
                p.terminate()
            try:
                p.communicate(timeout=8)
            except subprocess.TimeoutExpired:
                p.kill()
                p.communicate(timeout=3)

    def enqueue(self, name, prompt=None, **fields):
        file = self.base / (name + '.json')
        file.write_text(json.dumps({'id': name, 'prompt': prompt or name, **fields}))
        return subprocess.run([str(BIN), 'queue', str(self.queue), 'enqueue', str(file)],
                              capture_output=True, env=self.env, timeout=10)

    def state(self):
        path = self.queue / '.hrns/queue.record'
        return json.loads(path.read_text()) if path.exists() else {'jobs': []}

    def until(self, condition, seconds=12):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            result = condition()
            if result:
                return result
            time.sleep(.05)
        self.fail('condition timed out: ' + json.dumps(self.state()))

    def launch(self, extra=(), fixture=True):
        command = [str(BIN), '--daemon', str(self.queue), '--root', str(self.root), *extra]
        if fixture:
            command += ['--fixture', str(self.fixture)]
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.env)
        self.processes.append(process)
        return process

    def test_goal_wait_restart_and_resume_share_identity_and_total_allowance(self):
        self.goal_wait_restart_scenario(False)

    def test_goal_wait_restart_and_resume_with_checkpoint_slots(self):
        self.goal_wait_restart_scenario(True)

    def test_goal_duplicate_json_keys_stop_before_resumed_inference(self):
        self.goal_wait_restart_scenario(False, duplicate_keys=True)

    def test_goal_duplicate_slot_keys_stop_before_resumed_inference(self):
        self.goal_wait_restart_scenario(True, duplicate_keys=True)

    def goal_wait_restart_scenario(self, slots, duplicate_keys=False):
        requests = []
        objective = 'Retain this original goal through waiting and owner replacement.'
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass
            def do_POST(self):
                request = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                is_goal = any(m.get('role') == 'user' and m.get('content') == objective
                              for m in request['messages'])
                requests.append((is_goal, request))
                goal_calls = sum(g for g, _ in requests)
                if is_goal:
                    response = call('plan', {'finish': 'Recorded current result.',
                                            **({'finish_status': 'partial'} if goal_calls == 1 else {})})
                    if goal_calls == 1:
                        continuation = call('goal', {'next_status': 'waiting',
                            'reason': 'Wait for the scheduled dependency.', 'wait_seconds': 5})
                        response['choices'][0]['message']['tool_calls'].insert(
                            0, continuation['choices'][0]['message']['tool_calls'][0])
                else:
                    response = {'choices': [{'message': {'role': 'assistant', 'content': 'Side work returned.'},
                                             'finish_reason': 'stop'}]}
                response['usage'] = {'prompt_tokens': 5, 'completion_tokens': 10, 'total_tokens': 15}
                body = json.dumps(response).encode()
                self.send_response(200)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        config = self.base / 'goal-http.json'
        config.write_text(json.dumps({'base_url': f'http://127.0.0.1:{server.server_port}/v1',
            'model': 'scripted', 'max_retries': 0, 'max_requests': 2, 'max_total_tokens': 1000}))
        self.assertEqual(self.enqueue('goal-one', objective, goal={'max_iterations': 3,
            'max_requests': 2, 'token_threshold': 5000, 'iteration_seconds': 60,
            'deadline': int(time.time()) + 600}).returncode, 0)
        first = self.launch(['--config', str(config), *(['--checkpoint-slots'] if slots else [])], fixture=False)
        self.until(lambda: self.state()['jobs'][0].get('goal_progress', {}).get('status') == 'waiting')
        initial = self.state()['jobs'][0]
        session = initial['session']
        self.assertEqual(initial['goal_progress']['iterations'], 1)
        first.terminate()
        _, error = first.communicate(timeout=8)
        self.assertEqual(first.returncode, 0, error)
        if duplicate_keys:
            path=self.root/'.hrns'/f'{session}.json';saved=path.read_bytes()
            if slots:
                capacity=int.from_bytes(saved[8:12],'little');committed=[]
                for slot in range(2):
                    at=12+slot*(16+36+capacity);seal=saved[at:at+16]
                    generation=int.from_bytes(seal[:8],'little');complement=int.from_bytes(seal[8:],'little')
                    if len(seal)==16 and generation and generation^complement==(1<<64)-1:committed.append((generation,at))
                generation,at=max(committed);length=int.from_bytes(saved[at+16:at+20],'little');payload=saved[at+52:at+52+length]
            else:payload=saved
            altered=b'{"id":'+json.dumps(session).encode()+b','+payload[1:]
            if slots:
                self.assertLessEqual(len(altered),capacity)
                updated=bytearray(saved);metadata=len(altered).to_bytes(4,'little')+hashlib.sha256(generation.to_bytes(8,'little')+altered).digest()
                updated[at+16:at+52]=metadata;updated[at+52:at+52+len(altered)]=altered;saved=bytes(updated)
            else:saved=altered
            with path.open('wb') as stream:stream.write(saved);stream.flush();os.fsync(stream.fileno())
            second=self.launch(['--config',str(config),*(['--checkpoint-slots'] if slots else [])],fixture=False)
            self.until(lambda:self.state()['jobs'][0]['status'] in ['returned','failed','unknown'],seconds=18)
            final=self.state();second.terminate();_,error=second.communicate(timeout=8)
            if evidence:=os.environ.get('HRNS_GOAL_DUPLICATE_EVIDENCE'):
                out=Path(evidence)/('slots' if slots else 'json');out.mkdir(parents=True,exist_ok=False)
                (out/'altered.bin').write_bytes(saved);(out/'after.bin').write_bytes(path.read_bytes())
                (out/'queue.json').write_text(json.dumps(final,indent=2));(out/'requests.json').write_text(json.dumps(requests,indent=2));(out/'stderr.log').write_bytes(error)
            self.assertEqual(len(requests),1,'corrupt resumed state reached inference')
            self.assertNotEqual(final['jobs'][0]['goal_progress']['status'],'claimed_completed')
            self.assertEqual(path.read_bytes(),saved,'invalid state was normalized before rejection')
            return
        self.assertEqual(self.enqueue('side-work').returncode, 0)
        second = self.launch(['--config', str(config), *(['--checkpoint-slots'] if slots else [])], fixture=False)
        self.until(lambda: self.state()['jobs'][0].get('goal_progress', {}).get('status') == 'claimed_completed', seconds=18)
        final = self.state()['jobs'][0]
        self.assertEqual(final['session'], session)
        self.assertEqual((self.root/'.hrns'/f'{session}.json').read_bytes().startswith(b'HRNSCP02'),slots)
        self.assertEqual(final['status'], 'returned')
        self.assertEqual(final['goal_progress']['iterations'], 2)
        self.assertEqual(final['goal_progress']['revision'], 2)
        self.assertEqual(final['usage']['requests'], 2)
        self.assertEqual(final['usage']['tokens'], 30)
        self.assertEqual([g for g, _ in requests], [True, False, True])
        self.assertEqual(self.state()['usage_totals']['requests'], 3)
        self.assertEqual(self.state()['usage_totals']['tokens'], 45)
        self.assertEqual([m['content'] for m in requests[2][1]['messages'] if m.get('role') == 'user'],
            [objective, 'Continue the existing task. Inspect current state before repeating any side effects.'])
        for is_goal, request in requests:
            if is_goal:
                self.assertEqual(sum(m.get('role') == 'user' and m.get('content') == objective
                                     for m in request['messages']), 1)
        self.assertGreater(len(requests[2][1]['messages']), len(requests[0][1]['messages']))
        second.terminate()
        _, error = second.communicate(timeout=8)
        self.assertEqual(second.returncode, 0, error)

    def test_goal_note_wakes_waiting_owner_preserving_objective_and_allowance(self):
        self.goal_note_scenario()

    def test_tui_supplies_information_to_existing_waiting_goal(self):
        self.goal_note_scenario(use_tui=True)

    def test_late_note_prevents_native_stale_completion(self):
        self.goal_note_scenario(late=True)

    def test_atomic_goal_wait_finishes_one_request_then_accepts_information(self):
        self.goal_note_scenario(atomic_wait=True)

    def test_overlong_atomic_wait_accepts_early_note_without_expanding_grant(self):
        self.goal_note_scenario(atomic_wait=True, wait_seconds=86400)

    def test_overlong_wait_restores_slots_then_accepts_early_note(self):
        self.goal_note_scenario(atomic_wait=True, wait_seconds=86400, restart=True, slots=True)

    def goal_note_scenario(self, use_tui=False, late=False, atomic_wait=False, wait_seconds=120, restart=False, slots=False):
        requests = []
        release = threading.Event()
        self.addCleanup(release.set)
        objective = 'Retain this original goal through waiting and owner replacement.'
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass
            def do_POST(self):
                request = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                is_goal = any(m.get('role') == 'user' and m.get('content') == objective
                              for m in request['messages'])
                requests.append((is_goal, request))
                goal_calls = sum(g for g, _ in requests)
                if late and goal_calls == 1:
                    release.wait(20)
                if is_goal:
                    response = call('plan', {'finish': 'Recorded current result.',
                                            **({'finish_status': 'partial'} if goal_calls == 1 and not late else {})})
                    if goal_calls == 1 and not late:
                        continuation = call('goal', {'next_status': 'waiting',
                            'reason': 'Wait for the scheduled dependency.', 'wait_seconds': wait_seconds})
                        response['choices'][0]['message']['tool_calls'].insert(
                            0, continuation['choices'][0]['message']['tool_calls'][0])
                        if atomic_wait:
                            response = call('goal', {'next_status': 'waiting',
                                'reason': 'Wait for the scheduled dependency.', 'wait_seconds': wait_seconds,
                                'finish': True})
                    elif atomic_wait:
                        read_goal = call('goal', {})['choices'][0]['message']['tool_calls'][0]
                        read_goal['id'] = 'read-resumed-goal'
                        response['choices'][0]['message']['tool_calls'].insert(0, read_goal)
                else:
                    response = {'choices': [{'message': {'role': 'assistant', 'content': 'Side work returned.'},
                                             'finish_reason': 'stop'}]}
                response['usage'] = {'prompt_tokens': 5, 'completion_tokens': 10, 'total_tokens': 15}
                body = json.dumps(response).encode()
                self.send_response(200)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        config = self.base / 'goal-http.json'
        config.write_text(json.dumps({'base_url': f'http://127.0.0.1:{server.server_port}/v1',
            'model': 'scripted', 'max_retries': 0, 'max_requests': 2, 'max_total_tokens': 1000}))
        self.assertEqual(self.enqueue('goal-one', objective, goal={'max_iterations': 3,
            'max_requests': 2, 'token_threshold': 5000, 'iteration_seconds': 60,
            'deadline': int(time.time()) + 600}).returncode, 0)
        launch_args=['--config',str(config),*(['--checkpoint-slots'] if slots else [])]
        first = self.launch(launch_args, fixture=False)
        if late:
            self.until(lambda: len(requests) == 1)
        else:
            self.until(lambda: self.state()['jobs'][0].get('goal_progress', {}).get('status') == 'waiting')
        initial = self.state()['jobs'][0]
        session = initial['session']
        self.assertEqual(initial['goal_progress']['iterations'], 1)
        if wait_seconds>=600:
            self.assertEqual(initial['not_before'],initial['goal']['deadline'])
        if restart:
            first.terminate();_,error=first.communicate(timeout=8)
            self.assertEqual(first.returncode,0,error)
            first=self.launch(launch_args,fixture=False)
        note_file = self.base / 'additional-information.json'
        if use_tui:
            from test_native_terminal import Terminal
            terminal = Terminal(self.root, self.fixture,
                ('--config', str(config), '--queue', str(self.queue), '--no-queue-autostart'), binary=BIN)
            self.addCleanup(terminal.close)
            terminal.wait('| C:', seconds=15)
            terminal.send('/queue-note goal-one The dependency is ready.\r')
            terminal.wait('を保存しました', seconds=15)
            note = self.state()['jobs'][0]['goal_notes'][0]
            terminal.send('/job goal-one\r')
            terminal.wait('追加情報: 1件', seconds=10)
            mark=len(terminal.data);terminal.send('\x1b');terminal.wait('| C:',mark,seconds=10)
            terminal.send('/quit\r')
            self.assertEqual(terminal.finish(), 0)
        else:
            note = {'id': 'dependency-ready', 'text': 'The dependency is ready.'}
        note_file.write_text(json.dumps(note))
        command = [str(BIN), 'queue', str(self.queue), 'note', 'goal-one', str(note_file)]
        sent = subprocess.run(command, capture_output=True, env=self.env, timeout=10)
        self.assertEqual(sent.returncode, 0, sent.stderr)
        duplicate = subprocess.run(command, capture_output=True, env=self.env, timeout=10)
        self.assertEqual(duplicate.returncode, 0, duplicate.stderr)
        self.assertTrue(json.loads(duplicate.stdout)['duplicate'])
        release.set()
        second = first
        self.until(lambda: self.state()['jobs'][0].get('goal_progress', {}).get('status') == 'claimed_completed', seconds=18)
        final = self.state()['jobs'][0]
        self.assertEqual(final['session'], session)
        self.assertEqual(final['status'], 'returned')
        self.assertEqual(final['goal_notes_delivered'], 1)
        if use_tui:
            terminal = Terminal(self.root, self.fixture,
                ('--config', str(config), '--queue', str(self.queue), '--no-queue-autostart'), binary=BIN)
            try:
                terminal.wait('| C:', seconds=15)
                terminal.send('/job goal-one\r')
                terminal.wait('受領済み 1件 · 未確定 0件', seconds=15)
                terminal.wait('The dependency is ready.', seconds=10)
                terminal.wait('完了申告', seconds=10)
                if os.environ.get('HRNS_GOAL_DETAIL_EVIDENCE'):
                    output=Path(os.environ['HRNS_GOAL_DETAIL_EVIDENCE']);output.mkdir()
                    (output/'terminal.txt').write_bytes(terminal.data)
                    (output/'final-job.json').write_text(json.dumps(final,indent=2)+'\n')
                    (output/'model-requests.json').write_text(json.dumps(requests,indent=2)+'\n')
                mark=len(terminal.data);terminal.send('\x1b');terminal.wait('| C:',mark,seconds=10)
                terminal.send('/quit\r')
                self.assertEqual(terminal.finish(),0)
            finally:terminal.close()
        status = subprocess.run([str(BIN), 'queue', str(self.queue), 'status'],
                                capture_output=True, env=self.env, timeout=10)
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertNotIn(b'The dependency is ready.', status.stdout)

        self.assertEqual(final['prompt'], objective)
        self.assertEqual(final['goal'],initial['goal'])
        if atomic_wait:
            raw_session=(self.root/'.hrns'/(session+'.json')).read_bytes()
            payload=raw_session
            if slots:
                self.assertEqual(raw_session[:8],b'HRNSCP02')
                capacity=int.from_bytes(raw_session[8:12],'little');sealed=[]
                self.assertGreaterEqual(capacity,16*1024)
                self.assertEqual(capacity&(capacity-1),0)
                self.assertLessEqual(len(raw_session),12+2*(52+capacity))
                for slot in range(2):
                    at=12+slot*(52+capacity)
                    if at+16>len(raw_session):continue
                    generation=int.from_bytes(raw_session[at:at+8],'little')
                    inverse=int.from_bytes(raw_session[at+8:at+16],'little')
                    if generation and generation^inverse==(1<<64)-1:sealed.append((generation,at))
                self.assertTrue(sealed)
                self.assertEqual(len({g for g,_ in sealed}),len(sealed))
                generation,at=max(sealed)
                self.assertGreaterEqual(len(raw_session),at+52)
                size=int.from_bytes(raw_session[at+16:at+20],'little')
                self.assertLessEqual(size,capacity)
                payload=raw_session[at+52:at+52+size]
                self.assertEqual(len(payload),size)
                self.assertEqual(hashlib.sha256(generation.to_bytes(8,'little')+payload).digest(),raw_session[at+20:at+52])
            saved_session=json.loads(payload)
            views = []
            for message in saved_session['messages']:
                if message.get('role') == 'tool' and message.get('tool_call_id') == 'read-resumed-goal':
                    views.append(json.loads(message['content']))
            self.assertEqual(len(views), 1)
            self.assertEqual(views[0]['goal']['status'], 'waiting')
            self.assertEqual(views[0]['goal']['revision'], 1)
            self.assertEqual(views[0]['current_invocation']['status'], 'running')
            self.assertEqual(views[0]['current_invocation']['next_partial_status'], 'active')
            self.assertFalse(views[0]['current_invocation']['finish_requested'])
        self.assertEqual(final['goal_progress']['iterations'], 2)
        self.assertEqual(final['goal_progress']['revision'], 2)
        self.assertEqual(final['usage']['requests'], 2)
        self.assertEqual(final['usage']['tokens'], 30)
        self.assertEqual([g for g, _ in requests], [True, True])
        self.assertEqual(self.state()['usage_totals']['requests'], 2)
        self.assertEqual(self.state()['usage_totals']['tokens'], 30)
        self.assertEqual([m['content'] for m in requests[1][1]['messages'] if m.get('role') == 'user'],
            [objective, f"Additional parent information for the existing goal ({note['id']}):\nThe dependency is ready."])
        for is_goal, request in requests:
            if is_goal:
                self.assertEqual(sum(m.get('role') == 'user' and m.get('content') == objective
                                     for m in request['messages']), 1)
        self.assertGreater(len(requests[1][1]['messages']), len(requests[0][1]['messages']))
        second.terminate()
        _, error = second.communicate(timeout=8)
        self.assertEqual(second.returncode, 0, error)
        if evidence := os.environ.get('HRNS_GOAL_NOTE_EVIDENCE'):
            destination = Path(evidence) / ('overlong-restart-slots' if restart and slots else 'overlong' if wait_seconds>=600 else 'atomic-wait' if atomic_wait else 'late' if late else 'tui' if use_tui else 'cli')
            destination.mkdir(parents=True, exist_ok=False)
            for name, value in [('requests.json', requests), ('initial.json', initial),
                                ('final.json', final), ('queue.json', self.state())]:
                (destination / name).write_text(json.dumps(value, indent=2))
            (destination / 'stderr.log').write_bytes(error)
            (destination / 'note-ack.json').write_bytes(sent.stdout)
            (destination / 'duplicate-ack.json').write_bytes(duplicate.stdout)
            if atomic_wait:
                (destination / 'session.json').write_text(json.dumps(saved_session, indent=2))
                if slots:(destination/'checkpoint.bin').write_bytes(raw_session)
            if use_tui:
                (destination / 'terminal.ansi').write_bytes(terminal.data)


    def test_goal_estimated_usage_stops_without_reentry(self):
        self.assertEqual(self.enqueue('uncertain-goal', goal={'max_iterations': 3,
            'max_requests': 8, 'token_threshold': 5000, 'iteration_seconds': 60,
            'deadline': int(time.time()) + 600}).returncode, 0)
        parent = self.launch()
        self.until(lambda: self.state()['jobs'][0]['status'] == 'unknown')
        job = self.state()['jobs'][0]
        self.assertEqual(job['goal_progress']['iterations'], 1)
        self.assertEqual(job['goal_progress']['status'], 'unknown')
        self.assertTrue(job['usage']['estimated'])
        self.assertTrue(job['effects_may_have_occurred'])
        parent.terminate()
        parent.communicate(timeout=8)
        replacement = self.launch()
        self.until(lambda: self.state().get('owner_pid') == replacement.pid or
                   self.state().get('recovery', {}).get('owner_generation', 0) > 1)
        self.assertEqual(self.state()['jobs'][0]['goal_progress']['iterations'], 1)
        self.assertEqual(self.state()['jobs'][0]['status'], 'unknown')

    def goal_quantum_scenario(self, overrides, goal_requests=3, prepare_spend=False, goal_tokens=5000, goal_iterations=3):
        requests = []
        objective = 'Keep this goal and verify the pending work.'
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_): pass
            def do_POST(self):
                request = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                requests.append(request)
                item = {'id': 'work', 'description': 'Inspect retained work.',
                        'status': 'pending' if len(requests) == 1 else 'done'}
                if len(requests) > 1: item['evidence'] = 'Synthetic provider observed the retained context.'
                response = call('plan', {'items': [item],
                    **({'finish': 'Synthetic check completed.'} if len(requests) > 1 else {})})
                response['usage'] = {'prompt_tokens': 5, 'completion_tokens': 10, 'total_tokens': 15}
                body = json.dumps(response).encode()
                self.send_response(200); self.send_header('Content-Length', str(len(body))); self.end_headers()
                self.wfile.write(body)
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        config = self.base / 'quantum-config.json'
        config.write_text(json.dumps({'base_url': f'http://127.0.0.1:{server.server_port}/v1',
            'model': 'scripted', 'max_requests': 4, 'max_total_tokens': 1000, 'max_retries': 0, **overrides}))
        extra = ['--config', str(config)]
        if prepare_spend:
            plugin = self.base / 'preparation.lua'
            plugin.write_text("hrns.on('before_request',function(_,state) if state.goal_v1.revision==0 then "
                "host.complete({messages={{role='user',content='Synthetic preparatory inference.'}}}) end end)")
            extra += ['--plugin', str(plugin)]
        self.assertEqual(self.enqueue('quantum', objective, goal={'max_iterations': goal_iterations,
            'max_requests': goal_requests, 'token_threshold': goal_tokens, 'iteration_seconds': 60,
            'deadline': int(time.time()) + 600}).returncode, 0)
        parent = self.launch(extra, fixture=False)
        stopped = goal_requests == 1 or goal_tokens == 10 or goal_iterations == 1
        expected = 'stopped' if stopped else 'claimed_completed'
        self.until(lambda: self.state()['jobs'][0].get('goal_progress', {}).get('status') == expected)
        job = self.state()['jobs'][0]
        calls = 1 if stopped else 2
        self.assertEqual(len(requests), calls)
        self.assertEqual(job['goal_progress']['iterations'], calls)
        self.assertEqual(job['goal_progress']['revision'], calls)
        self.assertEqual(job['usage']['requests'], calls)
        self.assertEqual(job['usage']['tokens'], calls * 15)
        self.assertEqual(job['goal']['max_requests'], goal_requests)
        self.assertEqual(self.state()['usage_totals']['requests'], calls)
        self.assertEqual(self.state()['usage_totals']['tokens'], calls * 15)
        if calls == 2:
            self.assertEqual(sum(m.get('role') == 'user' and m.get('content') == objective
                                 for m in requests[-1]['messages']), 1)
            if not prepare_spend:
                self.assertIn('Inspect retained work.', json.dumps(requests[-1]))
                self.assertEqual([m['content'] for m in requests[-1]['messages'] if m.get('role') == 'user'], [objective])
                self.assertEqual([m for m in requests[-1]['messages'] if m.get('role') != 'system'][-1]['role'], 'tool')
        else:
            self.assertEqual(job['goal_progress']['reason'],
                'request limit' if goal_requests == 1 else 'token threshold' if goal_tokens == 10 else 'iteration limit')
        events = [json.loads(line) for line in (self.root / '.hrns' / (job['session'] + '.jsonl')).read_text().splitlines()]
        self.assertEqual(sum(e.get('type') == 'iteration_yield' for e in events), 1)
        parent.terminate(); _, error = parent.communicate(timeout=8)
        self.assertEqual(parent.returncode, 0, error)

    def test_goal_request_quantum_resumes_within_original_cumulative_allowance(self):
        self.goal_quantum_scenario({'max_requests': 1})

    def test_goal_token_quantum_resumes_and_keeps_measured_overshoot(self):
        self.goal_quantum_scenario({'max_total_tokens': 10})

    def test_goal_turn_quantum_resumes_without_replaying_prior_tool(self):
        self.goal_quantum_scenario({'max_turns': 1})

    def test_goal_preparation_spend_yields_before_another_inference_dispatch(self):
        self.goal_quantum_scenario({'max_requests': 1}, prepare_spend=True)

    def test_goal_original_request_cap_stops_without_another_model_call(self):
        self.goal_quantum_scenario({'max_requests': 1}, goal_requests=1)

    def test_goal_original_token_threshold_stops_and_keeps_final_overshoot(self):
        self.goal_quantum_scenario({}, goal_tokens=10)

    def test_goal_original_iteration_limit_stops_without_another_model_call(self):
        self.goal_quantum_scenario({'max_requests': 1}, goal_iterations=1)

    def goal_broker_stop_scenario(self, stage):
        plugin = self.base / 'hard-broker-stop.lua'
        plugin.write_text("local stop=" + ('true' if stage == 'initial' else 'false') +
            ";local original=host.budget_status;host.budget_status=function() "
            "local b=original();if stop then b.broker_requests_remaining=0 end;return b end;" +
            ("hrns.on('before_request',function() stop=true end)" if stage == 'preparation' else
             "hrns.on('tool_end',function() stop=true end)" if stage == 'turn' else ''))
        self.assertEqual(self.enqueue('broker-stop', goal={'max_iterations': 3,
            'max_requests': 3, 'token_threshold': 5000, 'iteration_seconds': 60,
            'deadline': int(time.time()) + 600}).returncode, 0)
        extra = ['--plugin', str(plugin)]
        if stage == 'turn':
            response = call('plan', {'items': [{'id': 'work', 'description': 'More work.', 'status': 'pending'}]})
            response['usage'] = {'prompt_tokens': 3, 'completion_tokens': 4, 'total_tokens': 7}
            self.fixture.write_text(json.dumps([response]))
            config = self.base / 'one-turn.json'; config.write_text(json.dumps({'max_turns': 1}))
            extra += ['--config', str(config)]
        parent = self.launch(extra)
        self.until(lambda: self.state()['jobs'][0].get('goal_progress', {}).get('status') == 'blocked')
        job = self.state()['jobs'][0]
        self.assertEqual(job['goal_progress']['iterations'], 1)
        self.assertEqual(job['usage']['requests'], 1 if stage == 'turn' else 0)
        self.assertEqual(job['usage']['tokens'], 7 if stage == 'turn' else 0)
        events = [json.loads(line) for line in (self.root / '.hrns' / (job['session'] + '.jsonl')).read_text().splitlines()]
        self.assertFalse(any(e.get('type') == 'iteration_yield' for e in events))
        self.assertEqual(sum(e.get('type') == 'broker_budget_stop' for e in events), 1)
        parent.terminate(); _, error = parent.communicate(timeout=8)
        self.assertEqual(parent.returncode, 0, error)

    def test_goal_quantum_never_overrides_a_hard_broker_stop(self):
        self.goal_broker_stop_scenario('initial')

    def test_goal_preparation_broker_stop_precedes_inference_yield(self):
        self.goal_broker_stop_scenario('preparation')

    def test_goal_turn_broker_stop_precedes_turn_limit_yield(self):
        self.goal_broker_stop_scenario('turn')

    def test_goal_sigkill_during_inference_preserves_effect_and_never_replays(self):
        arrived, release = threading.Event(), threading.Event()
        requests = []
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_): pass
            def do_POST(self):
                requests.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                if len(requests) == 1:
                    response = call('write', {'path': 'effect.txt', 'content': 'One observed effect.'})
                else:
                    arrived.set(); release.wait(20)
                    response = call('plan', {'finish': 'Synthetic final result.'})
                response['usage'] = {'prompt_tokens': 5, 'completion_tokens': 10, 'total_tokens': 15}
                body = json.dumps(response).encode()
                self.send_response(200); self.send_header('Content-Length', str(len(body))); self.end_headers()
                try: self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError): pass
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        def close(): release.set(); server.shutdown(); server.server_close()
        self.addCleanup(close)
        config = self.base / 'kill-goal.json'
        config.write_text(json.dumps({'base_url': f'http://127.0.0.1:{server.server_port}/v1',
            'model': 'scripted', 'max_requests': 3, 'max_total_tokens': 1000, 'max_retries': 0}))
        self.assertEqual(self.enqueue('interrupted-goal', goal={'max_iterations': 3,
            'max_requests': 6, 'token_threshold': 5000, 'iteration_seconds': 60,
            'deadline': int(time.time()) + 600}).returncode, 0)
        original = self.launch(['--config', str(config)], fixture=False)
        self.assertTrue(arrived.wait(12))
        self.assertEqual((self.root / 'effect.txt').read_text(), 'One observed effect.')
        self.assertNotIn('goal_completion', self.state()['jobs'][0])
        original.kill(); original.communicate(timeout=5); release.set()
        replacement = self.launch(['--config', str(config)], fixture=False)
        self.until(lambda: self.state()['jobs'][0]['status'] == 'unknown', seconds=18)
        state = self.state(); job = state['jobs'][0]
        self.assertEqual(job['goal_progress']['status'], 'unknown')
        self.assertEqual(job['goal_progress']['iterations'], 1)
        self.assertTrue(job['effects_may_have_occurred'])
        self.assertEqual(state['request_budget']['reserved'], 3)
        self.assertEqual(state['request_budget']['refunded'], 0)
        self.assertEqual((self.root / 'effect.txt').read_text(), 'One observed effect.')
        replacement.terminate(); _, error = replacement.communicate(timeout=8)
        self.assertEqual(replacement.returncode, 0, error)
        self.assertEqual(len(requests), 2)

    def test_goal_sigkill_after_durable_completion_recovers_once_and_resumes(self):
        artifact = os.environ.get('HRNS_GOAL_RECOVERY_EVIDENCE_DIR')
        artifact = Path(artifact).resolve() if artifact else None
        if artifact: artifact.mkdir(parents=True, exist_ok=False)
        arrived, release = threading.Event(), threading.Event()
        requests, responses = [], []
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_): pass
            def do_POST(self):
                requests.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                if len(requests) == 1:
                    response = call('write', {'path': 'effect.txt', 'content': 'One effect before completion.'})
                elif len(requests) == 2:
                    arrived.set(); release.wait(20)
                    response = call('plan', {'finish': 'Waiting for the next stage.', 'finish_status': 'partial'})
                    wait = call('goal', {'next_status': 'waiting', 'reason': 'Next stage is scheduled.', 'wait_seconds': 2})
                    response['choices'][0]['message']['tool_calls'].insert(0, wait['choices'][0]['message']['tool_calls'][0])
                else:
                    response = call('plan', {'finish': 'Synthetic final result.'})
                response['usage'] = {'prompt_tokens': 5, 'completion_tokens': 10, 'total_tokens': 15}
                responses.append(response)
                body = json.dumps(response).encode()
                self.send_response(200); self.send_header('Content-Length', str(len(body))); self.end_headers()
                self.wfile.write(body)
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        def close(): release.set(); server.shutdown(); server.server_close()
        self.addCleanup(close)
        config = self.base / 'completion-kill.json'
        config.write_text(json.dumps({'base_url': f'http://127.0.0.1:{server.server_port}/v1',
            'model': 'scripted', 'max_requests': 3, 'max_total_tokens': 1000, 'max_retries': 0}))
        self.assertEqual(self.enqueue('recover-goal', 'Keep the original goal.', goal={'max_iterations': 3,
            'max_requests': 6, 'token_threshold': 5000, 'iteration_seconds': 60,
            'deadline': int(time.time()) + 600}).returncode, 0)
        read_fd, write_fd = os.pipe()
        self.addCleanup(os.close, read_fd)
        try:
            original = subprocess.Popen([str(BIN), '--daemon', str(self.queue), '--root', str(self.root),
                '--config', str(config)], stdout=write_fd, stderr=subprocess.PIPE, env=self.env)
            self.processes.append(original)
            self.assertTrue(arrived.wait(12))
            # The worker is blocked at the provider. Fill its ordinary stdout pipe,
            # then restore blocking mode before allowing the clean finish.
            os.set_blocking(write_fd, False)
            filled = 0
            while True:
                try: filled += os.write(write_fd, b'x' * 1024)
                except BlockingIOError: break
            while True:
                try: filled += os.write(write_fd, b'x')
                except BlockingIOError: break
            self.assertGreater(filled, 0)
            self.assertLessEqual(filled, 1024 * 1024)
            os.set_blocking(write_fd, True)
            release.set()
            self.until(lambda: self.state()['jobs'][0].get('goal_completion'))
            snapshot = self.state(); pending = snapshot['jobs'][0]
            self.assertIsNone(original.poll())
            self.assertEqual(pending['status'], 'running')
            self.assertNotIn('request_settlement', pending)
            self.assertEqual(snapshot['request_budget']['settled_calls'], 0)
            self.assertEqual(pending['goal_completion']['usage']['requests'], 2)
            self.assertEqual(pending['goal_completion']['usage']['tokens'], 30)
            self.assertEqual(len(requests), 2)
            self.assertEqual((self.root / 'effect.txt').read_text(), 'One effect before completion.')
            epoch, session = pending['owner_epoch'], pending['session']
            if artifact:
                (artifact / 'before-kill.json').write_text(json.dumps(snapshot, indent=2))
                (artifact / 'configuration.json').write_text(config.read_text())
                (artifact / 'binary.json').write_text(json.dumps({'path': str(BIN), 'sha256': hashlib.sha256(BIN.read_bytes()).hexdigest()}, indent=2))
            original.kill(); _, original_error = original.communicate(timeout=5)
            self.assertEqual(original.returncode, -signal.SIGKILL)
            killed = self.state()
            self.assertEqual(killed, snapshot, 'completion must still be pending after the actual kill')
            if artifact:
                (artifact / 'after-kill.json').write_text(json.dumps(killed, indent=2))
                (artifact / 'original.stderr').write_bytes(original_error)
                os.set_blocking(read_fd, False)
                original_output = bytearray()
                while True:
                    try: chunk = os.read(read_fd, 65536)
                    except BlockingIOError: break
                    if not chunk: break
                    original_output.extend(chunk)
                (artifact / 'original.stdout').write_bytes(original_output)
                (artifact / 'fault.json').write_text(json.dumps({'pid': original.pid,
                    'observed_alive_before_kill': True, 'returncode': original.returncode,
                    'stdout_backpressure_bytes': filled, 'settlement_pending_after_kill': True}, indent=2))
        finally:
            os.close(write_fd)
        replacement = self.launch(['--config', str(config)], fixture=False)
        self.until(lambda: self.state()['jobs'][0].get('goal_progress', {}).get('status') == 'claimed_completed', seconds=20)
        final = self.state(); job = final['jobs'][0]
        self.assertEqual(job['session'], session)
        self.assertNotEqual(job['owner_epoch'], epoch)
        self.assertGreater(job['owner_generation'], pending['owner_generation'])
        self.assertEqual(job['goal_progress']['iterations'], 2)
        self.assertEqual(job['goal_progress']['revision'], 2)
        self.assertEqual(job['usage']['requests'], 3)
        self.assertEqual(job['usage']['tokens'], 45)
        self.assertEqual(final['request_budget']['settled_calls'], 3)
        self.assertEqual(final['request_budget']['reserved'], 3)
        self.assertEqual(final['usage_totals']['recorded_jobs'], 2)
        self.assertEqual(final['usage_totals']['requests'], 3)
        self.assertEqual(len(requests), 3)
        events = [json.loads(line) for line in (self.root / '.hrns' / (session + '.jsonl')).read_text().splitlines()]
        self.assertEqual(sum(e.get('type') == 'tool_end' and e.get('name') == 'write' for e in events), 1)
        replacement.terminate(); output, error = replacement.communicate(timeout=8)
        self.assertEqual(replacement.returncode, 0, error)
        if artifact:
            (artifact / 'after-recovery.json').write_text(json.dumps(final, indent=2))
            (artifact / 'requests.json').write_text(json.dumps(requests, indent=2))
            (artifact / 'responses.json').write_text(json.dumps(responses, indent=2))
            (artifact / 'events.json').write_text(json.dumps(events, indent=2))
            (artifact / 'replacement.stdout').write_bytes(output)
            (artifact / 'replacement.stderr').write_bytes(error)
            (artifact / 'effect.txt').write_text((self.root / 'effect.txt').read_text())

    def test_idle_parent_accepts_later_job_and_returns_without_confirmation(self):
        p = self.launch()
        self.until(lambda: self.state().get('root'))
        self.assertIsNone(p.poll())
        self.assertEqual(self.enqueue('one').returncode, 0)
        self.until(lambda: self.state()['jobs'][0]['status'] == 'returned')
        self.assertEqual((self.root / 'written.txt').read_text(), 'native daemon')
        self.assertTrue(self.state()['jobs'][0]['session'].startswith('queue-'))
        usage = self.result('one')['usage']
        self.assertEqual(usage['requests'], 2)
        self.assertIsInstance(usage['tokens'], int)
        self.assertIsInstance(usage['estimated'], bool)
        self.assertTrue(usage['usage_complete'])
        self.assertNotEqual(self.enqueue('one').returncode, 0)
        p.terminate()
        stdout, stderr = p.communicate(timeout=8)
        self.assertEqual(p.returncode, 0, stderr)
        self.assertIn(b'daemon_stopped', stdout)
        status = subprocess.run([str(BIN), 'queue', str(self.queue), 'status'], capture_output=True, env=self.env, timeout=10)
        observed = json.loads(status.stdout)['jobs'][0]
        self.assertNotIn('prompt', observed)
        self.assertEqual(observed['usage'], usage)

    def test_fan_usage_is_preserved_in_a_queued_result(self):
        config = self.base / 'fan-config.json'
        config.write_text(json.dumps({'model':'fixture:1'}))
        self.fixture.write_text(json.dumps([call('fan', {'worker':'return {run=function() return {text=model.complete{prompt="FIXTURE:ok"}} end}'}),
                                            {'role':'assistant','content':'Returned.'}]))
        self.assertEqual(self.enqueue('fan').returncode,0)
        self.launch(['--config',str(config)])
        self.until(lambda:self.state()['jobs'][0]['status']=='returned')
        usage = self.result('fan')['usage']
        self.assertEqual(usage['scope'],'worker_process_and_fan')
        self.assertEqual(usage['requests'],3)
        self.assertEqual(usage['fan_requests'],1)
        self.assertEqual(usage['fan_tokens'],10)
        self.assertFalse(usage['fan_usage_uncertain'])
        self.assertEqual(self.enqueue('fan-again').returncode,0)
        self.until(lambda:len(self.state()['jobs'])==2 and self.state()['jobs'][1]['status']=='returned')
        self.assertEqual(self.state()['usage_totals']['requests'],6)

    def test_broker_budget_stop_is_a_structured_partial_agent_outcome(self):
        endpoint=self.base/'budget.sock'
        listener=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        listener.bind(str(endpoint));listener.listen(4);listener.settimeout(.2)
        self.addCleanup(listener.close)
        stop=threading.Event();requests=[]
        def serve():
            while not stop.is_set():
                try:connection,_=listener.accept()
                except socket.timeout:continue
                with connection:
                    connection.settimeout(2)
                    def exact(size):
                        body=b''
                        while len(body)<size:
                            part=connection.recv(size-len(body))
                            if not part:raise RuntimeError('broker request truncated')
                            body+=part
                        return body
                    size=struct.unpack('>I',exact(4))[0]
                    body=exact(size)
                    request=json.loads(body)
                    requests.append(request)
                    reply=json.dumps(dict(hrns_control='budget_status',requests_remaining=0,
                        token_threshold_remaining=0,estimated_total_tokens=False)).encode()
                    connection.sendall(struct.pack('>I',len(reply))+reply)
        thread=threading.Thread(target=serve,daemon=True);thread.start()
        self.addCleanup(lambda:(stop.set(),thread.join(timeout=3)))
        config=self.base/'config.json'
        config.write_text(json.dumps(dict(broker_socket=str(endpoint),max_requests=8,
            max_total_tokens=10000)))
        self.assertEqual(self.enqueue('budget-stop','Do the task.').returncode,0)
        parent=self.launch(['--config',str(config),'--daemon-wakes','1'],fixture=False)
        _,stderr=parent.communicate(timeout=20)
        self.assertEqual(parent.returncode,0,stderr)
        job=self.result('budget-stop')
        self.assertEqual(job['status'],'returned',job)
        self.assertEqual(job['agent_outcome'],'partial',job)
        self.assertEqual(job['agent_reason'],'quota_exhausted',job)
        self.assertIn('incomplete or unverified',job['response'])
        self.assertEqual(job['usage']['requests'],0)
        self.assertTrue(requests)
        self.assertTrue(all(request=={'hrns_control':'budget_status'} for request in requests))
        summary=self.state()['jobs'][0]
        self.assertEqual(summary['agent_outcome'],'partial')

    def test_general_job_pinned_input_is_checked_before_model_or_write(self):
        source=self.root/'source.txt'
        source.write_text('original')
        receipt={'bytes':8,'sha256':hashlib.sha256(b'original').hexdigest()}
        self.assertEqual(self.enqueue('pinned',input_bindings={'source.txt':receipt}).returncode,0)
        source.write_text('changed!')
        p=self.launch(['--daemon-wakes','1'])
        _,error=p.communicate(timeout=20)
        self.assertEqual(p.returncode,0,error)
        job=self.result('pinned')
        self.assertEqual(job['status'],'failed',job)
        self.assertIn('general input changed before execution',job.get('error',''))
        self.assertFalse((self.root/'written.txt').exists())
        self.assertFalse((self.root/'.hrns'/f"{job['session']}.jsonl").exists())
        self.assertNotEqual(self.enqueue('invalid',input_bindings={'../source.txt':receipt}).returncode,0)

    def test_token_threshold_reservation_keeps_next_job_queued(self):
        config=self.base/'token-config.json'
        config.write_text(json.dumps({'max_total_tokens':1000,'daemon_max_tokens':1000}))
        self.assertEqual(self.enqueue('first').returncode,0)
        self.assertEqual(self.enqueue('second').returncode,0)
        first=self.launch(['--config',str(config),'--daemon-wakes','1'])
        _,error=first.communicate(timeout=20)
        self.assertEqual(first.returncode,0,error)
        state=self.state()
        self.assertEqual(state['jobs'][0]['status'],'returned',state)
        self.assertEqual(state['jobs'][1]['status'],'queued',state)
        # Since c8e6101 an estimated (fixture) receipt keeps a conservative floor:
        # the reservation may rise to the accounted estimate but is never refunded.
        settlement=state['jobs'][0]['token_settlement']
        self.assertGreaterEqual(state['token_budget']['reserved'],1000)
        self.assertEqual(state['token_budget']['reserved'],max(1000,settlement['accounted_tokens'] or 0))
        self.assertEqual(state['token_budget']['refunded'],0)
        second=self.launch(['--config',str(config),'--daemon-wakes','1'])
        _,error=second.communicate(timeout=20)
        self.assertEqual(second.returncode,0,error)
        state=self.state()
        self.assertEqual(state['jobs'][1]['status'],'queued',state)
        self.assertEqual(state['token_budget']['status'],'exhausted')
        self.assertEqual(state['token_budget']['next_grant'],1000)

    def test_failed_decision_overshoot_blocks_another_queue_grant(self):
        plugin=self.base/'decision.lua'
        plugin.write_text("""local h=hrns
h.tool{name='probe_decision',description='Call fixed decision model',
  parameters=h.object({},{}),run=function()
    return host.decide({model='clef',question='choose'})
  end}
""")
        config=self.base/'decision-config.json'
        config.write_text(json.dumps({'max_requests':4,'max_total_tokens':4000,
            'daemon_max_tokens':8000,'elastic':{'decision':{'max_calls':1,
            'models':{'clef':'https://example.invalid/decide'}}}}))
        first=call('probe_decision',{})
        first['usage']={'total_tokens':1}
        self.fixture.write_text(json.dumps([
            first,
            {'answers':['a'],'usage':{'total_tokens':4500}},
        ]))
        self.assertEqual(self.enqueue('overshoot').returncode,0)
        self.assertEqual(self.enqueue('next').returncode,0)
        first=self.launch(['--config',str(config),'--plugin',str(plugin),'--daemon-wakes','1'])
        _,error=first.communicate(timeout=20)
        self.assertEqual(first.returncode,0,error)
        state=self.state()
        # A threshold stop ends the worker with a durable partial record (eb7fa512).
        self.assertEqual(state['jobs'][0]['status'],'returned',state)
        self.assertEqual(state['jobs'][0]['agent_outcome'],'partial',state)
        self.assertEqual(state['jobs'][0]['agent_reason'],'token_budget_exhausted',state)
        self.assertIn('incomplete or unverified',state['jobs'][0]['response'])
        self.assertEqual(state['jobs'][1]['status'],'queued',state)
        self.assertEqual(state['jobs'][0]['usage']['tokens'],4501,state)
        self.assertFalse(state['jobs'][0]['usage']['estimated'])
        self.assertEqual(state['token_budget']['reserved'],4501)
        self.assertEqual(state['token_budget']['overshoot'],501)
        self.assertEqual(state['token_budget']['refunded'],0)
        second=self.launch(['--config',str(config),'--plugin',str(plugin),'--daemon-wakes','1'])
        _,error=second.communicate(timeout=20)
        self.assertEqual(second.returncode,0,error)
        state=self.state()
        self.assertEqual(state['jobs'][1]['status'],'queued',state)
        self.assertEqual(state['token_budget']['status'],'exhausted')

    def test_failed_worker_retains_observed_usage(self):
        self.fixture.write_text(json.dumps([call('read', {'path':'missing.txt'})]))
        self.assertEqual(self.enqueue('incomplete').returncode, 0)
        p=self.launch(['--daemon-wakes','1'])
        _,error=p.communicate(timeout=20)
        self.assertEqual(p.returncode,0,error)
        job=self.result('incomplete')
        self.assertEqual(job['status'],'failed',job)
        self.assertGreaterEqual(job['usage']['requests'],1)
        self.assertIsInstance(job['usage']['tokens'],int)
        self.assertTrue(job['effects_may_have_occurred'])

    def checkin_policy(self):
        policy = self.base / 'checkin.lua'
        policy.write_text((ROOT / 'recipes/daemon_checkin.lua').read_text().replace('local interval_secs = 300', 'local interval_secs = 1'))
        return policy

    def result(self, name):
        result = subprocess.run([str(BIN), 'queue', str(self.queue), 'result', name],
                                capture_output=True, env=self.env, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def pause_until_lease_expires(self, process):
        process.send_signal(signal.SIGSTOP)
        try:
            lease_file, = (self.queue / '.hrns').glob('lease-*.json')
            deadline = json.loads(lease_file.read_text())['deadline_ms'] / 1000
            time.sleep(max(0, deadline - time.time()) + 0.5)
        finally:
            process.send_signal(signal.SIGCONT)

    def test_idle_daemon_reacquires_after_lease_expiry(self):
        self.assertEqual(self.enqueue('first').returncode, 0)
        process = self.launch()
        self.until(lambda: self.result('first')['status'] == 'returned')
        first = self.result('first')
        generation = self.state()['owner_generation']
        self.assertEqual(self.enqueue('next', not_before=int(time.time()) + 3).returncode, 0)
        self.pause_until_lease_expires(process)
        self.until(lambda: process.poll() is not None or self.result('next')['status'] == 'returned')
        self.assertIsNone(process.poll(), 'daemon exited instead of reacquiring the lease')
        second = self.result('next')
        self.assertGreater(second['owner_generation'], generation)
        self.assertEqual(second['owner_pid'], process.pid)
        self.assertEqual(self.result('first'), first)
        self.assertNotEqual(second['session'], first['session'])

    def test_future_job_waits_for_due_time_and_policy_cannot_claim_early(self):
        timestamp = int(time.time()) + 120
        self.assertEqual(self.enqueue('later', not_before=timestamp).returncode, 0)
        policy = self.base / 'early.lua'
        policy.write_text("return function(s) return {job='later',delay_secs=1} end")
        process = self.launch(['--daemon-wakes', '1', '--daemon-policy', str(policy)])
        _, error = process.communicate(timeout=10)
        self.assertNotEqual(process.returncode, 0)
        self.assertIn(b'not due yet', error)
        self.assertEqual(self.state()['jobs'][0]['status'], 'queued')
        self.assertFalse((self.root / 'written.txt').exists())
        timestamp = int(time.time()) + 3
        self.assertEqual(self.enqueue('soon', not_before=timestamp).returncode, 0)
        self.launch()
        self.until(lambda: self.state()['jobs'][1]['status'] == 'returned')
        self.assertGreaterEqual(self.state()['jobs'][1]['started_at'], timestamp)
        self.assertEqual(self.state()['jobs'][0]['status'], 'queued')

    def test_periodic_policy_persists_reservation_and_archives_without_id_reuse(self):
        policy = self.checkin_policy()
        self.fixture.write_text(json.dumps([call('exec', {'argv': ['/bin/sh', '-c', 'printf x >> ticks']}),
                                            {'role': 'assistant', 'content': 'Checked one interval.'}]))
        first = self.launch(['--daemon-policy', str(policy), '--daemon-wakes', '2'])
        _, error = first.communicate(timeout=15)
        self.assertEqual(first.returncode, 0, error)
        self.assertEqual((self.root / 'ticks').read_text(), 'x')
        self.assertEqual(self.state()['policy_state'], {'sequence': 2, 'active': 'checkin-2'})
        self.assertEqual(self.state()['jobs'][0]['status'], 'queued')
        self.assertEqual(self.state()['archived_jobs'], 1)
        old = self.result('checkin-1')
        self.assertEqual(old['status'], 'returned')
        self.assertNotIn('prompt', old)
        self.assertNotEqual(self.enqueue('checkin-1').returncode, 0)
        second = self.launch(['--daemon-policy', str(policy)])
        self.until(lambda: any(j['id'] == 'checkin-2' and j['status'] == 'returned' for j in self.state()['jobs']))
        second.terminate()
        second.communicate(timeout=8)
        self.assertEqual((self.root / 'ticks').read_text(), 'xx')
        self.assertEqual(self.result('checkin-1'), old)
        self.assertNotEqual(self.result('checkin-2')['session'], old['session'])

    def test_next_periodic_checkin_receives_unknown_result_after_sigkill(self):
        arrived, release = threading.Event(), threading.Event()
        requests = []
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass
            def do_POST(self):
                request = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                requests.append(request)
                if len(requests) == 1:
                    arrived.set()
                    release.wait(20)
                body = json.dumps({'choices': [{'message': {'role': 'assistant', 'content': 'Observed current state.'}, 'finish_reason': 'stop'}]}).encode()
                self.send_response(200)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                try:
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    pass
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        def close():
            release.set()
            server.shutdown()
            server.server_close()
        self.addCleanup(close)
        config = self.base / 'http.json'
        config.write_text(json.dumps({'base_url': f'http://127.0.0.1:{server.server_port}/v1', 'model': 'scripted', 'max_retries': 0}))
        policy = self.checkin_policy()
        primary = self.launch(['--daemon-policy', str(policy), '--config', str(config)], fixture=False)
        self.assertTrue(arrived.wait(10))
        primary.kill()
        primary.communicate(timeout=5)
        release.set()
        replacement = self.launch(['--daemon-policy', str(policy), '--config', str(config)], fixture=False)
        self.until(lambda: any(j['id'] == 'checkin-2' and j['status'] == 'returned' for j in self.state()['jobs']))
        replacement.terminate()
        replacement.communicate(timeout=8)
        self.assertEqual(len(requests), 2)
        self.assertIn('status=unknown', json.dumps(requests[1]))
        self.assertIn('not replayed', json.dumps(requests[1]))
        self.assertEqual(self.result('checkin-1')['status'], 'unknown')
        self.assertFalse(self.result('checkin-1')['automatic_replay'])

    def test_parent_can_run_native_scoped_pipeline(self):
        (self.root / 'pipeline.json').write_text(json.dumps({'id': 'queued', 'output_prefix': 'runs', 'steps': [
            {'id': 'child', 'objective': 'write result.txt', 'preset': 'minimum', 'outputs': ['result.txt']}]}))
        self.fixture.write_text(json.dumps([call('run_pipeline', {'specification': 'pipeline.json'}),
            call('write', {'path': 'result.txt', 'content': 'scoped child'}), finish(),
            {'role': 'assistant', 'content': 'Pipeline returned.'}]))
        self.assertEqual(self.enqueue('pipeline').returncode, 0)
        p = self.launch(['--daemon-wakes', '1'])
        out, err = p.communicate(timeout=20)
        self.assertEqual(p.returncode, 0, err)
        self.assertEqual(self.state()['jobs'][0]['status'], 'returned', out)
        session = self.state()['jobs'][0]['session']
        report = json.loads((self.root / f'runs/queued-{session}-1/report.json').read_text())
        self.assertEqual(report['status'], 'completed')
        self.assertEqual((self.root / report['steps'][0]['manifest']['result.txt']['path']).read_text(), 'scoped child')

    def test_lua_policy_selects_order_and_rejects_replaying_returned_job(self):
        for name in ('first', 'last'):
            self.assertEqual(self.enqueue(name).returncode, 0)
        policy = self.base / 'policy.lua'
        policy.write_text("return function(s) return {job='last',delay_secs=1} end")
        p = self.launch(['--daemon-wakes', '1', '--daemon-policy', str(policy)])
        out, err = p.communicate(timeout=15)
        self.assertEqual(p.returncode, 0, err)
        self.assertEqual([j['status'] for j in self.state()['jobs']], ['queued', 'returned'])
        p = self.launch(['--daemon-wakes', '1', '--daemon-policy', str(policy)])
        out, err = p.communicate(timeout=15)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn(b'policy must select a queued job', err)
        self.assertEqual([j['status'] for j in self.state()['jobs']], ['queued', 'returned'])

    def test_changed_policy_stops_parent_before_claiming_new_job(self):
        policy = self.base / 'policy.lua'
        policy.write_text("return function(s) return {delay_secs=1} end")
        parent = self.launch(['--daemon-policy', str(policy)])
        self.until(lambda: self.state().get('recovery', {}).get('status') == 'ready')
        self.assertIsNone(parent.poll())
        policy.write_text("return function(s) return {job='next',delay_secs=1} end")
        self.assertEqual(self.enqueue('next').returncode, 0)
        _, error = parent.communicate(timeout=10)
        self.assertNotEqual(parent.returncode, 0)
        self.assertIn(b'daemon policy changed after startup', error)
        self.assertEqual(self.state()['jobs'][0]['status'], 'queued')
        self.assertFalse((self.root / 'written.txt').exists())

    def test_competing_parent_takes_over_after_sigkill_without_replaying_effect(self):
        self.check_owner_loss_after_effect(pause=False)

    def test_expired_inflight_job_is_reconciled_without_replaying_effect(self):
        self.check_owner_loss_after_effect(pause=True)

    def check_owner_loss_after_effect(self, *, pause):
        arrived, release = threading.Event(), threading.Event()
        counts = {}
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass
            def do_POST(self):
                request = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                # Workspace orientation lists job-A.txt, so read the prompt only.
                prompts = [row['content'] for row in request['messages'] if row['role'] == 'user']
                name = 'job-A' if 'job-A' in prompts else 'job-B'
                counts[name] = counts.get(name, 0) + 1
                if counts[name] == 1:
                    response = call('write', {'path': name + '.txt', 'content': 'one effect'})
                else:
                    if name == 'job-A':
                        arrived.set()
                        release.wait(20)
                    response = {'choices': [{'message': {'role': 'assistant', 'content': 'Returned.'}, 'finish_reason': 'stop'}]}
                data = json.dumps(response).encode()
                self.send_response(200)
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                try:
                    self.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError):
                    pass
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        def close():
            release.set()
            server.shutdown()
            server.server_close()
        self.addCleanup(close)
        config = self.base / 'worker.json'
        config.write_text(json.dumps({'base_url': f'http://127.0.0.1:{server.server_port}/v1', 'model': 'scripted', 'max_retries': 0}))
        self.assertEqual(self.enqueue('a', 'job-A').returncode, 0)
        primary = self.launch(['--config', str(config)], fixture=False)
        self.assertTrue(arrived.wait(10))
        self.assertEqual((self.root / 'job-A.txt').read_text(), 'one effect')
        generation = self.state()['owner_generation']
        if pause:
            self.pause_until_lease_expires(primary)
            release.set()
        else:
            standby = self.launch(['--config', str(config)], fixture=False)
            time.sleep(1.3)
            self.assertIsNone(standby.poll())
            self.assertEqual(counts, {'job-A': 2})
            primary.kill()
            primary.communicate(timeout=5)
            release.set()
        self.until(lambda: self.state()['jobs'][0]['status'] == 'unknown')
        self.assertEqual(self.enqueue('b', 'job-B').returncode, 0)
        self.until(lambda: self.state()['jobs'][1]['status'] == 'returned')
        successor = self.result('b')
        self.assertGreater(successor['owner_generation'], generation)
        if pause:
            self.assertEqual(successor['owner_pid'], primary.pid)
            self.assertIsNone(primary.poll())
        self.assertEqual(counts, {'job-A': 2, 'job-B': 2})
        self.assertEqual((self.root / 'job-B.txt').read_text(), 'one effect')
        self.assertFalse(self.state()['jobs'][0]['automatic_replay'])
        self.assertTrue(self.state()['jobs'][0]['effects_may_have_occurred'])

    def test_queue_binding_rejects_a_different_workspace(self):
        p = self.launch(['--daemon-wakes', '1'])
        _, err = p.communicate(timeout=10)
        self.assertEqual(p.returncode, 0, err)
        self.root = self.base / 'other'
        self.root.mkdir()
        p = self.launch(['--daemon-wakes', '1'])
        _, err = p.communicate(timeout=10)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn(b'different workspace', err)

    def test_explicit_node_binding_rejects_changed_local_path(self):
        p = self.launch(['--queue-node-id', 'node_a', '--daemon-wakes', '1'])
        _, err = p.communicate(timeout=10)
        self.assertEqual(p.returncode, 0, err)
        record = self.queue / '.hrns/queue.record'
        state = self.state()
        self.assertEqual(state['node_bindings'], {'node_a': str(self.root.resolve())})
        state['node_bindings']['node_a'] = str((self.base / 'other').resolve())
        record.write_text(json.dumps(state))
        p = self.launch(['--queue-node-id', 'node_a', '--daemon-wakes', '1'])
        _, err = p.communicate(timeout=10)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn(b'node workspace binding differs', err)
        self.assertEqual(self.state()['node_bindings']['node_a'], str((self.base / 'other').resolve()))

    def test_workspace_owner_delays_claim_until_recovery_can_lock(self):
        self.assertEqual(self.enqueue('waiting').returncode, 0)
        fd = os.open(self.root, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            p = self.launch()
            self.until(lambda: self.state().get('recovery', {}).get('status') == 'waiting')
            self.assertEqual(self.state()['jobs'][0]['status'], 'queued')
            self.assertFalse((self.root / 'written.txt').exists())
        finally:
            os.close(fd)
        self.until(lambda: self.state()['jobs'][0]['status'] == 'returned')
        self.assertEqual(self.state()['recovery']['status'], 'ready')

    def test_invalid_recovery_record_blocks_claim_and_recovers_after_repair(self):
        private = self.root / '.hrns'
        private.mkdir(mode=0o700)
        record = private / 'native-executor.record'
        record.write_text('{broken')
        record.chmod(0o600)
        self.assertEqual(self.enqueue('waiting').returncode, 0)
        self.launch()
        self.until(lambda: self.state().get('recovery', {}).get('status') == 'blocked')
        self.assertEqual(self.state()['jobs'][0]['status'], 'queued')
        self.assertFalse((self.root / 'written.txt').exists())
        # This fixture has no real executor operation; remove only its malformed record.
        record.unlink()
        self.until(lambda: self.state()['jobs'][0]['status'] == 'returned')

    def test_recovery_is_checked_between_jobs_before_the_next_claim(self):
        for name in ('first', 'second'):
            self.assertEqual(self.enqueue(name).returncode, 0)
        policy = self.base / 'delay.lua'
        policy.write_text("return function(s) for _,j in ipairs(s.jobs) do if j.status=='queued' then return {job=j.id,delay_secs=3} end end return {delay_secs=1} end")
        self.launch(['--daemon-policy', str(policy)])
        self.until(lambda: self.state()['jobs'][0]['status'] == 'returned')
        record = self.root / '.hrns/native-executor.record'
        record.write_text('{broken')
        record.chmod(0o600)
        self.until(lambda: self.state().get('recovery', {}).get('status') == 'blocked')
        self.assertEqual(self.state()['jobs'][1]['status'], 'queued')
        record.unlink()  # Synthetic malformed record, no actual executor exists.
        self.until(lambda: self.state()['jobs'][1]['status'] == 'returned')

    @unittest.skipUnless(os.environ.get('HRNS_NATIVE_DOCKER_IMAGE'), 'requires an installed Docker image ID')
    def test_idle_standby_removes_real_interrupted_container_without_a_new_job(self):
        image = os.environ['HRNS_NATIVE_DOCKER_IMAGE']
        docker = os.environ.get('HRNS_NATIVE_DOCKER_PROGRAM', '/usr/local/bin/docker')
        config = self.base / 'docker.json'
        config.write_text(json.dumps({'docker': {'program': docker, 'images': [image]}, 'command_timeout_secs': 60}))
        (self.root / 'pipeline.json').write_text(json.dumps({'id': 'crash', 'output_prefix': 'runs', 'steps': [
            {'id': 'one', 'objective': 'Run the command.', 'image': image, 'preset': 'minimum', 'outputs': ['out.txt']},
            {'id': 'two', 'objective': 'Must remain pending.', 'after': ['one']}]}))
        self.fixture.write_text(json.dumps([call('run_pipeline', {'specification': 'pipeline.json'}),
            call('exec', {'argv': ['/bin/sh', '-c', 'printf once >> count; /bin/busybox sleep 60; printf done > out.txt']})]))
        journal = self.root / '.hrns/native-executor.record'
        def cleanup_container():
            self.stop_all()
            if journal.exists():
                row = json.loads(journal.read_text())
                if row.get('id'):
                    subprocess.run([docker, '--host', row['endpoint'], 'rm', '-f', row['id']],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
        self.addCleanup(cleanup_container)
        self.assertEqual(self.enqueue('crash').returncode, 0)
        primary = self.launch(['--config', str(config)])
        def running():
            # The step workspace is staged into the container's mountless tmpfs;
            # observe the start marker there, not in the host stage.
            if not journal.exists():
                return None
            row = json.loads(journal.read_text())
            if row.get('phase') != 'running' or not row.get('id'):
                return None
            seen = subprocess.run([docker, '--host', row['endpoint'], 'exec', row['id'], '/bin/busybox', 'cat',
                                   '/workspace/count'], capture_output=True, timeout=15)
            return row if seen.returncode == 0 and seen.stdout == b'once' else None
        row = self.until(running, seconds=20)
        standby = self.launch(['--config', str(config), '--no-exec'])
        primary.kill()
        primary.communicate(timeout=5)
        self.until(lambda: self.state()['jobs'][0]['status'] == 'unknown')
        self.until(lambda: self.state().get('recovery', {}).get('executor', {}) and
                   self.state()['recovery']['executor'].get('cleanup_confirmed'), seconds=25)
        self.assertIsNone(standby.poll())
        self.assertEqual(self.state()['recovery']['status'], 'ready')
        self.assertEqual(json.loads(journal.read_text())['status'], 'removed')
        remaining = subprocess.run([docker, '--host', row['endpoint'], 'ps', '-aq', '--filter', 'id=' + row['id']],
                                   capture_output=True, timeout=15)
        self.assertEqual(remaining.returncode, 0, remaining.stderr)
        self.assertEqual(remaining.stdout.strip(), b'')
        self.assertFalse(Path(row['workspace']).exists())
        scratch = json.loads((self.root / '.hrns/native-scratch.record').read_text())
        self.assertEqual(scratch['status'], 'removed')
        self.assertTrue(scratch['recovered'])
        self.assertFalse(scratch['automatic_replay'])
        self.assertFalse((Path(row['workspace']) / 'out.txt').exists())
        session = self.state()['jobs'][0]['session']
        report = json.loads((self.root / f'runs/crash-{session}-1/report.json').read_text())
        self.assertEqual(report['steps'][1]['status'], 'pending')
        # Cleanup itself needed no new job. The policy may add one typed
        # pipeline-recovery job bound to the saved report (2afb08d); it never
        # replays the original prompt.
        extra = self.state()['jobs'][1:]
        self.assertLessEqual(len(extra), 1, json.dumps(extra)[:1500])
        for job in extra:
            self.assertTrue(job['id'].startswith('pipeline-recovery-'))
            self.assertEqual(job['pipeline_resume'], f'runs/crash-{session}-1/report.json')
            self.assertFalse(job['automatic_replay'])
            self.assertNotEqual(job['prompt'], 'crash')
        standby.terminate()
        standby.communicate(timeout=8)
        # The next worker still receives the durable unknown-outcome notice.
        plugin = self.base / 'notice.lua'
        plugin.write_text("assert(host.execution_recovery and host.execution_recovery.command_outcome=='unknown')")
        self.fixture.write_text(json.dumps([{'role': 'assistant', 'content': 'Notice checked.'}]))
        check = subprocess.run([str(BIN), '--preset', 'full', '--root', str(self.root), '--no-exec',
            '--plugin', str(plugin), '--fixture', str(self.fixture), '-p', 'Inspect the recovery notice'],
            capture_output=True, env=self.env, timeout=15)
        self.assertEqual(check.returncode, 0, check.stderr)

    def test_policy_instruction_limit_stops_without_claiming_a_job(self):
        self.assertEqual(self.enqueue('one').returncode, 0)
        policy = self.base / 'loop.lua'
        policy.write_text('return function(s) while true do end end')
        p = self.launch(['--daemon-wakes', '1', '--daemon-policy', str(policy)])
        _, err = p.communicate(timeout=10)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn(b'instruction limit', err)
        self.assertEqual(self.state()['jobs'][0]['status'], 'queued')

    def test_broker_exits_when_its_actual_parent_is_killed(self):
        auth = self.base / 'auth'
        auth.mkdir(mode=0o700)
        run = self.base / 'broker'
        helper = self.base / 'parent.py'
        helper.write_text("import os,subprocess,sys\n"
            "p=subprocess.Popen([sys.argv[1],'control','serve','--auth-dir',sys.argv[2],"
            "'--run-dir',sys.argv[3],'--model','scripted','--parent-pid',str(os.getpid())],"
            "stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)\n"
            "print(p.pid,flush=True)\np.wait()\n")
        parent = subprocess.Popen([sys.executable, str(helper), str(BIN), str(auth), str(run)],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.env)
        self.processes.append(parent)
        child = int(parent.stdout.readline())
        # Cleanup is limited to this test's child if the watchdog fails.
        def cleanup():
            if (run / 'inference.sock').exists():
                try:
                    os.kill(child, 15)
                except ProcessLookupError:
                    pass
        self.addCleanup(cleanup)
        self.until(lambda: (run / 'inference.sock').exists())
        parent.kill()
        parent.communicate(timeout=5)
        self.until(lambda: not (run / 'inference.sock').exists(), seconds=8)


if __name__ == '__main__':
    unittest.main()
