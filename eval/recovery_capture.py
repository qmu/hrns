"""Bounded pipe capture while the recovery evaluator observes checkpoints."""
import os
from pathlib import Path
import signal
import subprocess
import threading
import time

from baseline_probe import CaptureCleanupError, CaptureLimitExceeded, signal_group, reap_group
from executor import collect
from scenarios import terminal_outcome


class RecoveryCapture:
    def __init__(self, command, root, env, directory, label, deadline, *, limit=8 * 1024 * 1024):
        if label not in ("initial", "resume") or type(limit) is not int or not 1 <= limit <= 8 * 1024 * 1024:
            raise ValueError("invalid recovery capture policy")
        self.command, self.deadline = command, deadline
        self.cancelled, self.done = threading.Event(), threading.Event()
        self.error = None
        self.code = None
        self.terminal_outcome = None
        self.files = {}
        try:
            for channel in ("stdout", "stderr"):
                descriptor = os.open(Path(directory) / f"{label}.{channel}",
                                     os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
                self.files[channel] = os.fdopen(descriptor, "wb")
            self.process = subprocess.Popen(command, cwd=root, env=env, stdin=subprocess.DEVNULL,
                                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        except BaseException:
            for stream in self.files.values():
                stream.close()
            raise
        self.thread = threading.Thread(target=self._capture, args=(limit,), daemon=True)
        try:
            self.thread.start()
        except RuntimeError:
            try:
                signal_group(self.process.pid, signal.SIGKILL)
                self.process.wait(timeout=3)
            except (OSError, subprocess.SubprocessError):
                raise CaptureCleanupError("capture startup cleanup unconfirmed") from None
            finally:
                for stream in (self.process.stdout, self.process.stderr, *self.files.values()):
                    stream.close()
            raise

    def _capture(self, limit):
        output = {"stdout": b"", "stderr": b""}
        try:
            output, truncated, timed_out = collect(self.process, limit, self.deadline,
                                                   self.cancelled.is_set, stop_on_truncation=True)
            if truncated:
                self.error = CaptureLimitExceeded("recovery worker output limit exceeded")
            elif timed_out and not self.cancelled.is_set():
                self.error = subprocess.TimeoutExpired("recovery worker", 0)
            if not truncated and not timed_out:
                self.process.wait(timeout=max(0.01, self.deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            self.error = subprocess.TimeoutExpired("recovery worker", 0)
        except Exception:
            self.error = CaptureCleanupError("recovery capture failed")
        finally:
            try:
                # The dedicated process group belongs to this capture, including
                # children retaining pipes after the worker leader exits.
                self.code = reap_group(self.process)
                self.terminal_outcome = terminal_outcome(self.code, output["stderr"].decode("utf8", "replace"))
            except (OSError, subprocess.SubprocessError):
                self.error = CaptureCleanupError("recovery worker cleanup unconfirmed")
            for stream in (self.process.stdout, self.process.stderr):
                try:
                    stream.close()
                except OSError:
                    self.error = CaptureCleanupError("recovery capture close failed")
            try:
                for channel, stream in self.files.items():
                    stream.write(output[channel])
                    stream.flush()
            except OSError:
                self.error = CaptureCleanupError("recovery capture persistence failed")
            finally:
                for stream in self.files.values():
                    try:
                        stream.close()
                    except OSError:
                        self.error = CaptureCleanupError("recovery capture close failed")
                self.done.set()

    def _result(self):
        if self.error is not None:
            error, self.error = self.error, None
            raise error
        return self.code

    def poll(self):
        return self._result() if self.done.is_set() else None

    def kill(self):
        self.cancelled.set()
        signal_group(self.process.pid, signal.SIGKILL)

    def wait(self, timeout=None):
        # Every caller must supply a bound; never fall back to Popen.wait(None).
        if timeout is None:
            raise ValueError("recovery capture wait requires a deadline")
        if not self.done.wait(timeout=max(0, timeout)):
            raise subprocess.TimeoutExpired("recovery capture", timeout)
        return self._result()
