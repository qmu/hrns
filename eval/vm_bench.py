#!/usr/bin/env python3
"""Run desktop bench v3 once with text in a disposable Tart clone."""
import argparse
from contextlib import contextmanager, nullcontext
from datetime import datetime
import http.client
import http.server
import ipaddress
import json
import os
from pathlib import Path
import plistlib
import secrets
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit

if __package__:
    from . import desktop_bench as bench
else:
    import desktop_bench as bench

ROOT = bench.ROOT
GUI = "sudo -n launchctl asuser 501 sudo -n -u admin"
PYTHON = "/usr/local/bin/python3"
LOOPBACK = "127.0.0.1"
# Never inherit provider keys in ssh, Tart, build helpers or the guest.
ENV = {k: os.environ[k] for k in ("HOME", "PATH", "TMPDIR", "LANG", "CARGO_HOME", "RUSTUP_HOME")
       if k in os.environ}


class BenchError(Exception):
    """Only fixed diagnostics and public run identifiers may be printed."""

    def __init__(self, message, exit_code=1):
        super().__init__(message)
        self.exit_code = exit_code


def host_key():
    value, filename = os.getenv("HRNS_API_KEY"), os.getenv("HRNS_API_KEY_FILE")
    if bool(value) == bool(filename):
        raise BenchError("Set exactly one host HRNS_API_KEY or HRNS_API_KEY_FILE")
    if filename:
        with os.fdopen(os.open(filename, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
            info = os.fstat(f.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or info.st_nlink != 1
                    or info.st_uid not in (0, os.getuid()) or info.st_size > 8192):
                raise BenchError("A private host credential file is required")
            value = f.read(8193).decode("ascii").rstrip("\r\n")
    if not value or len(value) > 8192 or not all(33 <= ord(c) <= 126 for c in value):
        raise BenchError("Invalid host credential")
    return value


def live_config(source, key):
    # The guest gets only the small subset needed by a direct Chat Completions run.
    unsupported = "VM live requires chat with an explicit HTTPS base_url. Native brokers and Clef/Jev lack a proxy override."
    if not isinstance(source, dict) or source.get("desktop_decider", "chat") != "chat":
        raise BenchError(unsupported)
    base = source.get("base_url")
    if not isinstance(base, str) or not base.startswith("https://") or any(
            c in base for c in "@?#\\") or any(ord(c) <= 32 for c in base):
        raise BenchError(unsupported)
    upstream = urlsplit(base)
    if not upstream.hostname or not source.get("model") or upstream.port == 0:
        raise BenchError(unsupported)
    allowed = {"base_url", "model", "desktop_decider", "desktop_decider_model", "desktop_decider_effort",
               "desktop_pointer_speed", "desktop_feedback_ms", "desktop_call_timeout_ms",
               "desktop_allow_drive", "desktop_unattended", "max_requests", "max_turns", "max_total_tokens",
               "max_output_tokens", "max_tokens_parameter", "max_retries", "retry_delay_ms", "http_timeout_secs",
               "context_bytes", "tool_output_bytes", "computer_timeout_secs", "computer_max_steps",
               "model_options", "elastic"}
    if source.keys() - allowed:
        raise BenchError("Unsupported VM config fields. Use a dedicated direct chat config.")
    guest = {k: v for k, v in source.items() if k != "base_url"}
    for field, names in (("elastic", {"models", "efforts", "max_output_tokens"}),
                         ("model_options", {"reasoning_effort", "temperature", "top_p", "verbosity"})):
        obj = guest.get(field, {})
        if not isinstance(obj, dict) or obj.keys() - names:
            raise BenchError(unsupported)
        for name, v in obj.items():
            if name in ("models", "efforts"):
                if not isinstance(v, list) or not all(isinstance(i, str) for i in v):
                    raise BenchError("Invalid elastic grant")
            elif isinstance(v, (list, dict)):
                raise BenchError("Invalid model option")
    if any(isinstance(v, (dict, list)) for k, v in guest.items() if k not in ("elastic", "model_options")):
        raise BenchError("Invalid VM config")
    if key in json.dumps(guest, ensure_ascii=False) or key in base:
        raise BenchError("Host credential in config")
    return upstream, guest


def upstream_headers(key):
    # Rebuild from scratch. No client Authorization, cookies or forwarding headers.
    return {"Authorization": "Bearer " + key, "Content-Type": "application/json", "Accept-Encoding": "identity"}


class Proxy(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        server = self.server
        self.connection.settimeout(95)
        if (self.path != server.route or self.headers.get("Transfer-Encoding")
                or len(self.headers.get_all("Content-Length", [])) != 1):
            return self.send_error(403)
        length = int(self.headers["Content-Length"])
        if not 0 < length <= 8 * 1024 * 1024:
            return self.send_error(413)
        body = self.rfile.read(length)
        if len(body) != length or json.loads(body).get("model") not in server.models:
            return self.send_error(403)
        url = server.upstream
        conn = http.client.HTTPSConnection(url.hostname, url.port, timeout=90)
        try:
            conn.request("POST", url.path.rstrip("/") + "/chat/completions", body, upstream_headers(server.key))
            response = conn.getresponse()
            # No redirects, upstream headers, provider error details or request logs.
            if not 200 <= response.status < 300:
                return self.send_error(response.status if 400 <= response.status < 600 else 502)
            kind = response.headers.get_content_type()
            if kind not in ("application/json", "text/event-stream") or response.getheader("Content-Encoding", "identity") != "identity":
                return self.send_error(502)
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Connection", "close")
            self.end_headers()
            # Preserve SSE event delivery. A credential cannot cross a line break.
            remaining = 2 * 1024 * 1024
            while remaining:
                line = response.readline(remaining + 1)
                if not line or len(line) > remaining or server.key.encode() in line:
                    return
                remaining -= len(line)
                self.wfile.write(line)
        finally:
            conn.close()


class LocalProxy(http.server.ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        # BaseServer otherwise prints a traceback, potentially containing header data.
        pass


@contextmanager
def live_proxy(source):
    key = host_key()
    upstream, config = live_config(source, key)
    # hrns forbids Authorization on plain HTTP, even loopback. Put a random
    # per-run dummy token in the base path and leave guest key variables unset.
    token = secrets.token_hex(24)
    with LocalProxy((LOOPBACK, 0), Proxy) as server:
        server.route = f"/{token}/chat/completions"
        server.upstream, server.key = upstream, key
        server.models = {config["model"], config.get("desktop_decider_model", config["model"])}
        port = server.server_port
        config["base_url"] = f"http://{LOOPBACK}:{port}/{token}"
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield config, ["-o", "ExitOnForwardFailure=yes", "-R", f"{LOOPBACK}:{port}:{LOOPBACK}:{port}"]
        finally:
            server.shutdown()
            thread.join()


def command(*args, timeout=120, **kwargs):
    return subprocess.run(args, cwd=ROOT, env=ENV, check=True, timeout=timeout, **kwargs)


def build_runner(directory):
    app = directory / "BenchRunner.app"
    contents = app / "Contents"
    (contents / "MacOS").mkdir(parents=True)
    (contents / "Info.plist").write_bytes(plistlib.dumps(dict(
        CFBundleIdentifier="org.qmu.hrns.BenchRunner", CFBundleName="BenchRunner",
        CFBundleExecutable="BenchRunner", CFBundlePackageType="APPL", LSBackgroundOnly=True)))
    command("swiftc", ROOT / "eval/vm_guest/BenchRunner.swift", "-o", contents / "MacOS/BenchRunner",
            timeout=180)
    command("codesign", "--force", "--sign", "-", app)


def stage(directory, opts):
    binary = opts.binary
    if not binary:
        command("cargo", "build", "--release", "--all-features", timeout=1800)
        binary = ROOT / "target/release/hrns"
    shutil.copy(binary, directory / "hrns")
    build_runner(directory)
    for name, path in (("Ladder", opts.ladder), ("Canary", opts.canary)):
        if name == "Canary" and opts.drive:
            continue
        if path and path.suffix == ".app":
            path = path / "Contents/MacOS" / name
        bench.build_app(directory, name, path, env=ENV)
    driver = directory / "eval"
    (driver / "native_tui").mkdir(parents=True)
    for file in ("desktop_bench.py", "native_tui/__init__.py", "native_tui/driver.py"):
        shutil.copy(ROOT / "eval" / file, driver / file)
    shutil.copy(ROOT / "eval/vm_guest/grant.sh", directory / "grant.sh")


@contextmanager
def trial_vm(name):
    command("tart", "clone", "hrns-bench", name, timeout=300)
    process = None
    try:
        process = subprocess.Popen(["caffeinate", "-i", "tart", "run", "--no-graphics", name], env=ENV)
        ip = command("tart", "ip", "--wait", "120", name, timeout=130, capture_output=True, text=True)
        yield str(ipaddress.IPv4Address(ip.stdout.strip()))
    finally:
        try:
            command("tart", "stop", name)
        finally:
            try:
                if process:
                    process.wait(timeout=30)
            finally:
                command("tart", "delete", name)


def wait_gui(ssh):
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        try:
            command(*ssh, "pgrep -x -u admin Dock >/dev/null && sudo -n launchctl print gui/501 >/dev/null",
                    capture_output=True, timeout=10)
            break
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            time.sleep(2)
    else:
        raise BenchError("Guest SSH or gui/501 Dock did not become ready")
    command(*ssh, f"{GUI} {PYTHON} --version")


def launch_command(opts, remote, revision):
    args = [PYTHON, "eval/desktop_bench.py", "--text", "--vm-revision", revision,
            "--binary", "./hrns", "--ladder", "Ladder.app", "--caffeinate"]
    args += ["--offline"] if opts.offline else ["--live", "--config", "guest.json"]
    args += ["--drive"] if opts.drive else ["--canary", "Canary.app"]
    if opts.seed is not None:
        args += ["--seed", str(opts.seed)]
    return GUI + " " + shlex.join(["open", "-W", "-n", f"{remote}/BenchRunner.app", "--args", *args])


def check_results(evidence):
    # open -W waits for the app but does not return the Python exit status.
    for name in ("runner.stdout", "runner.stderr", "runner.exit"):
        if not (evidence / name).is_file():
            raise BenchError(f"BenchRunner missing {name}")
    raw = (evidence / "runner.exit").read_bytes()
    if not (2 <= len(raw) <= 4 and raw.endswith(b"\n") and raw[:-1].isdigit() and int(raw) <= 255):
        raise BenchError("BenchRunner invalid exit status")
    code = int(raw)
    if code:
        raise BenchError(f"VM benchmark exit {code}. See the retained results.", code)
    rows = [json.loads(p.read_text()) for p in evidence.glob("run-*.json")]
    if len(rows) != len(bench.SCENARIOS) * len(bench.LOCALES) or any(
            r.get("status") != "pass" or r.get("input") != "text" or r.get("host") != "vm" for r in rows):
        raise BenchError("Incomplete, skipped or failed VM trials. See the retained results.")


def run_guest(opts, stage_dir, evidence, vm, ip, forward):
    remote = f"/Users/admin/bench/{vm}"
    target = "admin@" + ip
    options = ["-F", "/dev/null", "-i", str(Path.home() / ".tart/hrns_vm_ed25519"),
               "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes", "-o", "ConnectTimeout=5",
               "-o", "StrictHostKeyChecking=accept-new", "-o", f"UserKnownHostsFile={evidence / 'known_hosts'}"]
    ssh = ["ssh", *options, target]
    wait_gui(ssh)
    command(*ssh, f"umask 077 && mkdir -p /Users/admin/bench && mkdir {remote}")
    command("scp", *options, "-r", *sorted(stage_dir.iterdir()), f"{target}:{remote}/", timeout=300)
    command(*ssh, f"cd {remote} && /bin/zsh ./grant.sh")
    revision = command("git", "rev-parse", "HEAD", capture_output=True, text=True).stdout.strip()
    try:
        command("ssh", *options, *forward, target, launch_command(opts, remote, revision),
                timeout=3600, stdout=subprocess.DEVNULL)
    finally:
        # Keep partial reports even when the guest command failed or timed out.
        try:
            command("scp", *options, f"{target}:{remote}/runner.*", f"{target}:{remote}/results/*",
                    evidence, timeout=300)
        except subprocess.CalledProcessError:
            # Python may have failed before creating results/*. Prefer its
            # recorded failure, but never accept a failed transfer as a pass.
            check_results(evidence)
            raise
        if (evidence / "README.md").exists():
            print((evidence / "README.md").read_text())
    check_results(evidence)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--offline", action="store_true")
    mode.add_argument("--live", action="store_true")
    parser.add_argument("--config", type=Path, help="host-only JSON config for direct HTTPS chat")
    parser.add_argument("--binary", type=Path)
    parser.add_argument("--ladder", type=Path)
    parser.add_argument("--canary", type=Path)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--drive", action="store_true")
    opts = parser.parse_args()
    if opts.live != bool(opts.config):
        parser.error("supply --config only and always with --live")
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    vm = "hrns-trial-" + stamp
    evidence = ROOT / "eval/evidence" / ("desktop-bench-v3-vm-" + stamp)
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        stage(directory, opts)
        proxy = live_proxy(json.loads(opts.config.read_text())) if opts.live else nullcontext((None, []))
        with proxy as (guest, forward):
            if guest:
                (directory / "guest.json").write_text(json.dumps(guest))
            evidence.mkdir(parents=True, mode=0o700, exist_ok=False)
            print(evidence, flush=True)
            with trial_vm(vm) as ip:
                run_guest(opts, directory, evidence, vm, ip, forward)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        main()
    except BenchError as exc:
        print(exc, file=sys.stderr)
        sys.exit(exc.exit_code)
    except Exception as exc:
        sys.exit(f"VM bench failed ({type(exc).__name__})")
