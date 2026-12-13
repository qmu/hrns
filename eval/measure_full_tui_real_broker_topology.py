"""Preregistered single-turn Full TUI process-tree measurement with real inference."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import time

from measure_full_tui_first_turn_topology import snapshot, descendants
from receipt_io import read_receipt
from run_hrns_selfhost_tui import wait_for_saved_done
from test_native_terminal import Terminal

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def summarize(rows, members, root):
    roles = {}
    for pid in members:
        if pid not in rows:
            continue
        _, rss, command = rows[pid]
        if pid == root:
            role = "tui"
        elif " control serve --run-dir " in command:
            role = "native_inference_broker"
        elif "--preset full -p --json" in command:
            role = "foreground_worker"
        else:
            role = "other_descendant"
        roles[role] = roles.get(role, 0) + rss
    return {"rss_sum_kib": sum(roles.values()), "roles_kib": roles,
            "process_count": sum(1 for pid in members if pid in rows)}


def run(plan_path):
    plan = json.loads(plan_path.read_text())
    if plan["kind"] != "full_tui_real_broker_topology_v1" or plan["attempts"] != 1:
        raise ValueError("invalid plan")
    for name, expected in plan["source_sha256"].items():
        if digest(ROOT / name) != expected:
            raise RuntimeError("frozen source changed: " + name)
    binary = Path(plan["binary"])
    if digest(binary) != plan["binary_sha256"]:
        raise RuntimeError("release binary changed")
    relative = plan_path.resolve().relative_to(ROOT)
    upstream = subprocess.check_output(["git", "show", "@{upstream}:" + str(relative)], cwd=ROOT)
    if upstream != plan_path.read_bytes():
        raise RuntimeError("plan does not match pushed upstream bytes")
    output = ROOT / plan["evidence"]
    with output.open("x") as stream:
        json.dump({"status": "running", "plan_sha256": digest(plan_path)}, stream)
    report = {"kind": plan["kind"], "status": "failed",
              "plan_sha256": digest(plan_path), "binary_sha256": digest(binary),
              "samples": 0, "observed_roles": []}
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="hrt-", dir="/tmp") as temporary:
        base = Path(temporary)
        workspace = base / "workspace"
        workspace.mkdir()
        config = base / "config.json"
        config.write_text(json.dumps({"model": plan["model"],
            "max_requests": plan["max_requests"], "max_total_tokens": plan["max_tokens"],
            "max_retries": 0, "model_options": {"reasoning_effort": plan["effort"],
                                                  "verbosity": "low"}}))
        path = f"{Path.home() / '.cargo/bin'}:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
        terminal = Terminal(workspace, None, ("--config", str(config)),
                            binary=binary, home=Path.home(), path=path)
        samples, failures = [], []
        stop = threading.Event()
        observer = None
        try:
            terminal.wait("hrns Full", seconds=15)
            rows = snapshot()
            roots = [pid for pid, (parent, _, command) in rows.items()
                     if parent == terminal.process.pid and command.split()[0] == str(binary.resolve())]
            if len(roots) != 1:
                raise RuntimeError(f"expected one TUI process, found {roots}")
            root = roots[0]
            report["idle"] = summarize(rows, {root}, root)

            def observe():
                while not stop.is_set():
                    try:
                        current = snapshot()
                        if root in current:
                            samples.append(summarize(current, descendants(current, root), root))
                    except (OSError, subprocess.SubprocessError) as error:
                        failures.append(str(error)[:200])
                    stop.wait(0.05)

            observer = threading.Thread(target=observe, daemon=True)
            observer.start()
            terminal.send(plan["prompt"] + "\r")
            wait_for_saved_done(terminal, workspace, plan["wall_seconds"])
            events = [json.loads(line) for line in (workspace / ".hrns/main.jsonl").read_text().splitlines()]
            done = next((row for row in reversed(events) if row.get("type") == "done"), None)
            report["model_reply_marker"] = done is not None and plan["marker"] in done.get("text", "")
            terminal.wait("終了 0", seconds=15)
            stop.set()
            observer.join(5)
            post_rows = snapshot()
            report["post_turn"] = summarize(post_rows, descendants(post_rows, root), root)
            terminal.send("/quit\r")
            report["terminal_exit"] = terminal.finish()
            report["terminal_restored"] = json.loads(terminal.restored.read_text()) is True
            budgets = sorted(base.glob("hrns-terminal-*/broker/budget.json"))
            report["broker_count"] = len(budgets)
            if len(budgets) == 1:
                receipt = read_receipt(budgets[0])
                report["usage"] = {key: receipt.get(key) for key in ("requests", "tokens", "estimated")}
            report["samples"] = len(samples)
            report["observed_roles"] = sorted({role for row in samples for role in row["roles_kib"]})
            report["peak_rss_sum_kib"] = max((row["rss_sum_kib"] for row in samples), default=0)
            report["peak_role_rss_kib"] = {role: max((row["roles_kib"].get(role, 0) for row in samples), default=0)
                for role in report["observed_roles"]}
            report["sampling_errors"] = failures[:8]
            report["checks"] = {
                "terminal_restored": report["terminal_exit"] == 0 and report["terminal_restored"],
                "model_reply_marker": report["model_reply_marker"],
                "required_roles_observed": all(role in report["observed_roles"] for role in
                    ("tui", "foreground_worker", "native_inference_broker")),
                "broker_receipt": len(budgets) == 1,
                "measured_budget": report.get("usage", {}).get("estimated") is False
                    and 0 < report.get("usage", {}).get("requests", 0) <= plan["max_requests"]
                    and 0 < report.get("usage", {}).get("tokens", 0) <= plan["max_tokens"],
                "sampled": bool(samples) and not failures,
                "wall_bound": time.monotonic() - started <= plan["wall_seconds"],
            }
            report["status"] = "completed" if all(report["checks"].values()) else "failed"
        except Exception as error:
            report["error"] = f"{type(error).__name__}: {error}"[:500]
        finally:
            stop.set()
            if observer is not None:
                observer.join(5)
            terminal.close()
            report["elapsed_seconds"] = round(time.monotonic() - started, 3)
            output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.plan), ensure_ascii=False, indent=2))
