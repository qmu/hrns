#!/usr/bin/env python3
"""Exercise provisional text from a local broker through the real Full TUI."""
import json
import argparse
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "eval"))
from test_native_terminal import Terminal


def read_frame(peer):
    prefix = peer.recv(4)
    while len(prefix) < 4:
        prefix += peer.recv(4 - len(prefix))
    length = int.from_bytes(prefix, "big")
    data = bytearray()
    while len(data) < length:
        data.extend(peer.recv(length - len(data)))
    return json.loads(data)


def send_frame(peer, value):
    data = json.dumps(value).encode()
    peer.sendall(len(data).to_bytes(4, "big") + data)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--binary", type=Path, default=ROOT / "target/debug/hrns")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="hrns-m6-preview-", dir="/tmp") as temporary:
        base = Path(temporary)
        workspace = base / "workspace"
        workspace.mkdir()
        path = base / "broker.sock"
        listener = socket.socket(socket.AF_UNIX)
        listener.bind(str(path))
        listener.listen(16)
        sent = threading.Event()
        first_sent = [None]
        requests = [0]
        stop = threading.Event()

        def serve():
            listener.settimeout(0.2)
            while not stop.is_set():
                try:
                    peer, _ = listener.accept()
                except socket.timeout:
                    continue
                with peer:
                    request = read_frame(peer)
                    if request.get("hrns_control") == "budget_status":
                        send_frame(peer, {"hrns_control": "budget_status", "requests_remaining": 10,
                                          "token_threshold_remaining": 100000, "estimated_total_tokens": False})
                    elif request.get("hrns_control") == "preview":
                        requests[0] += 1
                        send_frame(peer, {"hrns_control": "preview", "delta": "HELLO_PREVIEW"})
                        first_sent[0] = time.monotonic()
                        sent.set()
                        time.sleep(1.5)
                        send_frame(peer, {"status": "completed", "output": [{"type": "message", "role": "assistant",
                            "content": [{"type": "output_text", "text": "HELLO_FINAL"}]}],
                            "usage": {"input_tokens": 100, "output_tokens": 3, "total_tokens": 103}})
                    else:
                        raise AssertionError(f"unexpected broker request: {request.get('hrns_control')}")

        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        config = base / "config.json"
        config.write_text(json.dumps({"broker_socket": str(path), "model": "gpt-6-luna"}))
        terminal = Terminal(workspace, None, binary=args.binary.expanduser(), home=base,
                            path=os.environ.get("PATH", ""), access="full",
                            extra_args=("--profile", "core", "--config", str(config)))
        try:
            terminal.wait("待機", seconds=10)
            mark = len(terminal.data)
            terminal.send("Say hello.\r")
            terminal.wait("HELLO_PREVIEW", start=mark, seconds=15)
            assert sent.is_set(), "broker did not send preview"
            lag = time.monotonic() - first_sent[0]
            terminal.wait("HELLO_FINAL", start=mark, seconds=10)
            terminal.wait("終了 0", start=mark, seconds=10)
            assert lag < 1.0, f"first text took {lag:.3f}s to reach TUI"
            print(json.dumps({"preview_to_tui_seconds": round(lag, 3), "requests": requests[0],
                              "final_visible": True, "pass": True}))
            terminal.send("/quit\r")
            assert terminal.finish() == 0
        finally:
            terminal.close()
            stop.set()
            listener.close()
            thread.join(timeout=2)


if __name__ == "__main__":
    main()
