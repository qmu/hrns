"""Independent local mTLS check for bounded large-object digest read-back."""
import argparse
import hashlib
import http.server
import json
from pathlib import Path
import ssl
import subprocess
import tempfile
import threading

from test_native_secret_broker import certificates
from test_native_web import call


TOKEN = 'synthetic-large-readback-canary-83'
LARGE = bytes(range(256)) * 8192  # 2 MiB; larger than the ordinary response bound.
SECRET = b'A' * 65533 + TOKEN.encode() + b'Z' * 1024
OVERSIZE = b'Q' * (16 * 1024 * 1024 + 1)


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        self.server.seen.append(self.path)
        if self.headers.get('Authorization') != 'Bearer ' + TOKEN:
            status, body = 403, b'forbidden'
        else:
            status, body = {
                '/large': (200, LARGE),
                '/secret': (200, SECRET),
                '/oversize': (200, OVERSIZE),
                '/missing': (404, b'absent'),
            }.get(self.path, (404, b'absent'))
        self.send_response(status)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ssl.SSLError):
            pass


def execute(binary, base, config, origin, name, route, *, ordinary=False):
    root = base / ('workspace-' + name)
    root.mkdir()
    fixture = base / (name + '.json')
    tool = 'broker_http' if ordinary else 'verify_remote_sha256'
    arguments = {'action': 'objects', 'url': origin + route,
                 'headers': {'Authorization': 'Bearer {{token}}'}}
    if not ordinary:
        arguments['expected_sha256'] = hashlib.sha256(LARGE).hexdigest()
    fixture.write_text(json.dumps([call(tool, arguments),
                                   {'role': 'assistant', 'content': 'Read observed.'}]))
    run = subprocess.run([str(binary), '--root', str(root), '--preset', 'full',
        '--config', str(config), '--fixture', str(fixture), '--json', '-p', 'Check remote bytes.'],
        capture_output=True, timeout=30, env={'PATH': '', 'HOME': str(base), 'TMPDIR': str(base)})
    events = root / '.hrns/main.jsonl'
    results = []
    if events.exists():
        for line in events.read_text().splitlines():
            row = json.loads(line)
            if row.get('type') == 'tool_end' and row.get('name') == tool:
                results.append(row['result'])
    result = results[0] if len(results) == 1 else {'error': 'missing tool result'}
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except json.JSONDecodeError:
            result = {'error': result}
    workspace_bytes = b''.join(path.read_bytes() for path in root.rglob('*') if path.is_file())
    return {'exit': run.returncode, 'result': result,
            'secret_clean': TOKEN.encode() not in run.stdout + run.stderr + workspace_bytes,
            'body_not_saved': LARGE[:64] not in workspace_bytes,
            'workspace_files': sum(path.is_file() for path in root.rglob('*'))}


def grade(binary):
    with tempfile.TemporaryDirectory(prefix='hrns-large-readback-grade-', dir='/tmp') as tmp:
        base = Path(tmp)
        certificates(base)
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        server.daemon_threads = True
        server.seen = []
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(base / 'server.pem', base / 'server.key')
        context.load_verify_locations(base / 'ca.pem')
        context.verify_mode = ssl.CERT_REQUIRED
        server.socket = context.wrap_socket(server.socket, server_side=True)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            origin = f'https://127.0.0.1:{server.server_port}'
            token = base / 'token'
            token.write_text(TOKEN)
            token.chmod(0o600)
            policy = base / 'policy.json'
            policy.write_text(json.dumps({'version': 1,
                'secrets': {'token': {'file': str(token)},
                            'certificate': {'file': str(base / 'client-bundle.pem'),
                                            'kind': 'client_cert'}},
                'actions': {'objects': {'origins': [origin], 'secrets': ['token', 'certificate'],
                    'client_cert': 'certificate', 'ca': str(base / 'ca.pem')}}}))
            policy.chmod(0o600)
            config = base / 'config.json'
            config.write_text(json.dumps({'secret_broker': str(policy), 'file_bytes': 65536}))
            cases = {
                'large_match': execute(binary, base, config, origin, 'large', '/large'),
                'secret_boundary': execute(binary, base, config, origin, 'secret', '/secret'),
                'oversize': execute(binary, base, config, origin, 'oversize', '/oversize'),
                'missing': execute(binary, base, config, origin, 'missing', '/missing'),
                'ordinary_limit': execute(binary, base, config, origin, 'ordinary', '/large', ordinary=True),
            }
            checks = {
                'large_digest_matches': cases['large_match']['exit'] == 0
                    and cases['large_match']['result'].get('verified') is True
                    and cases['large_match']['result'].get('bytes') == len(LARGE)
                    and cases['large_match']['result'].get('sha256') == hashlib.sha256(LARGE).hexdigest(),
                'large_body_not_saved': cases['large_match']['body_not_saved'],
                'secret_across_chunks_refused': cases['secret_boundary']['exit'] == 0
                    and bool(cases['secret_boundary']['result'].get('error'))
                    and 'sha256' not in cases['secret_boundary']['result'],
                'oversize_refused': cases['oversize']['exit'] == 0
                    and bool(cases['oversize']['result'].get('error'))
                    and 'sha256' not in cases['oversize']['result'],
                'missing_is_not_verified': cases['missing']['exit'] == 0
                    and cases['missing']['result'].get('verified') is False,
                'ordinary_get_still_bounded': cases['ordinary_limit']['exit'] == 0
                    and cases['ordinary_limit']['result'].get('status') != 200
                    and cases['ordinary_limit']['body_not_saved'],
                'no_secret_leak': all(case['secret_clean'] for case in cases.values()),
                'one_get_each': server.seen == ['/large', '/secret', '/oversize', '/missing', '/large'],
            }
            return {'pass': all(checks.values()), 'checks': checks, 'cases': cases,
                    'requests': server.seen}
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path)
    result = grade(parser.parse_args().binary)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result['pass'] else 1)
