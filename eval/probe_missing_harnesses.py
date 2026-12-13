"""Zero-model-cost transport qualification for the two missing comparison clients.

This is not a task benchmark. Real endpoints and parent credentials are never used.
"""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import shlex
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

from baseline_probe import capture, events, assess, setup
from macos_client_sandbox import profile
from run_native_codex_gateway import configure

sys.path.insert(0, str(Path(__file__).parent / 'sustained_goal'))
from test_adapters import responses

ROOT = Path(__file__).resolve().parents[1]
MARKER = 'SYNTHETIC_TRANSPORT_OK'
MODEL = 'fixture-transport-only'


def claude_stream(model, block=None):
    message = dict(id='msg_fixture', type='message', role='assistant', model=model,
                   content=[], stop_reason=None, stop_sequence=None,
                   usage=dict(input_tokens=20, output_tokens=0))
    block = block or dict(type='text', text=MARKER)
    tool = block['type'] == 'tool_use'
    initial = dict(block, input={}) if tool else dict(type='text', text='')
    delta = dict(type='input_json_delta', partial_json=json.dumps(block['input'])) if tool else dict(type='text_delta', text=block['text'])
    rows = [dict(type='message_start', message=message),
            dict(type='content_block_start', index=0, content_block=initial),
            dict(type='content_block_delta', index=0, delta=delta),
            dict(type='content_block_stop', index=0),
            dict(type='message_delta', delta=dict(stop_reason='tool_use' if tool else 'end_turn', stop_sequence=None),
                 usage=dict(output_tokens=5)), dict(type='message_stop')]
    return ''.join('event: '+r['type']+'\ndata: '+json.dumps(r)+'\n\n' for r in rows).encode()


