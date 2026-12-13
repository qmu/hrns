"""Synthetic Responses/MCP roundtrip with a real Codex client; no upstream inference."""
import argparse
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import tempfile
import threading

from baseline_probe import capture, events, assess
from codex_catalog import prepare
from codex_mcp_probe import command_for, read_completed
from gateway_probe import configure, environment_for
from http_gateway import GatewayServer


def response_events(model, output, number):
    response = dict(id=f'resp_synthetic_{number}', object='response', status='completed',
                    model=model, output=output, usage=dict(input_tokens=1, output_tokens=1, total_tokens=2))
    sequence = [dict(type='response.created', response={**response, 'status': 'in_progress', 'output': []})]
    for index, item in enumerate(output):
        sequence.append(dict(type='response.output_item.added', output_index=index, item=item))
        sequence.append(dict(type='response.output_item.done', output_index=index, item=item))
    sequence.append(dict(type='response.completed', response=response))
    return [b'data: '+json.dumps(event).encode()+b'\n\n' for event in sequence]


class Challenge:
    def __init__(self, model, marker):
        self.model, self.marker = model, marker
        self.requests = 0
        self.result_returned = False

    def __call__(self, request):
        self.requests += 1
        failure = (400, {'error': {'message': 'synthetic challenge rejected protocol'}}, 'application/json')
        if self.requests > 2 or request.get('model') != self.model:
            return failure
        if self.requests == 1:
            groups = [tool for tool in request.get('tools', []) if isinstance(tool, dict)
                      and tool.get('type') == 'namespace' and tool.get('name') == 'mcp__hrns_eval']
            if len(groups) != 1 or not any(t.get('name') == 'read' and t.get('type') == 'function'
                                          for t in groups[0].get('tools', []) if isinstance(t, dict)):
                return failure
            output = [dict(type='function_call', id='fc_synthetic_read', call_id='call_synthetic_read',
                           name='read', namespace='mcp__hrns_eval', arguments='{"path":"marker.txt"}',
                           status='completed')]
        else:
            returned = [item for item in request.get('input', []) if isinstance(item, dict)
                        and item.get('type') == 'function_call_output'
                        and item.get('call_id') == 'call_synthetic_read']
            self.result_returned = len(returned) == 1 and self.marker in json.dumps(returned[0].get('output'))
            if not self.result_returned:
                return failure
            output = [dict(type='message', id='msg_synthetic_final', role='assistant', status='completed',
                           content=[dict(type='output_text', text=self.marker, annotations=[])])]
        return 200, response_events(self.model, output, self.requests), 'text/event-stream'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--codex', type=Path, required=True)
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--model', required=True)
    args = parser.parse_args()
    binary, codex = args.binary.resolve(strict=True), args.codex.resolve(strict=True)
    directory = Path(tempfile.mkdtemp(prefix='hrns-codex-synthetic-loop-', dir='/tmp')).resolve()
    root = directory/'workspace'
    root.mkdir(mode=0o700)
    marker = 'PUBLIC_SYNTHETIC_'+secrets.token_hex(16)
    (root/'marker.txt').write_text(marker)
    token = secrets.token_hex(32)
    environment = environment_for(directory, token)
    challenge = Challenge(args.model, marker)
    server = GatewayServer(challenge, token)
    thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': .1}, daemon=True)
    thread.start()
    report = dict(kind='codex_synthetic_gateway_mcp_loop', passed=False, real_model_requests=0,
                  real_credentials_available=False, formal_comparison_eligible=False,
                  usage_origin='synthetic_fixture_not_billable',
                  model=args.model, gateway_shutdown_confirmed=False)
    try:
        catalog, metadata = prepare(codex, args.model, root, environment, directory)
        report['catalog_compatibility'] = metadata
        command = configure('codex', codex, args.model, root, environment,
                            f'http://127.0.0.1:{server.server_port}/v1',
                            command_for(codex, binary, root, directory, args.model),
                            catalog=catalog, disable_code_mode=True)
        result = capture(command, root, environment, 30)
        parsed = events(result.stdout)
        report.update(assess('codex', parsed, marker=marker))
        report.update(exit_code=result.returncode, shared_read_completed=read_completed(parsed),
                      client_capture_cleanup_confirmed=True)
        for name, data in [('stdout.jsonl', result.stdout), ('stderr.txt', result.stderr)]:
            (directory/name).write_bytes(data)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        report['error_type'] = type(error).__name__
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
        report['gateway_shutdown_confirmed'] = not thread.is_alive()
    report.update(synthetic_requests=challenge.requests, tool_result_returned=challenge.result_returned)
    report['passed'] = (report.get('exit_code') == 0 and report.get('marker_matched') is True
                        and report.get('completion_event_observed') is True
                        and report.get('shared_read_completed') is True
                        and challenge.requests == 2 and challenge.result_returned
                        and report.get('client_capture_cleanup_confirmed') is True
                        and 'error_type' not in report
                        and report['gateway_shutdown_confirmed'])
    report['binary_sha256'] = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in [binary, codex]}
    report['limitations'] = ['Synthetic model chooses only the read tool; no coding quality or upstream API compatibility measured.',
                             'Explicit compatibility catalog and disabled code mode; not unchanged native product behavior.',
                             'Empty private client homes, no real credentials; no OS client isolation or independent egress audit.']
    (directory/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report))
    print('Protected synthetic run directory: '+str(directory))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
