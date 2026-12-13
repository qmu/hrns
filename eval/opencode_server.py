"""Bounded private native server lifetime for MCP startup probes."""
import base64
from contextlib import contextmanager
import json
import os
import re
import secrets
import signal
import socket
import subprocess
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, newurl):
        return None


def private_get(server, environment, path):
    """Bounded read of the trusted loopback server, never forwarding credentials."""
    return _private_request(server, environment, path)


def private_create_session(server, environment, permissions):
    """Apply parent-selected tool restrictions after built-in agent rules."""
    if (not isinstance(permissions, list) or not 1 <= len(permissions) <= 64
            or permissions[0] != dict(action='*', resource='*', effect='deny')
            or any(not isinstance(rule, dict) or set(rule) != {'action', 'resource', 'effect'}
                   or not isinstance(rule['action'], str) or not re.fullmatch(r'[A-Za-z0-9_*.-]{1,128}', rule['action'])
                   or rule['resource'] != '*' or rule['effect'] not in ('allow', 'deny') for rule in permissions)):
        raise ValueError('explicit bounded session permissions required')
    data = _private_request(server, environment, '/api/session',
                            dict(agent='build', permissions=permissions, title='hrns restricted evaluation'))
    info = data.get('data') if isinstance(data, dict) else None
    if (not isinstance(info, dict) or info.get('permissions') != permissions
            or not isinstance(info.get('id'), str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', info['id'])):
        raise ValueError('private session did not retain selected permissions')
    return info['id']


def _private_request(server, environment, path, body=None):
    address = urlsplit(server)
    if (address.scheme != "http" or address.hostname != "127.0.0.1" or not address.port
            or address.username is not None or address.password is not None
            or address.path or address.query or address.fragment
            or not isinstance(path, str) or not path.startswith("/api/")
            or any(c in path for c in ("?", "#", "\\", "\r", "\n"))):
        raise ValueError("invalid private server endpoint")
    authorization = "Basic " + base64.b64encode(
        ("opencode:" + environment["OPENCODE_SERVER_PASSWORD"]).encode()).decode()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    payload = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(server + path, data=payload,
        headers={"Authorization": authorization, **({'Content-Type': 'application/json'} if payload is not None else {})})
    try:
        with opener.open(request, timeout=2) as response:
            raw = response.read(2 * 1024 * 1024 + 1)
    except urllib.error.HTTPError as error:
        error.close()
        raise
    if len(raw) > 2 * 1024 * 1024:
        raise ValueError("private server observation exceeded bound")
    return json.loads(raw)


def connected(data, name):
    return (isinstance(data, dict) and isinstance(data.get("data"), list)
            and any(isinstance(item, dict) and item.get("name") == name
                    and item.get("status") == {"status": "connected"} for item in data["data"]))


@contextmanager
def private_server(binary, root, environment, directory, *, process_started=None, command_wrapper=None, mcp_name="hrns_eval"):
    password = secrets.token_hex(32)
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    authorization = "Basic " + base64.b64encode(("opencode:" + password).encode()).decode()
    descriptor = os.open(directory / "server.log", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as log:
        command = [str(binary), "serve", "--hostname", "127.0.0.1", "--port", str(port)]
        if command_wrapper is not None:
            command = command_wrapper(command, port)
        # The wrapper may prepare the candidate boundary and install its public
        # compiler/Cargo environment. Snapshot only after that preparation.
        environment = dict(environment)
        environment["OPENCODE_SERVER_PASSWORD"] = password
        process = subprocess.Popen(command,
                                   cwd=root, env=environment, stdin=subprocess.DEVNULL,
                                   stdout=log, stderr=log, start_new_session=True)
        try:
            if process_started is not None:
                process_started(process)
            deadline, settled, denied = time.monotonic() + 15, None, False
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise RuntimeError("private OpenCode server exited during startup")
                try:
                    if not denied:
                        try:
                            with opener.open(url + "/api/info", timeout=1):
                                raise RuntimeError("private server failed to require authentication")
                        except urllib.error.HTTPError as error:
                            error.close()
                            if error.code != 401:
                                raise RuntimeError("unexpected unauthenticated server response") from None
                            denied = True
                    request = urllib.request.Request(url + ("/api/mcp" if mcp_name is not None else "/api/info"), headers={"Authorization": authorization})
                    with opener.open(request, timeout=1) as response:
                        data = json.loads(response.read(1024 * 1024))
                    ready = connected(data, mcp_name) if mcp_name is not None else isinstance(data, dict)
                    if ready:
                        settled = settled or time.monotonic()
                        # Upstream reports a catalog reconciliation delay after connected.
                        # This is a bounded workaround; the actual tool call must still prove readiness.
                        if time.monotonic() - settled >= 1:
                            break
                    else:
                        settled = None
                except urllib.error.HTTPError as error:
                    error.close()
                    settled = None
                except (OSError, ValueError):
                    settled = None
                time.sleep(0.1)
            else:
                raise RuntimeError("private MCP server did not settle within startup deadline")
            yield url, environment
        finally:
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=3)
