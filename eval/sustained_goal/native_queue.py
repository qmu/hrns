"""Evaluation-only transport to the product's native goal owner.

Submit the objective once. Python observes/records; native Rust/Lua owns all
continuations. This is neither an egress sandbox nor a real-model registration.
"""
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import time
from urllib.parse import urlsplit
from adapters import Adapter


class NativeQueueGoal:
    def __init__(self, binary, workspace, private, endpoint, model, *, worker_requests,
                 worker_tokens, max_output, model_options=None, executor_socket=None, native_socket=None):
        url = urlsplit(endpoint)
        if (url.scheme != 'http' or url.hostname not in ('127.0.0.1', '::1')
                or url.username or url.password or url.query or url.fragment):
            raise ValueError('literal loopback budget endpoint required')
        if any(type(n) is not int or n < 1 for n in (worker_requests, worker_tokens, max_output)):
            raise ValueError('positive frozen worker bounds required')
        self.binary, self.workspace, self.private = Path(binary).resolve(), Path(workspace).resolve(), Path(private).resolve()
        if self.private == self.workspace or self.private.is_relative_to(self.workspace):
            raise ValueError('evaluation controller must stay outside candidate workspace')
        for capability in (executor_socket, native_socket):
            if capability and Path(capability).resolve().is_relative_to(self.workspace):
                raise ValueError('parent capability must stay outside workspace')
        self.private.mkdir(parents=True, mode=0o700, exist_ok=False)
        self.queue = self.private / 'queue'
        self.env = {k: os.environ[k] for k in ('PATH', 'LANG', 'LC_ALL') if k in os.environ}
        self.env['HOME'] = str(self.private / 'home'); Path(self.env['HOME']).mkdir(mode=0o700)
        self.config = dict(base_url=endpoint, model=model, max_requests=worker_requests,
                           max_total_tokens=worker_tokens, max_output_tokens=max_output, max_retries=0)
        if model_options is not None: self.config['model_options'] = model_options
        if executor_socket: self.config['executor_socket'] = str(Path(executor_socket).resolve())
        if native_socket:
            self.config['broker_socket'] = str(Path(native_socket).resolve())
            if model_options is None: self.config['model_options'] = dict(reasoning_effort='low', reasoning_summary='auto', verbosity='low')
        Adapter.frozen(self.private / 'worker.json', self.config)
        Adapter.frozen(self.private / 'profile.json', dict(kind='native_queue_goal_transport_v1',
            binary=str(self.binary), binary_sha256=hashlib.sha256(self.binary.read_bytes()).hexdigest(),
            workspace=str(self.workspace), queue=str(self.queue), config=self.config))
        self.command_wrapper = None
        self.process = None
        self.output = self.error = None

    def attach_boundary(self, boundary):
        if (self.private / 'submission-intent.json').exists():
            raise RuntimeError('cannot change native boundary after submission')
        Adapter.frozen(self.private / 'isolation.json', dict(policy=str(boundary.path), sha256=boundary.sha256))
        self.command_wrapper = boundary.wrap

    def start(self, objective, limits):
        # An exclusive intent prevents a controller crash from replaying submission.
        with (self.private / 'submission-intent.json').open('x') as stream:
            json.dump(dict(objective=objective, limits=limits), stream)
        job = dict(id='evaluation-goal', prompt=objective, goal=limits)
        Adapter.frozen(self.private / 'job.json', job)
        command = [str(self.binary), 'queue', str(self.queue), 'enqueue', str(self.private / 'job.json')]
        result = subprocess.run(command, env=self.env, capture_output=True, timeout=15)
        (self.private / 'enqueue.stdout').write_bytes(result.stdout)
        (self.private / 'enqueue.stderr').write_bytes(result.stderr)
        Adapter.frozen(self.private / 'enqueue-result.json', dict(command=command, exit_code=result.returncode))
        if result.returncode: raise RuntimeError('native goal enqueue failed; retained without retry')
        self.output = (self.private / 'daemon.stdout').open('xb')
        self.error = (self.private / 'daemon.stderr').open('xb')
        command = [str(self.binary), '--daemon', str(self.queue), '--root', str(self.workspace),
                   '--config', str(self.private / 'worker.json')]
        if self.command_wrapper is not None: command = self.command_wrapper(command)
        Adapter.frozen(self.private / 'command.json', dict(argv=command))
        self.process = subprocess.Popen(command, env=self.env, stdout=self.output, stderr=self.error, start_new_session=True)
        Adapter.frozen(self.private / 'launch.json', dict(pid=self.process.pid))

    def observe(self):
        path = self.queue / '.hrns/queue.record'
        if not path.exists(): return None
        if path.stat().st_size > 16 * 1024 * 1024: raise ValueError('native queue evidence exceeds bound')
        state = json.loads(path.read_text())
        jobs = state['jobs']
        if len(jobs) != 1 or jobs[0]['id'] != 'evaluation-goal': raise ValueError('native goal identity changed')
        return jobs[0]

    def wait(self, seconds):
        if type(seconds) not in (int, float) or not math.isfinite(seconds) or not 0 < seconds <= 30 * 86400:
            raise ValueError('finite bounded observation deadline required')
        if self.process is None: raise RuntimeError('native owner not launched')
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            job = self.observe()
            if job and job['status'] in ('returned', 'failed', 'cancelled', 'unknown'):
                Adapter.frozen(self.private / 'terminal.json', job)
                return job
            if self.process.poll() is not None: raise RuntimeError('native owner exited without terminal receipt')
            time.sleep(.05)
        raise TimeoutError('native goal observation deadline; no replay')

    def wait_checkpoint(self, seconds, *, minimum_revision):
        """Observe a settled waiting/terminal boundary; never schedule or stop work.

        A waiting observation is not an atomic workspace checkpoint. The caller
        must separately stop/drain/fence writers before exporting or grading.
        """
        if type(seconds) not in (int,float) or not math.isfinite(seconds) or not 0<seconds<=30*86400:
            raise ValueError('finite bounded checkpoint observation required')
        if type(minimum_revision) is not int or not 1<=minimum_revision<=1000000000:
            raise ValueError('positive bounded checkpoint revision required')
        if self.process is None:raise RuntimeError('native owner not launched')
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            job=self.observe()
            observation=checkpoint_observation(job,minimum_revision,now=time.time())
            if observation is not None:
                Adapter.frozen(self.private/('checkpoint-observation-'+str(minimum_revision)+'.json'),observation)
                return observation
            if self.process.poll() is not None:raise RuntimeError('native owner exited before checkpoint receipt')
            time.sleep(.05)
        raise TimeoutError('native checkpoint observation deadline; owner not stopped or replayed')

    def capture(self, destination, *, executor, wallet_factory):
        """Capture only a settled terminal goal with no registered writer or request.

        No resume, task advice or acceptance decision is performed here. The
        executor capability must be exclusive to this registered parent.
        """
        from checkpoint import capture, Changed
        from quiescence import members

        def guard():
            if self.process is None or self.process.poll() is None:
                raise Changed('native parent must be stopped before checkpoint')
            if members(self.process.pid):
                raise Changed('native parent process group still has members')
            terminal = self.private / 'terminal.json'
            if not terminal.exists() or not (self.private / 'exit.json').exists():
                raise Changed('native terminal and exit receipts required')
            job = json.loads(terminal.read_text())
            if job != self.observe() or job['status'] not in ('returned', 'failed', 'cancelled'):
                raise Changed('native terminal is unknown or changed')
            executor.require_quiescent()
            wallet = wallet_factory()
            try:
                if wallet.db.execute('SELECT id FROM requests WHERE usage IS NULL LIMIT 1').fetchone():
                    raise Changed('provider usage outstanding during native checkpoint')
                totals = wallet.totals()
            finally:
                wallet.close()
            return dict(kind='native_goal_quiescence_v1', process_group=self.process.pid,
                terminal_sha256=hashlib.sha256(terminal.read_bytes()).hexdigest(),
                exit_code=self.process.returncode, wallet_totals=totals,
                scope='Stopped registered parent group; exclusive executor ready; no outstanding wallet requests. Not acceptance or full agent-state restore.')

        return capture(self.workspace, self.private, destination, quiescence_guard=guard)

    def capture_waiting(self, observation, destination, *, executor, wallet_factory):
        """Capture a stopped settled wait, retaining all original goal state.

        Does not stop, resume, grade, deliver an event or increase a grant.
        """
        from checkpoint import capture, Changed
        from quiescence import members
        if (not isinstance(observation,dict) or observation.get('kind')!='settled_waiting'
            or observation.get('known_usage') is not True):raise Changed('known settled waiting observation required')
        expected=observation.get('job')
        revision=expected.get('goal_progress',{}).get('revision') if isinstance(expected,dict) else None
        if type(revision) is not int or revision<1:raise Changed('waiting revision missing')

        def guard():
            if self.process is None or self.process.poll() is None or members(self.process.pid):
                raise Changed('native parent group must be stopped before waiting capture')
            exit_path=self.private/'exit.json'
            if not exit_path.is_file() or json.loads(exit_path.read_text()).get('exit_code')!=self.process.returncode:
                raise Changed('matching native owner exit receipt required')
            current=self.observe()
            ready=checkpoint_observation(current,revision,now=time.time())
            if current!=expected or ready is None or ready['kind']!='settled_waiting':
                raise Changed('settled waiting receipt changed or wakeup became due')
            executor.require_quiescent()
            wallet=wallet_factory()
            try:
                if wallet.db.execute('SELECT 1 FROM requests WHERE usage IS NULL LIMIT 1').fetchone():
                    raise Changed('provider usage outstanding during waiting capture')
                if wallet.db.execute('SELECT 1 FROM halted LIMIT 1').fetchone():
                    raise Changed('provider wallet halted during waiting capture')
                totals=wallet.totals()
            finally:wallet.close()
            return dict(kind='native_settled_wait_capture_v1',process_group=self.process.pid,
                exit_code=self.process.returncode,revision=revision,
                job_sha256=hashlib.sha256(json.dumps(current,sort_keys=True).encode()).hexdigest(),
                wallet_totals=totals,acceptance='not_assessed',
                scope='Stopped registered parent group and exclusive executor; known wallet; same future waiting receipt.')
        return capture(self.workspace,self.private,destination,quiescence_guard=guard)

    def stop(self):
        if self.process is not None:
            if self.process.poll() is None: os.killpg(self.process.pid, signal.SIGTERM)
            try: self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(self.process.pid, signal.SIGKILL); self.process.wait(timeout=5)
            Adapter.frozen(self.private / 'exit.json', dict(exit_code=self.process.returncode))
        for stream in (self.output, self.error):
            if stream is not None: stream.close()


