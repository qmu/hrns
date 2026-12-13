"""Evaluation CLI transport. Deliver exact inputs; never invent continuation work.

Only loopback endpoints are accepted. Live inference requires a separately frozen
and budget-enforcing controller; these adapters do not provide a sandbox.
"""
from contextlib import nullcontext
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import time
from urllib.parse import urlsplit


class Adapter:
    def __init__(self, arm, binary, workspace, private, endpoint, model, responses_profile=False, native_socket=None, max_output=2048, max_tokens=1000000, executor_socket=None, context_window=None, command_timeout_secs=None):
        if type(max_output) is not int or not 16 <= max_output <= 32768 or type(max_tokens) is not int or max_tokens < max_output:
            raise ValueError('invalid registered client limits')
        if context_window is not None and (arm!='pi' or type(context_window) is not int or not max_output<context_window<=1050000):
            raise ValueError('explicit Pi model context bound required')
        if command_timeout_secs is not None and (arm!='hrns' or type(command_timeout_secs) is not int or not 1<=command_timeout_secs<=3600):
            raise ValueError('explicit native command timeout required')
        url = urlsplit(endpoint)
        if url.scheme != 'http' or url.hostname not in ['127.0.0.1', '::1'] or url.username or url.password:
            raise ValueError('only unauthenticated literal loopback controller endpoints are supported')
        if arm not in ['hrns', 'pi', 'opencode']:
            raise ValueError('unknown arm')
        if responses_profile and arm == 'hrns' and native_socket is None:
            raise ValueError('hrns Responses requires a registered Unix budget proxy')
        if native_socket is not None and (arm != 'hrns' or not responses_profile):
            raise ValueError('native socket requires the hrns Responses profile')
        self.native_socket = str(Path(native_socket).resolve()) if native_socket is not None else None
        self.executor_socket = str(Path(executor_socket).resolve()) if executor_socket is not None else None
        if self.executor_socket and arm != 'hrns':
            raise ValueError('executor socket is a native hrns capability')
        self.responses_profile = responses_profile
        self.arm, self.binary = arm, str(Path(binary).absolute())
        self.workspace, self.private = Path(workspace).resolve(), Path(private).resolve()
        for endpoint_path in [self.native_socket, self.executor_socket]:
            if endpoint_path and Path(endpoint_path).is_relative_to(self.workspace):
                raise ValueError('parent socket must be outside candidate workspace')
        self.private.mkdir(parents=True, exist_ok=True)
        self.private.chmod(0o700)
        if self.private == self.workspace or self.private.is_relative_to(self.workspace):
            raise ValueError('controller state must be outside candidate workspace')
        self.deadline_scope = None
        self.command_wrapper = None
        self.server_url = None
        self.endpoint, self.model = endpoint, model
        profile = dict(arm=arm, binary=self.binary, workspace=str(self.workspace), endpoint=endpoint, model=model, responses_profile=responses_profile, native_socket=self.native_socket, max_output=max_output, max_tokens=max_tokens, executor_socket=self.executor_socket)
        if context_window is not None:profile['context_window']=context_window
        if command_timeout_secs is not None:profile['command_timeout_secs']=command_timeout_secs
        self.frozen(self.private/'profile.json', profile)
        self.env = {key: os.environ[key] for key in ['PATH', 'LANG', 'LC_ALL'] if key in os.environ}
        for key in ['HOME', 'XDG_CONFIG_HOME', 'XDG_DATA_HOME', 'XDG_CACHE_HOME', 'XDG_STATE_HOME', 'TMPDIR']:
            path = self.private/key.lower()
            path.mkdir(exist_ok=True)
            self.env[key] = str(path)
        self.state_path = self.private/'adapter-state.json'
        self.state = json.loads(self.state_path.read_text()) if self.state_path.exists() else {'invocations': 0, 'session_id': ('sustained' if arm == 'hrns' else str(self.private/'pi-session.jsonl') if arm == 'pi' else None)}
        if arm == 'hrns':
            config = dict(model=model,base_url=endpoint,max_requests=100,max_total_tokens=max_tokens,max_output_tokens=max_output)
            if command_timeout_secs is not None:config['command_timeout_secs']=command_timeout_secs
            if self.executor_socket:
                config['executor_socket']=self.executor_socket
            if self.native_socket:
                config['broker_socket']=self.native_socket
                config['model_options']=dict(reasoning_effort='low',reasoning_summary='auto',verbosity='low')
            self.frozen(self.private/'hrns.json',config)
        elif arm == 'pi':
            agent = self.private/'pi-agent'; agent.mkdir(exist_ok=True)
            self.env.update(PI_CODING_AGENT_DIR=str(agent), PI_OFFLINE='1', PI_TELEMETRY='0')
            self.frozen(agent/'models.json', dict(providers={'sustained': dict(
                api='openai-responses' if responses_profile else 'openai-completions', baseUrl=endpoint, apiKey='fixture-only', models=[dict(id=model,
                reasoning=responses_profile, contextWindow=context_window or 32768, maxTokens=max_output)])}))
        else:
            config = dict(providers={'openai': dict(settings=dict(baseURL=endpoint), models={model: {}})})
            if responses_profile:
                config['providers']['openai']['models'][model] = dict(variants=[dict(id='sustained_low',settings={'reasoningEffort':'low'})])
            self.env.update(OPENCODE_CONFIG_CONTENT=json.dumps(config), OPENAI_API_KEY='fixture-only',
                            OPENCODE_DISABLE_PROJECT_CONFIG='true', OPENCODE_CONFIG_PROJECT_DISABLE='true')

    @staticmethod
    def frozen(path, value):
        encoded = json.dumps(value, sort_keys=True, indent=2)+'\n'
        if path.exists():
            if path.read_text() != encoded:
                raise ValueError('adapter configuration changed: '+path.name)
        else:
            with path.open('x') as stream:
                stream.write(encoded)

    def attach_deadline_scope(self, scope, identity):
        if self.arm != 'hrns' or not self.native_socket or not callable(scope) or not identity:
            raise ValueError('registered native parent deadline scope required')
        self.frozen(self.private/'wall-clock.json',dict(identity=identity))
        self.deadline_scope=scope

    def attach_private_server(self, url, password):
        address = urlsplit(url)
        if self.arm != 'opencode' or address.scheme != 'http' or address.hostname != '127.0.0.1' or not address.port:
            raise ValueError('registered opencode loopback server required')
        self.frozen(self.private/'opencode-server.json', dict(url=url))
        self.server_url = url
        self.env['OPENCODE_SERVER_PASSWORD'] = password  # local capability, never recorded

    def command(self, prompt=None):
        # None asks the product to resume without controller-authored text.
        # hrns itself adds its native continuation message; record that separately.
        # Other adapters must verify an equivalent public operation first.
        if self.arm == 'hrns':
            args = [self.binary, '--root', str(self.workspace), '--preset', 'full', '--json',
                    '--config', str(self.private/'hrns.json'), '--session', 'sustained', '--allow-exec', '-p']
            return args + (['--continue'] if prompt is None else [prompt])
        if prompt is None:
            raise NotImplementedError(self.arm+' has no verified no-input continuation adapter')
        if self.arm == 'pi':
            return [self.binary, '--offline', '--no-extensions', '--no-mcp', '--no-skills', '--no-prompt-templates',
                    '--mode', 'json', '--session', str(self.private/'pi-session.jsonl'),
                    '--model', 'sustained/'+self.model, '--thinking', 'low' if self.responses_profile else 'off', '-p', '--', prompt]
        args = [self.binary, 'run', *(['--server', self.server_url] if self.server_url else ['--standalone']),
                '--auto', '--format', 'json', '-m', 'openai/'+self.model+('#sustained_low' if self.responses_profile else '')]
        if self.responses_profile:
            args += ['--title','sustained-goal-evaluation']
        if self.state['session_id']:
            args += ['--session', self.state['session_id']]
        return args + ['--', prompt]

    def save_state(self):
        pending = self.state_path.with_suffix('.pending')
        pending.write_text(json.dumps(self.state, sort_keys=True)+'\n')
        pending.replace(self.state_path)

    def invoke(self, prompt, timeout=60):
        with (self.private/'adapter.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if self.state_path.exists():
                self.state = json.loads(self.state_path.read_text())
            if self.state.get('active_attempt') is not None:
                raise RuntimeError('prior attempt unresolved; inspect its process and record before recovery')
            return self._invoke(prompt, timeout)

    def recover_result(self, invocation, prompt):
        """Reconcile a completed private receipt after controller interruption.

        This never reruns a model or a tool. Missing receipt or live process group
        is uncertain, even if the PID file happens to look old.
        """
        with (self.private/'adapter.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            directory = self.private/('turn-'+str(invocation))
            if json.loads((directory/'input.json').read_text()) != dict(prompt=prompt):
                raise RuntimeError('recovery input mismatch')
            result = json.loads((directory/'result.json').read_text())
            process = json.loads((directory/'process.json').read_text())
            try:
                os.killpg(process['process_group'], 0)
            except ProcessLookupError:
                pass
            else:
                raise RuntimeError('prior process group is still live')
            state = json.loads(self.state_path.read_text())
            if (result.get('invocation') != invocation or state.get('invocations') != invocation+1
                    or state.get('active_attempt') not in [None, invocation]):
                raise RuntimeError('recovery counter mismatch')
            self.state = dict(state, active_attempt=None, session_id=result['session_id'])
            self.save_state()
            return result

    def _invoke(self, prompt, timeout):
        if (self.private/'wall-clock.json').exists() and self.deadline_scope is None:
            raise RuntimeError('registered invocation deadline scope is not attached')
        required = self.private/'isolation.json'
        if required.exists():
            policy = json.loads(required.read_text())
            if (self.command_wrapper is None
                    or hashlib.sha256(Path(policy['policy']).read_bytes()).hexdigest() != policy['sha256']
                    or getattr(getattr(self.command_wrapper, '__self__', None), 'sha256', None) != policy['sha256']):
                raise RuntimeError('registered candidate isolation is not attached or changed')
        command = self.command(prompt)
        if self.command_wrapper is not None:
            command = self.command_wrapper(command)
        index = self.state['invocations']
        directory = self.private/('turn-'+str(index))
        directory.mkdir()  # Never overwrite a prior attempt, including interrupted work.
        (directory/'input.json').write_text(json.dumps(dict(prompt=prompt), ensure_ascii=False)+'\n')
        self.state['invocations'] += 1
        self.state['active_attempt'] = index
        self.save_state()
        process = None
        started = time.monotonic()
        status = 'exited'
        with (self.deadline_scope(started+timeout) if self.deadline_scope else nullcontext()), (directory/'stdout').open('wb') as stdout, (directory/'stderr').open('wb') as stderr:
            try:
                process = subprocess.Popen(command, cwd=self.workspace, env=self.env, stdin=subprocess.DEVNULL,
                                           stdout=stdout, stderr=stderr, start_new_session=True)
                (directory/'process.json').write_text(json.dumps(dict(pid=process.pid, process_group=process.pid))+'\n')
                while process.poll() is None:
                    if time.monotonic()-started >= timeout:
                        status = 'timeout'; break
                    if stdout.tell()+stderr.tell() > 32*1024*1024:
                        status = 'output_limit'; break
                    time.sleep(.05)
            finally:
                if process is not None:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    process.wait()
        text = (directory/'stdout').read_text(errors='replace')
        if self.arm == 'opencode':
            sessions = set()
            for line in text.splitlines():
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if isinstance(event, dict) and isinstance(event.get('sessionID'), str) and event['sessionID']:
                    sessions.add(event['sessionID'])
            if len(sessions) == 1:
                session = sessions.pop()
                if self.state['session_id'] and self.state['session_id'] != session:
                    raise RuntimeError('opencode changed session')
                self.state['session_id'] = session
            else:
                status = 'missing_or_ambiguous_session'
        result = dict(status=status, exit_code=process.returncode, elapsed_s=time.monotonic()-started,
                      session_id=self.state['session_id'], invocation=index)
        (directory/'result.json').write_text(json.dumps(result, indent=2)+'\n')
        self.state['active_attempt'] = None
        self.save_state()
        return result
