#!/usr/bin/env python3
"""Run desktop bench once with text in a disposable Tart clone."""
import argparse
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from datetime import datetime
import fcntl
import http.client
import http.server
import ipaddress
import json
import os
from pathlib import Path
import plistlib
import re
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
DECIDERS = {"clef-2": "cloudflare", "jev": "openrouter"}
MAX_REQUEST = 8 * 1024 * 1024
MAX_RESPONSE = 2 * 1024 * 1024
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


def unique_fields(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError("duplicate JSON field")
    return obj


def decision_credentials(decider):
    # hrns control status only reports presence. Pin the login directory and
    # read the selected file under the controller's lock, never via a subprocess.
    auth = Path.home() / ".local/share/hrns-control/auth"
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    invalid = "Check the private host credential store and decision login"
    directory = os.open(auth, flags | os.O_DIRECTORY)
    try:
        info = os.fstat(directory)
        if info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise BenchError(invalid)

        @contextmanager
        def private_file(name):
            with os.fdopen(os.open(name, flags, dir_fd=directory), "rb") as file:
                info = os.fstat(file.fileno())
                if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                        or info.st_uid != os.geteuid() or info.st_mode & 0o077):
                    raise BenchError(invalid)
                yield file

        with private_file("lock") as lock:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
            with private_file(DECIDERS[decider] + ".json") as file:
                data = file.read(1024 * 1024 + 1)
    finally:
        os.close(directory)
    if len(data) > 1024 * 1024:
        raise BenchError(invalid)
    record = json.loads(data.decode("utf-8"), object_pairs_hook=unique_fields)
    if not isinstance(record, dict):
        raise BenchError(invalid)
    key = record.get("api_key" if decider == "jev" else "api_token")
    if not isinstance(key, str) or not re.fullmatch(r"[!-~]{1,512}", key):
        raise BenchError(invalid)
    if decider == "jev":
        return key, None
    account = record.get("account_id")
    if not isinstance(account, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", account):
        raise BenchError(invalid)
    return key, account


def contains_secret(value, protected):
    if isinstance(value, dict):
        return any(contains_secret(k, protected) or contains_secret(v, protected) for k, v in value.items())
    if isinstance(value, list):
        return any(contains_secret(item, protected) for item in value)
    return isinstance(value, str) and any(secret in value for secret in protected)


def live_config(source, key):
    unsupported = "VM live requires an HTTPS chat actor and a matching chat, clef-2 or jev decider grant"
    if not isinstance(source, dict) or source.get("desktop_decider", "chat") not in ("chat", *DECIDERS):
        raise BenchError(unsupported)
    decider = source.get("desktop_decider", "chat")
    base = source.get("base_url")
    if not isinstance(base, str) or not base.startswith("https://") or any(
            c in base for c in "@?#\\") or any(ord(c) <= 32 for c in base):
        raise BenchError(unsupported)
    upstream = urlsplit(base)
    if not upstream.hostname or not isinstance(source.get("model"), str) or not source["model"] or upstream.port == 0:
        raise BenchError(unsupported)
    allowed = {"base_url", "model", "desktop_decider", "desktop_decider_model", "desktop_decider_effort",
               "desktop_pointer_speed", "desktop_feedback_ms", "desktop_call_timeout_ms",
               "desktop_allow_drive", "desktop_unattended", "max_requests", "max_turns", "max_total_tokens",
               "max_output_tokens", "max_tokens_parameter", "max_retries", "retry_delay_ms", "http_timeout_secs",
               "context_bytes", "tool_output_bytes", "computer_timeout_secs", "computer_max_steps",
               "model_options", "elastic"}
    if source.keys() - allowed:
        raise BenchError("Unsupported VM config fields. Use a dedicated VM config.")
    guest = {k: v for k, v in source.items() if k != "base_url"}
    for field, names in (("elastic", {"models", "efforts", "max_output_tokens", "decision"}),
                         ("model_options", {"reasoning_effort", "temperature", "top_p", "verbosity"})):
        obj = guest.get(field, {})
        if not isinstance(obj, dict) or obj.keys() - names:
            raise BenchError(unsupported)
        for name, v in obj.items():
            if name == "decision":
                if (decider == "chat" or not isinstance(v, dict) or v.keys() != {"models", "max_calls"}
                        or v["models"] != {decider: DECIDERS[decider]}
                        or type(v["max_calls"]) is not int or not 1 <= v["max_calls"] <= 256):
                    raise BenchError(unsupported)
            elif name in ("models", "efforts"):
                if not isinstance(v, list) or not all(isinstance(i, str) for i in v):
                    raise BenchError("Invalid elastic grant")
            elif isinstance(v, (list, dict)):
                raise BenchError("Invalid model option")
    if any(isinstance(v, (dict, list)) for k, v in guest.items() if k not in ("elastic", "model_options")):
        raise BenchError("Invalid VM config")
    if decider != "chat" and "decision" not in guest.get("elastic", {}):
        raise BenchError(unsupported)
    if contains_secret(source, (key,)):
        raise BenchError("Host credential in config")
    return upstream, guest


@dataclass(repr=False, frozen=True)
class Route:
    host: str
    port: int
    path: str
    key: str
    models: frozenset
    affinity: str = ""

    def headers(self):
        # Never forward guest headers, including Authorization, Host and cookies.
        headers = {"Authorization": "Bearer " + self.key, "Content-Type": "application/json",
                   "Accept-Encoding": "identity"}
        if self.affinity:
            headers["x-session-affinity"] = self.affinity
        return headers


def proxy_routes(source, key, token):
    upstream, guest = live_config(source, key)
    decider = guest.get("desktop_decider", "chat")
    models = {guest["model"]}
    if decider == "chat" and "desktop_decider_model" in guest:
        models.add(guest["desktop_decider_model"])
    prefix = "/" + token
    chat_path = upstream.path.rstrip("/") + "/chat/completions"
    protected = [key]
    # A Cloudflare Workers AI chat base names the account as "dummy" in the
    # config; only the host-side route carries the real account.
    if upstream.hostname == "api.cloudflare.com" and "/accounts/" in chat_path:
        if "/accounts/dummy/" not in chat_path:
            raise BenchError("Host credential in config")
        _, account = decision_credentials("clef-2")
        chat_path = chat_path.replace("/accounts/dummy/", f"/accounts/{account}/")
        protected.append(account)
    routes = {prefix + "/chat/completions": Route(
        upstream.hostname, upstream.port, chat_path, key, frozenset(models))}
    if decider != "chat":
        decision_key, account = decision_credentials(decider)
        protected.append(decision_key)
        if decider == "jev":
            path = "/api/v1/decisions"
            routes[prefix + path] = Route("openrouter.ai", 443, path, decision_key, frozenset({"typesafe/jev-1.14"}))
        else:
            protected.append(account)
            path = "/client/v4/accounts/dummy/ai/run/%40cf/cloudflare/clef-2"
            routes[prefix + path] = Route("api.cloudflare.com", 443, path.replace("/dummy/", f"/{account}/"),
                                          decision_key, frozenset({decider}), secrets.token_hex(16))
        if contains_secret(source, protected):
            raise BenchError("Host credential in config")
    return guest, routes, protected


def checked_payload(data, protected):
    if any(secret.encode() in data for secret in protected):
        return None
    try:
        # Check escaped strings and object keys too, before releasing a JSON body/event.
        value = json.loads(data.decode("utf-8"), object_pairs_hook=unique_fields)
        return None if contains_secret(value, protected) else value
    except (ValueError, RecursionError):
        return None


class Proxy(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        server = self.server
        self.connection.settimeout(95)
        route = server.routes.get(self.path)
        if (route is None or "Transfer-Encoding" in self.headers
                or len(self.headers.get_all("Content-Length", [])) != 1):
            return self.send_error(403)
        if not re.fullmatch(r"[0-9]{1,10}", self.headers["Content-Length"]):
            return self.send_error(400)
        length = int(self.headers["Content-Length"])
        if not 0 < length <= MAX_REQUEST:
            return self.send_error(413)
        body = self.rfile.read(length)
        try:
            payload = json.loads(body.decode("utf-8"), object_pairs_hook=unique_fields)
        except (ValueError, RecursionError):
            return self.send_error(400)
        if (len(body) != length or not isinstance(payload, dict) or not isinstance(payload.get("model"), str)
                or payload["model"] not in route.models):
            return self.send_error(403)
        conn = http.client.HTTPSConnection(route.host, route.port, timeout=90)
        try:
            conn.request("POST", route.path, body, route.headers())
            response = conn.getresponse()
            # No redirects, upstream headers, provider error details or request logs.
            if not 200 <= response.status < 300:
                return self.send_error(response.status if 400 <= response.status < 600 else 502)
            kind = response.headers.get_content_type()
            if kind not in ("application/json", "text/event-stream") or response.getheader("Content-Encoding", "identity") != "identity":
                return self.send_error(502)
            if kind == "application/json":
                data = response.read(MAX_RESPONSE + 1)
                if len(data) > MAX_RESPONSE or checked_payload(data, server.protected) is None:
                    return self.send_error(502)
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Connection", "close")
            self.end_headers()
            if kind == "application/json":
                self.wfile.write(data)
                return
            # Chat Completions uses one JSON payload per data line.
            remaining = MAX_RESPONSE
            tail = ""
            keep = max(map(len, server.protected))
            while remaining:
                line = response.readline(remaining + 1)
                if not line or len(line) > remaining or any(s.encode() in line for s in server.protected):
                    return
                if line.startswith(b"data:"):
                    event = line[5:].strip()
                    if event and event != b"[DONE]":
                        chunk = checked_payload(event, server.protected)
                        if chunk is None:
                            return
                        # The desktop planner concatenates streamed content. A
                        # reflected key may straddle two or more deltas.
                        for choice in chunk.get("choices", []) if isinstance(chunk, dict) else []:
                            piece = choice.get("delta", {}).get("content")
                            if isinstance(piece, str):
                                tail += piece
                                if contains_secret(tail, server.protected):
                                    return
                                tail = tail[-keep:]
                if not line.endswith(b"\n"):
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
    # hrns forbids Authorization on plain HTTP, even loopback. Put a random
    # per-run dummy token in the base path and leave guest key variables unset.
    token = secrets.token_hex(24)
    config, routes, protected = proxy_routes(source, host_key(), token)
    with LocalProxy((LOOPBACK, 0), Proxy) as server:
        server.routes, server.protected = routes, protected
        port = server.server_port
        config["base_url"] = f"http://{LOOPBACK}:{port}/{token}"
        if len(routes) > 1:
            config["decision_base_url"] = config["base_url"]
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
    native = getattr(opts, "level", None) in bench.LEVELS
    if native and opts.level == "L7":
        # Swift requires main.swift for top-level code in a multi-file build.
        # Only this level links the guest calibration click.
        with tempfile.TemporaryDirectory() as tmp:
            main = Path(tmp) / "main.swift"
            shutil.copy(ROOT / "eval/vm_guest/L3Probe.swift", main)
            command("swiftc", "-D", "L7_CALIBRATION", main, ROOT / "eval/vm_guest/L7Calibration.swift",
                    "-o", directory / "L3Probe", timeout=180)
    elif native:
        command("swiftc", ROOT / "eval/vm_guest/L3Probe.swift", "-o", directory / "L3Probe", timeout=180)
    if native and opts.level == "L4":
        bench.build_app(directory, "DynamicFixture", env=ENV)
    if native and opts.level == "L5":
        bench.build_app(directory, "ConsoleFixture", env=ENV)
    if native and opts.level == "L6":
        bench.build_app(directory, "SteeringFixture", env=ENV)
    if native and opts.level == "L7":
        bench.build_app(directory, "ParityFixture", env=ENV)
    for name, path in (("Ladder", opts.ladder), ("Canary", opts.canary)):
        if (name == "Canary" and opts.drive) or (name == "Ladder" and native):
            continue
        if path and path.suffix == ".app":
            path = path / "Contents/MacOS" / name
        bench.build_app(directory, name, path, env=ENV)
    driver = directory / "eval"
    (driver / "native_tui").mkdir(parents=True)
    (driver / "vm_guest").mkdir()
    for file in ("vm_guest/l3.py", "vm_guest/l4.py", "vm_guest/l5.py", "vm_guest/l6.py",
                 "vm_guest/l7.py", "vm_guest/short_answer.py", "vm_guest/l7_canvas.js", "desktop_bench.py",
                 "native_tui/__init__.py", "native_tui/driver.py"):
        shutil.copy(ROOT / "eval" / file, driver / file)
    for name in ("grant.sh", "capture_approval.py"):
        shutil.copy(ROOT / "eval/vm_guest" / name, directory / name)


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
            "--binary", "./hrns"]
    args += ["--level", opts.level] if getattr(opts, "level", None) in bench.LEVELS else ["--ladder", "Ladder.app"]
    args.append("--caffeinate")
    args += ["--offline"] if opts.offline else ["--live", "--config", "guest.json"]
    args += ["--drive"] if opts.drive else ["--canary", "Canary.app"]
    if opts.seed is not None:
        args += ["--seed", str(opts.seed)]
    return GUI + " " + shlex.join(["open", "-W", "-n", f"{remote}/BenchRunner.app", "--args", *args])


def check_results(evidence, level=None):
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
    scenarios = bench.LEVELS[level].SCENARIOS if level in bench.LEVELS else bench.SCENARIOS
    if level in bench.LEVELS and (
            {(r.get("scenario"), r.get("locale")) for r in rows} !=
            {(task, locale) for task in scenarios for locale, _ in bench.LOCALES}
            or any(r.get("mode") != (bench.LEVELS[level].mode(r.get("scenario")) if level in ("L6", "L7") else "background")
                   or r.get("success") is not True for r in rows)):
        raise BenchError(f"Incomplete or invalid {level} VM trials. See the retained results.")
    if len(rows) != len(scenarios) * len(bench.LOCALES) or any(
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
    level = getattr(opts, "level", None)
    command(*ssh, f"cd {remote} && /bin/zsh ./grant.sh" + (" L5" if level == "L5" else ""))
    if level not in bench.LEVELS:
        # A person's app is frontmost on a real Mac. In a freshly booted guest nothing is,
        # and the first launch of the fixture is activated by macOS (measured: the first two
        # trials began with the fixture in front, before hrns acted). Before any trial, launch
        # the fixture once and quit it, then put a stand-in app in front and wait until it is.
        warm = f"{remote}/warmup"
        command(*ssh, f"mkdir -p {warm} && {GUI} {remote}/Ladder.app/Contents/MacOS/Ladder --bench {warm} L1-1 en-US 1 "
                      f">/dev/null 2>&1 & sleep 4; pkill -f '{remote}/Ladder.app' ; sleep 1; rm -rf {warm}")
        command(*ssh, f"{GUI} open -a Calculator; for i in $(seq 1 30); do "
                      "lsappinfo info -only bundleid $(lsappinfo front) | grep -q com.apple.calculator && exit 0; "
                      f"{GUI} open -a Calculator; sleep 1; done; exit 1")
    revision = command("git", "rev-parse", "HEAD", capture_output=True, text=True).stdout.strip()
    try:
        command("ssh", *options, *forward, target, launch_command(opts, remote, revision),
                timeout=3600, stdout=subprocess.DEVNULL)
    finally:
        # Diagnostics only: which system alerts or app activations happened in the guest.
        try:
            with open(evidence / "guest-activations.log", "w") as log:
                command(*ssh, "log show --last 30m --style compact --predicate "
                        "'process == \"UserNotificationCenter\" OR (subsystem == \"com.apple.launchservices\" "
                        "AND eventMessage CONTAINS[c] \"frontmost\")' | tail -400",
                        timeout=120, stdout=log)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            pass
        # Keep partial reports even when the guest command failed or timed out.
        try:
            command("scp", *options, f"{target}:{remote}/runner.*", f"{target}:{remote}/results/*",
                    evidence, timeout=300)
        except subprocess.CalledProcessError:
            # Python may have failed before creating results/*. Prefer its
            # recorded failure, but never accept a failed transfer as a pass.
            check_results(evidence, level)
            raise
        if (evidence / "README.md").exists():
            print((evidence / "README.md").read_text())
    check_results(evidence, level)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--offline", action="store_true")
    mode.add_argument("--live", action="store_true")
    parser.add_argument("--config", type=Path, help="host-only HTTPS chat actor and chat/clef-2/jev decider JSON")
    parser.add_argument("--binary", type=Path)
    parser.add_argument("--ladder", type=Path)
    parser.add_argument("--canary", type=Path)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--drive", action="store_true")
    parser.add_argument("--level", choices=bench.LEVELS, help="guest task level (default: L1 + L2)")
    opts = parser.parse_args()
    if opts.level == "L6" and not opts.offline:
        parser.error("L6 uses a guest-only offline TUI responder")
    if opts.level == "L7" and opts.drive:
        parser.error("L7 binds drive only to its two guest canvas trials")
    if opts.level and opts.drive:
        parser.error("L6 does not allow drive" if opts.level == "L6" else f"{opts.level} is background only")
    if opts.live != bool(opts.config):
        parser.error("supply --config only and always with --live")
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    vm = "hrns-trial-" + stamp
    evidence = ROOT / "eval/evidence" / (f"desktop-bench-v{bench.BENCH_VERSION}-vm-" + stamp)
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
