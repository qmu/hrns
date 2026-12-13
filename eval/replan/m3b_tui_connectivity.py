#!/usr/bin/env python3
"""Drive the registered M3b TUI connectivity script with the existing PTY driver."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "eval"))
from test_native_terminal import Terminal
import minibench


def events(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines()]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    minibench.require_pushed_plan(args.plan)
    plan = json.loads(args.plan.read_text())
    if plan["stage"] != "M3b" or plan["scene"] != 1 or len(plan["prompts"]) != 5:
        raise SystemExit("unexpected connectivity plan")
    base = Path(tempfile.mkdtemp(prefix="hrns-m3b-tui-connectivity-", dir="/tmp"))
    workspace = base / "workspace"
    workspace.mkdir()
    (workspace / "README.md").write_text("# Registered core connectivity\n")
    config = base / "config.json"
    config.write_text(json.dumps({"max_requests": plan["max_requests_total"],
                                  "max_total_tokens": plan["max_tokens_total"]}))
    session = "m3b-connectivity"
    log = workspace / ".hrns" / f"{session}.jsonl"
    binary = Path(plan["binary"]).expanduser()
    selected = Path.home() / ".local/share/hrns-control/auth/selected-connection.json"
    original_selection = selected.read_bytes()
    terminal = Terminal(workspace, None, binary=binary, home=Path.home(),
                        path=os.environ.get("PATH", ""), access=plan["access"],
                        extra_args=("--profile", plan["profile"], "--effort", plan["effort"],
                                    "--config", str(config), "--session", session))
    rows = []
    try:
        terminal.wait("core", seconds=15)
        terminal.send("/accounts\r")
        terminal.wait("Anthropic API", seconds=10)
        terminal.send("\x1b[B\r")
        terminal.settle(1)
        if "この接続に使うモデル名を" in terminal.data.decode(errors="replace"):
            terminal.send(plan["model"] + "\r")
        else:
            terminal.send("/model " + plan["model"] + "\r")
        deadline = time.monotonic() + 10
        while json.loads(selected.read_text()).get("id") != plan["connection"] and time.monotonic() < deadline:
            terminal.settle(0.1)
        if json.loads(selected.read_text()).get("id") != plan["connection"]:
            raise RuntimeError("selected account differs from registered connection")
        terminal.settle(0.3)
        for prompt in plan["prompts"]:
            before = sum(row.get("type") == "done" for row in events(log))
            mark = len(terminal.data)
            terminal.send(prompt + "\r")
            terminal.wait("終了 0", start=mark, seconds=plan["max_seconds_per_prompt"])
            recorded = events(log)
            done = [row for row in recorded if row.get("type") == "done"]
            if len(done) != before + 1:
                raise RuntimeError("expected exactly one completed turn")
            rows.append({"prompt": prompt, "status": done[-1].get("status"),
                         "answer": done[-1].get("text", "")[:500]})
        terminal.send("/exit\r")
        exit_code = terminal.finish()
    finally:
        terminal.close()
        if json.loads(selected.read_text()).get("id") == plan["connection"]:
            selected.write_bytes(original_selection)
    recorded = events(log)
    requests = sum(row.get("type") == "assistant" for row in recorded)
    results = {row.get("name") for row in recorded if row.get("type") == "tool_end"}
    result = {"stage": "M3b", "scene": 1, "workspace": str(workspace),
              "real_home": True, "exit_code": exit_code, "rows": rows,
              "assistant_responses_from_event_log": requests,
              "hello_exists": (workspace / "hello.txt").exists(),
              "tool_names": sorted(name for name in results if isinstance(name, str)),
              "log_event_types": sorted({row.get("type") for row in recorded if row.get("type")})}
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    if exit_code != 0 or len(rows) != 5 or not result["hello_exists"] or requests > plan["max_requests_total"] \
            or any(row["status"] != "answered" for row in rows) \
            or "4" not in rows[0]["answer"] \
            or "Registered core connectivity" not in rows[1]["answer"] \
            or "ok" not in rows[3]["answer"]:
        raise SystemExit(1)
    print("M3b TUI connectivity: 5 turns recorded")


if __name__ == "__main__":
    main()
