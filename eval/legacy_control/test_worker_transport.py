import contextlib
import json
import os
from pathlib import Path
import subprocess
import selectors
import signal
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from auth import Store, AuthError
from broker import Broker
from worker_transport import pump, WorkerProtocolError


def task_result():
    return dict(type="task_result", version=1, id="task", invocation_id="one", status="partial",
                reason_code="needs_context", summary="Partial progress.", handoff="Inspect current state.",
                claimed_changed_paths=[], effects=[], acceptance="not_independently_evaluated",
                usage=dict(scope="worker_process", requests=1, tokens=7, estimated=False,
                           usage_complete=True, unaccounted_requests=0, terminal_token_overshoot=0,
                           token_limit_semantics="pre_request_threshold"))


class TransportTests(unittest.TestCase):
    def test_child_result_is_typed_bounded_and_not_a_verified_acceptance(self):
        result = task_result()
        with self.process("print(" + repr(json.dumps(result)) + ",flush=True)") as process:
            stats = pump(process, Mock(), time.monotonic()+3, expected_task=("task", "one"))
        self.assertEqual(stats["task_result"], result)
        self.assertFalse(stats["worker_claimed_done"])

    def test_mismatched_malformed_duplicate_and_post_result_frames_fail_closed(self):
        variants = []
        for field, value in [("invocation_id", "wrong"), ("status", "passed"),
                             ("summary", "日"*4096), ("effects", [{}]*129),
                             ("acceptance", "independently_passed")]:
            result = task_result(); result[field] = value
            variants.append([result])
        result = task_result(); result["usage"]["requests"] = True
        variants.append([result])
        variants.append([task_result(), task_result()])
        variants.append([task_result(), dict(type="broker_request", request={})])
        for frames in variants:
            source = "\n".join("print("+repr(json.dumps(frame))+",flush=True)" for frame in frames)
            complete = Mock()
            with self.subTest(frames=frames), self.process(source) as process, self.assertRaises(WorkerProtocolError):
                pump(process, complete, time.monotonic()+3, expected_task=("task", "one"))
            complete.assert_not_called()

    def test_worker_that_stops_waiting_keeps_its_result_and_discards_the_late_reply(self):
        request = json.dumps(dict(type="broker_request", request={}))
        source = ("import time\nprint(" + repr(request) + ",flush=True)\n"
                  "print(" + repr(json.dumps(task_result())) + ",flush=True)\ntime.sleep(.2)")
        large = dict(output=[dict(type="message", content="x"*300000)])
        with self.process(source) as process:
            stats = pump(process, Mock(return_value=large), time.monotonic()+5, expected_task=("task", "one"))
        self.assertEqual(stats["task_result"], task_result())
        self.assertTrue(stats["undelivered_response_discarded"])

    def test_result_and_input_event_in_one_poll_batch_do_not_unregister_twice(self):
        # Field failure: a large reply is still pending when the worker reports its result,
        # and the result frame and a writable input-pipe event are handled in one select()
        # batch. The result branch discards the reply and unregisters the input pipe; the
        # stale input event then wrote nothing (or hit EPIPE) and unregistered again, which
        # raised KeyError from the selector and lost the validated result.
        request = json.dumps(dict(type="broker_request", request={}))
        source = ("import sys,time\nprint(" + repr(request) + ",flush=True)\ntime.sleep(.2)\n"
                  "print(" + repr(json.dumps(task_result())) + ",flush=True)\nsys.stdin.buffer.read(8192)\ntime.sleep(.5)\n")
        large = dict(output=[dict(type="message", content="x"*1000000)])

        class MergedBatches(selectors.DefaultSelector):
            # Readiness that arrives within 10 ms is delivered as one batch, output first.
            def select(self, timeout=None):
                batch = super().select(timeout)
                if batch:
                    time.sleep(.01)
                    seen = {key.fd for key, _ in batch}
                    batch = batch + [item for item in super().select(0) if item[0].fd not in seen]
                return sorted(batch, key=lambda item: item[0].data != "stdout")

        real_write = os.write

        def partial_write(fd, data):
            if not data:
                raise BrokenPipeError  # The worker is gone by the time a stale event is written.
            return real_write(fd, data[:4096])

        with patch("worker_transport.selectors.DefaultSelector", MergedBatches), patch("worker_transport.os.write", partial_write):
            with self.process(source) as process:
                stats = pump(process, Mock(return_value=large), time.monotonic()+5, expected_task=("task", "one"))
        self.assertEqual(stats["task_result"], task_result())
        self.assertTrue(stats["undelivered_response_discarded"])

    def test_sequenced_request_reply_echoes_sequence(self):
        source = ("import json,sys\nprint(json.dumps({'type':'broker_request','request':{},'seq':7}),flush=True)\n"
                  "reply=json.loads(sys.stdin.readline())\nassert reply['seq']==7 and reply['type']=='broker_response',reply\n"
                  "print(" + repr(json.dumps(task_result())) + ",flush=True)")
        with self.process(source) as process:
            stats = pump(process, Mock(return_value={}), time.monotonic()+5, expected_task=("task", "one"))
        self.assertEqual(stats["task_result"], task_result())
        for bad in (0, -1, "7", True):
            frame = json.dumps(dict(type="broker_request", request={}, seq=bad))
            with self.subTest(seq=bad), self.process("print(" + repr(frame) + ",flush=True)") as process, \
                    self.assertRaises(WorkerProtocolError):
                pump(process, Mock(return_value={}), time.monotonic()+3, expected_task=("task", "one"))

    def test_closed_input_without_a_result_still_fails_closed(self):
        request = json.dumps(dict(type="broker_request", request={}))
        source = "import os\nprint(" + repr(request) + ",flush=True)\nos.close(0)"
        large = dict(output=[dict(type="message", content="x"*300000)])
        with self.process(source) as process, self.assertRaises(WorkerProtocolError):
            pump(process, Mock(return_value=large), time.monotonic()+5, expected_task=("task", "one"))

    def test_missing_result_is_not_inferred_from_normal_exit(self):
        with self.process("pass") as process, self.assertRaises(WorkerProtocolError):
            pump(process, Mock(), time.monotonic()+3, expected_task=("task", "one"))

    def test_execution_requires_an_explicit_parent_handler(self):
        source = 'print(\'{"type":"executor_request","request":{"argv":["anything"]}}\',flush=True)'
        complete = Mock()
        with self.process(source) as process, self.assertRaises(WorkerProtocolError):
            pump(process, complete, time.monotonic()+3)
        complete.assert_not_called()

    @contextlib.contextmanager
    def process(self, source):
        process = subprocess.Popen([sys.executable, "-c", source], stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            yield process
        finally:
            if process.poll() is None:
                process.kill()
            process.communicate(timeout=3)

    def test_artifact_grant_survives_fresh_child_and_does_not_reset_allowance(self):
        import hashlib
        from eval.legacy_artifact_reader import ArtifactReader
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); root.chmod(0o700)
            identity = hashlib.sha256(b"allowed").hexdigest()
            artifact = root/identity; artifact.write_bytes(b"allowed"); artifact.chmod(0o400)
            with ArtifactReader(root, [identity], max_pages=1) as reader:
                for expected in ({"id":identity,"offset":0,"next_offset":7,"total_bytes":7,
                                  "content":"allowed","eof":True}, {"error":"artifact_unavailable"}):
                    request = dict(type="artifact_request",request=dict(id=identity,offset=0,limit=4096))
                    terminal = task_result();terminal['usage'].update(requests=0,tokens=0)
                    source = ("import json,sys\nprint(" + repr(json.dumps(request)) + ",flush=True)\n"
                              "assert json.loads(sys.stdin.readline()) == "
                              + repr(dict(type="artifact_response",response=expected)) + "\n"
                              "print(" + repr(json.dumps(terminal)) + ",flush=True)\n")
                    complete = Mock()
                    with self.process(source) as process:
                        stats = pump(process, complete, time.monotonic()+3,
                                     expected_task=("task","one"), read_artifact=reader.reply)
                    self.assertEqual(stats['exit_code'],0)
                    self.assertEqual(stats['artifact_requests'],1)
                    self.assertEqual(stats['requests'],0)
                    self.assertEqual(stats['executor_requests'],0)
                    complete.assert_not_called()

    def test_artifact_rpc_is_denied_without_parent_handler_or_child_identity(self):
        frame = dict(type="artifact_request",request={})
        for options in ({"expected_task":("task","one")}, {"read_artifact":Mock()}):
            with self.subTest(options=list(options)), self.process(
                    "print("+repr(json.dumps(frame))+",flush=True)") as process:
                with self.assertRaises(WorkerProtocolError):
                    pump(process,Mock(),time.monotonic()+3,**options)

    def test_response_delivery_and_untrusted_completion_claim_are_separate(self):
        source = '''import json,sys
print(json.dumps({"type":"broker_request","request":{"model":"test"}}),flush=True)
response=json.loads(sys.stdin.readline())
assert response=={"type":"broker_response","response":{"status":"completed"}}
print(json.dumps({"session":"main","event":{"type":"done"}}),flush=True)
'''
        complete = Mock(return_value={"status": "completed"})
        with self.process(source) as process:
            result = pump(process, complete, time.monotonic() + 3)
        self.assertTrue(result["worker_claimed_done"])
        self.assertEqual(result["exit_code"], 0)
        complete.assert_called_once_with({"model": "test"})

    def test_invalid_truncated_and_duplicate_frames_never_reach_inference(self):
        frames = [b'{}\n', b'[]\n', b'{"type":"broker_request","type":"broker_request","request":{}}\n',
                  b'{"type":"broker_request","request":{}}', b'x' * (1024 * 1024 + 1)]
        for frame in frames:
            with self.subTest(size=len(frame)):
                # Pass large fixtures through a file rather than an oversized argv.
                with tempfile.NamedTemporaryFile() as fixture:
                    fixture.write(frame)
                    fixture.flush()
                    source = f'import sys; sys.stdout.buffer.write(open({fixture.name!r},"rb").read()); sys.stdout.flush()'
                    complete = Mock()
                    with self.process(source) as process, self.assertRaises(WorkerProtocolError):
                        pump(process, complete, time.monotonic() + 3)
                    complete.assert_not_called()

    def test_invalid_model_is_rejected_by_controller_before_credentials_or_spending(self):
        with tempfile.TemporaryDirectory() as auth, tempfile.TemporaryDirectory() as run:
            broker = Broker(Store(auth), Store(run), "fixed", "low", 1, 1000, 1)
            source = 'print(\'{"type":"broker_request","request":{"model":"different"}}\',flush=True)'
            with patch("broker.current_account") as account:
                with self.process(source) as process, self.assertRaises(AuthError):
                    pump(process, broker.complete, time.monotonic() + 3)
                account.assert_not_called()
            self.assertEqual(broker.usage["requests"], 0)

    def test_stalled_or_cancelled_worker_is_bounded(self):
        for cancelled in (False, True):
            with self.process('import time;time.sleep(10)') as process:
                with self.assertRaises(WorkerProtocolError):
                    pump(process, Mock(), time.monotonic() + .1, lambda: cancelled)


