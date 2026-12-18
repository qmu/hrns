"""VM orchestration and text receipts. No VM, sockets, speech or desktop."""
import io
import json
from email.message import Message
from pathlib import Path
import plistlib
import shlex
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from urllib.parse import urlsplit

if __package__:
    from . import vm_bench as vm
else:
    import vm_bench as vm

bench = vm.bench


class TextTrials(unittest.TestCase):
    def test_phrase_goes_directly_to_desktop_and_clocks_use_submission(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            row = dict(bench_version=3, mode="background", input="text", host="vm", scenario="L1-1", seed=456789,
                       locale="ja-JP", phrase="次へを押して", status="fail", clocks_ms=dict.fromkeys(bench.CLOCKS))
            opts = SimpleNamespace(offline=True, drive=False, binary="hrns")
            (base / "ready").write_text("{}")
            (base / "armed").write_bytes(b"checked")
            (base / "state.json").write_text(json.dumps(dict(
                became_active=False, keys=[], presses=["next"], page_index=2)))
            (base / "canary.json").write_text('{"synthetic_events":0,"pasteboard_changed":false}')

            def submit(args, **kwargs):
                self.assertEqual(args[args.index("--desktop-text") + 1], "bundle")
                self.assertEqual(args[args.index("-p") + 1], row["phrase"])
                self.assertNotIn("--voice-file", args)
                self.assertNotIn("HRNS_API_KEY", kwargs["env"])
                self.assertNotIn("voice_target_app", json.loads((base / "config.json").read_text()))
                journal = base / "work/.hrns"
                journal.mkdir()
                step = dict(mode="background", lane="exact", dispatch="ax", ax_reverified=True, action_ms=10)
                (journal / "steps.jsonl").write_text(json.dumps(step) + "\n")
                result = dict(stop_reason="answered", clocks_ns=dict(action=11000000),
                              actor_calls=0, frames_sent=0, log_path=".hrns/steps.jsonl")
                events = [dict(type="user", text=row["phrase"]),
                          dict(type="desktop_text_result", result=json.dumps(result)), dict(type="done")]
                (journal / "main.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))

            with patch.object(bench.subprocess, "Popen") as launch, patch.object(bench, "speech") as speech, \
                    patch.object(bench.time, "clock_gettime_ns", return_value=1000000), \
                    patch.object(bench.subprocess, "run", side_effect=submit):
                bench.trial(base, ("Ladder", "bundle", "Canary"), opts, row, None)
            speech.assert_not_called()
            self.assertEqual(launch.call_args.args[0], ["Canary", base, "--check-access"])
            self.assertTrue(row["success"])
            self.assertIsNone(row["clocks_ms"]["transcript_final"])
            self.assertEqual(row["clocks_ms"]["action"], 10)

    def test_vm_uses_prebuilt_apps_no_git_or_compiler_and_separate_evidence(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(bench, "ROOT", Path(tmp)), \
                patch.object(bench.subprocess, "run", side_effect=AssertionError("unexpected subprocess")), \
                patch.object(bench.sys, "platform", "other"), patch("builtins.print"), \
                patch.object(bench.platform, "platform", return_value="test"):
            binary = Path(tmp) / "hrns"
            binary.touch()
            bench.build_ladder(Path(tmp), False, binary, binary)
            args = ["bench", "--offline", "--text", "--vm-revision", "abc", "--seed", "3",
                    "--binary", str(binary), "--ladder", tmp + "/Ladder.app", "--canary", tmp + "/Canary.app"]
            def skip(base, app, opts, row, voice):
                row.update(status="skip", reason="Screen Recording permission required")
            with patch.object(bench.sys, "argv", args), patch.object(bench, "trial", side_effect=skip):
                bench.main()
                with self.assertRaises(FileExistsError):
                    bench.main()
            evidence = Path(tmp) / "results"
            meta = json.loads((evidence / "conditions.json").read_text())
            rows = [json.loads(p.read_text()) for p in sorted(evidence.glob("run-*.json"))]
            self.assertEqual(len(rows), 24)
            for r in [meta, *rows]:
                self.assertEqual((r["input"], r["host"], r["mode"], r["route"]),
                                 ("text", "vm", "background", "offline"))
            for index, r in enumerate(rows, 1):
                self.assertEqual(r["seed"], bench.trial_seed(3, index))
                self.assertIsNone(r["speech_ms"])
                self.assertIsNone(r["clocks_ms"]["transcript_final"])
            report = (evidence / "README.md").read_text()
            self.assertNotIn("WAV", report)
            self.assertIn("Screen Recording permission required", report)


class Launcher(unittest.TestCase):
    def test_offline_drive_runs_through_launch_services(self):
        opts = SimpleNamespace(offline=True, drive=True, seed=None)
        remote = "/Users/admin/bench/a path"
        self.assertEqual(shlex.split(vm.launch_command(opts, remote, "abc")), [
            *vm.GUI.split(), "open", "-W", "-n", remote + "/BenchRunner.app", "--args",
            vm.PYTHON, "eval/desktop_bench.py", "--text", "--vm-revision", "abc",
            "--binary", "./hrns", "--ladder", "Ladder.app", "--caffeinate", "--offline", "--drive"])

    @patch.object(vm, "wait_gui")
    @patch.object(vm, "command")
    def test_early_exit_before_results_directory_is_preserved(self, command, wait_gui):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def invoke(*cmd, **kwargs):
                if cmd[0] == "git":
                    return SimpleNamespace(stdout="abc")
                if cmd[0] == "scp" and "-r" not in cmd:
                    (root / "runner.stdout").touch()
                    (root / "runner.stderr").write_text("launch failed")
                    (root / "runner.exit").write_text("127\n")
                    # The second scp source, results/*, does not exist yet.
                    raise vm.subprocess.CalledProcessError(1, cmd)

            command.side_effect = invoke
            opts = SimpleNamespace(offline=True, drive=False, seed=0)
            with self.assertRaises(vm.BenchError) as error:
                vm.run_guest(opts, root, root, "hrns-trial-123", "192.0.2.1", [])
            self.assertEqual(error.exception.exit_code, 127)

    def test_requires_runner_files_and_passing_rows_independently(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence = Path(tmp)
            for index in range(len(bench.SCENARIOS) * len(bench.LOCALES)):
                path = evidence / f"run-{index:02d}.json"
                path.write_text('{"status":"pass","input":"text","host":"vm"}')
            for name in ("runner.stdout", "runner.stderr"):
                (evidence / name).write_bytes(b"test output")
            status = evidence / "runner.exit"
            with self.assertRaisesRegex(vm.BenchError, "missing"):
                vm.check_results(evidence)
            for value in (b"", b"0\n1\n", b"256\n", b"\xff"):
                status.write_bytes(value)
                with self.assertRaisesRegex(vm.BenchError, "invalid"):
                    vm.check_results(evidence)
            status.write_text("21\n")
            with self.assertRaisesRegex(vm.BenchError, "exit 21"):
                vm.check_results(evidence)
            status.write_text("0\n")
            vm.check_results(evidence)
            (evidence / "runner.stderr").unlink()
            with self.assertRaisesRegex(vm.BenchError, "missing"):
                vm.check_results(evidence)
            (evidence / "runner.stderr").touch()
            path.write_text('{"status":"skip","input":"text","host":"vm"}')
            with self.assertRaisesRegex(vm.BenchError, "Incomplete"):
                vm.check_results(evidence)


class HostOnlyProxy(unittest.TestCase):
    @patch.object(vm, "LocalProxy")
    @patch.object(vm.subprocess, "Popen")
    @patch.object(vm, "command")
    def test_live_transfer_and_partial_recovery_without_network(self, command, launch, proxy):
        server = proxy.return_value.__enter__.return_value
        server.server_port = 12345
        with tempfile.TemporaryDirectory() as tmp, patch("builtins.print"):
            root = Path(tmp)
            binary = root / "prebuilt"
            binary.write_bytes(b"test")
            config = root / "operator.json"
            config.write_text('{"model":"chat-model","base_url":"https://example.invalid/v1"}')
            args = ["vm_bench", "--live", "--config", str(config), "--seed", "123",
                    "--binary", str(binary), "--ladder", str(binary), "--canary", str(binary)]
            def invoke(*cmd, **kwargs):
                self.assertNotIn("host-only-key", str(cmd))
                self.assertNotIn(config, cmd)
                if cmd[:2] == ("tart", "ip"):
                    return SimpleNamespace(stdout="192.0.2.1")
                if cmd[0] == "git":
                    return SimpleNamespace(stdout="abc")
                if cmd[0] in ("scp", "ssh"):
                    self.assertIn("StrictHostKeyChecking=accept-new", cmd)
                    self.assertTrue(any(str(c).startswith("UserKnownHostsFile=" + tmp) for c in cmd))
                if cmd[0] == "scp" and "-r" in cmd:
                    app, = [p for p in cmd if isinstance(p, Path) and p.name == "BenchRunner.app"]
                    info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
                    self.assertEqual(info["CFBundleIdentifier"], "org.qmu.hrns.BenchRunner")
                    self.assertEqual(info["CFBundleExecutable"], "BenchRunner")
                    command.assert_any_call("codesign", "--force", "--sign", "-", app)
                    guest, = [p for p in cmd if isinstance(p, Path) and p.name == "guest.json"]
                    self.assertEqual(json.loads(guest.read_text()), {
                        "model": "chat-model", "base_url": "http://127.0.0.1:12345/dummy"})
                if cmd[0] == "ssh" and "--text" in cmd[-1]:
                    self.assertTrue(cmd[-1].startswith(vm.GUI + " open -W -n "))
                    self.assertIn("/BenchRunner.app --args " + vm.PYTHON, cmd[-1])
                    self.assertIn("--live --config guest.json --canary Canary.app", cmd[-1])
                    self.assertIn("--seed 123", cmd[-1])
                    self.assertIn("-R", cmd)
                    self.assertIn("127.0.0.1:12345:127.0.0.1:12345", cmd)
                    raise RuntimeError("interrupted")
            command.side_effect = invoke
            with patch.object(vm, "ROOT", root), patch.object(vm, "stage", wraps=vm.stage) as stage, \
                    patch.object(vm, "host_key", return_value="host-only-key"), \
                    patch.object(vm.sys, "argv", args), patch.object(vm.secrets, "token_hex", return_value="dummy"):
                # Use real stage sources while directing evidence to the temporary tree.
                (root / "eval").mkdir()
                for name in ("desktop_bench.py", "native_tui", "vm_guest"):
                    (root / "eval" / name).symlink_to(bench.ROOT / "eval" / name)
                with self.assertRaisesRegex(RuntimeError, "interrupted"):
                    vm.main()
                stage.assert_called_once()
            copy, stop, delete = command.call_args_list[-3:]
            self.assertEqual(copy.args[0], "scp")
            self.assertTrue(copy.args[-3].endswith("/runner.*"))
            self.assertTrue(copy.args[-2].endswith("/results/*"))
            self.assertEqual(stop.args[:2], ("tart", "stop"))
            self.assertEqual(delete.args[:2], ("tart", "delete"))
            server.shutdown.assert_called_once()

    def test_rejects_native_routes_and_credential_fields(self):
        config = dict(model="chat-model", base_url="https://example.invalid/v1")
        url, guest = vm.live_config(config, "private-value")
        self.assertEqual(url.hostname, "example.invalid")
        self.assertEqual(guest, dict(model="chat-model"))
        for change in [dict(api_key="secret"), dict(model_options=dict(headers={"Authorization": "secret"})),
                       dict(base_url="http://example.invalid"), dict(base_url="https://user@example.invalid"),
                       dict(model="private-value"), dict(desktop_decider="clef-2"), dict(desktop_decider="jev"),
                       dict(elastic=dict(decision=dict(models={"clef-2": "cloudflare"})))]:
            with self.assertRaises(vm.BenchError):
                vm.live_config(dict(config, **change), "private-value")

    @patch.object(vm.http.client, "HTTPSConnection")
    def test_forward_only_fixed_post_replace_auth_and_filter_echo(self, connect):
        handler = object.__new__(vm.Proxy)
        handler.server = SimpleNamespace(key="host-only", route="/dummy/chat/completions", models={"model"},
                                         upstream=urlsplit("https://example.invalid/api/v1"))
        handler.connection = Mock()
        handler.headers = Message()
        handler.headers["Authorization"] = "Bearer dummy"
        handler.headers["Cookie"] = "guest"
        body = b'{"model":"model","stream":true}'
        handler.headers["Content-Length"] = str(len(body))
        handler.rfile = io.BytesIO(body)
        handler.wfile = io.BytesIO()
        handler.send_response = Mock()
        handler.send_error = Mock()
        handler.send_header = Mock()
        handler.end_headers = Mock()
        handler.path = "/wrong/chat/completions"
        handler.do_POST()
        connect.assert_not_called()
        handler.path = handler.server.route
        response = connect.return_value.getresponse.return_value
        response.status = 200
        response.headers.get_content_type.return_value = "text/event-stream"
        response.getheader.return_value = "identity"
        response.readline.side_effect = [b"data: hello\n", b"\n", b"data: host-only\n", b""]
        handler.do_POST()
        connect.return_value.request.assert_called_once_with(
            "POST", "/api/v1/chat/completions", body,
            {"Authorization": "Bearer host-only", "Content-Type": "application/json", "Accept-Encoding": "identity"})
        self.assertEqual(handler.wfile.getvalue(), b"data: hello\n\n")
        connect.return_value.close.assert_called_once()

    @patch.object(vm.subprocess, "Popen")
    @patch.object(vm, "command")
    def test_clone_only_cleanup_even_when_stop_fails(self, command, launch):
        command.side_effect = [None, SimpleNamespace(stdout="192.0.2.1"), OSError("stop"), None]
        with self.assertRaisesRegex(OSError, "stop"):
            with vm.trial_vm("hrns-trial-123") as ip:
                self.assertEqual(ip, "192.0.2.1")
                raise RuntimeError("guest failed")
        self.assertEqual([call.args[1] for call in command.call_args_list], ["clone", "ip", "stop", "delete"])
        self.assertEqual(command.call_args_list[0].args[2], "hrns-bench")
        for call in command.call_args_list:
            self.assertEqual(call.args[-1], "hrns-trial-123")
        self.assertIn("--no-graphics", launch.call_args.args[0])
        launch.return_value.wait.assert_called_once()


if __name__ == "__main__":
    unittest.main()
