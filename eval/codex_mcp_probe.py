"""Native Codex shared-tool connectivity only; not a budgeted quality trial."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time

from baseline_probe import assess, capture, events, setup


def read_completed(parsed):
    for event in parsed:
        item = event.get("item", {})
        if (event.get("type") == "item.completed" and isinstance(item, dict)
                and item.get("type") == "mcp_tool_call" and item.get("server") == "hrns_eval"
                and item.get("tool") == "read" and item.get("status") == "completed"
                and item.get("error") is None and isinstance(item.get("result"), dict)):
            return True
    return False


def command_for(codex, binary, root, directory, model):
    command = setup("codex", codex, model, root)
    command[-1] = ('Call the MCP function mcp__hrns_eval__read with arguments {"path":"marker.txt"}. '
                   "Reply with exactly its contents, without line numbers or other text.")
    settings = {
        "command": str(binary),
        "args": ["mcp", "--root", str(root), "--read-only",
                 "--audit-log", str(directory / "mcp-audit.jsonl")],
        "required": True, "enabled_tools": ["read"], "startup_timeout_sec": 15,
        "tool_timeout_sec": 30, "default_tools_approval_mode": "approve",
    }
    # JSON basic strings/arrays/booleans are valid TOML values; avoid shell parsing.
    for key, value in settings.items():
        command[-1:-1] = ["-c", f"mcp_servers.hrns_eval.{key}=" + json.dumps(value)]
    return command


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", type=Path, required=True)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--model", required=True)
    args = parser.parse_args()
    codex, binary = args.codex.resolve(strict=True), args.binary.resolve(strict=True)
    directory = Path(tempfile.mkdtemp(prefix="hrns-codex-mcp-", dir="/tmp")).resolve()
    root = directory / "workspace"
    root.mkdir(mode=0o700)
    marker = "MCP_" + secrets.token_hex(16)
    (root / "marker.txt").write_text(marker)
    command = command_for(codex, binary, root, directory, args.model)
    environment = {key: os.environ[key] for key in ("PATH", "HOME", "LANG", "LC_ALL", "CODEX_HOME") if key in os.environ}
    report = {"kind": "codex_confined_mcp_connectivity_only", "model": args.model,
              "passed": False, "external_inference_budget_enforced": False,
              "coding_comparability": "not_established", "requested_reasoning_effort": "low"}
    for name, path in [("codex", codex), ("tool_runner", binary)]:
        with path.open("rb") as stream:
            report[name + "_sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
    started = time.monotonic()
    stdout, stderr = b"", b""
    try:
        result = capture(command, root, environment, 60)
        stdout, stderr = result.stdout, result.stderr
        report["exit_code"] = result.returncode
        parsed = events(stdout)
        report.update(assess("codex", parsed, marker=marker))
        audit = directory / "mcp-audit.jsonl"
        report["mcp_protocol_observations"] = events(audit.read_bytes()) if audit.exists() else []
        report["mcp_process_started"] = audit.exists()
        report["shared_read_completed"] = read_completed(parsed)
        called = any(item.get("method") == "tools/call" for item in report["mcp_protocol_observations"])
        report["passed"] = (result.returncode == 0 and report["marker_matched"]
                            and report["completion_event_observed"] and called and report["shared_read_completed"]
                            and report["tool_events_observed"] >= 1)
    except subprocess.TimeoutExpired:
        report["timed_out"] = True
    report["wall_seconds"] = time.monotonic() - started
    for name, data in [("stdout.jsonl", stdout), ("stderr.txt", stderr),
                       ("report.json", json.dumps(report, indent=2).encode())]:
        descriptor = os.open(directory / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
    print(json.dumps(report))
    print("Protected run directory: " + str(directory))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
