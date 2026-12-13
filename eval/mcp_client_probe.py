"""Small native OpenCode/MCP integration check; not externally budgeted quality evaluation."""
import argparse
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import time

from baseline_probe import assess, capture, events, export_opencode, setup
from opencode_server import private_server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--opencode", type=Path, required=True)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--model", required=True)
    args = parser.parse_args()
    opencode, binary = args.opencode.resolve(strict=True), args.binary.resolve(strict=True)
    # macOS /tmp is a symlink. Give the CLI, session and MCP subprocess one identity.
    directory = Path(tempfile.mkdtemp(prefix="hrns-mcp-probe-", dir="/tmp")).resolve()
    root = directory / "workspace"
    root.mkdir(mode=0o700)
    marker = "MCP_" + secrets.token_hex(16)
    (root / "marker.txt").write_text(marker)
    command = setup("opencode", opencode, args.model, root)
    config = json.loads((root / "opencode.json").read_text())
    config["agents"]["hrns_probe"]["steps"] = 3
    config["agents"]["hrns_probe"]["permissions"].append({
        "action": "hrns_eval_read", "resource": "*", "effect": "allow"})
    config["mcp"] = {"servers": {"hrns_eval": {"type": "local", "codemode": False,
        "command": [str(binary), "mcp", "--root", str(root), "--read-only",
                    "--audit-log", str(directory / "mcp-audit.jsonl")]}}}
    (root / "opencode.json").write_text(json.dumps(config))
    command[-1] = "Use the hrns_eval_read MCP tool to read marker.txt. Reply with exactly its contents, without line numbers or other text."
    environment = {key: os.environ[key] for key in ("PATH", "HOME", "LANG", "LC_ALL") if key in os.environ}
    base = Path.home() / ".local/share/hrns-eval/opencode"
    for key, folder in [("CONFIG", "config"), ("DATA", "data"), ("STATE", "state"), ("CACHE", "cache")]:
        environment[f"XDG_{key}_HOME"] = str(base / folder)
    started = time.monotonic()
    report = {"kind": "opencode_confined_mcp_connectivity_only", "model": args.model,
              "passed": False, "external_inference_budget_enforced": False,
              "coding_comparability": "not_established"}
    with private_server(opencode, root, environment, directory) as (server, environment):
        index = command.index("--standalone")
        command[index:index + 1] = ["--server", server]
        result = capture(command, root, environment, 60)
        parsed = events(result.stdout)
        report["exit_code"] = result.returncode
        report.update(assess("opencode", parsed, marker=marker))
        report.update(export_opencode(opencode, root, environment, parsed, directory, server=server))
        report["startup_policy"] = "authenticated_private_server_connected_then_one_second_settlement"
    report["passed"] = (result.returncode == 0 and report["marker_matched"] and
                        report.get("completion_record_verified") and report["tool_events_observed"] >= 1)
    report["wall_seconds"] = time.monotonic() - started
    audit = directory / "mcp-audit.jsonl"
    report["mcp_process_started"] = audit.exists()
    report["mcp_protocol_observations"] = events(audit.read_bytes()) if audit.exists() else []
    for name, data in [("stdout.jsonl", result.stdout), ("stderr.txt", result.stderr),
                       ("report.json", json.dumps(report, indent=2).encode())]:
        descriptor = os.open(directory / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
    print(json.dumps(report))
    print("Protected run directory: " + str(directory))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