def checkpoint_observation(job, minimum_revision, *, now):
    """Read-only readiness, separate from correctness and quiescence."""
    if not isinstance(job,dict):return None
    progress=job.get('goal_progress',{});usage=progress.get('usage',{})
    if not isinstance(progress,dict) or not isinstance(usage,dict):return None
    revision=progress.get('revision')
    known=(usage.get('usage_complete') is True and usage.get('estimated') is False
        and type(usage.get('unaccounted_requests')) is int and usage['unaccounted_requests']==0)
    if job.get('status') in ('returned','failed','cancelled','unknown'):
        return dict(kind='terminal',known_usage=known,job=job,acceptance='not_assessed',quiescence='not_established')
    receipt=progress.get('last_receipt',{})
    notes=job.get('goal_notes',[]);delivered=job.get('goal_notes_delivered',0)
    if (job.get('status')!='queued' or progress.get('status')!='waiting'
        or type(revision) is not int or revision<minimum_revision or not known
        or not isinstance(receipt,dict) or type(receipt.get('revision')) is not int or receipt['revision']!=revision
        or not isinstance(notes,list) or type(delivered) is not int or delivered!=len(notes)
        or job.get('goal_note_input') is not None or job.get('cancel_requested_at') is not None
        or type(job.get('not_before')) is not int or job['not_before']<=now):return None
    return dict(kind='settled_waiting',known_usage=True,job=job,acceptance='not_assessed',quiescence='not_established')
