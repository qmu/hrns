"""Sequential native turns with one session and one external budget lifetime."""
import subprocess
import time

from private_records import PrivateRecords as Store
from baseline_probe import capture, events, export_opencode, CaptureLimitExceeded, CaptureCleanupError


class Turns:
    def __init__(self, command, binary, root, environment, directory, server, deadline, command_wrapper=None,
                 capture_observer=None, private_export_observer=None, initial_permissions=None):
        self.command, self.binary, self.root = list(command), binary, root
        self.environment, self.directory, self.server, self.deadline = environment, directory, server, deadline
        self.session, self.message_ids, self.compactions = None, [], set()
        self.cleanup_confirmed = True
        self.last = {}
        self.last_result = {}
        self.command_wrapper = command_wrapper
        self.capture_observer = capture_observer
        self.private_export_observer = private_export_observer
        if initial_permissions is not None:
            from opencode_server import private_create_session
            self.session = private_create_session(server, environment, initial_permissions)
            Store(directory).save('initial-session.json', {'id': self.session, 'permissions': initial_permissions})

    def invoke(self, prompt, index, remaining, *, cancelled=None):
        directory = self.directory / ("turn-" + str(index))
        directory.mkdir(mode=0o700)
        output = Store(directory)
        # Native CLI argument formatting adds quotes/backslashes. Its supported
        # stdin path preserves the exact user prompt, including multiline JSON.
        command = self.command[:-1] + (["--session", self.session] if self.session else [])
        if self.command_wrapper:
            command = self.command_wrapper(command)
        result = {"outcome": "crash"}
        self.last = {}
        try:
            available = min(remaining, self.deadline - time.monotonic())
            if available <= 0:
                raise subprocess.TimeoutExpired(command, 0)
            process = capture(command, self.root, self.environment, available, input_data=prompt.encode(),
                              **({"cancelled": cancelled} if cancelled else {}))
            if cancelled and cancelled():
                raise subprocess.TimeoutExpired(command, 0)
            if self.capture_observer is not None:
                self.capture_observer("stdout", process.stdout)
                self.capture_observer("stderr", process.stderr)
            result["exit_code"] = process.returncode
            output.save("client-output.json", {"stdout": process.stdout.decode("utf8", "replace"),
                                               "stderr": process.stderr.decode("utf8", "replace")})
            available = self.deadline - time.monotonic()
            if available <= 0:
                raise subprocess.TimeoutExpired(command, 0)
            self.last = export_opencode(self.binary, self.root, self.environment, events(process.stdout),
                                        directory, self.server, expected_prompt=prompt,
                                        previous_ids=self.message_ids, expected_session=self.session,
                                        timeout=min(20, available), **(
                                            {"private_export_observer": self.private_export_observer}
                                            if self.private_export_observer is not None else {}), **(
                                            {"command_wrapper": self.command_wrapper} if self.command_wrapper else {}))
            if self.last.get("completion_record_verified"):
                self.session = self.last["session_id"]
                self.message_ids = self.last["message_ids"]
                self.compactions.update(self.last["native_compaction"]["completed_ids"])
                if process.returncode == 0:
                    result["outcome"] = "completed"
        except subprocess.TimeoutExpired:
            result["outcome"] = "timeout"
        except CaptureLimitExceeded:
            result["error_type"] = "CaptureLimitExceeded"
        except CaptureCleanupError:
            self.cleanup_confirmed = False
            result["error_type"] = "CaptureCleanupError"
        output.save("turn-report.json", result)
        self.last_result = result
        return result
