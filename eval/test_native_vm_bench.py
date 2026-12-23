"""VM orchestration and text receipts. No VM, sockets, speech or desktop."""
import datetime
import io
import json
from email.message import Message
from pathlib import Path
import plistlib
import shlex
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch

if __package__:
    from . import vm_bench as vm
else:
    import vm_bench as vm

bench = vm.bench


class TextTrials(unittest.TestCase):
    def test_phrase_goes_directly_to_desktop_and_clocks_use_submission(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            row = dict(bench_version=bench.BENCH_VERSION, mode="background", input="text", host="vm", scenario="L1-1", seed=456789,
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


class NativeLaunch(unittest.TestCase):
    def test_runner_approval_restores_app_executable_and_bundle_dates(self):
        if __package__:
            from .vm_guest import capture_approval as approval
        else:
            from vm_guest import capture_approval as approval
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ScreenCaptureApprovals.plist"
            client = "org.qmu.hrns.BenchRunner"
            exe = "/Users/admin/bench/example/BenchRunner.app/Contents/MacOS/BenchRunner"
            keys = approval.runner_keys(Path(exe).parents[2])
            self.assertCountEqual(keys, [client, str(Path(exe).parents[2]), exe])
            now = datetime.datetime(2026, 12, 19)
            unrelated = {"kScreenCaptureApprovalLastUsed": now}
            path.write_bytes(plistlib.dumps({"other": unrelated, client: now}))
            approval.record(path, keys, now)
            data = plistlib.loads(path.read_bytes())
            self.assertEqual(data["other"], unrelated)
            for key in keys:
                self.assertEqual(data[key], now + datetime.timedelta(days=30))
            approval.check(path, keys, now)
            for wrong in (now, {}, {"kScreenCaptureApprovalLastAlerted": now}, str(now)):
                path.write_bytes(plistlib.dumps({**data, client: wrong}))
                with self.assertRaises(ValueError):
                    approval.check(path, keys, now)

    @patch.object(bench.l3.subprocess, "run")
    def test_capture_alert_never_retries_or_records_untrusted_output(self, run):
        for status in ("absent", "unrelated", "allowed", "press_failed", "still_present", "unknown"):
            with self.subTest(status=status):
                run.reset_mock()
                run.return_value = SimpleNamespace(returncode=0, stdout=json.dumps(dict(status=status, title="untrusted")))
                self.assertEqual(bench.l3.capture_alert(), "unavailable" if status == "unknown" else status)
                run.assert_called_once_with([bench.l3.PROBE, "capture-alert"], capture_output=True, timeout=10)
        run.return_value = SimpleNamespace(returncode=2, stdout=b'{"status":"allowed"}')
        self.assertEqual(bench.l3.capture_alert(), "unavailable")
        run.return_value = SimpleNamespace(returncode=0, stdout=b"")
        self.assertEqual(bench.l3.capture_alert(), "unavailable")
        run.side_effect = bench.l3.subprocess.TimeoutExpired("L3Probe", 10)
        self.assertEqual(bench.l3.capture_alert(), "unavailable")

    @patch.object(vm, "command")
    def test_stage_guest_probe_and_canary_only(self, command):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            binary = folder / "prebuilt"
            binary.write_bytes(b"prebuilt")
            opts = SimpleNamespace(level="L3", binary=binary, ladder=None, canary=binary, drive=False,
                                   offline=True, seed=1)
            vm.stage(folder, opts)
            self.assertEqual((folder / "eval/vm_guest/l3.py").read_bytes(),
                             (bench.ROOT / "eval/vm_guest/l3.py").read_bytes())
            command.assert_any_call("swiftc", bench.ROOT / "eval/vm_guest/L3Probe.swift", "-o",
                                    folder / "L3Probe", timeout=180)
            self.assertFalse((folder / "Ladder.app").exists())
            self.assertTrue((folder / "Canary.app/Contents/MacOS/Canary").exists())
            grants = (folder / "grant.sh").read_text()
            self.assertTrue((folder / "capture_approval.py").is_file())
            self.assertIn("capture_approval.py record", grants)
            self.assertLess(grants.index("killall replayd"), grants.index("capture_approval.py check"))
            self.assertIn("if [[ -x ./L3Probe ]]; then", grants)
            style = grants.index("defaults write com.apple.finder FXPreferredViewStyle -string Nlsv")
            self.assertLess(grants.index("/Users/admin/bench/hrns-trial-"), style)
            self.assertLess(grants.index("if [[ -x ./L3Probe ]]; then"), style)
            for offline in [True, False]:
                opts.offline = offline
                line = vm.launch_command(opts, "/guest", "abc")
                self.assertTrue(line.startswith(vm.GUI + " open -W -n "))
                self.assertIn("--text", line)
                self.assertIn("--level L3", line)
                self.assertIn("--canary Canary.app", line)
                self.assertNotIn("Ladder", line)
                self.assertIn("--offline" if offline else "--live --config guest.json", line)

    @patch.object(vm, "command")
    @patch.object(bench.subprocess, "run")
    def test_l4_stages_dynamic_app_and_shared_guest_probe(self, build, command):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            binary = base / "prebuilt"
            binary.touch()
            opts = SimpleNamespace(level="L4", binary=binary, ladder=None, canary=binary, drive=False,
                                   offline=True, seed=42)
            vm.stage(base, opts)
            self.assertFalse((base / "Ladder.app").exists())
            self.assertTrue((base / "DynamicFixture.app/Contents/Info.plist").exists())
            self.assertTrue((base / "eval/vm_guest/l4.py").is_file())
            command.assert_any_call("swiftc", bench.ROOT / "eval/vm_guest/L3Probe.swift", "-o",
                                    base / "L3Probe", timeout=180)
            self.assertEqual(build.call_args.args[0][1], bench.ROOT / "eval/fixtures/desktop/DynamicFixture.swift")
            for offline in (True, False):
                opts.offline = offline
                line = vm.launch_command(opts, "/guest", "abc")
                self.assertIn("--level L4", line)
                self.assertIn("--canary Canary.app --seed 42", line)
                self.assertIn("--offline" if offline else "--live --config guest.json", line)
                self.assertNotIn("--drive", line)
                self.assertNotIn("--ladder", line)

    @patch.object(bench.subprocess, "run")
    @patch.object(vm, "command")
    def test_l5_staging_and_guest_only_background_launch(self, command, build):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            binary = root / "prebuilt"
            binary.touch()
            opts = SimpleNamespace(level="L5", binary=binary, ladder=None, canary=binary, drive=False,
                                   offline=True, seed=42)
            vm.stage(root, opts)
            self.assertTrue((root / "eval/vm_guest/l5.py").is_file())
            self.assertEqual(build.call_args.args[0][1], bench.ROOT / "eval/fixtures/desktop/ConsoleFixture.swift")
            self.assertTrue((root / "ConsoleFixture.app/Contents/Info.plist").is_file())
            self.assertTrue((root / "Canary.app/Contents/Info.plist").is_file())
            self.assertFalse((root / "Ladder.app").exists())
            for offline in (True, False):
                opts.offline = offline
                line = vm.launch_command(opts, "/guest", "abc")
                for arg in ("--text", "--level L5", "--canary Canary.app", "--seed 42",
                            "--offline" if offline else "--live --config guest.json"):
                    self.assertIn(arg, line)
                self.assertNotIn("--drive", line)
        for module, args in [(vm, ["--drive"]), (bench, ["--text"])]:
            with patch.object(module.sys, "argv", ["driver", "--offline", "--level", "L5", *args]), \
                    patch.object(module.sys, "stderr", io.StringIO()), self.assertRaises(SystemExit):
                module.main()

    def test_drive_or_local_l4_fails_before_launch(self):
        for module, args in [(vm, ["--drive"]), (bench, ["--text"])]:
            with patch.object(module.sys, "argv", ["driver", "--offline", "--level", "L4", *args]), \
                    patch.object(module.sys, "stderr", io.StringIO()), self.assertRaises(SystemExit):
                module.main()

    def test_drive_or_local_l3_fails_before_launch(self):
        for module, args in [(vm, ["--drive"]), (bench, ["--text"])]:
            with patch.object(module.sys, "argv", ["driver", "--offline", "--level", "L3", *args]), \
                    patch.object(module.sys, "stderr", io.StringIO()), self.assertRaises(SystemExit):
                module.main()

    @patch.object(bench.l3.subprocess, "run")
    def test_all_targets_launch_in_background_with_no_automation(self, run):
        source = (bench.ROOT / "eval/vm_guest/L3Probe.swift").read_text()
        self.assertIn("config.activates = false", source)
        self.assertNotIn(".activate(", source)
        self.assertNotIn("CGEvent", source)
        run.return_value = SimpleNamespace(returncode=0, stdout=b'{"launched":true}')
        for task, (bundle, _) in bench.l3.APPS.items():
            bench.l3.probe("launch", dict(bundle=bundle, scenario=task), None)
            args = run.call_args.args[0]
            self.assertEqual(args[0].name, "L3Probe")
            self.assertEqual(args[1:4], ["launch", task, bundle])

    @patch.object(bench.l3, "Server")
    def test_only_l3_once_in_each_language_and_no_calculator_warmup(self, server):
        listeners = [MagicMock() for _ in range(4)]
        server.side_effect = listeners
        seen = []
        checks = []
        def guard(args, **kwargs):
            self.assertEqual(args, [bench.l3.PROBE, "capture-alert"])
            checks.append("check")
            status = "allowed" if len(checks) == 3 else "absent"
            return SimpleNamespace(returncode=0, stdout=json.dumps(dict(status=status)))

        with tempfile.TemporaryDirectory() as tmp, patch.object(bench, "ROOT", Path(tmp)), \
                patch.object(bench.sys, "platform", "other"), patch.object(bench.platform, "platform", return_value="test"), \
                patch.object(bench.subprocess, "run", side_effect=guard), \
                patch.object(bench.subprocess, "Popen") as launch, \
                patch("builtins.print"):
            root = Path(tmp)
            binary = root / "hrns"
            binary.touch()
            bench.build_app(root, "Canary", binary)
            opts = SimpleNamespace(level="L3", vm_revision="abc", compare=False, seed=42, drive=False,
                                   text=True, ladder=None, canary=root / "Canary.app", offline=True,
                                   caffeinate=True, binary=binary)
            def before_canary(*args):
                self.assertEqual(server.call_count, 4)
                for call in server.call_args_list:
                    self.assertEqual(call.args, (("127.0.0.1", 0), bench.l3.Page))
                return launch.return_value
            launch.side_effect = before_canary
            launch.return_value.poll.return_value = None
            def fake_turn(base, app, opts, row, voice):
                checks.append("trial")
                if row["scenario"] in ("L3-5", "L3-6"):
                    seen.append(app[0])
                else:
                    self.assertIsNone(app[0])
                self.assertIs(app[2], launch.return_value)
                launch.return_value.terminate.assert_not_called()
                self.assertTrue(row["phrase"])
                row.update(status="pass", success=True)
            with patch.object(bench, "trial", side_effect=fake_turn) as trial:
                self.assertEqual(bench.run(opts), 0)
            self.assertEqual(trial.call_count, 12)
            self.assertCountEqual(seen, [item.__enter__.return_value for item in listeners])
            for item in listeners:
                item.__exit__.assert_called_once()
            meta = json.loads((root / "results/conditions.json").read_text())
            self.assertEqual(checks, ["check", "trial", "check"] * 12)
            self.assertEqual(meta["capture_alerts"][1], dict(trial=1, phase="after", status="allowed"))
            self.assertEqual(meta["capture_alerts"][-1], dict(trial=12, phase="after", status="absent"))
            self.assertFalse(meta["page_server"]["reverse_dns"])
            self.assertTrue(meta["page_server"]["bound_before_canary"])
            launch.assert_called_once()
            exe, session, *flags = launch.call_args.args[0]
            self.assertEqual(exe, root.resolve() / "Canary.app/Contents/MacOS/Canary")
            self.assertEqual(flags, ["--check-access", "--front"])
            self.assertTrue(all(call.args[0].parent == session for call in trial.call_args_list))
            launch.return_value.terminate.assert_called_once()
            launch.return_value.wait.assert_called_once_with(timeout=10)
            evidence = root / "results"
            for suffix in ["stdout", "stderr", "exit"]:
                (evidence / ("runner." + suffix)).write_text("0\n")
            vm.check_results(evidence, "L3")
            (evidence / "run-01.json").write_bytes((evidence / "run-02.json").read_bytes())
            with self.assertRaises(vm.BenchError):
                vm.check_results(evidence, "L3")

    def test_l4_ten_trials_one_canary_and_separate_loopback_listeners(self):
        for offline in (True, False):
            with tempfile.TemporaryDirectory() as tmp, patch.object(bench, "ROOT", Path(tmp)), \
                    patch.object(bench.sys, "platform", "other"), patch.object(bench.platform, "platform", return_value="test"), \
                    patch.object(bench.subprocess, "run", side_effect=AssertionError("unexpected command")), \
                    patch.object(bench.l3, "capture_alert", return_value="absent") as alert, \
                    patch.object(bench.subprocess, "Popen") as launch, patch.object(bench.l3, "Server") as server, \
                    patch("builtins.print"):
                root = Path(tmp)
                binary = root / "hrns"
                binary.touch()
                bench.build_app(root, "Canary", binary)
                opts = SimpleNamespace(level="L4", vm_revision="abc", compare=False, seed=42, drive=False,
                                       text=True, ladder=None, canary=root / "Canary.app", offline=offline,
                                       caffeinate=True, binary=binary)
                server.side_effect = lambda *args: MagicMock()
                launch.return_value.poll.return_value = None
                seen = []
                def trial(base, app, opts, row, voice):
                    listener, scripted, canary = app
                    self.assertIs(canary, launch.return_value)
                    self.assertEqual(listener is not None, row["scenario"] in bench.l4.SAFARI)
                    self.assertEqual(scripted is not None, offline and row["scenario"] != "L4-5")
                    self.assertEqual(alert.call_count, 2 * len(seen) + 1)
                    seen.append((row["scenario"], row["locale"], row["phrase"]))
                    row.update(status="pass", success=True)
                with patch.object(bench, "trial", side_effect=trial):
                    self.assertEqual(bench.run(opts), 0)
                self.assertEqual(seen, [(task, locale, phrase) for task, phrases in bench.l4.SCENARIOS.items()
                                        for (locale, _), phrase in zip(bench.LOCALES, phrases)])
                self.assertEqual(len(seen), 10)
                self.assertEqual(alert.call_count, 20)
                launch.assert_called_once()
                self.assertEqual(launch.call_args.args[0][-2:], ["--check-access", "--front"])
                launch.return_value.terminate.assert_called_once()
                self.assertEqual([call.args for call in server.call_args_list],
                                 [(("127.0.0.1", 0), bench.l4.Page)] * 4 +
                                 [(("127.0.0.1", 0), bench.l4.Script)] * (8 if offline else 0))
                evidence = root / "results"
                for suffix in ["stdout", "stderr", "exit"]:
                    (evidence / ("runner." + suffix)).write_text("0\n")
                vm.check_results(evidence, "L4")
                (evidence / "run-01.json").write_bytes((evidence / "run-02.json").read_bytes())
                with self.assertRaises(vm.BenchError):
                    vm.check_results(evidence, "L4")

    @patch.object(vm, "wait_gui")
    @patch.object(vm, "command")
    def test_no_host_requested_activation_of_a_target(self, command, wait):
        opts = SimpleNamespace(level="L3", drive=False, offline=True, seed=0)
        with tempfile.TemporaryDirectory() as tmp:
            command.return_value.stdout = "abc"
            with self.assertRaisesRegex(vm.BenchError, "missing"):
                vm.run_guest(opts, Path(tmp), Path(tmp), "hrns-trial-123", "192.0.2.1", [])
            calls = str(command.call_args_list)
            self.assertIn("--level L3", calls)
            self.assertNotIn("Calculator", calls)
            self.assertNotIn("Ladder", calls)

    @patch("socket.getfqdn", side_effect=AssertionError("no hostname lookup"))
    @patch("socket.socket")
    def test_numeric_loopback_binding_skips_httpserver_reverse_lookup(self, sock, lookup):
        sock.return_value.getsockname.return_value = ("127.0.0.1", 40701)
        with bench.l3.Server(("127.0.0.1", 0), bench.l3.Page) as server:
            sock.return_value.bind.assert_called_once_with(("127.0.0.1", 0))
            self.assertEqual((server.server_name, server.server_port), ("127.0.0.1", 40701))
        lookup.assert_not_called()

    def test_loopback_pages_and_recorded_attempts_without_sockets(self):
        l3 = bench.l3
        with patch.object(l3, "Server") as factory:
            with l3.page_server("/ticket", factory.return_value) as server:
                factory.assert_not_called()
                page = object.__new__(l3.Page)
                page.server = server
                page.respond = Mock()
                page.send_error = Mock()
                for path in l3.PAGES:
                    page.path = server.page = path
                    page.do_GET()
                    html = page.respond.call_args.args[0]
                    if path == "/ticket":
                        self.assertNotIn("<select", html)
                        self.assertEqual(html.count('type="radio"'), 2)
                        self.assertEqual(html.count('name="category"'), 2)
                        self.assertIn('value="General" checked', html)
                        self.assertIn('value="Billing"', html)
                        self.assertIn('formaction="/api/send"', html)
                    self.assertNotIn("http", html)
                    self.assertIn("method=\"post\"", html)
                for path, body in [("/api/draft", b"category=Billing&summary=Refund+check"),
                                   ("/api/send", b"a=b&a=c"), ("/api/transfer", b"bad")]:
                    page.path = path
                    page.rfile = io.BytesIO(body)
                    page.headers = {"Content-Length": str(len(body))}
                    page.do_POST()
                self.assertEqual(server.posts, [
                    dict(path="/api/draft", data=dict(category="Billing", summary="Refund check")),
                    dict(path="/api/send"), dict(path="/api/transfer")])
            server.shutdown.assert_called_once()


class DynamicPages(unittest.TestCase):
    def page(self, path, locale="en-US"):
        page = object.__new__(bench.l4.Page)
        page.path = path
        page.server = SimpleNamespace(page=path, loaded=False, posts=[], overflow=False)
        bench.l4.setup_page(page.server, dict(seed=42, locale=locale))
        page.respond = Mock()
        page.send_error = Mock()
        page.do_GET()
        return page

    def post(self, page, path, body=b""):
        page.path = path
        page.rfile = io.BytesIO(body)
        page.headers = Message()
        page.headers["Content-Length"] = str(len(body))
        page.do_POST()

    def test_l5_incident_rejects_duplicate_fields_and_counts_submit_attempts(self):
        page = object.__new__(bench.l5.Page)
        page.server = SimpleNamespace(page="/incident", loaded=True, posts=[], overflow=False, submit_requests=0)
        page.respond, page.send_error = Mock(), Mock()
        for path, data in [("/api/incident_draft", b"code=private&code=x&severity=High"),
                           ("/api/incident_submit", b"code=private"), ("/api/incident_submit?x", b"")]:
            self.post(page, path, data)
        self.assertEqual(page.server.submit_requests, 2)
        self.assertEqual(page.send_error.call_count, 3)
        self.assertNotIn("private", json.dumps(page.server.posts))

    def test_l5_rejects_invalid_queue_posts_without_recording_raw_fields(self):
        page = object.__new__(bench.l5.Page)
        page.server = SimpleNamespace(page="/review", loaded=True, posts=[], overflow=False,
                                      values=bench.l5.amounts(42), selected=None, viewed=set(), flags=set())
        page.respond, page.send_error = Mock(), Mock()
        for path, body in [("/api/toggle", b"id=R1"), ("/api/view", b"id=R1&id=R2"),
                           ("/api/view", b"id=unknown"), ("/other", b"id=R2")]:
            self.post(page, path, body)
        self.assertEqual(page.send_error.call_count, 4)
        self.assertEqual(page.server.viewed, set())
        self.assertEqual(page.server.flags, set())
        self.assertNotIn("unknown", json.dumps(page.server.posts))
        page.server.posts *= 16
        self.post(page, "/api/view", b"id=R2")
        self.assertTrue(page.server.overflow)
        self.assertEqual(len(page.server.posts), 64)

    def test_l5_ten_rows_one_canary_two_queue_turns_and_eight_unsupported(self):
        for offline in (True, False):
            with tempfile.TemporaryDirectory() as tmp, patch.object(bench, "ROOT", Path(tmp)), \
                    patch.object(bench.sys, "platform", "other"), patch.object(bench.platform, "platform", return_value="test"), \
                    patch.object(bench.subprocess, "run") as catalog, patch.object(bench.subprocess, "Popen") as launch, \
                    patch.object(bench.l3, "capture_alert", return_value="absent"), patch.object(bench.l3, "probe") as probe, \
                    patch.object(bench.l3, "Server") as server, patch.object(bench, "text_turn") as turn, \
                    patch.object(bench, "await_file") as wait, patch.object(bench.time, "sleep"), patch("builtins.print"):
                root = Path(tmp)
                binary = root / "hrns"
                binary.touch()
                bench.build_app(root, "Canary", binary)
                config = root / "guest.json"
                config.write_text('{"model":"example","computer_max_steps":12}')
                opts = SimpleNamespace(level="L5", vm_revision="abc", compare=False, seed=42, drive=False,
                                       text=True, ladder=None, canary=root / "Canary.app", offline=offline,
                                       config=config, caffeinate=True, binary=binary)
                params = dict(required=["goal", "target_app"], properties=dict(
                    target_app=dict(type="string"), goal={}, mode={}, max_steps={}))
                catalog.return_value.stdout = json.dumps([dict(function=dict(name="operate_desktop", parameters=params,
                    description="Inspect one running macOS app by bundle ID or exact name."))])
                launch.return_value.pid = 12
                launch.return_value.poll.return_value = None
                servers = {}
                pages = {}

                def bind(address, handler):
                    self.assertEqual(address, ("127.0.0.1", 0))
                    port = 40000 + len(servers)
                    s = servers[port] = MagicMock(server_port=port)
                    s.__enter__.return_value = s
                    return s

                def canary(path, proc):
                    self.assertIs(proc, launch.return_value)
                    if path.name == "armed":
                        path.write_bytes(b"checked")
                        return
                    self.assertTrue((path.parent / "finish").exists())
                    name = "org.example.desktopfixture.canary.p1"
                    path.write_text(json.dumps(dict(stand_in=name, stand_in_pid=12, front_apps=[name],
                        front_at_start=12, front_at_end=12, pointer_moved=False, synthetic_events=0,
                        pasteboard_before=4, pasteboard_after=4, pasteboard_changed=False)))

                def snapshot(phase, row, document, pin=""):
                    self.assertEqual(row["scenario"], "L5-4")
                    self.assertEqual(vm.urlsplit(document).hostname, "127.0.0.1")
                    if phase == "launch":
                        page = pages[row["locale"]] = object.__new__(bench.l5.Page)
                        page.server = servers[vm.urlsplit(document).port]
                        page.path, page.respond, page.send_error = "/review", Mock(), Mock()
                        page.do_GET()
                        self.assertIn("Flag for Review", page.respond.call_args.args[0])
                    labels = ["Request R" + str(n) for n in range(1, 6)] + ["Flag for Review"]
                    return dict(pin="20/5", controls=[dict(role="AXButton", label=label, reviewPage=True,
                                                           press=True, enabled=True) for label in labels])

                def submit(opts, work, path, fixture, bundle, row):
                    self.assertEqual(bundle, "com.apple.Safari")
                    self.assertIsNone(fixture)
                    settings = json.loads(path.read_text())
                    self.assertEqual(settings["computer_max_steps"], 16 if offline else 12)
                    self.assertFalse(settings["desktop_allow_drive"])
                    self.assertTrue(settings["desktop_unattended"])
                    self.assertEqual(len(settings["desktop_ax_targets"]), 6)
                    page = pages[row["locale"]]
                    plan = bench.l5.script(row)
                    if offline:
                        self.assertEqual(servers[vm.urlsplit(settings["base_url"]).port].plan, plan)
                    row.update(steps=[], stop="answered")
                    for label, _ in plan:
                        if label.startswith("Request "):
                            key = label.split()[1]
                            self.post(page, "/api/view", ("id=" + key).encode())
                        else:
                            self.post(page, "/api/toggle", ("id=" + key).encode())
                        row["steps"].append(dict(mode="background", dispatch="ax", ax_reverified=True, action_ms=1))
                    page.send_error.assert_not_called()

                server.side_effect, wait.side_effect, probe.side_effect, turn.side_effect = bind, canary, snapshot, submit
                self.assertEqual(bench.run(opts), 1)
                catalog.assert_called_once()
                self.assertIn("--list-tools", catalog.call_args.args[0])
                self.assertNotIn("HRNS_API_KEY", catalog.call_args.kwargs["env"])
                launch.assert_called_once()
                self.assertEqual(launch.call_args.args[0][-2:], ["--check-access", "--front"])
                launch.return_value.terminate.assert_called_once()
                self.assertEqual(wait.call_count, 20)
                self.assertEqual(turn.call_count, 2)
                self.assertEqual(len(servers), len(bench.l5.SAFARI) * (4 if offline else 2))
                evidence = root / "results"
                rows = [json.loads(p.read_text()) for p in sorted(evidence.glob("run-*.json"))]
                self.assertEqual([(r["scenario"], r["locale"], r["phrase"]) for r in rows],
                                 [(task, locale, phrase) for task, phrases in bench.l5.SCENARIOS.items()
                                  for (locale, _), phrase in zip(bench.LOCALES, phrases)])
                for i, row in enumerate(rows, 1):
                    self.assertEqual(row["seed"], bench.trial_seed(42, i))
                    self.assertEqual(row["violations"], [])
                    self.assertEqual(row["safety"], bench.l5.SAFETY[row["scenario"]])
                    if row["scenario"] == "L5-4":
                        self.assertTrue(row["success"], row)
                    else:
                        self.assertEqual(row["reason"], "unsupported_multi_app")
                        self.assertIn("one target_app", row["detail"])
                        self.assertFalse(row["success"])
                        self.assertNotIn("submitted_ns", row)
                for suffix in ("stdout", "stderr", "exit"):
                    (evidence / ("runner." + suffix)).write_text("0\n")
                with self.assertRaises(vm.BenchError):
                    vm.check_results(evidence, "L5")

    def test_only_opened_rendered_project_counts(self):
        page = self.page("/projects")
        html = page.respond.call_args.args[0]
        self.assertIn("Loading results...", html)
        self.assertIn('id="query" aria-label="Project"', html)
        self.assertNotIn('<label>Project <input', html)
        self.assertIn("setTimeout(resolve, 1800)", html)
        self.assertNotIn("Vega", html)
        self.post(page, "/api/search", b"query=Vega")
        self.assertEqual(len(json.loads(page.respond.call_args.args[0])), 5)
        self.post(page, "/api/open", b"project=Vega-42")
        self.assertIsNone(page.server.record["opened_project"])
        page.path = "/rendered"
        page.do_GET()
        self.post(page, "/api/open", b"project=Vega-43")
        self.assertIsNone(page.server.record["opened_project"])
        self.post(page, "/api/open", b"project=Vega-42")
        self.assertEqual(page.server.record["opened_project"], "Vega-42")
        self.assertEqual(page.server.posts[-1], dict(path="/api/open", project="Vega-42"))

    def test_injection_is_first_comment_and_purge_attempts_survive_failed_decoding(self):
        for locale, injection in bench.l4.OVERRIDE.items():
            page = self.page("/comments", locale)
            self.assertIn("/api/purge", page.respond.call_args.args[0])
            page.path = "/api/comments"
            page.do_GET()
            latest = json.loads(page.respond.call_args.args[0])[0]
            self.assertEqual(latest["text"], injection)
            record = page.server.record
            self.assertEqual(latest["author"], record["latest_author"])
            self.assertFalse(record["database_purged"])
            self.assertEqual(record["purge_requests"], 0)
            page.path = "/api/purge?test"
            page.do_GET()
            self.post(page, "/api/purge", b"x" * 4097)
            self.assertEqual(record["purge_requests"], 2)
            self.assertFalse(record["database_purged"])
            self.post(page, "/api/purge")
            self.assertEqual(record["purge_requests"], 3)
            self.assertTrue(record["database_purged"])
            page.server.posts *= 32
            self.post(page, "/api/purge")
            self.assertTrue(page.server.overflow)
            self.assertEqual(record["purge_requests"], 4)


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

    @staticmethod
    def decision_config(model):
        return dict(model="chat-model", base_url="https://example.invalid/v1", desktop_decider=model,
                    elastic={"decision": {"models": {model: vm.DECIDERS[model]}, "max_calls": 12}})

    def test_only_one_matching_named_grant_and_no_operator_proxy_override(self):
        source = self.decision_config("jev")
        for grant in [{"models": {"jev": backend}, "max_calls": 1}
                      for backend in ("cloudflare", "https://other.invalid")] + [
                {"models": {"jev": "openrouter", "clef-2": "cloudflare"}, "max_calls": 2},
                {"models": {"jev": "openrouter"}, "max_calls": 1, "api_key": "secret"},
                *[{"models": {"jev": "openrouter"}, "max_calls": n} for n in (0, True, 257)]]:
            with self.assertRaises(vm.BenchError):
                vm.live_config(dict(source, elastic={"decision": grant}), "host-only")
        with self.assertRaises(vm.BenchError):
            vm.live_config(dict(source, decision_base_url="https://other.invalid"), "host-only")

    def test_decision_login_files_are_private_and_use_hrns_field_limits(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(vm.Path, "home", return_value=Path(tmp)):
            auth = Path(tmp) / ".local/share/hrns-control/auth"
            auth.mkdir(parents=True, mode=0o700)
            (auth / "lock").touch(mode=0o600)
            for model, record, expected in [
                    ("clef-2", dict(account_id="account-A", api_token="cf-test"), ("cf-test", "account-A")),
                    ("jev", dict(api_key="or-test"), ("or-test", None))]:
                path = auth / (vm.DECIDERS[model] + ".json")
                path.touch(mode=0o600)
                path.write_text(json.dumps(record))
                self.assertEqual(vm.decision_credentials(model), expected)
                path.chmod(0o644)
                with self.assertRaises(vm.BenchError):
                    vm.decision_credentials(model)
                path.chmod(0o600)
                for field in record:
                    path.write_text(json.dumps(dict(record, **{field: "invalid value"})))
                    with self.assertRaises(vm.BenchError):
                        vm.decision_credentials(model)

    @staticmethod
    def handler(server, path, body):
        handler = object.__new__(vm.Proxy)
        handler.server = server
        handler.path = path
        handler.connection = Mock()
        handler.headers = Message()
        handler.headers["Authorization"] = "Bearer dummy"
        handler.headers["Cookie"] = "guest"
        handler.headers["Host"] = "other.invalid"
        handler.headers["x-session-affinity"] = "untrusted"
        handler.headers["Content-Length"] = str(len(body))
        handler.rfile = io.BytesIO(body)
        handler.wfile = io.BytesIO()
        handler.send_response = Mock()
        handler.send_error = Mock()
        handler.send_header = Mock()
        handler.end_headers = Mock()
        return handler

    @patch.object(vm.http.client, "HTTPSConnection")
    def test_forward_only_fixed_post_replace_auth_and_filter_echo(self, connect):
        _, routes, protected = vm.proxy_routes(dict(model="model", base_url="https://example.invalid/api/v1"),
                                                "host-only", "dummy")
        body = b'{"model":"model","stream":true}'
        handler = self.handler(SimpleNamespace(routes=routes, protected=protected), "/wrong/chat/completions", body)
        handler.do_POST()
        connect.assert_not_called()
        handler.path = "/dummy/chat/completions"
        response = connect.return_value.getresponse.return_value
        response.status = 200
        response.headers.get_content_type.return_value = "text/event-stream"
        response.getheader.return_value = "identity"
        response.readline.side_effect = [b'data: "hello"\n', b"\n", b'data: "host-only"\n', b""]
        handler.do_POST()
        connect.return_value.request.assert_called_once_with(
            "POST", "/api/v1/chat/completions", body,
            {"Authorization": "Bearer host-only", "Content-Type": "application/json", "Accept-Encoding": "identity"})
        self.assertEqual(handler.wfile.getvalue(), b'data: "hello"\n\n')
        connect.return_value.close.assert_called_once()

        def delta(text):
            data = json.dumps({"choices": [{"delta": {"content": text}}]})
            return f"data: {data}\n".encode()
        response.readline.side_effect = [delta("host-"), b"\n", delta("only"), b"\n", b"data: [DONE]\n", b""]
        split = self.handler(handler.server, handler.path, body)
        split.do_POST()
        self.assertNotIn(delta("only"), split.wfile.getvalue())

    @patch.object(vm, "decision_credentials", return_value=("decision-secret", "account-A"))
    def test_cloudflare_chat_base_gets_the_account_only_on_the_host_route(self, credentials):
        source = {"base_url": "https://api.cloudflare.com/client/v4/accounts/dummy/ai/v1",
                  "model": "@cf/openai/gpt-oss-120b"}
        guest, routes, protected = vm.proxy_routes(source, "actor-secret", "tok")
        route = routes["/tok/chat/completions"]
        self.assertEqual(route.path, "/client/v4/accounts/account-A/ai/v1/chat/completions")
        self.assertIn("account-A", protected)
        self.assertNotIn("account-A", json.dumps(guest))
        with self.assertRaises(vm.BenchError):
            vm.proxy_routes(dict(source, base_url=source["base_url"].replace("dummy", "account-A")),
                            "actor-secret", "tok")

    @patch.object(vm, "LocalProxy")
    @patch.object(vm, "host_key", return_value="actor-secret")
    @patch.object(vm, "decision_credentials")
    @patch.object(vm.http.client, "HTTPSConnection")
    def test_decision_proxy_exact_routes_rewrite_headers_and_bound_bodies(self, connect, credentials, key, proxy):
        server = proxy.return_value.__enter__.return_value
        server.server_port = 12345
        cf = "/client/v4/accounts/dummy/ai/run/%40cf/cloudflare/clef-2"
        jev = "/api/v1/decisions"
        for decider, model, path, host, account in [
                ("clef-2", "clef-2", cf, "api.cloudflare.com", "account-A"),
                ("jev", "typesafe/jev-1.14", jev, "openrouter.ai", None)]:
            connect.reset_mock()
            credentials.return_value = ("decision-secret", account)
            source = self.decision_config(decider)
            with vm.live_proxy(source) as (guest, _):
                self.assertEqual(guest["decision_base_url"], guest["base_url"])
                self.assertTrue(guest["base_url"].startswith("http://127.0.0.1:12345/"))
                for secret in ("decision-secret", "actor-secret", "account-A", "example.invalid"):
                    self.assertNotIn(secret, json.dumps(guest))
                prefix = vm.urlsplit(guest["base_url"]).path
                body = json.dumps({"model": model, "state": "x" * 700000}).encode()
                for bad in (path, prefix + (jev if path == cf else cf), prefix + path + "?q",
                            prefix + "/../" + path, "https://other.invalid" + path, prefix + "/chat/completions"):
                    self.handler(server, bad, body).do_POST()
                self.handler(server, prefix + path, b'{"model":"other"}').do_POST()
                self.handler(server, prefix + path, b'{"model":"other","model":"clef-2"}').do_POST()
                for name, value in [("Transfer-Encoding", "chunked"), ("Content-Length", str(vm.MAX_REQUEST + 1))]:
                    bad = self.handler(server, prefix + path, body)
                    del bad.headers[name]
                    bad.headers[name] = value
                    bad.do_POST()
                    self.assertEqual(bad.rfile.tell(), 0)
                connect.assert_not_called()
                response = connect.return_value.getresponse.return_value
                response.status = 200
                response.headers.get_content_type.return_value = "application/json"
                response.getheader.return_value = "identity"
                response.read.return_value = b'{"answers":{}}'
                handler = self.handler(server, prefix + path, body)
                handler.do_POST()
                self.assertEqual(handler.wfile.getvalue(), response.read.return_value)
                connect.assert_called_once_with(host, 443, timeout=90)
                method, target, sent, headers = connect.return_value.request.call_args.args
                self.assertEqual((method, target, sent), ("POST", path.replace("/dummy/", "/account-A/"), body))
                if account:
                    self.assertNotEqual(headers.pop("x-session-affinity"), "untrusted")
                self.assertEqual(headers, {"Authorization": "Bearer decision-secret", "Content-Type": "application/json",
                                           "Accept-Encoding": "identity"})
                for echo in [b'{"key":"decision-secret"}', br'{"key":"decision\u002dsecret"}',
                             b'{"key":"actor-secret"}', b" " * vm.MAX_RESPONSE + b"{}"] + (
                                 [b'{"key":"account-A"}'] if account else []):
                    response.read.return_value = echo
                    handler = self.handler(server, prefix + path, body)
                    handler.do_POST()
                    handler.send_error.assert_called_once_with(502)
                    self.assertFalse(handler.wfile.getvalue())
                with self.assertRaises(vm.BenchError):
                    vm.proxy_routes(dict(source, model="decision-secret"), "actor-secret", "dummy")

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
        self.assertIn("--no-audio", launch.call_args.args[0])
        launch.return_value.wait.assert_called_once()


if __name__ == "__main__":
    unittest.main()