def completion(output):
    return {"status": "completed", "output": output, "usage": {"total_tokens": 7}}


class RustStdioTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("HRNS_TEST_BINARY"), "explicit Rust binary required")
    def test_parent_routes_execution_without_local_fallback_or_false_cleanup(self):
        for cleaned in (True, False):
            with self.subTest(cleaned=cleaned), tempfile.TemporaryDirectory(prefix="hrns-exec-pump-", dir="/tmp") as directory:
                parent = Path(directory)
                root = parent / "workspace"; root.mkdir(mode=0o700)
                config = parent / "config.json"
                config.write_text(json.dumps(dict(broker_stdio=True, executor_stdio=True, model="test", max_retries=0)))
                task = parent / "task.json"
                task.write_text(json.dumps(dict(version=1, id="task", invocation_id="one", objective="Use the isolated executor.",
                                                capabilities=dict(write=True, exec=True))))
                arguments = dict(status="completed" if cleaned else "partial", reason_code="observed", summary="Observed executor result.",
                                 handoff="", changed_paths=[])
                responses = [completion([dict(type="function_call", namespace="hrns", name="exec", call_id="exec-one",
                                               arguments=json.dumps(dict(argv=["sh", "-c", "touch must-not-run-locally"])))]),
                             completion([dict(type="function_call", namespace="hrns", name="finish", call_id="finish-one",
                                               arguments=json.dumps(arguments))])]
                requests = []
                def complete(body):
                    requests.append(body)
                    return responses.pop(0)
                execute = Mock(return_value=dict(exit_code=0, stdout="isolated tool result", stderr="", timed_out=False,
                                                truncated=False, cleanup_confirmed=cleaned))
                process = subprocess.Popen([os.environ["HRNS_TEST_BINARY"], "--root", str(root), "--config", str(config),
                                            "--task", str(task), "--allow-exec", "-p"], stdin=subprocess.PIPE,
                                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, env={"PATH":os.defpath})
                try:
                    stats = pump(process, complete, time.monotonic()+5, expected_task=("task", "one"), execute=execute)
                    self.assertEqual(stats["exit_code"], 0)
                    self.assertEqual(stats["executor_requests"], 1)
                    self.assertEqual(stats["requests"], 2)
                    execute.assert_called_once()
                    self.assertFalse((root / "must-not-run-locally").exists())
                    evidence = stats["task_result"]["effects"][0]
                    self.assertEqual(evidence["outcome"], "returned" if cleaned else "unknown")
                    self.assertTrue(any(item.get("type") == "function_call_output" and
                                        ("isolated tool result" if cleaned else "unconfirmed cleanup") in item.get("output", "")
                                        for item in requests[1]["input"]))
                finally:
                    if process.poll() is None: process.kill()
                    process.communicate(timeout=3)

    @unittest.skipUnless(os.environ.get("HRNS_TEST_BINARY"), "explicit Rust binary required")
    def test_rust_child_result_roundtrips_through_real_parent_pump(self):
        with tempfile.TemporaryDirectory(prefix="hrns-child-pump-", dir="/tmp") as directory:
            parent = Path(directory)
            root = parent / "workspace"; root.mkdir(mode=0o700)
            config = parent / "config.json"
            config.write_text(json.dumps(dict(broker_stdio=True, model="test", max_retries=0)))
            task = parent / "task.json"
            task.write_text(json.dumps(dict(version=1, id="task", invocation_id="one", objective="Inspect only.")))
            result = task_result()
            arguments = dict(status=result["status"], reason_code=result["reason_code"], summary=result["summary"],
                             handoff=result["handoff"], changed_paths=[])
            complete = Mock(return_value=completion([dict(type="function_call", namespace="hrns", name="finish",
                                                         call_id="finish-one", arguments=json.dumps(arguments))]))
            process = subprocess.Popen([os.environ["HRNS_TEST_BINARY"], "--root", str(root),
                                        "--config", str(config), "--task", str(task), "-p"],
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                       env={"PATH":os.defpath})
            try:
                stats = pump(process, complete, time.monotonic()+5, expected_task=("task", "one"))
                self.assertEqual(stats["exit_code"], 0)
                self.assertEqual(stats["task_result"]["status"], "partial")
                self.assertEqual(stats["task_result"]["usage"]["tokens"], 7)
                self.assertFalse((root / ".hrns").exists())
            finally:
                if process.poll() is None: process.kill()
                process.communicate(timeout=3)

    @unittest.skipUnless(os.environ.get("HRNS_TEST_BINARY"), "explicit Rust binary required")
    def test_rust_wait_for_controller_obeys_deadline_and_signal(self):
        for cancel in (False, True):
            with self.subTest(cancel=cancel), tempfile.TemporaryDirectory() as directory:
                parent = Path(directory)
                root = parent / "workspace"
                root.mkdir(mode=0o700)
                config = parent / "config.json"
                config.write_text(json.dumps({"broker_stdio": True, "model": "test", "max_retries": 0,
                                              "http_timeout_secs": 60 if cancel else 1}))
                process = subprocess.Popen([os.environ["HRNS_TEST_BINARY"], "--root", str(root),
                                            "--config", str(config), "--json", "-p", "hello"],
                                           stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                try:
                    while True:
                        line = process.stdout.readline()
                        self.assertTrue(line, "worker stopped before requesting inference")
                        if json.loads(line).get("type") == "broker_request":
                            break
                    if cancel:
                        process.send_signal(signal.SIGTERM)
                    process.wait(timeout=3)
                    self.assertNotEqual(process.returncode, 0)
                    _, stderr = process.communicate(timeout=1)
                    self.assertIn(b"cancelled" if cancel else b"deadline exceeded", stderr)
                finally:
                    if process.poll() is None:
                        process.kill()
                    process.communicate(timeout=3)

    @unittest.skipUnless(os.environ.get("HRNS_TEST_BINARY"), "explicit Rust binary required")
    def test_stdio_cannot_consume_prompt_stdin_or_select_two_transports(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory)
            config = parent / "config.json"
            for change, prompt, error in [({}, [], b"explicit prompt"),
                                          ({"broker_socket": "/unused"}, ["hello"], b"only one broker"),
                                          ({"broker_stdio":False,"executor_stdio":True}, [], b"explicit prompt"),
                                          ({"executor_stdio":True,"executor_socket":"/unused"}, ["hello"], b"only one executor")]:
                config.write_text(json.dumps({"broker_stdio": True, "model": "test"} | change))
                result = subprocess.run([os.environ["HRNS_TEST_BINARY"], "--root", str(parent),
                                         "--config", str(config), "-p", *prompt], input=b"not a broker response",
                                        capture_output=True, timeout=3)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(error, result.stderr)

    @unittest.skipUnless(os.environ.get("HRNS_TEST_BINARY"), "explicit Rust binary required")
    def test_rust_tool_loop_uses_only_stdio_and_preserves_tool_result(self):
        with tempfile.TemporaryDirectory(prefix="hrns-stdio-", dir="/tmp") as directory:
            parent = Path(directory)
            root = parent / "workspace"
            root.mkdir(mode=0o700)
            config = parent / "config.json"
            config.write_text(json.dumps({"broker_stdio": True, "model": "test", "max_retries": 0}))
            responses = [completion([{"type": "function_call", "namespace": "hrns", "name": "write",
                                     "call_id": "write-one", "arguments": json.dumps({"path": "result", "content": "OK"})}]),
                         completion([{"type": "message", "role": "assistant", "content": [
                             {"type": "output_text", "text": "done"}]}])]
            requests = []
            def complete(body):
                requests.append(body)
                return responses.pop(0)
            process = subprocess.Popen([os.environ["HRNS_TEST_BINARY"], "--root", str(root),
                                        "--config", str(config), "--json", "-p", "write result"],
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                       env={"PATH": os.defpath, "HRNS_API_KEY": "unused-canary",
                                            "HRNS_API_KEY_FILE": "/must-not-read"})
            try:
                result = pump(process, complete, time.monotonic() + 5)
                self.assertEqual(result["exit_code"], 0, result)
                self.assertEqual((root / "result").read_text(), "OK")
                self.assertEqual(len(requests), 2)
                self.assertTrue(any(item.get("type") == "function_call_output" for item in requests[1]["input"]))
            finally:
                if process.poll() is None:
                    process.kill()
                process.communicate(timeout=3)


if __name__ == "__main__":
    unittest.main()
