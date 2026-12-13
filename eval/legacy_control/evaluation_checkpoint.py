"""Operator-enabled, one-shot evaluator checkpoint; never executes a command."""
import re
import secrets
import time


class Checkpoint:
    def __init__(self, nonce, publish, disconnected, stopped, wall):
        if nonce is not None and (not isinstance(nonce, str) or not re.fullmatch(r"[a-f0-9]{64}", nonce)):
            raise ValueError("invalid evaluation checkpoint capability")
        self.nonce, self.publish = nonce, publish
        self.disconnected, self.stopped, self.wall = disconnected, stopped, wall
        self.used = False

    def __call__(self, client, request):
        argv = request["argv"]
        if (self.nonce is None or len(argv) != 2 or argv[0] != "__hrns_eval_checkpoint__"
                or not argv[1].isascii() or not secrets.compare_digest(argv[1], self.nonce)):
            return None
        if not self.used:
            self.used = True
            self.publish({"reached": True, "released": False})
            deadline = time.monotonic() + self.wall + 5
            while not self.stopped() and not self.disconnected(client) and time.monotonic() < deadline:
                time.sleep(.01)
            self.publish({"reached": True, "released": True})
        return {"exit_code": 0, "stdout": "", "stderr": "", "truncated": False,
                "timed_out": False, "cleanup_confirmed": True}
