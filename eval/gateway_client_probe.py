"""Bounded native OpenCode/MCP read over the OAuth gateway; no quality comparison."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
import time

from gateway_probe import configure, enable_mcp, environment_for
from baseline_probe import assess, capture, events, export_opencode
from opencode_server import private_server
from private_records import PrivateRecords as Store
from native_client_config import NativeGatewayRecords

OPENCODE_PROFILE='opencode-mcp-v2'


def budget_verified(report):
    budget, receipts = report.get("budget"), report.get("route_receipts")
    if not isinstance(budget, dict) or not isinstance(receipts, list):
        return False
    count = budget.get("requests")
    if type(count) is not int or not 2 <= count <= 3 or budget.get("estimated") is not False or len(receipts) != count:
        return False
    return all(isinstance(item, dict) and item.get("endpoint") == "https://api.openai.com/v1/responses"
               and item.get("model") == report["model"] and item.get("effort") == "low"
               and item.get("request_profile") == OPENCODE_PROFILE and item.get("request_number") == index
               for index, item in enumerate(receipts, 1))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--opencode", type=Path, required=True)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--auth-dir", type=Path, default=Path.home() / ".local/share/hrns-control/auth")
    args = parser.parse_args()
    directory = Path(tempfile.mkdtemp(prefix="hrns-gw-native-", dir="/tmp")).resolve()
    workspace, client = directory / "workspace", directory / "client"
    workspace.mkdir(mode=0o700)
    client.mkdir(mode=0o700)
    run = Store(directory)
    upstream = NativeGatewayRecords(directory / "gateway")
    marker = "MCP_" + secrets.token_hex(16)
    (workspace / "marker.txt").write_text(marker)
    binary, opencode = args.binary.resolve(strict=True), args.opencode.resolve(strict=True)
    gateway_command = [str(binary),'control','gateway',
                       "--auth-dir", str(args.auth_dir.expanduser().resolve()), "--run-dir", str(upstream.directory),
                       "--model", args.model, "--effort", "low", "--max-requests", "3", "--max-tokens", "8000",
                       "--timeout", "60", "--request-profile", OPENCODE_PROFILE]
    environment = {key: os.environ[key] for key in ("PATH", "LANG", "LC_ALL") if key in os.environ}
    report = {"kind": "native_opencode_gateway_mcp_connectivity_only", "model": args.model,
              "request_budget": 3, "token_threshold": 8000, "passed": False, "native_server_cleanup_confirmed": False,
              "coding_comparability": "not_established", "operating_system_isolation": False,
              "independent_egress_audit": False, "provider_credentials_injected_into_client": False}
    report['inference_controller']='native'
    for name, path in [("opencode", opencode), ("tool_runner", binary)]:
        with path.open("rb") as stream:
            report[name + "_sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
    started = time.monotonic()
    with (directory / "gateway.log").open("xb") as log:
        os.chmod(directory / "gateway.log", 0o600)
        process = subprocess.Popen(gateway_command, env=environment, stdin=subprocess.DEVNULL, stdout=log, stderr=log)
        try:
            while not (upstream.directory / "http-access.json").exists():
                if process.poll() is not None or time.monotonic() - started > 10:
                    raise RuntimeError("gateway did not start")
                time.sleep(.05)
            access = upstream.load("http-access.json")
            if access.get('delivery')!='buffered_client_events' or access.get('request_profile')!=OPENCODE_PROFILE:
                raise ValueError('native gateway profile/delivery receipt required')
            environment = environment_for(client, access["token"])
            temporary=client/'tmp';temporary.mkdir(mode=0o700)
            environment['TMPDIR']=str(temporary)
            command = enable_mcp("opencode", opencode, binary, args.model, workspace, directory)
            command = configure("opencode", opencode, args.model, workspace, environment, access["base_url"], command)
            command[-1] = "Use hrns_eval_read to read marker.txt. Reply with exactly its contents, without line numbers or other text."
            with private_server(opencode, workspace, environment, directory) as (server, environment):
                index = command.index("--standalone")
                command[index:index + 1] = ["--server", server]
                result = capture(command, workspace, environment, 45)
                parsed = events(result.stdout)
                report["exit_code"] = result.returncode
                report.update(assess("opencode", parsed, marker=marker))
                report.update(export_opencode(opencode, workspace, environment, parsed, directory, server))
                for name, data in [("stdout.jsonl", result.stdout), ("stderr.txt", result.stderr)]:
                    descriptor = os.open(directory / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                    with os.fdopen(descriptor, "wb") as stream:
                        stream.write(data)
                report["passed"] = bool(result.returncode == 0 and report["marker_matched"]
                    and report.get("completion_record_verified") and report["tool_events_observed"] >= 1)
            report["native_server_cleanup_confirmed"] = True
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, subprocess.SubprocessError) as error:
            report["passed"] = False
            report["error_type"] = type(error).__name__
        finally:
            if process.poll() is None:
                process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
    report["budget"] = upstream.load("budget.json")
    report["gateway_capability_removed"] = not (upstream.directory / "http-access.json").exists()
    report["mcp_protocol_observations"] = events((directory / "mcp-audit.jsonl").read_bytes()) if (directory / "mcp-audit.jsonl").exists() else []
    report["route_receipts"] = [upstream.inference.load(path.name) for path in sorted(upstream.inference.directory.glob("request-*.json"))]
    try:
        with binary.open('rb') as stream:report['controller_unchanged']=hashlib.file_digest(stream,'sha256').hexdigest()==report['tool_runner_sha256']
    except OSError:report['controller_unchanged']=False
    report["wall_seconds"] = time.monotonic() - started
    report["external_request_accounting_verified"] = budget_verified(report)
    report["passed"] = (report["passed"] and report["native_server_cleanup_confirmed"] and report["gateway_capability_removed"]
                        and report['controller_unchanged']
                        and report["external_request_accounting_verified"] and "error_type" not in report)
    run.save("report.json", report)
    print(json.dumps(report))
    print("Protected run directory: " + str(directory))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
