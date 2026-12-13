"""Bounded stdio pump; every worker byte is untrusted, including event claims."""
import json
import os
import selectors
import time

from wire_json import unique_keys, reject_constant
from child_protocol import validate_result

LIMIT = 1024 * 1024
OUTPUT_LIMIT = 8 * LIMIT


class WorkerProtocolError(ValueError):
    pass


def pump(process, complete, deadline, cancelled=lambda: False, *, observe_output=None, expected_task=None, execute=None, read_artifact=None):
    buffer, pending = bytearray(), bytearray()
    stats = {"requests": 0, "stdout_bytes": 0, "stderr_bytes": 0, "events": 0,
             "worker_claimed_done": False, "worker_reported_error": False, "task_result": None,
             "executor_requests": 0, "artifact_requests": 0, "undelivered_response_discarded": False}
    with selectors.DefaultSelector() as poll:
        for name in ("stdout", "stderr"):
            pipe = getattr(process, name)
            os.set_blocking(pipe.fileno(), False)
            poll.register(pipe, selectors.EVENT_READ, name)
        os.set_blocking(process.stdin.fileno(), False)
        while poll.get_map():
            if cancelled() or time.monotonic() >= deadline:
                raise WorkerProtocolError("worker deadline or cancellation")
            for key, _ in poll.select(.05):
                if key.data == "stdin":
                    if key.fileobj not in poll.get_map():
                        # Stale event from the same batch: a terminal result already discarded
                        # this reply and unregistered the input pipe.
                        continue
                    try:
                        size = os.write(key.fd, pending)
                    except BlockingIOError:
                        continue
                    except BrokenPipeError:
                        # The worker closed its input before reading this reply. Only a later
                        # validated task result can still terminate the pump successfully.
                        del pending[:]
                        poll.unregister(key.fileobj)
                        stats["undelivered_response_discarded"] = True
                        continue
                    except OSError as error:
                        raise WorkerProtocolError("worker input disconnected") from error
                    if size <= 0:
                        raise WorkerProtocolError("worker input disconnected")
                    del pending[:size]
                    if not pending:
                        poll.unregister(key.fileobj)
                    continue
                try:
                    data = os.read(key.fd, 65536)
                except BlockingIOError:
                    continue
                if not data:
                    poll.unregister(key.fileobj)
                    if key.data == "stdout" and buffer:
                        raise WorkerProtocolError("unfinished worker frame")
                    continue
                if observe_output is not None:
                    observe_output(key.data, data)
                stats[key.data + "_bytes"] += len(data)
                if stats["stdout_bytes"] + stats["stderr_bytes"] > OUTPUT_LIMIT:
                    raise WorkerProtocolError("worker output limit exceeded")
                if key.data == "stderr":
                    continue
                buffer.extend(data)
                while b"\n" in buffer:
                    end = buffer.index(b"\n")
                    if end > LIMIT:
                        raise WorkerProtocolError("worker frame exceeds limit")
                    line = bytes(buffer[:end])
                    del buffer[:end+1]
                    try:
                        event = json.loads(line, object_pairs_hook=unique_keys, parse_constant=reject_constant)
                    except (ValueError, RecursionError) as error:
                        raise WorkerProtocolError("invalid worker JSON") from error
                    if not isinstance(event, dict):
                        raise WorkerProtocolError("invalid worker envelope")
                    if stats["task_result"] is not None:
                        raise WorkerProtocolError("worker frame after terminal task result")
                    if event.get("type") in ("broker_request", "executor_request", "artifact_request"):
                        sequenced = set(event) == {"type", "request", "seq"} and type(event["seq"]) is int and event["seq"] > 0
                        if (set(event) != {"type", "request"} and not sequenced) or not isinstance(event["request"], dict) or pending:
                            raise WorkerProtocolError("invalid or overlapping worker RPC request")
                        handler, response_type, counter = {
                            "broker_request": (complete, "broker_response", "requests"),
                            "executor_request": (execute, "executor_response", "executor_requests"),
                            "artifact_request": (read_artifact, "artifact_response", "artifact_requests"),
                        }[event["type"]]
                        if handler is None or (event["type"] == "artifact_request" and expected_task is None):
                            raise WorkerProtocolError("worker RPC transport not enabled by parent")
                        response = handler(event["request"])
                        reply = {"type": response_type, "response": response}
                        if sequenced:
                            reply["seq"] = event["seq"]  # Lets the worker discard replies it stopped waiting for.
                        encoded = json.dumps(reply,
                                             separators=(",", ":"), allow_nan=False).encode()
                        if len(encoded) > LIMIT:
                            raise WorkerProtocolError("worker response exceeds limit")
                        pending.extend(encoded + b"\n")
                        poll.register(process.stdin, selectors.EVENT_WRITE, "stdin")
                        stats[counter] += 1
                    elif event.get("type") == "task_result" and expected_task is not None:
                        if pending:
                            # The worker stopped waiting (e.g. its own transport timeout) before this
                            # reply was delivered. It never observed the reply, so keep its validated
                            # terminal result and record the discarded delivery instead of failing.
                            del pending[:]
                            poll.unregister(process.stdin)
                            stats["undelivered_response_discarded"] = True
                        try:
                            stats["task_result"] = validate_result(event, expected_task)
                        except (ValueError, TypeError) as error:
                            raise WorkerProtocolError("invalid worker task result") from error
                        stats["worker_claimed_done"] = event["status"] == "completed"
                    elif expected_task is None and set(event) == {"session", "event"} and isinstance(event["event"], dict):
                        stats["events"] += 1
                        stats["worker_claimed_done"] |= event["event"].get("type") == "done"
                    elif set(event) == {"error"} and isinstance(event["error"], str):
                        stats["worker_reported_error"] = True
                    else:
                        raise WorkerProtocolError("unsupported worker envelope")
                if len(buffer) > LIMIT:
                    raise WorkerProtocolError("worker frame exceeds limit")
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise WorkerProtocolError("worker deadline exceeded")
        stats["exit_code"] = process.wait(timeout=remaining)
        if expected_task is not None and stats["task_result"] is None:
            raise WorkerProtocolError("missing terminal task result; effects may be unknown")
    return stats
