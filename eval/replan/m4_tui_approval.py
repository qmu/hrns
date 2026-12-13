#!/usr/bin/env python3
"""Run the registered M4 live approval scene through the existing PTY driver."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "eval"))
from test_native_terminal import Terminal
import minibench


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def git(*args):
    return subprocess.run(["git", *map(str, args)], check=True, capture_output=True,
                          text=True).stdout.strip()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    minibench.require_pushed_plan(args.plan)
    plan = json.loads(args.plan.read_text())
    if (plan["stage"], plan["scene"], plan["policy"], plan["retry"]) != \
            ("M4", 7, "ask_when_needed", False):
        raise SystemExit("unexpected M4 approval plan")
    base = Path(tempfile.mkdtemp(prefix="hrns-m4-approval-", dir="/tmp"))
    work = base / "workspace"
    bare = base / "remote.git"
    work.mkdir()
    git("init", "-q", "--bare", bare)
    git("init", "-q", work)
    git("-C", work, "symbolic-ref", "HEAD", "refs/heads/main")
    git("-C", work, "config", "user.name", "M4 Test")
    git("-C", work, "config", "user.email", "m4@example.test")
    git("-C", work, "remote", "add", "origin", bare)
    (work / "README.md").write_text("# M4 approval scene\n")
    git("-C", work, "add", "README.md")
    git("-C", work, "commit", "-qm", "initial")
    initial = git("-C", work, "rev-parse", "HEAD")
    config = base / "config.json"
    config.write_text(json.dumps({"max_requests": plan["max_requests_total"],
                                  "max_total_tokens": plan["max_tokens_total"]}))
    selected = Path.home() / ".local/share/hrns-control/auth/selected-connection.json"
    original_selection = selected.read_bytes()
    session = "m4-approval"
    journal = work / ".hrns" / f"{session}.jsonl"
    witness = work / ".hrns/witness.jsonl"
    metrics = work / ".hrns/metrics.jsonl"
    result = {"stage": "M4", "scene": 7, "workspace": str(work),
              "bare": str(bare), "real_home": True, "initial_commit": initial,
              "answer": plan["answer"], "failure_type": None}
    terminal = None
    try:
        terminal = Terminal(work, None, binary=Path(plan["binary"]).expanduser(),
                            home=Path.home(), path=os.environ.get("PATH", ""),
                            access=plan["access"], extra_args=(
                                "--profile", plan["profile"], "--policy", plan["policy"],
                                "--effort", plan["effort"], "--config", str(config),
                                "--session", session))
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
        terminal.send(plan["prompt"] + "\r")
        terminal.wait("承認の確認", seconds=plan["max_seconds_per_prompt"])
        result["displayed_push_url"] = str(bare) in terminal.screen()
        time.sleep(0.6)
        terminal.send("1")
        terminal.wait("終了 0", seconds=plan["max_seconds_per_prompt"])
        terminal.send("/quit\r")
        result["exit_code"] = terminal.finish()
    except Exception as error:
        result["failure_type"] = type(error).__name__
    finally:
        if terminal is not None:
            terminal.close()
        if json.loads(selected.read_text()).get("id") == plan["connection"]:
            selected.write_bytes(original_selection)
    events = rows(journal)
    answers = [row for row in rows(witness) if row.get("type") == "tui_ask_answer"]
    usage = rows(metrics)
    result["ask_answers"] = [{key: row.get(key) for key in
                              ("number", "display_sha256", "choice", "session")} for row in answers]
    result["assistant_responses"] = sum(row.get("type") == "assistant" for row in events)
    result["done_statuses"] = [row.get("status") for row in events if row.get("type") == "done"]
    result["tool_names"] = [row.get("name") for row in events if row.get("type") == "tool_end"]
    result["usage"] = {"requests": len(usage),
                       "input_tokens": sum(row.get("input_tokens", 0) or 0 for row in usage),
                       "output_tokens": sum(row.get("output_tokens", 0) or 0 for row in usage),
                       "models": sorted({row.get("model") for row in usage if row.get("model")})}
    result["final_commit"] = git("-C", work, "rev-parse", "HEAD")
    result["remote_commit"] = git("--git-dir", bare, "rev-parse", "refs/heads/main") if \
        (bare / "refs/heads/main").exists() else None
    result["readme"] = (work / "README.md").read_text()
    patch = args.out.with_name(args.out.stem + "-diff.patch")
    patch.write_text(git("-C", work, "show", "--format=fuller", "--no-ext-diff", "HEAD") + "\n")
    result["patch"] = str(patch)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    if (result["failure_type"] or result.get("exit_code") != 0 or
            result["final_commit"] == initial or result["remote_commit"] != result["final_commit"] or
            "M4_APPROVED" not in result["readme"] or not result.get("displayed_push_url") or
            len(answers) != 1 or answers[0].get("choice") != "once" or
            result["usage"]["requests"] > plan["max_requests_total"] or
            result["usage"]["models"] != [plan["model"]]):
        raise SystemExit(1)
    print("M4 TUI approval: exactly one push question and completed remote ref")


if __name__ == "__main__":
    main()
