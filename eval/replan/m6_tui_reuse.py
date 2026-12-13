#!/usr/bin/env python3
"""Count the live broker directory through five turns using the existing PTY driver."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "eval"))
from test_native_terminal import Terminal
import minibench
from m3b_tui_flow import select_connection


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def child_pid(parent):
    result = subprocess.run(["ps", "-Ao", "pid=,ppid=,command="], capture_output=True, text=True, check=True)
    found = []
    for line in result.stdout.splitlines():
        fields = line.split(maxsplit=2)
        if len(fields) == 3 and fields[0].isdigit() and fields[1] == str(parent) \
                and "/hrns " in fields[2] and "--root" in fields[2]:
            found.append(int(fields[0]))
    if len(found) != 1:
        raise RuntimeError("TUI worker process identity unavailable")
    return found[0]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    minibench.require_pushed_plan(args.plan)
    plan = json.loads(args.plan.read_text())
    if plan["stage"] != "M6" or plan["scene"] != 1 or len(plan["prompts"]) != 5 or plan["retry"]:
        raise SystemExit("unexpected M6 TUI reuse plan")
    base = Path(tempfile.mkdtemp(prefix="hrns-m6-tui-reuse-", dir="/tmp"))
    workspace = base / "workspace"
    workspace.mkdir()
    (workspace / "README.md").write_text("# Broker reuse verification\n")
    config = base / "config.json"
    config.write_text(json.dumps({"max_requests": plan["max_requests_total"],
                                  "max_total_tokens": plan["max_tokens_total"]}))
    selected = Path.home() / ".local/share/hrns-control/auth/selected-connection.json"
    original_selection = selected.read_bytes()
    session = "m6-reuse"
    log = workspace / ".hrns" / f"{session}.jsonl"
    result = {"stage": "M6", "scene": 1, "workspace": str(workspace),
              "real_home": True, "turns": [], "failure_type": None}
    terminal = None
    try:
        terminal = Terminal(workspace, None, binary=Path(plan["binary"]).expanduser(),
                            home=Path.home(), path=os.environ.get("PATH", ""),
                            access=plan["access"], extra_args=(
                                "--profile", plan["profile"], "--effort", plan["effort"],
                                "--config", str(config), "--session", session))
        select_connection(terminal, selected, plan)
        pid = child_pid(terminal.process.pid)
        result["tui_pid"] = pid
        broker_base = Path.home() / ".hrns"
        for prompt in plan["prompts"]:
            before = sum(row.get("type") == "done" for row in rows(log))
            mark = len(terminal.data)
            terminal.send(prompt + "\r")
            terminal.wait("終了 0", start=mark, seconds=plan["max_seconds_per_prompt"])
            events = rows(log)
            done = [row for row in events if row.get("type") == "done"]
            if len(done) != before + 1:
                raise RuntimeError("one completed turn was not recorded")
            names = sorted(path.name for path in broker_base.glob(f"b-{pid:x}-*") if path.is_dir())
            result["turns"].append({"status": done[-1].get("status"), "broker_dirs": names})
        terminal.send("/quit\r")
        result["exit_code"] = terminal.finish()
    except Exception as error:
        result["failure_type"] = type(error).__name__
    finally:
        if terminal is not None:
            terminal.close()
        if json.loads(selected.read_text()).get("id") == plan["connection"]:
            selected.write_bytes(original_selection)
    recorded = rows(log)
    metrics = rows(workspace / ".hrns/metrics.jsonl")
    result["requests"] = len(metrics)
    result["tokens"] = sum((row.get("input_tokens", 0) or 0) + (row.get("output_tokens", 0) or 0) for row in metrics)
    result["models"] = sorted({row.get("model") for row in metrics if row.get("model")})
    result["tool_names"] = sorted({row.get("name") for row in recorded if row.get("type") == "tool_end" and row.get("name")})
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    broker_sets = [turn["broker_dirs"] for turn in result["turns"]]
    if (result["failure_type"] or result.get("exit_code") != 0 or len(result["turns"]) != 5 or
            any(turn["status"] != "answered" for turn in result["turns"]) or
            len(broker_sets[0]) != 1 or any(names != broker_sets[0] for names in broker_sets) or
            result["requests"] > plan["max_requests_total"] or result["models"] != [plan["model"]]):
        raise SystemExit(1)
    print("M6: five turns reused one live broker")


if __name__ == "__main__":
    main()