class Fixture(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, arm, workspace=None, model=MODEL):
        self.model = model
        self.workspace = workspace
        self.arm, self.requests = arm, []
        self.lock = threading.Lock()
        self.stop_requested = threading.Event()
        super().__init__(('127.0.0.1', 0), Handler)

    def reply(self, path, body):
        with self.lock:
            self.requests.append(dict(path=path, body=body))
            if len(self.requests) >= 4:
                self.stop_requested.set()
            if len(self.requests) > 4:
                return 429, b'{"error":"fixture request cap"}'
            expected = '/v1/responses' if self.arm == 'codex' else '/v1/messages'
            if path.split('?')[0] != expected or body.get('model') != self.model or body.get('stream') is not True:
                return 400, b'{"error":"fixture protocol mismatch"}'
            if self.workspace is not None:
                sequence = len(self.requests)
                names = {tool.get('name') for tool in body.get('tools', []) if isinstance(tool, dict)}
                if not {'Read', 'Bash'} <= names:
                    self.stop_requested.set()
                    return 400, b'{"error":"required native tools unavailable"}'
                if sequence > 1:
                    messages = body.get('messages', [])
                    content = messages[-1].get('content', []) if messages else []
                    expected = 'fixture_read' if sequence == 2 else 'fixture_write'
                    results = [v for v in content if isinstance(v, dict) and v.get('type') == 'tool_result' and v.get('tool_use_id') == expected] if isinstance(content, list) else []
                    if len(results) != 1 or results[0].get('is_error'):
                        return 400, b'{"error":"tool result required"}'
                    if sequence == 2 and 'PUBLIC_SOURCE_42' not in json.dumps(results[0].get('content')):
                        return 400, b'{"error":"source marker not returned"}'
                if sequence == 1:
                    block = dict(type='tool_use', id='fixture_read', name='Read', input=dict(file_path=str(self.workspace/'source.txt')))
                elif sequence == 2:
                    block = dict(type='tool_use', id='fixture_write', name='Bash', input=dict(command="printf '%s\\n' PUBLIC_SOURCE_42 > "+shlex.quote(str(self.workspace/'copied.txt')), description='Write the synthetic fixture output'))
                elif sequence == 3:
                    block = dict(type='text', text=MARKER)
                else:
                    return 400, b'{"error":"roundtrip already complete"}'
                return 200, claude_stream(self.model, block)
            return 200, responses(MARKER, self.model) if self.arm == 'codex' else claude_stream(self.model)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_POST(self):
        length = self.headers.get('Content-Length', '')
        if not length.isdigit() or not 0 < int(length) <= 2 * 1024 * 1024:
            self.send_error(413)
            return
        try:
            body = json.loads(self.rfile.read(int(length)))
            if not isinstance(body, dict):
                raise ValueError('object required')
        except (ValueError, UnicodeError):
            self.send_error(400)
            return
        status, data = self.server.reply(self.path, body)
        self.send_response(status)
        self.send_header('Content-Type', 'text/event-stream' if status == 200 else 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def completion(arm, stdout):
    parsed = events(stdout)
    if arm == 'codex':
        grade = assess(arm, parsed, marker=MARKER)
        return grade['marker_matched'] and grade['completion_event_observed'] and grade['tool_events_observed'] == 0
    results = [e for e in parsed if e.get('type') == 'result']
    return len(results) == 1 and results[0].get('is_error') is False and results[0].get('result', '').strip() == MARKER


def probe(arm, binary, output, tool_roundtrip=False):
    output.mkdir()
    fixture = Fixture(arm, model='claude-sonnet-5-5' if arm == 'claude' else 'gpt-6-luna')
    thread = threading.Thread(target=fixture.serve_forever, daemon=True)
    thread.start()
    report = dict(arm=arm, status='failed', external_model_requests=0,
                  fixture_model=fixture.model, binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest())
    try:
        with tempfile.TemporaryDirectory(prefix='hrns-transport-') as tmp:
            private = Path(tmp).resolve()
            workspace = private / 'workspace'
            workspace.mkdir()
            if tool_roundtrip:
                if arm != 'claude':raise ValueError('only native Claude tool roundtrip qualified by this driver')
                (workspace/'source.txt').write_text('PUBLIC_SOURCE_42\n')
                fixture.workspace = workspace
            env = dict(PATH='/usr/bin:/bin', LANG='en_US.UTF-8', TERM='dumb')
            for key in ['HOME', 'TMPDIR', 'XDG_CONFIG_HOME', 'XDG_DATA_HOME', 'XDG_CACHE_HOME', 'XDG_STATE_HOME']:
                path = private / key.lower()
                path.mkdir()
                env[key] = str(path)
            url = f'http://127.0.0.1:{fixture.server_port}/v1'
            if arm == 'codex':
                command = configure(setup(arm, binary, fixture.model, workspace), url)
                command[-1] = 'Reply with exactly '+MARKER+'.'
                env['HRNS_GATEWAY_TOKEN'] = 'synthetic-local-only'
            else:
                env.update(CLAUDE_CODE_TMPDIR=env['TMPDIR'], ANTHROPIC_API_KEY='synthetic-local-only',
                           ANTHROPIC_BASE_URL=url[:-3], DISABLE_NON_ESSENTIAL_MODEL_CALLS='1',
                           CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC='1')
                command = [str(binary), '-p', '--bare', '--no-session-persistence',
                           '--strict-mcp-config', '--mcp-config', '{"mcpServers":{}}',
                           '--output-format', 'stream-json', '--verbose', '--model', fixture.model,
                           '--max-turns', '3' if tool_roundtrip else '1', '--tools', 'Read,Bash' if tool_roundtrip else '', '--permission-prompts', 'none',
                           *(['--allowedTools', 'Read', 'Bash', '--permission-mode', 'acceptEdits'] if tool_roundtrip else []),
                           '--', 'Perform the fixture read and write operations.' if tool_roundtrip else 'Reply with the fixture transport marker.']
            policy = output / 'isolation.sb'
            policy_text = profile([binary], [private], outbound_ports=[fixture.server_port])
            # Keep preference IPC outside the private-file policy. The v2 attempt
            # with two cfprefsd Mach names still failed and is retained separately.
            policy.write_text(policy_text)
            argv = ['/usr/bin/sandbox-exec', '-f', str(policy.resolve()), *command]
            (output / 'invocation.json').write_text(json.dumps(dict(argv=argv, env=env), indent=2)+'\n')
            started = time.monotonic()
            owned = []
            try:
                result = capture(argv, workspace, env, 25, output_limit=1024*1024, process_started=owned.append, cancelled=fixture.stop_requested.is_set)
                stdout, stderr = result.stdout, result.stderr
                report.update(exit_code=result.returncode, completion_verified=completion(arm, stdout))
            except subprocess.TimeoutExpired as error:
                stdout, stderr = error.output or b'', error.stderr or b''
                report.update(error_type='FixtureContractRefused' if fixture.stop_requested.is_set() else 'TimeoutExpired', completion_verified=False)
            except Exception as error:
                stdout, stderr = b'', b''
                report.update(error_type=type(error).__name__, completion_verified=False)
            cleanup = True
            for process in owned:
                try:
                    os.killpg(process.pid, 0)
                except ProcessLookupError:
                    pass
                except OSError:
                    cleanup = False
                else:
                    # Only this probe's newly created process group can be signalled.
                    from baseline_probe import reap_group
                    try:
                        reap_group(process)
                        os.killpg(process.pid, 0)
                        cleanup = False
                    except ProcessLookupError:
                        pass
                    except Exception:
                        cleanup = False
            report.update(process_group_cleanup_confirmed=cleanup, owned_pids=[p.pid for p in owned])
            artifact_ok = True
            if tool_roundtrip:
                artifact = workspace/'copied.txt'
                artifact_ok = artifact.is_file() and artifact.read_bytes() == b'PUBLIC_SOURCE_42\n'
                report['artifact_verified'] = artifact_ok
                if artifact.is_file():(output/'copied.txt').write_bytes(artifact.read_bytes())
            (output / 'stdout').write_bytes(stdout)
            (output / 'stderr').write_bytes(stderr)
            report.update(seconds=time.monotonic()-started, requests=len(fixture.requests),
                          binary_unchanged=hashlib.sha256(binary.read_bytes()).hexdigest()==report['binary_sha256'])
            if report.get('exit_code') == 0 and report['completion_verified'] and report['requests'] == (3 if tool_roundtrip else 1) and report['binary_unchanged'] and cleanup and artifact_ok:
                report['status'] = 'scripted_tool_roundtrip_qualified' if tool_roundtrip else 'transport_qualified'
    finally:
        fixture.shutdown()
        fixture.server_close()
        thread.join(timeout=3)
        (output / 'requests.json').write_text(json.dumps(fixture.requests, indent=2)+'\n')
        report['fixture_stopped'] = not thread.is_alive()
        if not report['fixture_stopped']:report['status'] = 'failed'
        (output / 'result.json').write_text(json.dumps(report, indent=2)+'\n')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--claude-tool-roundtrip', action='store_true')
    args = parser.parse_args()
    args.output.mkdir()
    census = json.loads((ROOT/'eval/evidence/runtime-payload-20261112/result.json').read_text())
    sources = [Path(__file__).resolve(), ROOT/'eval/baseline_probe.py', ROOT/'eval/macos_client_sandbox.py', ROOT/'eval/run_native_codex_gateway.py', ROOT/'eval/sustained_goal/test_adapters.py']
    hashes = {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
    (args.output/'driver.py').write_bytes(Path(__file__).read_bytes())
    results = []
    for arm in (['claude'] if args.claude_tool_roundtrip else ['codex', 'claude']):
        binary = Path(census['harnesses'][arm]['roots']['standalone']).resolve(strict=True)
        results.append(probe(arm, binary, args.output/arm, args.claude_tool_roundtrip))
    report = dict(kind='missing_client_transport_v1', source_sha256=hashes, sources_unchanged=all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==v for p,v in hashes.items()), results=results, external_model_requests=0,
                  scope='Synthetic native read/write roundtrip, not autonomous model ability or task quality.' if args.claude_tool_roundtrip else 'One synthetic text-only response through each installed CLI; no task, tool, quality, efficiency or isolation superiority claim.')
    (args.output/'result.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report, indent=2))
    return 0 if report['sources_unchanged'] and all(r['status'] in ['transport_qualified','scripted_tool_roundtrip_qualified'] for r in results) else 1


if __name__ == '__main__':
    raise SystemExit(main())
