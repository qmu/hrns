#!/usr/bin/env python3
"""Run the registered live TUI flow through the existing terminal test driver."""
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


def read_rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def turn(terminal, log, prompt, seconds):
    previous = sum(row.get("type") == "done" for row in read_rows(log))
    mark = len(terminal.data)
    terminal.send(prompt + "\r")
    terminal.wait("終了 0", start=mark, seconds=seconds)
    completed = [row for row in read_rows(log) if row.get("type") == "done"]
    if len(completed) != previous + 1 or completed[-1].get("status") != "answered":
        raise RuntimeError("turn did not finish as answered")
    return {"prompt": prompt, "status": completed[-1]["status"],
            "answer": completed[-1].get("text", "")[:500]}


def select_connection(terminal, selected, plan):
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    minibench.require_pushed_plan(args.plan)
    plan = json.loads(args.plan.read_text())
    if plan["stage"] != "M3b" or plan["scene"] != 6 or plan["max_requests_total"] != 12:
        raise SystemExit("unexpected flow plan")
    base = Path(tempfile.mkdtemp(prefix="hrns-m3b-tui-flow-", dir="/tmp"))
    workspace = base / "workspace"
    workspace.mkdir()
    (workspace / "counter.txt").write_text("before\n")
    config = base / "config.json"
    config.write_text(json.dumps({"max_requests": plan["max_requests_total"],
                                  "max_total_tokens": plan["max_tokens_total"]}))
    selected = Path.home() / ".local/share/hrns-control/auth/selected-connection.json"
    original_selection = selected.read_bytes()
    session = "m3b-flow"
    log = workspace / ".hrns" / f"{session}.jsonl"
    binary = Path(plan["binary"]).expanduser()
    common = {"binary": binary, "home": Path.home(), "path": os.environ.get("PATH", ""),
              "access": plan["access"]}
    result = {"stage": "M3b", "scene": 6, "workspace": str(workspace),
              "real_home": True, "rows": [], "interrupted": False, "reopened": False}
    terminal = None
    try:
        terminal = Terminal(workspace, None, **common,
                            extra_args=("--profile", plan["profile"], "--effort", plan["effort"],
                                        "--config", str(config), "--session", session))
        select_connection(terminal, selected, plan)
        for key in ("question", "edit", "command"):
            result["rows"].append(turn(terminal, log, plan[key], plan["max_seconds_per_prompt"]))
        if (workspace / "counter.txt").read_text() != "after\n":
            raise RuntimeError("file edit did not reach the expected state")
        mark = len(terminal.data)
        terminal.send(plan["interrupt"] + "\r")
        running = terminal.wait("▶ 実行", start=mark, seconds=30)
        terminal.send("\x1b")
        terminal.wait("終了", start=running, seconds=12)
        terminal.wait("待機", start=running, seconds=12)
        result["interrupted"] = any(row.get("type") == "tui_worker_exit" and
                                    row.get("interrupted") is True for row in read_rows(log))
        result["rows"].append(turn(terminal, log, plan["continue_comment"],
                                   plan["max_seconds_per_prompt"]))
        terminal.send("exit\r")
        result["first_exit_code"] = terminal.finish()
        terminal.close()
        terminal = None
        resumed = Terminal(workspace, None, **common,
                           extra_args=("--profile", plan["profile"], "--effort", plan["effort"],
                                       "--config", str(config), "--continue"))
        terminal = resumed
        resumed.wait("core", seconds=15)
        result["rows"].append(turn(resumed, log, plan["after_reopen"], plan["max_seconds_per_prompt"]))
        result["reopened"] = True
        resumed.send("exit\r")
        result["second_exit_code"] = resumed.finish()
    except Exception as error:
        result["failure_type"] = type(error).__name__
    finally:
        if terminal is not None:
            terminal.close()
        if json.loads(selected.read_text()).get("id") == plan["connection"]:
            selected.write_bytes(original_selection)
    recorded = read_rows(log)
    metrics = read_rows(workspace / ".hrns/metrics.jsonl")
    result["usage"] = {"requests": len(metrics),
                       "input_tokens": sum(row.get("input_tokens", 0) or 0 for row in metrics),
                       "cached_tokens": sum(row.get("cached_tokens", 0) or 0 for row in metrics),
                       "output_tokens": sum(row.get("output_tokens", 0) or 0 for row in metrics),
                       "models": sorted({row.get("model") for row in metrics if row.get("model")})}
    result["final_file_content"] = (workspace / "counter.txt").read_text()
    result["user_events"] = [row.get("text") for row in recorded if row.get("type") == "user"]
    result["tool_names"] = sorted({row.get("name") for row in recorded if row.get("type") == "tool_end" and row.get("name")})
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    if (result.get("failure_type") or not result["interrupted"] or not result["reopened"]
            or result.get("first_exit_code") != 0 or result.get("second_exit_code") != 0
            or len(result["rows"]) != 5 or result["usage"]["requests"] > plan["max_requests_total"]
            or result["usage"]["models"] != [plan["model"]]
            or result["final_file_content"] != "after\n"):
        raise SystemExit(1)
    print("M3b flow: edit, exec, interrupt and resume recorded")


if __name__ == "__main__":
    main()
