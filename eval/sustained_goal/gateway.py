"""Evaluation-only bounded API admission, with a caller-supplied upstream.

This is not an egress sandbox. A live registration must prove the input-token
bound and require all candidate traffic (including metadata/workers) through it.
Responses are buffered up to a fixed bound, so forwarding adds measurable latency.
"""
import fcntl
import hashlib
import json
from pathlib import Path
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from budget import Budget, Refused
from native_upstream import NATIVE_ERROR_KINDS
from messages_usage import normalized_messages_usage


def nonnegative(value):
    if type(value) is not int or value < 0:
        raise ValueError('missing or invalid usage count')
    return value


def normalized_usage(path, content_type, payload, split_cache_lifetimes=False):
    """Normalize explicitly distinct wire profiles; never mix cache lifetimes."""
    if path.split("?",1)[0] == "/v1/messages":
        return normalized_messages_usage(content_type,payload)
    if 'text/event-stream' in content_type:
        usage = None
        completed = False
        for frame in payload.decode('utf-8').replace('\r\n', '\n').split('\n\n'):
            lines = [line[5:].lstrip() for line in frame.splitlines() if line.startswith('data:')]
            if not lines or lines == ['[DONE]']:
                continue
            event = json.loads('\n'.join(lines))
            if event.get('type') in ['error', 'response.failed', 'response.incomplete'] or event.get('error'):
                raise ValueError('failed stream')
            if path.endswith('/responses'):
                if event.get('type') == 'response.completed':
                    usage = event.get('response', {}).get('usage')
                    completed = event.get('response', {}).get('status') == 'completed'
            else:
                if event.get('usage') is not None:
                    if usage is not None and usage != event['usage']:
                        raise ValueError('conflicting stream usage')
                    usage = event['usage']
                if any(choice.get('finish_reason') is not None for choice in event.get('choices', [])):
                    completed = True
        if not completed:
            raise ValueError('incomplete stream')
    else:
        data = json.loads(payload)
        usage = data.get('usage')
        if path.endswith('/responses') and data.get('status') != 'completed':
            raise ValueError('incomplete response')
        if not path.endswith('/responses') and not any(c.get('finish_reason') is not None for c in data.get('choices', [])):
            raise ValueError('incomplete completion')
    if not isinstance(usage, dict):
        raise ValueError('missing usage')
    responses = path.endswith('/responses')
    input_tokens = nonnegative(usage.get('input_tokens' if responses else 'prompt_tokens'))
    output = nonnegative(usage.get('output_tokens' if responses else 'completion_tokens'))
    details = usage.get('input_tokens_details' if responses else 'prompt_tokens_details') or {}
    cached = nonnegative(details.get('cached_tokens', 0))
    written = nonnegative(details.get('cache_write_tokens', 0))
    lifetime = details.get('cache_write_tokens_details')
    short, long = 0, 0
    if written or lifetime is not None:
        if not isinstance(lifetime, dict) or set(lifetime) != {'ttl_30m_tokens', 'ttl_12h_tokens'}:
            raise ValueError('cache write lifetime unavailable')
        short = nonnegative(lifetime['ttl_30m_tokens'])
        long = nonnegative(lifetime['ttl_12h_tokens'])
        if short+long != written:
            raise ValueError('cache write counts inconsistent')
    if cached+written > input_tokens:
        raise ValueError('cache usage exceeds total input')
    total = usage.get('total_tokens')
    if total is not None and nonnegative(total) != input_tokens+output:
        raise ValueError('inconsistent total tokens')
    if any(usage.get(key, 0) != 0 for key in ['cache_creation_input_tokens', 'cache_write_tokens']):
        raise ValueError('unsupported top-level cache usage')
    if long and not split_cache_lifetimes:
        raise ValueError('12h cache price not registered')
    normalized = dict(input=input_tokens-cached-written, cached=cached, cache_write=short, output=output)
    if split_cache_lifetimes:
        normalized['cache_write_12h'] = long
    return normalized


