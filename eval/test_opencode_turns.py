import json
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from baseline_probe import fresh_completion, native_compactions, export_opencode
from opencode_turns import Turns


def snapshot(user, assistant, prompt):
    return {"info": {"id": "ses_test"}, "messages": [
        {"type": "user", "id": user, "text": prompt},
        {"type": "assistant", "id": assistant, "finish": "stop", "time": {"completed": 100}}]}


class FreshnessTests(unittest.TestCase):
    def test_both_public_and_private_exports_use_the_same_wrapper(self):
        with tempfile.TemporaryDirectory() as name:
            directory = Path(name)
            data = snapshot('u', 'a', 'prompt')
            completed = subprocess.CompletedProcess([], 0, json.dumps(data).encode(), b'')
            wrap = lambda command: ['/trusted/sandbox', *command]
            with patch('baseline_probe.capture', return_value=completed) as capture:
                result = export_opencode(Path('/client'), directory, {}, [{'sessionID': 'ses_test'}],
                                         directory, expected_prompt='prompt', command_wrapper=wrap)
            self.assertTrue(result['completion_record_verified'])
            self.assertEqual(capture.call_count, 2)
            for call in capture.call_args_list:
                self.assertEqual(call.args[0][:2], ['/trusted/sandbox', '/client'])

    def test_old_completion_other_prompt_duplicate_ids_and_unfinished_turn_are_not_fresh(self):
        data = snapshot("user_one", "assistant_one", "first")
        self.assertTrue(fresh_completion(data, "first")["completion_record_verified"])
        self.assertFalse(fresh_completion(data, "first", ["user_one", "assistant_one"])["completion_record_verified"])
        self.assertFalse(fresh_completion(data, "second")["completion_record_verified"])
        quoted = snapshot("u", "a", json.dumps("first requirement"))
        self.assertFalse(fresh_completion(quoted, "first requirement")["completion_record_verified"])
        quoted["messages"][0]["text"] += " extra instructions"
        self.assertFalse(fresh_completion(quoted, "first requirement")["completion_record_verified"])
        self.assertFalse(fresh_completion([], "first")["completion_record_verified"])
        for extra in [dict(data["messages"][1]), {"type": "user", "id": "user_two", "text": "second"},
                      {"type": "assistant", "id": "assistant_two", "finish": "tool-calls"}]:
            with self.subTest(extra=extra):
                self.assertFalse(fresh_completion({"messages": data["messages"] + [extra]}, "first")["completion_record_verified"])

    def test_only_completed_compaction_records_count_not_progress_or_usage(self):
        message = {"type": "compaction", "id": "compact_one", "status": "completed", "reason": "auto",
                   "summary": "retained constraints", "time": {"created": 100}, "tokens": {"input": 10000}}
        result = native_compactions({"messages": [message, message, message | {"id": "running", "status": "running"},
                                                  message | {"id": "failed", "status": "failed"},
                                                  message | {"id": "bad_time", "time": {"created": True}}]})
        self.assertEqual(result["count"], 1)
        self.assertFalse(result["size_reduction_measured"])

    def test_export_refuses_cross_session_payload(self):
        with tempfile.TemporaryDirectory() as directory:
            data = snapshot("u", "a", "prompt")
            data["info"]["id"] = "ses_other"
            with patch("baseline_probe.capture", return_value=subprocess.CompletedProcess([], 0, json.dumps(data).encode())):
                result = export_opencode(Path("/client"), Path(directory), {}, [{"sessionID": "ses_test"}], Path(directory),
                                         expected_prompt="prompt")
            self.assertFalse(result["completion_record_verified"])


class TurnTests(unittest.TestCase):
    def test_restricted_session_failure_never_falls_back_to_client_inference(self):
        rules=[dict(action='*',resource='*',effect='deny')]
        with tempfile.TemporaryDirectory() as temporary, patch('opencode_server.private_create_session',side_effect=ValueError('changed permissions')) as create, patch('opencode_turns.capture') as capture:
            directory=Path(temporary)
            with self.assertRaisesRegex(ValueError,'changed permissions'):
                Turns(['/client','run','prompt'],Path('/client'),directory,{},directory,
                      'http://127.0.0.1:1234',time.monotonic()+5,initial_permissions=rules)
            create.assert_called_once();capture.assert_not_called()

    def test_next_turn_reuses_exact_session_and_rejects_replayed_export(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            turns = Turns(["/client", "run", "--server", "http://127.0.0.1:9", "initial"], Path("/client"),
                          directory, {}, directory, "http://127.0.0.1:9", time.monotonic() + 20)
            data = snapshot("user_one", "assistant_one", "first")
            def export(binary, root, environment, parsed, path, server, **options):
                result = fresh_completion(data, options["expected_prompt"], options["previous_ids"])
                return result | {"session_id": "ses_test", "native_compaction": native_compactions(data)}
            process = subprocess.CompletedProcess([], 0, b'{"sessionID":"ses_test"}\n', b"")
            with patch("opencode_turns.capture", return_value=process) as capture, patch("opencode_turns.export_opencode", side_effect=export):
                self.assertEqual(turns.invoke("first", 0, 10)["outcome"], "completed")
                self.assertEqual(turns.invoke("second", 1, 10)["outcome"], "crash")
                command = capture.call_args_list[1].args[0]
                self.assertEqual(command[command.index("--session")+1], "ses_test")
                self.assertEqual(capture.call_args_list[1].kwargs["input_data"], b"second")
                self.assertNotIn("second", command)
                self.assertNotIn("--continue", command)
            self.assertEqual(json.loads((directory / "turn-1/turn-report.json").read_text())["outcome"], "crash")


if __name__ == "__main__":
    unittest.main()