class Gateway(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, directory, wallet_path, prices, campaign, per_run, run_id,
                 model, input_token_bound, max_output, upstream, port=0, request_profile=None, reservation_output=None):
        if type(input_token_bound) is not int or input_token_bound < 1 or type(max_output) is not int or max_output < 1:
            raise ValueError('positive registered token bounds required')
        if 'cache_write_5m' in prices or 'cache_write_1h' in prices:
            raise ValueError('Messages requires a separately registered native transport')
        if request_profile not in [None, 'codex-common-mcp-v1', 'codex-common-mcp-summary-v1', 'codex-common-mcp-bounded-v2']:
            raise ValueError('unsupported evaluation request profile')
        self.request_profile = request_profile
        if reservation_output is not None and (type(reservation_output) is not int or reservation_output < max_output):
            raise ValueError('reservation output must cover every admitted output request')
        self.reservation_output = reservation_output
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.wallet_path, self.prices, self.campaign, self.per_run = wallet_path, prices, campaign, per_run
        self.run_id, self.model, self.input_token_bound, self.max_output = run_id, model, input_token_bound, max_output
        self.upstream = upstream
        self.lock = threading.Lock()
        self.lifecycle = threading.Condition()
        self.closing = False
        self.active_dispatches = 0
        profile = dict(run_id=run_id, model=model, wallet_path=str(Path(wallet_path).resolve()), input_token_bound=input_token_bound,
                       max_output=max_output, prices=prices, campaign=campaign, per_run=per_run, bind_port=port)
        if request_profile is not None:
            profile['request_profile'] = request_profile
        if reservation_output is not None:
            profile['reservation_output'] = reservation_output
        encoded = json.dumps(profile, indent=2, sort_keys=True)+'\n'
        file = self.directory/'profile.json'
        if file.exists():
            if file.read_text() != encoded:
                raise ValueError('frozen gateway profile changed')
        else:
            with file.open('x') as stream:
                stream.write(encoded)
        # One controller owns this run. A live old owner is not a crashed owner.
        self.owner_lock = (self.directory/'owner.lock').open('a')
        try:
            fcntl.flock(self.owner_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            wallet = self.wallet()
            try:
                if wallet.unresolved(run_id):
                    wallet.halt('prior gateway request has unresolved usage')
                    raise Refused('prior exposure unresolved; no automatic replay')
            finally:
                wallet.close()
            super().__init__(('127.0.0.1', port), Handler)
        except BaseException:
            self.owner_lock.close()
            raise

    def server_close(self):
        try:
            super().server_close()
        finally:
            self.owner_lock.close()

    def wallet(self):
        return Budget(self.wallet_path, self.prices, self.campaign, self.per_run)

    def seal_and_drain(self, timeout):
        """Refuse new inference; let admitted usage settle before broker teardown.

        This never extends the candidate's deadline or replays a request. A false
        result is inconclusive: retain reservations and stop the campaign.
        """
        if timeout < 0:
            raise ValueError('nonnegative drain timeout required')
        with self.lifecycle:
            self.closing = True
            return self.lifecycle.wait_for(lambda: self.active_dispatches == 0, timeout)

    def dispatch(self, path, body):
        with self.lifecycle:
            if self.closing:
                return 503, 'application/json', b'{"error":{"kind":"policy","message":"Inference admission closed."}}'
            self.active_dispatches += 1
        try:
            return self._dispatch(path, body)
        finally:
            with self.lifecycle:
                self.active_dispatches -= 1
                self.lifecycle.notify_all()

    def _dispatch(self, path, body):
        if path not in ['/v1/responses', '/v1/chat/completions']:
            return 404, 'application/json', b'{"error":"unsupported route"}'
        native_codex = self.request_profile in ['codex-common-mcp-v1', 'codex-common-mcp-summary-v1', 'codex-common-mcp-bounded-v2']
        if native_codex:
            from codex_common_upstream import validate_request
            try:
                if path != '/v1/responses': raise ValueError('Responses only')
                validate_request(body, self.model, 'auto' if self.request_profile == 'codex-common-mcp-summary-v1' else None,
                                 self.max_output if self.request_profile == 'codex-common-mcp-bounded-v2' else None)
            except (ValueError, TypeError):
                return 400, 'application/json', b'{"error":"registered Codex request differs"}'
        tools = body.get('tools', [])
        def local_tool(tool):
            return isinstance(tool,dict) and (tool.get('type')=='function' or
                tool.get('type')=='namespace' and tool.get('name')=='hrns' and isinstance(tool.get('tools'),list)
                and all(isinstance(t,dict) and t.get('type')=='function' for t in tool['tools']))
        if not native_codex and (not isinstance(tools, list) or not all(local_tool(tool) for tool in tools)):
            return 400, 'application/json', b'{"error":"only local function tools are registered; hosted tool fees are not budgeted"}'
        if body.get('model') != self.model:
            return 400, 'application/json', b'{"error":"registered model mismatch"}'
        key = 'max_output_tokens' if path.endswith('/responses') else 'max_completion_tokens' if 'max_completion_tokens' in body else 'max_tokens'
        requested = body.get(key, self.max_output)
        if type(requested) is not int or not 1 <= requested <= self.max_output:
            return 400, 'application/json', b'{"error":"registered output limit exceeded"}'
        if any(field in body for field in ['max_tokens', 'max_completion_tokens', 'max_output_tokens'] if field != key):
            return 400, 'application/json', b'{"error":"ambiguous output bounds"}'
        if any(key in body for key in ['n', 'best_of']):
            return 400, 'application/json', b'{"error":"multiple generations not supported"}'
        # Preserve the client request before registered output/usage normalization.
        # Request bodies contain no authorization headers; credentials stay in the controller.
        client_request = json.dumps(dict(path=path, body=body), indent=2)+'\n'
        if not native_codex or self.request_profile == 'codex-common-mcp-bounded-v2':
            body = dict(body, **{key: requested})
        if path.endswith('/chat/completions') and body.get('stream'):
            body['stream_options'] = dict(body.get('stream_options') or {}, include_usage=True)
        request_id = uuid.uuid4().hex
        record = self.directory/request_id
        wallet = self.wallet()
        admitted = False
        try:
            wallet.reserve(request_id, self.run_id, self.input_token_bound, self.reservation_output if self.reservation_output is not None else requested)
            admitted = True
            record.mkdir()
            (record/'client-request.json').write_text(client_request)
            (record/'request.json').write_text(json.dumps(dict(path=path, body=body), indent=2)+'\n')
            status, content_type, response = self.upstream(path, body)
            if type(response) is not bytes or len(response) > 16*1024*1024:
                raise ValueError('upstream response bound exceeded')
            (record/'response.bin').write_bytes(response)
            (record/'response.json').write_text(json.dumps(dict(status=status, content_type=content_type,
                        sha256=hashlib.sha256(response).hexdigest()))+'\n')
            if status != 200:
                raise ValueError('upstream HTTP error; usage unknown')
            usage = normalized_usage(path, content_type, response, split_cache_lifetimes='cache_write_12h' in self.prices)
            wallet.settle(request_id, usage)
            (record/'settlement.json').write_text(json.dumps(usage, sort_keys=True)+'\n')
            return status, content_type, response
        except Exception as error:
            if admitted:
                # Preserve unknown exposure and stop every arm sharing this wallet.
                try:
                    wallet.settle(request_id, None)
                except Refused:
                    pass
            kind=getattr(error,'kind','budget' if isinstance(error,Refused) else 'controller_stop')
            if not isinstance(kind,str) or kind not in NATIVE_ERROR_KINDS | {'controller_stop'}:
                kind='controller_stop'
            # Diagnostic is controller-owned; no exception text or credential payload.
            with self.lock:
                with (self.directory/'refusals.jsonl').open('a') as stream:
                    stream.write(json.dumps(dict(request_id=request_id, admitted=admitted, error_type=type(error).__name__, kind=kind))+'\n')
            return 503, 'application/json', json.dumps(dict(error=dict(type='budget_or_upstream_stop',kind=kind,
                message='Controller stopped this campaign.'))).encode()
        finally:
            wallet.close()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_POST(self):
        self.connection.settimeout(30)
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 2*1024*1024 or self.headers.get('Transfer-Encoding'):
                raise ValueError('invalid request length')
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise ValueError('object required')
            status, content_type, data = self.server.dispatch(self.path, body)
        except (ValueError, OSError):
            status, content_type, data = 400, 'application/json', b'{"error":"invalid request"}'
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass  # Provider usage remains charged even when the client disconnects.
